from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.audit import safe_record_request_audit_event
from app.api.request_context import get_correlation_id
from app.audit.contracts import (
    AUDIT_ACTOR_TYPE_USER,
    AUDIT_EVENT_DEPLOYMENT_CREATED,
    AUDIT_OUTCOME_SUCCESS,
    AUDIT_RESOURCE_TYPE_DEPLOYMENT,
)
from app.api.authorization import require_authenticated_user
from app.api.v1.error_utils import raise_job_api_error
from app.db.session import get_db_session
from app.models.user import User
from app.schemas.app_template import (
    AppTemplateDeployRequest,
    AppTemplateDeployResponse,
    AppTemplateListItemRead,
    AppTemplateRead,
)
from app.services.app_templates import (
    create_template_deployment_job,
    get_app_template,
    list_app_templates,
)

router = APIRouter(prefix="/app-templates", tags=["app-templates"])


@router.get("", response_model=list[AppTemplateListItemRead])
def list_app_templates_endpoint() -> list[AppTemplateListItemRead]:
    return list_app_templates()


@router.get("/{template_id}", response_model=AppTemplateRead)
def get_app_template_endpoint(template_id: str) -> AppTemplateRead:
    template = get_app_template(template_id)
    if template is None:
        raise HTTPException(status_code=404, detail="App template not found.")
    return template


@router.post(
    "/{template_id}/deploy",
    response_model=AppTemplateDeployResponse,
    status_code=status.HTTP_201_CREATED,
)
def deploy_app_template_endpoint(
    request: Request,
    template_id: str,
    payload: AppTemplateDeployRequest,
    db: Annotated[Session, Depends(get_db_session)],
    current_user: Annotated[User, Depends(require_authenticated_user)],
) -> AppTemplateDeployResponse:
    try:
        deployment, job = create_template_deployment_job(
            db,
            template_id=template_id,
            agent_id=payload.agent_id,
            deployment_name=payload.deployment_name,
            parameters=payload.parameters,
            secrets={
                name: reference.model_dump(mode="json")
                for name, reference in payload.secrets.items()
            },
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
            message="Template deployment created.",
            metadata={
                "template_id": template_id,
                "deployment_name": deployment.name,
                "job_id": str(job.id),
                "agent_id": str(deployment.agent_id),
            },
        )
        return AppTemplateDeployResponse(deployment=deployment, job=job)
    except Exception as exc:
        raise_job_api_error(exc)
