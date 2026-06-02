import inspect
import shutil
from pathlib import Path
import subprocess
from uuid import uuid4

import pytest

import forgebox_agent.runtime.docker_compose as docker_compose_module
from forgebox_agent.runtime.docker_compose import (
    COMMAND_TIMEOUT_SECONDS,
    DOCKER_COMPOSE_VERSION_COMMAND,
    DOCKER_SERVER_VERSION_COMMAND,
    CommandResult,
    DockerComposeRuntimeAdapter,
)


def _make_test_dir(name: str) -> Path:
    test_dir = Path.cwd() / ".test-artifacts" / f"{name}-{uuid4()}"
    test_dir.mkdir(parents=True, exist_ok=False)
    return test_dir


def test_inspect_capabilities_reports_docker_and_compose_versions_when_available() -> None:
    def command_runner(args: list[str], timeout_seconds: int) -> CommandResult:
        assert timeout_seconds == COMMAND_TIMEOUT_SECONDS
        if args == DOCKER_SERVER_VERSION_COMMAND:
            return CommandResult(args=args, return_code=0, stdout="26.1.4", stderr="")
        if args == DOCKER_COMPOSE_VERSION_COMMAND:
            return CommandResult(args=args, return_code=0, stdout="2.29.1", stderr="")
        raise AssertionError(f"Unexpected command: {args}")

    test_dir = _make_test_dir("inspect-capabilities-available")

    try:
        adapter = DockerComposeRuntimeAdapter(
            enabled=True,
            runtime_dir=test_dir,
            command_runner=command_runner,
        )

        capabilities = adapter.inspect_capabilities()
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)

    assert capabilities.model_dump(mode="json") == {
        "docker_available": True,
        "docker_version": "26.1.4",
        "compose_available": True,
        "compose_version": "2.29.1",
        "runtime": "docker_compose",
        "can_manage_forgebox_deployments": True,
    }


def test_inspect_capabilities_handles_missing_docker_or_compose() -> None:
    def command_runner(args: list[str], timeout_seconds: int) -> CommandResult:
        if args == DOCKER_SERVER_VERSION_COMMAND:
            return CommandResult(args=args, return_code=None, stdout="", stderr="docker not found", command_not_found=True)
        if args == DOCKER_COMPOSE_VERSION_COMMAND:
            return CommandResult(args=args, return_code=1, stdout="", stderr="compose plugin missing")
        raise AssertionError(f"Unexpected command: {args}")

    test_dir = _make_test_dir("inspect-capabilities-missing")

    try:
        adapter = DockerComposeRuntimeAdapter(
            enabled=True,
            runtime_dir=test_dir,
            command_runner=command_runner,
        )

        capabilities = adapter.inspect_capabilities()
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)

    assert capabilities.docker_available is False
    assert capabilities.compose_available is False
    assert capabilities.can_manage_forgebox_deployments is False


def test_deploy_writes_hardcoded_compose_file_and_uses_fixed_command_args() -> None:
    calls: list[list[str]] = []

    def command_runner(args: list[str], timeout_seconds: int) -> CommandResult:
        calls.append(list(args))
        if args[-1] == "ps":
            return CommandResult(args=args, return_code=0, stdout="NAME IMAGE COMMAND SERVICE", stderr="")
        return CommandResult(args=args, return_code=0, stdout="", stderr="")

    test_dir = _make_test_dir("deploy-smoke-app")

    try:
        adapter = DockerComposeRuntimeAdapter(
            enabled=True,
            runtime_dir=test_dir,
            command_runner=command_runner,
        )

        result = adapter.deploy_smoke_app()

        compose_file = test_dir / "compose" / "forgebox-smoke-app" / "docker-compose.yml"
        compose_text = compose_file.read_text(encoding="utf-8")
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)

    assert result.success is True
    assert compose_text == adapter.compose_file_contents
    assert "traefik/whoami:v1.10" in compose_text
    assert '"18080:80"' in compose_text
    assert calls == [
        [
            "docker",
            "compose",
            "-p",
            "forgebox-smoke-app",
            "-f",
            str(compose_file),
            "up",
            "-d",
        ],
        [
            "docker",
            "compose",
            "-p",
            "forgebox-smoke-app",
            "-f",
            str(compose_file),
            "ps",
        ],
    ]
    assert result.details["project_name"] == "forgebox-smoke-app"
    assert result.details["service_name"] == "whoami"
    assert result.details["url"] == "http://localhost:18080"


