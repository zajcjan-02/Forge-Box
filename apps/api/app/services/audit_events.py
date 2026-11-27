from __future__ import annotations

import logging
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.audit.contracts import (
    AUDIT_EVENT_AGENT_BACKUP_COMPLETED,
    AUDIT_EVENT_AGENT_BACKUP_FAILED,
    AUDIT_EVENT_AGENT_BACKUP_STARTED,
    AUDIT_EVENT_AGENT_JOB_COMPLETED,
    AUDIT_EVENT_AGENT_JOB_FAILED,
    AUDIT_EVENT_AGENT_JOB_POLLED,
    AUDIT_EVENT_AGENT_JOB_POLLED_V2,
    AUDIT_EVENT_AGENT_JOB_REJECTED,
    AUDIT_EVENT_AGENT_JOB_STARTED,
    AUDIT_EVENT_AGENT_RESTORE_COMPLETED,
    AUDIT_EVENT_AGENT_RESTORE_FAILED,
    AUDIT_EVENT_AGENT_RESTORE_STARTED,
    AUDIT_EVENT_AGENT_RUNTIME_ACTION_COMPLETED,
    AUDIT_EVENT_AGENT_RUNTIME_ACTION_FAILED,
    AUDIT_EVENT_AGENT_RUNTIME_ACTION_STARTED,
    AUDIT_RESOURCE_TYPE_AGENT,
    AUDIT_RESOURCE_TYPE_BACKUP_RUN,
    AUDIT_RESOURCE_TYPE_DEPLOYMENT,
    AUDIT_RESOURCE_TYPE_JOB,
    AUDIT_RESOURCE_TYPE_NODE,
    AUDIT_RESOURCE_TYPE_RESTORE_RUN,
    AUDIT_RESOURCE_TYPE_SYSTEM,
)
from app.models.agent import Agent
from app.models.audit_event import AuditEvent
from app.models.backup_run import BackupRun
from app.models.deployment import Deployment
from app.models.job import Job
from app.models.restore_run import RestoreRun
from app.schemas.audit import AgentAuditEventCreateRequest, AuditEventCreate, AuditEventListFilters
from app.services.agents import authenticate_agent, touch_agent_last_seen
from app.services.audit_exceptions import AuditAccessError, AuditValidationError

DEFAULT_AUDIT_EVENTS_LIMIT = 50
MAX_AUDIT_EVENTS_LIMIT = 200
_AGENT_JOB_EVENT_TYPES = frozenset(
    {
        AUDIT_EVENT_AGENT_JOB_POLLED,
        AUDIT_EVENT_AGENT_JOB_POLLED_V2,
        AUDIT_EVENT_AGENT_JOB_STARTED,
        AUDIT_EVENT_AGENT_JOB_COMPLETED,
        AUDIT_EVENT_AGENT_JOB_FAILED,
        AUDIT_EVENT_AGENT_JOB_REJECTED,
    }
)
_AGENT_BACKUP_EVENT_TYPES = frozenset(
    {
        AUDIT_EVENT_AGENT_BACKUP_STARTED,
        AUDIT_EVENT_AGENT_BACKUP_COMPLETED,
        AUDIT_EVENT_AGENT_BACKUP_FAILED,
    }
)
_AGENT_RESTORE_EVENT_TYPES = frozenset(
    {
        AUDIT_EVENT_AGENT_RESTORE_STARTED,
        AUDIT_EVENT_AGENT_RESTORE_COMPLETED,
        AUDIT_EVENT_AGENT_RESTORE_FAILED,
    }
)
_AGENT_RUNTIME_EVENT_TYPES = frozenset(
    {
        AUDIT_EVENT_AGENT_RUNTIME_ACTION_STARTED,
        AUDIT_EVENT_AGENT_RUNTIME_ACTION_COMPLETED,
        AUDIT_EVENT_AGENT_RUNTIME_ACTION_FAILED,
    }
)

logger = logging.getLogger(__name__)


def normalize_audit_events_limit(limit: int | None) -> int:
    if limit is None:
        return DEFAULT_AUDIT_EVENTS_LIMIT
    if not isinstance(limit, int):
        raise AuditValidationError("limit must be an integer.")
    if limit < 1:
        raise AuditValidationError("limit must be greater than or equal to 1.")
    if limit > MAX_AUDIT_EVENTS_LIMIT:
        raise AuditValidationError(f"limit must be less than or equal to {MAX_AUDIT_EVENTS_LIMIT}.")
    return limit


