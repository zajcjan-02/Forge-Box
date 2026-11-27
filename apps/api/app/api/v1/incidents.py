from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.api.audit import safe_record_request_audit_event
from app.api.authorization import require_authenticated_user
from app.api.v1.error_utils import raise_job_api_error
from app.audit.contracts import (
    AUDIT_ACTOR_TYPE_USER,
    AUDIT_EVENT_INCIDENT_ACKNOWLEDGED,
    AUDIT_EVENT_INCIDENT_CLOSED,
    AUDIT_EVENT_INCIDENT_RESOLVED,
    AUDIT_OUTCOME_SUCCESS,
    AUDIT_RESOURCE_TYPE_INCIDENT,
)
from app.db.session import get_db_session
from app.models.user import User
from app.schemas.health import IncidentActionRequest, IncidentEventRead, IncidentRead
from app.services.health_service import (
    DEFAULT_INCIDENTS_LIMIT,
    acknowledge_incident,
    close_incident,
    get_incident,
    get_incident_events,
    list_incidents,
    resolve_incident,
)

router = APIRouter(tags=["health"])


@router.get("/incidents", response_model=list[IncidentRead])
def list_incidents_endpoint(
    db: Annotated[Session, Depends(get_db_session)],
    rule_id: UUID | None = None,
    target_type: str | None = None,
    target_id: UUID | None = None,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    severity: str | None = None,
    limit: Annotated[int, Query(ge=1)] = DEFAULT_INCIDENTS_LIMIT,
) -> list[IncidentRead]:
    try:
        return list_incidents(
            db,
            rule_id=rule_id,
            target_type=target_type,
            target_id=target_id,
            status=status_filter,
            severity=severity,
            limit=limit,
        )
    except Exception as exc:
        raise_job_api_error(exc)


@router.get("/incidents/{incident_id}", response_model=IncidentRead)
def get_incident_endpoint(
    incident_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
) -> IncidentRead:
    incident = get_incident(db, incident_id)
    if incident is None:
        raise HTTPException(status_code=404, detail="Incident not found.")
    return IncidentRead.model_validate(incident)


@router.get("/incidents/{incident_id}/events", response_model=list[IncidentEventRead])
def get_incident_events_endpoint(
    incident_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
) -> list[IncidentEventRead]:
    try:
        return get_incident_events(db, incident_id)
    except Exception as exc:
        raise_job_api_error(exc)


@router.post("/incidents/{incident_id}/acknowledge", response_model=IncidentRead)
def acknowledge_incident_endpoint(
    request: Request,
    incident_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
    current_user: Annotated[User, Depends(require_authenticated_user)],
    payload: IncidentActionRequest | None = Body(default=None),
) -> IncidentRead:
    return _apply_incident_action(
        db,
        request,
        current_user=current_user,
        incident_id=incident_id,
        event_type=AUDIT_EVENT_INCIDENT_ACKNOWLEDGED,
        action=acknowledge_incident,
        default_message="Incident acknowledged.",
        payload=payload,
    )


@router.post("/incidents/{incident_id}/resolve", response_model=IncidentRead)
def resolve_incident_endpoint(
    request: Request,
    incident_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
    current_user: Annotated[User, Depends(require_authenticated_user)],
    payload: IncidentActionRequest | None = Body(default=None),
) -> IncidentRead:
    return _apply_incident_action(
        db,
        request,
        current_user=current_user,
        incident_id=incident_id,
        event_type=AUDIT_EVENT_INCIDENT_RESOLVED,
        action=resolve_incident,
        default_message="Incident resolved.",
        payload=payload,
    )


@router.post("/incidents/{incident_id}/close", response_model=IncidentRead)
def close_incident_endpoint(
    request: Request,
    incident_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
    current_user: Annotated[User, Depends(require_authenticated_user)],
    payload: IncidentActionRequest | None = Body(default=None),
) -> IncidentRead:
    return _apply_incident_action(
        db,
        request,
        current_user=current_user,
        incident_id=incident_id,
        event_type=AUDIT_EVENT_INCIDENT_CLOSED,
        action=close_incident,
        default_message="Incident closed.",
        payload=payload,
    )


def _apply_incident_action(
    db: Session,
    request: Request,
    *,
    current_user: User,
    incident_id: UUID,
    event_type: str,
    action,
    default_message: str,
    payload: IncidentActionRequest | None,
) -> IncidentRead:
    try:
        incident, event = action(
            db,
            incident_id=incident_id,
            actor_type=AUDIT_ACTOR_TYPE_USER,
            actor_id=str(current_user.id),
            message=payload.message if payload is not None else default_message,
            metadata=payload.metadata if payload is not None else None,
        )
        safe_record_request_audit_event(
            db,
            request,
            event_type=event_type,
            actor_type=AUDIT_ACTOR_TYPE_USER,
            actor_id=str(current_user.id),
            actor_display=current_user.name,
            resource_type=AUDIT_RESOURCE_TYPE_INCIDENT,
            resource_id=str(incident.id),
            outcome=AUDIT_OUTCOME_SUCCESS,
            message=default_message,
            metadata={
                "incident_event_id": str(event.id),
                "incident_status": incident.status,
            },
        )
        return IncidentRead.model_validate(incident)
    except Exception as exc:
        raise_job_api_error(exc)
