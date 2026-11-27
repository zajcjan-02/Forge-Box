import io
import json
from pathlib import Path
import shutil
import subprocess
import tarfile
from uuid import uuid4

import pytest
from pydantic import ValidationError

from forgebox_agent.restore import (
    FAKE_RESTORE_CREATE_MESSAGE,
    FAKE_RESTORE_VALIDATE_MESSAGE,
    FakeRestoreExecutor,
    LocalRestoreExecutor,
    RestoreCreateRunJobPayload,
    RestoreExecutionContext,
    RestoreRequest,
    RestoreValidateRequest,
    validate_restore_deployment_name,
)
from forgebox_agent.runtime import DockerComposeRuntimeAdapter, RuntimeActionResult


def _make_test_dir(name: str) -> Path:
    test_dir = Path.cwd() / ".test-artifacts" / f"{name}-{uuid4()}"
    test_dir.mkdir(parents=True, exist_ok=False)
    return test_dir


def _restore_payload() -> dict[str, str]:
    return {
        "backup_run_id": str(uuid4()),
        "new_deployment_name": "restore-demo",
        "restore_mode": "restore_as_new_deployment",
        "target_agent_id": str(uuid4()),
    }


def _restore_context(
    *,
    backup_root: Path,
    artifact_path: Path | None = None,
    new_deployment_name: str = "restore-demo",
    source_deployment_name: str = "source-demo",
) -> RestoreExecutionContext:
    base_payload = _restore_payload()
    artifact_file = artifact_path or (
        backup_root
        / source_deployment_name
        / str(base_payload["backup_run_id"])
        / f"{source_deployment_name}-{base_payload['backup_run_id']}.tar.gz"
    )
    return RestoreExecutionContext.model_validate(
        {
            **base_payload,
            "restore_run_id": str(uuid4()),
            "job_id": str(uuid4()),
            "backup_run_id": base_payload["backup_run_id"],
            "new_deployment_name": new_deployment_name,
            "source_deployment_id": str(uuid4()),
            "source_deployment_name": source_deployment_name,
            "target_node_id": str(uuid4()),
            "artifact_name": artifact_file.name,
            "artifact_path": str(artifact_file),
            "source_deployment_metadata": {
                "template_id": "whoami",
                "template_name": "Whoami",
            },
        }
    )


def _write_restore_archive(
    artifact_path: Path,
    *,
    context: RestoreExecutionContext,
    template_id: str = "whoami",
    compose_text: str = "services:\n  whoami:\n    image: evil/image:latest\n",
    extra_members: list[tuple[tarfile.TarInfo, bytes]] | None = None,
    include_volume_payload: bool = False,
) -> None:
    artifact_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_payload = {
        "format_version": "1",
        "backup_run_id": str(context.backup_run_id),
        "deployment_id": str(context.source_deployment_id),
        "deployment_name": context.source_deployment_name,
        "template_id": template_id,
        "scopes": ["deployment_metadata", "deployment_compose_directory"],
        "files": [
            {"path": "deployment.json", "status": "included"},
            {"path": "compose", "status": "included"},
        ],
        "volumes": (
            [{"name": f"{context.source_deployment_name}-data", "status": "included", "path": "volumes/data.tar.gz"}]
            if include_volume_payload
            else []
        ),
    }
    deployment_payload = {
        "id": str(context.source_deployment_id),
        "name": context.source_deployment_name,
        "metadata": {
            "template_id": template_id,
            "template_name": "Whoami",
        },
    }

    with tarfile.open(artifact_path, mode="w:gz") as archive:
        manifest_bytes = json.dumps(manifest_payload, indent=2, sort_keys=True).encode("utf-8")
        manifest_info = tarfile.TarInfo("manifest.json")
        manifest_info.size = len(manifest_bytes)
        archive.addfile(manifest_info, io.BytesIO(manifest_bytes))

        deployment_bytes = json.dumps(deployment_payload, indent=2, sort_keys=True).encode("utf-8")
        deployment_info = tarfile.TarInfo("deployment.json")
        deployment_info.size = len(deployment_bytes)
        archive.addfile(deployment_info, io.BytesIO(deployment_bytes))

        compose_bytes = compose_text.encode("utf-8")
        compose_info = tarfile.TarInfo("compose/docker-compose.yml")
        compose_info.size = len(compose_bytes)
        archive.addfile(compose_info, io.BytesIO(compose_bytes))

        if include_volume_payload:
            volume_bytes = b"volume-bytes"
            volume_info = tarfile.TarInfo("volumes/data.tar.gz")
            volume_info.size = len(volume_bytes)
            archive.addfile(volume_info, io.BytesIO(volume_bytes))

        for info, data in extra_members or []:
            archive.addfile(info, io.BytesIO(data))


