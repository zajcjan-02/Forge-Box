from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.agent import Agent
from app.models.node import Node
from app.services.app_templates import create_template_deployment_job
from app.services.deployments import create_pending_smoke_deployment, mark_deployment_status
from app.services.gateway_exceptions import GatewayUnavailableError
from app.services.gateway_runtime import GatewayHealth
from app.services.gateway_routes import (
    create_gateway_route,
    disable_gateway_route,
    remove_gateway_route,
)
from app.services.token_utils import hash_token


def _create_agent(
    db_session: Session,
    *,
    name: str = "simulated-agent",
    status: str = "online",
) -> tuple[Agent, str]:
    now = datetime(2026, 5, 26, 10, 0, tzinfo=UTC)
    node = Node(
        name=f"{name}-{uuid4()}",
        hostname=name,
        role="worker",
        status=status,
        runtime="unknown",
        is_local=False,
        os_name="Linux",
        os_version="6.x",
        architecture="x86_64",
        last_seen_at=now,
    )
    db_session.add(node)
    db_session.flush()

    raw_token = f"fb_agent_{uuid4().hex}"
    agent = Agent(
        node_id=node.id,
        name=name,
        version="0.1.0",
        status=status,
        token_hash=hash_token(raw_token),
        last_seen_at=now,
        registered_at=now,
    )
    db_session.add(agent)
    db_session.commit()
    db_session.refresh(agent)
    return agent, raw_token


def _set_deployment_metadata(
    db_session: Session,
    deployment,
    metadata: dict[str, object],
):
    deployment.metadata_json = metadata
    db_session.commit()
    db_session.refresh(deployment)
    return deployment


class StubGatewayClient:
    def __init__(
        self,
        *,
        health: GatewayHealth | None = None,
        load_error: Exception | None = None,
    ) -> None:
        self.health = health or GatewayHealth(reachable=True, status="ok")
        self.load_error = load_error
        self.loaded_caddyfiles: list[str] = []

    def load_caddyfile(self, caddyfile: str) -> None:
        self.loaded_caddyfiles.append(caddyfile)
        if self.load_error is not None:
            raise self.load_error

    def check_health(self) -> GatewayHealth:
        return self.health


def _stub_gateway_client(
    monkeypatch: pytest.MonkeyPatch,
    *,
    health: GatewayHealth | None = None,
    load_error: Exception | None = None,
) -> StubGatewayClient:
    stub = StubGatewayClient(health=health, load_error=load_error)
    monkeypatch.setattr(
        "app.services.gateway_runtime.get_caddy_admin_client",
        lambda: stub,
    )
    return stub


def test_gateway_route_create_list_detail_and_preview_endpoints_work(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, _ = _create_agent(db_session)
    deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name="whoami-demo",
    )

    create_response = client.post(
        f"/api/v1/deployments/{deployment.id}/gateway-route",
        json={"route_slug": "whoami-demo"},
    )
    route_id = create_response.json()["id"]
    list_response = client.get("/api/v1/gateway/routes")
    detail_response = client.get(f"/api/v1/gateway/routes/{route_id}")
    preview_response = client.get("/api/v1/gateway/config/preview")

    assert create_response.status_code == 201
    assert create_response.json()["deployment_id"] == str(deployment.id)
    assert create_response.json()["node_id"] == str(agent.node_id)
    assert create_response.json()["agent_id"] == str(agent.id)
    assert create_response.json()["route_slug"] == "whoami-demo"
    assert create_response.json()["public_path"] == "/apps/whoami-demo"
    assert create_response.json()["local_url"] == "http://localhost:8080/apps/whoami-demo"
    assert create_response.json()["upstream_url"] == "http://host.docker.internal:18081"
    assert create_response.json()["status"] == "pending"
    assert "token_hash" not in create_response.text

    assert list_response.status_code == 200
    assert detail_response.status_code == 200
    assert preview_response.status_code == 200
    assert list_response.json()[0]["id"] == route_id
    assert detail_response.json()["id"] == route_id
    assert preview_response.json()["route_count"] == 1
    assert "admin 0.0.0.0:2019" in preview_response.json()["caddyfile"]
    assert "handle_path /apps/whoami-demo /apps/whoami-demo/* {" in preview_response.json()["caddyfile"]
    assert "reverse_proxy http://host.docker.internal:18081" in preview_response.json()["caddyfile"]
    assert "token_hash" not in preview_response.text


