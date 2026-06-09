from datetime import UTC, datetime
from uuid import uuid4

import httpx
import pytest

from forgebox_agent.backup import BackupArtifactResult, BackupExecutionContext
from forgebox_agent.identity import AgentIdentity
from forgebox_agent.jobs import AgentJob, AgentJobRunner
from forgebox_agent.metrics import MetricSnapshot
from forgebox_agent.restore import RestoreExecutionContext, RestoreResult
from forgebox_agent.runtime import RuntimeActionResult
from forgebox_agent.templates.execution import TemplateDeploymentExecutionContext


def _identity() -> AgentIdentity:
    return AgentIdentity(
        agent_id="11111111-1111-1111-1111-111111111111",
        node_id="22222222-2222-2222-2222-222222222222",
        agent_token="fb_agent_registered",
    )


def _metrics() -> MetricSnapshot:
    return MetricSnapshot(
        cpu_percent=12.5,
        memory_total_bytes=16_000,
        memory_used_bytes=8_000,
        memory_percent=50.0,
        disk_total_bytes=100_000,
        disk_used_bytes=40_000,
        disk_percent=40.0,
        uptime_seconds=100,
        collected_at=datetime(2026, 5, 23, 12, 0, tzinfo=UTC),
    )


def test_no_job_response_is_handled_cleanly() -> None:
    class StubClient:
        def poll_job(self, identity: AgentIdentity):
            return None

    runner = AgentJobRunner(
        client=StubClient(),
        disk_path="/",
        metrics_getter=lambda disk_path: _metrics(),
    )

    assert runner.poll_and_process(_identity()) is None


def test_ping_job_starts_logs_and_completes_in_order() -> None:
    class StubClient:
        def __init__(self) -> None:
            self.calls: list[tuple[str, object]] = []

        def poll_job(self, identity: AgentIdentity) -> AgentJob:
            self.calls.append(("poll", identity.agent_id))
            return AgentJob(id="job-1", type="agent.ping", payload={})

        def start_job(self, identity: AgentIdentity, job_id: str):
            self.calls.append(("start", job_id))
            return {"status": "running"}

        def append_job_log(self, identity: AgentIdentity, job_id: str, level: str, message: str):
            self.calls.append(("log", message))
            return {"message": message}

        def complete_job(self, identity: AgentIdentity, job_id: str, result: dict[str, object]):
            self.calls.append(("complete", result))
            return {"status": "succeeded"}

        def fail_job(self, identity: AgentIdentity, job_id: str, error_message: str):
            raise AssertionError("fail_job should not be called for agent.ping")

        def reject_job(self, identity: AgentIdentity, job_id: str, reason: str):
            raise AssertionError("reject_job should not be called for agent.ping")

        def submit_metrics(self, identity: AgentIdentity, metrics: MetricSnapshot):
            raise AssertionError("submit_metrics should not be called for agent.ping")

        def get_system_info(self):
            return {"name": "ForgeBox API"}

    client = StubClient()
    runner = AgentJobRunner(
        client=client,
        disk_path="/",
        metrics_getter=lambda disk_path: _metrics(),
    )

    job = runner.poll_and_process(_identity())

    assert job is not None
    assert [call[0] for call in client.calls] == ["poll", "start", "log", "complete"]
    assert client.calls[-1][1] == {"message": "pong"}


def test_runtime_job_emits_job_and_runtime_audit_events_with_correlation_id() -> None:
    class StubClient:
        def __init__(self) -> None:
            self.audit_events: list[dict[str, object]] = []
            self.completed: list[dict[str, object]] = []

        def poll_job(self, identity: AgentIdentity) -> AgentJob:
            return AgentJob(
                id="job-1",
                type="runtime.compose.deploy_smoke_app",
                correlation_id="corr-job-1",
                payload={},
            )

        def start_job(self, identity: AgentIdentity, job_id: str):
            return {"status": "running"}

        def append_job_log(self, identity: AgentIdentity, job_id: str, level: str, message: str):
            return {"message": message}

        def complete_job(self, identity: AgentIdentity, job_id: str, result: dict[str, object]):
            self.completed.append(result)
            return {"status": "succeeded"}

        def fail_job(self, identity: AgentIdentity, job_id: str, error_message: str):
            raise AssertionError("fail_job should not be called")

        def reject_job(self, identity: AgentIdentity, job_id: str, reason: str):
            raise AssertionError("reject_job should not be called")

        def submit_metrics(self, identity: AgentIdentity, metrics: MetricSnapshot):
            raise AssertionError("submit_metrics should not be called")

        def submit_audit_event(self, identity: AgentIdentity, **payload):
            self.audit_events.append(payload)
            return {"status": "ok"}

        def get_system_info(self):
            return {"name": "ForgeBox API"}

    class StubRuntimeAdapter:
        def inspect_capabilities(self):
            raise AssertionError("inspect_capabilities should not be called")

        def deploy_smoke_app(self):
            return RuntimeActionResult(
                success=True,
                message="Smoke app deployed.",
                details={"project_name": "forgebox-smoke-app"},
                log_messages=["deploying"],
            )

        def list_deployments(self):
            raise AssertionError("list_deployments should not be called")

        def refresh_deployment(self, deployment_name: str, template_id: str | None = None):
            raise AssertionError("refresh_deployment should not be called")

        def start_deployment(self, deployment_name: str, template_id: str | None = None):
            raise AssertionError("start_deployment should not be called")

        def stop_deployment(self, deployment_name: str, template_id: str | None = None):
            raise AssertionError("stop_deployment should not be called")

        def restart_deployment(self, deployment_name: str, template_id: str | None = None):
            raise AssertionError("restart_deployment should not be called")

        def remove_deployment(self, deployment_name: str, template_id: str | None = None):
            raise AssertionError("remove_deployment should not be called")

        def stop_smoke_app(self):
            raise AssertionError("stop_smoke_app should not be called")

        def remove_smoke_app(self):
            raise AssertionError("remove_smoke_app should not be called")

    client = StubClient()
    runner = AgentJobRunner(
        client=client,
        disk_path="/",
        metrics_getter=lambda disk_path: _metrics(),
        runtime_adapter=StubRuntimeAdapter(),  # type: ignore[arg-type]
    )

    runner.poll_and_process(_identity())

    assert [event["event_type"] for event in client.audit_events] == [
        "agent.job.polled",
        "agent.job.started",
        "agent.runtime.action_started",
        "agent.runtime.action_completed",
        "agent.job.completed",
    ]
    assert all(event["correlation_id"] == "corr-job-1" for event in client.audit_events)
    assert client.audit_events[2]["resource_type"] == "system"
    assert client.completed == [
        {
            "success": True,
            "message": "Smoke app deployed.",
            "runtime": "docker_compose",
            "details": {"project_name": "forgebox-smoke-app"},
        }
    ]


def test_backup_job_emits_backup_audit_events() -> None:
    job_id = str(uuid4())
    backup_run_id = uuid4()
    policy_id = uuid4()
    deployment_id = uuid4()

    class StubClient:
        def __init__(self) -> None:
            self.audit_events: list[dict[str, object]] = []

        def poll_job(self, identity: AgentIdentity) -> AgentJob:
            return AgentJob(
                id=job_id,
                type="backup.deployment.create",
                correlation_id="corr-backup-1",
                payload={
                    "backup_run_id": str(backup_run_id),
                    "policy_id": str(policy_id),
                    "deployment_id": str(deployment_id),
                },
            )

        def start_job(self, identity: AgentIdentity, job_id: str):
            return {"status": "running"}

        def append_job_log(self, identity: AgentIdentity, job_id: str, level: str, message: str):
            return {"message": message}

        def complete_job(self, identity: AgentIdentity, job_id: str, result: dict[str, object]):
            raise AssertionError("complete_job should not be called for backup runs")

        def fail_job(self, identity: AgentIdentity, job_id: str, error_message: str):
            raise AssertionError("fail_job should not be called")

        def get_backup_run_context(self, identity: AgentIdentity, backup_run_id_raw: str, job_id_raw: str):
            return BackupExecutionContext.model_validate(
                    {
                        "backup_run_id": str(backup_run_id),
                        "policy_id": str(policy_id),
                        "job_id": job_id,
                        "deployment_id": str(deployment_id),
                        "deployment_name": "whoami-demo",
                    "target_type": "local_agent_filesystem",
                    "scopes": ["deployment_metadata"],
                    "artifact_name": "whoami-demo.tar.gz",
                    "deployment_metadata": {"template_id": "whoami"},
                    "runtime": "docker_compose",
                    "runtime_deployment_id": "whoami-demo",
                    "compose_directory": "/var/lib/forgebox-agent/runtime/compose/whoami-demo",
                    "named_volumes": [],
                }
            )

        def complete_backup_run(self, identity: AgentIdentity, backup_run_id_raw: str, job_id_raw: str, result):
            return {"status": "succeeded"}

        def fail_backup_run(self, identity: AgentIdentity, backup_run_id_raw: str, job_id_raw: str, error_message: str):
            raise AssertionError("fail_backup_run should not be called")

        def reject_job(self, identity: AgentIdentity, job_id: str, reason: str):
            raise AssertionError("reject_job should not be called")

        def submit_metrics(self, identity: AgentIdentity, metrics: MetricSnapshot):
            raise AssertionError("submit_metrics should not be called")

        def submit_audit_event(self, identity: AgentIdentity, **payload):
            self.audit_events.append(payload)
            return {"status": "ok"}

        def get_system_info(self):
            return {"name": "ForgeBox API"}

    class StubBackupExecutor:
        def create_deployment_backup(self, context):
            return BackupArtifactResult(
                message="Backup archive created.",
                artifact_name="whoami-demo.tar.gz",
                artifact_path="/var/lib/forgebox-agent/backups/whoami-demo.tar.gz",
                size_bytes=4096,
                checksum_sha256="a" * 64,
                log_messages=["backup created"],
            )

        def verify_deployment_backup(self, context):
            raise AssertionError("verify_deployment_backup should not be called")

    client = StubClient()
    runner = AgentJobRunner(
        client=client,
        disk_path="/",
        metrics_getter=lambda disk_path: _metrics(),
        deployment_backup_executor=StubBackupExecutor(),  # type: ignore[arg-type]
    )

    runner.poll_and_process(_identity())

    assert [event["event_type"] for event in client.audit_events] == [
        "agent.job.polled",
        "agent.job.started",
        "agent.backup.started",
        "agent.backup.completed",
        "agent.job.completed",
    ]
    assert client.audit_events[2]["resource_type"] == "backup_run"
    assert client.audit_events[2]["resource_id"] == str(backup_run_id)
    assert all(event["correlation_id"] == "corr-backup-1" for event in client.audit_events)


