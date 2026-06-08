import re
from collections.abc import Mapping, Sequence
from typing import Any

REDACTED_KEY_TEMPLATE = "[redacted-key-{index}]"
REDACTED_TOKEN = "[redacted-token]"
REDACTED_SECRET_VALUE = "[REDACTED]"
TOKEN_PATTERN = re.compile(r"fb_(?:agent|join)_[A-Za-z0-9_-]+")
SENSITIVE_JSON_KEY_PATTERN = re.compile(
    r"(token|hash|password|secret|credential|plaintext|ciphertext|encrypted[_-]?value|api[_-]?key|private[_-]?key)",
    re.IGNORECASE,
)
_CAMEL_CASE_BOUNDARY_PATTERN = re.compile(r"([a-z0-9])([A-Z])")
_KEY_SPLIT_PATTERN = re.compile(r"[^a-z0-9]+")
_SENSITIVE_SINGLE_PART_KEYS = {
    "token",
    "secret",
    "password",
    "credential",
    "plaintext",
    "ciphertext",
}
_SENSITIVE_MULTI_PART_KEYS = {
    ("api", "key"),
    ("private", "key"),
    ("agent", "token"),
    ("join", "token"),
    ("token", "hash"),
    ("encrypted", "value"),
}

BLOCKED_RUNTIME_PAYLOAD_KEYS = {
    "command",
    "cmd",
    "shell",
    "shell_command",
    "compose_yaml",
    "compose_file",
    "dockerfile",
    "image",
    "ports",
    "volumes",
    "binds",
    "environment",
    "env",
    "privileged",
    "network_mode",
    "host_network",
    "devices",
    "cap_add",
    "cap_drop",
}


def sanitize_text(value: str, *, max_length: int | None = None) -> str:
    sanitized = TOKEN_PATTERN.sub(REDACTED_TOKEN, value.strip())
    if max_length is not None and len(sanitized) > max_length:
        return sanitized[:max_length].rstrip()
    return sanitized


def redact_known_secret_values(value: str, secret_values: Sequence[str] | None) -> str:
    redacted = value
    for secret_value in _normalize_secret_values(secret_values):
        redacted = redacted.replace(secret_value, REDACTED_SECRET_VALUE)
    return redacted


def contains_sensitive_key(key: object) -> bool:
    parts = _key_parts(key)
    if not parts:
        return False
    if any(part in _SENSITIVE_SINGLE_PART_KEYS for part in parts):
        return True
    return any((parts[index], parts[index + 1]) in _SENSITIVE_MULTI_PART_KEYS for index in range(len(parts) - 1))


def redact_sensitive_value(value: Any) -> Any:
    if isinstance(value, Mapping):
        return redact_sensitive_mapping(value)
    if isinstance(value, list):
        return [redact_sensitive_value(item) for item in value]
    return value


def redact_sensitive_mapping(value: Mapping[str, Any] | None) -> dict[str, Any]:
    if value is None:
        return {}

    redacted: dict[str, Any] = {}
    for raw_key, item in value.items():
        key = str(raw_key)
        if contains_sensitive_key(key):
            redacted[key] = REDACTED_SECRET_VALUE
            continue
        redacted[key] = redact_sensitive_value(item)
    return redacted


def sanitize_json_value(value: Any) -> Any:
    if isinstance(value, str):
        return sanitize_text(value)
    if isinstance(value, Mapping):
        return sanitize_json_mapping(value)
    if isinstance(value, list):
        return [sanitize_json_value(item) for item in value]
    return value


def sanitize_json_mapping(value: Mapping[str, Any] | None) -> dict[str, Any]:
    if value is None:
        return {}

    sanitized: dict[str, Any] = {}
    redacted_key_count = 0
    for raw_key, item in value.items():
        key = str(raw_key)
        if SENSITIVE_JSON_KEY_PATTERN.search(key):
            redacted_key_count += 1
            key = REDACTED_KEY_TEMPLATE.format(index=redacted_key_count)
            sanitized[key] = REDACTED_SECRET_VALUE
            continue
        sanitized[key] = sanitize_json_value(item)
    return sanitized


def redact_known_secret_values_in_value(value: Any, secret_values: Sequence[str] | None) -> Any:
    if isinstance(value, str):
        return redact_known_secret_values(value, secret_values)
    if isinstance(value, Mapping):
        return {
            str(raw_key): redact_known_secret_values_in_value(item, secret_values)
            for raw_key, item in value.items()
        }
    if isinstance(value, list):
        return [redact_known_secret_values_in_value(item, secret_values) for item in value]
    return value


def _key_parts(key: object) -> list[str]:
    candidate = str(key).strip()
    if not candidate:
        return []
    normalized = _CAMEL_CASE_BOUNDARY_PATTERN.sub(r"\1_\2", candidate)
    return [part for part in _KEY_SPLIT_PATTERN.split(normalized.lower()) if part]


def _normalize_secret_values(secret_values: Sequence[str] | None) -> list[str]:
    if not secret_values:
        return []
    unique_values = {value for value in secret_values if isinstance(value, str) and value}
    return sorted(unique_values, key=len, reverse=True)
