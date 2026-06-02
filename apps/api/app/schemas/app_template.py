from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.deployment import DeploymentRead
from app.schemas.job import JobRead
from app.templates.contracts import validate_template_parameters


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

    @field_validator("parameters", mode="before")
    @classmethod
    def _validate_parameters(cls, value: Any) -> Any:
        return validate_template_parameters(value)


class AppTemplateDeployRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    agent_id: UUID
    deployment_name: str


class AppTemplateDeployResponse(BaseModel):
    deployment: DeploymentRead
    job: JobRead
