from __future__ import annotations

from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from forgebox_agent.restore.safety import (
    ALLOWED_RESTORE_REQUEST_KEYS,
    BLOCKED_RESTORE_PAYLOAD_KEYS,
    RESTORE_MODE_RESTORE_AS_NEW_DEPLOYMENT,
    RESTORE_STATUS_PENDING,
    RESTORE_STATUS_VALIDATED,
    validate_restore_deployment_name,
    validate_restore_mode,
    validate_restore_payload,
    validate_restore_status,
)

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

        blocked_keys = sorted(BLOCKED_RESTORE_PAYLOAD_KEYS.intersection(value))
        if blocked_keys:
            raise ValueError(f"restore.deployment.create_new payload field '{blocked_keys[0]}' is not allowed.")

        unknown_keys = sorted(set(value) - {"restore_run_id", "backup_run_id", "new_deployment_name"})
        if unknown_keys:
            raise ValueError(f"restore.deployment.create_new payload field '{unknown_keys[0]}' is not allowed.")

        return value

    @field_validator("new_deployment_name")
    @classmethod
    def _validate_new_deployment_name(cls, value: str) -> str:
        return validate_restore_deployment_name(value)


class _BaseRestoreRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    backup_run_id: UUID
    new_deployment_name: str
    restore_mode: AcceptedRestoreModeValue = RESTORE_MODE_RESTORE_AS_NEW_DEPLOYMENT
    target_agent_id: UUID

    @model_validator(mode="before")
    @classmethod
    def _validate_shape(cls, value: Any) -> Any:
        if cls.__name__ == "RestoreExecutionContext":
            if not isinstance(value, dict):
                raise ValueError("Restore payload must be a JSON object.")
            validated = validate_restore_payload(
                {key: value.get(key) for key in ALLOWED_RESTORE_REQUEST_KEYS if key in value}
            )
            return {
                **value,
                **validated,
            }
        return validate_restore_payload(value)

    @field_validator("new_deployment_name")
    @classmethod
    def _validate_deployment_name(cls, value: str) -> str:
        return validate_restore_deployment_name(value)

    @field_validator("restore_mode")
    @classmethod
    def _validate_restore_mode(cls, value: str) -> str:
        return validate_restore_mode(value)


class RestoreValidateRequest(_BaseRestoreRequest):
    pass


class RestoreRequest(_BaseRestoreRequest):
    pass


class RestoreExecutionContext(RestoreRequest):
    restore_run_id: UUID
    job_id: UUID
    source_deployment_id: UUID
    source_deployment_name: str
    target_node_id: UUID
    artifact_name: str
    artifact_path: str
    size_bytes: int | None = Field(default=None, ge=0)
    checksum_sha256: str | None = None
    source_deployment_metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("source_deployment_name")
    @classmethod
    def _validate_source_deployment_name(cls, value: str) -> str:
        return validate_restore_deployment_name(value)

    @field_validator("artifact_name")
    @classmethod
    def _validate_artifact_name(cls, value: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("artifact_name is required.")
        return value.strip()

    @field_validator("artifact_path")
    @classmethod
    def _validate_artifact_path(cls, value: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("artifact_path is required.")
        return value.strip()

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
    def _validate_source_deployment_metadata(cls, value: Any) -> Any:
        if value is None:
            return {}
        if not isinstance(value, dict):
            raise ValueError("source_deployment_metadata must be a JSON object.")
        return value


class RestoreValidateResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    success: bool
    message: str
    status: RestoreStatusValue = RESTORE_STATUS_VALIDATED
    restore_mode: AcceptedRestoreModeValue = RESTORE_MODE_RESTORE_AS_NEW_DEPLOYMENT
    backup_run_id: UUID
    new_deployment_name: str
    target_agent_id: UUID
    eligible: bool = True
    details: dict[str, Any] = Field(default_factory=dict)
    log_messages: list[str] = Field(default_factory=list)

    @field_validator("status")
    @classmethod
    def _validate_status(cls, value: str) -> str:
        return validate_restore_status(value)


class RestoreResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    success: bool
    message: str
    status: RestoreStatusValue = RESTORE_STATUS_PENDING
    restore_mode: AcceptedRestoreModeValue = RESTORE_MODE_RESTORE_AS_NEW_DEPLOYMENT
    backup_run_id: UUID
    new_deployment_name: str
    target_agent_id: UUID
    restored: bool = False
    runtime: Literal["docker_compose", "unknown"] | None = None
    target_deployment_status: Literal["running"] | None = None
    template_id: str | None = None
    runtime_deployment_id: str | None = None
    working_directory: str | None = None
    ports: list[dict[str, str]] = Field(default_factory=list)
    services: list[dict[str, str]] = Field(default_factory=list)
    named_volumes: list[dict[str, str]] = Field(default_factory=list)
    volume_restore_status: Literal["skipped", "restored"] | None = None
    volume_restore_message: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)
    log_messages: list[str] = Field(default_factory=list)

    @field_validator("status")
    @classmethod
    def _validate_status(cls, value: str) -> str:
        return validate_restore_status(value)

    @field_validator("working_directory", "template_id", "runtime_deployment_id", "volume_restore_message")
    @classmethod
    def _normalize_optional_strings(cls, value: str | None) -> str | None:
        if value is None:
            return None
        candidate = value.strip()
        return candidate or None


__all__ = [
    "AcceptedRestoreModeValue",
    "RestoreCreateRunJobPayload",
    "RestoreExecutionContext",
    "KnownRestoreModeValue",
    "RestoreRequest",
    "RestoreResult",
    "RestoreStatusValue",
    "RestoreValidateRequest",
    "RestoreValidateResult",
]
