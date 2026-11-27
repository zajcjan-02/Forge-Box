from types import SimpleNamespace

import pytest

from app.services.gateway_config import (
    GatewayRouteConfigInput,
    derive_upstream_from_deployment,
    generate_caddyfile,
    generate_gateway_config_preview,
    validate_gateway_route_input,
    validate_gateway_upstream_url,
)
from app.services.gateway_constants import GATEWAY_LOCAL_BASE_URL
from app.services.gateway_exceptions import GatewayRouteValidationError
from app.services.gateway_rules import (
    build_gateway_local_url,
    build_gateway_public_path,
    validate_gateway_local_base_url,
    validate_gateway_route_request_payload,
    validate_gateway_route_slug,
    validate_gateway_route_status,
)


@pytest.mark.parametrize("route_slug", ["whoami-demo", "my-app-1", "forgebox-test"])
def test_valid_gateway_route_slugs_are_accepted(route_slug: str) -> None:
    assert validate_gateway_route_slug(route_slug) == route_slug


@pytest.mark.parametrize(
    "route_slug",
    [
        "Whoami",
        "app_name",
        "app.name",
        "app/name",
        "../etc/passwd",
        "bad;rm-rf",
        "-app",
        "app-",
        "a",
    ],
)
def test_invalid_gateway_route_slugs_are_rejected(route_slug: str) -> None:
    with pytest.raises(GatewayRouteValidationError):
        validate_gateway_route_slug(route_slug)


def test_gateway_route_statuses_are_validated() -> None:
    validate_gateway_route_status("pending")
    validate_gateway_route_status("active")
    validate_gateway_route_status("disabled")
    validate_gateway_route_status("failed")
    validate_gateway_route_status("removed")
    validate_gateway_route_status("unknown")

    with pytest.raises(GatewayRouteValidationError):
        validate_gateway_route_status("applying")


def test_gateway_public_path_is_derived_from_validated_slug() -> None:
    assert build_gateway_public_path("whoami-demo") == "/apps/whoami-demo"


def test_gateway_local_url_is_derived_from_validated_slug() -> None:
    assert (
        build_gateway_local_url("whoami-demo")
        == f"{GATEWAY_LOCAL_BASE_URL}/apps/whoami-demo"
    )


@pytest.mark.parametrize("route_slug", ["../etc/passwd", "app/name", "app.name", "App", "bad;rm-rf"])
def test_gateway_public_path_rejects_unsafe_route_slugs(route_slug: str) -> None:
    with pytest.raises(GatewayRouteValidationError):
        build_gateway_public_path(route_slug)


def test_gateway_local_base_url_must_be_clean() -> None:
    assert validate_gateway_local_base_url("http://localhost:8080/") == GATEWAY_LOCAL_BASE_URL

    with pytest.raises(GatewayRouteValidationError):
        validate_gateway_local_base_url("http://localhost:8080/apps")


@pytest.mark.parametrize(
    "payload",
    [
        {"target_url": "http://169.254.169.254"},
        {"upstream_url": "http://evil.example.com:8080"},
        {"caddy_config": "reverse_proxy http://evil"},
        {"caddyfile": ":8080 { reverse_proxy http://evil }"},
        {"reverse_proxy": "http://evil"},
        {"command": "sh"},
        {"shell": "bash"},
    ],
)
def test_gateway_route_request_payload_rejects_forbidden_keys(payload: dict[str, object]) -> None:
    with pytest.raises(GatewayRouteValidationError):
        validate_gateway_route_request_payload(payload)


def test_gateway_route_request_payload_returns_canonical_safe_values() -> None:
    assert validate_gateway_route_request_payload(
        {"deployment_id": " deployment-1 ", "route_slug": " whoami-demo "}
    ) == {
        "deployment_id": "deployment-1",
        "route_slug": "whoami-demo",
    }


def test_gateway_route_request_payload_rejects_unknown_keys() -> None:
    with pytest.raises(GatewayRouteValidationError):
        validate_gateway_route_request_payload({"public_path": "/apps/whoami-demo"})


@pytest.mark.parametrize(
    "upstream_url",
    [
        "http://127.0.0.1:18081",
        "http://localhost:18081",
        "http://host.docker.internal:18081",
        "http://host-gateway:18081",
    ],
)
def test_gateway_upstream_url_accepts_safe_local_or_internal_targets(upstream_url: str) -> None:
    assert validate_gateway_upstream_url(upstream_url) == upstream_url


