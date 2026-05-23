# ForgeBox Stage 2

## What Stage 2 adds

Stage 2 introduces the first distributed-system boundary in ForgeBox.

ForgeBox can now accept a minimal remote agent registration and keep that agent alive through heartbeats.

Stage 2 adds:

- `Agent` and `AgentJoinToken` domain models
- secure token hashing for join tokens and agent tokens
- agent registration and heartbeat backend APIs
- dev-only join token bootstrap for one-command Docker Compose startup
- a minimal Python agent app under `apps/agent`
- agent identity persistence inside the agent container volume
- frontend `/agents` and `/agents/[id]` pages
- node list support for remote agent-created worker nodes

## What the agent does

The Stage 2 agent can:

- load configuration from environment variables
- collect simple hostname and OS metadata
- register itself once with a join token
- store its returned agent identity locally
- send periodic heartbeats
- retry when the API is not ready yet

## What the agent does not do

Stage 2 intentionally does not include:

- Docker socket access
- remote command execution
- deployment orchestration
- job scheduling
- remote metrics collection
- log streaming
- WebSockets
- gRPC
- mTLS
- authentication or RBAC

## Join token flow

Join tokens authorize the first registration of an agent.

Stage 2 rules:

- raw join tokens are returned only from `POST /api/v1/agent-join-tokens`
- the database stores only `token_hash`
- list responses never expose the raw token or the hash
- expired, revoked, or used non-reusable tokens are rejected
- reusable tokens remain valid for development workflows

## Dev-only Docker Compose join token

Stage 2 keeps one-command startup through a development-only token bootstrap.

When the API starts with:

```txt
FORGEBOX_ENABLE_DEV_JOIN_TOKEN=true
FORGEBOX_DEV_JOIN_TOKEN=fb_join_dev_stage2_change_me
```

it ensures a reusable hashed join token exists in the database.

The Compose `agent` service receives the matching raw value through:

```txt
FORGEBOX_JOIN_TOKEN=fb_join_dev_stage2_change_me
```

This is development-only and is not a production registration flow.

## Registration flow

1. The agent starts and loads its environment config.
2. If the identity file exists, it loads `agent_id`, `node_id`, and `agent_token`.
3. If no identity exists, it sends `POST /api/v1/agents/register`.
4. The API validates the join token.
5. The API creates a remote worker node and agent record.
6. The API returns the raw agent token once.
7. The agent stores that identity locally.

## Heartbeat flow

1. The agent sends `POST /api/v1/agents/heartbeat`.
2. The API verifies the raw agent token against the stored hash.
3. The API updates agent `status` and `last_seen_at`.
4. The API updates the linked node `status` and `last_seen_at`.

## API endpoints

Stage 2 exposes:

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

## Frontend pages

Stage 2 adds:

- `/agents`
- `/agents/[id]`

The existing `/nodes` page now shows both the local control plane node and registered remote worker nodes.

## How to run

From the repository root:

```bash
docker compose up
```

Primary URLs:

- frontend: `http://localhost:3000`
- nodes page: `http://localhost:3000/nodes`
- agents page: `http://localhost:3000/agents`
- backend docs: `http://localhost:8000/docs`
- backend OpenAPI: `http://localhost:8000/openapi.json`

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

Stage 2 still does not implement:

- real production enrollment
- remote command execution
- remote metrics snapshots
- deployment actions
- runtime adapters
- authentication
- background jobs
- observability stacks

Stage 2 proves identity, registration, and heartbeat only.

## Likely next stage

The next practical direction is Stage 3 runtime capability work, such as controlled remote actions or deployment primitives, but only after the Stage 2 identity boundary is stable.