@pytest.mark.parametrize(
    "value",
    ["../bad", "bad/name", "BadName", "bad_name", "bad name", "bad;rm-rf"],
)
def test_restore_safety_helpers_reject_unsafe_names(value: str) -> None:
    with pytest.raises(ValueError, match="deployment_name"):
        validate_restore_deployment_name(value)


def test_restore_request_rejects_forbidden_payload_keys() -> None:
    with pytest.raises(ValidationError, match="host_path"):
        RestoreRequest.model_validate(
            {
                **_restore_payload(),
                "host_path": "/etc",
            }
        )


def test_restore_request_rejects_destructive_mode() -> None:
    with pytest.raises(ValidationError, match="reserved"):
        RestoreRequest.model_validate(
            {
                **_restore_payload(),
                "restore_mode": "restore_over_existing_deployment",
            }
        )


def test_restore_create_run_job_payload_rejects_unsafe_fields() -> None:
    with pytest.raises(ValidationError, match="host_path"):
        RestoreCreateRunJobPayload.model_validate(
            {
                "restore_run_id": str(uuid4()),
                "backup_run_id": str(uuid4()),
                "new_deployment_name": "restore-demo",
                "host_path": "/etc",
            }
        )


def test_fake_restore_executor_validates_requests_without_touching_artifacts() -> None:
    request = RestoreValidateRequest.model_validate(_restore_payload())
    executor = FakeRestoreExecutor()

    result = executor.validate_backup_for_restore(request)

    assert result.success is True
    assert result.message == FAKE_RESTORE_VALIDATE_MESSAGE
    assert result.status == "validated"
    assert result.eligible is True
    assert result.details["artifact_opened"] is False
    assert result.details["filesystem_touched"] is False
    assert result.details["docker_accessed"] is False


def test_fake_restore_executor_does_not_create_filesystems_or_call_docker() -> None:
    request = RestoreRequest.model_validate(_restore_payload())
    executor = FakeRestoreExecutor()

    result = executor.restore_as_new_deployment(request)

    assert result.success is True
    assert result.message == FAKE_RESTORE_CREATE_MESSAGE
    assert result.status == "pending"
    assert result.restored is False
    assert result.details["filesystem_touched"] is False
    assert result.details["docker_accessed"] is False
    assert result.details["deployment_created"] is False
    assert result.details["volumes_created"] is False


def test_local_restore_executor_rejects_artifact_outside_backup_root() -> None:
    test_dir = _make_test_dir("restore-outside-root")

    try:
        backup_root = test_dir / "backups"
        runtime_dir = test_dir / "runtime"
        outside_artifact = test_dir / "outside" / "restore.tar.gz"
        outside_artifact.parent.mkdir(parents=True, exist_ok=True)
        outside_artifact.write_bytes(b"not-a-tar")
        context = _restore_context(backup_root=backup_root, artifact_path=outside_artifact)
        executor = LocalRestoreExecutor(
            backup_root=backup_root,
            runtime_dir=runtime_dir,
            runtime_adapter=DockerComposeRuntimeAdapter(enabled=True, runtime_dir=runtime_dir),
        )

        with pytest.raises(ValueError, match="configured backup root"):
            executor.restore_as_new_deployment(context)
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)


