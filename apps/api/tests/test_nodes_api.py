import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy import delete

from app.core.config import get_settings
from app.db.session import get_engine, get_session_factory
from app.models.node import Node
from app.models.node_host_info import NodeHostInfo
from app.models.node_metric_snapshot import NodeMetricSnapshot
from app.models.user import User
from app.services.local_node import ensure_local_node
from app.services.metrics_collector import LocalMetricData

TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://forgebox:forgebox@localhost:5432/forgebox",
)


@pytest.fixture
def configured_database(monkeypatch: pytest.MonkeyPatch) -> str:
    monkeypatch.setenv("DATABASE_URL", TEST_DATABASE_URL)
    monkeypatch.setenv("FORGEBOX_AUTH_SECRET_KEY", "test-auth-secret")
    monkeypatch.setenv("FORGEBOX_SECRET_KEY", "hkonNxr8KU-IRdxQh1sU1HDGcFgH6EvS8zxd7HzUvIA=")
    monkeypatch.setenv("FORGEBOX_AUTH_TOKEN_EXPIRE_MINUTES", "720")
    monkeypatch.delenv("FORGEBOX_BOOTSTRAP_ADMIN_EMAIL", raising=False)
    monkeypatch.delenv("FORGEBOX_BOOTSTRAP_ADMIN_PASSWORD", raising=False)
    monkeypatch.delenv("FORGEBOX_BOOTSTRAP_ADMIN_NAME", raising=False)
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
        session.execute(delete(User))
        session.execute(delete(NodeHostInfo))
        session.execute(delete(NodeMetricSnapshot))
        session.execute(delete(Node))
        session.commit()
        yield session
        session.execute(delete(User))
        session.execute(delete(NodeHostInfo))
        session.execute(delete(NodeMetricSnapshot))
        session.execute(delete(Node))
        session.commit()


def test_get_nodes_returns_local_control_plane_node(client: TestClient, db_session) -> None:
    ensure_local_node(db_session)

    response = client.get("/api/v1/nodes")

    assert response.status_code == 200
    assert response.json()[0]["name"] == "local-control-plane"
    assert response.json()[0]["role"] == "control-plane"
    assert response.json()[0]["status"] == "online"
    assert response.json()[0]["runtime"] == "docker-compose"
    assert response.json()[0]["is_local"] is True


def test_get_node_by_id_returns_node_details(client: TestClient, db_session) -> None:
    node = ensure_local_node(db_session)

    response = client.get(f"/api/v1/nodes/{node.id}")

    assert response.status_code == 200
    assert response.json()["id"] == str(node.id)
    assert response.json()["name"] == "local-control-plane"


def test_get_unknown_node_returns_not_found(client: TestClient) -> None:
    response = client.get(f"/api/v1/nodes/{uuid4()}")

    assert response.status_code == 404
    assert response.json()["detail"] == "Node not found."