def record_audit_event(db: Session, event: AuditEventCreate) -> AuditEvent:
    persisted = AuditEvent(
        event_type=event.event_type,
        actor_type=event.actor_type,
        actor_id=event.actor_id,
        actor_display=event.actor_display,
        resource_type=event.resource_type,
        resource_id=event.resource_id,
        outcome=event.outcome,
        severity=event.severity,
        correlation_id=event.correlation_id,
        request_id=event.request_id,
        message=event.message,
        metadata_json=event.metadata,
        ip_address=event.ip_address,
        user_agent=event.user_agent,
    )
    db.add(persisted)
    db.commit()
    db.refresh(persisted)
    return persisted


def record_audit_event_from_payload(db: Session, payload: dict[str, object]) -> AuditEvent:
    try:
        event = AuditEventCreate.model_validate(payload)
    except ValidationError as exc:
        raise AuditValidationError(str(exc)) from exc
    return record_audit_event(db, event)


def record_agent_audit_event(
    db: Session,
    *,
    payload: AgentAuditEventCreateRequest,
    request_id: str | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> AuditEvent:
    agent = authenticate_agent(
        db,
        agent_id=payload.agent_id,
        agent_token=payload.agent_token,
    )
    _validate_agent_audit_resource_shape(payload)
    _validate_agent_audit_resource_ownership(db, agent=agent, payload=payload)
    touch_agent_last_seen(db, agent)
    return record_audit_event(
        db,
        payload.to_audit_event_create(
            actor_id=str(agent.id),
            actor_display=agent.name,
            request_id=request_id,
            ip_address=ip_address,
            user_agent=user_agent,
        ),
    )


def list_audit_events(
    db: Session,
    filters: AuditEventListFilters | None = None,
    *,
    limit: int | None = None,
    cursor: object | None = None,
) -> list[AuditEvent]:
    del cursor
    normalized_filters = _normalize_filters(filters, limit=limit)
    query: Select[tuple[AuditEvent]] = select(AuditEvent)

    if normalized_filters.event_type is not None:
        query = query.where(AuditEvent.event_type == normalized_filters.event_type)
    if normalized_filters.actor_type is not None:
        query = query.where(AuditEvent.actor_type == normalized_filters.actor_type)
    if normalized_filters.actor_id is not None:
        query = query.where(AuditEvent.actor_id == normalized_filters.actor_id)
    if normalized_filters.resource_type is not None:
        query = query.where(AuditEvent.resource_type == normalized_filters.resource_type)
    if normalized_filters.resource_id is not None:
        query = query.where(AuditEvent.resource_id == normalized_filters.resource_id)
    if normalized_filters.outcome is not None:
        query = query.where(AuditEvent.outcome == normalized_filters.outcome)
    if normalized_filters.severity is not None:
        query = query.where(AuditEvent.severity == normalized_filters.severity)
    if normalized_filters.correlation_id is not None:
        query = query.where(AuditEvent.correlation_id == normalized_filters.correlation_id)

    query = query.order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc()).limit(
        normalize_audit_events_limit(normalized_filters.limit)
    )
    return list(db.scalars(query).all())


def get_audit_event(db: Session, audit_event_id: UUID) -> AuditEvent | None:
    return db.scalar(select(AuditEvent).where(AuditEvent.id == audit_event_id))


def safe_record_audit_event(db: Session, payload: dict[str, object]) -> AuditEvent | None:
    try:
        return record_audit_event_from_payload(db, payload)
    except Exception:
        db.rollback()
        event_type = payload.get("event_type")
        logger.exception("Audit event persistence failed for event_type=%s", event_type)
        return None


def _validate_agent_audit_resource_shape(payload: AgentAuditEventCreateRequest) -> None:
    expected_resource_types: frozenset[str] | None = None

    if payload.event_type in _AGENT_JOB_EVENT_TYPES:
        expected_resource_types = frozenset({AUDIT_RESOURCE_TYPE_JOB})
    elif payload.event_type in _AGENT_BACKUP_EVENT_TYPES:
        expected_resource_types = frozenset({AUDIT_RESOURCE_TYPE_BACKUP_RUN})
    elif payload.event_type in _AGENT_RESTORE_EVENT_TYPES:
        expected_resource_types = frozenset({AUDIT_RESOURCE_TYPE_RESTORE_RUN})
    elif payload.event_type in _AGENT_RUNTIME_EVENT_TYPES:
        expected_resource_types = frozenset({AUDIT_RESOURCE_TYPE_DEPLOYMENT, AUDIT_RESOURCE_TYPE_SYSTEM})

    if expected_resource_types is None:
        return
    if payload.resource_type not in expected_resource_types:
        allowed = ", ".join(sorted(expected_resource_types))
        raise AuditValidationError(
            f"Audit event type '{payload.event_type}' must use one of: {allowed}."
        )
    if payload.resource_type == AUDIT_RESOURCE_TYPE_SYSTEM:
        if payload.resource_id is not None:
            raise AuditValidationError("System-scoped agent audit events must not include resource_id.")
        return
    if payload.resource_id is None:
        raise AuditValidationError(f"Audit event type '{payload.event_type}' requires resource_id.")


