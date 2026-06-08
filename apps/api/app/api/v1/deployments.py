from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.api.audit import safe_record_request_audit_event
from app.api.request_context import get_correlation_id
from app.audit.contracts import (
    AUDIT_ACTOR_TYPE_USER,
    AUDIT_EVENT_DEPLOYMENT_LIFECYCLE_REQUESTED,
    AUDIT_EVENT_DEPLOYMENT_REMOVED,
    AUDIT_EVENT_GATEWAY_ROUTE_CREATED,
    AUDIT_OUTCOME_SUCCESS,
    AUDIT_RESOURCE_TYPE_DEPLOYMENT,
    AUDIT_RESOURCE_TYPE_GATEWAY_ROUTE,
)
from app.api.authorization import require_authenticated_user
from app.api.v1.error_utils import raise_job_api_error
from app.db.session import get_db_session
from app.models.user import User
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
    request: Request,
    deployment_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
    payload: GatewayRouteCreateRequest,
    current_user: Annotated[User, Depends(require_authenticated_user)],
) -> GatewayRouteRead:
    try:
        route = create_gateway_route(
            db,
            deployment_id=deployment_id,
            route_slug=payload.route_slug,
        )
        safe_record_request_audit_event(
            db,
            request,
            event_type=AUDIT_EVENT_GATEWAY_ROUTE_CREATED,
            actor_type=AUDIT_ACTOR_TYPE_USER,
            actor_id=str(current_user.id),
            actor_display=current_user.name,
            resource_type=AUDIT_RESOURCE_TYPE_GATEWAY_ROUTE,
            resource_id=str(route.id),
            outcome=AUDIT_OUTCOME_SUCCESS,
            message="Gateway route created for deployment.",
            metadata={
                "deployment_id": str(deployment_id),
                "route_slug": route.route_slug,
                "status": route.status,
            },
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
    request: Request,
    deployment_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
    current_user: Annotated[User, Depends(require_authenticated_user)],
    payload: RuntimeHelperRequest | None = Body(default=None),
) -> RuntimeDeploymentJobResponse:
    del payload
    try:
        deployment, job = create_deployment_lifecycle_job(
            db,
            deployment_id,
            "refresh",
            correlation_id=get_correlation_id(request),
        )
        _record_lifecycle_audit_event(
            db,
            request,
            current_user=current_user,
            deployment_id=deployment.id,
            deployment_name=deployment.name,
            job_id=job.id,
            job_type=job.type,
            action="refresh",
        )
        return RuntimeDeploymentJobResponse(deployment=deployment, job=job)
    except Exception as exc:
        raise_job_api_error(exc)


@router.post(
    "/{deployment_id}/start",
    response_model=RuntimeDeploymentJobResponse,
    status_code=status.HTTP_201_CREATED,
)
def start_deployment_endpoint(
    request: Request,
    deployment_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
    current_user: Annotated[User, Depends(require_authenticated_user)],
    payload: RuntimeHelperRequest | None = Body(default=None),
) -> RuntimeDeploymentJobResponse:
    del payload
    try:
        deployment, job = create_deployment_lifecycle_job(
            db,
            deployment_id,
            "start",
            correlation_id=get_correlation_id(request),
        )
        _record_lifecycle_audit_event(
            db,
            request,
            current_user=current_user,
            deployment_id=deployment.id,
            deployment_name=deployment.name,
            job_id=job.id,
            job_type=job.type,
            action="start",
        )
        return RuntimeDeploymentJobResponse(deployment=deployment, job=job)
    except Exception as exc:
        raise_job_api_error(exc)


