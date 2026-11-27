from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import PurePosixPath, PureWindowsPath
from uuid import UUID

from app.services.backup_constants import (
    BACKUP_STATUS_SUCCEEDED,
    BACKUP_STATUS_VERIFIED,
)
from app.services.backup_rules import validate_backup_artifact_name, validate_backup_scopes
from app.services.restore_constants import (
    ACCEPTED_RESTORE_MODES,
    ALLOWED_RESTORE_AS_NEW_REQUEST_KEYS,
    ALLOWED_RESTORE_CREATE_REQUEST_KEYS,
    ALLOWED_RESTORE_RUN_JOB_KEYS,
    ALLOWED_RESTORE_TARGET_KEYS,
    FORBIDDEN_RESTORE_PAYLOAD_KEYS,
    KNOWN_RESTORE_MODES,
    MAX_RESTORE_RUNS_LIMIT,
    RESERVED_RESTORE_MODES,
    RESTORE_EVENT_LEVELS,
    RESTORE_EVENT_TYPES,
    RESTORE_STATUSES,
    RESTORE_SUPPORTED_MANIFEST_FORMAT_VERSIONS,
)
from app.services.restore_exceptions import RestoreValidationError
from app.templates.rules import validate_template_deployment_name

RESTORE_ELIGIBLE_BACKUP_STATUSES = {
    BACKUP_STATUS_SUCCEEDED,
    BACKUP_STATUS_VERIFIED,
}


def validate_restore_status(status: str) -> str:
    if status not in RESTORE_STATUSES:
        raise RestoreValidationError("Unsupported restore status.")
    return status


def validate_restore_event_level(level: str) -> str:
    if level not in RESTORE_EVENT_LEVELS:
        raise RestoreValidationError("Unsupported restore event level.")
    return level


def validate_restore_event_type(event_type: str) -> str:
    if event_type not in RESTORE_EVENT_TYPES:
        raise RestoreValidationError("Unsupported restore event type.")
    return event_type


def normalize_restore_runs_limit(limit: int) -> int:
    return min(max(1, limit), MAX_RESTORE_RUNS_LIMIT)


def validate_restore_mode(mode: str) -> str:
    if not isinstance(mode, str):
        raise RestoreValidationError("restore_mode must be a string.")

    candidate = mode.strip()
    if not candidate:
        raise RestoreValidationError("restore_mode is required.")

    if candidate in ACCEPTED_RESTORE_MODES:
        return candidate
    if candidate in RESERVED_RESTORE_MODES:
        raise RestoreValidationError(
            f"Restore mode '{candidate}' is reserved and not available in Stage 12A."
        )
    if candidate in KNOWN_RESTORE_MODES:
        raise RestoreValidationError("Unsupported restore mode.")
    raise RestoreValidationError("Unsupported restore mode.")


def validate_restore_deployment_name(name: str) -> str:
    if not isinstance(name, str):
        raise RestoreValidationError("new_deployment_name must be a string.")

    candidate = name.strip()
    if not candidate:
        raise RestoreValidationError("new_deployment_name is required.")

    try:
        validate_template_deployment_name(candidate)
    except ValueError as exc:
        raise RestoreValidationError(str(exc)) from exc
    return candidate


def validate_restore_payload(payload: Mapping[str, object]) -> dict[str, str]:
    if not isinstance(payload, Mapping):
        raise RestoreValidationError("Restore payload must be a JSON object.")

    blocked_keys = sorted(FORBIDDEN_RESTORE_PAYLOAD_KEYS.intersection(payload))
    if blocked_keys:
        raise RestoreValidationError(f"Restore payload field '{blocked_keys[0]}' is not allowed.")

    missing_keys = [key for key in ALLOWED_RESTORE_TARGET_KEYS if key not in payload]
    if missing_keys:
        raise RestoreValidationError(f"Restore payload field '{missing_keys[0]}' is required.")

    unknown_keys = sorted(set(payload) - ALLOWED_RESTORE_TARGET_KEYS)
    if unknown_keys:
        raise RestoreValidationError(f"Restore payload field '{unknown_keys[0]}' is not allowed.")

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


def validate_restore_run_create_payload(payload: Mapping[str, object]) -> dict[str, str]:
    if not isinstance(payload, Mapping):
        raise RestoreValidationError("Restore request payload must be a JSON object.")

    blocked_keys = sorted(FORBIDDEN_RESTORE_PAYLOAD_KEYS.intersection(payload))
    if blocked_keys:
        raise RestoreValidationError(f"Restore payload field '{blocked_keys[0]}' is not allowed.")

    missing_keys = [key for key in ALLOWED_RESTORE_CREATE_REQUEST_KEYS if key not in payload]
    if missing_keys:
        raise RestoreValidationError(f"Restore payload field '{missing_keys[0]}' is required.")

    unknown_keys = sorted(set(payload) - ALLOWED_RESTORE_CREATE_REQUEST_KEYS)
    if unknown_keys:
        raise RestoreValidationError(f"Restore payload field '{unknown_keys[0]}' is not allowed.")

    backup_run_id = _normalize_uuid_field(payload.get("backup_run_id"), field_name="backup_run_id")
    target_agent_id = _normalize_uuid_field(payload.get("target_agent_id"), field_name="target_agent_id")
    new_deployment_name = validate_restore_deployment_name(payload.get("new_deployment_name"))
    mode = validate_restore_mode(payload.get("mode"))

    return {
        "backup_run_id": backup_run_id,
        "new_deployment_name": new_deployment_name,
        "mode": mode,
        "target_agent_id": target_agent_id,
    }


