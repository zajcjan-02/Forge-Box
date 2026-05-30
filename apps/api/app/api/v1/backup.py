from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.v1.error_utils import raise_job_api_error
from app.db.session import get_db_session
from app.schemas.backup import (
    BackupEventRead,
    BackupPolicyCreateRequest,
    BackupPolicyRead,
    BackupPolicyUpdateRequest,
    BackupRunCreateRequest,
    BackupRunJobResponse,
    BackupRunRead,
)
from app.services.backups import (
    DEFAULT_BACKUP_POLICIES_LIMIT,
    DEFAULT_BACKUP_RUNS_LIMIT,
    create_backup_policy,
    create_backup_verification_job,
    create_manual_backup_run,
    get_backup_policy,
    get_backup_run,
    get_backup_run_events,
    list_backup_policies,
    list_backup_runs,
    update_backup_policy,
)

router = APIRouter(tags=["backups"])


@router.get("/backup-policies", response_model=list[BackupPolicyRead])
def list_backup_policies_endpoint(
    db: Annotated[Session, Depends(get_db_session)],
    deployment_id: UUID | None = None,
    agent_id: UUID | None = None,
    enabled: bool | None = None,
    limit: Annotated[int, Query(ge=1)] = DEFAULT_BACKUP_POLICIES_LIMIT,
) -> list[BackupPolicyRead]:
    try:
        return list_backup_policies(
            db,
            deployment_id=deployment_id,
            agent_id=agent_id,
            enabled=enabled,
            limit=limit,
        )
    except Exception as exc:
        raise_job_api_error(exc)


@router.post("/backup-policies", response_model=BackupPolicyRead, status_code=status.HTTP_201_CREATED)
def create_backup_policy_endpoint(
    payload: BackupPolicyCreateRequest,
    db: Annotated[Session, Depends(get_db_session)],
) -> BackupPolicyRead:
    try:
        return create_backup_policy(
            db,
            deployment_id=payload.deployment_id,
            name=payload.name,
            target_type=payload.target_type,
            scopes=payload.scopes,
            target_config=payload.target_config,
        )
    except Exception as exc:
        raise_job_api_error(exc)


@router.get("/backup-policies/{policy_id}", response_model=BackupPolicyRead)
def get_backup_policy_endpoint(
    policy_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
) -> BackupPolicyRead:
    policy = get_backup_policy(db, policy_id)
    if policy is None:
        raise HTTPException(status_code=404, detail="Backup policy not found.")
    return BackupPolicyRead.model_validate(policy)


@router.patch("/backup-policies/{policy_id}", response_model=BackupPolicyRead)
def update_backup_policy_endpoint(
    policy_id: UUID,
    payload: BackupPolicyUpdateRequest,
    db: Annotated[Session, Depends(get_db_session)],
) -> BackupPolicyRead:
    try:
        return update_backup_policy(db, policy_id=policy_id, enabled=payload.enabled)
    except Exception as exc:
        raise_job_api_error(exc)


@router.post(
    "/backup-policies/{policy_id}/runs",
    response_model=BackupRunJobResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_backup_run_endpoint(
    policy_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
    payload: BackupRunCreateRequest | None = Body(default=None),
) -> BackupRunJobResponse:
    del payload
    try:
        backup_run, job = create_manual_backup_run(db, policy_id=policy_id)
        return BackupRunJobResponse(
            backup_run=BackupRunRead.model_validate(backup_run),
            job=job,
        )
    except Exception as exc:
        raise_job_api_error(exc)


@router.get("/backup-runs", response_model=list[BackupRunRead])
def list_backup_runs_endpoint(
    db: Annotated[Session, Depends(get_db_session)],
    policy_id: UUID | None = None,
    deployment_id: UUID | None = None,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1)] = DEFAULT_BACKUP_RUNS_LIMIT,
) -> list[BackupRunRead]:
    try:
        return list_backup_runs(
            db,
            policy_id=policy_id,
            deployment_id=deployment_id,
            status=status_filter,
            limit=limit,
        )
    except Exception as exc:
        raise_job_api_error(exc)


@router.get("/backup-runs/{run_id}", response_model=BackupRunRead)
def get_backup_run_endpoint(
    run_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
) -> BackupRunRead:
    run = get_backup_run(db, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Backup run not found.")
    return BackupRunRead.model_validate(run)


@router.get("/backup-runs/{run_id}/events", response_model=list[BackupEventRead])
def get_backup_run_events_endpoint(
    run_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
) -> list[BackupEventRead]:
    try:
        return get_backup_run_events(db, run_id)
    except Exception as exc:
        raise_job_api_error(exc)


@router.post(
    "/backup-runs/{run_id}/verify",
    response_model=BackupRunJobResponse,
    status_code=status.HTTP_201_CREATED,
)
def verify_backup_run_endpoint(
    run_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
    payload: BackupRunCreateRequest | None = Body(default=None),
) -> BackupRunJobResponse:
    del payload
    try:
        backup_run, job = create_backup_verification_job(db, run_id=run_id)
        return BackupRunJobResponse(
            backup_run=BackupRunRead.model_validate(backup_run),
            job=job,
        )
    except Exception as exc:
        raise_job_api_error(exc)
