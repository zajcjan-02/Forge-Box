import re
from typing import Any
from urllib.parse import urlsplit

from app.services.gateway_constants import (
    ALLOWED_GATEWAY_ROUTE_REQUEST_KEYS,
    FORBIDDEN_GATEWAY_ROUTE_REQUEST_KEYS,
    GATEWAY_LOCAL_BASE_URL,
    GATEWAY_PUBLIC_PATH_PREFIX,
    GATEWAY_ROUTE_SLUG_PATTERN,
    GATEWAY_ROUTE_STATUSES,
)
from app.services.gateway_exceptions import GatewayRouteValidationError

GATEWAY_ROUTE_SLUG_REGEX = re.compile(GATEWAY_ROUTE_SLUG_PATTERN)


def validate_gateway_route_status(status: str) -> None:
    if status not in GATEWAY_ROUTE_STATUSES:
        raise GatewayRouteValidationError("Unsupported gateway route status.")


def validate_gateway_route_slug(route_slug: str) -> str:
    if not isinstance(route_slug, str):
        raise GatewayRouteValidationError("route_slug must be a string.")

    candidate = route_slug.strip()
    if not candidate:
        raise GatewayRouteValidationError("route_slug is required.")

    if not GATEWAY_ROUTE_SLUG_REGEX.fullmatch(candidate):
        raise GatewayRouteValidationError(
            f"route_slug must match {GATEWAY_ROUTE_SLUG_PATTERN}."
        )

    return candidate


def build_gateway_public_path(route_slug: str) -> str:
    validated_slug = validate_gateway_route_slug(route_slug)
    return f"{GATEWAY_PUBLIC_PATH_PREFIX}/{validated_slug}"


def validate_gateway_local_base_url(base_url: str) -> str:
    if not isinstance(base_url, str):
        raise GatewayRouteValidationError("base_url must be a string.")

    candidate = base_url.strip().rstrip("/")
    if not candidate:
        raise GatewayRouteValidationError("base_url is required.")

    parsed = urlsplit(candidate)
    if parsed.scheme not in {"http", "https"}:
        raise GatewayRouteValidationError("base_url must use http or https.")
    if not parsed.netloc:
        raise GatewayRouteValidationError("base_url must include a hostname.")
    if parsed.username or parsed.password:
        raise GatewayRouteValidationError("base_url must not include credentials.")
    if parsed.path not in {"", "/"}:
        raise GatewayRouteValidationError("base_url must not include a path.")
    if parsed.query or parsed.fragment:
        raise GatewayRouteValidationError("base_url must not include query or fragment content.")

    try:
        parsed.port
    except ValueError as exc:
        raise GatewayRouteValidationError("base_url must include a valid port when a port is provided.") from exc

    return f"{parsed.scheme}://{parsed.netloc}"


def build_gateway_local_url(route_slug: str, base_url: str = GATEWAY_LOCAL_BASE_URL) -> str:
    public_path = build_gateway_public_path(route_slug)
    normalized_base_url = validate_gateway_local_base_url(base_url)
    return f"{normalized_base_url}{public_path}"


def validate_gateway_route_request_payload(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise GatewayRouteValidationError("Gateway route request payload must be a JSON object.")

    blocked_keys = sorted(FORBIDDEN_GATEWAY_ROUTE_REQUEST_KEYS.intersection(payload))
    if blocked_keys:
        raise GatewayRouteValidationError(
            f"Gateway route request field '{blocked_keys[0]}' is not allowed."
        )

    unknown_keys = sorted(set(payload) - ALLOWED_GATEWAY_ROUTE_REQUEST_KEYS)
    if unknown_keys:
        raise GatewayRouteValidationError(
            f"Gateway route request field '{unknown_keys[0]}' is not allowed."
        )

    validated_payload: dict[str, Any] = {}

    deployment_id = payload.get("deployment_id")
    if deployment_id is not None:
        if not isinstance(deployment_id, str) or not deployment_id.strip():
            raise GatewayRouteValidationError("deployment_id must be a non-empty string when provided.")
        validated_payload["deployment_id"] = deployment_id.strip()

    route_slug = payload.get("route_slug")
    if route_slug is not None:
        validated_payload["route_slug"] = validate_gateway_route_slug(route_slug)

    return validated_payload