def test_post_local_refresh_creates_metric_snapshot(
    client: TestClient,
    db_session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    expected_metrics = LocalMetricData(
        cpu_percent=22.0,
        memory_total_bytes=16_000,
        memory_used_bytes=8_000,
        memory_percent=50.0,
        disk_total_bytes=100_000,
        disk_used_bytes=42_000,
        disk_percent=42.0,
        uptime_seconds=10_000,
        collected_at=datetime(2026, 5, 22, 13, 0, tzinfo=UTC),
    )
    monkeypatch.setattr(
        "app.services.local_node.collect_local_metrics",
        lambda: expected_metrics,
    )

    response = client.post("/api/v1/nodes/local/refresh")

    assert response.status_code == 200
    assert response.json()["cpu_percent"] == expected_metrics.cpu_percent
    assert response.json()["memory_percent"] == expected_metrics.memory_percent
    assert response.json()["disk_percent"] == expected_metrics.disk_percent


def test_get_latest_metrics_returns_latest_snapshot_after_refresh(
    client: TestClient,
    db_session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    node = ensure_local_node(db_session)
    expected_metrics = LocalMetricData(
        cpu_percent=31.0,
        memory_total_bytes=16_000,
        memory_used_bytes=9_000,
        memory_percent=56.25,
        disk_total_bytes=100_000,
        disk_used_bytes=44_000,
        disk_percent=44.0,
        uptime_seconds=20_000,
        collected_at=datetime(2026, 5, 22, 13, 5, tzinfo=UTC),
    )
    monkeypatch.setattr(
        "app.services.local_node.collect_local_metrics",
        lambda: expected_metrics,
    )

    refresh_response = client.post("/api/v1/nodes/local/refresh")
    latest_response = client.get(f"/api/v1/nodes/{node.id}/metrics/latest")

    assert refresh_response.status_code == 200
    assert latest_response.status_code == 200
    assert latest_response.json()["node_id"] == str(node.id)
    assert latest_response.json()["cpu_percent"] == expected_metrics.cpu_percent
    assert latest_response.json()["memory_percent"] == expected_metrics.memory_percent
    assert latest_response.json()["disk_percent"] == expected_metrics.disk_percent


def test_get_latest_metrics_for_missing_node_returns_not_found(client: TestClient) -> None:
    response = client.get(f"/api/v1/nodes/{uuid4()}/metrics/latest")

    assert response.status_code == 404
    assert response.json()["detail"] == "Node not found."


def test_get_recent_metrics_returns_newest_first_and_respects_limit(
    client: TestClient,
    db_session,
) -> None:
    node = ensure_local_node(db_session)
    snapshots = [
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
            collected_at=datetime(2026, 5, 22, 13, 0, tzinfo=UTC),
        ),
        NodeMetricSnapshot(
            node_id=node.id,
            cpu_percent=20.0,
            memory_total_bytes=16_000,
            memory_used_bytes=9_000,
            memory_percent=56.25,
            disk_total_bytes=100_000,
            disk_used_bytes=41_000,
            disk_percent=41.0,
            uptime_seconds=200,
            collected_at=datetime(2026, 5, 22, 13, 5, tzinfo=UTC),
        ),
        NodeMetricSnapshot(
            node_id=node.id,
            cpu_percent=30.0,
            memory_total_bytes=16_000,
            memory_used_bytes=10_000,
            memory_percent=62.5,
            disk_total_bytes=100_000,
            disk_used_bytes=42_000,
            disk_percent=42.0,
            uptime_seconds=300,
            collected_at=datetime(2026, 5, 22, 13, 10, tzinfo=UTC),
        ),
    ]
    db_session.add_all(snapshots)
    db_session.commit()

    response = client.get(f"/api/v1/nodes/{node.id}/metrics?limit=2")

    assert response.status_code == 200
    assert [item["cpu_percent"] for item in response.json()] == [30.0, 20.0]
    assert [item["collected_at"] for item in response.json()] == [
        "2026-05-22T13:10:00Z",
        "2026-05-22T13:05:00Z",
    ]


def test_get_recent_metrics_limit_is_capped_to_avoid_huge_queries(
    client: TestClient,
    db_session,
) -> None:
    node = ensure_local_node(db_session)
    snapshots = [
        NodeMetricSnapshot(
            node_id=node.id,
            cpu_percent=float(index),
            memory_total_bytes=16_000,
            memory_used_bytes=8_000 + index,
            memory_percent=50.0,
            disk_total_bytes=100_000,
            disk_used_bytes=40_000,
            disk_percent=40.0,
            uptime_seconds=100 + index,
            collected_at=datetime(2026, 5, 22, 13, 0, tzinfo=UTC),
        )
        for index in range(101)
    ]
    db_session.add_all(snapshots)
    db_session.commit()

    response = client.get(f"/api/v1/nodes/{node.id}/metrics?limit=500")

    assert response.status_code == 200
    assert len(response.json()) == 100


def test_get_recent_metrics_for_missing_node_returns_not_found(client: TestClient) -> None:
    response = client.get(f"/api/v1/nodes/{uuid4()}/metrics")

    assert response.status_code == 404
    assert response.json()["detail"] == "Node not found."


def test_get_recent_metrics_returns_empty_list_when_node_has_no_snapshots(
    client: TestClient,
    db_session,
) -> None:
    node = ensure_local_node(db_session)

    response = client.get(f"/api/v1/nodes/{node.id}/metrics")

    assert response.status_code == 200
    assert response.json() == []
