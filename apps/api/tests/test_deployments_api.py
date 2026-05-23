from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.agent import Agent
from app.models.node import Node
from app.services.deployments import create_pending_smoke_deployment
from app.services.token_utils import hash_token


def _create_agent(
    db_session: Session,
    *,
    name: str = "simulated-agent",
    status: str = "online",
) -> tuple[Agent, str]:
    now = datetime(2026, 5, 23, 10, 0, tzinfo=UTC)
    node = Node(
        name=f"{name}-{uuid4()}",
        hostname=name,
        role="worker",
        status=status,
        runtime="unknown",
        is_local=False,
        os_name="Linux",
        os_version="6.x",
        architecture="x86_64",
        last_seen_at=now,
    )
    db_session.add(node)
    db_session.flush()

    raw_token = f"fb_agent_{uuid4().hex}"
    agent = Agent(
        node_id=node.id,
        name=name,
        version="0.1.0",
        status=status,
        token_hash=hash_token(raw_token),
        last_seen_at=now,
        registered_at=now,
    )
    db_session.add(agent)
    db_session.commit()
    db_session.refresh(agent)
    return agent, raw_token


def test_deployment_list_detail_and_events_endpoints_work(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, _ = _create_agent(db_session)
    deployment = create_pending_smoke_deployment(db_session, agent.id)

    list_response = client.get("/api/v1/deployments?limit=50")
    detail_response = client.get(f"/api/v1/deployments/{deployment.id}")
    events_response = client.get(f"/api/v1/deployments/{deployment.id}/events")

    assert list_response.status_code == 200
    assert detail_response.status_code == 200
    assert events_response.status_code == 200
    assert list_response.json()[0]["id"] == str(deployment.id)
    assert detail_response.json()["agent_id"] == str(agent.id)
    assert detail_response.json()["node_id"] == str(agent.node_id)
    assert detail_response.json()["metadata"] == {}
    assert events_response.json()[0]["event_type"] == "created"


def test_missing_deployment_endpoints_return_404(client: TestClient) -> None:
    missing_id = uuid4()

    assert client.get(f"/api/v1/deployments/{missing_id}").status_code == 404
    assert client.get(f"/api/v1/deployments/{missing_id}/events").status_code == 404


def test_runtime_inspect_helper_creates_inspect_job(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, _ = _create_agent(db_session)

    response = client.post(f"/api/v1/runtime/agents/{agent.id}/inspect")

    assert response.status_code == 201
    assert response.json()["job"]["type"] == "runtime.capabilities.inspect"
    assert response.json()["job"]["status"] == "queued"
    assert "token_hash" not in response.text


def test_smoke_deploy_helper_creates_deployment_job_and_events(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, _ = _create_agent(db_session)

    response = client.post(f"/api/v1/runtime/agents/{agent.id}/smoke-app/deploy")

    assert response.status_code == 201
    assert response.json()["deployment"]["name"] == "forgebox-smoke-app"
    assert response.json()["deployment"]["status"] == "pending"
    assert response.json()["job"]["type"] == "runtime.compose.deploy_smoke_app"
    assert response.json()["job"]["status"] == "queued"
    events_response = client.get(
        f"/api/v1/deployments/{response.json()['deployment']['id']}/events"
    )
    assert [event["event_type"] for event in events_response.json()] == ["created", "job_created"]


def test_duplicate_active_smoke_deployment_returns_conflict(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, _ = _create_agent(db_session)

    first = client.post(f"/api/v1/runtime/agents/{agent.id}/smoke-app/deploy")
    second = client.post(f"/api/v1/runtime/agents/{agent.id}/smoke-app/deploy")

    assert first.status_code == 201
    assert second.status_code == 409


def test_smoke_list_helper_creates_list_job(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, _ = _create_agent(db_session)

    response = client.post(f"/api/v1/runtime/agents/{agent.id}/smoke-app/list")

    assert response.status_code == 201
    assert response.json()["job"]["type"] == "runtime.compose.list_deployments"


def test_smoke_stop_helper_requires_existing_deployment_and_then_creates_job(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, _ = _create_agent(db_session)

    missing_response = client.post(f"/api/v1/runtime/agents/{agent.id}/smoke-app/stop")
    created = client.post(f"/api/v1/runtime/agents/{agent.id}/smoke-app/deploy")
    response = client.post(f"/api/v1/runtime/agents/{agent.id}/smoke-app/stop")

    assert missing_response.status_code == 404
    assert created.status_code == 201
    assert response.status_code == 201
    assert response.json()["job"]["type"] == "runtime.compose.stop_smoke_app"


def test_smoke_remove_helper_marks_deployment_removing(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, _ = _create_agent(db_session)
    created = client.post(f"/api/v1/runtime/agents/{agent.id}/smoke-app/deploy")
    deployment_id = created.json()["deployment"]["id"]

    response = client.post(f"/api/v1/runtime/agents/{agent.id}/smoke-app/remove")
    detail_response = client.get(f"/api/v1/deployments/{deployment_id}")
    events_response = client.get(f"/api/v1/deployments/{deployment_id}/events")

    assert response.status_code == 201
    assert response.json()["job"]["type"] == "runtime.compose.remove_smoke_app"
    assert response.json()["deployment"]["status"] == "removing"
    assert detail_response.json()["status"] == "removing"
    assert "status_changed" in [event["event_type"] for event in events_response.json()]


@pytest.mark.parametrize(
    ("path_suffix", "payload"),
    [
        ("inspect", {"compose_yaml": "services: {}"}),
        ("smoke-app/deploy", {"image": "nginx:latest"}),
        ("smoke-app/list", {"ports": ["80:80"]}),
        ("smoke-app/stop", {"volumes": ["/:/host"]}),
        ("smoke-app/remove", {"env": {"A": "B"}}),
    ],
)
def test_runtime_helper_endpoints_reject_unsafe_payloads(
    client: TestClient,
    db_session: Session,
    path_suffix: str,
    payload: dict[str, object],
) -> None:
    agent, _ = _create_agent(db_session)

    response = client.post(f"/api/v1/runtime/agents/{agent.id}/{path_suffix}", json=payload)

    assert response.status_code == 422
    assert "token_hash" not in response.text
