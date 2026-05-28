from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import sanitize_json_mapping, sanitize_text
from app.models.agent import Agent
from app.models.backup_event import BackupEvent
from app.models.backup_policy import BackupPolicy
from app.models.backup_run import BackupRun
from app.models.deployment import Deployment
from app.models.job import Job
from app.services.backup_constants import (
    BACKUP_EVENT_TYPE_CREATED,
    BACKUP_EVENT_TYPE_ERROR,
    BACKUP_EVENT_TYPE_JOB_CREATED,
    BACKUP_EVENT_TYPE_RUNTIME_REPORTED,
    BACKUP_EVENT_TYPE_STATUS_CHANGED,
    BACKUP_STATUS_CANCELLED,
    BACKUP_STATUS_FAILED,
    BACKUP_STATUS_QUEUED,
    BACKUP_STATUS_RUNNING,
    BACKUP_STATUS_SUCCEEDED,
    DEFAULT_BACKUP_POLICIES_LIMIT,
    DEFAULT_BACKUP_RUNS_LIMIT,
    JOB_TYPE_BACKUP_DEPLOYMENT_CREATE,
)
from app.services.backup_exceptions import BackupConflictError, BackupNotFoundError, BackupValidationError
from app.services.backup_rules import (
    normalize_backup_policies_limit,
    normalize_backup_runs_limit,
    validate_backup_artifact_name,
    validate_backup_event_level,
    validate_backup_event_type,
    validate_backup_policy_name,
    validate_backup_scopes,
    validate_backup_status,
    validate_backup_target_config,
    validate_backup_target_type,
)
from app.services.deployment_constants import DEPLOYMENT_STATUS_REMOVED
from app.services.deployment_exceptions import DeploymentConflictError, DeploymentNotFoundError
from app.services.deployments import get_deployment
from app.services.jobs import create_job


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _base_backup_policy_query():
    return select(BackupPolicy)


def _base_backup_run_query():
    return select(BackupRun)


def _get_backup_policy_or_raise(db: Session, policy_id: UUID) -> BackupPolicy:
    policy = db.scalar(_base_backup_policy_query().where(BackupPolicy.id == policy_id))
    if policy is None:
        raise BackupNotFoundError("Backup policy not found.")
    return policy


def _get_backup_run_or_raise(db: Session, run_id: UUID) -> BackupRun:
    run = db.scalar(_base_backup_run_query().where(BackupRun.id == run_id))
    if run is None:
        raise BackupNotFoundError("Backup run not found.")
    return run


def _get_backup_run_for_job(db: Session, job_id: UUID) -> BackupRun | None:
    return db.scalar(_base_backup_run_query().where(BackupRun.job_id == job_id))


def _get_agent_with_node(db: Session, agent_id: UUID) -> Agent:
    agent = db.scalar(select(Agent).where(Agent.id == agent_id))
    if agent is None:
        raise BackupValidationError("Deployment must have a linked agent.")
    return agent


def _get_deployment_for_backup(db: Session, deployment_id: UUID) -> Deployment:
    deployment = get_deployment(db, deployment_id)
    if deployment is None:
        raise DeploymentNotFoundError("Deployment not found.")
    if deployment.status == DEPLOYMENT_STATUS_REMOVED:
        raise DeploymentConflictError("Removed deployments cannot be used for backups.")
    if deployment.agent_id is None or deployment.node_id is None:
        raise BackupValidationError("Deployment must have a linked agent.")
    _get_agent_with_node(db, deployment.agent_id)
    return deployment


def _build_backup_run_artifact_name(deployment_name: str, run_id: UUID, created_at: datetime) -> str:
    timestamp = created_at.strftime("%Y%m%dT%H%M%SZ")
    return validate_backup_artifact_name(
        f"{deployment_name}-backup-{timestamp}-{run_id.hex[:8]}.tar"
    )


