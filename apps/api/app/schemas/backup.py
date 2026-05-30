from datetime import datetime
from typing import Any, ClassVar, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.security import sanitize_json_mapping, sanitize_text
from app.schemas.job import AgentAuthRequest, JobRead
from app.services.backup_constants import (
    ALLOWED_BACKUP_REQUEST_KEYS,
    ALLOWED_BACKUP_RUN_JOB_KEYS,
    BACKUP_ARCHIVE_FORMAT_VERSION,
    BACKUP_SCOPE_DEPLOYMENT_COMPOSE_DIRECTORY,
    BACKUP_SCOPE_DEPLOYMENT_METADATA,
    BACKUP_SCOPE_DEPLOYMENT_NAMED_VOLUMES,
    BACKUP_STATUS_PENDING,
    BACKUP_STATUS_UNKNOWN,
    BACKUP_TARGET_TYPE_EXTERNAL_DRIVE,
    BACKUP_TARGET_TYPE_LOCAL_AGENT_FILESYSTEM,
    BACKUP_TARGET_TYPE_MINIO,
    BACKUP_TARGET_TYPE_NFS,
    BACKUP_TARGET_TYPE_S3,
    BACKUP_TARGET_TYPE_SSH,
    BLOCKED_BACKUP_PAYLOAD_KEYS,
    JOB_TYPE_BACKUP_DEPLOYMENT_CREATE,
    JOB_TYPE_BACKUP_DEPLOYMENT_VERIFY,
)
from app.services.backup_rules import (
    validate_backup_artifact_name,
    validate_backup_policy_name,
    validate_backup_scopes,
    validate_backup_target_config,
    validate_backup_target_type,
)
from app.templates.rules import validate_template_deployment_name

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

BackupJobTypeValue = Literal[
    "backup.deployment.create",
    "backup.deployment.verify",
]


class BackupArchiveMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid")

    format_version: str = BACKUP_ARCHIVE_FORMAT_VERSION
    forgebox_version: str = "0.1.0"
    deployment_id: str
    deployment_name: str
    template_id: str
    created_at: datetime
    scopes: list[BackupScopeValue] = Field(default_factory=list)
    files: list[dict[str, Any]] = Field(default_factory=list)
    volumes: list[dict[str, Any]] = Field(default_factory=list)

    @field_validator("scopes", mode="before")
    @classmethod
    def _validate_scopes(cls, value: Any) -> list[str]:
        return validate_backup_scopes(value)


