import shutil
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import httpx
import pytest

from forgebox_agent.config import AgentSettings
from forgebox_agent.health import HealthSnapshot, ManagedDeploymentHealthTarget
from forgebox_agent.host_info import AgentHostInfo
from forgebox_agent.identity import AgentIdentity, save_identity
from forgebox_agent.main import ForgeBoxAgentApp
from forgebox_agent.metrics import MetricSnapshot
from forgebox_agent.runtime import DockerComposeRuntimeAdapter
from forgebox_agent.system_info import AgentSystemInfo


def _make_test_dir(name: str) -> Path:
    test_dir = Path.cwd() / ".test-artifacts" / f"{name}-{uuid4()}"
    test_dir.mkdir(parents=True, exist_ok=False)
    return test_dir


def _build_settings(test_dir: Path) -> AgentSettings:
    return AgentSettings(
        forgebox_api_url="http://api:8000",
        forgebox_join_token="fb_join_dev_stage2_change_me",
        forgebox_agent_name="simulated-agent",
        forgebox_agent_version="0.1.0",
        forgebox_heartbeat_interval_seconds=15,
        forgebox_metrics_interval_seconds=15,
        forgebox_job_poll_interval_seconds=5,
        forgebox_agent_disk_path="/",
        forgebox_agent_identity_path=test_dir / "identity.json",
        forgebox_enable_docker_compose_runtime=False,
        forgebox_agent_runtime_dir=test_dir / "runtime",
        forgebox_backup_root=test_dir / "backups",
        forgebox_backup_compression="gzip",
        forgebox_host_display_name="simulated-agent-host",
        forgebox_environment_type="container",
        forgebox_host_info_refresh_on_startup=True,
    )


def _build_host_info() -> AgentHostInfo:
    return AgentHostInfo(
        host_display_name="simulated-agent-host",
        environment_hostname="agent-container",
        container_hostname="agent-container",
        os_name="Linux",
        os_version="Debian GNU/Linux 12",
        kernel_version="6.8.0",
        architecture="x86_64",
        machine="x86_64",
        cpu_model="Test CPU",
        cpu_physical_cores=4,
        cpu_logical_cores=8,
        memory_total_bytes=16_000,
        environment_type="container",
        is_containerized=True,
        runtime="docker_compose",
        docker_available=False,
        docker_version=None,
        compose_available=False,
        compose_version=None,
        can_manage_forgebox_deployments=False,
        metadata={},
        collected_at=datetime(2026, 5, 22, 20, 0, tzinfo=UTC),
    )


class _HealthClientMixin:
    def list_deployment_health_targets(self, identity: AgentIdentity):
        del identity
        return []

    def submit_health_snapshots(self, identity: AgentIdentity, snapshots):
        if hasattr(self, "health_calls"):
            self.health_calls.append((identity, snapshots))
        return {"evaluation": {"total_results": 0}}


def test_missing_identity_triggers_registration_flow() -> None:
    class StubClient(_HealthClientMixin):
        def __init__(self) -> None:
            self.register_calls = 0

        def register(
            self,
            join_token: str,
            agent_name: str,
            agent_version: str,
            system_info: AgentSystemInfo,
        ) -> AgentIdentity:
            self.register_calls += 1
            assert join_token == "fb_join_dev_stage2_change_me"
            assert agent_name == "simulated-agent"
            assert agent_version == "0.1.0"
            assert system_info.hostname == "simulated-agent"
            return AgentIdentity(
                agent_id="11111111-1111-1111-1111-111111111111",
                node_id="22222222-2222-2222-2222-222222222222",
                agent_token="fb_agent_registered",
            )

    test_dir = _make_test_dir("missing-identity")
    client = StubClient()
    app = ForgeBoxAgentApp(
        settings=_build_settings(test_dir),
        client=client,
        system_info_getter=lambda agent_name: AgentSystemInfo(
            hostname=agent_name,
            os_name="Linux",
            os_version="6.x",
            architecture="x86_64",
        ),
    )

    try:
        identity = app.ensure_identity()
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)

    assert client.register_calls == 1
    assert identity.agent_token == "fb_agent_registered"


