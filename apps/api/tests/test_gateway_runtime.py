from datetime import UTC, datetime
from types import SimpleNamespace
from urllib import error
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.agent import Agent
from app.models.node import Node
from app.services.app_templates import create_template_deployment_job
from app.services.gateway_constants import (
    GATEWAY_ROUTE_STATUS_ACTIVE,
    GATEWAY_ROUTE_STATUS_DISABLED,
    GATEWAY_ROUTE_STATUS_REMOVED,
)
from app.services.gateway_exceptions import GatewayRouteConflictError, GatewayUnavailableError
from app.services.gateway_routes import create_gateway_route, disable_gateway_route, remove_gateway_route
from app.services.gateway_runtime import (
    CaddyAdminClient,
    GatewayHealth,
    apply_gateway_config,
    apply_gateway_route,
    check_gateway_health,
    get_caddy_admin_client,
)
from app.services.token_utils import hash_token


def _create_agent(
    db_session: Session,
    *,
    name: str = "runtime-agent",
    status: str = "online",
) -> tuple[Agent, str]:
    now = datetime(2026, 5, 26, 11, 0, tzinfo=UTC)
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


class RecordingGatewayClient:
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


class _FakeHttpResponse:
    def __init__(self, *, status_code: int = 200, body: str = "") -> None:
        self._status_code = status_code
        self._body = body

    def __enter__(self) -> "_FakeHttpResponse":
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        return False

    def getcode(self) -> int:
        return self._status_code

    def read(self) -> bytes:
        return self._body.encode("utf-8")


def test_caddy_admin_client_posts_caddyfile_to_internal_admin_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}

    def fake_urlopen(gateway_request, timeout):
        captured["url"] = gateway_request.full_url
        captured["method"] = gateway_request.get_method()
        captured["data"] = gateway_request.data.decode("utf-8")
        captured["headers"] = {
            key.lower(): value
            for key, value in gateway_request.header_items()
        }
        captured["timeout"] = timeout
        return _FakeHttpResponse()

    client = CaddyAdminClient(
        admin_url="http://gateway:2019",
        gateway_health_url="http://gateway:8080/health",
        timeout_seconds=4.5,
    )
    monkeypatch.setattr("app.services.gateway_runtime.request.urlopen", fake_urlopen)

    client.load_caddyfile(":8080 {\n    respond /health \"ok\" 200\n}")

    assert captured == {
        "url": "http://gateway:2019/load?adapter=caddyfile",
        "method": "POST",
        "data": ':8080 {\n    respond /health "ok" 200\n}',
        "headers": {"content-type": "text/caddyfile"},
        "timeout": 4.5,
    }


def test_apply_gateway_route_marks_route_active_and_updates_last_applied_at(
    db_session: Session,
) -> None:
    agent, _ = _create_agent(db_session)
    deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name="apply-runtime-demo",
    )
    route = create_gateway_route(
        db_session,
        deployment_id=deployment.id,
        route_slug="apply-runtime-demo",
    )
    client = RecordingGatewayClient()

    updated_route = apply_gateway_route(db_session, route.id, client=client)

    assert updated_route.status == GATEWAY_ROUTE_STATUS_ACTIVE
    assert updated_route.last_applied_at is not None
    assert "handle_path /apps/apply-runtime-demo /apps/apply-runtime-demo/* {" in client.loaded_caddyfiles[0]


