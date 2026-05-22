# ForgeBox Stage 0

## Goal

Stage 0 establishes the minimum viable ForgeBox foundation:

- FastAPI backend
- Next.js frontend shell
- PostgreSQL database
- Alembic migration flow
- Docker Compose startup from the repository root
- automated tests for backend and frontend behavior

This stage is intentionally narrow. It is a bootable baseline, not the product feature set.

## Current architecture

### Backend

- FastAPI application under `apps/api/app`
- routes:
  - `GET /health/live`
  - `GET /health/ready`
  - `GET /api/v1/system/info`
- typed settings via `pydantic-settings`
- SQLAlchemy session/engine management
- Alembic migration support

### Database

- PostgreSQL 16 in Docker Compose
- named volume persistence through `postgres_data`
- one real Stage 0 migration creating `system_settings`

### Frontend

- Next.js App Router app under `apps/web`
- landing page at `/`
- server-side backend info fetch with a graceful fallback

### Container startup

- root command: `docker compose up`
- services:
  - `db`
  - `api`
  - `web`
- API startup sequence:
  - wait for database
  - run Alembic upgrade
  - start Uvicorn

## Verified behavior

The current Stage 0 implementation was verified to provide:

- API live health response
- API ready health response backed by a real database connection
- API system info response
- Swagger UI availability
- OpenAPI JSON availability
- frontend shell page on port 3000
- backend and frontend automated test suites

## Current limitations

Stage 0 does not include:

- agents
- node registration
- deployment/orchestration logic
- authentication
- Redis
- background jobs
- metrics stack
- backup flows
- template registry
- runtime adapters

Those are deferred deliberately so the foundation stays small and testable.

## Likely next steps

The next practical Stage 1 direction is:

1. add real node-facing domain models
2. implement node registration and heartbeat flow
3. add node list and node detail API/UI surfaces
4. extend the schema around nodes and metrics

## Developer workflow

Start the stack:

```bash
docker compose up
```

Run backend tests:

```bash
docker compose up -d db
cd apps/api
python -m pytest tests
```

Run frontend tests:

```bash
cd apps/web
npm test
```
