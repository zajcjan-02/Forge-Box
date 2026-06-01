# ForgeBox Stage 13C

## Title

Stage 13C is **Authorization Enforcement Across API Endpoints**.

## What Changed

Stage 13B introduced backend human login and Bearer JWT authentication.

Stage 13C applies that auth model across the human-facing API while keeping agent communication on its existing token-based path.

Implemented in this stage:

- centralized authorization helpers in `apps/api/app/api/authorization.py`
- global enforcement for versioned API routes through `app.main.create_app()`
- permission checks driven from the Stage 13A route inventory in `apps/api/app/core/endpoint_permissions.py`
- authenticated default backend test clients for protected human endpoint suites
- Stage 9C endpoint matrix auth coverage for protected human success cases
- backend authorization tests for `401`, `403`, role behavior, public routes, and agent-auth regressions

## Enforcement Model

Stage 13C adds helpers equivalent to:

- `require_authenticated_user()`
- `require_permission(permission)`
- `require_any_permission(*permissions)`

ForgeBox now enforces authorization in one place instead of duplicating logic inside every route.

The centralized request dependency does this:

1. looks up the matched route in the endpoint-permission inventory
2. skips human auth for `public` routes
3. skips human auth for `agent` routes so existing agent-token checks continue to run
4. requires a Bearer JWT for `human` routes
5. checks the mapped permission for the authenticated user role

## Public, Human, And Agent Routes

Public routes remain unauthenticated:

- `GET /health/live`
- `GET /health/ready`
- `GET /api/v1/health/live`
- `GET /api/v1/health/ready`
- `POST /api/v1/auth/login`
- `GET /api/v1/auth/status`

Human-authenticated routes now require JWT plus the mapped permission from the Stage 13A inventory, including:

- `GET /api/v1/system/info`
- `GET /api/v1/nodes`
- `POST /api/v1/jobs`
- `POST /api/v1/deployments/{deployment_id}/refresh`
- `POST /api/v1/backup-policies`
- `POST /api/v1/backup-runs/{backup_run_id}/restore-as-new`

Agent routes remain agent-authenticated only, including:

- `POST /api/v1/agents/heartbeat`
- `POST /api/v1/agents/metrics`
- `POST /api/v1/agents/host-info`
- `POST /api/v1/agents/jobs/poll`
- `POST /api/v1/agents/jobs/{job_id}/start`
- `POST /api/v1/agents/jobs/{job_id}/log`
- `POST /api/v1/agents/jobs/{job_id}/complete`
- `POST /api/v1/agents/jobs/{job_id}/fail`
- `POST /api/v1/agents/jobs/{job_id}/reject`
- `POST /api/v1/agents/backup-runs/{run_id}/context`
- `POST /api/v1/agents/backup-runs/{run_id}/complete`
- `POST /api/v1/agents/backup-runs/{run_id}/fail`
- `POST /api/v1/agents/restore-runs/{restore_run_id}/context`
- `POST /api/v1/agents/restore-runs/{restore_run_id}/start`
- `POST /api/v1/agents/restore-runs/{restore_run_id}/complete`
- `POST /api/v1/agents/restore-runs/{restore_run_id}/fail`

## Role Behavior

- `viewer` is read-only
- `operator` can operate infrastructure but cannot manage user/auth administration permissions
- `admin` can access all protected human routes in this stage through the wildcard role grant

## Error Behavior

- missing or invalid Bearer token returns `401`
- malformed Bearer header also returns `401`
- valid token with insufficient permission returns `403`
- protected-route auth configuration conflicts return `409`

## Testing Notes

Stage 13C adds or updates tests for:

- unauthenticated protected human requests returning `401`
- viewer denial on manage routes returning `403`
- operator success on jobs, deployments, backups, and restores
- operator denial on `users.manage`
- admin success on protected manage endpoints
- public route access without auth
- agent heartbeat and job polling working without human JWT
- human JWT not bypassing invalid agent tokens
- endpoint matrix success coverage including auth headers for protected human routes

## Result

After Stage 13C, ForgeBox API is protected for human users, while agent communication remains separate and intact.