def test_backup_job_emits_redacted_backup_failure_audit_event() -> None:
    job_id = str(uuid4())
    backup_run_id = uuid4()
    policy_id = uuid4()
    deployment_id = uuid4()

    class StubClient:
        def __init__(self) -> None:
            self.audit_events: list[dict[str, object]] = []
            self.failures: list[str] = []

        def poll_job(self, identity: AgentIdentity) -> AgentJob:
            return AgentJob(
                id=job_id,
                type="backup.deployment.create",
                correlation_id="corr-backup-failure-1",
                payload={
                    "backup_run_id": str(backup_run_id),
                    "policy_id": str(policy_id),
                    "deployment_id": str(deployment_id),
                },
            )

        def start_job(self, identity: AgentIdentity, job_id: str):
            return {"status": "running"}

        def append_job_log(self, identity: AgentIdentity, job_id: str, level: str, message: str):
            return {"message": message}

        def complete_job(self, identity: AgentIdentity, job_id: str, result: dict[str, object]):
            raise AssertionError("complete_job should not be called")

        def fail_job(self, identity: AgentIdentity, job_id: str, error_message: str):
            raise AssertionError("fail_job should not be called")

        def get_backup_run_context(self, identity: AgentIdentity, backup_run_id_raw: str, job_id_raw: str):
            return BackupExecutionContext.model_validate(
                {
                    "backup_run_id": str(backup_run_id),
                    "policy_id": str(policy_id),
                    "job_id": job_id,
                    "deployment_id": str(deployment_id),
                    "deployment_name": "whoami-demo",
                    "target_type": "local_agent_filesystem",
                    "scopes": ["deployment_metadata"],
                    "artifact_name": "whoami-demo.tar.gz",
                    "deployment_metadata": {"template_id": "whoami"},
                    "runtime": "docker_compose",
                    "runtime_deployment_id": "whoami-demo",
                    "compose_directory": "/var/lib/forgebox-agent/runtime/compose/whoami-demo",
                    "named_volumes": [],
                }
            )

        def complete_backup_run(self, identity: AgentIdentity, backup_run_id_raw: str, job_id_raw: str, result):
            raise AssertionError("complete_backup_run should not be called")

        def fail_backup_run(self, identity: AgentIdentity, backup_run_id_raw: str, job_id_raw: str, error_message: str):
            self.failures.append(error_message)
            return {"status": "failed"}

        def reject_job(self, identity: AgentIdentity, job_id: str, reason: str):
            raise AssertionError("reject_job should not be called")

        def submit_metrics(self, identity: AgentIdentity, metrics: MetricSnapshot):
            raise AssertionError("submit_metrics should not be called")

        def submit_audit_event(self, identity: AgentIdentity, **payload):
            self.audit_events.append(payload)
            return {"status": "ok"}

        def get_system_info(self):
            return {"name": "ForgeBox API"}

    class ExplodingBackupExecutor:
        def create_deployment_backup(self, context):
            raise RuntimeError("fb_agent_secret backup exploded")

        def verify_deployment_backup(self, context):
            raise AssertionError("verify_deployment_backup should not be called")

    client = StubClient()
    runner = AgentJobRunner(
        client=client,
        disk_path="/",
        metrics_getter=lambda disk_path: _metrics(),
        deployment_backup_executor=ExplodingBackupExecutor(),  # type: ignore[arg-type]
    )

    runner.poll_and_process(_identity())

    assert client.failures == ["[redacted-token] backup exploded"]
    assert [event["event_type"] for event in client.audit_events] == [
        "agent.job.polled",
        "agent.job.started",
        "agent.backup.started",
        "agent.backup.failed",
        "agent.job.failed",
    ]
    assert client.audit_events[3]["metadata"]["error_message"] == "[redacted-token] backup exploded"
    assert all(event["correlation_id"] == "corr-backup-failure-1" for event in client.audit_events)


def test_restore_job_emits_restore_failure_audit_event() -> None:
    job_id = str(uuid4())
    backup_run_id = uuid4()
    restore_run_id = uuid4()

    class StubClient:
        def __init__(self) -> None:
            self.audit_events: list[dict[str, object]] = []
            self.failures: list[str] = []

        def poll_job(self, identity: AgentIdentity) -> AgentJob:
            return AgentJob(
                id=job_id,
                type="restore.deployment.create_new",
                correlation_id="corr-restore-1",
                payload={
                    "restore_run_id": str(restore_run_id),
                    "backup_run_id": str(backup_run_id),
                    "new_deployment_name": "whoami-restored",
                },
            )

        def start_job(self, identity: AgentIdentity, job_id: str):
            return {"status": "running"}

        def append_job_log(self, identity: AgentIdentity, job_id: str, level: str, message: str):
            return {"message": message}

        def complete_job(self, identity: AgentIdentity, job_id: str, result: dict[str, object]):
            raise AssertionError("complete_job should not be called")

        def fail_job(self, identity: AgentIdentity, job_id: str, error_message: str):
            raise AssertionError("fail_job should not be called")

        def get_restore_run_context(self, identity: AgentIdentity, restore_run_id_raw: str, job_id_raw: str):
            return RestoreExecutionContext.model_validate(
                    {
                        "restore_run_id": str(restore_run_id),
                        "backup_run_id": str(backup_run_id),
                        "job_id": job_id,
                        "source_deployment_id": str(uuid4()),
                        "source_deployment_name": "whoami-demo",
                    "target_agent_id": identity.agent_id,
                    "target_node_id": identity.node_id,
                    "new_deployment_name": "whoami-restored",
                    "restore_mode": "restore_as_new_deployment",
                    "artifact_name": "whoami-demo.tar.gz",
                    "artifact_path": "/var/lib/forgebox-agent/backups/whoami-demo.tar.gz",
                    "source_deployment_metadata": {"template_id": "whoami"},
                }
            )

        def start_restore_run(self, identity: AgentIdentity, restore_run_id_raw: str, job_id_raw: str):
            return {"status": "running"}

        def complete_restore_run(self, identity: AgentIdentity, restore_run_id_raw: str, job_id_raw: str, result):
            raise AssertionError("complete_restore_run should not be called")

        def fail_restore_run(self, identity: AgentIdentity, restore_run_id_raw: str, job_id_raw: str, error_message: str):
            self.failures.append(error_message)
            return {"status": "failed"}

        def reject_job(self, identity: AgentIdentity, job_id: str, reason: str):
            raise AssertionError("reject_job should not be called")

        def submit_metrics(self, identity: AgentIdentity, metrics: MetricSnapshot):
            raise AssertionError("submit_metrics should not be called")

        def submit_audit_event(self, identity: AgentIdentity, **payload):
            self.audit_events.append(payload)
            return {"status": "ok"}

        def get_system_info(self):
            return {"name": "ForgeBox API"}

    class ExplodingRestoreExecutor:
        def restore_as_new_deployment(self, context):
            raise RuntimeError("fb_agent_secret restore exploded")

    client = StubClient()
    runner = AgentJobRunner(
        client=client,
        disk_path="/",
        metrics_getter=lambda disk_path: _metrics(),
        restore_executor=ExplodingRestoreExecutor(),  # type: ignore[arg-type]
    )

    runner.poll_and_process(_identity())

    assert client.failures == ["[redacted-token] restore exploded"]
    assert [event["event_type"] for event in client.audit_events] == [
        "agent.job.polled",
        "agent.job.started",
        "agent.restore.started",
        "agent.restore.failed",
        "agent.job.failed",
    ]
    assert client.audit_events[3]["metadata"]["error_message"] == "[redacted-token] restore exploded"
    assert all(event["correlation_id"] == "corr-restore-1" for event in client.audit_events)