def validate_restore_as_new_request_payload(payload: Mapping[str, object]) -> dict[str, str]:
    if not isinstance(payload, Mapping):
        raise RestoreValidationError("Restore request payload must be a JSON object.")

    blocked_keys = sorted(FORBIDDEN_RESTORE_PAYLOAD_KEYS.intersection(payload))
    if blocked_keys:
        raise RestoreValidationError(f"Restore payload field '{blocked_keys[0]}' is not allowed.")

    missing_keys = [key for key in ALLOWED_RESTORE_AS_NEW_REQUEST_KEYS if key not in payload]
    if missing_keys:
        raise RestoreValidationError(f"Restore payload field '{missing_keys[0]}' is required.")

    unknown_keys = sorted(set(payload) - ALLOWED_RESTORE_AS_NEW_REQUEST_KEYS)
    if unknown_keys:
        raise RestoreValidationError(f"Restore payload field '{unknown_keys[0]}' is not allowed.")

    target_agent_id = _normalize_uuid_field(payload.get("target_agent_id"), field_name="target_agent_id")
    new_deployment_name = validate_restore_deployment_name(payload.get("new_deployment_name"))

    return {
        "target_agent_id": target_agent_id,
        "new_deployment_name": new_deployment_name,
    }


def validate_restore_run_job_payload(payload: Mapping[str, object]) -> dict[str, str]:
    if not isinstance(payload, Mapping):
        raise RestoreValidationError("Restore job payload must be a JSON object.")

    blocked_keys = sorted(FORBIDDEN_RESTORE_PAYLOAD_KEYS.intersection(payload))
    if blocked_keys:
        raise RestoreValidationError(f"Restore job payload field '{blocked_keys[0]}' is not allowed.")

    missing_keys = [key for key in ALLOWED_RESTORE_RUN_JOB_KEYS if key not in payload]
    if missing_keys:
        raise RestoreValidationError(f"Restore job payload field '{missing_keys[0]}' is required.")

    unknown_keys = sorted(set(payload) - ALLOWED_RESTORE_RUN_JOB_KEYS)
    if unknown_keys:
        raise RestoreValidationError(f"Restore job payload field '{unknown_keys[0]}' is not allowed.")

    return {
        "restore_run_id": _normalize_uuid_field(payload.get("restore_run_id"), field_name="restore_run_id"),
        "backup_run_id": _normalize_uuid_field(payload.get("backup_run_id"), field_name="backup_run_id"),
        "new_deployment_name": validate_restore_deployment_name(payload.get("new_deployment_name")),
    }


def validate_restore_manifest_entry_path(value: str, *, field_name: str = "path") -> str:
    if not isinstance(value, str):
        raise RestoreValidationError(f"Manifest field '{field_name}' must be a string.")

    candidate = value.strip()
    if not candidate:
        raise RestoreValidationError(f"Manifest field '{field_name}' is required.")

    normalized = candidate.replace("\\", "/")
    if (
        candidate.startswith(("~", "/", "\\"))
        or PurePosixPath(normalized).is_absolute()
        or PureWindowsPath(candidate).is_absolute()
    ):
        raise RestoreValidationError("Absolute paths are not allowed in restore manifests.")

    parts = [part for part in PurePosixPath(normalized).parts if part not in {"", "."}]
    if not parts:
        raise RestoreValidationError(f"Manifest field '{field_name}' is required.")
    if any(part == ".." for part in parts):
        raise RestoreValidationError("Path traversal is not allowed in restore manifests.")

    return normalized


