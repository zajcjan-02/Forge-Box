from __future__ import annotations

from collections.abc import Mapping
from uuid import UUID

from forgebox_agent.templates import validate_template_deployment_name

RESTORE_MODE_RESTORE_AS_NEW_DEPLOYMENT = "restore_as_new_deployment"
RESTORE_MODE_RESTORE_OVER_EXISTING_DEPLOYMENT = "restore_over_existing_deployment"
RESTORE_MODE_RESTORE_FILES_ONLY = "restore_files_only"
RESTORE_MODE_RESTORE_VOLUME_ONLY = "restore_volume_only"
RESTORE_MODE_RESTORE_TO_EXTERNAL_PATH = "restore_to_external_path"

RESTORE_STATUS_PENDING = "pending"
RESTORE_STATUS_QUEUED = "queued"
RESTORE_STATUS_RUNNING = "running"
RESTORE_STATUS_SUCCEEDED = "succeeded"
RESTORE_STATUS_FAILED = "failed"
RESTORE_STATUS_CANCELLED = "cancelled"
RESTORE_STATUS_VALIDATING = "validating"
RESTORE_STATUS_VALIDATED = "validated"
RESTORE_STATUS_VALIDATION_FAILED = "validation_failed"
RESTORE_STATUS_STARTING_RESTORED_DEPLOYMENT = "starting_restored_deployment"
RESTORE_STATUS_UNKNOWN = "unknown"

JOB_TYPE_RESTORE_DEPLOYMENT_CREATE_NEW = "restore.deployment.create_new"
JOB_TYPE_RESTORE_DEPLOYMENT_VALIDATE_BACKUP = "restore.deployment.validate_backup"
JOB_TYPE_RESTORE_DEPLOYMENT_OVERWRITE = "restore.deployment.overwrite"
JOB_TYPE_RESTORE_HOST_PATH = "restore.host.path"
JOB_TYPE_RESTORE_VOLUME_RAW = "restore.volume.raw"

RESTORE_STATUSES = {
    RESTORE_STATUS_PENDING,
    RESTORE_STATUS_QUEUED,
    RESTORE_STATUS_RUNNING,
    RESTORE_STATUS_SUCCEEDED,
    RESTORE_STATUS_FAILED,
    RESTORE_STATUS_CANCELLED,
    RESTORE_STATUS_VALIDATING,
    RESTORE_STATUS_VALIDATED,
    RESTORE_STATUS_VALIDATION_FAILED,
    RESTORE_STATUS_STARTING_RESTORED_DEPLOYMENT,
    RESTORE_STATUS_UNKNOWN,
}

ACCEPTED_RESTORE_MODES = {
    RESTORE_MODE_RESTORE_AS_NEW_DEPLOYMENT,
}

RESERVED_RESTORE_MODES = {
    RESTORE_MODE_RESTORE_OVER_EXISTING_DEPLOYMENT,
    RESTORE_MODE_RESTORE_FILES_ONLY,
    RESTORE_MODE_RESTORE_VOLUME_ONLY,
    RESTORE_MODE_RESTORE_TO_EXTERNAL_PATH,
}

KNOWN_RESTORE_MODES = ACCEPTED_RESTORE_MODES | RESERVED_RESTORE_MODES

RESTORE_JOB_TYPES = {
    JOB_TYPE_RESTORE_DEPLOYMENT_CREATE_NEW,
    JOB_TYPE_RESTORE_DEPLOYMENT_VALIDATE_BACKUP,
}

FORBIDDEN_RESTORE_JOB_TYPES = {
    JOB_TYPE_RESTORE_DEPLOYMENT_OVERWRITE,
    JOB_TYPE_RESTORE_HOST_PATH,
    JOB_TYPE_RESTORE_VOLUME_RAW,
}

ALLOWED_RESTORE_REQUEST_KEYS = {
    "backup_run_id",
    "new_deployment_name",
    "restore_mode",
    "target_agent_id",
}

BLOCKED_RESTORE_PAYLOAD_KEYS = {
    "host_path",
    "target_path",
    "restore_path",
    "absolute_path",
    "volume_name",
    "raw_volume",
    "compose_yaml",
    "image",
    "ports",
    "volumes",
    "environment",
    "env",
    "command",
    "shell",
    "privileged",
    "network_mode",
    "devices",
    "cap_add",
    "cap_drop",
}


def validate_restore_status(status: str) -> str:
    if status not in RESTORE_STATUSES:
        raise ValueError("Unsupported restore status.")
    return status


def validate_restore_mode(mode: str) -> str:
    if not isinstance(mode, str):
        raise ValueError("restore_mode must be a string.")

    candidate = mode.strip()
    if not candidate:
        raise ValueError("restore_mode is required.")

    if candidate in ACCEPTED_RESTORE_MODES:
        return candidate
    if candidate in RESERVED_RESTORE_MODES:
        raise ValueError(f"Restore mode '{candidate}' is reserved and not available in Stage 12A.")
    raise ValueError("Unsupported restore mode.")


def validate_restore_deployment_name(name: str) -> str:
    if not isinstance(name, str):
        raise ValueError("new_deployment_name must be a string.")

    candidate = name.strip()
    if not candidate:
        raise ValueError("new_deployment_name is required.")

    try:
        validate_template_deployment_name(candidate)
    except ValueError as exc:
        raise ValueError(str(exc)) from exc
    return candidate


def validate_restore_payload(payload: Mapping[str, object]) -> dict[str, str]:
    if not isinstance(payload, Mapping):
        raise ValueError("Restore payload must be a JSON object.")

    blocked_keys = sorted(BLOCKED_RESTORE_PAYLOAD_KEYS.intersection(payload))
    if blocked_keys:
        raise ValueError(f"Restore payload field '{blocked_keys[0]}' is not allowed.")

    missing_keys = [key for key in ALLOWED_RESTORE_REQUEST_KEYS if key not in payload]
    if missing_keys:
        raise ValueError(f"Restore payload field '{missing_keys[0]}' is required.")

    unknown_keys = sorted(set(payload) - ALLOWED_RESTORE_REQUEST_KEYS)
    if unknown_keys:
        raise ValueError(f"Restore payload field '{unknown_keys[0]}' is not allowed.")

    backup_run_id = _normalize_uuid_field(payload.get("backup_run_id"), field_name="backup_run_id")
    target_agent_id = _normalize_uuid_field(payload.get("target_agent_id"), field_name="target_agent_id")
    new_deployment_name = validate_restore_deployment_name(payload.get("new_deployment_name"))
    restore_mode = validate_restore_mode(payload.get("restore_mode"))

    return {
        "backup_run_id": backup_run_id,
        "new_deployment_name": new_deployment_name,
        "restore_mode": restore_mode,
        "target_agent_id": target_agent_id,
    }


def _normalize_uuid_field(value: object, *, field_name: str) -> str:
    if isinstance(value, UUID):
        return str(value)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a valid UUID.")

    try:
        return str(UUID(value.strip()))
    except ValueError as exc:
        raise ValueError(f"{field_name} must be a valid UUID.") from exc
