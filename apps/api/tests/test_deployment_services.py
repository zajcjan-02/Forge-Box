from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from sqlalchemy.orm import Session

from app.models.agent import Agent
from app.models.node import Node
from app.services.deployment_exceptions import (
    DeploymentConflictError,
    DeploymentNotFoundError,
    DeploymentValidationError,
)
from app.services.deployments import (
    add_deployment_event,
    create_deployment_lifecycle_job,
    create_pending_smoke_deployment,
    create_runtime_job_for_agent,
    get_deployment_events,
    list_deployments,
    mark_deployment_status,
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


def test_pending_smoke_deployment_can_be_created_and_links_to_agent_and_node(db_session: Session) -> None:
    agent, _ = _create_agent(db_session)

    deployment = create_pending_smoke_deployment(db_session, agent.id)

    assert isinstance(deployment.id, UUID)
    assert deployment.agent_id == agent.id
    assert deployment.node_id == agent.node_id
    assert deployment.name == "forgebox-smoke-app"
    assert deployment.runtime == "docker_compose"
    assert deployment.status == "pending"
    assert deployment.runtime_deployment_id == "forgebox-smoke-app"


def test_duplicate_non_removed_smoke_deployment_is_rejected(db_session: Session) -> None:
    agent, _ = _create_agent(db_session)
    create_pending_smoke_deployment(db_session, agent.id)

    with pytest.raises(DeploymentConflictError):
        create_pending_smoke_deployment(db_session, agent.id)


def test_invalid_deployment_status_is_rejected(db_session: Session) -> None:
    agent, _ = _create_agent(db_session)
    deployment = create_pending_smoke_deployment(db_session, agent.id)

    with pytest.raises(DeploymentValidationError):
        mark_deployment_status(db_session, deployment.id, "starting")


def test_deployment_event_can_be_created_and_is_chronological(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    agent, _ = _create_agent(db_session)
    timestamps = iter(
        [
            datetime(2026, 5, 23, 12, 0, tzinfo=UTC),
            datetime(2026, 5, 23, 12, 1, tzinfo=UTC),
            datetime(2026, 5, 23, 12, 2, tzinfo=UTC),
            datetime(2026, 5, 23, 12, 3, tzinfo=UTC),
        ]
    )
    monkeypatch.setattr("app.services.deployments._utc_now", lambda: next(timestamps))
    deployment = create_pending_smoke_deployment(db_session, agent.id)

    add_deployment_event(
        db_session,
        deployment.id,
        "info",
        "runtime_reported",
        "runtime report received",
        metadata={"note": "ok"},
    )
    db_session.commit()
    add_deployment_event(
        db_session,
        deployment.id,
        "warning",
        "error",
        "fb_agent_secret should not leak",
        metadata={"token": "fb_join_secret"},
    )
    db_session.commit()

    events = get_deployment_events(db_session, deployment.id)

    assert [event.event_type for event in events] == ["created", "runtime_reported", "error"]
    assert events[-1].message == "[redacted-token] should not leak"
    assert events[-1].metadata_json == {"[redacted-key-1]": "[redacted-token]"}


def test_deployment_list_returns_newest_first_and_supports_filters(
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
            datetime(2026, 5, 23, 12, 3, tzinfo=UTC),
        ]
    )
    monkeypatch.setattr("app.services.deployments._utc_now", lambda: next(timestamps))

    first = create_pending_smoke_deployment(db_session, first_agent.id)
    second = create_pending_smoke_deployment(db_session, second_agent.id)
    mark_deployment_status(db_session, first.id, "removing")

    all_deployments = list_deployments(db_session, limit=50)
    filtered_by_agent = list_deployments(db_session, agent_id=first_agent.id, limit=50)
    filtered_by_node = list_deployments(db_session, node_id=second_agent.node_id, limit=50)
    filtered_by_status = list_deployments(db_session, status="removing", limit=50)

    assert [deployment.id for deployment in all_deployments] == [second.id, first.id]
    assert [deployment.id for deployment in filtered_by_agent] == [first.id]
    assert [deployment.id for deployment in filtered_by_node] == [second.id]
    assert [deployment.id for deployment in filtered_by_status] == [first.id]


def test_missing_deployment_events_raise_not_found(db_session: Session) -> None:
    with pytest.raises(DeploymentNotFoundError):
        get_deployment_events(db_session, uuid4())


def test_create_deployment_lifecycle_job_creates_safe_payload_and_marks_requested_state(
    db_session: Session,
) -> None:
    agent, _ = _create_agent(db_session)
    deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name="whoami-demo",
    )
    mark_deployment_status(db_session, deployment.id, "running")

    updated_deployment, job = create_deployment_lifecycle_job(db_session, deployment.id, "restart")
    events = get_deployment_events(db_session, deployment.id)

    assert updated_deployment.status == "restarting"
    assert job.type == "runtime.compose.restart_deployment"
    assert job.deployment_id == deployment.id
    assert job.payload_json == {
        "deployment_id": str(deployment.id),
        "deployment_name": "whoami-demo",
        "runtime_deployment_id": "whoami-demo",
        "template_id": "whoami",
    }
    assert events[-2].event_type == "status_changed"
    assert events[-1].event_type == "job_created"


