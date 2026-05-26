import logging
from collections.abc import Callable
from typing import Any
from typing import Protocol

from pydantic import BaseModel, Field

from forgebox_agent.identity import AgentIdentity
from forgebox_agent.metrics import MetricSnapshot, collect_metrics
from forgebox_agent.runtime import FakeRuntimeAdapter, RuntimeActionResult, RuntimeAdapter
from forgebox_agent.templates import get_template, validate_template_deployment_name

LOGGER = logging.getLogger("forgebox_agent.jobs")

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
RUNTIME_JOB_TYPES = {
    JOB_TYPE_RUNTIME_CAPABILITIES_INSPECT,
    JOB_TYPE_RUNTIME_COMPOSE_DEPLOY_SMOKE_APP,
    JOB_TYPE_RUNTIME_COMPOSE_DEPLOY_TEMPLATE,
    JOB_TYPE_RUNTIME_COMPOSE_LIST_DEPLOYMENTS,
    JOB_TYPE_RUNTIME_COMPOSE_STOP_SMOKE_APP,
    JOB_TYPE_RUNTIME_COMPOSE_REMOVE_SMOKE_APP,
    JOB_TYPE_RUNTIME_COMPOSE_REFRESH_DEPLOYMENT,
    JOB_TYPE_RUNTIME_COMPOSE_START_DEPLOYMENT,
    JOB_TYPE_RUNTIME_COMPOSE_STOP_DEPLOYMENT,
    JOB_TYPE_RUNTIME_COMPOSE_RESTART_DEPLOYMENT,
    JOB_TYPE_RUNTIME_COMPOSE_REMOVE_DEPLOYMENT,
}
SUPPORTED_JOB_TYPES = AGENT_JOB_TYPES | RUNTIME_JOB_TYPES


class RuntimeJobExecutionError(RuntimeError):
    pass


class AgentJob(BaseModel):
    id: str
    type: str
    payload: dict[str, Any] = Field(default_factory=dict)


class AgentJobClient(Protocol):
    def poll_job(self, identity: AgentIdentity) -> AgentJob | None: ...
    def start_job(self, identity: AgentIdentity, job_id: str) -> dict[str, Any]: ...
    def append_job_log(
        self,
        identity: AgentIdentity,
        job_id: str,
        level: str,
        message: str,
    ) -> dict[str, Any]: ...
    def complete_job(
        self,
        identity: AgentIdentity,
        job_id: str,
        result: dict[str, Any],
    ) -> dict[str, Any]: ...
    def fail_job(
        self,
        identity: AgentIdentity,
        job_id: str,
        error_message: str,
    ) -> dict[str, Any]: ...
    def reject_job(
        self,
        identity: AgentIdentity,
        job_id: str,
        reason: str,
    ) -> dict[str, Any]: ...
    def submit_metrics(self, identity: AgentIdentity, metrics: MetricSnapshot) -> dict[str, Any]: ...
    def get_system_info(self) -> dict[str, Any]: ...


