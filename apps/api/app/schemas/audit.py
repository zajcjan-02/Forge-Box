from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.audit.contracts import (
    AUDIT_ACTOR_TYPE_AGENT,
    AUDIT_ACTOR_DISPLAY_MAX_LENGTH,
    AUDIT_IP_ADDRESS_MAX_LENGTH,
    AUDIT_SEVERITY_INFO,
    AUDIT_USER_AGENT_MAX_LENGTH,
    sanitize_audit_message,
    sanitize_audit_optional_text,
    sanitize_correlation_id,
    sanitize_request_id,
    validate_audit_actor_type,
    validate_audit_event_type,
    validate_audit_metadata,
    validate_audit_outcome,
    validate_audit_reference,
    validate_audit_resource_type,
    validate_audit_severity,
)


class AuditActor(BaseModel):
    model_config = ConfigDict(extra="forbid")

    actor_type: str
    actor_id: str | None = None

    @field_validator("actor_type", mode="before")
    @classmethod
    def _validate_actor_type(cls, value: object) -> str:
        return validate_audit_actor_type(value)

    @field_validator("actor_id", mode="before")
    @classmethod
    def _validate_actor_id(cls, value: object) -> str | None:
        return validate_audit_reference(value, field_name="actor_id")


class AuditResource(BaseModel):
    model_config = ConfigDict(extra="forbid")

    resource_type: str
    resource_id: str | None = None

    @field_validator("resource_type", mode="before")
    @classmethod
    def _validate_resource_type(cls, value: object) -> str:
        return validate_audit_resource_type(value)

    @field_validator("resource_id", mode="before")
    @classmethod
    def _validate_resource_id(cls, value: object) -> str | None:
        return validate_audit_reference(value, field_name="resource_id")


class AuditEventCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_type: str
    actor_type: str
    actor_id: str | None = None
    actor_display: str | None = None
    resource_type: str
    resource_id: str | None = None
    outcome: str
    severity: str = Field(default=AUDIT_SEVERITY_INFO)
    correlation_id: str | None = None
    request_id: str | None = None
    message: str
    metadata: dict[str, object] = Field(default_factory=dict)
    ip_address: str | None = None
    user_agent: str | None = None

    @field_validator("event_type", mode="before")
    @classmethod
    def _validate_event_type(cls, value: object) -> str:
        return validate_audit_event_type(value)

    @field_validator("actor_type", mode="before")
    @classmethod
    def _validate_actor_type(cls, value: object) -> str:
        return validate_audit_actor_type(value)

    @field_validator("actor_id", mode="before")
    @classmethod
    def _validate_actor_id(cls, value: object) -> str | None:
        return validate_audit_reference(value, field_name="actor_id")

    @field_validator("actor_display", mode="before")
    @classmethod
    def _validate_actor_display(cls, value: object) -> str | None:
        return sanitize_audit_optional_text(
            value,
            field_name="actor_display",
            max_length=AUDIT_ACTOR_DISPLAY_MAX_LENGTH,
        )

    @field_validator("resource_type", mode="before")
    @classmethod
    def _validate_resource_type(cls, value: object) -> str:
        return validate_audit_resource_type(value)

    @field_validator("resource_id", mode="before")
    @classmethod
    def _validate_resource_id(cls, value: object) -> str | None:
        return validate_audit_reference(value, field_name="resource_id")

    @field_validator("outcome", mode="before")
    @classmethod
    def _validate_outcome(cls, value: object) -> str:
        return validate_audit_outcome(value)

    @field_validator("severity", mode="before")
    @classmethod
    def _validate_severity(cls, value: object) -> str:
        return validate_audit_severity(value)

    @field_validator("correlation_id", mode="before")
    @classmethod
    def _validate_correlation_id(cls, value: object) -> str | None:
        return sanitize_correlation_id(value)

    @field_validator("request_id", mode="before")
    @classmethod
    def _validate_request_id(cls, value: object) -> str | None:
        return sanitize_request_id(value)

    @field_validator("message", mode="before")
    @classmethod
    def _validate_message(cls, value: object) -> str:
        return sanitize_audit_message(value)

    @field_validator("metadata", mode="before")
    @classmethod
    def _validate_metadata(cls, value: object) -> dict[str, object]:
        return validate_audit_metadata(value)

    @field_validator("ip_address", mode="before")
    @classmethod
    def _validate_ip_address(cls, value: object) -> str | None:
        return sanitize_audit_optional_text(
            value,
            field_name="ip_address",
            max_length=AUDIT_IP_ADDRESS_MAX_LENGTH,
        )

    @field_validator("user_agent", mode="before")
    @classmethod
    def _validate_user_agent(cls, value: object) -> str | None:
        return sanitize_audit_optional_text(
            value,
            field_name="user_agent",
            max_length=AUDIT_USER_AGENT_MAX_LENGTH,
        )


