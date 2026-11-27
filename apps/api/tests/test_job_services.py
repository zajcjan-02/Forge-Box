from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from sqlalchemy.orm import Session

from app.models.agent import Agent
from app.models.node import Node
from app.services.jobs import (
    JOB_STATUS_CANCELLED,
    JOB_STATUS_DISPATCHED,
    JOB_STATUS_FAILED,
    JOB_STATUS_QUEUED,
    JOB_STATUS_REJECTED,
    JOB_STATUS_RUNNING,
    JOB_STATUS_SUCCEEDED,
    JobAccessError,
    JobConflictError,
    JobValidationError,
    append_job_log,
    cancel_job,
    complete_job,
    create_job,
    fail_job,
    get_job_logs,
    list_jobs,
    mark_job_started,
    poll_next_job_for_agent,
    reject_job,
)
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


def test_create_job_persists_payload_status_and_initial_log(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    agent, _ = _create_agent(db_session)
    created_at = datetime(2026, 5, 23, 12, 0, tzinfo=UTC)
    monkeypatch.setattr("app.services.jobs._utc_now", lambda: created_at)

    job = create_job(
        db_session,
        agent_id=agent.id,
        job_type="agent.ping",
        payload={},
    )
    logs = get_job_logs(db_session, job.id)

    assert isinstance(job.id, UUID)
    assert job.agent_id == agent.id
    assert job.node_id == agent.node_id
    assert job.type == "agent.ping"
    assert job.status == JOB_STATUS_QUEUED
    assert job.payload_json == {}
    assert job.result_json is None
    assert job.error_message is None
    assert job.created_at == created_at
    assert len(logs) == 1
    assert logs[0].level == "info"
    assert logs[0].message == "Job queued"


def test_create_job_rejects_unknown_job_type(db_session: Session) -> None:
    agent, _ = _create_agent(db_session)

    with pytest.raises(JobValidationError):
        create_job(
            db_session,
            agent_id=agent.id,
            job_type="agent.run_command",
            payload={"command": "uname -a"},
        )


def test_create_job_allows_runtime_capabilities_inspect_without_payload(db_session: Session) -> None:
    agent, _ = _create_agent(db_session)

    job = create_job(
        db_session,
        agent_id=agent.id,
        job_type="runtime.capabilities.inspect",
        payload={},
    )

    assert job.type == "runtime.capabilities.inspect"
    assert job.payload_json == {}


def test_create_job_accepts_template_deploy_payload_and_links_existing_deployment(
    db_session: Session,
) -> None:
    agent, _ = _create_agent(db_session)
    deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name="whoami-demo",
    )

    job = create_job(
        db_session,
        agent_id=agent.id,
        job_type="runtime.compose.deploy_template",
        payload={
            "template_id": "whoami",
            "deployment_name": "whoami-demo",
            "deployment_id": str(deployment.id),
        },
    )

    assert job.type == "runtime.compose.deploy_template"
    assert job.deployment_id == deployment.id
    assert job.payload_json == {
        "template_id": "whoami",
        "deployment_name": "whoami-demo",
        "deployment_id": str(deployment.id),
    }


def test_create_job_accepts_safe_lifecycle_payload_for_existing_deployment(
    db_session: Session,
) -> None:
    agent, _ = _create_agent(db_session)
    deployment = create_pending_smoke_deployment(db_session, agent.id)
    mark_deployment_status(db_session, deployment.id, "stopped")

    job = create_job(
        db_session,
        agent_id=agent.id,
        job_type="runtime.compose.start_deployment",
        payload={
            "deployment_id": str(deployment.id),
            "deployment_name": "forgebox-smoke-app",
            "runtime_deployment_id": "forgebox-smoke-app",
        },
        deployment_id=deployment.id,
    )

    assert job.type == "runtime.compose.start_deployment"
    assert job.deployment_id == deployment.id
    assert job.payload_json == {
        "deployment_id": str(deployment.id),
        "deployment_name": "forgebox-smoke-app",
        "runtime_deployment_id": "forgebox-smoke-app",
    }


def test_create_job_accepts_safe_backup_payload_for_existing_deployment(
    db_session: Session,
) -> None:
    agent, _ = _create_agent(db_session)
    deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name="whoami-demo",
    )

    job = create_job(
        db_session,
        agent_id=agent.id,
        job_type="backup.deployment.create",
        payload={
            "deployment_id": str(deployment.id),
            "deployment_name": "whoami-demo",
            "target_type": "local_agent_filesystem",
            "scopes": [
                "deployment_metadata",
                "deployment_compose_directory",
            ],
            "artifact_name": "whoami-demo-backup.tar",
        },
    )

    assert job.type == "backup.deployment.create"
    assert job.deployment_id == deployment.id
    assert job.payload_json == {
        "deployment_id": str(deployment.id),
        "deployment_name": "whoami-demo",
        "target_type": "local_agent_filesystem",
        "scopes": [
            "deployment_metadata",
            "deployment_compose_directory",
        ],
        "artifact_name": "whoami-demo-backup.tar",
    }


