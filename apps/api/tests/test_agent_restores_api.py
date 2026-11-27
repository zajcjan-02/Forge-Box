from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.agent import Agent
from app.models.deployment import Deployment
from app.models.node import Node
from app.services.app_templates import create_template_deployment_job
from app.services.backups import create_backup_policy, create_manual_backup_run
from app.services.jobs import complete_job, fail_job, mark_job_started, poll_next_job_for_agent
from app.services.restores import create_restore_run_from_backup_as_new, get_restore_run_events
from app.services.token_utils import hash_token


def _create_agent(
    db_session: Session,
    *,
    name: str = "simulated-agent",
    status: str = "online",
) -> tuple[Agent, str]:
    now = datetime(2026, 5, 30, 18, 0, tzinfo=UTC)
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


def _dispatch_job_by_id(db_session: Session, *, agent_id: UUID, agent_token: str, job_id: UUID) -> None:
    for _ in range(10):
        dispatched = poll_next_job_for_agent(db_session, agent_id=agent_id, agent_token=agent_token)
        assert dispatched is not None
        if dispatched.id == job_id:
            return
    raise AssertionError(f"Job {job_id} was not dispatched for agent {agent_id}.")


def _create_restore_run_for_agent(
    db_session: Session,
    *,
    agent: Agent,
    agent_token: str,
    source_deployment_name: str = "whoami-demo",
    restore_deployment_name: str = "whoami-restored",
):
    deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name=source_deployment_name,
    )
    deployment.working_directory = f"/var/lib/forgebox-agent/runtime/compose/{source_deployment_name}"
    deployment.metadata_json = {
        **(deployment.metadata_json or {}),
        "named_volumes": [f"{source_deployment_name}-data"],
        "agent_token": "fb_agent_secret_value",
        "token_hash": "deadbeef",
    }
    db_session.commit()

    policy = create_backup_policy(
        db_session,
        deployment_id=deployment.id,
        name=f"{source_deployment_name}-policy",
        target_type="local_agent_filesystem",
        scopes=["deployment_metadata", "deployment_compose_directory", "deployment_named_volumes"],
    )
    backup_run, backup_job = create_manual_backup_run(db_session, policy_id=policy.id)
    _dispatch_job_by_id(db_session, agent_id=agent.id, agent_token=agent_token, job_id=backup_job.id)
    mark_job_started(db_session, agent_id=agent.id, agent_token=agent_token, job_id=backup_job.id)
    complete_job(
        db_session,
        agent_id=agent.id,
        agent_token=agent_token,
        job_id=backup_job.id,
        result={
            "message": "Backup archive created.",
            "artifact_name": backup_run.artifact_name,
            "artifact_path": f"/var/lib/forgebox-agent/backups/{deployment.name}/{backup_run.id}/{backup_run.artifact_name}",
            "size_bytes": 4096,
            "checksum_sha256": "a" * 64,
        },
    )

    restore_run, restore_job = create_restore_run_from_backup_as_new(
        db_session,
        backup_run_id=backup_run.id,
        target_agent_id=agent.id,
        new_deployment_name=restore_deployment_name,
    )
    return deployment, backup_run, restore_run, restore_job


