import json
from datetime import UTC, datetime

import httpx
import pytest

from forgebox_agent.backup import BackupArtifactResult
from forgebox_agent.client import ForgeBoxAgentClient
from forgebox_agent.health import HealthSnapshot
from forgebox_agent.host_info import AgentHostInfo
from forgebox_agent.identity import AgentIdentity
from forgebox_agent.jobs import AgentJob
from forgebox_agent.metrics import MetricSnapshot
from forgebox_agent.restore import RestoreResult
from forgebox_agent.system_info import AgentSystemInfo


def test_registration_request_payload_includes_hostname_and_system_metadata() -> None:
    observed: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        observed["url"] = str(request.url)
        observed["json"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            status_code=201,
            json={
                "agent_id": "11111111-1111-1111-1111-111111111111",
                "node_id": "22222222-2222-2222-2222-222222222222",
                "agent_token": "fb_agent_registered",
            },
        )

    http_client = httpx.Client(
        transport=httpx.MockTransport(handler),
        base_url="http://api:8000",
    )
    client = ForgeBoxAgentClient("http://api:8000", http_client=http_client)

    identity = client.register(
        join_token="fb_join_dev_stage2_change_me",
        agent_name="simulated-agent",
        agent_version="0.1.0",
        system_info=AgentSystemInfo(
            hostname="simulated-agent",
            os_name="Linux",
            os_version="6.x",
            architecture="x86_64",
        ),
    )

    assert identity == AgentIdentity(
        agent_id="11111111-1111-1111-1111-111111111111",
        node_id="22222222-2222-2222-2222-222222222222",
        agent_token="fb_agent_registered",
    )
    assert observed["url"] == "http://api:8000/api/v1/agents/register"
    assert observed["json"] == {
        "join_token": "fb_join_dev_stage2_change_me",
        "hostname": "simulated-agent",
        "os_name": "Linux",
        "os_version": "6.x",
        "architecture": "x86_64",
        "agent_version": "0.1.0",
    }


def test_heartbeat_request_payload_is_correct() -> None:
    observed: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        observed["url"] = str(request.url)
        observed["json"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            status_code=200,
            json={
                "agent_id": "11111111-1111-1111-1111-111111111111",
                "node_id": "22222222-2222-2222-2222-222222222222",
                "status": "online",
                "last_seen_at": "2026-05-22T20:00:00Z",
            },
        )

    http_client = httpx.Client(
        transport=httpx.MockTransport(handler),
        base_url="http://api:8000",
    )
    client = ForgeBoxAgentClient("http://api:8000", http_client=http_client)

    payload = client.heartbeat(
        AgentIdentity(
            agent_id="11111111-1111-1111-1111-111111111111",
            node_id="22222222-2222-2222-2222-222222222222",
            agent_token="fb_agent_registered",
        ),
        status="online",
    )

    assert observed["url"] == "http://api:8000/api/v1/agents/heartbeat"
    assert observed["json"] == {
        "agent_id": "11111111-1111-1111-1111-111111111111",
        "agent_token": "fb_agent_registered",
        "status": "online",
    }
    assert payload["status"] == "online"


