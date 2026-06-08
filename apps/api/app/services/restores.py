from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.security import sanitize_json_mapping, sanitize_text
from app.models.agent import Agent
from app.models.backup_run import BackupRun
from app.models.deployment import Deployment
from app.models.job import Job
from app.models.restore_event import RestoreEvent
from app.models.restore_run import RestoreRun
from app.services.backup_exceptions import BackupNotFoundError
from app.services.backup_constants import (
    BACKUP_STATUS_SUCCEEDED,
    BACKUP_STATUS_VERIFIED,
)
from app.services.agents import AgentNotFoundError, authenticate_agent
from app.services.deployment_constants import (
    DEPLOYMENT_EVENT_TYPE_CREATED,
    DEPLOYMENT_EVENT_TYPE_RUNTIME_REPORTED,
    DEPLOYMENT_EVENT_TYPE_STATUS_CHANGED,
    DEPLOYMENT_RUNTIME_DOCKER_COMPOSE,
    DEPLOYMENT_STATUS_REMOVED,
    DEPLOYMENT_STATUS_RUNNING,
)
from app.services.deployments import add_deployment_event
from app.services.job_exceptions import JobAccessError
from app.services.job_constants import JOB_STATUS_DISPATCHED, JOB_STATUS_RUNNING
from app.services.jobs import complete_job, create_job, fail_job
from app.services.restore_constants import (
    DEFAULT_RESTORE_RUNS_LIMIT,
    JOB_TYPE_RESTORE_DEPLOYMENT_CREATE_NEW,
    RESTORE_EVENT_TYPE_CREATED,
    RESTORE_EVENT_TYPE_ERROR,
    RESTORE_EVENT_TYPE_JOB_CREATED,
    RESTORE_EVENT_TYPE_RUNTIME_REPORTED,
    RESTORE_EVENT_TYPE_STATUS_CHANGED,
    RESTORE_MODE_RESTORE_AS_NEW_DEPLOYMENT,
    RESTORE_STATUS_CANCELLED,
    RESTORE_STATUS_FAILED,
    RESTORE_STATUS_QUEUED,
    RESTORE_STATUS_RUNNING,
    RESTORE_STATUS_SUCCEEDED,
    RESTORE_STATUS_VALIDATION_FAILED,
)
from app.services.restore_exceptions import (
    RestoreConflictError,
    RestoreNotFoundError,
    RestoreValidationError,
)
from app.services.restore_rules import (
    normalize_restore_runs_limit,
    validate_restore_deployment_name,
    validate_restore_event_level,
    validate_restore_event_type,
    validate_restore_mode,
    validate_restore_status,
)
from app.templates.registry import get_app_template

RESTORE_ELIGIBLE_BACKUP_STATUSES = {
    BACKUP_STATUS_SUCCEEDED,
    BACKUP_STATUS_VERIFIED,
}
RESTORE_ACTIVE_STATUSES = {
    RESTORE_STATUS_QUEUED,
    RESTORE_STATUS_RUNNING,
}


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _base_restore_run_query():
    return select(RestoreRun).options(
        selectinload(RestoreRun.backup_run),
        selectinload(RestoreRun.target_agent),
        selectinload(RestoreRun.target_node),
    )


def _get_restore_run_or_raise(db: Session, restore_run_id: UUID) -> RestoreRun:
    run = db.scalar(_base_restore_run_query().where(RestoreRun.id == restore_run_id))
    if run is None:
        raise RestoreNotFoundError("Restore run not found.")
    return run


def _get_backup_run_or_raise(db: Session, backup_run_id: UUID) -> BackupRun:
    run = db.scalar(
        select(BackupRun)
        .options(selectinload(BackupRun.deployment))
        .where(BackupRun.id == backup_run_id)
    )
    if run is None:
        raise BackupNotFoundError("Backup run not found.")
    return run


def _get_target_agent_or_raise(db: Session, target_agent_id: UUID) -> Agent:
    agent = db.scalar(
        select(Agent)
        .options(selectinload(Agent.node))
        .where(Agent.id == target_agent_id)
    )
    if agent is None:
        raise AgentNotFoundError("Agent not found.")
    return agent


