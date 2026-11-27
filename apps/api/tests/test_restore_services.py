from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from sqlalchemy.orm import Session

from app.models.agent import Agent
from app.models.node import Node
from app.services.backups import (
    create_backup_policy,
    create_backup_verification_job,
    create_manual_backup_run,
    get_backup_run,
)
from app.services.restore_exceptions import RestoreConflictError, RestoreValidationError
from app.services.restores import (
    create_restore_run,
    create_restore_run_from_backup_as_new,
    get_restore_run,
    get_restore_run_events,
    list_restore_runs,
    mark_restore_run_running,
)
from app.services.app_templates import create_template_deployment_job
from app.services.jobs import (
    complete_job,
    fail_job,
    mark_job_started,
    poll_next_job_for_agent,
)
from app.services.token_utils import hash_token


def _create_agent(
    db_session: Session,
    *,
    name: str = "simulated-agent",
    status: str = "online",
) -> tuple[Agent, str]:
    now = datetime(2026, 5, 30, 10, 0, tzinfo=UTC)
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
    deployment_name: str = "restore-source-demo",
):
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


def _mark_backup_run_verified(
    db_session: Session,
    *,
    agent: Agent,
    agent_token: str,
    deployment_name: str = "restore-verified-demo",
):
    deployment, policy, succeeded_run = _mark_backup_run_succeeded(
        db_session,
        agent=agent,
        agent_token=agent_token,
        deployment_name=deployment_name,
    )
    assert succeeded_run is not None
    verifying_run, verify_job = create_backup_verification_job(db_session, run_id=succeeded_run.id)
    _dispatch_job_by_id(db_session, agent_id=agent.id, agent_token=agent_token, job_id=verify_job.id)
    mark_job_started(db_session, agent_id=agent.id, agent_token=agent_token, job_id=verify_job.id)
    complete_job(
        db_session,
        agent_id=agent.id,
        agent_token=agent_token,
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
                "size_bytes": 4096,
                "checksum_sha256": "a" * 64,
            },
        },
    )
    return deployment, policy, get_backup_run(db_session, succeeded_run.id)


def test_create_restore_run_from_succeeded_backup_queues_job_and_records_initial_events(
    db_session: Session,
) -> None:
    agent, token = _create_agent(db_session)
    deployment, _, backup_run = _mark_backup_run_succeeded(
        db_session,
        agent=agent,
        agent_token=token,
    )

    assert backup_run is not None
    restore_run, job = create_restore_run(
        db_session,
        backup_run_id=backup_run.id,
        target_agent_id=agent.id,
        new_deployment_name="restore-target-demo",
        mode="restore_as_new_deployment",
    )
    queued_runs = list_restore_runs(
        db_session,
        backup_run_id=backup_run.id,
        status="queued",
        limit=50,
    )
    events = get_restore_run_events(db_session, restore_run.id)

    assert restore_run.backup_run_id == backup_run.id
    assert restore_run.source_deployment_id == deployment.id
    assert restore_run.target_deployment_id is None
    assert restore_run.target_agent_id == agent.id
    assert restore_run.target_node_id == agent.node_id
    assert restore_run.job_id == job.id
    assert restore_run.mode == "restore_as_new_deployment"
    assert restore_run.new_deployment_name == "restore-target-demo"
    assert restore_run.status == "queued"
    assert restore_run.artifact_name == backup_run.artifact_name
    assert restore_run.artifact_path == backup_run.artifact_path
    assert job.type == "restore.deployment.create_new"
    assert job.deployment_id is None
    assert job.payload_json == {
        "restore_run_id": str(restore_run.id),
        "backup_run_id": str(backup_run.id),
        "new_deployment_name": "restore-target-demo",
    }
    assert [run.id for run in queued_runs] == [restore_run.id]
    assert [event.event_type for event in events] == ["created", "job_created"]


def test_create_restore_run_from_verified_backup_is_allowed(
    db_session: Session,
) -> None:
    agent, token = _create_agent(db_session, name="verified-agent")
    _, _, backup_run = _mark_backup_run_verified(
        db_session,
        agent=agent,
        agent_token=token,
    )

    assert backup_run is not None
    restore_run, job = create_restore_run_from_backup_as_new(
        db_session,
        backup_run_id=backup_run.id,
        target_agent_id=agent.id,
        new_deployment_name="verified-restore-target",
    )

    assert restore_run.status == "queued"
    assert restore_run.mode == "restore_as_new_deployment"
    assert job.type == "restore.deployment.create_new"


def test_create_restore_run_rejects_failed_backup(
    db_session: Session,
) -> None:
    agent, token = _create_agent(db_session, name="failed-agent")
    deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name="failed-source-demo",
    )
    policy = create_backup_policy(
        db_session,
        deployment_id=deployment.id,
        name="failed-source-policy",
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
        error_message="backup failed",
    )

    with pytest.raises(RestoreValidationError, match="succeeded or verified"):
        create_restore_run(
            db_session,
            backup_run_id=backup_run.id,
            target_agent_id=agent.id,
            new_deployment_name="failed-restore-target",
        )


