from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.agent import Agent
from app.models.deployment import Deployment
from app.models.deployment_event import DeploymentEvent
from app.models.job import Job
from app.services.agents import AgentNotFoundError
from app.services.deployment_constants import (
    DEFAULT_DEPLOYMENTS_LIMIT,
    DEPLOYMENT_EVENT_TYPE_CREATED,
    DEPLOYMENT_EVENT_TYPE_JOB_CREATED,
    DEPLOYMENT_EVENT_TYPE_RUNTIME_REPORTED,
    DEPLOYMENT_EVENT_TYPE_STATUS_CHANGED,
    DEPLOYMENT_RUNTIME_DOCKER_COMPOSE,
    DEPLOYMENT_STATUS_DEPLOYING,
    DEPLOYMENT_STATUS_FAILED,
    DEPLOYMENT_STATUS_PENDING,
    DEPLOYMENT_STATUS_REMOVED,
    DEPLOYMENT_STATUS_REMOVING,
    DEPLOYMENT_STATUS_RUNNING,
    DEPLOYMENT_STATUS_STOPPED,
    DEPLOYMENT_STATUS_UNKNOWN,
    SMOKE_DEPLOYMENT_NAME,
    SMOKE_DEPLOYMENT_RUNTIME_DEPLOYMENT_ID,
)
from app.services.deployment_exceptions import (
    DeploymentConflictError,
    DeploymentNotFoundError,
    DeploymentValidationError,
)
from app.services.deployment_rules import (
    normalize_deployments_limit,
    sanitize_deployment_metadata,
    validate_deployment_event_level,
    validate_deployment_event_type,
    validate_deployment_runtime,
    validate_deployment_status,
)
from app.services.job_constants import (
    JOB_STATUS_SUCCEEDED,
    JOB_TYPE_RUNTIME_CAPABILITIES_INSPECT,
    JOB_TYPE_RUNTIME_COMPOSE_DEPLOY_SMOKE_APP,
    JOB_TYPE_RUNTIME_COMPOSE_DEPLOY_TEMPLATE,
    JOB_TYPE_RUNTIME_COMPOSE_LIST_DEPLOYMENTS,
    JOB_TYPE_RUNTIME_COMPOSE_REMOVE_SMOKE_APP,
    JOB_TYPE_RUNTIME_COMPOSE_STOP_SMOKE_APP,
)
from app.services.job_rules import sanitize_job_text
from app.services.jobs import create_job

ACTIVE_SMOKE_DEPLOYMENT_STATUSES = {
    DEPLOYMENT_STATUS_PENDING,
    DEPLOYMENT_STATUS_DEPLOYING,
    DEPLOYMENT_STATUS_RUNNING,
    DEPLOYMENT_STATUS_FAILED,
    DEPLOYMENT_STATUS_UNKNOWN,
}
REMOVABLE_SMOKE_DEPLOYMENT_STATUSES = ACTIVE_SMOKE_DEPLOYMENT_STATUSES | {DEPLOYMENT_STATUS_STOPPED}


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _base_deployment_query():
    return select(Deployment).options(
        selectinload(Deployment.agent),
        selectinload(Deployment.node),
    )


def _get_agent_with_node(db: Session, agent_id: UUID) -> Agent:
    agent = db.scalar(
        select(Agent)
        .options(selectinload(Agent.node))
        .where(Agent.id == agent_id)
    )
    if agent is None:
        raise AgentNotFoundError("Agent not found.")
    return agent


def _get_deployment_or_raise(db: Session, deployment_id: UUID) -> Deployment:
    deployment = db.scalar(_base_deployment_query().where(Deployment.id == deployment_id))
    if deployment is None:
        raise DeploymentNotFoundError("Deployment not found.")
    return deployment


