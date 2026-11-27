from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType

ROLE_ADMIN = "admin"
ROLE_OPERATOR = "operator"
ROLE_VIEWER = "viewer"

ROLES = frozenset(
    {
        ROLE_ADMIN,
        ROLE_OPERATOR,
        ROLE_VIEWER,
    }
)

PERMISSION_WILDCARD = "*"

PERMISSION_SYSTEM_READ = "system.read"
PERMISSION_NODES_READ = "nodes.read"
PERMISSION_NODES_MANAGE = "nodes.manage"
PERMISSION_AGENTS_READ = "agents.read"
PERMISSION_AGENTS_MANAGE = "agents.manage"
PERMISSION_AGENT_JOIN_TOKENS_MANAGE = "agent_join_tokens.manage"
PERMISSION_JOBS_READ = "jobs.read"
PERMISSION_JOBS_MANAGE = "jobs.manage"
PERMISSION_DEPLOYMENTS_READ = "deployments.read"
PERMISSION_DEPLOYMENTS_MANAGE = "deployments.manage"
PERMISSION_TEMPLATES_READ = "templates.read"
PERMISSION_TEMPLATES_DEPLOY = "templates.deploy"
PERMISSION_GATEWAY_READ = "gateway.read"
PERMISSION_GATEWAY_MANAGE = "gateway.manage"
PERMISSION_HEALTH_READ = "health.read"
PERMISSION_HEALTH_MANAGE = "health.manage"
PERMISSION_BACKUPS_READ = "backups.read"
PERMISSION_BACKUPS_MANAGE = "backups.manage"
PERMISSION_RESTORES_READ = "restores.read"
PERMISSION_RESTORES_MANAGE = "restores.manage"
PERMISSION_SECRETS_MANAGE = "secrets.manage"
PERMISSION_USERS_READ = "users.read"
PERMISSION_USERS_MANAGE = "users.manage"
PERMISSION_AUDIT_READ = "audit.read"

PERMISSIONS = frozenset(
    {
        PERMISSION_SYSTEM_READ,
        PERMISSION_NODES_READ,
        PERMISSION_NODES_MANAGE,
        PERMISSION_AGENTS_READ,
        PERMISSION_AGENTS_MANAGE,
        PERMISSION_AGENT_JOIN_TOKENS_MANAGE,
        PERMISSION_JOBS_READ,
        PERMISSION_JOBS_MANAGE,
        PERMISSION_DEPLOYMENTS_READ,
        PERMISSION_DEPLOYMENTS_MANAGE,
        PERMISSION_TEMPLATES_READ,
        PERMISSION_TEMPLATES_DEPLOY,
        PERMISSION_GATEWAY_READ,
        PERMISSION_GATEWAY_MANAGE,
        PERMISSION_HEALTH_READ,
        PERMISSION_HEALTH_MANAGE,
        PERMISSION_BACKUPS_READ,
        PERMISSION_BACKUPS_MANAGE,
        PERMISSION_RESTORES_READ,
        PERMISSION_RESTORES_MANAGE,
        PERMISSION_SECRETS_MANAGE,
        PERMISSION_USERS_READ,
        PERMISSION_USERS_MANAGE,
        PERMISSION_AUDIT_READ,
    }
)

