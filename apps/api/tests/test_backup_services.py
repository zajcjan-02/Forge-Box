from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from sqlalchemy.orm import Session

from app.models.agent import Agent
from app.models.node import Node
from app.services.app_templates import create_template_deployment_job
from app.services.backup_exceptions import BackupValidationError
from app.services.backups import (
    create_backup_policy,
    create_backup_verification_job,
    create_manual_backup_run,
    get_backup_run,
    get_backup_run_events,
    list_backup_policies,
    list_backup_runs,
    update_backup_policy,
)
from app.services.deployment_exceptions import DeploymentConflictError
from app.services.deployments import mark_deployment_status
from app.services.jobs import (
    cancel_job,
    complete_job,
    fail_job,
    mark_job_started,
    poll_next_job_for_agent,
    reject_job,
)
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


def _dispatch_job_by_id(db_session: Session, *, agent_id: UUID, agent_token: str, job_id: UUID) -> None:
    for _ in range(10):
        dispatched = poll_next_job_for_agent(db_session, agent_id=agent_id, agent_token=agent_token)
        assert dispatched is not None
        if dispatched.id == job_id:
            return
    raise AssertionError(f"Job {job_id} was not dispatched for agent {agent_id}.")


def _mark_backup_run_succeeded(
    db_session: Session,
    *,
    agent: Agent,
    agent_token: str,
    deployment_name: str = "verified-demo",
) -> tuple[object, object, object]:
    deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name=deployment_name,
    )
    policy = create_backup_policy(
        db_session,
        deployment_id=deployment.id,
        name=f"{deployment_name}-policy",
        target_type="local_agent_filesystem",
        scopes=["deployment_metadata", "deployment_compose_directory"],
    )
    backup_run, job = create_manual_backup_run(db_session, policy_id=policy.id)
    _dispatch_job_by_id(db_session, agent_id=agent.id, agent_token=agent_token, job_id=job.id)
    mark_job_started(db_session, agent_id=agent.id, agent_token=agent_token, job_id=job.id)
    complete_job(
        db_session,
        agent_id=agent.id,
        agent_token=agent_token,
        job_id=job.id,
        result={
            "message": "Backup archive created.",
            "artifact_name": backup_run.artifact_name,
            "artifact_path": f"/var/lib/forgebox-agent/backups/{deployment.name}/{backup_run.id}/{backup_run.artifact_name}",
            "size_bytes": 4096,
            "checksum_sha256": "a" * 64,
        },
    )
    return deployment, policy, get_backup_run(db_session, backup_run.id)


def test_create_backup_policy_persists_defaults_and_links_agent_and_node(
    db_session: Session,
) -> None:
    agent, _ = _create_agent(db_session)
    deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name="whoami-demo",
    )

    policy = create_backup_policy(
        db_session,
        deployment_id=deployment.id,
        name="whoami-demo-manual",
        target_type="local_agent_filesystem",
        scopes=[
            "deployment_metadata",
            "deployment_compose_directory",
            "deployment_named_volumes",
        ],
    )

    assert isinstance(policy.id, UUID)
    assert policy.deployment_id == deployment.id
    assert policy.agent_id == agent.id
    assert policy.node_id == agent.node_id
    assert policy.name == "whoami-demo-manual"
    assert policy.target_type == "local_agent_filesystem"
    assert policy.target_config_json == {"backup_root": "default"}
    assert policy.scopes_json == [
        "deployment_metadata",
        "deployment_compose_directory",
        "deployment_named_volumes",
    ]
    assert policy.enabled is True


