from typing import Any

from app.services.deployment_constants import (
    DEPLOYMENT_EVENT_LEVELS,
    DEPLOYMENT_EVENT_TYPES,
    DEPLOYMENT_RUNTIMES,
    DEPLOYMENT_STATUSES,
    MAX_DEPLOYMENTS_LIMIT,
)
from app.services.deployment_exceptions import DeploymentValidationError
from app.services.job_rules import sanitize_job_text


def normalize_deployments_limit(limit: int) -> int:
    return min(max(1, limit), MAX_DEPLOYMENTS_LIMIT)


def validate_deployment_status(status: str) -> None:
    if status not in DEPLOYMENT_STATUSES:
        raise DeploymentValidationError("Unsupported deployment status.")


def validate_deployment_runtime(runtime: str) -> None:
    if runtime not in DEPLOYMENT_RUNTIMES:
        raise DeploymentValidationError("Unsupported deployment runtime.")


def validate_deployment_event_level(level: str) -> None:
    if level not in DEPLOYMENT_EVENT_LEVELS:
        raise DeploymentValidationError("Unsupported deployment event level.")


def validate_deployment_event_type(event_type: str) -> None:
    if event_type not in DEPLOYMENT_EVENT_TYPES:
        raise DeploymentValidationError("Unsupported deployment event type.")


def sanitize_deployment_metadata(metadata: dict[str, Any] | None) -> dict[str, Any]:
    if metadata is None:
        return {}
    if not isinstance(metadata, dict):
        raise DeploymentValidationError("Deployment metadata must be a JSON object.")

    return {str(key): _sanitize_metadata_value(value) for key, value in metadata.items()}


def _sanitize_metadata_value(value: Any) -> Any:
    if isinstance(value, str):
        return sanitize_job_text(value)
    if isinstance(value, dict):
        return {str(key): _sanitize_metadata_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_sanitize_metadata_value(item) for item in value]
    return value
