from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.agent import Agent
from app.models.node import Node
from app.services.agents import AgentNotFoundError
from app.services.app_templates import create_template_deployment_job
from app.services.deployments import create_pending_smoke_deployment, mark_deployment_status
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
    assert client.get(f"/api/v1/deployments/{missing_id}/jobs").status_code == 404


def test_deployment_refresh_helper_creates_refresh_job_and_marks_refreshing(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, _ = _create_agent(db_session)
    deployment = create_pending_smoke_deployment(db_session, agent.id)

    response = client.post(f"/api/v1/deployments/{deployment.id}/refresh")
    detail_response = client.get(f"/api/v1/deployments/{deployment.id}")
    events_response = client.get(f"/api/v1/deployments/{deployment.id}/events")

    assert response.status_code == 201
    assert response.json()["job"]["type"] == "runtime.compose.refresh_deployment"
    assert response.json()["deployment"]["status"] == "refreshing"
    assert detail_response.json()["status"] == "refreshing"
    assert response.json()["job"]["payload"] == {
        "deployment_id": str(deployment.id),
        "deployment_name": "forgebox-smoke-app",
        "runtime_deployment_id": "forgebox-smoke-app",
    }
    assert "status_changed" in [event["event_type"] for event in events_response.json()]


def test_deployment_start_helper_creates_start_job_for_stopped_template_deployment(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, _ = _create_agent(db_session)
    deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name="whoami-demo",
    )
    mark_deployment_status(db_session, deployment.id, "stopped")

    response = client.post(f"/api/v1/deployments/{deployment.id}/start")
    events_response = client.get(f"/api/v1/deployments/{deployment.id}/events")

    assert response.status_code == 201
    assert response.json()["job"]["type"] == "runtime.compose.start_deployment"
    assert response.json()["job"]["deployment_id"] == str(deployment.id)
    assert response.json()["job"]["payload"] == {
        "deployment_id": str(deployment.id),
        "deployment_name": "whoami-demo",
        "runtime_deployment_id": "whoami-demo",
        "template_id": "whoami",
    }
    assert response.json()["deployment"]["status"] == "stopped"
    assert "job_created" in [event["event_type"] for event in events_response.json()]


def test_deployment_start_helper_rejects_running_deployment(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, _ = _create_agent(db_session)
    deployment = create_pending_smoke_deployment(db_session, agent.id)
    mark_deployment_status(db_session, deployment.id, "running")

    response = client.post(f"/api/v1/deployments/{deployment.id}/start")

    assert response.status_code == 409
    assert response.json()["detail"] == "Already running."


def test_deployment_stop_helper_creates_stop_job_for_running_deployment(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, _ = _create_agent(db_session)
    deployment = create_pending_smoke_deployment(db_session, agent.id)
    mark_deployment_status(db_session, deployment.id, "running")

    response = client.post(f"/api/v1/deployments/{deployment.id}/stop")

    assert response.status_code == 201
    assert response.json()["job"]["type"] == "runtime.compose.stop_deployment"
    assert response.json()["deployment"]["status"] == "running"


def test_deployment_stop_helper_rejects_stopped_deployment(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, _ = _create_agent(db_session)
    deployment = create_pending_smoke_deployment(db_session, agent.id)
    mark_deployment_status(db_session, deployment.id, "stopped")

    response = client.post(f"/api/v1/deployments/{deployment.id}/stop")

    assert response.status_code == 409
    assert response.json()["detail"] == "Already stopped."


def test_deployment_restart_helper_creates_restart_job_and_marks_restarting(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, _ = _create_agent(db_session)
    deployment = create_pending_smoke_deployment(db_session, agent.id)
    mark_deployment_status(db_session, deployment.id, "running")

    response = client.post(f"/api/v1/deployments/{deployment.id}/restart")
    detail_response = client.get(f"/api/v1/deployments/{deployment.id}")

    assert response.status_code == 201
    assert response.json()["job"]["type"] == "runtime.compose.restart_deployment"
    assert response.json()["deployment"]["status"] == "restarting"
    assert detail_response.json()["status"] == "restarting"


def test_deployment_remove_helper_creates_remove_job_and_marks_removing(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, _ = _create_agent(db_session)
    deployment = create_pending_smoke_deployment(db_session, agent.id)
    mark_deployment_status(db_session, deployment.id, "running")

    response = client.post(f"/api/v1/deployments/{deployment.id}/remove")
    detail_response = client.get(f"/api/v1/deployments/{deployment.id}")

    assert response.status_code == 201
    assert response.json()["job"]["type"] == "runtime.compose.remove_deployment"
    assert response.json()["deployment"]["status"] == "removing"
    assert detail_response.json()["status"] == "removing"


def test_deployment_remove_helper_rejects_already_removed_deployment(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, _ = _create_agent(db_session)
    deployment = create_pending_smoke_deployment(db_session, agent.id)
    mark_deployment_status(db_session, deployment.id, "removed")

    response = client.post(f"/api/v1/deployments/{deployment.id}/remove")

    assert response.status_code == 409
    assert response.json()["detail"] == "Already removed."


@pytest.mark.parametrize("action", ["refresh", "start", "stop", "restart", "remove"])
def test_removed_deployments_reject_all_lifecycle_actions(
    client: TestClient,
    db_session: Session,
    action: str,
) -> None:
    agent, _ = _create_agent(db_session)
    deployment = create_pending_smoke_deployment(db_session, agent.id)
    mark_deployment_status(db_session, deployment.id, "removed")

    response = client.post(f"/api/v1/deployments/{deployment.id}/{action}")

    assert response.status_code == 409
    assert "token_hash" not in response.text


def test_deployment_lifecycle_helper_returns_404_when_linked_agent_is_missing(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    agent, _ = _create_agent(db_session)
    deployment = create_pending_smoke_deployment(db_session, agent.id)

    def _raise_agent_not_found(*args, **kwargs):
        raise AgentNotFoundError("Agent not found.")

    monkeypatch.setattr("app.services.deployments._get_agent_with_node", _raise_agent_not_found)

    response = client.post(f"/api/v1/deployments/{deployment.id}/refresh")

    assert response.status_code == 404
    assert response.json()["detail"] == "Agent not found."


def test_deployment_jobs_endpoint_returns_only_linked_jobs(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, _ = _create_agent(db_session)
    deployment_job = client.post(f"/api/v1/runtime/agents/{agent.id}/smoke-app/deploy").json()
    deployment_id = deployment_job["deployment"]["id"]
    unrelated_job = client.post(
        "/api/v1/jobs",
        json={"agent_id": str(agent.id), "type": "agent.ping", "payload": {}},
    ).json()

    response = client.get(f"/api/v1/deployments/{deployment_id}/jobs")

    assert response.status_code == 200
    assert [job["id"] for job in response.json()] == [deployment_job["job"]["id"]]
    assert response.json()[0]["deployment_id"] == deployment_id
    assert unrelated_job["id"] not in [job["id"] for job in response.json()]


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


def test_latest_runtime_capabilities_endpoint_returns_null_when_no_result_exists(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, _ = _create_agent(db_session)

    response = client.get(f"/api/v1/agents/{agent.id}/runtime/latest-capabilities")

    assert response.status_code == 200
    assert response.json() is None


def test_latest_runtime_capabilities_endpoint_returns_latest_sanitized_result(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, token = _create_agent(db_session)
    first_job = client.post(f"/api/v1/runtime/agents/{agent.id}/inspect").json()["job"]
    second_job = client.post(f"/api/v1/runtime/agents/{agent.id}/inspect").json()["job"]

    first_poll = client.post(
        "/api/v1/agents/jobs/poll",
        json={"agent_id": str(agent.id), "agent_token": token},
    )
    first_complete = client.post(
        f"/api/v1/agents/jobs/{first_job['id']}/complete",
        json={
            "agent_id": str(agent.id),
            "agent_token": token,
            "result": {
                "docker_available": False,
                "docker_version": "25.0.0",
                "compose_available": False,
                "compose_version": None,
                "runtime": "docker_compose",
                "can_manage_forgebox_deployments": False,
            },
        },
    )
    second_poll = client.post(
        "/api/v1/agents/jobs/poll",
        json={"agent_id": str(agent.id), "agent_token": token},
    )
    second_complete = client.post(
        f"/api/v1/agents/jobs/{second_job['id']}/complete",
        json={
            "agent_id": str(agent.id),
            "agent_token": token,
            "result": {
                "docker_available": True,
                "docker_version": "fb_agent_runtime_secret",
                "compose_available": True,
                "compose_version": "2.29.1",
                "runtime": "docker_compose",
                "can_manage_forgebox_deployments": True,
                "token_hash": "deadbeef",
            },
        },
    )
    response = client.get(f"/api/v1/agents/{agent.id}/runtime/latest-capabilities")

    assert first_poll.status_code == 200
    assert first_complete.status_code == 200
    assert second_poll.status_code == 200
    assert second_complete.status_code == 200
    assert response.status_code == 200
    assert response.json()["job_id"] == second_job["id"]
    assert response.json()["capabilities"] == {
        "docker_available": True,
        "docker_version": "[redacted-token]",
        "compose_available": True,
        "compose_version": "2.29.1",
        "runtime": "docker_compose",
        "can_manage_forgebox_deployments": True,
    }
    assert "fb_agent_runtime_secret" not in response.text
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

    assert response.status_code == 400
    assert "token_hash" not in response.text


@pytest.mark.parametrize(
    ("action", "payload"),
    [
        ("refresh", {"compose_yaml": "services: {}"}),
        ("start", {"image": "nginx:latest"}),
        ("stop", {"ports": ["80:80"]}),
        ("restart", {"volumes": ["/:/host"]}),
        ("remove", {"env": {"A": "B"}}),
    ],
)
def test_deployment_lifecycle_endpoints_reject_unsafe_payloads(
    client: TestClient,
    db_session: Session,
    action: str,
    payload: dict[str, object],
) -> None:
    agent, _ = _create_agent(db_session)
    deployment = create_pending_smoke_deployment(db_session, agent.id)

    response = client.post(f"/api/v1/deployments/{deployment.id}/{action}", json=payload)

    assert response.status_code == 400
    assert "token_hash" not in response.text
