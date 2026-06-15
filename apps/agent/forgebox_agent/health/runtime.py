from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

from forgebox_agent.health.base import HealthProbeRunner
from forgebox_agent.health.safety import (
    HEALTH_STATUS_CHECK_FAILED,
    HEALTH_STATUS_DEGRADED,
    HEALTH_STATUS_HEALTHY,
    HEALTH_STATUS_UNHEALTHY,
)
from forgebox_agent.health.types import AgentHealthCheckRequest, DeploymentHealthCheckRequest, HealthSnapshot
from forgebox_agent.runtime import RuntimeAdapter
from forgebox_agent.security import sanitize_text


def _utc_now() -> datetime:
    return datetime.now(UTC)


class LocalHealthProbeRunner(HealthProbeRunner):
    def __init__(
        self,
        *,
        runtime_adapter: RuntimeAdapter,
        now_fn: Callable[[], datetime] = _utc_now,
    ) -> None:
        self.runtime_adapter = runtime_adapter
        self.now_fn = now_fn

    def collect_agent_health(self, request: AgentHealthCheckRequest) -> HealthSnapshot:
        checked_at = self.now_fn()
        try:
            capabilities = self.runtime_adapter.inspect_capabilities()
        except Exception as exc:
            return HealthSnapshot(
                target_type="agent",
                target_id=request.agent_id,
                status=HEALTH_STATUS_CHECK_FAILED,
                summary="Agent runtime capability inspection failed.",
                checked_at=checked_at,
                details={
                    "agent_version": request.agent_version,
                    "uptime_seconds": request.uptime_seconds,
                    "heartbeat_age_seconds": request.heartbeat_age_seconds,
                    "error_message": sanitize_text(str(exc)),
                    "runtime_capabilities_available": False,
                },
            )

        status = (
            HEALTH_STATUS_HEALTHY
            if capabilities.docker_available and capabilities.compose_available and capabilities.can_manage_forgebox_deployments
            else HEALTH_STATUS_DEGRADED
        )
        summary = (
            "Agent loop active."
            if status == HEALTH_STATUS_HEALTHY
            else "Agent loop active, but Docker Compose runtime is unavailable."
        )
        return HealthSnapshot(
            target_type="agent",
            target_id=request.agent_id,
            status=status,
            summary=summary,
            checked_at=checked_at,
            details={
                "agent_version": request.agent_version,
                "uptime_seconds": request.uptime_seconds,
                "heartbeat_age_seconds": request.heartbeat_age_seconds,
                "runtime": capabilities.runtime,
                "docker_available": capabilities.docker_available,
                "docker_version": capabilities.docker_version,
                "compose_available": capabilities.compose_available,
                "compose_version": capabilities.compose_version,
                "can_manage_forgebox_deployments": capabilities.can_manage_forgebox_deployments,
                "runtime_capabilities_available": True,
            },
        )

    def check_deployment_health(self, request: DeploymentHealthCheckRequest) -> HealthSnapshot:
        checked_at = self.now_fn()
        runtime_deployment_id = request.runtime_deployment_id or request.deployment_name
        try:
            result = self.runtime_adapter.refresh_deployment(
                runtime_deployment_id,
                template_id=request.template_id,
            )
        except Exception as exc:
            return HealthSnapshot(
                target_type="deployment",
                target_id=request.deployment_id,
                status=HEALTH_STATUS_CHECK_FAILED,
                summary="Deployment runtime refresh failed.",
                checked_at=checked_at,
                details={
                    "deployment_name": request.deployment_name,
                    "runtime_deployment_id": runtime_deployment_id,
                    "template_id": request.template_id,
                    "probe_definition": request.probe_definition,
                    "error_message": sanitize_text(str(exc)),
                },
            )

        if not result.success:
            return HealthSnapshot(
                target_type="deployment",
                target_id=request.deployment_id,
                status=HEALTH_STATUS_CHECK_FAILED,
                summary=sanitize_text(result.message),
                checked_at=checked_at,
                details={
                    "deployment_name": request.deployment_name,
                    "runtime_deployment_id": runtime_deployment_id,
                    "template_id": request.template_id,
                    "probe_definition": request.probe_definition,
                    "runtime": result.runtime,
                    "runtime_status": result.status,
                    "services": result.services or [],
                    "result_details": result.details,
                },
            )

        runtime_status = result.status or "unknown"
        if runtime_status == "running":
            status = HEALTH_STATUS_HEALTHY
            summary = "Deployment is running."
        elif runtime_status in {"stopped", "missing", "removed"}:
            status = HEALTH_STATUS_UNHEALTHY
            summary = f"Deployment runtime status is {runtime_status}."
        else:
            status = HEALTH_STATUS_DEGRADED
            summary = f"Deployment runtime status is {runtime_status}."

        return HealthSnapshot(
            target_type="deployment",
            target_id=request.deployment_id,
            status=status,
            summary=summary,
            checked_at=checked_at,
            details={
                "deployment_name": request.deployment_name,
                "runtime_deployment_id": runtime_deployment_id,
                "template_id": request.template_id,
                "probe_definition": request.probe_definition,
                "runtime": result.runtime,
                "runtime_status": runtime_status,
                "services": result.services or [],
                "result_details": result.details,
            },
        )
