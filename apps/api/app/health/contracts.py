from __future__ import annotations

import ipaddress
import math
import re
from collections.abc import Mapping, Sequence
from typing import Any

from app.audit.contracts import contains_sensitive_audit_key
from app.core.security import REDACTED_KEY_TEMPLATE, REDACTED_SECRET_VALUE, sanitize_text

HEALTH_TARGET_TYPE_NODE = "node"
HEALTH_TARGET_TYPE_AGENT = "agent"
HEALTH_TARGET_TYPE_DEPLOYMENT = "deployment"
HEALTH_TARGET_TYPE_GATEWAY_ROUTE = "gateway_route"
HEALTH_TARGET_TYPE_BACKUP_RUN = "backup_run"
HEALTH_TARGET_TYPE_RESTORE_RUN = "restore_run"

HEALTH_TARGET_TYPE_EXTERNAL_URL = "external_url"
HEALTH_TARGET_TYPE_EXTERNAL_HOST = "external_host"
HEALTH_TARGET_TYPE_CUSTOM_TCP = "custom_tcp"
HEALTH_TARGET_TYPE_CUSTOM_COMMAND = "custom_command"

HEALTH_TARGET_TYPES = frozenset(
    {
        HEALTH_TARGET_TYPE_NODE,
        HEALTH_TARGET_TYPE_AGENT,
        HEALTH_TARGET_TYPE_DEPLOYMENT,
        HEALTH_TARGET_TYPE_GATEWAY_ROUTE,
        HEALTH_TARGET_TYPE_BACKUP_RUN,
        HEALTH_TARGET_TYPE_RESTORE_RUN,
    }
)

RESERVED_HEALTH_TARGET_TYPES = frozenset(
    {
        HEALTH_TARGET_TYPE_EXTERNAL_URL,
        HEALTH_TARGET_TYPE_EXTERNAL_HOST,
        HEALTH_TARGET_TYPE_CUSTOM_TCP,
        HEALTH_TARGET_TYPE_CUSTOM_COMMAND,
    }
)

KNOWN_HEALTH_TARGET_TYPES = HEALTH_TARGET_TYPES | RESERVED_HEALTH_TARGET_TYPES

HEALTH_STATUS_UNKNOWN = "unknown"
HEALTH_STATUS_HEALTHY = "healthy"
HEALTH_STATUS_DEGRADED = "degraded"
HEALTH_STATUS_UNHEALTHY = "unhealthy"
HEALTH_STATUS_STALE = "stale"
HEALTH_STATUS_CHECKING = "checking"
HEALTH_STATUS_CHECK_FAILED = "check_failed"
HEALTH_STATUS_NOT_APPLICABLE = "not_applicable"

HEALTH_STATUSES = frozenset(
    {
        HEALTH_STATUS_UNKNOWN,
        HEALTH_STATUS_HEALTHY,
        HEALTH_STATUS_DEGRADED,
        HEALTH_STATUS_UNHEALTHY,
        HEALTH_STATUS_STALE,
        HEALTH_STATUS_CHECKING,
        HEALTH_STATUS_CHECK_FAILED,
        HEALTH_STATUS_NOT_APPLICABLE,
    }
)

ALERT_SEVERITY_INFO = "info"
ALERT_SEVERITY_WARNING = "warning"
ALERT_SEVERITY_CRITICAL = "critical"
ALERT_SEVERITY_EMERGENCY = "emergency"

ALERT_SEVERITIES = frozenset(
    {
        ALERT_SEVERITY_INFO,
        ALERT_SEVERITY_WARNING,
        ALERT_SEVERITY_CRITICAL,
    }
)

RESERVED_ALERT_SEVERITIES = frozenset({ALERT_SEVERITY_EMERGENCY})
KNOWN_ALERT_SEVERITIES = ALERT_SEVERITIES | RESERVED_ALERT_SEVERITIES

ALERT_SOURCE_NODE = "node"
ALERT_SOURCE_AGENT = "agent"
ALERT_SOURCE_DEPLOYMENT = "deployment"
ALERT_SOURCE_GATEWAY_ROUTE = "gateway_route"
ALERT_SOURCE_BACKUP_RUN = "backup_run"
ALERT_SOURCE_RESTORE_RUN = "restore_run"
ALERT_SOURCE_SYSTEM = "system"

