from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.session import get_db_session
from app.schemas.job import (
    AgentAuthRequest,
    AgentJobCompleteRequest,
    AgentJobFailRequest,
    AgentJobLogRequest,
    AgentJobPollResponse,
    AgentJobRejectRequest,
    JobLogRead,
    JobRead,
)
from app.services.agents import AgentAuthenticationError, AgentNotFoundError
from app.services.jobs import (
    JobAccessError,
    JobConflictError,
    JobNotFoundError,
    JobValidationError,
    append_job_log,
    complete_job,
    fail_job,
    mark_job_started,
    poll_next_job_for_agent,
    reject_job,
)

router = APIRouter(prefix="/agents/jobs", tags=["agent-jobs"])


def _raise_agent_job_http_error(exc: Exception) -> None:
    if isinstance(exc, AgentNotFoundError):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    if isinstance(exc, AgentAuthenticationError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    if isinstance(exc, JobNotFoundError):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    if isinstance(exc, JobAccessError):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    if isinstance(exc, JobConflictError):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    if isinstance(exc, JobValidationError):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    raise exc


@router.post("/poll", response_model=AgentJobPollResponse)
def poll_next_job_endpoint(
    payload: AgentAuthRequest,
    db: Annotated[Session, Depends(get_db_session)],
) -> AgentJobPollResponse:
    try:
        job = poll_next_job_for_agent(
            db,
            agent_id=payload.agent_id,
            agent_token=payload.agent_token,
        )
    except Exception as exc:
        _raise_agent_job_http_error(exc)

    if job is None:
        return AgentJobPollResponse(job=None)

    return AgentJobPollResponse(
        job={
            "id": job.id,
            "type": job.type,
            "payload": job.payload_json,
        }
    )


@router.post("/{job_id}/start", response_model=JobRead)
def mark_job_started_endpoint(
    job_id: UUID,
    payload: AgentAuthRequest,
    db: Annotated[Session, Depends(get_db_session)],
) -> JobRead:
    try:
        return mark_job_started(
            db,
            agent_id=payload.agent_id,
            agent_token=payload.agent_token,
            job_id=job_id,
        )
    except Exception as exc:
        _raise_agent_job_http_error(exc)


@router.post("/{job_id}/log", response_model=JobLogRead, status_code=status.HTTP_201_CREATED)
def append_job_log_endpoint(
    job_id: UUID,
    payload: AgentJobLogRequest,
    db: Annotated[Session, Depends(get_db_session)],
) -> JobLogRead:
    try:
        return append_job_log(
            db,
            agent_id=payload.agent_id,
            agent_token=payload.agent_token,
            job_id=job_id,
            level=payload.level,
            message=payload.message,
        )
    except Exception as exc:
        _raise_agent_job_http_error(exc)


@router.post("/{job_id}/complete", response_model=JobRead)
def complete_job_endpoint(
    job_id: UUID,
    payload: AgentJobCompleteRequest,
    db: Annotated[Session, Depends(get_db_session)],
) -> JobRead:
    try:
        return complete_job(
            db,
            agent_id=payload.agent_id,
            agent_token=payload.agent_token,
            job_id=job_id,
            result=payload.result,
        )
    except Exception as exc:
        _raise_agent_job_http_error(exc)


@router.post("/{job_id}/fail", response_model=JobRead)
def fail_job_endpoint(
    job_id: UUID,
    payload: AgentJobFailRequest,
    db: Annotated[Session, Depends(get_db_session)],
) -> JobRead:
    try:
        return fail_job(
            db,
            agent_id=payload.agent_id,
            agent_token=payload.agent_token,
            job_id=job_id,
            error_message=payload.error_message,
        )
    except Exception as exc:
        _raise_agent_job_http_error(exc)


@router.post("/{job_id}/reject", response_model=JobRead)
def reject_job_endpoint(
    job_id: UUID,
    payload: AgentJobRejectRequest,
    db: Annotated[Session, Depends(get_db_session)],
) -> JobRead:
    try:
        return reject_job(
            db,
            agent_id=payload.agent_id,
            agent_token=payload.agent_token,
            job_id=job_id,
            reason=payload.reason,
        )
    except Exception as exc:
        _raise_agent_job_http_error(exc)
