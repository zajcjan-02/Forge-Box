from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Literal

from fastapi import FastAPI
from fastapi.routing import APIRoute

from app.core.authz import (
    PERMISSION_AGENT_JOIN_TOKENS_MANAGE,
    PERMISSION_AGENTS_MANAGE,
    PERMISSION_AGENTS_READ,
    PERMISSION_BACKUPS_MANAGE,
    PERMISSION_BACKUPS_READ,
    PERMISSION_DEPLOYMENTS_MANAGE,
    PERMISSION_DEPLOYMENTS_READ,
    PERMISSION_GATEWAY_MANAGE,
    PERMISSION_GATEWAY_READ,
    PERMISSION_JOBS_MANAGE,
    PERMISSION_JOBS_READ,
    PERMISSION_NODES_MANAGE,
    PERMISSION_NODES_READ,
    PERMISSION_RESTORES_MANAGE,
    PERMISSION_RESTORES_READ,
    PERMISSION_SYSTEM_READ,
    PERMISSION_TEMPLATES_DEPLOY,
    PERMISSION_TEMPLATES_READ,
)

AuthClassification = Literal["public", "human", "agent"]
AccessTier = Literal["none", "read", "manage", "custom"]

AUTH_CLASSIFICATION_PUBLIC: AuthClassification = "public"
AUTH_CLASSIFICATION_HUMAN: AuthClassification = "human"
AUTH_CLASSIFICATION_AGENT: AuthClassification = "agent"

ACCESS_TIER_NONE: AccessTier = "none"
ACCESS_TIER_READ: AccessTier = "read"
ACCESS_TIER_MANAGE: AccessTier = "manage"
ACCESS_TIER_CUSTOM: AccessTier = "custom"

FRAMEWORK_ROUTE_PATHS = frozenset({"/docs", "/docs/oauth2-redirect", "/openapi.json", "/redoc"})


@dataclass(frozen=True)
class EndpointPermission:
    method: str
    path: str
    auth_classification: AuthClassification
    access_tier: AccessTier
    required_permission: str | None
    summary: str
    is_destructive: bool = False
    notes: str | None = None


def _endpoint(
    method: str,
    path: str,
    auth_classification: AuthClassification,
    access_tier: AccessTier,
    required_permission: str | None,
    summary: str,
    *,
    is_destructive: bool = False,
    notes: str | None = None,
) -> EndpointPermission:
    return EndpointPermission(
        method=method,
        path=path,
        auth_classification=auth_classification,
        access_tier=access_tier,
        required_permission=required_permission,
        summary=summary,
        is_destructive=is_destructive,
        notes=notes,
    )