def test_existing_identity_skips_registration_flow() -> None:
    test_dir = _make_test_dir("existing-identity")
    settings = _build_settings(test_dir)
    existing_identity = AgentIdentity(
        agent_id="11111111-1111-1111-1111-111111111111",
        node_id="22222222-2222-2222-2222-222222222222",
        agent_token="fb_agent_existing",
    )
    save_identity(settings.forgebox_agent_identity_path, existing_identity)

    class StubClient:
        def register(self, *args, **kwargs) -> AgentIdentity:
            raise AssertionError("register should not be called when identity exists")

    app = ForgeBoxAgentApp(settings=settings, client=StubClient())

    try:
        identity = app.ensure_identity()
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)

    assert identity == existing_identity


def test_default_job_runner_uses_docker_compose_runtime_adapter() -> None:
    test_dir = _make_test_dir("runtime-adapter")
    settings = _build_settings(test_dir)
    app = ForgeBoxAgentApp(settings=settings, client=object())  # type: ignore[arg-type]

    try:
        assert isinstance(app.job_runner.runtime_adapter, DockerComposeRuntimeAdapter)
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)


def test_agent_retries_registration_failure_without_unhandled_crash() -> None:
    class RetryStop(Exception):
        pass

    class StubClient(_HealthClientMixin):
        def __init__(self) -> None:
            self.register_calls = 0

        def register(self, *args, **kwargs) -> AgentIdentity:
            self.register_calls += 1
            raise httpx.ConnectError("API unavailable")

    sleep_calls: list[int] = []

    def fake_sleep(seconds: int) -> None:
        sleep_calls.append(seconds)
        raise RetryStop()

    test_dir = _make_test_dir("retry-registration")
    app = ForgeBoxAgentApp(
        settings=_build_settings(test_dir),
        client=StubClient(),
        sleep_fn=fake_sleep,
    )

    try:
        with pytest.raises(RetryStop):
            app.run()
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)

    assert sleep_calls == [5]


