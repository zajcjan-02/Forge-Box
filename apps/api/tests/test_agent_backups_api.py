from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.agent import Agent
from app.models.node import Node
from app.services.app_templates import create_template_deployment_job
from app.services.backups import create_backup_policy, create_manual_backup_run, get_backup_run_events
from app.services.jobs import mark_job_started, poll_next_job_for_agent
from app.services.token_utils import hash_token


def _create_agent(
    db_session: Session,
    *,
    name: str = "simulated-agent",
    status: str = "online",
) -> tuple[Agent, str]:
    now = datetime(2026, 5, 28, 10, 0, tzinfo=UTC)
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


def _create_backup_run_for_agent(
    db_session: Session,
    *,
    agent: Agent,
    deployment_name: str = "whoami-demo",
):
    deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name=deployment_name,
    )
    deployment.working_directory = f"/var/lib/forgebox-agent/runtime/compose/{deployment_name}"
    deployment.metadata_json = {
        **(deployment.metadata_json or {}),
        "named_volumes": [f"{deployment_name}-data"],
        "agent_token": "fb_agent_secret_value",
        "token_hash": "deadbeef",
    }
    db_session.commit()

    policy = create_backup_policy(
        db_session,
        deployment_id=deployment.id,
        name=f"{deployment_name}-backup",
        target_type="local_agent_filesystem",
        scopes=[
            "deployment_metadata",
            "deployment_compose_directory",
            "deployment_named_volumes",
        ],
    )
    return deployment, *create_manual_backup_run(db_session, policy_id=policy.id)


def _dispatch_job_by_id(db_session: Session, *, agent_id: UUID, agent_token: str, job_id: UUID) -> None:
    for _ in range(10):
        dispatched = poll_next_job_for_agent(db_session, agent_id=agent_id, agent_token=agent_token)
        assert dispatched is not None
        if dispatched.id == job_id:
            return
    raise AssertionError(f"Job {job_id} was not dispatched for agent {agent_id}.")


