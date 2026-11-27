from __future__ import annotations

import json
import math
import re
from collections.abc import Mapping, Sequence
from typing import Any

from app.core.security import REDACTED_SECRET_VALUE, sanitize_text

AUDIT_REQUEST_ID_HEADER = "X-Request-ID"
AUDIT_CORRELATION_ID_HEADER = "X-Correlation-ID"
AUDIT_METADATA_MAX_BYTES = 16 * 1024
AUDIT_IDENTIFIER_MAX_LENGTH = 128
AUDIT_REFERENCE_MAX_LENGTH = 255
AUDIT_ACTOR_DISPLAY_MAX_LENGTH = 255
AUDIT_IP_ADDRESS_MAX_LENGTH = 255
AUDIT_USER_AGENT_MAX_LENGTH = 1024
AUDIT_MESSAGE_MAX_LENGTH = 2000

AUDIT_ACTOR_TYPE_USER = "user"
AUDIT_ACTOR_TYPE_AGENT = "agent"
AUDIT_ACTOR_TYPE_SYSTEM = "system"
AUDIT_ACTOR_TYPE_ANONYMOUS = "anonymous"
AUDIT_ACTOR_TYPE_UNKNOWN = "unknown"

AUDIT_ACTOR_TYPES = frozenset(
    {
        AUDIT_ACTOR_TYPE_USER,
        AUDIT_ACTOR_TYPE_AGENT,
        AUDIT_ACTOR_TYPE_SYSTEM,
        AUDIT_ACTOR_TYPE_ANONYMOUS,
        AUDIT_ACTOR_TYPE_UNKNOWN,
    }
)

AUDIT_RESOURCE_TYPE_NODE = "node"
AUDIT_RESOURCE_TYPE_AGENT = "agent"
AUDIT_RESOURCE_TYPE_JOB = "job"
AUDIT_RESOURCE_TYPE_DEPLOYMENT = "deployment"
AUDIT_RESOURCE_TYPE_GATEWAY_ROUTE = "gateway_route"
AUDIT_RESOURCE_TYPE_APP_TEMPLATE = "app_template"
AUDIT_RESOURCE_TYPE_BACKUP_POLICY = "backup_policy"
AUDIT_RESOURCE_TYPE_BACKUP_RUN = "backup_run"
AUDIT_RESOURCE_TYPE_RESTORE_RUN = "restore_run"
AUDIT_RESOURCE_TYPE_INCIDENT = "incident"
AUDIT_RESOURCE_TYPE_SECRET = "secret"
AUDIT_RESOURCE_TYPE_USER = "user"
AUDIT_RESOURCE_TYPE_SESSION = "session"
AUDIT_RESOURCE_TYPE_AUTH = "auth"
AUDIT_RESOURCE_TYPE_SYSTEM = "system"

