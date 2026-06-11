from typing import Protocol

from forgebox_agent.health.types import DeploymentHealthCheckRequest, HealthSnapshot


class HealthProbeRunner(Protocol):
    def collect_agent_health(self) -> HealthSnapshot: ...
    def check_deployment_health(self, request: DeploymentHealthCheckRequest) -> HealthSnapshot: ...
