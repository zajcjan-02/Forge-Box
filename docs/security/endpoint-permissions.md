# Endpoint Permissions

## Purpose

This file is the Stage 13A endpoint inventory and the Stage 13C authorization contract for ForgeBox.

It maps every non-framework FastAPI endpoint to one of these classifications:

- `public`
- `human`
- `agent`

For `human` routes, this file records the required permission that Stage 13C now enforces.

This inventory is both documentation and an enforced runtime contract.

Source of truth:

- `apps/api/app/core/endpoint_permissions.py`
- `apps/api/app/api/authorization.py`

Coverage test:

- `apps/api/tests/test_endpoint_permissions_contract.py`
- `apps/api/tests/test_authorization_api.py`
- `apps/api/tests/test_endpoint_resilience_matrix.py`

Stage 13D audit additions:

- every non-framework route must stay classified as `public`, `human`, or `agent`
- every `human` route must stay wired through the centralized authorization dependency
- agent routes must not directly depend on the human current-user dependency
- `access_token` is only allowed in the login response

## Enforcement

Stage 13C enforces this inventory with a centralized dependency on versioned API routes.

Behavior:

- `public` routes do not require human auth
- `human` routes require a valid Bearer JWT plus the mapped permission
- `agent` routes keep their existing join-token or agent-token checks
- human JWTs are not used to satisfy agent endpoints

Error model:

- missing or invalid Bearer token: `401`
- valid token with insufficient permission: `403`
- auth configuration conflict such as missing JWT secret on a protected route: `409`

## Public Endpoints

| Method | Path | Planned auth | Notes |
| --- | --- | --- | --- |
| GET | `/health/live` | none | Container liveness probe |
| GET | `/health/ready` | none | Container readiness probe |
| GET | `/api/v1/health/live` | none | Versioned liveness probe |
| GET | `/api/v1/health/ready` | none | Versioned readiness probe |
| POST | `/api/v1/auth/login` | none | Human login endpoint that returns a bearer token |
| GET | `/api/v1/auth/status` | none | Safe auth setup status with no secret exposure |

## Agent Endpoints

### Registration And Telemetry

| Method | Path | Planned auth | Notes |
| --- | --- | --- | --- |
| POST | `/api/v1/agents/register` | agent join token | Bootstrap registration only; do not replace with human auth |
| POST | `/api/v1/agents/heartbeat` | agent token | Accept agent heartbeat updates |
| POST | `/api/v1/agents/metrics` | agent token | Accept agent metric snapshots |
| POST | `/api/v1/agents/host-info` | agent token | Accept agent host metadata |

### Agent Jobs

| Method | Path | Planned auth | Notes |
| --- | --- | --- | --- |
| POST | `/api/v1/agents/jobs/poll` | agent token | Poll for the next queued control-plane job |
| POST | `/api/v1/agents/jobs/{job_id}/start` | agent token | Mark an assigned job as running |
| POST | `/api/v1/agents/jobs/{job_id}/log` | agent token | Append job logs |
| POST | `/api/v1/agents/jobs/{job_id}/complete` | agent token | Submit a successful job result |
| POST | `/api/v1/agents/jobs/{job_id}/fail` | agent token | Submit a failed job result |
| POST | `/api/v1/agents/jobs/{job_id}/reject` | agent token | Reject a job before execution |

### Agent Backup Callbacks

| Method | Path | Planned auth | Notes |
| --- | --- | --- | --- |
| POST | `/api/v1/agents/backup-runs/{run_id}/context` | agent token | Fetch backup context for the assigned agent |
| POST | `/api/v1/agents/backup-runs/{run_id}/complete` | agent token | Complete an agent-managed backup run |
| POST | `/api/v1/agents/backup-runs/{run_id}/fail` | agent token | Fail an agent-managed backup run |

### Agent Restore Callbacks

| Method | Path | Planned auth | Notes |
| --- | --- | --- | --- |
| POST | `/api/v1/agents/restore-runs/{restore_run_id}/context` | agent token | Fetch restore context for the assigned agent |
| POST | `/api/v1/agents/restore-runs/{restore_run_id}/start` | agent token | Mark an assigned restore run as running |
| POST | `/api/v1/agents/restore-runs/{restore_run_id}/complete` | agent token | Complete an agent-managed restore run |
| POST | `/api/v1/agents/restore-runs/{restore_run_id}/fail` | agent token | Fail an agent-managed restore run |

### Agent Deployment Context

| Method | Path | Planned auth | Notes |
| --- | --- | --- | --- |
| POST | `/api/v1/agents/deployments/{deployment_id}/execution-context` | agent token | Returns validated template parameters plus plaintext secrets only to the assigned agent job |

