import json
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from app.audit.contracts import (
    AGENT_AUDIT_EVENT_TYPES,
    AUDIT_ACTOR_TYPE_AGENT,
    AUDIT_ACTOR_TYPE_ANONYMOUS,
    AUDIT_ACTOR_TYPE_SYSTEM,
    AUDIT_ACTOR_TYPE_UNKNOWN,
    AUDIT_ACTOR_TYPE_USER,
    AUDIT_ACTOR_TYPES,
    AUDIT_CORRELATION_ID_HEADER,
    AUDIT_EVENT_INCIDENT_ACKNOWLEDGED,
    AUDIT_EVENT_INCIDENT_CLOSED,
    AUDIT_EVENT_INCIDENT_RESOLVED,
    AUDIT_EVENT_TYPE_PATTERN,
    AUDIT_EVENT_TYPES,
    AUDIT_METADATA_MAX_BYTES,
    AUDIT_OUTCOME_CANCELLED,
    AUDIT_OUTCOME_CONFLICT,
    AUDIT_OUTCOME_DENIED,
    AUDIT_OUTCOME_FAILURE,
    AUDIT_OUTCOME_NOT_FOUND,
    AUDIT_OUTCOME_SUCCESS,
    AUDIT_OUTCOME_UNKNOWN,
    AUDIT_OUTCOME_VALIDATION_ERROR,
    AUDIT_OUTCOMES,
    AUDIT_REQUEST_ID_HEADER,
    AUDIT_RESOURCE_TYPE_AGENT,
    AUDIT_RESOURCE_TYPE_APP_TEMPLATE,
    AUDIT_RESOURCE_TYPE_AUTH,
    AUDIT_RESOURCE_TYPE_BACKUP_POLICY,
    AUDIT_RESOURCE_TYPE_BACKUP_RUN,
    AUDIT_RESOURCE_TYPE_DEPLOYMENT,
    AUDIT_RESOURCE_TYPE_GATEWAY_ROUTE,
    AUDIT_RESOURCE_TYPE_INCIDENT,
    AUDIT_RESOURCE_TYPE_JOB,
    AUDIT_RESOURCE_TYPE_NODE,
    AUDIT_RESOURCE_TYPE_RESTORE_RUN,
    AUDIT_RESOURCE_TYPE_SECRET,
    AUDIT_RESOURCE_TYPE_SESSION,
    AUDIT_RESOURCE_TYPE_SYSTEM,
    AUDIT_RESOURCE_TYPE_USER,
    AUDIT_RESOURCE_TYPES,
    AUDIT_SEVERITIES,
    AUDIT_SEVERITY_CRITICAL,
    AUDIT_SEVERITY_DEBUG,
    AUDIT_SEVERITY_ERROR,
    AUDIT_SEVERITY_INFO,
    AUDIT_SEVERITY_WARNING,
    AUTH_AUDIT_EVENT_TYPES,
    BACKUP_AND_RESTORE_AUDIT_EVENT_TYPES,
    DEPLOYMENT_AUDIT_EVENT_TYPES,
    GATEWAY_AUDIT_EVENT_TYPES,
    HEALTH_AUDIT_EVENT_TYPES,
    JOB_AUDIT_EVENT_TYPES,
    REDACTED_SECRET_VALUE,
    SECRET_AUDIT_EVENT_TYPES,
    redact_audit_metadata,
    sanitize_audit_message,
    sanitize_correlation_id,
    sanitize_request_id,
    validate_audit_metadata,
)
from app.schemas.audit import AuditActor, AuditEvent, AuditResource


def test_actor_type_constants_exist() -> None:
    assert AUDIT_ACTOR_TYPES == {
        AUDIT_ACTOR_TYPE_USER,
        AUDIT_ACTOR_TYPE_AGENT,
        AUDIT_ACTOR_TYPE_SYSTEM,
        AUDIT_ACTOR_TYPE_ANONYMOUS,
        AUDIT_ACTOR_TYPE_UNKNOWN,
    }


def test_resource_type_constants_exist() -> None:
    assert AUDIT_RESOURCE_TYPES == {
        AUDIT_RESOURCE_TYPE_NODE,
        AUDIT_RESOURCE_TYPE_AGENT,
        AUDIT_RESOURCE_TYPE_JOB,
        AUDIT_RESOURCE_TYPE_DEPLOYMENT,
        AUDIT_RESOURCE_TYPE_GATEWAY_ROUTE,
        AUDIT_RESOURCE_TYPE_APP_TEMPLATE,
        AUDIT_RESOURCE_TYPE_BACKUP_POLICY,
        AUDIT_RESOURCE_TYPE_BACKUP_RUN,
        AUDIT_RESOURCE_TYPE_RESTORE_RUN,
        AUDIT_RESOURCE_TYPE_INCIDENT,
        AUDIT_RESOURCE_TYPE_SECRET,
        AUDIT_RESOURCE_TYPE_USER,
        AUDIT_RESOURCE_TYPE_SESSION,
        AUDIT_RESOURCE_TYPE_AUTH,
        AUDIT_RESOURCE_TYPE_SYSTEM,
    }