def test_metrics_submission_payload_uses_identity_and_omits_node_id() -> None:
    observed: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        observed["url"] = str(request.url)
        observed["json"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            status_code=201,
            json={
                "id": "33333333-3333-3333-3333-333333333333",
                "node_id": "22222222-2222-2222-2222-222222222222",
                "cpu_percent": 12.5,
                "memory_total_bytes": 16_000,
                "memory_used_bytes": 8_000,
                "memory_percent": 50.0,
                "disk_total_bytes": 100_000,
                "disk_used_bytes": 40_000,
                "disk_percent": 40.0,
                "uptime_seconds": 100,
                "collected_at": "2026-05-22T20:00:00Z",
            },
        )

    http_client = httpx.Client(
        transport=httpx.MockTransport(handler),
        base_url="http://api:8000",
    )
    client = ForgeBoxAgentClient("http://api:8000", http_client=http_client)

    payload = client.submit_metrics(
        AgentIdentity(
            agent_id="11111111-1111-1111-1111-111111111111",
            node_id="22222222-2222-2222-2222-222222222222",
            agent_token="fb_agent_registered",
        ),
        MetricSnapshot(
            cpu_percent=12.5,
            memory_total_bytes=16_000,
            memory_used_bytes=8_000,
            memory_percent=50.0,
            disk_total_bytes=100_000,
            disk_used_bytes=40_000,
            disk_percent=40.0,
            uptime_seconds=100,
            collected_at="2026-05-22T20:00:00Z",
        ),
    )

    assert observed["url"] == "http://api:8000/api/v1/agents/metrics"
    assert observed["json"] == {
        "agent_id": "11111111-1111-1111-1111-111111111111",
        "agent_token": "fb_agent_registered",
        "cpu_percent": 12.5,
        "memory_total_bytes": 16_000,
        "memory_used_bytes": 8_000,
        "memory_percent": 50.0,
        "disk_total_bytes": 100_000,
        "disk_used_bytes": 40_000,
        "disk_percent": 40.0,
        "uptime_seconds": 100,
        "collected_at": "2026-05-22T20:00:00Z",
    }
    assert "node_id" not in observed["json"]
    assert payload["node_id"] == "22222222-2222-2222-2222-222222222222"


def test_metrics_submission_surfaces_api_failures() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code=503, json={"detail": "service unavailable"})

    http_client = httpx.Client(
        transport=httpx.MockTransport(handler),
        base_url="http://api:8000",
    )
    client = ForgeBoxAgentClient("http://api:8000", http_client=http_client)

    with pytest.raises(httpx.HTTPStatusError):
        client.submit_metrics(
            AgentIdentity(
                agent_id="11111111-1111-1111-1111-111111111111",
                node_id="22222222-2222-2222-2222-222222222222",
                agent_token="fb_agent_registered",
            ),
            MetricSnapshot(
                cpu_percent=12.5,
                memory_total_bytes=16_000,
                memory_used_bytes=8_000,
                memory_percent=50.0,
                disk_total_bytes=100_000,
                disk_used_bytes=40_000,
                disk_percent=40.0,
                uptime_seconds=100,
                collected_at="2026-05-22T20:00:00Z",
            ),
        )


def test_host_info_submission_payload_uses_identity_and_omits_node_id() -> None:
    observed: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        observed["url"] = str(request.url)
        observed["json"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            status_code=201,
            json={
                "id": "host-info-1",
                "node_id": "22222222-2222-2222-2222-222222222222",
                "host_display_name": "simulated-agent-host",
                "environment_hostname": "agent-container",
                "container_hostname": "agent-container",
                "environment_type": "container",
                "is_containerized": True,
                "runtime": "docker_compose",
                "docker_available": True,
                "docker_version": "28.0.0",
                "compose_available": True,
                "compose_version": "2.0.0",
                "metadata": {"platform": "Linux"},
                "collected_at": "2026-05-22T20:00:00Z",
            },
        )

    http_client = httpx.Client(
        transport=httpx.MockTransport(handler),
        base_url="http://api:8000",
    )
    client = ForgeBoxAgentClient("http://api:8000", http_client=http_client)

    payload = client.submit_host_info(
        AgentIdentity(
            agent_id="11111111-1111-1111-1111-111111111111",
            node_id="22222222-2222-2222-2222-222222222222",
            agent_token="fb_agent_registered",
        ),
        AgentHostInfo(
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
            docker_available=True,
            docker_version="28.0.0",
            compose_available=True,
            compose_version="2.0.0",
            can_manage_forgebox_deployments=True,
            metadata={"platform": "Linux"},
            collected_at=datetime(2026, 5, 22, 20, 0, tzinfo=UTC),
        ),
    )

    assert observed["url"] == "http://api:8000/api/v1/agents/host-info"
    assert observed["json"]["agent_id"] == "11111111-1111-1111-1111-111111111111"
    assert observed["json"]["agent_token"] == "fb_agent_registered"
    assert observed["json"]["host_display_name"] == "simulated-agent-host"
    assert observed["json"]["environment_hostname"] == "agent-container"
    assert "node_id" not in observed["json"]
    assert payload["node_id"] == "22222222-2222-2222-2222-222222222222"


