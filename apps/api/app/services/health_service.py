from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.audit.contracts import (
    AUDIT_ACTOR_TYPE_SYSTEM,
    AUDIT_MESSAGE_MAX_LENGTH,
    AUDIT_SEVERITY_INFO,
    sanitize_audit_message,
    sanitize_audit_optional_text,
    validate_audit_actor_type,
    validate_audit_reference,
    validate_audit_severity,
)
from app.health.contracts import (
    ALERT_RULE_TYPE_AGENT_STALE,
    ALERT_RULE_TYPE_BACKUP_FAILED,
    ALERT_RULE_TYPE_DEPLOYMENT_NOT_RUNNING,
    ALERT_RULE_TYPE_GATEWAY_ROUTE_UNREACHABLE,
    ALERT_RULE_TYPE_JOB_FAILED,
    ALERT_RULE_TYPE_NODE_CPU_HIGH,
    ALERT_RULE_TYPE_NODE_DISK_HIGH,
    ALERT_RULE_TYPE_NODE_MEMORY_HIGH,
    ALERT_RULE_TYPE_RESTORE_FAILED,
    HEALTH_STATUS_UNKNOWN,
    INCIDENT_STATUS_ACKNOWLEDGED,
    INCIDENT_STATUS_CLOSED,
    INCIDENT_STATUS_MUTED,
    INCIDENT_STATUS_OPEN,
    INCIDENT_STATUS_RESOLVED,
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
from app.models.agent import Agent
from app.models.alert_rule import AlertRule as AlertRuleModel
from app.models.backup_run import BackupRun
from app.models.deployment import Deployment
from app.models.gateway_route import GatewayRoute
from app.models.health_snapshot import HealthSnapshot as HealthSnapshotModel
from app.models.incident import Incident as IncidentModel
from app.models.incident_event import IncidentEvent as IncidentEventModel
from app.models.node import Node
from app.models.restore_run import RestoreRun
from app.models.user import User
from app.schemas.health import (
    AlertEvent,
    AlertRule as AlertRuleContract,
    HealthCheck,
    Incident as IncidentContract,
)
from app.services.health_exceptions import HealthNotFoundError, HealthValidationError

HEALTH_CONTRACT_ONLY_MESSAGE = (
    "Stage 16A defines health, alert, and incident contracts only. "
    "ForgeBox does not execute probes, trigger alerts, or create incidents yet."
)

DEFAULT_HEALTH_SNAPSHOTS_LIMIT = 50
MAX_HEALTH_SNAPSHOTS_LIMIT = 200
DEFAULT_ALERT_RULES_LIMIT = 50
MAX_ALERT_RULES_LIMIT = 200
DEFAULT_INCIDENTS_LIMIT = 50
MAX_INCIDENTS_LIMIT = 200
DEFAULT_ALERT_RULE_COOLDOWN_SECONDS = 300
MAX_ALERT_RULE_COOLDOWN_SECONDS = 7 * 24 * 60 * 60

INCIDENT_EVENT_TYPE_CREATED = "created"
INCIDENT_EVENT_TYPE_ACKNOWLEDGED = "acknowledged"
INCIDENT_EVENT_TYPE_RESOLVED = "resolved"
INCIDENT_EVENT_TYPE_CLOSED = "closed"

_PERCENT_THRESHOLD_RULE_TYPES = frozenset(
    {
        ALERT_RULE_TYPE_NODE_CPU_HIGH,
        ALERT_RULE_TYPE_NODE_MEMORY_HIGH,
        ALERT_RULE_TYPE_NODE_DISK_HIGH,
    }
)
_EMPTY_THRESHOLD_RULE_TYPES = frozenset(
    {
        ALERT_RULE_TYPE_DEPLOYMENT_NOT_RUNNING,
        ALERT_RULE_TYPE_GATEWAY_ROUTE_UNREACHABLE,
        ALERT_RULE_TYPE_BACKUP_FAILED,
        ALERT_RULE_TYPE_RESTORE_FAILED,
        ALERT_RULE_TYPE_JOB_FAILED,
    }
)
_INCIDENT_ACKNOWLEDGEABLE_STATUSES = frozenset({INCIDENT_STATUS_OPEN})
_INCIDENT_RESOLVABLE_STATUSES = frozenset(
    {
        INCIDENT_STATUS_OPEN,
        INCIDENT_STATUS_ACKNOWLEDGED,
        INCIDENT_STATUS_MUTED,
    }
)
_INCIDENT_CLOSABLE_STATUSES = frozenset({INCIDENT_STATUS_RESOLVED})


class HealthContractService:
    """Stage 16A contract-only validation service."""

    def validate_health_check(self, payload: Mapping[str, object]) -> HealthCheck:
        return HealthCheck.model_validate(payload)

    def validate_alert_rule(self, payload: Mapping[str, object]) -> AlertRuleContract:
        return AlertRuleContract.model_validate(payload)

    def validate_alert_event(self, payload: Mapping[str, object]) -> AlertEvent:
        return AlertEvent.model_validate(payload)

    def validate_incident(self, payload: Mapping[str, object]) -> IncidentContract:
        return IncidentContract.model_validate(payload)

    def validate_probe_definition(self, payload: object) -> dict[str, Any]:
        return validate_probe_definition_shape(payload)

    def validate_incident_transition(
        self,
        old_status: object,
        new_status: object,
    ) -> tuple[str, str]:
        return validate_incident_status_transition(old_status, new_status)

    def sanitize_alert_payload(self, payload: object) -> dict[str, Any]:
        return redact_alert_payload(payload)

    def sanitize_incident_payload(self, payload: object) -> dict[str, Any]:
        return redact_incident_payload(payload)

    def execute_probe(self, payload: Mapping[str, object]) -> None:
        del payload
        raise NotImplementedError(HEALTH_CONTRACT_ONLY_MESSAGE)

    def create_incident(self, payload: Mapping[str, object]) -> None:
        del payload
        raise NotImplementedError(HEALTH_CONTRACT_ONLY_MESSAGE)


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _base_health_snapshot_query() -> Select[tuple[HealthSnapshotModel]]:
    return select(HealthSnapshotModel)


def _base_alert_rule_query() -> Select[tuple[AlertRuleModel]]:
    return select(AlertRuleModel)


def _base_incident_query() -> Select[tuple[IncidentModel]]:
    return select(IncidentModel)


def _parse_uuid(value: object, *, field_name: str) -> UUID:
    if isinstance(value, UUID):
        return value
    if isinstance(value, str):
        try:
            return UUID(value)
        except ValueError as exc:
            raise HealthValidationError(f"{field_name} must be a valid UUID.") from exc
    raise HealthValidationError(f"{field_name} must be a valid UUID.")


def _sanitize_required_text(value: object, *, field_name: str, max_length: int) -> str:
    try:
        sanitized = sanitize_audit_optional_text(value, field_name=field_name, max_length=max_length)
    except ValueError as exc:
        raise HealthValidationError(str(exc)) from exc
    if sanitized is None:
        raise HealthValidationError(f"{field_name} is required.")
    return sanitized


def _sanitize_optional_text(value: object, *, field_name: str, max_length: int) -> str | None:
    try:
        return sanitize_audit_optional_text(value, field_name=field_name, max_length=max_length)
    except ValueError as exc:
        raise HealthValidationError(str(exc)) from exc


def _sanitize_required_message(value: object, *, field_name: str) -> str:
    try:
        candidate = sanitize_audit_message(value)
    except ValueError as exc:
        raise HealthValidationError(str(exc)) from exc
    if len(candidate) > 255:
        candidate = candidate[:255].rstrip()
    if not candidate:
        raise HealthValidationError(f"{field_name} is required.")
    return candidate


def _normalize_limit(
    value: int | None,
    *,
    default: int,
    maximum: int,
    field_name: str,
) -> int:
    if value is None:
        return default
    if not isinstance(value, int) or isinstance(value, bool):
        raise HealthValidationError(f"{field_name} must be an integer.")
    if value < 1:
        raise HealthValidationError(f"{field_name} must be greater than or equal to 1.")
    if value > maximum:
        raise HealthValidationError(f"{field_name} must be less than or equal to {maximum}.")
    return value


def _validate_target_type(value: object) -> str:
    try:
        return validate_health_target_type(value)
    except ValueError as exc:
        raise HealthValidationError(str(exc)) from exc


def _validate_status(value: object) -> str:
    try:
        return validate_health_status(value)
    except ValueError as exc:
        raise HealthValidationError(str(exc)) from exc


def _validate_source(value: object) -> str:
    try:
        return validate_alert_source(value)
    except ValueError as exc:
        raise HealthValidationError(str(exc)) from exc


def _validate_rule_type(value: object) -> str:
    try:
        return validate_alert_rule_type(value)
    except ValueError as exc:
        raise HealthValidationError(str(exc)) from exc


def _validate_severity(value: object) -> str:
    try:
        return validate_alert_severity(value)
    except ValueError as exc:
        raise HealthValidationError(str(exc)) from exc


def _validate_incident_event_level(value: object) -> str:
    try:
        return validate_audit_severity(value)
    except ValueError as exc:
        raise HealthValidationError(str(exc)) from exc


def _validate_actor_type(value: object) -> str:
    try:
        return validate_audit_actor_type(value)
    except ValueError as exc:
        raise HealthValidationError(str(exc)) from exc


def _validate_actor_id(value: object) -> str | None:
    try:
        return validate_audit_reference(value, field_name="actor_id")
    except ValueError as exc:
        raise HealthValidationError(str(exc)) from exc


def _validate_incident_event_type(value: object) -> str:
    return _sanitize_required_text(value, field_name="event_type", max_length=100)


def _validate_enabled(value: object) -> bool:
    if not isinstance(value, bool):
        raise HealthValidationError("enabled must be a boolean.")
    return value


def _redact_alert_metadata(value: Mapping[str, object] | None) -> dict[str, Any]:
    try:
        return redact_alert_payload(value)
    except ValueError as exc:
        raise HealthValidationError(str(exc)) from exc


def _redact_incident_metadata(value: Mapping[str, object] | None) -> dict[str, Any]:
    try:
        return redact_incident_payload(value)
    except ValueError as exc:
        raise HealthValidationError(str(exc)) from exc


def _validate_alert_rule_cooldown(value: object | None) -> int:
    if value is None:
        return DEFAULT_ALERT_RULE_COOLDOWN_SECONDS
    if not isinstance(value, int) or isinstance(value, bool):
        raise HealthValidationError("cooldown_seconds must be an integer.")
    if value < 0:
        raise HealthValidationError("cooldown_seconds must be greater than or equal to 0.")
    if value > MAX_ALERT_RULE_COOLDOWN_SECONDS:
        raise HealthValidationError(
            f"cooldown_seconds must be less than or equal to {MAX_ALERT_RULE_COOLDOWN_SECONDS}."
        )
    return value


def _validate_rule_threshold(rule_type: str, threshold: object) -> dict[str, Any]:
    try:
        validated = validate_probe_definition_shape(threshold)
    except ValueError as exc:
        raise HealthValidationError(str(exc)) from exc

    if rule_type == ALERT_RULE_TYPE_AGENT_STALE:
        if set(validated) != {"stale_after_seconds"}:
            raise HealthValidationError(
                "Rule type 'agent_stale' requires threshold {'stale_after_seconds': <int>}."
            )
        value = validated["stale_after_seconds"]
        if not isinstance(value, int) or isinstance(value, bool):
            raise HealthValidationError("stale_after_seconds must be an integer.")
        if value < 1 or value > 24 * 60 * 60:
            raise HealthValidationError("stale_after_seconds must be between 1 and 86400.")
        return {"stale_after_seconds": value}

    if rule_type in _PERCENT_THRESHOLD_RULE_TYPES:
        if set(validated) != {"percent"}:
            raise HealthValidationError(f"Rule type '{rule_type}' requires threshold {{'percent': <number>}}.")
        value = validated["percent"]
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            raise HealthValidationError("percent must be a number.")
        if value <= 0 or value > 100:
            raise HealthValidationError("percent must be greater than 0 and less than or equal to 100.")
        return {"percent": float(value)}

    if rule_type in _EMPTY_THRESHOLD_RULE_TYPES:
        if validated:
            raise HealthValidationError(f"Rule type '{rule_type}' does not accept threshold values.")
        return {}

    raise HealthValidationError(f"Unsupported alert rule type '{rule_type}'.")


def _get_target_model(target_type: str):
    return {
        "node": Node,
        "agent": Agent,
        "deployment": Deployment,
        "gateway_route": GatewayRoute,
        "backup_run": BackupRun,
        "restore_run": RestoreRun,
    }[target_type]


def _ensure_target_exists(db: Session, *, target_type: str, target_id: UUID) -> None:
    model = _get_target_model(target_type)
    exists = db.scalar(select(model.id).where(model.id == target_id))
    if exists is None:
        raise HealthNotFoundError(f"{target_type} target not found.")


def _get_alert_rule_or_raise(db: Session, rule_id: UUID) -> AlertRuleModel:
    rule = db.scalar(_base_alert_rule_query().where(AlertRuleModel.id == rule_id))
    if rule is None:
        raise HealthNotFoundError("Alert rule not found.")
    return rule


def _get_incident_or_raise(db: Session, incident_id: UUID) -> IncidentModel:
    incident = db.scalar(_base_incident_query().where(IncidentModel.id == incident_id))
    if incident is None:
        raise HealthNotFoundError("Incident not found.")
    return incident


def _get_incident_event_parent_or_raise(db: Session, incident_id: UUID) -> IncidentModel:
    return _get_incident_or_raise(db, incident_id)


def _validate_created_by_user(db: Session, created_by_user_id: object | None) -> UUID | None:
    if created_by_user_id is None:
        return None
    user_id = _parse_uuid(created_by_user_id, field_name="created_by_user_id")
    exists = db.scalar(select(User.id).where(User.id == user_id))
    if exists is None:
        raise HealthNotFoundError("User not found.")
    return user_id


def list_health_snapshots(
    db: Session,
    *,
    target_type: str | None = None,
    target_id: UUID | str | None = None,
    status: str | None = None,
    source: str | None = None,
    limit: int | None = None,
) -> list[HealthSnapshotModel]:
    query = _base_health_snapshot_query()

    if target_type is not None:
        query = query.where(HealthSnapshotModel.target_type == _validate_target_type(target_type))
    if target_id is not None:
        query = query.where(HealthSnapshotModel.target_id == _parse_uuid(target_id, field_name="target_id"))
    if status is not None:
        query = query.where(HealthSnapshotModel.status == _validate_status(status))
    if source is not None:
        query = query.where(HealthSnapshotModel.source == _validate_source(source))

    query = query.order_by(
        HealthSnapshotModel.observed_at.desc(),
        HealthSnapshotModel.created_at.desc(),
        HealthSnapshotModel.id.desc(),
    ).limit(
        _normalize_limit(
            limit,
            default=DEFAULT_HEALTH_SNAPSHOTS_LIMIT,
            maximum=MAX_HEALTH_SNAPSHOTS_LIMIT,
            field_name="limit",
        )
    )
    return list(db.scalars(query).all())


def get_latest_target_health(
    db: Session,
    *,
    target_type: str,
    target_id: UUID | str,
) -> HealthSnapshotModel:
    validated_target_type = _validate_target_type(target_type)
    validated_target_id = _parse_uuid(target_id, field_name="target_id")
    _ensure_target_exists(db, target_type=validated_target_type, target_id=validated_target_id)
    snapshot = db.scalar(
        _base_health_snapshot_query()
        .where(
            HealthSnapshotModel.target_type == validated_target_type,
            HealthSnapshotModel.target_id == validated_target_id,
        )
        .order_by(
            HealthSnapshotModel.observed_at.desc(),
            HealthSnapshotModel.created_at.desc(),
            HealthSnapshotModel.id.desc(),
        )
        .limit(1)
    )
    if snapshot is None:
        raise HealthNotFoundError("Health snapshot not found.")
    return snapshot


def record_health_snapshot(
    db: Session,
    *,
    target_type: str,
    target_id: UUID | str,
    status: str = HEALTH_STATUS_UNKNOWN,
    summary: str | None = None,
    observed_at: datetime | None = None,
    source: str = "system",
    metadata: Mapping[str, object] | None = None,
) -> HealthSnapshotModel:
    validated_target_type = _validate_target_type(target_type)
    validated_target_id = _parse_uuid(target_id, field_name="target_id")
    validated_status = _validate_status(status)
    validated_source = _validate_source(source)
    validated_summary = _sanitize_optional_text(
        summary,
        field_name="summary",
        max_length=AUDIT_MESSAGE_MAX_LENGTH,
    )
    _ensure_target_exists(db, target_type=validated_target_type, target_id=validated_target_id)

    snapshot = HealthSnapshotModel(
        target_type=validated_target_type,
        target_id=validated_target_id,
        status=validated_status,
        summary=validated_summary,
        observed_at=observed_at or _utc_now(),
        source=validated_source,
        metadata_json=_redact_incident_metadata(metadata),
    )
    db.add(snapshot)
    db.commit()
    db.refresh(snapshot)
    return snapshot


def list_alert_rules(
    db: Session,
    *,
    target_type: str | None = None,
    target_id: UUID | str | None = None,
    enabled: bool | None = None,
    severity: str | None = None,
    rule_type: str | None = None,
    limit: int | None = None,
) -> list[AlertRuleModel]:
    query = _base_alert_rule_query()
    if target_type is not None:
        query = query.where(AlertRuleModel.target_type == _validate_target_type(target_type))
    if target_id is not None:
        query = query.where(AlertRuleModel.target_id == _parse_uuid(target_id, field_name="target_id"))
    if enabled is not None:
        query = query.where(AlertRuleModel.enabled == enabled)
    if severity is not None:
        query = query.where(AlertRuleModel.severity == _validate_severity(severity))
    if rule_type is not None:
        query = query.where(AlertRuleModel.rule_type == _validate_rule_type(rule_type))

    query = query.order_by(
        AlertRuleModel.created_at.desc(),
        AlertRuleModel.updated_at.desc(),
        AlertRuleModel.id.desc(),
    ).limit(
        _normalize_limit(
            limit,
            default=DEFAULT_ALERT_RULES_LIMIT,
            maximum=MAX_ALERT_RULES_LIMIT,
            field_name="limit",
        )
    )
    return list(db.scalars(query).all())


def get_alert_rule(db: Session, rule_id: UUID | str) -> AlertRuleModel | None:
    return db.scalar(_base_alert_rule_query().where(AlertRuleModel.id == _parse_uuid(rule_id, field_name="rule_id")))


def create_alert_rule(
    db: Session,
    *,
    name: object,
    rule_type: object,
    severity: object,
    target_type: object,
    target_id: UUID | str | None,
    enabled: bool = True,
    threshold: object = None,
    cooldown_seconds: int | None = None,
    created_by_user_id: UUID | str | None = None,
    metadata: Mapping[str, object] | None = None,
) -> AlertRuleModel:
    validated_name = _sanitize_required_text(name, field_name="name", max_length=255)
    validated_rule_type = _validate_rule_type(rule_type)
    validated_severity = _validate_severity(severity)
    validated_target_type = _validate_target_type(target_type)
    validated_target_id = (
        _parse_uuid(target_id, field_name="target_id") if target_id is not None else None
    )
    if validated_target_id is not None:
        _ensure_target_exists(db, target_type=validated_target_type, target_id=validated_target_id)
    validated_threshold = _validate_rule_threshold(validated_rule_type, threshold)
    validated_cooldown_seconds = _validate_alert_rule_cooldown(cooldown_seconds)
    validated_created_by_user_id = _validate_created_by_user(db, created_by_user_id)

    now = _utc_now()
    rule = AlertRuleModel(
        name=validated_name,
        rule_type=validated_rule_type,
        severity=validated_severity,
        target_type=validated_target_type,
        target_id=validated_target_id,
        enabled=_validate_enabled(enabled),
        threshold_json=validated_threshold,
        cooldown_seconds=validated_cooldown_seconds,
        created_by_user_id=validated_created_by_user_id,
        created_at=now,
        updated_at=now,
        metadata_json=_redact_alert_metadata(metadata),
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return rule


def update_alert_rule(
    db: Session,
    *,
    rule_id: UUID | str,
    name: object | None = None,
    severity: object | None = None,
    enabled: bool | None = None,
    threshold: object | None = None,
    cooldown_seconds: int | None = None,
    metadata: Mapping[str, object] | None = None,
) -> AlertRuleModel:
    rule = _get_alert_rule_or_raise(db, _parse_uuid(rule_id, field_name="rule_id"))
    if (
        name is None
        and severity is None
        and enabled is None
        and threshold is None
        and cooldown_seconds is None
        and metadata is None
    ):
        raise HealthValidationError("At least one alert rule field must be provided.")

    if name is not None:
        rule.name = _sanitize_required_text(name, field_name="name", max_length=255)
    if severity is not None:
        rule.severity = _validate_severity(severity)
    if enabled is not None:
        rule.enabled = _validate_enabled(enabled)
    if threshold is not None:
        rule.threshold_json = _validate_rule_threshold(rule.rule_type, threshold)
    if cooldown_seconds is not None:
        rule.cooldown_seconds = _validate_alert_rule_cooldown(cooldown_seconds)
    if metadata is not None:
        rule.metadata_json = _redact_alert_metadata(metadata)
    rule.updated_at = _utc_now()
    db.commit()
    db.refresh(rule)
    return rule


def disable_alert_rule(db: Session, *, rule_id: UUID | str) -> AlertRuleModel:
    return update_alert_rule(db, rule_id=rule_id, enabled=False)


def list_incidents(
    db: Session,
    *,
    rule_id: UUID | str | None = None,
    target_type: str | None = None,
    target_id: UUID | str | None = None,
    status: str | None = None,
    severity: str | None = None,
    limit: int | None = None,
) -> list[IncidentModel]:
    query = _base_incident_query()
    if rule_id is not None:
        query = query.where(IncidentModel.rule_id == _parse_uuid(rule_id, field_name="rule_id"))
    if target_type is not None:
        query = query.where(IncidentModel.target_type == _validate_target_type(target_type))
    if target_id is not None:
        query = query.where(IncidentModel.target_id == _parse_uuid(target_id, field_name="target_id"))
    if status is not None:
        try:
            normalized_status = validate_incident_status(status)
        except ValueError as exc:
            raise HealthValidationError(str(exc)) from exc
        query = query.where(IncidentModel.status == normalized_status)
    if severity is not None:
        query = query.where(IncidentModel.severity == _validate_severity(severity))

    query = query.order_by(
        IncidentModel.created_at.desc(),
        IncidentModel.updated_at.desc(),
        IncidentModel.id.desc(),
    ).limit(
        _normalize_limit(
            limit,
            default=DEFAULT_INCIDENTS_LIMIT,
            maximum=MAX_INCIDENTS_LIMIT,
            field_name="limit",
        )
    )
    return list(db.scalars(query).all())


def get_incident(db: Session, incident_id: UUID | str) -> IncidentModel | None:
    return db.scalar(_base_incident_query().where(IncidentModel.id == _parse_uuid(incident_id, field_name="incident_id")))


def get_incident_events(db: Session, incident_id: UUID | str) -> list[IncidentEventModel]:
    incident_uuid = _parse_uuid(incident_id, field_name="incident_id")
    _get_incident_event_parent_or_raise(db, incident_uuid)
    return list(
        db.scalars(
            select(IncidentEventModel)
            .where(IncidentEventModel.incident_id == incident_uuid)
            .order_by(IncidentEventModel.created_at.asc(), IncidentEventModel.id.asc())
        ).all()
    )


def _resolve_incident_rule(
    db: Session,
    *,
    rule_id: UUID | str | None,
) -> AlertRuleModel | None:
    if rule_id is None:
        return None
    return _get_alert_rule_or_raise(db, _parse_uuid(rule_id, field_name="rule_id"))


def _resolve_incident_scope(
    rule: AlertRuleModel | None,
    *,
    target_type: object | None,
    target_id: UUID | str | None,
    severity: object | None,
) -> tuple[str, UUID, str]:
    if target_type is None and rule is None:
        raise HealthValidationError("target_type is required.")
    resolved_target_type = _validate_target_type(target_type or (rule.target_type if rule is not None else None))
    resolved_target_id = target_id
    if resolved_target_id is None and rule is not None:
        resolved_target_id = rule.target_id
    if resolved_target_id is None:
        raise HealthValidationError("target_id is required.")
    validated_target_id = _parse_uuid(resolved_target_id, field_name="target_id")

    if rule is not None:
        if resolved_target_type != rule.target_type:
            raise HealthValidationError("Incident target_type must match the linked alert rule.")
        if rule.target_id is not None and validated_target_id != rule.target_id:
            raise HealthValidationError("Incident target_id must match the linked alert rule.")

    if severity is None and rule is None:
        raise HealthValidationError("severity is required.")
    resolved_severity = _validate_severity(severity or (rule.severity if rule is not None else None))
    return resolved_target_type, validated_target_id, resolved_severity


def add_incident_event(
    db: Session,
    *,
    incident_id: UUID | str,
    event_type: object,
    level: object = AUDIT_SEVERITY_INFO,
    message: object,
    actor_type: object = AUDIT_ACTOR_TYPE_SYSTEM,
    actor_id: object | None = None,
    metadata: Mapping[str, object] | None = None,
    created_at: datetime | None = None,
) -> IncidentEventModel:
    incident_uuid = _parse_uuid(incident_id, field_name="incident_id")
    _get_incident_event_parent_or_raise(db, incident_uuid)
    event = IncidentEventModel(
        incident_id=incident_uuid,
        event_type=_validate_incident_event_type(event_type),
        level=_validate_incident_event_level(level),
        message=sanitize_audit_message(message),
        actor_type=_validate_actor_type(actor_type),
        actor_id=_validate_actor_id(actor_id),
        metadata_json=_redact_incident_metadata(metadata),
        created_at=created_at or _utc_now(),
    )
    db.add(event)
    db.flush()
    return event


def create_incident(
    db: Session,
    *,
    title: object,
    target_type: object | None = None,
    target_id: UUID | str | None = None,
    severity: object | None = None,
    summary: object | None = None,
    rule_id: UUID | str | None = None,
    metadata: Mapping[str, object] | None = None,
    first_seen_at: datetime | None = None,
    last_seen_at: datetime | None = None,
    actor_type: object = AUDIT_ACTOR_TYPE_SYSTEM,
    actor_id: object | None = None,
) -> IncidentModel:
    rule = _resolve_incident_rule(db, rule_id=rule_id)
    resolved_target_type, resolved_target_id, resolved_severity = _resolve_incident_scope(
        rule,
        target_type=target_type,
        target_id=target_id,
        severity=severity,
    )
    _ensure_target_exists(db, target_type=resolved_target_type, target_id=resolved_target_id)
    now = _utc_now()
    validated_first_seen_at = first_seen_at or now
    validated_last_seen_at = last_seen_at or validated_first_seen_at
    validated_metadata = _redact_incident_metadata(metadata)
    if validated_last_seen_at < validated_first_seen_at:
        raise HealthValidationError("last_seen_at must be greater than or equal to first_seen_at.")

    incident = IncidentModel(
        rule_id=rule.id if rule is not None else None,
        target_type=resolved_target_type,
        target_id=resolved_target_id,
        severity=resolved_severity,
        status=INCIDENT_STATUS_OPEN,
        title=_sanitize_required_message(title, field_name="title"),
        summary=_sanitize_optional_text(summary, field_name="summary", max_length=AUDIT_MESSAGE_MAX_LENGTH),
        first_seen_at=validated_first_seen_at,
        last_seen_at=validated_last_seen_at,
        acknowledged_at=None,
        resolved_at=None,
        closed_at=None,
        created_at=now,
        updated_at=now,
        metadata_json=validated_metadata,
    )
    db.add(incident)
    db.flush()
    add_incident_event(
        db,
        incident_id=incident.id,
        event_type=INCIDENT_EVENT_TYPE_CREATED,
        level=AUDIT_SEVERITY_INFO,
        message="Incident created.",
        actor_type=actor_type,
        actor_id=actor_id,
        metadata={
            "status": INCIDENT_STATUS_OPEN,
            "rule_id": str(rule.id) if rule is not None else None,
        },
        created_at=now,
    )
    db.commit()
    db.refresh(incident)
    return incident


def _transition_incident(
    db: Session,
    *,
    incident_id: UUID | str,
    new_status: str,
    event_type: str,
    allowed_from: frozenset[str],
    timestamp_field: str,
    default_message: str,
    actor_type: object,
    actor_id: object | None,
    message: object | None = None,
    metadata: Mapping[str, object] | None = None,
) -> tuple[IncidentModel, IncidentEventModel]:
    incident = _get_incident_or_raise(db, _parse_uuid(incident_id, field_name="incident_id"))
    if incident.status not in allowed_from:
        raise HealthValidationError(
            f"Incident action is not allowed while incident status is '{incident.status}'."
        )

    try:
        validate_incident_status_transition(incident.status, new_status)
    except ValueError as exc:
        raise HealthValidationError(str(exc)) from exc

    now = _utc_now()
    old_status = incident.status
    validated_metadata = _redact_incident_metadata(metadata)
    incident.status = new_status
    incident.last_seen_at = now
    incident.updated_at = now
    setattr(incident, timestamp_field, now)

    event = add_incident_event(
        db,
        incident_id=incident.id,
        event_type=event_type,
        level=AUDIT_SEVERITY_INFO,
        message=message or default_message,
        actor_type=actor_type,
        actor_id=actor_id,
        metadata={
            **validated_metadata,
            "old_status": old_status,
            "new_status": new_status,
        },
        created_at=now,
    )
    db.commit()
    db.refresh(incident)
    db.refresh(event)
    return incident, event


def acknowledge_incident(
    db: Session,
    *,
    incident_id: UUID | str,
    actor_type: object,
    actor_id: object | None,
    message: object | None = None,
    metadata: Mapping[str, object] | None = None,
) -> tuple[IncidentModel, IncidentEventModel]:
    return _transition_incident(
        db,
        incident_id=incident_id,
        new_status=INCIDENT_STATUS_ACKNOWLEDGED,
        event_type=INCIDENT_EVENT_TYPE_ACKNOWLEDGED,
        allowed_from=_INCIDENT_ACKNOWLEDGEABLE_STATUSES,
        timestamp_field="acknowledged_at",
        default_message="Incident acknowledged.",
        actor_type=actor_type,
        actor_id=actor_id,
        message=message,
        metadata=metadata,
    )


def resolve_incident(
    db: Session,
    *,
    incident_id: UUID | str,
    actor_type: object,
    actor_id: object | None,
    message: object | None = None,
    metadata: Mapping[str, object] | None = None,
) -> tuple[IncidentModel, IncidentEventModel]:
    return _transition_incident(
        db,
        incident_id=incident_id,
        new_status=INCIDENT_STATUS_RESOLVED,
        event_type=INCIDENT_EVENT_TYPE_RESOLVED,
        allowed_from=_INCIDENT_RESOLVABLE_STATUSES,
        timestamp_field="resolved_at",
        default_message="Incident resolved.",
        actor_type=actor_type,
        actor_id=actor_id,
        message=message,
        metadata=metadata,
    )


def close_incident(
    db: Session,
    *,
    incident_id: UUID | str,
    actor_type: object,
    actor_id: object | None,
    message: object | None = None,
    metadata: Mapping[str, object] | None = None,
) -> tuple[IncidentModel, IncidentEventModel]:
    return _transition_incident(
        db,
        incident_id=incident_id,
        new_status=INCIDENT_STATUS_CLOSED,
        event_type=INCIDENT_EVENT_TYPE_CLOSED,
        allowed_from=_INCIDENT_CLOSABLE_STATUSES,
        timestamp_field="closed_at",
        default_message="Incident closed.",
        actor_type=actor_type,
        actor_id=actor_id,
        message=message,
        metadata=metadata,
    )