## Human Endpoints

### Auth

| Method | Path | Permission | Notes |
| --- | --- | --- | --- |
| GET | `/api/v1/auth/me` | `system.read` | Read the current authenticated user; Stage 13B uses a basic authenticated-user scope here |
| POST | `/api/v1/auth/logout` | `system.read` | Stateless logout that validates the presented bearer token |

### System

| Method | Path | Permission | Notes |
| --- | --- | --- | --- |
| GET | `/api/v1/system/info` | `system.read` | Read ForgeBox stage and version metadata |

### Agent Join Tokens

| Method | Path | Permission | Notes |
| --- | --- | --- | --- |
| POST | `/api/v1/agent-join-tokens` | `agent_join_tokens.manage` | Create an agent bootstrap token |
| GET | `/api/v1/agent-join-tokens` | `agent_join_tokens.manage` | Kept at manage scope because the inventory itself is security sensitive |

### Agents

| Method | Path | Permission | Notes |
| --- | --- | --- | --- |
| GET | `/api/v1/agents` | `agents.read` | List registered agents |
| GET | `/api/v1/agents/{agent_id}` | `agents.read` | Read a single agent record |
| GET | `/api/v1/agents/{agent_id}/runtime/latest-capabilities` | `agents.read` | Read the latest runtime capability report for an agent |

### App Templates

| Method | Path | Permission | Notes |
| --- | --- | --- | --- |
| GET | `/api/v1/app-templates` | `templates.read` | List available app templates |
| GET | `/api/v1/app-templates/{template_id}` | `templates.read` | Read a single app template |
| POST | `/api/v1/app-templates/{template_id}/deploy` | `templates.deploy` | Separate action permission from generic deployment management |

### Secrets

| Method | Path | Permission | Notes |
| --- | --- | --- | --- |
| POST | `/api/v1/secrets` | `secrets.manage` | Accepts plaintext only on create and stores it encrypted at rest |
| GET | `/api/v1/secrets` | `secrets.manage` | Kept at manage scope because secret inventory is security sensitive |
| GET | `/api/v1/secrets/{secret_id}` | `secrets.manage` | Returns metadata only; never returns plaintext or ciphertext |
| DELETE | `/api/v1/secrets/{secret_id}` | `secrets.manage` | Soft deletes a stored secret record |

### Backups

| Method | Path | Permission | Notes |
| --- | --- | --- | --- |
| GET | `/api/v1/backup-policies` | `backups.read` | List backup policies |
| POST | `/api/v1/backup-policies` | `backups.manage` | Create a backup policy |
| GET | `/api/v1/backup-policies/{policy_id}` | `backups.read` | Read a backup policy |
| PATCH | `/api/v1/backup-policies/{policy_id}` | `backups.manage` | Update a backup policy |
| POST | `/api/v1/backup-policies/{policy_id}/runs` | `backups.manage` | Create a manual backup run |
| GET | `/api/v1/backup-runs` | `backups.read` | List backup runs |
| GET | `/api/v1/backup-runs/{run_id}` | `backups.read` | Read a backup run |
| GET | `/api/v1/backup-runs/{run_id}/events` | `backups.read` | Read backup run events |
| POST | `/api/v1/backup-runs/{run_id}/verify` | `backups.manage` | Queue verification for a backup run |

### Restores

| Method | Path | Permission | Notes |
| --- | --- | --- | --- |
| POST | `/api/v1/restore-runs` | `restores.manage` | Create a restore run; Stage 12 only allows restore-as-new |
| GET | `/api/v1/restore-runs` | `restores.read` | List restore runs |
| GET | `/api/v1/restore-runs/{restore_run_id}` | `restores.read` | Read a restore run |
| GET | `/api/v1/restore-runs/{restore_run_id}/events` | `restores.read` | Read restore events |
| POST | `/api/v1/backup-runs/{backup_run_id}/restore-as-new` | `restores.manage` | Create a restore-as-new run from a backup artifact |

### Deployments

| Method | Path | Permission | Notes |
| --- | --- | --- | --- |
| GET | `/api/v1/deployments` | `deployments.read` | List deployments |
| GET | `/api/v1/deployments/{deployment_id}` | `deployments.read` | Read a deployment |
| GET | `/api/v1/deployments/{deployment_id}/events` | `deployments.read` | Read deployment events |
| GET | `/api/v1/deployments/{deployment_id}/jobs` | `deployments.read` | Read deployment-linked jobs |
| POST | `/api/v1/deployments/{deployment_id}/refresh` | `deployments.manage` | Queue deployment refresh |
| POST | `/api/v1/deployments/{deployment_id}/start` | `deployments.manage` | Queue deployment start |
| POST | `/api/v1/deployments/{deployment_id}/stop` | `deployments.manage` | Queue deployment stop |
| POST | `/api/v1/deployments/{deployment_id}/restart` | `deployments.manage` | Queue deployment restart |
| POST | `/api/v1/deployments/{deployment_id}/remove` | `deployments.manage` | Queue deployment removal |

