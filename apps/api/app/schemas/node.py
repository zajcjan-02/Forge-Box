from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.security import sanitize_json_mapping

NodeSourceTypeValue = Literal["local_control_plane", "registered_agent", "unknown"]
AgentDisplayStatusValue = Literal["online", "stale", "offline", "unknown"]


class NodeSourceRead(BaseModel):
    source_type: NodeSourceTypeValue
    managed_by_agent: bool
    agent_id: UUID | None = None
    agent_name: str | None = None
    agent_version: str | None = None
    agent_status: AgentDisplayStatusValue = "unknown"
    agent_last_seen_at: datetime | None = None


class NodeHostInfoRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    node_id: UUID
    host_display_name: str | None
    environment_hostname: str | None
    container_hostname: str | None
    os_name: str | None
    os_version: str | None
    kernel_version: str | None
    architecture: str | None
    machine: str | None
    cpu_model: str | None
    cpu_physical_cores: int | None
    cpu_logical_cores: int | None
    memory_total_bytes: int | None
    environment_type: str | None
    is_containerized: bool | None
    runtime: str | None
    docker_available: bool | None
    docker_version: str | None
    compose_available: bool | None
    compose_version: str | None
    can_manage_forgebox_deployments: bool | None
    metadata: dict[str, Any] = Field(default_factory=dict, validation_alias="metadata_json")
    collected_at: datetime

    @field_validator("metadata", mode="before")
    @classmethod
    def _sanitize_metadata(cls, value: Any) -> Any:
        if isinstance(value, dict):
            return sanitize_json_mapping(value)
        return value


class NodeHostInfoEnvelope(BaseModel):
    host_info: NodeHostInfoRead | None


class NodeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    hostname: str | None
    role: str
    status: str
    runtime: str | None
    is_local: bool
    os_name: str | None
    os_version: str | None
    architecture: str | None
    cpu_model: str | None
    cpu_cores: int | None
    memory_total_bytes: int | None
    last_seen_at: datetime | None
    created_at: datetime
    updated_at: datetime
    source: NodeSourceRead
    host_info_collected: bool
    metrics_collected: bool


class NodeMetricSnapshotRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    node_id: UUID
    cpu_percent: float
    memory_total_bytes: int
    memory_used_bytes: int
    memory_percent: float
    disk_total_bytes: int
    disk_used_bytes: int
    disk_percent: float
    uptime_seconds: int | None
    collected_at: datetime
