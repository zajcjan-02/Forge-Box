from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.security import sanitize_json_mapping, sanitize_text
from app.services.backup_rules import validate_backup_artifact_name
from app.services.restore_constants import (
    ALLOWED_RESTORE_RUN_JOB_KEYS,
    FORBIDDEN_RESTORE_PAYLOAD_KEYS,
    JOB_TYPE_RESTORE_DEPLOYMENT_CREATE_NEW,
    JOB_TYPE_RESTORE_DEPLOYMENT_VALIDATE_BACKUP,
    RESTORE_MODE_RESTORE_AS_NEW_DEPLOYMENT,
    RESTORE_MODE_RESTORE_FILES_ONLY,
    RESTORE_MODE_RESTORE_OVER_EXISTING_DEPLOYMENT,
    RESTORE_MODE_RESTORE_TO_EXTERNAL_PATH,
    RESTORE_MODE_RESTORE_VOLUME_ONLY,
    RESTORE_STATUS_PENDING,
    RESTORE_STATUS_UNKNOWN,
)
from app.services.restore_rules import (
    validate_restore_deployment_name,
    validate_restore_mode,
    validate_restore_as_new_request_payload,
    validate_restore_payload,
    validate_restore_run_create_payload,
    validate_restore_run_job_payload,
    validate_restore_status,
)
from app.schemas.job import AgentAuthRequest, JobRead

RestoreStatusValue = Literal[
    "pending",
    "queued",
    "running",
    "succeeded",
    "failed",
    "cancelled",
    "validating",
    "validated",
    "validation_failed",
    "starting_restored_deployment",
    "unknown",
]

KnownRestoreModeValue = Literal[
    "restore_as_new_deployment",
    "restore_over_existing_deployment",
    "restore_files_only",
    "restore_volume_only",
    "restore_to_external_path",
]

AcceptedRestoreModeValue = Literal["restore_as_new_deployment"]

RestoreJobTypeValue = Literal[
    "restore.deployment.create_new",
    "restore.deployment.validate_backup",
]


