# ForgeBox

ForgeBox is currently at **Stage 3: Agent Metrics Heartbeat**.

The repository now provides:

- a FastAPI backend
- Swagger/OpenAPI
- a Next.js frontend
- PostgreSQL with Alembic migrations
- a local control-plane node model
- persisted node metric snapshots
- secure join-token and agent-token hashing
- a simulated ForgeBox agent service
- agent registration, heartbeat, and metrics submission endpoints
- `/agents` and `/nodes` list/detail pages
- Docker Compose startup from the repository root

## Current scope

Included through Stage 3:

- monorepo structure
- FastAPI API scaffold
- PostgreSQL wiring
- additive Alembic migration history
- health and system info endpoints
- node list, detail, latest metrics, and recent metrics API endpoints
- agent join token, registration, heartbeat, metrics, list, and detail API endpoints
- Next.js landing page
- agent list and agent detail pages
- node list and node detail pages with remote metrics visibility
- a simulated `apps/agent` Python service
- backend, agent, and frontend automated tests

Not included yet:

- orchestration or runtime control
- authentication or authorization
- Redis
- job scheduling
- Docker socket access
- command execution
- container discovery or container metrics
- Prometheus, Grafana, Loki, or OpenTelemetry
- deployment templates
- backups

## Run ForgeBox

From the repository root:

```bash
docker compose up
```

## Service URLs

- Frontend: `http://localhost:3000`
- Nodes page: `http://localhost:3000/nodes`
- Agents page: `http://localhost:3000/agents`
- Backend API: `http://localhost:8000`
- Swagger UI: `http://localhost:8000/docs`
- OpenAPI JSON: `http://localhost:8000/openapi.json`

## Stage 3 API surface

- `GET /health/live`
- `GET /health/ready`
- `GET /api/v1/system/info`
- `GET /api/v1/nodes`
- `GET /api/v1/nodes/{node_id}`
- `GET /api/v1/nodes/{node_id}/metrics`
- `GET /api/v1/nodes/{node_id}/metrics/latest`
- `POST /api/v1/nodes/local/refresh`
- `POST /api/v1/agent-join-tokens`
- `GET /api/v1/agent-join-tokens`
- `POST /api/v1/agents/register`
- `POST /api/v1/agents/heartbeat`
- `POST /api/v1/agents/metrics`
- `GET /api/v1/agents`
- `GET /api/v1/agents/{agent_id}`

## Tests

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

Optional frontend production build check:

```bash
cd apps/web
npm run build
```

## Repository structure

```txt
apps/
  api/    FastAPI app, SQLAlchemy, Alembic, backend tests
  agent/  Python agent app, identity persistence, agent tests
  web/    Next.js app, nodes and agents pages, frontend tests
infra/    Compose-related project files
docs/     Stage documentation
```

## Notes

- PostgreSQL data persists in the named Docker volume `postgres_data`.
- Agent identity persists in the named Docker volume `agent_identity_data`.
- The API container waits for PostgreSQL and applies migrations before starting Uvicorn.
- The API ensures the local `local-control-plane` node exists on startup.
- The API can bootstrap a reusable development join token when `FORGEBOX_ENABLE_DEV_JOIN_TOKEN=true`.
- The simulated agent stores its identity locally and does not re-register on every restart.
- The simulated agent sends heartbeats and CPU, memory, disk, and uptime metrics.
- The web app uses `API_INTERNAL_URL` for server-side container-to-container API access.
- Stage-specific notes live in `docs/stage0.md`, `docs/stage1.md`, `docs/stage2.md`, and `docs/stage3.md`.