def test_create_job_accepts_stage11b_minimal_backup_run_payload_for_existing_deployment(
    db_session: Session,
) -> None:
    agent, _ = _create_agent(db_session)
    deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name="whoami-demo",
    )
    backup_run_id = uuid4()
    policy_id = uuid4()

    job = create_job(
        db_session,
        agent_id=agent.id,
        job_type="backup.deployment.create",
        payload={
            "backup_run_id": str(backup_run_id),
            "policy_id": str(policy_id),
            "deployment_id": str(deployment.id),
        },
        deployment_id=deployment.id,
    )

    assert job.type == "backup.deployment.create"
    assert job.deployment_id == deployment.id
    assert job.payload_json == {
        "backup_run_id": str(backup_run_id),
        "policy_id": str(policy_id),
        "deployment_id": str(deployment.id),
    }


@pytest.mark.parametrize(
    ("job_type", "payload", "expected_fragment"),
    [
        ("runtime.shell.exec", {}, "Unsupported job type"),
        ("runtime.compose.deploy_smoke_app", {"command": "docker run nginx"}, "command"),
        ("runtime.compose.deploy_smoke_app", {"compose_yaml": "services: {}"}, "compose_yaml"),
        ("runtime.compose.deploy_smoke_app", {"image": "nginx:latest"}, "image"),
        ("runtime.compose.deploy_smoke_app", {"ports": ["80:80"]}, "ports"),
        ("runtime.compose.deploy_smoke_app", {"volumes": ["/:/host"]}, "volumes"),
        ("runtime.compose.deploy_smoke_app", {"name": "smoke-app"}, "empty JSON object"),
        ("runtime.compose.deploy_template", {"image": "nginx:latest"}, "image"),
        ("runtime.compose.deploy_template", {"template_id": "whoami"}, "deployment_name"),
        ("runtime.compose.deploy_template", {"template_id": "whoami", "deployment_name": "Bad_Name"}, "match"),
        ("runtime.compose.start_deployment", {"command": "docker compose down"}, "command"),
        ("runtime.compose.start_deployment", {"deployment_id": str(uuid4())}, "deployment_name"),
        ("runtime.compose.start_deployment", {"deployment_id": "not-a-uuid", "deployment_name": "forgebox-smoke-app"}, "valid UUID"),
        (
            "backup.deployment.create",
            {
                "deployment_id": str(uuid4()),
                "deployment_name": "whoami-demo",
                "target_type": "s3",
                "scopes": ["deployment_metadata"],
                "artifact_name": "whoami-demo-backup.tar",
            },
            "reserved",
        ),
        (
            "backup.deployment.create",
            {
                "deployment_id": str(uuid4()),
                "deployment_name": "whoami-demo",
                "target_type": "local_agent_filesystem",
                "scopes": ["deployment_metadata"],
                "artifact_name": "whoami-demo-backup.tar",
                "host_path": "/etc",
            },
            "host_path",
        ),
        (
            "backup.deployment.create",
            {
                "deployment_id": str(uuid4()),
                "deployment_name": "whoami-demo",
                "target_type": "local_agent_filesystem",
                "scopes": ["system_backup"],
                "artifact_name": "whoami-demo-backup.tar",
            },
            "system_backup",
        ),
    ],
)
def test_create_job_rejects_stage5a_runtime_payloads_and_unknown_runtime_types(
    db_session: Session,
    job_type: str,
    payload: dict[str, object],
    expected_fragment: str,
) -> None:
    agent, _ = _create_agent(db_session)

    with pytest.raises(JobValidationError, match=expected_fragment):
        create_job(
            db_session,
            agent_id=agent.id,
            job_type=job_type,
            payload=payload,
        )


