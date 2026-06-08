from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.agent import Agent
from app.models.deployment import Deployment
from app.models.job import Job
from app.schemas.app_template import AppTemplateListItemRead, AppTemplateRead
from app.services.agents import AgentNotFoundError, authenticate_agent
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
from app.services.deployment_exceptions import DeploymentConflictError, DeploymentNotFoundError
from app.services.deployment_rules import sanitize_deployment_metadata
from app.services.deployments import add_deployment_event, get_deployment
from app.services.job_exceptions import JobAccessError, JobNotFoundError
from app.services.job_constants import JOB_TYPE_RUNTIME_COMPOSE_DEPLOY_TEMPLATE
from app.services.jobs import create_job
from app.services.secrets import get_secret, get_secret_plaintext_for_internal_use
from app.templates.contracts import (
    validate_template_runtime_parameter_values,
    validate_template_runtime_secret_references,
)
from app.templates.registry import get_app_template as get_registered_app_template
from app.templates.registry import list_app_templates as list_registered_app_templates
from app.templates.rules import validate_template_deployment_name

TEMPLATE_BINDINGS_METADATA_KEY = "template_bindings"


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
    parameters: dict[str, Any] | None = None,
    secrets: dict[str, Any] | None = None,
) -> tuple[AppTemplateRead, dict[str, Any], dict[str, dict[str, str]]]:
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
        raise AppTemplateValidationError("Only docker_compose templates are supported in Stage 14C.")

    try:
        validated_parameters = validate_template_runtime_parameter_values(
            template.parameters,
            parameters,
        )
        validated_secrets = _validate_template_secret_references(
            db,
            template=template,
            secrets=secrets,
        )
    except ValueError as exc:
        raise AppTemplateValidationError(str(exc)) from exc

    return template, validated_parameters, validated_secrets


