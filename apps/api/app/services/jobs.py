from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.audit.contracts import sanitize_correlation_id
from app.core.security import sanitize_json_mapping
from app.models.agent import Agent
from app.models.deployment import Deployment
from app.models.job import Job
from app.models.job_log import JobLog
from app.templates.registry import get_app_template
from app.services.agents import AgentNotFoundError, authenticate_agent
from app.services.job_constants import (
    BACKUP_JOB_TYPES,
    DEFAULT_JOBS_LIMIT,
    JOB_STATUS_CANCELLED,
    JOB_STATUS_DISPATCHED,
    JOB_STATUS_FAILED,
    JOB_STATUS_QUEUED,
    JOB_STATUS_REJECTED,
    JOB_STATUS_RUNNING,
    JOB_STATUS_SUCCEEDED,
    JOB_TYPE_AGENT_COLLECT_METRICS_ONCE,
    JOB_TYPE_AGENT_PING,
    JOB_TYPE_AGENT_SELF_CHECK,
    JOB_TYPE_RUNTIME_COMPOSE_DEPLOY_TEMPLATE,
    ALLOWLISTED_RESTORE_JOB_TYPES,
    RUNTIME_JOB_TYPES,
    RUNTIME_COMPOSE_DEPLOYMENT_LIFECYCLE_JOB_TYPES,
    TERMINAL_JOB_STATUSES,
)
from app.services.job_exceptions import JobAccessError, JobConflictError, JobNotFoundError, JobValidationError
from app.services.job_rules import (
    normalize_jobs_limit,
    sanitize_job_text,
    validate_job_log_level,
    validate_job_payload,
    validate_job_type,
)


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _base_job_query():
    return select(Job).options(selectinload(Job.agent), selectinload(Job.node))


def _get_job_or_raise(db: Session, job_id: UUID) -> Job:
    job = db.scalar(_base_job_query().where(Job.id == job_id))
    if job is None:
        raise JobNotFoundError("Job not found.")
    return job


def _get_job_for_agent(db: Session, *, job_id: UUID, agent_id: UUID) -> Job:
    job = _get_job_or_raise(db, job_id)
    if job.agent_id != agent_id:
        raise JobAccessError("Job does not belong to the authenticated agent.")
    return job


def _create_log_entry(
    db: Session,
    *,
    job_id: UUID,
    level: str,
    message: str,
    created_at: datetime | None = None,
) -> JobLog:
    log = JobLog(
        job_id=job_id,
        level=level,
        message=sanitize_job_text(message),
        created_at=created_at or _utc_now(),
    )
    db.add(log)
    return log


def _get_agent_with_node(db: Session, agent_id: UUID) -> Agent:
    agent = db.scalar(
        select(Agent)
        .options(selectinload(Agent.node))
        .where(Agent.id == agent_id)
    )
    if agent is None:
        raise AgentNotFoundError("Agent not found.")
    return agent


def _get_authenticated_job(
    db: Session,
    *,
    agent_id: UUID,
    agent_token: str,
    job_id: UUID,
) -> Job:
    authenticate_agent(db, agent_id=agent_id, agent_token=agent_token)
    return _get_job_for_agent(db, job_id=job_id, agent_id=agent_id)


def _mark_job_started_if_needed(job: Job, now: datetime) -> None:
    if job.started_at is None:
        job.started_at = now


def _complete_terminal_job(
    db: Session,
    *,
    job: Job,
    status: str,
    message_level: str,
    message: str,
    error_message: str | None = None,
    result: dict[str, Any] | None = None,
) -> Job:
    now = _utc_now()
    _mark_job_started_if_needed(job, now)
    job.status = status
    job.result_json = result
    job.error_message = error_message
    job.completed_at = now
    job.updated_at = now
    _create_log_entry(db, job_id=job.id, level=message_level, message=message, created_at=now)
    db.commit()
    return _get_job_or_raise(db, job.id)


def create_job(
    db: Session,
    *,
    agent_id: UUID,
    job_type: str,
    payload: dict[str, Any],
    deployment_id: UUID | None = None,
    created_by: str | None = None,
    correlation_id: str | None = None,
) -> Job:
    validate_job_type(job_type)
    validate_job_payload(job_type, payload)
    try:
        normalized_correlation_id = sanitize_correlation_id(correlation_id)
    except ValueError as exc:
        raise JobValidationError(str(exc)) from exc

    agent = _get_agent_with_node(db, agent_id)
    linked_deployment_id = _resolve_linked_deployment_id(
        db,
        agent=agent,
        job_type=job_type,
        payload=payload,
        deployment_id=deployment_id,
    )

    now = _utc_now()
    job = Job(
        agent_id=agent.id,
        node_id=agent.node_id,
        deployment_id=linked_deployment_id,
        type=job_type,
        status=JOB_STATUS_QUEUED,
        correlation_id=normalized_correlation_id,
        payload_json=payload,
        result_json=None,
        error_message=None,
        created_by=created_by,
        created_at=now,
        updated_at=now,
    )
    db.add(job)
    db.flush()
    _create_log_entry(db, job_id=job.id, level="info", message="Job queued", created_at=now)
    db.commit()
    return _get_job_or_raise(db, job.id)