@pytest.mark.parametrize(
    ("kwargs", "expected_fragment"),
    [
        (
            {
                "target_type": "usb",
                "scopes": ["deployment_metadata"],
            },
            "Unsupported backup target type",
        ),
        (
            {
                "target_type": "s3",
                "scopes": ["deployment_metadata"],
            },
            "reserved",
        ),
        (
            {
                "target_type": "local_agent_filesystem",
                "scopes": ["system_backup"],
            },
            "system_backup",
        ),
        (
            {
                "target_type": "local_agent_filesystem",
                "scopes": [],
            },
            "At least one backup scope is required",
        ),
        (
            {
                "target_type": "local_agent_filesystem",
                "scopes": ["deployment_metadata"],
                "target_config": {"path": "/etc"},
            },
            "target_config field 'path' is not allowed",
        ),
    ],
)
def test_create_backup_policy_rejects_invalid_stage11b_requests(
    db_session: Session,
    kwargs: dict[str, object],
    expected_fragment: str,
) -> None:
    agent, _ = _create_agent(db_session)
    deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name=f"invalid-{uuid4().hex[:8]}",
    )

    with pytest.raises(BackupValidationError, match=expected_fragment):
        create_backup_policy(
            db_session,
            deployment_id=deployment.id,
            name="invalid-policy",
            **kwargs,
        )


def test_create_backup_policy_rejects_removed_deployment(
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

    with pytest.raises(DeploymentConflictError, match="Removed deployments cannot be used for backups."):
        create_backup_policy(
            db_session,
            deployment_id=deployment.id,
            name="removed-demo-manual",
            target_type="local_agent_filesystem",
            scopes=["deployment_metadata"],
        )


def test_create_backup_policy_rejects_missing_linked_agent(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    agent, _ = _create_agent(db_session)
    deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name="missing-agent-demo",
    )

    def _raise_missing_agent(*args, **kwargs):
        raise BackupValidationError("Deployment must have a linked agent.")

    monkeypatch.setattr("app.services.backups._get_agent_with_node", _raise_missing_agent)

    with pytest.raises(BackupValidationError, match="linked agent"):
        create_backup_policy(
            db_session,
            deployment_id=deployment.id,
            name="missing-agent-policy",
            target_type="local_agent_filesystem",
            scopes=["deployment_metadata"],
        )


def test_list_backup_policies_filters_and_update_changes_enabled_state(
    db_session: Session,
) -> None:
    first_agent, _ = _create_agent(db_session, name="alpha-agent")
    second_agent, _ = _create_agent(db_session, name="beta-agent")
    first_deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=first_agent.id,
        deployment_name="alpha-demo",
    )
    second_deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=second_agent.id,
        deployment_name="beta-demo",
    )

    first_policy = create_backup_policy(
        db_session,
        deployment_id=first_deployment.id,
        name="alpha-manual",
        target_type="local_agent_filesystem",
        scopes=["deployment_metadata"],
    )
    second_policy = create_backup_policy(
        db_session,
        deployment_id=second_deployment.id,
        name="beta-manual",
        target_type="local_agent_filesystem",
        scopes=["deployment_metadata", "deployment_named_volumes"],
    )
    updated = update_backup_policy(db_session, policy_id=second_policy.id, enabled=False)

    all_policies = list_backup_policies(db_session, limit=50)
    disabled_policies = list_backup_policies(db_session, enabled=False, limit=50)
    first_deployment_policies = list_backup_policies(
        db_session,
        deployment_id=first_deployment.id,
        limit=50,
    )

    assert updated.enabled is False
    assert {policy.id for policy in all_policies} == {first_policy.id, second_policy.id}
    assert [policy.id for policy in disabled_policies] == [second_policy.id]
    assert [policy.id for policy in first_deployment_policies] == [first_policy.id]


