from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.core.security import REDACTED_SECRET_VALUE
from app.health.contracts import (
    ALERT_RULE_TYPES,
    ALERT_SEVERITIES,
    HEALTH_STATUSES,
    INCIDENT_STATUS_ACKNOWLEDGED,
    INCIDENT_STATUS_CLOSED,
    INCIDENT_STATUS_MUTED,
    INCIDENT_STATUS_OPEN,
    INCIDENT_STATUS_RESOLVED,
    redact_alert_payload,
    validate_alert_severity,
    validate_health_status,
    validate_incident_status_transition,
    validate_probe_definition_shape,
)
from app.schemas.health import AlertEvent, AlertRule, HealthCheck
from app.services import health_service
from app.services.health_exceptions import HealthValidationError


def test_health_status_constants_are_accepted() -> None:
    assert {validate_health_status(status) for status in HEALTH_STATUSES} == set(HEALTH_STATUSES)


def test_unknown_health_status_is_rejected() -> None:
    with pytest.raises(ValueError, match="Unknown health status"):
        validate_health_status("broken")


def test_alert_severity_constants_are_accepted() -> None:
    assert {validate_alert_severity(severity) for severity in ALERT_SEVERITIES} == set(ALERT_SEVERITIES)


def test_unknown_alert_severity_is_rejected() -> None:
    with pytest.raises(ValueError, match="Unknown alert severity"):
        validate_alert_severity("severe")


def test_allowed_incident_transitions_are_accepted() -> None:
    assert validate_incident_status_transition(INCIDENT_STATUS_OPEN, INCIDENT_STATUS_ACKNOWLEDGED) == (
        INCIDENT_STATUS_OPEN,
        INCIDENT_STATUS_ACKNOWLEDGED,
    )
    assert validate_incident_status_transition(INCIDENT_STATUS_OPEN, INCIDENT_STATUS_RESOLVED) == (
        INCIDENT_STATUS_OPEN,
        INCIDENT_STATUS_RESOLVED,
    )
    assert validate_incident_status_transition(INCIDENT_STATUS_OPEN, INCIDENT_STATUS_MUTED) == (
        INCIDENT_STATUS_OPEN,
        INCIDENT_STATUS_MUTED,
    )
    assert validate_incident_status_transition(INCIDENT_STATUS_ACKNOWLEDGED, INCIDENT_STATUS_RESOLVED) == (
        INCIDENT_STATUS_ACKNOWLEDGED,
        INCIDENT_STATUS_RESOLVED,
    )
    assert validate_incident_status_transition(INCIDENT_STATUS_MUTED, INCIDENT_STATUS_RESOLVED) == (
        INCIDENT_STATUS_MUTED,
        INCIDENT_STATUS_RESOLVED,
    )
    assert validate_incident_status_transition(INCIDENT_STATUS_RESOLVED, INCIDENT_STATUS_CLOSED) == (
        INCIDENT_STATUS_RESOLVED,
        INCIDENT_STATUS_CLOSED,
    )


@pytest.mark.parametrize(
    ("old_status", "new_status"),
    [
        (INCIDENT_STATUS_CLOSED, INCIDENT_STATUS_OPEN),
        (INCIDENT_STATUS_RESOLVED, INCIDENT_STATUS_OPEN),
        (INCIDENT_STATUS_ACKNOWLEDGED, "unknown"),
    ],
)
def test_forbidden_incident_transitions_are_rejected(old_status: str, new_status: str) -> None:
    with pytest.raises(ValueError, match="transition"):
        validate_incident_status_transition(old_status, new_status)


def test_reserved_health_target_types_are_rejected_for_active_checks() -> None:
    with pytest.raises(ValidationError, match="reserved"):
        HealthCheck.model_validate(
            {
                "target_type": "external_url",
                "target_id": "target-1",
                "status": "unknown",
                "probe_definition": {"deployment_id": "dep-1"},
            }
        )


def test_reserved_alert_rule_types_are_rejected_for_active_rules() -> None:
    with pytest.raises(ValidationError, match="reserved"):
        AlertRule.model_validate(
            {
                "rule_type": "custom_command",
                "target_type": "deployment",
                "target_id": "dep-1",
                "severity": "warning",
                "definition": {"deployment_id": "dep-1"},
            }
        )


def test_probe_definition_rejects_command_fields() -> None:
    with pytest.raises(ValueError, match="command"):
        validate_probe_definition_shape({"command": "curl http://localhost:8080/health"})


def test_probe_definition_rejects_arbitrary_url_values() -> None:
    with pytest.raises(ValueError, match="URL"):
        validate_probe_definition_shape({"deployment_id": "dep-1", "reference": "https://example.com/health"})


def test_probe_definition_rejects_secret_like_fields() -> None:
    with pytest.raises(ValueError, match="agent_token"):
        validate_probe_definition_shape({"deployment_id": "dep-1", "agent_token": "fb_agent_secret"})


def test_alert_payload_redaction_uses_stage14_redaction_helpers() -> None:
    payload = redact_alert_payload(
        {
            "authorization": "Bearer abcdefghijklmnop",
            "note": "agent token fb_agent_registered_secret",
            "nested": {
                "api_key": "super-secret",
                "plain": "ok",
            },
        }
    )

    assert "authorization" not in payload
    assert payload["note"] == "agent token [redacted-token]"
    assert payload["nested"]["plain"] == "ok"
    assert any(key.startswith("[redacted-key-") for key in payload)
    assert REDACTED_SECRET_VALUE in str(payload)


def test_alert_event_schema_redacts_sensitive_payload_keys() -> None:
    event = AlertEvent.model_validate(
        {
            "rule_type": next(iter(ALERT_RULE_TYPES)),
            "source": "deployment",
            "severity": "critical",
            "target_type": "deployment",
            "target_id": "deployment-1",
            "message": "Deployment alert for fb_agent_runtime_secret",
            "payload": {
                "join_token": "fb_join_secret",
                "plain": "ok",
            },
            "created_at": datetime(2026, 6, 11, 12, 0, tzinfo=UTC),
        }
    )

    assert event.message == "Deployment alert for [redacted-token]"
    assert event.payload["plain"] == "ok"
    assert any(key.startswith("[redacted-key-") for key in event.payload)


def test_ingest_agent_health_snapshots_validates_entire_batch_before_persisting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    agent_id = uuid4()
    other_agent_id = uuid4()
    recorded_snapshots: list[dict[str, object]] = []

    monkeypatch.setattr(
        health_service,
        "authenticate_agent",
        lambda db, *, agent_id, agent_token: SimpleNamespace(id=agent_id, node_id=uuid4()),
    )

    def fake_record_health_snapshot(db, **kwargs):
        recorded_snapshots.append(kwargs)
        return kwargs

    monkeypatch.setattr(health_service, "record_health_snapshot", fake_record_health_snapshot)
    monkeypatch.setattr(
        health_service,
        "evaluate_alert_rules",
        lambda db, now=None: (_ for _ in ()).throw(AssertionError("evaluation should not run after validation fails")),
    )

    with pytest.raises(HealthValidationError, match="itself"):
        health_service.ingest_agent_health_snapshots(
            db=object(),
            agent_id=agent_id,
            agent_token="fb_agent_test",
            snapshots=[
                {
                    "target_type": "agent",
                    "target_id": str(agent_id),
                    "status": "healthy",
                },
                {
                    "target_type": "agent",
                    "target_id": str(other_agent_id),
                    "status": "healthy",
                },
            ],
        )

    assert recorded_snapshots == []
