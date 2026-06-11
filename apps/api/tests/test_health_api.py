from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.contracts import (
    AUDIT_EVENT_INCIDENT_ACKNOWLEDGED,
    AUDIT_EVENT_INCIDENT_CLOSED,
    AUDIT_EVENT_INCIDENT_RESOLVED,
)
from app.core.security import REDACTED_SECRET_VALUE
from app.models.agent import Agent
from app.models.audit_event import AuditEvent
from app.models.node import Node
from app.services.health_service import create_incident, record_health_snapshot
from app.services.token_utils import hash_token


def _create_agent(
    db_session: Session,
    *,
    name: str = "health-agent",
    status: str = "online",
) -> Agent:
    now = datetime(2026, 6, 11, 11, 0, tzinfo=UTC)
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

    agent = Agent(
        node_id=node.id,
        name=name,
        version="0.1.0",
        status=status,
        token_hash=hash_token(f"fb_agent_{uuid4().hex}"),
        last_seen_at=now,
        registered_at=now,
    )
    db_session.add(agent)
    db_session.commit()
    db_session.refresh(agent)
    return agent


def _create_alert_rule_via_api(
    client: TestClient,
    *,
    agent_id: UUID,
    name: str = "Agent stale",
    metadata: dict[str, object] | None = None,
) -> dict[str, object]:
    response = client.post(
        "/api/v1/alert-rules",
        json={
            "name": name,
            "rule_type": "agent_stale",
            "severity": "warning",
            "target_type": "agent",
            "target_id": str(agent_id),
            "enabled": True,
            "threshold": {"stale_after_seconds": 120},
            "cooldown_seconds": 300,
            "metadata": metadata or {},
        },
    )
    assert response.status_code == 201
    return response.json()


def test_alert_rule_endpoints_create_list_detail_patch_and_delete_disable_work(
    client: TestClient,
    db_session: Session,
) -> None:
    agent = _create_agent(db_session)

    create_response = client.post(
        "/api/v1/alert-rules",
        json={
            "name": "Agent stale",
            "rule_type": "agent_stale",
            "severity": "warning",
            "target_type": "agent",
            "target_id": str(agent.id),
            "enabled": True,
            "threshold": {"stale_after_seconds": 120},
            "cooldown_seconds": 300,
            "metadata": {
                "plain": "ok",
                "join_token": "fb_join_health_secret",
            },
        },
    )
    rule_id = create_response.json()["id"]
    list_response = client.get("/api/v1/alert-rules?limit=50")
    detail_response = client.get(f"/api/v1/alert-rules/{rule_id}")
    disable_response = client.patch(
        f"/api/v1/alert-rules/{rule_id}",
        json={"enabled": False},
    )
    enable_response = client.patch(
        f"/api/v1/alert-rules/{rule_id}",
        json={"enabled": True},
    )
    delete_response = client.delete(f"/api/v1/alert-rules/{rule_id}")
    deleted_detail_response = client.get(f"/api/v1/alert-rules/{rule_id}")

    assert create_response.status_code == 201
    assert create_response.json()["target_id"] == str(agent.id)
    assert create_response.json()["threshold"] == {"stale_after_seconds": 120}
    assert create_response.json()["cooldown_seconds"] == 300
    assert REDACTED_SECRET_VALUE in create_response.text
    assert "fb_join_health_secret" not in create_response.text
    assert list_response.status_code == 200
    assert detail_response.status_code == 200
    assert disable_response.status_code == 200
    assert enable_response.status_code == 200
    assert delete_response.status_code == 204
    assert deleted_detail_response.status_code == 200
    assert list_response.json()[0]["id"] == rule_id
    assert detail_response.json()["id"] == rule_id
    assert disable_response.json()["enabled"] is False
    assert enable_response.json()["enabled"] is True
    assert deleted_detail_response.json()["enabled"] is False


