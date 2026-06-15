# ForgeBox

ForgeBox is currently at **Stage 16E: Health Dashboard, Incidents, and Alert Rules UI**.

The repository now provides:

- a FastAPI control plane with auth, authorization, audit events, secrets, deployments, gateway routes, backups, restore flows, health snapshots, alert rules, and incidents
- a simulated Python agent with allowlisted runtime, backup, restore, audit reporting behavior, and managed deployment health reporting
- a Next.js operator UI for health, incidents, alert rules, templates, secrets, nodes, agents, jobs, deployments, gateway routes, backups, restores, and activity
- PostgreSQL with additive Alembic migrations
- Docker Compose startup from the repository root

## Run ForgeBox

From the repository root:

```bash
docker compose up
```

## Service URLs

- Frontend: `http://localhost:3000`
- Backend API: `http://localhost:8000`
- Swagger UI: `http://localhost:8000/docs`
- OpenAPI JSON: `http://localhost:8000/openapi.json`
- Local gateway: `http://localhost:8080`

## Tests

Backend:

```bash
docker compose up -d db
cd apps/api
uv run --extra dev pytest
```

Agent:

```bash
cd apps/agent
uv run --extra dev pytest
```

Frontend:

```bash
cd apps/web
npm test -- --watch=false
npm run build
```

## Repository structure

```txt
apps/
  api/    FastAPI app, SQLAlchemy, Alembic, backend tests
  agent/  Simulated ForgeBox agent, runtime helpers, backup/restore logic, agent tests
  web/    Next.js operator UI, proxy routes, frontend tests
docs/     Stage notes, issue writeups, and security contracts
gateway/  Bootstrap Caddy config for the local gateway
infra/    Compose-related project files
```

## Docs

- Stage notes live under `docs/stage0.md` through `docs/stage16e.md`.
- Security contracts live under `docs/security/`.
- Recorded issue writeups live under `docs/issues/`.

## Notes

- PostgreSQL data persists in the named Docker volume `postgres_data`.
- Agent identity persists in the named Docker volume `agent_identity_data`.
- The API ensures the local `local-control-plane` node exists on startup and records local host info.
- The local gateway stays loopback-bound on `127.0.0.1:8080`.
- The web app uses `API_INTERNAL_URL` for server-side container-to-container API access.

## Disclaimer

- This repository contains AI-generated code.
- Full backend regression execution depends on local Docker/Postgres availability.
