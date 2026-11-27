from datetime import UTC, datetime, timedelta
import re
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
from app.services.agents import authenticate_agent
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
    BACKUP_STATUS_VERIFIED,
    BACKUP_STATUS_VERIFICATION_FAILED,
    BACKUP_STATUS_VERIFYING,
    DEFAULT_BACKUP_POLICIES_LIMIT,
    DEFAULT_BACKUP_RUNS_LIMIT,
    JOB_TYPE_BACKUP_DEPLOYMENT_CREATE,
    JOB_TYPE_BACKUP_DEPLOYMENT_VERIFY,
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
from app.services.job_exceptions import JobAccessError
from app.services.jobs import complete_job, create_job, fail_job

TRUSTED_DOCKER_VOLUME_NAME_REGEX = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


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
    job = db.scalar(select(Job).where(Job.id == job_id))
    if job is None:
        return None

    payload = job.payload_json if isinstance(job.payload_json, dict) else {}
    raw_backup_run_id = payload.get("backup_run_id")
    if isinstance(raw_backup_run_id, str):
        try:
            return db.scalar(_base_backup_run_query().where(BackupRun.id == UUID(raw_backup_run_id)))
        except ValueError:
            return None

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
    del created_at
    return validate_backup_artifact_name(f"{deployment_name}-{run_id}.tar.gz")


