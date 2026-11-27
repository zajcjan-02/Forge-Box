from types import SimpleNamespace

import pytest

from forgebox_agent.config import AgentSettings
from forgebox_agent.host_info import collect_host_info
from forgebox_agent.runtime.types import RuntimeCapabilities


def _build_settings() -> AgentSettings:
    return AgentSettings(
        forgebox_api_url="http://api:8000",
        forgebox_join_token="fb_join_dev_stage2_change_me",
        forgebox_agent_name="simulated-agent",
        forgebox_agent_version="0.1.0",
        forgebox_host_display_name="simulated-agent-host",
        forgebox_environment_type="container",
    )


def test_collect_host_info_returns_required_fields(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("forgebox_agent.host_info.socket.gethostname", lambda: "agent-container")
    monkeypatch.setattr("forgebox_agent.host_info.detect_containerization", lambda: (True, ".dockerenv"))
    monkeypatch.setattr("forgebox_agent.host_info._read_os_release_name", lambda: "Debian GNU/Linux 12")
    monkeypatch.setattr("forgebox_agent.host_info._get_cpu_model", lambda: "Test CPU")
    monkeypatch.setattr("forgebox_agent.host_info.psutil.cpu_count", lambda logical=True: 8 if logical else 4)
    monkeypatch.setattr(
        "forgebox_agent.host_info.psutil.virtual_memory",
        lambda: SimpleNamespace(total=16_000),
    )

    host_info = collect_host_info(
        _build_settings(),
        RuntimeCapabilities(
            docker_available=True,
            docker_version="28.0.0",
            compose_available=True,
            compose_version="2.0.0",
            runtime="docker_compose",
            can_manage_forgebox_deployments=True,
        ),
    )

    assert host_info.host_display_name == "simulated-agent-host"
    assert host_info.environment_hostname == "agent-container"
    assert host_info.container_hostname == "agent-container"
    assert host_info.environment_type == "container"
    assert host_info.is_containerized is True
    assert host_info.cpu_model == "Test CPU"
    assert host_info.cpu_physical_cores == 4
    assert host_info.cpu_logical_cores == 8
    assert host_info.memory_total_bytes == 16_000
    assert host_info.runtime == "docker_compose"
    assert host_info.docker_available is True
    assert host_info.compose_available is True
    assert host_info.can_manage_forgebox_deployments is True


def test_collect_host_info_respects_environment_type_override(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _build_settings()
    settings.forgebox_environment_type = "bare_metal"
    monkeypatch.setattr("forgebox_agent.host_info.socket.gethostname", lambda: "agent-host")
    monkeypatch.setattr("forgebox_agent.host_info.detect_containerization", lambda: (True, ".dockerenv"))
    monkeypatch.setattr("forgebox_agent.host_info._read_os_release_name", lambda: "Debian GNU/Linux 12")
    monkeypatch.setattr("forgebox_agent.host_info._get_cpu_model", lambda: "Test CPU")
    monkeypatch.setattr("forgebox_agent.host_info.psutil.cpu_count", lambda logical=True: 8 if logical else 4)
    monkeypatch.setattr(
        "forgebox_agent.host_info.psutil.virtual_memory",
        lambda: SimpleNamespace(total=16_000),
    )

    host_info = collect_host_info(settings, None)

    assert host_info.environment_type == "bare_metal"
    assert host_info.is_containerized is False
    assert host_info.container_hostname is None
    assert host_info.docker_available is False
    assert host_info.compose_available is False


def test_collect_host_info_falls_back_safely_without_detection(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _build_settings()
    settings.forgebox_environment_type = None
    monkeypatch.setattr("forgebox_agent.host_info.socket.gethostname", lambda: "agent-host")
    monkeypatch.setattr("forgebox_agent.host_info.detect_containerization", lambda: (False, None))
    monkeypatch.setattr("forgebox_agent.host_info._read_os_release_name", lambda: None)
    monkeypatch.setattr("forgebox_agent.host_info._get_cpu_model", lambda: None)
    monkeypatch.setattr("forgebox_agent.host_info.psutil.cpu_count", lambda logical=True: None)
    monkeypatch.setattr(
        "forgebox_agent.host_info.psutil.virtual_memory",
        lambda: SimpleNamespace(total=0),
    )

    host_info = collect_host_info(settings, None)

    assert host_info.environment_hostname == "agent-host"
    assert host_info.container_hostname is None
    assert host_info.environment_type == "unknown"
    assert host_info.is_containerized is False
    assert host_info.runtime == "unknown"
    assert host_info.docker_available is False
    assert host_info.compose_available is False
