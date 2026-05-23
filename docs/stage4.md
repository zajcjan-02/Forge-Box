# ForgeBox Stage 4

## What Stage 4 adds

Stage 4 introduces the first safe control-plane-to-agent workflow in ForgeBox:

- persistent `jobs` records in PostgreSQL
- persistent `job_logs` records in PostgreSQL
- control-plane job creation, list, detail, log, and cancel APIs
- authenticated agent job poll and status-reporting APIs
- an allowlisted agent job executor for diagnostic actions only
- `/jobs` and `/jobs/[id]` frontend pages

Stage 4 is intentionally narrow. It adds auditable job lifecycle plumbing without turning the agent into a remote shell or deployment engine.

## Job lifecycle

Supported statuses:

- `queued`
- `dispatched`
- `running`
- `succeeded`
- `failed`
- `cancelled`
- `rejected`

Typical flow:

```txt
POST /api/v1/jobs
  -> queued
agent poll
  -> dispatched
agent start
  -> running
agent complete/fail/reject
  -> terminal state
```

Queued jobs can also be cancelled before the agent receives them.

## Allowed job types

Stage 4 keeps a strict allowlist in both the backend and the agent:

- `agent.ping`
- `agent.collect_metrics_once`
- `agent.self_check`

These jobs can only:

- verify the poll-to-complete flow
- trigger one immediate metrics submission through the existing metrics API
- run a small internal agent self-check

These jobs cannot:

- run shell commands
- control Docker or Docker Compose
- mount the Docker socket
- edit arbitrary host files
- deploy services
- stream container logs

## Agent polling and reporting flow

The simulated agent now:

1. loads or registers its identity
2. sends heartbeats on the existing interval
3. submits metrics on the existing interval
4. polls for the next job every `FORGEBOX_JOB_POLL_INTERVAL_SECONDS`
5. validates the job type against its local allowlist
6. reports `start`, log lines, and final `complete`, `fail`, or `reject`

Unknown job types are rejected by the agent without execution.

## New API endpoints

Control-plane endpoints:

- `POST /api/v1/jobs`
- `GET /api/v1/jobs`
- `GET /api/v1/jobs/{job_id}`
- `GET /api/v1/jobs/{job_id}/logs`
- `POST /api/v1/jobs/{job_id}/cancel`

Agent endpoints:

- `POST /api/v1/agents/jobs/poll`
- `POST /api/v1/agents/jobs/{job_id}/start`
- `POST /api/v1/agents/jobs/{job_id}/log`
- `POST /api/v1/agents/jobs/{job_id}/complete`
- `POST /api/v1/agents/jobs/{job_id}/fail`
- `POST /api/v1/agents/jobs/{job_id}/reject`

## Frontend pages

Stage 4 adds:

- `/jobs`
- `/jobs/[id]`

These pages show job type, status, target agent, target node, timestamps, payload/result, error text, and chronological logs.

## Run

From the repository root:

```bash
docker compose up
```

Key services remain:

- `db`
- `api`
- `web`
- `agent`

## Test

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
```

## Current limitations

Stage 4 still does not implement:

- deployment orchestration
- runtime adapters
- Redis or Celery
- remote shell execution
- Docker socket access
- WebSockets or streaming
- authentication/RBAC

## Next likely stage

The next safe extension is to reuse this job lifecycle foundation for more structured infrastructure tasks, while keeping the allowlist model and auditability intact.
