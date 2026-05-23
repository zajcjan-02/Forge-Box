# ForgeBox Stage 5B

## Title

Stage 5B is **Backend Deployment Records and Runtime Job API**.

## What Stage 5B adds

Stage 5B builds on Stage 5A by adding backend persistence and helper APIs for deployment intent:

- `deployments` records
- `deployment_events` records
- optional `jobs.deployment_id` linkage
- deployment list/detail/event APIs
- runtime helper endpoints that queue safe runtime jobs

Stage 5B still does **not** execute Docker.

## Deployment model

Each deployment record stores:

- `id`
- `node_id`
- `agent_id`
- `name`
- `runtime`
- `status`
- `runtime_deployment_id`
- `working_directory`
- `metadata_json`
- `created_at`
- `updated_at`
- `last_seen_at`
- `removed_at`

Stage 5B uses the smoke deployment defaults:

- `name = forgebox-smoke-app`
- `runtime = docker_compose`
- `runtime_deployment_id = forgebox-smoke-app`

## Deployment event model

Each deployment event stores:

- `id`
- `deployment_id`
- `level`
- `event_type`
- `message`
- `metadata_json`
- `created_at`

Supported event types:

- `created`
- `job_created`
- `status_changed`
- `runtime_reported`
- `removed`
- `error`

Event messages and metadata are sanitized so tokens do not appear in stored responses.

## Deployment APIs

Stage 5B adds:

- `GET /api/v1/deployments`
- `GET /api/v1/deployments/{deployment_id}`
- `GET /api/v1/deployments/{deployment_id}/events`

`GET /api/v1/deployments` supports:

- `agent_id`
- `node_id`
- `status`
- `limit`

## Runtime helper endpoints

Stage 5B adds:

- `POST /api/v1/runtime/agents/{agent_id}/inspect`
- `POST /api/v1/runtime/agents/{agent_id}/smoke-app/deploy`
- `POST /api/v1/runtime/agents/{agent_id}/smoke-app/list`
- `POST /api/v1/runtime/agents/{agent_id}/smoke-app/stop`
- `POST /api/v1/runtime/agents/{agent_id}/smoke-app/remove`

These endpoints only create safe allowlisted jobs and deployment records. They do not execute Docker, do not accept custom compose YAML, and do not allow arbitrary image, port, volume, or env configuration.

## Why Docker is still not executed

Stage 5B intentionally does **not** add:

- Docker socket mounts
- Docker CLI calls
- Docker SDK calls
- Compose execution
- subprocess shell execution
- real smoke app deployment

The new helper APIs only queue jobs and record intent so Stage 5C can attach a real runtime adapter later.

## How Stage 5C will use these records

Stage 5C can reuse the Stage 5B records to:

- resolve which deployment a runtime job belongs to
- update deployment status from runtime results
- append deployment events as the adapter reports state
- keep job and deployment history auditable without inventing schema later

## How to test

Backend:

```bash
docker compose up -d db
cd apps/api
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
