import re
from collections.abc import Sequence
from pathlib import Path

BACKUP_STATUS_PENDING = "pending"
BACKUP_STATUS_QUEUED = "queued"
BACKUP_STATUS_RUNNING = "running"
BACKUP_STATUS_SUCCEEDED = "succeeded"
BACKUP_STATUS_FAILED = "failed"
BACKUP_STATUS_CANCELLED = "cancelled"
BACKUP_STATUS_VERIFYING = "verifying"
BACKUP_STATUS_VERIFIED = "verified"
BACKUP_STATUS_VERIFICATION_FAILED = "verification_failed"
BACKUP_STATUS_EXPIRED = "expired"
BACKUP_STATUS_DELETED = "deleted"
BACKUP_STATUS_UNKNOWN = "unknown"

BACKUP_TARGET_TYPE_LOCAL_AGENT_FILESYSTEM = "local_agent_filesystem"
BACKUP_TARGET_TYPE_S3 = "s3"
BACKUP_TARGET_TYPE_MINIO = "minio"
BACKUP_TARGET_TYPE_SSH = "ssh"
BACKUP_TARGET_TYPE_NFS = "nfs"
BACKUP_TARGET_TYPE_EXTERNAL_DRIVE = "external_drive"

BACKUP_SCOPE_DEPLOYMENT_METADATA = "deployment_metadata"
BACKUP_SCOPE_DEPLOYMENT_COMPOSE_DIRECTORY = "deployment_compose_directory"
BACKUP_SCOPE_DEPLOYMENT_NAMED_VOLUMES = "deployment_named_volumes"

BACKUP_SCOPE_HOST_PATH = "host_path"
BACKUP_SCOPE_ARBITRARY_DIRECTORY = "arbitrary_directory"
BACKUP_SCOPE_RAW_DOCKER_SOCKET = "raw_docker_socket"
BACKUP_SCOPE_ALL_DOCKER_VOLUMES = "all_docker_volumes"
BACKUP_SCOPE_ALL_CONTAINERS = "all_containers"
BACKUP_SCOPE_SYSTEM_BACKUP = "system_backup"

JOB_TYPE_BACKUP_DEPLOYMENT_CREATE = "backup.deployment.create"
JOB_TYPE_BACKUP_DEPLOYMENT_VERIFY = "backup.deployment.verify"

BACKUP_ARTIFACT_NAME_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$"
BACKUP_ARTIFACT_NAME_REGEX = re.compile(BACKUP_ARTIFACT_NAME_PATTERN)
DOCKER_NAMED_VOLUME_NAME_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$"
DOCKER_NAMED_VOLUME_NAME_REGEX = re.compile(DOCKER_NAMED_VOLUME_NAME_PATTERN)

BACKUP_STATUSES = {
    BACKUP_STATUS_PENDING,
    BACKUP_STATUS_QUEUED,
    BACKUP_STATUS_RUNNING,
    BACKUP_STATUS_SUCCEEDED,
    BACKUP_STATUS_FAILED,
    BACKUP_STATUS_CANCELLED,
    BACKUP_STATUS_VERIFYING,
    BACKUP_STATUS_VERIFIED,
    BACKUP_STATUS_VERIFICATION_FAILED,
    BACKUP_STATUS_EXPIRED,
    BACKUP_STATUS_DELETED,
    BACKUP_STATUS_UNKNOWN,
}

ACCEPTED_BACKUP_TARGET_TYPES = {
    BACKUP_TARGET_TYPE_LOCAL_AGENT_FILESYSTEM,
}

RESERVED_BACKUP_TARGET_TYPES = {
    BACKUP_TARGET_TYPE_S3,
    BACKUP_TARGET_TYPE_MINIO,
    BACKUP_TARGET_TYPE_SSH,
    BACKUP_TARGET_TYPE_NFS,
    BACKUP_TARGET_TYPE_EXTERNAL_DRIVE,
}

ALLOWED_BACKUP_SCOPES = {
    BACKUP_SCOPE_DEPLOYMENT_METADATA,
    BACKUP_SCOPE_DEPLOYMENT_COMPOSE_DIRECTORY,
    BACKUP_SCOPE_DEPLOYMENT_NAMED_VOLUMES,
}

FORBIDDEN_BACKUP_SCOPES = {
    BACKUP_SCOPE_HOST_PATH,
    BACKUP_SCOPE_ARBITRARY_DIRECTORY,
    BACKUP_SCOPE_RAW_DOCKER_SOCKET,
    BACKUP_SCOPE_ALL_DOCKER_VOLUMES,
    BACKUP_SCOPE_ALL_CONTAINERS,
    BACKUP_SCOPE_SYSTEM_BACKUP,
}