def list_backup_policies(
    db: Session,
    *,
    deployment_id: UUID | None = None,
    agent_id: UUID | None = None,
    enabled: bool | None = None,
    limit: int = DEFAULT_BACKUP_POLICIES_LIMIT,
) -> list[BackupPolicy]:
    query = _base_backup_policy_query()
    if deployment_id is not None:
        query = query.where(BackupPolicy.deployment_id == deployment_id)
    if agent_id is not None:
        query = query.where(BackupPolicy.agent_id == agent_id)
    if enabled is not None:
        query = query.where(BackupPolicy.enabled == enabled)

    query = query.order_by(
        BackupPolicy.created_at.desc(),
        BackupPolicy.updated_at.desc(),
        BackupPolicy.id.desc(),
    ).limit(normalize_backup_policies_limit(limit))
    return list(db.scalars(query).all())


def get_backup_policy(db: Session, policy_id: UUID) -> BackupPolicy | None:
    return db.scalar(_base_backup_policy_query().where(BackupPolicy.id == policy_id))


def create_backup_policy(
    db: Session,
    *,
    deployment_id: UUID,
    name: str,
    target_type: str,
    scopes: list[str],
    target_config: dict[str, object] | None = None,
) -> BackupPolicy:
    deployment = _get_deployment_for_backup(db, deployment_id)
    validated_name = validate_backup_policy_name(name)
    validated_target_type = validate_backup_target_type(target_type)
    validated_scopes = validate_backup_scopes(scopes)
    validated_target_config = validate_backup_target_config(target_config)

    now = _utc_now()
    policy = BackupPolicy(
        deployment_id=deployment.id,
        agent_id=deployment.agent_id,
        node_id=deployment.node_id,
        name=validated_name,
        target_type=validated_target_type,
        target_config_json=sanitize_json_mapping(validated_target_config),
        scopes_json=list(validated_scopes),
        enabled=True,
        created_at=now,
        updated_at=now,
    )
    db.add(policy)
    db.commit()
    return _get_backup_policy_or_raise(db, policy.id)


def update_backup_policy(
    db: Session,
    *,
    policy_id: UUID,
    enabled: bool,
) -> BackupPolicy:
    policy = _get_backup_policy_or_raise(db, policy_id)
    policy.enabled = enabled
    policy.updated_at = _utc_now()
    db.commit()
    return _get_backup_policy_or_raise(db, policy.id)


def list_backup_runs(
    db: Session,
    *,
    policy_id: UUID | None = None,
    deployment_id: UUID | None = None,
    status: str | None = None,
    limit: int = DEFAULT_BACKUP_RUNS_LIMIT,
) -> list[BackupRun]:
    query = _base_backup_run_query()
    if policy_id is not None:
        query = query.where(BackupRun.policy_id == policy_id)
    if deployment_id is not None:
        query = query.where(BackupRun.deployment_id == deployment_id)
    if status is not None:
        validate_backup_status(status)
        query = query.where(BackupRun.status == status)

    query = query.order_by(
        BackupRun.created_at.desc(),
        BackupRun.updated_at.desc(),
        BackupRun.id.desc(),
    ).limit(normalize_backup_runs_limit(limit))
    return list(db.scalars(query).all())


def get_backup_run(db: Session, run_id: UUID) -> BackupRun | None:
    return db.scalar(_base_backup_run_query().where(BackupRun.id == run_id))


def get_backup_run_events(db: Session, run_id: UUID) -> list[BackupEvent]:
    _get_backup_run_or_raise(db, run_id)
    return list(
        db.scalars(
            select(BackupEvent)
            .where(BackupEvent.backup_run_id == run_id)
            .order_by(BackupEvent.created_at.asc(), BackupEvent.id.asc())
        ).all()
    )


def add_backup_event(
    db: Session,
    backup_run_id: UUID,
    level: str,
    event_type: str,
    message: str,
    metadata: dict[str, object] | None = None,
    *,
    created_at: datetime | None = None,
) -> BackupEvent:
    _get_backup_run_or_raise(db, backup_run_id)
    validate_backup_event_level(level)
    validate_backup_event_type(event_type)
    event = BackupEvent(
        backup_run_id=backup_run_id,
        level=level,
        event_type=event_type,
        message=sanitize_text(message),
        metadata_json=sanitize_json_mapping(metadata),
        created_at=created_at or _utc_now(),
    )
    db.add(event)
    db.flush()
    return event


