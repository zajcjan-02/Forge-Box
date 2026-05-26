import platform
import socket
import subprocess
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

import psutil
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import sanitize_json_mapping
from app.models.node import Node
from app.models.node_host_info import NodeHostInfo
from app.services.agents import AGENT_STATUS_ONLINE, authenticate_agent
from app.services.local_node import LOCAL_NODE_RUNTIME, ensure_local_node

DOCKER_SERVER_VERSION_COMMAND = ["docker", "version", "--format", "{{.Server.Version}}"]
DOCKER_COMPOSE_VERSION_COMMAND = ["docker", "compose", "version", "--short"]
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
class RuntimeCapabilitiesSnapshot:
    runtime: str | None = None
    docker_available: bool | None = None
    docker_version: str | None = None
    compose_available: bool | None = None
    compose_version: str | None = None
    can_manage_forgebox_deployments: bool | None = None


@dataclass(slots=True)
class HostInfoData:
    host_display_name: str | None = None
    environment_hostname: str | None = None
    container_hostname: str | None = None
    os_name: str | None = None
    os_version: str | None = None
    kernel_version: str | None = None
    architecture: str | None = None
    machine: str | None = None
    cpu_model: str | None = None
    cpu_physical_cores: int | None = None
    cpu_logical_cores: int | None = None
    memory_total_bytes: int | None = None
    environment_type: str | None = None
    is_containerized: bool | None = None
    runtime: str | None = None
    docker_available: bool | None = None
    docker_version: str | None = None
    compose_available: bool | None = None
    compose_version: str | None = None
    can_manage_forgebox_deployments: bool | None = None
    metadata_json: dict[str, Any] = field(default_factory=dict)
    collected_at: datetime | None = field(default_factory=lambda: datetime.now(UTC))


def _run_command(args: list[str]) -> tuple[bool, str | None]:
    try:
        completed = subprocess.run(
            args,
            capture_output=True,
            text=True,
            timeout=10,
            shell=False,
            check=False,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False, None

    if completed.returncode != 0:
        return False, None

    output = completed.stdout.strip()
    return True, output or None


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


def collect_local_runtime_capabilities() -> RuntimeCapabilitiesSnapshot:
    docker_available, docker_version = _run_command(DOCKER_SERVER_VERSION_COMMAND)
    compose_available, compose_version = _run_command(DOCKER_COMPOSE_VERSION_COMMAND)
    return RuntimeCapabilitiesSnapshot(
        runtime=LOCAL_NODE_RUNTIME,
        docker_available=docker_available,
        docker_version=docker_version,
        compose_available=compose_available,
        compose_version=compose_version,
        can_manage_forgebox_deployments=False,
    )


def collect_local_host_info(settings: Settings) -> HostInfoData:
    now = datetime.now(UTC)
    environment_hostname = socket.gethostname() or platform.node() or None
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
    runtime_capabilities = collect_local_runtime_capabilities()

    metadata = {
        "platform": platform.platform() or None,
        "container_detection_evidence": container_evidence,
    }

    return HostInfoData(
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
        runtime=runtime_capabilities.runtime,
        docker_available=runtime_capabilities.docker_available,
        docker_version=runtime_capabilities.docker_version,
        compose_available=runtime_capabilities.compose_available,
        compose_version=runtime_capabilities.compose_version,
        can_manage_forgebox_deployments=runtime_capabilities.can_manage_forgebox_deployments,
        metadata_json=metadata,
        collected_at=now,
    )


def get_node_host_info(db: Session, node_id: UUID) -> NodeHostInfo | None:
    return db.scalar(select(NodeHostInfo).where(NodeHostInfo.node_id == node_id))


def upsert_node_host_info(db: Session, node_id: UUID, data: HostInfoData) -> NodeHostInfo:
    node = db.get(Node, node_id)
    if node is None:
        raise ValueError("Node not found.")

    collected_at = data.collected_at or datetime.now(UTC)
    host_info = get_node_host_info(db, node_id)
    if host_info is None:
        host_info = NodeHostInfo(node_id=node_id, collected_at=collected_at)
        db.add(host_info)

    host_info.host_display_name = data.host_display_name
    host_info.environment_hostname = data.environment_hostname
    host_info.container_hostname = data.container_hostname
    host_info.os_name = data.os_name
    host_info.os_version = data.os_version
    host_info.kernel_version = data.kernel_version
    host_info.architecture = data.architecture
    host_info.machine = data.machine
    host_info.cpu_model = data.cpu_model
    host_info.cpu_physical_cores = data.cpu_physical_cores
    host_info.cpu_logical_cores = data.cpu_logical_cores
    host_info.memory_total_bytes = data.memory_total_bytes
    host_info.environment_type = data.environment_type
    host_info.is_containerized = data.is_containerized
    host_info.runtime = data.runtime
    host_info.docker_available = data.docker_available
    host_info.docker_version = data.docker_version
    host_info.compose_available = data.compose_available
    host_info.compose_version = data.compose_version
    host_info.can_manage_forgebox_deployments = data.can_manage_forgebox_deployments
    host_info.metadata_json = sanitize_json_mapping(data.metadata_json)
    host_info.collected_at = collected_at

    db.commit()
    db.refresh(host_info)
    return host_info


def refresh_local_node_host_info(db: Session, settings: Settings) -> NodeHostInfo:
    node = ensure_local_node(db)
    return upsert_node_host_info(db, node.id, collect_local_host_info(settings))


def submit_agent_host_info(
    db: Session,
    *,
    agent_id: UUID,
    agent_token: str,
    data: HostInfoData,
) -> NodeHostInfo:
    agent = authenticate_agent(db, agent_id=agent_id, agent_token=agent_token)
    now = datetime.now(UTC)
    host_info = upsert_node_host_info(db, agent.node_id, data)
    agent.status = AGENT_STATUS_ONLINE
    agent.last_seen_at = now
    agent.node.status = AGENT_STATUS_ONLINE
    agent.node.last_seen_at = now
    db.commit()
    db.refresh(host_info)
    return host_info
