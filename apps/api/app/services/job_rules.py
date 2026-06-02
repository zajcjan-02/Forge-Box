from typing import Any

from pydantic import ValidationError

from app.schemas.backup import (
    BackupCreateRequest,
    BackupCreateRunJobPayload,
    BackupVerifyRunJobPayload,
)
from app.schemas.restore import RestoreCreateRunJobPayload
from app.core.security import sanitize_text
from app.templates.rules import validate_template_deployment_name
from app.services.job_constants import (
    ALLOWED_JOB_LOG_LEVELS,
    ALLOWED_JOB_TYPES,
    BACKUP_JOB_TYPES,
    JOB_TYPE_RESTORE_DEPLOYMENT_CREATE_NEW,
    BLOCKED_RUNTIME_PAYLOAD_KEYS,
    JOB_TYPE_BACKUP_DEPLOYMENT_CREATE,
    JOB_TYPE_BACKUP_DEPLOYMENT_VERIFY,
    JOB_TYPE_RUNTIME_COMPOSE_DEPLOY_TEMPLATE,
    MAX_JOB_LOG_MESSAGE_LENGTH,
    MAX_JOBS_LIMIT,
    RUNTIME_COMPOSE_DEPLOYMENT_LIFECYCLE_JOB_TYPES,
    RUNTIME_JOB_TYPES,
)
from app.services.restore_constants import ALLOWLISTED_RESTORE_JOB_TYPES
from app.services.job_exceptions import JobValidationError


def normalize_jobs_limit(limit: int) -> int:
    return min(max(1, limit), MAX_JOBS_LIMIT)


def sanitize_job_text(value: str, *, max_length: int = MAX_JOB_LOG_MESSAGE_LENGTH) -> str:
    return sanitize_text(value, max_length=max_length)


def validate_job_type(job_type: str) -> None:
    if job_type not in ALLOWED_JOB_TYPES:
        raise JobValidationError("Unsupported job type.")


def validate_runtime_job_payload(job_type: str, payload: dict[str, Any]) -> None:
    if not isinstance(payload, dict):
        raise JobValidationError("Job payload must be a JSON object.")

    blocked_keys = sorted(BLOCKED_RUNTIME_PAYLOAD_KEYS.intersection(payload))
    if blocked_keys:
        raise JobValidationError(
            f"Runtime job payload field '{blocked_keys[0]}' is not allowed in Stage 5A."
        )

    if job_type == JOB_TYPE_RUNTIME_COMPOSE_DEPLOY_TEMPLATE:
        _validate_template_deploy_payload(payload)
        return

    if job_type in RUNTIME_COMPOSE_DEPLOYMENT_LIFECYCLE_JOB_TYPES:
        _validate_deployment_lifecycle_payload(job_type, payload)
        return

    if not payload:
        return

    raise JobValidationError(
        f"{job_type} payload must be an empty JSON object in Stage 5A."
    )


def validate_job_payload(job_type: str, payload: dict[str, Any]) -> None:
    if not isinstance(payload, dict):
        raise JobValidationError("Job payload must be a JSON object.")

    if job_type in BACKUP_JOB_TYPES:
        validate_backup_job_payload(job_type, payload)
        return

    if job_type in ALLOWLISTED_RESTORE_JOB_TYPES:
        validate_restore_job_payload(job_type, payload)
        return

    if job_type in RUNTIME_JOB_TYPES:
        validate_runtime_job_payload(job_type, payload)
        return

    if payload:
        raise JobValidationError(f"{job_type} does not accept payload fields in Stage 4.")


def validate_job_log_level(level: str) -> None:
    if level not in ALLOWED_JOB_LOG_LEVELS:
        raise JobValidationError("Unsupported job log level.")


