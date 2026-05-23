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
    create_pending_smoke_deployment,
    get_deployment_events,
    list_deployments,
    mark_deployment_status,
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
    assert events[-1].metadata_json == {"token": "[redacted-token]"}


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