class RestoreMode(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: KnownRestoreModeValue

    @field_validator("name")
    @classmethod
    def _validate_name(cls, value: str) -> str:
        return validate_restore_mode(value)


class RestoreArtifactReference(BaseModel):
    model_config = ConfigDict(extra="forbid")

    backup_run_id: UUID
    artifact_name: str
    artifact_path: str | None = None
    checksum_sha256: str | None = None

    @field_validator("artifact_name")
    @classmethod
    def _validate_artifact_name(cls, value: str) -> str:
        return validate_backup_artifact_name(value)

    @field_validator("artifact_path", "checksum_sha256", mode="before")
    @classmethod
    def _sanitize_optional_strings(cls, value: Any) -> Any:
        if isinstance(value, str):
            candidate = sanitize_text(value)
            return candidate or None
        return value


class RestoreTarget(BaseModel):
    model_config = ConfigDict(extra="forbid")

    backup_run_id: UUID
    new_deployment_name: str
    restore_mode: AcceptedRestoreModeValue = RESTORE_MODE_RESTORE_AS_NEW_DEPLOYMENT
    target_agent_id: UUID

    @model_validator(mode="before")
    @classmethod
    def _validate_shape(cls, value: Any) -> Any:
        return validate_restore_payload(value)

    @field_validator("new_deployment_name")
    @classmethod
    def _validate_deployment_name(cls, value: str) -> str:
        return validate_restore_deployment_name(value)

    @field_validator("restore_mode")
    @classmethod
    def _validate_restore_mode(cls, value: str) -> str:
        return validate_restore_mode(value)


class RestorePlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target: RestoreTarget
    artifact: RestoreArtifactReference
    requested_at: datetime | None = None
    details: dict[str, Any] = Field(default_factory=dict)

    @field_validator("details", mode="before")
    @classmethod
    def _sanitize_details(cls, value: Any) -> Any:
        if isinstance(value, dict):
            return sanitize_json_mapping(value)
        return value


class RestoreRun(BaseModel):
    model_config = ConfigDict(extra="forbid")

    restore_id: UUID | None = None
    status: RestoreStatusValue = RESTORE_STATUS_UNKNOWN
    job_type: RestoreJobTypeValue | None = None
    target: RestoreTarget
    artifact: RestoreArtifactReference
    created_at: datetime | None = None
    completed_at: datetime | None = None
    details: dict[str, Any] = Field(default_factory=dict)

    @field_validator("status")
    @classmethod
    def _validate_status(cls, value: str) -> str:
        return validate_restore_status(value)

    @field_validator("details", mode="before")
    @classmethod
    def _sanitize_details(cls, value: Any) -> Any:
        if isinstance(value, dict):
            return sanitize_json_mapping(value)
        return value


class RestoreEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_type: str
    status: RestoreStatusValue = RESTORE_STATUS_PENDING
    message: str
    created_at: datetime | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("status")
    @classmethod
    def _validate_status(cls, value: str) -> str:
        return validate_restore_status(value)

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


class RestoreRunCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    backup_run_id: UUID
    target_agent_id: UUID
    new_deployment_name: str
    mode: AcceptedRestoreModeValue = RESTORE_MODE_RESTORE_AS_NEW_DEPLOYMENT

    @model_validator(mode="before")
    @classmethod
    def _validate_shape(cls, value: Any) -> Any:
        return validate_restore_run_create_payload(value)

    @field_validator("new_deployment_name")
    @classmethod
    def _validate_deployment_name(cls, value: str) -> str:
        return validate_restore_deployment_name(value)

    @field_validator("mode")
    @classmethod
    def _validate_mode(cls, value: str) -> str:
        return validate_restore_mode(value)


class RestoreAsNewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_agent_id: UUID
    new_deployment_name: str

    @model_validator(mode="before")
    @classmethod
    def _validate_shape(cls, value: Any) -> Any:
        return validate_restore_as_new_request_payload(value)

    @field_validator("new_deployment_name")
    @classmethod
    def _validate_deployment_name(cls, value: str) -> str:
        return validate_restore_deployment_name(value)


class RestoreRunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    backup_run_id: UUID
    source_deployment_id: UUID
    target_deployment_id: UUID | None
    target_agent_id: UUID
    target_node_id: UUID
    job_id: UUID | None
    mode: AcceptedRestoreModeValue
    new_deployment_name: str
    status: RestoreStatusValue
    artifact_name: str
    artifact_path: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime
    error_message: str | None
    metadata: dict[str, Any] = Field(default_factory=dict, validation_alias="metadata_json")

    @field_validator("mode")
    @classmethod
    def _validate_mode(cls, value: str) -> str:
        return validate_restore_mode(value)

    @field_validator("status")
    @classmethod
    def _validate_status(cls, value: str) -> str:
        return validate_restore_status(value)

    @field_validator("artifact_name")
    @classmethod
    def _validate_artifact_name(cls, value: str) -> str:
        return validate_backup_artifact_name(value)

    @field_validator("artifact_path", "error_message", mode="before")
    @classmethod
    def _sanitize_optional_strings(cls, value: Any) -> Any:
        if isinstance(value, str):
            return sanitize_text(value)
        return value

    @field_validator("metadata", mode="before")
    @classmethod
    def _sanitize_metadata(cls, value: Any) -> Any:
        if isinstance(value, dict):
            return sanitize_json_mapping(value)
        return value


class RestoreEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    restore_run_id: UUID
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


class RestoreRunJobResponse(BaseModel):
    restore_run: RestoreRunRead
    job: JobRead


class AgentRestoreRunContextRequest(AgentAuthRequest):
    job_id: UUID


class AgentRestoreNamedVolumeRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str

    @field_validator("name")
    @classmethod
    def _validate_name(cls, value: str) -> str:
        return validate_backup_artifact_name(value)


class AgentRestoreRunContextRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    restore_run_id: UUID
    backup_run_id: UUID
    job_id: UUID
    source_deployment_id: UUID
    source_deployment_name: str
    target_agent_id: UUID
    target_node_id: UUID
    new_deployment_name: str
    restore_mode: AcceptedRestoreModeValue
    artifact_name: str
    artifact_path: str
    size_bytes: int | None = Field(default=None, ge=0)
    checksum_sha256: str | None = None
    source_deployment_metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("source_deployment_name", "new_deployment_name")
    @classmethod
    def _validate_deployment_name(cls, value: str) -> str:
        return validate_restore_deployment_name(value)

    @field_validator("restore_mode")
    @classmethod
    def _validate_restore_mode(cls, value: str) -> str:
        return validate_restore_mode(value)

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
    def _validate_optional_checksum_sha256(cls, value: str | None) -> str | None:
        if value is None:
            return None
        candidate = value.strip().lower()
        if len(candidate) != 64 or any(ch not in "0123456789abcdef" for ch in candidate):
            raise ValueError("checksum_sha256 must be a 64-character lowercase hex string.")
        return candidate

    @field_validator("source_deployment_metadata", mode="before")
    @classmethod
    def _sanitize_source_deployment_metadata(cls, value: Any) -> Any:
        if isinstance(value, dict):
            return sanitize_json_mapping(value)
        return value


class AgentRestoreRunStartRequest(AgentAuthRequest):
    job_id: UUID


class AgentRestorePortRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    url: str

    @field_validator("name", "url", mode="before")
    @classmethod
    def _sanitize_required_strings(cls, value: Any) -> Any:
        if isinstance(value, str):
            candidate = sanitize_text(value)
            if not candidate:
                raise ValueError("restore result values must be non-empty strings.")
            return candidate
        return value


class AgentRestoreServiceRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    state: str

    @field_validator("name", "state", mode="before")
    @classmethod
    def _sanitize_required_strings(cls, value: Any) -> Any:
        if isinstance(value, str):
            candidate = sanitize_text(value)
            if not candidate:
                raise ValueError("restore result values must be non-empty strings.")
            return candidate
        return value


class AgentRestoreRunCompleteResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str
    runtime: Literal["docker_compose"]
    target_deployment_status: Literal["running"]
    template_id: str
    runtime_deployment_id: str
    working_directory: str | None = None
    ports: list[AgentRestorePortRead] = Field(default_factory=list)
    services: list[AgentRestoreServiceRead] = Field(default_factory=list)
    named_volumes: list[AgentRestoreNamedVolumeRead] = Field(default_factory=list)
    volume_restore_status: Literal["skipped", "restored"] = "skipped"
    volume_restore_message: str | None = None

    @field_validator("message", "template_id", "runtime_deployment_id", mode="before")
    @classmethod
    def _sanitize_required_strings(cls, value: Any) -> Any:
        if isinstance(value, str):
            candidate = sanitize_text(value)
            if not candidate:
                raise ValueError("restore completion values must be non-empty strings.")
            return candidate
        return value

    @field_validator("working_directory", "volume_restore_message", mode="before")
    @classmethod
    def _sanitize_optional_strings(cls, value: Any) -> Any:
        if isinstance(value, str):
            candidate = sanitize_text(value)
            return candidate or None
        return value

    @model_validator(mode="after")
    def _validate_working_directory_suffix(self) -> "AgentRestoreRunCompleteResult":
        if self.working_directory is None:
            return self

        normalized = self.working_directory.replace("\\", "/").rstrip("/")
        expected_suffix = f"/compose/{self.runtime_deployment_id}"
        if not normalized.endswith(expected_suffix):
            raise ValueError("working_directory must end with /compose/<runtime_deployment_id>.")
        return self


class AgentRestoreRunCompleteRequest(AgentAuthRequest):
    job_id: UUID
    result: AgentRestoreRunCompleteResult


class AgentRestoreRunFailRequest(AgentAuthRequest):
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


class RestoreCreateRunJobPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    restore_run_id: UUID
    backup_run_id: UUID
    new_deployment_name: str

    @model_validator(mode="before")
    @classmethod
    def _validate_shape(cls, value: Any) -> Any:
        if not isinstance(value, dict):
            raise ValueError("Restore job payload must be a JSON object.")

        blocked_keys = sorted(FORBIDDEN_RESTORE_PAYLOAD_KEYS.intersection(value))
        if blocked_keys:
            raise ValueError(f"restore.deployment.create_new payload field '{blocked_keys[0]}' is not allowed.")

        unknown_keys = sorted(set(value) - ALLOWED_RESTORE_RUN_JOB_KEYS)
        if unknown_keys:
            raise ValueError(f"restore.deployment.create_new payload field '{unknown_keys[0]}' is not allowed.")

        return validate_restore_run_job_payload(value)

    @field_validator("new_deployment_name")
    @classmethod
    def _validate_deployment_name(cls, value: str) -> str:
        return validate_restore_deployment_name(value)


__all__ = [
    "AcceptedRestoreModeValue",
    "JOB_TYPE_RESTORE_DEPLOYMENT_CREATE_NEW",
    "JOB_TYPE_RESTORE_DEPLOYMENT_VALIDATE_BACKUP",
    "KnownRestoreModeValue",
    "RESTORE_MODE_RESTORE_AS_NEW_DEPLOYMENT",
    "RESTORE_MODE_RESTORE_FILES_ONLY",
    "RESTORE_MODE_RESTORE_OVER_EXISTING_DEPLOYMENT",
    "RESTORE_MODE_RESTORE_TO_EXTERNAL_PATH",
    "RESTORE_MODE_RESTORE_VOLUME_ONLY",
    "AgentRestoreNamedVolumeRead",
    "AgentRestorePortRead",
    "AgentRestoreRunCompleteRequest",
    "AgentRestoreRunCompleteResult",
    "AgentRestoreRunContextRead",
    "AgentRestoreRunContextRequest",
    "AgentRestoreRunFailRequest",
    "AgentRestoreRunStartRequest",
    "AgentRestoreServiceRead",
    "RestoreAsNewRequest",
    "RestoreCreateRunJobPayload",
    "RestoreArtifactReference",
    "RestoreEvent",
    "RestoreEventRead",
    "RestoreJobTypeValue",
    "RestoreMode",
    "RestorePlan",
    "RestoreRun",
    "RestoreRunCreateRequest",
    "RestoreRunJobResponse",
    "RestoreRunRead",
    "RestoreStatusValue",
    "RestoreTarget",
]
