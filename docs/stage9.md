# ForgeBox Stage 9

## Title

Stage 9 is **Deployment Lifecycle Management Foundation**.

## What Stage 9 Adds

Stage 9 extends ForgeBox from safe deployment creation into safe deployment lifecycle management for **ForgeBox-owned** Docker Compose deployments.

The main additions are:

- deployment-scoped lifecycle helper endpoints
- allowlisted lifecycle runtime job types
- backend lifecycle status reconciliation
- agent-side Docker Compose lifecycle methods
- deployment detail page lifecycle controls
- lifecycle job, event, and status test coverage

Stage 9 keeps the existing ForgeBox safety model:

```txt
backend validates deployment ownership and state
backend creates allowlisted runtime job
agent validates the lifecycle payload again
agent resolves only ForgeBox runtime paths under its runtime directory
agent runs fixed docker compose argument lists
backend reconciles deployment state from job completion
frontend shows lifecycle actions and returned job/deployment links
```

## Lifecycle Actions

Stage 9 adds these deployment actions:

```txt
refresh status
start
stop
restart
remove
```

These actions apply only to deployments ForgeBox already knows about through a deployment record.

## Safe Lifecycle Job Payloads

Lifecycle jobs may use only these payload keys:

```txt
deployment_id
deployment_name
runtime_deployment_id
template_id
```

Typical payload:

```json
{
  "deployment_id": "existing-deployment-id",
  "deployment_name": "whoami-demo",
  "runtime_deployment_id": "whoami-demo",
  "template_id": "whoami"
}
```

Blocked payload fields still include dangerous keys such as:

```txt
command
shell_command
compose_yaml
image
ports
volumes
environment
privileged
network_mode
devices
```

Both backend and agent validate this payload shape.

## Backend Endpoints

Stage 9 adds:

```txt
POST /api/v1/deployments/{deployment_id}/refresh
POST /api/v1/deployments/{deployment_id}/start
POST /api/v1/deployments/{deployment_id}/stop
POST /api/v1/deployments/{deployment_id}/restart
POST /api/v1/deployments/{deployment_id}/remove
```

These endpoints:

- validate that the deployment exists
- validate allowed status transitions
- validate that the linked agent still exists
- create a linked runtime job
- emit deployment events
- move deployments into `refreshing`, `restarting`, or `removing` when appropriate

They do **not** execute Docker directly.

## Agent Adapter Methods

The Docker Compose runtime adapter now exposes:

```txt
refresh_deployment(deployment_name, template_id=None)
start_deployment(deployment_name, template_id=None)
stop_deployment(deployment_name, template_id=None)
restart_deployment(deployment_name, template_id=None)
remove_deployment(deployment_name, template_id=None)
```

Safety rules:

- deployment names must match `^[a-z0-9][a-z0-9-]{1,61}[a-z0-9]$`
- runtime paths must stay under `FORGEBOX_AGENT_RUNTIME_DIR/compose/<deployment_name>`
- lifecycle methods never use `shell=True`
- commands use explicit argument lists only

Allowed command patterns include:

```txt
docker compose -p <deployment_name> -f <compose_file> ps
docker compose -p <deployment_name> -f <compose_file> start
docker compose -p <deployment_name> -f <compose_file> stop
docker compose -p <deployment_name> -f <compose_file> restart
docker compose -p <deployment_name> -f <compose_file> down
```

Stage 9 does **not** add arbitrary Docker or Compose execution.

## Frontend Actions

The deployment detail page at:

```txt
/deployments/[id]
```

now shows lifecycle controls based on the current deployment status:

- `Refresh status`
- `Start`
- `Stop`
- `Restart`
- `Remove`

The UI posts to deployment-scoped helper routes, not generic job creation. After an action is queued, the UI shows returned links for the created job and deployment record.

The page also shows:

- current status
- last updated time
- runtime deployment ID
- template ID when present
- last lifecycle job when present
- linked jobs
- events
- readable action errors

Removed deployments display this warning:

```txt
Removed deployments cannot be started unless redeploy is implemented later.
```

## Status Transition Rules

Stage 9 uses these deployment statuses:

```txt
pending
deploying
refreshing
running
stopped
restarting
failed
removing
removed
unknown
```

Lifecycle helper behavior:

- `refresh` moves a deployment into `refreshing` before the job runs
- `restart` moves a deployment into `restarting` before the job runs
- `remove` moves a deployment into `removing` before the job runs

Lifecycle completion mapping:

- refresh result `running` -> `running`
- refresh result `stopped` -> `stopped`
- refresh result `missing` -> `unknown`
- refresh result `removed` -> `removed`
- refresh result `unknown` -> `unknown`
- start success -> `running`
- stop success -> `stopped`
- restart success -> `running`
- remove success -> `removed`
- lifecycle failure -> `failed`

Each transition emits deployment events.

## Manual Test Flow

Start the stack:

```bash
docker compose up
```

Suggested manual flow:

1. Open `http://localhost:3000/app-templates`.
2. Deploy the built-in `whoami` template to the simulated agent.
3. Open the created deployment detail page.
4. Click `Refresh status`.
5. Click `Stop` and verify the deployment becomes `stopped`.
6. Click `Start` and verify the deployment becomes `running`.
7. Click `Restart`.
8. Click `Remove` and verify the deployment becomes `removed`.
9. Inspect linked jobs and events after each action.

Optional integration flow can still be gated behind:

```txt
FORGEBOX_RUN_DOCKER_INTEGRATION_TESTS=true
```

## Docker Socket Warning

Stage 9 does not change the Docker socket policy:

- agent may mount the Docker socket
- api must not
- web must not

This stage assumes lifecycle operations are executed only through the trusted agent runtime boundary.

## Current Limitations

Stage 9 intentionally does not add:

- arbitrary Compose YAML
- arbitrary Docker commands
- service log streaming
- shell or exec access
- custom ports, volumes, or environment variables
- redeploy
- realtime updates
- auth or RBAC

Lifecycle management remains limited to known ForgeBox deployments.

## Next Likely Stage

The next practical step is deeper deployment/runtime visibility built on the same safety boundary, for example:

- richer per-service status inspection
- gated integration coverage for lifecycle flows
- curated update or redeploy flows for trusted templates
