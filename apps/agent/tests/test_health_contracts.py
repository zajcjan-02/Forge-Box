import subprocess

import pytest
from pydantic import ValidationError

from forgebox_agent.health import (
    DeploymentHealthCheckRequest,
    FAKE_AGENT_HEALTH_SUMMARY,
    FAKE_DEPLOYMENT_HEALTH_SUMMARY,
    FAKE_HEALTH_CHECKED_AT,
    FakeHealthProbeRunner,
)


def test_fake_health_runner_returns_deterministic_snapshots() -> None:
    request = DeploymentHealthCheckRequest.model_validate(
        {
            "deployment_id": "deployment-1",
            "deployment_name": "whoami-demo",
            "target_type": "deployment",
            "probe_definition": {"deployment_id": "deployment-1"},
        }
    )
    runner = FakeHealthProbeRunner()

    agent_snapshot = runner.collect_agent_health()
    deployment_snapshot = runner.check_deployment_health(request)

    assert agent_snapshot.checked_at == FAKE_HEALTH_CHECKED_AT
    assert agent_snapshot.summary == FAKE_AGENT_HEALTH_SUMMARY
    assert agent_snapshot.status == "unknown"
    assert agent_snapshot.details["probe_executed"] is False
    assert agent_snapshot.details["docker_accessed"] is False
    assert agent_snapshot.details["subprocess_spawned"] is False

    assert deployment_snapshot.checked_at == FAKE_HEALTH_CHECKED_AT
    assert deployment_snapshot.summary == FAKE_DEPLOYMENT_HEALTH_SUMMARY
    assert deployment_snapshot.target_id == "deployment-1"
    assert deployment_snapshot.details["probe_definition"] == {"deployment_id": "deployment-1"}


def test_agent_probe_safety_rejects_command_like_keys() -> None:
    with pytest.raises(ValidationError, match="command"):
        DeploymentHealthCheckRequest.model_validate(
            {
                "deployment_id": "deployment-1",
                "deployment_name": "whoami-demo",
                "target_type": "deployment",
                "probe_definition": {"command": "curl http://localhost/health"},
            }
        )


@pytest.mark.parametrize(
    "value",
    ["https://example.com/health", "10.0.0.15", "10.0.0.0/24"],
)
def test_agent_probe_safety_rejects_arbitrary_url_ip_and_cidr_values(value: str) -> None:
    with pytest.raises(ValidationError, match="URL|IP|CIDR"):
        DeploymentHealthCheckRequest.model_validate(
            {
                "deployment_id": "deployment-1",
                "deployment_name": "whoami-demo",
                "target_type": "deployment",
                "probe_definition": {"reference": value},
            }
        )


@pytest.mark.parametrize("blocked_key", ["agent_token", "api_key", "password"])
def test_agent_probe_safety_rejects_secret_like_keys(blocked_key: str) -> None:
    with pytest.raises(ValidationError, match=blocked_key):
        DeploymentHealthCheckRequest.model_validate(
            {
                "deployment_id": "deployment-1",
                "deployment_name": "whoami-demo",
                "target_type": "deployment",
                "probe_definition": {blocked_key: "forbidden"},
            }
        )


def test_fake_health_runner_does_not_call_docker_or_subprocess(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _raise(*args, **kwargs):
        raise AssertionError("subprocess should not be called by the fake health runner")

    monkeypatch.setattr(subprocess, "run", _raise)
    monkeypatch.setattr(subprocess, "Popen", _raise)

    request = DeploymentHealthCheckRequest.model_validate(
        {
            "deployment_id": "deployment-1",
            "deployment_name": "whoami-demo",
            "target_type": "deployment",
            "probe_definition": {"deployment_id": "deployment-1"},
        }
    )
    runner = FakeHealthProbeRunner()

    agent_snapshot = runner.collect_agent_health()
    deployment_snapshot = runner.check_deployment_health(request)

    assert agent_snapshot.details["docker_accessed"] is False
    assert agent_snapshot.details["subprocess_spawned"] is False
    assert deployment_snapshot.details["docker_accessed"] is False
    assert deployment_snapshot.details["subprocess_spawned"] is False
