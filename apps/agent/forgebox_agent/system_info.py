import platform
import socket
from dataclasses import dataclass


@dataclass(slots=True)
class AgentSystemInfo:
    hostname: str
    os_name: str | None
    os_version: str | None
    architecture: str | None


def get_system_info(agent_name: str) -> AgentSystemInfo:
    hostname = socket.gethostname() or platform.node() or agent_name
    return AgentSystemInfo(
        hostname=hostname,
        os_name=platform.system() or None,
        os_version=platform.release() or None,
        architecture=platform.machine() or None,
    )
