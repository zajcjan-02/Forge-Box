from typing import Any, ClassVar, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from forgebox_agent.backup.safety import (
    ALLOWED_BACKUP_REQUEST_KEYS,
    ALLOWED_BACKUP_RUN_JOB_KEYS,
    BACKUP_JOB_TYPES,
    BACKUP_SCOPE_DEPLOYMENT_COMPOSE_DIRECTORY,
    BACKUP_SCOPE_DEPLOYMENT_METADATA,
    BACKUP_SCOPE_DEPLOYMENT_NAMED_VOLUMES,
    BACKUP_STATUS_PENDING,
    BACKUP_STATUS_SUCCEEDED,
    BACKUP_STATUS_VERIFYING,
    BACKUP_TARGET_TYPE_EXTERNAL_DRIVE,
    BACKUP_TARGET_TYPE_LOCAL_AGENT_FILESYSTEM,
    BACKUP_TARGET_TYPE_MINIO,
    BACKUP_TARGET_TYPE_NFS,
    BACKUP_TARGET_TYPE_S3,
    BACKUP_TARGET_TYPE_SSH,
    BLOCKED_BACKUP_PAYLOAD_KEYS,
    JOB_TYPE_BACKUP_DEPLOYMENT_CREATE,
    JOB_TYPE_BACKUP_DEPLOYMENT_VERIFY,
    validate_backup_artifact_name,
    validate_backup_scopes,
    validate_backup_target_type,
    validate_docker_named_volume_name,
)
from forgebox_agent.templates import validate_template_deployment_name

BackupStatusValue = Literal[
    "pending",
    "queued",
    "running",
    "succeeded",
    "failed",
    "cancelled",
    "verifying",
    "verified",
    "verification_failed",
    "expired",
    "deleted",
    "unknown",
]

BackupScopeValue = Literal[
    "deployment_metadata",
    "deployment_compose_directory",
    "deployment_named_volumes",
]

KnownBackupTargetTypeValue = Literal[
    "local_agent_filesystem",
    "s3",
    "minio",
    "ssh",
    "nfs",
    "external_drive",
]

AcceptedBackupTargetTypeValue = Literal["local_agent_filesystem"]


