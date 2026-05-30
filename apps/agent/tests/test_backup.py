import io
from datetime import UTC, datetime
import json
from pathlib import Path
import shutil
import subprocess
import tarfile
from uuid import uuid4

import pytest
from pydantic import ValidationError

from forgebox_agent.backup import (
    BackupArtifactResult,
    BackupCreateRunJobPayload,
    BackupExecutionContext,
    BackupVerifyResult,
    BackupVerifyRunJobPayload,
    LocalBackupExecutor,
    safe_join_under_root,
    validate_backup_artifact_name,
    validate_no_path_traversal,
)
from forgebox_agent.backup.local import BackupCommandResult, run_backup_command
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


def _backup_context(
    *,
    deployment_name: str = "whoami-demo",
    compose_directory: str | None = None,
    scopes: list[str] | None = None,
    named_volumes: list[dict[str, str]] | None = None,
    artifact_path: str | None = None,
    size_bytes: int | None = None,
    checksum_sha256: str | None = None,
) -> BackupExecutionContext:
    backup_run_id = uuid4()
    return BackupExecutionContext.model_validate(
        {
            "backup_run_id": str(backup_run_id),
            "policy_id": str(uuid4()),
            "job_id": str(uuid4()),
            "deployment_id": str(uuid4()),
            "deployment_name": deployment_name,
            "target_type": "local_agent_filesystem",
            "scopes": scopes
            or [
                "deployment_metadata",
                "deployment_compose_directory",
            ],
            "artifact_name": f"{deployment_name}-{backup_run_id}.tar.gz",
            "deployment_metadata": {
                "template_id": "whoami",
                "template_name": "Whoami",
            },
            "runtime": "docker_compose",
            "runtime_deployment_id": deployment_name,
            "compose_directory": compose_directory,
            "named_volumes": named_volumes or [],
            "artifact_path": artifact_path,
            "size_bytes": size_bytes,
            "checksum_sha256": checksum_sha256,
        }
    )


def test_backup_create_run_payload_rejects_unsafe_fields() -> None:
    with pytest.raises(ValidationError, match="host_path"):
        BackupCreateRunJobPayload.model_validate(
            {
                "backup_run_id": str(uuid4()),
                "policy_id": str(uuid4()),
                "deployment_id": str(uuid4()),
                "host_path": "/etc",
            }
        )


def test_backup_safety_helpers_reject_path_traversal_and_preserve_root() -> None:
    test_dir = _make_test_dir("backup-safety")

    try:
        root = test_dir / "backups"
        backup_run_id = uuid4()
        artifact_name = f"whoami-demo-{backup_run_id}.tar.gz"

        assert validate_backup_artifact_name(artifact_name) == artifact_name

        resolved = safe_join_under_root(root, "whoami-demo", str(backup_run_id), artifact_name)
        expected = root.resolve(strict=False) / "whoami-demo" / str(backup_run_id) / artifact_name
        assert resolved == expected

        with pytest.raises(ValueError, match="Path traversal"):
            validate_no_path_traversal("../bad")

        with pytest.raises(ValueError, match="Absolute paths"):
            validate_backup_artifact_name("/etc/passwd")
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)


def test_local_backup_executor_creates_manifest_and_compose_archive() -> None:
    test_dir = _make_test_dir("backup-archive")

    try:
        runtime_dir = test_dir / "runtime"
        compose_dir = runtime_dir / "compose" / "whoami-demo"
        compose_dir.mkdir(parents=True, exist_ok=True)
        (compose_dir / "docker-compose.yml").write_text("services:\n  whoami:\n    image: traefik/whoami:v1.10\n")

        context = _backup_context(compose_directory=str(compose_dir))
        executor = LocalBackupExecutor(
            backup_root=test_dir / "backups",
            runtime_dir=runtime_dir,
        )

        result = executor.create_deployment_backup(context)

        artifact_path = Path(result.artifact_path)
        assert artifact_path.exists()
        assert result.artifact_name == context.artifact_name
        assert result.size_bytes > 0
        assert len(result.checksum_sha256) == 64

        with tarfile.open(artifact_path, mode="r:gz") as archive:
            names = set(archive.getnames())
            assert "manifest.json" in names
            assert "deployment.json" in names
            assert "compose/docker-compose.yml" in names

            manifest = json.loads(archive.extractfile("manifest.json").read().decode("utf-8"))
            deployment_payload = json.loads(archive.extractfile("deployment.json").read().decode("utf-8"))

        assert manifest["scopes"] == [
            "deployment_metadata",
            "deployment_compose_directory",
        ]
        assert manifest["warnings"] == []
        assert any(item["path"] == "compose" and item["status"] == "included" for item in manifest["files"])
        assert deployment_payload["metadata"]["template_id"] == "whoami"
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)


