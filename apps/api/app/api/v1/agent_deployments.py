from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.audit import safe_record_request_audit_event
from app.audit.contracts import (
    AUDIT_ACTOR_TYPE_AGENT,
    AUDIT_EVENT_SECRET_USED_FOR_DEPLOYMENT,
    AUDIT_OUTCOME_SUCCESS,
    AUDIT_RESOURCE_TYPE_SECRET,
)
from app.api.v1.error_utils import raise_job_api_error
from app.db.session import get_db_session
from app.schemas.app_template import (
    AgentTemplateDeploymentExecutionContextRead,
    AgentTemplateDeploymentExecutionContextRequest,
)
from app.schemas.health import AgentDeploymentHealthTargetsResponse
from app.schemas.job import AgentAuthRequest
from app.services.deployments import get_deployment
from app.services.app_templates import get_agent_template_deployment_execution_context
from app.services.health_service import list_agent_deployment_health_targets

router = APIRouter(prefix="/agents/deployments", tags=["agent-deployments"])


@router.post("/health-targets", response_model=AgentDeploymentHealthTargetsResponse)
def list_agent_deployment_health_targets_endpoint(
    payload: AgentAuthRequest,
    db: Annotated[Session, Depends(get_db_session)],
) -> AgentDeploymentHealthTargetsResponse:
    try:
        return AgentDeploymentHealthTargetsResponse(
            targets=list_agent_deployment_health_targets(
                db,
                agent_id=payload.agent_id,
                agent_token=payload.agent_token,
            )
        )
    except Exception as exc:
        raise_job_api_error(exc)


@router.post("/{deployment_id}/execution-context", response_model=AgentTemplateDeploymentExecutionContextRead)
def get_template_deployment_execution_context_endpoint(
    request: Request,
    deployment_id: UUID,
    payload: AgentTemplateDeploymentExecutionContextRequest,
    db: Annotated[Session, Depends(get_db_session)],
) -> AgentTemplateDeploymentExecutionContextRead:
    try:
        context = get_agent_template_deployment_execution_context(
            db,
            agent_id=payload.agent_id,
            agent_token=payload.agent_token,
            deployment_id=deployment_id,
            job_id=payload.job_id,
        )
        deployment = get_deployment(db, deployment_id)
        deployment_name = deployment.name if deployment is not None else str(deployment_id)
        for secret_name, reference in context.get("secret_refs", {}).items():
            secret_id = reference.get("secret_id") if isinstance(reference, dict) else None
            if not isinstance(secret_id, str) or not secret_id.strip():
                continue
            safe_record_request_audit_event(
                db,
                request,
                event_type=AUDIT_EVENT_SECRET_USED_FOR_DEPLOYMENT,
                actor_type=AUDIT_ACTOR_TYPE_AGENT,
                actor_id=str(payload.agent_id),
                actor_display=None,
                resource_type=AUDIT_RESOURCE_TYPE_SECRET,
                resource_id=secret_id,
                outcome=AUDIT_OUTCOME_SUCCESS,
                message="Stored secret used for deployment execution context.",
                metadata={
                    "deployment_id": str(deployment_id),
                    "deployment_name": deployment_name,
                    "job_id": str(payload.job_id),
                    "template_id": context.get("template_id"),
                    "secret_name": secret_name,
                },
            )
        return AgentTemplateDeploymentExecutionContextRead.model_validate(context)
    except Exception as exc:
        raise_job_api_error(exc)
