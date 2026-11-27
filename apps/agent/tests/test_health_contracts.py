import subprocess
from pathlib import Path

import pytest
from pydantic import ValidationError

from forgebox_agent.health import (
    AgentHealthCheckRequest,
    DeploymentHealthCheckRequest,
    FAKE_AGENT_HEALTH_SUMMARY,
    FAKE_DEPLOYMENT_HEALTH_SUMMARY,
    FAKE_HEALTH_CHECKED_AT,
    FakeHealthProbeRunner,
    LocalHealthProbeRunner,
)
from forgebox_agent.runtime import RuntimeActionResult, RuntimeCapabilities


def test_fake_health_runner_returns_deterministic_snapshots() -> None:
    agent_request = AgentHealthCheckRequest.model_validate(
        {
            "agent_id": "agent-1",
            "agent_version": "0.1.0",
            "uptime_seconds": 42,
            "heartbeat_age_seconds": 3,
        }
    )
    request = DeploymentHealthCheckRequest.model_validate(
        {
            "deployment_id": "deployment-1",
            "deployment_name": "whoami-demo",
            "runtime_deployment_id": "whoami-demo",
            "template_id": "whoami",
            "target_type": "deployment",
            "probe_definition": {"deployment_id": "deployment-1"},
        }
    )
    runner = FakeHealthProbeRunner()

    agent_snapshot = runner.collect_agent_health(agent_request)
    deployment_snapshot = runner.check_deployment_health(request)

    assert agent_snapshot.checked_at == FAKE_HEALTH_CHECKED_AT
    assert agent_snapshot.summary == FAKE_AGENT_HEALTH_SUMMARY
    assert agent_snapshot.status == "unknown"
    assert agent_snapshot.target_id == "agent-1"
    assert agent_snapshot.details["probe_executed"] is False
    assert agent_snapshot.details["docker_accessed"] is False
    assert agent_snapshot.details["subprocess_spawned"] is False
    assert agent_snapshot.details["agent_version"] == "0.1.0"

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

    agent_request = AgentHealthCheckRequest.model_validate(
        {
            "agent_id": "agent-1",
            "agent_version": "0.1.0",
        }
    )
    request = DeploymentHealthCheckRequest.model_validate(
        {
            "deployment_id": "deployment-1",
            "deployment_name": "whoami-demo",
            "runtime_deployment_id": "whoami-demo",
            "target_type": "deployment",
            "probe_definition": {"deployment_id": "deployment-1"},
        }
    )
    runner = FakeHealthProbeRunner()

    agent_snapshot = runner.collect_agent_health(agent_request)
    deployment_snapshot = runner.check_deployment_health(request)

    assert agent_snapshot.details["docker_accessed"] is False
    assert agent_snapshot.details["subprocess_spawned"] is False
    assert deployment_snapshot.details["docker_accessed"] is False
    assert deployment_snapshot.details["subprocess_spawned"] is False


def test_local_health_runner_reports_docker_unavailable_as_degraded() -> None:
    class StubRuntimeAdapter:
        def inspect_capabilities(self):
            return RuntimeCapabilities(
                docker_available=False,
                docker_version=None,
                compose_available=False,
                compose_version=None,
                runtime="docker_compose",
                can_manage_forgebox_deployments=False,
            )

    runner = LocalHealthProbeRunner(runtime_adapter=StubRuntimeAdapter())
    snapshot = runner.collect_agent_health(
        AgentHealthCheckRequest(
            agent_id="agent-1",
            agent_version="0.1.0",
            uptime_seconds=100,
            heartbeat_age_seconds=5,
        )
    )

    assert snapshot.target_id == "agent-1"
    assert snapshot.status == "degraded"
    assert snapshot.details["docker_available"] is False
    assert snapshot.details["compose_available"] is False
    assert "agent_token" not in snapshot.details


def test_local_health_runner_collects_managed_deployment_status() -> None:
    class StubRuntimeAdapter:
        def inspect_capabilities(self):
            raise AssertionError("inspect_capabilities should not be called for deployment health")

        def refresh_deployment(self, deployment_name: str, template_id: str | None = None):
            assert deployment_name == "whoami-runtime"
            assert template_id == "whoami"
            return RuntimeActionResult(
                success=True,
                message="Deployment status refreshed.",
                runtime="docker_compose",
                deployment_name="whoami-demo",
                project_name="whoami-runtime",
                status="running",
                services=[{"name": "web", "state": "running"}],
                details={"runtime_deployment_id": "whoami-runtime"},
            )

    runner = LocalHealthProbeRunner(runtime_adapter=StubRuntimeAdapter())
    snapshot = runner.check_deployment_health(
        DeploymentHealthCheckRequest(
            deployment_id="deployment-1",
            deployment_name="whoami-demo",
            runtime_deployment_id="whoami-runtime",
            template_id="whoami",
            target_type="deployment",
            probe_definition={},
        )
    )

    assert snapshot.target_id == "deployment-1"
    assert snapshot.status == "healthy"
    assert snapshot.details["runtime_status"] == "running"


def test_local_health_runner_handles_deployment_removed_mid_check() -> None:
    class StubRuntimeAdapter:
        def inspect_capabilities(self):
            raise AssertionError("inspect_capabilities should not be called for deployment health")

        def refresh_deployment(self, deployment_name: str, template_id: str | None = None):
            assert deployment_name == "whoami-runtime"
            assert template_id == "whoami"
            return RuntimeActionResult(
                success=True,
                message="Deployment removed.",
                runtime="docker_compose",
                deployment_name="whoami-demo",
                project_name="whoami-runtime",
                status="removed",
                services=[],
                details={"runtime_deployment_id": "whoami-runtime"},
            )

    runner = LocalHealthProbeRunner(runtime_adapter=StubRuntimeAdapter())
    snapshot = runner.check_deployment_health(
        DeploymentHealthCheckRequest(
            deployment_id="deployment-1",
            deployment_name="whoami-demo",
            runtime_deployment_id="whoami-runtime",
            template_id="whoami",
            target_type="deployment",
            probe_definition={},
        )
    )

    assert snapshot.target_id == "deployment-1"
    assert snapshot.status == "unhealthy"
    assert snapshot.details["runtime_status"] == "removed"
    assert "removed" in snapshot.summary.lower()


def test_health_runtime_paths_do_not_use_shell_true() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    checked_files = [
        repo_root / "forgebox_agent" / "health" / "base.py",
        repo_root / "forgebox_agent" / "health" / "fake.py",
        repo_root / "forgebox_agent" / "health" / "runtime.py",
        repo_root / "forgebox_agent" / "health" / "types.py",
        repo_root / "forgebox_agent" / "main.py",
        repo_root / "forgebox_agent" / "runtime" / "docker_compose.py",
    ]

    for path in checked_files:
        assert "shell=True" not in path.read_text(encoding="utf-8"), path
