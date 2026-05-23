# ForgeBox Stage 5C

## Title

Stage 5C is **Agent Docker Compose Adapter and Smoke Deployment Execution**.

## Docker socket warning

Stage 5C is the first stage where the ForgeBox agent can control Docker Compose.

For local development only, the agent service mounts:

```txt
/var/run/docker.sock:/var/run/docker.sock
```

This is powerful host access and is intentionally limited to the agent container.

The Docker socket is **not** mounted into:

- `api`
- `web`
- `db`

## What Stage 5C adds

Stage 5C adds:

- a real agent-side Docker Compose runtime adapter
- runtime capability inspection using `docker` and `docker compose`
- one hardcoded ForgeBox smoke deployment
- stop/remove/list support for that smoke deployment
- runtime gating through environment variables
- deployment status and deployment event updates when linked runtime jobs finish

## Hardcoded smoke app

Stage 5C controls only one fixed deployment:

- project name: `forgebox-smoke-app`
- service name: `whoami`
- image: `traefik/whoami:v1.10`
- port: `18080:80`

The generated compose file is static and hardcoded. API payloads do not control image, ports, volumes, env, or compose YAML.

## Runtime environment variables

The agent now uses:

- `FORGEBOX_ENABLE_DOCKER_COMPOSE_RUNTIME`
- `FORGEBOX_AGENT_RUNTIME_DIR`

Runtime execution is disabled unless:

```txt
FORGEBOX_ENABLE_DOCKER_COMPOSE_RUNTIME=true
```

The runtime working directory stays under:

```txt
/var/lib/forgebox-agent/runtime
```

## Allowed runtime jobs

Stage 5C executes only these allowlisted jobs:

- `runtime.capabilities.inspect`
- `runtime.compose.deploy_smoke_app`
- `runtime.compose.list_deployments`
- `runtime.compose.stop_smoke_app`
- `runtime.compose.remove_smoke_app`

No arbitrary Docker or shell job types are accepted.

## Manual API flow

You can use Swagger at `http://localhost:8000/docs`.

Typical local flow:

1. `POST /api/v1/runtime/agents/{agent_id}/inspect`
2. `POST /api/v1/runtime/agents/{agent_id}/smoke-app/deploy`
3. wait for the agent to process the queued runtime job
4. `GET /api/v1/deployments`
5. `GET /api/v1/deployments/{deployment_id}/events`
6. `POST /api/v1/runtime/agents/{agent_id}/smoke-app/list`
7. `POST /api/v1/runtime/agents/{agent_id}/smoke-app/stop`
8. `POST /api/v1/runtime/agents/{agent_id}/smoke-app/remove`

The smoke app should be reachable at:

```txt
http://localhost:18080
```

## How to remove the smoke app

Use:

```txt
POST /api/v1/runtime/agents/{agent_id}/smoke-app/remove
```

This queues the allowlisted remove job and, after agent completion, marks the deployment as `removed`.

## Troubleshooting

- If runtime jobs fail immediately, verify `FORGEBOX_ENABLE_DOCKER_COMPOSE_RUNTIME=true`.
- If capability inspection reports Docker unavailable, verify the agent can access `/var/run/docker.sock`.
- If deploy fails with a bind error, port `18080` is already in use.
- If compose commands fail, verify Docker Compose is installed and available as `docker compose`.
- If a deployment record exists but the local compose file is gone, redeploy or remove the stale record through the helper flow.

## How to test

Backend:

```bash
docker compose up -d db
cd apps/api
$env:DATABASE_URL='postgresql+psycopg://forgebox:forgebox@localhost:5432/forgebox'
python -m alembic upgrade head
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
