from typing import Any

from pydantic import ValidationError

from forgebox_agent.backup import (
    BACKUP_JOB_TYPES,
    BackupCreateRunJobPayload,
    BackupVerifyRunJobPayload,
    BackupRequest,
    JOB_TYPE_BACKUP_DEPLOYMENT_CREATE,
    JOB_TYPE_BACKUP_DEPLOYMENT_VERIFY,
)
from forgebox_agent.restore import (
    JOB_TYPE_RESTORE_DEPLOYMENT_CREATE_NEW,
    RESTORE_JOB_TYPES,
    RestoreCreateRunJobPayload,
)
from forgebox_agent.templates import get_template, validate_template_deployment_name

JOB_TYPE_AGENT_PING = "agent.ping"
JOB_TYPE_AGENT_COLLECT_METRICS_ONCE = "agent.collect_metrics_once"
JOB_TYPE_AGENT_SELF_CHECK = "agent.self_check"
JOB_TYPE_RUNTIME_CAPABILITIES_INSPECT = "runtime.capabilities.inspect"
JOB_TYPE_RUNTIME_COMPOSE_DEPLOY_SMOKE_APP = "runtime.compose.deploy_smoke_app"
JOB_TYPE_RUNTIME_COMPOSE_DEPLOY_TEMPLATE = "runtime.compose.deploy_template"
JOB_TYPE_RUNTIME_COMPOSE_LIST_DEPLOYMENTS = "runtime.compose.list_deployments"
JOB_TYPE_RUNTIME_COMPOSE_STOP_SMOKE_APP = "runtime.compose.stop_smoke_app"
JOB_TYPE_RUNTIME_COMPOSE_REMOVE_SMOKE_APP = "runtime.compose.remove_smoke_app"
JOB_TYPE_RUNTIME_COMPOSE_REFRESH_DEPLOYMENT = "runtime.compose.refresh_deployment"
JOB_TYPE_RUNTIME_COMPOSE_START_DEPLOYMENT = "runtime.compose.start_deployment"
JOB_TYPE_RUNTIME_COMPOSE_STOP_DEPLOYMENT = "runtime.compose.stop_deployment"
JOB_TYPE_RUNTIME_COMPOSE_RESTART_DEPLOYMENT = "runtime.compose.restart_deployment"
JOB_TYPE_RUNTIME_COMPOSE_REMOVE_DEPLOYMENT = "runtime.compose.remove_deployment"

AGENT_JOB_TYPES = {
    JOB_TYPE_AGENT_PING,
    JOB_TYPE_AGENT_COLLECT_METRICS_ONCE,
    JOB_TYPE_AGENT_SELF_CHECK,
}

RUNTIME_COMPOSE_DEPLOYMENT_LIFECYCLE_JOB_TYPES = {
    JOB_TYPE_RUNTIME_COMPOSE_REFRESH_DEPLOYMENT,
    JOB_TYPE_RUNTIME_COMPOSE_START_DEPLOYMENT,
    JOB_TYPE_RUNTIME_COMPOSE_STOP_DEPLOYMENT,
    JOB_TYPE_RUNTIME_COMPOSE_RESTART_DEPLOYMENT,
    JOB_TYPE_RUNTIME_COMPOSE_REMOVE_DEPLOYMENT,
}

RUNTIME_JOB_TYPES = {
    JOB_TYPE_RUNTIME_CAPABILITIES_INSPECT,
    JOB_TYPE_RUNTIME_COMPOSE_DEPLOY_SMOKE_APP,
    JOB_TYPE_RUNTIME_COMPOSE_DEPLOY_TEMPLATE,
    JOB_TYPE_RUNTIME_COMPOSE_LIST_DEPLOYMENTS,
    JOB_TYPE_RUNTIME_COMPOSE_STOP_SMOKE_APP,
    JOB_TYPE_RUNTIME_COMPOSE_REMOVE_SMOKE_APP,
    *RUNTIME_COMPOSE_DEPLOYMENT_LIFECYCLE_JOB_TYPES,
}

SUPPORTED_JOB_TYPES = AGENT_JOB_TYPES | RUNTIME_JOB_TYPES
SUPPORTED_JOB_TYPES = SUPPORTED_JOB_TYPES | BACKUP_JOB_TYPES
SUPPORTED_JOB_TYPES = SUPPORTED_JOB_TYPES | RESTORE_JOB_TYPES