ALERT_SOURCES = frozenset(
    {
        ALERT_SOURCE_NODE,
        ALERT_SOURCE_AGENT,
        ALERT_SOURCE_DEPLOYMENT,
        ALERT_SOURCE_GATEWAY_ROUTE,
        ALERT_SOURCE_BACKUP_RUN,
        ALERT_SOURCE_RESTORE_RUN,
        ALERT_SOURCE_SYSTEM,
    }
)

ALERT_RULE_TYPE_AGENT_STALE = "agent_stale"
ALERT_RULE_TYPE_NODE_CPU_HIGH = "node_cpu_high"
ALERT_RULE_TYPE_NODE_MEMORY_HIGH = "node_memory_high"
ALERT_RULE_TYPE_NODE_DISK_HIGH = "node_disk_high"
ALERT_RULE_TYPE_DEPLOYMENT_NOT_RUNNING = "deployment_not_running"
ALERT_RULE_TYPE_GATEWAY_ROUTE_UNREACHABLE = "gateway_route_unreachable"
ALERT_RULE_TYPE_BACKUP_FAILED = "backup_failed"
ALERT_RULE_TYPE_RESTORE_FAILED = "restore_failed"
ALERT_RULE_TYPE_JOB_FAILED = "job_failed"

ALERT_RULE_TYPE_CUSTOM_EXPRESSION = "custom_expression"
ALERT_RULE_TYPE_CUSTOM_QUERY = "custom_query"
ALERT_RULE_TYPE_CUSTOM_COMMAND = "custom_command"
ALERT_RULE_TYPE_EXTERNAL_URL_DOWN = "external_url_down"

ALERT_RULE_TYPES = frozenset(
    {
        ALERT_RULE_TYPE_AGENT_STALE,
        ALERT_RULE_TYPE_NODE_CPU_HIGH,
        ALERT_RULE_TYPE_NODE_MEMORY_HIGH,
        ALERT_RULE_TYPE_NODE_DISK_HIGH,
        ALERT_RULE_TYPE_DEPLOYMENT_NOT_RUNNING,
        ALERT_RULE_TYPE_GATEWAY_ROUTE_UNREACHABLE,
        ALERT_RULE_TYPE_BACKUP_FAILED,
        ALERT_RULE_TYPE_RESTORE_FAILED,
        ALERT_RULE_TYPE_JOB_FAILED,
    }
)

RESERVED_ALERT_RULE_TYPES = frozenset(
    {
        ALERT_RULE_TYPE_CUSTOM_EXPRESSION,
        ALERT_RULE_TYPE_CUSTOM_QUERY,
        ALERT_RULE_TYPE_CUSTOM_COMMAND,
        ALERT_RULE_TYPE_EXTERNAL_URL_DOWN,
    }
)

KNOWN_ALERT_RULE_TYPES = ALERT_RULE_TYPES | RESERVED_ALERT_RULE_TYPES

INCIDENT_STATUS_OPEN = "open"
INCIDENT_STATUS_ACKNOWLEDGED = "acknowledged"
INCIDENT_STATUS_RESOLVED = "resolved"
INCIDENT_STATUS_MUTED = "muted"
INCIDENT_STATUS_CLOSED = "closed"
INCIDENT_STATUS_UNKNOWN = "unknown"

INCIDENT_STATUSES = frozenset(
    {
        INCIDENT_STATUS_OPEN,
        INCIDENT_STATUS_ACKNOWLEDGED,
        INCIDENT_STATUS_RESOLVED,
        INCIDENT_STATUS_MUTED,
        INCIDENT_STATUS_CLOSED,
        INCIDENT_STATUS_UNKNOWN,
    }
)

