from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Body, Depends, status
from sqlalchemy.orm import Session

from app.api.v1.error_utils import raise_job_api_error
from app.db.session import get_db_session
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
    agent_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
    payload: RuntimeHelperRequest | None = Body(default=None),
) -> RuntimeJobQueuedResponse:
    del payload
    try:
        return RuntimeJobQueuedResponse(job=queue_runtime_inspect_job(db, agent_id))
    except Exception as exc:
        raise_job_api_error(exc)


@router.post(
    "/agents/{agent_id}/smoke-app/deploy",
    response_model=RuntimeDeploymentJobResponse,
    status_code=status.HTTP_201_CREATED,
)
def queue_smoke_app_deploy_endpoint(
    agent_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
    payload: RuntimeHelperRequest | None = Body(default=None),
) -> RuntimeDeploymentJobResponse:
    del payload
    try:
        deployment, job = queue_smoke_app_deploy_job(db, agent_id)
        return RuntimeDeploymentJobResponse(deployment=deployment, job=job)
    except Exception as exc:
        raise_job_api_error(exc)


@router.post(
    "/agents/{agent_id}/smoke-app/list",
    response_model=RuntimeJobQueuedResponse,
    status_code=status.HTTP_201_CREATED,
)
def queue_smoke_app_list_endpoint(
    agent_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
    payload: RuntimeHelperRequest | None = Body(default=None),
) -> RuntimeJobQueuedResponse:
    del payload
    try:
        return RuntimeJobQueuedResponse(job=queue_smoke_app_list_job(db, agent_id))
    except Exception as exc:
        raise_job_api_error(exc)


@router.post(
    "/agents/{agent_id}/smoke-app/stop",
    response_model=RuntimeDeploymentJobResponse,
    status_code=status.HTTP_201_CREATED,
)
def queue_smoke_app_stop_endpoint(
    agent_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
    payload: RuntimeHelperRequest | None = Body(default=None),
) -> RuntimeDeploymentJobResponse:
    del payload
    try:
        deployment, job = queue_smoke_app_stop_job(db, agent_id)
        return RuntimeDeploymentJobResponse(deployment=deployment, job=job)
    except Exception as exc:
        raise_job_api_error(exc)


@router.post(
    "/agents/{agent_id}/smoke-app/remove",
    response_model=RuntimeDeploymentJobResponse,
    status_code=status.HTTP_201_CREATED,
)
def queue_smoke_app_remove_endpoint(
    agent_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
    payload: RuntimeHelperRequest | None = Body(default=None),
) -> RuntimeDeploymentJobResponse:
    del payload
    try:
        deployment, job = queue_smoke_app_remove_job(db, agent_id)
        return RuntimeDeploymentJobResponse(deployment=deployment, job=job)
    except Exception as exc:
        raise_job_api_error(exc)