def test_agent_registers_then_sends_heartbeat_and_metrics() -> None:
    class StopLoop(Exception):
        pass

    class StubClient(_HealthClientMixin):
        def __init__(self) -> None:
            self.register_calls = 0
            self.host_info_calls: list[tuple[AgentIdentity, AgentHostInfo]] = []
            self.heartbeat_calls: list[AgentIdentity] = []
            self.metrics_calls: list[tuple[AgentIdentity, MetricSnapshot]] = []
            self.health_calls: list[tuple[AgentIdentity, list[object]]] = []

        def register(
            self,
            join_token: str,
            agent_name: str,
            agent_version: str,
            system_info: AgentSystemInfo,
        ) -> AgentIdentity:
            self.register_calls += 1
            return AgentIdentity(
                agent_id="11111111-1111-1111-1111-111111111111",
                node_id="22222222-2222-2222-2222-222222222222",
                agent_token="fb_agent_registered",
            )

        def heartbeat(self, identity: AgentIdentity, status: str = "online") -> dict[str, str]:
            self.heartbeat_calls.append(identity)
            return {"last_seen_at": "2026-05-22T20:00:00Z", "status": status}

        def submit_host_info(
            self,
            identity: AgentIdentity,
            host_info: AgentHostInfo,
        ) -> dict[str, str]:
            self.host_info_calls.append((identity, host_info))
            return {"node_id": identity.node_id, "collected_at": host_info.collected_at.isoformat()}

        def poll_job(self, identity: AgentIdentity):
            return None

        def submit_metrics(
            self,
            identity: AgentIdentity,
            metrics: MetricSnapshot,
        ) -> dict[str, str | float | int | None]:
            self.metrics_calls.append((identity, metrics))
            return {"node_id": identity.node_id, "cpu_percent": metrics.cpu_percent}

    class FakeClock:
        def __init__(self) -> None:
            self.value = 0.0

        def now(self) -> float:
            return self.value

        def sleep(self, seconds: int | float) -> None:
            self.value += seconds
            raise StopLoop()

    test_dir = _make_test_dir("heartbeat-and-metrics")
    client = StubClient()
    clock = FakeClock()
    metrics = MetricSnapshot(
        cpu_percent=12.5,
        memory_total_bytes=16_000,
        memory_used_bytes=8_000,
        memory_percent=50.0,
        disk_total_bytes=100_000,
        disk_used_bytes=40_000,
        disk_percent=40.0,
        uptime_seconds=100,
        collected_at=datetime(2026, 5, 22, 20, 0, tzinfo=UTC),
    )
    app = ForgeBoxAgentApp(
        settings=_build_settings(test_dir),
        client=client,
        system_info_getter=lambda agent_name: AgentSystemInfo(
            hostname=agent_name,
            os_name="Linux",
            os_version="6.x",
            architecture="x86_64",
        ),
        host_info_getter=lambda settings, runtime_capabilities: _build_host_info(),
        metrics_getter=lambda disk_path: metrics,
        sleep_fn=clock.sleep,
        monotonic_fn=clock.now,
    )

    try:
        with pytest.raises(StopLoop):
            app.run()
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)

    assert client.register_calls == 1
    assert len(client.host_info_calls) == 1
    assert len(client.heartbeat_calls) == 1
    assert len(client.metrics_calls) == 1
    assert len(client.health_calls) == 1
    assert client.heartbeat_calls[0].agent_id == "11111111-1111-1111-1111-111111111111"
    assert client.host_info_calls[0][0].agent_id == "11111111-1111-1111-1111-111111111111"
    assert client.metrics_calls[0][0].agent_token == "fb_agent_registered"
    assert client.metrics_calls[0][1] == metrics


