from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.gateway_route import GatewayRoute
from app.services.deployment_constants import DEPLOYMENT_STATUS_REMOVED
from app.services.deployment_exceptions import DeploymentConflictError, DeploymentNotFoundError
from app.services.deployment_rules import sanitize_deployment_metadata
from app.services.deployments import get_deployment
from app.services.gateway_config import derive_upstream_from_deployment, generate_caddyfile
from app.services.gateway_constants import (
    GATEWAY_ROUTE_STATUS_ACTIVE,
    GATEWAY_ROUTE_STATUS_DISABLED,
    GATEWAY_ROUTE_STATUS_PENDING,
    GATEWAY_ROUTE_STATUS_REMOVED,
)
from app.services.gateway_exceptions import (
    GatewayRouteConflictError,
    GatewayRouteNotFoundError,
)
from app.services.gateway_rules import (
    build_gateway_local_url,
    build_gateway_public_path,
    validate_gateway_route_request_payload,
    validate_gateway_route_slug,
    validate_gateway_route_status,
)

CONFIG_INCLUDED_GATEWAY_ROUTE_STATUSES = {
    GATEWAY_ROUTE_STATUS_PENDING,
    GATEWAY_ROUTE_STATUS_ACTIVE,
}


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _base_gateway_route_query():
    return select(GatewayRoute)


def _get_gateway_route_or_raise(db: Session, route_id: UUID) -> GatewayRoute:
    route = db.scalar(_base_gateway_route_query().where(GatewayRoute.id == route_id))
    if route is None:
        raise GatewayRouteNotFoundError("Gateway route not found.")
    return route


def _ensure_deployment_exists(db: Session, deployment_id: UUID):
    deployment = get_deployment(db, deployment_id)
    if deployment is None:
        raise DeploymentNotFoundError("Deployment not found.")
    return deployment


def _find_pending_or_active_slug_conflict(
    db: Session,
    *,
    route_slug: str,
    exclude_route_id: UUID | None = None,
) -> GatewayRoute | None:
    query = _base_gateway_route_query().where(
        GatewayRoute.route_slug == route_slug,
        GatewayRoute.status.in_(CONFIG_INCLUDED_GATEWAY_ROUTE_STATUSES),
    )
    if exclude_route_id is not None:
        query = query.where(GatewayRoute.id != exclude_route_id)
    return db.scalar(query.limit(1))


def list_gateway_routes(db: Session) -> list[GatewayRoute]:
    query = _base_gateway_route_query().order_by(
        GatewayRoute.created_at.desc(),
        GatewayRoute.updated_at.desc(),
        GatewayRoute.id.desc(),
    )
    return list(db.scalars(query).all())


def list_gateway_routes_for_config(db: Session) -> list[GatewayRoute]:
    query = _base_gateway_route_query().where(
        GatewayRoute.status.in_(CONFIG_INCLUDED_GATEWAY_ROUTE_STATUSES)
    ).order_by(
        GatewayRoute.route_slug.asc(),
        GatewayRoute.created_at.asc(),
        GatewayRoute.id.asc(),
    )
    return list(db.scalars(query).all())


def get_gateway_route(db: Session, route_id: UUID) -> GatewayRoute | None:
    return db.scalar(_base_gateway_route_query().where(GatewayRoute.id == route_id))


def create_gateway_route(
    db: Session,
    *,
    deployment_id: UUID,
    route_slug: str,
) -> GatewayRoute:
    deployment = _ensure_deployment_exists(db, deployment_id)
    if deployment.status == DEPLOYMENT_STATUS_REMOVED:
        raise DeploymentConflictError("Removed deployments cannot receive gateway routes.")

    payload = validate_gateway_route_request_payload({"route_slug": route_slug})
    validated_slug = validate_gateway_route_slug(str(payload["route_slug"]))

    if _find_pending_or_active_slug_conflict(db, route_slug=validated_slug) is not None:
        raise GatewayRouteConflictError("An active or pending gateway route with this slug already exists.")

    public_path = build_gateway_public_path(validated_slug)
    local_url = build_gateway_local_url(validated_slug)
    upstream_url = derive_upstream_from_deployment(deployment)
    now = _utc_now()
    route = GatewayRoute(
        deployment_id=deployment.id,
        node_id=deployment.node_id,
        agent_id=deployment.agent_id,
        route_slug=validated_slug,
        public_path=public_path,
        local_url=local_url,
        upstream_url=upstream_url,
        status=GATEWAY_ROUTE_STATUS_PENDING,
        metadata_json=sanitize_deployment_metadata(
            {
                "deployment_name": deployment.name,
                "runtime_deployment_id": deployment.runtime_deployment_id,
            }
        ),
        created_at=now,
        updated_at=now,
        last_applied_at=None,
        disabled_at=None,
        removed_at=None,
    )
    db.add(route)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise GatewayRouteConflictError("An active or pending gateway route with this slug already exists.") from exc
    return _get_gateway_route_or_raise(db, route.id)


def disable_gateway_route(db: Session, route_id: UUID) -> GatewayRoute:
    route = _get_gateway_route_or_raise(db, route_id)
    if route.status == GATEWAY_ROUTE_STATUS_REMOVED:
        raise GatewayRouteConflictError("Removed gateway routes cannot be disabled.")
    if route.status == GATEWAY_ROUTE_STATUS_DISABLED:
        raise GatewayRouteConflictError("Gateway route is already disabled.")

    now = _utc_now()
    route.status = GATEWAY_ROUTE_STATUS_DISABLED
    route.updated_at = now
    route.disabled_at = now
    db.commit()
    return _get_gateway_route_or_raise(db, route.id)


def remove_gateway_route(db: Session, route_id: UUID) -> GatewayRoute:
    route = _get_gateway_route_or_raise(db, route_id)
    if route.status == GATEWAY_ROUTE_STATUS_REMOVED:
        raise GatewayRouteConflictError("Gateway route is already removed.")

    now = _utc_now()
    route.status = GATEWAY_ROUTE_STATUS_REMOVED
    route.updated_at = now
    route.removed_at = now
    db.commit()
    return _get_gateway_route_or_raise(db, route.id)


def build_gateway_config_preview(db: Session) -> tuple[str, int]:
    routes = list_gateway_routes_for_config(db)
    for route in routes:
        validate_gateway_route_status(route.status)
    return generate_caddyfile(routes), len(routes)