@pytest.mark.parametrize(
    ("job_type", "handler", "handler_arg", "expected_status"),
    [
        (
            "runtime.compose.deploy_smoke_app",
            "complete",
            {
                "message": "Smoke app deployed.",
                "runtime": "docker_compose",
                "details": {
                    "runtime_deployment_id": "forgebox-smoke-app",
                    "working_directory": "/var/lib/forgebox-agent/runtime/compose/forgebox-smoke-app",
                    "url": "http://localhost:18080",
                },
            },
            "running",
        ),
        (
            "runtime.compose.deploy_template",
            "complete",
            {
                "message": "Template deployed.",
                "runtime": "docker_compose",
                "details": {
                    "template_id": "whoami",
                    "deployment_name": "whoami-demo",
                    "runtime_deployment_id": "whoami-demo",
                    "working_directory": "/var/lib/forgebox-agent/runtime/compose/whoami-demo",
                    "ports": [{"name": "http", "url": "http://localhost:18081"}],
                },
            },
            "running",
        ),
        ("runtime.compose.deploy_smoke_app", "fail", "port 18080 already in use", "failed"),
        ("runtime.compose.deploy_template", "fail", "port 18081 already in use", "failed"),
        (
            "runtime.compose.stop_smoke_app",
            "complete",
            {
                "message": "Smoke app stopped.",
                "runtime": "docker_compose",
                "details": {"working_directory": "/var/lib/forgebox-agent/runtime/compose/forgebox-smoke-app"},
            },
            "stopped",
        ),
        (
            "runtime.compose.remove_smoke_app",
            "complete",
            {
                "message": "Smoke app removed.",
                "runtime": "docker_compose",
                "details": {"working_directory": "/var/lib/forgebox-agent/runtime/compose/forgebox-smoke-app"},
            },
            "removed",
        ),
    ],
)
def test_runtime_job_terminal_states_update_linked_deployments(
    db_session: Session,
    job_type: str,
    handler: str,
    handler_arg: dict[str, object] | str,
    expected_status: str,
) -> None:
    agent, token = _create_agent(db_session)
    if job_type == "runtime.compose.deploy_template":
        deployment, job = create_template_deployment_job(
            db_session,
            template_id="whoami",
            agent_id=agent.id,
            deployment_name="whoami-demo",
        )
    else:
        deployment = create_pending_smoke_deployment(db_session, agent.id)
        job = create_runtime_job_for_agent(db_session, agent.id, job_type, deployment.id)

    poll_next_job_for_agent(db_session, agent_id=agent.id, agent_token=token)
    mark_job_started(db_session, agent_id=agent.id, agent_token=token, job_id=job.id)

    if handler == "complete":
        complete_job(
            db_session,
            agent_id=agent.id,
            agent_token=token,
            job_id=job.id,
            result=handler_arg if isinstance(handler_arg, dict) else {},
        )
    else:
        fail_job(
            db_session,
            agent_id=agent.id,
            agent_token=token,
            job_id=job.id,
            error_message=str(handler_arg),
        )

    updated_deployment = db_session.get(type(deployment), deployment.id)
    events = get_deployment_events(db_session, deployment.id)

    assert updated_deployment is not None
    assert updated_deployment.status == expected_status
    assert any(event.event_type == "runtime_reported" for event in events)
    assert any(event.event_type == "status_changed" for event in events)