def list_jobs(
    db: Session,
    *,
    agent_id: UUID | None = None,
    node_id: UUID | None = None,
    status: str | None = None,
    limit: int = DEFAULT_JOBS_LIMIT,
) -> list[Job]:
    query = _base_job_query()

    if agent_id is not None:
        query = query.where(Job.agent_id == agent_id)
    if node_id is not None:
        query = query.where(Job.node_id == node_id)
    if status is not None:
        query = query.where(Job.status == status)

    query = query.order_by(Job.created_at.desc(), Job.updated_at.desc()).limit(normalize_jobs_limit(limit))
    return list(db.scalars(query).all())


def get_job(db: Session, job_id: UUID) -> Job | None:
    return db.scalar(_base_job_query().where(Job.id == job_id))


def get_job_logs(db: Session, job_id: UUID) -> list[JobLog]:
    _get_job_or_raise(db, job_id)
    return list(
        db.scalars(
            select(JobLog)
            .where(JobLog.job_id == job_id)
            .order_by(JobLog.created_at.asc())
        ).all()
    )


def cancel_job(db: Session, job_id: UUID) -> Job:
    job = _get_job_or_raise(db, job_id)
    if job.status != JOB_STATUS_QUEUED:
        raise JobConflictError("Only queued jobs can be cancelled.")

    now = _utc_now()
    job.status = JOB_STATUS_CANCELLED
    job.cancelled_at = now
    job.updated_at = now
    _create_log_entry(db, job_id=job.id, level="info", message="Job cancelled", created_at=now)
    db.commit()
    if job.type in BACKUP_JOB_TYPES:
        from app.services.backups import sync_backup_job_cancelled

        sync_backup_job_cancelled(db, _get_job_or_raise(db, job.id))
    if job.type in ALLOWLISTED_RESTORE_JOB_TYPES:
        from app.services.restores import sync_restore_job_cancelled

        sync_restore_job_cancelled(db, _get_job_or_raise(db, job.id))
    return _get_job_or_raise(db, job.id)


def poll_next_job_for_agent(
    db: Session,
    *,
    agent_id: UUID,
    agent_token: str,
) -> Job | None:
    authenticate_agent(db, agent_id=agent_id, agent_token=agent_token)
    job = db.scalar(
        _base_job_query()
        .where(Job.agent_id == agent_id, Job.status == JOB_STATUS_QUEUED)
        .order_by(Job.created_at.asc(), Job.updated_at.asc())
        .limit(1)
    )
    if job is None:
        return None

    now = _utc_now()
    job.status = JOB_STATUS_DISPATCHED
    job.dispatched_at = now
    job.updated_at = now
    _create_log_entry(
        db,
        job_id=job.id,
        level="info",
        message="Job dispatched to agent",
        created_at=now,
    )
    db.commit()
    return _get_job_or_raise(db, job.id)


def mark_job_started(
    db: Session,
    *,
    agent_id: UUID,
    agent_token: str,
    job_id: UUID,
) -> Job:
    job = _get_authenticated_job(db, agent_id=agent_id, agent_token=agent_token, job_id=job_id)
    if job.status != JOB_STATUS_DISPATCHED:
        raise JobConflictError("Job can only be started from dispatched status.")

    now = _utc_now()
    job.status = JOB_STATUS_RUNNING
    job.started_at = now
    job.updated_at = now
    _create_log_entry(db, job_id=job.id, level="info", message="Job started", created_at=now)
    db.commit()
    if job.type in BACKUP_JOB_TYPES:
        from app.services.backups import sync_backup_job_started

        sync_backup_job_started(db, _get_job_or_raise(db, job.id))
    if job.type in ALLOWLISTED_RESTORE_JOB_TYPES:
        from app.services.restores import sync_restore_job_started

        sync_restore_job_started(db, _get_job_or_raise(db, job.id))
    return _get_job_or_raise(db, job.id)


def append_job_log(
    db: Session,
    *,
    agent_id: UUID,
    agent_token: str,
    job_id: UUID,
    level: str,
    message: str,
) -> JobLog:
    validate_job_log_level(level)
    job = _get_authenticated_job(db, agent_id=agent_id, agent_token=agent_token, job_id=job_id)
    if job.status in TERMINAL_JOB_STATUSES:
        raise JobConflictError("Cannot append logs to a completed job.")

    log = _create_log_entry(db, job_id=job.id, level=level, message=message)
    db.commit()
    db.refresh(log)
    return log