def create_template_deployment_job(
    db: Session,
    *,
    template_id: str,
    agent_id: UUID,
    deployment_name: str,
    parameters: dict[str, Any] | None = None,
    secrets: dict[str, Any] | None = None,
    correlation_id: str | None = None,
):
    template, validated_parameters, validated_secrets = validate_template_deploy_request(
        db,
        template_id,
        agent_id,
        deployment_name,
        parameters,
        secrets,
    )
    agent = _get_agent_with_node(db, agent_id)
    now = _utc_now()
    public_metadata = sanitize_deployment_metadata(
        {
            "template_id": template.id,
            "template_name": template.name,
            "template_version": template.version,
            "default_ports": [port.model_dump(mode="json") for port in template.default_ports],
        }
    )
    deployment = Deployment(
        node_id=agent.node_id,
        agent_id=agent.id,
        name=deployment_name,
        runtime=template.runtime,
        status=DEPLOYMENT_STATUS_PENDING,
        runtime_deployment_id=deployment_name,
        working_directory=None,
        metadata_json={
            **public_metadata,
            TEMPLATE_BINDINGS_METADATA_KEY: {
                "parameters": validated_parameters,
                "secret_refs": validated_secrets,
            },
        },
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
        correlation_id=correlation_id,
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


def get_agent_template_deployment_execution_context(
    db: Session,
    *,
    agent_id: UUID,
    agent_token: str,
    deployment_id: UUID,
    job_id: UUID,
) -> dict[str, object]:
    authenticate_agent(db, agent_id=agent_id, agent_token=agent_token)
    deployment = get_deployment(db, deployment_id)
    if deployment is None:
        raise DeploymentNotFoundError("Deployment not found.")
    if deployment.agent_id != agent_id:
        raise JobAccessError("Deployment does not belong to the authenticated agent.")

    job = db.scalar(select(Job).where(Job.id == job_id))
    if job is None:
        raise JobNotFoundError("Job not found.")
    if job.agent_id != agent_id:
        raise JobAccessError("Job does not belong to the authenticated agent.")
    if job.deployment_id != deployment.id:
        raise AppTemplateValidationError("Linked deployment job must match the deployment.")
    if job.type != JOB_TYPE_RUNTIME_COMPOSE_DEPLOY_TEMPLATE:
        raise AppTemplateValidationError("Linked job must be a template deployment job.")

    payload = job.payload_json if isinstance(job.payload_json, dict) else {}
    template_id = _get_deployment_template_id(deployment)
    if template_id is None:
        raise AppTemplateValidationError("Template deployment metadata is missing template_id.")
    if str(payload.get("template_id", "")).strip() != template_id:
        raise AppTemplateValidationError("template_id must match the linked deployment job.")
    if str(payload.get("deployment_name", "")).strip() != deployment.name:
        raise AppTemplateValidationError("deployment_name must match the linked deployment job.")

    template = get_registered_app_template(template_id)
    if template is None:
        raise AppTemplateNotFoundError("App template not found.")

    parameter_bindings, secret_ref_bindings = _get_template_bindings(deployment)
    try:
        resolved_parameters = validate_template_runtime_parameter_values(
            template.parameters,
            parameter_bindings,
        )
        resolved_secret_refs = validate_template_runtime_secret_references(
            template.secrets,
            secret_ref_bindings,
        )
    except ValueError as exc:
        raise AppTemplateValidationError(str(exc)) from exc

    plaintext_secrets: dict[str, str] = {}
    now = _utc_now()
    for name, reference in resolved_secret_refs.items():
        raw_secret_id = reference.get("secret_id")
        if not isinstance(raw_secret_id, str) or not raw_secret_id.strip():
            raise AppTemplateValidationError(
                f"Runtime secret reference '{name}' must include a valid secret_id."
            )
        try:
            secret_id = UUID(raw_secret_id)
        except ValueError as exc:
            raise AppTemplateValidationError(
                f"Runtime secret reference '{name}' must include a valid secret_id."
            ) from exc

        plaintext_secrets[name] = get_secret_plaintext_for_internal_use(db, secret_id)
        secret = get_secret(db, secret_id)
        if secret is None:
            raise AppTemplateValidationError(
                f"Runtime secret reference '{name}' must refer to an existing secret."
            )
        secret.last_used_at = now
        secret.updated_at = now

    if plaintext_secrets:
        db.commit()

    return {
        "job_id": job.id,
        "deployment_id": deployment.id,
        "template_id": template.id,
        "deployment_name": deployment.name,
        "runtime_deployment_id": deployment.runtime_deployment_id or deployment.name,
        "parameters": resolved_parameters,
        "secrets": plaintext_secrets,
        "secret_refs": resolved_secret_refs,
    }


def _validate_template_secret_references(
    db: Session,
    *,
    template: AppTemplateRead,
    secrets: dict[str, Any] | None,
) -> dict[str, dict[str, str]]:
    try:
        normalized = validate_template_runtime_secret_references(
            template.secrets,
            secrets,
        )
    except ValueError as exc:
        raise AppTemplateValidationError(str(exc)) from exc

    validated: dict[str, dict[str, str]] = {}
    for name, reference in normalized.items():
        raw_secret_id = reference.get("secret_id")
        try:
            secret_id = raw_secret_id if isinstance(raw_secret_id, UUID) else UUID(str(raw_secret_id))
        except (TypeError, ValueError) as exc:
            raise AppTemplateValidationError(
                f"Runtime secret reference '{name}' must include a valid secret_id."
            ) from exc
        secret = get_secret(db, secret_id)
        if secret is None:
            raise AppTemplateValidationError(
                f"Runtime secret reference '{name}' must refer to an existing secret."
            )
        validated[name] = {"secret_id": str(secret.id)}
    return validated


def _get_deployment_template_id(deployment: Deployment) -> str | None:
    metadata = deployment.metadata_json if isinstance(deployment.metadata_json, dict) else {}
    template_id = metadata.get("template_id")
    if isinstance(template_id, str) and template_id.strip():
        return template_id
    return None


def _get_template_bindings(deployment: Deployment) -> tuple[dict[str, Any], dict[str, Any]]:
    metadata = deployment.metadata_json if isinstance(deployment.metadata_json, dict) else {}
    bindings = metadata.get(TEMPLATE_BINDINGS_METADATA_KEY)
    if not isinstance(bindings, dict):
        return {}, {}

    parameters = bindings.get("parameters")
    secret_refs = bindings.get("secret_refs")
    return (
        parameters if isinstance(parameters, dict) else {},
        secret_refs if isinstance(secret_refs, dict) else {},
    )
