from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.agent import Agent
from app.models.node import Node
from app.services.app_templates import create_template_deployment_job
from app.services.backups import create_backup_policy
from app.services.deployments import mark_deployment_status
from app.services.jobs import complete_job, fail_job, mark_job_started, poll_next_job_for_agent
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


def _create_policy_via_api(client: TestClient, deployment_id: str, *, name: str = "whoami-manual") -> dict[str, str]:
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


def _dispatch_job_by_id(db_session: Session, *, agent_id, agent_token: str, job_id: str) -> None:
    for _ in range(10):
        dispatched = poll_next_job_for_agent(db_session, agent_id=agent_id, agent_token=agent_token)
        assert dispatched is not None
        if str(dispatched.id) == job_id:
            return
    raise AssertionError(f"Job {job_id} was not dispatched for agent {agent_id}.")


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
    complete_job_result = {
        "message": "Backup archive created.",
        "artifact_name": artifact_name,
        "artifact_path": f"/var/lib/forgebox-agent/backups/{deployment_name}/{backup_run_id}/{artifact_name}",
        "size_bytes": 4096,
        "checksum_sha256": "a" * 64,
    }
    complete_job(
        db_session,
        agent_id=agent.id,
        agent_token=agent_token,
        job_id=UUID(job_id),
        result=complete_job_result,
    )


