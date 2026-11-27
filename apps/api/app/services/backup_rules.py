import re
from collections.abc import Mapping, Sequence
from pathlib import Path

from app.services.backup_constants import (
    ALLOWED_BACKUP_TARGET_CONFIG_KEYS,
    ACCEPTED_BACKUP_TARGET_TYPES,
    ALLOWED_BACKUP_SCOPES,
    BACKUP_ARTIFACT_NAME_PATTERN,
    BACKUP_EVENT_LEVELS,
    BACKUP_EVENT_TYPES,
    BACKUP_POLICY_NAME_PATTERN,
    BACKUP_STATUSES,
    BACKUP_TARGET_CONFIG_BACKUP_ROOT_KEY,
    BACKUP_TARGET_CONFIG_DEFAULT_BACKUP_ROOT,
    BLOCKED_BACKUP_TARGET_CONFIG_KEYS,
    FORBIDDEN_BACKUP_SCOPES,
    KNOWN_BACKUP_TARGET_TYPES,
    MAX_BACKUP_POLICIES_LIMIT,
    MAX_BACKUP_RUNS_LIMIT,
    RESERVED_BACKUP_TARGET_TYPES,
)
from app.services.backup_exceptions import BackupValidationError

BACKUP_ARTIFACT_NAME_REGEX = re.compile(BACKUP_ARTIFACT_NAME_PATTERN)
BACKUP_POLICY_NAME_REGEX = re.compile(BACKUP_POLICY_NAME_PATTERN)


def validate_backup_status(status: str) -> None:
    if status not in BACKUP_STATUSES:
        raise BackupValidationError("Unsupported backup status.")


def validate_backup_event_level(level: str) -> None:
    if level not in BACKUP_EVENT_LEVELS:
        raise BackupValidationError("Unsupported backup event level.")


def validate_backup_event_type(event_type: str) -> None:
    if event_type not in BACKUP_EVENT_TYPES:
        raise BackupValidationError("Unsupported backup event type.")


def validate_backup_target_type(target_type: str) -> str:
    if not isinstance(target_type, str):
        raise BackupValidationError("target_type must be a string.")

    candidate = target_type.strip()
    if not candidate:
        raise BackupValidationError("target_type is required.")

    if candidate in ACCEPTED_BACKUP_TARGET_TYPES:
        return candidate
    if candidate in RESERVED_BACKUP_TARGET_TYPES:
        raise BackupValidationError(
            f"Backup target type '{candidate}' is reserved and not available in Stage 11A."
        )
    if candidate in KNOWN_BACKUP_TARGET_TYPES:
        raise BackupValidationError("Unsupported backup target type.")
    raise BackupValidationError("Unsupported backup target type.")


def validate_backup_scope(scope: str) -> str:
    if not isinstance(scope, str):
        raise BackupValidationError("Backup scope values must be strings.")

    candidate = scope.strip()
    if not candidate:
        raise BackupValidationError("Backup scope values must be non-empty strings.")

    if candidate in ALLOWED_BACKUP_SCOPES:
        return candidate
    if candidate in FORBIDDEN_BACKUP_SCOPES:
        raise BackupValidationError(f"Backup scope '{candidate}' is not allowed in Stage 11A.")
    raise BackupValidationError(f"Unsupported backup scope '{candidate}'.")


def validate_backup_scopes(scopes: Sequence[str]) -> list[str]:
    if not isinstance(scopes, Sequence) or isinstance(scopes, (str, bytes)):
        raise BackupValidationError("scopes must be a JSON array of backup scope strings.")
    if not scopes:
        raise BackupValidationError("At least one backup scope is required.")

    validated: list[str] = []
    seen: set[str] = set()
    for raw_scope in scopes:
        scope = validate_backup_scope(raw_scope)
        if scope not in seen:
            validated.append(scope)
            seen.add(scope)
    return validated


def normalize_backup_policies_limit(limit: int) -> int:
    return min(max(1, limit), MAX_BACKUP_POLICIES_LIMIT)


def normalize_backup_runs_limit(limit: int) -> int:
    return min(max(1, limit), MAX_BACKUP_RUNS_LIMIT)


