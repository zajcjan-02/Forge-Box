import json

import httpx

from forgebox_agent.client import ForgeBoxAgentClient
from forgebox_agent.identity import AgentIdentity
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