def test_agent_reports_health_for_self_and_managed_deployments_only() -> None:
    class StopLoop(Exception):
        pass

    class StubHealthRunner:
        def __init__(self) -> None:
            self.deployment_requests = []

        def collect_agent_health(self, request):
            return HealthSnapshot(
                target_type="agent",
                target_id=request.agent_id,
                status="healthy",
                summary="Agent loop active.",
                checked_at=datetime(2026, 6, 11, 11, 0, tzinfo=UTC),
                details={"agent_version": request.agent_version},
            )

        def check_deployment_health(self, request):
            self.deployment_requests.append(request)
            return HealthSnapshot(
                target_type="deployment",
                target_id=request.deployment_id,
                status="healthy",
                summary="Deployment is running.",
                checked_at=datetime(2026, 6, 11, 11, 0, tzinfo=UTC),
                details={"deployment_name": request.deployment_name},
            )

    class StubClient(_HealthClientMixin):
        def __init__(self) -> None:
            self.register_calls = 0
            self.health_calls: list[tuple[AgentIdentity, list[HealthSnapshot]]] = []

        def register(
            self,
            join_token: str,
            agent_name: str,
            agent_version: str,
            system_info: AgentSystemInfo,
        ) -> AgentIdentity:
            self.register_calls += 1
            return AgentIdentity(
                agent_id="11111111-1111-1111-1111-111111111111",
                node_id="22222222-2222-2222-2222-222222222222",
                agent_token="fb_agent_registered",
            )

        def heartbeat(self, identity: AgentIdentity, status: str = "online") -> dict[str, str]:
            return {"last_seen_at": "2026-05-22T20:00:00Z", "status": status}

        def submit_host_info(self, identity: AgentIdentity, host_info: AgentHostInfo) -> dict[str, str]:
            return {"node_id": identity.node_id, "collected_at": host_info.collected_at.isoformat()}

        def submit_metrics(
            self,
            identity: AgentIdentity,
            metrics: MetricSnapshot,
        ) -> dict[str, str | float | int | None]:
            return {"node_id": identity.node_id, "cpu_percent": metrics.cpu_percent}

        def poll_job(self, identity: AgentIdentity):
            return None

        def list_deployment_health_targets(self, identity: AgentIdentity):
            del identity
            return [
                ManagedDeploymentHealthTarget(
                    deployment_id="33333333-3333-3333-3333-333333333333",
                    deployment_name="managed-demo",
                    runtime_deployment_id="managed-runtime",
                    template_id="whoami",
                    probe_definition={},
                )
            ]

    class FakeClock:
        def __init__(self) -> None:
            self.value = 0.0

        def now(self) -> float:
            return self.value

        def sleep(self, seconds: int | float) -> None:
            self.value += seconds
            raise StopLoop()

    test_dir = _make_test_dir("health-report")
    client = StubClient()
    health_runner = StubHealthRunner()
    clock = FakeClock()
    app = ForgeBoxAgentApp(
        settings=_build_settings(test_dir),
        client=client,
        system_info_getter=lambda agent_name: AgentSystemInfo(
            hostname=agent_name,
            os_name="Linux",
            os_version="6.x",
            architecture="x86_64",
        ),
        host_info_getter=lambda settings, runtime_capabilities: _build_host_info(),
        metrics_getter=lambda disk_path: MetricSnapshot(
            cpu_percent=12.5,
            memory_total_bytes=16_000,
            memory_used_bytes=8_000,
            memory_percent=50.0,
            disk_total_bytes=100_000,
            disk_used_bytes=40_000,
            disk_percent=40.0,
            uptime_seconds=100,
            collected_at=datetime(2026, 5, 22, 20, 0, tzinfo=UTC),
        ),
        sleep_fn=clock.sleep,
        monotonic_fn=clock.now,
        health_runner=health_runner,
    )

    try:
        with pytest.raises(StopLoop):
            app.run()
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)

    assert client.register_calls == 1
    assert len(client.health_calls) == 1
    snapshots = client.health_calls[0][1]
    assert [snapshot.target_id for snapshot in snapshots] == [
        "11111111-1111-1111-1111-111111111111",
        "33333333-3333-3333-3333-333333333333",
    ]
    assert len(health_runner.deployment_requests) == 1
    assert all("agent_token" not in str(snapshot.details) for snapshot in snapshots)


