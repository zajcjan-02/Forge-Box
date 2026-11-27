from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.authorization import require_admin_user
from app.api.v1.error_utils import raise_job_api_error
from app.db.session import get_db_session
from app.schemas.audit import AuditEventListFilters, AuditEventRead
from app.services.audit_events import DEFAULT_AUDIT_EVENTS_LIMIT, get_audit_event, list_audit_events

router = APIRouter(prefix="/audit-events", tags=["audit-events"])


@router.get("", response_model=list[AuditEventRead])
def list_audit_events_endpoint(
    db: Annotated[Session, Depends(get_db_session)],
    current_user=Depends(require_admin_user),
    event_type: str | None = None,
    actor_type: str | None = None,
    actor_id: str | None = None,
    resource_type: str | None = None,
    resource_id: str | None = None,
    outcome: str | None = None,
    severity: str | None = None,
    correlation_id: str | None = None,
    limit: Annotated[int, Query(ge=1)] = DEFAULT_AUDIT_EVENTS_LIMIT,
) -> list[AuditEventRead]:
    del current_user
    try:
        filters = AuditEventListFilters(
            event_type=event_type,
            actor_type=actor_type,
            actor_id=actor_id,
            resource_type=resource_type,
            resource_id=resource_id,
            outcome=outcome,
            severity=severity,
            correlation_id=correlation_id,
            limit=limit,
        )
        return [AuditEventRead.model_validate(event) for event in list_audit_events(db, filters, limit=limit)]
    except Exception as exc:
        raise_job_api_error(exc)


@router.get("/{audit_event_id}", response_model=AuditEventRead)
def get_audit_event_endpoint(
    audit_event_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
    current_user=Depends(require_admin_user),
) -> AuditEventRead:
    del current_user
    event = get_audit_event(db, audit_event_id)
    if event is None:
        raise HTTPException(status_code=404, detail="Audit event not found.")
    return AuditEventRead.model_validate(event)