class AgentJobRunner:
    def __init__(
        self,
        *,
        client: AgentJobClient,
        disk_path: str,
        metrics_getter: Callable[[str], MetricSnapshot] = collect_metrics,
        runtime_adapter: RuntimeAdapter | None = None,
        logger: logging.Logger = LOGGER,
    ) -> None:
        self.client = client
        self.disk_path = disk_path
        self.metrics_getter = metrics_getter
        self.runtime_adapter = runtime_adapter or FakeRuntimeAdapter()
        self.logger = logger

    def poll_and_process(self, identity: AgentIdentity) -> AgentJob | None:
        job = self.client.poll_job(identity)
        if job is None:
            return None

        if job.type not in SUPPORTED_JOB_TYPES:
            self.logger.warning("Rejecting unsupported job type %s", job.type)
            self.client.reject_job(identity, job.id, "unsupported job type")
            return job

        try:
            self._validate_job(job)
        except ValueError as exc:
            self.logger.warning("Rejecting invalid job %s: %s", job.id, exc)
            self.client.reject_job(identity, job.id, str(exc))
            return job

        self.client.start_job(identity, job.id)
        self.client.append_job_log(identity, job.id, "info", f"Executing {job.type}")

        try:
            result = self._execute_job(identity, job)
        except Exception as exc:
            self.client.fail_job(identity, job.id, str(exc))
            self.logger.warning("Job %s failed: %s", job.id, exc)
            return job

        self.client.complete_job(identity, job.id, result)
        return job

    def _execute_job(self, identity: AgentIdentity, job: AgentJob) -> dict[str, Any]:
        if job.type == JOB_TYPE_AGENT_PING:
            return {"message": "pong"}
        if job.type == JOB_TYPE_AGENT_COLLECT_METRICS_ONCE:
            metrics = self.metrics_getter(self.disk_path)
            self.client.submit_metrics(identity, metrics)
            return {"message": "metrics submitted"}
        if job.type == JOB_TYPE_AGENT_SELF_CHECK:
            return self._run_self_check(identity)
        if job.type == JOB_TYPE_RUNTIME_CAPABILITIES_INSPECT:
            capabilities = self.runtime_adapter.inspect_capabilities().model_dump(mode="json")
            self.client.append_job_log(
                identity,
                job.id,
                "info",
                (
                    "Runtime capabilities:"
                    f" docker_available={capabilities['docker_available']},"
                    f" compose_available={capabilities['compose_available']},"
                    f" can_manage={capabilities['can_manage_forgebox_deployments']}"
                ),
            )
            return capabilities
        if job.type == JOB_TYPE_RUNTIME_COMPOSE_DEPLOY_SMOKE_APP:
            return self._execute_runtime_action(identity, job, self.runtime_adapter.deploy_smoke_app())
        if job.type == JOB_TYPE_RUNTIME_COMPOSE_DEPLOY_TEMPLATE:
            template_id = str(job.payload["template_id"]).strip()
            deployment_name = str(job.payload["deployment_name"]).strip()
            self.client.append_job_log(
                identity,
                job.id,
                "info",
                f"Deploying built-in template {template_id} as {deployment_name}",
            )
            return self._execute_runtime_action(
                identity,
                job,
                self.runtime_adapter.deploy_template(template_id, deployment_name),
            )
        if job.type == JOB_TYPE_RUNTIME_COMPOSE_LIST_DEPLOYMENTS:
            return self._execute_runtime_action(identity, job, self.runtime_adapter.list_deployments())
        if job.type == JOB_TYPE_RUNTIME_COMPOSE_REFRESH_DEPLOYMENT:
            deployment_name = str(job.payload["deployment_name"]).strip()
            template_id = str(job.payload["template_id"]).strip() if "template_id" in job.payload else None
            self.client.append_job_log(identity, job.id, "info", f"Refreshing deployment {deployment_name}")
            return self._execute_runtime_action(
                identity,
                job,
                self.runtime_adapter.refresh_deployment(deployment_name, template_id),
            )
        if job.type == JOB_TYPE_RUNTIME_COMPOSE_START_DEPLOYMENT:
            deployment_name = str(job.payload["deployment_name"]).strip()
            template_id = str(job.payload["template_id"]).strip() if "template_id" in job.payload else None
            self.client.append_job_log(identity, job.id, "info", f"Starting deployment {deployment_name}")
            return self._execute_runtime_action(
                identity,
                job,
                self.runtime_adapter.start_deployment(deployment_name, template_id),
            )
        if job.type == JOB_TYPE_RUNTIME_COMPOSE_STOP_DEPLOYMENT:
            deployment_name = str(job.payload["deployment_name"]).strip()
            template_id = str(job.payload["template_id"]).strip() if "template_id" in job.payload else None
            self.client.append_job_log(identity, job.id, "info", f"Stopping deployment {deployment_name}")
            return self._execute_runtime_action(
                identity,
                job,
                self.runtime_adapter.stop_deployment(deployment_name, template_id),
            )
        if job.type == JOB_TYPE_RUNTIME_COMPOSE_RESTART_DEPLOYMENT:
            deployment_name = str(job.payload["deployment_name"]).strip()
            template_id = str(job.payload["template_id"]).strip() if "template_id" in job.payload else None
            self.client.append_job_log(identity, job.id, "info", f"Restarting deployment {deployment_name}")
            return self._execute_runtime_action(
                identity,
                job,
                self.runtime_adapter.restart_deployment(deployment_name, template_id),
            )
        if job.type == JOB_TYPE_RUNTIME_COMPOSE_REMOVE_DEPLOYMENT:
            deployment_name = str(job.payload["deployment_name"]).strip()
            template_id = str(job.payload["template_id"]).strip() if "template_id" in job.payload else None
            self.client.append_job_log(identity, job.id, "info", f"Removing deployment {deployment_name}")
            return self._execute_runtime_action(
                identity,
                job,
                self.runtime_adapter.remove_deployment(deployment_name, template_id),
            )
        if job.type == JOB_TYPE_RUNTIME_COMPOSE_STOP_SMOKE_APP:
            return self._execute_runtime_action(identity, job, self.runtime_adapter.stop_smoke_app())
        if job.type == JOB_TYPE_RUNTIME_COMPOSE_REMOVE_SMOKE_APP:
            return self._execute_runtime_action(identity, job, self.runtime_adapter.remove_smoke_app())
        raise ValueError(f"Unsupported job type: {job.type}")

    def _execute_runtime_action(
        self,
        identity: AgentIdentity,
        job: AgentJob,
        result: RuntimeActionResult,
    ) -> dict[str, Any]:
        for message in result.log_messages:
            self.client.append_job_log(identity, job.id, "info", message)
        if not result.success:
            raise RuntimeJobExecutionError(result.message)
        return result.model_dump(mode="json", exclude={"log_messages"}, exclude_none=True)

    def _run_self_check(self, identity: AgentIdentity) -> dict[str, bool]:
        api_reachable = False
        try:
            self.client.get_system_info()
            api_reachable = True
        except Exception:
            api_reachable = False

        metrics_collector_available = False
        try:
            self.metrics_getter(self.disk_path)
            metrics_collector_available = True
        except Exception:
            metrics_collector_available = False

        return {
            "identity_loaded": bool(identity.agent_id and identity.node_id and identity.agent_token),
            "api_reachable": api_reachable,
            "metrics_collector_available": metrics_collector_available,
        }

    def _validate_job(self, job: AgentJob) -> None:
        if job.type in AGENT_JOB_TYPES and job.payload:
            raise ValueError(f"{job.type} does not accept payload fields.")

        if job.type in {
            JOB_TYPE_RUNTIME_CAPABILITIES_INSPECT,
            JOB_TYPE_RUNTIME_COMPOSE_DEPLOY_SMOKE_APP,
            JOB_TYPE_RUNTIME_COMPOSE_LIST_DEPLOYMENTS,
            JOB_TYPE_RUNTIME_COMPOSE_STOP_SMOKE_APP,
            JOB_TYPE_RUNTIME_COMPOSE_REMOVE_SMOKE_APP,
        } and job.payload:
            raise ValueError(f"{job.type} does not accept payload fields.")

        if job.type == JOB_TYPE_RUNTIME_COMPOSE_DEPLOY_TEMPLATE:
            self._validate_template_deploy_payload(job.payload)
            return

        if job.type in {
            JOB_TYPE_RUNTIME_COMPOSE_REFRESH_DEPLOYMENT,
            JOB_TYPE_RUNTIME_COMPOSE_START_DEPLOYMENT,
            JOB_TYPE_RUNTIME_COMPOSE_STOP_DEPLOYMENT,
            JOB_TYPE_RUNTIME_COMPOSE_RESTART_DEPLOYMENT,
            JOB_TYPE_RUNTIME_COMPOSE_REMOVE_DEPLOYMENT,
        }:
            self._validate_deployment_lifecycle_payload(job.type, job.payload)
            return

    @staticmethod
    def _validate_template_deploy_payload(payload: dict[str, Any]) -> None:
        allowed_keys = {"template_id", "deployment_name", "deployment_id"}
        unknown_keys = sorted(set(payload) - allowed_keys)
        if unknown_keys:
            raise ValueError(
                f"runtime.compose.deploy_template payload field '{unknown_keys[0]}' is not allowed."
            )

        missing_keys = [key for key in ("template_id", "deployment_name") if key not in payload]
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

    @staticmethod
    def _validate_deployment_lifecycle_payload(job_type: str, payload: dict[str, Any]) -> None:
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