def _sanitize_optional_text(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    candidate = sanitize_text(value)
    return candidate or None


def _resolve_compose_directory(deployment: Deployment) -> str | None:
    if deployment.working_directory:
        candidate = _sanitize_optional_text(deployment.working_directory)
        if candidate is not None:
            return candidate

    metadata = deployment.metadata_json if isinstance(deployment.metadata_json, dict) else {}
    runtime_result = metadata.get("last_runtime_result")
    if not isinstance(runtime_result, dict):
        return None
    details = runtime_result.get("details")
    if not isinstance(details, dict):
        return None
    return _sanitize_optional_text(details.get("working_directory"))


def _extract_named_volumes_from_mapping(metadata: dict[str, object]) -> list[dict[str, str]]:
    raw_named_volumes = metadata.get("named_volumes")
    if not isinstance(raw_named_volumes, list):
        return []

    named_volumes: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in raw_named_volumes:
        name = None
        if isinstance(item, str):
            name = item.strip()
        elif isinstance(item, dict):
            raw_name = item.get("name")
            if isinstance(raw_name, str):
                name = raw_name.strip()

        if not name or not TRUSTED_DOCKER_VOLUME_NAME_REGEX.fullmatch(name) or name in seen:
            continue
        named_volumes.append({"name": name})
        seen.add(name)

    return named_volumes


def _resolve_named_volumes(deployment: Deployment) -> list[dict[str, str]]:
    metadata = deployment.metadata_json if isinstance(deployment.metadata_json, dict) else {}
    named_volumes = _extract_named_volumes_from_mapping(metadata)
    if named_volumes:
        return named_volumes

    runtime_result = metadata.get("last_runtime_result")
    if not isinstance(runtime_result, dict):
        return []
    details = runtime_result.get("details")
    if not isinstance(details, dict):
        return []
    return _extract_named_volumes_from_mapping(details)


def _get_authenticated_backup_run(
    db: Session,
    *,
    agent_id: UUID,
    agent_token: str,
    backup_run_id: UUID,
) -> BackupRun:
    authenticate_agent(db, agent_id=agent_id, agent_token=agent_token)
    run = _get_backup_run_or_raise(db, backup_run_id)
    if run.agent_id != agent_id:
        raise JobAccessError("Backup run does not belong to the authenticated agent.")
    return run


def _get_linked_backup_job_for_run(
    db: Session,
    *,
    run: BackupRun,
    agent_id: UUID,
    job_id: UUID,
) -> Job:
    job = db.scalar(select(Job).where(Job.id == job_id))
    if job is None:
        raise BackupValidationError("Linked backup job not found.")
    if job.agent_id != agent_id:
        raise JobAccessError("Backup job does not belong to the authenticated agent.")
    if job.type not in {JOB_TYPE_BACKUP_DEPLOYMENT_CREATE, JOB_TYPE_BACKUP_DEPLOYMENT_VERIFY}:
        raise BackupValidationError("Linked job must be a backup deployment job.")
    if job.deployment_id != run.deployment_id:
        raise BackupValidationError("Linked backup job must match the backup deployment.")
    payload = job.payload_json if isinstance(job.payload_json, dict) else {}
    if str(payload.get("backup_run_id", "")).strip() != str(run.id):
        raise BackupValidationError("backup_run_id must match the linked backup job.")
    if job.type == JOB_TYPE_BACKUP_DEPLOYMENT_CREATE and (run.job_id is None or run.job_id != job_id):
        raise BackupValidationError("backup_run_id must match the linked backup job.")
    return job


def _build_backup_job_payload(run: BackupRun) -> dict[str, str]:
    return {
        "backup_run_id": str(run.id),
        "policy_id": str(run.policy_id),
        "deployment_id": str(run.deployment_id),
    }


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
    correlation_id: str | None = None,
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

    job = create_job(
        db,
        agent_id=deployment.agent_id,
        job_type=JOB_TYPE_BACKUP_DEPLOYMENT_CREATE,
        payload=_build_backup_job_payload(run),
        deployment_id=deployment.id,
        correlation_id=correlation_id,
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


def create_backup_verification_job(
    db: Session,
    *,
    run_id: UUID,
    correlation_id: str | None = None,
) -> tuple[BackupRun, Job]:
    run = _get_backup_run_or_raise(db, run_id)

    if run.status == BACKUP_STATUS_VERIFYING:
        raise BackupConflictError("Backup verification is already in progress for this run.")
    if run.status not in {
        BACKUP_STATUS_SUCCEEDED,
        BACKUP_STATUS_VERIFIED,
        BACKUP_STATUS_VERIFICATION_FAILED,
    }:
        raise BackupValidationError("Only completed backup runs with artifacts can be verified.")
    if run.artifact_path is None or run.checksum_sha256 is None:
        raise BackupValidationError("Backup run does not have a verifiable artifact.")

    now = _utc_now()
    run.status = BACKUP_STATUS_VERIFYING
    run.updated_at = now
    run.error_message = None
    run.metadata_json = {
        **(run.metadata_json or {}),
        **sanitize_json_mapping(
            {
                "last_verification_requested_at": now.isoformat().replace("+00:00", "Z"),
            }
        ),
    }
    add_backup_event(
        db,
        run.id,
        "info",
        BACKUP_EVENT_TYPE_STATUS_CHANGED,
        f"Backup run status changed to {BACKUP_STATUS_VERIFYING}",
        metadata={"status": BACKUP_STATUS_VERIFYING},
        created_at=now,
    )

    job = create_job(
        db,
        agent_id=run.agent_id,
        job_type=JOB_TYPE_BACKUP_DEPLOYMENT_VERIFY,
        payload=_build_backup_job_payload(run),
        deployment_id=run.deployment_id,
        correlation_id=correlation_id,
    )

    persisted_run = _get_backup_run_or_raise(db, run.id)
    persisted_run.metadata_json = {
        **(persisted_run.metadata_json or {}),
        **sanitize_json_mapping(
            {
                "last_verification_job_id": str(job.id),
            }
        ),
    }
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
        created_at=now + timedelta(microseconds=1),
    )
    db.commit()
    return _get_backup_run_or_raise(db, persisted_run.id), job


def get_agent_backup_run_context(
    db: Session,
    *,
    agent_id: UUID,
    agent_token: str,
    backup_run_id: UUID,
    job_id: UUID,
) -> dict[str, object]:
    run = _get_authenticated_backup_run(
        db,
        agent_id=agent_id,
        agent_token=agent_token,
        backup_run_id=backup_run_id,
    )
    job = _get_linked_backup_job_for_run(db, run=run, agent_id=agent_id, job_id=job_id)
    policy = _get_backup_policy_or_raise(db, run.policy_id)
    if job.type == JOB_TYPE_BACKUP_DEPLOYMENT_CREATE:
        deployment = _get_deployment_for_backup(db, run.deployment_id)
        compose_directory = _resolve_compose_directory(deployment)
        named_volumes = _resolve_named_volumes(deployment)
    else:
        deployment = get_deployment(db, run.deployment_id)
        if deployment is None:
            raise DeploymentNotFoundError("Deployment not found.")
        compose_directory = None
        named_volumes = []

    if policy.deployment_id != deployment.id or policy.agent_id != run.agent_id or policy.node_id != run.node_id:
        raise BackupValidationError("Backup run must match the linked deployment and policy.")

    return {
        "backup_run_id": run.id,
        "policy_id": policy.id,
        "job_id": job_id,
        "deployment_id": deployment.id,
        "deployment_name": deployment.name,
        "target_type": policy.target_type,
        "scopes": list(policy.scopes_json or []),
        "artifact_name": run.artifact_name,
        "artifact_path": run.artifact_path,
        "size_bytes": run.size_bytes,
        "checksum_sha256": run.checksum_sha256,
        "deployment_metadata": sanitize_json_mapping(deployment.metadata_json),
        "runtime": _sanitize_optional_text(deployment.runtime),
        "runtime_deployment_id": _sanitize_optional_text(deployment.runtime_deployment_id),
        "compose_directory": compose_directory,
        "named_volumes": named_volumes,
    }


def complete_agent_backup_run(
    db: Session,
    *,
    agent_id: UUID,
    agent_token: str,
    backup_run_id: UUID,
    job_id: UUID,
    result: dict[str, object],
) -> Job:
    run = _get_authenticated_backup_run(
        db,
        agent_id=agent_id,
        agent_token=agent_token,
        backup_run_id=backup_run_id,
    )
    _get_linked_backup_job_for_run(db, run=run, agent_id=agent_id, job_id=job_id)
    return complete_job(
        db,
        agent_id=agent_id,
        agent_token=agent_token,
        job_id=job_id,
        result=sanitize_json_mapping(result),
    )


def fail_agent_backup_run(
    db: Session,
    *,
    agent_id: UUID,
    agent_token: str,
    backup_run_id: UUID,
    job_id: UUID,
    error_message: str,
) -> Job:
    run = _get_authenticated_backup_run(
        db,
        agent_id=agent_id,
        agent_token=agent_token,
        backup_run_id=backup_run_id,
    )
    _get_linked_backup_job_for_run(db, run=run, agent_id=agent_id, job_id=job_id)
    return fail_job(
        db,
        agent_id=agent_id,
        agent_token=agent_token,
        job_id=job_id,
        error_message=error_message,
    )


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


def mark_backup_run_verifying(db: Session, backup_run_id: UUID) -> BackupRun:
    run = _get_backup_run_or_raise(db, backup_run_id)
    if run.status == BACKUP_STATUS_VERIFYING:
        return run

    now = _utc_now()
    run.status = BACKUP_STATUS_VERIFYING
    run.updated_at = now
    run.error_message = None
    run.metadata_json = {
        **(run.metadata_json or {}),
        **sanitize_json_mapping(
            {
                "last_verification_started_at": now.isoformat().replace("+00:00", "Z"),
            }
        ),
    }
    add_backup_event(
        db,
        run.id,
        "info",
        BACKUP_EVENT_TYPE_STATUS_CHANGED,
        f"Backup run status changed to {BACKUP_STATUS_VERIFYING}",
        metadata={"status": BACKUP_STATUS_VERIFYING},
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


def mark_backup_run_verified(
    db: Session,
    backup_run_id: UUID,
    *,
    result: dict[str, object] | None = None,
) -> BackupRun:
    run = _get_backup_run_or_raise(db, backup_run_id)
    now = _utc_now()
    sanitized_result = sanitize_json_mapping(result)
    run.status = BACKUP_STATUS_VERIFIED
    run.updated_at = now
    run.error_message = None
    run.metadata_json = {
        **(run.metadata_json or {}),
        **sanitize_json_mapping({"last_verification_result": sanitized_result}),
    }
    add_backup_event(
        db,
        run.id,
        "info",
        BACKUP_EVENT_TYPE_RUNTIME_REPORTED,
        str(sanitized_result.get("message", "Backup artifact verified")),
        metadata={"result": sanitized_result},
        created_at=now,
    )
    add_backup_event(
        db,
        run.id,
        "info",
        BACKUP_EVENT_TYPE_STATUS_CHANGED,
        f"Backup run status changed to {BACKUP_STATUS_VERIFIED}",
        metadata={"status": BACKUP_STATUS_VERIFIED},
        created_at=now + timedelta(microseconds=1),
    )
    db.commit()
    return _get_backup_run_or_raise(db, run.id)


def mark_backup_run_verification_failed(
    db: Session,
    backup_run_id: UUID,
    *,
    error_message: str,
) -> BackupRun:
    run = _get_backup_run_or_raise(db, backup_run_id)
    now = _utc_now()
    sanitized_error = sanitize_text(error_message)
    run.status = BACKUP_STATUS_VERIFICATION_FAILED
    run.updated_at = now
    run.error_message = sanitized_error
    run.metadata_json = {
        **(run.metadata_json or {}),
        **sanitize_json_mapping({"last_verification_error": sanitized_error}),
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
        f"Backup run status changed to {BACKUP_STATUS_VERIFICATION_FAILED}",
        metadata={"status": BACKUP_STATUS_VERIFICATION_FAILED},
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
    if job.type == JOB_TYPE_BACKUP_DEPLOYMENT_VERIFY:
        return mark_backup_run_verifying(db, run.id)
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
        if job.type == JOB_TYPE_BACKUP_DEPLOYMENT_VERIFY:
            return mark_backup_run_verified(db, run.id, result=result)
        return mark_backup_run_succeeded(db, run.id, result=result)
    if error_message is not None:
        if job.type == JOB_TYPE_BACKUP_DEPLOYMENT_VERIFY:
            return mark_backup_run_verification_failed(db, run.id, error_message=error_message)
        return mark_backup_run_failed(db, run.id, error_message=error_message)
    return None


def sync_backup_job_cancelled(db: Session, job: Job) -> BackupRun | None:
    run = _get_backup_run_for_job(db, job.id)
    if run is None:
        return None
    if job.type == JOB_TYPE_BACKUP_DEPLOYMENT_VERIFY:
        return mark_backup_run_verification_failed(db, run.id, error_message="Backup verification job cancelled.")
    return mark_backup_run_cancelled(db, run.id)


def sync_backup_job_rejected(db: Session, job: Job, reason: str) -> BackupRun | None:
    run = _get_backup_run_for_job(db, job.id)
    if run is None:
        return None
    if job.type == JOB_TYPE_BACKUP_DEPLOYMENT_VERIFY:
        return mark_backup_run_verification_failed(db, run.id, error_message=reason)
    return mark_backup_run_failed(db, run.id, error_message=reason)