def test_deploy_template_writes_compose_under_runtime_dir_and_uses_allowlisted_args() -> None:
    calls: list[list[str]] = []

    def command_runner(args: list[str], timeout_seconds: int) -> CommandResult:
        calls.append(list(args))
        if args[-1] == "ps":
            return CommandResult(args=args, return_code=0, stdout="NAME IMAGE COMMAND SERVICE", stderr="")
        return CommandResult(args=args, return_code=0, stdout="", stderr="")

    test_dir = _make_test_dir("deploy-template")

    try:
        adapter = DockerComposeRuntimeAdapter(
            enabled=True,
            runtime_dir=test_dir,
            command_runner=command_runner,
        )

        result = adapter.deploy_template("whoami", "whoami-demo")

        compose_file = test_dir / "compose" / "whoami-demo" / "docker-compose.yml"
        compose_text = compose_file.read_text(encoding="utf-8")
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)

    assert result.success is True
    assert "traefik/whoami:v1.10" in compose_text
    assert '"18081:80"' in compose_text
    assert calls == [
        [
            "docker",
            "compose",
            "-p",
            "whoami-demo",
            "-f",
            str(compose_file),
            "up",
            "-d",
        ],
        [
            "docker",
            "compose",
            "-p",
            "whoami-demo",
            "-f",
            str(compose_file),
            "ps",
        ],
    ]
    assert result.details["template_id"] == "whoami"
    assert result.details["deployment_name"] == "whoami-demo"
    assert result.details["project_name"] == "whoami-demo"
    assert result.details["runtime_deployment_id"] == "whoami-demo"
    assert result.details["ports"] == [{"name": "http", "url": "http://localhost:18081"}]


def test_parameterized_template_deploy_writes_env_file_under_runtime_dir_and_attempts_restrictive_permissions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[list[str]] = []
    chmod_calls: list[tuple[Path, int]] = []
    original_chmod = Path.chmod

    def command_runner(args: list[str], timeout_seconds: int) -> CommandResult:
        calls.append(list(args))
        if args[-1] == "ps":
            return CommandResult(args=args, return_code=0, stdout="NAME IMAGE COMMAND SERVICE", stderr="")
        return CommandResult(args=args, return_code=0, stdout="", stderr="")

    def recording_chmod(path: Path, mode: int) -> None:
        chmod_calls.append((path, mode))
        return original_chmod(path, mode)

    monkeypatch.setattr(Path, "chmod", recording_chmod)
    test_dir = _make_test_dir("deploy-parameterized-template")

    try:
        adapter = DockerComposeRuntimeAdapter(
            enabled=True,
            runtime_dir=test_dir,
            command_runner=command_runner,
        )

        result = adapter.deploy_template(
            "whoami-parameterized",
            "whoami-parameterized-demo",
            parameters={"site_name": "ForgeBox Demo"},
            secrets={"admin_password": "stored-secret-value"},
        )

        compose_file = test_dir / "compose" / "whoami-parameterized-demo" / "docker-compose.yml"
        env_file = test_dir / "compose" / "whoami-parameterized-demo" / ".env"
        compose_text = compose_file.read_text(encoding="utf-8")
        env_text = env_file.read_text(encoding="utf-8")
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)

    assert result.success is True
    assert "env_file" in compose_text
    assert env_text == "ADMIN_PASSWORD=stored-secret-value\nSITE_NAME=ForgeBox Demo\n"
    assert calls == [
        [
            "docker",
            "compose",
            "-p",
            "whoami-parameterized-demo",
            "-f",
            str(compose_file),
            "up",
            "-d",
        ],
        [
            "docker",
            "compose",
            "-p",
            "whoami-parameterized-demo",
            "-f",
            str(compose_file),
            "ps",
        ],
    ]
    assert (env_file, 0o600) in chmod_calls
    assert result.details["env_file"] == str(env_file)