def is_safe_relative_name(value: str) -> bool:
    if not isinstance(value, str):
        return False

    candidate = value.strip()
    if not candidate:
        return False
    if candidate.startswith(("~", "/", "\\")):
        return False
    if Path(candidate).is_absolute():
        return False
    if "/" in candidate or "\\" in candidate:
        return False
    if ".." in candidate:
        return False
    return bool(BACKUP_ARTIFACT_NAME_REGEX.fullmatch(candidate))


def validate_no_path_traversal(value: str) -> None:
    if not isinstance(value, str):
        raise BackupValidationError("Path value must be a string.")

    candidate = value.strip()
    if not candidate:
        raise BackupValidationError("Path value is required.")
    if candidate.startswith(("~", "/", "\\")) or Path(candidate).is_absolute():
        raise BackupValidationError("Absolute paths are not allowed.")
    if ".." in candidate:
        raise BackupValidationError("Path traversal is not allowed.")
    if "/" in candidate or "\\" in candidate:
        raise BackupValidationError("Path separators are not allowed in backup logical names.")


def validate_backup_artifact_name(name: str) -> str:
    if not isinstance(name, str):
        raise BackupValidationError("artifact_name must be a string.")

    candidate = name.strip()
    if not candidate:
        raise BackupValidationError("artifact_name is required.")

    validate_no_path_traversal(candidate)
    if not BACKUP_ARTIFACT_NAME_REGEX.fullmatch(candidate):
        raise BackupValidationError(
            "artifact_name may contain only letters, numbers, dot, underscore, and dash."
        )
    return candidate


def validate_backup_policy_name(name: str) -> str:
    if not isinstance(name, str):
        raise BackupValidationError("name must be a string.")

    candidate = name.strip()
    if not candidate:
        raise BackupValidationError("name is required.")

    validate_no_path_traversal(candidate)
    if not BACKUP_POLICY_NAME_REGEX.fullmatch(candidate):
        raise BackupValidationError(
            "name may contain only letters, numbers, dot, underscore, and dash."
        )
    return candidate


def validate_backup_target_config(config: Mapping[str, object] | None) -> dict[str, str]:
    if config is None:
        return {BACKUP_TARGET_CONFIG_BACKUP_ROOT_KEY: BACKUP_TARGET_CONFIG_DEFAULT_BACKUP_ROOT}
    if not isinstance(config, Mapping):
        raise BackupValidationError("target_config must be a JSON object when provided.")

    blocked_keys = sorted(BLOCKED_BACKUP_TARGET_CONFIG_KEYS.intersection(config))
    if blocked_keys:
        raise BackupValidationError(
            f"target_config field '{blocked_keys[0]}' is not allowed."
        )

    unknown_keys = sorted(set(config) - ALLOWED_BACKUP_TARGET_CONFIG_KEYS)
    if unknown_keys:
        raise BackupValidationError(
            f"target_config field '{unknown_keys[0]}' is not allowed."
        )

    backup_root = config.get(BACKUP_TARGET_CONFIG_BACKUP_ROOT_KEY, BACKUP_TARGET_CONFIG_DEFAULT_BACKUP_ROOT)
    if not isinstance(backup_root, str) or backup_root.strip() != BACKUP_TARGET_CONFIG_DEFAULT_BACKUP_ROOT:
        raise BackupValidationError("target_config.backup_root must be 'default' in Stage 11B.")

    return {BACKUP_TARGET_CONFIG_BACKUP_ROOT_KEY: BACKUP_TARGET_CONFIG_DEFAULT_BACKUP_ROOT}


def safe_join_under_root(root: Path, *parts: str) -> Path:
    if not parts:
        raise BackupValidationError("At least one backup path segment is required.")

    resolved_root = root.resolve(strict=False)
    validated_parts = [validate_backup_artifact_name(part) for part in parts]
    candidate = resolved_root.joinpath(*validated_parts).resolve(strict=False)

    try:
        candidate.relative_to(resolved_root)
    except ValueError as exc:
        raise BackupValidationError("Resolved path escapes the configured backup root.") from exc

    return candidate