def test_create_manual_backup_run_queues_job_and_records_initial_events(
    db_session: Session,
) -> None:
    agent, _ = _create_agent(db_session)
    deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name="whoami-demo",
    )
    policy = create_backup_policy(
        db_session,
        deployment_id=deployment.id,
        name="whoami-manual",
        target_type="local_agent_filesystem",
        scopes=["deployment_metadata", "deployment_compose_directory"],
    )

    backup_run, job = create_manual_backup_run(db_session, policy_id=policy.id)
    runs = list_backup_runs(db_session, policy_id=policy.id, status="queued", limit=50)
    events = get_backup_run_events(db_session, backup_run.id)

    assert backup_run.policy_id == policy.id
    assert backup_run.deployment_id == deployment.id
    assert backup_run.agent_id == agent.id
    assert backup_run.node_id == agent.node_id
    assert backup_run.job_id == job.id
    assert backup_run.status == "queued"
    assert backup_run.artifact_name == f"whoami-demo-{backup_run.id}.tar.gz"
    assert backup_run.metadata_json["policy_name"] == "whoami-manual"
    assert backup_run.metadata_json["target_type"] == "local_agent_filesystem"
    assert backup_run.metadata_json["target_config"] == {"backup_root": "default"}
    assert backup_run.metadata_json["scopes"] == [
        "deployment_metadata",
        "deployment_compose_directory",
    ]
    assert job.type == "backup.deployment.create"
    assert job.payload_json == {
        "backup_run_id": str(backup_run.id),
        "policy_id": str(policy.id),
        "deployment_id": str(deployment.id),
    }
    assert [run.id for run in runs] == [backup_run.id]
    assert [event.event_type for event in events] == ["created", "job_created"]


def test_backup_job_completion_updates_run_and_sanitizes_result(
    db_session: Session,
) -> None:
    agent, token = _create_agent(db_session)
    deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name="whoami-demo",
    )
    policy = create_backup_policy(
        db_session,
        deployment_id=deployment.id,
        name="whoami-manual",
        target_type="local_agent_filesystem",
        scopes=["deployment_metadata", "deployment_named_volumes"],
    )
    backup_run, job = create_manual_backup_run(db_session, policy_id=policy.id)

    _dispatch_job_by_id(db_session, agent_id=agent.id, agent_token=token, job_id=job.id)
    mark_job_started(db_session, agent_id=agent.id, agent_token=token, job_id=job.id)
    complete_job(
        db_session,
        agent_id=agent.id,
        agent_token=token,
        job_id=job.id,
        result={
            "message": "Backup completed for fb_agent_secret",
            "artifact_name": "whoami-demo-final.tar.gz",
            "artifact_path": "/var/lib/forgebox-agent/backups/fb_join_secret.tar.gz",
            "size_bytes": 4096,
            "checksum_sha256": "a" * 64,
        },
    )

    updated_run = get_backup_run(db_session, backup_run.id)
    events = get_backup_run_events(db_session, backup_run.id)

    assert updated_run is not None
    assert updated_run.status == "succeeded"
    assert updated_run.started_at is not None
    assert updated_run.completed_at is not None
    assert updated_run.artifact_name == "whoami-demo-final.tar.gz"
    assert updated_run.size_bytes == 4096
    assert updated_run.checksum_sha256 == "a" * 64
    assert updated_run.error_message is None
    assert any(event.event_type == "runtime_reported" for event in events)
    assert any(event.event_type == "status_changed" and event.level == "info" for event in events)
    assert "fb_agent_secret" not in str(updated_run.metadata_json)
    assert "fb_join_secret" not in str(updated_run.metadata_json)
    assert "fb_agent_secret" not in str(events)
    assert "fb_join_secret" not in str(events)