class AuditEvent(AuditEventCreate):
    created_at: datetime


class AgentAuditEventCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    agent_id: UUID
    agent_token: str
    event_type: str
    resource_type: str
    resource_id: str | None = None
    outcome: str
    severity: str = Field(default=AUDIT_SEVERITY_INFO)
    correlation_id: str | None = None
    message: str
    metadata: dict[str, object] = Field(default_factory=dict)

    @field_validator("event_type", mode="before")
    @classmethod
    def _validate_event_type(cls, value: object) -> str:
        return validate_audit_event_type(value)

    @field_validator("resource_type", mode="before")
    @classmethod
    def _validate_resource_type(cls, value: object) -> str:
        return validate_audit_resource_type(value)

    @field_validator("resource_id", mode="before")
    @classmethod
    def _validate_resource_id(cls, value: object) -> str | None:
        return validate_audit_reference(value, field_name="resource_id")

    @field_validator("outcome", mode="before")
    @classmethod
    def _validate_outcome(cls, value: object) -> str:
        return validate_audit_outcome(value)

    @field_validator("severity", mode="before")
    @classmethod
    def _validate_severity(cls, value: object) -> str:
        return validate_audit_severity(value)

    @field_validator("correlation_id", mode="before")
    @classmethod
    def _validate_correlation_id(cls, value: object) -> str | None:
        return sanitize_correlation_id(value)

    @field_validator("message", mode="before")
    @classmethod
    def _validate_message(cls, value: object) -> str:
        return sanitize_audit_message(value)

    @field_validator("metadata", mode="before")
    @classmethod
    def _validate_metadata(cls, value: object) -> dict[str, object]:
        return validate_audit_metadata(value)

    def to_audit_event_create(
        self,
        *,
        actor_id: str,
        actor_display: str | None,
        request_id: str | None,
        ip_address: str | None,
        user_agent: str | None,
    ) -> AuditEventCreate:
        return AuditEventCreate(
            event_type=self.event_type,
            actor_type=AUDIT_ACTOR_TYPE_AGENT,
            actor_id=actor_id,
            actor_display=actor_display,
            resource_type=self.resource_type,
            resource_id=self.resource_id,
            outcome=self.outcome,
            severity=self.severity,
            correlation_id=self.correlation_id,
            request_id=request_id,
            message=self.message,
            metadata=self.metadata,
            ip_address=ip_address,
            user_agent=user_agent,
        )


class AuditEventRead(AuditEventCreate):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    metadata: dict[str, object] = Field(default_factory=dict, validation_alias="metadata_json")
    created_at: datetime


class AuditEventListFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_type: str | None = None
    actor_type: str | None = None
    actor_id: str | None = None
    resource_type: str | None = None
    resource_id: str | None = None
    outcome: str | None = None
    severity: str | None = None
    correlation_id: str | None = None
    limit: int | None = None

    @field_validator("event_type", mode="before")
    @classmethod
    def _validate_filter_event_type(cls, value: object) -> str | None:
        if value is None:
            return None
        return validate_audit_event_type(value)

    @field_validator("actor_type", mode="before")
    @classmethod
    def _validate_filter_actor_type(cls, value: object) -> str | None:
        if value is None:
            return None
        return validate_audit_actor_type(value)

    @field_validator("actor_id", mode="before")
    @classmethod
    def _validate_filter_actor_id(cls, value: object) -> str | None:
        return validate_audit_reference(value, field_name="actor_id")

    @field_validator("resource_type", mode="before")
    @classmethod
    def _validate_filter_resource_type(cls, value: object) -> str | None:
        if value is None:
            return None
        return validate_audit_resource_type(value)

    @field_validator("resource_id", mode="before")
    @classmethod
    def _validate_filter_resource_id(cls, value: object) -> str | None:
        return validate_audit_reference(value, field_name="resource_id")

    @field_validator("outcome", mode="before")
    @classmethod
    def _validate_filter_outcome(cls, value: object) -> str | None:
        if value is None:
            return None
        return validate_audit_outcome(value)

    @field_validator("severity", mode="before")
    @classmethod
    def _validate_filter_severity(cls, value: object) -> str | None:
        if value is None:
            return None
        return validate_audit_severity(value)

    @field_validator("correlation_id", mode="before")
    @classmethod
    def _validate_filter_correlation_id(cls, value: object) -> str | None:
        return sanitize_correlation_id(value)
