# ForgeBox

ForgeBox Stage 0 is a clean, tested infrastructure shell for the future control plane. It provides:

- a FastAPI backend
- Swagger/OpenAPI out of the box
- a Next.js frontend shell
- a PostgreSQL database with Alembic migration support
- Docker Compose startup from the repository root

## Stage 0 scope

Included in Stage 0:

- monorepo structure
- FastAPI API scaffold
- PostgreSQL wiring
- one real Alembic migration
- health and system info endpoints
- Next.js shell page
- backend and frontend automated tests

Not included in Stage 0:

- agents
- orchestration/runtime control
- authentication/authorization
- Redis
- job scheduling
- metrics or observability stacks
- deployment templates
- backups

## Run Stage 0

From the repository root:

```bash
docker compose up
```

The default configuration is self-contained and uses sane local defaults. Environment values can be customized from `infra/.env.example`.

## Service URLs

- Frontend: `http://localhost:3000`
- Backend API: `http://localhost:8000`
- Swagger UI: `http://localhost:8000/docs`
- OpenAPI JSON: `http://localhost:8000/openapi.json`

## Tests

Backend:

```bash
docker compose up -d db
cd apps/api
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
  web/    Next.js app, Vitest tests
infra/    Docker Compose and example environment defaults
docs/     Stage documentation
```

## Notes

- PostgreSQL data persists in the named Docker volume `postgres_data`.
- The API container waits for PostgreSQL and applies migrations before starting Uvicorn.
- The backend test suite uses a real PostgreSQL connection, so run the `db` service first.
- Detailed Stage 0 architecture notes live in `docs/stage0.md`.
