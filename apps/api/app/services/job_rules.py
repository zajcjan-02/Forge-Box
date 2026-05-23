import re
from typing import Any

from app.services.job_constants import (
    ALLOWED_JOB_LOG_LEVELS,
    ALLOWED_JOB_TYPES,
    BLOCKED_RUNTIME_PAYLOAD_KEYS,
    MAX_JOB_LOG_MESSAGE_LENGTH,
    MAX_JOBS_LIMIT,
    RUNTIME_JOB_TYPES,
)
from app.services.job_exceptions import JobValidationError

TOKEN_PATTERN = re.compile(r"fb_(?:agent|join)_[A-Za-z0-9_-]+")


def normalize_jobs_limit(limit: int) -> int:
    return min(max(1, limit), MAX_JOBS_LIMIT)


def sanitize_job_text(value: str, *, max_length: int = MAX_JOB_LOG_MESSAGE_LENGTH) -> str:
    sanitized = TOKEN_PATTERN.sub("[redacted-token]", value.strip())
    if len(sanitized) <= max_length:
        return sanitized
    return sanitized[:max_length].rstrip()


def validate_job_type(job_type: str) -> None:
    if job_type not in ALLOWED_JOB_TYPES:
        raise JobValidationError("Unsupported job type.")


def validate_runtime_job_payload(job_type: str, payload: dict[str, Any]) -> None:
    if not isinstance(payload, dict):
        raise JobValidationError("Job payload must be a JSON object.")

    if not payload:
        return

    blocked_keys = sorted(BLOCKED_RUNTIME_PAYLOAD_KEYS.intersection(payload))
    if blocked_keys:
        raise JobValidationError(
            f"Runtime job payload field '{blocked_keys[0]}' is not allowed in Stage 5A."
        )

    raise JobValidationError(
        f"{job_type} payload must be an empty JSON object in Stage 5A."
    )


def validate_job_payload(job_type: str, payload: dict[str, Any]) -> None:
    if not isinstance(payload, dict):
        raise JobValidationError("Job payload must be a JSON object.")

    if job_type in RUNTIME_JOB_TYPES:
        validate_runtime_job_payload(job_type, payload)
        return

    if payload:
        raise JobValidationError(f"{job_type} does not accept payload fields in Stage 4.")


def validate_job_log_level(level: str) -> None:
    if level not in ALLOWED_JOB_LOG_LEVELS:
        raise JobValidationError("Unsupported job log level.")