def test_outcome_constants_exist() -> None:
    assert AUDIT_OUTCOMES == {
        AUDIT_OUTCOME_SUCCESS,
        AUDIT_OUTCOME_FAILURE,
        AUDIT_OUTCOME_DENIED,
        AUDIT_OUTCOME_VALIDATION_ERROR,
        AUDIT_OUTCOME_NOT_FOUND,
        AUDIT_OUTCOME_CONFLICT,
        AUDIT_OUTCOME_CANCELLED,
        AUDIT_OUTCOME_UNKNOWN,
    }


def test_severity_constants_exist() -> None:
    assert AUDIT_SEVERITIES == {
        AUDIT_SEVERITY_DEBUG,
        AUDIT_SEVERITY_INFO,
        AUDIT_SEVERITY_WARNING,
        AUDIT_SEVERITY_ERROR,
        AUDIT_SEVERITY_CRITICAL,
    }


def test_event_type_taxonomy_exists_and_follows_naming_convention() -> None:
    required_event_types = {
        "auth.login_success",
        "auth.login_failure",
        "auth.logout",
        "auth.session_expired",
        "auth.access_denied",
        "secret.created",
        "secret.deleted",
        "secret.used_for_deployment",
        "secret.access_denied",
        "agent.registered",
        "agent.heartbeat_received",
        "agent.metrics_received",
        "agent.host_info_received",
        "agent.job_polled",
        "agent.job.polled",
        "agent.job.started",
        "agent.job.completed",
        "agent.job.failed",
        "agent.job.rejected",
        "agent.runtime.action_started",
        "agent.runtime.action_completed",
        "agent.runtime.action_failed",
        "agent.backup.started",
        "agent.backup.completed",
        "agent.backup.failed",
        "agent.restore.started",
        "agent.restore.completed",
        "agent.restore.failed",
        "job.created",
        "job.dispatched",
        "job.started",
        "job.completed",
        "job.failed",
        "job.rejected",
        "job.cancelled",
        "deployment.created",
        "deployment.updated",
        "deployment.removed",
        "deployment.lifecycle_requested",
        "deployment.lifecycle_completed",
        "deployment.lifecycle_failed",
        "backup.policy_created",
        "backup.run_created",
        "backup.run_completed",
        "backup.run_failed",
        "backup.verified",
        "restore.run_created",
        "restore.run_completed",
        "restore.run_failed",
        "incident.acknowledged",
        "incident.resolved",
        "incident.closed",
        "gateway_route.created",
        "gateway_route.applied",
        "gateway_route.disabled",
        "gateway_route.removed",
        "gateway_route.apply_failed",
    }

    assert required_event_types <= AUDIT_EVENT_TYPES
    assert AUTH_AUDIT_EVENT_TYPES <= AUDIT_EVENT_TYPES
    assert SECRET_AUDIT_EVENT_TYPES <= AUDIT_EVENT_TYPES
    assert AGENT_AUDIT_EVENT_TYPES <= AUDIT_EVENT_TYPES
    assert JOB_AUDIT_EVENT_TYPES <= AUDIT_EVENT_TYPES
    assert DEPLOYMENT_AUDIT_EVENT_TYPES <= AUDIT_EVENT_TYPES
    assert BACKUP_AND_RESTORE_AUDIT_EVENT_TYPES <= AUDIT_EVENT_TYPES
    assert GATEWAY_AUDIT_EVENT_TYPES <= AUDIT_EVENT_TYPES
    assert HEALTH_AUDIT_EVENT_TYPES <= AUDIT_EVENT_TYPES
    assert all(AUDIT_EVENT_TYPE_PATTERN.fullmatch(event_type) for event_type in AUDIT_EVENT_TYPES)


def test_audit_actor_and_resource_models_accept_valid_values() -> None:
    actor = AuditActor(actor_type="user", actor_id="user-123")
    resource = AuditResource(resource_type="deployment", resource_id="deployment-123")

    assert actor.model_dump() == {"actor_type": "user", "actor_id": "user-123"}
    assert resource.model_dump() == {
        "resource_type": "deployment",
        "resource_id": "deployment-123",
    }