ALLOWED_INCIDENT_STATUS_TRANSITIONS = {
    INCIDENT_STATUS_OPEN: frozenset(
        {
            INCIDENT_STATUS_ACKNOWLEDGED,
            INCIDENT_STATUS_RESOLVED,
            INCIDENT_STATUS_MUTED,
        }
    ),
    INCIDENT_STATUS_ACKNOWLEDGED: frozenset({INCIDENT_STATUS_RESOLVED}),
    INCIDENT_STATUS_MUTED: frozenset({INCIDENT_STATUS_RESOLVED}),
    INCIDENT_STATUS_RESOLVED: frozenset({INCIDENT_STATUS_CLOSED}),
    INCIDENT_STATUS_CLOSED: frozenset(),
    INCIDENT_STATUS_UNKNOWN: frozenset(),
}

_CAMEL_CASE_BOUNDARY_PATTERN = re.compile(r"([a-z0-9])([A-Z])")
_KEY_SPLIT_PATTERN = re.compile(r"[^a-z0-9]+")
_URL_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*://")

_DANGEROUS_PROBE_SINGLE_PART_KEYS = {
    "arg",
    "args",
    "cidr",
    "command",
    "header",
    "headers",
    "host",
    "hostname",
    "ip",
    "password",
    "port",
    "ports",
    "script",
    "secret",
    "shell",
    "token",
    "url",
}
_DANGEROUS_PROBE_MULTI_PART_KEYS = {
    ("api", "key"),
}


def validate_health_target_type(value: object) -> str:
    candidate = _validate_named_value(value, field_name="Health target type")
    if candidate in HEALTH_TARGET_TYPES:
        return candidate
    if candidate in RESERVED_HEALTH_TARGET_TYPES:
        raise ValueError(
            f"Health target type '{candidate}' is reserved and not available in Stage 16A."
        )
    raise ValueError(f"Unsupported health target type '{candidate}'.")


def validate_health_status(value: object) -> str:
    candidate = _validate_named_value(value, field_name="Health status")
    if candidate not in HEALTH_STATUSES:
        raise ValueError(f"Unknown health status '{candidate}'.")
    return candidate


def validate_alert_severity(value: object) -> str:
    candidate = _validate_named_value(value, field_name="Alert severity")
    if candidate in ALERT_SEVERITIES:
        return candidate
    if candidate in RESERVED_ALERT_SEVERITIES:
        raise ValueError(
            f"Alert severity '{candidate}' is reserved and not available in Stage 16A."
        )
    raise ValueError(f"Unknown alert severity '{candidate}'.")


def validate_alert_source(value: object) -> str:
    candidate = _validate_named_value(value, field_name="Alert source")
    if candidate not in ALERT_SOURCES:
        raise ValueError(f"Unknown alert source '{candidate}'.")
    return candidate


def validate_alert_rule_type(value: object) -> str:
    candidate = _validate_named_value(value, field_name="Alert rule type")
    if candidate in ALERT_RULE_TYPES:
        return candidate
    if candidate in RESERVED_ALERT_RULE_TYPES:
        raise ValueError(
            f"Alert rule type '{candidate}' is reserved and not available in Stage 16A."
        )
    raise ValueError(f"Unsupported alert rule type '{candidate}'.")


def validate_incident_status(value: object) -> str:
    candidate = _validate_named_value(value, field_name="Incident status")
    if candidate not in INCIDENT_STATUSES:
        raise ValueError(f"Unknown incident status '{candidate}'.")
    return candidate


def validate_incident_status_transition(
    old_status: object,
    new_status: object,
) -> tuple[str, str]:
    previous = validate_incident_status(old_status)
    current = validate_incident_status(new_status)

    if previous == current:
        return previous, current
    if current in ALLOWED_INCIDENT_STATUS_TRANSITIONS.get(previous, frozenset()):
        return previous, current

    raise ValueError(f"Incident status transition '{previous}' -> '{current}' is not allowed.")


def contains_dangerous_probe_key(key: object) -> bool:
    parts = _key_parts(key)
    if not parts:
        return False
    if any(part in _DANGEROUS_PROBE_SINGLE_PART_KEYS for part in parts):
        return True
    return any(
        (parts[index], parts[index + 1]) in _DANGEROUS_PROBE_MULTI_PART_KEYS
        for index in range(len(parts) - 1)
    )


def validate_probe_definition_shape(payload: object) -> dict[str, Any]:
    if payload is None:
        return {}
    if not isinstance(payload, Mapping):
        raise ValueError("Probe definition must be a JSON object.")
    return _validate_probe_mapping(payload, path=())


