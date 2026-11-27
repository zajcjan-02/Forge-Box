from app.core.authz import (
    PERMISSION_DEPLOYMENTS_MANAGE,
    PERMISSION_HEALTH_MANAGE,
    PERMISSION_HEALTH_READ,
    PERMISSION_JOBS_MANAGE,
    PERMISSION_RESTORES_MANAGE,
    PERMISSION_SECRETS_MANAGE,
    PERMISSION_USERS_MANAGE,
    PERMISSION_WILDCARD,
    ROLE_ADMIN,
    ROLE_OPERATOR,
    ROLE_PERMISSIONS,
    ROLE_VIEWER,
    get_permissions_for_role,
    has_permission,
)


def test_admin_has_all_known_permissions_via_wildcard() -> None:
    assert get_permissions_for_role(ROLE_ADMIN) == frozenset({PERMISSION_WILDCARD})
    assert has_permission(ROLE_ADMIN, PERMISSION_DEPLOYMENTS_MANAGE) is True


def test_operator_has_expected_manage_permissions() -> None:
    assert has_permission(ROLE_OPERATOR, PERMISSION_DEPLOYMENTS_MANAGE) is True
    assert has_permission(ROLE_OPERATOR, PERMISSION_HEALTH_MANAGE) is True
    assert has_permission(ROLE_OPERATOR, PERMISSION_JOBS_MANAGE) is True
    assert has_permission(ROLE_OPERATOR, PERMISSION_RESTORES_MANAGE) is True
    assert has_permission(ROLE_OPERATOR, PERMISSION_SECRETS_MANAGE) is True


def test_operator_cannot_manage_users() -> None:
    assert has_permission(ROLE_OPERATOR, PERMISSION_USERS_MANAGE) is False


def test_viewer_has_read_permissions_only() -> None:
    viewer_permissions = get_permissions_for_role(ROLE_VIEWER)
    assert viewer_permissions
    assert PERMISSION_HEALTH_READ in viewer_permissions
    assert all(permission.endswith(".read") for permission in viewer_permissions)


def test_viewer_does_not_have_manage_permissions() -> None:
    assert has_permission(ROLE_VIEWER, PERMISSION_DEPLOYMENTS_MANAGE) is False
    assert has_permission(ROLE_VIEWER, PERMISSION_USERS_MANAGE) is False


def test_unknown_role_has_no_permissions() -> None:
    assert get_permissions_for_role("unknown-role") == frozenset()
    assert has_permission("unknown-role", PERMISSION_DEPLOYMENTS_MANAGE) is False


def test_unknown_permission_is_denied_even_for_admin() -> None:
    assert has_permission(ROLE_ADMIN, "unknown.permission") is False


def test_role_permission_matrix_is_centralized() -> None:
    assert set(ROLE_PERMISSIONS) == {ROLE_ADMIN, ROLE_OPERATOR, ROLE_VIEWER}
