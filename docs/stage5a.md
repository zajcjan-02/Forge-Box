# ForgeBox Stage 5A

## Title

Stage 5A is **Runtime Safety Contracts and Deployment Domain Skeleton**.

## Why Stage 5 is split

Stage 5 is the first stage that moves toward deployment control, so it is split to keep the safety boundary narrow:

- Stage 5A defines contracts, allowlists, constants, validation, and fake runtime behavior.
- Stage 5B will add backend deployment records and runtime job API shape.
- Stage 5C will add a Docker Compose adapter and smoke deployment execution.
- Stage 5D will add frontend deployment views and end-to-end runtime integration polish.

Stage 5A does **not** execute Docker or shell commands.

## Runtime safety model

ForgeBox keeps the Stage 4 allowlist model:

- the control plane may only create structured, allowlisted job intent
- the agent may only execute allowlisted handlers
- runtime job payloads must be exactly `{}` in Stage 5A
- dangerous runtime payload fields are rejected before persistence
- unsupported job types are rejected

This prevents Stage 5A from becoming arbitrary command execution.

## Allowed runtime jobs

Stage 5A adds these allowlisted runtime job types:

- `runtime.capabilities.inspect`
- `runtime.compose.deploy_smoke_app`
- `runtime.compose.list_deployments`
- `runtime.compose.stop_smoke_app`
- `runtime.compose.remove_smoke_app`

Behavior in Stage 5A:

- `runtime.capabilities.inspect` succeeds through a fake runtime adapter
- the other runtime jobs fail safely with `not implemented in Stage 5A`
- unknown runtime job types remain rejected

## Blocked runtime payload keys

Any non-empty runtime payload is rejected.

These dangerous keys are explicitly blocked:

- `command`
- `cmd`
- `shell`
- `shell_command`
- `compose_yaml`
- `compose_file`
- `dockerfile`
- `image`
- `ports`
- `volumes`
- `binds`
- `environment`
- `env`
- `privileged`
- `network_mode`
- `host_network`
- `devices`
- `cap_add`
- `cap_drop`

## Deployment domain skeleton

Stage 5A adds constants and schema skeletons for future deployment records.

Deployment statuses:

- `pending`
- `deploying`
- `running`
- `stopped`
- `failed`
- `removing`
- `removed`
- `unknown`

Deployment runtimes:

- `docker_compose`
- `unknown`

These contracts exist now so Stage 5B can add persistent deployment tables without widening the payload surface first.

## Runtime capability contract

The fake runtime adapter returns a stable Stage 5A capability shape:

```json
{
  "docker_available": false,
  "docker_version": null,
  "compose_available": false,
  "compose_version": null,
  "runtime": "docker_compose",
  "can_manage_forgebox_deployments": false
}
```

This is deterministic and does not call Docker.

## Why Docker execution does not exist yet

Stage 5A intentionally does **not** add:

- Docker socket mounts
- Docker CLI calls
- Docker SDK calls
- Compose file generation
- subprocess execution
- shell execution
- container deployment or removal

Those behaviors are deferred until later Stage 5 slices after the runtime safety contract is pinned down and tested.

## How to run tests

Backend:

```bash
docker compose up -d db
cd apps/api
python -m pytest tests
```

Agent:

```bash
cd apps/agent
python -m pytest tests
```

Frontend:

```bash
cd apps/web
npm test
```