def _get_smoke_deployment_for_agent(
    db: Session,
    agent_id: UUID,
    *,
    allowed_statuses: set[str] | None = None,
    include_removed: bool = False,
) -> Deployment | None:
    agent = _get_agent_with_node(db, agent_id)
    query = _base_deployment_query().where(
        Deployment.agent_id == agent.id,
        Deployment.node_id == agent.node_id,
        Deployment.name == SMOKE_DEPLOYMENT_NAME,
    )
    if not include_removed:
        query = query.where(Deployment.status != DEPLOYMENT_STATUS_REMOVED)
    if allowed_statuses is not None:
        query = query.where(Deployment.status.in_(allowed_statuses))

    return db.scalar(query.order_by(Deployment.created_at.desc(), Deployment.updated_at.desc()).limit(1))


def create_pending_smoke_deployment(db: Session, agent_id: UUID) -> Deployment:
    agent = _get_agent_with_node(db, agent_id)
    existing = _get_smoke_deployment_for_agent(db, agent_id, include_removed=False)
    if existing is not None:
        raise DeploymentConflictError("A non-removed smoke deployment already exists for this agent.")

    now = _utc_now()
    deployment = Deployment(
        node_id=agent.node_id,
        agent_id=agent.id,
        name=SMOKE_DEPLOYMENT_NAME,
        runtime=DEPLOYMENT_RUNTIME_DOCKER_COMPOSE,
        status=DEPLOYMENT_STATUS_PENDING,
        runtime_deployment_id=SMOKE_DEPLOYMENT_RUNTIME_DEPLOYMENT_ID,
        working_directory=None,
        metadata_json={},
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
        "Smoke deployment record created",
        metadata={"status": DEPLOYMENT_STATUS_PENDING},
        created_at=now,
    )
    db.commit()
    return _get_deployment_or_raise(db, deployment.id)


def list_deployments(
    db: Session,
    *,
    agent_id: UUID | None = None,
    node_id: UUID | None = None,
    status: str | None = None,
    limit: int = DEFAULT_DEPLOYMENTS_LIMIT,
) -> list[Deployment]:
    query = _base_deployment_query()
    if agent_id is not None:
        query = query.where(Deployment.agent_id == agent_id)
    if node_id is not None:
        query = query.where(Deployment.node_id == node_id)
    if status is not None:
        validate_deployment_status(status)
        query = query.where(Deployment.status == status)

    query = query.order_by(Deployment.created_at.desc(), Deployment.updated_at.desc()).limit(
        normalize_deployments_limit(limit)
    )
    return list(db.scalars(query).all())


def get_deployment(db: Session, deployment_id: UUID) -> Deployment | None:
    return db.scalar(_base_deployment_query().where(Deployment.id == deployment_id))


def get_deployment_events(db: Session, deployment_id: UUID) -> list[DeploymentEvent]:
    _get_deployment_or_raise(db, deployment_id)
    return list(
        db.scalars(
            select(DeploymentEvent)
            .where(DeploymentEvent.deployment_id == deployment_id)
            .order_by(DeploymentEvent.created_at.asc(), DeploymentEvent.id.asc())
        ).all()
    )


def get_deployment_jobs(db: Session, deployment_id: UUID) -> list[Job]:
    _get_deployment_or_raise(db, deployment_id)
    return list(
        db.scalars(
            select(Job)
            .options(selectinload(Job.agent), selectinload(Job.node))
            .where(Job.deployment_id == deployment_id)
            .order_by(Job.created_at.desc(), Job.updated_at.desc())
        ).all()
    )


def get_latest_runtime_capabilities_job(db: Session, agent_id: UUID) -> Job | None:
    agent = _get_agent_with_node(db, agent_id)
    return db.scalar(
        select(Job)
        .where(
            Job.agent_id == agent.id,
            Job.type == JOB_TYPE_RUNTIME_CAPABILITIES_INSPECT,
            Job.status == JOB_STATUS_SUCCEEDED,
            Job.result_json.is_not(None),
        )
        .order_by(Job.completed_at.desc(), Job.updated_at.desc())
        .limit(1)
    )


def add_deployment_event(
    db: Session,
    deployment_id: UUID,
    level: str,
    event_type: str,
    message: str,
    metadata: dict | None = None,
    *,
    created_at: datetime | None = None,
) -> DeploymentEvent:
    _get_deployment_or_raise(db, deployment_id)
    validate_deployment_event_level(level)
    validate_deployment_event_type(event_type)
    event = DeploymentEvent(
        deployment_id=deployment_id,
        level=level,
        event_type=event_type,
        message=sanitize_job_text(message),
        metadata_json=sanitize_deployment_metadata(metadata),
        created_at=created_at or _utc_now(),
    )
    db.add(event)
    db.flush()
    return event


