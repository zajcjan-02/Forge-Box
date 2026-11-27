from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.agent import Agent
from app.models.node import Node
from app.services.token_utils import hash_token


def _create_join_token(client: TestClient, is_reusable: bool = False) -> str:
    response = client.post(
        "/api/v1/agent-join-tokens",
        json={
            "description": "Registration token",
            "expires_in_minutes": 60,
            "is_reusable": is_reusable,
        },
    )

    assert response.status_code == 201
    return response.json()["token"]


def _register_agent(
    client: TestClient,
    join_token: str,
    hostname: str = "simulated-agent",
) -> dict[str, str]:
    response = client.post(
        "/api/v1/agents/register",
        json={
            "join_token": join_token,
            "hostname": hostname,
            "os_name": "Linux",
            "os_version": "6.x",
            "architecture": "x86_64",
            "agent_version": "0.1.0",
        },
    )

    assert response.status_code == 201
    return response.json()


def test_valid_join_token_registers_agent_and_creates_remote_node(
    client: TestClient,
    db_session: Session,
) -> None:
    join_token = _create_join_token(client)

    body = _register_agent(client, join_token)

    agent = db_session.get(Agent, UUID(body["agent_id"]))
    node = db_session.get(Node, UUID(body["node_id"]))

    assert body["agent_token"].startswith("fb_agent_")
    assert agent is not None
    assert agent.name == "simulated-agent"
    assert agent.version == "0.1.0"
    assert agent.status == "online"
    assert agent.token_hash == hash_token(body["agent_token"])
    assert agent.token_hash != body["agent_token"]
    assert node is not None
    assert node.name == "simulated-agent"
    assert node.hostname == "simulated-agent"
    assert node.role == "worker"
    assert node.runtime == "unknown"
    assert node.status == "online"
    assert node.is_local is False


def test_invalid_join_token_fails_registration(client: TestClient) -> None:
    response = client.post(
        "/api/v1/agents/register",
        json={
            "join_token": "fb_join_invalid",
            "hostname": "simulated-agent",
            "os_name": "Linux",
            "os_version": "6.x",
            "architecture": "x86_64",
            "agent_version": "0.1.0",
        },
    )

    assert response.status_code in {401, 403}
    assert "token_hash" not in response.text
    assert "fb_join_invalid" not in response.text


def test_registered_agent_appears_in_list_and_detail_without_secrets(
    client: TestClient,
) -> None:
    join_token = _create_join_token(client)
    registration = _register_agent(client, join_token)

    list_response = client.get("/api/v1/agents")
    detail_response = client.get(f"/api/v1/agents/{registration['agent_id']}")

    assert list_response.status_code == 200
    assert detail_response.status_code == 200
    assert len(list_response.json()) == 1
    assert list_response.json()[0]["name"] == "simulated-agent"
    assert list_response.json()[0]["node_name"] == "simulated-agent"
    assert list_response.json()[0]["status"] == "online"
    assert list_response.json()[0]["version"] == "0.1.0"
    assert "agent_token" not in list_response.json()[0]
    assert "token_hash" not in list_response.json()[0]
    assert detail_response.json()["id"] == registration["agent_id"]
    assert detail_response.json()["node_id"] == registration["node_id"]
    assert detail_response.json()["node_name"] == "simulated-agent"
    assert "agent_token" not in detail_response.json()
    assert "token_hash" not in detail_response.json()


def test_registered_agent_node_appears_in_nodes_list(client: TestClient) -> None:
    join_token = _create_join_token(client)
    _register_agent(client, join_token)

    response = client.get("/api/v1/nodes")

    assert response.status_code == 200
    names = {node["name"] for node in response.json()}
    assert "local-control-plane" in names
    assert "simulated-agent" in names
