from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Body, Depends, Request, status
from sqlalchemy.orm import Session

from app.api.audit import safe_record_request_audit_event
from app.api.request_context import get_correlation_id
from app.audit.contracts import (
    AUDIT_ACTOR_TYPE_USER,
    AUDIT_EVENT_DEPLOYMENT_CREATED,
    AUDIT_EVENT_DEPLOYMENT_REMOVED,
    AUDIT_OUTCOME_SUCCESS,
    AUDIT_RESOURCE_TYPE_DEPLOYMENT,
)
from app.api.authorization import require_authenticated_user
from app.api.v1.error_utils import raise_job_api_error
from app.db.session import get_db_session
from app.models.user import User
from app.schemas.deployment import (
    RuntimeDeploymentJobResponse,
    RuntimeHelperRequest,
    RuntimeJobQueuedResponse,
)
from app.services.deployments import (
    queue_runtime_inspect_job,
    queue_smoke_app_deploy_job,
    queue_smoke_app_list_job,
    queue_smoke_app_remove_job,
    queue_smoke_app_stop_job,
)

router = APIRouter(prefix="/runtime", tags=["runtime"])


@router.post("/agents/{agent_id}/inspect", response_model=RuntimeJobQueuedResponse, status_code=status.HTTP_201_CREATED)
def queue_runtime_inspect_endpoint(
    request: Request,
    agent_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
    payload: RuntimeHelperRequest | None = Body(default=None),
) -> RuntimeJobQueuedResponse:
    del payload
    try:
        return RuntimeJobQueuedResponse(
            job=queue_runtime_inspect_job(
                db,
                agent_id,
                correlation_id=get_correlation_id(request),
            )
        )
    except Exception as exc:
        raise_job_api_error(exc)


@router.post(
    "/agents/{agent_id}/smoke-app/deploy",
    response_model=RuntimeDeploymentJobResponse,
    status_code=status.HTTP_201_CREATED,
)
def queue_smoke_app_deploy_endpoint(
    request: Request,
    agent_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
    current_user: Annotated[User, Depends(require_authenticated_user)],
    payload: RuntimeHelperRequest | None = Body(default=None),
) -> RuntimeDeploymentJobResponse:
    del payload
    try:
        deployment, job = queue_smoke_app_deploy_job(
            db,
            agent_id,
            correlation_id=get_correlation_id(request),
        )
        safe_record_request_audit_event(
            db,
            request,
            event_type=AUDIT_EVENT_DEPLOYMENT_CREATED,
            actor_type=AUDIT_ACTOR_TYPE_USER,
            actor_id=str(current_user.id),
            actor_display=current_user.name,
            resource_type=AUDIT_RESOURCE_TYPE_DEPLOYMENT,
            resource_id=str(deployment.id),
            outcome=AUDIT_OUTCOME_SUCCESS,
            message="Smoke deployment created.",
            metadata={"deployment_name": deployment.name, "job_id": str(job.id), "agent_id": str(agent_id)},
        )
        return RuntimeDeploymentJobResponse(deployment=deployment, job=job)
    except Exception as exc:
        raise_job_api_error(exc)


@router.post(
    "/agents/{agent_id}/smoke-app/list",
    response_model=RuntimeJobQueuedResponse,
    status_code=status.HTTP_201_CREATED,
)
def queue_smoke_app_list_endpoint(
    request: Request,
    agent_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
    payload: RuntimeHelperRequest | None = Body(default=None),
) -> RuntimeJobQueuedResponse:
    del payload
    try:
        return RuntimeJobQueuedResponse(
            job=queue_smoke_app_list_job(
                db,
                agent_id,
                correlation_id=get_correlation_id(request),
            )
        )
    except Exception as exc:
        raise_job_api_error(exc)


@router.post(
    "/agents/{agent_id}/smoke-app/stop",
    response_model=RuntimeDeploymentJobResponse,
    status_code=status.HTTP_201_CREATED,
)
def queue_smoke_app_stop_endpoint(
    request: Request,
    agent_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
    payload: RuntimeHelperRequest | None = Body(default=None),
) -> RuntimeDeploymentJobResponse:
    del payload
    try:
        deployment, job = queue_smoke_app_stop_job(
            db,
            agent_id,
            correlation_id=get_correlation_id(request),
        )
        return RuntimeDeploymentJobResponse(deployment=deployment, job=job)
    except Exception as exc:
        raise_job_api_error(exc)


@router.post(
    "/agents/{agent_id}/smoke-app/remove",
    response_model=RuntimeDeploymentJobResponse,
    status_code=status.HTTP_201_CREATED,
)
def queue_smoke_app_remove_endpoint(
    request: Request,
    agent_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
    current_user: Annotated[User, Depends(require_authenticated_user)],
    payload: RuntimeHelperRequest | None = Body(default=None),
) -> RuntimeDeploymentJobResponse:
    del payload
    try:
        deployment, job = queue_smoke_app_remove_job(
            db,
            agent_id,
            correlation_id=get_correlation_id(request),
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
            message="Smoke deployment removal requested.",
            metadata={"deployment_name": deployment.name, "job_id": str(job.id), "agent_id": str(agent_id)},
        )
        return RuntimeDeploymentJobResponse(deployment=deployment, job=job)
    except Exception as exc:
        raise_job_api_error(exc)