def mark_deployment_status(
    db: Session,
    deployment_id: UUID,
    status: str,
    metadata: dict | None = None,
) -> Deployment:
    validate_deployment_status(status)
    deployment = _get_deployment_or_raise(db, deployment_id)
    now = _utc_now()
    deployment.status = status
    deployment.updated_at = now
    if status == DEPLOYMENT_STATUS_REMOVED:
        deployment.removed_at = now
    if metadata is not None:
        deployment.metadata_json = {
            **(deployment.metadata_json or {}),
            **sanitize_deployment_metadata(metadata),
        }
    db.commit()
    add_deployment_event(
        db,
        deployment.id,
        "info",
        DEPLOYMENT_EVENT_TYPE_STATUS_CHANGED,
        f"Deployment status changed to {status}",
        metadata={"status": status, **sanitize_deployment_metadata(metadata)},
    )
    db.commit()
    return _get_deployment_or_raise(db, deployment.id)


def create_runtime_job_for_agent(
    db: Session,
    agent_id: UUID,
    job_type: str,
    deployment_id: UUID | None = None,
) -> Job:
    deployment = None
    agent = _get_agent_with_node(db, agent_id)

    if deployment_id is not None:
        deployment = _get_deployment_or_raise(db, deployment_id)
        if deployment.agent_id != agent.id or deployment.node_id != agent.node_id:
            raise DeploymentValidationError("Deployment does not belong to the target agent.")
        validate_deployment_runtime(deployment.runtime)

    job = create_job(
        db,
        agent_id=agent.id,
        job_type=job_type,
        payload={},
        deployment_id=deployment_id,
    )
    if deployment is not None:
        add_deployment_event(
            db,
            deployment.id,
            "info",
            DEPLOYMENT_EVENT_TYPE_JOB_CREATED,
            f"Queued runtime job {job.type}",
            metadata={"job_id": str(job.id), "job_type": job.type, "job_status": job.status},
        )
        db.commit()
    return job


def queue_runtime_inspect_job(db: Session, agent_id: UUID) -> Job:
    return create_runtime_job_for_agent(db, agent_id, JOB_TYPE_RUNTIME_CAPABILITIES_INSPECT)


def queue_smoke_app_deploy_job(db: Session, agent_id: UUID) -> tuple[Deployment, Job]:
    deployment = create_pending_smoke_deployment(db, agent_id)
    job = create_runtime_job_for_agent(
        db,
        agent_id,
        JOB_TYPE_RUNTIME_COMPOSE_DEPLOY_SMOKE_APP,
        deployment.id,
    )
    return _get_deployment_or_raise(db, deployment.id), job


def queue_smoke_app_list_job(db: Session, agent_id: UUID) -> Job:
    return create_runtime_job_for_agent(db, agent_id, JOB_TYPE_RUNTIME_COMPOSE_LIST_DEPLOYMENTS)


def queue_smoke_app_stop_job(db: Session, agent_id: UUID) -> tuple[Deployment, Job]:
    deployment = _get_smoke_deployment_for_agent(
        db,
        agent_id,
        allowed_statuses=ACTIVE_SMOKE_DEPLOYMENT_STATUSES,
    )
    if deployment is None:
        raise DeploymentNotFoundError("Active smoke deployment not found.")

    job = create_runtime_job_for_agent(
        db,
        agent_id,
        JOB_TYPE_RUNTIME_COMPOSE_STOP_SMOKE_APP,
        deployment.id,
    )
    return _get_deployment_or_raise(db, deployment.id), job