def test_health_report_failure_does_not_abort_loop_or_retry_every_five_seconds(
    caplog: pytest.LogCaptureFixture,
) -> None:
    class StopLoop(BaseException):
        pass

    class StubClient(_HealthClientMixin):
        def __init__(self) -> None:
            self.register_calls = 0
            self.heartbeat_calls = 0
            self.metrics_calls = 0
            self.poll_calls = 0
            self.health_attempts = 0

        def register(
            self,
            join_token: str,
            agent_name: str,
            agent_version: str,
            system_info: AgentSystemInfo,
        ) -> AgentIdentity:
            self.register_calls += 1
            return AgentIdentity(
                agent_id="11111111-1111-1111-1111-111111111111",
                node_id="22222222-2222-2222-2222-222222222222",
                agent_token="fb_agent_registered",
            )

        def heartbeat(self, identity: AgentIdentity, status: str = "online") -> dict[str, str]:
            self.heartbeat_calls += 1
            return {"last_seen_at": "2026-05-22T20:00:00Z", "status": status}

        def submit_host_info(self, identity: AgentIdentity, host_info: AgentHostInfo) -> dict[str, str]:
            return {"node_id": identity.node_id, "collected_at": host_info.collected_at.isoformat()}

        def submit_metrics(
            self,
            identity: AgentIdentity,
            metrics: MetricSnapshot,
        ) -> dict[str, str | float | int | None]:
            self.metrics_calls += 1
            return {"node_id": identity.node_id, "cpu_percent": metrics.cpu_percent}

        def poll_job(self, identity: AgentIdentity):
            self.poll_calls += 1
            return None

        def submit_health_snapshots(self, identity: AgentIdentity, snapshots):
            del identity, snapshots
            self.health_attempts += 1
            raise httpx.ConnectError("health endpoint unavailable")

    class FakeClock:
        def __init__(self) -> None:
            self.value = 0.0
            self.sleep_calls = 0

        def now(self) -> float:
            return self.value

        def sleep(self, seconds: int | float) -> None:
            self.sleep_calls += 1
            self.value += seconds
            if self.sleep_calls >= 2:
                raise StopLoop()

    test_dir = _make_test_dir("health-report-failure")
    client = StubClient()
    clock = FakeClock()
    app = ForgeBoxAgentApp(
        settings=_build_settings(test_dir),
        client=client,
        system_info_getter=lambda agent_name: AgentSystemInfo(
            hostname=agent_name,
            os_name="Linux",
            os_version="6.x",
            architecture="x86_64",
        ),
        host_info_getter=lambda settings, runtime_capabilities: _build_host_info(),
        metrics_getter=lambda disk_path: MetricSnapshot(
            cpu_percent=12.5,
            memory_total_bytes=16_000,
            memory_used_bytes=8_000,
            memory_percent=50.0,
            disk_total_bytes=100_000,
            disk_used_bytes=40_000,
            disk_percent=40.0,
            uptime_seconds=100,
            collected_at=datetime(2026, 5, 22, 20, 0, tzinfo=UTC),
        ),
        sleep_fn=clock.sleep,
        monotonic_fn=clock.now,
    )

    try:
        with caplog.at_level("WARNING"):
            with pytest.raises(StopLoop):
                app.run()
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)

    assert client.register_calls == 1
    assert client.heartbeat_calls == 1
    assert client.metrics_calls == 1
    assert client.poll_calls == 2
    assert client.health_attempts == 1
    assert "Health snapshot submission failed: health endpoint unavailable" in caplog.text
    assert "Agent loop error" not in caplog.text


def test_existing_identity_submits_host_info_and_logs_loop_state(caplog: pytest.LogCaptureFixture) -> None:
    class StopLoop(Exception):
        pass

    class StubClient(_HealthClientMixin):
        def __init__(self) -> None:
            self.host_info_calls: list[tuple[AgentIdentity, AgentHostInfo]] = []
            self.heartbeat_calls = 0
            self.metrics_calls = 0
            self.health_calls: list[tuple[AgentIdentity, list[object]]] = []

        def submit_host_info(self, identity: AgentIdentity, host_info: AgentHostInfo) -> dict[str, str]:
            self.host_info_calls.append((identity, host_info))
            return {"collected_at": host_info.collected_at.isoformat()}

        def heartbeat(self, identity: AgentIdentity, status: str = "online") -> dict[str, str]:
            self.heartbeat_calls += 1
            return {"last_seen_at": "2026-05-22T20:00:00Z", "status": status}

        def poll_job(self, identity: AgentIdentity):
            return None

        def submit_metrics(
            self,
            identity: AgentIdentity,
            metrics: MetricSnapshot,
        ) -> dict[str, str | float | int | None]:
            self.metrics_calls += 1
            return {"node_id": identity.node_id, "cpu_percent": metrics.cpu_percent}

    class FakeClock:
        def __init__(self) -> None:
            self.value = 0.0

        def now(self) -> float:
            return self.value

        def sleep(self, seconds: int | float) -> None:
            self.value += seconds
            raise StopLoop()

    test_dir = _make_test_dir("existing-identity-run")
    settings = _build_settings(test_dir)
    save_identity(
        settings.forgebox_agent_identity_path,
        AgentIdentity(
            agent_id="11111111-1111-1111-1111-111111111111",
            node_id="22222222-2222-2222-2222-222222222222",
            agent_token="fb_agent_existing",
        ),
    )
    client = StubClient()
    clock = FakeClock()
    app = ForgeBoxAgentApp(
        settings=settings,
        client=client,
        host_info_getter=lambda current_settings, runtime_capabilities: _build_host_info(),
        metrics_getter=lambda disk_path: MetricSnapshot(
            cpu_percent=12.5,
            memory_total_bytes=16_000,
            memory_used_bytes=8_000,
            memory_percent=50.0,
            disk_total_bytes=100_000,
            disk_used_bytes=40_000,
            disk_percent=40.0,
            uptime_seconds=100,
            collected_at=datetime(2026, 5, 22, 20, 0, tzinfo=UTC),
        ),
        sleep_fn=clock.sleep,
        monotonic_fn=clock.now,
    )

    try:
        with caplog.at_level("INFO"):
            with pytest.raises(StopLoop):
                app.run()
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)

    assert len(client.host_info_calls) == 1
    assert client.heartbeat_calls == 1
    assert client.metrics_calls == 1
    assert len(client.health_calls) == 1
    assert "Loaded existing agent identity" in caplog.text
    assert "Host info collected" in caplog.text
    assert "Host info submitted" in caplog.text
    assert "Heartbeat loop active." in caplog.text
    assert "Metrics loop active." in caplog.text
    assert "Health loop active." in caplog.text
    assert "Job polling active." in caplog.text