def test_gateway_route_create_derives_upstream_from_runtime_metadata(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, _ = _create_agent(db_session)
    deployment = create_pending_smoke_deployment(db_session, agent.id)
    deployment = _set_deployment_metadata(
        db_session,
        deployment,
        {
            "last_runtime_result": {
                "details": {
                    "url": "http://localhost:18080",
                }
            }
        },
    )

    response = client.post(
        f"/api/v1/deployments/{deployment.id}/gateway-route",
        json={"route_slug": "smoke-demo"},
    )

    assert response.status_code == 201
    assert response.json()["upstream_url"] == "http://host.docker.internal:18080"


def test_missing_gateway_route_endpoints_return_404(client: TestClient) -> None:
    missing_id = uuid4()

    assert client.get(f"/api/v1/gateway/routes/{missing_id}").status_code == 404
    assert client.post(f"/api/v1/gateway/routes/{missing_id}/disable").status_code == 404
    assert client.post(f"/api/v1/gateway/routes/{missing_id}/remove").status_code == 404
    assert client.post(f"/api/v1/gateway/routes/{missing_id}/apply").status_code == 404


def test_gateway_route_create_returns_404_for_missing_deployment(
    client: TestClient,
) -> None:
    response = client.post(
        f"/api/v1/deployments/{uuid4()}/gateway-route",
        json={"route_slug": "whoami-demo"},
    )

    assert response.status_code == 404


def test_gateway_route_create_rejects_removed_deployment(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, _ = _create_agent(db_session)
    deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name="removed-demo",
    )
    mark_deployment_status(db_session, deployment.id, "removed")

    response = client.post(
        f"/api/v1/deployments/{deployment.id}/gateway-route",
        json={"route_slug": "removed-demo"},
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Removed deployments cannot receive gateway routes."


@pytest.mark.parametrize("route_slug", ["Whoami", "bad_name", "bad/name", "bad.name", "../etc/passwd"])
def test_gateway_route_create_rejects_invalid_slug(
    client: TestClient,
    db_session: Session,
    route_slug: str,
) -> None:
    agent, _ = _create_agent(db_session)
    deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name=f"route-{uuid4().hex[:8]}",
    )

    response = client.post(
        f"/api/v1/deployments/{deployment.id}/gateway-route",
        json={"route_slug": route_slug},
    )

    assert response.status_code == 400


@pytest.mark.parametrize(
    "payload",
    [
        {"route_slug": "whoami-demo", "upstream_url": "http://evil.example.com:8080"},
        {"route_slug": "whoami-demo", "target_url": "http://169.254.169.254"},
        {"route_slug": "whoami-demo", "caddy_config": "reverse_proxy http://evil"},
    ],
)
def test_gateway_route_create_rejects_forbidden_payload_keys(
    client: TestClient,
    db_session: Session,
    payload: dict[str, object],
) -> None:
    agent, _ = _create_agent(db_session)
    deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name=f"route-{uuid4().hex[:8]}",
    )

    response = client.post(
        f"/api/v1/deployments/{deployment.id}/gateway-route",
        json=payload,
    )

    assert response.status_code == 400
    assert "token_hash" not in response.text


def test_gateway_route_create_rejects_deployment_without_http_metadata(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, _ = _create_agent(db_session)
    deployment = create_pending_smoke_deployment(db_session, agent.id)

    response = client.post(
        f"/api/v1/deployments/{deployment.id}/gateway-route",
        json={"route_slug": "smoke-demo"},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Deployment does not expose gateway-compatible HTTP metadata."


def test_gateway_route_create_rejects_duplicate_pending_or_active_slug(
    client: TestClient,
    db_session: Session,
) -> None:
    first_agent, _ = _create_agent(db_session, name="first-agent")
    second_agent, _ = _create_agent(db_session, name="second-agent")
    first_deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=first_agent.id,
        deployment_name="first-demo",
    )
    second_deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=second_agent.id,
        deployment_name="second-demo",
    )

    first_response = client.post(
        f"/api/v1/deployments/{first_deployment.id}/gateway-route",
        json={"route_slug": "shared-slug"},
    )
    second_response = client.post(
        f"/api/v1/deployments/{second_deployment.id}/gateway-route",
        json={"route_slug": "shared-slug"},
    )

    assert first_response.status_code == 201
    assert second_response.status_code == 409


