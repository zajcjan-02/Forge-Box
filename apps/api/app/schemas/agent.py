from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class AgentJoinTokenCreate(BaseModel):
    description: str | None = None
    expires_in_minutes: int | None = Field(default=60, ge=1)
    is_reusable: bool = False


class AgentJoinTokenCreated(BaseModel):
    id: UUID
    token: str
    description: str | None
    expires_at: datetime | None
    used_at: datetime | None
    revoked_at: datetime | None
    is_reusable: bool
    created_at: datetime


class AgentJoinTokenRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    description: str | None
    expires_at: datetime | None
    used_at: datetime | None
    revoked_at: datetime | None
    is_reusable: bool
    created_at: datetime


class AgentRegisterRequest(BaseModel):
    join_token: str
    hostname: str
    os_name: str | None = None
    os_version: str | None = None
    architecture: str | None = None
    agent_version: str


class AgentRegisterResponse(BaseModel):
    agent_id: UUID
    node_id: UUID
    agent_token: str


class AgentHeartbeatRequest(BaseModel):
    agent_id: UUID
    agent_token: str
    status: str = "online"


class AgentHeartbeatResponse(BaseModel):
    agent_id: UUID
    node_id: UUID
    status: str
    last_seen_at: datetime


class AgentMetricSubmitRequest(BaseModel):
    agent_id: UUID
    agent_token: str
    cpu_percent: float
    memory_total_bytes: int
    memory_used_bytes: int
    memory_percent: float
    disk_total_bytes: int
    disk_used_bytes: int
    disk_percent: float
    uptime_seconds: int | None = None
    collected_at: datetime | None = None


class AgentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    node_id: UUID
    node_name: str | None
    name: str
    version: str
    status: str
    last_seen_at: datetime | None
    registered_at: datetime
    created_at: datetime
    updated_at: datetime
