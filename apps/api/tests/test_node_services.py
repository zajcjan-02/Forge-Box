import os
from datetime import UTC, datetime
from uuid import UUID

import pytest
from sqlalchemy import delete, func, select

from app.core.config import get_settings
from app.db.session import get_engine, get_session_factory
from app.models.node import Node
from app.models.node_host_info import NodeHostInfo
from app.models.node_metric_snapshot import NodeMetricSnapshot
from app.services.local_node import (
    LOCAL_NODE_NAME,
    LOCAL_NODE_ROLE,
    LOCAL_NODE_RUNTIME,
    LOCAL_NODE_STATUS_ONLINE,
    ensure_local_node,
    get_latest_node_metrics,
    refresh_local_node_metrics,
)
from app.services.metrics_collector import LocalMetricData

TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://forgebox:forgebox@localhost:5432/forgebox",
)


@pytest.fixture
def configured_database(monkeypatch: pytest.MonkeyPatch) -> str:
    monkeypatch.setenv("DATABASE_URL", TEST_DATABASE_URL)
    get_settings.cache_clear()
    get_engine.cache_clear()
    get_session_factory.cache_clear()
    yield TEST_DATABASE_URL
    get_settings.cache_clear()
    get_engine.cache_clear()
    get_session_factory.cache_clear()


@pytest.fixture
def db_session(configured_database: str):
    session_factory = get_session_factory()

    with session_factory() as session:
        session.execute(delete(NodeHostInfo))
        session.execute(delete(NodeMetricSnapshot))
        session.execute(delete(Node))
        session.commit()
        yield session
        session.execute(delete(NodeHostInfo))
        session.execute(delete(NodeMetricSnapshot))
        session.execute(delete(Node))
        session.commit()


def test_ensure_local_node_creates_expected_stage1_node(db_session) -> None:
    node = ensure_local_node(db_session)

    assert isinstance(node.id, UUID)
    assert node.name == LOCAL_NODE_NAME
    assert node.role == LOCAL_NODE_ROLE
    assert node.status == LOCAL_NODE_STATUS_ONLINE
    assert node.runtime == LOCAL_NODE_RUNTIME
    assert node.is_local is True
    assert node.hostname is not None


def test_ensure_local_node_is_idempotent_and_does_not_create_duplicates(db_session) -> None:
    first_node = ensure_local_node(db_session)
    second_node = ensure_local_node(db_session)

    node_count = db_session.scalar(select(func.count()).select_from(Node))

    assert first_node.id == second_node.id
    assert node_count == 1


def test_refresh_local_node_metrics_persists_a_metric_snapshot(
    db_session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    collected_at = datetime(2026, 5, 22, 12, 0, tzinfo=UTC)
    expected_metrics = LocalMetricData(
        cpu_percent=12.5,
        memory_total_bytes=16_000,
        memory_used_bytes=8_000,
        memory_percent=50.0,
        disk_total_bytes=100_000,
        disk_used_bytes=40_000,
        disk_percent=40.0,
        uptime_seconds=123_456,
        collected_at=collected_at,
    )
    monkeypatch.setattr(
        "app.services.local_node.collect_local_metrics",
        lambda: expected_metrics,
    )

    snapshot = refresh_local_node_metrics(db_session)

    assert isinstance(snapshot.id, UUID)
    assert snapshot.node_id is not None
    assert snapshot.cpu_percent == expected_metrics.cpu_percent
    assert snapshot.memory_total_bytes == expected_metrics.memory_total_bytes
    assert snapshot.memory_used_bytes == expected_metrics.memory_used_bytes
    assert snapshot.memory_percent == expected_metrics.memory_percent
    assert snapshot.disk_total_bytes == expected_metrics.disk_total_bytes
    assert snapshot.disk_used_bytes == expected_metrics.disk_used_bytes
    assert snapshot.disk_percent == expected_metrics.disk_percent
    assert snapshot.uptime_seconds == expected_metrics.uptime_seconds
    assert snapshot.collected_at == collected_at


def test_get_latest_node_metrics_returns_most_recent_snapshot(
    db_session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    node = ensure_local_node(db_session)

    first_metrics = LocalMetricData(
        cpu_percent=10.0,
        memory_total_bytes=16_000,
        memory_used_bytes=7_000,
        memory_percent=43.75,
        disk_total_bytes=100_000,
        disk_used_bytes=39_000,
        disk_percent=39.0,
        uptime_seconds=100,
        collected_at=datetime(2026, 5, 22, 12, 0, tzinfo=UTC),
    )
    second_metrics = LocalMetricData(
        cpu_percent=35.0,
        memory_total_bytes=16_000,
        memory_used_bytes=9_000,
        memory_percent=56.25,
        disk_total_bytes=100_000,
        disk_used_bytes=41_000,
        disk_percent=41.0,
        uptime_seconds=200,
        collected_at=datetime(2026, 5, 22, 12, 5, tzinfo=UTC),
    )

    monkeypatch.setattr("app.services.local_node.collect_local_metrics", lambda: first_metrics)
    refresh_local_node_metrics(db_session)

    monkeypatch.setattr("app.services.local_node.collect_local_metrics", lambda: second_metrics)
    latest_snapshot = refresh_local_node_metrics(db_session)

    fetched_snapshot = get_latest_node_metrics(db_session, node.id)

    assert fetched_snapshot is not None
    assert fetched_snapshot.id == latest_snapshot.id
    assert fetched_snapshot.collected_at == second_metrics.collected_at
    assert fetched_snapshot.cpu_percent == second_metrics.cpu_percent