def redact_alert_payload(payload: object) -> dict[str, Any]:
    if payload is None:
        return {}
    if not isinstance(payload, Mapping):
        raise ValueError("Alert payload must be a JSON object.")
    return _sanitize_health_payload_mapping(payload)


def redact_incident_payload(payload: object) -> dict[str, Any]:
    if payload is None:
        return {}
    if not isinstance(payload, Mapping):
        raise ValueError("Incident payload must be a JSON object.")
    return _sanitize_health_payload_mapping(payload)


def _validate_probe_mapping(payload: Mapping[str, Any], *, path: tuple[str, ...]) -> dict[str, Any]:
    validated: dict[str, Any] = {}
    for raw_key, raw_value in payload.items():
        if not isinstance(raw_key, str):
            raise ValueError("Probe definition keys must be strings.")
        key = raw_key.strip()
        if not key:
            raise ValueError("Probe definition keys must be non-empty strings.")
        if contains_dangerous_probe_key(key):
            raise ValueError(f"Probe definition field '{_format_probe_path(path + (key,))}' is not allowed.")
        validated[key] = _validate_probe_value(raw_value, path=path + (key,))
    return validated


def _validate_probe_value(value: Any, *, path: tuple[str, ...]) -> Any:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("Probe definition numeric values must be finite.")
        return value
    if isinstance(value, str):
        candidate = value.strip()
        if _looks_like_url(candidate):
            raise ValueError(
                f"Probe definition field '{_format_probe_path(path)}' must not contain arbitrary URL values."
            )
        if _looks_like_ip_or_cidr(candidate):
            raise ValueError(
                f"Probe definition field '{_format_probe_path(path)}' must not contain arbitrary IP or CIDR values."
            )
        return candidate
    if isinstance(value, Mapping):
        return _validate_probe_mapping(value, path=path)
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray, memoryview)):
        return [_validate_probe_value(item, path=path) for item in value]
    if isinstance(value, (bytes, bytearray, memoryview)):
        raise ValueError("Probe definition cannot contain binary data.")
    if isinstance(value, BaseException):
        raise ValueError("Probe definition cannot contain exception instances.")
    raise ValueError("Probe definition values must be JSON-compatible.")


def _looks_like_url(value: str) -> bool:
    if not value:
        return False
    return bool(_URL_PATTERN.match(value))


def _looks_like_ip_or_cidr(value: str) -> bool:
    if not value:
        return False
    try:
        ipaddress.ip_address(value)
    except ValueError:
        pass
    else:
        return True

    try:
        ipaddress.ip_network(value, strict=False)
    except ValueError:
        return False
    return "/" in value


def _sanitize_health_payload_mapping(payload: Mapping[str, Any]) -> dict[str, Any]:
    sanitized: dict[str, Any] = {}
    redacted_key_count = 0
    for raw_key, raw_value in payload.items():
        key = str(raw_key)
        if contains_sensitive_audit_key(key):
            redacted_key_count += 1
            sanitized[REDACTED_KEY_TEMPLATE.format(index=redacted_key_count)] = REDACTED_SECRET_VALUE
            continue
        sanitized[key] = _sanitize_health_payload_value(raw_value)
    return sanitized


def _sanitize_health_payload_value(value: Any) -> Any:
    if isinstance(value, str):
        return sanitize_text(value)
    if isinstance(value, Mapping):
        return _sanitize_health_payload_mapping(value)
    if isinstance(value, list):
        return [_sanitize_health_payload_value(item) for item in value]
    return value


def _validate_named_value(value: object, *, field_name: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field_name} must be a string.")
    candidate = value.strip()
    if not candidate:
        raise ValueError(f"{field_name} is required.")
    return candidate


def _format_probe_path(path: tuple[str, ...]) -> str:
    if not path:
        return "<root>"
    return ".".join(path)


def _key_parts(key: object) -> list[str]:
    candidate = str(key).strip()
    if not candidate:
        return []
    normalized = _CAMEL_CASE_BOUNDARY_PATTERN.sub(r"\1_\2", candidate)
    return [part for part in _KEY_SPLIT_PATTERN.split(normalized.lower()) if part]