def test_local_backup_executor_handles_missing_compose_directory_cleanly() -> None:
    test_dir = _make_test_dir("missing-compose")

    try:
        runtime_dir = test_dir / "runtime"
        context = _backup_context(
            compose_directory=str(runtime_dir / "compose" / "missing-demo"),
            deployment_name="missing-demo",
        )
        executor = LocalBackupExecutor(
            backup_root=test_dir / "backups",
            runtime_dir=runtime_dir,
        )

        result = executor.create_deployment_backup(context)

        with tarfile.open(result.artifact_path, mode="r:gz") as archive:
            manifest = json.loads(archive.extractfile("manifest.json").read().decode("utf-8"))
            names = set(archive.getnames())

        assert "compose/docker-compose.yml" not in names
        assert any(item["path"] == "compose" and item["status"] == "skipped" for item in manifest["files"])
        assert "Compose directory was recorded but is not present on disk." in manifest["warnings"]
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)


def test_local_backup_executor_rejects_compose_directory_outside_runtime_root() -> None:
    test_dir = _make_test_dir("unsafe-compose")

    try:
        runtime_dir = test_dir / "runtime"
        outside_dir = test_dir / "outside-compose"
        outside_dir.mkdir(parents=True, exist_ok=True)
        context = _backup_context(compose_directory=str(outside_dir))
        executor = LocalBackupExecutor(
            backup_root=test_dir / "backups",
            runtime_dir=runtime_dir,
        )

        with pytest.raises(ValueError, match="escapes the configured agent runtime directory"):
            executor.create_deployment_backup(context)
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)


def test_local_backup_executor_exports_named_volumes_with_explicit_args() -> None:
    test_dir = _make_test_dir("named-volume")

    try:
        runtime_dir = test_dir / "runtime"
        compose_dir = runtime_dir / "compose" / "volume-demo"
        compose_dir.mkdir(parents=True, exist_ok=True)
        (compose_dir / "docker-compose.yml").write_text("services:\n  whoami:\n    image: traefik/whoami:v1.10\n")
        observed: list[list[str]] = []

        def command_runner(args: list[str], timeout_seconds: int) -> BackupCommandResult:
            del timeout_seconds
            observed.append(list(args))
            backup_mount = next(arg for arg in args if arg.endswith(":/backup"))
            backup_host_dir = Path(backup_mount.rsplit(":", 1)[0])
            artifact_name = args[10].removeprefix("/backup/")
            (backup_host_dir / artifact_name).write_bytes(b"volume-bytes")
            return BackupCommandResult(
                args=list(args),
                return_code=0,
                stdout="",
                stderr="",
            )

        context = _backup_context(
            deployment_name="volume-demo",
            compose_directory=str(compose_dir),
            scopes=[
                "deployment_metadata",
                "deployment_compose_directory",
                "deployment_named_volumes",
            ],
            named_volumes=[{"name": "volume-demo-data"}],
        )
        executor = LocalBackupExecutor(
            backup_root=test_dir / "backups",
            runtime_dir=runtime_dir,
            command_runner=command_runner,
        )

        result = executor.create_deployment_backup(context)

        assert len(observed) == 1
        assert observed[0][:5] == [
            "docker",
            "run",
            "--rm",
            "-v",
            "volume-demo-data:/data:ro",
        ]
        assert observed[0][5] == "-v"
        assert observed[0][6].endswith(":/backup")
        assert observed[0][7:] == [
            "alpine:3.20",
            "tar",
            "-czf",
            "/backup/volume-demo-data.tar.gz",
            "-C",
            "/data",
            ".",
        ]

        with tarfile.open(result.artifact_path, mode="r:gz") as archive:
            assert "volumes/volume-demo-data.tar.gz" in set(archive.getnames())
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)