@router.post(
    "/{deployment_id}/stop",
    response_model=RuntimeDeploymentJobResponse,
    status_code=status.HTTP_201_CREATED,
)
def stop_deployment_endpoint(
    request: Request,
    deployment_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
    current_user: Annotated[User, Depends(require_authenticated_user)],
    payload: RuntimeHelperRequest | None = Body(default=None),
) -> RuntimeDeploymentJobResponse:
    del payload
    try:
        deployment, job = create_deployment_lifecycle_job(
            db,
            deployment_id,
            "stop",
            correlation_id=get_correlation_id(request),
        )
        _record_lifecycle_audit_event(
            db,
            request,
            current_user=current_user,
            deployment_id=deployment.id,
            deployment_name=deployment.name,
            job_id=job.id,
            job_type=job.type,
            action="stop",
        )
        return RuntimeDeploymentJobResponse(deployment=deployment, job=job)
    except Exception as exc:
        raise_job_api_error(exc)


@router.post(
    "/{deployment_id}/restart",
    response_model=RuntimeDeploymentJobResponse,
    status_code=status.HTTP_201_CREATED,
)
def restart_deployment_endpoint(
    request: Request,
    deployment_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
    current_user: Annotated[User, Depends(require_authenticated_user)],
    payload: RuntimeHelperRequest | None = Body(default=None),
) -> RuntimeDeploymentJobResponse:
    del payload
    try:
        deployment, job = create_deployment_lifecycle_job(
            db,
            deployment_id,
            "restart",
            correlation_id=get_correlation_id(request),
        )
        _record_lifecycle_audit_event(
            db,
            request,
            current_user=current_user,
            deployment_id=deployment.id,
            deployment_name=deployment.name,
            job_id=job.id,
            job_type=job.type,
            action="restart",
        )
        return RuntimeDeploymentJobResponse(deployment=deployment, job=job)
    except Exception as exc:
        raise_job_api_error(exc)


@router.post(
    "/{deployment_id}/remove",
    response_model=RuntimeDeploymentJobResponse,
    status_code=status.HTTP_201_CREATED,
)
def remove_deployment_endpoint(
    request: Request,
    deployment_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
    current_user: Annotated[User, Depends(require_authenticated_user)],
    payload: RuntimeHelperRequest | None = Body(default=None),
) -> RuntimeDeploymentJobResponse:
    del payload
    try:
        deployment, job = create_deployment_lifecycle_job(
            db,
            deployment_id,
            "remove",
            correlation_id=get_correlation_id(request),
        )
        _record_lifecycle_audit_event(
            db,
            request,
            current_user=current_user,
            deployment_id=deployment.id,
            deployment_name=deployment.name,
            job_id=job.id,
            job_type=job.type,
            action="remove",
        )
        safe_record_request_audit_event(
            db,
            request,
            event_type=AUDIT_EVENT_DEPLOYMENT_REMOVED,
            actor_type=AUDIT_ACTOR_TYPE_USER,
            actor_id=str(current_user.id),
            actor_display=current_user.name,
            resource_type=AUDIT_RESOURCE_TYPE_DEPLOYMENT,
            resource_id=str(deployment.id),
            outcome=AUDIT_OUTCOME_SUCCESS,
            message="Deployment removal requested.",
            metadata={
                "deployment_name": deployment.name,
                "job_id": str(job.id),
                "job_type": job.type,
            },
        )
        return RuntimeDeploymentJobResponse(deployment=deployment, job=job)
    except Exception as exc:
        raise_job_api_error(exc)


def _record_lifecycle_audit_event(
    db: Session,
    request: Request,
    *,
    current_user: User,
    deployment_id: UUID,
    deployment_name: str,
    job_id: UUID,
    job_type: str,
    action: str,
) -> None:
    safe_record_request_audit_event(
        db,
        request,
        event_type=AUDIT_EVENT_DEPLOYMENT_LIFECYCLE_REQUESTED,
        actor_type=AUDIT_ACTOR_TYPE_USER,
        actor_id=str(current_user.id),
        actor_display=current_user.name,
        resource_type=AUDIT_RESOURCE_TYPE_DEPLOYMENT,
        resource_id=str(deployment_id),
        outcome=AUDIT_OUTCOME_SUCCESS,
        message="Deployment lifecycle action requested.",
        metadata={
            "deployment_name": deployment_name,
            "job_id": str(job_id),
            "job_type": job_type,
            "action": action,
        },
    )
