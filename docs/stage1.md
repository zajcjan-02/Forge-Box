# ForgeBox Stage 1

## What Stage 1 adds

Stage 1 turns ForgeBox from a bootable shell into a system that can observe itself as the first node.

The new core concept is:

- `local-control-plane`

ForgeBox still runs as a single local control plane. There are no external agents yet.

Stage 1 adds:

- `Node` domain model
- `NodeMetricSnapshot` domain model
- local node ensure/create behavior on backend startup
- local metrics collection with `psutil`
- persisted metric snapshots in PostgreSQL
- node API endpoints
- frontend node list and node detail pages

## Local node concept

In Stage 1, ForgeBox monitors the environment it is running in and stores it as one node record.

Required Stage 1 semantics:

- `name`: `local-control-plane`
- `role`: `control-plane`
- `status`: `online`
- `runtime`: `docker-compose`
- `is_local`: `true`

This is intentionally not a distributed system yet.

## API endpoints

Stage 1 exposes:

- `GET /health/live`
- `GET /health/ready`
- `GET /api/v1/system/info`
- `GET /api/v1/nodes`
- `GET /api/v1/nodes/{node_id}`
- `GET /api/v1/nodes/{node_id}/metrics/latest`
- `POST /api/v1/nodes/local/refresh`

`POST /api/v1/nodes/local/refresh` forces a fresh metric snapshot to be collected and stored.

## Frontend pages

Stage 1 adds:

- `/nodes`
- `/nodes/[id]`

`/nodes` shows the known nodes list.

`/nodes/[id]` shows:

- node identity and status
- runtime and hostname
- latest CPU, memory, and disk usage
- fallback text when metrics do not exist yet

## How to run

From the repository root:

```bash
docker compose up
```

Primary URLs:

- frontend: `http://localhost:3000`
- nodes page: `http://localhost:3000/nodes`
- backend docs: `http://localhost:8000/docs`
- backend OpenAPI: `http://localhost:8000/openapi.json`

## How to test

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
npm run build
```

## Current limitations

Stage 1 still does not implement:

- external agents
- remote nodes
- WebSockets
- gRPC
- mTLS
- job system
- Docker runtime control
- deployment workflows
- authentication
- Redis
- Prometheus/Grafana/Loki
- backup/restore

Those are intentionally deferred.

## Intentional non-goals

Stage 1 is not about controlling infrastructure yet.

It is only about proving:

- ForgeBox can represent a node
- ForgeBox can collect local metrics
- ForgeBox can persist and expose those metrics
- ForgeBox can show them in the frontend

