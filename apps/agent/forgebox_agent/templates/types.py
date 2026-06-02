from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class TemplateRequirements:
    docker: bool
    compose: bool
    minimum_memory_mb: int


@dataclass(frozen=True)
class TemplatePort:
    name: str
    container_port: int
    host_port: int
    protocol: str = "tcp"

    @property
    def url(self) -> str:
        return f"http://localhost:{self.host_port}"


@dataclass(frozen=True)
class TemplateDefinition:
    id: str
    name: str
    version: str
    description: str
    runtime: str
    category: str
    is_builtin: bool
    is_deployable: bool
    requires: TemplateRequirements
    default_ports: tuple[TemplatePort, ...]
    service_name: str
    image: str
    parameters: tuple[dict[str, Any], ...] = ()
    secrets: tuple[dict[str, Any], ...] = ()
