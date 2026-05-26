from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.security import sanitize_json_mapping

GatewayRouteStatusValue = Literal[
    "pending",
    "active",
    "disabled",
    "failed",
    "removed",
    "unknown",
]


class GatewayRouteCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    route_slug: str


class GatewayRouteMutationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class GatewayRouteRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    deployment_id: UUID
    node_id: UUID
    agent_id: UUID
    route_slug: str
    public_path: str
    local_url: str
    upstream_url: str
    status: GatewayRouteStatusValue
    metadata: dict[str, Any] = Field(default_factory=dict, validation_alias="metadata_json")
    created_at: datetime
    updated_at: datetime
    last_applied_at: datetime | None
    disabled_at: datetime | None
    removed_at: datetime | None

    @field_validator("metadata", mode="before")
    @classmethod
    def _sanitize_metadata(cls, value: Any) -> Any:
        if isinstance(value, dict):
            return sanitize_json_mapping(value)
        return value


class GatewayConfigPreviewRead(BaseModel):
    caddyfile: str
    route_count: int


class GatewayConfigApplyRead(BaseModel):
    applied: bool
    route_count: int
    route_ids: list[UUID]
    applied_at: datetime


class GatewayHealthRead(BaseModel):
    reachable: bool
    status: str
    detail: str | None = None
