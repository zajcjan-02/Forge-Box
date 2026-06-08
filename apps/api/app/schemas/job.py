from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.security import sanitize_json_mapping, sanitize_text


class JobCreateRequest(BaseModel):
    agent_id: UUID
    type: str
    payload: dict[str, Any] = Field(default_factory=dict)


class JobListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    agent_id: UUID
    agent_name: str | None = None
    node_id: UUID
    node_name: str | None = None
    deployment_id: UUID | None = None
    type: str
    status: str
    correlation_id: str | None = None
    created_at: datetime
    completed_at: datetime | None


class JobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    agent_id: UUID
    agent_name: str | None = None
    node_id: UUID
    node_name: str | None = None
    deployment_id: UUID | None = None
    type: str
    status: str
    correlation_id: str | None = None
    payload: dict[str, Any]
    result: dict[str, Any] | None
    error_message: str | None
    created_at: datetime
    updated_at: datetime
    dispatched_at: datetime | None
    started_at: datetime | None
    completed_at: datetime | None
    cancelled_at: datetime | None

    @field_validator("payload", mode="before")
    @classmethod
    def _sanitize_payload(cls, value: Any) -> Any:
        if isinstance(value, dict):
            return sanitize_json_mapping(value)
        return value

    @field_validator("result", mode="before")
    @classmethod
    def _sanitize_result(cls, value: Any) -> Any:
        if isinstance(value, dict):
            return sanitize_json_mapping(value)
        return value

    @field_validator("error_message", mode="before")
    @classmethod
    def _sanitize_error_message(cls, value: Any) -> Any:
        if isinstance(value, str):
            return sanitize_text(value)
        return value


class JobLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    job_id: UUID
    level: str
    message: str
    created_at: datetime

    @field_validator("message", mode="before")
    @classmethod
    def _sanitize_message(cls, value: Any) -> Any:
        if isinstance(value, str):
            return sanitize_text(value)
        return value


class AgentAuthRequest(BaseModel):
    agent_id: UUID
    agent_token: str


class AgentJobPayload(BaseModel):
    id: UUID
    type: str
    correlation_id: str | None = None
    payload: dict[str, Any]


class AgentJobPollResponse(BaseModel):
    job: AgentJobPayload | None


class AgentJobLogRequest(AgentAuthRequest):
    level: str
    message: str


class AgentJobCompleteRequest(AgentAuthRequest):
    result: dict[str, Any] = Field(default_factory=dict)


class AgentJobFailRequest(AgentAuthRequest):
    error_message: str


class AgentJobRejectRequest(AgentAuthRequest):
    reason: str