def test_backup_policy_endpoints_create_list_detail_and_patch_work(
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

    create_response = client.post(
        "/api/v1/backup-policies",
        json={
            "deployment_id": str(deployment.id),
            "name": "whoami-manual",
            "target_type": "local_agent_filesystem",
            "scopes": [
                "deployment_metadata",
                "deployment_compose_directory",
                "deployment_named_volumes",
            ],
            "target_config": {"backup_root": "default"},
        },
    )
    policy_id = create_response.json()["id"]
    list_response = client.get("/api/v1/backup-policies?limit=50")
    detail_response = client.get(f"/api/v1/backup-policies/{policy_id}")
    patch_response = client.patch(
        f"/api/v1/backup-policies/{policy_id}",
        json={"enabled": False},
    )

    assert create_response.status_code == 201
    assert create_response.json()["deployment_id"] == str(deployment.id)
    assert create_response.json()["agent_id"] == str(agent.id)
    assert create_response.json()["node_id"] == str(agent.node_id)
    assert create_response.json()["target_config"] == {"backup_root": "default"}
    assert create_response.json()["scopes"] == [
        "deployment_metadata",
        "deployment_compose_directory",
        "deployment_named_volumes",
    ]
    assert list_response.status_code == 200
    assert detail_response.status_code == 200
    assert patch_response.status_code == 200
    assert list_response.json()[0]["id"] == policy_id
    assert detail_response.json()["id"] == policy_id
    assert patch_response.json()["enabled"] is False
    assert "token_hash" not in create_response.text
    assert "token_hash" not in detail_response.text


def test_missing_backup_policy_and_run_endpoints_return_404(client: TestClient) -> None:
    missing_id = uuid4()

    assert client.get(f"/api/v1/backup-policies/{missing_id}").status_code == 404
    assert client.patch(f"/api/v1/backup-policies/{missing_id}", json={"enabled": False}).status_code == 404
    assert client.post(f"/api/v1/backup-policies/{missing_id}/runs").status_code == 404
    assert client.get(f"/api/v1/backup-runs/{missing_id}").status_code == 404
    assert client.get(f"/api/v1/backup-runs/{missing_id}/events").status_code == 404


@pytest.mark.parametrize(
    "payload",
    [
        {
            "deployment_id": "not-a-uuid",
            "name": "invalid-policy",
            "target_type": "local_agent_filesystem",
            "scopes": ["deployment_metadata"],
        },
        {
            "deployment_id": str(uuid4()),
            "name": "invalid-policy",
            "target_type": "s3",
            "scopes": ["deployment_metadata"],
        },
        {
            "deployment_id": str(uuid4()),
            "name": "invalid-policy",
            "target_type": "local_agent_filesystem",
            "scopes": ["system_backup"],
        },
        {
            "deployment_id": str(uuid4()),
            "name": "invalid-policy",
            "target_type": "local_agent_filesystem",
            "scopes": ["deployment_metadata"],
            "target_config": {"path": "/etc"},
        },
    ],
)
def test_backup_policy_create_rejects_invalid_payloads(
    client: TestClient,
    payload: dict[str, object],
) -> None:
    response = client.post("/api/v1/backup-policies", json=payload)

    assert response.status_code == 400
    assert "detail" in response.json()
    assert "token_hash" not in response.text


def test_backup_policy_create_rejects_removed_deployment(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, _ = _create_agent(db_session)
    deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name="removed-demo",
    )
    mark_deployment_status(db_session, deployment.id, "removed")

    response = client.post(
        "/api/v1/backup-policies",
        json={
            "deployment_id": str(deployment.id),
            "name": "removed-manual",
            "target_type": "local_agent_filesystem",
            "scopes": ["deployment_metadata"],
        },
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Removed deployments cannot be used for backups."


def test_backup_run_endpoints_create_list_detail_and_events_work(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, _ = _create_agent(db_session)
    deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name="run-demo",
    )
    policy = _create_policy_via_api(client, str(deployment.id), name="run-policy")

    create_response = client.post(f"/api/v1/backup-policies/{policy['id']}/runs", json={})
    run_id = create_response.json()["backup_run"]["id"]
    list_response = client.get(f"/api/v1/backup-runs?policy_id={policy['id']}&status=queued&limit=50")
    detail_response = client.get(f"/api/v1/backup-runs/{run_id}")
    events_response = client.get(f"/api/v1/backup-runs/{run_id}/events")

    assert create_response.status_code == 201
    assert create_response.json()["backup_run"]["policy_id"] == policy["id"]
    assert create_response.json()["backup_run"]["job_id"] == create_response.json()["job"]["id"]
    assert create_response.json()["backup_run"]["status"] == "queued"
    assert create_response.json()["job"]["type"] == "backup.deployment.create"
    assert create_response.json()["job"]["payload"] == {
        "backup_run_id": run_id,
        "policy_id": policy["id"],
        "deployment_id": str(deployment.id),
    }
    assert list_response.status_code == 200
    assert detail_response.status_code == 200
    assert events_response.status_code == 200
    assert list_response.json()[0]["id"] == run_id
    assert detail_response.json()["id"] == run_id
    assert [event["event_type"] for event in events_response.json()] == ["created", "job_created"]
    assert "token_hash" not in create_response.text


def test_backup_run_create_rejects_disabled_policy_and_removed_deployment(
    client: TestClient,
    db_session: Session,
) -> None:
    first_agent, _ = _create_agent(db_session, name="disabled-agent")
    first_deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=first_agent.id,
        deployment_name="disabled-demo",
    )
    disabled_policy = create_backup_policy(
        db_session,
        deployment_id=first_deployment.id,
        name="disabled-policy",
        target_type="local_agent_filesystem",
        scopes=["deployment_metadata"],
    )
    client.patch(f"/api/v1/backup-policies/{disabled_policy.id}", json={"enabled": False})

    disabled_response = client.post(f"/api/v1/backup-policies/{disabled_policy.id}/runs", json=None)

    second_agent, _ = _create_agent(db_session, name="removed-agent")
    second_deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=second_agent.id,
        deployment_name="removed-run-demo",
    )
    removed_policy = create_backup_policy(
        db_session,
        deployment_id=second_deployment.id,
        name="removed-policy",
        target_type="local_agent_filesystem",
        scopes=["deployment_metadata"],
    )
    mark_deployment_status(db_session, second_deployment.id, "removed")

    removed_response = client.post(f"/api/v1/backup-policies/{removed_policy.id}/runs")

    assert disabled_response.status_code == 409
    assert disabled_response.json()["detail"] == "Disabled backup policies cannot create runs."
    assert removed_response.status_code == 409
    assert removed_response.json()["detail"] == "Removed deployments cannot be used for backups."


def test_backup_run_detail_and_events_redact_secret_like_values(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, token = _create_agent(db_session)
    deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name="secret-demo",
    )
    policy = _create_policy_via_api(client, str(deployment.id), name="secret-policy")
    create_response = client.post(f"/api/v1/backup-policies/{policy['id']}/runs")
    run_id = create_response.json()["backup_run"]["id"]
    job_id = create_response.json()["job"]["id"]

    _dispatch_job_by_id(db_session, agent_id=agent.id, agent_token=token, job_id=job_id)
    mark_job_started(db_session, agent_id=agent.id, agent_token=token, job_id=UUID(job_id))
    fail_job(
        db_session,
        agent_id=agent.id,
        agent_token=token,
        job_id=job_id,
        error_message="fb_agent_secret backup failed",
    )

    detail_response = client.get(f"/api/v1/backup-runs/{run_id}")
    events_response = client.get(f"/api/v1/backup-runs/{run_id}/events")

    assert detail_response.status_code == 200
    assert events_response.status_code == 200
    assert detail_response.json()["status"] == "failed"
    assert detail_response.json()["error_message"] == "[redacted-token] backup failed"
    assert "fb_agent_secret" not in detail_response.text
    assert "fb_agent_secret" not in events_response.text
    assert "token_hash" not in detail_response.text