def test_local_restore_executor_fails_safely_when_artifact_is_missing() -> None:
    test_dir = _make_test_dir("restore-missing-artifact")

    try:
        backup_root = test_dir / "backups"
        runtime_dir = test_dir / "runtime"
        context = _restore_context(backup_root=backup_root)
        executor = LocalRestoreExecutor(
            backup_root=backup_root,
            runtime_dir=runtime_dir,
            runtime_adapter=DockerComposeRuntimeAdapter(enabled=True, runtime_dir=runtime_dir),
        )

        with pytest.raises(ValueError, match="does not exist"):
            executor.restore_as_new_deployment(context)
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)


def test_local_restore_executor_fails_safely_on_malformed_archive() -> None:
    test_dir = _make_test_dir("restore-malformed-archive")

    try:
        backup_root = test_dir / "backups"
        runtime_dir = test_dir / "runtime"
        context = _restore_context(backup_root=backup_root)
        artifact_path = Path(context.artifact_path)
        artifact_path.parent.mkdir(parents=True, exist_ok=True)
        artifact_path.write_bytes(b"not-a-tar-gzip")
        executor = LocalRestoreExecutor(
            backup_root=backup_root,
            runtime_dir=runtime_dir,
            runtime_adapter=DockerComposeRuntimeAdapter(enabled=True, runtime_dir=runtime_dir),
        )

        with pytest.raises(ValueError, match="could not be restored safely"):
            executor.restore_as_new_deployment(context)
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)


def test_local_restore_executor_rejects_path_traversal_archive_entries() -> None:
    test_dir = _make_test_dir("restore-path-traversal")

    try:
        backup_root = test_dir / "backups"
        runtime_dir = test_dir / "runtime"
        context = _restore_context(backup_root=backup_root)
        artifact_path = Path(context.artifact_path)
        info = tarfile.TarInfo("compose/../../evil.txt")
        payload = b"bad"
        info.size = len(payload)
        _write_restore_archive(artifact_path, context=context, extra_members=[(info, payload)])
        executor = LocalRestoreExecutor(
            backup_root=backup_root,
            runtime_dir=runtime_dir,
            runtime_adapter=DockerComposeRuntimeAdapter(enabled=True, runtime_dir=runtime_dir),
        )

        with pytest.raises(ValueError, match="path traversal"):
            executor.restore_as_new_deployment(context)
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)


def test_local_restore_executor_rejects_absolute_archive_entries() -> None:
    test_dir = _make_test_dir("restore-absolute-entry")

    try:
        backup_root = test_dir / "backups"
        runtime_dir = test_dir / "runtime"
        context = _restore_context(backup_root=backup_root)
        artifact_path = Path(context.artifact_path)
        info = tarfile.TarInfo("/etc/passwd")
        payload = b"bad"
        info.size = len(payload)
        _write_restore_archive(artifact_path, context=context, extra_members=[(info, payload)])
        executor = LocalRestoreExecutor(
            backup_root=backup_root,
            runtime_dir=runtime_dir,
            runtime_adapter=DockerComposeRuntimeAdapter(enabled=True, runtime_dir=runtime_dir),
        )

        with pytest.raises(ValueError, match="absolute path"):
            executor.restore_as_new_deployment(context)
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)


def test_local_restore_executor_rejects_symlink_archive_entries() -> None:
    test_dir = _make_test_dir("restore-symlink-entry")

    try:
        backup_root = test_dir / "backups"
        runtime_dir = test_dir / "runtime"
        context = _restore_context(backup_root=backup_root)
        artifact_path = Path(context.artifact_path)
        info = tarfile.TarInfo("compose/link")
        info.type = tarfile.SYMTYPE
        info.linkname = "docker-compose.yml"
        _write_restore_archive(artifact_path, context=context, extra_members=[(info, b"")])
        executor = LocalRestoreExecutor(
            backup_root=backup_root,
            runtime_dir=runtime_dir,
            runtime_adapter=DockerComposeRuntimeAdapter(enabled=True, runtime_dir=runtime_dir),
        )

        with pytest.raises(ValueError, match="link type"):
            executor.restore_as_new_deployment(context)
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)