def test_apply_gateway_config_marks_pending_and_active_routes_and_excludes_disabled_or_removed(
    db_session: Session,
) -> None:
    agent, _ = _create_agent(db_session)
    active_deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name="active-route-demo",
    )
    pending_deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name="pending-route-demo",
    )
    disabled_deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name="disabled-route-demo",
    )
    removed_deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name="removed-route-demo",
    )

    active_route = create_gateway_route(
        db_session,
        deployment_id=active_deployment.id,
        route_slug="active-route-demo",
    )
    active_route.status = GATEWAY_ROUTE_STATUS_ACTIVE
    db_session.commit()
    db_session.refresh(active_route)

    pending_route = create_gateway_route(
        db_session,
        deployment_id=pending_deployment.id,
        route_slug="pending-route-demo",
    )
    disabled_route = create_gateway_route(
        db_session,
        deployment_id=disabled_deployment.id,
        route_slug="disabled-route-demo",
    )
    removed_route = create_gateway_route(
        db_session,
        deployment_id=removed_deployment.id,
        route_slug="removed-route-demo",
    )
    disable_gateway_route(db_session, disabled_route.id)
    remove_gateway_route(db_session, removed_route.id)

    client = RecordingGatewayClient()
    result = apply_gateway_config(db_session, client=client)

    db_session.refresh(active_route)
    db_session.refresh(pending_route)
    db_session.refresh(disabled_route)
    db_session.refresh(removed_route)

    assert result.applied is True
    assert result.route_count == 2
    assert set(result.route_ids) == {active_route.id, pending_route.id}
    assert active_route.status == GATEWAY_ROUTE_STATUS_ACTIVE
    assert pending_route.status == GATEWAY_ROUTE_STATUS_ACTIVE
    assert active_route.last_applied_at is not None
    assert pending_route.last_applied_at is not None
    assert disabled_route.status == GATEWAY_ROUTE_STATUS_DISABLED
    assert removed_route.status == GATEWAY_ROUTE_STATUS_REMOVED
    assert disabled_route.last_applied_at is None
    assert removed_route.last_applied_at is None
    assert "active-route-demo" in client.loaded_caddyfiles[0]
    assert "pending-route-demo" in client.loaded_caddyfiles[0]
    assert "disabled-route-demo" not in client.loaded_caddyfiles[0]
    assert "removed-route-demo" not in client.loaded_caddyfiles[0]


@pytest.mark.parametrize(
    ("status", "mutate_route"),
    [
        (
            GATEWAY_ROUTE_STATUS_DISABLED,
            lambda db_session, route_id: disable_gateway_route(db_session, route_id),
        ),
        (
            GATEWAY_ROUTE_STATUS_REMOVED,
            lambda db_session, route_id: remove_gateway_route(db_session, route_id),
        ),
    ],
)
def test_apply_gateway_route_rejects_disabled_or_removed_routes(
    db_session: Session,
    status: str,
    mutate_route,
) -> None:
    agent, _ = _create_agent(db_session)
    deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name=f"{status}-apply-demo",
    )
    route = create_gateway_route(
        db_session,
        deployment_id=deployment.id,
        route_slug=f"{status}-apply-demo",
    )
    mutate_route(db_session, route.id)

    with pytest.raises(GatewayRouteConflictError):
        apply_gateway_route(db_session, route.id, client=RecordingGatewayClient())


def test_gateway_unavailable_error_is_raised_for_config_apply(
    db_session: Session,
) -> None:
    agent, _ = _create_agent(db_session)
    deployment, _ = create_template_deployment_job(
        db_session,
        template_id="whoami",
        agent_id=agent.id,
        deployment_name="unavailable-gateway-demo",
    )
    create_gateway_route(
        db_session,
        deployment_id=deployment.id,
        route_slug="unavailable-gateway-demo",
    )

    with pytest.raises(GatewayUnavailableError):
        apply_gateway_config(
            db_session,
            client=RecordingGatewayClient(
                load_error=GatewayUnavailableError("Gateway is unavailable: connection refused.")
            ),
        )


def test_get_caddy_admin_client_uses_internal_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("FORGEBOX_GATEWAY_ADMIN_URL", "http://gateway:2019")
    monkeypatch.setenv("FORGEBOX_GATEWAY_INTERNAL_URL", "http://gateway:8080")
    monkeypatch.setenv("FORGEBOX_GATEWAY_REQUEST_TIMEOUT_SECONDS", "4.5")
    get_settings.cache_clear()

    client = get_caddy_admin_client()

    assert client.admin_url == "http://gateway:2019"
    assert client.gateway_health_url == "http://gateway:8080/health"
    assert client.timeout_seconds == 4.5
    get_settings.cache_clear()


def test_check_gateway_health_handles_reachable_and_unreachable_gateway(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = CaddyAdminClient(
        admin_url="http://gateway:2019",
        gateway_health_url="http://gateway:8080/health",
        timeout_seconds=3.0,
    )

    monkeypatch.setattr(
        "app.services.gateway_runtime.request.urlopen",
        lambda gateway_request, timeout: _FakeHttpResponse(status_code=200, body="ok"),
    )
    reachable = check_gateway_health(client=client)

    monkeypatch.setattr(
        "app.services.gateway_runtime.request.urlopen",
        lambda gateway_request, timeout: (_ for _ in ()).throw(error.URLError("connection refused")),
    )
    unavailable = check_gateway_health(client=client)

    assert reachable == GatewayHealth(reachable=True, status="ok", detail=None)
    assert unavailable == GatewayHealth(
        reachable=False,
        status="unavailable",
        detail="Gateway is unavailable: connection refused.",
    )
