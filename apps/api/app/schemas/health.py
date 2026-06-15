from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.audit.contracts import (
    AUDIT_ACTOR_DISPLAY_MAX_LENGTH,
    AUDIT_MESSAGE_MAX_LENGTH,
    sanitize_audit_message,
    sanitize_audit_optional_text,
    validate_audit_actor_type,
    validate_audit_reference,
    validate_audit_severity,
)
from app.health.contracts import (
    HEALTH_STATUS_UNKNOWN,
    ALERT_SEVERITY_WARNING,
    INCIDENT_STATUS_OPEN,
    redact_alert_payload,
    redact_incident_payload,
    validate_alert_rule_type,
    validate_alert_severity,
    validate_alert_source,
    validate_health_status,
    validate_health_target_type,
    validate_incident_status,
    validate_incident_status_transition,
    validate_probe_definition_shape,
)
from app.schemas.job import AgentAuthRequest


class HealthTarget(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_type: str
    target_id: str
    display_name: str | None = None
    metadata: dict[str, object] = Field(default_factory=dict)

    @field_validator("target_type", mode="before")
    @classmethod
    def _validate_target_type(cls, value: object) -> str:
        return validate_health_target_type(value)

    @field_validator("target_id", mode="before")
    @classmethod
    def _validate_target_id(cls, value: object) -> str | None:
        validated = validate_audit_reference(value, field_name="target_id")
        if validated is None:
            raise ValueError("target_id is required.")
        return validated

    @field_validator("display_name", mode="before")
    @classmethod
    def _validate_display_name(cls, value: object) -> str | None:
        return sanitize_audit_optional_text(
            value,
            field_name="display_name",
            max_length=AUDIT_ACTOR_DISPLAY_MAX_LENGTH,
        )

    @field_validator("metadata", mode="before")
    @classmethod
    def _validate_metadata(cls, value: object) -> dict[str, object]:
        return _validate_json_object(value, field_name="metadata")


class HealthCheck(BaseModel):
    model_config = ConfigDict(extra="forbid")

    check_id: str | None = None
    target_type: str
    target_id: str
    status: str = Field(default=HEALTH_STATUS_UNKNOWN)
    probe_definition: dict[str, object] = Field(default_factory=dict)

    @field_validator("check_id", mode="before")
    @classmethod
    def _validate_check_id(cls, value: object) -> str | None:
        return validate_audit_reference(value, field_name="check_id")

    @field_validator("target_type", mode="before")
    @classmethod
    def _validate_target_type(cls, value: object) -> str:
        return validate_health_target_type(value)

    @field_validator("target_id", mode="before")
    @classmethod
    def _validate_target_id(cls, value: object) -> str | None:
        validated = validate_audit_reference(value, field_name="target_id")
        if validated is None:
            raise ValueError("target_id is required.")
        return validated

    @field_validator("status", mode="before")
    @classmethod
    def _validate_status(cls, value: object) -> str:
        return validate_health_status(value)

    @field_validator("probe_definition", mode="before")
    @classmethod
    def _validate_probe_definition(cls, value: object) -> dict[str, object]:
        return validate_probe_definition_shape(value)


class HealthSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_type: str
    target_id: str
    status: str = Field(default=HEALTH_STATUS_UNKNOWN)
    observed_at: datetime | None = None
    details: dict[str, object] = Field(default_factory=dict)

    @field_validator("target_type", mode="before")
    @classmethod
    def _validate_target_type(cls, value: object) -> str:
        return validate_health_target_type(value)

    @field_validator("target_id", mode="before")
    @classmethod
    def _validate_target_id(cls, value: object) -> str | None:
        validated = validate_audit_reference(value, field_name="target_id")
        if validated is None:
            raise ValueError("target_id is required.")
        return validated

    @field_validator("status", mode="before")
    @classmethod
    def _validate_status(cls, value: object) -> str:
        return validate_health_status(value)

    @field_validator("details", mode="before")
    @classmethod
    def _validate_details(cls, value: object) -> dict[str, object]:
        return _validate_json_object(value, field_name="details")


class AlertRule(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rule_id: str | None = None
    rule_type: str
    target_type: str
    target_id: str
    severity: str = Field(default=ALERT_SEVERITY_WARNING)
    enabled: bool = True
    definition: dict[str, object] = Field(default_factory=dict)

    @field_validator("rule_id", mode="before")
    @classmethod
    def _validate_rule_id(cls, value: object) -> str | None:
        return validate_audit_reference(value, field_name="rule_id")

    @field_validator("rule_type", mode="before")
    @classmethod
    def _validate_rule_type(cls, value: object) -> str:
        return validate_alert_rule_type(value)

    @field_validator("target_type", mode="before")
    @classmethod
    def _validate_target_type(cls, value: object) -> str:
        return validate_health_target_type(value)

    @field_validator("target_id", mode="before")
    @classmethod
    def _validate_target_id(cls, value: object) -> str | None:
        validated = validate_audit_reference(value, field_name="target_id")
        if validated is None:
            raise ValueError("target_id is required.")
        return validated

    @field_validator("severity", mode="before")
    @classmethod
    def _validate_severity(cls, value: object) -> str:
        return validate_alert_severity(value)

    @field_validator("definition", mode="before")
    @classmethod
    def _validate_definition(cls, value: object) -> dict[str, object]:
        return validate_probe_definition_shape(value)


class AlertEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str | None = None
    rule_type: str
    source: str
    severity: str
    target_type: str
    target_id: str
    message: str
    payload: dict[str, object] = Field(default_factory=dict)
    created_at: datetime

    @field_validator("event_id", mode="before")
    @classmethod
    def _validate_event_id(cls, value: object) -> str | None:
        return validate_audit_reference(value, field_name="event_id")

    @field_validator("rule_type", mode="before")
    @classmethod
    def _validate_rule_type(cls, value: object) -> str:
        return validate_alert_rule_type(value)

    @field_validator("source", mode="before")
    @classmethod
    def _validate_source(cls, value: object) -> str:
        return validate_alert_source(value)

    @field_validator("severity", mode="before")
    @classmethod
    def _validate_severity(cls, value: object) -> str:
        return validate_alert_severity(value)

    @field_validator("target_type", mode="before")
    @classmethod
    def _validate_target_type(cls, value: object) -> str:
        return validate_health_target_type(value)

    @field_validator("target_id", mode="before")
    @classmethod
    def _validate_target_id(cls, value: object) -> str | None:
        validated = validate_audit_reference(value, field_name="target_id")
        if validated is None:
            raise ValueError("target_id is required.")
        return validated

    @field_validator("message", mode="before")
    @classmethod
    def _validate_message(cls, value: object) -> str:
        return sanitize_audit_message(value)

    @field_validator("payload", mode="before")
    @classmethod
    def _validate_payload(cls, value: object) -> dict[str, object]:
        return redact_alert_payload(value)


class Incident(BaseModel):
    model_config = ConfigDict(extra="forbid")

    incident_id: str | None = None
    status: str = Field(default=INCIDENT_STATUS_OPEN)
    severity: str
    source: str
    target_type: str
    target_id: str
    title: str
    summary: str | None = None
    payload: dict[str, object] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime | None = None

    @field_validator("incident_id", mode="before")
    @classmethod
    def _validate_incident_id(cls, value: object) -> str | None:
        return validate_audit_reference(value, field_name="incident_id")

    @field_validator("status", mode="before")
    @classmethod
    def _validate_status(cls, value: object) -> str:
        return validate_incident_status(value)

    @field_validator("severity", mode="before")
    @classmethod
    def _validate_severity(cls, value: object) -> str:
        return validate_alert_severity(value)

    @field_validator("source", mode="before")
    @classmethod
    def _validate_source(cls, value: object) -> str:
        return validate_alert_source(value)

    @field_validator("target_type", mode="before")
    @classmethod
    def _validate_target_type(cls, value: object) -> str:
        return validate_health_target_type(value)

    @field_validator("target_id", mode="before")
    @classmethod
    def _validate_target_id(cls, value: object) -> str | None:
        validated = validate_audit_reference(value, field_name="target_id")
        if validated is None:
            raise ValueError("target_id is required.")
        return validated

    @field_validator("title", mode="before")
    @classmethod
    def _validate_title(cls, value: object) -> str:
        return sanitize_audit_message(value)

    @field_validator("summary", mode="before")
    @classmethod
    def _validate_summary(cls, value: object) -> str | None:
        return sanitize_audit_optional_text(
            value,
            field_name="summary",
            max_length=AUDIT_MESSAGE_MAX_LENGTH,
        )

    @field_validator("payload", mode="before")
    @classmethod
    def _validate_payload(cls, value: object) -> dict[str, object]:
        return redact_incident_payload(value)


class IncidentEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str | None = None
    incident_id: str
    old_status: str | None = None
    new_status: str
    message: str
    payload: dict[str, object] = Field(default_factory=dict)
    created_at: datetime

    @field_validator("event_id", mode="before")
    @classmethod
    def _validate_event_id(cls, value: object) -> str | None:
        return validate_audit_reference(value, field_name="event_id")

    @field_validator("incident_id", mode="before")
    @classmethod
    def _validate_incident_id(cls, value: object) -> str | None:
        validated = validate_audit_reference(value, field_name="incident_id")
        if validated is None:
            raise ValueError("incident_id is required.")
        return validated

    @field_validator("old_status", mode="before")
    @classmethod
    def _validate_old_status(cls, value: object) -> str | None:
        if value is None:
            return None
        return validate_incident_status(value)

    @field_validator("new_status", mode="before")
    @classmethod
    def _validate_new_status(cls, value: object) -> str:
        return validate_incident_status(value)

    @field_validator("message", mode="before")
    @classmethod
    def _validate_message(cls, value: object) -> str:
        return sanitize_audit_message(value)

    @field_validator("payload", mode="before")
    @classmethod
    def _validate_payload(cls, value: object) -> dict[str, object]:
        return redact_incident_payload(value)

    @model_validator(mode="after")
    def _validate_transition(self) -> "IncidentEvent":
        if self.old_status is not None:
            validate_incident_status_transition(self.old_status, self.new_status)
        return self


class AlertSilence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    silence_id: str | None = None
    rule_type: str | None = None
    target_type: str | None = None
    target_id: str | None = None
    reason: str | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    created_at: datetime | None = None

    @field_validator("silence_id", mode="before")
    @classmethod
    def _validate_silence_id(cls, value: object) -> str | None:
        return validate_audit_reference(value, field_name="silence_id")

    @field_validator("rule_type", mode="before")
    @classmethod
    def _validate_rule_type(cls, value: object) -> str | None:
        if value is None:
            return None
        return validate_alert_rule_type(value)

    @field_validator("target_type", mode="before")
    @classmethod
    def _validate_target_type(cls, value: object) -> str | None:
        if value is None:
            return None
        return validate_health_target_type(value)

    @field_validator("target_id", mode="before")
    @classmethod
    def _validate_target_id(cls, value: object) -> str | None:
        return validate_audit_reference(value, field_name="target_id")

    @field_validator("reason", mode="before")
    @classmethod
    def _validate_reason(cls, value: object) -> str | None:
        return sanitize_audit_optional_text(
            value,
            field_name="reason",
            max_length=AUDIT_MESSAGE_MAX_LENGTH,
        )


class HealthSnapshotRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    target_type: str
    target_id: UUID
    status: str
    summary: str | None = None
    observed_at: datetime
    created_at: datetime
    source: str
    metadata: dict[str, object] = Field(default_factory=dict, validation_alias="metadata_json")

    @field_validator("target_type", mode="before")
    @classmethod
    def _validate_target_type(cls, value: object) -> str:
        return validate_health_target_type(value)

    @field_validator("status", mode="before")
    @classmethod
    def _validate_status(cls, value: object) -> str:
        return validate_health_status(value)

    @field_validator("source", mode="before")
    @classmethod
    def _validate_source(cls, value: object) -> str:
        return validate_alert_source(value)

    @field_validator("summary", mode="before")
    @classmethod
    def _validate_summary(cls, value: object) -> str | None:
        return sanitize_audit_optional_text(
            value,
            field_name="summary",
            max_length=AUDIT_MESSAGE_MAX_LENGTH,
        )

    @field_validator("metadata", mode="before")
    @classmethod
    def _validate_metadata(cls, value: object) -> dict[str, object]:
        return redact_incident_payload(value)


class AlertRuleCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    rule_type: str
    severity: str
    target_type: str
    target_id: UUID | None = None
    enabled: bool = True
    threshold: dict[str, object] = Field(default_factory=dict)
    cooldown_seconds: int = 300
    metadata: dict[str, object] = Field(default_factory=dict)

    @field_validator("name", mode="before")
    @classmethod
    def _validate_name(cls, value: object) -> str:
        sanitized = sanitize_audit_optional_text(value, field_name="name", max_length=255)
        if sanitized is None:
            raise ValueError("name is required.")
        return sanitized

    @field_validator("rule_type", mode="before")
    @classmethod
    def _validate_rule_type(cls, value: object) -> str:
        return validate_alert_rule_type(value)

    @field_validator("severity", mode="before")
    @classmethod
    def _validate_severity(cls, value: object) -> str:
        return validate_alert_severity(value)

    @field_validator("target_type", mode="before")
    @classmethod
    def _validate_target_type(cls, value: object) -> str:
        return validate_health_target_type(value)

    @field_validator("enabled", mode="before")
    @classmethod
    def _validate_enabled(cls, value: object) -> bool:
        if not isinstance(value, bool):
            raise ValueError("enabled must be a boolean.")
        return value

    @field_validator("threshold", mode="before")
    @classmethod
    def _validate_threshold(cls, value: object) -> dict[str, object]:
        return validate_probe_definition_shape(value)

    @field_validator("cooldown_seconds", mode="before")
    @classmethod
    def _validate_cooldown_seconds(cls, value: object) -> int:
        if not isinstance(value, int) or isinstance(value, bool):
            raise ValueError("cooldown_seconds must be an integer.")
        if value < 0:
            raise ValueError("cooldown_seconds must be greater than or equal to 0.")
        return value

    @field_validator("metadata", mode="before")
    @classmethod
    def _validate_metadata(cls, value: object) -> dict[str, object]:
        return redact_alert_payload(value)


class AlertRuleUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    severity: str | None = None
    enabled: bool | None = None
    threshold: dict[str, object] | None = None
    cooldown_seconds: int | None = None
    metadata: dict[str, object] | None = None

    @field_validator("name", mode="before")
    @classmethod
    def _validate_name(cls, value: object) -> str | None:
        if value is None:
            return None
        sanitized = sanitize_audit_optional_text(value, field_name="name", max_length=255)
        if sanitized is None:
            raise ValueError("name is required.")
        return sanitized

    @field_validator("severity", mode="before")
    @classmethod
    def _validate_severity(cls, value: object) -> str | None:
        if value is None:
            return None
        return validate_alert_severity(value)

    @field_validator("enabled", mode="before")
    @classmethod
    def _validate_enabled(cls, value: object) -> bool | None:
        if value is None:
            return None
        if not isinstance(value, bool):
            raise ValueError("enabled must be a boolean.")
        return value

    @field_validator("threshold", mode="before")
    @classmethod
    def _validate_threshold(cls, value: object) -> dict[str, object] | None:
        if value is None:
            return None
        return validate_probe_definition_shape(value)

    @field_validator("cooldown_seconds", mode="before")
    @classmethod
    def _validate_cooldown_seconds(cls, value: object) -> int | None:
        if value is None:
            return None
        if not isinstance(value, int) or isinstance(value, bool):
            raise ValueError("cooldown_seconds must be an integer.")
        if value < 0:
            raise ValueError("cooldown_seconds must be greater than or equal to 0.")
        return value

    @field_validator("metadata", mode="before")
    @classmethod
    def _validate_metadata(cls, value: object) -> dict[str, object] | None:
        if value is None:
            return None
        return redact_alert_payload(value)

    @model_validator(mode="after")
    def _validate_non_empty_patch(self) -> "AlertRuleUpdateRequest":
        if (
            self.name is None
            and self.severity is None
            and self.enabled is None
            and self.threshold is None
            and self.cooldown_seconds is None
            and self.metadata is None
        ):
            raise ValueError("At least one alert rule field must be provided.")
        return self


class AlertRuleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    rule_type: str
    severity: str
    target_type: str
    target_id: UUID | None = None
    enabled: bool
    threshold: dict[str, object] = Field(default_factory=dict, validation_alias="threshold_json")
    cooldown_seconds: int
    created_by_user_id: UUID | None = None
    created_at: datetime
    updated_at: datetime
    metadata: dict[str, object] = Field(default_factory=dict, validation_alias="metadata_json")

    @field_validator("rule_type", mode="before")
    @classmethod
    def _validate_rule_type(cls, value: object) -> str:
        return validate_alert_rule_type(value)

    @field_validator("severity", mode="before")
    @classmethod
    def _validate_severity(cls, value: object) -> str:
        return validate_alert_severity(value)

    @field_validator("target_type", mode="before")
    @classmethod
    def _validate_target_type(cls, value: object) -> str:
        return validate_health_target_type(value)

    @field_validator("threshold", mode="before")
    @classmethod
    def _validate_threshold(cls, value: object) -> dict[str, object]:
        return validate_probe_definition_shape(value)

    @field_validator("metadata", mode="before")
    @classmethod
    def _validate_metadata(cls, value: object) -> dict[str, object]:
        return redact_alert_payload(value)


class IncidentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    rule_id: UUID | None = None
    target_type: str
    target_id: UUID
    severity: str
    status: str
    title: str
    summary: str | None = None
    first_seen_at: datetime
    last_seen_at: datetime
    acknowledged_at: datetime | None = None
    resolved_at: datetime | None = None
    closed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    metadata: dict[str, object] = Field(default_factory=dict, validation_alias="metadata_json")

    @field_validator("target_type", mode="before")
    @classmethod
    def _validate_target_type(cls, value: object) -> str:
        return validate_health_target_type(value)

    @field_validator("severity", mode="before")
    @classmethod
    def _validate_severity(cls, value: object) -> str:
        return validate_alert_severity(value)

    @field_validator("status", mode="before")
    @classmethod
    def _validate_status(cls, value: object) -> str:
        return validate_incident_status(value)

    @field_validator("title", mode="before")
    @classmethod
    def _validate_title(cls, value: object) -> str:
        return sanitize_audit_message(value)

    @field_validator("summary", mode="before")
    @classmethod
    def _validate_summary(cls, value: object) -> str | None:
        return sanitize_audit_optional_text(
            value,
            field_name="summary",
            max_length=AUDIT_MESSAGE_MAX_LENGTH,
        )

    @field_validator("metadata", mode="before")
    @classmethod
    def _validate_metadata(cls, value: object) -> dict[str, object]:
        return redact_incident_payload(value)


class IncidentEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    incident_id: UUID
    event_type: str
    level: str
    message: str
    actor_type: str
    actor_id: str | None = None
    created_at: datetime
    metadata: dict[str, object] = Field(default_factory=dict, validation_alias="metadata_json")

    @field_validator("event_type", mode="before")
    @classmethod
    def _validate_event_type(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("event_type must be a string.")
        candidate = value.strip()
        if not candidate:
            raise ValueError("event_type is required.")
        return candidate

    @field_validator("level", mode="before")
    @classmethod
    def _validate_level(cls, value: object) -> str:
        return validate_audit_severity(value)

    @field_validator("message", mode="before")
    @classmethod
    def _validate_message(cls, value: object) -> str:
        return sanitize_audit_message(value)

    @field_validator("actor_type", mode="before")
    @classmethod
    def _validate_actor_type(cls, value: object) -> str:
        return validate_audit_actor_type(value)

    @field_validator("actor_id", mode="before")
    @classmethod
    def _validate_actor_id(cls, value: object) -> str | None:
        return validate_audit_reference(value, field_name="actor_id")

    @field_validator("metadata", mode="before")
    @classmethod
    def _validate_metadata(cls, value: object) -> dict[str, object]:
        return redact_incident_payload(value)


class IncidentActionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str | None = None
    metadata: dict[str, object] | None = None

    @field_validator("message", mode="before")
    @classmethod
    def _validate_message(cls, value: object) -> str | None:
        if value is None:
            return None
        return sanitize_audit_message(value)

    @field_validator("metadata", mode="before")
    @classmethod
    def _validate_metadata(cls, value: object) -> dict[str, object] | None:
        if value is None:
            return None
        return redact_incident_payload(value)


class AgentHealthSnapshotWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_type: str
    target_id: UUID
    status: str = HEALTH_STATUS_UNKNOWN
    summary: str
    observed_at: datetime
    metadata: dict[str, object] = Field(default_factory=dict)

    @field_validator("target_type", mode="before")
    @classmethod
    def _validate_target_type(cls, value: object) -> str:
        return validate_health_target_type(value)

    @field_validator("status", mode="before")
    @classmethod
    def _validate_status(cls, value: object) -> str:
        return validate_health_status(value)

    @field_validator("summary", mode="before")
    @classmethod
    def _validate_summary(cls, value: object) -> str:
        return sanitize_audit_message(value)

    @field_validator("metadata", mode="before")
    @classmethod
    def _validate_metadata(cls, value: object) -> dict[str, object]:
        return redact_incident_payload(value)


class AgentHealthSnapshotSubmitRequest(AgentAuthRequest):
    model_config = ConfigDict(extra="forbid")

    snapshots: list[AgentHealthSnapshotWrite] = Field(min_length=1)


class AgentDeploymentHealthTargetRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    deployment_id: UUID
    deployment_name: str
    runtime_deployment_id: str | None = None
    template_id: str | None = None
    probe_definition: dict[str, object] = Field(default_factory=dict)

    @field_validator("deployment_name", "runtime_deployment_id", "template_id", mode="before")
    @classmethod
    def _validate_optional_text_fields(cls, value: object) -> str | None:
        if value is None:
            return None
        candidate = sanitize_audit_optional_text(
            value,
            field_name="deployment_health_target",
            max_length=255,
        )
        return candidate

    @field_validator("probe_definition", mode="before")
    @classmethod
    def _validate_probe_definition(cls, value: object) -> dict[str, object]:
        return validate_probe_definition_shape(value)


class AgentDeploymentHealthTargetsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    targets: list[AgentDeploymentHealthTargetRead] = Field(default_factory=list)


class HealthRuleEvaluationRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rule_id: UUID
    rule_type: str
    target_type: str
    target_id: UUID | None = None
    outcome: str
    message: str
    incident_id: UUID | None = None
    metadata: dict[str, object] = Field(default_factory=dict)

    @field_validator("rule_type", mode="before")
    @classmethod
    def _validate_rule_type(cls, value: object) -> str:
        return validate_alert_rule_type(value)

    @field_validator("target_type", mode="before")
    @classmethod
    def _validate_target_type(cls, value: object) -> str:
        return validate_health_target_type(value)

    @field_validator("outcome", mode="before")
    @classmethod
    def _validate_outcome(cls, value: object) -> str:
        candidate = sanitize_audit_optional_text(
            value,
            field_name="outcome",
            max_length=64,
        )
        if candidate is None:
            raise ValueError("outcome is required.")
        return candidate

    @field_validator("message", mode="before")
    @classmethod
    def _validate_message(cls, value: object) -> str:
        return sanitize_audit_message(value)

    @field_validator("metadata", mode="before")
    @classmethod
    def _validate_metadata(cls, value: object) -> dict[str, object]:
        return redact_incident_payload(value)


class HealthEvaluationResultRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evaluated_at: datetime
    total_rules: int
    total_results: int
    triggered_count: int
    resolved_count: int
    ok_count: int
    skipped_count: int
    cooldown_suppressed_count: int
    results: list[HealthRuleEvaluationRead] = Field(default_factory=list)


class AgentHealthSnapshotSubmitResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    snapshots: list[HealthSnapshotRead] = Field(default_factory=list)
    evaluation: HealthEvaluationResultRead


def _validate_json_object(value: object, *, field_name: str) -> dict[str, object]:
    if value is None:
        return {}
    if not isinstance(value, Mapping):
        raise ValueError(f"{field_name} must be a JSON object.")

    validated: dict[str, object] = {}
    for raw_key, raw_value in value.items():
        if not isinstance(raw_key, str):
            raise ValueError(f"{field_name} keys must be strings.")
        validated[raw_key] = raw_value
    return validated