def test_gateway_route_disable_endpoint_updates_status(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, _ = _create_agent(db_session)
    deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name="disable-demo",
    )
    route = create_gateway_route(
        db_session,
        deployment_id=deployment.id,
        route_slug="disable-demo",
    )

    response = client.post(f"/api/v1/gateway/routes/{route.id}/disable", json={})
    detail_response = client.get(f"/api/v1/gateway/routes/{route.id}")

    assert response.status_code == 200
    assert response.json()["status"] == "disabled"
    assert response.json()["disabled_at"] is not None
    assert detail_response.json()["status"] == "disabled"


def test_gateway_route_remove_endpoint_updates_status(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, _ = _create_agent(db_session)
    deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name="remove-demo",
    )
    route = create_gateway_route(
        db_session,
        deployment_id=deployment.id,
        route_slug="remove-demo",
    )

    response = client.post(f"/api/v1/gateway/routes/{route.id}/remove")
    detail_response = client.get(f"/api/v1/gateway/routes/{route.id}")

    assert response.status_code == 200
    assert response.json()["status"] == "removed"
    assert response.json()["removed_at"] is not None
    assert detail_response.json()["status"] == "removed"


def test_gateway_config_preview_excludes_disabled_and_removed_routes(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, _ = _create_agent(db_session)
    active_deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name="alpha-demo",
    )
    disabled_deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name="beta-demo",
    )
    removed_deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name="gamma-demo",
    )

    active_route = create_gateway_route(
        db_session,
        deployment_id=active_deployment.id,
        route_slug="alpha-demo",
    )
    disabled_route = create_gateway_route(
        db_session,
        deployment_id=disabled_deployment.id,
        route_slug="beta-demo",
    )
    removed_route = create_gateway_route(
        db_session,
        deployment_id=removed_deployment.id,
        route_slug="gamma-demo",
    )

    client.post(f"/api/v1/gateway/routes/{disabled_route.id}/disable")
    client.post(f"/api/v1/gateway/routes/{removed_route.id}/remove")
    preview_response = client.get("/api/v1/gateway/config/preview")

    assert preview_response.status_code == 200
    assert preview_response.json()["route_count"] == 1
    assert active_route.route_slug in preview_response.json()["caddyfile"]
    assert "beta-demo" not in preview_response.json()["caddyfile"]
    assert "gamma-demo" not in preview_response.json()["caddyfile"]
    assert "evil.example.com" not in preview_response.text


def test_gateway_route_apply_endpoint_marks_route_active(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    agent, _ = _create_agent(db_session)
    deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name="apply-demo",
    )
    route = create_gateway_route(
        db_session,
        deployment_id=deployment.id,
        route_slug="apply-demo",
    )
    stub = _stub_gateway_client(monkeypatch)

    response = client.post(f"/api/v1/gateway/routes/{route.id}/apply")
    detail_response = client.get(f"/api/v1/gateway/routes/{route.id}")

    assert response.status_code == 200
    assert response.json()["status"] == "active"
    assert response.json()["last_applied_at"] is not None
    assert detail_response.json()["status"] == "active"
    assert detail_response.json()["last_applied_at"] is not None
    assert "handle_path /apps/apply-demo /apps/apply-demo/* {" in stub.loaded_caddyfiles[0]
    assert "token_hash" not in response.text


def test_gateway_config_apply_endpoint_returns_applied_routes(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    agent, _ = _create_agent(db_session)
    first_deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name="alpha-demo",
    )
    second_deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name="beta-demo",
    )
    first_route = create_gateway_route(
        db_session,
        deployment_id=first_deployment.id,
        route_slug="alpha-demo",
    )
    second_route = create_gateway_route(
        db_session,
        deployment_id=second_deployment.id,
        route_slug="beta-demo",
    )
    stub = _stub_gateway_client(monkeypatch)

    response = client.post("/api/v1/gateway/config/apply", json={})
    first_detail = client.get(f"/api/v1/gateway/routes/{first_route.id}")
    second_detail = client.get(f"/api/v1/gateway/routes/{second_route.id}")

    assert response.status_code == 200
    assert response.json()["applied"] is True
    assert response.json()["route_count"] == 2
    assert set(response.json()["route_ids"]) == {
        str(first_route.id),
        str(second_route.id),
    }
    assert response.json()["applied_at"] is not None
    assert first_detail.json()["status"] == "active"
    assert second_detail.json()["status"] == "active"
    assert first_detail.json()["last_applied_at"] is not None
    assert second_detail.json()["last_applied_at"] is not None
    assert "handle_path /apps/alpha-demo /apps/alpha-demo/* {" in stub.loaded_caddyfiles[0]
    assert "handle_path /apps/beta-demo /apps/beta-demo/* {" in stub.loaded_caddyfiles[0]