def test_host_info_submit_failure_does_not_block_existing_loops() -> None:
    class StopLoop(Exception):
        pass

    class StubClient(_HealthClientMixin):
        def __init__(self) -> None:
            self.host_info_calls = 0
            self.heartbeat_calls = 0
            self.metrics_calls = 0

        def submit_host_info(self, identity: AgentIdentity, host_info: AgentHostInfo) -> dict[str, str]:
            self.host_info_calls += 1
            raise httpx.ConnectError("API unavailable")

        def heartbeat(self, identity: AgentIdentity, status: str = "online") -> dict[str, str]:
            self.heartbeat_calls += 1
            return {"last_seen_at": "2026-05-22T20:00:00Z", "status": status}

        def poll_job(self, identity: AgentIdentity):
            return None

        def submit_metrics(
            self,
            identity: AgentIdentity,
            metrics: MetricSnapshot,
        ) -> dict[str, str | float | int | None]:
            self.metrics_calls += 1
            return {"node_id": identity.node_id, "cpu_percent": metrics.cpu_percent}

    class FakeClock:
        def __init__(self) -> None:
            self.value = 0.0

        def now(self) -> float:
            return self.value

        def sleep(self, seconds: int | float) -> None:
            self.value += seconds
            raise StopLoop()

    test_dir = _make_test_dir("host-info-failure")
    settings = _build_settings(test_dir)
    save_identity(
        settings.forgebox_agent_identity_path,
        AgentIdentity(
            agent_id="11111111-1111-1111-1111-111111111111",
            node_id="22222222-2222-2222-2222-222222222222",
            agent_token="fb_agent_existing",
        ),
    )
    client = StubClient()
    clock = FakeClock()
    app = ForgeBoxAgentApp(
        settings=settings,
        client=client,
        host_info_getter=lambda current_settings, runtime_capabilities: _build_host_info(),
        metrics_getter=lambda disk_path: MetricSnapshot(
            cpu_percent=12.5,
            memory_total_bytes=16_000,
            memory_used_bytes=8_000,
            memory_percent=50.0,
            disk_total_bytes=100_000,
            disk_used_bytes=40_000,
            disk_percent=40.0,
            uptime_seconds=100,
            collected_at=datetime(2026, 5, 22, 20, 0, tzinfo=UTC),
        ),
        sleep_fn=clock.sleep,
        monotonic_fn=clock.now,
    )

    try:
        with pytest.raises(StopLoop):
            app.run()
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)

    assert client.host_info_calls == 1
    assert client.heartbeat_calls == 1
    assert client.metrics_calls == 1