BACKUP_JOB_TYPES = {
    JOB_TYPE_BACKUP_DEPLOYMENT_CREATE,
    JOB_TYPE_BACKUP_DEPLOYMENT_VERIFY,
}

ALLOWED_BACKUP_REQUEST_KEYS = {
    "deployment_id",
    "deployment_name",
    "target_type",
    "scopes",
    "artifact_name",
}

ALLOWED_BACKUP_RUN_JOB_KEYS = {
    "backup_run_id",
    "policy_id",
    "deployment_id",
}

BLOCKED_BACKUP_PAYLOAD_KEYS = {
    "command",
    "cmd",
    "shell",
    "shell_command",
    "path",
    "paths",
    "host_path",
    "source_path",
    "destination_path",
    "restore_path",
    "backup_root",
    "root_path",
    "docker_socket",
    "compose_file",
    "compose_yaml",
    "volumes",
    "binds",
    "mounts",
}


def validate_backup_status(status: str) -> str:
    if status not in BACKUP_STATUSES:
        raise ValueError("Unsupported backup status.")
    return status


def validate_backup_target_type(target_type: str) -> str:
    if not isinstance(target_type, str):
        raise ValueError("target_type must be a string.")

    candidate = target_type.strip()
    if not candidate:
        raise ValueError("target_type is required.")

    if candidate in ACCEPTED_BACKUP_TARGET_TYPES:
        return candidate
    if candidate in RESERVED_BACKUP_TARGET_TYPES:
        raise ValueError(f"Backup target type '{candidate}' is reserved and not available in Stage 11A.")
    raise ValueError("Unsupported backup target type.")


def validate_backup_scope(scope: str) -> str:
    if not isinstance(scope, str):
        raise ValueError("Backup scope values must be strings.")

    candidate = scope.strip()
    if not candidate:
        raise ValueError("Backup scope values must be non-empty strings.")

    if candidate in ALLOWED_BACKUP_SCOPES:
        return candidate
    if candidate in FORBIDDEN_BACKUP_SCOPES:
        raise ValueError(f"Backup scope '{candidate}' is not allowed in Stage 11A.")
    raise ValueError(f"Unsupported backup scope '{candidate}'.")


def validate_backup_scopes(scopes: Sequence[str]) -> list[str]:
    if not isinstance(scopes, Sequence) or isinstance(scopes, (str, bytes)):
        raise ValueError("scopes must be a JSON array of backup scope strings.")
    if not scopes:
        raise ValueError("At least one backup scope is required.")

    validated: list[str] = []
    seen: set[str] = set()
    for raw_scope in scopes:
        scope = validate_backup_scope(raw_scope)
        if scope not in seen:
            validated.append(scope)
            seen.add(scope)
    return validated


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
        raise ValueError("Path value must be a string.")

    candidate = value.strip()
    if not candidate:
        raise ValueError("Path value is required.")
    if candidate.startswith(("~", "/", "\\")) or Path(candidate).is_absolute():
        raise ValueError("Absolute paths are not allowed.")
    if ".." in candidate:
        raise ValueError("Path traversal is not allowed.")
    if "/" in candidate or "\\" in candidate:
        raise ValueError("Path separators are not allowed in backup logical names.")


def validate_backup_artifact_name(name: str) -> str:
    if not isinstance(name, str):
        raise ValueError("artifact_name must be a string.")

    candidate = name.strip()
    if not candidate:
        raise ValueError("artifact_name is required.")

    validate_no_path_traversal(candidate)
    if not BACKUP_ARTIFACT_NAME_REGEX.fullmatch(candidate):
        raise ValueError("artifact_name may contain only letters, numbers, dot, underscore, and dash.")
    return candidate


def validate_docker_named_volume_name(name: str) -> str:
    if not isinstance(name, str):
        raise ValueError("volume name must be a string.")

    candidate = name.strip()
    if not candidate:
        raise ValueError("volume name is required.")

    validate_no_path_traversal(candidate)
    if not DOCKER_NAMED_VOLUME_NAME_REGEX.fullmatch(candidate):
        raise ValueError("volume name may contain only letters, numbers, dot, underscore, and dash.")
    return candidate


def safe_join_under_root(root: Path, *parts: str) -> Path:
    if not parts:
        raise ValueError("At least one backup path segment is required.")

    resolved_root = root.resolve(strict=False)
    validated_parts = [validate_backup_artifact_name(part) for part in parts]
    candidate = resolved_root.joinpath(*validated_parts).resolve(strict=False)

    try:
        candidate.relative_to(resolved_root)
    except ValueError as exc:
        raise ValueError("Resolved path escapes the configured backup root.") from exc

    return candidate