ENDPOINT_PERMISSIONS: tuple[EndpointPermission, ...] = (
    _endpoint(
        "GET",
        "/health/live",
        AUTH_CLASSIFICATION_PUBLIC,
        ACCESS_TIER_NONE,
        None,
        "Container liveness probe.",
    ),
    _endpoint(
        "GET",
        "/health/ready",
        AUTH_CLASSIFICATION_PUBLIC,
        ACCESS_TIER_NONE,
        None,
        "Container readiness probe.",
    ),
    _endpoint(
        "GET",
        "/api/v1/health/live",
        AUTH_CLASSIFICATION_PUBLIC,
        ACCESS_TIER_NONE,
        None,
        "Versioned liveness probe.",
    ),
    _endpoint(
        "GET",
        "/api/v1/health/ready",
        AUTH_CLASSIFICATION_PUBLIC,
        ACCESS_TIER_NONE,
        None,
        "Versioned readiness probe.",
    ),
    _endpoint(
        "GET",
        "/api/v1/system/info",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_READ,
        PERMISSION_SYSTEM_READ,
        "Read ForgeBox stage and version metadata.",
    ),
    _endpoint(
        "POST",
        "/api/v1/auth/login",
        AUTH_CLASSIFICATION_PUBLIC,
        ACCESS_TIER_NONE,
        None,
        "Authenticate a human user and issue a bearer token.",
    ),
    _endpoint(
        "GET",
        "/api/v1/auth/me",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_READ,
        PERMISSION_SYSTEM_READ,
        "Read the current authenticated user.",
        notes="Uses a basic authenticated-user scope until dedicated self-service permissions are introduced.",
    ),
    _endpoint(
        "POST",
        "/api/v1/auth/logout",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_READ,
        PERMISSION_SYSTEM_READ,
        "Acknowledge logout for a bearer token session.",
        notes="Stage 13B logout is stateless and validates the presented bearer token.",
    ),
    _endpoint(
        "GET",
        "/api/v1/auth/status",
        AUTH_CLASSIFICATION_PUBLIC,
        ACCESS_TIER_NONE,
        None,
        "Read safe authentication setup status.",
    ),
    _endpoint(
        "POST",
        "/api/v1/agent-join-tokens",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_MANAGE,
        PERMISSION_AGENT_JOIN_TOKENS_MANAGE,
        "Create an agent bootstrap token.",
    ),
    _endpoint(
        "GET",
        "/api/v1/agent-join-tokens",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_MANAGE,
        PERMISSION_AGENT_JOIN_TOKENS_MANAGE,
        "List existing agent bootstrap tokens.",
        notes="Read-style endpoint kept at manage scope because join token inventory is security sensitive.",
    ),
    _endpoint(
        "POST",
        "/api/v1/agents/register",
        AUTH_CLASSIFICATION_AGENT,
        ACCESS_TIER_NONE,
        None,
        "Register a new agent by exchanging a join token for an agent token.",
        notes="Agent bootstrap endpoint; do not replace join token checks with human auth.",
    ),
    _endpoint(
        "POST",
        "/api/v1/agents/heartbeat",
        AUTH_CLASSIFICATION_AGENT,
        ACCESS_TIER_NONE,
        None,
        "Accept agent heartbeat updates.",
        notes="Requires agent token validation.",
    ),
    _endpoint(
        "POST",
        "/api/v1/agents/metrics",
        AUTH_CLASSIFICATION_AGENT,
        ACCESS_TIER_NONE,
        None,
        "Accept agent metric snapshots.",
        notes="Requires agent token validation.",
    ),
    _endpoint(
        "POST",
        "/api/v1/agents/host-info",
        AUTH_CLASSIFICATION_AGENT,
        ACCESS_TIER_NONE,
        None,
        "Accept agent host metadata.",
        notes="Requires agent token validation.",
    ),
    _endpoint(
        "GET",
        "/api/v1/agents",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_READ,
        PERMISSION_AGENTS_READ,
        "List registered agents.",
    ),
    _endpoint(
        "GET",
        "/api/v1/agents/{agent_id}",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_READ,
        PERMISSION_AGENTS_READ,
        "Read a single agent record.",
    ),
    _endpoint(
        "GET",
        "/api/v1/agents/{agent_id}/runtime/latest-capabilities",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_READ,
        PERMISSION_AGENTS_READ,
        "Read the latest runtime capability report for an agent.",
    ),
    _endpoint(
        "POST",
        "/api/v1/agents/jobs/poll",
        AUTH_CLASSIFICATION_AGENT,
        ACCESS_TIER_NONE,
        None,
        "Poll for the next queued control-plane job.",
        notes="Requires agent token validation.",
    ),
    _endpoint(
        "POST",
        "/api/v1/agents/jobs/{job_id}/start",
        AUTH_CLASSIFICATION_AGENT,
        ACCESS_TIER_NONE,
        None,
        "Mark an assigned job as running.",
        notes="Requires agent token validation.",
    ),
    _endpoint(
        "POST",
        "/api/v1/agents/jobs/{job_id}/log",
        AUTH_CLASSIFICATION_AGENT,
        ACCESS_TIER_NONE,
        None,
        "Append agent job logs.",
        notes="Requires agent token validation.",
    ),
    _endpoint(
        "POST",
        "/api/v1/agents/jobs/{job_id}/complete",
        AUTH_CLASSIFICATION_AGENT,
        ACCESS_TIER_NONE,
        None,
        "Submit a successful agent job result.",
        notes="Requires agent token validation.",
    ),
    _endpoint(
        "POST",
        "/api/v1/agents/jobs/{job_id}/fail",
        AUTH_CLASSIFICATION_AGENT,
        ACCESS_TIER_NONE,
        None,
        "Submit a failed agent job result.",
        notes="Requires agent token validation.",
    ),
    _endpoint(
        "POST",
        "/api/v1/agents/jobs/{job_id}/reject",
        AUTH_CLASSIFICATION_AGENT,
        ACCESS_TIER_NONE,
        None,
        "Reject a control-plane job before execution.",
        notes="Requires agent token validation.",
    ),
    _endpoint(
        "POST",
        "/api/v1/agents/backup-runs/{run_id}/context",
        AUTH_CLASSIFICATION_AGENT,
        ACCESS_TIER_NONE,
        None,
        "Fetch backup run context for an assigned agent.",
        notes="Requires agent token validation.",
    ),
    _endpoint(
        "POST",
        "/api/v1/agents/backup-runs/{run_id}/complete",
        AUTH_CLASSIFICATION_AGENT,
        ACCESS_TIER_NONE,
        None,
        "Complete an agent-managed backup run.",
        notes="Requires agent token validation.",
    ),
    _endpoint(
        "POST",
        "/api/v1/agents/backup-runs/{run_id}/fail",
        AUTH_CLASSIFICATION_AGENT,
        ACCESS_TIER_NONE,
        None,
        "Fail an agent-managed backup run.",
        notes="Requires agent token validation.",
    ),
    _endpoint(
        "POST",
        "/api/v1/agents/restore-runs/{restore_run_id}/context",
        AUTH_CLASSIFICATION_AGENT,
        ACCESS_TIER_NONE,
        None,
        "Fetch restore run context for an assigned agent.",
        notes="Requires agent token validation.",
    ),
    _endpoint(
        "POST",
        "/api/v1/agents/restore-runs/{restore_run_id}/start",
        AUTH_CLASSIFICATION_AGENT,
        ACCESS_TIER_NONE,
        None,
        "Mark an assigned restore run as running.",
        notes="Requires agent token validation.",
    ),
    _endpoint(
        "POST",
        "/api/v1/agents/restore-runs/{restore_run_id}/complete",
        AUTH_CLASSIFICATION_AGENT,
        ACCESS_TIER_NONE,
        None,
        "Complete an agent-managed restore run.",
        notes="Requires agent token validation.",
    ),
    _endpoint(
        "POST",
        "/api/v1/agents/restore-runs/{restore_run_id}/fail",
        AUTH_CLASSIFICATION_AGENT,
        ACCESS_TIER_NONE,
        None,
        "Fail an agent-managed restore run.",
        notes="Requires agent token validation.",
    ),
    _endpoint(
        "GET",
        "/api/v1/app-templates",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_READ,
        PERMISSION_TEMPLATES_READ,
        "List available app templates.",
    ),
    _endpoint(
        "GET",
        "/api/v1/app-templates/{template_id}",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_READ,
        PERMISSION_TEMPLATES_READ,
        "Read a single app template.",
    ),
    _endpoint(
        "POST",
        "/api/v1/app-templates/{template_id}/deploy",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_CUSTOM,
        PERMISSION_TEMPLATES_DEPLOY,
        "Queue deployment of a template to an agent.",
        notes="Custom permission separates template deployment from generic deployment management.",
    ),
    _endpoint(
        "GET",
        "/api/v1/backup-policies",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_READ,
        PERMISSION_BACKUPS_READ,
        "List backup policies.",
    ),
    _endpoint(
        "POST",
        "/api/v1/backup-policies",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_MANAGE,
        PERMISSION_BACKUPS_MANAGE,
        "Create a backup policy.",
    ),
    _endpoint(
        "GET",
        "/api/v1/backup-policies/{policy_id}",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_READ,
        PERMISSION_BACKUPS_READ,
        "Read a backup policy.",
    ),
    _endpoint(
        "PATCH",
        "/api/v1/backup-policies/{policy_id}",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_MANAGE,
        PERMISSION_BACKUPS_MANAGE,
        "Update a backup policy.",
    ),
    _endpoint(
        "POST",
        "/api/v1/backup-policies/{policy_id}/runs",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_MANAGE,
        PERMISSION_BACKUPS_MANAGE,
        "Create a manual backup run.",
    ),
    _endpoint(
        "GET",
        "/api/v1/backup-runs",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_READ,
        PERMISSION_BACKUPS_READ,
        "List backup runs.",
    ),
    _endpoint(
        "GET",
        "/api/v1/backup-runs/{run_id}",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_READ,
        PERMISSION_BACKUPS_READ,
        "Read a backup run.",
    ),
    _endpoint(
        "GET",
        "/api/v1/backup-runs/{run_id}/events",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_READ,
        PERMISSION_BACKUPS_READ,
        "Read backup run events.",
    ),
    _endpoint(
        "POST",
        "/api/v1/backup-runs/{run_id}/verify",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_MANAGE,
        PERMISSION_BACKUPS_MANAGE,
        "Queue verification for a backup run.",
    ),
    _endpoint(
        "POST",
        "/api/v1/restore-runs",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_MANAGE,
        PERMISSION_RESTORES_MANAGE,
        "Create a restore run.",
        notes="Stage 12 only allows restore-as-new behavior.",
    ),
    _endpoint(
        "GET",
        "/api/v1/restore-runs",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_READ,
        PERMISSION_RESTORES_READ,
        "List restore runs.",
    ),
    _endpoint(
        "GET",
        "/api/v1/restore-runs/{restore_run_id}",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_READ,
        PERMISSION_RESTORES_READ,
        "Read a restore run.",
    ),
    _endpoint(
        "GET",
        "/api/v1/restore-runs/{restore_run_id}/events",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_READ,
        PERMISSION_RESTORES_READ,
        "Read restore events.",
    ),
    _endpoint(
        "POST",
        "/api/v1/backup-runs/{backup_run_id}/restore-as-new",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_MANAGE,
        PERMISSION_RESTORES_MANAGE,
        "Create a restore-as-new run from a backup artifact.",
    ),
    _endpoint(
        "GET",
        "/api/v1/deployments",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_READ,
        PERMISSION_DEPLOYMENTS_READ,
        "List deployments.",
    ),
    _endpoint(
        "GET",
        "/api/v1/deployments/{deployment_id}",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_READ,
        PERMISSION_DEPLOYMENTS_READ,
        "Read a deployment.",
    ),
    _endpoint(
        "GET",
        "/api/v1/deployments/{deployment_id}/events",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_READ,
        PERMISSION_DEPLOYMENTS_READ,
        "Read deployment events.",
    ),
    _endpoint(
        "GET",
        "/api/v1/deployments/{deployment_id}/jobs",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_READ,
        PERMISSION_DEPLOYMENTS_READ,
        "Read deployment-linked jobs.",
    ),
    _endpoint(
        "POST",
        "/api/v1/deployments/{deployment_id}/gateway-route",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_MANAGE,
        PERMISSION_GATEWAY_MANAGE,
        "Create a gateway route for a deployment.",
    ),
    _endpoint(
        "POST",
        "/api/v1/deployments/{deployment_id}/refresh",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_MANAGE,
        PERMISSION_DEPLOYMENTS_MANAGE,
        "Queue deployment refresh.",
    ),
    _endpoint(
        "POST",
        "/api/v1/deployments/{deployment_id}/start",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_MANAGE,
        PERMISSION_DEPLOYMENTS_MANAGE,
        "Queue deployment start.",
    ),
    _endpoint(
        "POST",
        "/api/v1/deployments/{deployment_id}/stop",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_MANAGE,
        PERMISSION_DEPLOYMENTS_MANAGE,
        "Queue deployment stop.",
        is_destructive=True,
    ),
    _endpoint(
        "POST",
        "/api/v1/deployments/{deployment_id}/restart",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_MANAGE,
        PERMISSION_DEPLOYMENTS_MANAGE,
        "Queue deployment restart.",
    ),
    _endpoint(
        "POST",
        "/api/v1/deployments/{deployment_id}/remove",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_MANAGE,
        PERMISSION_DEPLOYMENTS_MANAGE,
        "Queue deployment removal.",
        is_destructive=True,
    ),
    _endpoint(
        "GET",
        "/api/v1/gateway/routes",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_READ,
        PERMISSION_GATEWAY_READ,
        "List gateway routes.",
    ),
    _endpoint(
        "GET",
        "/api/v1/gateway/routes/{route_id}",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_READ,
        PERMISSION_GATEWAY_READ,
        "Read a gateway route.",
    ),
    _endpoint(
        "POST",
        "/api/v1/gateway/routes/{route_id}/disable",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_MANAGE,
        PERMISSION_GATEWAY_MANAGE,
        "Disable a gateway route.",
        is_destructive=True,
    ),
    _endpoint(
        "POST",
        "/api/v1/gateway/routes/{route_id}/remove",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_MANAGE,
        PERMISSION_GATEWAY_MANAGE,
        "Remove a gateway route.",
        is_destructive=True,
    ),
    _endpoint(
        "GET",
        "/api/v1/gateway/config/preview",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_READ,
        PERMISSION_GATEWAY_READ,
        "Preview generated gateway configuration.",
    ),
    _endpoint(
        "POST",
        "/api/v1/gateway/routes/{route_id}/apply",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_MANAGE,
        PERMISSION_GATEWAY_MANAGE,
        "Apply a single gateway route to the runtime.",
    ),
    _endpoint(
        "POST",
        "/api/v1/gateway/config/apply",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_MANAGE,
        PERMISSION_GATEWAY_MANAGE,
        "Apply the full gateway configuration.",
    ),
    _endpoint(
        "GET",
        "/api/v1/gateway/health",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_READ,
        PERMISSION_GATEWAY_READ,
        "Read gateway health.",
    ),
    _endpoint(
        "POST",
        "/api/v1/jobs",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_MANAGE,
        PERMISSION_JOBS_MANAGE,
        "Create a control-plane job.",
    ),
    _endpoint(
        "GET",
        "/api/v1/jobs",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_READ,
        PERMISSION_JOBS_READ,
        "List jobs.",
    ),
    _endpoint(
        "GET",
        "/api/v1/jobs/{job_id}",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_READ,
        PERMISSION_JOBS_READ,
        "Read a job.",
    ),
    _endpoint(
        "GET",
        "/api/v1/jobs/{job_id}/logs",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_READ,
        PERMISSION_JOBS_READ,
        "Read job logs.",
    ),
    _endpoint(
        "POST",
        "/api/v1/jobs/{job_id}/cancel",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_MANAGE,
        PERMISSION_JOBS_MANAGE,
        "Cancel a job.",
        is_destructive=True,
    ),
    _endpoint(
        "GET",
        "/api/v1/nodes",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_READ,
        PERMISSION_NODES_READ,
        "List nodes.",
    ),
    _endpoint(
        "POST",
        "/api/v1/nodes/local/refresh",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_MANAGE,
        PERMISSION_NODES_MANAGE,
        "Refresh local node metrics.",
    ),
    _endpoint(
        "POST",
        "/api/v1/nodes/local/refresh-host-info",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_MANAGE,
        PERMISSION_NODES_MANAGE,
        "Refresh local node host info.",
    ),
    _endpoint(
        "GET",
        "/api/v1/nodes/{node_id}",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_READ,
        PERMISSION_NODES_READ,
        "Read a node.",
    ),
    _endpoint(
        "GET",
        "/api/v1/nodes/{node_id}/host-info",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_READ,
        PERMISSION_NODES_READ,
        "Read host info for a node.",
    ),
    _endpoint(
        "GET",
        "/api/v1/nodes/{node_id}/metrics",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_READ,
        PERMISSION_NODES_READ,
        "Read recent node metrics.",
    ),
    _endpoint(
        "GET",
        "/api/v1/nodes/{node_id}/metrics/latest",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_READ,
        PERMISSION_NODES_READ,
        "Read the latest node metrics sample.",
    ),
    _endpoint(
        "POST",
        "/api/v1/runtime/agents/{agent_id}/inspect",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_MANAGE,
        PERMISSION_AGENTS_MANAGE,
        "Queue agent runtime inspection.",
    ),
    _endpoint(
        "POST",
        "/api/v1/runtime/agents/{agent_id}/smoke-app/deploy",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_MANAGE,
        PERMISSION_DEPLOYMENTS_MANAGE,
        "Queue smoke-app deployment.",
    ),
    _endpoint(
        "POST",
        "/api/v1/runtime/agents/{agent_id}/smoke-app/list",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_MANAGE,
        PERMISSION_AGENTS_MANAGE,
        "Queue smoke-app listing on an agent.",
        notes="Action endpoint kept at manage scope because it executes agent work instead of returning cached data.",
    ),
    _endpoint(
        "POST",
        "/api/v1/runtime/agents/{agent_id}/smoke-app/stop",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_MANAGE,
        PERMISSION_DEPLOYMENTS_MANAGE,
        "Queue smoke-app stop.",
        is_destructive=True,
    ),
    _endpoint(
        "POST",
        "/api/v1/runtime/agents/{agent_id}/smoke-app/remove",
        AUTH_CLASSIFICATION_HUMAN,
        ACCESS_TIER_MANAGE,
        PERMISSION_DEPLOYMENTS_MANAGE,
        "Queue smoke-app removal.",
        is_destructive=True,
    ),
)