def test_backup_job_failure_updates_run_and_redacts_error(
    db_session: Session,
) -> None:
    agent, token = _create_agent(db_session)
    deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name="failure-demo",
    )
    policy = create_backup_policy(
        db_session,
        deployment_id=deployment.id,
        name="failure-manual",
        target_type="local_agent_filesystem",
        scopes=["deployment_metadata"],
    )
    backup_run, job = create_manual_backup_run(db_session, policy_id=policy.id)

    _dispatch_job_by_id(db_session, agent_id=agent.id, agent_token=token, job_id=job.id)
    mark_job_started(db_session, agent_id=agent.id, agent_token=token, job_id=job.id)
    fail_job(
        db_session,
        agent_id=agent.id,
        agent_token=token,
        job_id=job.id,
        error_message="fb_agent_secret backup failed",
    )

    updated_run = get_backup_run(db_session, backup_run.id)
    events = get_backup_run_events(db_session, backup_run.id)

    assert updated_run is not None
    assert updated_run.status == "failed"
    assert updated_run.completed_at is not None
    assert updated_run.error_message == "[redacted-token] backup failed"
    assert any(event.event_type == "error" and event.level == "error" for event in events)
    assert any(event.event_type == "status_changed" and event.level == "error" for event in events)
    assert "fb_agent_secret" not in str(updated_run.metadata_json)
    assert "fb_agent_secret" not in str(events)


def test_backup_job_cancel_and_reject_sync_run_state(
    db_session: Session,
) -> None:
    agent, token = _create_agent(db_session)
    deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name="cancel-demo",
    )
    policy = create_backup_policy(
        db_session,
        deployment_id=deployment.id,
        name="cancel-manual",
        target_type="local_agent_filesystem",
        scopes=["deployment_metadata"],
    )

    cancelled_run, cancelled_job = create_manual_backup_run(db_session, policy_id=policy.id)
    cancel_job(db_session, cancelled_job.id)
    cancelled = get_backup_run(db_session, cancelled_run.id)

    rejected_run, rejected_job = create_manual_backup_run(db_session, policy_id=policy.id)
    reject_job(
        db_session,
        agent_id=agent.id,
        agent_token=token,
        job_id=rejected_job.id,
        reason="fb_join_secret backup rejected",
    )
    rejected = get_backup_run(db_session, rejected_run.id)
    rejected_events = get_backup_run_events(db_session, rejected_run.id)

    assert cancelled is not None
    assert cancelled.status == "cancelled"
    assert cancelled.completed_at is not None
    assert rejected is not None
    assert rejected.status == "failed"
    assert rejected.error_message == "[redacted-token] backup rejected"
    assert any(event.event_type == "error" for event in rejected_events)
    assert "fb_join_secret" not in str(rejected.metadata_json)
    assert "fb_join_secret" not in str(rejected_events)


def test_create_backup_verification_job_queues_verify_job_and_marks_run_verifying(
    db_session: Session,
) -> None:
    agent, token = _create_agent(db_session, name="verify-agent")
    deployment, policy, succeeded_run = _mark_backup_run_succeeded(
        db_session,
        agent=agent,
        agent_token=token,
    )

    assert succeeded_run is not None
    verified_run, verify_job = create_backup_verification_job(db_session, run_id=succeeded_run.id)
    events = get_backup_run_events(db_session, succeeded_run.id)

    assert verified_run.status == "verifying"
    assert verify_job.type == "backup.deployment.verify"
    assert verify_job.payload_json == {
        "backup_run_id": str(succeeded_run.id),
        "policy_id": str(policy.id),
        "deployment_id": str(deployment.id),
    }
    assert verified_run.metadata_json["last_verification_job_id"] == str(verify_job.id)
    assert [event.event_type for event in events][-2:] == ["status_changed", "job_created"]


