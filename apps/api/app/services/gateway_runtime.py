from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from urllib import error, request
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.gateway_route import GatewayRoute
from app.services.gateway_config import generate_caddyfile
from app.services.gateway_constants import (
    GATEWAY_ROUTE_STATUS_ACTIVE,
    GATEWAY_ROUTE_STATUS_DISABLED,
    GATEWAY_ROUTE_STATUS_PENDING,
    GATEWAY_ROUTE_STATUS_REMOVED,
)
from app.services.gateway_exceptions import (
    GatewayRouteConflictError,
    GatewayRouteNotFoundError,
    GatewayUnavailableError,
)
from app.services.gateway_routes import list_gateway_routes_for_config


@dataclass(frozen=True)
class GatewayApplyResult:
    applied: bool
    route_count: int
    route_ids: list[UUID]
    applied_at: datetime


@dataclass(frozen=True)
class GatewayHealth:
    reachable: bool
    status: str
    detail: str | None = None


class CaddyAdminClient:
    def __init__(
        self,
        *,
        admin_url: str,
        gateway_health_url: str,
        timeout_seconds: float,
    ) -> None:
        self.admin_url = admin_url.rstrip("/")
        self.gateway_health_url = gateway_health_url
        self.timeout_seconds = timeout_seconds

    def load_caddyfile(self, caddyfile: str) -> None:
        load_url = f"{self.admin_url}/load?adapter=caddyfile"
        gateway_request = request.Request(
            load_url,
            data=caddyfile.encode("utf-8"),
            method="POST",
            headers={"Content-Type": "text/caddyfile"},
        )
        with self._execute(gateway_request) as response:
            response.read()

    def check_health(self) -> GatewayHealth:
        gateway_request = request.Request(self.gateway_health_url, method="GET")
        try:
            with self._execute(gateway_request) as response:
                status_code = response.getcode()
                body = response.read().decode("utf-8").strip()
        except GatewayUnavailableError as exc:
            return GatewayHealth(reachable=False, status="unavailable", detail=str(exc))

        if status_code == 200 and body == "ok":
            return GatewayHealth(reachable=True, status="ok")

        return GatewayHealth(
            reachable=False,
            status="unexpected_response",
            detail=f"Gateway returned status {status_code}.",
        )

    def _execute(self, gateway_request: request.Request):
        try:
            return request.urlopen(gateway_request, timeout=self.timeout_seconds)
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace").strip()
            raise GatewayUnavailableError(
                f"Gateway request failed with status {exc.code}."
                + (f" {detail}" if detail else "")
            ) from exc
        except error.URLError as exc:
            raise GatewayUnavailableError(f"Gateway is unavailable: {exc.reason}.") from exc


def get_caddy_admin_client() -> CaddyAdminClient:
    settings = get_settings()
    return CaddyAdminClient(
        admin_url=settings.forgebox_gateway_admin_url,
        gateway_health_url=settings.forgebox_gateway_health_url,
        timeout_seconds=settings.forgebox_gateway_request_timeout_seconds,
    )


def apply_gateway_config(db: Session, client: CaddyAdminClient | None = None) -> GatewayApplyResult:
    gateway_client = client or get_caddy_admin_client()
    routes = list_gateway_routes_for_config(db)
    caddyfile = generate_caddyfile(routes)
    gateway_client.load_caddyfile(caddyfile)

    applied_at = datetime.now(UTC)
    applied_route_ids: list[UUID] = []
    for route in routes:
        route.status = GATEWAY_ROUTE_STATUS_ACTIVE
        route.updated_at = applied_at
        route.last_applied_at = applied_at
        applied_route_ids.append(route.id)

    db.commit()
    return GatewayApplyResult(
        applied=True,
        route_count=len(applied_route_ids),
        route_ids=applied_route_ids,
        applied_at=applied_at,
    )


def apply_gateway_route(
    db: Session,
    route_id: UUID,
    client: CaddyAdminClient | None = None,
) -> GatewayRoute:
    route = _get_gateway_route_or_raise(db, route_id)
    if route.status == GATEWAY_ROUTE_STATUS_DISABLED:
        raise GatewayRouteConflictError("Disabled gateway routes cannot be applied.")
    if route.status == GATEWAY_ROUTE_STATUS_REMOVED:
        raise GatewayRouteConflictError("Removed gateway routes cannot be applied.")
    if route.status not in {GATEWAY_ROUTE_STATUS_PENDING, GATEWAY_ROUTE_STATUS_ACTIVE}:
        raise GatewayRouteConflictError("Only pending or active gateway routes can be applied.")

    apply_gateway_config(db, client=client)
    return _get_gateway_route_or_raise(db, route_id)


def check_gateway_health(client: CaddyAdminClient | None = None) -> GatewayHealth:
    gateway_client = client or get_caddy_admin_client()
    return gateway_client.check_health()


def _get_gateway_route_or_raise(db: Session, route_id: UUID) -> GatewayRoute:
    route = db.scalar(select(GatewayRoute).where(GatewayRoute.id == route_id))
    if route is None:
        raise GatewayRouteNotFoundError("Gateway route not found.")
    return route
