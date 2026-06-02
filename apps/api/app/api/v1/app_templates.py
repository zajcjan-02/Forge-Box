from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.v1.error_utils import raise_job_api_error
from app.db.session import get_db_session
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
    template_id: str,
    payload: AppTemplateDeployRequest,
    db: Annotated[Session, Depends(get_db_session)],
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
        )
        return AppTemplateDeployResponse(deployment=deployment, job=job)
    except Exception as exc:
        raise_job_api_error(exc)
