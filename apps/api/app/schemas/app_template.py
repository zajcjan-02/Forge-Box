from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.deployment import DeploymentRead
from app.schemas.job import JobRead
from app.templates.contracts import (
    validate_template_parameters,
    validate_template_secret_definitions,
)


class AppTemplateRequirementsRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    docker: bool
    compose: bool
    minimum_memory_mb: int


class AppTemplatePortRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    container_port: int
    host_port: int
    protocol: str


class AppTemplateListItemRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    version: str
    description: str
    runtime: str
    category: str
    is_builtin: bool
    is_deployable: bool


class AppTemplateRead(AppTemplateListItemRead):
    model_config = ConfigDict(extra="forbid")

    requires: AppTemplateRequirementsRead
    default_ports: list[AppTemplatePortRead]
    parameters: list[dict[str, Any]] = Field(default_factory=list)
    secrets: list[dict[str, Any]] = Field(default_factory=list)

    @field_validator("parameters", mode="before")
    @classmethod
    def _validate_parameters(cls, value: Any) -> Any:
        return validate_template_parameters(value)

    @field_validator("secrets", mode="before")
    @classmethod
    def _validate_secrets(cls, value: Any) -> Any:
        return validate_template_secret_definitions(value)


class AppTemplateSecretReferenceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    secret_id: UUID


class AppTemplateDeployRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    agent_id: UUID
    deployment_name: str
    parameters: dict[str, Any] = Field(default_factory=dict)
    secrets: dict[str, AppTemplateSecretReferenceRequest] = Field(default_factory=dict)


class AppTemplateDeployResponse(BaseModel):
    deployment: DeploymentRead
    job: JobRead


class AgentTemplateDeploymentExecutionContextRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    agent_id: UUID
    agent_token: str
    job_id: UUID


class AgentTemplateDeploymentExecutionContextRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job_id: UUID
    deployment_id: UUID
    template_id: str
    deployment_name: str
    runtime_deployment_id: str
    parameters: dict[str, Any] = Field(default_factory=dict)
    secrets: dict[str, str] = Field(default_factory=dict)