def test_create_restore_run_rejects_backup_without_artifact_metadata(
    db_session: Session,
) -> None:
    agent, token = _create_agent(db_session, name="artifactless-agent")
    _, _, backup_run = _mark_backup_run_succeeded(
        db_session,
        agent=agent,
        agent_token=token,
        deployment_name="artifactless-source",
    )
    assert backup_run is not None
    backup_run.artifact_path = None
    db_session.commit()

    with pytest.raises(RestoreValidationError, match="artifact metadata"):
        create_restore_run(
            db_session,
            backup_run_id=backup_run.id,
            target_agent_id=agent.id,
            new_deployment_name="artifactless-restore-target",
        )


@pytest.mark.parametrize(
    ("kwargs", "expected_fragment"),
    [
        ({"new_deployment_name": "../bad"}, "deployment_name"),
        ({"mode": "restore_over_existing_deployment"}, "reserved"),
    ],
)
def test_create_restore_run_rejects_unsafe_name_and_destructive_mode(
    db_session: Session,
    kwargs: dict[str, str],
    expected_fragment: str,
) -> None:
    agent, token = _create_agent(db_session, name="invalid-restore-agent")
    _, _, backup_run = _mark_backup_run_succeeded(
        db_session,
        agent=agent,
        agent_token=token,
        deployment_name=f"invalid-restore-source-{uuid4().hex[:8]}",
    )

    assert backup_run is not None
    request_kwargs = {
        "backup_run_id": backup_run.id,
        "target_agent_id": agent.id,
        "new_deployment_name": "safe-restore-target",
        "mode": "restore_as_new_deployment",
        **kwargs,
    }
    with pytest.raises(RestoreValidationError, match=expected_fragment):
        create_restore_run(db_session, **request_kwargs)


def test_create_restore_run_rejects_duplicate_active_deployment_name(
    db_session: Session,
) -> None:
    agent, token = _create_agent(db_session, name="duplicate-restore-agent")
    _, _, backup_run = _mark_backup_run_succeeded(
        db_session,
        agent=agent,
        agent_token=token,
        deployment_name="duplicate-restore-source",
    )
    create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name="already-present",
    )

    assert backup_run is not None
    with pytest.raises(RestoreConflictError, match="already exists"):
        create_restore_run(
            db_session,
            backup_run_id=backup_run.id,
            target_agent_id=agent.id,
            new_deployment_name="already-present",
        )


def test_restore_job_lifecycle_syncs_running_and_failed_state_safely(
    db_session: Session,
) -> None:
    agent, token = _create_agent(db_session, name="restore-lifecycle-agent")
    _, _, backup_run = _mark_backup_run_succeeded(
        db_session,
        agent=agent,
        agent_token=token,
        deployment_name="restore-lifecycle-source",
    )
    assert backup_run is not None

    restore_run, job = create_restore_run(
        db_session,
        backup_run_id=backup_run.id,
        target_agent_id=agent.id,
        new_deployment_name="restore-lifecycle-target",
    )
    _dispatch_job_by_id(db_session, agent_id=agent.id, agent_token=token, job_id=job.id)
    mark_job_started(db_session, agent_id=agent.id, agent_token=token, job_id=job.id)

    running_run = get_restore_run(db_session, restore_run.id)
    assert running_run is not None
    assert running_run.status == "running"

    fail_job(
        db_session,
        agent_id=agent.id,
        agent_token=token,
        job_id=job.id,
        error_message="fb_agent_secret restore failed",
    )

    failed_run = get_restore_run(db_session, restore_run.id)
    events = get_restore_run_events(db_session, restore_run.id)

    assert failed_run is not None
    assert failed_run.status == "failed"
    assert failed_run.completed_at is not None
    assert failed_run.error_message == "[redacted-token] restore failed"
    assert failed_run.metadata_json["last_restore_error"] == "[redacted-token] restore failed"
    assert any(event.event_type == "error" for event in events)
    assert any(event.event_type == "status_changed" and event.level == "error" for event in events)
    assert "fb_agent_secret" not in str(failed_run.metadata_json)
    assert "fb_agent_secret" not in str(events)


def test_restore_run_running_transition_is_rejected_after_terminal_failure(
    db_session: Session,
) -> None:
    agent, token = _create_agent(db_session, name="restore-transition-agent")
    _, _, backup_run = _mark_backup_run_succeeded(
        db_session,
        agent=agent,
        agent_token=token,
        deployment_name="restore-transition-source",
    )
    assert backup_run is not None

    restore_run, job = create_restore_run(
        db_session,
        backup_run_id=backup_run.id,
        target_agent_id=agent.id,
        new_deployment_name="restore-transition-target",
    )
    _dispatch_job_by_id(db_session, agent_id=agent.id, agent_token=token, job_id=job.id)
    mark_job_started(db_session, agent_id=agent.id, agent_token=token, job_id=job.id)
    fail_job(
        db_session,
        agent_id=agent.id,
        agent_token=token,
        job_id=job.id,
        error_message="restore failed",
    )

    with pytest.raises(RestoreConflictError, match="cannot transition"):
        mark_restore_run_running(db_session, restore_run.id)
