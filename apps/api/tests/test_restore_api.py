from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.agent import Agent
from app.models.node import Node
from app.services.app_templates import create_template_deployment_job
from app.services.backups import create_backup_policy
from app.services.jobs import complete_job, fail_job, mark_job_started, poll_next_job_for_agent
from app.services.token_utils import hash_token


def _create_agent(
    db_session: Session,
    *,
    name: str = "simulated-agent",
    status: str = "online",
) -> tuple[Agent, str]:
    now = datetime(2026, 5, 30, 11, 0, tzinfo=UTC)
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


def _dispatch_job_by_id(db_session: Session, *, agent_id, agent_token: str, job_id: str) -> None:
    for _ in range(10):
        dispatched = poll_next_job_for_agent(db_session, agent_id=agent_id, agent_token=agent_token)
        assert dispatched is not None
        if str(dispatched.id) == job_id:
            return
    raise AssertionError(f"Job {job_id} was not dispatched for agent {agent_id}.")


def _create_policy_via_api(client: TestClient, deployment_id: str, *, name: str = "restore-source-policy") -> dict[str, str]:
    response = client.post(
        "/api/v1/backup-policies",
        json={
            "deployment_id": deployment_id,
            "name": name,
            "target_type": "local_agent_filesystem",
            "scopes": [
                "deployment_metadata",
                "deployment_compose_directory",
            ],
        },
    )
    assert response.status_code == 201
    return response.json()


def _mark_backup_run_succeeded_via_jobs(
    db_session: Session,
    *,
    agent: Agent,
    agent_token: str,
    backup_run_id: str,
    job_id: str,
    deployment_name: str,
    artifact_name: str,
) -> None:
    _dispatch_job_by_id(db_session, agent_id=agent.id, agent_token=agent_token, job_id=job_id)
    mark_job_started(db_session, agent_id=agent.id, agent_token=agent_token, job_id=UUID(job_id))
    complete_job(
        db_session,
        agent_id=agent.id,
        agent_token=agent_token,
        job_id=UUID(job_id),
        result={
            "message": "Backup archive created.",
            "artifact_name": artifact_name,
            "artifact_path": f"/var/lib/forgebox-agent/backups/{deployment_name}/{backup_run_id}/{artifact_name}",
            "size_bytes": 4096,
            "checksum_sha256": "a" * 64,
        },
    )


def _mark_backup_run_verified_via_jobs(
    client: TestClient,
    db_session: Session,
    *,
    agent: Agent,
    agent_token: str,
    backup_run_id: str,
    artifact_name: str,
    deployment_name: str,
) -> None:
    verify_response = client.post(f"/api/v1/backup-runs/{backup_run_id}/verify", json={})
    assert verify_response.status_code == 201
    verify_job_id = verify_response.json()["job"]["id"]
    _dispatch_job_by_id(db_session, agent_id=agent.id, agent_token=agent_token, job_id=verify_job_id)
    mark_job_started(db_session, agent_id=agent.id, agent_token=agent_token, job_id=UUID(verify_job_id))
    complete_job(
        db_session,
        agent_id=agent.id,
        agent_token=agent_token,
        job_id=UUID(verify_job_id),
        result={
            "success": True,
            "message": "Backup artifact verified.",
            "status": "verified",
            "target_type": "local_agent_filesystem",
            "scopes": ["deployment_metadata", "deployment_compose_directory"],
            "artifact_name": artifact_name,
            "verified": True,
            "details": {
                "artifact_path": f"/var/lib/forgebox-agent/backups/{deployment_name}/{backup_run_id}/{artifact_name}",
                "size_bytes": 4096,
                "checksum_sha256": "a" * 64,
            },
        },
    )