def test_backup_execution_context_rejects_unsafe_named_volume_names() -> None:
    with pytest.raises(ValidationError, match="Path traversal"):
        _backup_context(named_volumes=[{"name": "../bad-volume"}])


def test_local_backup_executor_verifies_existing_artifact_without_restoring() -> None:
    test_dir = _make_test_dir("verify-existing")

    try:
        runtime_dir = test_dir / "runtime"
        compose_dir = runtime_dir / "compose" / "verify-demo"
        compose_dir.mkdir(parents=True, exist_ok=True)
        (compose_dir / "docker-compose.yml").write_text("services:\n  whoami:\n    image: traefik/whoami:v1.10\n")
        observed_commands: list[list[str]] = []

        def command_runner(args: list[str], timeout_seconds: int) -> BackupCommandResult:
            observed_commands.append(list(args))
            return BackupCommandResult(args=list(args), return_code=0, stdout="", stderr="")

        context = _backup_context(deployment_name="verify-demo", compose_directory=str(compose_dir))
        executor = LocalBackupExecutor(
            backup_root=test_dir / "backups",
            runtime_dir=runtime_dir,
            command_runner=command_runner,
        )
        created = executor.create_deployment_backup(context)
        verify_context = context.model_copy(
            update={
                "job_id": uuid4(),
                "artifact_path": created.artifact_path,
                "size_bytes": created.size_bytes,
                "checksum_sha256": created.checksum_sha256,
            }
        )

        verification = executor.verify_deployment_backup(verify_context)

        assert verification.success is True
        assert verification.verified is True
        assert verification.status == "verified"
        assert verification.details["artifact_path"] == created.artifact_path
        assert verification.details["checksum_sha256"] == created.checksum_sha256
        assert verification.details["required_members"] == ["deployment.json", "manifest.json"]
        assert observed_commands == []
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)


def test_local_backup_executor_verify_fails_safely_when_artifact_is_missing() -> None:
    test_dir = _make_test_dir("verify-missing")

    try:
        runtime_dir = test_dir / "runtime"
        compose_dir = runtime_dir / "compose" / "missing-verify-demo"
        compose_dir.mkdir(parents=True, exist_ok=True)
        (compose_dir / "docker-compose.yml").write_text("services:\n  whoami:\n    image: traefik/whoami:v1.10\n")
        context = _backup_context(
            deployment_name="missing-verify-demo",
            compose_directory=str(compose_dir),
        )
        executor = LocalBackupExecutor(
            backup_root=test_dir / "backups",
            runtime_dir=runtime_dir,
        )
        created = executor.create_deployment_backup(context)
        Path(created.artifact_path).unlink()
        verify_context = context.model_copy(
            update={
                "job_id": uuid4(),
                "artifact_path": created.artifact_path,
                "size_bytes": created.size_bytes,
                "checksum_sha256": created.checksum_sha256,
            }
        )

        verification = executor.verify_deployment_backup(verify_context)

        assert verification.success is False
        assert verification.status == "verification_failed"
        assert verification.message == "Backup artifact file does not exist."
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)


def test_local_backup_executor_verify_fails_on_checksum_mismatch() -> None:
    test_dir = _make_test_dir("verify-checksum")

    try:
        runtime_dir = test_dir / "runtime"
        compose_dir = runtime_dir / "compose" / "checksum-verify-demo"
        compose_dir.mkdir(parents=True, exist_ok=True)
        (compose_dir / "docker-compose.yml").write_text("services:\n  whoami:\n    image: traefik/whoami:v1.10\n")
        context = _backup_context(
            deployment_name="checksum-verify-demo",
            compose_directory=str(compose_dir),
        )
        executor = LocalBackupExecutor(
            backup_root=test_dir / "backups",
            runtime_dir=runtime_dir,
        )
        created = executor.create_deployment_backup(context)
        verify_context = context.model_copy(
            update={
                "job_id": uuid4(),
                "artifact_path": created.artifact_path,
                "size_bytes": created.size_bytes,
                "checksum_sha256": "b" * 64,
            }
        )

        verification = executor.verify_deployment_backup(verify_context)

        assert verification.success is False
        assert verification.status == "verification_failed"
        assert verification.message == "Backup artifact checksum does not match the recorded checksum."
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)