def test_audit_submission_failure_does_not_crash_job_processing(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level("WARNING")

    class StubClient:
        def __init__(self) -> None:
            self.completed: list[dict[str, object]] = []

        def poll_job(self, identity: AgentIdentity) -> AgentJob:
            return AgentJob(id="job-1", type="agent.ping", correlation_id="corr-job-1", payload={})

        def start_job(self, identity: AgentIdentity, job_id: str):
            return {"status": "running"}

        def append_job_log(self, identity: AgentIdentity, job_id: str, level: str, message: str):
            return {"message": message}

        def complete_job(self, identity: AgentIdentity, job_id: str, result: dict[str, object]):
            self.completed.append(result)
            return {"status": "succeeded"}

        def fail_job(self, identity: AgentIdentity, job_id: str, error_message: str):
            raise AssertionError("fail_job should not be called")

        def reject_job(self, identity: AgentIdentity, job_id: str, reason: str):
            raise AssertionError("reject_job should not be called")

        def submit_metrics(self, identity: AgentIdentity, metrics: MetricSnapshot):
            raise AssertionError("submit_metrics should not be called")

        def submit_audit_event(self, identity: AgentIdentity, **payload):
            raise httpx.ConnectError("audit api unavailable")

        def get_system_info(self):
            return {"name": "ForgeBox API"}

    client = StubClient()
    runner = AgentJobRunner(
        client=client,
        disk_path="/",
        metrics_getter=lambda disk_path: _metrics(),
    )

    job = runner.poll_and_process(_identity())

    assert job is not None
    assert client.completed == [{"message": "pong"}]
    assert "Audit event submission failed" in caplog.text


def test_self_check_returns_safe_fields_without_token() -> None:
    class StubClient:
        def poll_job(self, identity: AgentIdentity) -> AgentJob:
            return AgentJob(id="job-1", type="agent.self_check", payload={})

        def start_job(self, identity: AgentIdentity, job_id: str):
            return {"status": "running"}

        def append_job_log(self, identity: AgentIdentity, job_id: str, level: str, message: str):
            return {"message": message}

        def complete_job(self, identity: AgentIdentity, job_id: str, result: dict[str, object]):
            self.result = result
            return {"status": "succeeded"}

        def fail_job(self, identity: AgentIdentity, job_id: str, error_message: str):
            raise AssertionError("fail_job should not be called for agent.self_check")

        def reject_job(self, identity: AgentIdentity, job_id: str, reason: str):
            raise AssertionError("reject_job should not be called for agent.self_check")

        def submit_metrics(self, identity: AgentIdentity, metrics: MetricSnapshot):
            raise AssertionError("submit_metrics should not be called for agent.self_check")

        def get_system_info(self):
            return {"name": "ForgeBox API", "stage": "stage4"}

    client = StubClient()
    runner = AgentJobRunner(
        client=client,
        disk_path="/",
        metrics_getter=lambda disk_path: _metrics(),
    )

    runner.poll_and_process(_identity())

    assert client.result == {
        "identity_loaded": True,
        "api_reachable": True,
        "metrics_collector_available": True,
    }
    assert "fb_agent_registered" not in str(client.result)


def test_collect_metrics_once_submits_metrics_and_completes() -> None:
    class StubClient:
        def __init__(self) -> None:
            self.metrics_submissions: list[MetricSnapshot] = []
            self.completed: list[dict[str, object]] = []

        def poll_job(self, identity: AgentIdentity) -> AgentJob:
            return AgentJob(id="job-1", type="agent.collect_metrics_once", payload={})

        def start_job(self, identity: AgentIdentity, job_id: str):
            return {"status": "running"}

        def append_job_log(self, identity: AgentIdentity, job_id: str, level: str, message: str):
            return {"message": message}

        def submit_metrics(self, identity: AgentIdentity, metrics: MetricSnapshot):
            self.metrics_submissions.append(metrics)
            return {"status": "ok"}

        def complete_job(self, identity: AgentIdentity, job_id: str, result: dict[str, object]):
            self.completed.append(result)
            return {"status": "succeeded"}

        def fail_job(self, identity: AgentIdentity, job_id: str, error_message: str):
            raise AssertionError("fail_job should not be called for successful collect_metrics_once")

        def reject_job(self, identity: AgentIdentity, job_id: str, reason: str):
            raise AssertionError("reject_job should not be called for allowlisted job")

        def get_system_info(self):
            return {"name": "ForgeBox API"}

    client = StubClient()
    runner = AgentJobRunner(
        client=client,
        disk_path="/data",
        metrics_getter=lambda disk_path: _metrics(),
    )

    runner.poll_and_process(_identity())

    assert len(client.metrics_submissions) == 1
    assert client.completed == [{"message": "metrics submitted"}]


def test_unknown_job_type_is_rejected_without_execution() -> None:
    class StubClient:
        def __init__(self) -> None:
            self.start_calls = 0
            self.reject_calls: list[str] = []

        def poll_job(self, identity: AgentIdentity) -> AgentJob:
            return AgentJob(id="job-1", type="agent.run_command", payload={"command": "rm -rf /"})

        def start_job(self, identity: AgentIdentity, job_id: str):
            self.start_calls += 1
            return {"status": "running"}

        def append_job_log(self, identity: AgentIdentity, job_id: str, level: str, message: str):
            return {"message": message}

        def complete_job(self, identity: AgentIdentity, job_id: str, result: dict[str, object]):
            raise AssertionError("complete_job should not be called for unsupported jobs")

        def fail_job(self, identity: AgentIdentity, job_id: str, error_message: str):
            raise AssertionError("fail_job should not be called for unsupported jobs")

        def reject_job(self, identity: AgentIdentity, job_id: str, reason: str):
            self.reject_calls.append(reason)
            return {"status": "rejected"}

        def submit_metrics(self, identity: AgentIdentity, metrics: MetricSnapshot):
            raise AssertionError("submit_metrics should not be called for unsupported jobs")

        def get_system_info(self):
            return {"name": "ForgeBox API"}

    client = StubClient()
    runner = AgentJobRunner(
        client=client,
        disk_path="/",
        metrics_getter=lambda disk_path: _metrics(),
    )

    runner.poll_and_process(_identity())

    assert client.start_calls == 0
    assert client.reject_calls == ["unsupported job type"]


def test_handler_exception_marks_job_failed() -> None:
    class StubClient:
        def __init__(self) -> None:
            self.failures: list[str] = []

        def poll_job(self, identity: AgentIdentity) -> AgentJob:
            return AgentJob(id="job-1", type="agent.collect_metrics_once", payload={})

        def start_job(self, identity: AgentIdentity, job_id: str):
            return {"status": "running"}

        def append_job_log(self, identity: AgentIdentity, job_id: str, level: str, message: str):
            return {"message": message}

        def complete_job(self, identity: AgentIdentity, job_id: str, result: dict[str, object]):
            raise AssertionError("complete_job should not be called when the handler fails")

        def fail_job(self, identity: AgentIdentity, job_id: str, error_message: str):
            self.failures.append(error_message)
            return {"status": "failed"}

        def reject_job(self, identity: AgentIdentity, job_id: str, reason: str):
            raise AssertionError("reject_job should not be called for allowlisted job")

        def submit_metrics(self, identity: AgentIdentity, metrics: MetricSnapshot):
            raise httpx.ConnectError("API unavailable")

        def get_system_info(self):
            return {"name": "ForgeBox API"}

    client = StubClient()
    runner = AgentJobRunner(
        client=client,
        disk_path="/",
        metrics_getter=lambda disk_path: _metrics(),
    )

    runner.poll_and_process(_identity())

    assert client.failures == ["API unavailable"]


def test_runtime_capabilities_inspect_job_completes_with_safe_result() -> None:
    class StubClient:
        def __init__(self) -> None:
            self.completed: list[dict[str, object]] = []

        def poll_job(self, identity: AgentIdentity) -> AgentJob:
            return AgentJob(id="job-1", type="runtime.capabilities.inspect", payload={})

        def start_job(self, identity: AgentIdentity, job_id: str):
            return {"status": "running"}

        def append_job_log(self, identity: AgentIdentity, job_id: str, level: str, message: str):
            return {"message": message}

        def complete_job(self, identity: AgentIdentity, job_id: str, result: dict[str, object]):
            self.completed.append(result)
            return {"status": "succeeded"}

        def fail_job(self, identity: AgentIdentity, job_id: str, error_message: str):
            raise AssertionError("fail_job should not be called for runtime.capabilities.inspect")

        def reject_job(self, identity: AgentIdentity, job_id: str, reason: str):
            raise AssertionError("reject_job should not be called for runtime.capabilities.inspect")

        def submit_metrics(self, identity: AgentIdentity, metrics: MetricSnapshot):
            raise AssertionError("submit_metrics should not be called for runtime.capabilities.inspect")

        def get_system_info(self):
            return {"name": "ForgeBox API"}

    client = StubClient()
    runner = AgentJobRunner(
        client=client,
        disk_path="/",
        metrics_getter=lambda disk_path: _metrics(),
    )

    job = runner.poll_and_process(_identity())

    assert job is not None
    assert client.completed == [
        {
            "docker_available": False,
            "docker_version": None,
            "compose_available": False,
            "compose_version": None,
            "runtime": "docker_compose",
            "can_manage_forgebox_deployments": False,
        }
    ]


def test_runtime_deploy_job_records_adapter_logs_and_safe_result() -> None:
    class StubClient:
        def __init__(self) -> None:
            self.logs: list[str] = []
            self.completed: list[dict[str, object]] = []

        def poll_job(self, identity: AgentIdentity) -> AgentJob:
            return AgentJob(
                id="job-1",
                type="runtime.compose.deploy_smoke_app",
                payload={},
            )

        def start_job(self, identity: AgentIdentity, job_id: str):
            return {"status": "running"}

        def append_job_log(self, identity: AgentIdentity, job_id: str, level: str, message: str):
            self.logs.append(message)
            return {"message": message}

        def complete_job(self, identity: AgentIdentity, job_id: str, result: dict[str, object]):
            self.completed.append(result)
            return {"status": "succeeded"}

        def fail_job(self, identity: AgentIdentity, job_id: str, error_message: str):
            raise AssertionError("fail_job should not be called for successful runtime deployment")

        def reject_job(self, identity: AgentIdentity, job_id: str, reason: str):
            raise AssertionError("reject_job should not be called for allowlisted runtime jobs")

        def submit_metrics(self, identity: AgentIdentity, metrics: MetricSnapshot):
            raise AssertionError("submit_metrics should not be called for runtime deploy job")

        def get_system_info(self):
            return {"name": "ForgeBox API"}

    class StubRuntimeAdapter:
        def inspect_capabilities(self):
            raise AssertionError("inspect_capabilities should not be called")

        def deploy_smoke_app(self):
            return RuntimeActionResult(
                success=True,
                message="Smoke app deployed.",
                details={
                    "project_name": "forgebox-smoke-app",
                    "service_name": "whoami",
                    "working_directory": "/var/lib/forgebox-agent/runtime/compose/forgebox-smoke-app",
                    "url": "http://localhost:18080",
                },
                log_messages=[
                    "Writing hardcoded compose file.",
                    "Ran command: docker compose -p forgebox-smoke-app -f /var/lib/forgebox-agent/runtime/compose/forgebox-smoke-app/docker-compose.yml up -d",
                ],
            )

        def list_deployments(self):
            raise AssertionError("list_deployments should not be called")

        def stop_smoke_app(self):
            raise AssertionError("stop_smoke_app should not be called")

        def remove_smoke_app(self):
            raise AssertionError("remove_smoke_app should not be called")

    client = StubClient()
    runner = AgentJobRunner(
        client=client,
        disk_path="/",
        metrics_getter=lambda disk_path: _metrics(),
        runtime_adapter=StubRuntimeAdapter(),
    )

    runner.poll_and_process(_identity())

    assert "Writing hardcoded compose file." in client.logs
    assert client.completed == [
        {
            "success": True,
            "message": "Smoke app deployed.",
            "runtime": "docker_compose",
            "details": {
                "project_name": "forgebox-smoke-app",
                "service_name": "whoami",
                "working_directory": "/var/lib/forgebox-agent/runtime/compose/forgebox-smoke-app",
                "url": "http://localhost:18080",
            },
        }
    ]


def test_runtime_job_redacts_sensitive_result_fields_before_complete() -> None:
    class StubClient:
        def __init__(self) -> None:
            self.completed: list[dict[str, object]] = []

        def poll_job(self, identity: AgentIdentity) -> AgentJob:
            return AgentJob(id="job-1", type="runtime.compose.deploy_smoke_app", payload={})

        def start_job(self, identity: AgentIdentity, job_id: str):
            return {"status": "running"}

        def append_job_log(self, identity: AgentIdentity, job_id: str, level: str, message: str):
            return {"message": message}

        def complete_job(self, identity: AgentIdentity, job_id: str, result: dict[str, object]):
            self.completed.append(result)
            return {"status": "succeeded"}

        def fail_job(self, identity: AgentIdentity, job_id: str, error_message: str):
            raise AssertionError("fail_job should not be called for successful runtime jobs")

        def reject_job(self, identity: AgentIdentity, job_id: str, reason: str):
            raise AssertionError("reject_job should not be called for valid runtime jobs")

        def submit_metrics(self, identity: AgentIdentity, metrics: MetricSnapshot):
            raise AssertionError("submit_metrics should not be called")

        def get_system_info(self):
            return {"name": "ForgeBox API"}

    class StubRuntimeAdapter:
        def inspect_capabilities(self):
            raise AssertionError("inspect_capabilities should not be called")

        def deploy_smoke_app(self):
            return RuntimeActionResult(
                success=True,
                message="Smoke app deployed by fb_agent_runtime_secret",
                details={
                    "project_name": "forgebox-smoke-app",
                    "agent_token": "fb_agent_registered_secret",
                    "encrypted_value": "ciphertext",
                    "nested": {
                        "token_hash": "deadbeef",
                        "private_key": "fb_join_private_secret",
                        "plain": "ok",
                    },
                },
                log_messages=[],
            )

        def list_deployments(self):
            raise AssertionError("list_deployments should not be called")

        def stop_smoke_app(self):
            raise AssertionError("stop_smoke_app should not be called")

        def remove_smoke_app(self):
            raise AssertionError("remove_smoke_app should not be called")

    client = StubClient()
    runner = AgentJobRunner(
        client=client,
        disk_path="/",
        metrics_getter=lambda disk_path: _metrics(),
        runtime_adapter=StubRuntimeAdapter(),
    )

    runner.poll_and_process(_identity())

    assert client.completed
    serialized = str(client.completed[0])
    assert "fb_agent_runtime_secret" not in serialized
    assert "fb_agent_registered_secret" not in serialized
    assert "fb_join_private_secret" not in serialized
    assert "agent_token" not in serialized
    assert "encrypted_value" not in serialized
    assert "ciphertext" not in serialized
    assert "token_hash" not in serialized
    assert "deadbeef" not in serialized
    assert "private_key" not in serialized
    assert "[redacted-key" in serialized
    assert "[redacted-token]" in serialized
    assert "[REDACTED]" in serialized


def test_runtime_job_failure_redacts_sensitive_messages_in_logs_and_failures(
    caplog: pytest.LogCaptureFixture,
) -> None:
    class StubClient:
        def __init__(self) -> None:
            self.logs: list[str] = []
            self.failures: list[str] = []

        def poll_job(self, identity: AgentIdentity) -> AgentJob:
            return AgentJob(id="job-1", type="runtime.compose.deploy_smoke_app", payload={})

        def start_job(self, identity: AgentIdentity, job_id: str):
            return {"status": "running"}

        def append_job_log(self, identity: AgentIdentity, job_id: str, level: str, message: str):
            self.logs.append(message)
            return {"message": message}

        def complete_job(self, identity: AgentIdentity, job_id: str, result: dict[str, object]):
            raise AssertionError("complete_job should not be called for failed runtime jobs")

        def fail_job(self, identity: AgentIdentity, job_id: str, error_message: str):
            self.failures.append(error_message)
            return {"status": "failed"}

        def reject_job(self, identity: AgentIdentity, job_id: str, reason: str):
            raise AssertionError("reject_job should not be called")

        def submit_metrics(self, identity: AgentIdentity, metrics: MetricSnapshot):
            raise AssertionError("submit_metrics should not be called")

        def get_system_info(self):
            return {"name": "ForgeBox API"}

    class StubRuntimeAdapter:
        def inspect_capabilities(self):
            raise AssertionError("inspect_capabilities should not be called")

        def deploy_smoke_app(self):
            return RuntimeActionResult(
                success=False,
                message="Runtime failed for fb_agent_runtime_secret",
                log_messages=["stderr: fb_join_runtime_secret"],
            )

        def list_deployments(self):
            raise AssertionError("list_deployments should not be called")

        def stop_smoke_app(self):
            raise AssertionError("stop_smoke_app should not be called")

        def remove_smoke_app(self):
            raise AssertionError("remove_smoke_app should not be called")

    client = StubClient()
    runner = AgentJobRunner(
        client=client,
        disk_path="/",
        metrics_getter=lambda disk_path: _metrics(),
        runtime_adapter=StubRuntimeAdapter(),
    )

    with caplog.at_level("WARNING"):
        runner.poll_and_process(_identity())

    assert client.logs == ["Executing runtime.compose.deploy_smoke_app", "stderr: [redacted-token]"]
    assert client.failures == ["Runtime failed for [redacted-token]"]
    assert "fb_agent_runtime_secret" not in caplog.text
    assert "fb_join_runtime_secret" not in caplog.text


@pytest.mark.parametrize(
    "job_type",
    [
        "runtime.compose.deploy_smoke_app",
        "runtime.compose.list_deployments",
        "runtime.compose.refresh_deployment",
        "runtime.compose.start_deployment",
        "runtime.compose.stop_deployment",
        "runtime.compose.restart_deployment",
        "runtime.compose.remove_deployment",
        "runtime.compose.stop_smoke_app",
        "runtime.compose.remove_smoke_app",
    ],
)
def test_runtime_jobs_fail_safely_with_adapter_messages(job_type: str) -> None:
    class StubClient:
        def __init__(self) -> None:
            self.failures: list[str] = []
            self.complete_calls = 0
            self.logs: list[str] = []

        def poll_job(self, identity: AgentIdentity) -> AgentJob:
            payload = {}
            if job_type in {
                "runtime.compose.refresh_deployment",
                "runtime.compose.start_deployment",
                "runtime.compose.stop_deployment",
                "runtime.compose.restart_deployment",
                "runtime.compose.remove_deployment",
            }:
                payload = {
                    "deployment_id": "deployment-1",
                    "deployment_name": "whoami-demo",
                    "runtime_deployment_id": "whoami-demo",
                    "template_id": "whoami",
                }
            return AgentJob(id="job-1", type=job_type, payload=payload)

        def start_job(self, identity: AgentIdentity, job_id: str):
            return {"status": "running"}

        def append_job_log(self, identity: AgentIdentity, job_id: str, level: str, message: str):
            self.logs.append(message)
            return {"message": message}

        def complete_job(self, identity: AgentIdentity, job_id: str, result: dict[str, object]):
            self.complete_calls += 1
            return {"status": "succeeded"}

        def fail_job(self, identity: AgentIdentity, job_id: str, error_message: str):
            self.failures.append(error_message)
            return {"status": "failed"}

        def reject_job(self, identity: AgentIdentity, job_id: str, reason: str):
            raise AssertionError("reject_job should not be called for allowlisted runtime jobs")

        def submit_metrics(self, identity: AgentIdentity, metrics: MetricSnapshot):
            raise AssertionError("submit_metrics should not be called for Stage 5A runtime jobs")

        def get_system_info(self):
            return {"name": "ForgeBox API"}

    class StubRuntimeAdapter:
        def inspect_capabilities(self):
            raise AssertionError("inspect_capabilities should not be called")

        def deploy_smoke_app(self):
            return RuntimeActionResult(
                success=False,
                message="Docker Compose runtime is disabled.",
                log_messages=["Docker Compose runtime is disabled."],
            )

        def list_deployments(self):
            return RuntimeActionResult(
                success=False,
                message="Docker Compose runtime is disabled.",
                log_messages=["Docker Compose runtime is disabled."],
            )

        def refresh_deployment(self, deployment_name: str, template_id: str | None = None):
            return RuntimeActionResult(
                success=False,
                message="Docker Compose runtime is disabled.",
                log_messages=["Docker Compose runtime is disabled."],
            )

        def start_deployment(self, deployment_name: str, template_id: str | None = None):
            return RuntimeActionResult(
                success=False,
                message="Docker Compose runtime is disabled.",
                log_messages=["Docker Compose runtime is disabled."],
            )

        def stop_deployment(self, deployment_name: str, template_id: str | None = None):
            return RuntimeActionResult(
                success=False,
                message="Docker Compose runtime is disabled.",
                log_messages=["Docker Compose runtime is disabled."],
            )

        def restart_deployment(self, deployment_name: str, template_id: str | None = None):
            return RuntimeActionResult(
                success=False,
                message="Docker Compose runtime is disabled.",
                log_messages=["Docker Compose runtime is disabled."],
            )

        def remove_deployment(self, deployment_name: str, template_id: str | None = None):
            return RuntimeActionResult(
                success=False,
                message="Docker Compose runtime is disabled.",
                log_messages=["Docker Compose runtime is disabled."],
            )

        def stop_smoke_app(self):
            return RuntimeActionResult(
                success=False,
                message="Docker Compose runtime is disabled.",
                log_messages=["Docker Compose runtime is disabled."],
            )

        def remove_smoke_app(self):
            return RuntimeActionResult(
                success=False,
                message="Docker Compose runtime is disabled.",
                log_messages=["Docker Compose runtime is disabled."],
            )

    client = StubClient()
    runner = AgentJobRunner(
        client=client,
        disk_path="/",
        metrics_getter=lambda disk_path: _metrics(),
        runtime_adapter=StubRuntimeAdapter(),
    )

    job = runner.poll_and_process(_identity())

    assert job is not None
    assert client.complete_calls == 0
    assert client.failures == ["Docker Compose runtime is disabled."]
    assert "Docker Compose runtime is disabled." in client.logs


def test_lifecycle_job_rejects_unsafe_payload_keys_before_start() -> None:
    class StubClient:
        def __init__(self) -> None:
            self.start_calls = 0
            self.rejections: list[str] = []

        def poll_job(self, identity: AgentIdentity) -> AgentJob:
            return AgentJob(
                id="job-1",
                type="runtime.compose.start_deployment",
                payload={
                    "deployment_id": "deployment-1",
                    "deployment_name": "whoami-demo",
                    "runtime_deployment_id": "whoami-demo",
                    "image": "nginx:latest",
                },
            )

        def start_job(self, identity: AgentIdentity, job_id: str):
            self.start_calls += 1
            return {"status": "running"}

        def append_job_log(self, identity: AgentIdentity, job_id: str, level: str, message: str):
            return {"message": message}

        def complete_job(self, identity: AgentIdentity, job_id: str, result: dict[str, object]):
            raise AssertionError("complete_job should not be called for rejected lifecycle jobs")

        def fail_job(self, identity: AgentIdentity, job_id: str, error_message: str):
            raise AssertionError("fail_job should not be called for rejected lifecycle jobs")

        def reject_job(self, identity: AgentIdentity, job_id: str, reason: str):
            self.rejections.append(reason)
            return {"status": "rejected"}

        def submit_metrics(self, identity: AgentIdentity, metrics: MetricSnapshot):
            raise AssertionError("submit_metrics should not be called")

        def get_system_info(self):
            return {"name": "ForgeBox API"}

    client = StubClient()
    runner = AgentJobRunner(client=client, disk_path="/", metrics_getter=lambda disk_path: _metrics())

    runner.poll_and_process(_identity())

    assert client.start_calls == 0
    assert client.rejections == ["runtime.compose.start_deployment payload field 'image' is not allowed."]


def test_lifecycle_job_rejects_unsafe_deployment_name_before_start() -> None:
    class StubClient:
        def __init__(self) -> None:
            self.start_calls = 0
            self.rejections: list[str] = []

        def poll_job(self, identity: AgentIdentity) -> AgentJob:
            return AgentJob(
                id="job-1",
                type="runtime.compose.start_deployment",
                payload={
                    "deployment_id": "deployment-1",
                    "deployment_name": "../bad",
                    "runtime_deployment_id": "../bad",
                },
            )

        def start_job(self, identity: AgentIdentity, job_id: str):
            self.start_calls += 1
            return {"status": "running"}

        def append_job_log(self, identity: AgentIdentity, job_id: str, level: str, message: str):
            return {"message": message}

        def complete_job(self, identity: AgentIdentity, job_id: str, result: dict[str, object]):
            raise AssertionError("complete_job should not be called for rejected lifecycle jobs")

        def fail_job(self, identity: AgentIdentity, job_id: str, error_message: str):
            raise AssertionError("fail_job should not be called for rejected lifecycle jobs")

        def reject_job(self, identity: AgentIdentity, job_id: str, reason: str):
            self.rejections.append(reason)
            return {"status": "rejected"}

        def submit_metrics(self, identity: AgentIdentity, metrics: MetricSnapshot):
            raise AssertionError("submit_metrics should not be called")

        def get_system_info(self):
            return {"name": "ForgeBox API"}

    client = StubClient()
    runner = AgentJobRunner(client=client, disk_path="/", metrics_getter=lambda disk_path: _metrics())

    runner.poll_and_process(_identity())

    assert client.start_calls == 0
    assert "deployment_name must match" in client.rejections[0]


def test_lifecycle_refresh_job_completes_with_safe_result() -> None:
    class StubClient:
        def __init__(self) -> None:
            self.logs: list[str] = []
            self.completed: list[dict[str, object]] = []

        def poll_job(self, identity: AgentIdentity) -> AgentJob:
            return AgentJob(
                id="job-1",
                type="runtime.compose.refresh_deployment",
                payload={
                    "deployment_id": "deployment-1",
                    "deployment_name": "whoami-demo",
                    "runtime_deployment_id": "whoami-demo",
                    "template_id": "whoami",
                },
            )

        def start_job(self, identity: AgentIdentity, job_id: str):
            return {"status": "running"}

        def append_job_log(self, identity: AgentIdentity, job_id: str, level: str, message: str):
            self.logs.append(message)
            return {"message": message}

        def complete_job(self, identity: AgentIdentity, job_id: str, result: dict[str, object]):
            self.completed.append(result)
            return {"status": "succeeded"}

        def fail_job(self, identity: AgentIdentity, job_id: str, error_message: str):
            raise AssertionError("fail_job should not be called for successful lifecycle refresh jobs")

        def reject_job(self, identity: AgentIdentity, job_id: str, reason: str):
            raise AssertionError("reject_job should not be called for valid lifecycle refresh jobs")

        def submit_metrics(self, identity: AgentIdentity, metrics: MetricSnapshot):
            raise AssertionError("submit_metrics should not be called")

        def get_system_info(self):
            return {"name": "ForgeBox API"}

    class StubRuntimeAdapter:
        def inspect_capabilities(self):
            raise AssertionError("inspect_capabilities should not be called")

        def deploy_smoke_app(self):
            raise AssertionError("deploy_smoke_app should not be called")

        def deploy_template(self, template_id: str, deployment_name: str):
            raise AssertionError("deploy_template should not be called")

        def list_deployments(self):
            raise AssertionError("list_deployments should not be called")

        def refresh_deployment(self, deployment_name: str, template_id: str | None = None):
            assert deployment_name == "whoami-demo"
            assert template_id == "whoami"
            return RuntimeActionResult(
                success=True,
                message="Deployment status refreshed.",
                deployment_name="whoami-demo",
                project_name="whoami-demo",
                status="running",
                services=[{"name": "whoami", "state": "running"}],
                details={
                    "runtime_deployment_id": "whoami-demo",
                    "working_directory": "/var/lib/forgebox-agent/runtime/compose/whoami-demo",
                    "compose_file": "/var/lib/forgebox-agent/runtime/compose/whoami-demo/docker-compose.yml",
                },
                log_messages=["Ran command: docker compose -p whoami-demo -f /var/lib/forgebox-agent/runtime/compose/whoami-demo/docker-compose.yml ps"],
            )

        def start_deployment(self, deployment_name: str, template_id: str | None = None):
            raise AssertionError("start_deployment should not be called")

        def stop_deployment(self, deployment_name: str, template_id: str | None = None):
            raise AssertionError("stop_deployment should not be called")

        def restart_deployment(self, deployment_name: str, template_id: str | None = None):
            raise AssertionError("restart_deployment should not be called")

        def remove_deployment(self, deployment_name: str, template_id: str | None = None):
            raise AssertionError("remove_deployment should not be called")

        def stop_smoke_app(self):
            raise AssertionError("stop_smoke_app should not be called")

        def remove_smoke_app(self):
            raise AssertionError("remove_smoke_app should not be called")

    client = StubClient()
    runner = AgentJobRunner(
        client=client,
        disk_path="/",
        metrics_getter=lambda disk_path: _metrics(),
        runtime_adapter=StubRuntimeAdapter(),
    )

    runner.poll_and_process(_identity())

    assert "Refreshing deployment whoami-demo" in client.logs
    assert client.completed == [
        {
            "success": True,
            "message": "Deployment status refreshed.",
            "deployment_name": "whoami-demo",
            "project_name": "whoami-demo",
            "status": "running",
            "services": [{"name": "whoami", "state": "running"}],
            "runtime": "docker_compose",
            "details": {
                "runtime_deployment_id": "whoami-demo",
                "working_directory": "/var/lib/forgebox-agent/runtime/compose/whoami-demo",
                "compose_file": "/var/lib/forgebox-agent/runtime/compose/whoami-demo/docker-compose.yml",
            },
        }
    ]


def test_template_deploy_job_rejects_unknown_template_before_start() -> None:
    class StubClient:
        def __init__(self) -> None:
            self.start_calls = 0
            self.rejections: list[str] = []

        def poll_job(self, identity: AgentIdentity) -> AgentJob:
            return AgentJob(
                id="job-1",
                type="runtime.compose.deploy_template",
                payload={
                    "template_id": "missing-template",
                    "deployment_name": "whoami-demo",
                    "deployment_id": "33333333-3333-3333-3333-333333333333",
                },
            )

        def start_job(self, identity: AgentIdentity, job_id: str):
            self.start_calls += 1
            return {"status": "running"}

        def append_job_log(self, identity: AgentIdentity, job_id: str, level: str, message: str):
            return {"message": message}

        def complete_job(self, identity: AgentIdentity, job_id: str, result: dict[str, object]):
            raise AssertionError("complete_job should not be called for rejected jobs")

        def fail_job(self, identity: AgentIdentity, job_id: str, error_message: str):
            raise AssertionError("fail_job should not be called for rejected jobs")

        def reject_job(self, identity: AgentIdentity, job_id: str, reason: str):
            self.rejections.append(reason)
            return {"status": "rejected"}

        def submit_metrics(self, identity: AgentIdentity, metrics: MetricSnapshot):
            raise AssertionError("submit_metrics should not be called")

        def get_system_info(self):
            return {"name": "ForgeBox API"}

    client = StubClient()
    runner = AgentJobRunner(client=client, disk_path="/", metrics_getter=lambda disk_path: _metrics())

    runner.poll_and_process(_identity())

    assert client.start_calls == 0
    assert client.rejections == ["Unknown app template."]


def test_template_deploy_job_rejects_unsafe_payload_keys_before_start() -> None:
    class StubClient:
        def __init__(self) -> None:
            self.start_calls = 0
            self.rejections: list[str] = []

        def poll_job(self, identity: AgentIdentity) -> AgentJob:
            return AgentJob(
                id="job-1",
                type="runtime.compose.deploy_template",
                payload={
                    "template_id": "whoami",
                    "deployment_name": "whoami-demo",
                    "deployment_id": "33333333-3333-3333-3333-333333333333",
                    "image": "nginx:latest",
                },
            )

        def start_job(self, identity: AgentIdentity, job_id: str):
            self.start_calls += 1
            return {"status": "running"}

        def append_job_log(self, identity: AgentIdentity, job_id: str, level: str, message: str):
            return {"message": message}

        def complete_job(self, identity: AgentIdentity, job_id: str, result: dict[str, object]):
            raise AssertionError("complete_job should not be called for rejected jobs")

        def fail_job(self, identity: AgentIdentity, job_id: str, error_message: str):
            raise AssertionError("fail_job should not be called for rejected jobs")

        def reject_job(self, identity: AgentIdentity, job_id: str, reason: str):
            self.rejections.append(reason)
            return {"status": "rejected"}

        def submit_metrics(self, identity: AgentIdentity, metrics: MetricSnapshot):
            raise AssertionError("submit_metrics should not be called")

        def get_system_info(self):
            return {"name": "ForgeBox API"}

    client = StubClient()
    runner = AgentJobRunner(client=client, disk_path="/", metrics_getter=lambda disk_path: _metrics())

    runner.poll_and_process(_identity())

    assert client.start_calls == 0
    assert client.rejections == ["runtime.compose.deploy_template payload field 'image' is not allowed."]


def test_template_deploy_job_completes_with_safe_result() -> None:
    class StubClient:
        def __init__(self) -> None:
            self.logs: list[str] = []
            self.completed: list[dict[str, object]] = []

        def poll_job(self, identity: AgentIdentity) -> AgentJob:
            return AgentJob(
                id="job-1",
                type="runtime.compose.deploy_template",
                payload={
                    "template_id": "whoami-parameterized",
                    "deployment_name": "whoami-demo",
                    "deployment_id": "33333333-3333-3333-3333-333333333333",
                },
            )

        def start_job(self, identity: AgentIdentity, job_id: str):
            return {"status": "running"}

        def append_job_log(self, identity: AgentIdentity, job_id: str, level: str, message: str):
            self.logs.append(message)
            return {"message": message}

        def complete_job(self, identity: AgentIdentity, job_id: str, result: dict[str, object]):
            self.completed.append(result)
            return {"status": "succeeded"}

        def fail_job(self, identity: AgentIdentity, job_id: str, error_message: str):
            raise AssertionError("fail_job should not be called for successful template deploys")

        def get_deployment_execution_context(
            self,
            identity: AgentIdentity,
            deployment_id: str,
            job_id: str,
        ) -> TemplateDeploymentExecutionContext:
            assert deployment_id == "33333333-3333-3333-3333-333333333333"
            assert job_id == "job-1"
            return TemplateDeploymentExecutionContext.model_validate(
                {
                    "job_id": "job-1",
                    "deployment_id": deployment_id,
                    "template_id": "whoami-parameterized",
                    "deployment_name": "whoami-demo",
                    "runtime_deployment_id": "whoami-demo",
                    "parameters": {"site_name": "ForgeBox Demo"},
                    "secrets": {"admin_password": "stored-secret-value"},
                }
            )

        def reject_job(self, identity: AgentIdentity, job_id: str, reason: str):
            raise AssertionError("reject_job should not be called for valid template deploys")

        def submit_metrics(self, identity: AgentIdentity, metrics: MetricSnapshot):
            raise AssertionError("submit_metrics should not be called")

        def get_system_info(self):
            return {"name": "ForgeBox API"}

    class StubRuntimeAdapter:
        def inspect_capabilities(self):
            raise AssertionError("inspect_capabilities should not be called")

        def deploy_smoke_app(self):
            raise AssertionError("deploy_smoke_app should not be called")

        def deploy_template(self, template_id: str, deployment_name: str, *, parameters=None, secrets=None):
            assert template_id == "whoami-parameterized"
            assert deployment_name == "whoami-demo"
            assert parameters == {"site_name": "ForgeBox Demo"}
            assert secrets == {"admin_password": "stored-secret-value"}
            return RuntimeActionResult(
                success=True,
                message="Template Whoami deployed for stored-secret-value",
                details={
                    "template_id": "whoami-parameterized",
                    "deployment_name": "whoami-demo",
                    "project_name": "whoami-demo",
                    "ports": [{"name": "http", "url": "http://localhost:18091"}],
                    "note": "stored-secret-value must not leak",
                },
                log_messages=["Rendering trusted template whoami-parameterized with stored-secret-value."],
            )

        def list_deployments(self):
            raise AssertionError("list_deployments should not be called")

        def stop_smoke_app(self):
            raise AssertionError("stop_smoke_app should not be called")

        def remove_smoke_app(self):
            raise AssertionError("remove_smoke_app should not be called")

    client = StubClient()
    runner = AgentJobRunner(
        client=client,
        disk_path="/",
        metrics_getter=lambda disk_path: _metrics(),
        runtime_adapter=StubRuntimeAdapter(),
    )

    runner.poll_and_process(_identity())

    assert "Requesting template deployment execution context for whoami-demo" in client.logs
    assert "Deploying built-in template whoami-parameterized as whoami-demo" in client.logs
    assert all("stored-secret-value" not in message for message in client.logs)
    assert client.completed == [
        {
            "success": True,
            "message": "Template Whoami deployed for [REDACTED]",
            "runtime": "docker_compose",
            "details": {
                "template_id": "whoami-parameterized",
                "deployment_name": "whoami-demo",
                "project_name": "whoami-demo",
                "ports": [{"name": "http", "url": "http://localhost:18091"}],
                "note": "[REDACTED] must not leak",
            },
        }
    ]


def test_template_deploy_job_fails_on_adapter_error_after_start() -> None:
    class StubClient:
        def __init__(self) -> None:
            self.failures: list[str] = []
            self.logs: list[str] = []

        def poll_job(self, identity: AgentIdentity) -> AgentJob:
            return AgentJob(
                id="job-1",
                type="runtime.compose.deploy_template",
                payload={
                    "template_id": "whoami-parameterized",
                    "deployment_name": "whoami-demo",
                    "deployment_id": "33333333-3333-3333-3333-333333333333",
                },
            )

        def start_job(self, identity: AgentIdentity, job_id: str):
            return {"status": "running"}

        def append_job_log(self, identity: AgentIdentity, job_id: str, level: str, message: str):
            self.logs.append(message)
            return {"message": message}

        def complete_job(self, identity: AgentIdentity, job_id: str, result: dict[str, object]):
            raise AssertionError("complete_job should not be called for failed template deploys")

        def fail_job(self, identity: AgentIdentity, job_id: str, error_message: str):
            self.failures.append(error_message)
            return {"status": "failed"}

        def get_deployment_execution_context(
            self,
            identity: AgentIdentity,
            deployment_id: str,
            job_id: str,
        ) -> TemplateDeploymentExecutionContext:
            return TemplateDeploymentExecutionContext.model_validate(
                {
                    "job_id": job_id,
                    "deployment_id": deployment_id,
                    "template_id": "whoami-parameterized",
                    "deployment_name": "whoami-demo",
                    "runtime_deployment_id": "whoami-demo",
                    "parameters": {"site_name": "ForgeBox Demo"},
                    "secrets": {"admin_password": "stored-secret-value"},
                }
            )

        def reject_job(self, identity: AgentIdentity, job_id: str, reason: str):
            raise AssertionError("reject_job should not be called for valid template deploys")

        def submit_metrics(self, identity: AgentIdentity, metrics: MetricSnapshot):
            raise AssertionError("submit_metrics should not be called")

        def get_system_info(self):
            return {"name": "ForgeBox API"}

    class StubRuntimeAdapter:
        def inspect_capabilities(self):
            raise AssertionError("inspect_capabilities should not be called")

        def deploy_smoke_app(self):
            raise AssertionError("deploy_smoke_app should not be called")

        def deploy_template(self, template_id: str, deployment_name: str, *, parameters=None, secrets=None):
            return RuntimeActionResult(
                success=False,
                message="Template deploy failed. stored-secret-value bind: address already in use",
                log_messages=["stderr: stored-secret-value bind: address already in use"],
            )

        def list_deployments(self):
            raise AssertionError("list_deployments should not be called")

        def stop_smoke_app(self):
            raise AssertionError("stop_smoke_app should not be called")

        def remove_smoke_app(self):
            raise AssertionError("remove_smoke_app should not be called")

    client = StubClient()
    runner = AgentJobRunner(
        client=client,
        disk_path="/",
        metrics_getter=lambda disk_path: _metrics(),
        runtime_adapter=StubRuntimeAdapter(),
    )

    runner.poll_and_process(_identity())

    assert "stderr: [REDACTED] bind: address already in use" in client.logs
    assert client.failures == ["Template deploy failed. [REDACTED] bind: address already in use"]


def test_restore_job_runner_completes_with_restore_context_and_restore_run_routes() -> None:
    backup_run_id = uuid4()
    restore_run_id = uuid4()
    source_deployment_id = uuid4()
    target_agent_id = uuid4()
    target_node_id = uuid4()
    job_id = str(uuid4())

    class StubClient:
        def __init__(self) -> None:
            self.logs: list[str] = []
            self.restore_starts: list[tuple[str, str]] = []
            self.restore_completions: list[dict[str, object]] = []

        def poll_job(self, identity: AgentIdentity) -> AgentJob:
            return AgentJob(
                id=job_id,
                type="restore.deployment.create_new",
                payload={
                    "restore_run_id": str(restore_run_id),
                    "backup_run_id": str(backup_run_id),
                    "new_deployment_name": "whoami-restored",
                },
            )

        def start_job(self, identity: AgentIdentity, job_id_raw: str):
            return {"status": "running"}

        def append_job_log(self, identity: AgentIdentity, job_id_raw: str, level: str, message: str):
            self.logs.append(message)
            return {"message": message}

        def complete_job(self, identity: AgentIdentity, job_id_raw: str, result: dict[str, object]):
            raise AssertionError("generic complete_job should not be called for restore runs")

        def fail_job(self, identity: AgentIdentity, job_id_raw: str, error_message: str):
            raise AssertionError("generic fail_job should not be called for restore runs")

        def get_backup_run_context(self, identity: AgentIdentity, backup_run_id_raw: str, job_id_raw: str):
            raise AssertionError("get_backup_run_context should not be called")

        def complete_backup_run(self, identity: AgentIdentity, backup_run_id_raw: str, job_id_raw: str, result):
            raise AssertionError("complete_backup_run should not be called")

        def fail_backup_run(self, identity: AgentIdentity, backup_run_id_raw: str, job_id_raw: str, error_message: str):
            raise AssertionError("fail_backup_run should not be called")

        def get_restore_run_context(self, identity: AgentIdentity, restore_run_id_raw: str, job_id_raw: str):
            assert restore_run_id_raw == str(restore_run_id)
            assert job_id_raw == job_id
            return RestoreExecutionContext.model_validate(
                {
                    "restore_run_id": str(restore_run_id),
                    "backup_run_id": str(backup_run_id),
                    "job_id": job_id,
                    "source_deployment_id": str(source_deployment_id),
                    "source_deployment_name": "whoami-demo",
                    "target_agent_id": str(target_agent_id),
                    "target_node_id": str(target_node_id),
                    "new_deployment_name": "whoami-restored",
                    "restore_mode": "restore_as_new_deployment",
                    "artifact_name": f"whoami-demo-{backup_run_id}.tar.gz",
                    "artifact_path": f"/var/lib/forgebox-agent/backups/whoami-demo/{backup_run_id}/whoami-demo-{backup_run_id}.tar.gz",
                    "source_deployment_metadata": {"template_id": "whoami"},
                }
            )

        def start_restore_run(self, identity: AgentIdentity, restore_run_id_raw: str, job_id_raw: str):
            self.restore_starts.append((restore_run_id_raw, job_id_raw))
            return {"status": "running"}

        def complete_restore_run(
            self,
            identity: AgentIdentity,
            restore_run_id_raw: str,
            job_id_raw: str,
            result: RestoreResult,
        ):
            assert restore_run_id_raw == str(restore_run_id)
            assert job_id_raw == job_id
            self.restore_completions.append(
                result.model_dump(mode="json", exclude={"log_messages", "details"}, exclude_none=True)
            )
            return {"status": "succeeded"}

        def fail_restore_run(self, identity: AgentIdentity, restore_run_id_raw: str, job_id_raw: str, error_message: str):
            raise AssertionError("fail_restore_run should not be called")

        def reject_job(self, identity: AgentIdentity, job_id_raw: str, reason: str):
            raise AssertionError("reject_job should not be called")

        def submit_metrics(self, identity: AgentIdentity, metrics: MetricSnapshot):
            raise AssertionError("submit_metrics should not be called")

        def get_system_info(self):
            return {"name": "ForgeBox API"}

    class StubRestoreExecutor:
        def validate_backup_for_restore(self, request):
            raise AssertionError("validate_backup_for_restore should not be called")

        def restore_as_new_deployment(self, request):
            return RestoreResult(
                success=True,
                message="Restored deployment created.",
                status="succeeded",
                restore_mode="restore_as_new_deployment",
                backup_run_id=backup_run_id,
                new_deployment_name="whoami-restored",
                target_agent_id=target_agent_id,
                restored=True,
                runtime="docker_compose",
                target_deployment_status="running",
                template_id="whoami",
                runtime_deployment_id="whoami-restored",
                working_directory="/var/lib/forgebox-agent/runtime/compose/whoami-restored",
                ports=[{"name": "http", "url": "http://localhost:18081"}],
                services=[{"name": "whoami", "state": "running"}],
                named_volumes=[],
                volume_restore_status="skipped",
                volume_restore_message="Volume restore is not implemented in Stage 12C.",
                log_messages=["Validated restore artifact."],
            )

    client = StubClient()
    runner = AgentJobRunner(
        client=client,
        disk_path="/",
        metrics_getter=lambda disk_path: _metrics(),
        restore_executor=StubRestoreExecutor(),  # type: ignore[arg-type]
    )

    runner.poll_and_process(_identity())

    assert client.restore_starts == [(str(restore_run_id), job_id)]
    assert any("Requesting restore context for run" in message for message in client.logs)
    assert any("Validated restore artifact." in message for message in client.logs)
    assert client.restore_completions == [
        {
            "success": True,
            "message": "Restored deployment created.",
            "status": "succeeded",
            "restore_mode": "restore_as_new_deployment",
            "backup_run_id": str(backup_run_id),
            "new_deployment_name": "whoami-restored",
            "target_agent_id": str(target_agent_id),
            "restored": True,
            "runtime": "docker_compose",
            "target_deployment_status": "running",
            "template_id": "whoami",
            "runtime_deployment_id": "whoami-restored",
            "working_directory": "/var/lib/forgebox-agent/runtime/compose/whoami-restored",
            "ports": [{"name": "http", "url": "http://localhost:18081"}],
            "services": [{"name": "whoami", "state": "running"}],
            "named_volumes": [],
            "volume_restore_status": "skipped",
            "volume_restore_message": "Volume restore is not implemented in Stage 12C.",
        }
    ]


def test_restore_job_runner_fails_restore_run_safely() -> None:
    backup_run_id = uuid4()
    restore_run_id = uuid4()
    source_deployment_id = uuid4()
    target_agent_id = uuid4()
    target_node_id = uuid4()
    job_id = str(uuid4())

    class StubClient:
        def __init__(self) -> None:
            self.failures: list[str] = []

        def poll_job(self, identity: AgentIdentity) -> AgentJob:
            return AgentJob(
                id=job_id,
                type="restore.deployment.create_new",
                payload={
                    "restore_run_id": str(restore_run_id),
                    "backup_run_id": str(backup_run_id),
                    "new_deployment_name": "whoami-restored",
                },
            )

        def start_job(self, identity: AgentIdentity, job_id_raw: str):
            return {"status": "running"}

        def append_job_log(self, identity: AgentIdentity, job_id_raw: str, level: str, message: str):
            return {"message": message}

        def complete_job(self, identity: AgentIdentity, job_id_raw: str, result: dict[str, object]):
            raise AssertionError("generic complete_job should not be called")

        def fail_job(self, identity: AgentIdentity, job_id_raw: str, error_message: str):
            raise AssertionError("generic fail_job should not be called")

        def get_backup_run_context(self, identity: AgentIdentity, backup_run_id_raw: str, job_id_raw: str):
            raise AssertionError("get_backup_run_context should not be called")

        def complete_backup_run(self, identity: AgentIdentity, backup_run_id_raw: str, job_id_raw: str, result):
            raise AssertionError("complete_backup_run should not be called")

        def fail_backup_run(self, identity: AgentIdentity, backup_run_id_raw: str, job_id_raw: str, error_message: str):
            raise AssertionError("fail_backup_run should not be called")

        def get_restore_run_context(self, identity: AgentIdentity, restore_run_id_raw: str, job_id_raw: str):
            return RestoreExecutionContext.model_validate(
                {
                    "restore_run_id": str(restore_run_id),
                    "backup_run_id": str(backup_run_id),
                    "job_id": job_id,
                    "source_deployment_id": str(source_deployment_id),
                    "source_deployment_name": "whoami-demo",
                    "target_agent_id": str(target_agent_id),
                    "target_node_id": str(target_node_id),
                    "new_deployment_name": "whoami-restored",
                    "restore_mode": "restore_as_new_deployment",
                    "artifact_name": f"whoami-demo-{backup_run_id}.tar.gz",
                    "artifact_path": f"/var/lib/forgebox-agent/backups/whoami-demo/{backup_run_id}/whoami-demo-{backup_run_id}.tar.gz",
                    "source_deployment_metadata": {"template_id": "whoami"},
                }
            )

        def start_restore_run(self, identity: AgentIdentity, restore_run_id_raw: str, job_id_raw: str):
            return {"status": "running"}

        def complete_restore_run(
            self,
            identity: AgentIdentity,
            restore_run_id_raw: str,
            job_id_raw: str,
            result: RestoreResult,
        ):
            raise AssertionError("complete_restore_run should not be called")

        def fail_restore_run(self, identity: AgentIdentity, restore_run_id_raw: str, job_id_raw: str, error_message: str):
            self.failures.append(error_message)
            return {"status": "failed"}

        def reject_job(self, identity: AgentIdentity, job_id_raw: str, reason: str):
            raise AssertionError("reject_job should not be called")

        def submit_metrics(self, identity: AgentIdentity, metrics: MetricSnapshot):
            raise AssertionError("submit_metrics should not be called")

        def get_system_info(self):
            return {"name": "ForgeBox API"}

    class ExplodingRestoreExecutor:
        def validate_backup_for_restore(self, request):
            raise AssertionError("validate_backup_for_restore should not be called")

        def restore_as_new_deployment(self, request):
            raise RuntimeError("fb_agent_secret restore exploded")

    client = StubClient()
    runner = AgentJobRunner(
        client=client,
        disk_path="/",
        metrics_getter=lambda disk_path: _metrics(),
        restore_executor=ExplodingRestoreExecutor(),  # type: ignore[arg-type]
    )

    runner.poll_and_process(_identity())

    assert client.failures == ["[redacted-token] restore exploded"]


def test_restore_job_runner_reports_backend_completion_failure_clearly() -> None:
    backup_run_id = uuid4()
    restore_run_id = uuid4()
    source_deployment_id = uuid4()
    target_agent_id = uuid4()
    target_node_id = uuid4()
    job_id = str(uuid4())

    class StubClient:
        def __init__(self) -> None:
            self.logs: list[str] = []
            self.failures: list[str] = []

        def poll_job(self, identity: AgentIdentity) -> AgentJob:
            return AgentJob(
                id=job_id,
                type="restore.deployment.create_new",
                payload={
                    "restore_run_id": str(restore_run_id),
                    "backup_run_id": str(backup_run_id),
                    "new_deployment_name": "whoami-restored",
                },
            )

        def start_job(self, identity: AgentIdentity, job_id_raw: str):
            return {"status": "running"}

        def append_job_log(self, identity: AgentIdentity, job_id_raw: str, level: str, message: str):
            self.logs.append(message)
            return {"message": message}

        def complete_job(self, identity: AgentIdentity, job_id_raw: str, result: dict[str, object]):
            raise AssertionError("generic complete_job should not be called")

        def fail_job(self, identity: AgentIdentity, job_id_raw: str, error_message: str):
            raise AssertionError("generic fail_job should not be called")

        def get_backup_run_context(self, identity: AgentIdentity, backup_run_id_raw: str, job_id_raw: str):
            raise AssertionError("get_backup_run_context should not be called")

        def complete_backup_run(self, identity: AgentIdentity, backup_run_id_raw: str, job_id_raw: str, result):
            raise AssertionError("complete_backup_run should not be called")

        def fail_backup_run(self, identity: AgentIdentity, backup_run_id_raw: str, job_id_raw: str, error_message: str):
            raise AssertionError("fail_backup_run should not be called")

        def get_restore_run_context(self, identity: AgentIdentity, restore_run_id_raw: str, job_id_raw: str):
            return RestoreExecutionContext.model_validate(
                {
                    "restore_run_id": str(restore_run_id),
                    "backup_run_id": str(backup_run_id),
                    "job_id": job_id,
                    "source_deployment_id": str(source_deployment_id),
                    "source_deployment_name": "whoami-demo",
                    "target_agent_id": str(target_agent_id),
                    "target_node_id": str(target_node_id),
                    "new_deployment_name": "whoami-restored",
                    "restore_mode": "restore_as_new_deployment",
                    "artifact_name": f"whoami-demo-{backup_run_id}.tar.gz",
                    "artifact_path": f"/var/lib/forgebox-agent/backups/whoami-demo/{backup_run_id}/whoami-demo-{backup_run_id}.tar.gz",
                    "source_deployment_metadata": {"template_id": "whoami"},
                }
            )

        def start_restore_run(self, identity: AgentIdentity, restore_run_id_raw: str, job_id_raw: str):
            return {"status": "running"}

        def complete_restore_run(
            self,
            identity: AgentIdentity,
            restore_run_id_raw: str,
            job_id_raw: str,
            result: RestoreResult,
        ):
            raise RuntimeError("fb_agent_secret completion rejected by API")

        def fail_restore_run(self, identity: AgentIdentity, restore_run_id_raw: str, job_id_raw: str, error_message: str):
            self.failures.append(error_message)
            return {"status": "failed"}

        def reject_job(self, identity: AgentIdentity, job_id_raw: str, reason: str):
            raise AssertionError("reject_job should not be called")

        def submit_metrics(self, identity: AgentIdentity, metrics: MetricSnapshot):
            raise AssertionError("submit_metrics should not be called")

        def get_system_info(self):
            return {"name": "ForgeBox API"}

    class SuccessfulRestoreExecutor:
        def validate_backup_for_restore(self, request):
            raise AssertionError("validate_backup_for_restore should not be called")

        def restore_as_new_deployment(self, request):
            return RestoreResult(
                success=True,
                message="Restored deployment created.",
                status="succeeded",
                restore_mode="restore_as_new_deployment",
                backup_run_id=backup_run_id,
                new_deployment_name="whoami-restored",
                target_agent_id=target_agent_id,
                restored=True,
                runtime="docker_compose",
                target_deployment_status="running",
                template_id="whoami",
                runtime_deployment_id="whoami-restored",
                working_directory="/var/lib/forgebox-agent/runtime/compose/whoami-restored",
                ports=[],
                services=[{"name": "whoami", "state": "running"}],
                named_volumes=[],
                volume_restore_status="skipped",
                volume_restore_message="Volume restore is not implemented in Stage 12C.",
                log_messages=["Validated restore artifact."],
            )

    client = StubClient()
    runner = AgentJobRunner(
        client=client,
        disk_path="/",
        metrics_getter=lambda disk_path: _metrics(),
        restore_executor=SuccessfulRestoreExecutor(),  # type: ignore[arg-type]
    )

    runner.poll_and_process(_identity())

    assert len(client.failures) == 1
    assert client.failures[0].startswith(
        "Restore completed locally, but reporting completion to the API failed. Manual reconciliation may be required."
    )
    assert "[redacted-token]" in client.failures[0]
    assert "fb_agent_secret" not in client.failures[0]
    assert all("fb_agent_secret" not in message for message in client.logs)
