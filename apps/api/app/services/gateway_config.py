import ipaddress
from collections.abc import Mapping
from typing import Any
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, ValidationError, field_validator, model_validator

from app.services.gateway_constants import (
    GATEWAY_CADDY_ADMIN_BIND,
    GATEWAY_CONFIG_WARNING_COMMENT,
    GATEWAY_DERIVED_UPSTREAM_HOST,
    GATEWAY_ROUTE_STATUS_ACTIVE,
    GATEWAY_ROUTE_STATUS_PENDING,
)
from app.services.gateway_exceptions import GatewayRouteValidationError
from app.services.gateway_rules import build_gateway_public_path, validate_gateway_route_slug

ALLOWED_GATEWAY_UPSTREAM_HOSTS = {
    "localhost",
    "127.0.0.1",
    "::1",
    "host-gateway",
    "host.docker.internal",
}


class GatewayRouteConfigInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    route_slug: str
    public_path: str
    upstream_url: str
    status: str = GATEWAY_ROUTE_STATUS_PENDING

    @field_validator("route_slug")
    @classmethod
    def _validate_route_slug(cls, value: str) -> str:
        return validate_gateway_route_slug(value)

    @field_validator("public_path")
    @classmethod
    def _validate_public_path(cls, value: str) -> str:
        if not isinstance(value, str):
            raise ValueError("public_path must be a string.")

        candidate = value.strip()
        if not candidate:
            raise ValueError("public_path is required.")

        return candidate

    @field_validator("upstream_url")
    @classmethod
    def _validate_upstream_url(cls, value: str) -> str:
        return validate_gateway_upstream_url(value)

    @field_validator("status")
    @classmethod
    def _validate_status(cls, value: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("status is required.")
        return value.strip()

    @model_validator(mode="after")
    def _validate_derived_public_path(self) -> "GatewayRouteConfigInput":
        expected_public_path = build_gateway_public_path(self.route_slug)
        if self.public_path != expected_public_path:
            raise ValueError(f"public_path must equal {expected_public_path}.")
        return self


def validate_gateway_upstream_url(upstream_url: str) -> str:
    if not isinstance(upstream_url, str):
        raise GatewayRouteValidationError("upstream_url must be a string.")

    candidate = upstream_url.strip()
    if not candidate:
        raise GatewayRouteValidationError("upstream_url is required.")

    parsed = urlsplit(candidate)
    if parsed.scheme != "http":
        raise GatewayRouteValidationError("upstream_url must use http.")
    if parsed.username or parsed.password:
        raise GatewayRouteValidationError("upstream_url must not include credentials.")
    if parsed.query or parsed.fragment:
        raise GatewayRouteValidationError("upstream_url must not include query or fragment content.")
    if parsed.path not in {"", "/"}:
        raise GatewayRouteValidationError("upstream_url must not include a path.")

    hostname = parsed.hostname
    if not hostname:
        raise GatewayRouteValidationError("upstream_url must include a hostname.")

    try:
        port = parsed.port
    except ValueError as exc:
        raise GatewayRouteValidationError("upstream_url must include a valid port.") from exc

    if port is None:
        raise GatewayRouteValidationError("upstream_url must include a port.")

    if not _is_allowed_gateway_upstream_host(hostname):
        raise GatewayRouteValidationError(
            "upstream_url host is not allowed. Gateway upstreams must stay local or internal."
        )

    return f"http://{_format_gateway_upstream_netloc(hostname, port)}"


def validate_gateway_route_input(route: GatewayRouteConfigInput | dict[str, Any]) -> GatewayRouteConfigInput:
    try:
        if isinstance(route, GatewayRouteConfigInput):
            return GatewayRouteConfigInput.model_validate(route.model_dump())
        return GatewayRouteConfigInput.model_validate(route)
    except ValidationError as exc:
        error_message = exc.errors()[0]["msg"] if exc.errors() else str(exc)
        raise GatewayRouteValidationError(error_message) from exc


def generate_gateway_config_preview(
    routes: list[GatewayRouteConfigInput | dict[str, Any]],
) -> str:
    return generate_caddyfile(routes)


def generate_caddyfile(
    routes: list[GatewayRouteConfigInput | dict[str, Any] | object],
) -> str:
    validated_routes = sorted(
        (
            validate_gateway_route_input(_route_to_config_payload(route))
            for route in routes
            if _route_status_allows_caddy_output(route)
        ),
        key=lambda route: route.route_slug,
    )

    lines = [
        "{",
        f"    admin {GATEWAY_CADDY_ADMIN_BIND}",
        "    auto_https off",
        "}",
        "",
        GATEWAY_CONFIG_WARNING_COMMENT,
        ":8080 {",
        '    respond /health "ok" 200',
    ]

    for route in validated_routes:
        lines.extend(
            [
                "",
                f"    handle_path {route.public_path} {route.public_path}/* {{",
                f"        reverse_proxy {route.upstream_url}",
                "    }",
            ]
        )

    lines.append("}")
    return "\n".join(lines)


def derive_upstream_from_deployment(deployment: object) -> str:
    metadata = getattr(deployment, "metadata_json", None)
    if not isinstance(metadata, Mapping):
        raise GatewayRouteValidationError(
            "Deployment does not expose gateway-compatible HTTP metadata."
        )

    upstream_url = (
        _derive_upstream_from_runtime_metadata(metadata)
        or _derive_upstream_from_default_ports(metadata)
    )
    if upstream_url is None:
        raise GatewayRouteValidationError(
            "Deployment does not expose gateway-compatible HTTP metadata."
        )

    return validate_gateway_upstream_url(upstream_url)


def _is_allowed_gateway_upstream_host(hostname: str) -> bool:
    try:
        return ipaddress.ip_address(hostname).is_loopback
    except ValueError:
        return hostname in ALLOWED_GATEWAY_UPSTREAM_HOSTS


def _format_gateway_upstream_netloc(hostname: str, port: int) -> str:
    try:
        parsed_ip = ipaddress.ip_address(hostname)
    except ValueError:
        return f"{hostname}:{port}"

    if parsed_ip.version == 6:
        return f"[{hostname}]:{port}"

    return f"{hostname}:{port}"


def _route_to_config_payload(route: GatewayRouteConfigInput | dict[str, Any] | object) -> dict[str, Any]:
    if isinstance(route, GatewayRouteConfigInput):
        return route.model_dump()
    if isinstance(route, dict):
        return route
    return {
        "route_slug": getattr(route, "route_slug"),
        "public_path": getattr(route, "public_path"),
        "upstream_url": getattr(route, "upstream_url"),
        "status": getattr(route, "status", GATEWAY_ROUTE_STATUS_PENDING),
    }


def _route_status_allows_caddy_output(route: GatewayRouteConfigInput | dict[str, Any] | object) -> bool:
    if isinstance(route, GatewayRouteConfigInput):
        status = route.status
    elif isinstance(route, dict):
        status = route.get("status", GATEWAY_ROUTE_STATUS_PENDING)
    else:
        status = getattr(route, "status", GATEWAY_ROUTE_STATUS_PENDING)
    return status in {GATEWAY_ROUTE_STATUS_PENDING, GATEWAY_ROUTE_STATUS_ACTIVE}


def _derive_upstream_from_runtime_metadata(metadata: Mapping[str, Any]) -> str | None:
    runtime_result = metadata.get("last_runtime_result")
    if not isinstance(runtime_result, Mapping):
        return None

    details = runtime_result.get("details")
    if isinstance(details, Mapping):
        runtime_port = _extract_upstream_from_port_entries(details.get("ports"))
        if runtime_port is not None:
            return runtime_port

        details_url = details.get("url")
        if isinstance(details_url, str):
            return _canonicalize_deployment_local_url(details_url)

    runtime_url = runtime_result.get("url")
    if isinstance(runtime_url, str):
        return _canonicalize_deployment_local_url(runtime_url)

    return None


def _derive_upstream_from_default_ports(metadata: Mapping[str, Any]) -> str | None:
    return _extract_upstream_from_port_entries(metadata.get("default_ports"))


def _extract_upstream_from_port_entries(entries: Any) -> str | None:
    if not isinstance(entries, list):
        return None

    normalized_entries = [entry for entry in entries if isinstance(entry, Mapping)]
    preferred_entries = [
        *[entry for entry in normalized_entries if str(entry.get("name", "")).strip().lower() == "http"],
        *[entry for entry in normalized_entries if str(entry.get("name", "")).strip().lower() != "http"],
    ]

    for entry in preferred_entries:
        url = entry.get("url")
        if isinstance(url, str):
            return _canonicalize_deployment_local_url(url)

        host_port = _coerce_port(entry.get("host_port"))
        if host_port is not None:
            return f"http://{GATEWAY_DERIVED_UPSTREAM_HOST}:{host_port}"

    return None


def _canonicalize_deployment_local_url(local_url: str) -> str:
    parsed = urlsplit(local_url.strip())
    if parsed.scheme != "http":
        raise GatewayRouteValidationError("Deployment HTTP metadata must use http.")
    if parsed.username or parsed.password:
        raise GatewayRouteValidationError("Deployment HTTP metadata must not include credentials.")
    if parsed.path not in {"", "/"}:
        raise GatewayRouteValidationError("Deployment HTTP metadata must not include a path.")
    if parsed.query or parsed.fragment:
        raise GatewayRouteValidationError("Deployment HTTP metadata must not include query or fragment content.")
    if parsed.hostname is None:
        raise GatewayRouteValidationError("Deployment HTTP metadata must include a hostname.")
    try:
        port = parsed.port
    except ValueError as exc:
        raise GatewayRouteValidationError("Deployment HTTP metadata must include a valid port.") from exc
    if port is None:
        raise GatewayRouteValidationError("Deployment HTTP metadata must include a port.")
    return f"http://{GATEWAY_DERIVED_UPSTREAM_HOST}:{port}"


def _coerce_port(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if 1 <= value <= 65535 else None
    if isinstance(value, str) and value.strip().isdigit():
        parsed = int(value.strip())
        return parsed if 1 <= parsed <= 65535 else None
    return None