def test_agent_can_request_backup_context_for_own_run(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, token = _create_agent(db_session)
    deployment, backup_run, job = _create_backup_run_for_agent(db_session, agent=agent)

    response = client.post(
        f"/api/v1/agents/backup-runs/{backup_run.id}/context",
        json={
            "agent_id": str(agent.id),
            "agent_token": token,
            "job_id": str(job.id),
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["backup_run_id"] == str(backup_run.id)
    assert body["policy_id"] == str(backup_run.policy_id)
    assert body["job_id"] == str(job.id)
    assert body["deployment_id"] == str(deployment.id)
    assert body["deployment_name"] == deployment.name
    assert body["artifact_name"] == f"{deployment.name}-{backup_run.id}.tar.gz"
    assert body["compose_directory"] == f"/var/lib/forgebox-agent/runtime/compose/{deployment.name}"
    assert body["named_volumes"] == [{"name": f"{deployment.name}-data"}]
    assert body["scopes"] == [
        "deployment_metadata",
        "deployment_compose_directory",
        "deployment_named_volumes",
    ]
    assert "fb_agent_secret_value" not in response.text
    assert "token_hash" not in response.text
    assert "agent_token" not in response.text


def test_agent_cannot_access_another_agents_backup_context(
    client: TestClient,
    db_session: Session,
) -> None:
    owner, _ = _create_agent(db_session, name="owner-agent")
    intruder, intruder_token = _create_agent(db_session, name="intruder-agent")
    _, backup_run, job = _create_backup_run_for_agent(db_session, agent=owner, deployment_name="forbidden-demo")

    response = client.post(
        f"/api/v1/agents/backup-runs/{backup_run.id}/context",
        json={
            "agent_id": str(intruder.id),
            "agent_token": intruder_token,
            "job_id": str(job.id),
        },
    )

    assert response.status_code == 403


def test_agent_can_request_backup_context_for_verify_job(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, token = _create_agent(db_session, name="verify-context-agent")
    deployment, backup_run, job = _create_backup_run_for_agent(db_session, agent=agent, deployment_name="verify-context-demo")
    _dispatch_job_by_id(db_session, agent_id=agent.id, agent_token=token, job_id=job.id)
    mark_job_started(db_session, agent_id=agent.id, agent_token=token, job_id=job.id)
    complete_response = client.post(
        f"/api/v1/agents/backup-runs/{backup_run.id}/complete",
        json={
            "agent_id": str(agent.id),
            "agent_token": token,
            "job_id": str(job.id),
            "result": {
                "message": "Backup archive created for verify-context-demo",
                "artifact_name": f"{deployment.name}-{backup_run.id}.tar.gz",
                "artifact_path": f"/var/lib/forgebox-agent/backups/{deployment.name}/{backup_run.id}/{deployment.name}-{backup_run.id}.tar.gz",
                "size_bytes": 4096,
                "checksum_sha256": "a" * 64,
            },
        },
    )
    assert complete_response.status_code == 200

    verify_response = client.post(f"/api/v1/backup-runs/{backup_run.id}/verify")
    assert verify_response.status_code == 201
    verify_job_id = verify_response.json()["job"]["id"]

    context_response = client.post(
        f"/api/v1/agents/backup-runs/{backup_run.id}/context",
        json={
            "agent_id": str(agent.id),
            "agent_token": token,
            "job_id": verify_job_id,
        },
    )

    assert context_response.status_code == 200
    body = context_response.json()
    assert body["artifact_name"] == f"{deployment.name}-{backup_run.id}.tar.gz"
    assert body["artifact_path"] == f"/var/lib/forgebox-agent/backups/{deployment.name}/{backup_run.id}/{deployment.name}-{backup_run.id}.tar.gz"
    assert body["size_bytes"] == 4096
    assert body["checksum_sha256"] == "a" * 64
    assert body["compose_directory"] is None
    assert body["named_volumes"] == []


def test_complete_backup_run_endpoint_marks_job_and_run_succeeded(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, token = _create_agent(db_session)
    deployment, backup_run, job = _create_backup_run_for_agent(db_session, agent=agent, deployment_name="success-demo")
    _dispatch_job_by_id(db_session, agent_id=agent.id, agent_token=token, job_id=job.id)
    mark_job_started(db_session, agent_id=agent.id, agent_token=token, job_id=job.id)

    response = client.post(
        f"/api/v1/agents/backup-runs/{backup_run.id}/complete",
        json={
            "agent_id": str(agent.id),
            "agent_token": token,
            "job_id": str(job.id),
            "result": {
                "message": "Backup archive created for success-demo",
                "artifact_name": f"{deployment.name}-{backup_run.id}.tar.gz",
                "artifact_path": f"/var/lib/forgebox-agent/backups/{deployment.name}/{backup_run.id}/{deployment.name}-{backup_run.id}.tar.gz",
                "size_bytes": 8192,
                "checksum_sha256": "a" * 64,
            },
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == "succeeded"

    run_detail = client.get(f"/api/v1/backup-runs/{backup_run.id}")
    run_events = client.get(f"/api/v1/backup-runs/{backup_run.id}/events")

    assert run_detail.status_code == 200
    assert run_detail.json()["status"] == "succeeded"
    assert run_detail.json()["artifact_name"] == f"{deployment.name}-{backup_run.id}.tar.gz"
    assert run_detail.json()["size_bytes"] == 8192
    assert run_detail.json()["checksum_sha256"] == "a" * 64
    assert [event["event_type"] for event in run_events.json()][-2:] == [
        "runtime_reported",
        "status_changed",
    ]


def test_fail_backup_run_endpoint_marks_job_and_run_failed(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, token = _create_agent(db_session)
    _, backup_run, job = _create_backup_run_for_agent(db_session, agent=agent, deployment_name="failure-demo")
    _dispatch_job_by_id(db_session, agent_id=agent.id, agent_token=token, job_id=job.id)
    mark_job_started(db_session, agent_id=agent.id, agent_token=token, job_id=job.id)

    response = client.post(
        f"/api/v1/agents/backup-runs/{backup_run.id}/fail",
        json={
            "agent_id": str(agent.id),
            "agent_token": token,
            "job_id": str(job.id),
            "error_message": "fb_agent_secret backup failed",
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == "failed"

    run_detail = client.get(f"/api/v1/backup-runs/{backup_run.id}")
    events = get_backup_run_events(db_session, backup_run.id)

    assert run_detail.status_code == 200
    assert run_detail.json()["status"] == "failed"
    assert run_detail.json()["error_message"] == "[redacted-token] backup failed"
    assert any(event.event_type == "error" for event in events)
    assert "fb_agent_secret" not in run_detail.text