ROLE_PERMISSIONS: Mapping[str, frozenset[str]] = MappingProxyType(
    {
        ROLE_ADMIN: frozenset({PERMISSION_WILDCARD}),
        ROLE_OPERATOR: frozenset(
            {
                PERMISSION_SYSTEM_READ,
                PERMISSION_NODES_READ,
                PERMISSION_AGENTS_READ,
                PERMISSION_AGENTS_MANAGE,
                PERMISSION_AGENT_JOIN_TOKENS_MANAGE,
                PERMISSION_JOBS_READ,
                PERMISSION_JOBS_MANAGE,
                PERMISSION_DEPLOYMENTS_READ,
                PERMISSION_DEPLOYMENTS_MANAGE,
                PERMISSION_TEMPLATES_READ,
                PERMISSION_TEMPLATES_DEPLOY,
                PERMISSION_GATEWAY_READ,
                PERMISSION_GATEWAY_MANAGE,
                PERMISSION_HEALTH_READ,
                PERMISSION_HEALTH_MANAGE,
                PERMISSION_BACKUPS_READ,
                PERMISSION_BACKUPS_MANAGE,
                PERMISSION_RESTORES_READ,
                PERMISSION_RESTORES_MANAGE,
                PERMISSION_SECRETS_MANAGE,
                PERMISSION_AUDIT_READ,
            }
        ),
        ROLE_VIEWER: frozenset(
            {
                PERMISSION_SYSTEM_READ,
                PERMISSION_NODES_READ,
                PERMISSION_AGENTS_READ,
                PERMISSION_JOBS_READ,
                PERMISSION_DEPLOYMENTS_READ,
                PERMISSION_TEMPLATES_READ,
                PERMISSION_GATEWAY_READ,
                PERMISSION_HEALTH_READ,
                PERMISSION_BACKUPS_READ,
                PERMISSION_RESTORES_READ,
                PERMISSION_AUDIT_READ,
            }
        ),
    }
)

FORGEBOX_BOOTSTRAP_ADMIN_EMAIL_ENV = "FORGEBOX_BOOTSTRAP_ADMIN_EMAIL"
FORGEBOX_BOOTSTRAP_ADMIN_PASSWORD_ENV = "FORGEBOX_BOOTSTRAP_ADMIN_PASSWORD"
FORGEBOX_BOOTSTRAP_ADMIN_NAME_ENV = "FORGEBOX_BOOTSTRAP_ADMIN_NAME"
BOOTSTRAP_ADMIN_ENV_VARS = (
    FORGEBOX_BOOTSTRAP_ADMIN_EMAIL_ENV,
    FORGEBOX_BOOTSTRAP_ADMIN_PASSWORD_ENV,
    FORGEBOX_BOOTSTRAP_ADMIN_NAME_ENV,
)

PASSWORD_HASH_RECOMMENDED = "argon2id"
PASSWORD_HASH_ACCEPTABLE = frozenset({"bcrypt"})
PASSWORD_HASH_FORBIDDEN_EXAMPLES = (
    "plaintext",
    "sha256-without-password-hash",
    "reversible-encryption",
)
MIN_PASSWORD_LENGTH = 12

SESSION_STRATEGY_PRIMARY = "bearer-jwt"
SESSION_STRATEGY_FUTURE_COOKIE = "http-only-cookie"
SESSION_STRATEGY_REFRESH_TOKENS_STAGE = "not-in-stage-13a"

AUTH_ERROR_STATUS_DETAILS: Mapping[int, str] = MappingProxyType(
    {
        400: "malformed auth request",
        401: "unauthenticated",
        403: "authenticated but insufficient permission",
        404: "resource missing",
        409: "conflicting setup or user state",
    }
)

AUTH_AUDIT_EVENTS = frozenset(
    {
        "user_login_succeeded",
        "user_login_failed",
        "user_logout",
        "bootstrap_admin_created",
        "user_created",
        "user_role_changed",
        "permission_denied",
    }
)


def get_permissions_for_role(role: str | None) -> frozenset[str]:
    if role is None:
        return frozenset()
    return ROLE_PERMISSIONS.get(role, frozenset())


def is_known_role(role: str | None) -> bool:
    return role in ROLES


def is_known_permission(permission: str) -> bool:
    return permission in PERMISSIONS


def has_permission(role: str | None, permission: str) -> bool:
    if not is_known_permission(permission):
        return False

    role_permissions = get_permissions_for_role(role)
    return PERMISSION_WILDCARD in role_permissions or permission in role_permissions
