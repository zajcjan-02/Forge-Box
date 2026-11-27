from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.v1.error_utils import raise_job_api_error
from app.db.session import get_db_session
from app.schemas.backup import (
    AgentBackupRunCompleteRequest,
    AgentBackupRunContextRead,
    AgentBackupRunContextRequest,
    AgentBackupRunFailRequest,
)
from app.schemas.job import JobRead
from app.services.backups import (
    complete_agent_backup_run,
    fail_agent_backup_run,
    get_agent_backup_run_context,
)

router = APIRouter(prefix="/agents/backup-runs", tags=["agent-backups"])


@router.post("/{run_id}/context", response_model=AgentBackupRunContextRead)
def get_backup_run_context_endpoint(
    run_id: UUID,
    payload: AgentBackupRunContextRequest,
    db: Annotated[Session, Depends(get_db_session)],
) -> AgentBackupRunContextRead:
    try:
        return AgentBackupRunContextRead.model_validate(
            get_agent_backup_run_context(
                db,
                agent_id=payload.agent_id,
                agent_token=payload.agent_token,
                backup_run_id=run_id,
                job_id=payload.job_id,
            )
        )
    except Exception as exc:
        raise_job_api_error(exc)


@router.post("/{run_id}/complete", response_model=JobRead)
def complete_backup_run_endpoint(
    run_id: UUID,
    payload: AgentBackupRunCompleteRequest,
    db: Annotated[Session, Depends(get_db_session)],
) -> JobRead:
    try:
        return complete_agent_backup_run(
            db,
            agent_id=payload.agent_id,
            agent_token=payload.agent_token,
            backup_run_id=run_id,
            job_id=payload.job_id,
            result=payload.result.model_dump(mode="json"),
        )
    except Exception as exc:
        raise_job_api_error(exc)


@router.post("/{run_id}/fail", response_model=JobRead)
def fail_backup_run_endpoint(
    run_id: UUID,
    payload: AgentBackupRunFailRequest,
    db: Annotated[Session, Depends(get_db_session)],
) -> JobRead:
    try:
        return fail_agent_backup_run(
            db,
            agent_id=payload.agent_id,
            agent_token=payload.agent_token,
            backup_run_id=run_id,
            job_id=payload.job_id,
            error_message=payload.error_message,
        )
    except Exception as exc:
        raise_job_api_error(exc)