def test_create_backup_verification_job_rejects_failed_or_missing_artifact_runs(
    db_session: Session,
) -> None:
    agent, token = _create_agent(db_session, name="verify-reject-agent")
    deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name="verify-reject-demo",
    )
    policy = create_backup_policy(
        db_session,
        deployment_id=deployment.id,
        name="verify-reject-policy",
        target_type="local_agent_filesystem",
        scopes=["deployment_metadata"],
    )
    failed_run, failed_job = create_manual_backup_run(db_session, policy_id=policy.id)
    _dispatch_job_by_id(db_session, agent_id=agent.id, agent_token=token, job_id=failed_job.id)
    mark_job_started(db_session, agent_id=agent.id, agent_token=token, job_id=failed_job.id)
    fail_job(
        db_session,
        agent_id=agent.id,
        agent_token=token,
        job_id=failed_job.id,
        error_message="backup failed",
    )

    _, _, succeeded_run = _mark_backup_run_succeeded(
        db_session,
        agent=agent,
        agent_token=token,
        deployment_name="verify-no-artifact-demo",
    )
    assert succeeded_run is not None
    succeeded_run.artifact_path = None
    succeeded_run.checksum_sha256 = None
    db_session.commit()

    with pytest.raises(BackupValidationError, match="completed backup runs with artifacts"):
        create_backup_verification_job(db_session, run_id=failed_run.id)

    with pytest.raises(BackupValidationError, match="verifiable artifact"):
        create_backup_verification_job(db_session, run_id=succeeded_run.id)


def test_backup_verify_job_completion_updates_run_to_verified(
    db_session: Session,
) -> None:
    agent, token = _create_agent(db_session, name="verify-success-agent")
    _, _, succeeded_run = _mark_backup_run_succeeded(
        db_session,
        agent=agent,
        agent_token=token,
        deployment_name="verify-success-demo",
    )
    assert succeeded_run is not None

    verifying_run, verify_job = create_backup_verification_job(db_session, run_id=succeeded_run.id)
    _dispatch_job_by_id(db_session, agent_id=agent.id, agent_token=token, job_id=verify_job.id)
    mark_job_started(db_session, agent_id=agent.id, agent_token=token, job_id=verify_job.id)
    complete_job(
        db_session,
        agent_id=agent.id,
        agent_token=token,
        job_id=verify_job.id,
        result={
            "success": True,
            "message": "Backup artifact verified.",
            "status": "verified",
            "target_type": "local_agent_filesystem",
            "scopes": ["deployment_metadata", "deployment_compose_directory"],
            "artifact_name": verifying_run.artifact_name,
            "verified": True,
            "details": {
                "artifact_path": verifying_run.artifact_path,
                "size_bytes": verifying_run.size_bytes,
                "checksum_sha256": verifying_run.checksum_sha256,
                "required_members": ["deployment.json", "manifest.json"],
            },
        },
    )

    updated_run = get_backup_run(db_session, verifying_run.id)
    events = get_backup_run_events(db_session, verifying_run.id)

    assert updated_run is not None
    assert updated_run.status == "verified"
    assert updated_run.error_message is None
    assert updated_run.metadata_json["last_verification_result"]["verified"] is True
    assert [event.event_type for event in events][-2:] == ["runtime_reported", "status_changed"]


def test_backup_verify_job_failure_updates_run_to_verification_failed(
    db_session: Session,
) -> None:
    agent, token = _create_agent(db_session, name="verify-fail-agent")
    _, _, succeeded_run = _mark_backup_run_succeeded(
        db_session,
        agent=agent,
        agent_token=token,
        deployment_name="verify-fail-demo",
    )
    assert succeeded_run is not None

    verifying_run, verify_job = create_backup_verification_job(db_session, run_id=succeeded_run.id)
    _dispatch_job_by_id(db_session, agent_id=agent.id, agent_token=token, job_id=verify_job.id)
    mark_job_started(db_session, agent_id=agent.id, agent_token=token, job_id=verify_job.id)
    fail_job(
        db_session,
        agent_id=agent.id,
        agent_token=token,
        job_id=verify_job.id,
        error_message="fb_agent_secret verification failed",
    )

    updated_run = get_backup_run(db_session, verifying_run.id)
    events = get_backup_run_events(db_session, verifying_run.id)

    assert updated_run is not None
    assert updated_run.status == "verification_failed"
    assert updated_run.error_message == "[redacted-token] verification failed"
    assert updated_run.metadata_json["last_verification_error"] == "[redacted-token] verification failed"
    assert any(event.event_type == "error" for event in events)
