from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.api.audit import safe_record_request_audit_event
from app.api.request_context import get_correlation_id
from app.audit.contracts import (
    AUDIT_ACTOR_TYPE_USER,
    AUDIT_EVENT_JOB_CANCELLED,
    AUDIT_EVENT_JOB_CREATED,
    AUDIT_OUTCOME_CANCELLED,
    AUDIT_OUTCOME_SUCCESS,
    AUDIT_RESOURCE_TYPE_JOB,
)
from app.api.authorization import require_authenticated_user
from app.api.v1.error_utils import raise_job_api_error
from app.db.session import get_db_session
from app.models.user import User
from app.schemas.job import JobCreateRequest, JobListItem, JobLogRead, JobRead
from app.services.jobs import (
    DEFAULT_JOBS_LIMIT,
    cancel_job,
    create_job,
    get_job,
    get_job_logs,
    list_jobs,
)

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.post("", response_model=JobRead, status_code=status.HTTP_201_CREATED)
def create_job_endpoint(
    request: Request,
    payload: JobCreateRequest,
    db: Annotated[Session, Depends(get_db_session)],
    current_user: Annotated[User, Depends(require_authenticated_user)],
) -> JobRead:
    try:
        job = create_job(
            db,
            agent_id=payload.agent_id,
            job_type=payload.type,
            payload=payload.payload,
            correlation_id=get_correlation_id(request),
        )
        safe_record_request_audit_event(
            db,
            request,
            event_type=AUDIT_EVENT_JOB_CREATED,
            actor_type=AUDIT_ACTOR_TYPE_USER,
            actor_id=str(current_user.id),
            actor_display=current_user.name,
            resource_type=AUDIT_RESOURCE_TYPE_JOB,
            resource_id=str(job.id),
            outcome=AUDIT_OUTCOME_SUCCESS,
            message="Control-plane job created.",
            metadata={
                "job_type": job.type,
                "agent_id": str(job.agent_id),
                "deployment_id": str(job.deployment_id) if job.deployment_id is not None else None,
            },
        )
        return job
    except Exception as exc:
        raise_job_api_error(exc)


@router.get("", response_model=list[JobListItem])
def list_jobs_endpoint(
    db: Annotated[Session, Depends(get_db_session)],
    agent_id: UUID | None = None,
    node_id: UUID | None = None,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1)] = DEFAULT_JOBS_LIMIT,
) -> list[JobListItem]:
    return list_jobs(
        db,
        agent_id=agent_id,
        node_id=node_id,
        status=status_filter,
        limit=limit,
    )


@router.get("/{job_id}", response_model=JobRead)
def get_job_endpoint(
    job_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
) -> JobRead:
    job = get_job(db, job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    return job


@router.get("/{job_id}/logs", response_model=list[JobLogRead])
def get_job_logs_endpoint(
    job_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
) -> list[JobLogRead]:
    try:
        return get_job_logs(db, job_id)
    except Exception as exc:
        raise_job_api_error(exc)


@router.post("/{job_id}/cancel", response_model=JobRead)
def cancel_job_endpoint(
    request: Request,
    job_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
    current_user: Annotated[User, Depends(require_authenticated_user)],
) -> JobRead:
    try:
        job = cancel_job(db, job_id)
        safe_record_request_audit_event(
            db,
            request,
            event_type=AUDIT_EVENT_JOB_CANCELLED,
            actor_type=AUDIT_ACTOR_TYPE_USER,
            actor_id=str(current_user.id),
            actor_display=current_user.name,
            resource_type=AUDIT_RESOURCE_TYPE_JOB,
            resource_id=str(job.id),
            outcome=AUDIT_OUTCOME_CANCELLED,
            message="Control-plane job cancelled.",
            metadata={"job_type": job.type, "agent_id": str(job.agent_id)},
        )
        return job
    except Exception as exc:
        raise_job_api_error(exc)
