# ForgeBox Stage 5D

## Title

Stage 5D is **Deployment UI, Runtime Integration Polish, and End-to-End Validation**.

## Stage 5A to 5D flow

Stage 5 is intentionally split:

- Stage 5A locks down runtime job types, payload rules, and safety contracts.
- Stage 5B adds deployment records, deployment events, and helper APIs that queue runtime jobs.
- Stage 5C adds the real agent-side Docker Compose adapter for one hardcoded smoke app.
- Stage 5D adds the usable UI flow across agents, jobs, and deployments.

Stage 5D still supports only one safe smoke deployment. It does not add templates, arbitrary compose YAML, custom images, custom ports, custom volumes, or custom environment input.

## Docker socket warning

Stage 5C and 5D rely on mounting:

```txt
/var/run/docker.sock:/var/run/docker.sock
```

into the **agent only** for local development.

This is high-privilege Docker host access. The Docker socket is not mounted into:

- `api`
- `web`
- `db`

## Hardcoded smoke app

ForgeBox controls exactly one fixed deployment:

- project name: `forgebox-smoke-app`
- service name: `whoami`
- image: `traefik/whoami:v1.10`
- port: `18080:80`

The generated Compose file is static. API payloads and UI actions do not allow arbitrary YAML, image, port, volume, or env changes.

## Runtime environment

The agent uses:

- `FORGEBOX_ENABLE_DOCKER_COMPOSE_RUNTIME=true`
- `FORGEBOX_AGENT_RUNTIME_DIR=/var/lib/forgebox-agent/runtime`

Runtime execution remains disabled unless the enable flag is set to `true`.

## UI smoke deployment flow

Start the stack:

```bash
docker compose up
```

Then use the UI:

1. Open `http://localhost:3000/agents`.
2. Open the simulated agent detail page.
3. In `Runtime`, click `Inspect runtime capabilities`.
4. Review the queued job in `/jobs` or the redirected job detail page.
5. In `Smoke App Actions`, click `Deploy smoke app`.
6. Open `/deployments` and confirm the smoke deployment appears.
7. Open `/deployments/{deployment_id}` and watch linked jobs and events.
8. When the deployment reaches `running`, open `http://localhost:18080`.
9. Use `Stop smoke app` and `Remove smoke app` from the deployment detail page or the agent detail page.
10. Confirm the deployment eventually reaches `removed`.

## Swagger and API smoke deployment flow

Swagger is available at:

```txt
http://localhost:8000/docs
```

Typical flow:

1. `POST /api/v1/runtime/agents/{agent_id}/inspect`
2. `GET /api/v1/agents/{agent_id}/runtime/latest-capabilities`
3. `POST /api/v1/runtime/agents/{agent_id}/smoke-app/deploy`
4. `GET /api/v1/deployments`
5. `GET /api/v1/deployments/{deployment_id}`
6. `GET /api/v1/deployments/{deployment_id}/events`
7. `GET /api/v1/deployments/{deployment_id}/jobs`
8. `POST /api/v1/runtime/agents/{agent_id}/smoke-app/stop`
9. `POST /api/v1/runtime/agents/{agent_id}/smoke-app/remove`

## Stop and remove flow

Stopping the smoke app queues `runtime.compose.stop_smoke_app`.

Removing the smoke app queues `runtime.compose.remove_smoke_app`, marks the deployment `removing`, and after agent completion marks it `removed`.

The UI surfaces both the deployment event history and the linked runtime jobs so the state transition is visible without checking the database directly.

## Troubleshooting

- If `Inspect runtime capabilities` reports Docker unavailable, verify Docker Desktop is running and the agent can access `/var/run/docker.sock`.
- If Compose is unavailable, verify `docker compose version` works inside the agent container.
- If deploy fails with a bind error, port `18080` is already in use on the host.
- If the agent is missing from the UI, verify it registered with the configured join token and is still heartbeating.
- If the agent identity is stale, remove the persisted agent identity file in the agent state volume and let it register again in local development.
- If Docker socket access fails with permission denied, verify the socket mount exists only on the agent service and that Docker Desktop exposed the socket to Linux containers.

## Test commands

Backend:

```bash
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
npm run build
```