@pytest.mark.parametrize(
    "payload",
    [
        {
            "name": "Reserved rule",
            "rule_type": "external_url_down",
            "severity": "warning",
            "target_type": "agent",
            "target_id": None,
            "threshold": {"stale_after_seconds": 120},
            "cooldown_seconds": 300,
        },
        {
            "name": "Unknown rule",
            "rule_type": "made_up_rule",
            "severity": "warning",
            "target_type": "agent",
            "target_id": None,
            "threshold": {"stale_after_seconds": 120},
            "cooldown_seconds": 300,
        },
        {
            "name": "Dangerous threshold",
            "rule_type": "agent_stale",
            "severity": "warning",
            "target_type": "agent",
            "target_id": None,
            "threshold": {"command": "curl http://example.invalid"},
            "cooldown_seconds": 300,
        },
        {
            "name": "Bad severity",
            "rule_type": "agent_stale",
            "severity": "page",
            "target_type": "agent",
            "target_id": None,
            "threshold": {"stale_after_seconds": 120},
            "cooldown_seconds": 300,
        },
        {
            "name": "Bad target",
            "rule_type": "agent_stale",
            "severity": "warning",
            "target_type": "external_host",
            "target_id": None,
            "threshold": {"stale_after_seconds": 120},
            "cooldown_seconds": 300,
        },
    ],
)
def test_alert_rule_create_rejects_invalid_payloads(
    client: TestClient,
    payload: dict[str, object],
) -> None:
    response = client.post("/api/v1/alert-rules", json=payload)

    assert response.status_code == 400
    assert "detail" in response.json()


