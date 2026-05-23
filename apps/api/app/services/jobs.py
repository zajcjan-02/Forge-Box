import re
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.agent import Agent
from app.models.job import Job
from app.models.job_log import JobLog
from app.services.agents import AgentAuthenticationError, AgentNotFoundError, authenticate_agent

JOB_STATUS_QUEUED = "queued"
JOB_STATUS_DISPATCHED = "dispatched"
JOB_STATUS_RUNNING = "running"
JOB_STATUS_SUCCEEDED = "succeeded"
JOB_STATUS_FAILED = "failed"
JOB_STATUS_CANCELLED = "cancelled"
JOB_STATUS_REJECTED = "rejected"

JOB_TYPE_AGENT_PING = "agent.ping"
JOB_TYPE_AGENT_COLLECT_METRICS_ONCE = "agent.collect_metrics_once"
JOB_TYPE_AGENT_SELF_CHECK = "agent.self_check"

ALLOWED_JOB_TYPES = {
    JOB_TYPE_AGENT_PING,
    JOB_TYPE_AGENT_COLLECT_METRICS_ONCE,
    JOB_TYPE_AGENT_SELF_CHECK,
}
ALLOWED_JOB_LOG_LEVELS = {"debug", "info", "warning", "error"}
DEFAULT_JOBS_LIMIT = 50
MAX_JOBS_LIMIT = 200
MAX_JOB_LOG_MESSAGE_LENGTH = 2000
TERMINAL_JOB_STATUSES = {
    JOB_STATUS_SUCCEEDED,
    JOB_STATUS_FAILED,
    JOB_STATUS_CANCELLED,
    JOB_STATUS_REJECTED,
}
TOKEN_PATTERN = re.compile(r"fb_(?:agent|join)_[A-Za-z0-9_-]+")


class JobValidationError(Exception):
    pass


class JobNotFoundError(Exception):
    pass


class JobConflictError(Exception):
    pass


class JobAccessError(Exception):
    pass


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _normalize_limit(limit: int) -> int:
    return min(max(1, limit), MAX_JOBS_LIMIT)


def _sanitize_text(value: str, *, max_length: int = MAX_JOB_LOG_MESSAGE_LENGTH) -> str:
    sanitized = TOKEN_PATTERN.sub("[redacted-token]", value.strip())
    if len(sanitized) <= max_length:
        return sanitized
    return sanitized[:max_length].rstrip()


def _validate_job_type(job_type: str) -> None:
    if job_type not in ALLOWED_JOB_TYPES:
        raise JobValidationError("Unsupported job type.")


def _validate_payload(job_type: str, payload: dict[str, Any]) -> None:
    if not isinstance(payload, dict):
        raise JobValidationError("Job payload must be a JSON object.")

    if payload:
        raise JobValidationError(f"{job_type} does not accept payload fields in Stage 4.")


def _validate_log_level(level: str) -> None:
    if level not in ALLOWED_JOB_LOG_LEVELS:
        raise JobValidationError("Unsupported job log level.")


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
        message=_sanitize_text(message),
        created_at=created_at or _utc_now(),
    )
    db.add(log)
    return log


def create_job(
    db: Session,
    *,
    agent_id: UUID,
    job_type: str,
    payload: dict[str, Any],
    created_by: str | None = None,
) -> Job:
    _validate_job_type(job_type)
    _validate_payload(job_type, payload)

    agent = db.scalar(
        select(Agent)
        .options(selectinload(Agent.node))
        .where(Agent.id == agent_id)
    )
    if agent is None:
        raise AgentNotFoundError("Agent not found.")

    now = _utc_now()
    job = Job(
        agent_id=agent.id,
        node_id=agent.node_id,
        type=job_type,
        status=JOB_STATUS_QUEUED,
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

    query = query.order_by(Job.created_at.desc(), Job.updated_at.desc()).limit(_normalize_limit(limit))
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
    authenticate_agent(db, agent_id=agent_id, agent_token=agent_token)
    job = _get_job_for_agent(db, job_id=job_id, agent_id=agent_id)
    if job.status != JOB_STATUS_DISPATCHED:
        raise JobConflictError("Job can only be started from dispatched status.")

    now = _utc_now()
    job.status = JOB_STATUS_RUNNING
    job.started_at = now
    job.updated_at = now
    _create_log_entry(db, job_id=job.id, level="info", message="Job started", created_at=now)
    db.commit()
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
    authenticate_agent(db, agent_id=agent_id, agent_token=agent_token)
    _validate_log_level(level)
    job = _get_job_for_agent(db, job_id=job_id, agent_id=agent_id)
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
    authenticate_agent(db, agent_id=agent_id, agent_token=agent_token)
    job = _get_job_for_agent(db, job_id=job_id, agent_id=agent_id)
    if job.status not in {JOB_STATUS_DISPATCHED, JOB_STATUS_RUNNING}:
        raise JobConflictError("Job can only be completed from dispatched or running status.")

    now = _utc_now()
    if job.started_at is None:
        job.started_at = now
    job.status = JOB_STATUS_SUCCEEDED
    job.result_json = result
    job.error_message = None
    job.completed_at = now
    job.updated_at = now
    _create_log_entry(db, job_id=job.id, level="info", message="Job succeeded", created_at=now)
    db.commit()
    return _get_job_or_raise(db, job.id)


def fail_job(
    db: Session,
    *,
    agent_id: UUID,
    agent_token: str,
    job_id: UUID,
    error_message: str,
) -> Job:
    authenticate_agent(db, agent_id=agent_id, agent_token=agent_token)
    job = _get_job_for_agent(db, job_id=job_id, agent_id=agent_id)
    if job.status not in {JOB_STATUS_DISPATCHED, JOB_STATUS_RUNNING}:
        raise JobConflictError("Job can only fail from dispatched or running status.")

    now = _utc_now()
    if job.started_at is None:
        job.started_at = now
    sanitized_error = _sanitize_text(error_message)
    job.status = JOB_STATUS_FAILED
    job.error_message = sanitized_error
    job.completed_at = now
    job.updated_at = now
    _create_log_entry(db, job_id=job.id, level="error", message=sanitized_error, created_at=now)
    db.commit()
    return _get_job_or_raise(db, job.id)


def reject_job(
    db: Session,
    *,
    agent_id: UUID,
    agent_token: str,
    job_id: UUID,
    reason: str,
) -> Job:
    authenticate_agent(db, agent_id=agent_id, agent_token=agent_token)
    job = _get_job_for_agent(db, job_id=job_id, agent_id=agent_id)
    if job.status not in {JOB_STATUS_QUEUED, JOB_STATUS_DISPATCHED, JOB_STATUS_RUNNING}:
        raise JobConflictError("Job cannot be rejected from its current status.")

    now = _utc_now()
    sanitized_reason = _sanitize_text(reason)
    job.status = JOB_STATUS_REJECTED
    job.error_message = sanitized_reason
    job.completed_at = now
    job.updated_at = now
    _create_log_entry(db, job_id=job.id, level="warning", message=sanitized_reason, created_at=now)
    db.commit()
    return _get_job_or_raise(db, job.id)
