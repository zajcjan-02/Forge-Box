from collections.abc import Mapping
from typing import Any

import httpx

from forgebox_agent.identity import AgentIdentity
from forgebox_agent.metrics import MetricSnapshot
from forgebox_agent.system_info import AgentSystemInfo


class ForgeBoxAgentClient:
    def __init__(
        self,
        api_url: str,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.api_url = api_url.rstrip("/")
        self._owns_client = http_client is None
        self._http_client = http_client or httpx.Client(base_url=self.api_url, timeout=10.0)

    def register(
        self,
        join_token: str,
        agent_name: str,
        agent_version: str,
        system_info: AgentSystemInfo,
    ) -> AgentIdentity:
        response = self._http_client.post(
            "/api/v1/agents/register",
            json={
                "join_token": join_token,
                "hostname": agent_name,
                "os_name": system_info.os_name,
                "os_version": system_info.os_version,
                "architecture": system_info.architecture,
                "agent_version": agent_version,
            },
        )
        response.raise_for_status()
        payload = response.json()
        return AgentIdentity(
            agent_id=payload["agent_id"],
            node_id=payload["node_id"],
            agent_token=payload["agent_token"],
        )

    def heartbeat(
        self,
        identity: AgentIdentity,
        status: str = "online",
    ) -> Mapping[str, Any]:
        response = self._http_client.post(
            "/api/v1/agents/heartbeat",
            json={
                "agent_id": identity.agent_id,
                "agent_token": identity.agent_token,
                "status": status,
            },
        )
        response.raise_for_status()
        return response.json()

    def submit_metrics(
        self,
        identity: AgentIdentity,
        metrics: MetricSnapshot,
    ) -> Mapping[str, Any]:
        response = self._http_client.post(
            "/api/v1/agents/metrics",
            json={
                "agent_id": identity.agent_id,
                "agent_token": identity.agent_token,
                **metrics.model_dump(mode="json"),
            },
        )
        response.raise_for_status()
        return response.json()

    def close(self) -> None:
        if self._owns_client:
            self._http_client.close()
