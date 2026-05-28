from datetime import UTC, datetime
from pathlib import Path
import shutil
import subprocess
from uuid import uuid4

import pytest
from pydantic import ValidationError

from forgebox_agent.backup import (
    BackupRequest,
    BackupVerifyRequest,
    FakeBackupExecutor,
    is_safe_relative_name,
    safe_join_under_root,
    validate_backup_artifact_name,
    validate_no_path_traversal,
)
from forgebox_agent.identity import AgentIdentity
from forgebox_agent.jobs import AgentJob, AgentJobRunner
from forgebox_agent.metrics import MetricSnapshot


def _make_test_dir(name: str) -> Path:
    test_dir = Path.cwd() / ".test-artifacts" / f"{name}-{uuid4()}"
    test_dir.mkdir(parents=True, exist_ok=False)
    return test_dir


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


def test_backup_request_schema_rejects_forbidden_scope() -> None:
    with pytest.raises(ValidationError, match="system_backup"):
        BackupRequest.model_validate(
            {
                "deployment_id": "deployment-1",
                "deployment_name": "whoami-demo",
                "target_type": "local_agent_filesystem",
                "scopes": ["system_backup"],
                "artifact_name": "whoami-demo-backup.tar",
            }
        )


def test_backup_safety_helpers_reject_path_traversal_and_preserve_root() -> None:
    test_dir = _make_test_dir("backup-safety")

    try:
        root = test_dir / "backups"

        assert is_safe_relative_name("whoami-demo-backup.tar") is True
        assert validate_backup_artifact_name("whoami-demo-backup.tar") == "whoami-demo-backup.tar"

        resolved = safe_join_under_root(root, "whoami-demo", "whoami-demo-backup.tar")
        expected = root.resolve(strict=False) / "whoami-demo" / "whoami-demo-backup.tar"

        assert resolved == expected

        with pytest.raises(ValueError, match="Path traversal"):
            validate_no_path_traversal("../bad")

        with pytest.raises(ValueError, match="Absolute paths"):
            validate_backup_artifact_name("/etc/passwd")
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)


def test_fake_backup_executor_is_deterministic_and_does_not_create_files(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _raise_if_called(*args, **kwargs):
        raise AssertionError("subprocess should not be called in the Stage 11A fake backup executor")

    monkeypatch.setattr(subprocess, "run", _raise_if_called)
    monkeypatch.setattr(subprocess, "Popen", _raise_if_called)
    monkeypatch.setattr(subprocess, "check_call", _raise_if_called)
    monkeypatch.setattr(subprocess, "check_output", _raise_if_called)

    create_request = BackupRequest.model_validate(
        {
            "deployment_id": "deployment-1",
            "deployment_name": "whoami-demo",
            "target_type": "local_agent_filesystem",
            "scopes": [
                "deployment_metadata",
                "deployment_named_volumes",
            ],
            "artifact_name": "whoami-demo-backup.tar",
        }
    )
    verify_request = BackupVerifyRequest.model_validate(
        {
            "deployment_id": "deployment-1",
            "deployment_name": "whoami-demo",
            "target_type": "local_agent_filesystem",
            "scopes": [
                "deployment_metadata",
                "deployment_named_volumes",
            ],
            "artifact_name": "whoami-demo-backup.tar",
        }
    )

    test_dir = _make_test_dir("fake-backup")

    try:
        before = list(test_dir.rglob("*"))
        executor = FakeBackupExecutor()
        create_result = executor.create_deployment_backup(create_request)
        verify_result = executor.verify_backup_artifact(verify_request)
        after = list(test_dir.rglob("*"))

        assert before == []
        assert after == []
        assert create_result.model_dump(mode="json") == {
            "success": True,
            "message": "Backup request validated. Stage 11A does not copy data or create archives.",
            "status": "pending",
            "target_type": "local_agent_filesystem",
            "scopes": [
                "deployment_metadata",
                "deployment_named_volumes",
            ],
            "artifact_name": "whoami-demo-backup.tar",
            "details": {
                "contract_only": True,
                "archive_created": False,
                "docker_accessed": False,
                "deployment_id": "deployment-1",
                "deployment_name": "whoami-demo",
            },
            "log_messages": [
                "Validated backup request for whoami-demo.",
                "Stage 11A fake executor did not create an archive.",
            ],
        }
        assert verify_result.model_dump(mode="json") == {
            "success": True,
            "message": "Backup verification request validated. Stage 11A does not open backup artifacts.",
            "status": "verifying",
            "target_type": "local_agent_filesystem",
            "scopes": [
                "deployment_metadata",
                "deployment_named_volumes",
            ],
            "artifact_name": "whoami-demo-backup.tar",
            "verified": False,
            "details": {
                "contract_only": True,
                "artifact_opened": False,
                "docker_accessed": False,
                "deployment_id": "deployment-1",
                "deployment_name": "whoami-demo",
            },
            "log_messages": [
                "Validated backup verification request for whoami-demo-backup.tar.",
                "Stage 11A fake executor did not open the artifact.",
            ],
        }
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)


def test_backup_create_job_completes_with_contract_only_result() -> None:
    class StubClient:
        def __init__(self) -> None:
            self.logs: list[str] = []
            self.completed: list[dict[str, object]] = []

        def poll_job(self, identity: AgentIdentity) -> AgentJob:
            return AgentJob(
                id="job-1",
                type="backup.deployment.create",
                payload={
                    "deployment_id": "deployment-1",
                    "deployment_name": "whoami-demo",
                    "target_type": "local_agent_filesystem",
                    "scopes": [
                        "deployment_metadata",
                        "deployment_named_volumes",
                    ],
                    "artifact_name": "whoami-demo-backup.tar",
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
            raise AssertionError("fail_job should not be called for contract-only backup validation")

        def reject_job(self, identity: AgentIdentity, job_id: str, reason: str):
            raise AssertionError("reject_job should not be called for valid backup jobs")

        def submit_metrics(self, identity: AgentIdentity, metrics: MetricSnapshot):
            raise AssertionError("submit_metrics should not be called")

        def get_system_info(self):
            return {"name": "ForgeBox API"}

    client = StubClient()
    runner = AgentJobRunner(
        client=client,
        disk_path="/",
        metrics_getter=lambda disk_path: _metrics(),
    )

    runner.poll_and_process(_identity())

    assert "Validating backup request for deployment whoami-demo" in client.logs
    assert client.completed == [
        {
            "success": True,
            "message": "Backup request validated. Stage 11A does not copy data or create archives.",
            "status": "pending",
            "target_type": "local_agent_filesystem",
            "scopes": [
                "deployment_metadata",
                "deployment_named_volumes",
            ],
            "artifact_name": "whoami-demo-backup.tar",
            "details": {
                "contract_only": True,
                "archive_created": False,
                "docker_accessed": False,
                "deployment_id": "deployment-1",
                "deployment_name": "whoami-demo",
            },
        }
    ]
