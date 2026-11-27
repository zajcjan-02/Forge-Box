# ForgeBox Stage 3

## What Stage 3 adds

Stage 3 makes the simulated ForgeBox agent useful for observability without giving it any control power.

This stage adds:

- agent-side CPU, memory, disk, and uptime collection with `psutil`
- periodic agent metric submission to the control plane
- authenticated backend metric ingestion through `POST /api/v1/agents/metrics`
- persisted remote node metric snapshots in `node_metric_snapshots`
- recent node metrics reads through `GET /api/v1/nodes/{node_id}/metrics`
- frontend node detail visibility for latest and recent remote metrics

## Agent metrics flow

```txt
ForgeBox Agent
  -> collect local metrics
  -> POST /api/v1/agents/metrics
  -> backend verifies agent token
  -> backend resolves the linked node
  -> backend stores a node_metric_snapshots row
  -> frontend /nodes/[id] displays the latest metrics
```

## Metric fields

The Stage 3 agent sends:

- `cpu_percent`
- `memory_total_bytes`
- `memory_used_bytes`
- `memory_percent`
- `disk_total_bytes`
- `disk_used_bytes`
- `disk_percent`
- `uptime_seconds`
- `collected_at`

## API additions

### `POST /api/v1/agents/metrics`

- authenticates the agent with `agent_id` and `agent_token`
- ignores any client attempt to choose a different `node_id`
- stores the metric snapshot for the authenticated agent node
- updates agent and node `last_seen_at`
- sets agent and node status to `online`

### `GET /api/v1/nodes/{node_id}/metrics`

- returns recent metric snapshots ordered newest first
- defaults to `limit=20`
- caps `limit` at `100`
- returns `[]` when the node exists but has no metrics

## Docker Compose behavior

The root `docker compose up` stack still starts:

- `db`
- `api`
- `web`
- `agent`

The simulated agent:

1. loads or registers its identity
2. sends heartbeats
3. collects metrics on an interval
4. submits metrics on an interval

Relevant environment variables:

- `FORGEBOX_API_URL`
- `FORGEBOX_JOIN_TOKEN`
- `FORGEBOX_AGENT_NAME`
- `FORGEBOX_AGENT_VERSION`
- `FORGEBOX_HEARTBEAT_INTERVAL_SECONDS`
- `FORGEBOX_METRICS_INTERVAL_SECONDS`
- `FORGEBOX_AGENT_DISK_PATH`
- `FORGEBOX_AGENT_IDENTITY_PATH`

## What the agent still cannot do

Stage 3 still does not allow:

- Docker socket access
- command execution
- service deployment
- job execution
- log streaming
- container metrics
- host modification

The agent only reports observability data.

## How to run

From the repository root:

```bash
docker compose up
```

## How to test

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
npm run build
```

## Current limitations

- no charts yet on the frontend
- no container-level metrics
- no automatic identity reset on stale credentials
- no orchestration or remote control features

## Next likely stage

The next safe direction is deeper observability or carefully scoped remote runtime actions, but only after keeping the Stage 3 identity and metrics boundary stable.
