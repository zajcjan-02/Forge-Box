from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

RUNTIME_NAME_DOCKER_COMPOSE = "docker_compose"
RUNTIME_NAME_UNKNOWN = "unknown"
NOT_IMPLEMENTED_IN_STAGE5A = "not implemented in Stage 5A"
DOCKER_COMPOSE_RUNTIME_DISABLED_MESSAGE = (
    "Docker Compose runtime is disabled. Set FORGEBOX_ENABLE_DOCKER_COMPOSE_RUNTIME=true to enable it."
)


class RuntimeCapabilities(BaseModel):
    model_config = ConfigDict(extra="forbid")

    docker_available: bool
    docker_version: str | None = None
    compose_available: bool
    compose_version: str | None = None
    runtime: Literal["docker_compose", "unknown"] = RUNTIME_NAME_DOCKER_COMPOSE
    can_manage_forgebox_deployments: bool


class RuntimeActionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    success: bool
    message: str
    runtime: Literal["docker_compose", "unknown"] = RUNTIME_NAME_DOCKER_COMPOSE
    deployment_name: str | None = None
    project_name: str | None = None
    status: str | None = None
    services: list[dict[str, Any]] | None = None
    details: dict[str, Any] = Field(default_factory=dict)
    log_messages: list[str] = Field(default_factory=list)
