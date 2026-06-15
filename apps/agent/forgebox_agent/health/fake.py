from __future__ import annotations

from datetime import UTC, datetime

from forgebox_agent.health.base import HealthProbeRunner
from forgebox_agent.health.safety import HEALTH_STATUS_UNKNOWN
from forgebox_agent.health.types import AgentHealthCheckRequest, DeploymentHealthCheckRequest, HealthSnapshot

FAKE_HEALTH_CHECKED_AT = datetime(2026, 6, 11, 0, 0, tzinfo=UTC)
FAKE_AGENT_HEALTH_SUMMARY = (
    "Agent health contract validated. Stage 16A does not execute probes or collect live health."
)
FAKE_DEPLOYMENT_HEALTH_SUMMARY = (
    "Deployment health contract validated. Stage 16A does not execute probes or inspect runtime state."
)


class FakeHealthProbeRunner(HealthProbeRunner):
    def collect_agent_health(self, request: AgentHealthCheckRequest) -> HealthSnapshot:
        return HealthSnapshot(
            target_type="agent",
            target_id=request.agent_id,
            status=HEALTH_STATUS_UNKNOWN,
            summary=FAKE_AGENT_HEALTH_SUMMARY,
            checked_at=FAKE_HEALTH_CHECKED_AT,
            details={
                "contract_only": True,
                "probe_executed": False,
                "docker_accessed": False,
                "subprocess_spawned": False,
                "agent_version": request.agent_version,
                "uptime_seconds": request.uptime_seconds,
                "heartbeat_age_seconds": request.heartbeat_age_seconds,
            },
        )

    def check_deployment_health(self, request: DeploymentHealthCheckRequest) -> HealthSnapshot:
        return HealthSnapshot(
            target_type="deployment",
            target_id=request.deployment_id,
            status=HEALTH_STATUS_UNKNOWN,
            summary=FAKE_DEPLOYMENT_HEALTH_SUMMARY,
            checked_at=FAKE_HEALTH_CHECKED_AT,
            details={
                "contract_only": True,
                "probe_executed": False,
                "docker_accessed": False,
                "subprocess_spawned": False,
                "deployment_name": request.deployment_name,
                "runtime_deployment_id": request.runtime_deployment_id,
                "template_id": request.template_id,
                "probe_definition": request.probe_definition,
            },
        )