### Gateway

| Method | Path | Permission | Notes |
| --- | --- | --- | --- |
| POST | `/api/v1/deployments/{deployment_id}/gateway-route` | `gateway.manage` | Create a gateway route for a deployment |
| GET | `/api/v1/gateway/routes` | `gateway.read` | List gateway routes |
| GET | `/api/v1/gateway/routes/{route_id}` | `gateway.read` | Read a gateway route |
| POST | `/api/v1/gateway/routes/{route_id}/disable` | `gateway.manage` | Disable a gateway route |
| POST | `/api/v1/gateway/routes/{route_id}/remove` | `gateway.manage` | Remove a gateway route |
| GET | `/api/v1/gateway/config/preview` | `gateway.read` | Preview generated gateway configuration |
| POST | `/api/v1/gateway/routes/{route_id}/apply` | `gateway.manage` | Apply a single gateway route to the runtime |
| POST | `/api/v1/gateway/config/apply` | `gateway.manage` | Apply the full gateway configuration |
| GET | `/api/v1/gateway/health` | `gateway.read` | Read gateway health |

### Jobs

| Method | Path | Permission | Notes |
| --- | --- | --- | --- |
| POST | `/api/v1/jobs` | `jobs.manage` | Create a control-plane job |
| GET | `/api/v1/jobs` | `jobs.read` | List jobs |
| GET | `/api/v1/jobs/{job_id}` | `jobs.read` | Read a job |
| GET | `/api/v1/jobs/{job_id}/logs` | `jobs.read` | Read job logs |
| POST | `/api/v1/jobs/{job_id}/cancel` | `jobs.manage` | Cancel a job |

### Nodes

| Method | Path | Permission | Notes |
| --- | --- | --- | --- |
| GET | `/api/v1/nodes` | `nodes.read` | List nodes |
| POST | `/api/v1/nodes/local/refresh` | `nodes.manage` | Refresh local node metrics |
| POST | `/api/v1/nodes/local/refresh-host-info` | `nodes.manage` | Refresh local node host info |
| GET | `/api/v1/nodes/{node_id}` | `nodes.read` | Read a node |
| GET | `/api/v1/nodes/{node_id}/host-info` | `nodes.read` | Read host info for a node |
| GET | `/api/v1/nodes/{node_id}/metrics` | `nodes.read` | Read recent node metrics |
| GET | `/api/v1/nodes/{node_id}/metrics/latest` | `nodes.read` | Read the latest node metrics sample |

### Runtime Helpers

| Method | Path | Permission | Notes |
| --- | --- | --- | --- |
| POST | `/api/v1/runtime/agents/{agent_id}/inspect` | `agents.manage` | Queue agent runtime inspection |
| POST | `/api/v1/runtime/agents/{agent_id}/smoke-app/deploy` | `deployments.manage` | Queue smoke-app deployment |
| POST | `/api/v1/runtime/agents/{agent_id}/smoke-app/list` | `agents.manage` | Manage scope because the route executes agent work instead of returning cached data |
| POST | `/api/v1/runtime/agents/{agent_id}/smoke-app/stop` | `deployments.manage` | Queue smoke-app stop |
| POST | `/api/v1/runtime/agents/{agent_id}/smoke-app/remove` | `deployments.manage` | Queue smoke-app removal |

## Role Behavior

- `viewer` can call read-only human endpoints
- `operator` can read and operate infrastructure, including jobs, deployments, backups, restores, gateway actions, agent join tokens, secret inventory, and agent runtime actions
- `operator` cannot manage users/auth administration permissions such as `users.manage`
- `admin` has the wildcard role grant and can access every protected human endpoint in this stage

## Testing Notes

Stage 13C verification should include:

- anonymous requests to protected human routes returning `401`
- viewer requests to manage routes returning `403`
- operator requests succeeding on infrastructure manage routes but failing on `users.manage`
- anonymous requests to health and auth login/status routes still succeeding
- agent telemetry and job-polling routes still working with agent tokens and without human JWT
- the Stage 9C endpoint resilience matrix running with auth headers on protected human success cases
- agent tokens being rejected as human Bearer tokens
- inactive users being rejected by the auth dependency
- same-token requests reflecting role changes from the database on the next request