def test_alert_rule_create_rejects_unknown_target_id(
    client: TestClient,
) -> None:
    response = client.post(
        "/api/v1/alert-rules",
        json={
            "name": "Missing target",
            "rule_type": "agent_stale",
            "severity": "warning",
            "target_type": "agent",
            "target_id": str(uuid4()),
            "threshold": {"stale_after_seconds": 120},
            "cooldown_seconds": 300,
        },
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "agent target not found."


def test_health_snapshot_service_and_query_endpoints_return_latest_redacted_target_health(
    client: TestClient,
    db_session: Session,
) -> None:
    agent = _create_agent(db_session, name="snapshot-agent")
    first = record_health_snapshot(
        db_session,
        target_type="agent",
        target_id=agent.id,
        status="degraded",
        summary="Agent reported stale heartbeat.",
        observed_at=datetime(2026, 6, 11, 11, 0, tzinfo=UTC),
        source="agent",
        metadata={"plain": "ok", "join_token": "fb_join_snapshot_secret"},
    )
    second = record_health_snapshot(
        db_session,
        target_type="agent",
        target_id=agent.id,
        status="healthy",
        summary="Agent heartbeat recovered.",
        observed_at=datetime(2026, 6, 11, 11, 5, tzinfo=UTC),
        source="agent",
        metadata={"plain": "ok", "api_key": "snapshot-secret"},
    )

    list_response = client.get(
        f"/api/v1/health/snapshots?target_type=agent&target_id={agent.id}&limit=50"
    )
    latest_response = client.get(f"/api/v1/health/targets/agent/{agent.id}/latest")

    assert first.metadata_json["plain"] == "ok"
    assert REDACTED_SECRET_VALUE in first.metadata_json.values()
    assert second.metadata_json["plain"] == "ok"
    assert REDACTED_SECRET_VALUE in second.metadata_json.values()
    assert list_response.status_code == 200
    assert latest_response.status_code == 200
    assert latest_response.json()["id"] == str(second.id)
    assert latest_response.json()["status"] == "healthy"
    assert latest_response.json()["summary"] == "Agent heartbeat recovered."
    assert len(list_response.json()) == 2
    assert list_response.json()[0]["id"] == str(second.id)
    assert list_response.json()[1]["id"] == str(first.id)
    assert "snapshot-secret" not in latest_response.text
    assert "fb_join_snapshot_secret" not in list_response.text


def test_incident_service_and_api_cover_lifecycle_events_audit_and_redaction(
    client: TestClient,
    db_session: Session,
) -> None:
    agent = _create_agent(db_session, name="incident-agent")
    rule = _create_alert_rule_via_api(
        client,
        agent_id=agent.id,
        metadata={"plain": "ok", "api_key": "rule-secret"},
    )
    incident = create_incident(
        db_session,
        rule_id=UUID(str(rule["id"])),
        title="Agent stale incident",
        summary="Heartbeat lag exceeded threshold.",
        metadata={"plain": "ok", "join_token": "fb_join_incident_secret"},
    )

    list_response = client.get("/api/v1/incidents?limit=50")
    detail_response = client.get(f"/api/v1/incidents/{incident.id}")
    acknowledge_response = client.post(
        f"/api/v1/incidents/{incident.id}/acknowledge",
        json={"metadata": {"plain": "ok", "api_key": "ack-secret"}},
    )
    acknowledge_events_response = client.get(f"/api/v1/incidents/{incident.id}/events")
    resolve_response = client.post(f"/api/v1/incidents/{incident.id}/resolve", json={})
    close_response = client.post(f"/api/v1/incidents/{incident.id}/close")
    final_events_response = client.get(f"/api/v1/incidents/{incident.id}/events")

    audit_events = list(
        db_session.scalars(
            select(AuditEvent)
            .where(AuditEvent.resource_id == str(incident.id))
            .order_by(AuditEvent.created_at.asc(), AuditEvent.id.asc())
        ).all()
    )

    assert incident.status == "open"
    assert incident.metadata_json["plain"] == "ok"
    assert REDACTED_SECRET_VALUE in incident.metadata_json.values()
    assert "fb_join_incident_secret" not in detail_response.text
    assert list_response.status_code == 200
    assert detail_response.status_code == 200
    assert acknowledge_response.status_code == 200
    assert acknowledge_response.json()["status"] == "acknowledged"
    assert resolve_response.status_code == 200
    assert resolve_response.json()["status"] == "resolved"
    assert close_response.status_code == 200
    assert close_response.json()["status"] == "closed"
    assert list_response.json()[0]["id"] == str(incident.id)
    assert detail_response.json()["id"] == str(incident.id)
    assert acknowledge_events_response.status_code == 200
    assert [event["event_type"] for event in acknowledge_events_response.json()] == [
        "created",
        "acknowledged",
    ]
    assert final_events_response.status_code == 200
    assert [event["event_type"] for event in final_events_response.json()] == [
        "created",
        "acknowledged",
        "resolved",
        "closed",
    ]
    assert "ack-secret" not in acknowledge_events_response.text
    assert REDACTED_SECRET_VALUE in acknowledge_events_response.text
    assert {event.event_type for event in audit_events} >= {
        AUDIT_EVENT_INCIDENT_ACKNOWLEDGED,
        AUDIT_EVENT_INCIDENT_RESOLVED,
        AUDIT_EVENT_INCIDENT_CLOSED,
    }


def test_incident_actions_preserve_canonical_transition_metadata(
    client: TestClient,
    db_session: Session,
) -> None:
    agent = _create_agent(db_session, name="metadata-incident-agent")
    rule = _create_alert_rule_via_api(client, agent_id=agent.id, name="Metadata transition")
    incident = create_incident(
        db_session,
        rule_id=UUID(str(rule["id"])),
        title="Transition metadata must stay canonical",
    )

    response = client.post(
        f"/api/v1/incidents/{incident.id}/acknowledge",
        json={
            "metadata": {
                "old_status": "closed",
                "new_status": "open",
                "plain": "ok",
                "api_key": "should-be-redacted",
            }
        },
    )
    events_response = client.get(f"/api/v1/incidents/{incident.id}/events")

    assert response.status_code == 200
    assert events_response.status_code == 200
    event = events_response.json()[-1]
    assert event["event_type"] == "acknowledged"
    assert event["metadata"]["old_status"] == "open"
    assert event["metadata"]["new_status"] == "acknowledged"
    assert event["metadata"]["plain"] == "ok"
    assert "should-be-redacted" not in events_response.text


def test_incident_lifecycle_rejects_forbidden_transition(
    client: TestClient,
    db_session: Session,
) -> None:
    agent = _create_agent(db_session, name="forbidden-incident-agent")
    rule = _create_alert_rule_via_api(client, agent_id=agent.id, name="Forbidden transition")
    incident = create_incident(
        db_session,
        rule_id=UUID(str(rule["id"])),
        title="Cannot close open incident",
    )

    response = client.post(f"/api/v1/incidents/{incident.id}/close", json={})
    detail_response = client.get(f"/api/v1/incidents/{incident.id}")

    assert response.status_code == 400
    assert "not allowed" in response.json()["detail"]
    assert detail_response.status_code == 200
    assert detail_response.json()["status"] == "open"
