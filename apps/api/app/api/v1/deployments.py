from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.v1.error_utils import raise_job_api_error
from app.db.session import get_db_session
from app.schemas.deployment import (
    DeploymentEventRead,
    DeploymentRead,
    RuntimeDeploymentJobResponse,
    RuntimeHelperRequest,
)
from app.schemas.gateway import GatewayRouteCreateRequest, GatewayRouteRead
from app.schemas.job import JobListItem
from app.services.deployments import (
    DEFAULT_DEPLOYMENTS_LIMIT,
    create_deployment_lifecycle_job,
    get_deployment,
    get_deployment_events,
    get_deployment_jobs,
    list_deployments,
)
from app.services.gateway_routes import create_gateway_route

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


@router.post(
    "/{deployment_id}/gateway-route",
    response_model=GatewayRouteRead,
    status_code=status.HTTP_201_CREATED,
)
def create_deployment_gateway_route_endpoint(
    deployment_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
    payload: GatewayRouteCreateRequest,
) -> GatewayRouteRead:
    try:
        route = create_gateway_route(
            db,
            deployment_id=deployment_id,
            route_slug=payload.route_slug,
        )
        return GatewayRouteRead.model_validate(route)
    except Exception as exc:
        raise_job_api_error(exc)


@router.post(
    "/{deployment_id}/refresh",
    response_model=RuntimeDeploymentJobResponse,
    status_code=status.HTTP_201_CREATED,
)
def refresh_deployment_endpoint(
    deployment_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
    payload: RuntimeHelperRequest | None = Body(default=None),
) -> RuntimeDeploymentJobResponse:
    del payload
    try:
        deployment, job = create_deployment_lifecycle_job(db, deployment_id, "refresh")
        return RuntimeDeploymentJobResponse(deployment=deployment, job=job)
    except Exception as exc:
        raise_job_api_error(exc)


@router.post(
    "/{deployment_id}/start",
    response_model=RuntimeDeploymentJobResponse,
    status_code=status.HTTP_201_CREATED,
)
def start_deployment_endpoint(
    deployment_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
    payload: RuntimeHelperRequest | None = Body(default=None),
) -> RuntimeDeploymentJobResponse:
    del payload
    try:
        deployment, job = create_deployment_lifecycle_job(db, deployment_id, "start")
        return RuntimeDeploymentJobResponse(deployment=deployment, job=job)
    except Exception as exc:
        raise_job_api_error(exc)


@router.post(
    "/{deployment_id}/stop",
    response_model=RuntimeDeploymentJobResponse,
    status_code=status.HTTP_201_CREATED,
)
def stop_deployment_endpoint(
    deployment_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
    payload: RuntimeHelperRequest | None = Body(default=None),
) -> RuntimeDeploymentJobResponse:
    del payload
    try:
        deployment, job = create_deployment_lifecycle_job(db, deployment_id, "stop")
        return RuntimeDeploymentJobResponse(deployment=deployment, job=job)
    except Exception as exc:
        raise_job_api_error(exc)


@router.post(
    "/{deployment_id}/restart",
    response_model=RuntimeDeploymentJobResponse,
    status_code=status.HTTP_201_CREATED,
)
def restart_deployment_endpoint(
    deployment_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
    payload: RuntimeHelperRequest | None = Body(default=None),
) -> RuntimeDeploymentJobResponse:
    del payload
    try:
        deployment, job = create_deployment_lifecycle_job(db, deployment_id, "restart")
        return RuntimeDeploymentJobResponse(deployment=deployment, job=job)
    except Exception as exc:
        raise_job_api_error(exc)


@router.post(
    "/{deployment_id}/remove",
    response_model=RuntimeDeploymentJobResponse,
    status_code=status.HTTP_201_CREATED,
)
def remove_deployment_endpoint(
    deployment_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
    payload: RuntimeHelperRequest | None = Body(default=None),
) -> RuntimeDeploymentJobResponse:
    del payload
    try:
        deployment, job = create_deployment_lifecycle_job(db, deployment_id, "remove")
        return RuntimeDeploymentJobResponse(deployment=deployment, job=job)
    except Exception as exc:
        raise_job_api_error(exc)
