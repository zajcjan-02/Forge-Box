from dataclasses import dataclass
from pathlib import Path
from typing import Any
import subprocess

from forgebox_agent.runtime.base import RuntimeAdapter
from forgebox_agent.runtime.types import (
    DOCKER_COMPOSE_RUNTIME_DISABLED_MESSAGE,
    RUNTIME_NAME_DOCKER_COMPOSE,
    RuntimeActionResult,
    RuntimeCapabilities,
)
from forgebox_agent.templates import (
    get_template,
    render_compose_for_template,
    template_result_ports,
    validate_template_deployment_name,
    validate_template_runtime_parameter_values,
    validate_template_runtime_secret_values,
)

SMOKE_PROJECT_NAME = "forgebox-smoke-app"
SMOKE_SERVICE_NAME = "whoami"
SMOKE_IMAGE = "traefik/whoami:v1.10"
SMOKE_PORT_MAPPING = "18080:80"
SMOKE_URL = "http://localhost:18080"
COMMAND_TIMEOUT_SECONDS = 20
DOCKER_SERVER_VERSION_COMMAND = ["docker", "version", "--format", "{{.Server.Version}}"]
DOCKER_COMPOSE_VERSION_COMMAND = ["docker", "compose", "version", "--short"]
TEMPLATE_ENV_FILE_NAME = ".env"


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
        return self._compose_project_dir_for(SMOKE_PROJECT_NAME)

    @property
    def compose_file(self) -> Path:
        return self._compose_file_for(SMOKE_PROJECT_NAME)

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

        self._ensure_project_dir(SMOKE_PROJECT_NAME)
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

    def deploy_template(
        self,
        template_id: str,
        deployment_name: str,
        *,
        parameters: dict[str, Any] | None = None,
        secrets: dict[str, str] | None = None,
    ) -> RuntimeActionResult:
        if not self.enabled:
            return self._disabled_result()

        template = get_template(template_id)
        if template is None:
            return RuntimeActionResult(
                success=False,
                message="Unknown app template.",
                runtime=RUNTIME_NAME_DOCKER_COMPOSE,
            )

        try:
            validate_template_deployment_name(deployment_name)
        except ValueError as exc:
            return RuntimeActionResult(
                success=False,
                message=str(exc),
                runtime=RUNTIME_NAME_DOCKER_COMPOSE,
            )

        try:
            resolved_parameters = validate_template_runtime_parameter_values(template.parameters, parameters)
            resolved_secrets = validate_template_runtime_secret_values(template.secrets, secrets)
        except ValueError as exc:
            return RuntimeActionResult(
                success=False,
                message=str(exc),
                runtime=RUNTIME_NAME_DOCKER_COMPOSE,
            )

        compose_project_dir = self._ensure_project_dir(deployment_name)
        compose_file = self._compose_file_for(deployment_name)
        log_messages = [
            f"Using runtime directory {self.runtime_dir}",
            f"Rendering trusted template {template_id} to {compose_file}",
        ]

        env_values = self._build_template_env_values(resolved_parameters, resolved_secrets)
        env_file = None
        if env_values:
            env_file = self._write_template_env_file(compose_project_dir, env_values)
            log_messages.append(f"Writing environment file to {env_file}")
            if self._set_restrictive_permissions_best_effort(env_file):
                log_messages.append(f"Applied restrictive permissions to {env_file}")
            else:
                log_messages.append(f"Could not apply restrictive permissions to {env_file}")

        try:
            compose_text = render_compose_for_template(
                template_id,
                deployment_name,
                parameters=resolved_parameters,
                secrets=resolved_secrets,
                env_file_name=TEMPLATE_ENV_FILE_NAME if env_values else None,
            )
        except ValueError as exc:
            return RuntimeActionResult(
                success=False,
                message=str(exc),
                runtime=RUNTIME_NAME_DOCKER_COMPOSE,
            )

        compose_file.write_text(compose_text, encoding="utf-8")

        up_result = self._run(self._compose_command_for(deployment_name, compose_file, ["up", "-d"]))
        log_messages.extend(self._command_logs(up_result))
        if not up_result.succeeded:
            return self._failure_result(
                "Template deploy failed.",
                up_result,
                log_messages,
                project_name=deployment_name,
                compose_file=compose_file,
                working_directory=compose_project_dir,
            )

        ps_result = self._run(self._compose_command_for(deployment_name, compose_file, ["ps"]))
        log_messages.extend(self._command_logs(ps_result))
        if not ps_result.succeeded:
            return self._failure_result(
                "Template deploy succeeded, but compose ps failed.",
                ps_result,
                log_messages,
                project_name=deployment_name,
                compose_file=compose_file,
                working_directory=compose_project_dir,
            )

        return RuntimeActionResult(
            success=True,
            message=f"Template {template.name} deployed.",
            runtime=RUNTIME_NAME_DOCKER_COMPOSE,
            details={
                "template_id": template.id,
                "template_version": template.version,
                "deployment_name": deployment_name,
                "project_name": deployment_name,
                "service_name": template.service_name,
                "runtime_deployment_id": deployment_name,
                "working_directory": str(compose_project_dir),
                "compose_file": str(compose_file),
                "env_file": str(env_file) if env_file is not None else None,
                "status": "running",
                "ports": template_result_ports(template.id),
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

    def refresh_deployment(self, deployment_name: str, template_id: str | None = None) -> RuntimeActionResult:
        if not self.enabled:
            return self._disabled_result()

        resolved = self._resolve_deployment_target(deployment_name)
        if isinstance(resolved, RuntimeActionResult):
            return resolved
        compose_project_dir, compose_file = resolved

        if not compose_project_dir.exists() or not compose_file.exists():
            return RuntimeActionResult(
                success=True,
                message="Deployment is missing from the agent runtime directory.",
                runtime=RUNTIME_NAME_DOCKER_COMPOSE,
                deployment_name=deployment_name,
                project_name=deployment_name,
                status="missing",
                services=[],
                details={
                    "template_id": template_id,
                    "runtime_deployment_id": deployment_name,
                    "working_directory": str(compose_project_dir),
                    "compose_file": str(compose_file),
                },
                log_messages=[f"Compose file {compose_file} does not exist."],
            )

        ps_result = self._run(self._compose_command_for(deployment_name, compose_file, ["ps"]))
        log_messages = self._command_logs(ps_result)
        if not ps_result.succeeded:
            return self._failure_result(
                "Deployment refresh failed.",
                ps_result,
                log_messages,
                project_name=deployment_name,
                compose_file=compose_file,
                working_directory=compose_project_dir,
                deployment_name=deployment_name,
            )

        runtime_status, services = self._parse_compose_ps_output(deployment_name, ps_result.stdout)
        return RuntimeActionResult(
            success=True,
            message="Deployment status refreshed.",
            runtime=RUNTIME_NAME_DOCKER_COMPOSE,
            deployment_name=deployment_name,
            project_name=deployment_name,
            status=runtime_status,
            services=services,
            details={
                "template_id": template_id,
                "runtime_deployment_id": deployment_name,
                "working_directory": str(compose_project_dir),
                "compose_file": str(compose_file),
                "status": runtime_status,
            },
            log_messages=log_messages,
        )

    def start_deployment(self, deployment_name: str, template_id: str | None = None) -> RuntimeActionResult:
        return self._run_lifecycle_compose_command(
            deployment_name,
            template_id,
            action="start",
            success_message="Deployment started.",
            target_status="running",
        )

    def stop_deployment(self, deployment_name: str, template_id: str | None = None) -> RuntimeActionResult:
        return self._run_lifecycle_compose_command(
            deployment_name,
            template_id,
            action="stop",
            success_message="Deployment stopped.",
            target_status="stopped",
        )

    def restart_deployment(self, deployment_name: str, template_id: str | None = None) -> RuntimeActionResult:
        return self._run_lifecycle_compose_command(
            deployment_name,
            template_id,
            action="restart",
            success_message="Deployment restarted.",
            target_status="running",
        )

    def remove_deployment(self, deployment_name: str, template_id: str | None = None) -> RuntimeActionResult:
        return self._run_lifecycle_compose_command(
            deployment_name,
            template_id,
            action="down",
            success_message="Deployment removed.",
            target_status="removed",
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

    def _run_lifecycle_compose_command(
        self,
        deployment_name: str,
        template_id: str | None,
        *,
        action: str,
        success_message: str,
        target_status: str,
    ) -> RuntimeActionResult:
        if not self.enabled:
            return self._disabled_result()

        resolved = self._resolve_deployment_target(deployment_name)
        if isinstance(resolved, RuntimeActionResult):
            return resolved
        compose_project_dir, compose_file = resolved
        if not compose_project_dir.exists() or not compose_file.exists():
            return RuntimeActionResult(
                success=False,
                message=f"Compose file not found for deployment {action} operation.",
                runtime=RUNTIME_NAME_DOCKER_COMPOSE,
                deployment_name=deployment_name,
                project_name=deployment_name,
                details={
                    "template_id": template_id,
                    "runtime_deployment_id": deployment_name,
                    "working_directory": str(compose_project_dir),
                    "compose_file": str(compose_file),
                },
                log_messages=[f"Compose file {compose_file} does not exist."],
            )

        command_result = self._run(self._compose_command_for(deployment_name, compose_file, [action]))
        log_messages = self._command_logs(command_result)
        if not command_result.succeeded:
            return self._failure_result(
                f"Deployment {action} failed.",
                command_result,
                log_messages,
                project_name=deployment_name,
                compose_file=compose_file,
                working_directory=compose_project_dir,
                deployment_name=deployment_name,
                status=target_status,
            )

        return RuntimeActionResult(
            success=True,
            message=success_message,
            runtime=RUNTIME_NAME_DOCKER_COMPOSE,
            deployment_name=deployment_name,
            project_name=deployment_name,
            status=target_status,
            services=[],
            details={
                "template_id": template_id,
                "runtime_deployment_id": deployment_name,
                "working_directory": str(compose_project_dir),
                "compose_file": str(compose_file),
            },
            log_messages=log_messages,
        )

    def _run(self, args: list[str]) -> CommandResult:
        return self.command_runner(list(args), self.timeout_seconds)

    def _compose_command(self, args: list[str]) -> list[str]:
        return self._compose_command_for(SMOKE_PROJECT_NAME, self.compose_file, args)

    def _compose_command_for(self, project_name: str, compose_file: Path, args: list[str]) -> list[str]:
        return [
            "docker",
            "compose",
            "-p",
            project_name,
            "-f",
            str(compose_file),
            *args,
        ]

    def _compose_project_dir_for(self, project_name: str) -> Path:
        return self.runtime_dir / "compose" / project_name

    def _compose_file_for(self, project_name: str) -> Path:
        return self._compose_project_dir_for(project_name) / "docker-compose.yml"

    def _env_file_for(self, project_name: str) -> Path:
        return self._compose_project_dir_for(project_name) / TEMPLATE_ENV_FILE_NAME

    def _ensure_project_dir(self, project_name: str) -> Path:
        compose_project_dir = self._compose_project_dir_for(project_name)
        if not self._path_is_within_runtime_dir(compose_project_dir):
            raise RuntimeError("Resolved compose project directory escapes the runtime directory.")
        compose_project_dir.mkdir(parents=True, exist_ok=True)
        return compose_project_dir

    def _build_template_env_values(
        self,
        parameters: dict[str, Any],
        secrets: dict[str, str],
    ) -> dict[str, str]:
        env_values: dict[str, str] = {}
        for name, value in parameters.items():
            env_values[self._env_var_name(name)] = str(value)
        for name, value in secrets.items():
            env_values[self._env_var_name(name)] = value
        return env_values

    def _write_template_env_file(
        self,
        compose_project_dir: Path,
        env_values: dict[str, str],
    ) -> Path:
        env_file = compose_project_dir / TEMPLATE_ENV_FILE_NAME
        if not self._path_is_within_runtime_dir(env_file):
            raise RuntimeError("Resolved environment file path escapes the runtime directory.")
        env_file.write_text(self._render_env_file_contents(env_values), encoding="utf-8")
        return env_file

    @staticmethod
    def _render_env_file_contents(env_values: dict[str, str]) -> str:
        lines = [f"{key}={value}" for key, value in sorted(env_values.items())]
        return "\n".join(lines) + "\n"

    @staticmethod
    def _env_var_name(name: str) -> str:
        return name.upper()

    @staticmethod
    def _set_restrictive_permissions_best_effort(path: Path) -> bool:
        try:
            path.chmod(0o600)
        except OSError:
            return False
        return True

    def _resolve_deployment_target(self, deployment_name: str) -> tuple[Path, Path] | RuntimeActionResult:
        try:
            validate_template_deployment_name(deployment_name)
        except ValueError as exc:
            return RuntimeActionResult(
                success=False,
                message=str(exc),
                runtime=RUNTIME_NAME_DOCKER_COMPOSE,
            )

        compose_project_dir = self._compose_project_dir_for(deployment_name)
        compose_file = self._compose_file_for(deployment_name)
        if not self._path_is_within_runtime_dir(compose_project_dir) or not self._path_is_within_runtime_dir(compose_file):
            return RuntimeActionResult(
                success=False,
                message="Resolved compose project directory escapes the runtime directory.",
                runtime=RUNTIME_NAME_DOCKER_COMPOSE,
                deployment_name=deployment_name,
                project_name=deployment_name,
                details={
                    "runtime_deployment_id": deployment_name,
                    "working_directory": str(compose_project_dir),
                    "compose_file": str(compose_file),
                },
            )
        return compose_project_dir, compose_file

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
        *,
        project_name: str = SMOKE_PROJECT_NAME,
        compose_file: Path | None = None,
        working_directory: Path | None = None,
        deployment_name: str | None = None,
        status: str | None = None,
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
            deployment_name=deployment_name,
            project_name=project_name,
            status=status,
            details={
                "project_name": project_name,
                "working_directory": str(working_directory or self.compose_project_dir),
                "compose_file": str(compose_file or self.compose_file),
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

    @staticmethod
    def _parse_compose_ps_output(project_name: str, output: str) -> tuple[str, list[dict[str, str]]]:
        lines = [line.strip() for line in output.splitlines() if line.strip()]
        if lines and lines[0].lower().startswith("name"):
            lines = lines[1:]
        if not lines:
            return "stopped", []

        services: list[dict[str, str]] = []
        states: list[str] = []
        for line in lines:
            container_name = line.split()[0]
            state = DockerComposeRuntimeAdapter._parse_service_state(line)
            services.append(
                {
                    "name": DockerComposeRuntimeAdapter._service_name_from_container_name(project_name, container_name),
                    "state": state,
                }
            )
            states.append(state)

        if any(state == "running" for state in states):
            return "running", services
        if services and all(state == "stopped" for state in states):
            return "stopped", services
        return "unknown", services

    @staticmethod
    def _parse_service_state(line: str) -> str:
        lowered = line.lower()
        if "running" in lowered or " up " in f" {lowered} ":
            return "running"
        if "exited" in lowered or "stopped" in lowered or "created" in lowered:
            return "stopped"
        return "unknown"

    @staticmethod
    def _service_name_from_container_name(project_name: str, container_name: str) -> str:
        prefix = f"{project_name}-"
        if not container_name.startswith(prefix):
            return container_name
        suffix = container_name[len(prefix) :]
        parts = suffix.rsplit("-", 1)
        if len(parts) == 2 and parts[1].isdigit():
            return parts[0]
        return suffix
