import re
from collections.abc import Mapping
from typing import Any

from app.core.security import REDACTED_SECRET_VALUE, contains_sensitive_key
from app.services.secret_constants import (
    ALLOWED_SECRET_SCOPES,
    DEFAULT_SECRETS_LIMIT,
    MAX_SECRETS_LIMIT,
    RESERVED_SECRET_SCOPES,
    SECRET_RESPONSE_BLOCKED_FIELDS,
)
from app.services.secret_exceptions import SecretValidationError

SECRET_NAME_PATTERN = re.compile(r"^[a-z][a-z0-9_-]{1,63}$")


def normalize_secrets_limit(limit: int) -> int:
    return min(max(1, limit), MAX_SECRETS_LIMIT)


def validate_secret_name(value: str) -> str:
    if not isinstance(value, str):
        raise SecretValidationError("Secret name must be a string.")

    candidate = value.strip()
    if not candidate:
        raise SecretValidationError("Secret name is required.")
    if not SECRET_NAME_PATTERN.fullmatch(candidate):
        raise SecretValidationError("Secret name must match ^[a-z][a-z0-9_-]{1,63}$.")
    return candidate


def validate_secret_description(value: object) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise SecretValidationError("Secret description must be a string.")
    candidate = value.strip()
    return candidate or None


def validate_secret_plaintext_value(value: object) -> str:
    if not isinstance(value, str):
        raise SecretValidationError("Secret value must be a string.")
    if not value:
        raise SecretValidationError("Secret value is required.")
    return value


def validate_secret_scope(value: str) -> str:
    if not isinstance(value, str):
        raise SecretValidationError("Secret scope must be a string.")

    candidate = value.strip()
    if not candidate:
        raise SecretValidationError("Secret scope is required.")
    if candidate in ALLOWED_SECRET_SCOPES:
        return candidate
    if candidate in RESERVED_SECRET_SCOPES:
        raise SecretValidationError(
            f"Secret scope '{candidate}' is reserved and not available in Stage 14B."
        )
    raise SecretValidationError(f"Unsupported secret scope '{candidate}'.")


def redact_secret_response_mapping(data: Mapping[str, Any] | None) -> dict[str, Any]:
    if data is None:
        return {}

    redacted: dict[str, Any] = {}
    for raw_key, raw_value in data.items():
        key = str(raw_key)
        if key in SECRET_RESPONSE_BLOCKED_FIELDS or contains_sensitive_key(key):
            redacted[key] = REDACTED_SECRET_VALUE
            continue
        redacted[key] = _redact_secret_response_value(raw_value)
    return redacted


def _redact_secret_response_value(value: Any) -> Any:
    if isinstance(value, Mapping):
        return redact_secret_response_mapping(value)
    if isinstance(value, list):
        return [_redact_secret_response_value(item) for item in value]
    return value
