import json

import httpx
import pytest

from forgebox_agent.client import ForgeBoxAgentClient
from forgebox_agent.identity import AgentIdentity
from forgebox_agent.jobs import AgentJob
from forgebox_agent.metrics import MetricSnapshot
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
    assert job == AgentJob(id="job-1", type="agent.ping", payload={})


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