def test_create_job_rejects_lifecycle_payload_mismatches_against_linked_deployment(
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

    with pytest.raises(JobValidationError, match="deployment_name must match"):
        create_job(
            db_session,
            agent_id=agent.id,
            job_type="runtime.compose.start_deployment",
            payload={
                "deployment_id": str(deployment.id),
                "deployment_name": "different-name",
                "runtime_deployment_id": "whoami-demo",
                "template_id": "whoami",
            },
            deployment_id=deployment.id,
        )

    with pytest.raises(JobValidationError, match="runtime_deployment_id must match"):
        create_job(
            db_session,
            agent_id=agent.id,
            job_type="runtime.compose.start_deployment",
            payload={
                "deployment_id": str(deployment.id),
                "deployment_name": "whoami-demo",
                "runtime_deployment_id": "different-runtime-id",
                "template_id": "whoami",
            },
            deployment_id=deployment.id,
        )


def test_create_job_rejects_unknown_template_and_invalid_template_deployment_reference(
    db_session: Session,
) -> None:
    agent, _ = _create_agent(db_session)

    with pytest.raises(JobValidationError, match="Unknown app template"):
        create_job(
            db_session,
            agent_id=agent.id,
            job_type="runtime.compose.deploy_template",
            payload={
                "template_id": "missing-template",
                "deployment_name": "whoami-demo",
                "deployment_id": str(uuid4()),
            },
        )

    with pytest.raises(JobValidationError, match="existing deployment"):
        create_job(
            db_session,
            agent_id=agent.id,
            job_type="runtime.compose.deploy_template",
            payload={
                "template_id": "whoami",
                "deployment_name": "whoami-demo",
                "deployment_id": str(uuid4()),
            },
        )


def test_list_jobs_returns_newest_first_and_can_filter_by_agent(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first_agent, _ = _create_agent(db_session, name="alpha-agent")
    second_agent, _ = _create_agent(db_session, name="beta-agent")
    timestamps = iter(
        [
            datetime(2026, 5, 23, 12, 0, tzinfo=UTC),
            datetime(2026, 5, 23, 12, 1, tzinfo=UTC),
            datetime(2026, 5, 23, 12, 2, tzinfo=UTC),
        ]
    )
    monkeypatch.setattr("app.services.jobs._utc_now", lambda: next(timestamps))

    first_job = create_job(db_session, agent_id=first_agent.id, job_type="agent.ping", payload={})
    second_job = create_job(
        db_session,
        agent_id=second_agent.id,
        job_type="agent.self_check",
        payload={},
    )
    third_job = create_job(
        db_session,
        agent_id=first_agent.id,
        job_type="agent.collect_metrics_once",
        payload={},
    )

    jobs = list_jobs(db_session, limit=50)
    filtered = list_jobs(db_session, agent_id=first_agent.id, limit=50)

    assert [job.id for job in jobs] == [third_job.id, second_job.id, first_job.id]
    assert [job.id for job in filtered] == [third_job.id, first_job.id]


def test_cancel_job_only_allows_queued_jobs(db_session: Session) -> None:
    agent, token = _create_agent(db_session)
    queued_job = create_job(db_session, agent_id=agent.id, job_type="agent.ping", payload={})

    cancelled = cancel_job(db_session, queued_job.id)
    logs = get_job_logs(db_session, queued_job.id)

    assert cancelled.status == JOB_STATUS_CANCELLED
    assert cancelled.cancelled_at is not None
    assert logs[-1].message == "Job cancelled"

    running_job = create_job(db_session, agent_id=agent.id, job_type="agent.self_check", payload={})
    poll_next_job_for_agent(db_session, agent_id=agent.id, agent_token=token)
    mark_job_started(db_session, agent_id=agent.id, agent_token=token, job_id=running_job.id)

    with pytest.raises(JobConflictError):
        cancel_job(db_session, running_job.id)


def test_job_lifecycle_records_logs_results_and_terminal_states(db_session: Session) -> None:
    agent, token = _create_agent(db_session)
    job = create_job(db_session, agent_id=agent.id, job_type="agent.ping", payload={})

    dispatched = poll_next_job_for_agent(db_session, agent_id=agent.id, agent_token=token)
    started = mark_job_started(db_session, agent_id=agent.id, agent_token=token, job_id=job.id)
    log = append_job_log(
        db_session,
        agent_id=agent.id,
        agent_token=token,
        job_id=job.id,
        level="info",
        message="Ping job executing",
    )
    completed = complete_job(
        db_session,
        agent_id=agent.id,
        agent_token=token,
        job_id=job.id,
        result={"message": "pong"},
    )

    assert dispatched is not None
    assert dispatched.dispatched_at is not None
    assert started.started_at is not None
    assert log.message == "Ping job executing"
    assert completed.status == JOB_STATUS_SUCCEEDED
    assert completed.result_json == {"message": "pong"}
    assert completed.completed_at is not None

    failed_job = create_job(
        db_session,
        agent_id=agent.id,
        job_type="agent.collect_metrics_once",
        payload={},
    )
    poll_next_job_for_agent(db_session, agent_id=agent.id, agent_token=token)
    failed = fail_job(
        db_session,
        agent_id=agent.id,
        agent_token=token,
        job_id=failed_job.id,
        error_message="metrics collector unavailable",
    )

    rejected_job = create_job(
        db_session,
        agent_id=agent.id,
        job_type="agent.self_check",
        payload={},
    )
    poll_next_job_for_agent(db_session, agent_id=agent.id, agent_token=token)
    rejected = reject_job(
        db_session,
        agent_id=agent.id,
        agent_token=token,
        job_id=rejected_job.id,
        reason="unsupported job type",
    )

    assert failed.status == JOB_STATUS_FAILED
    assert failed.error_message == "metrics collector unavailable"
    assert rejected.status == JOB_STATUS_REJECTED
    assert rejected.error_message == "unsupported job type"


def test_agent_cannot_mutate_another_agents_job(db_session: Session) -> None:
    first_agent, _ = _create_agent(db_session, name="first-agent")
    second_agent, second_token = _create_agent(db_session, name="second-agent")
    job = create_job(db_session, agent_id=first_agent.id, job_type="agent.ping", payload={})

    with pytest.raises(JobAccessError):
        mark_job_started(
            db_session,
            agent_id=second_agent.id,
            agent_token=second_token,
            job_id=job.id,
        )
