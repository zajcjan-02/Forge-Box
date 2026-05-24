from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.schemas.deployment import DeploymentRead
from app.schemas.job import JobRead


class AppTemplateRequirementsRead(BaseModel):
    docker: bool
    compose: bool
    minimum_memory_mb: int


class AppTemplatePortRead(BaseModel):
    name: str
    container_port: int
    host_port: int
    protocol: str


class AppTemplateListItemRead(BaseModel):
    id: str
    name: str
    version: str
    description: str
    runtime: str
    category: str
    is_builtin: bool
    is_deployable: bool


class AppTemplateRead(AppTemplateListItemRead):
    requires: AppTemplateRequirementsRead
    default_ports: list[AppTemplatePortRead]


class AppTemplateDeployRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    agent_id: UUID
    deployment_name: str


class AppTemplateDeployResponse(BaseModel):
    deployment: DeploymentRead
    job: JobRead
