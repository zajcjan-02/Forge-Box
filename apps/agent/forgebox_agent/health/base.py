from typing import Protocol

from forgebox_agent.health.types import AgentHealthCheckRequest, DeploymentHealthCheckRequest, HealthSnapshot


class HealthProbeRunner(Protocol):
    def collect_agent_health(self, request: AgentHealthCheckRequest) -> HealthSnapshot: ...
    def check_deployment_health(self, request: DeploymentHealthCheckRequest) -> HealthSnapshot: ...
