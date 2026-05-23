from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.v1.error_utils import raise_job_api_error
from app.db.session import get_db_session
from app.schemas.deployment import DeploymentEventRead, DeploymentRead
from app.schemas.job import JobListItem
from app.services.deployments import (
    DEFAULT_DEPLOYMENTS_LIMIT,
    get_deployment,
    get_deployment_events,
    get_deployment_jobs,
    list_deployments,
)

router = APIRouter(prefix="/deployments", tags=["deployments"])


@router.get("", response_model=list[DeploymentRead])
def list_deployments_endpoint(
    db: Annotated[Session, Depends(get_db_session)],
    agent_id: UUID | None = None,
    node_id: UUID | None = None,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1)] = DEFAULT_DEPLOYMENTS_LIMIT,
) -> list[DeploymentRead]:
    try:
        return list_deployments(
            db,
            agent_id=agent_id,
            node_id=node_id,
            status=status_filter,
            limit=limit,
        )
    except Exception as exc:
        raise_job_api_error(exc)


@router.get("/{deployment_id}", response_model=DeploymentRead)
def get_deployment_endpoint(
    deployment_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
) -> DeploymentRead:
    deployment = get_deployment(db, deployment_id)
    if deployment is None:
        raise HTTPException(status_code=404, detail="Deployment not found.")
    return deployment


@router.get("/{deployment_id}/events", response_model=list[DeploymentEventRead])
def get_deployment_events_endpoint(
    deployment_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
) -> list[DeploymentEventRead]:
    try:
        return get_deployment_events(db, deployment_id)
    except Exception as exc:
        raise_job_api_error(exc)


@router.get("/{deployment_id}/jobs", response_model=list[JobListItem])
def get_deployment_jobs_endpoint(
    deployment_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
) -> list[JobListItem]:
    try:
        return get_deployment_jobs(db, deployment_id)
    except Exception as exc:
        raise_job_api_error(exc)