def test_stop_and_remove_use_expected_command_args_and_runtime_dir() -> None:
    calls: list[list[str]] = []

    def command_runner(args: list[str], timeout_seconds: int) -> CommandResult:
        calls.append(list(args))
        return CommandResult(args=args, return_code=0, stdout="", stderr="")

    test_dir = _make_test_dir("stop-remove-smoke-app")

    try:
        adapter = DockerComposeRuntimeAdapter(
            enabled=True,
            runtime_dir=test_dir,
            command_runner=command_runner,
        )
        adapter.compose_project_dir.mkdir(parents=True, exist_ok=True)
        adapter.compose_file.write_text(adapter.compose_file_contents, encoding="utf-8")

        stop_result = adapter.stop_smoke_app()
        remove_result = adapter.remove_smoke_app()
        compose_project_dir_exists = adapter.compose_project_dir.exists()
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)

    assert stop_result.success is True
    assert remove_result.success is True
    assert calls == [
        [
            "docker",
            "compose",
            "-p",
            "forgebox-smoke-app",
            "-f",
            str(adapter.compose_file),
            "stop",
        ],
        [
            "docker",
            "compose",
            "-p",
            "forgebox-smoke-app",
            "-f",
            str(adapter.compose_file),
            "down",
        ],
    ]
    assert compose_project_dir_exists is False


def test_lifecycle_methods_use_expected_command_args_and_preserve_runtime_dir() -> None:
    calls: list[list[str]] = []

    def command_runner(args: list[str], timeout_seconds: int) -> CommandResult:
        calls.append(list(args))
        return CommandResult(args=args, return_code=0, stdout="", stderr="")

    test_dir = _make_test_dir("lifecycle-methods")

    try:
        adapter = DockerComposeRuntimeAdapter(
            enabled=True,
            runtime_dir=test_dir,
            command_runner=command_runner,
        )
        compose_project_dir = test_dir / "compose" / "whoami-demo"
        compose_project_dir.mkdir(parents=True, exist_ok=True)
        compose_file = compose_project_dir / "docker-compose.yml"
        compose_file.write_text("services:\n  whoami:\n    image: traefik/whoami:v1.10\n", encoding="utf-8")

        start_result = adapter.start_deployment("whoami-demo", "whoami")
        stop_result = adapter.stop_deployment("whoami-demo", "whoami")
        restart_result = adapter.restart_deployment("whoami-demo", "whoami")
        remove_result = adapter.remove_deployment("whoami-demo", "whoami")
        compose_project_dir_exists = compose_project_dir.exists()
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)

    assert start_result.success is True
    assert stop_result.success is True
    assert restart_result.success is True
    assert remove_result.success is True
    assert remove_result.status == "removed"
    assert calls == [
        ["docker", "compose", "-p", "whoami-demo", "-f", str(compose_file), "start"],
        ["docker", "compose", "-p", "whoami-demo", "-f", str(compose_file), "stop"],
        ["docker", "compose", "-p", "whoami-demo", "-f", str(compose_file), "restart"],
        ["docker", "compose", "-p", "whoami-demo", "-f", str(compose_file), "down"],
    ]
    assert compose_project_dir_exists is True


@pytest.mark.parametrize(
    ("stdout", "expected_status", "expected_services"),
    [
        (
            "NAME IMAGE COMMAND SERVICE CREATED STATUS PORTS\nwhoami-demo-whoami-1 traefik/whoami:v1.10 \"/entrypoint\" whoami 1 minute ago Up 10 seconds 0.0.0.0:18081->80/tcp",
            "running",
            [{"name": "whoami", "state": "running"}],
        ),
        (
            "NAME IMAGE COMMAND SERVICE CREATED STATUS PORTS\nwhoami-demo-whoami-1 traefik/whoami:v1.10 \"/entrypoint\" whoami 1 minute ago Exited (0) 2 seconds ago",
            "stopped",
            [{"name": "whoami", "state": "stopped"}],
        ),
    ],
)
def test_refresh_deployment_parses_runtime_state_conservatively(
    stdout: str,
    expected_status: str,
    expected_services: list[dict[str, str]],
) -> None:
    def command_runner(args: list[str], timeout_seconds: int) -> CommandResult:
        return CommandResult(args=args, return_code=0, stdout=stdout, stderr="")

    test_dir = _make_test_dir("refresh-deployment")

    try:
        adapter = DockerComposeRuntimeAdapter(
            enabled=True,
            runtime_dir=test_dir,
            command_runner=command_runner,
        )
        compose_project_dir = test_dir / "compose" / "whoami-demo"
        compose_project_dir.mkdir(parents=True, exist_ok=True)
        compose_file = compose_project_dir / "docker-compose.yml"
        compose_file.write_text("services:\n  whoami:\n    image: traefik/whoami:v1.10\n", encoding="utf-8")

        result = adapter.refresh_deployment("whoami-demo", "whoami")
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)

    assert result.success is True
    assert result.status == expected_status
    assert result.services == expected_services
    assert result.project_name == "whoami-demo"
    assert result.details["compose_file"] == str(compose_file)