def test_runtime_job_completion_sanitizes_deployment_metadata_and_events(db_session: Session) -> None:
    agent, token = _create_agent(db_session)
    deployment = create_pending_smoke_deployment(db_session, agent.id)
    job = create_runtime_job_for_agent(db_session, agent.id, "runtime.compose.deploy_smoke_app", deployment.id)

    poll_next_job_for_agent(db_session, agent_id=agent.id, agent_token=token)
    mark_job_started(db_session, agent_id=agent.id, agent_token=token, job_id=job.id)
    complete_job(
        db_session,
        agent_id=agent.id,
        agent_token=token,
        job_id=job.id,
        result={
            "message": "Deployed with fb_agent_secret redacted",
            "runtime": "docker_compose",
            "details": {
                "runtime_deployment_id": "forgebox-smoke-app",
                "working_directory": "/var/lib/forgebox-agent/runtime/compose/forgebox-smoke-app",
                "url": "http://localhost:18080",
                "note": "fb_join_secret should not leak",
            },
        },
    )

    updated_deployment = db_session.get(type(deployment), deployment.id)
    events = get_deployment_events(db_session, deployment.id)

    assert updated_deployment is not None
    assert "[redacted-token]" in str(updated_deployment.metadata_json)
    assert "fb_agent_secret" not in str(updated_deployment.metadata_json)
    assert "fb_join_secret" not in str(events)