def validate_backup_job_payload(job_type: str, payload: dict[str, Any]) -> None:
    if job_type == JOB_TYPE_BACKUP_DEPLOYMENT_CREATE:
        try:
            BackupCreateRequest.model_validate(payload)
            return
        except ValidationError as create_exc:
            try:
                BackupCreateRunJobPayload.model_validate(payload)
                return
            except ValidationError:
                raise JobValidationError(create_exc.errors()[0]["msg"]) from create_exc

    if job_type == JOB_TYPE_BACKUP_DEPLOYMENT_VERIFY:
        try:
            BackupVerifyRunJobPayload.model_validate(payload)
            return
        except ValidationError as exc:
            raise JobValidationError(exc.errors()[0]["msg"]) from exc

    raise JobValidationError("Unsupported backup job type.")


def validate_restore_job_payload(job_type: str, payload: dict[str, Any]) -> None:
    if job_type == JOB_TYPE_RESTORE_DEPLOYMENT_CREATE_NEW:
        try:
            RestoreCreateRunJobPayload.model_validate(payload)
            return
        except ValidationError as exc:
            raise JobValidationError(exc.errors()[0]["msg"]) from exc

    raise JobValidationError("Unsupported restore job type.")


def _validate_template_deploy_payload(payload: dict[str, Any]) -> None:
    allowed_keys = {"template_id", "deployment_name", "deployment_id"}
    unknown_keys = sorted(set(payload) - allowed_keys)
    if unknown_keys:
        raise JobValidationError(
            f"runtime.compose.deploy_template payload field '{unknown_keys[0]}' is not allowed."
        )

    missing_keys = [key for key in ("template_id", "deployment_name", "deployment_id") if key not in payload]
    if missing_keys:
        raise JobValidationError(
            f"runtime.compose.deploy_template payload field '{missing_keys[0]}' is required."
        )

    template_id = payload.get("template_id")
    if not isinstance(template_id, str) or not template_id.strip():
        raise JobValidationError("template_id must be a non-empty string.")

    deployment_name = payload.get("deployment_name")
    if not isinstance(deployment_name, str):
        raise JobValidationError("deployment_name must be a string.")
    try:
        validate_template_deployment_name(deployment_name)
    except ValueError as exc:
        raise JobValidationError(str(exc)) from exc

    deployment_id = payload.get("deployment_id")
    if deployment_id is not None and not isinstance(deployment_id, str):
        raise JobValidationError("deployment_id must be a string when provided.")


def _validate_deployment_lifecycle_payload(job_type: str, payload: dict[str, Any]) -> None:
    allowed_keys = {"deployment_id", "deployment_name", "runtime_deployment_id", "template_id"}
    unknown_keys = sorted(set(payload) - allowed_keys)
    if unknown_keys:
        raise JobValidationError(
            f"{job_type} payload field '{unknown_keys[0]}' is not allowed."
        )

    missing_keys = [key for key in ("deployment_id", "deployment_name") if key not in payload]
    if missing_keys:
        raise JobValidationError(
            f"{job_type} payload field '{missing_keys[0]}' is required."
        )

    deployment_id = payload.get("deployment_id")
    if not isinstance(deployment_id, str) or not deployment_id.strip():
        raise JobValidationError("deployment_id must be a non-empty string.")

    deployment_name = payload.get("deployment_name")
    if not isinstance(deployment_name, str):
        raise JobValidationError("deployment_name must be a string.")
    try:
        validate_template_deployment_name(deployment_name)
    except ValueError as exc:
        raise JobValidationError(str(exc)) from exc

    runtime_deployment_id = payload.get("runtime_deployment_id")
    if runtime_deployment_id is not None:
        if not isinstance(runtime_deployment_id, str) or not runtime_deployment_id.strip():
            raise JobValidationError("runtime_deployment_id must be a non-empty string when provided.")

    template_id = payload.get("template_id")
    if template_id is not None:
        if not isinstance(template_id, str) or not template_id.strip():
            raise JobValidationError("template_id must be a non-empty string when provided.")