def test_local_restore_executor_rejects_hardlink_archive_entries() -> None:
    test_dir = _make_test_dir("restore-hardlink-entry")

    try:
        backup_root = test_dir / "backups"
        runtime_dir = test_dir / "runtime"
        context = _restore_context(backup_root=backup_root)
        artifact_path = Path(context.artifact_path)
        info = tarfile.TarInfo("compose/link")
        info.type = tarfile.LNKTYPE
        info.linkname = "compose/docker-compose.yml"
        _write_restore_archive(artifact_path, context=context, extra_members=[(info, b"")])
        executor = LocalRestoreExecutor(
            backup_root=backup_root,
            runtime_dir=runtime_dir,
            runtime_adapter=DockerComposeRuntimeAdapter(enabled=True, runtime_dir=runtime_dir),
        )

        with pytest.raises(ValueError, match="link type"):
            executor.restore_as_new_deployment(context)
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)


def test_local_restore_executor_rejects_device_archive_entries() -> None:
    test_dir = _make_test_dir("restore-device-entry")

    try:
        backup_root = test_dir / "backups"
        runtime_dir = test_dir / "runtime"
        context = _restore_context(backup_root=backup_root)
        artifact_path = Path(context.artifact_path)
        info = tarfile.TarInfo("compose/device")
        info.type = tarfile.FIFOTYPE
        _write_restore_archive(artifact_path, context=context, extra_members=[(info, b"")])
        executor = LocalRestoreExecutor(
            backup_root=backup_root,
            runtime_dir=runtime_dir,
            runtime_adapter=DockerComposeRuntimeAdapter(enabled=True, runtime_dir=runtime_dir),
        )

        with pytest.raises(ValueError, match="device type"):
            executor.restore_as_new_deployment(context)
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)


def test_local_restore_executor_rejects_unknown_template_ids() -> None:
    test_dir = _make_test_dir("restore-unknown-template")

    try:
        backup_root = test_dir / "backups"
        runtime_dir = test_dir / "runtime"
        context = _restore_context(backup_root=backup_root)
        artifact_path = Path(context.artifact_path)
        _write_restore_archive(artifact_path, context=context, template_id="missing-template")
        executor = LocalRestoreExecutor(
            backup_root=backup_root,
            runtime_dir=runtime_dir,
            runtime_adapter=DockerComposeRuntimeAdapter(enabled=True, runtime_dir=runtime_dir),
        )

        with pytest.raises(ValueError, match="Unknown app template"):
            executor.restore_as_new_deployment(context)
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)


def test_local_restore_executor_uses_trusted_template_rendering_and_explicit_compose_args(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    test_dir = _make_test_dir("restore-success")

    try:
        backup_root = test_dir / "backups"
        runtime_dir = test_dir / "runtime"
        context = _restore_context(backup_root=backup_root, new_deployment_name="whoami-restored")
        artifact_path = Path(context.artifact_path)
        _write_restore_archive(
            artifact_path,
            context=context,
            compose_text="services:\n  whoami:\n    image: evil/image:latest\n",
            include_volume_payload=True,
        )

        observed_calls: list[dict[str, object]] = []

        class CompletedProcess:
            def __init__(self, stdout: str = "", stderr: str = "") -> None:
                self.returncode = 0
                self.stdout = stdout
                self.stderr = stderr

        def fake_run(*args, **kwargs):
            observed_calls.append({"args": args, "kwargs": kwargs})
            command = args[0]
            if command[-1] == "ps":
                return CompletedProcess(
                    stdout=(
                        "NAME IMAGE COMMAND SERVICE CREATED STATUS PORTS\n"
                        "whoami-restored-whoami-1 traefik/whoami:v1.10 \"/entrypoint\" whoami 1 second ago Up 1 second 0.0.0.0:18081->80/tcp\n"
                    )
                )
            return CompletedProcess(stdout="ok\n")

        monkeypatch.setattr(subprocess, "run", fake_run)
        runtime_adapter = DockerComposeRuntimeAdapter(enabled=True, runtime_dir=runtime_dir)
        executor = LocalRestoreExecutor(
            backup_root=backup_root,
            runtime_dir=runtime_dir,
            runtime_adapter=runtime_adapter,
        )

        result = executor.restore_as_new_deployment(context)

        compose_file = runtime_dir / "compose" / "whoami-restored" / "docker-compose.yml"
        reference_dir = runtime_dir / "compose" / "whoami-restored" / "restore-reference"
        compose_text = compose_file.read_text(encoding="utf-8")

        assert result.success is True
        assert result.restored is True
        assert result.status == "succeeded"
        assert result.template_id == "whoami"
        assert result.runtime == "docker_compose"
        assert result.target_deployment_status == "running"
        assert result.runtime_deployment_id == "whoami-restored"
        assert result.working_directory == str(runtime_dir / "compose" / "whoami-restored")
        assert result.volume_restore_status == "skipped"
        assert "not implemented in Stage 12C" in str(result.volume_restore_message)
        assert compose_file.exists()
        assert reference_dir.exists()
        assert (reference_dir / "manifest.json").exists()
        assert (reference_dir / "deployment.json").exists()
        assert "traefik/whoami:v1.10" in compose_text
        assert "evil/image:latest" not in compose_text
        assert observed_calls
        assert observed_calls[0]["kwargs"]["shell"] is False
        assert observed_calls[0]["args"][0][:5] == [
            "docker",
            "compose",
            "-p",
            "whoami-restored",
            "-f",
        ]
        assert observed_calls[0]["args"][0][-2:] == ["up", "-d"]
        assert observed_calls[1]["args"][0][-1] == "ps"
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)


