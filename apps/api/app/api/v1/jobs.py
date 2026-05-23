from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db_session
from app.schemas.job import JobCreateRequest, JobListItem, JobLogRead, JobRead
from app.services.agents import AgentNotFoundError
from app.services.jobs import (
    DEFAULT_JOBS_LIMIT,
    JobConflictError,
    JobNotFoundError,
    JobValidationError,
    cancel_job,
    create_job,
    get_job,
    get_job_logs,
    list_jobs,
)

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.post("", response_model=JobRead, status_code=status.HTTP_201_CREATED)
def create_job_endpoint(
    payload: JobCreateRequest,
    db: Annotated[Session, Depends(get_db_session)],
) -> JobRead:
    try:
        return create_job(
            db,
            agent_id=payload.agent_id,
            job_type=payload.type,
            payload=payload.payload,
        )
    except AgentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except JobValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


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
    except JobNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/{job_id}/cancel", response_model=JobRead)
def cancel_job_endpoint(
    job_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
) -> JobRead:
    try:
        return cancel_job(db, job_id)
    except JobNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except JobConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
