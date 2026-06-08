from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.agent import Agent
from app.models.audit_event import AuditEvent
from app.models.node import Node
from app.services.token_utils import hash_token


def _create_agent(db_session: Session, *, name: str = "agent-audit") -> tuple[Agent, str]:
    now = datetime(2026, 6, 9, 12, 0, tzinfo=UTC)
    node = Node(
        name=f"{name}-{uuid4().hex[:6]}",
        hostname=name,
        role="worker",
        status="online",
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
        status="online",
        token_hash=hash_token(raw_token),
        last_seen_at=now,
        registered_at=now,
    )
    db_session.add(agent)
    db_session.commit()
    db_session.refresh(agent)
    return agent, raw_token


def _payload(agent: Agent, token: str, **overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "agent_id": str(agent.id),
        "agent_token": token,
        "event_type": "agent.job.started",
        "resource_type": "job",
        "resource_id": "job-123",
        "outcome": "success",
        "severity": "info",
        "correlation_id": "corr-job-123",
        "message": "Agent started job job-123.",
        "metadata": {"plain": "ok"},
    }
    payload.update(overrides)
    return payload


def test_agent_audit_event_submit_persists_agent_actor_and_updates_last_seen(client, db_session: Session) -> None:
    agent, token = _create_agent(db_session)
    previous_last_seen_at = agent.last_seen_at
    previous_node_last_seen_at = agent.node.last_seen_at if agent.node is not None else None

    response = client.post(
        "/api/v1/agents/audit-events",
        json=_payload(
            agent,
            token,
            metadata={
                "plain": "ok",
                "agent_token": token,
                "note": f"started by {token}",
            },
        ),
    )

    assert response.status_code == 201
    body = response.json()
    assert body["actor_type"] == "agent"
    assert body["actor_id"] == str(agent.id)
    assert body["actor_display"] == agent.name
    assert body["correlation_id"] == "corr-job-123"
    assert body["metadata"] == {
        "plain": "ok",
        "agent_token": "[REDACTED]",
        "note": f"started by [redacted-token]",
    }
    assert token not in response.text
    assert "token_hash" not in response.text

    db_session.refresh(agent)
    assert agent.last_seen_at is not None
    assert previous_last_seen_at is not None
    assert agent.last_seen_at >= previous_last_seen_at
    if agent.node is not None and previous_node_last_seen_at is not None:
        assert agent.node.last_seen_at is not None
        assert agent.node.last_seen_at >= previous_node_last_seen_at

    persisted = db_session.scalar(select(AuditEvent).where(AuditEvent.id == UUID(body["id"])))
    assert persisted is not None
    assert persisted.actor_type == "agent"
    assert persisted.actor_id == str(agent.id)
    assert persisted.correlation_id == "corr-job-123"


def test_agent_audit_event_submit_rejects_invalid_token(client, db_session: Session) -> None:
    agent, _ = _create_agent(db_session)

    response = client.post(
        "/api/v1/agents/audit-events",
        json=_payload(agent, "fb_agent_wrong_token"),
    )

    assert response.status_code == 401
    assert "fb_agent_wrong_token" not in response.text


def test_agent_audit_event_submit_returns_404_for_missing_agent(client) -> None:
    response = client.post(
        "/api/v1/agents/audit-events",
        json={
            "agent_id": str(uuid4()),
            "agent_token": "fb_agent_missing",
            "event_type": "agent.job.started",
            "resource_type": "job",
            "resource_id": "job-123",
            "outcome": "success",
            "message": "missing agent",
            "metadata": {},
        },
    )

    assert response.status_code == 404


@pytest.mark.parametrize(
    "extra_field",
    [
        {"actor_id": "malicious-actor"},
        {"actor_type": "user"},
    ],
)
def test_agent_audit_event_submit_rejects_client_supplied_actor_fields(
    client,
    db_session: Session,
    extra_field: dict[str, object],
) -> None:
    agent, token = _create_agent(db_session)

    response = client.post(
        "/api/v1/agents/audit-events",
        json=_payload(agent, token, **extra_field),
    )

    assert response.status_code == 400


def test_agent_audit_event_submit_redacts_sensitive_metadata_and_tracebacks(client, db_session: Session) -> None:
    agent, token = _create_agent(db_session)
    join_token = f"fb_join_{uuid4().hex}"

    response = client.post(
        "/api/v1/agents/audit-events",
        json=_payload(
            agent,
            token,
            event_type="agent.runtime.action_failed",
            resource_type="deployment",
            resource_id="deployment-123",
            outcome="failure",
            severity="error",
            message="Runtime action failed for deployment-123.",
            metadata={
                "join_token": join_token,
                "trace": "Traceback (most recent call last): secret exploded",
                "authorization_header": "Bearer abcdefghijklmnop",
                "plain": "ok",
            },
        ),
    )

    assert response.status_code == 201
    body = response.json()
    assert body["metadata"] == {
        "join_token": "[REDACTED]",
        "trace": "[REDACTED]",
        "authorization_header": "[REDACTED]",
        "plain": "ok",
    }
    assert token not in response.text
    assert join_token not in response.text
