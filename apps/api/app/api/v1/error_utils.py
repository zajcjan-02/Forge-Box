from fastapi import HTTPException, status

from app.services.backup_exceptions import BackupConflictError, BackupNotFoundError, BackupValidationError
from app.services.agents import AgentAuthenticationError, AgentNotFoundError
from app.services.audit_exceptions import AuditAccessError, AuditValidationError
from app.services.app_template_exceptions import AppTemplateNotFoundError, AppTemplateValidationError
from app.services.deployment_exceptions import (
    DeploymentConflictError,
    DeploymentNotFoundError,
    DeploymentValidationError,
)
from app.services.gateway_exceptions import (
    GatewayRouteConflictError,
    GatewayRouteNotFoundError,
    GatewayRouteValidationError,
    GatewayUnavailableError,
)
from app.services.health_exceptions import HealthConflictError, HealthNotFoundError, HealthValidationError
from app.services.restore_exceptions import RestoreConflictError, RestoreNotFoundError, RestoreValidationError
from app.services.secret_exceptions import (
    SecretConfigurationError,
    SecretConflictError,
    SecretNotFoundError,
    SecretValidationError,
)
from app.services.job_exceptions import (
    JobAccessError,
    JobConflictError,
    JobNotFoundError,
    JobValidationError,
)


def raise_job_api_error(exc: Exception) -> None:
    if isinstance(
        exc,
        (
            AgentNotFoundError,
            JobNotFoundError,
            DeploymentNotFoundError,
            AppTemplateNotFoundError,
            GatewayRouteNotFoundError,
            BackupNotFoundError,
            HealthNotFoundError,
            RestoreNotFoundError,
            SecretNotFoundError,
        ),
    ):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    if isinstance(exc, AgentAuthenticationError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    if isinstance(exc, (JobAccessError, AuditAccessError)):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    if isinstance(exc, GatewayUnavailableError):
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    if isinstance(exc, SecretConfigurationError):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    if isinstance(
        exc,
        (
            JobConflictError,
            DeploymentConflictError,
            GatewayRouteConflictError,
            BackupConflictError,
            HealthConflictError,
            RestoreConflictError,
            SecretConflictError,
        ),
    ):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    if isinstance(
        exc,
        (
            JobValidationError,
            DeploymentValidationError,
            AppTemplateValidationError,
            GatewayRouteValidationError,
            BackupValidationError,
            HealthValidationError,
            RestoreValidationError,
            SecretValidationError,
            AuditValidationError,
        ),
    ):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    raise exc
