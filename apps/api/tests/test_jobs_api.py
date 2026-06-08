from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.agent import Agent
from app.models.node import Node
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


def _create_job(
    client: TestClient,
    *,
    agent_id: UUID | str,
    job_type: str = "agent.ping",
    payload: dict | None = None,
):
    return client.post(
        "/api/v1/jobs",
        json={
            "agent_id": str(agent_id),
            "type": job_type,
            "payload": payload or {},
        },
    )


def test_create_job_detail_and_logs_work_for_valid_allowlisted_job(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, _ = _create_agent(db_session)

    create_response = _create_job(client, agent_id=agent.id, job_type="agent.ping")

    assert create_response.status_code == 201
    created = create_response.json()
    assert created["agent_id"] == str(agent.id)
    assert created["node_id"] == str(agent.node_id)
    assert created["type"] == "agent.ping"
    assert created["status"] == "queued"
    assert created["payload"] == {}
    assert created["result"] is None
    assert created["error_message"] is None
    assert "token_hash" not in create_response.text

    detail_response = client.get(f"/api/v1/jobs/{created['id']}")
    logs_response = client.get(f"/api/v1/jobs/{created['id']}/logs")

    assert detail_response.status_code == 200
    assert logs_response.status_code == 200
    assert detail_response.json()["id"] == created["id"]
    assert logs_response.json()[0]["message"] == "Job queued"


def test_create_job_uses_request_correlation_id_and_poll_exposes_it(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, token = _create_agent(db_session)

    create_response = client.post(
        "/api/v1/jobs",
        headers={"X-Correlation-ID": "job-correlation-123"},
        json={
            "agent_id": str(agent.id),
            "type": "agent.ping",
            "payload": {},
        },
    )
    poll_response = client.post(
        "/api/v1/agents/jobs/poll",
        json={"agent_id": str(agent.id), "agent_token": token},
    )

    assert create_response.status_code == 201
    assert create_response.json()["correlation_id"] == "job-correlation-123"
    assert poll_response.status_code == 200
    assert poll_response.json()["job"]["id"] == create_response.json()["id"]
    assert poll_response.json()["job"]["correlation_id"] == "job-correlation-123"


def test_create_job_rejects_unknown_type_and_missing_agent(client: TestClient) -> None:
    unknown_type = _create_job(client, agent_id=uuid4(), job_type="agent.run_command")
    missing_agent = _create_job(client, agent_id=uuid4(), job_type="agent.ping")

    assert unknown_type.status_code in {400, 404, 422}
    assert "rm -rf" not in unknown_type.text
    assert missing_agent.status_code == 404


def test_runtime_capabilities_job_is_accepted_with_empty_payload(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, _ = _create_agent(db_session)

    response = _create_job(
        client,
        agent_id=agent.id,
        job_type="runtime.capabilities.inspect",
        payload={},
    )

    assert response.status_code == 201
    assert response.json()["type"] == "runtime.capabilities.inspect"
    assert response.json()["payload"] == {}


def test_lifecycle_job_is_accepted_with_safe_payload(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, _ = _create_agent(db_session)
    deployment = create_pending_smoke_deployment(db_session, agent.id)
    mark_deployment_status(db_session, deployment.id, "stopped")

    response = _create_job(
        client,
        agent_id=agent.id,
        job_type="runtime.compose.start_deployment",
        payload={
            "deployment_id": str(deployment.id),
            "deployment_name": "forgebox-smoke-app",
            "runtime_deployment_id": "forgebox-smoke-app",
        },
    )

    assert response.status_code == 201
    assert response.json()["type"] == "runtime.compose.start_deployment"
    assert response.json()["deployment_id"] == str(deployment.id)


@pytest.mark.parametrize(
    ("job_type", "payload", "expected_fragment"),
    [
        ("runtime.compose.execute", {}, "Unsupported job type"),
        ("runtime.shell.exec", {}, "Unsupported job type"),
        ("runtime.compose.deploy_smoke_app", {"command": "docker run nginx"}, "command"),
        ("runtime.compose.deploy_smoke_app", {"compose_yaml": "services: {}"}, "compose_yaml"),
        ("runtime.compose.deploy_smoke_app", {"image": "nginx:latest"}, "image"),
        ("runtime.compose.deploy_smoke_app", {"ports": ["80:80"]}, "ports"),
        ("runtime.compose.deploy_smoke_app", {"volumes": ["/:/host"]}, "volumes"),
        ("runtime.compose.deploy_smoke_app", {"name": "smoke-app"}, "empty JSON object"),
        ("runtime.compose.start_deployment", {"command": "docker run nginx"}, "command"),
    ],
)
def test_runtime_job_creation_rejects_unknown_types_and_dangerous_payloads(
    client: TestClient,
    db_session: Session,
    job_type: str,
    payload: dict[str, object],
    expected_fragment: str,
) -> None:
    agent, _ = _create_agent(db_session)

    response = _create_job(
        client,
        agent_id=agent.id,
        job_type=job_type,
        payload=payload,
    )

    assert response.status_code == 400
    assert expected_fragment in response.json()["detail"]


def test_list_jobs_returns_newest_first_and_supports_filters(
    client: TestClient,
    db_session: Session,
) -> None:
    first_agent, _ = _create_agent(db_session, name="alpha-agent")
    second_agent, _ = _create_agent(db_session, name="beta-agent")

    first = _create_job(client, agent_id=first_agent.id, job_type="agent.ping")
    second = _create_job(client, agent_id=second_agent.id, job_type="agent.self_check")
    third = _create_job(client, agent_id=first_agent.id, job_type="agent.collect_metrics_once")

    all_jobs = client.get("/api/v1/jobs?limit=50")
    filtered = client.get(f"/api/v1/jobs?agent_id={first_agent.id}&limit=50")

    assert all_jobs.status_code == 200
    assert filtered.status_code == 200
    assert [job["id"] for job in all_jobs.json()] == [
        third.json()["id"],
        second.json()["id"],
        first.json()["id"],
    ]
    assert [job["id"] for job in filtered.json()] == [
        third.json()["id"],
        first.json()["id"],
    ]


def test_cancel_job_allows_only_queued_jobs(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, token = _create_agent(db_session)
    queued_job = _create_job(client, agent_id=agent.id, job_type="agent.ping").json()

    cancel_response = client.post(f"/api/v1/jobs/{queued_job['id']}/cancel")
    logs_response = client.get(f"/api/v1/jobs/{queued_job['id']}/logs")

    assert cancel_response.status_code == 200
    assert cancel_response.json()["status"] == "cancelled"
    assert logs_response.json()[-1]["message"] == "Job cancelled"

    running_job = _create_job(client, agent_id=agent.id, job_type="agent.self_check").json()
    poll_response = client.post(
        "/api/v1/agents/jobs/poll",
        json={"agent_id": str(agent.id), "agent_token": token},
    )
    assert poll_response.status_code == 200
    start_response = client.post(
        f"/api/v1/agents/jobs/{running_job['id']}/start",
        json={"agent_id": str(agent.id), "agent_token": token},
    )

    assert start_response.status_code == 200
    conflict_response = client.post(f"/api/v1/jobs/{running_job['id']}/cancel")
    assert conflict_response.status_code == 409


def test_poll_returns_oldest_queued_job_for_the_authenticated_agent_only(
    client: TestClient,
    db_session: Session,
) -> None:
    first_agent, first_token = _create_agent(db_session, name="alpha-agent")
    second_agent, _ = _create_agent(db_session, name="beta-agent")
    cancelled_job = _create_job(client, agent_id=first_agent.id, job_type="agent.ping").json()
    _create_job(client, agent_id=second_agent.id, job_type="agent.ping")
    target_job = _create_job(client, agent_id=first_agent.id, job_type="agent.self_check").json()

    client.post(f"/api/v1/jobs/{cancelled_job['id']}/cancel")

    no_job_response = client.post(
        "/api/v1/agents/jobs/poll",
        json={"agent_id": str(second_agent.id), "agent_token": "fb_agent_wrong"},
    )
    assert no_job_response.status_code in {401, 403}
    assert "fb_agent_wrong" not in no_job_response.text

    poll_response = client.post(
        "/api/v1/agents/jobs/poll",
        json={"agent_id": str(first_agent.id), "agent_token": first_token},
    )

    assert poll_response.status_code == 200
    assert poll_response.json()["job"]["id"] == target_job["id"]
    detail_response = client.get(f"/api/v1/jobs/{target_job['id']}")
    assert detail_response.json()["status"] == "dispatched"
    assert detail_response.json()["dispatched_at"] is not None


def test_poll_returns_null_when_no_jobs_exist(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, token = _create_agent(db_session)

    response = client.post(
        "/api/v1/agents/jobs/poll",
        json={"agent_id": str(agent.id), "agent_token": token},
    )

    assert response.status_code == 200
    assert response.json() == {"job": None}


def test_agent_can_start_log_and_complete_job(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, token = _create_agent(db_session)
    job = _create_job(client, agent_id=agent.id, job_type="agent.ping").json()
    client.post(
        "/api/v1/agents/jobs/poll",
        json={"agent_id": str(agent.id), "agent_token": token},
    )

    start_response = client.post(
        f"/api/v1/agents/jobs/{job['id']}/start",
        json={"agent_id": str(agent.id), "agent_token": token},
    )
    log_response = client.post(
        f"/api/v1/agents/jobs/{job['id']}/log",
        json={
            "agent_id": str(agent.id),
            "agent_token": token,
            "level": "info",
            "message": f"{'x' * 2050} {token}",
        },
    )
    complete_response = client.post(
        f"/api/v1/agents/jobs/{job['id']}/complete",
        json={
            "agent_id": str(agent.id),
            "agent_token": token,
            "result": {"message": "pong"},
        },
    )

    assert start_response.status_code == 200
    assert start_response.json()["status"] == "running"
    assert start_response.json()["started_at"] is not None
    assert log_response.status_code == 201
    assert len(log_response.json()["message"]) <= 2000
    assert token not in log_response.json()["message"]
    assert complete_response.status_code == 200
    assert complete_response.json()["status"] == "succeeded"
    assert complete_response.json()["result"] == {"message": "pong"}
    assert complete_response.json()["completed_at"] is not None


def test_job_detail_redacts_sensitive_result_keys_and_values(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, token = _create_agent(db_session)
    job = _create_job(client, agent_id=agent.id, job_type="agent.ping").json()
    client.post(
        "/api/v1/agents/jobs/poll",
        json={"agent_id": str(agent.id), "agent_token": token},
    )
    client.post(
        f"/api/v1/agents/jobs/{job['id']}/start",
        json={"agent_id": str(agent.id), "agent_token": token},
    )

    complete_response = client.post(
        f"/api/v1/agents/jobs/{job['id']}/complete",
        json={
            "agent_id": str(agent.id),
            "agent_token": token,
            "result": {
                "message": "completed with fb_agent_result_secret",
                "agent_token": "fb_agent_registered_secret",
                "nested": {
                    "token_hash": "deadbeef",
                    "password": "fb_join_nested_secret",
                    "plain": "ok",
                },
            },
        },
    )
    detail_response = client.get(f"/api/v1/jobs/{job['id']}")

    assert complete_response.status_code == 200
    assert detail_response.status_code == 200
    assert detail_response.json()["result"]["message"] == "completed with [redacted-token]"
    assert "ok" in detail_response.text
    assert "[redacted-key" in detail_response.text
    assert "fb_agent_registered_secret" not in detail_response.text
    assert "fb_join_nested_secret" not in detail_response.text
    assert "agent_token" not in detail_response.text
    assert "token_hash" not in detail_response.text
    assert "password" not in detail_response.text


def test_agent_can_fail_or_reject_job_and_cannot_touch_other_agents_jobs(
    client: TestClient,
    db_session: Session,
) -> None:
    first_agent, first_token = _create_agent(db_session, name="first-agent")
    second_agent, second_token = _create_agent(db_session, name="second-agent")
    failed_job = _create_job(client, agent_id=first_agent.id, job_type="agent.collect_metrics_once").json()
    rejected_job = _create_job(client, agent_id=first_agent.id, job_type="agent.self_check").json()

    client.post(
        "/api/v1/agents/jobs/poll",
        json={"agent_id": str(first_agent.id), "agent_token": first_token},
    )
    fail_response = client.post(
        f"/api/v1/agents/jobs/{failed_job['id']}/fail",
        json={
            "agent_id": str(first_agent.id),
            "agent_token": first_token,
            "error_message": "metrics collector unavailable",
        },
    )
    client.post(
        "/api/v1/agents/jobs/poll",
        json={"agent_id": str(first_agent.id), "agent_token": first_token},
    )
    reject_response = client.post(
        f"/api/v1/agents/jobs/{rejected_job['id']}/reject",
        json={
            "agent_id": str(first_agent.id),
            "agent_token": first_token,
            "reason": "unsupported job type",
        },
    )
    forbidden_response = client.post(
        f"/api/v1/agents/jobs/{failed_job['id']}/start",
        json={"agent_id": str(second_agent.id), "agent_token": second_token},
    )

    assert fail_response.status_code == 200
    assert fail_response.json()["status"] == "failed"
    assert fail_response.json()["error_message"] == "metrics collector unavailable"
    assert reject_response.status_code == 200
    assert reject_response.json()["status"] == "rejected"
    assert reject_response.json()["error_message"] == "unsupported job type"
    assert forbidden_response.status_code in {403, 404}


def test_invalid_state_transitions_return_conflict(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, token = _create_agent(db_session)
    job = _create_job(client, agent_id=agent.id, job_type="agent.ping").json()

    start_before_dispatch = client.post(
        f"/api/v1/agents/jobs/{job['id']}/start",
        json={"agent_id": str(agent.id), "agent_token": token},
    )

    assert start_before_dispatch.status_code == 409