def _validate_agent_audit_resource_ownership(
    db: Session,
    *,
    agent: Agent,
    payload: AgentAuditEventCreateRequest,
) -> None:
    resource_id = payload.resource_id
    if resource_id is None:
        return
    if payload.resource_type == AUDIT_RESOURCE_TYPE_SYSTEM:
        return
    if payload.resource_type == AUDIT_RESOURCE_TYPE_AGENT:
        if resource_id != str(agent.id):
            raise AuditAccessError("Audit resource does not belong to the authenticated agent.")
        return
    if payload.resource_type == AUDIT_RESOURCE_TYPE_NODE:
        if resource_id != str(agent.node_id):
            raise AuditAccessError("Audit resource does not belong to the authenticated agent.")
        return

    resource_uuid = _parse_resource_uuid(payload.resource_type, resource_id)
    if payload.resource_type == AUDIT_RESOURCE_TYPE_JOB:
        job = db.scalar(select(Job).where(Job.id == resource_uuid))
        if job is None:
            raise AuditValidationError("Audit job resource was not found.")
        if job.agent_id != agent.id:
            raise AuditAccessError("Audit resource does not belong to the authenticated agent.")
        _validate_resource_correlation_id(payload.correlation_id, job.correlation_id)
        return
    if payload.resource_type == AUDIT_RESOURCE_TYPE_DEPLOYMENT:
        deployment = db.scalar(select(Deployment).where(Deployment.id == resource_uuid))
        if deployment is None:
            raise AuditValidationError("Audit deployment resource was not found.")
        if deployment.agent_id != agent.id:
            raise AuditAccessError("Audit resource does not belong to the authenticated agent.")
        return
    if payload.resource_type == AUDIT_RESOURCE_TYPE_BACKUP_RUN:
        run = db.scalar(select(BackupRun).where(BackupRun.id == resource_uuid))
        if run is None:
            raise AuditValidationError("Audit backup run resource was not found.")
        if run.agent_id != agent.id:
            raise AuditAccessError("Audit resource does not belong to the authenticated agent.")
        _validate_linked_run_correlation_id(db, payload.correlation_id, run.job_id)
        return
    if payload.resource_type == AUDIT_RESOURCE_TYPE_RESTORE_RUN:
        run = db.scalar(select(RestoreRun).where(RestoreRun.id == resource_uuid))
        if run is None:
            raise AuditValidationError("Audit restore run resource was not found.")
        if run.target_agent_id != agent.id:
            raise AuditAccessError("Audit resource does not belong to the authenticated agent.")
        _validate_linked_run_correlation_id(db, payload.correlation_id, run.job_id)


def _parse_resource_uuid(resource_type: str, resource_id: str) -> UUID:
    try:
        return UUID(resource_id)
    except ValueError as exc:
        raise AuditValidationError(f"{resource_type} resource_id must be a valid UUID.") from exc


def _validate_linked_run_correlation_id(
    db: Session,
    submitted_correlation_id: str | None,
    job_id: UUID | None,
) -> None:
    if job_id is None:
        return
    job = db.scalar(select(Job).where(Job.id == job_id))
    if job is None:
        return
    _validate_resource_correlation_id(submitted_correlation_id, job.correlation_id)


def _validate_resource_correlation_id(
    submitted_correlation_id: str | None,
    expected_correlation_id: str | None,
) -> None:
    if (
        submitted_correlation_id is not None
        and expected_correlation_id is not None
        and submitted_correlation_id != expected_correlation_id
    ):
        raise AuditValidationError("correlation_id must match the linked job.")


def _normalize_filters(
    filters: AuditEventListFilters | None,
    *,
    limit: int | None,
) -> AuditEventListFilters:
    try:
        if filters is None:
            return AuditEventListFilters(limit=normalize_audit_events_limit(limit))

        payload = filters.model_dump()
        payload["limit"] = normalize_audit_events_limit(limit if limit is not None else filters.limit)
        return AuditEventListFilters.model_validate(payload)
    except ValidationError as exc:
        raise AuditValidationError(str(exc)) from exc
    except ValueError as exc:
        raise AuditValidationError(str(exc)) from exc
