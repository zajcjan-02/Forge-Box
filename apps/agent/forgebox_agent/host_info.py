import platform
import socket
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psutil

from forgebox_agent.config import AgentSettings
from forgebox_agent.runtime.types import RuntimeCapabilities

ENVIRONMENT_TYPE_CONTAINER = "container"
ENVIRONMENT_TYPE_VM = "vm"
ENVIRONMENT_TYPE_BARE_METAL = "bare_metal"
ENVIRONMENT_TYPE_UNKNOWN = "unknown"
KNOWN_ENVIRONMENT_TYPES = {
    ENVIRONMENT_TYPE_CONTAINER,
    ENVIRONMENT_TYPE_VM,
    ENVIRONMENT_TYPE_BARE_METAL,
    ENVIRONMENT_TYPE_UNKNOWN,
}


@dataclass(slots=True)
class AgentHostInfo:
    host_display_name: str | None
    environment_hostname: str | None
    container_hostname: str | None
    os_name: str | None
    os_version: str | None
    kernel_version: str | None
    architecture: str | None
    machine: str | None
    cpu_model: str | None
    cpu_physical_cores: int | None
    cpu_logical_cores: int | None
    memory_total_bytes: int | None
    environment_type: str | None
    is_containerized: bool | None
    runtime: str | None
    docker_available: bool | None
    docker_version: str | None
    compose_available: bool | None
    compose_version: str | None
    can_manage_forgebox_deployments: bool | None
    metadata: dict[str, Any] = field(default_factory=dict)
    collected_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def to_payload(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["collected_at"] = self.collected_at.isoformat()
        return payload


def _normalize_environment_type(value: str | None) -> str | None:
    if value is None:
        return None

    normalized = value.strip().lower()
    if not normalized:
        return None

    if normalized in KNOWN_ENVIRONMENT_TYPES:
        return normalized

    return ENVIRONMENT_TYPE_UNKNOWN


def _read_os_release_name() -> str | None:
    os_release_path = Path("/etc/os-release")
    if not os_release_path.exists():
        return None

    try:
        for line in os_release_path.read_text(encoding="utf-8").splitlines():
            if line.startswith("PRETTY_NAME="):
                return line.partition("=")[2].strip().strip('"') or None
    except OSError:
        return None

    return None


def _get_cpu_model() -> str | None:
    cpu_info_path = Path("/proc/cpuinfo")
    if cpu_info_path.exists():
        try:
            for line in cpu_info_path.read_text(encoding="utf-8", errors="ignore").splitlines():
                if line.lower().startswith("model name"):
                    _, _, value = line.partition(":")
                    cpu_model = value.strip()
                    if cpu_model:
                        return cpu_model
        except OSError:
            pass

    cpu_model = platform.processor().strip()
    return cpu_model or None


def detect_containerization() -> tuple[bool, str | None]:
    docker_env_path = Path("/.dockerenv")
    if docker_env_path.exists():
        return True, ".dockerenv"

    cgroup_path = Path("/proc/1/cgroup")
    if cgroup_path.exists():
        try:
            contents = cgroup_path.read_text(encoding="utf-8", errors="ignore").lower()
        except OSError:
            contents = ""

        if any(marker in contents for marker in ("docker", "containerd", "kubepods", "podman", "lxc")):
            return True, "/proc/1/cgroup"

    return False, None


def collect_host_info(
    settings: AgentSettings,
    runtime_capabilities: RuntimeCapabilities | None = None,
) -> AgentHostInfo:
    environment_hostname = socket.gethostname() or platform.node() or settings.forgebox_agent_name
    detected_containerized, container_evidence = detect_containerization()
    environment_type_override = _normalize_environment_type(settings.forgebox_environment_type)

    is_containerized = detected_containerized
    if environment_type_override == ENVIRONMENT_TYPE_CONTAINER:
        is_containerized = True
    elif environment_type_override in {ENVIRONMENT_TYPE_VM, ENVIRONMENT_TYPE_BARE_METAL}:
        is_containerized = False

    environment_type = environment_type_override or (
        ENVIRONMENT_TYPE_CONTAINER if is_containerized else ENVIRONMENT_TYPE_UNKNOWN
    )

    return AgentHostInfo(
        host_display_name=settings.forgebox_host_display_name,
        environment_hostname=environment_hostname,
        container_hostname=environment_hostname if is_containerized else None,
        os_name=platform.system() or None,
        os_version=_read_os_release_name() or platform.version() or None,
        kernel_version=platform.release() or None,
        architecture=platform.machine() or None,
        machine=platform.uname().machine or platform.machine() or None,
        cpu_model=_get_cpu_model(),
        cpu_physical_cores=psutil.cpu_count(logical=False),
        cpu_logical_cores=psutil.cpu_count(logical=True),
        memory_total_bytes=int(psutil.virtual_memory().total),
        environment_type=environment_type,
        is_containerized=is_containerized,
        runtime=runtime_capabilities.runtime if runtime_capabilities is not None else "unknown",
        docker_available=runtime_capabilities.docker_available if runtime_capabilities is not None else False,
        docker_version=runtime_capabilities.docker_version if runtime_capabilities is not None else None,
        compose_available=runtime_capabilities.compose_available if runtime_capabilities is not None else False,
        compose_version=runtime_capabilities.compose_version if runtime_capabilities is not None else None,
        can_manage_forgebox_deployments=(
            runtime_capabilities.can_manage_forgebox_deployments if runtime_capabilities is not None else False
        ),
        metadata={
            "platform": platform.platform() or None,
            "container_detection_evidence": container_evidence,
        },
    )
