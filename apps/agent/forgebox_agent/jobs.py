import logging
from collections.abc import Callable, Sequence
from typing import Any
from typing import Protocol

from pydantic import BaseModel, Field

from forgebox_agent.backup import (
    BackupExecutor,
    BackupArtifactResult,
    BackupCreateRunJobPayload,
    BackupExecutionContext,
    BackupResult,
    BackupVerifyRunJobPayload,
    BackupVerifyResult,
    DeploymentBackupExecutor,
    FakeBackupExecutor,
)
from forgebox_agent.identity import AgentIdentity
from forgebox_agent.job_rules import (
    AGENT_JOB_TYPES,
    JOB_TYPE_BACKUP_DEPLOYMENT_CREATE,
    JOB_TYPE_BACKUP_DEPLOYMENT_VERIFY,
    JOB_TYPE_AGENT_COLLECT_METRICS_ONCE,
    JOB_TYPE_AGENT_PING,
    JOB_TYPE_AGENT_SELF_CHECK,
    JOB_TYPE_RESTORE_DEPLOYMENT_CREATE_NEW,
    JOB_TYPE_RUNTIME_CAPABILITIES_INSPECT,
    JOB_TYPE_RUNTIME_COMPOSE_DEPLOY_SMOKE_APP,
    JOB_TYPE_RUNTIME_COMPOSE_DEPLOY_TEMPLATE,
    JOB_TYPE_RUNTIME_COMPOSE_LIST_DEPLOYMENTS,
    JOB_TYPE_RUNTIME_COMPOSE_REFRESH_DEPLOYMENT,
    JOB_TYPE_RUNTIME_COMPOSE_REMOVE_DEPLOYMENT,
    JOB_TYPE_RUNTIME_COMPOSE_REMOVE_SMOKE_APP,
    JOB_TYPE_RUNTIME_COMPOSE_RESTART_DEPLOYMENT,
    JOB_TYPE_RUNTIME_COMPOSE_START_DEPLOYMENT,
    JOB_TYPE_RUNTIME_COMPOSE_STOP_DEPLOYMENT,
    JOB_TYPE_RUNTIME_COMPOSE_STOP_SMOKE_APP,
    SUPPORTED_JOB_TYPES,
    validate_job_payload,
)
from forgebox_agent.metrics import MetricSnapshot, collect_metrics
from forgebox_agent.restore import (
    FakeRestoreExecutor,
    RestoreCreateRunJobPayload,
    RestoreExecutionContext,
    RestoreExecutor,
    RestoreResult,
)
from forgebox_agent.runtime import FakeRuntimeAdapter, RuntimeActionResult, RuntimeAdapter
from forgebox_agent.security import (
    redact_known_secret_values,
    redact_known_secret_values_in_value,
    sanitize_json_mapping,
    sanitize_text,
)
from forgebox_agent.templates.execution import TemplateDeploymentExecutionContext