def test_agent_can_request_restore_context_for_own_run(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, token = _create_agent(db_session)
    deployment, backup_run, restore_run, restore_job = _create_restore_run_for_agent(
        db_session,
        agent=agent,
        agent_token=token,
    )

    response = client.post(
        f"/api/v1/agents/restore-runs/{restore_run.id}/context",
        json={
            "agent_id": str(agent.id),
            "agent_token": token,
            "job_id": str(restore_job.id),
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["restore_run_id"] == str(restore_run.id)
    assert body["backup_run_id"] == str(backup_run.id)
    assert body["job_id"] == str(restore_job.id)
    assert body["source_deployment_id"] == str(deployment.id)
    assert body["source_deployment_name"] == deployment.name
    assert body["new_deployment_name"] == "whoami-restored"
    assert body["artifact_name"] == backup_run.artifact_name
    assert body["artifact_path"] == f"/var/lib/forgebox-agent/backups/{deployment.name}/{backup_run.id}/{backup_run.artifact_name}"
    assert body["restore_mode"] == "restore_as_new_deployment"
    assert "fb_agent_secret_value" not in response.text
    assert "token_hash" not in response.text
    assert "agent_token" not in response.text


def test_agent_cannot_access_another_agents_restore_context(
    client: TestClient,
    db_session: Session,
) -> None:
    owner, owner_token = _create_agent(db_session, name="owner-agent")
    intruder, intruder_token = _create_agent(db_session, name="intruder-agent")
    _, _, restore_run, restore_job = _create_restore_run_for_agent(
        db_session,
        agent=owner,
        agent_token=owner_token,
        source_deployment_name="forbidden-source",
        restore_deployment_name="forbidden-restore",
    )

    response = client.post(
        f"/api/v1/agents/restore-runs/{restore_run.id}/context",
        json={
            "agent_id": str(intruder.id),
            "agent_token": intruder_token,
            "job_id": str(restore_job.id),
        },
    )

    assert response.status_code == 403


def test_start_restore_run_endpoint_marks_restore_run_running(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, token = _create_agent(db_session, name="start-agent")
    _, _, restore_run, restore_job = _create_restore_run_for_agent(
        db_session,
        agent=agent,
        agent_token=token,
        source_deployment_name="start-source",
        restore_deployment_name="start-restore",
    )
    _dispatch_job_by_id(db_session, agent_id=agent.id, agent_token=token, job_id=restore_job.id)

    response = client.post(
        f"/api/v1/agents/restore-runs/{restore_run.id}/start",
        json={
            "agent_id": str(agent.id),
            "agent_token": token,
            "job_id": str(restore_job.id),
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == "running"


def test_start_restore_run_endpoint_rejects_terminal_transition(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, token = _create_agent(db_session, name="terminal-start-agent")
    _, _, restore_run, restore_job = _create_restore_run_for_agent(
        db_session,
        agent=agent,
        agent_token=token,
        source_deployment_name="terminal-start-source",
        restore_deployment_name="terminal-start-restore",
    )
    _dispatch_job_by_id(db_session, agent_id=agent.id, agent_token=token, job_id=restore_job.id)
    mark_job_started(db_session, agent_id=agent.id, agent_token=token, job_id=restore_job.id)
    fail_job(
        db_session,
        agent_id=agent.id,
        agent_token=token,
        job_id=restore_job.id,
        error_message="restore failed before restart",
    )

    response = client.post(
        f"/api/v1/agents/restore-runs/{restore_run.id}/start",
        json={
            "agent_id": str(agent.id),
            "agent_token": token,
            "job_id": str(restore_job.id),
        },
    )

    assert response.status_code == 400


def test_complete_restore_run_endpoint_marks_job_and_run_succeeded_and_sets_target_deployment(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, token = _create_agent(db_session, name="complete-agent")
    _, backup_run, restore_run, restore_job = _create_restore_run_for_agent(
        db_session,
        agent=agent,
        agent_token=token,
        source_deployment_name="complete-source",
        restore_deployment_name="complete-restore",
    )
    _dispatch_job_by_id(db_session, agent_id=agent.id, agent_token=token, job_id=restore_job.id)
    mark_job_started(db_session, agent_id=agent.id, agent_token=token, job_id=restore_job.id)

    response = client.post(
        f"/api/v1/agents/restore-runs/{restore_run.id}/complete",
        json={
            "agent_id": str(agent.id),
            "agent_token": token,
            "job_id": str(restore_job.id),
            "result": {
                "message": "Restored deployment created.",
                "runtime": "docker_compose",
                "target_deployment_status": "running",
                "template_id": "whoami",
                "runtime_deployment_id": "complete-restore",
                "working_directory": "/var/lib/forgebox-agent/runtime/compose/complete-restore",
                "ports": [{"name": "http", "url": "http://localhost:18081"}],
                "services": [{"name": "whoami", "state": "running"}],
                "named_volumes": [],
                "volume_restore_status": "skipped",
                "volume_restore_message": "Volume restore is not implemented in Stage 12C.",
            },
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == "succeeded"

    restore_detail = client.get(f"/api/v1/restore-runs/{restore_run.id}")
    restore_events = client.get(f"/api/v1/restore-runs/{restore_run.id}/events")

    assert restore_detail.status_code == 200
    assert restore_detail.json()["status"] == "succeeded"
    assert restore_detail.json()["target_deployment_id"] is not None
    assert [event["event_type"] for event in restore_events.json()][-2:] == [
        "runtime_reported",
        "status_changed",
    ]

    target_deployment = db_session.scalar(
        select(Deployment).where(Deployment.id == UUID(restore_detail.json()["target_deployment_id"]))
    )
    assert target_deployment is not None
    assert target_deployment.name == "complete-restore"
    assert target_deployment.status == "running"
    assert target_deployment.runtime == "docker_compose"
    assert target_deployment.runtime_deployment_id == "complete-restore"
    assert target_deployment.working_directory == "/var/lib/forgebox-agent/runtime/compose/complete-restore"
    assert target_deployment.metadata_json["template_id"] == "whoami"
    assert target_deployment.metadata_json["restored_from_backup_run_id"] == str(backup_run.id)


def test_complete_restore_run_endpoint_does_not_create_target_deployment_when_job_not_started(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, token = _create_agent(db_session, name="queued-complete-agent")
    _, _, restore_run, restore_job = _create_restore_run_for_agent(
        db_session,
        agent=agent,
        agent_token=token,
        source_deployment_name="queued-complete-source",
        restore_deployment_name="queued-complete-restore",
    )

    response = client.post(
        f"/api/v1/agents/restore-runs/{restore_run.id}/complete",
        json={
            "agent_id": str(agent.id),
            "agent_token": token,
            "job_id": str(restore_job.id),
            "result": {
                "message": "Restored deployment created.",
                "runtime": "docker_compose",
                "target_deployment_status": "running",
                "template_id": "whoami",
                "runtime_deployment_id": "queued-complete-restore",
                "working_directory": "/var/lib/forgebox-agent/runtime/compose/queued-complete-restore",
                "ports": [],
                "services": [],
                "named_volumes": [],
                "volume_restore_status": "skipped",
            },
        },
    )

    assert response.status_code == 409

    restore_detail = client.get(f"/api/v1/restore-runs/{restore_run.id}")
    assert restore_detail.status_code == 200
    assert restore_detail.json()["target_deployment_id"] is None

    existing_target = db_session.scalar(
        select(Deployment).where(
            Deployment.agent_id == agent.id,
            Deployment.name == "queued-complete-restore",
        )
    )
    assert existing_target is None


def test_complete_restore_run_endpoint_rejects_unsafe_result_and_creates_no_deployment(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, token = _create_agent(db_session, name="unsafe-result-agent")
    _, _, restore_run, restore_job = _create_restore_run_for_agent(
        db_session,
        agent=agent,
        agent_token=token,
        source_deployment_name="unsafe-source",
        restore_deployment_name="unsafe-restore",
    )
    _dispatch_job_by_id(db_session, agent_id=agent.id, agent_token=token, job_id=restore_job.id)
    mark_job_started(db_session, agent_id=agent.id, agent_token=token, job_id=restore_job.id)

    response = client.post(
        f"/api/v1/agents/restore-runs/{restore_run.id}/complete",
        json={
            "agent_id": str(agent.id),
            "agent_token": token,
            "job_id": str(restore_job.id),
            "result": {
                "message": "Restored deployment created.",
                "runtime": "docker_compose",
                "target_deployment_status": "running",
                "template_id": "missing-template",
                "runtime_deployment_id": "unsafe-restore",
                "working_directory": "/var/lib/forgebox-agent/runtime/compose/unsafe-restore",
                "ports": [],
                "services": [],
                "named_volumes": [],
                "volume_restore_status": "skipped",
            },
        },
    )

    assert response.status_code == 400

    restore_detail = client.get(f"/api/v1/restore-runs/{restore_run.id}")
    assert restore_detail.status_code == 200
    assert restore_detail.json()["target_deployment_id"] is None

    existing_target = db_session.scalar(
        select(Deployment).where(
            Deployment.agent_id == agent.id,
            Deployment.name == "unsafe-restore",
        )
    )
    assert existing_target is None


def test_complete_restore_run_endpoint_rejects_malformed_working_directory_and_creates_no_deployment(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, token = _create_agent(db_session, name="malformed-result-agent")
    _, _, restore_run, restore_job = _create_restore_run_for_agent(
        db_session,
        agent=agent,
        agent_token=token,
        source_deployment_name="malformed-source",
        restore_deployment_name="malformed-restore",
    )
    _dispatch_job_by_id(db_session, agent_id=agent.id, agent_token=token, job_id=restore_job.id)
    mark_job_started(db_session, agent_id=agent.id, agent_token=token, job_id=restore_job.id)

    response = client.post(
        f"/api/v1/agents/restore-runs/{restore_run.id}/complete",
        json={
            "agent_id": str(agent.id),
            "agent_token": token,
            "job_id": str(restore_job.id),
            "result": {
                "message": "Restored deployment created.",
                "runtime": "docker_compose",
                "target_deployment_status": "running",
                "template_id": "whoami",
                "runtime_deployment_id": "malformed-restore",
                "working_directory": "/tmp/not-allowed",
                "ports": [],
                "services": [],
                "named_volumes": [],
                "volume_restore_status": "skipped",
            },
        },
    )

    assert response.status_code == 400

    restore_detail = client.get(f"/api/v1/restore-runs/{restore_run.id}")
    assert restore_detail.status_code == 200
    assert restore_detail.json()["target_deployment_id"] is None

    existing_target = db_session.scalar(
        select(Deployment).where(
            Deployment.agent_id == agent.id,
            Deployment.name == "malformed-restore",
        )
    )
    assert existing_target is None


def test_restore_success_events_do_not_expose_tokens(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, token = _create_agent(db_session, name="redacted-success-agent")
    _, _, restore_run, restore_job = _create_restore_run_for_agent(
        db_session,
        agent=agent,
        agent_token=token,
        source_deployment_name="redacted-success-source",
        restore_deployment_name="redacted-success-restore",
    )
    _dispatch_job_by_id(db_session, agent_id=agent.id, agent_token=token, job_id=restore_job.id)
    mark_job_started(db_session, agent_id=agent.id, agent_token=token, job_id=restore_job.id)

    response = client.post(
        f"/api/v1/agents/restore-runs/{restore_run.id}/complete",
        json={
            "agent_id": str(agent.id),
            "agent_token": token,
            "job_id": str(restore_job.id),
            "result": {
                "message": "fb_agent_secret restored deployment created.",
                "runtime": "docker_compose",
                "target_deployment_status": "running",
                "template_id": "whoami",
                "runtime_deployment_id": "redacted-success-restore",
                "working_directory": "/var/lib/forgebox-agent/runtime/compose/redacted-success-restore",
                "ports": [],
                "services": [],
                "named_volumes": [],
                "volume_restore_status": "skipped",
            },
        },
    )

    assert response.status_code == 200

    restore_events = client.get(f"/api/v1/restore-runs/{restore_run.id}/events")
    assert restore_events.status_code == 200
    assert any(
        event["event_type"] == "runtime_reported"
        and event["message"] == "[redacted-token] restored deployment created."
        for event in restore_events.json()
    )
    assert "fb_agent_secret" not in restore_events.text


def test_fail_restore_run_endpoint_marks_job_and_run_failed(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, token = _create_agent(db_session, name="fail-agent")
    _, _, restore_run, restore_job = _create_restore_run_for_agent(
        db_session,
        agent=agent,
        agent_token=token,
        source_deployment_name="fail-source",
        restore_deployment_name="fail-restore",
    )
    _dispatch_job_by_id(db_session, agent_id=agent.id, agent_token=token, job_id=restore_job.id)
    mark_job_started(db_session, agent_id=agent.id, agent_token=token, job_id=restore_job.id)

    response = client.post(
        f"/api/v1/agents/restore-runs/{restore_run.id}/fail",
        json={
            "agent_id": str(agent.id),
            "agent_token": token,
            "job_id": str(restore_job.id),
            "error_message": "fb_agent_secret restore failed",
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == "failed"

    restore_detail = client.get(f"/api/v1/restore-runs/{restore_run.id}")
    events = get_restore_run_events(db_session, restore_run.id)

    assert restore_detail.status_code == 200
    assert restore_detail.json()["status"] == "failed"
    assert restore_detail.json()["error_message"] == "[redacted-token] restore failed"
    assert any(event.event_type == "error" for event in events)
    assert "fb_agent_secret" not in restore_detail.text
    existing_target = db_session.scalar(
        select(Deployment).where(
            Deployment.agent_id == agent.id,
            Deployment.name == "fail-restore",
        )
    )
    assert existing_target is None


def test_agent_cannot_complete_another_agents_restore_run(
    client: TestClient,
    db_session: Session,
) -> None:
    owner, owner_token = _create_agent(db_session, name="owner-complete-agent")
    intruder, intruder_token = _create_agent(db_session, name="intruder-complete-agent")
    _, _, restore_run, restore_job = _create_restore_run_for_agent(
        db_session,
        agent=owner,
        agent_token=owner_token,
        source_deployment_name="owner-source",
        restore_deployment_name="owner-restore",
    )
    _dispatch_job_by_id(db_session, agent_id=owner.id, agent_token=owner_token, job_id=restore_job.id)
    mark_job_started(db_session, agent_id=owner.id, agent_token=owner_token, job_id=restore_job.id)

    response = client.post(
        f"/api/v1/agents/restore-runs/{restore_run.id}/complete",
        json={
            "agent_id": str(intruder.id),
            "agent_token": intruder_token,
            "job_id": str(restore_job.id),
            "result": {
                "message": "Restored deployment created.",
                "runtime": "docker_compose",
                "target_deployment_status": "running",
                "template_id": "whoami",
                "runtime_deployment_id": "owner-restore",
                "working_directory": "/var/lib/forgebox-agent/runtime/compose/owner-restore",
                "ports": [],
                "services": [],
                "named_volumes": [],
                "volume_restore_status": "skipped",
            },
        },
    )

    assert response.status_code == 403
