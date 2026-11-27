from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.agent import Agent
from app.models.node import Node


def _create_join_token(client: TestClient) -> str:
    response = client.post(
        "/api/v1/agent-join-tokens",
        json={
            "description": "Heartbeat token",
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


def test_valid_heartbeat_updates_agent_and_linked_node_last_seen(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    join_token = _create_join_token(client)
    registration = _register_agent(client, join_token)
    heartbeat_time = datetime(2026, 5, 22, 20, 0, tzinfo=UTC)
    monkeypatch.setattr("app.services.agents._utc_now", lambda: heartbeat_time)

    response = client.post(
        "/api/v1/agents/heartbeat",
        json={
            "agent_id": registration["agent_id"],
            "agent_token": registration["agent_token"],
            "status": "online",
        },
    )

    assert response.status_code == 200
    assert response.json()["agent_id"] == registration["agent_id"]
    assert response.json()["node_id"] == registration["node_id"]
    assert response.json()["status"] == "online"
    assert response.json()["last_seen_at"] == "2026-05-22T20:00:00Z"
    assert "token_hash" not in response.json()

    agent = db_session.get(Agent, UUID(registration["agent_id"]))
    node = db_session.get(Node, UUID(registration["node_id"]))

    assert agent is not None
    assert node is not None
    assert agent.last_seen_at == heartbeat_time
    assert node.last_seen_at == heartbeat_time
    assert agent.status == "online"
    assert node.status == "online"


def test_invalid_agent_token_is_rejected(client: TestClient) -> None:
    join_token = _create_join_token(client)
    registration = _register_agent(client, join_token)

    response = client.post(
        "/api/v1/agents/heartbeat",
        json={
            "agent_id": registration["agent_id"],
            "agent_token": "fb_agent_wrong",
            "status": "online",
        },
    )

    assert response.status_code in {401, 403}
    assert "token_hash" not in response.text
    assert "fb_agent_wrong" not in response.text


def test_missing_agent_returns_not_found(client: TestClient) -> None:
    response = client.post(
        "/api/v1/agents/heartbeat",
        json={
            "agent_id": str(uuid4()),
            "agent_token": "fb_agent_missing",
            "status": "online",
        },
    )

    assert response.status_code == 404