@pytest.mark.parametrize(
    "upstream_url",
    [
        "https://localhost:18081",
        "http://169.254.169.254:80",
        "http://evil.example.com:8080",
        "http://whoami-demo:80",
        "http://localhost",
        "http://localhost:8080/admin",
        "http://user:pass@localhost:8080",
        "http://localhost:8080?token=secret",
    ],
)
def test_gateway_upstream_url_rejects_arbitrary_or_unsafe_values(upstream_url: str) -> None:
    with pytest.raises(GatewayRouteValidationError):
        validate_gateway_upstream_url(upstream_url)


def test_gateway_route_input_requires_derived_public_path() -> None:
    with pytest.raises(GatewayRouteValidationError):
        validate_gateway_route_input(
            {
                "route_slug": "whoami-demo",
                "public_path": "/apps/not-whoami-demo",
                "upstream_url": "http://127.0.0.1:18081",
            }
        )


def test_gateway_upstream_can_be_derived_from_runtime_url_metadata() -> None:
    deployment = SimpleNamespace(
        metadata_json={
            "last_runtime_result": {
                "details": {
                    "url": "http://localhost:18080",
                }
            }
        }
    )

    assert derive_upstream_from_deployment(deployment) == "http://host.docker.internal:18080"


def test_gateway_upstream_can_be_derived_from_runtime_port_entries() -> None:
    deployment = SimpleNamespace(
        metadata_json={
            "last_runtime_result": {
                "details": {
                    "ports": [
                        {
                            "name": "http",
                            "url": "http://127.0.0.1:18081",
                        }
                    ]
                }
            }
        }
    )

    assert derive_upstream_from_deployment(deployment) == "http://host.docker.internal:18081"


def test_gateway_upstream_can_be_derived_from_default_ports_metadata() -> None:
    deployment = SimpleNamespace(
        metadata_json={
            "default_ports": [
                {
                    "name": "http",
                    "container_port": 80,
                    "host_port": 18081,
                    "protocol": "tcp",
                }
            ]
        }
    )

    assert derive_upstream_from_deployment(deployment) == "http://host.docker.internal:18081"


def test_gateway_upstream_derivation_rejects_deployment_without_http_metadata() -> None:
    with pytest.raises(GatewayRouteValidationError):
        derive_upstream_from_deployment(SimpleNamespace(metadata_json={}))


def test_generate_caddyfile_is_deterministic_and_excludes_disabled_or_removed_routes() -> None:
    preview = generate_caddyfile(
        [
            {
                "route_slug": "zeta-demo",
                "public_path": "/apps/zeta-demo",
                "upstream_url": "http://host.docker.internal:18082",
                "status": "pending",
            },
            {
                "route_slug": "disabled-demo",
                "public_path": "/apps/disabled-demo",
                "upstream_url": "http://host.docker.internal:18090",
                "status": "disabled",
            },
            GatewayRouteConfigInput(
                route_slug="alpha-demo",
                public_path="/apps/alpha-demo",
                upstream_url="http://host.docker.internal:18081",
                status="active",
            ),
            {
                "route_slug": "removed-demo",
                "public_path": "/apps/removed-demo",
                "upstream_url": "http://host.docker.internal:18091",
                "status": "removed",
            },
        ]
    )

    assert preview == generate_gateway_config_preview(
        [
            GatewayRouteConfigInput(
                route_slug="alpha-demo",
                public_path="/apps/alpha-demo",
                upstream_url="http://host.docker.internal:18081",
                status="active",
            ),
            {
                "route_slug": "zeta-demo",
                "public_path": "/apps/zeta-demo",
                "upstream_url": "http://host.docker.internal:18082",
                "status": "pending",
            },
        ]
    )
    assert preview == "\n".join(
        [
            "{",
            "    admin 0.0.0.0:2019",
            "    auto_https off",
            "}",
            "",
            "# Generated by ForgeBox. Do not edit manually.",
            ":8080 {",
            '    respond /health "ok" 200',
            "",
            "    handle_path /apps/alpha-demo /apps/alpha-demo/* {",
            "        reverse_proxy http://host.docker.internal:18081",
            "    }",
            "",
            "    handle_path /apps/zeta-demo /apps/zeta-demo/* {",
            "        reverse_proxy http://host.docker.internal:18082",
            "    }",
            "}",
        ]
    )


def test_gateway_caddyfile_generation_rejects_invalid_route_inputs() -> None:
    with pytest.raises(GatewayRouteValidationError):
        generate_caddyfile(
            [
                {
                    "route_slug": "whoami-demo",
                    "public_path": "/apps/whoami-demo",
                    "upstream_url": "http://evil.example.com:8080",
                    "status": "pending",
                }
            ]
        )
