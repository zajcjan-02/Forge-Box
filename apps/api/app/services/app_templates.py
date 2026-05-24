from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.agent import Agent
from app.models.deployment import Deployment
from app.schemas.app_template import AppTemplateListItemRead, AppTemplateRead
from app.services.agents import AgentNotFoundError
from app.services.app_template_exceptions import (
    AppTemplateNotFoundError,
    AppTemplateValidationError,
)
from app.services.deployment_constants import (
    DEPLOYMENT_EVENT_TYPE_CREATED,
    DEPLOYMENT_EVENT_TYPE_JOB_CREATED,
    DEPLOYMENT_RUNTIME_DOCKER_COMPOSE,
    DEPLOYMENT_STATUS_PENDING,
    DEPLOYMENT_STATUS_REMOVED,
)
from app.services.deployment_exceptions import DeploymentConflictError
from app.services.deployment_rules import sanitize_deployment_metadata
from app.services.deployments import add_deployment_event, get_deployment
from app.services.job_constants import JOB_TYPE_RUNTIME_COMPOSE_DEPLOY_TEMPLATE
from app.services.jobs import create_job
from app.templates.registry import get_app_template as get_registered_app_template
from app.templates.registry import list_app_templates as list_registered_app_templates
from app.templates.rules import validate_template_deployment_name


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _get_agent_with_node(db: Session, agent_id: UUID) -> Agent:
    agent = db.scalar(
        select(Agent)
        .options(selectinload(Agent.node))
        .where(Agent.id == agent_id)
    )
    if agent is None:
        raise AgentNotFoundError("Agent not found.")
    return agent


def list_app_templates() -> list[AppTemplateListItemRead]:
    return list_registered_app_templates()


def get_app_template(template_id: str) -> AppTemplateRead | None:
    return get_registered_app_template(template_id)


def validate_template_deploy_request(
    db: Session,
    template_id: str,
    agent_id: UUID,
    deployment_name: str,
) -> AppTemplateRead:
    template = get_registered_app_template(template_id)
    if template is None:
        raise AppTemplateNotFoundError("App template not found.")

    if not template.is_deployable:
        raise AppTemplateValidationError("App template is not deployable.")

    try:
        validate_template_deployment_name(deployment_name)
    except ValueError as exc:
        raise AppTemplateValidationError(str(exc)) from exc

    agent = _get_agent_with_node(db, agent_id)
    duplicate = db.scalar(
        select(Deployment.id).where(
            Deployment.agent_id == agent.id,
            Deployment.node_id == agent.node_id,
            Deployment.name == deployment_name,
            Deployment.status != DEPLOYMENT_STATUS_REMOVED,
        )
    )
    if duplicate is not None:
        raise DeploymentConflictError(
            "A non-removed deployment with this name already exists for the target agent."
        )

    if template.runtime != DEPLOYMENT_RUNTIME_DOCKER_COMPOSE:
        raise AppTemplateValidationError("Only docker_compose templates are supported in Stage 7.")

    return template


def create_template_deployment_job(
    db: Session,
    *,
    template_id: str,
    agent_id: UUID,
    deployment_name: str,
):
    template = validate_template_deploy_request(db, template_id, agent_id, deployment_name)
    agent = _get_agent_with_node(db, agent_id)
    now = _utc_now()
    deployment = Deployment(
        node_id=agent.node_id,
        agent_id=agent.id,
        name=deployment_name,
        runtime=template.runtime,
        status=DEPLOYMENT_STATUS_PENDING,
        runtime_deployment_id=deployment_name,
        working_directory=None,
        metadata_json=sanitize_deployment_metadata(
            {
                "template_id": template.id,
                "template_name": template.name,
                "template_version": template.version,
                "default_ports": [port.model_dump(mode="json") for port in template.default_ports],
            }
        ),
        created_at=now,
        updated_at=now,
        last_seen_at=None,
        removed_at=None,
    )
    db.add(deployment)
    db.flush()
    add_deployment_event(
        db,
        deployment.id,
        "info",
        DEPLOYMENT_EVENT_TYPE_CREATED,
        "Template deployment record created",
        metadata={"status": DEPLOYMENT_STATUS_PENDING, "template_id": template.id},
        created_at=now,
    )

    payload = {
        "template_id": template.id,
        "deployment_name": deployment_name,
        "deployment_id": str(deployment.id),
    }
    job = create_job(
        db,
        agent_id=agent.id,
        job_type=JOB_TYPE_RUNTIME_COMPOSE_DEPLOY_TEMPLATE,
        payload=payload,
        deployment_id=deployment.id,
    )
    add_deployment_event(
        db,
        deployment.id,
        "info",
        DEPLOYMENT_EVENT_TYPE_JOB_CREATED,
        f"Queued template deployment job {job.type}",
        metadata={
            "job_id": str(job.id),
            "job_type": job.type,
            "job_status": job.status,
            "template_id": template.id,
        },
    )
    db.commit()

    created_deployment = get_deployment(db, deployment.id)
    if created_deployment is None:
        raise AppTemplateNotFoundError("Deployment was created but could not be reloaded.")

    return created_deployment, job