def create_manual_backup_run(
    db: Session,
    *,
    policy_id: UUID,
) -> tuple[BackupRun, Job]:
    policy = _get_backup_policy_or_raise(db, policy_id)
    if not policy.enabled:
        raise BackupConflictError("Disabled backup policies cannot create runs.")

    deployment = _get_deployment_for_backup(db, policy.deployment_id)
    if (
        policy.deployment_id != deployment.id
        or policy.agent_id != deployment.agent_id
        or policy.node_id != deployment.node_id
    ):
        raise BackupValidationError("Backup policy must match the linked deployment and agent.")

    now = _utc_now()
    run = BackupRun(
        policy_id=policy.id,
        deployment_id=deployment.id,
        agent_id=deployment.agent_id,
        node_id=deployment.node_id,
        job_id=None,
        status=BACKUP_STATUS_QUEUED,
        artifact_name="pending-backup-artifact.tar",
        artifact_path=None,
        size_bytes=None,
        checksum_sha256=None,
        started_at=None,
        completed_at=None,
        created_at=now,
        updated_at=now,
        error_message=None,
        metadata_json=sanitize_json_mapping(
            {
                "policy_name": policy.name,
                "target_type": policy.target_type,
                "target_config": policy.target_config_json,
                "scopes": policy.scopes_json,
            }
        ),
    )
    db.add(run)
    db.flush()
    run.artifact_name = _build_backup_run_artifact_name(deployment.name, run.id, now)
    add_backup_event(
        db,
        run.id,
        "info",
        BACKUP_EVENT_TYPE_CREATED,
        "Backup run record created",
        metadata={"status": BACKUP_STATUS_QUEUED},
        created_at=now,
    )

    payload = {
        "backup_run_id": str(run.id),
        "policy_id": str(policy.id),
        "deployment_id": str(deployment.id),
    }
    job = create_job(
        db,
        agent_id=deployment.agent_id,
        job_type=JOB_TYPE_BACKUP_DEPLOYMENT_CREATE,
        payload=payload,
        deployment_id=deployment.id,
    )

    persisted_run = _get_backup_run_or_raise(db, run.id)
    persisted_run.job_id = job.id
    persisted_run.updated_at = _utc_now()
    add_backup_event(
        db,
        persisted_run.id,
        "info",
        BACKUP_EVENT_TYPE_JOB_CREATED,
        f"Queued backup job {job.type}",
        metadata={
            "job_id": str(job.id),
            "job_type": job.type,
            "job_status": job.status,
        },
    )
    db.commit()
    return _get_backup_run_or_raise(db, persisted_run.id), job


def mark_backup_run_running(db: Session, backup_run_id: UUID) -> BackupRun:
    run = _get_backup_run_or_raise(db, backup_run_id)
    if run.status == BACKUP_STATUS_RUNNING:
        return run

    now = _utc_now()
    run.status = BACKUP_STATUS_RUNNING
    run.started_at = run.started_at or now
    run.updated_at = now
    add_backup_event(
        db,
        run.id,
        "info",
        BACKUP_EVENT_TYPE_STATUS_CHANGED,
        f"Backup run status changed to {BACKUP_STATUS_RUNNING}",
        metadata={"status": BACKUP_STATUS_RUNNING},
        created_at=now,
    )
    db.commit()
    return _get_backup_run_or_raise(db, run.id)