def complete_job(
    db: Session,
    *,
    agent_id: UUID,
    agent_token: str,
    job_id: UUID,
    result: dict[str, Any],
) -> Job:
    job = _get_authenticated_job(db, agent_id=agent_id, agent_token=agent_token, job_id=job_id)
    if job.status not in {JOB_STATUS_DISPATCHED, JOB_STATUS_RUNNING}:
        raise JobConflictError("Job can only be completed from dispatched or running status.")

    sanitized_result = sanitize_json_mapping(result)
    completed_job = _complete_terminal_job(
        db,
        job=job,
        status=JOB_STATUS_SUCCEEDED,
        message_level="info",
        message="Job succeeded",
        error_message=None,
        result=sanitized_result,
    )
    if completed_job.deployment_id is not None and completed_job.type in RUNTIME_JOB_TYPES:
        from app.services.deployments import sync_runtime_job_terminal_state

        sync_runtime_job_terminal_state(
            db,
            completed_job,
            succeeded=True,
            result=sanitized_result,
        )
        completed_job = _get_job_or_raise(db, completed_job.id)
    if completed_job.type in BACKUP_JOB_TYPES:
        from app.services.backups import sync_backup_job_terminal_state

        sync_backup_job_terminal_state(
            db,
            completed_job,
            succeeded=True,
            result=sanitized_result,
        )
        return _get_job_or_raise(db, completed_job.id)

    if completed_job.type in ALLOWLISTED_RESTORE_JOB_TYPES:
        from app.services.restores import sync_restore_job_terminal_state

        sync_restore_job_terminal_state(
            db,
            completed_job,
            succeeded=True,
            result=sanitized_result,
        )
        return _get_job_or_raise(db, completed_job.id)

    return completed_job


def fail_job(
    db: Session,
    *,
    agent_id: UUID,
    agent_token: str,
    job_id: UUID,
    error_message: str,
) -> Job:
    job = _get_authenticated_job(db, agent_id=agent_id, agent_token=agent_token, job_id=job_id)
    if job.status not in {JOB_STATUS_DISPATCHED, JOB_STATUS_RUNNING}:
        raise JobConflictError("Job can only fail from dispatched or running status.")

    sanitized_error = sanitize_job_text(error_message)
    failed_job = _complete_terminal_job(
        db,
        job=job,
        status=JOB_STATUS_FAILED,
        message_level="error",
        message=sanitized_error,
        error_message=sanitized_error,
        result=job.result_json,
    )
    if failed_job.deployment_id is not None and failed_job.type in RUNTIME_JOB_TYPES:
        from app.services.deployments import sync_runtime_job_terminal_state

        sync_runtime_job_terminal_state(
            db,
            failed_job,
            succeeded=False,
            error_message=sanitized_error,
        )
        failed_job = _get_job_or_raise(db, failed_job.id)
    if failed_job.type in BACKUP_JOB_TYPES:
        from app.services.backups import sync_backup_job_terminal_state

        sync_backup_job_terminal_state(
            db,
            failed_job,
            succeeded=False,
            error_message=sanitized_error,
        )
        return _get_job_or_raise(db, failed_job.id)

    if failed_job.type in ALLOWLISTED_RESTORE_JOB_TYPES:
        from app.services.restores import sync_restore_job_terminal_state

        sync_restore_job_terminal_state(
            db,
            failed_job,
            succeeded=False,
            error_message=sanitized_error,
        )
        return _get_job_or_raise(db, failed_job.id)

    return failed_job


def reject_job(
    db: Session,
    *,
    agent_id: UUID,
    agent_token: str,
    job_id: UUID,
    reason: str,
) -> Job:
    job = _get_authenticated_job(db, agent_id=agent_id, agent_token=agent_token, job_id=job_id)
    if job.status not in {JOB_STATUS_QUEUED, JOB_STATUS_DISPATCHED, JOB_STATUS_RUNNING}:
        raise JobConflictError("Job cannot be rejected from its current status.")

    sanitized_reason = sanitize_job_text(reason)
    rejected_job = _complete_terminal_job(
        db,
        job=job,
        status=JOB_STATUS_REJECTED,
        message_level="warning",
        message=sanitized_reason,
        error_message=sanitized_reason,
        result=job.result_json,
    )
    if rejected_job.type in BACKUP_JOB_TYPES:
        from app.services.backups import sync_backup_job_rejected

        sync_backup_job_rejected(db, rejected_job, sanitized_reason)
    if rejected_job.type in ALLOWLISTED_RESTORE_JOB_TYPES:
        from app.services.restores import sync_restore_job_rejected

        sync_restore_job_rejected(db, rejected_job, sanitized_reason)
    return _get_job_or_raise(db, rejected_job.id)
    return rejected_job


