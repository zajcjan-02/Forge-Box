from app.core.authz import PERMISSIONS
from app.core.endpoint_permissions import (
    ACCESS_TIER_MANAGE,
    ACCESS_TIER_READ,
    AUTH_CLASSIFICATION_AGENT,
    AUTH_CLASSIFICATION_HUMAN,
    AUTH_CLASSIFICATION_PUBLIC,
    ENDPOINT_PERMISSIONS,
    get_endpoint_permission,
    iter_agent_endpoint_permissions,
    iter_application_routes,
    iter_human_endpoint_permissions,
)
from app.main import app


def test_endpoint_permission_inventory_covers_all_application_routes() -> None:
    actual_routes = iter_application_routes(app)
    declared_routes = {(entry.method, entry.path) for entry in ENDPOINT_PERMISSIONS}
    assert declared_routes == actual_routes


def test_health_endpoints_are_marked_public() -> None:
    for method, path in {
        ("GET", "/health/live"),
        ("GET", "/health/ready"),
        ("GET", "/api/v1/health/live"),
        ("GET", "/api/v1/health/ready"),
    }:
        entry = get_endpoint_permission(method, path)
        assert entry is not None
        assert entry.auth_classification == AUTH_CLASSIFICATION_PUBLIC
        assert entry.required_permission is None


def test_agent_endpoints_are_marked_agent_authenticated() -> None:
    agent_entries = list(iter_agent_endpoint_permissions())
    assert agent_entries
    for entry in agent_entries:
        assert entry.auth_classification == AUTH_CLASSIFICATION_AGENT
        assert entry.required_permission is None


def test_human_endpoints_are_mapped_to_known_permissions() -> None:
    human_entries = list(iter_human_endpoint_permissions())
    assert human_entries
    for entry in human_entries:
        assert entry.auth_classification == AUTH_CLASSIFICATION_HUMAN
        assert entry.required_permission in PERMISSIONS


def test_no_endpoint_has_unknown_auth_classification_or_empty_human_permission() -> None:
    valid_classifications = {
        AUTH_CLASSIFICATION_PUBLIC,
        AUTH_CLASSIFICATION_HUMAN,
        AUTH_CLASSIFICATION_AGENT,
    }
    for entry in ENDPOINT_PERMISSIONS:
        assert entry.auth_classification in valid_classifications
        if entry.auth_classification == AUTH_CLASSIFICATION_HUMAN:
            assert entry.required_permission
        else:
            assert entry.required_permission is None


def test_agent_endpoints_are_not_assigned_human_permissions() -> None:
    for entry in iter_agent_endpoint_permissions():
        assert entry.required_permission is None


def test_destructive_endpoints_require_manage_permissions() -> None:
    destructive_entries = [entry for entry in ENDPOINT_PERMISSIONS if entry.is_destructive]
    assert destructive_entries
    for entry in destructive_entries:
        assert entry.auth_classification == AUTH_CLASSIFICATION_HUMAN
        assert entry.access_tier == ACCESS_TIER_MANAGE
        assert entry.required_permission is not None
        assert entry.required_permission.endswith(".manage")


def test_read_endpoints_require_read_permissions() -> None:
    read_entries = [
        entry
        for entry in ENDPOINT_PERMISSIONS
        if entry.auth_classification == AUTH_CLASSIFICATION_HUMAN and entry.access_tier == ACCESS_TIER_READ
    ]
    assert read_entries
    for entry in read_entries:
        assert entry.required_permission is not None
        assert entry.required_permission.endswith(".read")
