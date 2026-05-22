from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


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