def _resolve_linked_deployment_id(
    db: Session,
    *,
    agent: Agent,
    job_type: str,
    payload: dict[str, Any],
    deployment_id: UUID | None,
) -> UUID | None:
    payload_deployment_id = None
    requires_linked_deployment = job_type in (
        {JOB_TYPE_RUNTIME_COMPOSE_DEPLOY_TEMPLATE}
        | RUNTIME_COMPOSE_DEPLOYMENT_LIFECYCLE_JOB_TYPES
        | BACKUP_JOB_TYPES
    )

    if requires_linked_deployment:
        raw_payload_deployment_id = payload.get("deployment_id")
        if raw_payload_deployment_id is not None:
            try:
                payload_deployment_id = UUID(raw_payload_deployment_id)
            except (TypeError, ValueError) as exc:
                raise JobValidationError("deployment_id must be a valid UUID.") from exc

    if job_type == JOB_TYPE_RUNTIME_COMPOSE_DEPLOY_TEMPLATE:
        template_id = str(payload.get("template_id", "")).strip()
        if get_app_template(template_id) is None:
            raise JobValidationError("Unknown app template.")
    elif job_type in RUNTIME_COMPOSE_DEPLOYMENT_LIFECYCLE_JOB_TYPES:
        template_id = payload.get("template_id")
        if template_id is not None and get_app_template(str(template_id).strip()) is None:
            raise JobValidationError("Unknown app template.")

    if deployment_id is not None and payload_deployment_id is not None and deployment_id != payload_deployment_id:
        raise JobValidationError("deployment_id must match the linked deployment.")

    linked_deployment_id = payload_deployment_id or deployment_id
    if linked_deployment_id is None:
        return None

    deployment = db.scalar(select(Deployment).where(Deployment.id == linked_deployment_id))
    if deployment is None:
        raise JobValidationError("deployment_id must refer to an existing deployment.")
    if deployment.agent_id != agent.id or deployment.node_id != agent.node_id:
        raise JobValidationError("deployment_id must belong to the target agent.")
    if job_type == JOB_TYPE_RUNTIME_COMPOSE_DEPLOY_TEMPLATE:
        _validate_template_deploy_job_matches_deployment(payload=payload, deployment=deployment)
    elif job_type in RUNTIME_COMPOSE_DEPLOYMENT_LIFECYCLE_JOB_TYPES:
        _validate_lifecycle_job_matches_deployment(payload=payload, deployment=deployment)
    elif job_type in BACKUP_JOB_TYPES:
        _validate_backup_job_matches_deployment(payload=payload, deployment=deployment)
    return linked_deployment_id


def _validate_template_deploy_job_matches_deployment(
    *,
    payload: dict[str, Any],
    deployment: Deployment,
) -> None:
    deployment_name = str(payload.get("deployment_name", "")).strip()
    if deployment_name and deployment_name != deployment.name:
        raise JobValidationError("deployment_name must match the linked deployment.")

    template_id = str(payload.get("template_id", "")).strip()
    metadata_template_id = deployment.metadata_json.get("template_id") if isinstance(deployment.metadata_json, dict) else None
    if isinstance(metadata_template_id, str) and metadata_template_id != template_id:
        raise JobValidationError("template_id must match the linked deployment.")


def _validate_lifecycle_job_matches_deployment(
    *,
    payload: dict[str, Any],
    deployment: Deployment,
) -> None:
    deployment_name = str(payload.get("deployment_name", "")).strip()
    if deployment_name != deployment.name:
        raise JobValidationError("deployment_name must match the linked deployment.")

    runtime_deployment_id = payload.get("runtime_deployment_id")
    expected_runtime_deployment_id = deployment.runtime_deployment_id or deployment.name
    if runtime_deployment_id is not None and str(runtime_deployment_id).strip() != expected_runtime_deployment_id:
        raise JobValidationError("runtime_deployment_id must match the linked deployment.")

    template_id = payload.get("template_id")
    metadata_template_id = deployment.metadata_json.get("template_id") if isinstance(deployment.metadata_json, dict) else None
    if template_id is not None and metadata_template_id is not None and str(template_id).strip() != str(metadata_template_id):
        raise JobValidationError("template_id must match the linked deployment.")


def _validate_backup_job_matches_deployment(
    *,
    payload: dict[str, Any],
    deployment: Deployment,
) -> None:
    deployment_name = str(payload.get("deployment_name", "")).strip()
    if deployment_name and deployment_name != deployment.name:
        raise JobValidationError("deployment_name must match the linked deployment.")