def test_restore_run_endpoints_create_list_detail_and_events_work(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, token = _create_agent(db_session)
    deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name="restore-api-demo",
    )
    policy = _create_policy_via_api(client, str(deployment.id), name="restore-api-policy")
    create_backup_response = client.post(f"/api/v1/backup-policies/{policy['id']}/runs")
    backup_run_id = create_backup_response.json()["backup_run"]["id"]
    backup_job_id = create_backup_response.json()["job"]["id"]
    artifact_name = create_backup_response.json()["backup_run"]["artifact_name"]
    _mark_backup_run_succeeded_via_jobs(
        db_session,
        agent=agent,
        agent_token=token,
        backup_run_id=backup_run_id,
        job_id=backup_job_id,
        deployment_name=deployment.name,
        artifact_name=artifact_name,
    )

    create_response = client.post(
        f"/api/v1/backup-runs/{backup_run_id}/restore-as-new",
        json={
            "target_agent_id": str(agent.id),
            "new_deployment_name": "restore-api-target",
        },
    )
    restore_run_id = create_response.json()["restore_run"]["id"]
    list_response = client.get(
        f"/api/v1/restore-runs?backup_run_id={backup_run_id}&status=queued&limit=50"
    )
    detail_response = client.get(f"/api/v1/restore-runs/{restore_run_id}")
    events_response = client.get(f"/api/v1/restore-runs/{restore_run_id}/events")

    assert create_response.status_code == 201
    assert create_response.json()["restore_run"]["backup_run_id"] == backup_run_id
    assert create_response.json()["restore_run"]["target_agent_id"] == str(agent.id)
    assert create_response.json()["restore_run"]["target_node_id"] == str(agent.node_id)
    assert create_response.json()["restore_run"]["mode"] == "restore_as_new_deployment"
    assert create_response.json()["restore_run"]["status"] == "queued"
    assert create_response.json()["job"]["type"] == "restore.deployment.create_new"
    assert create_response.json()["job"]["payload"] == {
        "restore_run_id": restore_run_id,
        "backup_run_id": backup_run_id,
        "new_deployment_name": "restore-api-target",
    }
    assert list_response.status_code == 200
    assert detail_response.status_code == 200
    assert events_response.status_code == 200
    assert list_response.json()[0]["id"] == restore_run_id
    assert detail_response.json()["id"] == restore_run_id
    assert [event["event_type"] for event in events_response.json()] == ["created", "job_created"]
    assert "token_hash" not in create_response.text


def test_post_restore_runs_accepts_verified_backup(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, token = _create_agent(db_session, name="restore-generic-agent")
    deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name="restore-generic-demo",
    )
    policy = _create_policy_via_api(client, str(deployment.id), name="restore-generic-policy")
    create_backup_response = client.post(f"/api/v1/backup-policies/{policy['id']}/runs")
    backup_run_id = create_backup_response.json()["backup_run"]["id"]
    backup_job_id = create_backup_response.json()["job"]["id"]
    artifact_name = create_backup_response.json()["backup_run"]["artifact_name"]
    _mark_backup_run_succeeded_via_jobs(
        db_session,
        agent=agent,
        agent_token=token,
        backup_run_id=backup_run_id,
        job_id=backup_job_id,
        deployment_name=deployment.name,
        artifact_name=artifact_name,
    )
    _mark_backup_run_verified_via_jobs(
        client,
        db_session,
        agent=agent,
        agent_token=token,
        backup_run_id=backup_run_id,
        artifact_name=artifact_name,
        deployment_name=deployment.name,
    )

    response = client.post(
        "/api/v1/restore-runs",
        json={
            "backup_run_id": backup_run_id,
            "target_agent_id": str(agent.id),
            "new_deployment_name": "restore-generic-target",
            "mode": "restore_as_new_deployment",
        },
    )

    assert response.status_code == 201
    assert response.json()["restore_run"]["backup_run_id"] == backup_run_id
    assert response.json()["restore_run"]["new_deployment_name"] == "restore-generic-target"
    assert response.json()["job"]["type"] == "restore.deployment.create_new"


def test_restore_run_endpoints_reject_invalid_requests(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, token = _create_agent(db_session, name="restore-invalid-agent")
    deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name="restore-invalid-demo",
    )
    policy = _create_policy_via_api(client, str(deployment.id), name="restore-invalid-policy")
    create_backup_response = client.post(f"/api/v1/backup-policies/{policy['id']}/runs")
    backup_run_id = create_backup_response.json()["backup_run"]["id"]
    backup_job_id = create_backup_response.json()["job"]["id"]
    artifact_name = create_backup_response.json()["backup_run"]["artifact_name"]
    _mark_backup_run_succeeded_via_jobs(
        db_session,
        agent=agent,
        agent_token=token,
        backup_run_id=backup_run_id,
        job_id=backup_job_id,
        deployment_name=deployment.name,
        artifact_name=artifact_name,
    )

    bad_mode_response = client.post(
        "/api/v1/restore-runs",
        json={
            "backup_run_id": backup_run_id,
            "target_agent_id": str(agent.id),
            "new_deployment_name": "restore-invalid-target",
            "mode": "restore_over_existing_deployment",
        },
    )
    unsafe_name_response = client.post(
        "/api/v1/restore-runs",
        json={
            "backup_run_id": backup_run_id,
            "target_agent_id": str(agent.id),
            "new_deployment_name": "../bad",
            "mode": "restore_as_new_deployment",
        },
    )
    unknown_agent_response = client.post(
        f"/api/v1/backup-runs/{backup_run_id}/restore-as-new",
        json={
            "target_agent_id": str(uuid4()),
            "new_deployment_name": "restore-invalid-target",
        },
    )
    missing_backup_response = client.post(
        f"/api/v1/backup-runs/{uuid4()}/restore-as-new",
        json={
            "target_agent_id": str(agent.id),
            "new_deployment_name": "restore-invalid-target",
        },
    )

    assert bad_mode_response.status_code == 400
    assert unsafe_name_response.status_code == 400
    assert unknown_agent_response.status_code == 404
    assert missing_backup_response.status_code == 404


