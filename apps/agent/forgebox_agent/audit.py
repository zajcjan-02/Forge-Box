from __future__ import annotations

import json
import math
import re
from collections.abc import Mapping, Sequence
from typing import Any

from forgebox_agent.security import REDACTED_SECRET_VALUE, sanitize_text

AUDIT_REQUEST_ID_HEADER = "X-Request-ID"
AUDIT_CORRELATION_ID_HEADER = "X-Correlation-ID"
AUDIT_METADATA_MAX_BYTES = 16 * 1024
AUDIT_IDENTIFIER_MAX_LENGTH = 128
AUDIT_REFERENCE_MAX_LENGTH = 255
AUDIT_MESSAGE_MAX_LENGTH = 2000

AUDIT_OUTCOME_SUCCESS = "success"
AUDIT_OUTCOME_FAILURE = "failure"
AUDIT_OUTCOME_VALIDATION_ERROR = "validation_error"

AUDIT_SEVERITY_INFO = "info"
AUDIT_SEVERITY_WARNING = "warning"
AUDIT_SEVERITY_ERROR = "error"

AUDIT_RESOURCE_TYPE_JOB = "job"
AUDIT_RESOURCE_TYPE_DEPLOYMENT = "deployment"
AUDIT_RESOURCE_TYPE_BACKUP_RUN = "backup_run"
AUDIT_RESOURCE_TYPE_RESTORE_RUN = "restore_run"
AUDIT_RESOURCE_TYPE_SYSTEM = "system"

AUDIT_EVENT_AGENT_JOB_POLLED = "agent.job.polled"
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


def sanitize_correlation_id(
    value: object,
    *,
    header_name: str = AUDIT_CORRELATION_ID_HEADER,
) -> str | None:
    return _sanitize_audit_identifier(value, field_name=header_name)


def sanitize_request_id(value: object) -> str | None:
    return _sanitize_audit_identifier(value, field_name=AUDIT_REQUEST_ID_HEADER)


def sanitize_audit_message(value: object) -> str:
    if not isinstance(value, str):
        raise ValueError("Audit message must be a string.")
    candidate = value.strip()
    if not candidate:
        raise ValueError("Audit message is required.")
    if _AUDIT_CONTROL_CHAR_PATTERN.search(candidate):
        candidate = _AUDIT_CONTROL_CHAR_PATTERN.sub(" ", candidate)
    return sanitize_text(candidate)[:AUDIT_MESSAGE_MAX_LENGTH].rstrip()


def sanitize_audit_reference(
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


def _audit_key_parts(key: object) -> list[str]:
    candidate = str(key).strip()
    if not candidate:
        return []
    normalized = _AUDIT_CAMEL_CASE_BOUNDARY_PATTERN.sub(r"\1_\2", candidate)
    return [part for part in _AUDIT_KEY_SPLIT_PATTERN.split(normalized.lower()) if part]