def test_local_backup_executor_verify_fails_on_invalid_manifest() -> None:
    test_dir = _make_test_dir("verify-invalid-manifest")

    try:
        runtime_dir = test_dir / "runtime"
        compose_dir = runtime_dir / "compose" / "invalid-manifest-demo"
        compose_dir.mkdir(parents=True, exist_ok=True)
        (compose_dir / "docker-compose.yml").write_text("services:\n  whoami:\n    image: traefik/whoami:v1.10\n")
        context = _backup_context(
            deployment_name="invalid-manifest-demo",
            compose_directory=str(compose_dir),
        )
        executor = LocalBackupExecutor(
            backup_root=test_dir / "backups",
            runtime_dir=runtime_dir,
        )
        created = executor.create_deployment_backup(context)
        artifact_path = Path(created.artifact_path)
        with tarfile.open(artifact_path, mode="w:gz") as archive:
            bad_manifest = b"not-json"
            manifest_info = tarfile.TarInfo("manifest.json")
            manifest_info.size = len(bad_manifest)
            archive.addfile(manifest_info, io.BytesIO(bad_manifest))

            deployment_payload = json.dumps(
                {
                    "id": str(context.deployment_id),
                    "name": context.deployment_name,
                    "runtime": context.runtime,
                    "runtime_deployment_id": context.runtime_deployment_id,
                }
            ).encode("utf-8")
            deployment_info = tarfile.TarInfo("deployment.json")
            deployment_info.size = len(deployment_payload)
            archive.addfile(deployment_info, io.BytesIO(deployment_payload))

        verify_context = context.model_copy(
            update={
                "job_id": uuid4(),
                "artifact_path": str(artifact_path),
                "size_bytes": artifact_path.stat().st_size,
                "checksum_sha256": executor._sha256_for_file(artifact_path),  # noqa: SLF001
            }
        )

        verification = executor.verify_deployment_backup(verify_context)

        assert verification.success is False
        assert verification.status == "verification_failed"
        assert "could not be verified" in verification.message
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)


def test_run_backup_command_uses_shell_false(monkeypatch: pytest.MonkeyPatch) -> None:
    observed: dict[str, object] = {}

    class CompletedProcess:
        returncode = 0
        stdout = "ok\n"
        stderr = ""

    def fake_run(*args, **kwargs):
        observed["args"] = args
        observed["kwargs"] = kwargs
        return CompletedProcess()

    monkeypatch.setattr(subprocess, "run", fake_run)
    result = run_backup_command(["docker", "version"], timeout_seconds=5)

    assert result.succeeded is True
    assert observed["kwargs"]["shell"] is False
    assert observed["kwargs"]["check"] is False
    assert observed["kwargs"]["capture_output"] is True


def test_backup_verify_job_payload_rejects_unsafe_fields() -> None:
    with pytest.raises(ValidationError, match="host_path"):
        BackupVerifyRunJobPayload.model_validate(
            {
                "backup_run_id": str(uuid4()),
                "policy_id": str(uuid4()),
                "deployment_id": str(uuid4()),
                "host_path": "/etc",
            }
        )


