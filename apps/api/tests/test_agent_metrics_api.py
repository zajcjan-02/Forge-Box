from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.agent import Agent
from app.models.node import Node
from app.models.node_metric_snapshot import NodeMetricSnapshot


def _create_join_token(client: TestClient) -> str:
    response = client.post(
        "/api/v1/agent-join-tokens",
        json={
            "description": "Metrics token",
            "expires_in_minutes": 60,
            "is_reusable": False,
        },
    )

    assert response.status_code == 201
    return response.json()["token"]


def _register_agent(client: TestClient, join_token: str) -> dict[str, str]:
    response = client.post(
        "/api/v1/agents/register",
        json={
            "join_token": join_token,
            "hostname": "simulated-agent",
            "os_name": "Linux",
            "os_version": "6.x",
            "architecture": "x86_64",
            "agent_version": "0.1.0",
        },
    )

    assert response.status_code == 201
    return response.json()


def test_valid_agent_metrics_are_persisted_for_the_registered_node(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    join_token = _create_join_token(client)
    registration = _register_agent(client, join_token)
    received_at = datetime(2026, 5, 22, 20, 15, tzinfo=UTC)
    collected_at = datetime(2026, 5, 22, 20, 10, tzinfo=UTC)
    monkeypatch.setattr("app.services.agents._utc_now", lambda: received_at)

    agent = db_session.get(Agent, UUID(registration["agent_id"]))
    node = db_session.get(Node, UUID(registration["node_id"]))

    assert agent is not None
    assert node is not None

    agent.status = "offline"
    node.status = "offline"
    db_session.commit()

    local_node = db_session.scalar(select(Node).where(Node.name == "local-control-plane"))
    assert local_node is not None

    response = client.post(
        "/api/v1/agents/metrics",
        json={
            "agent_id": registration["agent_id"],
            "agent_token": registration["agent_token"],
            "node_id": str(local_node.id),
            "cpu_percent": 12.5,
            "memory_total_bytes": 16_777_216_000,
            "memory_used_bytes": 8_231_321_600,
            "memory_percent": 49.1,
            "disk_total_bytes": 512_000_000_000,
            "disk_used_bytes": 200_000_000_000,
            "disk_percent": 39.1,
            "uptime_seconds": 123_456,
            "collected_at": "2026-05-22T20:10:00Z",
        },
    )

    assert response.status_code == 201
    assert response.json() == {
        "id": response.json()["id"],
        "node_id": registration["node_id"],
        "cpu_percent": 12.5,
        "memory_total_bytes": 16_777_216_000,
        "memory_used_bytes": 8_231_321_600,
        "memory_percent": 49.1,
        "disk_total_bytes": 512_000_000_000,
        "disk_used_bytes": 200_000_000_000,
        "disk_percent": 39.1,
        "uptime_seconds": 123_456,
        "collected_at": "2026-05-22T20:10:00Z",
    }
    assert "token_hash" not in response.text
    assert registration["agent_token"] not in response.text

    snapshot = db_session.scalar(
        select(NodeMetricSnapshot).where(NodeMetricSnapshot.id == UUID(response.json()["id"]))
    )
    db_session.refresh(agent)
    db_session.refresh(node)

    assert snapshot is not None
    assert snapshot.node_id == UUID(registration["node_id"])
    assert snapshot.node_id != local_node.id
    assert snapshot.collected_at == collected_at
    assert snapshot.cpu_percent == 12.5
    assert agent.last_seen_at == received_at
    assert node.last_seen_at == received_at
    assert agent.status == "online"
    assert node.status == "online"


def test_invalid_agent_token_is_rejected_for_metrics_submission(client: TestClient) -> None:
    join_token = _create_join_token(client)
    registration = _register_agent(client, join_token)

    response = client.post(
        "/api/v1/agents/metrics",
        json={
            "agent_id": registration["agent_id"],
            "agent_token": "fb_agent_wrong",
            "cpu_percent": 12.5,
            "memory_total_bytes": 16_777_216_000,
            "memory_used_bytes": 8_231_321_600,
            "memory_percent": 49.1,
            "disk_total_bytes": 512_000_000_000,
            "disk_used_bytes": 200_000_000_000,
            "disk_percent": 39.1,
            "uptime_seconds": 123_456,
            "collected_at": "2026-05-22T20:10:00Z",
        },
    )

    assert response.status_code in {401, 403}
    assert "token_hash" not in response.text
    assert "fb_agent_wrong" not in response.text


def test_missing_agent_returns_not_found_for_metrics_submission(client: TestClient) -> None:
    response = client.post(
        "/api/v1/agents/metrics",
        json={
            "agent_id": str(uuid4()),
            "agent_token": "fb_agent_missing",
            "cpu_percent": 12.5,
            "memory_total_bytes": 16_777_216_000,
            "memory_used_bytes": 8_231_321_600,
            "memory_percent": 49.1,
            "disk_total_bytes": 512_000_000_000,
            "disk_used_bytes": 200_000_000_000,
            "disk_percent": 39.1,
            "uptime_seconds": 123_456,
            "collected_at": "2026-05-22T20:10:00Z",
        },
    )

    assert response.status_code == 404