def test_refresh_deployment_reports_missing_runtime_directory_safely() -> None:
    test_dir = _make_test_dir("refresh-deployment-missing")

    try:
        adapter = DockerComposeRuntimeAdapter(
            enabled=True,
            runtime_dir=test_dir,
            command_runner=lambda args, timeout_seconds: CommandResult(args=args, return_code=0, stdout="", stderr=""),
        )

        result = adapter.refresh_deployment("whoami-demo", "whoami")
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)

    assert result.success is True
    assert result.status == "missing"
    assert result.services == []


@pytest.mark.parametrize(
    ("method_name", "args"),
    [
        ("deploy_smoke_app", []),
        ("list_deployments", []),
        ("refresh_deployment", ["whoami-demo"]),
        ("start_deployment", ["whoami-demo"]),
        ("stop_deployment", ["whoami-demo"]),
        ("restart_deployment", ["whoami-demo"]),
        ("remove_deployment", ["whoami-demo"]),
        ("stop_smoke_app", []),
        ("remove_smoke_app", []),
    ],
)
def test_runtime_disabled_fails_safely_without_running_commands(method_name: str, args: list[str]) -> None:
    calls: list[list[str]] = []

    def command_runner(args: list[str], timeout_seconds: int) -> CommandResult:
        calls.append(list(args))
        return CommandResult(args=args, return_code=0, stdout="", stderr="")

    test_dir = _make_test_dir(f"runtime-disabled-{method_name}")

    try:
        adapter = DockerComposeRuntimeAdapter(
            enabled=False,
            runtime_dir=test_dir,
            command_runner=command_runner,
        )

        result = getattr(adapter, method_name)(*args)
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)

    assert result.success is False
    assert "Docker Compose runtime is disabled" in result.message
    assert calls == []


def test_runtime_list_returns_empty_when_no_compose_file_exists() -> None:
    test_dir = _make_test_dir("list-deployments-empty")

    try:
        adapter = DockerComposeRuntimeAdapter(
            enabled=True,
            runtime_dir=test_dir,
            command_runner=lambda args, timeout_seconds: CommandResult(args=args, return_code=0, stdout="", stderr=""),
        )

        result = adapter.list_deployments()
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)

    assert result.success is True
    assert result.details == {"project_name": "forgebox-smoke-app", "deployments": []}


def test_command_failure_and_timeout_are_handled_safely() -> None:
    timeout_dir = _make_test_dir("command-timeout")
    failure_dir = _make_test_dir("command-failure")

    try:
        timeout_adapter = DockerComposeRuntimeAdapter(
            enabled=True,
            runtime_dir=timeout_dir,
            command_runner=lambda args, timeout_seconds: CommandResult(
                args=args,
                return_code=None,
                stdout="",
                stderr="",
                timed_out=True,
            ),
        )
        failure_adapter = DockerComposeRuntimeAdapter(
            enabled=True,
            runtime_dir=failure_dir,
            command_runner=lambda args, timeout_seconds: CommandResult(
                args=args,
                return_code=1,
                stdout="",
                stderr="bind: address already in use",
            ),
        )

        timeout_result = timeout_adapter.deploy_smoke_app()
        failure_result = failure_adapter.deploy_smoke_app()
    finally:
        shutil.rmtree(timeout_dir, ignore_errors=True)
        shutil.rmtree(failure_dir, ignore_errors=True)

    assert timeout_result.success is False
    assert "timed out" in timeout_result.message
    assert failure_result.success is False
    assert "address already in use" in failure_result.message