def queue_smoke_app_remove_job(db: Session, agent_id: UUID) -> tuple[Deployment, Job]:
    deployment = _get_smoke_deployment_for_agent(
        db,
        agent_id,
        allowed_statuses=REMOVABLE_SMOKE_DEPLOYMENT_STATUSES,
    )
    if deployment is None:
        raise DeploymentNotFoundError("Smoke deployment not found.")

    deployment = mark_deployment_status(
        db,
        deployment.id,
        DEPLOYMENT_STATUS_REMOVING,
        metadata={"requested_action": "remove"},
    )
    job = create_runtime_job_for_agent(
        db,
        agent_id,
        JOB_TYPE_RUNTIME_COMPOSE_REMOVE_SMOKE_APP,
        deployment.id,
    )
    return _get_deployment_or_raise(db, deployment.id), job


def sync_runtime_job_terminal_state(
    db: Session,
    job: Job,
    *,
    succeeded: bool,
    result: dict | None = None,
    error_message: str | None = None,
) -> Deployment | None:
    if job.deployment_id is None:
        return None

    deployment = _get_deployment_or_raise(db, job.deployment_id)
    now = _utc_now()
    deployment.last_seen_at = now
    deployment.updated_at = now

    runtime_metadata: dict[str, object] = {
        "job_id": str(job.id),
        "job_type": job.type,
        "job_status": job.status,
    }
    if succeeded and result is not None:
        runtime_metadata["result"] = {
            "message": result.get("message"),
            "runtime": result.get("runtime"),
            "details": result.get("details", {}),
        }
        _apply_runtime_result_to_deployment(deployment, result)
        deployment.metadata_json = {
            **(deployment.metadata_json or {}),
            **sanitize_deployment_metadata({"last_runtime_result": runtime_metadata["result"]}),
        }
    elif error_message is not None:
        runtime_metadata["error_message"] = error_message
        deployment.metadata_json = {
            **(deployment.metadata_json or {}),
            **sanitize_deployment_metadata({"last_runtime_error": error_message}),
        }

    add_deployment_event(
        db,
        deployment.id,
        "info" if succeeded else "error",
        DEPLOYMENT_EVENT_TYPE_RUNTIME_REPORTED,
        f"Runtime job {job.type} {'succeeded' if succeeded else 'failed'}",
        metadata=runtime_metadata,
        created_at=now,
    )

    target_status = _resolve_runtime_job_status(job.type, succeeded)
    if target_status is not None:
        deployment.status = target_status
        deployment.updated_at = now
        if target_status == DEPLOYMENT_STATUS_REMOVED:
            deployment.removed_at = now
        if target_status == DEPLOYMENT_STATUS_FAILED:
            deployment.removed_at = None
        add_deployment_event(
            db,
            deployment.id,
            "info" if succeeded else "error",
            DEPLOYMENT_EVENT_TYPE_STATUS_CHANGED,
            f"Deployment status changed to {target_status}",
            metadata={"status": target_status, "job_type": job.type},
            created_at=now,
        )

    db.commit()
    return _get_deployment_or_raise(db, deployment.id)


def _apply_runtime_result_to_deployment(deployment: Deployment, result: dict) -> None:
    details = result.get("details", {})
    if not isinstance(details, dict):
        return

    working_directory = details.get("working_directory")
    if isinstance(working_directory, str):
        deployment.working_directory = working_directory

    runtime_deployment_id = details.get("runtime_deployment_id")
    if isinstance(runtime_deployment_id, str):
        deployment.runtime_deployment_id = runtime_deployment_id


def _resolve_runtime_job_status(job_type: str, succeeded: bool) -> str | None:
    if job_type in {JOB_TYPE_RUNTIME_COMPOSE_DEPLOY_SMOKE_APP, JOB_TYPE_RUNTIME_COMPOSE_DEPLOY_TEMPLATE}:
        return DEPLOYMENT_STATUS_RUNNING if succeeded else DEPLOYMENT_STATUS_FAILED
    if job_type == JOB_TYPE_RUNTIME_COMPOSE_STOP_SMOKE_APP:
        return DEPLOYMENT_STATUS_STOPPED if succeeded else None
    if job_type == JOB_TYPE_RUNTIME_COMPOSE_REMOVE_SMOKE_APP:
        return DEPLOYMENT_STATUS_REMOVED if succeeded else DEPLOYMENT_STATUS_FAILED
    return None