def test_audit_event_schema_accepts_valid_event_and_sanitizes_sensitive_content() -> None:
    event = AuditEvent(
        event_type="deployment.created",
        actor_type="user",
        actor_id="user-123",
        resource_type="deployment",
        resource_id="deployment-123",
        outcome="success",
        severity="info",
        correlation_id=" req-123 ",
        request_id="request-123",
        message="Deployment created for fb_agent_runtime_secret",
        metadata={
            "deployment_name": "whoami-demo",
            "admin_password": "super-secret",
            "note": "dispatched by fb_agent_runtime_secret",
            "nested": [
                {"authorization_header": "Bearer abcdefghijklmnop"},
                {"session_cookie": "sessionid=123"},
                {"plain": "ok"},
            ],
        },
        created_at=datetime(2026, 5, 23, 12, 0, tzinfo=UTC),
    )

    assert event.correlation_id == "req-123"
    assert event.request_id == "request-123"
    assert event.message == "Deployment created for [redacted-token]"
    assert event.metadata == {
        "deployment_name": "whoami-demo",
        "admin_password": REDACTED_SECRET_VALUE,
        "note": "dispatched by [redacted-token]",
        "nested": [
            {"authorization_header": REDACTED_SECRET_VALUE},
            {"session_cookie": REDACTED_SECRET_VALUE},
            {"plain": "ok"},
        ],
    }


@pytest.mark.parametrize(
    ("field", "value", "expected_message"),
    [
        ("actor_type", "robot", "Unknown audit actor type"),
        ("resource_type", "cluster", "Unknown audit resource type"),
        ("outcome", "partial", "Unknown audit outcome"),
        ("event_type", "deployment.created_now", "Unknown audit event type"),
    ],
)
def test_audit_event_schema_rejects_unknown_taxonomy_values(
    field: str,
    value: str,
    expected_message: str,
) -> None:
    payload = {
        "event_type": "deployment.created",
        "actor_type": "user",
        "resource_type": "deployment",
        "resource_id": "deployment-123",
        "outcome": "success",
        "message": "Deployment created",
        "metadata": {"deployment_name": "whoami-demo"},
        "created_at": datetime(2026, 5, 23, 12, 0, tzinfo=UTC),
    }
    payload[field] = value

    with pytest.raises(ValidationError, match=expected_message):
        AuditEvent(**payload)


@pytest.mark.parametrize(
    ("value", "header_name"),
    [
        ("request\n123", AUDIT_REQUEST_ID_HEADER),
        ("request\r123", AUDIT_REQUEST_ID_HEADER),
        ("request\x00", AUDIT_REQUEST_ID_HEADER),
        ("x" * 129, AUDIT_CORRELATION_ID_HEADER),
        ("bad value with spaces", AUDIT_CORRELATION_ID_HEADER),
    ],
)
def test_correlation_and_request_id_sanitizers_reject_unsafe_values(
    value: str,
    header_name: str,
) -> None:
    with pytest.raises(ValueError):
        if header_name == AUDIT_REQUEST_ID_HEADER:
            sanitize_request_id(value)
        else:
            sanitize_correlation_id(value, header_name=header_name)


def test_redact_audit_metadata_redacts_nested_secrets_and_preserves_harmless_fields() -> None:
    redacted = redact_audit_metadata(
        {
            "deployment_name": "whoami-demo",
            "admin_password": "super-secret",
            "nested": [
                {"api_key": "abc123"},
                {"join_token": "fb_join_secret"},
                {"plain": "ok"},
            ],
        }
    )

    assert redacted == {
        "deployment_name": "whoami-demo",
        "admin_password": REDACTED_SECRET_VALUE,
        "nested": [
            {"api_key": REDACTED_SECRET_VALUE},
            {"join_token": REDACTED_SECRET_VALUE},
            {"plain": "ok"},
        ],
    }


def test_validate_audit_metadata_enforces_size_limit() -> None:
    oversized = {"payload": "x" * (AUDIT_METADATA_MAX_BYTES + 1)}

    with pytest.raises(ValueError, match="serialized size limit"):
        validate_audit_metadata(oversized)


def test_validate_audit_metadata_removes_plaintext_token_like_values() -> None:
    sanitized = validate_audit_metadata(
        {
            "note": "job completed for fb_agent_registered_secret",
            "details": {
                "plain": "ok",
                "trace": "Traceback (most recent call last): boom",
            },
        }
    )
    serialized = json.dumps(sanitized, sort_keys=True)

    assert "fb_agent_registered_secret" not in serialized
    assert "[redacted-token]" in serialized
    assert REDACTED_SECRET_VALUE in serialized
    assert sanitized["details"]["plain"] == "ok"


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("Agent started for fb_agent_registered_secret", "Agent started for [redacted-token]"),
        ("authorization=Bearer abcdefghijklmnop", REDACTED_SECRET_VALUE),
        ("password: super-secret", REDACTED_SECRET_VALUE),
        ("Traceback (most recent call last): boom", REDACTED_SECRET_VALUE),
    ],
)
def test_sanitize_audit_message_redacts_inline_sensitive_content(
    message: str,
    expected: str,
) -> None:
    assert sanitize_audit_message(message) == expected


def test_validate_audit_metadata_rejects_non_string_keys() -> None:
    with pytest.raises(ValueError, match="keys must be strings"):
        validate_audit_metadata({1: "value"})