def test_health_snapshot_submission_and_target_listing_use_agent_health_routes() -> None:
    observed: list[tuple[str, dict[str, object]]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        observed.append((str(request.url), body))
        if request.url.path.endswith("/health-targets"):
            return httpx.Response(
                status_code=200,
                json={
                    "targets": [
                        {
                            "deployment_id": "33333333-3333-3333-3333-333333333333",
                            "deployment_name": "whoami-demo",
                            "runtime_deployment_id": "whoami-runtime",
                            "template_id": "whoami",
                            "probe_definition": {},
                        }
                    ]
                },
            )
        return httpx.Response(
            status_code=201,
            json={
                "snapshots": [],
                "evaluation": {
                    "evaluated_at": "2026-06-11T11:05:00Z",
                    "total_rules": 0,
                    "total_results": 0,
                    "triggered_count": 0,
                    "resolved_count": 0,
                    "ok_count": 0,
                    "skipped_count": 0,
                    "cooldown_suppressed_count": 0,
                    "results": [],
                },
            },
        )

    http_client = httpx.Client(
        transport=httpx.MockTransport(handler),
        base_url="http://api:8000",
    )
    client = ForgeBoxAgentClient("http://api:8000", http_client=http_client)
    identity = AgentIdentity(
        agent_id="11111111-1111-1111-1111-111111111111",
        node_id="22222222-2222-2222-2222-222222222222",
        agent_token="fb_agent_registered",
    )

    targets = client.list_deployment_health_targets(identity)
    response = client.submit_health_snapshots(
        identity,
        [
            HealthSnapshot(
                target_type="agent",
                target_id=identity.agent_id,
                status="healthy",
                summary="Agent loop active.",
                checked_at=datetime(2026, 6, 11, 11, 0, tzinfo=UTC),
                details={"plain": "ok"},
            )
        ],
    )

    assert len(targets) == 1
    assert targets[0].deployment_name == "whoami-demo"
    assert observed == [
        (
            "http://api:8000/api/v1/agents/deployments/health-targets",
            {
                "agent_id": "11111111-1111-1111-1111-111111111111",
                "agent_token": "fb_agent_registered",
            },
        ),
        (
            "http://api:8000/api/v1/agents/health-snapshots",
            {
                "agent_id": "11111111-1111-1111-1111-111111111111",
                "agent_token": "fb_agent_registered",
                "snapshots": [
                    {
                        "target_type": "agent",
                        "target_id": "11111111-1111-1111-1111-111111111111",
                        "status": "healthy",
                        "summary": "Agent loop active.",
                        "observed_at": "2026-06-11T11:00:00+00:00",
                        "metadata": {"plain": "ok"},
                    }
                ],
            },
        ),
    ]
    assert response["evaluation"]["total_results"] == 0


def test_poll_job_uses_identity_and_parses_the_allowlisted_payload() -> None:
    observed: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        observed["url"] = str(request.url)
        observed["json"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            status_code=200,
            json={
                "job": {
                    "id": "job-1",
                    "type": "agent.ping",
                    "correlation_id": "corr-job-1",
                    "payload": {},
                }
            },
        )

    http_client = httpx.Client(
        transport=httpx.MockTransport(handler),
        base_url="http://api:8000",
    )
    client = ForgeBoxAgentClient("http://api:8000", http_client=http_client)

    job = client.poll_job(
        AgentIdentity(
            agent_id="11111111-1111-1111-1111-111111111111",
            node_id="22222222-2222-2222-2222-222222222222",
            agent_token="fb_agent_registered",
        )
    )

    assert observed["url"] == "http://api:8000/api/v1/agents/jobs/poll"
    assert observed["json"] == {
        "agent_id": "11111111-1111-1111-1111-111111111111",
        "agent_token": "fb_agent_registered",
    }
    assert job == AgentJob(id="job-1", type="agent.ping", correlation_id="corr-job-1", payload={})


def test_submit_audit_event_uses_agent_route_and_redacts_metadata() -> None:
    observed: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        observed["url"] = str(request.url)
        observed["json"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            status_code=201,
            json={
                "id": "33333333-3333-3333-3333-333333333333",
                "event_type": "agent.job.started",
                "actor_type": "agent",
                "actor_id": "11111111-1111-1111-1111-111111111111",
                "actor_display": "simulated-agent",
                "resource_type": "job",
                "resource_id": "job-1",
                "outcome": "success",
                "severity": "info",
                "correlation_id": "corr-job-1",
                "request_id": "req-1",
                "message": "[REDACTED]",
                "metadata": {"join_token": "[REDACTED]", "plain": "ok"},
                "ip_address": "127.0.0.1",
                "user_agent": "python-httpx/test",
                "created_at": "2026-06-09T12:00:00Z",
            },
        )

    http_client = httpx.Client(
        transport=httpx.MockTransport(handler),
        base_url="http://api:8000",
    )
    client = ForgeBoxAgentClient("http://api:8000", http_client=http_client)
    identity = AgentIdentity(
        agent_id="11111111-1111-1111-1111-111111111111",
        node_id="22222222-2222-2222-2222-222222222222",
        agent_token="fb_agent_registered",
    )

    payload = client.submit_audit_event(
        identity,
        event_type="agent.job.started",
        resource_type="job",
        resource_id="job-1",
        outcome="success",
        severity="info",
        correlation_id="corr-job-1",
        message="authorization=Bearer abcdefghijklmnop",
        metadata={
            "join_token": "fb_join_secret",
            "note": "started by fb_agent_registered_secret",
            "plain": "ok",
        },
    )

    assert observed["url"] == "http://api:8000/api/v1/agents/audit-events"
    assert observed["json"] == {
        "agent_id": "11111111-1111-1111-1111-111111111111",
        "agent_token": "fb_agent_registered",
        "event_type": "agent.job.started",
        "resource_type": "job",
        "resource_id": "job-1",
        "outcome": "success",
        "severity": "info",
        "correlation_id": "corr-job-1",
        "message": "[REDACTED]",
        "metadata": {
            "join_token": "[REDACTED]",
            "note": "started by [redacted-token]",
            "plain": "ok",
        },
    }
    assert "fb_join_secret" not in json.dumps(observed["json"], sort_keys=True)
    assert "fb_agent_registered_secret" not in json.dumps(observed["json"], sort_keys=True)
    assert payload["actor_type"] == "agent"


def test_job_complete_and_reject_requests_include_identity_and_body() -> None:
    observed: list[tuple[str, dict[str, object]]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        observed.append(
            (
                str(request.url),
                json.loads(request.content.decode("utf-8")),
            )
        )
        return httpx.Response(status_code=200, json={"status": "ok"})

    http_client = httpx.Client(
        transport=httpx.MockTransport(handler),
        base_url="http://api:8000",
    )
    client = ForgeBoxAgentClient("http://api:8000", http_client=http_client)
    identity = AgentIdentity(
        agent_id="11111111-1111-1111-1111-111111111111",
        node_id="22222222-2222-2222-2222-222222222222",
        agent_token="fb_agent_registered",
    )

    client.complete_job(identity, "job-1", {"message": "pong"})
    client.reject_job(identity, "job-2", "unsupported job type")

    assert observed == [
        (
            "http://api:8000/api/v1/agents/jobs/job-1/complete",
            {
                "agent_id": "11111111-1111-1111-1111-111111111111",
                "agent_token": "fb_agent_registered",
                "result": {"message": "pong"},
            },
        ),
        (
            "http://api:8000/api/v1/agents/jobs/job-2/reject",
            {
                "agent_id": "11111111-1111-1111-1111-111111111111",
                "agent_token": "fb_agent_registered",
                "reason": "unsupported job type",
            },
        ),
    ]


def test_backup_run_context_complete_and_fail_requests_use_agent_backup_routes() -> None:
    observed: list[tuple[str, dict[str, object]]] = []
    backup_run_id = "33333333-3333-3333-3333-333333333333"
    job_id = "44444444-4444-4444-4444-444444444444"

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        observed.append((str(request.url), body))
        if request.url.path.endswith("/context"):
            return httpx.Response(
                status_code=200,
                json={
                    "backup_run_id": backup_run_id,
                    "policy_id": "55555555-5555-5555-5555-555555555555",
                    "job_id": job_id,
                    "deployment_id": "66666666-6666-6666-6666-666666666666",
                    "deployment_name": "whoami-demo",
                    "target_type": "local_agent_filesystem",
                    "scopes": ["deployment_metadata"],
                    "artifact_name": "whoami-demo-33333333-3333-3333-3333-333333333333.tar.gz",
                    "deployment_metadata": {"template_id": "whoami"},
                    "runtime": "docker_compose",
                    "runtime_deployment_id": "whoami-demo",
                    "compose_directory": "/var/lib/forgebox-agent/runtime/compose/whoami-demo",
                    "named_volumes": [],
                },
            )
        return httpx.Response(status_code=200, json={"status": "ok"})

    http_client = httpx.Client(
        transport=httpx.MockTransport(handler),
        base_url="http://api:8000",
    )
    client = ForgeBoxAgentClient("http://api:8000", http_client=http_client)
    identity = AgentIdentity(
        agent_id="11111111-1111-1111-1111-111111111111",
        node_id="22222222-2222-2222-2222-222222222222",
        agent_token="fb_agent_registered",
    )

    context = client.get_backup_run_context(identity, backup_run_id, job_id)
    client.complete_backup_run(
        identity,
        backup_run_id,
        job_id,
        BackupArtifactResult(
            message="Backup archive created.",
            artifact_name="whoami-demo-33333333-3333-3333-3333-333333333333.tar.gz",
            artifact_path="/var/lib/forgebox-agent/backups/whoami-demo/33333333-3333-3333-3333-333333333333/whoami-demo-33333333-3333-3333-3333-333333333333.tar.gz",
            size_bytes=4096,
            checksum_sha256="a" * 64,
        ),
    )
    client.fail_backup_run(identity, backup_run_id, job_id, "archive failed")

    assert context.deployment_name == "whoami-demo"
    assert observed == [
        (
            f"http://api:8000/api/v1/agents/backup-runs/{backup_run_id}/context",
            {
                "agent_id": "11111111-1111-1111-1111-111111111111",
                "agent_token": "fb_agent_registered",
                "job_id": job_id,
            },
        ),
        (
            f"http://api:8000/api/v1/agents/backup-runs/{backup_run_id}/complete",
            {
                "agent_id": "11111111-1111-1111-1111-111111111111",
                "agent_token": "fb_agent_registered",
                "job_id": job_id,
                "result": {
                    "message": "Backup archive created.",
                    "artifact_name": "whoami-demo-33333333-3333-3333-3333-333333333333.tar.gz",
                    "artifact_path": "/var/lib/forgebox-agent/backups/whoami-demo/33333333-3333-3333-3333-333333333333/whoami-demo-33333333-3333-3333-3333-333333333333.tar.gz",
                    "size_bytes": 4096,
                    "checksum_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
                },
            },
        ),
        (
            f"http://api:8000/api/v1/agents/backup-runs/{backup_run_id}/fail",
            {
                "agent_id": "11111111-1111-1111-1111-111111111111",
                "agent_token": "fb_agent_registered",
                "job_id": job_id,
                "error_message": "archive failed",
            },
        ),
    ]


def test_restore_run_context_start_complete_and_fail_requests_use_agent_restore_routes() -> None:
    observed: list[tuple[str, dict[str, object]]] = []
    restore_run_id = "33333333-3333-3333-3333-333333333333"
    backup_run_id = "44444444-4444-4444-4444-444444444444"
    job_id = "55555555-5555-5555-5555-555555555555"

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        observed.append((str(request.url), body))
        if request.url.path.endswith("/context"):
            return httpx.Response(
                status_code=200,
                json={
                    "restore_run_id": restore_run_id,
                    "backup_run_id": backup_run_id,
                    "job_id": job_id,
                    "source_deployment_id": "66666666-6666-6666-6666-666666666666",
                    "source_deployment_name": "whoami-demo",
                    "target_agent_id": "11111111-1111-1111-1111-111111111111",
                    "target_node_id": "22222222-2222-2222-2222-222222222222",
                    "new_deployment_name": "whoami-restored",
                    "restore_mode": "restore_as_new_deployment",
                    "artifact_name": "whoami-demo-44444444-4444-4444-4444-444444444444.tar.gz",
                    "artifact_path": "/var/lib/forgebox-agent/backups/whoami-demo/44444444-4444-4444-4444-444444444444/whoami-demo-44444444-4444-4444-4444-444444444444.tar.gz",
                    "source_deployment_metadata": {"template_id": "whoami"},
                },
            )
        return httpx.Response(status_code=200, json={"status": "ok"})

    http_client = httpx.Client(
        transport=httpx.MockTransport(handler),
        base_url="http://api:8000",
    )
    client = ForgeBoxAgentClient("http://api:8000", http_client=http_client)
    identity = AgentIdentity(
        agent_id="11111111-1111-1111-1111-111111111111",
        node_id="22222222-2222-2222-2222-222222222222",
        agent_token="fb_agent_registered",
    )

    context = client.get_restore_run_context(identity, restore_run_id, job_id)
    client.start_restore_run(identity, restore_run_id, job_id)
    client.complete_restore_run(
        identity,
        restore_run_id,
        job_id,
        RestoreResult(
            success=True,
            message="Restored deployment created.",
            status="succeeded",
            restore_mode="restore_as_new_deployment",
            backup_run_id=backup_run_id,
            new_deployment_name="whoami-restored",
            target_agent_id=identity.agent_id,
            restored=True,
            runtime="docker_compose",
            target_deployment_status="running",
            template_id="whoami",
            runtime_deployment_id="whoami-restored",
            working_directory="/var/lib/forgebox-agent/runtime/compose/whoami-restored",
            ports=[{"name": "http", "url": "http://localhost:18081"}],
            services=[{"name": "whoami", "state": "running"}],
            named_volumes=[],
            volume_restore_status="skipped",
            volume_restore_message="Volume restore is not implemented in Stage 12C.",
        ),
    )
    client.fail_restore_run(identity, restore_run_id, job_id, "restore failed")

    assert context.new_deployment_name == "whoami-restored"
    assert observed == [
        (
            f"http://api:8000/api/v1/agents/restore-runs/{restore_run_id}/context",
            {
                "agent_id": "11111111-1111-1111-1111-111111111111",
                "agent_token": "fb_agent_registered",
                "job_id": job_id,
            },
        ),
        (
            f"http://api:8000/api/v1/agents/restore-runs/{restore_run_id}/start",
            {
                "agent_id": "11111111-1111-1111-1111-111111111111",
                "agent_token": "fb_agent_registered",
                "job_id": job_id,
            },
        ),
        (
            f"http://api:8000/api/v1/agents/restore-runs/{restore_run_id}/complete",
            {
                "agent_id": "11111111-1111-1111-1111-111111111111",
                "agent_token": "fb_agent_registered",
                "job_id": job_id,
                "result": {
                    "message": "Restored deployment created.",
                    "runtime": "docker_compose",
                    "target_deployment_status": "running",
                    "template_id": "whoami",
                    "runtime_deployment_id": "whoami-restored",
                    "working_directory": "/var/lib/forgebox-agent/runtime/compose/whoami-restored",
                    "ports": [{"name": "http", "url": "http://localhost:18081"}],
                    "services": [{"name": "whoami", "state": "running"}],
                    "named_volumes": [],
                    "volume_restore_status": "skipped",
                    "volume_restore_message": "Volume restore is not implemented in Stage 12C.",
                },
            },
        ),
        (
            f"http://api:8000/api/v1/agents/restore-runs/{restore_run_id}/fail",
            {
                "agent_id": "11111111-1111-1111-1111-111111111111",
                "agent_token": "fb_agent_registered",
                "job_id": job_id,
                "error_message": "restore failed",
            },
        ),
    ]
