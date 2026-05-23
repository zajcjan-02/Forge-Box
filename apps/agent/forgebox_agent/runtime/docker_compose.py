from dataclasses import dataclass
from pathlib import Path
import subprocess

from forgebox_agent.runtime.base import RuntimeAdapter
from forgebox_agent.runtime.types import (
    DOCKER_COMPOSE_RUNTIME_DISABLED_MESSAGE,
    RUNTIME_NAME_DOCKER_COMPOSE,
    RuntimeActionResult,
    RuntimeCapabilities,
)

SMOKE_PROJECT_NAME = "forgebox-smoke-app"
SMOKE_SERVICE_NAME = "whoami"
SMOKE_IMAGE = "traefik/whoami:v1.10"
SMOKE_PORT_MAPPING = "18080:80"
SMOKE_URL = "http://localhost:18080"
COMMAND_TIMEOUT_SECONDS = 20
DOCKER_SERVER_VERSION_COMMAND = ["docker", "version", "--format", "{{.Server.Version}}"]
DOCKER_COMPOSE_VERSION_COMMAND = ["docker", "compose", "version", "--short"]


@dataclass
class CommandResult:
    args: list[str]
    return_code: int | None
    stdout: str
    stderr: str
    timed_out: bool = False
    command_not_found: bool = False

    @property
    def succeeded(self) -> bool:
        return not self.timed_out and not self.command_not_found and self.return_code == 0