ENDPOINT_PERMISSION_MAP: Mapping[tuple[str, str], EndpointPermission] = {
    (entry.method, entry.path): entry for entry in ENDPOINT_PERMISSIONS
}


def get_endpoint_permission(method: str, path: str) -> EndpointPermission | None:
    return ENDPOINT_PERMISSION_MAP.get((method, path))


def iter_application_routes(application: FastAPI) -> set[tuple[str, str]]:
    routes: set[tuple[str, str]] = set()
    for route in application.routes:
        if not isinstance(route, APIRoute):
            continue
        if route.path in FRAMEWORK_ROUTE_PATHS:
            continue
        for method in sorted(route.methods or set()):
            if method in {"HEAD", "OPTIONS"}:
                continue
            routes.add((method, route.path))
    return routes


def iter_agent_endpoint_permissions() -> Iterable[EndpointPermission]:
    return (entry for entry in ENDPOINT_PERMISSIONS if entry.auth_classification == AUTH_CLASSIFICATION_AGENT)


def iter_human_endpoint_permissions() -> Iterable[EndpointPermission]:
    return (entry for entry in ENDPOINT_PERMISSIONS if entry.auth_classification == AUTH_CLASSIFICATION_HUMAN)


def iter_public_endpoint_permissions() -> Iterable[EndpointPermission]:
    return (entry for entry in ENDPOINT_PERMISSIONS if entry.auth_classification == AUTH_CLASSIFICATION_PUBLIC)