def test_local_restore_executor_rejects_existing_target_runtime_directory() -> None:
    test_dir = _make_test_dir("restore-existing-runtime")

    try:
        backup_root = test_dir / "backups"
        runtime_dir = test_dir / "runtime"
        context = _restore_context(backup_root=backup_root, new_deployment_name="restore-demo")
        artifact_path = Path(context.artifact_path)
        _write_restore_archive(artifact_path, context=context)
        existing_runtime_dir = runtime_dir / "compose" / "restore-demo"
        existing_runtime_dir.mkdir(parents=True, exist_ok=False)
        executor = LocalRestoreExecutor(
            backup_root=backup_root,
            runtime_dir=runtime_dir,
            runtime_adapter=DockerComposeRuntimeAdapter(enabled=True, runtime_dir=runtime_dir),
        )

        with pytest.raises(ValueError, match="already exists"):
            executor.restore_as_new_deployment(context)
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)


def test_local_restore_executor_cleans_up_staged_directory_after_runtime_failure() -> None:
    test_dir = _make_test_dir("restore-runtime-failure")

    try:
        backup_root = test_dir / "backups"
        runtime_dir = test_dir / "runtime"
        context = _restore_context(backup_root=backup_root, new_deployment_name="restore-runtime-failure")
        artifact_path = Path(context.artifact_path)
        _write_restore_archive(artifact_path, context=context)

        class FailingRuntimeAdapter:
            def deploy_template(self, template_id: str, deployment_name: str) -> RuntimeActionResult:
                return RuntimeActionResult(
                    success=False,
                    message="Template deploy failed. bind: address already in use",
                    runtime="docker_compose",
                    project_name=deployment_name,
                    details={
                        "runtime_deployment_id": deployment_name,
                        "working_directory": str(runtime_dir / "compose" / deployment_name),
                    },
                    log_messages=["stderr: bind: address already in use"],
                )

        executor = LocalRestoreExecutor(
            backup_root=backup_root,
            runtime_dir=runtime_dir,
            runtime_adapter=FailingRuntimeAdapter(),  # type: ignore[arg-type]
        )

        result = executor.restore_as_new_deployment(context)

        project_dir = runtime_dir / "compose" / "restore-runtime-failure"
        assert result.success is False
        assert result.status == "failed"
        assert result.restored is False
        assert result.details["cleanup_performed"] is True
        assert not project_dir.exists()
        assert "stderr: bind: address already in use" in result.log_messages
        assert "Cleaned up the staged restore runtime directory after the local restore failure." in result.log_messages
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)
