from pathlib import Path

import pytest

from forgebox_agent.config import AgentSettings


def test_config_loads_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FORGEBOX_API_URL", "http://api:8000")
    monkeypatch.setenv("FORGEBOX_JOIN_TOKEN", "fb_join_dev_stage2_change_me")
    monkeypatch.setenv("FORGEBOX_AGENT_NAME", "simulated-agent")
    monkeypatch.setenv("FORGEBOX_AGENT_VERSION", "0.1.0")
    monkeypatch.setenv("FORGEBOX_HEARTBEAT_INTERVAL_SECONDS", "15")
    monkeypatch.setenv("FORGEBOX_METRICS_INTERVAL_SECONDS", "20")
    monkeypatch.setenv("FORGEBOX_JOB_POLL_INTERVAL_SECONDS", "7")
    monkeypatch.setenv("FORGEBOX_AGENT_DISK_PATH", "/data")
    monkeypatch.setenv("FORGEBOX_AGENT_IDENTITY_PATH", "/tmp/identity.json")
    monkeypatch.setenv("FORGEBOX_ENABLE_DOCKER_COMPOSE_RUNTIME", "true")
    monkeypatch.setenv("FORGEBOX_AGENT_RUNTIME_DIR", "/tmp/runtime")
    monkeypatch.setenv("FORGEBOX_BACKUP_ROOT", "/tmp/backups")
    monkeypatch.setenv("FORGEBOX_BACKUP_COMPRESSION", "gzip")
    monkeypatch.setenv("FORGEBOX_HOST_DISPLAY_NAME", "simulated-agent-host")
    monkeypatch.setenv("FORGEBOX_ENVIRONMENT_TYPE", "container")
    monkeypatch.setenv("FORGEBOX_HOST_INFO_REFRESH_ON_STARTUP", "true")

    settings = AgentSettings()

    assert settings.forgebox_api_url == "http://api:8000"
    assert settings.forgebox_join_token == "fb_join_dev_stage2_change_me"
    assert settings.forgebox_agent_name == "simulated-agent"
    assert settings.forgebox_agent_version == "0.1.0"
    assert settings.forgebox_heartbeat_interval_seconds == 15
    assert settings.forgebox_metrics_interval_seconds == 20
    assert settings.forgebox_job_poll_interval_seconds == 7
    assert settings.forgebox_agent_disk_path == "/data"
    assert settings.forgebox_agent_identity_path == Path("/tmp/identity.json")
    assert settings.forgebox_enable_docker_compose_runtime is True
    assert settings.forgebox_agent_runtime_dir == Path("/tmp/runtime")
    assert settings.forgebox_backup_root == Path("/tmp/backups")
    assert settings.forgebox_backup_compression == "gzip"
    assert settings.forgebox_host_display_name == "simulated-agent-host"
    assert settings.forgebox_environment_type == "container"
    assert settings.forgebox_host_info_refresh_on_startup is True