def run_command(args: list[str], timeout_seconds: int) -> CommandResult:
    completed = None
    try:
        completed = subprocess.run(
            args,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            shell=False,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        return CommandResult(
            args=list(args),
            return_code=None,
            stdout=(exc.stdout or "").strip() if isinstance(exc.stdout, str) else "",
            stderr=(exc.stderr or "").strip() if isinstance(exc.stderr, str) else "",
            timed_out=True,
        )
    except FileNotFoundError as exc:
        return CommandResult(
            args=list(args),
            return_code=None,
            stdout="",
            stderr=str(exc),
            command_not_found=True,
        )

    return CommandResult(
        args=list(args),
        return_code=completed.returncode,
        stdout=completed.stdout.strip(),
        stderr=completed.stderr.strip(),
    )


class DockerComposeRuntimeAdapter(RuntimeAdapter):
    def __init__(
        self,
        *,
        enabled: bool,
        runtime_dir: Path,
        command_runner=run_command,
        timeout_seconds: int = COMMAND_TIMEOUT_SECONDS,
    ) -> None:
        self.enabled = enabled
        self.runtime_dir = runtime_dir
        self.command_runner = command_runner
        self.timeout_seconds = timeout_seconds

    @property
    def compose_project_dir(self) -> Path:
        return self.runtime_dir / "compose" / SMOKE_PROJECT_NAME

    @property
    def compose_file(self) -> Path:
        return self.compose_project_dir / "docker-compose.yml"

    @property
    def compose_file_contents(self) -> str:
        return (
            "services:\n"
            "  whoami:\n"
            f"    image: {SMOKE_IMAGE}\n"
            "    restart: unless-stopped\n"
            "    ports:\n"
            f'      - "{SMOKE_PORT_MAPPING}"\n'
            "    labels:\n"
            '      forgebox.managed: "true"\n'
            f'      forgebox.deployment: "{SMOKE_PROJECT_NAME}"\n'
        )

    def inspect_capabilities(self) -> RuntimeCapabilities:
        docker_result = self._run(DOCKER_SERVER_VERSION_COMMAND)
        compose_result = self._run(DOCKER_COMPOSE_VERSION_COMMAND)

        return RuntimeCapabilities(
            docker_available=docker_result.succeeded,
            docker_version=docker_result.stdout or None if docker_result.succeeded else None,
            compose_available=compose_result.succeeded,
            compose_version=compose_result.stdout or None if compose_result.succeeded else None,
            runtime=RUNTIME_NAME_DOCKER_COMPOSE,
            can_manage_forgebox_deployments=(
                self.enabled and docker_result.succeeded and compose_result.succeeded
            ),
        )

    def deploy_smoke_app(self) -> RuntimeActionResult:
        if not self.enabled:
            return self._disabled_result()

        self._ensure_project_dir()
        self.compose_file.write_text(self.compose_file_contents, encoding="utf-8")

        log_messages = [
            f"Using runtime directory {self.runtime_dir}",
            f"Writing hardcoded compose file to {self.compose_file}",
        ]
        up_result = self._run(self._compose_command(["up", "-d"]))
        log_messages.extend(self._command_logs(up_result))
        if not up_result.succeeded:
            return self._failure_result("Smoke app deploy failed.", up_result, log_messages)

        ps_result = self._run(self._compose_command(["ps"]))
        log_messages.extend(self._command_logs(ps_result))
        if not ps_result.succeeded:
            return self._failure_result("Smoke app deploy succeeded, but compose ps failed.", ps_result, log_messages)

        return RuntimeActionResult(
            success=True,
            message="Smoke app deployed.",
            runtime=RUNTIME_NAME_DOCKER_COMPOSE,
            details={
                "project_name": SMOKE_PROJECT_NAME,
                "service_name": SMOKE_SERVICE_NAME,
                "runtime_deployment_id": SMOKE_PROJECT_NAME,
                "working_directory": str(self.compose_project_dir),
                "compose_file": str(self.compose_file),
                "url": SMOKE_URL,
                "ps_output": ps_result.stdout,
            },
            log_messages=log_messages,
        )

    def list_deployments(self) -> RuntimeActionResult:
        if not self.enabled:
            return self._disabled_result()
        if not self.compose_file.exists():
            return RuntimeActionResult(
                success=True,
                message="No local ForgeBox smoke deployment found.",
                runtime=RUNTIME_NAME_DOCKER_COMPOSE,
                details={"project_name": SMOKE_PROJECT_NAME, "deployments": []},
                log_messages=[f"Compose file {self.compose_file} does not exist."],
            )

        ps_result = self._run(self._compose_command(["ps"]))
        log_messages = self._command_logs(ps_result)
        if not ps_result.succeeded:
            return self._failure_result("Smoke app list failed.", ps_result, log_messages)

        deployments = []
        ps_output = ps_result.stdout.strip()
        if ps_output:
            deployments.append(
                {
                    "project_name": SMOKE_PROJECT_NAME,
                    "service_name": SMOKE_SERVICE_NAME,
                    "working_directory": str(self.compose_project_dir),
                    "ps_output": ps_output,
                }
            )

        return RuntimeActionResult(
            success=True,
            message="Smoke deployment list collected.",
            runtime=RUNTIME_NAME_DOCKER_COMPOSE,
            details={"project_name": SMOKE_PROJECT_NAME, "deployments": deployments},
            log_messages=log_messages,
        )

    def stop_smoke_app(self) -> RuntimeActionResult:
        if not self.enabled:
            return self._disabled_result()
        if not self.compose_file.exists():
            return RuntimeActionResult(
                success=False,
                message="Smoke compose file not found for stop operation.",
                runtime=RUNTIME_NAME_DOCKER_COMPOSE,
                details={"compose_file": str(self.compose_file)},
                log_messages=[f"Compose file {self.compose_file} does not exist."],
            )

        stop_result = self._run(self._compose_command(["stop"]))
        log_messages = self._command_logs(stop_result)
        if not stop_result.succeeded:
            return self._failure_result("Smoke app stop failed.", stop_result, log_messages)

        return RuntimeActionResult(
            success=True,
            message="Smoke app stopped.",
            runtime=RUNTIME_NAME_DOCKER_COMPOSE,
            details={
                "project_name": SMOKE_PROJECT_NAME,
                "working_directory": str(self.compose_project_dir),
                "compose_file": str(self.compose_file),
            },
            log_messages=log_messages,
        )

    def remove_smoke_app(self) -> RuntimeActionResult:
        if not self.enabled:
            return self._disabled_result()
        if not self.compose_file.exists():
            return RuntimeActionResult(
                success=False,
                message="Smoke compose file not found for remove operation.",
                runtime=RUNTIME_NAME_DOCKER_COMPOSE,
                details={"compose_file": str(self.compose_file)},
                log_messages=[f"Compose file {self.compose_file} does not exist."],
            )

        down_result = self._run(self._compose_command(["down"]))
        log_messages = self._command_logs(down_result)
        if not down_result.succeeded:
            return self._failure_result("Smoke app remove failed.", down_result, log_messages)

        removed_working_directory = False
        if self._path_is_within_runtime_dir(self.compose_project_dir):
            for path in sorted(self.compose_project_dir.rglob("*"), reverse=True):
                if path.is_file():
                    path.unlink()
                elif path.is_dir():
                    path.rmdir()
            if self.compose_project_dir.exists():
                self.compose_project_dir.rmdir()
            removed_working_directory = True

        return RuntimeActionResult(
            success=True,
            message="Smoke app removed.",
            runtime=RUNTIME_NAME_DOCKER_COMPOSE,
            details={
                "project_name": SMOKE_PROJECT_NAME,
                "working_directory": str(self.compose_project_dir),
                "compose_file": str(self.compose_file),
                "removed_working_directory": removed_working_directory,
            },
            log_messages=log_messages,
        )

    def _run(self, args: list[str]) -> CommandResult:
        return self.command_runner(list(args), self.timeout_seconds)

    def _compose_command(self, args: list[str]) -> list[str]:
        return [
            "docker",
            "compose",
            "-p",
            SMOKE_PROJECT_NAME,
            "-f",
            str(self.compose_file),
            *args,
        ]

    def _ensure_project_dir(self) -> None:
        self.compose_project_dir.mkdir(parents=True, exist_ok=True)
        if not self._path_is_within_runtime_dir(self.compose_project_dir):
            raise RuntimeError("Resolved compose project directory escapes the runtime directory.")

    def _path_is_within_runtime_dir(self, path: Path) -> bool:
        runtime_root = self.runtime_dir.resolve()
        candidate = path.resolve(strict=False)
        try:
            candidate.relative_to(runtime_root)
        except ValueError:
            return False
        return True

    def _disabled_result(self) -> RuntimeActionResult:
        return RuntimeActionResult(
            success=False,
            message=DOCKER_COMPOSE_RUNTIME_DISABLED_MESSAGE,
            runtime=RUNTIME_NAME_DOCKER_COMPOSE,
            log_messages=[DOCKER_COMPOSE_RUNTIME_DISABLED_MESSAGE],
        )

    def _failure_result(
        self,
        message: str,
        command_result: CommandResult,
        log_messages: list[str],
    ) -> RuntimeActionResult:
        if command_result.timed_out:
            failure_detail = f"Command timed out after {self.timeout_seconds} seconds."
        elif command_result.command_not_found:
            failure_detail = "Docker CLI is not available."
        else:
            failure_detail = command_result.stderr or command_result.stdout or "Command failed."

        return RuntimeActionResult(
            success=False,
            message=f"{message} {failure_detail}".strip(),
            runtime=RUNTIME_NAME_DOCKER_COMPOSE,
            details={
                "project_name": SMOKE_PROJECT_NAME,
                "working_directory": str(self.compose_project_dir),
                "compose_file": str(self.compose_file),
                "return_code": command_result.return_code,
            },
            log_messages=log_messages,
        )

    @staticmethod
    def _command_logs(command_result: CommandResult) -> list[str]:
        command_text = " ".join(command_result.args)
        messages = [f"Ran command: {command_text}"]
        if command_result.stdout:
            messages.append(f"stdout: {command_result.stdout}")
        if command_result.stderr:
            messages.append(f"stderr: {command_result.stderr}")
        if command_result.timed_out:
            messages.append("Command timed out.")
        return messages