def validate_job_payload(job_type: str, payload: dict[str, Any]) -> None:
    if job_type in BACKUP_JOB_TYPES:
        validate_backup_job_payload(job_type, payload)
        return

    if job_type in RESTORE_JOB_TYPES:
        validate_restore_job_payload(job_type, payload)
        return

    if job_type in AGENT_JOB_TYPES and payload:
        raise ValueError(f"{job_type} does not accept payload fields.")

    if job_type in {
        JOB_TYPE_RUNTIME_CAPABILITIES_INSPECT,
        JOB_TYPE_RUNTIME_COMPOSE_DEPLOY_SMOKE_APP,
        JOB_TYPE_RUNTIME_COMPOSE_LIST_DEPLOYMENTS,
        JOB_TYPE_RUNTIME_COMPOSE_STOP_SMOKE_APP,
        JOB_TYPE_RUNTIME_COMPOSE_REMOVE_SMOKE_APP,
    } and payload:
        raise ValueError(f"{job_type} does not accept payload fields.")

    if job_type == JOB_TYPE_RUNTIME_COMPOSE_DEPLOY_TEMPLATE:
        validate_template_deploy_payload(payload)
        return

    if job_type in RUNTIME_COMPOSE_DEPLOYMENT_LIFECYCLE_JOB_TYPES:
        validate_deployment_lifecycle_payload(job_type, payload)


def validate_backup_job_payload(job_type: str, payload: dict[str, Any]) -> None:
    try:
        if job_type == JOB_TYPE_BACKUP_DEPLOYMENT_CREATE:
            BackupCreateRunJobPayload.model_validate(payload)
            return
        if job_type == JOB_TYPE_BACKUP_DEPLOYMENT_VERIFY:
            BackupVerifyRunJobPayload.model_validate(payload)
            return
    except ValidationError as exc:
        raise ValueError(exc.errors()[0]["msg"]) from exc

    raise ValueError("Unsupported backup job type.")


def validate_restore_job_payload(job_type: str, payload: dict[str, Any]) -> None:
    try:
        if job_type == JOB_TYPE_RESTORE_DEPLOYMENT_CREATE_NEW:
            RestoreCreateRunJobPayload.model_validate(payload)
            return
    except ValidationError as exc:
        raise ValueError(exc.errors()[0]["msg"]) from exc

    raise ValueError("Unsupported restore job type.")


def validate_template_deploy_payload(payload: dict[str, Any]) -> None:
    allowed_keys = {"template_id", "deployment_name", "deployment_id"}
    unknown_keys = sorted(set(payload) - allowed_keys)
    if unknown_keys:
        raise ValueError(
            f"runtime.compose.deploy_template payload field '{unknown_keys[0]}' is not allowed."
        )

    missing_keys = [key for key in ("template_id", "deployment_name", "deployment_id") if key not in payload]
    if missing_keys:
        raise ValueError(
            f"runtime.compose.deploy_template payload field '{missing_keys[0]}' is required."
        )

    template_id = payload.get("template_id")
    if not isinstance(template_id, str) or not template_id.strip():
        raise ValueError("template_id must be a non-empty string.")
    if get_template(template_id.strip()) is None:
        raise ValueError("Unknown app template.")

    deployment_name = payload.get("deployment_name")
    if not isinstance(deployment_name, str):
        raise ValueError("deployment_name must be a string.")
    validate_template_deployment_name(deployment_name)

    deployment_id = payload.get("deployment_id")
    if deployment_id is not None and not isinstance(deployment_id, str):
        raise ValueError("deployment_id must be a string when provided.")


def validate_deployment_lifecycle_payload(job_type: str, payload: dict[str, Any]) -> None:
    allowed_keys = {"deployment_id", "deployment_name", "runtime_deployment_id", "template_id"}
    unknown_keys = sorted(set(payload) - allowed_keys)
    if unknown_keys:
        raise ValueError(
            f"{job_type} payload field '{unknown_keys[0]}' is not allowed."
        )

    missing_keys = [key for key in ("deployment_id", "deployment_name") if key not in payload]
    if missing_keys:
        raise ValueError(
            f"{job_type} payload field '{missing_keys[0]}' is required."
        )

    deployment_id = payload.get("deployment_id")
    if not isinstance(deployment_id, str) or not deployment_id.strip():
        raise ValueError("deployment_id must be a non-empty string.")

    deployment_name = payload.get("deployment_name")
    if not isinstance(deployment_name, str):
        raise ValueError("deployment_name must be a string.")
    validate_template_deployment_name(deployment_name)

    runtime_deployment_id = payload.get("runtime_deployment_id")
    if runtime_deployment_id is not None:
        if not isinstance(runtime_deployment_id, str) or not runtime_deployment_id.strip():
            raise ValueError("runtime_deployment_id must be a non-empty string when provided.")
        if runtime_deployment_id.strip() != deployment_name.strip():
            raise ValueError("runtime_deployment_id must match deployment_name when provided.")

    template_id = payload.get("template_id")
    if template_id is not None:
        if not isinstance(template_id, str) or not template_id.strip():
            raise ValueError("template_id must be a non-empty string when provided.")
        if get_template(template_id.strip()) is None:
            raise ValueError("Unknown app template.")
