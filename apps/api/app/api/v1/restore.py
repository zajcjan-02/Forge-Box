from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.v1.error_utils import raise_job_api_error
from app.db.session import get_db_session
from app.schemas.restore import (
    RestoreAsNewRequest,
    RestoreEventRead,
    RestoreRunCreateRequest,
    RestoreRunJobResponse,
    RestoreRunRead,
)
from app.services.restores import (
    DEFAULT_RESTORE_RUNS_LIMIT,
    create_restore_run,
    create_restore_run_from_backup_as_new,
    get_restore_run,
    get_restore_run_events,
    list_restore_runs,
)

router = APIRouter(tags=["restores"])


@router.post("/restore-runs", response_model=RestoreRunJobResponse, status_code=status.HTTP_201_CREATED)
def create_restore_run_endpoint(
    payload: RestoreRunCreateRequest,
    db: Annotated[Session, Depends(get_db_session)],
) -> RestoreRunJobResponse:
    try:
        restore_run, job = create_restore_run(
            db,
            backup_run_id=payload.backup_run_id,
            target_agent_id=payload.target_agent_id,
            new_deployment_name=payload.new_deployment_name,
            mode=payload.mode,
        )
        return RestoreRunJobResponse(
            restore_run=RestoreRunRead.model_validate(restore_run),
            job=job,
        )
    except Exception as exc:
        raise_job_api_error(exc)


@router.get("/restore-runs", response_model=list[RestoreRunRead])
def list_restore_runs_endpoint(
    db: Annotated[Session, Depends(get_db_session)],
    backup_run_id: UUID | None = None,
    target_agent_id: UUID | None = None,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1)] = DEFAULT_RESTORE_RUNS_LIMIT,
) -> list[RestoreRunRead]:
    try:
        return list_restore_runs(
            db,
            backup_run_id=backup_run_id,
            target_agent_id=target_agent_id,
            status=status_filter,
            limit=limit,
        )
    except Exception as exc:
        raise_job_api_error(exc)


@router.get("/restore-runs/{restore_run_id}", response_model=RestoreRunRead)
def get_restore_run_endpoint(
    restore_run_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
) -> RestoreRunRead:
    run = get_restore_run(db, restore_run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Restore run not found.")
    return RestoreRunRead.model_validate(run)


@router.get("/restore-runs/{restore_run_id}/events", response_model=list[RestoreEventRead])
def get_restore_run_events_endpoint(
    restore_run_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
) -> list[RestoreEventRead]:
    try:
        return get_restore_run_events(db, restore_run_id)
    except Exception as exc:
        raise_job_api_error(exc)


@router.post(
    "/backup-runs/{backup_run_id}/restore-as-new",
    response_model=RestoreRunJobResponse,
    status_code=status.HTTP_201_CREATED,
)
def restore_backup_as_new_endpoint(
    backup_run_id: UUID,
    payload: RestoreAsNewRequest,
    db: Annotated[Session, Depends(get_db_session)],
) -> RestoreRunJobResponse:
    try:
        restore_run, job = create_restore_run_from_backup_as_new(
            db,
            backup_run_id=backup_run_id,
            target_agent_id=payload.target_agent_id,
            new_deployment_name=payload.new_deployment_name,
        )
        return RestoreRunJobResponse(
            restore_run=RestoreRunRead.model_validate(restore_run),
            job=job,
        )
    except Exception as exc:
        raise_job_api_error(exc)