def test_backup_verify_job_runner_completes_using_generic_job_endpoint() -> None:
    backup_run_id = uuid4()
    policy_id = uuid4()
    deployment_id = uuid4()
    job_id = str(uuid4())
    completed_results: list[dict[str, object]] = []

    class StubClient:
        def poll_job(self, identity: AgentIdentity) -> AgentJob:
            return AgentJob(
                id=job_id,
                type="backup.deployment.verify",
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
            completed_results.append(result)
            return {"status": "succeeded"}

        def fail_job(self, identity: AgentIdentity, job_id: str, error_message: str):
            raise AssertionError("fail_job should not be called")

        def get_backup_run_context(self, identity: AgentIdentity, backup_run_id_raw: str, job_id_raw: str):
            return BackupExecutionContext.model_validate(
                {
                    "backup_run_id": str(backup_run_id),
                    "policy_id": str(policy_id),
                    "job_id": job_id,
                    "deployment_id": str(deployment_id),
                    "deployment_name": "verify-runner-demo",
                    "target_type": "local_agent_filesystem",
                    "scopes": ["deployment_metadata"],
                    "artifact_name": f"verify-runner-demo-{backup_run_id}.tar.gz",
                    "artifact_path": f"/var/lib/forgebox-agent/backups/verify-runner-demo/{backup_run_id}/verify-runner-demo-{backup_run_id}.tar.gz",
                    "size_bytes": 4096,
                    "checksum_sha256": "a" * 64,
                    "deployment_metadata": {"template_id": "whoami"},
                }
            )

        def complete_backup_run(
            self,
            identity: AgentIdentity,
            backup_run_id_raw: str,
            job_id_raw: str,
            result: BackupArtifactResult,
        ):
            raise AssertionError("complete_backup_run should not be used for verify jobs")

        def fail_backup_run(self, identity: AgentIdentity, backup_run_id_raw: str, job_id_raw: str, error_message: str):
            raise AssertionError("fail_backup_run should not be used for verify jobs")

        def reject_job(self, identity: AgentIdentity, job_id: str, reason: str):
            raise AssertionError("reject_job should not be called")

        def submit_metrics(self, identity: AgentIdentity, metrics: MetricSnapshot):
            raise AssertionError("submit_metrics should not be called")

        def get_system_info(self):
            return {"name": "ForgeBox API"}

    class StubExecutor:
        def create_deployment_backup(self, context: BackupExecutionContext) -> BackupArtifactResult:
            raise AssertionError("create_deployment_backup should not be called")

        def verify_deployment_backup(self, context: BackupExecutionContext):
            return BackupVerifyResult(
                success=True,
                message="Backup artifact verified.",
                status="verified",
                target_type="local_agent_filesystem",
                scopes=["deployment_metadata"],
                artifact_name=context.artifact_name,
                verified=True,
                details={
                    "artifact_path": context.artifact_path,
                    "size_bytes": context.size_bytes,
                    "checksum_sha256": context.checksum_sha256,
                },
                log_messages=["Backup artifact verified."],
            )

    client = StubClient()
    runner = AgentJobRunner(
        client=client,
        disk_path="/",
        metrics_getter=lambda disk_path: _metrics(),
        deployment_backup_executor=StubExecutor(),  # type: ignore[arg-type]
    )

    runner.poll_and_process(_identity())

    assert completed_results == [
        {
            "success": True,
            "message": "Backup artifact verified.",
            "status": "verified",
            "target_type": "local_agent_filesystem",
            "scopes": ["deployment_metadata"],
            "artifact_name": f"verify-runner-demo-{backup_run_id}.tar.gz",
            "verified": True,
            "details": {
                "artifact_path": f"/var/lib/forgebox-agent/backups/verify-runner-demo/{backup_run_id}/verify-runner-demo-{backup_run_id}.tar.gz",
                "size_bytes": 4096,
                "checksum_sha256": "a" * 64,
            },
        }
    ]


def test_backup_verify_job_runner_fails_safely() -> None:
    backup_run_id = uuid4()
    policy_id = uuid4()
    deployment_id = uuid4()
    job_id = str(uuid4())
    failed_errors: list[str] = []

    class StubClient:
        def poll_job(self, identity: AgentIdentity) -> AgentJob:
            return AgentJob(
                id=job_id,
                type="backup.deployment.verify",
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
            failed_errors.append(error_message)
            return {"status": "failed"}

        def get_backup_run_context(self, identity: AgentIdentity, backup_run_id_raw: str, job_id_raw: str):
            return BackupExecutionContext.model_validate(
                {
                    "backup_run_id": str(backup_run_id),
                    "policy_id": str(policy_id),
                    "job_id": job_id,
                    "deployment_id": str(deployment_id),
                    "deployment_name": "verify-runner-demo",
                    "target_type": "local_agent_filesystem",
                    "scopes": ["deployment_metadata"],
                    "artifact_name": f"verify-runner-demo-{backup_run_id}.tar.gz",
                    "artifact_path": f"/var/lib/forgebox-agent/backups/verify-runner-demo/{backup_run_id}/verify-runner-demo-{backup_run_id}.tar.gz",
                    "size_bytes": 4096,
                    "checksum_sha256": "a" * 64,
                    "deployment_metadata": {"template_id": "whoami"},
                }
            )

        def complete_backup_run(
            self,
            identity: AgentIdentity,
            backup_run_id_raw: str,
            job_id_raw: str,
            result: BackupArtifactResult,
        ):
            raise AssertionError("complete_backup_run should not be used for verify jobs")

        def fail_backup_run(self, identity: AgentIdentity, backup_run_id_raw: str, job_id_raw: str, error_message: str):
            raise AssertionError("fail_backup_run should not be used for verify jobs")

        def reject_job(self, identity: AgentIdentity, job_id: str, reason: str):
            raise AssertionError("reject_job should not be called")

        def submit_metrics(self, identity: AgentIdentity, metrics: MetricSnapshot):
            raise AssertionError("submit_metrics should not be called")

        def get_system_info(self):
            return {"name": "ForgeBox API"}

    class ExplodingExecutor:
        def create_deployment_backup(self, context: BackupExecutionContext) -> BackupArtifactResult:
            raise AssertionError("create_deployment_backup should not be called")

        def verify_deployment_backup(self, context: BackupExecutionContext):
            raise RuntimeError("fb_agent_secret verification exploded")

    client = StubClient()
    runner = AgentJobRunner(
        client=client,
        disk_path="/",
        metrics_getter=lambda disk_path: _metrics(),
        deployment_backup_executor=ExplodingExecutor(),  # type: ignore[arg-type]
    )

    runner.poll_and_process(_identity())

    assert failed_errors == ["[redacted-token] verification exploded"]


def test_backup_job_runner_completes_with_backup_context_and_artifact_metadata_only() -> None:
    backup_run_id = uuid4()
    policy_id = uuid4()
    deployment_id = uuid4()
    job_id = str(uuid4())

    class StubClient:
        def __init__(self) -> None:
            self.logs: list[str] = []
            self.completed_payloads: list[dict[str, object]] = []

        def poll_job(self, identity: AgentIdentity) -> AgentJob:
            return AgentJob(
                id=job_id,
                type="backup.deployment.create",
                payload={
                    "backup_run_id": str(backup_run_id),
                    "policy_id": str(policy_id),
                    "deployment_id": str(deployment_id),
                },
            )

        def start_job(self, identity: AgentIdentity, job_id: str):
            return {"status": "running"}

        def append_job_log(self, identity: AgentIdentity, job_id: str, level: str, message: str):
            self.logs.append(message)
            return {"message": message}

        def complete_job(self, identity: AgentIdentity, job_id: str, result: dict[str, object]):
            raise AssertionError("generic complete_job should not be used for Stage 11C backups")

        def fail_job(self, identity: AgentIdentity, job_id: str, error_message: str):
            raise AssertionError("generic fail_job should not be used for Stage 11C backups")

        def get_backup_run_context(self, identity: AgentIdentity, backup_run_id_raw: str, job_id_raw: str):
            assert backup_run_id_raw == str(backup_run_id)
            assert job_id_raw == job_id
            return BackupExecutionContext.model_validate(
                {
                    "backup_run_id": str(backup_run_id),
                    "policy_id": str(policy_id),
                    "job_id": job_id,
                    "deployment_id": str(deployment_id),
                    "deployment_name": "whoami-demo",
                    "target_type": "local_agent_filesystem",
                    "scopes": ["deployment_metadata"],
                    "artifact_name": f"whoami-demo-{backup_run_id}.tar.gz",
                    "deployment_metadata": {"template_id": "whoami"},
                }
            )

        def complete_backup_run(
            self,
            identity: AgentIdentity,
            backup_run_id_raw: str,
            job_id_raw: str,
            result: BackupArtifactResult,
        ):
            assert backup_run_id_raw == str(backup_run_id)
            assert job_id_raw == job_id
            self.completed_payloads.append(
                result.model_dump(mode="json", exclude={"log_messages", "status"})
            )
            return {"status": "succeeded"}

        def fail_backup_run(self, identity: AgentIdentity, backup_run_id_raw: str, job_id_raw: str, error_message: str):
            raise AssertionError("fail_backup_run should not be called")

        def reject_job(self, identity: AgentIdentity, job_id: str, reason: str):
            raise AssertionError("reject_job should not be called")

        def submit_metrics(self, identity: AgentIdentity, metrics: MetricSnapshot):
            raise AssertionError("submit_metrics should not be called")

        def get_system_info(self):
            return {"name": "ForgeBox API"}

    class StubExecutor:
        def create_deployment_backup(self, context: BackupExecutionContext) -> BackupArtifactResult:
            assert context.deployment_name == "whoami-demo"
            return BackupArtifactResult(
                message="Backup archive created.",
                artifact_name=context.artifact_name,
                artifact_path=f"/var/lib/forgebox-agent/backups/whoami-demo/{backup_run_id}/{context.artifact_name}",
                size_bytes=4096,
                checksum_sha256="a" * 64,
                log_messages=["Backup archive created."],
            )

    client = StubClient()
    runner = AgentJobRunner(
        client=client,
        disk_path="/",
        metrics_getter=lambda disk_path: _metrics(),
        deployment_backup_executor=StubExecutor(),  # type: ignore[arg-type]
    )

    runner.poll_and_process(_identity())

    assert any("Requesting backup context for run" in message for message in client.logs)
    assert client.completed_payloads == [
        {
            "message": "Backup archive created.",
            "artifact_name": f"whoami-demo-{backup_run_id}.tar.gz",
            "artifact_path": f"/var/lib/forgebox-agent/backups/whoami-demo/{backup_run_id}/whoami-demo-{backup_run_id}.tar.gz",
            "size_bytes": 4096,
            "checksum_sha256": "a" * 64,
        }
    ]


def test_backup_job_runner_fails_backup_run_safely_on_error() -> None:
    backup_run_id = uuid4()
    policy_id = uuid4()
    deployment_id = uuid4()
    job_id = str(uuid4())

    class StubClient:
        def __init__(self) -> None:
            self.failed_errors: list[str] = []

        def poll_job(self, identity: AgentIdentity) -> AgentJob:
            return AgentJob(
                id=job_id,
                type="backup.deployment.create",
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
            raise AssertionError("generic complete_job should not be called")

        def fail_job(self, identity: AgentIdentity, job_id: str, error_message: str):
            raise AssertionError("generic fail_job should not be called")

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
                    "artifact_name": f"whoami-demo-{backup_run_id}.tar.gz",
                    "deployment_metadata": {"template_id": "whoami"},
                }
            )

        def complete_backup_run(
            self,
            identity: AgentIdentity,
            backup_run_id_raw: str,
            job_id_raw: str,
            result: BackupArtifactResult,
        ):
            raise AssertionError("complete_backup_run should not be called")

        def fail_backup_run(self, identity: AgentIdentity, backup_run_id_raw: str, job_id_raw: str, error_message: str):
            self.failed_errors.append(error_message)
            return {"status": "failed"}

        def reject_job(self, identity: AgentIdentity, job_id: str, reason: str):
            raise AssertionError("reject_job should not be called")

        def submit_metrics(self, identity: AgentIdentity, metrics: MetricSnapshot):
            raise AssertionError("submit_metrics should not be called")

        def get_system_info(self):
            return {"name": "ForgeBox API"}

    class ExplodingExecutor:
        def create_deployment_backup(self, context: BackupExecutionContext) -> BackupArtifactResult:
            raise RuntimeError("fb_agent_secret backup exploded")

    client = StubClient()
    runner = AgentJobRunner(
        client=client,
        disk_path="/",
        metrics_getter=lambda disk_path: _metrics(),
        deployment_backup_executor=ExplodingExecutor(),  # type: ignore[arg-type]
    )

    runner.poll_and_process(_identity())

    assert client.failed_errors == ["[redacted-token] backup exploded"]