class BackupScope(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: BackupScopeValue


class BackupTarget(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: KnownBackupTargetTypeValue


class BackupPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid")

    deployment_id: UUID | None = None
    deployment_name: str | None = None
    target: BackupTarget
    scopes: list[BackupScopeValue] = Field(default_factory=list)
    enabled: bool = True


class BackupArtifact(BaseModel):
    model_config = ConfigDict(extra="forbid")

    artifact_name: str
    target_type: AcceptedBackupTargetTypeValue = BACKUP_TARGET_TYPE_LOCAL_AGENT_FILESYSTEM
    status: BackupStatusValue = BACKUP_STATUS_PENDING
    metadata: BackupArchiveMetadata | None = None

    @field_validator("artifact_name")
    @classmethod
    def _validate_artifact_name(cls, value: str) -> str:
        return validate_backup_artifact_name(value)


class BackupRun(BaseModel):
    model_config = ConfigDict(extra="forbid")

    deployment_id: UUID | None = None
    deployment_name: str | None = None
    job_type: BackupJobTypeValue | None = None
    status: BackupStatusValue = BACKUP_STATUS_UNKNOWN
    target_type: AcceptedBackupTargetTypeValue = BACKUP_TARGET_TYPE_LOCAL_AGENT_FILESYSTEM
    scopes: list[BackupScopeValue] = Field(default_factory=list)
    artifact_name: str | None = None
    created_at: datetime | None = None
    completed_at: datetime | None = None
    details: dict[str, Any] = Field(default_factory=dict)

    @field_validator("details", mode="before")
    @classmethod
    def _sanitize_details(cls, value: Any) -> Any:
        if isinstance(value, dict):
            return sanitize_json_mapping(value)
        return value


class BackupEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_type: str
    status: BackupStatusValue | None = None
    message: str
    created_at: datetime | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("message", mode="before")
    @classmethod
    def _sanitize_message(cls, value: Any) -> Any:
        if isinstance(value, str):
            return sanitize_text(value)
        return value

    @field_validator("metadata", mode="before")
    @classmethod
    def _sanitize_metadata(cls, value: Any) -> Any:
        if isinstance(value, dict):
            return sanitize_json_mapping(value)
        return value


class BackupPolicyCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    deployment_id: UUID
    name: str
    target_type: str
    scopes: list[str]
    target_config: dict[str, Any] = Field(default_factory=dict)

    @field_validator("name")
    @classmethod
    def _validate_name(cls, value: str) -> str:
        return validate_backup_policy_name(value)

    @field_validator("target_type")
    @classmethod
    def _validate_target_type(cls, value: str) -> str:
        return validate_backup_target_type(value)

    @field_validator("scopes", mode="before")
    @classmethod
    def _validate_scopes(cls, value: Any) -> list[str]:
        return validate_backup_scopes(value)

    @field_validator("target_config", mode="before")
    @classmethod
    def _validate_target_config(cls, value: Any) -> dict[str, str]:
        return validate_backup_target_config(value)


class BackupPolicyUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool


class BackupRunCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BackupPolicyRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    deployment_id: UUID
    agent_id: UUID
    node_id: UUID
    name: str
    target_type: AcceptedBackupTargetTypeValue
    target_config: dict[str, Any] = Field(default_factory=dict, validation_alias="target_config_json")
    scopes: list[BackupScopeValue] = Field(default_factory=list, validation_alias="scopes_json")
    enabled: bool
    created_at: datetime
    updated_at: datetime

    @field_validator("target_config", mode="before")
    @classmethod
    def _sanitize_target_config(cls, value: Any) -> Any:
        if isinstance(value, dict):
            return sanitize_json_mapping(value)
        return value

    @field_validator("scopes", mode="before")
    @classmethod
    def _sanitize_scopes(cls, value: Any) -> Any:
        if isinstance(value, list):
            return validate_backup_scopes(value)
        return value


class BackupRunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    policy_id: UUID
    deployment_id: UUID
    agent_id: UUID
    node_id: UUID
    job_id: UUID | None
    status: BackupStatusValue
    artifact_name: str
    artifact_path: str | None
    size_bytes: int | None
    checksum_sha256: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime
    error_message: str | None
    metadata: dict[str, Any] = Field(default_factory=dict, validation_alias="metadata_json")

    @field_validator("error_message", mode="before")
    @classmethod
    def _sanitize_error_message(cls, value: Any) -> Any:
        if isinstance(value, str):
            return sanitize_text(value)
        return value

    @field_validator("metadata", mode="before")
    @classmethod
    def _sanitize_metadata(cls, value: Any) -> Any:
        if isinstance(value, dict):
            return sanitize_json_mapping(value)
        return value


class BackupEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    backup_run_id: UUID
    level: str
    event_type: str
    message: str
    metadata: dict[str, Any] = Field(default_factory=dict, validation_alias="metadata_json")
    created_at: datetime

    @field_validator("message", mode="before")
    @classmethod
    def _sanitize_message(cls, value: Any) -> Any:
        if isinstance(value, str):
            return sanitize_text(value)
        return value

    @field_validator("metadata", mode="before")
    @classmethod
    def _sanitize_metadata(cls, value: Any) -> Any:
        if isinstance(value, dict):
            return sanitize_json_mapping(value)
        return value


class BackupRunJobResponse(BaseModel):
    backup_run: BackupRunRead
    job: JobRead


class BackupNamedVolumeRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str

    @field_validator("name")
    @classmethod
    def _validate_name(cls, value: str) -> str:
        return validate_backup_artifact_name(value)


class AgentBackupRunContextRequest(AgentAuthRequest):
    job_id: UUID


class AgentBackupArtifactResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str
    artifact_name: str
    artifact_path: str
    size_bytes: int = Field(ge=0)
    checksum_sha256: str

    @field_validator("message", mode="before")
    @classmethod
    def _sanitize_message(cls, value: Any) -> Any:
        if isinstance(value, str):
            return sanitize_text(value)
        return value

    @field_validator("artifact_name")
    @classmethod
    def _validate_artifact_name(cls, value: str) -> str:
        return validate_backup_artifact_name(value)

    @field_validator("artifact_path", mode="before")
    @classmethod
    def _sanitize_artifact_path(cls, value: Any) -> Any:
        if isinstance(value, str):
            candidate = sanitize_text(value)
            if not candidate:
                raise ValueError("artifact_path is required.")
            return candidate
        return value

    @field_validator("checksum_sha256")
    @classmethod
    def _validate_checksum_sha256(cls, value: str) -> str:
        candidate = value.strip().lower()
        if len(candidate) != 64 or any(ch not in "0123456789abcdef" for ch in candidate):
            raise ValueError("checksum_sha256 must be a 64-character lowercase hex string.")
        return candidate


class AgentBackupRunCompleteRequest(AgentAuthRequest):
    job_id: UUID
    result: AgentBackupArtifactResult


class AgentBackupRunFailRequest(AgentAuthRequest):
    job_id: UUID
    error_message: str

    @field_validator("error_message", mode="before")
    @classmethod
    def _sanitize_error_message(cls, value: Any) -> Any:
        if isinstance(value, str):
            candidate = sanitize_text(value)
            if not candidate:
                raise ValueError("error_message is required.")
            return candidate
        return value


class AgentBackupRunContextRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    backup_run_id: UUID
    policy_id: UUID
    job_id: UUID
    deployment_id: UUID
    deployment_name: str
    target_type: AcceptedBackupTargetTypeValue
    scopes: list[BackupScopeValue] = Field(default_factory=list)
    artifact_name: str
    artifact_path: str | None = None
    size_bytes: int | None = None
    checksum_sha256: str | None = None
    deployment_metadata: dict[str, Any] = Field(default_factory=dict)
    runtime: str | None = None
    runtime_deployment_id: str | None = None
    compose_directory: str | None = None
    named_volumes: list[BackupNamedVolumeRead] = Field(default_factory=list)

    @field_validator("deployment_name")
    @classmethod
    def _validate_deployment_name(cls, value: str) -> str:
        try:
            validate_template_deployment_name(value)
        except ValueError as exc:
            raise ValueError(str(exc)) from exc
        return value.strip()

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
    def _sanitize_deployment_metadata(cls, value: Any) -> Any:
        if isinstance(value, dict):
            return sanitize_json_mapping(value)
        return value

    @field_validator("artifact_path", "runtime", "runtime_deployment_id", "compose_directory", mode="before")
    @classmethod
    def _sanitize_optional_strings(cls, value: Any) -> Any:
        if isinstance(value, str):
            candidate = sanitize_text(value)
            return candidate or None
        return value

    @field_validator("checksum_sha256")
    @classmethod
    def _validate_optional_checksum_sha256(cls, value: str | None) -> str | None:
        if value is None:
            return None
        candidate = value.strip().lower()
        if len(candidate) != 64 or any(ch not in "0123456789abcdef" for ch in candidate):
            raise ValueError("checksum_sha256 must be a 64-character lowercase hex string.")
        return candidate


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


class BackupCreateRequest(_BaseBackupJobRequest):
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
