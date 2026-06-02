from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.v1.error_utils import raise_job_api_error
from app.db.session import get_db_session
from app.schemas.app_template import (
    AgentTemplateDeploymentExecutionContextRead,
    AgentTemplateDeploymentExecutionContextRequest,
)
from app.services.app_templates import get_agent_template_deployment_execution_context

router = APIRouter(prefix="/agents/deployments", tags=["agent-deployments"])


@router.post("/{deployment_id}/execution-context", response_model=AgentTemplateDeploymentExecutionContextRead)
def get_template_deployment_execution_context_endpoint(
    deployment_id: UUID,
    payload: AgentTemplateDeploymentExecutionContextRequest,
    db: Annotated[Session, Depends(get_db_session)],
) -> AgentTemplateDeploymentExecutionContextRead:
    try:
        return AgentTemplateDeploymentExecutionContextRead.model_validate(
            get_agent_template_deployment_execution_context(
                db,
                agent_id=payload.agent_id,
                agent_token=payload.agent_token,
                deployment_id=deployment_id,
                job_id=payload.job_id,
            )
        )
    except Exception as exc:
        raise_job_api_error(exc)