def test_agent_retries_metrics_submission_failure_without_unhandled_crash() -> None:
    class RetryStop(Exception):
        pass

    class StubClient(_HealthClientMixin):
        def submit_host_info(self, identity: AgentIdentity, host_info: AgentHostInfo) -> dict[str, str]:
            return {"collected_at": host_info.collected_at.isoformat()}

        def heartbeat(self, identity: AgentIdentity, status: str = "online") -> dict[str, str]:
            return {"last_seen_at": "2026-05-22T20:00:00Z", "status": status}

        def poll_job(self, identity: AgentIdentity):
            return None

        def submit_metrics(self, identity: AgentIdentity, metrics: MetricSnapshot) -> dict[str, str]:
            raise httpx.ConnectError("API unavailable")

    sleep_calls: list[int | float] = []

    def fake_sleep(seconds: int | float) -> None:
        sleep_calls.append(seconds)
        raise RetryStop()

    test_dir = _make_test_dir("retry-metrics")
    settings = _build_settings(test_dir)
    save_identity(
        settings.forgebox_agent_identity_path,
        AgentIdentity(
            agent_id="11111111-1111-1111-1111-111111111111",
            node_id="22222222-2222-2222-2222-222222222222",
            agent_token="fb_agent_existing",
        ),
    )
    app = ForgeBoxAgentApp(
        settings=settings,
        client=StubClient(),
        host_info_getter=lambda current_settings, runtime_capabilities: _build_host_info(),
        metrics_getter=lambda disk_path: MetricSnapshot(
            cpu_percent=12.5,
            memory_total_bytes=16_000,
            memory_used_bytes=8_000,
            memory_percent=50.0,
            disk_total_bytes=100_000,
            disk_used_bytes=40_000,
            disk_percent=40.0,
            uptime_seconds=100,
            collected_at=datetime(2026, 5, 22, 20, 0, tzinfo=UTC),
        ),
        sleep_fn=fake_sleep,
    )

    try:
        with pytest.raises(RetryStop):
            app.run()
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)

    assert sleep_calls == [5]


def test_agent_retries_job_poll_failure_without_unhandled_crash() -> None:
    class RetryStop(Exception):
        pass

    class StubClient(_HealthClientMixin):
        def submit_host_info(self, identity: AgentIdentity, host_info: AgentHostInfo) -> dict[str, str]:
            return {"collected_at": host_info.collected_at.isoformat()}

        def heartbeat(self, identity: AgentIdentity, status: str = "online") -> dict[str, str]:
            return {"last_seen_at": "2026-05-22T20:00:00Z", "status": status}

        def submit_metrics(
            self,
            identity: AgentIdentity,
            metrics: MetricSnapshot,
        ) -> dict[str, str | float | int | None]:
            return {"node_id": identity.node_id, "cpu_percent": metrics.cpu_percent}

        def poll_job(self, identity: AgentIdentity):
            raise httpx.ConnectError("API unavailable")

    sleep_calls: list[int | float] = []

    def fake_sleep(seconds: int | float) -> None:
        sleep_calls.append(seconds)
        raise RetryStop()

    test_dir = _make_test_dir("retry-job-poll")
    settings = _build_settings(test_dir)
    save_identity(
        settings.forgebox_agent_identity_path,
        AgentIdentity(
            agent_id="11111111-1111-1111-1111-111111111111",
            node_id="22222222-2222-2222-2222-222222222222",
            agent_token="fb_agent_existing",
        ),
    )
    app = ForgeBoxAgentApp(
        settings=settings,
        client=StubClient(),
        host_info_getter=lambda current_settings, runtime_capabilities: _build_host_info(),
        metrics_getter=lambda disk_path: MetricSnapshot(
            cpu_percent=12.5,
            memory_total_bytes=16_000,
            memory_used_bytes=8_000,
            memory_percent=50.0,
            disk_total_bytes=100_000,
            disk_used_bytes=40_000,
            disk_percent=40.0,
            uptime_seconds=100,
            collected_at=datetime(2026, 5, 22, 20, 0, tzinfo=UTC),
        ),
        sleep_fn=fake_sleep,
    )

    try:
        with pytest.raises(RetryStop):
            app.run()
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)

    assert sleep_calls == [5]