def test_gateway_route_apply_returns_503_when_gateway_is_unavailable(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    agent, _ = _create_agent(db_session)
    deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name="broken-gateway-demo",
    )
    route = create_gateway_route(
        db_session,
        deployment_id=deployment.id,
        route_slug="broken-gateway-demo",
    )
    _stub_gateway_client(
        monkeypatch,
        load_error=GatewayUnavailableError("Gateway is unavailable: connection refused."),
    )

    response = client.post(f"/api/v1/gateway/routes/{route.id}/apply", json={})
    detail_response = client.get(f"/api/v1/gateway/routes/{route.id}")

    assert response.status_code == 503
    assert response.json()["detail"] == "Gateway is unavailable: connection refused."
    assert "traceback" not in response.text.lower()
    assert detail_response.json()["status"] == "pending"
    assert detail_response.json()["last_applied_at"] is None


@pytest.mark.parametrize(
    ("mutate_route", "expected_detail"),
    [
        (disable_gateway_route, "Disabled gateway routes cannot be applied."),
        (remove_gateway_route, "Removed gateway routes cannot be applied."),
    ],
)
def test_gateway_route_apply_returns_409_for_disabled_or_removed_routes(
    client: TestClient,
    db_session: Session,
    mutate_route,
    expected_detail: str,
) -> None:
    agent, _ = _create_agent(db_session)
    deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name=f"{uuid4().hex[:8]}-gateway-demo",
    )
    route = create_gateway_route(
        db_session,
        deployment_id=deployment.id,
        route_slug=f"route-{uuid4().hex[:8]}",
    )
    mutate_route(db_session, route.id)

    response = client.post(f"/api/v1/gateway/routes/{route.id}/apply", json={})

    assert response.status_code == 409
    assert response.json() == {"detail": expected_detail}
    assert "traceback" not in response.text.lower()


def test_gateway_config_apply_returns_503_when_gateway_is_unavailable(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    agent, _ = _create_agent(db_session)
    deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name="config-failure-demo",
    )
    route = create_gateway_route(
        db_session,
        deployment_id=deployment.id,
        route_slug="config-failure-demo",
    )
    _stub_gateway_client(
        monkeypatch,
        load_error=GatewayUnavailableError("Gateway is unavailable: connection refused."),
    )

    response = client.post("/api/v1/gateway/config/apply", json={})
    detail_response = client.get(f"/api/v1/gateway/routes/{route.id}")

    assert response.status_code == 503
    assert response.json() == {"detail": "Gateway is unavailable: connection refused."}
    assert "traceback" not in response.text.lower()
    assert "token_hash" not in response.text
    assert detail_response.json()["status"] == "pending"
    assert detail_response.json()["last_applied_at"] is None


def test_gateway_health_endpoint_returns_reachable_status(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _stub_gateway_client(
        monkeypatch,
        health=GatewayHealth(reachable=True, status="ok"),
    )

    response = client.get("/api/v1/gateway/health")

    assert response.status_code == 200
    assert response.json() == {"reachable": True, "status": "ok", "detail": None}


def test_gateway_health_endpoint_returns_503_when_unreachable(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _stub_gateway_client(
        monkeypatch,
        health=GatewayHealth(
            reachable=False,
            status="unavailable",
            detail="Gateway is unavailable: connection refused.",
        ),
    )

    response = client.get("/api/v1/gateway/health")

    assert response.status_code == 503
    assert response.json() == {
        "reachable": False,
        "status": "unavailable",
        "detail": "Gateway is unavailable: connection refused.",
    }
