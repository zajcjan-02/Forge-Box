import re
from collections.abc import Mapping
from typing import Any

REDACTED_KEY_TEMPLATE = "[redacted-key-{index}]"
REDACTED_TOKEN = "[redacted-token]"
TOKEN_PATTERN = re.compile(r"fb_(?:agent|join)_[A-Za-z0-9_-]+")
SENSITIVE_JSON_KEY_PATTERN = re.compile(
    r"(token|hash|password|secret|credential|api[_-]?key|private[_-]?key)",
    re.IGNORECASE,
)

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
        sanitized[key] = sanitize_json_value(item)
    return sanitized