AUDIT_RESOURCE_TYPES = frozenset(
    {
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
)

AUDIT_OUTCOME_SUCCESS = "success"
AUDIT_OUTCOME_FAILURE = "failure"
AUDIT_OUTCOME_DENIED = "denied"
AUDIT_OUTCOME_VALIDATION_ERROR = "validation_error"
AUDIT_OUTCOME_NOT_FOUND = "not_found"
AUDIT_OUTCOME_CONFLICT = "conflict"
AUDIT_OUTCOME_CANCELLED = "cancelled"
AUDIT_OUTCOME_UNKNOWN = "unknown"

AUDIT_OUTCOMES = frozenset(
    {
        AUDIT_OUTCOME_SUCCESS,
        AUDIT_OUTCOME_FAILURE,
        AUDIT_OUTCOME_DENIED,
        AUDIT_OUTCOME_VALIDATION_ERROR,
        AUDIT_OUTCOME_NOT_FOUND,
        AUDIT_OUTCOME_CONFLICT,
        AUDIT_OUTCOME_CANCELLED,
        AUDIT_OUTCOME_UNKNOWN,
    }
)

AUDIT_SEVERITY_DEBUG = "debug"
AUDIT_SEVERITY_INFO = "info"
AUDIT_SEVERITY_WARNING = "warning"
AUDIT_SEVERITY_ERROR = "error"
AUDIT_SEVERITY_CRITICAL = "critical"

AUDIT_SEVERITIES = frozenset(
    {
        AUDIT_SEVERITY_DEBUG,
        AUDIT_SEVERITY_INFO,
        AUDIT_SEVERITY_WARNING,
        AUDIT_SEVERITY_ERROR,
        AUDIT_SEVERITY_CRITICAL,
    }
)

AUDIT_EVENT_AUTH_LOGIN_SUCCESS = "auth.login_success"
AUDIT_EVENT_AUTH_LOGIN_FAILURE = "auth.login_failure"
AUDIT_EVENT_AUTH_LOGOUT = "auth.logout"
AUDIT_EVENT_AUTH_SESSION_EXPIRED = "auth.session_expired"
AUDIT_EVENT_AUTH_ACCESS_DENIED = "auth.access_denied"

AUDIT_EVENT_SECRET_CREATED = "secret.created"
AUDIT_EVENT_SECRET_DELETED = "secret.deleted"
AUDIT_EVENT_SECRET_USED_FOR_DEPLOYMENT = "secret.used_for_deployment"
AUDIT_EVENT_SECRET_ACCESS_DENIED = "secret.access_denied"

AUDIT_EVENT_AGENT_REGISTERED = "agent.registered"
AUDIT_EVENT_AGENT_HEARTBEAT_RECEIVED = "agent.heartbeat_received"
AUDIT_EVENT_AGENT_METRICS_RECEIVED = "agent.metrics_received"
AUDIT_EVENT_AGENT_HOST_INFO_RECEIVED = "agent.host_info_received"
AUDIT_EVENT_AGENT_JOB_POLLED = "agent.job_polled"
AUDIT_EVENT_AGENT_JOB_POLLED_V2 = "agent.job.polled"
AUDIT_EVENT_AGENT_JOB_STARTED = "agent.job.started"
AUDIT_EVENT_AGENT_JOB_COMPLETED = "agent.job.completed"
AUDIT_EVENT_AGENT_JOB_FAILED = "agent.job.failed"
AUDIT_EVENT_AGENT_JOB_REJECTED = "agent.job.rejected"
AUDIT_EVENT_AGENT_RUNTIME_ACTION_STARTED = "agent.runtime.action_started"
AUDIT_EVENT_AGENT_RUNTIME_ACTION_COMPLETED = "agent.runtime.action_completed"
AUDIT_EVENT_AGENT_RUNTIME_ACTION_FAILED = "agent.runtime.action_failed"
AUDIT_EVENT_AGENT_BACKUP_STARTED = "agent.backup.started"
AUDIT_EVENT_AGENT_BACKUP_COMPLETED = "agent.backup.completed"
AUDIT_EVENT_AGENT_BACKUP_FAILED = "agent.backup.failed"
AUDIT_EVENT_AGENT_RESTORE_STARTED = "agent.restore.started"
AUDIT_EVENT_AGENT_RESTORE_COMPLETED = "agent.restore.completed"
AUDIT_EVENT_AGENT_RESTORE_FAILED = "agent.restore.failed"

AUDIT_EVENT_JOB_CREATED = "job.created"
AUDIT_EVENT_JOB_DISPATCHED = "job.dispatched"
AUDIT_EVENT_JOB_STARTED = "job.started"
AUDIT_EVENT_JOB_COMPLETED = "job.completed"
AUDIT_EVENT_JOB_FAILED = "job.failed"
AUDIT_EVENT_JOB_REJECTED = "job.rejected"
AUDIT_EVENT_JOB_CANCELLED = "job.cancelled"

AUDIT_EVENT_DEPLOYMENT_CREATED = "deployment.created"
AUDIT_EVENT_DEPLOYMENT_UPDATED = "deployment.updated"
AUDIT_EVENT_DEPLOYMENT_REMOVED = "deployment.removed"
AUDIT_EVENT_DEPLOYMENT_LIFECYCLE_REQUESTED = "deployment.lifecycle_requested"
AUDIT_EVENT_DEPLOYMENT_LIFECYCLE_COMPLETED = "deployment.lifecycle_completed"
AUDIT_EVENT_DEPLOYMENT_LIFECYCLE_FAILED = "deployment.lifecycle_failed"

AUDIT_EVENT_BACKUP_POLICY_CREATED = "backup.policy_created"
AUDIT_EVENT_BACKUP_RUN_CREATED = "backup.run_created"
AUDIT_EVENT_BACKUP_RUN_COMPLETED = "backup.run_completed"
AUDIT_EVENT_BACKUP_RUN_FAILED = "backup.run_failed"
AUDIT_EVENT_BACKUP_VERIFIED = "backup.verified"
AUDIT_EVENT_RESTORE_RUN_CREATED = "restore.run_created"
AUDIT_EVENT_RESTORE_RUN_COMPLETED = "restore.run_completed"
AUDIT_EVENT_RESTORE_RUN_FAILED = "restore.run_failed"

AUDIT_EVENT_INCIDENT_ACKNOWLEDGED = "incident.acknowledged"
AUDIT_EVENT_INCIDENT_RESOLVED = "incident.resolved"
AUDIT_EVENT_INCIDENT_CLOSED = "incident.closed"

AUDIT_EVENT_GATEWAY_ROUTE_CREATED = "gateway_route.created"
AUDIT_EVENT_GATEWAY_ROUTE_APPLIED = "gateway_route.applied"
AUDIT_EVENT_GATEWAY_ROUTE_DISABLED = "gateway_route.disabled"
AUDIT_EVENT_GATEWAY_ROUTE_REMOVED = "gateway_route.removed"
AUDIT_EVENT_GATEWAY_ROUTE_APPLY_FAILED = "gateway_route.apply_failed"

AUTH_AUDIT_EVENT_TYPES = frozenset(
    {
        AUDIT_EVENT_AUTH_LOGIN_SUCCESS,
        AUDIT_EVENT_AUTH_LOGIN_FAILURE,
        AUDIT_EVENT_AUTH_LOGOUT,
        AUDIT_EVENT_AUTH_SESSION_EXPIRED,
        AUDIT_EVENT_AUTH_ACCESS_DENIED,
    }
)

SECRET_AUDIT_EVENT_TYPES = frozenset(
    {
        AUDIT_EVENT_SECRET_CREATED,
        AUDIT_EVENT_SECRET_DELETED,
        AUDIT_EVENT_SECRET_USED_FOR_DEPLOYMENT,
        AUDIT_EVENT_SECRET_ACCESS_DENIED,
    }
)

AGENT_AUDIT_EVENT_TYPES = frozenset(
    {
        AUDIT_EVENT_AGENT_REGISTERED,
        AUDIT_EVENT_AGENT_HEARTBEAT_RECEIVED,
        AUDIT_EVENT_AGENT_METRICS_RECEIVED,
        AUDIT_EVENT_AGENT_HOST_INFO_RECEIVED,
        AUDIT_EVENT_AGENT_JOB_POLLED,
        AUDIT_EVENT_AGENT_JOB_POLLED_V2,
        AUDIT_EVENT_AGENT_JOB_STARTED,
        AUDIT_EVENT_AGENT_JOB_COMPLETED,
        AUDIT_EVENT_AGENT_JOB_FAILED,
        AUDIT_EVENT_AGENT_JOB_REJECTED,
        AUDIT_EVENT_AGENT_RUNTIME_ACTION_STARTED,
        AUDIT_EVENT_AGENT_RUNTIME_ACTION_COMPLETED,
        AUDIT_EVENT_AGENT_RUNTIME_ACTION_FAILED,
        AUDIT_EVENT_AGENT_BACKUP_STARTED,
        AUDIT_EVENT_AGENT_BACKUP_COMPLETED,
        AUDIT_EVENT_AGENT_BACKUP_FAILED,
        AUDIT_EVENT_AGENT_RESTORE_STARTED,
        AUDIT_EVENT_AGENT_RESTORE_COMPLETED,
        AUDIT_EVENT_AGENT_RESTORE_FAILED,
    }
)

JOB_AUDIT_EVENT_TYPES = frozenset(
    {
        AUDIT_EVENT_JOB_CREATED,
        AUDIT_EVENT_JOB_DISPATCHED,
        AUDIT_EVENT_JOB_STARTED,
        AUDIT_EVENT_JOB_COMPLETED,
        AUDIT_EVENT_JOB_FAILED,
        AUDIT_EVENT_JOB_REJECTED,
        AUDIT_EVENT_JOB_CANCELLED,
    }
)

DEPLOYMENT_AUDIT_EVENT_TYPES = frozenset(
    {
        AUDIT_EVENT_DEPLOYMENT_CREATED,
        AUDIT_EVENT_DEPLOYMENT_UPDATED,
        AUDIT_EVENT_DEPLOYMENT_REMOVED,
        AUDIT_EVENT_DEPLOYMENT_LIFECYCLE_REQUESTED,
        AUDIT_EVENT_DEPLOYMENT_LIFECYCLE_COMPLETED,
        AUDIT_EVENT_DEPLOYMENT_LIFECYCLE_FAILED,
    }
)

BACKUP_AND_RESTORE_AUDIT_EVENT_TYPES = frozenset(
    {
        AUDIT_EVENT_BACKUP_POLICY_CREATED,
        AUDIT_EVENT_BACKUP_RUN_CREATED,
        AUDIT_EVENT_BACKUP_RUN_COMPLETED,
        AUDIT_EVENT_BACKUP_RUN_FAILED,
        AUDIT_EVENT_BACKUP_VERIFIED,
        AUDIT_EVENT_RESTORE_RUN_CREATED,
        AUDIT_EVENT_RESTORE_RUN_COMPLETED,
        AUDIT_EVENT_RESTORE_RUN_FAILED,
    }
)

GATEWAY_AUDIT_EVENT_TYPES = frozenset(
    {
        AUDIT_EVENT_GATEWAY_ROUTE_CREATED,
        AUDIT_EVENT_GATEWAY_ROUTE_APPLIED,
        AUDIT_EVENT_GATEWAY_ROUTE_DISABLED,
        AUDIT_EVENT_GATEWAY_ROUTE_REMOVED,
        AUDIT_EVENT_GATEWAY_ROUTE_APPLY_FAILED,
    }
)

HEALTH_AUDIT_EVENT_TYPES = frozenset(
    {
        AUDIT_EVENT_INCIDENT_ACKNOWLEDGED,
        AUDIT_EVENT_INCIDENT_RESOLVED,
        AUDIT_EVENT_INCIDENT_CLOSED,
    }
)

AUDIT_EVENT_TYPES = frozenset().union(
    AUTH_AUDIT_EVENT_TYPES,
    SECRET_AUDIT_EVENT_TYPES,
    AGENT_AUDIT_EVENT_TYPES,
    JOB_AUDIT_EVENT_TYPES,
    DEPLOYMENT_AUDIT_EVENT_TYPES,
    BACKUP_AND_RESTORE_AUDIT_EVENT_TYPES,
    GATEWAY_AUDIT_EVENT_TYPES,
    HEALTH_AUDIT_EVENT_TYPES,
)

AUDIT_EVENT_TYPE_PATTERN = re.compile(r"^[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)+$")
_AUDIT_IDENTIFIER_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$")
_AUDIT_CONTROL_CHAR_PATTERN = re.compile(r"[\x00-\x1F\x7F]")
_AUDIT_KEY_SPLIT_PATTERN = re.compile(r"[^a-z0-9]+")
_AUDIT_CAMEL_CASE_BOUNDARY_PATTERN = re.compile(r"([a-z0-9])([A-Z])")
_TRACEBACK_PATTERN = re.compile(r"Traceback \(most recent call last\):", re.IGNORECASE)
_SENSITIVE_INLINE_VALUE_PATTERN = re.compile(
    r"\b(?:authorization|cookie|session|password|secret|token|credential|api[_-]?key|private[_-]?key)\b\s*[:=]",
    re.IGNORECASE,
)
_BEARER_TOKEN_PATTERN = re.compile(r"\bbearer\s+[A-Za-z0-9._-]{8,}", re.IGNORECASE)

_SENSITIVE_AUDIT_SINGLE_PART_KEYS = {
    "token",
    "secret",
    "password",
    "credential",
    "session",
    "cookie",
    "authorization",
    "plaintext",
    "ciphertext",
}
_SENSITIVE_AUDIT_MULTI_PART_KEYS = {
    ("api", "key"),
    ("private", "key"),
    ("agent", "token"),
    ("join", "token"),
    ("token", "hash"),
    ("encrypted", "value"),
    ("session", "token"),
}


def validate_audit_event_type(value: object) -> str:
    candidate = _validate_named_value(value, field_name="Audit event type")
    if not AUDIT_EVENT_TYPE_PATTERN.fullmatch(candidate):
        raise ValueError("Audit event type must use dot-separated lowercase segments.")
    if candidate not in AUDIT_EVENT_TYPES:
        raise ValueError(f"Unknown audit event type '{candidate}'.")
    return candidate


def validate_audit_actor_type(value: object) -> str:
    candidate = _validate_named_value(value, field_name="Audit actor type")
    if candidate not in AUDIT_ACTOR_TYPES:
        raise ValueError(f"Unknown audit actor type '{candidate}'.")
    return candidate


def validate_audit_resource_type(value: object) -> str:
    candidate = _validate_named_value(value, field_name="Audit resource type")
    if candidate not in AUDIT_RESOURCE_TYPES:
        raise ValueError(f"Unknown audit resource type '{candidate}'.")
    return candidate


def validate_audit_outcome(value: object) -> str:
    candidate = _validate_named_value(value, field_name="Audit outcome")
    if candidate not in AUDIT_OUTCOMES:
        raise ValueError(f"Unknown audit outcome '{candidate}'.")
    return candidate


def validate_audit_severity(value: object) -> str:
    if value is None:
        return AUDIT_SEVERITY_INFO
    candidate = _validate_named_value(value, field_name="Audit severity")
    if candidate not in AUDIT_SEVERITIES:
        raise ValueError(f"Unknown audit severity '{candidate}'.")
    return candidate


def sanitize_correlation_id(
    value: object,
    *,
    header_name: str = AUDIT_CORRELATION_ID_HEADER,
) -> str | None:
    return _sanitize_audit_identifier(value, field_name=header_name)


def sanitize_request_id(value: object) -> str | None:
    return _sanitize_audit_identifier(value, field_name=AUDIT_REQUEST_ID_HEADER)


def sanitize_audit_message(value: object) -> str:
    candidate = _validate_named_value(value, field_name="Audit message")
    return sanitize_text(
        _sanitize_audit_string(candidate),
        max_length=AUDIT_MESSAGE_MAX_LENGTH,
    )


def sanitize_audit_optional_text(
    value: object,
    *,
    field_name: str,
    max_length: int,
) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"{field_name} must be a string.")
    candidate = value.strip()
    if not candidate:
        return None
    if _AUDIT_CONTROL_CHAR_PATTERN.search(candidate):
        raise ValueError(f"{field_name} contains unsafe control characters.")
    if len(candidate) > max_length:
        raise ValueError(f"{field_name} exceeds max length of {max_length}.")
    return sanitize_text(candidate, max_length=max_length)


