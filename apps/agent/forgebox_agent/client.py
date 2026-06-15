from collections.abc import Mapping
from typing import Any

import httpx

from forgebox_agent.audit import (
    sanitize_audit_message,
    sanitize_audit_reference,
    sanitize_correlation_id,
    validate_audit_metadata,
)
from forgebox_agent.backup import BackupArtifactResult, BackupExecutionContext
from forgebox_agent.health import HealthSnapshot, ManagedDeploymentHealthTarget
from forgebox_agent.identity import AgentIdentity
from forgebox_agent.host_info import AgentHostInfo
from forgebox_agent.jobs import AgentJob
from forgebox_agent.metrics import MetricSnapshot
from forgebox_agent.restore import RestoreExecutionContext, RestoreResult
from forgebox_agent.system_info import AgentSystemInfo
from forgebox_agent.templates.execution import TemplateDeploymentExecutionContext


class ForgeBoxAgentClient:
    def __init__(
        self,
        api_url: str,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.api_url = api_url.rstrip("/")
        self._owns_client = http_client is None
        self._http_client = http_client or httpx.Client(base_url=self.api_url, timeout=10.0)

    def _request_json(
        self,
        method: str,
        path: str,
        *,
        json: Mapping[str, Any] | None = None,
    ) -> Mapping[str, Any]:
        response = self._http_client.request(method, path, json=json)
        response.raise_for_status()
        return response.json()

    @staticmethod
    def _agent_auth_payload(identity: AgentIdentity) -> dict[str, str]:
        return {
            "agent_id": identity.agent_id,
            "agent_token": identity.agent_token,
        }

    def register(
        self,
        join_token: str,
        agent_name: str,
        agent_version: str,
        system_info: AgentSystemInfo,
    ) -> AgentIdentity:
        payload = self._request_json(
            "POST",
            "/api/v1/agents/register",
            json={
                "join_token": join_token,
                "hostname": agent_name,
                "os_name": system_info.os_name,
                "os_version": system_info.os_version,
                "architecture": system_info.architecture,
                "agent_version": agent_version,
            },
        )
        return AgentIdentity(
            agent_id=payload["agent_id"],
            node_id=payload["node_id"],
            agent_token=payload["agent_token"],
        )

    def heartbeat(
        self,
        identity: AgentIdentity,
        status: str = "online",
    ) -> Mapping[str, Any]:
        return self._request_json(
            "POST",
            "/api/v1/agents/heartbeat",
            json={
                **self._agent_auth_payload(identity),
                "status": status,
            },
        )

    def submit_metrics(
        self,
        identity: AgentIdentity,
        metrics: MetricSnapshot,
    ) -> Mapping[str, Any]:
        return self._request_json(
            "POST",
            "/api/v1/agents/metrics",
            json={
                **self._agent_auth_payload(identity),
                **metrics.model_dump(mode="json"),
            },
        )

    def submit_host_info(
        self,
        identity: AgentIdentity,
        host_info: AgentHostInfo,
    ) -> Mapping[str, Any]:
        return self._request_json(
            "POST",
            "/api/v1/agents/host-info",
            json={
                **self._agent_auth_payload(identity),
                **host_info.to_payload(),
            },
        )

    def submit_health_snapshots(
        self,
        identity: AgentIdentity,
        snapshots: list[HealthSnapshot],
    ) -> Mapping[str, Any]:
        return self._request_json(
            "POST",
            "/api/v1/agents/health-snapshots",
            json={
                **self._agent_auth_payload(identity),
                "snapshots": [
                    {
                        "target_type": snapshot.target_type,
                        "target_id": snapshot.target_id,
                        "status": snapshot.status,
                        "summary": snapshot.summary,
                        "observed_at": snapshot.checked_at.isoformat(),
                        "metadata": snapshot.details,
                    }
                    for snapshot in snapshots
                ],
            },
        )

    def list_deployment_health_targets(
        self,
        identity: AgentIdentity,
    ) -> list[ManagedDeploymentHealthTarget]:
        payload = self._request_json(
            "POST",
            "/api/v1/agents/deployments/health-targets",
            json=self._agent_auth_payload(identity),
        )
        return [ManagedDeploymentHealthTarget.model_validate(item) for item in payload.get("targets", [])]

    def get_system_info(self) -> Mapping[str, Any]:
        return self._request_json("GET", "/api/v1/system/info")

    def submit_audit_event(
        self,
        identity: AgentIdentity,
        *,
        event_type: str,
        resource_type: str,
        resource_id: str | None = None,
        outcome: str,
        severity: str = "info",
        correlation_id: str | None = None,
        message: str,
        metadata: Mapping[str, Any] | None = None,
    ) -> Mapping[str, Any]:
        return self._request_json(
            "POST",
            "/api/v1/agents/audit-events",
            json={
                **self._agent_auth_payload(identity),
                "event_type": event_type,
                "resource_type": resource_type,
                "resource_id": sanitize_audit_reference(resource_id, field_name="resource_id"),
                "outcome": outcome,
                "severity": severity,
                "correlation_id": sanitize_correlation_id(correlation_id),
                "message": sanitize_audit_message(message),
                "metadata": validate_audit_metadata(metadata),
            },
        )

    def poll_job(self, identity: AgentIdentity) -> AgentJob | None:
        payload = self._request_json(
            "POST",
            "/api/v1/agents/jobs/poll",
            json=self._agent_auth_payload(identity),
        )
        if payload["job"] is None:
            return None
        return AgentJob.model_validate(payload["job"])

    def start_job(
        self,
        identity: AgentIdentity,
        job_id: str,
    ) -> Mapping[str, Any]:
        return self._request_json(
            "POST",
            f"/api/v1/agents/jobs/{job_id}/start",
            json=self._agent_auth_payload(identity),
        )

    def append_job_log(
        self,
        identity: AgentIdentity,
        job_id: str,
        level: str,
        message: str,
    ) -> Mapping[str, Any]:
        return self._request_json(
            "POST",
            f"/api/v1/agents/jobs/{job_id}/log",
            json={
                **self._agent_auth_payload(identity),
                "level": level,
                "message": message,
            },
        )

    def complete_job(
        self,
        identity: AgentIdentity,
        job_id: str,
        result: dict[str, Any],
    ) -> Mapping[str, Any]:
        return self._request_json(
            "POST",
            f"/api/v1/agents/jobs/{job_id}/complete",
            json={
                **self._agent_auth_payload(identity),
                "result": result,
            },
        )

    def fail_job(
        self,
        identity: AgentIdentity,
        job_id: str,
        error_message: str,
    ) -> Mapping[str, Any]:
        return self._request_json(
            "POST",
            f"/api/v1/agents/jobs/{job_id}/fail",
            json={
                **self._agent_auth_payload(identity),
                "error_message": error_message,
            },
        )

    def get_deployment_execution_context(
        self,
        identity: AgentIdentity,
        deployment_id: str,
        job_id: str,
    ) -> TemplateDeploymentExecutionContext:
        payload = self._request_json(
            "POST",
            f"/api/v1/agents/deployments/{deployment_id}/execution-context",
            json={
                **self._agent_auth_payload(identity),
                "job_id": job_id,
            },
        )
        return TemplateDeploymentExecutionContext.model_validate(payload)

    def get_backup_run_context(
        self,
        identity: AgentIdentity,
        backup_run_id: str,
        job_id: str,
    ) -> BackupExecutionContext:
        payload = self._request_json(
            "POST",
            f"/api/v1/agents/backup-runs/{backup_run_id}/context",
            json={
                **self._agent_auth_payload(identity),
                "job_id": job_id,
            },
        )
        return BackupExecutionContext.model_validate(payload)

    def complete_backup_run(
        self,
        identity: AgentIdentity,
        backup_run_id: str,
        job_id: str,
        result: BackupArtifactResult,
    ) -> Mapping[str, Any]:
        return self._request_json(
            "POST",
            f"/api/v1/agents/backup-runs/{backup_run_id}/complete",
            json={
                **self._agent_auth_payload(identity),
                "job_id": job_id,
                "result": result.model_dump(mode="json", exclude={"log_messages", "status"}),
            },
        )

    def fail_backup_run(
        self,
        identity: AgentIdentity,
        backup_run_id: str,
        job_id: str,
        error_message: str,
    ) -> Mapping[str, Any]:
        return self._request_json(
            "POST",
            f"/api/v1/agents/backup-runs/{backup_run_id}/fail",
            json={
                **self._agent_auth_payload(identity),
                "job_id": job_id,
                "error_message": error_message,
            },
        )

    def get_restore_run_context(
        self,
        identity: AgentIdentity,
        restore_run_id: str,
        job_id: str,
    ) -> RestoreExecutionContext:
        payload = self._request_json(
            "POST",
            f"/api/v1/agents/restore-runs/{restore_run_id}/context",
            json={
                **self._agent_auth_payload(identity),
                "job_id": job_id,
            },
        )
        return RestoreExecutionContext.model_validate(payload)

    def start_restore_run(
        self,
        identity: AgentIdentity,
        restore_run_id: str,
        job_id: str,
    ) -> Mapping[str, Any]:
        return self._request_json(
            "POST",
            f"/api/v1/agents/restore-runs/{restore_run_id}/start",
            json={
                **self._agent_auth_payload(identity),
                "job_id": job_id,
            },
        )

    def complete_restore_run(
        self,
        identity: AgentIdentity,
        restore_run_id: str,
        job_id: str,
        result: RestoreResult,
    ) -> Mapping[str, Any]:
        return self._request_json(
            "POST",
            f"/api/v1/agents/restore-runs/{restore_run_id}/complete",
            json={
                **self._agent_auth_payload(identity),
                "job_id": job_id,
                "result": {
                    "message": result.message,
                    "runtime": result.runtime,
                    "target_deployment_status": result.target_deployment_status,
                    "template_id": result.template_id,
                    "runtime_deployment_id": result.runtime_deployment_id,
                    "working_directory": result.working_directory,
                    "ports": result.ports,
                    "services": result.services,
                    "named_volumes": result.named_volumes,
                    "volume_restore_status": result.volume_restore_status,
                    "volume_restore_message": result.volume_restore_message,
                },
            },
        )

    def fail_restore_run(
        self,
        identity: AgentIdentity,
        restore_run_id: str,
        job_id: str,
        error_message: str,
    ) -> Mapping[str, Any]:
        return self._request_json(
            "POST",
            f"/api/v1/agents/restore-runs/{restore_run_id}/fail",
            json={
                **self._agent_auth_payload(identity),
                "job_id": job_id,
                "error_message": error_message,
            },
        )

    def reject_job(
        self,
        identity: AgentIdentity,
        job_id: str,
        reason: str,
    ) -> Mapping[str, Any]:
        return self._request_json(
            "POST",
            f"/api/v1/agents/jobs/{job_id}/reject",
            json={
                **self._agent_auth_payload(identity),
                "reason": reason,
            },
        )

    def close(self) -> None:
        if self._owns_client:
            self._http_client.close()