def test_backup_run_verify_endpoint_queues_job_and_exposes_safe_payload(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, token = _create_agent(db_session, name="verify-api-agent")
    deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name="verify-api-demo",
    )
    policy = _create_policy_via_api(client, str(deployment.id), name="verify-api-policy")
    create_response = client.post(f"/api/v1/backup-policies/{policy['id']}/runs")
    run_id = create_response.json()["backup_run"]["id"]
    create_job_id = create_response.json()["job"]["id"]
    artifact_name = create_response.json()["backup_run"]["artifact_name"]
    _mark_backup_run_succeeded_via_jobs(
        db_session,
        agent=agent,
        agent_token=token,
        backup_run_id=run_id,
        job_id=create_job_id,
        deployment_name=deployment.name,
        artifact_name=artifact_name,
    )

    verify_response = client.post(f"/api/v1/backup-runs/{run_id}/verify", json={})
    run_detail = client.get(f"/api/v1/backup-runs/{run_id}")
    events_response = client.get(f"/api/v1/backup-runs/{run_id}/events")

    assert verify_response.status_code == 201
    assert verify_response.json()["backup_run"]["id"] == run_id
    assert verify_response.json()["backup_run"]["status"] == "verifying"
    assert verify_response.json()["job"]["type"] == "backup.deployment.verify"
    assert verify_response.json()["job"]["payload"] == {
        "backup_run_id": run_id,
        "policy_id": policy["id"],
        "deployment_id": str(deployment.id),
    }
    assert run_detail.status_code == 200
    assert run_detail.json()["status"] == "verifying"
    assert [event["event_type"] for event in events_response.json()][-2:] == ["status_changed", "job_created"]
    assert "token_hash" not in verify_response.text


def test_backup_run_verify_endpoint_rejects_missing_failed_and_no_artifact_runs(
    client: TestClient,
    db_session: Session,
) -> None:
    missing_response = client.post(f"/api/v1/backup-runs/{uuid4()}/verify")

    agent, token = _create_agent(db_session, name="verify-reject-api-agent")
    deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name="verify-reject-api-demo",
    )
    policy = _create_policy_via_api(client, str(deployment.id), name="verify-reject-api-policy")

    failed_create_response = client.post(f"/api/v1/backup-policies/{policy['id']}/runs")
    failed_run_id = failed_create_response.json()["backup_run"]["id"]
    failed_job_id = failed_create_response.json()["job"]["id"]
    _dispatch_job_by_id(db_session, agent_id=agent.id, agent_token=token, job_id=failed_job_id)
    mark_job_started(db_session, agent_id=agent.id, agent_token=token, job_id=UUID(failed_job_id))
    fail_job(
        db_session,
        agent_id=agent.id,
        agent_token=token,
        job_id=UUID(failed_job_id),
        error_message="backup failed",
    )

    no_artifact_create_response = client.post(f"/api/v1/backup-policies/{policy['id']}/runs")
    no_artifact_run_id = no_artifact_create_response.json()["backup_run"]["id"]
    no_artifact_job_id = no_artifact_create_response.json()["job"]["id"]
    artifact_name = no_artifact_create_response.json()["backup_run"]["artifact_name"]
    _mark_backup_run_succeeded_via_jobs(
        db_session,
        agent=agent,
        agent_token=token,
        backup_run_id=no_artifact_run_id,
        job_id=no_artifact_job_id,
        deployment_name=deployment.name,
        artifact_name=artifact_name,
    )
    from app.models.backup_run import BackupRun

    no_artifact_run = db_session.get(BackupRun, UUID(no_artifact_run_id))
    assert no_artifact_run is not None
    no_artifact_run.artifact_path = None
    no_artifact_run.checksum_sha256 = None
    db_session.commit()

    failed_response = client.post(f"/api/v1/backup-runs/{failed_run_id}/verify")
    no_artifact_response = client.post(f"/api/v1/backup-runs/{no_artifact_run_id}/verify")

    assert missing_response.status_code == 404
    assert failed_response.status_code == 400
    assert no_artifact_response.status_code == 400
    assert "token_hash" not in failed_response.text