def contains_sensitive_audit_key(key: object) -> bool:
    parts = _audit_key_parts(key)
    if not parts:
        return False
    if any(part in _SENSITIVE_AUDIT_SINGLE_PART_KEYS for part in parts):
        return True
    return any(
        (parts[index], parts[index + 1]) in _SENSITIVE_AUDIT_MULTI_PART_KEYS
        for index in range(len(parts) - 1)
    )


def redact_audit_metadata(data: object) -> dict[str, Any]:
    if data is None:
        return {}
    if not isinstance(data, Mapping):
        raise ValueError("Audit metadata must be a JSON object.")
    return _sanitize_audit_mapping(data)


def validate_audit_metadata(data: object) -> dict[str, Any]:
    sanitized = redact_audit_metadata(data)
    serialized = json.dumps(
        sanitized,
        allow_nan=False,
        ensure_ascii=True,
        separators=(",", ":"),
        sort_keys=True,
    )
    if len(serialized.encode("utf-8")) > AUDIT_METADATA_MAX_BYTES:
        raise ValueError(
            f"Audit metadata exceeds the {AUDIT_METADATA_MAX_BYTES} byte serialized size limit."
        )
    return sanitized


def validate_audit_reference(
    value: object,
    *,
    field_name: str,
) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"{field_name} must be a string.")
    candidate = value.strip()
    if not candidate:
        return None
    if _AUDIT_CONTROL_CHAR_PATTERN.search(candidate):
        raise ValueError(f"{field_name} contains unsafe control characters.")
    if len(candidate) > AUDIT_REFERENCE_MAX_LENGTH:
        raise ValueError(f"{field_name} exceeds max length of {AUDIT_REFERENCE_MAX_LENGTH}.")
    return candidate


