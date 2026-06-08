from __future__ import annotations

import logging
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.models.audit_event import AuditEvent
from app.schemas.audit import AgentAuditEventCreateRequest, AuditEventCreate, AuditEventListFilters
from app.services.agents import authenticate_agent, touch_agent_last_seen
from app.services.audit_exceptions import AuditValidationError

DEFAULT_AUDIT_EVENTS_LIMIT = 50
MAX_AUDIT_EVENTS_LIMIT = 200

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