def _get_restore_run_for_job(db: Session, job_id: UUID) -> RestoreRun | None:
    job = db.scalar(select(Job).where(Job.id == job_id))
    if job is None:
        return None

    payload = job.payload_json if isinstance(job.payload_json, dict) else {}
    raw_restore_run_id = payload.get("restore_run_id")
    if isinstance(raw_restore_run_id, str):
        try:
            return db.scalar(_base_restore_run_query().where(RestoreRun.id == UUID(raw_restore_run_id)))
        except ValueError:
            return None

    return db.scalar(_base_restore_run_query().where(RestoreRun.job_id == job_id))


def _sanitize_optional_text(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    candidate = sanitize_text(value)
    return candidate or None


def _ensure_restore_run_can_start(run: RestoreRun) -> None:
    if run.status == RESTORE_STATUS_RUNNING:
        return
    if run.status != RESTORE_STATUS_QUEUED:
        raise RestoreConflictError(
            f"Restore run cannot transition to {RESTORE_STATUS_RUNNING} from {run.status}."
        )


def _ensure_restore_run_is_active(run: RestoreRun, *, action: str) -> None:
    if run.status not in RESTORE_ACTIVE_STATUSES:
        raise RestoreConflictError(f"Restore run cannot {action} from {run.status} status.")


def _get_authenticated_restore_run(
    db: Session,
    *,
    agent_id: UUID,
    agent_token: str,
    restore_run_id: UUID,
) -> RestoreRun:
    authenticate_agent(db, agent_id=agent_id, agent_token=agent_token)
    run = _get_restore_run_or_raise(db, restore_run_id)
    if run.target_agent_id != agent_id:
        raise JobAccessError("Restore run does not belong to the authenticated agent.")
    return run


def _get_linked_restore_job_for_run(
    db: Session,
    *,
    run: RestoreRun,
    agent_id: UUID,
    job_id: UUID,
) -> Job:
    job = db.scalar(select(Job).where(Job.id == job_id))
    if job is None:
        raise RestoreValidationError("Linked restore job not found.")
    if job.agent_id != agent_id:
        raise JobAccessError("Restore job does not belong to the authenticated agent.")
    if job.type != JOB_TYPE_RESTORE_DEPLOYMENT_CREATE_NEW:
        raise RestoreValidationError("Linked job must be a restore deployment job.")
    if run.job_id is None or run.job_id != job_id:
        raise RestoreValidationError("restore_run_id must match the linked restore job.")

    payload = job.payload_json if isinstance(job.payload_json, dict) else {}
    if str(payload.get("restore_run_id", "")).strip() != str(run.id):
        raise RestoreValidationError("restore_run_id must match the linked restore job.")
    if str(payload.get("backup_run_id", "")).strip() != str(run.backup_run_id):
        raise RestoreValidationError("backup_run_id must match the linked restore job.")
    if str(payload.get("new_deployment_name", "")).strip() != run.new_deployment_name:
        raise RestoreValidationError("new_deployment_name must match the linked restore job.")
    return job


def _build_restore_job_payload(run: RestoreRun) -> dict[str, str]:
    return {
        "restore_run_id": str(run.id),
        "backup_run_id": str(run.backup_run_id),
        "new_deployment_name": run.new_deployment_name,
    }


def _ensure_backup_run_is_restore_eligible(backup_run: BackupRun) -> None:
    if backup_run.status not in RESTORE_ELIGIBLE_BACKUP_STATUSES:
        raise RestoreValidationError("Only succeeded or verified backup runs can be restored.")
    if not isinstance(backup_run.artifact_name, str) or not backup_run.artifact_name.strip():
        raise RestoreValidationError("Backup run does not have restoreable artifact metadata.")
    if backup_run.artifact_path is None or not str(backup_run.artifact_path).strip():
        raise RestoreValidationError("Backup run does not have restoreable artifact metadata.")


def _ensure_target_agent_is_eligible(*, backup_run: BackupRun, target_agent: Agent) -> None:
    if backup_run.agent_id != target_agent.id or backup_run.node_id != target_agent.node_id:
        raise RestoreValidationError("Cross-node restore is not supported in Stage 12B.")


def _ensure_no_duplicate_active_deployment_name(
    db: Session,
    *,
    target_agent: Agent,
    new_deployment_name: str,
) -> None:
    duplicate = db.scalar(
        select(Deployment.id).where(
            Deployment.agent_id == target_agent.id,
            Deployment.node_id == target_agent.node_id,
            Deployment.name == new_deployment_name,
            Deployment.status != DEPLOYMENT_STATUS_REMOVED,
        )
    )
    if duplicate is not None:
        raise RestoreConflictError(
            "A non-removed deployment with this name already exists for the target agent."
        )


def _resolve_source_deployment_or_raise(backup_run: BackupRun) -> Deployment:
    deployment = backup_run.deployment
    if deployment is None:
        raise RestoreValidationError("Source deployment metadata is not available for this backup run.")
    return deployment


def _validate_restore_completion_result(run: RestoreRun, result: dict[str, object]) -> dict[str, object]:
    runtime = str(result.get("runtime", "")).strip()
    if runtime != DEPLOYMENT_RUNTIME_DOCKER_COMPOSE:
        raise RestoreValidationError("Only docker_compose restore results are supported in Stage 12C.")

    target_status = str(result.get("target_deployment_status", "")).strip()
    if target_status != DEPLOYMENT_STATUS_RUNNING:
        raise RestoreValidationError("Restored deployment must report running status.")

    template_id = _sanitize_optional_text(result.get("template_id"))
    if template_id is None:
        raise RestoreValidationError("template_id is required.")
    template = get_app_template(template_id)
    if template is None:
        raise RestoreValidationError("Unknown app template.")

    runtime_deployment_id = _sanitize_optional_text(result.get("runtime_deployment_id"))
    if runtime_deployment_id is None:
        raise RestoreValidationError("runtime_deployment_id is required.")
    if runtime_deployment_id != run.new_deployment_name:
        raise RestoreValidationError("runtime_deployment_id must match the requested new deployment name.")

    working_directory = _sanitize_optional_text(result.get("working_directory"))
    if working_directory is not None:
        normalized_working_directory = working_directory.replace("\\", "/").rstrip("/")
        expected_suffix = f"/compose/{run.new_deployment_name}"
        if not normalized_working_directory.endswith(expected_suffix):
            raise RestoreValidationError(
                "working_directory must end with /compose/<new_deployment_name>."
            )

    ports = result.get("ports") if isinstance(result.get("ports"), list) else []
    services = result.get("services") if isinstance(result.get("services"), list) else []
    named_volumes = result.get("named_volumes") if isinstance(result.get("named_volumes"), list) else []
    volume_restore_status = _sanitize_optional_text(result.get("volume_restore_status")) or "skipped"
    if volume_restore_status not in {"skipped", "restored"}:
        raise RestoreValidationError("Unsupported volume_restore_status.")

    return {
        "template": template,
        "template_id": template.id,
        "runtime": runtime,
        "target_deployment_status": target_status,
        "runtime_deployment_id": runtime_deployment_id,
        "working_directory": working_directory,
        "ports": sanitize_json_mapping({"ports": ports}).get("ports", []),
        "services": sanitize_json_mapping({"services": services}).get("services", []),
        "named_volumes": sanitize_json_mapping({"named_volumes": named_volumes}).get("named_volumes", []),
        "volume_restore_status": volume_restore_status,
        "volume_restore_message": _sanitize_optional_text(result.get("volume_restore_message")),
        "message": _sanitize_optional_text(result.get("message")) or "Restore completed successfully.",
    }


def _build_restored_deployment_metadata(
    *,
    run: RestoreRun,
    validated_result: dict[str, object],
) -> dict[str, object]:
    template = validated_result["template"]
    ports = validated_result["ports"]
    services = validated_result["services"]
    named_volumes = validated_result["named_volumes"]
    return sanitize_json_mapping(
        {
            "template_id": template.id,
            "template_name": template.name,
            "template_version": template.version,
            "default_ports": [port.model_dump(mode="json") for port in template.default_ports],
            "named_volumes": named_volumes,
            "restored_from_backup_run_id": str(run.backup_run_id),
            "restored_from_restore_run_id": str(run.id),
            "volume_restore_status": validated_result["volume_restore_status"],
            "volume_restore_message": validated_result["volume_restore_message"],
            "last_runtime_result": {
                "message": validated_result["message"],
                "runtime": validated_result["runtime"],
                "status": validated_result["target_deployment_status"],
                "details": {
                    "template_id": template.id,
                    "runtime_deployment_id": validated_result["runtime_deployment_id"],
                    "working_directory": validated_result["working_directory"],
                    "ports": ports,
                    "services": services,
                    "named_volumes": named_volumes,
                    "volume_restore_status": validated_result["volume_restore_status"],
                    "volume_restore_message": validated_result["volume_restore_message"],
                },
            },
        }
    )


def _create_or_update_restore_target_deployment(
    db: Session,
    *,
    run: RestoreRun,
    result: dict[str, object],
) -> Deployment:
    validated_result = _validate_restore_completion_result(run, result)
    now = _utc_now()

    deployment: Deployment | None = None
    created = False
    if run.target_deployment_id is not None:
        deployment = db.scalar(select(Deployment).where(Deployment.id == run.target_deployment_id))
        if deployment is None:
            raise RestoreValidationError("Linked target deployment could not be found.")
    else:
        duplicate = db.scalar(
            select(Deployment).where(
                Deployment.agent_id == run.target_agent_id,
                Deployment.node_id == run.target_node_id,
                Deployment.name == run.new_deployment_name,
                Deployment.status != DEPLOYMENT_STATUS_REMOVED,
            )
        )
        if duplicate is not None:
            raise RestoreConflictError(
                "A non-removed deployment with this name already exists for the target agent."
            )
        deployment = Deployment(
            node_id=run.target_node_id,
            agent_id=run.target_agent_id,
            name=run.new_deployment_name,
            runtime=DEPLOYMENT_RUNTIME_DOCKER_COMPOSE,
            status=DEPLOYMENT_STATUS_RUNNING,
            runtime_deployment_id=str(validated_result["runtime_deployment_id"]),
            working_directory=validated_result["working_directory"],
            metadata_json={},
            created_at=now,
            updated_at=now,
            last_seen_at=now,
            removed_at=None,
        )
        db.add(deployment)
        db.flush()
        created = True

    previous_status = deployment.status
    deployment.runtime = DEPLOYMENT_RUNTIME_DOCKER_COMPOSE
    deployment.status = DEPLOYMENT_STATUS_RUNNING
    deployment.runtime_deployment_id = str(validated_result["runtime_deployment_id"])
    deployment.working_directory = validated_result["working_directory"]
    deployment.metadata_json = _build_restored_deployment_metadata(run=run, validated_result=validated_result)
    deployment.updated_at = now
    deployment.last_seen_at = now
    deployment.removed_at = None

    run.target_deployment_id = deployment.id
    run.updated_at = now
    run.metadata_json = {
        **(run.metadata_json or {}),
        **sanitize_json_mapping(
            {
                "target_deployment_id": str(deployment.id),
                "target_deployment_name": deployment.name,
                "target_runtime_deployment_id": deployment.runtime_deployment_id,
            }
        ),
    }

    if run.job_id is not None:
        linked_job = db.scalar(select(Job).where(Job.id == run.job_id))
        if linked_job is not None and linked_job.deployment_id is None:
            linked_job.deployment_id = deployment.id
            linked_job.updated_at = now

    if created:
        add_deployment_event(
            db,
            deployment.id,
            "info",
            DEPLOYMENT_EVENT_TYPE_CREATED,
            "Restored deployment record created",
            metadata={
                "status": DEPLOYMENT_STATUS_RUNNING,
                "restore_run_id": str(run.id),
                "backup_run_id": str(run.backup_run_id),
            },
            created_at=now,
        )

    add_deployment_event(
        db,
        deployment.id,
        "info",
        DEPLOYMENT_EVENT_TYPE_RUNTIME_REPORTED,
        "Restore runtime reported restored deployment running",
        metadata={
            "restore_run_id": str(run.id),
            "backup_run_id": str(run.backup_run_id),
            "result": sanitize_json_mapping(result),
        },
        created_at=now + timedelta(microseconds=1 if created else 0),
    )

    if created or previous_status != DEPLOYMENT_STATUS_RUNNING:
        add_deployment_event(
            db,
            deployment.id,
            "info",
            DEPLOYMENT_EVENT_TYPE_STATUS_CHANGED,
            f"Deployment status changed to {DEPLOYMENT_STATUS_RUNNING}",
            metadata={
                "status": DEPLOYMENT_STATUS_RUNNING,
                "restore_run_id": str(run.id),
            },
            created_at=now + timedelta(microseconds=2 if created else 1),
        )
    return deployment


def list_restore_runs(
    db: Session,
    *,
    backup_run_id: UUID | None = None,
    target_agent_id: UUID | None = None,
    status: str | None = None,
    limit: int = DEFAULT_RESTORE_RUNS_LIMIT,
) -> list[RestoreRun]:
    query = _base_restore_run_query()
    if backup_run_id is not None:
        query = query.where(RestoreRun.backup_run_id == backup_run_id)
    if target_agent_id is not None:
        query = query.where(RestoreRun.target_agent_id == target_agent_id)
    if status is not None:
        validate_restore_status(status)
        query = query.where(RestoreRun.status == status)

    query = query.order_by(
        RestoreRun.created_at.desc(),
        RestoreRun.updated_at.desc(),
        RestoreRun.id.desc(),
    ).limit(normalize_restore_runs_limit(limit))
    return list(db.scalars(query).all())


def get_restore_run(db: Session, restore_run_id: UUID) -> RestoreRun | None:
    return db.scalar(_base_restore_run_query().where(RestoreRun.id == restore_run_id))


def get_restore_run_events(db: Session, restore_run_id: UUID) -> list[RestoreEvent]:
    _get_restore_run_or_raise(db, restore_run_id)
    return list(
        db.scalars(
            select(RestoreEvent)
            .where(RestoreEvent.restore_run_id == restore_run_id)
            .order_by(RestoreEvent.created_at.asc(), RestoreEvent.id.asc())
        ).all()
    )


def add_restore_event(
    db: Session,
    restore_run_id: UUID,
    level: str,
    event_type: str,
    message: str,
    metadata: dict[str, object] | None = None,
    *,
    created_at: datetime | None = None,
) -> RestoreEvent:
    _get_restore_run_or_raise(db, restore_run_id)
    validate_restore_event_level(level)
    validate_restore_event_type(event_type)
    event = RestoreEvent(
        restore_run_id=restore_run_id,
        level=level,
        event_type=event_type,
        message=sanitize_text(message),
        metadata_json=sanitize_json_mapping(metadata),
        created_at=created_at or _utc_now(),
    )
    db.add(event)
    db.flush()
    return event


def create_restore_run(
    db: Session,
    *,
    backup_run_id: UUID,
    target_agent_id: UUID,
    new_deployment_name: str,
    mode: str = RESTORE_MODE_RESTORE_AS_NEW_DEPLOYMENT,
    correlation_id: str | None = None,
) -> tuple[RestoreRun, Job]:
    backup_run = _get_backup_run_or_raise(db, backup_run_id)
    _ensure_backup_run_is_restore_eligible(backup_run)

    validated_mode = validate_restore_mode(mode)
    validated_name = validate_restore_deployment_name(new_deployment_name)
    target_agent = _get_target_agent_or_raise(db, target_agent_id)
    _ensure_target_agent_is_eligible(backup_run=backup_run, target_agent=target_agent)
    _ensure_no_duplicate_active_deployment_name(
        db,
        target_agent=target_agent,
        new_deployment_name=validated_name,
    )

    now = _utc_now()
    run = RestoreRun(
        backup_run_id=backup_run.id,
        source_deployment_id=backup_run.deployment_id,
        target_deployment_id=None,
        target_agent_id=target_agent.id,
        target_node_id=target_agent.node_id,
        job_id=None,
        mode=validated_mode,
        new_deployment_name=validated_name,
        status=RESTORE_STATUS_QUEUED,
        artifact_name=backup_run.artifact_name,
        artifact_path=sanitize_text(backup_run.artifact_path) if backup_run.artifact_path else None,
        started_at=None,
        completed_at=None,
        created_at=now,
        updated_at=now,
        error_message=None,
        metadata_json=sanitize_json_mapping(
            {
                "source_backup_status": backup_run.status,
                "source_agent_id": str(backup_run.agent_id),
                "source_node_id": str(backup_run.node_id),
                "requested_mode": validated_mode,
                "new_deployment_name": validated_name,
            }
        ),
    )
    db.add(run)
    db.flush()
    add_restore_event(
        db,
        run.id,
        "info",
        RESTORE_EVENT_TYPE_CREATED,
        "Restore run record created",
        metadata={"status": RESTORE_STATUS_QUEUED},
        created_at=now,
    )

    job = create_job(
        db,
        agent_id=target_agent.id,
        job_type=JOB_TYPE_RESTORE_DEPLOYMENT_CREATE_NEW,
        payload=_build_restore_job_payload(run),
        deployment_id=None,
        correlation_id=correlation_id,
    )

    persisted_run = _get_restore_run_or_raise(db, run.id)
    persisted_run.job_id = job.id
    persisted_run.updated_at = _utc_now()
    add_restore_event(
        db,
        persisted_run.id,
        "info",
        RESTORE_EVENT_TYPE_JOB_CREATED,
        f"Queued restore job {job.type}",
        metadata={
            "job_id": str(job.id),
            "job_type": job.type,
            "job_status": job.status,
        },
    )
    db.commit()
    return _get_restore_run_or_raise(db, persisted_run.id), job


def create_restore_run_from_backup_as_new(
    db: Session,
    *,
    backup_run_id: UUID,
    target_agent_id: UUID,
    new_deployment_name: str,
    correlation_id: str | None = None,
) -> tuple[RestoreRun, Job]:
    return create_restore_run(
        db,
        backup_run_id=backup_run_id,
        target_agent_id=target_agent_id,
        new_deployment_name=new_deployment_name,
        mode=RESTORE_MODE_RESTORE_AS_NEW_DEPLOYMENT,
        correlation_id=correlation_id,
    )


def get_agent_restore_run_context(
    db: Session,
    *,
    agent_id: UUID,
    agent_token: str,
    restore_run_id: UUID,
    job_id: UUID,
) -> dict[str, object]:
    run = _get_authenticated_restore_run(
        db,
        agent_id=agent_id,
        agent_token=agent_token,
        restore_run_id=restore_run_id,
    )
    _get_linked_restore_job_for_run(db, run=run, agent_id=agent_id, job_id=job_id)
    backup_run = _get_backup_run_or_raise(db, run.backup_run_id)
    _ensure_backup_run_is_restore_eligible(backup_run)
    source_deployment = _resolve_source_deployment_or_raise(backup_run)

    return {
        "restore_run_id": run.id,
        "backup_run_id": backup_run.id,
        "job_id": job_id,
        "source_deployment_id": source_deployment.id,
        "source_deployment_name": source_deployment.name,
        "target_agent_id": run.target_agent_id,
        "target_node_id": run.target_node_id,
        "new_deployment_name": run.new_deployment_name,
        "restore_mode": run.mode,
        "artifact_name": backup_run.artifact_name,
        "artifact_path": backup_run.artifact_path,
        "size_bytes": backup_run.size_bytes,
        "checksum_sha256": backup_run.checksum_sha256,
        "source_deployment_metadata": sanitize_json_mapping(source_deployment.metadata_json),
    }


def start_agent_restore_run(
    db: Session,
    *,
    agent_id: UUID,
    agent_token: str,
    restore_run_id: UUID,
    job_id: UUID,
) -> RestoreRun:
    run = _get_authenticated_restore_run(
        db,
        agent_id=agent_id,
        agent_token=agent_token,
        restore_run_id=restore_run_id,
    )
    job = _get_linked_restore_job_for_run(db, run=run, agent_id=agent_id, job_id=job_id)
    if job.status not in {JOB_STATUS_DISPATCHED, JOB_STATUS_RUNNING}:
        raise RestoreValidationError("Restore job must be dispatched or running before restore start.")
    return mark_restore_run_running(db, run.id)


def complete_agent_restore_run(
    db: Session,
    *,
    agent_id: UUID,
    agent_token: str,
    restore_run_id: UUID,
    job_id: UUID,
    result: dict[str, object],
) -> Job:
    run = _get_authenticated_restore_run(
        db,
        agent_id=agent_id,
        agent_token=agent_token,
        restore_run_id=restore_run_id,
    )
    _ensure_restore_run_is_active(run, action="complete")
    _get_linked_restore_job_for_run(db, run=run, agent_id=agent_id, job_id=job_id)
    _create_or_update_restore_target_deployment(db, run=run, result=result)
    try:
        return complete_job(
            db,
            agent_id=agent_id,
            agent_token=agent_token,
            job_id=job_id,
            result=sanitize_json_mapping(result),
        )
    except Exception:
        db.rollback()
        raise


def fail_agent_restore_run(
    db: Session,
    *,
    agent_id: UUID,
    agent_token: str,
    restore_run_id: UUID,
    job_id: UUID,
    error_message: str,
) -> Job:
    run = _get_authenticated_restore_run(
        db,
        agent_id=agent_id,
        agent_token=agent_token,
        restore_run_id=restore_run_id,
    )
    _ensure_restore_run_is_active(run, action="fail")
    _get_linked_restore_job_for_run(db, run=run, agent_id=agent_id, job_id=job_id)
    return fail_job(
        db,
        agent_id=agent_id,
        agent_token=agent_token,
        job_id=job_id,
        error_message=error_message,
    )


def mark_restore_run_running(db: Session, restore_run_id: UUID) -> RestoreRun:
    run = _get_restore_run_or_raise(db, restore_run_id)
    _ensure_restore_run_can_start(run)
    if run.status == RESTORE_STATUS_RUNNING:
        return run

    now = _utc_now()
    run.status = RESTORE_STATUS_RUNNING
    run.started_at = run.started_at or now
    run.updated_at = now
    add_restore_event(
        db,
        run.id,
        "info",
        RESTORE_EVENT_TYPE_STATUS_CHANGED,
        f"Restore run status changed to {RESTORE_STATUS_RUNNING}",
        metadata={"status": RESTORE_STATUS_RUNNING},
        created_at=now,
    )
    db.commit()
    return _get_restore_run_or_raise(db, run.id)


def mark_restore_run_succeeded(
    db: Session,
    restore_run_id: UUID,
    *,
    result: dict[str, object] | None = None,
) -> RestoreRun:
    run = _get_restore_run_or_raise(db, restore_run_id)
    _ensure_restore_run_is_active(run, action="complete")
    now = _utc_now()
    sanitized_result = sanitize_json_mapping(result)
    run.status = RESTORE_STATUS_SUCCEEDED
    run.started_at = run.started_at or now
    run.completed_at = now
    run.updated_at = now
    run.error_message = None
    run.metadata_json = {
        **(run.metadata_json or {}),
        **sanitize_json_mapping({"last_restore_result": sanitized_result}),
    }
    add_restore_event(
        db,
        run.id,
        "info",
        RESTORE_EVENT_TYPE_RUNTIME_REPORTED,
        str(sanitized_result.get("message", "Restore run succeeded")),
        metadata={"result": sanitized_result},
        created_at=now,
    )
    add_restore_event(
        db,
        run.id,
        "info",
        RESTORE_EVENT_TYPE_STATUS_CHANGED,
        f"Restore run status changed to {RESTORE_STATUS_SUCCEEDED}",
        metadata={"status": RESTORE_STATUS_SUCCEEDED},
        created_at=now + timedelta(microseconds=1),
    )
    db.commit()
    return _get_restore_run_or_raise(db, run.id)


def mark_restore_run_failed(
    db: Session,
    restore_run_id: UUID,
    *,
    error_message: str,
) -> RestoreRun:
    run = _get_restore_run_or_raise(db, restore_run_id)
    _ensure_restore_run_is_active(run, action="fail")
    now = _utc_now()
    sanitized_error = sanitize_text(error_message)
    run.status = RESTORE_STATUS_FAILED
    run.started_at = run.started_at or now
    run.completed_at = now
    run.updated_at = now
    run.error_message = sanitized_error
    run.metadata_json = {
        **(run.metadata_json or {}),
        **sanitize_json_mapping({"last_restore_error": sanitized_error}),
    }
    add_restore_event(
        db,
        run.id,
        "error",
        RESTORE_EVENT_TYPE_ERROR,
        sanitized_error,
        metadata={"error_message": sanitized_error},
        created_at=now,
    )
    add_restore_event(
        db,
        run.id,
        "error",
        RESTORE_EVENT_TYPE_STATUS_CHANGED,
        f"Restore run status changed to {RESTORE_STATUS_FAILED}",
        metadata={"status": RESTORE_STATUS_FAILED},
        created_at=now + timedelta(microseconds=1),
    )
    db.commit()
    return _get_restore_run_or_raise(db, run.id)


def mark_restore_run_cancelled(db: Session, restore_run_id: UUID) -> RestoreRun:
    run = _get_restore_run_or_raise(db, restore_run_id)
    _ensure_restore_run_is_active(run, action="cancel")
    now = _utc_now()
    run.status = RESTORE_STATUS_CANCELLED
    run.started_at = run.started_at or now
    run.completed_at = now
    run.updated_at = now
    add_restore_event(
        db,
        run.id,
        "warning",
        RESTORE_EVENT_TYPE_STATUS_CHANGED,
        f"Restore run status changed to {RESTORE_STATUS_CANCELLED}",
        metadata={"status": RESTORE_STATUS_CANCELLED},
        created_at=now,
    )
    db.commit()
    return _get_restore_run_or_raise(db, run.id)


def mark_restore_run_validation_failed(
    db: Session,
    restore_run_id: UUID,
    *,
    error_message: str,
) -> RestoreRun:
    run = _get_restore_run_or_raise(db, restore_run_id)
    _ensure_restore_run_is_active(run, action="reject")
    now = _utc_now()
    sanitized_error = sanitize_text(error_message)
    run.status = RESTORE_STATUS_VALIDATION_FAILED
    run.started_at = run.started_at or now
    run.completed_at = now
    run.updated_at = now
    run.error_message = sanitized_error
    run.metadata_json = {
        **(run.metadata_json or {}),
        **sanitize_json_mapping({"last_restore_validation_error": sanitized_error}),
    }
    add_restore_event(
        db,
        run.id,
        "error",
        RESTORE_EVENT_TYPE_ERROR,
        sanitized_error,
        metadata={"error_message": sanitized_error},
        created_at=now,
    )
    add_restore_event(
        db,
        run.id,
        "error",
        RESTORE_EVENT_TYPE_STATUS_CHANGED,
        f"Restore run status changed to {RESTORE_STATUS_VALIDATION_FAILED}",
        metadata={"status": RESTORE_STATUS_VALIDATION_FAILED},
        created_at=now + timedelta(microseconds=1),
    )
    db.commit()
    return _get_restore_run_or_raise(db, run.id)


def sync_restore_job_started(db: Session, job: Job) -> RestoreRun | None:
    run = _get_restore_run_for_job(db, job.id)
    if run is None:
        return None
    return mark_restore_run_running(db, run.id)


def sync_restore_job_terminal_state(
    db: Session,
    job: Job,
    *,
    succeeded: bool,
    result: dict[str, object] | None = None,
    error_message: str | None = None,
) -> RestoreRun | None:
    run = _get_restore_run_for_job(db, job.id)
    if run is None:
        return None
    if succeeded:
        return mark_restore_run_succeeded(db, run.id, result=result)
    if error_message is not None:
        return mark_restore_run_failed(db, run.id, error_message=error_message)
    return None


def sync_restore_job_cancelled(db: Session, job: Job) -> RestoreRun | None:
    run = _get_restore_run_for_job(db, job.id)
    if run is None:
        return None
    return mark_restore_run_cancelled(db, run.id)


def sync_restore_job_rejected(db: Session, job: Job, reason: str) -> RestoreRun | None:
    run = _get_restore_run_for_job(db, job.id)
    if run is None:
        return None
    return mark_restore_run_validation_failed(db, run.id, error_message=reason)