def validate_restore_artifact_eligibility_shape(data: Mapping[str, object]) -> dict[str, object]:
    if not isinstance(data, Mapping):
        raise RestoreValidationError("Restore artifact eligibility data must be a JSON object.")

    backup_run_raw = data.get("backup_run")
    if not isinstance(backup_run_raw, Mapping):
        raise RestoreValidationError("backup_run metadata is required.")

    artifact_raw = data.get("artifact")
    if not isinstance(artifact_raw, Mapping):
        raise RestoreValidationError("artifact metadata is required.")

    manifest_raw = data.get("manifest")
    if not isinstance(manifest_raw, Mapping):
        raise RestoreValidationError("manifest metadata is required.")

    deployment_metadata = data.get("deployment_metadata")
    if not isinstance(deployment_metadata, Mapping) or not deployment_metadata:
        raise RestoreValidationError("deployment_metadata is required.")

    backup_run_id = _normalize_uuid_field(backup_run_raw.get("id"), field_name="backup_run.id")
    backup_run_status = backup_run_raw.get("status")
    if not isinstance(backup_run_status, str) or not backup_run_status.strip():
        raise RestoreValidationError("backup_run.status is required.")
    backup_run_status = backup_run_status.strip()
    if backup_run_status not in RESTORE_ELIGIBLE_BACKUP_STATUSES:
        raise RestoreValidationError("Backup run is not eligible for restore.")

    artifact_name = validate_backup_artifact_name(artifact_raw.get("artifact_name"))
    artifact_path = _normalize_optional_string(artifact_raw.get("artifact_path"))
    checksum_sha256 = _normalize_optional_string(artifact_raw.get("checksum_sha256"))

    format_version = manifest_raw.get("format_version")
    if not isinstance(format_version, str) or not format_version.strip():
        raise RestoreValidationError("manifest.format_version is required.")
    format_version = format_version.strip()
    if format_version not in RESTORE_SUPPORTED_MANIFEST_FORMAT_VERSIONS:
        raise RestoreValidationError("Unsupported restore manifest format_version.")

    template_id = manifest_raw.get("template_id")
    if not isinstance(template_id, str) or not template_id.strip():
        raise RestoreValidationError("manifest.template_id is required.")
    template_id = template_id.strip()

    known_template_ids = data.get("known_template_ids")
    allow_unknown_template = bool(data.get("allow_unknown_template"))
    normalized_known_template_ids: list[str] = []
    if known_template_ids is not None:
        if not isinstance(known_template_ids, Sequence) or isinstance(known_template_ids, (str, bytes)):
            raise RestoreValidationError("known_template_ids must be a JSON array when provided.")
        for item in known_template_ids:
            if not isinstance(item, str) or not item.strip():
                raise RestoreValidationError("known_template_ids values must be non-empty strings.")
            normalized_known_template_ids.append(item.strip())
        if template_id not in normalized_known_template_ids and not allow_unknown_template:
            raise RestoreValidationError(
                "manifest.template_id is unknown and no safe handling policy was declared."
            )

    scopes = validate_backup_scopes(manifest_raw.get("scopes"))
    files = _normalize_manifest_items(manifest_raw.get("files"), field_name="files")
    volumes = _normalize_manifest_items(manifest_raw.get("volumes"), field_name="volumes")

    normalized_files: list[dict[str, object]] = []
    for item in files:
        normalized_item = dict(item)
        if "path" in normalized_item:
            normalized_item["path"] = validate_restore_manifest_entry_path(
                normalized_item["path"],
                field_name="path",
            )
        normalized_files.append(normalized_item)

    normalized_volumes: list[dict[str, object]] = []
    for item in volumes:
        normalized_item = dict(item)
        if "name" in normalized_item:
            normalized_item["name"] = validate_restore_manifest_entry_path(
                normalized_item["name"],
                field_name="name",
            )
        normalized_volumes.append(normalized_item)

    return {
        "backup_run": {
            "id": backup_run_id,
            "status": backup_run_status,
        },
        "artifact": {
            "artifact_name": artifact_name,
            "artifact_path": artifact_path,
            "checksum_sha256": checksum_sha256,
        },
        "manifest": {
            "format_version": format_version,
            "template_id": template_id,
            "scopes": scopes,
            "files": normalized_files,
            "volumes": normalized_volumes,
        },
        "deployment_metadata": dict(deployment_metadata),
        "known_template_ids": normalized_known_template_ids,
        "allow_unknown_template": allow_unknown_template,
    }


def _normalize_uuid_field(value: object, *, field_name: str) -> str:
    if isinstance(value, UUID):
        return str(value)
    if not isinstance(value, str) or not value.strip():
        raise RestoreValidationError(f"{field_name} must be a valid UUID.")

    try:
        return str(UUID(value.strip()))
    except ValueError as exc:
        raise RestoreValidationError(f"{field_name} must be a valid UUID.") from exc


def _normalize_optional_string(value: object) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise RestoreValidationError("Artifact metadata values must be strings when provided.")
    candidate = value.strip()
    return candidate or None


def _normalize_manifest_items(value: object, *, field_name: str) -> list[Mapping[str, object]]:
    if value is None:
        return []
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        raise RestoreValidationError(f"manifest.{field_name} must be a JSON array when provided.")

    normalized: list[Mapping[str, object]] = []
    for item in value:
        if not isinstance(item, Mapping):
            raise RestoreValidationError(f"manifest.{field_name} entries must be JSON objects.")
        normalized.append(item)
    return normalized