def test_deploy_template_rejects_unknown_template_and_invalid_name() -> None:
    test_dir = _make_test_dir("deploy-template-rejections")

    try:
        adapter = DockerComposeRuntimeAdapter(
            enabled=True,
            runtime_dir=test_dir,
            command_runner=lambda args, timeout_seconds: CommandResult(
                args=args,
                return_code=0,
                stdout="",
                stderr="",
            ),
        )

        unknown_result = adapter.deploy_template("missing-template", "whoami-demo")
        invalid_name_result = adapter.deploy_template("whoami", "../bad")
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)

    assert unknown_result.success is False
    assert unknown_result.message == "Unknown app template."
    assert invalid_name_result.success is False
    assert "deployment_name must match" in invalid_name_result.message


def test_parameterized_template_deploy_rejects_unknown_inputs_and_unsafe_secret_values() -> None:
    test_dir = _make_test_dir("deploy-parameterized-template-rejections")

    try:
        adapter = DockerComposeRuntimeAdapter(
            enabled=True,
            runtime_dir=test_dir,
            command_runner=lambda args, timeout_seconds: CommandResult(
                args=args,
                return_code=0,
                stdout="",
                stderr="",
            ),
        )

        unknown_parameter_result = adapter.deploy_template(
            "whoami-parameterized",
            "whoami-demo",
            parameters={"unknown_flag": "bad"},
            secrets={"admin_password": "stored-secret-value"},
        )
        unsafe_secret_result = adapter.deploy_template(
            "whoami-parameterized",
            "whoami-demo",
            parameters={"site_name": "ForgeBox Demo"},
            secrets={"admin_password": "line1\nline2"},
        )
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)

    assert unknown_parameter_result.success is False
    assert "unknown_flag" in unknown_parameter_result.message
    assert unsafe_secret_result.success is False
    assert "unsafe control characters" in unsafe_secret_result.message


@pytest.mark.parametrize(
    "method_name",
    [
        "refresh_deployment",
        "start_deployment",
        "stop_deployment",
        "restart_deployment",
        "remove_deployment",
    ],
)
def test_lifecycle_methods_reject_unsafe_deployment_names(method_name: str) -> None:
    test_dir = _make_test_dir("lifecycle-invalid-name")

    try:
        adapter = DockerComposeRuntimeAdapter(
            enabled=True,
            runtime_dir=test_dir,
            command_runner=lambda args, timeout_seconds: CommandResult(args=args, return_code=0, stdout="", stderr=""),
        )

        result = getattr(adapter, method_name)("../bad")
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)

    assert result.success is False
    assert "deployment_name must match" in result.message


def test_lifecycle_methods_reject_paths_that_escape_runtime_root() -> None:
    test_dir = _make_test_dir("lifecycle-runtime-escape")

    try:
        adapter = DockerComposeRuntimeAdapter(
            enabled=True,
            runtime_dir=test_dir,
            command_runner=lambda args, timeout_seconds: CommandResult(args=args, return_code=0, stdout="", stderr=""),
        )
        adapter._compose_project_dir_for = lambda project_name: test_dir.parent / "escape"  # type: ignore[method-assign]
        adapter._compose_file_for = lambda project_name: (test_dir.parent / "escape" / "docker-compose.yml")  # type: ignore[method-assign]

        result = adapter.refresh_deployment("whoami-demo")
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)

    assert result.success is False
    assert result.message == "Resolved compose project directory escapes the runtime directory."


def test_run_command_uses_list_args_shell_false_and_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    observed: dict[str, object] = {}

    def fake_run(*call_args, **kwargs):
        observed["args"] = call_args[0]
        observed["capture_output"] = kwargs["capture_output"]
        observed["text"] = kwargs["text"]
        observed["timeout"] = kwargs["timeout"]
        observed["shell"] = kwargs["shell"]
        observed["check"] = kwargs["check"]

        class Completed:
            returncode = 0
            stdout = "ok"
            stderr = ""

        return Completed()

    monkeypatch.setattr(subprocess, "run", fake_run)

    result = docker_compose_module.run_command(["docker", "compose", "ps"], timeout_seconds=9)

    assert result.succeeded is True
    assert observed == {
        "args": ["docker", "compose", "ps"],
        "capture_output": True,
        "text": True,
        "timeout": 9,
        "shell": False,
        "check": False,
    }


def test_runtime_source_contains_no_shell_true() -> None:
    source = inspect.getsource(docker_compose_module)

    assert "shell=True" not in source