def mark_backup_run_succeeded(
    db: Session,
    backup_run_id: UUID,
    *,
    result: dict[str, object] | None = None,
) -> BackupRun:
    run = _get_backup_run_or_raise(db, backup_run_id)
    now = _utc_now()
    sanitized_result = sanitize_json_mapping(result)
    run.status = BACKUP_STATUS_SUCCEEDED
    run.completed_at = now
    run.updated_at = now
    run.error_message = None
    if isinstance(sanitized_result.get("artifact_name"), str):
        run.artifact_name = validate_backup_artifact_name(str(sanitized_result["artifact_name"]))
    artifact_path = sanitized_result.get("artifact_path")
    if isinstance(artifact_path, str):
        run.artifact_path = sanitize_text(artifact_path)
    size_bytes = sanitized_result.get("size_bytes")
    if isinstance(size_bytes, int):
        run.size_bytes = size_bytes
    checksum_sha256 = sanitized_result.get("checksum_sha256")
    if isinstance(checksum_sha256, str):
        run.checksum_sha256 = checksum_sha256.strip() or None
    run.metadata_json = {
        **(run.metadata_json or {}),
        **sanitize_json_mapping({"last_backup_result": sanitized_result}),
    }
    add_backup_event(
        db,
        run.id,
        "info",
        BACKUP_EVENT_TYPE_RUNTIME_REPORTED,
        str(sanitized_result.get("message", "Backup run succeeded")),
        metadata={"result": sanitized_result},
        created_at=now,
    )
    add_backup_event(
        db,
        run.id,
        "info",
        BACKUP_EVENT_TYPE_STATUS_CHANGED,
        f"Backup run status changed to {BACKUP_STATUS_SUCCEEDED}",
        metadata={"status": BACKUP_STATUS_SUCCEEDED},
        created_at=now + timedelta(microseconds=1),
    )
    db.commit()
    return _get_backup_run_or_raise(db, run.id)


def mark_backup_run_failed(
    db: Session,
    backup_run_id: UUID,
    *,
    error_message: str,
) -> BackupRun:
    run = _get_backup_run_or_raise(db, backup_run_id)
    now = _utc_now()
    sanitized_error = sanitize_text(error_message)
    run.status = BACKUP_STATUS_FAILED
    run.completed_at = now
    run.updated_at = now
    run.error_message = sanitized_error
    run.metadata_json = {
        **(run.metadata_json or {}),
        **sanitize_json_mapping({"last_backup_error": sanitized_error}),
    }
    add_backup_event(
        db,
        run.id,
        "error",
        BACKUP_EVENT_TYPE_ERROR,
        sanitized_error,
        metadata={"error_message": sanitized_error},
        created_at=now,
    )
    add_backup_event(
        db,
        run.id,
        "error",
        BACKUP_EVENT_TYPE_STATUS_CHANGED,
        f"Backup run status changed to {BACKUP_STATUS_FAILED}",
        metadata={"status": BACKUP_STATUS_FAILED},
        created_at=now + timedelta(microseconds=1),
    )
    db.commit()
    return _get_backup_run_or_raise(db, run.id)


def mark_backup_run_cancelled(
    db: Session,
    backup_run_id: UUID,
) -> BackupRun:
    run = _get_backup_run_or_raise(db, backup_run_id)
    now = _utc_now()
    run.status = BACKUP_STATUS_CANCELLED
    run.completed_at = now
    run.updated_at = now
    add_backup_event(
        db,
        run.id,
        "warning",
        BACKUP_EVENT_TYPE_STATUS_CHANGED,
        f"Backup run status changed to {BACKUP_STATUS_CANCELLED}",
        metadata={"status": BACKUP_STATUS_CANCELLED},
        created_at=now,
    )
    db.commit()
    return _get_backup_run_or_raise(db, run.id)


def sync_backup_job_started(db: Session, job: Job) -> BackupRun | None:
    run = _get_backup_run_for_job(db, job.id)
    if run is None:
        return None
    return mark_backup_run_running(db, run.id)


def sync_backup_job_terminal_state(
    db: Session,
    job: Job,
    *,
    succeeded: bool,
    result: dict[str, object] | None = None,
    error_message: str | None = None,
) -> BackupRun | None:
    run = _get_backup_run_for_job(db, job.id)
    if run is None:
        return None
    if succeeded:
        return mark_backup_run_succeeded(db, run.id, result=result)
    if error_message is not None:
        return mark_backup_run_failed(db, run.id, error_message=error_message)
    return None


def sync_backup_job_cancelled(db: Session, job: Job) -> BackupRun | None:
    run = _get_backup_run_for_job(db, job.id)
    if run is None:
        return None
    return mark_backup_run_cancelled(db, run.id)


def sync_backup_job_rejected(db: Session, job: Job, reason: str) -> BackupRun | None:
    run = _get_backup_run_for_job(db, job.id)
    if run is None:
        return None
    return mark_backup_run_failed(db, run.id, error_message=reason)
