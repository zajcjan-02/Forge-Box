from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.api.audit import safe_record_request_audit_event
from app.api.request_context import get_correlation_id
from app.audit.contracts import (
    AUDIT_ACTOR_TYPE_USER,
    AUDIT_EVENT_RESTORE_RUN_CREATED,
    AUDIT_OUTCOME_SUCCESS,
    AUDIT_RESOURCE_TYPE_RESTORE_RUN,
)
from app.api.authorization import require_authenticated_user
from app.api.v1.error_utils import raise_job_api_error
from app.db.session import get_db_session
from app.models.user import User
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
    request: Request,
    payload: RestoreRunCreateRequest,
    db: Annotated[Session, Depends(get_db_session)],
    current_user: Annotated[User, Depends(require_authenticated_user)],
) -> RestoreRunJobResponse:
    try:
        restore_run, job = create_restore_run(
            db,
            backup_run_id=payload.backup_run_id,
            target_agent_id=payload.target_agent_id,
            new_deployment_name=payload.new_deployment_name,
            mode=payload.mode,
            correlation_id=get_correlation_id(request),
        )
        _record_restore_run_created_audit_event(
            db,
            request,
            current_user=current_user,
            restore_run_id=restore_run.id,
            backup_run_id=restore_run.backup_run_id,
            job_id=job.id,
            target_agent_id=restore_run.target_agent_id,
            new_deployment_name=restore_run.new_deployment_name,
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
    request: Request,
    backup_run_id: UUID,
    payload: RestoreAsNewRequest,
    db: Annotated[Session, Depends(get_db_session)],
    current_user: Annotated[User, Depends(require_authenticated_user)],
) -> RestoreRunJobResponse:
    try:
        restore_run, job = create_restore_run_from_backup_as_new(
            db,
            backup_run_id=backup_run_id,
            target_agent_id=payload.target_agent_id,
            new_deployment_name=payload.new_deployment_name,
            correlation_id=get_correlation_id(request),
        )
        _record_restore_run_created_audit_event(
            db,
            request,
            current_user=current_user,
            restore_run_id=restore_run.id,
            backup_run_id=backup_run_id,
            job_id=job.id,
            target_agent_id=restore_run.target_agent_id,
            new_deployment_name=restore_run.new_deployment_name,
        )
        return RestoreRunJobResponse(
            restore_run=RestoreRunRead.model_validate(restore_run),
            job=job,
        )
    except Exception as exc:
        raise_job_api_error(exc)


def _record_restore_run_created_audit_event(
    db: Session,
    request: Request,
    *,
    current_user: User,
    restore_run_id: UUID,
    backup_run_id: UUID,
    job_id: UUID,
    target_agent_id: UUID,
    new_deployment_name: str,
) -> None:
    safe_record_request_audit_event(
        db,
        request,
        event_type=AUDIT_EVENT_RESTORE_RUN_CREATED,
        actor_type=AUDIT_ACTOR_TYPE_USER,
        actor_id=str(current_user.id),
        actor_display=current_user.name,
        resource_type=AUDIT_RESOURCE_TYPE_RESTORE_RUN,
        resource_id=str(restore_run_id),
        outcome=AUDIT_OUTCOME_SUCCESS,
        message="Restore run created.",
        metadata={
            "backup_run_id": str(backup_run_id),
            "job_id": str(job_id),
            "target_agent_id": str(target_agent_id),
            "new_deployment_name": new_deployment_name,
        },
    )