@pytest.mark.parametrize(
    ("action", "initial_status", "result", "expected_status"),
    [
        (
            "refresh",
            "running",
            {
                "success": True,
                "message": "Deployment refreshed.",
                "runtime": "docker_compose",
                "deployment_name": "forgebox-smoke-app",
                "project_name": "forgebox-smoke-app",
                "status": "running",
                "services": [{"name": "whoami", "state": "running"}],
                "details": {
                    "runtime_deployment_id": "forgebox-smoke-app",
                    "working_directory": "/var/lib/forgebox-agent/runtime/compose/forgebox-smoke-app",
                },
            },
            "running",
        ),
        (
            "refresh",
            "running",
            {
                "success": True,
                "message": "Deployment refreshed.",
                "runtime": "docker_compose",
                "deployment_name": "forgebox-smoke-app",
                "project_name": "forgebox-smoke-app",
                "status": "stopped",
                "services": [{"name": "whoami", "state": "stopped"}],
                "details": {
                    "runtime_deployment_id": "forgebox-smoke-app",
                    "working_directory": "/var/lib/forgebox-agent/runtime/compose/forgebox-smoke-app",
                },
            },
            "stopped",
        ),
        (
            "refresh",
            "running",
            {
                "success": True,
                "message": "Deployment refreshed.",
                "runtime": "docker_compose",
                "deployment_name": "forgebox-smoke-app",
                "project_name": "forgebox-smoke-app",
                "status": "missing",
                "services": [],
                "details": {
                    "runtime_deployment_id": "forgebox-smoke-app",
                    "working_directory": "/var/lib/forgebox-agent/runtime/compose/forgebox-smoke-app",
                },
            },
            "unknown",
        ),
        (
            "start",
            "stopped",
            {
                "success": True,
                "message": "Deployment started.",
                "runtime": "docker_compose",
                "deployment_name": "forgebox-smoke-app",
                "project_name": "forgebox-smoke-app",
                "status": "running",
                "services": [{"name": "whoami", "state": "running"}],
                "details": {
                    "runtime_deployment_id": "forgebox-smoke-app",
                    "working_directory": "/var/lib/forgebox-agent/runtime/compose/forgebox-smoke-app",
                },
            },
            "running",
        ),
        (
            "stop",
            "running",
            {
                "success": True,
                "message": "Deployment stopped.",
                "runtime": "docker_compose",
                "deployment_name": "forgebox-smoke-app",
                "project_name": "forgebox-smoke-app",
                "status": "stopped",
                "services": [{"name": "whoami", "state": "stopped"}],
                "details": {
                    "runtime_deployment_id": "forgebox-smoke-app",
                    "working_directory": "/var/lib/forgebox-agent/runtime/compose/forgebox-smoke-app",
                },
            },
            "stopped",
        ),
        (
            "restart",
            "running",
            {
                "success": True,
                "message": "Deployment restarted.",
                "runtime": "docker_compose",
                "deployment_name": "forgebox-smoke-app",
                "project_name": "forgebox-smoke-app",
                "status": "running",
                "services": [{"name": "whoami", "state": "running"}],
                "details": {
                    "runtime_deployment_id": "forgebox-smoke-app",
                    "working_directory": "/var/lib/forgebox-agent/runtime/compose/forgebox-smoke-app",
                },
            },
            "running",
        ),
        (
            "remove",
            "running",
            {
                "success": True,
                "message": "Deployment removed.",
                "runtime": "docker_compose",
                "deployment_name": "forgebox-smoke-app",
                "project_name": "forgebox-smoke-app",
                "status": "removed",
                "services": [],
                "details": {
                    "runtime_deployment_id": "forgebox-smoke-app",
                    "working_directory": "/var/lib/forgebox-agent/runtime/compose/forgebox-smoke-app",
                },
            },
            "removed",
        ),
    ],
)
def test_lifecycle_job_terminal_states_update_linked_deployments(
    db_session: Session,
    action: str,
    initial_status: str,
    result: dict[str, object],
    expected_status: str,
) -> None:
    agent, token = _create_agent(db_session)
    deployment = create_pending_smoke_deployment(db_session, agent.id)
    mark_deployment_status(db_session, deployment.id, initial_status)
    deployment, job = create_deployment_lifecycle_job(db_session, deployment.id, action)

    poll_next_job_for_agent(db_session, agent_id=agent.id, agent_token=token)
    mark_job_started(db_session, agent_id=agent.id, agent_token=token, job_id=job.id)
    complete_job(
        db_session,
        agent_id=agent.id,
        agent_token=token,
        job_id=job.id,
        result=result,
    )

    updated_deployment = db_session.get(type(deployment), deployment.id)
    events = get_deployment_events(db_session, deployment.id)

    assert updated_deployment is not None
    assert updated_deployment.status == expected_status
    assert any(event.event_type == "runtime_reported" for event in events)
    assert any(event.event_type == "status_changed" for event in events)
    if expected_status == "removed":
        assert updated_deployment.removed_at is not None


def test_lifecycle_job_failure_marks_deployment_failed_and_records_error_events(
    db_session: Session,
) -> None:
    agent, token = _create_agent(db_session)
    deployment = create_pending_smoke_deployment(db_session, agent.id)
    mark_deployment_status(db_session, deployment.id, "running")
    deployment, job = create_deployment_lifecycle_job(db_session, deployment.id, "restart")

    poll_next_job_for_agent(db_session, agent_id=agent.id, agent_token=token)
    mark_job_started(db_session, agent_id=agent.id, agent_token=token, job_id=job.id)
    fail_job(
        db_session,
        agent_id=agent.id,
        agent_token=token,
        job_id=job.id,
        error_message="fb_agent_secret restart failed",
    )

    updated_deployment = db_session.get(type(deployment), deployment.id)
    events = get_deployment_events(db_session, deployment.id)

    assert updated_deployment is not None
    assert updated_deployment.status == "failed"
    assert "[redacted-token]" in str(updated_deployment.metadata_json)
    assert any(event.event_type == "runtime_reported" and event.level == "error" for event in events)
    assert any(event.event_type == "status_changed" and event.level == "error" for event in events)