def _sanitize_audit_identifier(
    value: object,
    *,
    field_name: str,
) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"{field_name} must be a string.")

    candidate = value.strip()
    if not candidate:
        return None
    if _AUDIT_CONTROL_CHAR_PATTERN.search(candidate):
        raise ValueError(f"{field_name} contains unsafe control characters.")
    if len(candidate) > AUDIT_IDENTIFIER_MAX_LENGTH:
        raise ValueError(f"{field_name} exceeds max length of {AUDIT_IDENTIFIER_MAX_LENGTH}.")
    if not _AUDIT_IDENTIFIER_PATTERN.fullmatch(candidate):
        raise ValueError(
            f"{field_name} must contain only letters, numbers, '.', '_', ':', '/', or '-'."
        )
    return candidate


def _sanitize_audit_mapping(data: Mapping[str, Any]) -> dict[str, Any]:
    sanitized: dict[str, Any] = {}
    for raw_key, raw_value in data.items():
        if not isinstance(raw_key, str):
            raise ValueError("Audit metadata keys must be strings.")
        key = raw_key.strip()
        if not key:
            raise ValueError("Audit metadata keys must be non-empty strings.")
        if _AUDIT_CONTROL_CHAR_PATTERN.search(key):
            raise ValueError("Audit metadata keys contain unsafe control characters.")
        if contains_sensitive_audit_key(key):
            sanitized[key] = REDACTED_SECRET_VALUE
            continue
        sanitized[key] = _sanitize_audit_value(raw_value)
    return sanitized


