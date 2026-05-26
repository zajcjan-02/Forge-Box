from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.agent import Agent
from app.models.node import Node
from app.models.node_host_info import NodeHostInfo
from app.models.node_metric_snapshot import NodeMetricSnapshot
from app.services.local_node import ensure_local_node
from app.services.node_details import get_node_read
from app.services.node_host_info import HostInfoData, collect_local_host_info, upsert_node_host_info


def test_upsert_node_host_info_creates_and_updates_a_single_row(db_session: Session) -> None:
    node = ensure_local_node(db_session)

    created = upsert_node_host_info(
        db_session,
        node.id,
        HostInfoData(
            host_display_name="local-host",
            environment_hostname="container-a",
            container_hostname="container-a",
            environment_type="container",
            is_containerized=True,
            runtime="docker-compose",
            collected_at=datetime(2026, 5, 24, 10, 0, tzinfo=UTC),
        ),
    )
    updated = upsert_node_host_info(
        db_session,
        node.id,
        HostInfoData(
            host_display_name="renamed-host",
            environment_hostname="container-b",
            container_hostname="container-b",
            environment_type="container",
            is_containerized=True,
            runtime="docker-compose",
            collected_at=datetime(2026, 5, 24, 11, 0, tzinfo=UTC),
        ),
    )

    rows = list(db_session.scalars(select(NodeHostInfo).where(NodeHostInfo.node_id == node.id)).all())

    assert created.id == updated.id
    assert len(rows) == 1
    assert rows[0].host_display_name == "renamed-host"
    assert rows[0].environment_hostname == "container-b"
    assert rows[0].collected_at == datetime(2026, 5, 24, 11, 0, tzinfo=UTC)


def test_collect_local_host_info_uses_settings_and_safe_detection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("FORGEBOX_HOST_DISPLAY_NAME", "local-control-plane-host")
    monkeypatch.setenv("FORGEBOX_ENVIRONMENT_TYPE", "container")
    get_settings.cache_clear()
    settings = get_settings()
    monkeypatch.setattr("app.services.node_host_info.socket.gethostname", lambda: "282c3ae53057")
    monkeypatch.setattr("app.services.node_host_info.detect_containerization", lambda: (False, None))
    monkeypatch.setattr("app.services.node_host_info._read_os_release_name", lambda: "Debian GNU/Linux 12")
    monkeypatch.setattr("app.services.node_host_info._get_cpu_model", lambda: "Test CPU")
    monkeypatch.setattr("app.services.node_host_info.psutil.cpu_count", lambda logical=True: 8 if logical else 4)
    monkeypatch.setattr(
        "app.services.node_host_info.psutil.virtual_memory",
        lambda: type("MemoryInfo", (), {"total": 16_000})(),
    )
    monkeypatch.setattr(
        "app.services.node_host_info.collect_local_runtime_capabilities",
        lambda: type(
            "RuntimeSnapshot",
            (),
            {
                "runtime": "docker-compose",
                "docker_available": False,
                "docker_version": None,
                "compose_available": False,
                "compose_version": None,
                "can_manage_forgebox_deployments": False,
            },
        )(),
    )

    host_info = collect_local_host_info(settings)

    get_settings.cache_clear()

    assert host_info.host_display_name == "local-control-plane-host"
    assert host_info.environment_hostname == "282c3ae53057"
    assert host_info.container_hostname == "282c3ae53057"
    assert host_info.environment_type == "container"
    assert host_info.is_containerized is True
    assert host_info.cpu_model == "Test CPU"
    assert host_info.cpu_physical_cores == 4
    assert host_info.cpu_logical_cores == 8
    assert host_info.memory_total_bytes == 16_000


def test_get_node_read_detects_local_control_plane_flags(db_session: Session) -> None:
    node = ensure_local_node(db_session)
    upsert_node_host_info(
        db_session,
        node.id,
        HostInfoData(
            host_display_name="local-host",
            environment_hostname="container-a",
            environment_type="container",
            is_containerized=True,
        ),
    )
    db_session.add(
        NodeMetricSnapshot(
            node_id=node.id,
            cpu_percent=10.0,
            memory_total_bytes=16_000,
            memory_used_bytes=8_000,
            memory_percent=50.0,
            disk_total_bytes=100_000,
            disk_used_bytes=40_000,
            disk_percent=40.0,
            uptime_seconds=100,
            collected_at=datetime(2026, 5, 24, 10, 0, tzinfo=UTC),
        )
    )
    db_session.commit()

    detail = get_node_read(db_session, node.id, stale_after_seconds=60)

    assert detail is not None
    assert detail.source.source_type == "local_control_plane"
    assert detail.source.managed_by_agent is False
    assert detail.host_info_collected is True
    assert detail.metrics_collected is True


def test_get_node_read_detects_registered_agent_stale_and_unknown_sources(db_session: Session) -> None:
    remote_node = Node(
        name="remote-node",
        hostname="agent-container",
        role="worker",
        status="online",
        runtime="unknown",
        is_local=False,
        last_seen_at=datetime.now(UTC) - timedelta(minutes=5),
    )
    orphan_node = Node(
        name="orphan-node",
        hostname=None,
        role="worker",
        status="unknown",
        runtime="unknown",
        is_local=False,
    )
    db_session.add_all([remote_node, orphan_node])
    db_session.flush()
    db_session.add(
        Agent(
            node_id=remote_node.id,
            name="simulated-agent",
            version="0.1.0",
            status="online",
            token_hash="hash",
            last_seen_at=datetime.now(UTC) - timedelta(minutes=5),
            registered_at=datetime.now(UTC) - timedelta(minutes=10),
        )
    )
    db_session.commit()

    remote_detail = get_node_read(db_session, remote_node.id, stale_after_seconds=60)
    orphan_detail = get_node_read(db_session, orphan_node.id, stale_after_seconds=60)

    assert remote_detail is not None
    assert remote_detail.source.source_type == "registered_agent"
    assert remote_detail.source.managed_by_agent is True
    assert remote_detail.source.agent_name == "simulated-agent"
    assert remote_detail.source.agent_status == "stale"
    assert remote_detail.host_info_collected is False
    assert remote_detail.metrics_collected is False

    assert orphan_detail is not None
    assert orphan_detail.source.source_type == "unknown"
    assert orphan_detail.source.managed_by_agent is False
    assert orphan_detail.source.agent_id is None
