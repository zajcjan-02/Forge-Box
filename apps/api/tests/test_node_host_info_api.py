from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.agent import Agent
from app.models.node import Node
from app.models.node_host_info import NodeHostInfo
from app.services.local_node import ensure_local_node
from app.services.node_host_info import HostInfoData


def _create_join_token(client: TestClient) -> str:
    response = client.post(
        "/api/v1/agent-join-tokens",
        json={
            "description": "Host info token",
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


def test_get_node_host_info_returns_null_when_not_collected(
    client: TestClient,
    db_session: Session,
) -> None:
    node = Node(
        name=f"worker-{uuid4()}",
        hostname=None,
        role="worker",
        status="unknown",
        runtime="unknown",
        is_local=False,
    )
    db_session.add(node)
    db_session.commit()

    response = client.get(f"/api/v1/nodes/{node.id}/host-info")

    assert response.status_code == 200
    assert response.json() == {"host_info": None}


def test_local_refresh_host_info_collects_and_returns_saved_data(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "app.services.node_host_info.collect_local_host_info",
        lambda settings: HostInfoData(
            host_display_name="local-control-plane-host",
            environment_hostname="282c3ae53057",
            container_hostname="282c3ae53057",
            environment_type="container",
            is_containerized=True,
            runtime="docker-compose",
            docker_available=False,
            compose_available=False,
            collected_at=datetime(2026, 5, 24, 12, 0, tzinfo=UTC),
        ),
    )

    response = client.post("/api/v1/nodes/local/refresh-host-info")

    assert response.status_code == 200
    assert response.json()["host_display_name"] == "local-control-plane-host"
    assert response.json()["environment_hostname"] == "282c3ae53057"
    assert response.json()["container_hostname"] == "282c3ae53057"
    assert response.json()["environment_type"] == "container"
    assert response.json()["is_containerized"] is True
    assert "token_hash" not in response.text

    local_node = db_session.scalar(select(Node).where(Node.name == "local-control-plane"))
    assert local_node is not None
    saved = db_session.scalar(select(NodeHostInfo).where(NodeHostInfo.node_id == local_node.id))
    assert saved is not None
    assert saved.host_display_name == "local-control-plane-host"


def test_agent_host_info_submission_uses_authenticated_agent_node(
    client: TestClient,
    db_session: Session,
) -> None:
    join_token = _create_join_token(client)
    registration = _register_agent(client, join_token)
    local_node = ensure_local_node(db_session)

    response = client.post(
        "/api/v1/agents/host-info",
        json={
            "agent_id": registration["agent_id"],
            "agent_token": registration["agent_token"],
            "node_id": str(local_node.id),
            "host_display_name": "simulated-agent-host",
            "environment_hostname": "agent-container",
            "container_hostname": "agent-container",
            "environment_type": "container",
            "is_containerized": True,
            "runtime": "docker_compose",
            "docker_available": True,
            "docker_version": "28.0.0",
            "compose_available": True,
            "compose_version": "2.0.0",
            "metadata": {"platform": "Linux"},
            "collected_at": "2026-05-24T12:00:00Z",
        },
    )

    assert response.status_code == 201
    assert response.json()["node_id"] == registration["node_id"]
    assert response.json()["host_display_name"] == "simulated-agent-host"
    assert response.json()["environment_hostname"] == "agent-container"
    assert response.json()["container_hostname"] == "agent-container"
    assert response.json()["metadata"] == {"platform": "Linux"}
    assert "token_hash" not in response.text
    assert registration["agent_token"] not in response.text

    saved = db_session.scalar(
        select(NodeHostInfo).where(NodeHostInfo.node_id == UUID(registration["node_id"]))
    )
    assert saved is not None
    assert saved.node_id == UUID(registration["node_id"])
    assert saved.node_id != local_node.id

    agent = db_session.get(Agent, UUID(registration["agent_id"]))
    assert agent is not None
    assert agent.status == "online"


def test_agent_host_info_submission_redacts_sensitive_metadata_fields(
    client: TestClient,
    db_session: Session,
) -> None:
    join_token = _create_join_token(client)
    registration = _register_agent(client, join_token)

    submit_response = client.post(
        "/api/v1/agents/host-info",
        json={
            "agent_id": registration["agent_id"],
            "agent_token": registration["agent_token"],
            "environment_hostname": "agent-container",
            "metadata": {
                "token_hash": "deadbeef",
                "private_key": "fb_join_private_secret",
                "nested": {"api_key": "fb_agent_api_secret", "plain": "ok"},
            },
        },
    )
    fetch_response = client.get(f"/api/v1/nodes/{registration['node_id']}/host-info")

    assert submit_response.status_code == 201
    assert fetch_response.status_code == 200
    assert "ok" in fetch_response.text
    assert "[redacted-key" in fetch_response.text
    assert "fb_join_private_secret" not in fetch_response.text
    assert "fb_agent_api_secret" not in fetch_response.text
    assert "token_hash" not in fetch_response.text
    assert "private_key" not in fetch_response.text
    assert "api_key" not in fetch_response.text

    saved = db_session.scalar(
        select(NodeHostInfo).where(NodeHostInfo.node_id == UUID(registration["node_id"]))
    )
    assert saved is not None
    assert "token_hash" not in str(saved.metadata_json)
    assert "private_key" not in str(saved.metadata_json)


def test_invalid_agent_token_is_rejected_for_host_info_submission(client: TestClient) -> None:
    join_token = _create_join_token(client)
    registration = _register_agent(client, join_token)

    response = client.post(
        "/api/v1/agents/host-info",
        json={
            "agent_id": registration["agent_id"],
            "agent_token": "fb_agent_wrong",
            "environment_hostname": "agent-container",
        },
    )

    assert response.status_code in {401, 403}
    assert "token_hash" not in response.text
    assert "fb_agent_wrong" not in response.text


def test_missing_agent_returns_not_found_for_host_info_submission(client: TestClient) -> None:
    response = client.post(
        "/api/v1/agents/host-info",
        json={
            "agent_id": str(uuid4()),
            "agent_token": "fb_agent_missing",
            "environment_hostname": "agent-container",
        },
    )

    assert response.status_code == 404