def _sanitize_audit_value(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("Audit metadata floats must be finite JSON numbers.")
        return value
    if isinstance(value, str):
        return _sanitize_audit_string(value)
    if isinstance(value, Mapping):
        return _sanitize_audit_mapping(value)
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray, memoryview)):
        return [_sanitize_audit_value(item) for item in value]
    if isinstance(value, (bytes, bytearray, memoryview)):
        raise ValueError("Audit metadata cannot contain binary data.")
    if isinstance(value, BaseException):
        raise ValueError("Audit metadata cannot store raw exception objects.")
    raise ValueError("Audit metadata values must be JSON-compatible.")


def _sanitize_audit_string(value: str) -> str:
    candidate = value.strip()
    if not candidate:
        return ""
    if _TRACEBACK_PATTERN.search(candidate):
        return REDACTED_SECRET_VALUE
    if _SENSITIVE_INLINE_VALUE_PATTERN.search(candidate):
        return REDACTED_SECRET_VALUE
    if _BEARER_TOKEN_PATTERN.search(candidate):
        return REDACTED_SECRET_VALUE
    if _AUDIT_CONTROL_CHAR_PATTERN.search(candidate):
        return REDACTED_SECRET_VALUE
    return sanitize_text(candidate)


def _validate_named_value(value: object, *, field_name: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field_name} must be a string.")
    candidate = value.strip()
    if not candidate:
        raise ValueError(f"{field_name} is required.")
    return candidate


def _audit_key_parts(key: object) -> list[str]:
    candidate = str(key).strip()
    if not candidate:
        return []
    normalized = _AUDIT_CAMEL_CASE_BOUNDARY_PATTERN.sub(r"\1_\2", candidate)
    return [part for part in _AUDIT_KEY_SPLIT_PATTERN.split(normalized.lower()) if part]
