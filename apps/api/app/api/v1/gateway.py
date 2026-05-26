from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Body, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.api.v1.error_utils import raise_job_api_error
from app.db.session import get_db_session
from app.models.gateway_route import GatewayRoute
from app.schemas.gateway import (
    GatewayConfigApplyRead,
    GatewayConfigPreviewRead,
    GatewayHealthRead,
    GatewayRouteMutationRequest,
    GatewayRouteRead,
)
from app.services.gateway_runtime import (
    apply_gateway_config,
    apply_gateway_route,
    check_gateway_health,
)
from app.services.gateway_routes import (
    build_gateway_config_preview,
    disable_gateway_route,
    get_gateway_route,
    list_gateway_routes,
    remove_gateway_route,
)

router = APIRouter(prefix="/gateway", tags=["gateway"])


@router.get("/routes", response_model=list[GatewayRouteRead])
def list_gateway_routes_endpoint(
    db: Annotated[Session, Depends(get_db_session)],
) -> list[GatewayRoute]:
    try:
        return list_gateway_routes(db)
    except Exception as exc:
        raise_job_api_error(exc)


@router.get("/routes/{route_id}", response_model=GatewayRouteRead)
def get_gateway_route_endpoint(
    route_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
) -> GatewayRouteRead:
    route = get_gateway_route(db, route_id)
    if route is None:
        raise HTTPException(status_code=404, detail="Gateway route not found.")
    return GatewayRouteRead.model_validate(route)


@router.post("/routes/{route_id}/disable", response_model=GatewayRouteRead)
def disable_gateway_route_endpoint(
    route_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
    payload: GatewayRouteMutationRequest | None = Body(default=None),
) -> GatewayRouteRead:
    del payload
    try:
        return GatewayRouteRead.model_validate(disable_gateway_route(db, route_id))
    except Exception as exc:
        raise_job_api_error(exc)


@router.post("/routes/{route_id}/remove", response_model=GatewayRouteRead)
def remove_gateway_route_endpoint(
    route_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
    payload: GatewayRouteMutationRequest | None = Body(default=None),
) -> GatewayRouteRead:
    del payload
    try:
        return GatewayRouteRead.model_validate(remove_gateway_route(db, route_id))
    except Exception as exc:
        raise_job_api_error(exc)


@router.get("/config/preview", response_model=GatewayConfigPreviewRead)
def get_gateway_config_preview_endpoint(
    db: Annotated[Session, Depends(get_db_session)],
) -> GatewayConfigPreviewRead:
    try:
        caddyfile, route_count = build_gateway_config_preview(db)
        return GatewayConfigPreviewRead(caddyfile=caddyfile, route_count=route_count)
    except Exception as exc:
        raise_job_api_error(exc)


@router.post("/routes/{route_id}/apply", response_model=GatewayRouteRead)
def apply_gateway_route_endpoint(
    route_id: UUID,
    db: Annotated[Session, Depends(get_db_session)],
    payload: GatewayRouteMutationRequest | None = Body(default=None),
) -> GatewayRouteRead:
    del payload
    try:
        return GatewayRouteRead.model_validate(apply_gateway_route(db, route_id))
    except Exception as exc:
        raise_job_api_error(exc)


@router.post("/config/apply", response_model=GatewayConfigApplyRead)
def apply_gateway_config_endpoint(
    db: Annotated[Session, Depends(get_db_session)],
    payload: GatewayRouteMutationRequest | None = Body(default=None),
) -> GatewayConfigApplyRead:
    del payload
    try:
        result = apply_gateway_config(db)
        return GatewayConfigApplyRead(
            applied=result.applied,
            route_count=result.route_count,
            route_ids=result.route_ids,
            applied_at=result.applied_at,
        )
    except Exception as exc:
        raise_job_api_error(exc)


@router.get("/health", response_model=GatewayHealthRead)
def get_gateway_health_endpoint(
    response: Response,
) -> GatewayHealthRead:
    health = check_gateway_health()
    if not health.reachable:
        response.status_code = 503
    return GatewayHealthRead(
        reachable=health.reachable,
        status=health.status,
        detail=health.detail,
    )
