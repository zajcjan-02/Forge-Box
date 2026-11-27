from forgebox_agent.runtime.base import RuntimeAdapter
from forgebox_agent.runtime.types import (
    NOT_IMPLEMENTED_IN_STAGE5A,
    RUNTIME_NAME_DOCKER_COMPOSE,
    RuntimeActionResult,
    RuntimeCapabilities,
)


class FakeRuntimeAdapter(RuntimeAdapter):
    def inspect_capabilities(self) -> RuntimeCapabilities:
        return RuntimeCapabilities(
            docker_available=False,
            docker_version=None,
            compose_available=False,
            compose_version=None,
            runtime=RUNTIME_NAME_DOCKER_COMPOSE,
            can_manage_forgebox_deployments=False,
        )

    def deploy_smoke_app(self) -> RuntimeActionResult:
        return self._not_implemented()

    def deploy_template(
        self,
        template_id: str,
        deployment_name: str,
        *,
        parameters=None,
        secrets=None,
    ) -> RuntimeActionResult:
        del template_id, deployment_name, parameters, secrets
        return self._not_implemented()

    def list_deployments(self) -> RuntimeActionResult:
        return self._not_implemented()

    def refresh_deployment(self, deployment_name: str, template_id: str | None = None) -> RuntimeActionResult:
        del deployment_name, template_id
        return self._not_implemented()

    def start_deployment(self, deployment_name: str, template_id: str | None = None) -> RuntimeActionResult:
        del deployment_name, template_id
        return self._not_implemented()

    def stop_deployment(self, deployment_name: str, template_id: str | None = None) -> RuntimeActionResult:
        del deployment_name, template_id
        return self._not_implemented()

    def restart_deployment(self, deployment_name: str, template_id: str | None = None) -> RuntimeActionResult:
        del deployment_name, template_id
        return self._not_implemented()

    def remove_deployment(self, deployment_name: str, template_id: str | None = None) -> RuntimeActionResult:
        del deployment_name, template_id
        return self._not_implemented()

    def stop_smoke_app(self) -> RuntimeActionResult:
        return self._not_implemented()

    def remove_smoke_app(self) -> RuntimeActionResult:
        return self._not_implemented()

    @staticmethod
    def _not_implemented() -> RuntimeActionResult:
        return RuntimeActionResult(
            success=False,
            message=NOT_IMPLEMENTED_IN_STAGE5A,
            runtime=RUNTIME_NAME_DOCKER_COMPOSE,
        )