class _BaseBackupJobRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job_type: ClassVar[str]

    deployment_id: str
    deployment_name: str
    target_type: str
    scopes: list[str]
    artifact_name: str

    @model_validator(mode="before")
    @classmethod
    def _validate_shape(cls, value: Any) -> Any:
        if not isinstance(value, dict):
            raise ValueError("Backup job payload must be a JSON object.")

        blocked_keys = sorted(BLOCKED_BACKUP_PAYLOAD_KEYS.intersection(value))
        if blocked_keys:
            raise ValueError(f"{cls.job_type} payload field '{blocked_keys[0]}' is not allowed.")

        unknown_keys = sorted(set(value) - ALLOWED_BACKUP_REQUEST_KEYS)
        if unknown_keys:
            raise ValueError(f"{cls.job_type} payload field '{unknown_keys[0]}' is not allowed.")

        return value

    @field_validator("deployment_id")
    @classmethod
    def _validate_deployment_id(cls, value: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("deployment_id must be a non-empty string.")
        return value.strip()

    @field_validator("deployment_name")
    @classmethod
    def _validate_deployment_name(cls, value: str) -> str:
        if not isinstance(value, str):
            raise ValueError("deployment_name must be a string.")
        try:
            validate_template_deployment_name(value)
        except ValueError as exc:
            raise ValueError(str(exc)) from exc
        return value.strip()

    @field_validator("target_type")
    @classmethod
    def _validate_target_type(cls, value: str) -> str:
        return validate_backup_target_type(value)

    @field_validator("scopes", mode="before")
    @classmethod
    def _validate_scopes(cls, value: Any) -> list[str]:
        return validate_backup_scopes(value)

    @field_validator("artifact_name")
    @classmethod
    def _validate_artifact_name(cls, value: str) -> str:
        return validate_backup_artifact_name(value)


class BackupRequest(_BaseBackupJobRequest):
    job_type = JOB_TYPE_BACKUP_DEPLOYMENT_CREATE


class BackupVerifyRequest(_BaseBackupJobRequest):
    job_type = JOB_TYPE_BACKUP_DEPLOYMENT_VERIFY


class BackupCreateRunJobPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    backup_run_id: UUID
    policy_id: UUID
    deployment_id: UUID

    @model_validator(mode="before")
    @classmethod
    def _validate_shape(cls, value: Any) -> Any:
        if not isinstance(value, dict):
            raise ValueError("Backup job payload must be a JSON object.")

        blocked_keys = sorted(BLOCKED_BACKUP_PAYLOAD_KEYS.intersection(value))
        if blocked_keys:
            raise ValueError(f"backup.deployment.create payload field '{blocked_keys[0]}' is not allowed.")

        unknown_keys = sorted(set(value) - ALLOWED_BACKUP_RUN_JOB_KEYS)
        if unknown_keys:
            raise ValueError(f"backup.deployment.create payload field '{unknown_keys[0]}' is not allowed.")

        return value


class BackupVerifyRunJobPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    backup_run_id: UUID
    policy_id: UUID
    deployment_id: UUID

    @model_validator(mode="before")
    @classmethod
    def _validate_shape(cls, value: Any) -> Any:
        if not isinstance(value, dict):
            raise ValueError("Backup job payload must be a JSON object.")

        blocked_keys = sorted(BLOCKED_BACKUP_PAYLOAD_KEYS.intersection(value))
        if blocked_keys:
            raise ValueError(f"backup.deployment.verify payload field '{blocked_keys[0]}' is not allowed.")

        unknown_keys = sorted(set(value) - ALLOWED_BACKUP_RUN_JOB_KEYS)
        if unknown_keys:
            raise ValueError(f"backup.deployment.verify payload field '{unknown_keys[0]}' is not allowed.")

        return value


class BackupNamedVolume(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str

    @field_validator("name")
    @classmethod
    def _validate_name(cls, value: str) -> str:
        return validate_docker_named_volume_name(value)


class BackupExecutionContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    backup_run_id: UUID
    policy_id: UUID
    job_id: UUID
    deployment_id: UUID
    deployment_name: str
    target_type: str
    scopes: list[str]
    artifact_name: str
    artifact_path: str | None = None
    size_bytes: int | None = Field(default=None, ge=0)
    checksum_sha256: str | None = None
    deployment_metadata: dict[str, Any] = Field(default_factory=dict)
    runtime: str | None = None
    runtime_deployment_id: str | None = None
    compose_directory: str | None = None
    named_volumes: list[BackupNamedVolume] = Field(default_factory=list)

    @field_validator("deployment_name")
    @classmethod
    def _validate_deployment_name(cls, value: str) -> str:
        if not isinstance(value, str):
            raise ValueError("deployment_name must be a string.")
        try:
            validate_template_deployment_name(value)
        except ValueError as exc:
            raise ValueError(str(exc)) from exc
        return value.strip()

    @field_validator("target_type")
    @classmethod
    def _validate_target_type(cls, value: str) -> str:
        return validate_backup_target_type(value)

    @field_validator("scopes", mode="before")
    @classmethod
    def _validate_scopes(cls, value: Any) -> list[str]:
        return validate_backup_scopes(value)

    @field_validator("artifact_name")
    @classmethod
    def _validate_artifact_name(cls, value: str) -> str:
        return validate_backup_artifact_name(value)

    @field_validator("deployment_metadata", mode="before")
    @classmethod
    def _validate_deployment_metadata(cls, value: Any) -> dict[str, Any]:
        if value is None:
            return {}
        if not isinstance(value, dict):
            raise ValueError("deployment_metadata must be a JSON object.")
        return value

    @field_validator("artifact_path", "runtime", "runtime_deployment_id", "compose_directory", mode="before")
    @classmethod
    def _validate_optional_strings(cls, value: Any) -> Any:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("context path values must be strings when provided.")
        candidate = value.strip()
        return candidate or None

    @field_validator("checksum_sha256")
    @classmethod
    def _validate_optional_checksum_sha256(cls, value: str | None) -> str | None:
        if value is None:
            return None
        candidate = value.strip().lower()
        if len(candidate) != 64 or any(ch not in "0123456789abcdef" for ch in candidate):
            raise ValueError("checksum_sha256 must be a 64-character lowercase hex string.")
        return candidate


class BackupArtifactResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str
    artifact_name: str
    artifact_path: str
    size_bytes: int = Field(ge=0)
    checksum_sha256: str
    status: BackupStatusValue = BACKUP_STATUS_SUCCEEDED
    log_messages: list[str] = Field(default_factory=list)

    @field_validator("artifact_name")
    @classmethod
    def _validate_artifact_name(cls, value: str) -> str:
        return validate_backup_artifact_name(value)

    @field_validator("artifact_path")
    @classmethod
    def _validate_artifact_path(cls, value: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("artifact_path is required.")
        return value.strip()

    @field_validator("checksum_sha256")
    @classmethod
    def _validate_checksum_sha256(cls, value: str) -> str:
        candidate = value.strip().lower()
        if len(candidate) != 64 or any(ch not in "0123456789abcdef" for ch in candidate):
            raise ValueError("checksum_sha256 must be a 64-character lowercase hex string.")
        return candidate


class BackupResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    success: bool
    message: str
    status: BackupStatusValue = BACKUP_STATUS_PENDING
    target_type: AcceptedBackupTargetTypeValue = BACKUP_TARGET_TYPE_LOCAL_AGENT_FILESYSTEM
    scopes: list[BackupScopeValue] = Field(default_factory=list)
    artifact_name: str
    details: dict[str, Any] = Field(default_factory=dict)
    log_messages: list[str] = Field(default_factory=list)


class BackupVerifyResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    success: bool
    message: str
    status: BackupStatusValue = BACKUP_STATUS_VERIFYING
    target_type: AcceptedBackupTargetTypeValue = BACKUP_TARGET_TYPE_LOCAL_AGENT_FILESYSTEM
    scopes: list[BackupScopeValue] = Field(default_factory=list)
    artifact_name: str
    verified: bool = False
    details: dict[str, Any] = Field(default_factory=dict)
    log_messages: list[str] = Field(default_factory=list)


__all__ = [
    "BACKUP_JOB_TYPES",
    "BACKUP_SCOPE_DEPLOYMENT_COMPOSE_DIRECTORY",
    "BACKUP_SCOPE_DEPLOYMENT_METADATA",
    "BACKUP_SCOPE_DEPLOYMENT_NAMED_VOLUMES",
    "BACKUP_STATUS_PENDING",
    "BACKUP_STATUS_VERIFYING",
    "BACKUP_TARGET_TYPE_EXTERNAL_DRIVE",
    "BACKUP_TARGET_TYPE_LOCAL_AGENT_FILESYSTEM",
    "BACKUP_TARGET_TYPE_MINIO",
    "BACKUP_TARGET_TYPE_NFS",
    "BACKUP_TARGET_TYPE_S3",
    "BACKUP_TARGET_TYPE_SSH",
    "BackupArtifactResult",
    "BackupCreateRunJobPayload",
    "BackupExecutionContext",
    "BackupNamedVolume",
    "BackupRequest",
    "BackupResult",
    "BackupStatusValue",
    "BackupVerifyRequest",
    "BackupVerifyRunJobPayload",
    "BackupVerifyResult",
    "KnownBackupTargetTypeValue",
    "JOB_TYPE_BACKUP_DEPLOYMENT_CREATE",
    "JOB_TYPE_BACKUP_DEPLOYMENT_VERIFY",
]
