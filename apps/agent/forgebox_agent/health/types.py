from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from forgebox_agent.audit import sanitize_audit_message, sanitize_audit_reference
from forgebox_agent.health.safety import (
    HEALTH_STATUS_UNKNOWN,
    HEALTH_TARGET_TYPE_DEPLOYMENT,
    validate_health_status,
    validate_health_target_type,
    validate_probe_definition_shape,
)
from forgebox_agent.security import sanitize_text
from forgebox_agent.templates import validate_template_deployment_name

HealthStatusValue = Literal[
    "unknown",
    "healthy",
    "degraded",
    "unhealthy",
    "stale",
    "checking",
    "check_failed",
    "not_applicable",
]

ActiveHealthTargetTypeValue = Literal[
    "node",
    "agent",
    "deployment",
    "gateway_route",
    "backup_run",
    "restore_run",
]


class HealthSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_type: ActiveHealthTargetTypeValue
    target_id: str
    status: HealthStatusValue = HEALTH_STATUS_UNKNOWN
    summary: str
    checked_at: datetime
    details: dict[str, Any] = Field(default_factory=dict)

    @field_validator("target_type", mode="before")
    @classmethod
    def _validate_target_type(cls, value: object) -> str:
        return validate_health_target_type(value)

    @field_validator("target_id", mode="before")
    @classmethod
    def _validate_target_id(cls, value: object) -> str | None:
        validated = sanitize_audit_reference(value, field_name="target_id")
        if validated is None:
            raise ValueError("target_id is required.")
        return validated

    @field_validator("status", mode="before")
    @classmethod
    def _validate_status(cls, value: object) -> str:
        return validate_health_status(value)

    @field_validator("summary", mode="before")
    @classmethod
    def _validate_summary(cls, value: object) -> str:
        return sanitize_audit_message(value)

    @field_validator("details", mode="before")
    @classmethod
    def _validate_details(cls, value: object) -> dict[str, Any]:
        return _validate_json_object(value, field_name="details")


class AgentHealthCheckRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    agent_id: str
    agent_version: str
    uptime_seconds: int | None = None
    heartbeat_age_seconds: int | None = None

    @field_validator("agent_id", mode="before")
    @classmethod
    def _validate_agent_id(cls, value: object) -> str | None:
        validated = sanitize_audit_reference(value, field_name="agent_id")
        if validated is None:
            raise ValueError("agent_id is required.")
        return validated

    @field_validator("agent_version", mode="before")
    @classmethod
    def _validate_agent_version(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("agent_version must be a string.")
        candidate = sanitize_text(value).strip()
        if not candidate:
            raise ValueError("agent_version is required.")
        return candidate

    @field_validator("uptime_seconds", "heartbeat_age_seconds", mode="before")
    @classmethod
    def _validate_optional_non_negative_ints(cls, value: object) -> int | None:
        if value is None:
            return None
        if not isinstance(value, int) or isinstance(value, bool):
            raise ValueError("health timing values must be integers.")
        if value < 0:
            raise ValueError("health timing values must be greater than or equal to 0.")
        return value


class ManagedDeploymentHealthTarget(BaseModel):
    model_config = ConfigDict(extra="forbid")

    deployment_id: str
    deployment_name: str
    runtime_deployment_id: str | None = None
    template_id: str | None = None
    probe_definition: dict[str, Any] = Field(default_factory=dict)

    @field_validator("deployment_id", mode="before")
    @classmethod
    def _validate_deployment_id(cls, value: object) -> str | None:
        validated = sanitize_audit_reference(value, field_name="deployment_id")
        if validated is None:
            raise ValueError("deployment_id is required.")
        return validated

    @field_validator("deployment_name")
    @classmethod
    def _validate_deployment_name(cls, value: str) -> str:
        validate_template_deployment_name(value)
        return value.strip()

    @field_validator("runtime_deployment_id", "template_id", mode="before")
    @classmethod
    def _validate_optional_identifiers(cls, value: object) -> str | None:
        return sanitize_audit_reference(value, field_name="deployment_health_identifier")

    @field_validator("probe_definition", mode="before")
    @classmethod
    def _validate_probe_definition(cls, value: object) -> dict[str, Any]:
        return validate_probe_definition_shape(value)


class DeploymentHealthCheckRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    deployment_id: str
    deployment_name: str
    runtime_deployment_id: str | None = None
    template_id: str | None = None
    target_type: Literal["deployment"] = HEALTH_TARGET_TYPE_DEPLOYMENT
    probe_definition: dict[str, Any] = Field(default_factory=dict)

    @field_validator("deployment_id", mode="before")
    @classmethod
    def _validate_deployment_id(cls, value: object) -> str | None:
        validated = sanitize_audit_reference(value, field_name="deployment_id")
        if validated is None:
            raise ValueError("deployment_id is required.")
        return validated

    @field_validator("deployment_name")
    @classmethod
    def _validate_deployment_name(cls, value: str) -> str:
        validate_template_deployment_name(value)
        return value.strip()

    @field_validator("runtime_deployment_id", "template_id", mode="before")
    @classmethod
    def _validate_optional_identifiers(cls, value: object) -> str | None:
        return sanitize_audit_reference(value, field_name="deployment_runtime_identifier")

    @field_validator("target_type", mode="before")
    @classmethod
    def _validate_target_type(cls, value: object) -> str:
        target_type = validate_health_target_type(value)
        if target_type != HEALTH_TARGET_TYPE_DEPLOYMENT:
            raise ValueError("target_type must be 'deployment' for deployment health checks.")
        return target_type

    @field_validator("probe_definition", mode="before")
    @classmethod
    def _validate_probe_definition(cls, value: object) -> dict[str, Any]:
        return validate_probe_definition_shape(value)


def _validate_json_object(value: object, *, field_name: str) -> dict[str, Any]:
    if value is None:
        return {}
    if not isinstance(value, Mapping):
        raise ValueError(f"{field_name} must be a JSON object.")

    validated: dict[str, Any] = {}
    for raw_key, raw_value in value.items():
        if not isinstance(raw_key, str):
            raise ValueError(f"{field_name} keys must be strings.")
        validated[raw_key] = raw_value
    return validated
