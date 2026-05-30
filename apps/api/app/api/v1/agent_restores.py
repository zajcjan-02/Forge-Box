from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.v1.error_utils import raise_job_api_error
from app.db.session import get_db_session
from app.schemas.job import JobRead
from app.schemas.restore import (
    AgentRestoreRunCompleteRequest,
    AgentRestoreRunContextRead,
    AgentRestoreRunContextRequest,
    AgentRestoreRunFailRequest,
    AgentRestoreRunStartRequest,
    RestoreRunRead,
)
from app.services.restores import (
    complete_agent_restore_run,
    fail_agent_restore_run,
    get_agent_restore_run_context,
    start_agent_restore_run,
)

router = APIRouter(prefix="/agents/restore-runs", tags=["agent-restores"])


@router.post("/{restore_run_id}/context", response_model=AgentRestoreRunContextRead)
def get_restore_run_context_endpoint(
    restore_run_id: UUID,
    payload: AgentRestoreRunContextRequest,
    db: Annotated[Session, Depends(get_db_session)],
) -> AgentRestoreRunContextRead:
    try:
        return AgentRestoreRunContextRead.model_validate(
            get_agent_restore_run_context(
                db,
                agent_id=payload.agent_id,
                agent_token=payload.agent_token,
                restore_run_id=restore_run_id,
                job_id=payload.job_id,
            )
        )
    except Exception as exc:
        raise_job_api_error(exc)


@router.post("/{restore_run_id}/start", response_model=RestoreRunRead)
def start_restore_run_endpoint(
    restore_run_id: UUID,
    payload: AgentRestoreRunStartRequest,
    db: Annotated[Session, Depends(get_db_session)],
) -> RestoreRunRead:
    try:
        return RestoreRunRead.model_validate(
            start_agent_restore_run(
                db,
                agent_id=payload.agent_id,
                agent_token=payload.agent_token,
                restore_run_id=restore_run_id,
                job_id=payload.job_id,
            )
        )
    except Exception as exc:
        raise_job_api_error(exc)


@router.post("/{restore_run_id}/complete", response_model=JobRead)
def complete_restore_run_endpoint(
    restore_run_id: UUID,
    payload: AgentRestoreRunCompleteRequest,
    db: Annotated[Session, Depends(get_db_session)],
) -> JobRead:
    try:
        return complete_agent_restore_run(
            db,
            agent_id=payload.agent_id,
            agent_token=payload.agent_token,
            restore_run_id=restore_run_id,
            job_id=payload.job_id,
            result=payload.result.model_dump(mode="json"),
        )
    except Exception as exc:
        raise_job_api_error(exc)


@router.post("/{restore_run_id}/fail", response_model=JobRead)
def fail_restore_run_endpoint(
    restore_run_id: UUID,
    payload: AgentRestoreRunFailRequest,
    db: Annotated[Session, Depends(get_db_session)],
) -> JobRead:
    try:
        return fail_agent_restore_run(
            db,
            agent_id=payload.agent_id,
            agent_token=payload.agent_token,
            restore_run_id=restore_run_id,
            job_id=payload.job_id,
            error_message=payload.error_message,
        )
    except Exception as exc:
        raise_job_api_error(exc)