def test_restore_run_creation_rejects_duplicate_name_and_failed_backup(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, token = _create_agent(db_session, name="restore-conflict-agent")
    first_deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name="restore-conflict-source",
    )
    create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name="restore-conflict-target",
    )
    policy = _create_policy_via_api(client, str(first_deployment.id), name="restore-conflict-policy")
    create_backup_response = client.post(f"/api/v1/backup-policies/{policy['id']}/runs")
    backup_run_id = create_backup_response.json()["backup_run"]["id"]
    backup_job_id = create_backup_response.json()["job"]["id"]
    artifact_name = create_backup_response.json()["backup_run"]["artifact_name"]

    _dispatch_job_by_id(db_session, agent_id=agent.id, agent_token=token, job_id=backup_job_id)
    mark_job_started(db_session, agent_id=agent.id, agent_token=token, job_id=UUID(backup_job_id))
    fail_job(
        db_session,
        agent_id=agent.id,
        agent_token=token,
        job_id=UUID(backup_job_id),
        error_message="backup failed",
    )

    failed_backup_response = client.post(
        f"/api/v1/backup-runs/{backup_run_id}/restore-as-new",
        json={
            "target_agent_id": str(agent.id),
            "new_deployment_name": "restore-conflict-new",
        },
    )

    second_deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name="restore-duplicate-source",
    )
    second_policy = _create_policy_via_api(client, str(second_deployment.id), name="restore-duplicate-policy")
    second_backup_response = client.post(f"/api/v1/backup-policies/{second_policy['id']}/runs")
    second_backup_run_id = second_backup_response.json()["backup_run"]["id"]
    second_backup_job_id = second_backup_response.json()["job"]["id"]
    second_artifact_name = second_backup_response.json()["backup_run"]["artifact_name"]
    _mark_backup_run_succeeded_via_jobs(
        db_session,
        agent=agent,
        agent_token=token,
        backup_run_id=second_backup_run_id,
        job_id=second_backup_job_id,
        deployment_name=second_deployment.name,
        artifact_name=second_artifact_name,
    )

    duplicate_name_response = client.post(
        f"/api/v1/backup-runs/{second_backup_run_id}/restore-as-new",
        json={
            "target_agent_id": str(agent.id),
            "new_deployment_name": "restore-conflict-target",
        },
    )

    assert failed_backup_response.status_code == 400
    assert duplicate_name_response.status_code == 409
    assert artifact_name is not None


def test_restore_run_detail_and_events_redact_secret_like_values(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, token = _create_agent(db_session, name="restore-redaction-agent")
    deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name="restore-redaction-demo",
    )
    policy = _create_policy_via_api(client, str(deployment.id), name="restore-redaction-policy")
    create_backup_response = client.post(f"/api/v1/backup-policies/{policy['id']}/runs")
    backup_run_id = create_backup_response.json()["backup_run"]["id"]
    backup_job_id = create_backup_response.json()["job"]["id"]
    artifact_name = create_backup_response.json()["backup_run"]["artifact_name"]
    _mark_backup_run_succeeded_via_jobs(
        db_session,
        agent=agent,
        agent_token=token,
        backup_run_id=backup_run_id,
        job_id=backup_job_id,
        deployment_name=deployment.name,
        artifact_name=artifact_name,
    )
    create_restore_response = client.post(
        f"/api/v1/backup-runs/{backup_run_id}/restore-as-new",
        json={
            "target_agent_id": str(agent.id),
            "new_deployment_name": "restore-redaction-target",
        },
    )
    restore_run_id = create_restore_response.json()["restore_run"]["id"]
    restore_job_id = create_restore_response.json()["job"]["id"]

    _dispatch_job_by_id(db_session, agent_id=agent.id, agent_token=token, job_id=restore_job_id)
    mark_job_started(db_session, agent_id=agent.id, agent_token=token, job_id=UUID(restore_job_id))
    fail_job(
        db_session,
        agent_id=agent.id,
        agent_token=token,
        job_id=UUID(restore_job_id),
        error_message="fb_agent_secret restore failed",
    )

    detail_response = client.get(f"/api/v1/restore-runs/{restore_run_id}")
    events_response = client.get(f"/api/v1/restore-runs/{restore_run_id}/events")

    assert detail_response.status_code == 200
    assert events_response.status_code == 200
    assert detail_response.json()["status"] == "failed"
    assert detail_response.json()["error_message"] == "[redacted-token] restore failed"
    assert "fb_agent_secret" not in detail_response.text
    assert "fb_agent_secret" not in events_response.text
    assert "token_hash" not in detail_response.text
