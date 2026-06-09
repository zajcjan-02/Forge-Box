from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.authz import ROLE_VIEWER
from app.core.config import get_settings
from app.main import app
from app.models.agent import Agent
from app.models.node import Node
from app.schemas.audit import AuditEventCreate
from app.services.audit_events import record_audit_event
from app.services.auth import create_access_token, create_user
from app.services.deployments import create_pending_smoke_deployment
from app.services.token_utils import hash_token


def _auth_headers(
    db_session: Session,
    *,
    role: str,
    email: str | None = None,
) -> dict[str, str]:
    user = create_user(
        db_session,
        email=email or f"{role}-{uuid4().hex[:8]}@example.com",
        name=f"{role.title()} User",
        password="VerySecurePassword123",
        role=role,
    )
    access_token, _ = create_access_token(user, get_settings())
    return {"Authorization": f"Bearer {access_token}"}


def _create_agent(db_session: Session, *, name: str = "audit-agent") -> Agent:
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

    agent = Agent(
        node_id=node.id,
        name=name,
        version="0.1.0",
        status="online",
        token_hash=hash_token(f"fb_agent_{uuid4().hex}"),
        last_seen_at=now,
        registered_at=now,
    )
    db_session.add(agent)
    db_session.commit()
    db_session.refresh(agent)
    return agent


def test_request_context_headers_are_returned_and_unsafe_values_replaced(client) -> None:
    response = client.get(
        "/api/v1/auth/status",
        headers={
            "X-Request-ID": "bad value with spaces",
            "X-Correlation-ID": "bad\nvalue",
        },
    )

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] != "bad value with spaces"
    assert response.headers["X-Correlation-ID"] != "bad\nvalue"
    assert response.headers["X-Request-ID"]
    assert response.headers["X-Correlation-ID"]


def test_audit_event_api_requires_admin_user(configured_database: str, db_session: Session) -> None:
    del configured_database
    viewer_headers = _auth_headers(db_session, role=ROLE_VIEWER)

    with TestClient(app) as anonymous_client:
        anonymous_response = anonymous_client.get("/api/v1/audit-events")
        viewer_response = anonymous_client.get("/api/v1/audit-events", headers=viewer_headers)

    assert anonymous_response.status_code == 401
    assert viewer_response.status_code == 403


def test_secret_creation_records_redacted_audit_event(client) -> None:
    plaintext = "stage15b-secret-plaintext"

    create_response = client.post(
        "/api/v1/secrets",
        json={
            "name": f"stage15b-secret-{uuid4().hex[:8]}",
            "description": "Stage 15B secret",
            "value": plaintext,
            "scope": "global",
        },
    )
    secret_id = create_response.json()["id"]
    list_response = client.get("/api/v1/audit-events", params={"event_type": "secret.created", "resource_id": secret_id})

    assert create_response.status_code == 201
    assert list_response.status_code == 200
    assert len(list_response.json()) == 1
    event = list_response.json()[0]
    assert event["event_type"] == "secret.created"
    assert event["resource_id"] == secret_id
    assert event["metadata"]["scope"] == "global"
    assert plaintext not in list_response.text


def test_secret_creation_succeeds_when_audit_persistence_fails(client, monkeypatch) -> None:
    def _explode(*args, **kwargs):
        raise RuntimeError("audit insert exploded")

    monkeypatch.setattr("app.services.audit_events.record_audit_event_from_payload", _explode)

    response = client.post(
        "/api/v1/secrets",
        json={
            "name": f"stage15d-secret-{uuid4().hex[:8]}",
            "description": "Stage 15D secret",
            "value": "stage15d-secret-plaintext",
            "scope": "global",
        },
    )

    assert response.status_code == 201


def test_job_creation_records_audit_event(client, db_session: Session) -> None:
    agent = _create_agent(db_session)

    create_response = client.post(
        "/api/v1/jobs",
        json={"agent_id": str(agent.id), "type": "agent.ping", "payload": {}},
    )
    job_id = create_response.json()["id"]
    audit_response = client.get("/api/v1/audit-events", params={"event_type": "job.created", "resource_id": job_id})

    assert create_response.status_code == 201
    assert audit_response.status_code == 200
    assert len(audit_response.json()) == 1
    assert audit_response.json()[0]["metadata"]["job_type"] == "agent.ping"


def test_job_creation_succeeds_when_audit_persistence_fails(
    client,
    db_session: Session,
    monkeypatch,
) -> None:
    agent = _create_agent(db_session)

    def _explode(*args, **kwargs):
        raise RuntimeError("audit insert exploded")

    monkeypatch.setattr("app.services.audit_events.record_audit_event_from_payload", _explode)

    response = client.post(
        "/api/v1/jobs",
        json={"agent_id": str(agent.id), "type": "agent.ping", "payload": {}},
    )

    assert response.status_code == 201


def test_deployment_lifecycle_request_records_audit_event(client, db_session: Session) -> None:
    agent = _create_agent(db_session)
    deployment = create_pending_smoke_deployment(db_session, agent.id)

    action_response = client.post(f"/api/v1/deployments/{deployment.id}/refresh")
    audit_response = client.get(
        "/api/v1/audit-events",
        params={
            "event_type": "deployment.lifecycle_requested",
            "resource_id": str(deployment.id),
        },
    )

    assert action_response.status_code == 201
    assert audit_response.status_code == 200
    assert len(audit_response.json()) == 1
    assert audit_response.json()[0]["metadata"]["action"] == "refresh"


def test_audit_event_detail_redacts_sensitive_metadata_values(client, db_session: Session) -> None:
    event = record_audit_event(
        db_session,
        AuditEventCreate(
            event_type="job.created",
            actor_type="user",
            actor_id="user-123",
            actor_display="Audit User",
            resource_type="job",
            resource_id="job-123",
            outcome="success",
            severity="info",
            correlation_id="corr-123",
            request_id="req-123",
            message="Job created.",
            metadata={"password": "super-secret", "plain": "ok"},
            ip_address="127.0.0.1",
            user_agent="pytest",
        ),
    )

    response = client.get(f"/api/v1/audit-events/{event.id}")

    assert response.status_code == 200
    assert response.json()["metadata"]["password"] == "[REDACTED]"
    assert "super-secret" not in response.text


def test_missing_audit_event_returns_404(client) -> None:
    response = client.get(f"/api/v1/audit-events/{uuid4()}")

    assert response.status_code == 404
