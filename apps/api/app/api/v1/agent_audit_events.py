from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.api.request_context import get_request_id, get_request_ip_address, get_request_user_agent
from app.api.v1.error_utils import raise_job_api_error
from app.db.session import get_db_session
from app.schemas.audit import AgentAuditEventCreateRequest, AuditEventRead
from app.services.audit_events import record_agent_audit_event

router = APIRouter(prefix="/agents", tags=["agent-audit-events"])


@router.post("/audit-events", response_model=AuditEventRead, status_code=status.HTTP_201_CREATED)
def create_agent_audit_event_endpoint(
    request: Request,
    payload: AgentAuditEventCreateRequest,
    db: Annotated[Session, Depends(get_db_session)],
) -> AuditEventRead:
    try:
        event = record_agent_audit_event(
            db,
            payload=payload,
            request_id=get_request_id(request),
            ip_address=get_request_ip_address(request),
            user_agent=get_request_user_agent(request),
        )
        return AuditEventRead.model_validate(event)
    except Exception as exc:
        raise_job_api_error(exc)
