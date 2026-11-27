from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.security import sanitize_json_mapping, sanitize_text
from app.services.deployment_constants import (
    DEFAULT_DEPLOYMENTS_LIMIT,
    DEPLOYMENT_RUNTIME_DOCKER_COMPOSE,
    DEPLOYMENT_RUNTIME_UNKNOWN,
    DEPLOYMENT_STATUS_PENDING,
    DEPLOYMENT_STATUS_UNKNOWN,
)
from app.schemas.job import JobRead

DeploymentStatusValue = Literal[
    "pending",
    "deploying",
    "refreshing",
    "running",
    "stopped",
    "restarting",
    "failed",
    "removing",
    "removed",
    "unknown",
]
DeploymentRuntimeValue = Literal["docker_compose", "unknown"]
INTERNAL_DEPLOYMENT_METADATA_KEYS = frozenset({"template_bindings"})


class RuntimeCapabilitiesRead(BaseModel):
    docker_available: bool
    docker_version: str | None = None
    compose_available: bool
    compose_version: str | None = None
    runtime: DeploymentRuntimeValue = DEPLOYMENT_RUNTIME_DOCKER_COMPOSE
    can_manage_forgebox_deployments: bool


class LatestRuntimeCapabilitiesRead(BaseModel):
    job_id: UUID
    completed_at: datetime
    capabilities: RuntimeCapabilitiesRead


class DeploymentRecordSkeleton(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID | None = None
    node_id: UUID | None = None
    agent_id: UUID | None = None
    name: str | None = None
    runtime: DeploymentRuntimeValue = DEPLOYMENT_RUNTIME_UNKNOWN
    status: DeploymentStatusValue = DEPLOYMENT_STATUS_UNKNOWN
    runtime_deployment_id: str | None = None
    working_directory: str | None = None
    metadata_json: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime | None = None
    updated_at: datetime | None = None
    last_seen_at: datetime | None = None
    removed_at: datetime | None = None


class DeploymentCreateSkeleton(BaseModel):
    model_config = ConfigDict(extra="forbid")

    node_id: UUID | None = None
    agent_id: UUID | None = None
    name: str
    runtime: DeploymentRuntimeValue = DEPLOYMENT_RUNTIME_DOCKER_COMPOSE
    status: DeploymentStatusValue = DEPLOYMENT_STATUS_PENDING
    runtime_deployment_id: str | None = None
    working_directory: str | None = None
    metadata_json: dict[str, Any] = Field(default_factory=dict)


class DeploymentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    node_id: UUID
    agent_id: UUID
    name: str
    runtime: DeploymentRuntimeValue
    status: DeploymentStatusValue
    runtime_deployment_id: str | None
    working_directory: str | None
    metadata: dict[str, Any] = Field(default_factory=dict, validation_alias="metadata_json")
    created_at: datetime
    updated_at: datetime
    last_seen_at: datetime | None
    removed_at: datetime | None

    @field_validator("metadata", mode="before")
    @classmethod
    def _sanitize_metadata(cls, value: Any) -> Any:
        if isinstance(value, dict):
            public_value = {
                key: item for key, item in value.items() if str(key) not in INTERNAL_DEPLOYMENT_METADATA_KEYS
            }
            return sanitize_json_mapping(public_value)
        return value


class DeploymentEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    deployment_id: UUID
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


class RuntimeHelperRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DeploymentListFilters(BaseModel):
    agent_id: UUID | None = None
    node_id: UUID | None = None
    status: DeploymentStatusValue | None = None
    limit: int = Field(default=DEFAULT_DEPLOYMENTS_LIMIT, ge=1)


class RuntimeJobQueuedResponse(BaseModel):
    job: JobRead


class RuntimeDeploymentJobResponse(BaseModel):
    deployment: DeploymentRead
    job: JobRead