LOGGER = logging.getLogger("forgebox_agent.jobs")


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
    def get_deployment_execution_context(
        self,
        identity: AgentIdentity,
        deployment_id: str,
        job_id: str,
    ) -> TemplateDeploymentExecutionContext: ...
    def get_backup_run_context(
        self,
        identity: AgentIdentity,
        backup_run_id: str,
        job_id: str,
    ) -> BackupExecutionContext: ...
    def complete_backup_run(
        self,
        identity: AgentIdentity,
        backup_run_id: str,
        job_id: str,
        result: BackupArtifactResult,
    ) -> dict[str, Any]: ...
    def fail_backup_run(
        self,
        identity: AgentIdentity,
        backup_run_id: str,
        job_id: str,
        error_message: str,
    ) -> dict[str, Any]: ...
    def get_restore_run_context(
        self,
        identity: AgentIdentity,
        restore_run_id: str,
        job_id: str,
    ) -> RestoreExecutionContext: ...
    def start_restore_run(
        self,
        identity: AgentIdentity,
        restore_run_id: str,
        job_id: str,
    ) -> dict[str, Any]: ...
    def complete_restore_run(
        self,
        identity: AgentIdentity,
        restore_run_id: str,
        job_id: str,
        result: RestoreResult,
    ) -> dict[str, Any]: ...
    def fail_restore_run(
        self,
        identity: AgentIdentity,
        restore_run_id: str,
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
        backup_executor: BackupExecutor | None = None,
        deployment_backup_executor: DeploymentBackupExecutor | None = None,
        restore_executor: RestoreExecutor | None = None,
        logger: logging.Logger = LOGGER,
    ) -> None:
        self.client = client
        self.disk_path = disk_path
        self.metrics_getter = metrics_getter
        self.runtime_adapter = runtime_adapter or FakeRuntimeAdapter()
        self.backup_executor = backup_executor or FakeBackupExecutor()
        self.deployment_backup_executor = deployment_backup_executor
        self.restore_executor = restore_executor or FakeRestoreExecutor()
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
            safe_reason = sanitize_text(str(exc))
            self.logger.warning("Rejecting invalid job %s: %s", job.id, safe_reason)
            self.client.reject_job(identity, job.id, safe_reason)
            return job

        backup_run_job = None
        backup_verify_job = None
        restore_run_job = None
        restore_completed_locally = False
        if job.type == JOB_TYPE_BACKUP_DEPLOYMENT_CREATE:
            backup_run_job = BackupCreateRunJobPayload.model_validate(job.payload)
        elif job.type == JOB_TYPE_BACKUP_DEPLOYMENT_VERIFY:
            backup_verify_job = BackupVerifyRunJobPayload.model_validate(job.payload)
        elif job.type == JOB_TYPE_RESTORE_DEPLOYMENT_CREATE_NEW:
            restore_run_job = RestoreCreateRunJobPayload.model_validate(job.payload)

        self.client.start_job(identity, job.id)
        self.client.append_job_log(identity, job.id, "info", f"Executing {job.type}")

        try:
            if backup_run_job is not None:
                result = self._execute_backup_run_job(identity, job, backup_run_job)
                self.client.complete_backup_run(
                    identity,
                    str(backup_run_job.backup_run_id),
                    job.id,
                    result,
                )
                return job

            if backup_verify_job is not None:
                result = self._execute_backup_verification_job(identity, job, backup_verify_job)
                self.client.complete_job(identity, job.id, result)
                return job

            if restore_run_job is not None:
                self.client.start_restore_run(identity, str(restore_run_job.restore_run_id), job.id)
                result = self._execute_restore_run_job(identity, job, restore_run_job)
                restore_completed_locally = True
                self.client.complete_restore_run(
                    identity,
                    str(restore_run_job.restore_run_id),
                    job.id,
                    result,
                )
                return job

            result = self._execute_job(identity, job)
        except Exception as exc:
            safe_error = sanitize_text(str(exc))
            if restore_run_job is not None and restore_completed_locally:
                safe_error = sanitize_text(
                    "Restore completed locally, but reporting completion to the API failed. "
                    "Manual reconciliation may be required. "
                    f"{exc}"
                )
            if backup_run_job is not None:
                self.client.fail_backup_run(
                    identity,
                    str(backup_run_job.backup_run_id),
                    job.id,
                    safe_error,
                )
            elif restore_run_job is not None:
                self.client.fail_restore_run(
                    identity,
                    str(restore_run_job.restore_run_id),
                    job.id,
                    safe_error,
                )
            elif backup_verify_job is not None:
                self.client.fail_job(identity, job.id, safe_error)
            else:
                self.client.fail_job(identity, job.id, safe_error)
            self.logger.warning("Job %s failed: %s", job.id, safe_error)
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
        if job.type == JOB_TYPE_BACKUP_DEPLOYMENT_CREATE:
            raise ValueError("backup.deployment.create must use the Stage 11C backup run flow.")
        if job.type == JOB_TYPE_BACKUP_DEPLOYMENT_VERIFY:
            raise ValueError("backup.deployment.verify must use the Stage 11D backup run flow.")
        if job.type == JOB_TYPE_RESTORE_DEPLOYMENT_CREATE_NEW:
            raise ValueError("restore.deployment.create_new must use the Stage 12C restore run flow.")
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
            return self._execute_template_deploy_job(identity, job)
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
        *,
        secret_values: Sequence[str] | None = None,
    ) -> dict[str, Any]:
        for message in result.log_messages:
            self.client.append_job_log(
                identity,
                job.id,
                "info",
                self._sanitize_runtime_text(message, secret_values),
            )
        if not result.success:
            raise RuntimeJobExecutionError(self._sanitize_runtime_text(result.message, secret_values))

        sanitized_result = redact_known_secret_values_in_value(
            result.model_dump(mode="json", exclude={"log_messages"}, exclude_none=True),
            secret_values,
        )
        return sanitize_json_mapping(sanitized_result)

    def _execute_backup_action(
        self,
        identity: AgentIdentity,
        job: AgentJob,
        result: BackupResult | BackupVerifyResult,
    ) -> dict[str, Any]:
        for message in result.log_messages:
            self.client.append_job_log(identity, job.id, "info", sanitize_text(message))
        if not result.success:
            raise RuntimeJobExecutionError(sanitize_text(result.message))
        return sanitize_json_mapping(
            result.model_dump(mode="json", exclude={"log_messages"}, exclude_none=True)
        )

    def _execute_restore_action(
        self,
        identity: AgentIdentity,
        job: AgentJob,
        result: RestoreResult,
    ) -> RestoreResult:
        for message in result.log_messages:
            self.client.append_job_log(identity, job.id, "info", sanitize_text(message))
        if not result.success:
            raise RuntimeJobExecutionError(sanitize_text(result.message))
        return result

    def _execute_backup_run_job(
        self,
        identity: AgentIdentity,
        job: AgentJob,
        payload: BackupCreateRunJobPayload,
    ) -> BackupArtifactResult:
        if self.deployment_backup_executor is None:
            raise RuntimeJobExecutionError("Backup execution is not configured on this agent.")

        self.client.append_job_log(
            identity,
            job.id,
            "info",
            f"Requesting backup context for run {payload.backup_run_id}",
        )
        context = self.client.get_backup_run_context(identity, str(payload.backup_run_id), job.id)
        self._validate_backup_context_against_job(payload, job, context)
        self.client.append_job_log(
            identity,
            job.id,
            "info",
            f"Creating backup artifact {context.artifact_name} for deployment {context.deployment_name}",
        )

        result = self.deployment_backup_executor.create_deployment_backup(context)
        for message in result.log_messages:
            self.client.append_job_log(identity, job.id, "info", sanitize_text(message))
        return result

    @staticmethod
    def _validate_backup_context_against_job(
        payload: BackupCreateRunJobPayload | BackupVerifyRunJobPayload,
        job: AgentJob,
        context: BackupExecutionContext,
    ) -> None:
        if str(context.job_id) != job.id:
            raise RuntimeJobExecutionError("Backup context job_id does not match the active job.")
        if context.backup_run_id != payload.backup_run_id:
            raise RuntimeJobExecutionError("Backup context backup_run_id does not match the active job.")
        if context.policy_id != payload.policy_id:
            raise RuntimeJobExecutionError("Backup context policy_id does not match the active job.")
        if context.deployment_id != payload.deployment_id:
            raise RuntimeJobExecutionError("Backup context deployment_id does not match the active job.")

    def _execute_backup_verification_job(
        self,
        identity: AgentIdentity,
        job: AgentJob,
        payload: BackupVerifyRunJobPayload,
    ) -> dict[str, Any]:
        if self.deployment_backup_executor is None:
            raise RuntimeJobExecutionError("Backup verification is not configured on this agent.")

        self.client.append_job_log(
            identity,
            job.id,
            "info",
            f"Requesting backup context for verification run {payload.backup_run_id}",
        )
        context = self.client.get_backup_run_context(identity, str(payload.backup_run_id), job.id)
        self._validate_backup_context_against_job(payload, job, context)
        self.client.append_job_log(
            identity,
            job.id,
            "info",
            f"Verifying backup artifact {context.artifact_name} for deployment {context.deployment_name}",
        )

        result = self.deployment_backup_executor.verify_deployment_backup(context)
        return self._execute_backup_action(identity, job, result)

    def _execute_restore_run_job(
        self,
        identity: AgentIdentity,
        job: AgentJob,
        payload: RestoreCreateRunJobPayload,
    ) -> RestoreResult:
        self.client.append_job_log(
            identity,
            job.id,
            "info",
            f"Requesting restore context for run {payload.restore_run_id}",
        )
        context = self.client.get_restore_run_context(identity, str(payload.restore_run_id), job.id)
        self._validate_restore_context_against_job(payload, job, context)
        self.client.append_job_log(
            identity,
            job.id,
            "info",
            f"Restoring backup {payload.backup_run_id} as new deployment {payload.new_deployment_name}",
        )
        result = self.restore_executor.restore_as_new_deployment(context)
        return self._execute_restore_action(identity, job, result)

    def _execute_template_deploy_job(
        self,
        identity: AgentIdentity,
        job: AgentJob,
    ) -> dict[str, Any]:
        template_id = str(job.payload["template_id"]).strip()
        deployment_name = str(job.payload["deployment_name"]).strip()
        deployment_id = str(job.payload["deployment_id"]).strip()
        self.client.append_job_log(
            identity,
            job.id,
            "info",
            f"Requesting template deployment execution context for {deployment_name}",
        )
        context = self.client.get_deployment_execution_context(identity, deployment_id, job.id)
        self._validate_template_deployment_context_against_job(job, context)
        self.client.append_job_log(
            identity,
            job.id,
            "info",
            f"Deploying built-in template {template_id} as {deployment_name}",
        )

        secret_values = tuple(context.secrets.values())
        try:
            result = self.runtime_adapter.deploy_template(
                context.template_id,
                context.deployment_name,
                parameters=context.parameters,
                secrets=context.secrets,
            )
        except Exception as exc:
            raise RuntimeJobExecutionError(
                self._sanitize_runtime_text(str(exc), secret_values)
            ) from exc

        return self._execute_runtime_action(
            identity,
            job,
            result,
            secret_values=secret_values,
        )

    @staticmethod
    def _validate_restore_context_against_job(
        payload: RestoreCreateRunJobPayload,
        job: AgentJob,
        context: RestoreExecutionContext,
    ) -> None:
        if str(context.job_id) != job.id:
            raise RuntimeJobExecutionError("Restore context job_id does not match the active job.")
        if context.restore_run_id != payload.restore_run_id:
            raise RuntimeJobExecutionError("Restore context restore_run_id does not match the active job.")
        if context.backup_run_id != payload.backup_run_id:
            raise RuntimeJobExecutionError("Restore context backup_run_id does not match the active job.")
        if context.new_deployment_name != payload.new_deployment_name:
            raise RuntimeJobExecutionError("Restore context new_deployment_name does not match the active job.")

    @staticmethod
    def _validate_template_deployment_context_against_job(
        job: AgentJob,
        context: TemplateDeploymentExecutionContext,
    ) -> None:
        if context.job_id != job.id:
            raise RuntimeJobExecutionError("Template deployment context job_id does not match the active job.")
        if context.deployment_id != str(job.payload["deployment_id"]).strip():
            raise RuntimeJobExecutionError(
                "Template deployment context deployment_id does not match the active job."
            )
        if context.template_id != str(job.payload["template_id"]).strip():
            raise RuntimeJobExecutionError(
                "Template deployment context template_id does not match the active job."
            )
        if context.deployment_name != str(job.payload["deployment_name"]).strip():
            raise RuntimeJobExecutionError(
                "Template deployment context deployment_name does not match the active job."
            )

    @staticmethod
    def _sanitize_runtime_text(value: str, secret_values: Sequence[str] | None) -> str:
        return sanitize_text(redact_known_secret_values(value, secret_values))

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
        validate_job_payload(job.type, job.payload)
