# ForgeBox

ForgeBox is currently at **Stage 2: Agent Registration Foundation**.

The repository now provides:

- a FastAPI backend
- Swagger/OpenAPI
- a Next.js frontend shell
- PostgreSQL with Alembic migrations
- a local control-plane node model
- persisted local metric snapshots
- secure join-token and agent-token hashing
- a simulated ForgeBox agent service
- agent registration and heartbeat endpoints
- `/agents` list and detail pages
- a `/nodes` list page and `/nodes/[id]` detail page
- Docker Compose startup from the repository root

## Current scope

Included through Stage 2:

- monorepo structure
- FastAPI API scaffold
- PostgreSQL wiring
- additive Alembic migration history
- health and system info endpoints
- node and latest-metrics API endpoints
- agent join token, registration, heartbeat, list, and detail API endpoints
- Next.js shell page
- agent list and agent detail pages
- node list and node detail pages
- a simulated `apps/agent` Python service
- backend and frontend automated tests

Not included yet:

- orchestration/runtime control
- authentication/authorization
- Redis
- job scheduling
- metrics stacks such as Prometheus/Grafana/Loki
- deployment templates
- backups

## Run ForgeBox

From the repository root:

```bash
docker compose up
```

The default configuration is self-contained and uses sane local defaults. Environment values can be customized from `infra/.env.example`.

## Service URLs

- Frontend: `http://localhost:3000`
- Nodes page: `http://localhost:3000/nodes`
- Agents page: `http://localhost:3000/agents`
- Backend API: `http://localhost:8000`
- Swagger UI: `http://localhost:8000/docs`
- OpenAPI JSON: `http://localhost:8000/openapi.json`

## Stage 2 API surface

- `GET /health/live`
- `GET /health/ready`
- `GET /api/v1/system/info`
- `POST /api/v1/agent-join-tokens`
- `GET /api/v1/agent-join-tokens`
- `POST /api/v1/agents/register`
- `POST /api/v1/agents/heartbeat`
- `GET /api/v1/agents`
- `GET /api/v1/agents/{agent_id}`
- `GET /api/v1/nodes`
- `GET /api/v1/nodes/{node_id}`
- `GET /api/v1/nodes/{node_id}/metrics/latest`
- `POST /api/v1/nodes/local/refresh`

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
  web/    Next.js app, nodes and agents pages, Vitest tests
infra/    Docker Compose and example environment defaults
docs/     Stage documentation
```

## Notes

- PostgreSQL data persists in the named Docker volume `postgres_data`.
- Agent identity persists in the named Docker volume `agent_identity_data`.
- The API container waits for PostgreSQL and applies migrations before starting Uvicorn.
- The API ensures the local `local-control-plane` node exists on startup.
- The API can bootstrap a reusable development join token when `FORGEBOX_ENABLE_DEV_JOIN_TOKEN=true`.
- The simulated agent stores its identity locally and does not re-register on every restart.
- The web app uses `API_INTERNAL_URL` for server-side container-to-container API access.
- The backend test suite uses a real PostgreSQL connection, so run the `db` service first.
- Stage-specific notes live in `docs/stage0.md`, `docs/stage1.md`, and `docs/stage2.md`.
