# Stage 16C

Stage 16C makes ForgeBox health monitoring functional without turning the platform into an arbitrary probe runner.

Stage 16A defined the safety contract. Stage 16B added persistent health, alert-rule, and incident state. Stage 16C connects the agent loop to those backend services so ForgeBox can detect failing managed infrastructure and open incidents safely.

## What Stage 16C Adds

- agent-authenticated health snapshot ingestion
- agent reporting for its own runtime health
- agent reporting for ForgeBox-managed deployment health
- backend alert evaluation
- incident trigger, deduplication, cooldown, and auto-resolve behavior for simple health recoveries
- a manual evaluation route for testing and administration

## Agent Health Reporting

The agent reuses the existing polling loop. It does not start a separate unmanaged thread.

Each health cycle the agent reports:

- its own health snapshot
- agent version
- uptime
- heartbeat freshness
- runtime capability state
- health snapshots for backend-authorized managed deployments only

The backend ingestion route is:

- `POST /api/v1/agents/health-snapshots`

The agent must authenticate with its `agent_id` and `agent_token`. The backend accepts only:

- `target_type="agent"` for the calling agent itself
- `target_type="deployment"` for deployments owned by that agent and node

Snapshot metadata is redacted with the existing Stage 14 safety rules before storage or response serialization.

## Deployment Health Checks

Stage 16C keeps deployment checks narrow on purpose.

Allowed checks:

- Docker and Compose capability inspection already exposed by the runtime adapter
- ForgeBox-managed deployment refresh/status inspection through the runtime adapter

Not implemented:

- arbitrary URLs
- arbitrary hosts, IPs, CIDRs, or ports
- shell command probes
- user-defined expressions

The agent asks the backend which deployments it is allowed to inspect through:

- `POST /api/v1/agents/deployments/health-targets`

That route returns deployment IDs plus runtime deployment names and template metadata. The agent does not invent its own target inventory.

## Alert Evaluation

The backend evaluates enabled rules through:

- health snapshot ingestion
- `POST /api/v1/alerts/evaluate`

Stage 16C evaluates these rule types:

- `agent_stale`
- `deployment_not_running`
- `node_cpu_high`
- `node_memory_high`
- `node_disk_high`
- `job_failed`
- `backup_failed`
- `restore_failed`

If required data is missing, the backend marks the evaluation result as `skipped` and records why.

## Incident Deduplication And Cooldown

Stage 16C does not open a new incident every evaluation cycle.

Deduplication is keyed by:

- `rule_id`
- `target_type`
- `target_id`

If an open, acknowledged, or muted incident already exists:

- `last_seen_at` is updated
- the incident body is refreshed with redacted metadata
- repeated noise is suppressed during the configured cooldown window

For simple recoveries such as a managed deployment returning to `healthy`, Stage 16C auto-resolves the incident when the condition clears.

## Limitations

Stage 16C still does not add:

- notifications
- external monitoring integrations
- public status pages
- arbitrary HTTP probes
- arbitrary command execution
- frontend health pages

That boundary is deliberate. The result is useful health monitoring without widening ForgeBox into a scanning or shell-execution surface.

## Manual Test Flow

One safe manual flow is:

1. Register an agent and let it report metrics, heartbeat, and health snapshots.
2. Create an alert rule such as `agent_stale` or `deployment_not_running`.
3. Submit an unhealthy snapshot or create the matching failure condition.
4. Call `POST /api/v1/alerts/evaluate` if you want an immediate manual evaluation.
5. Read `GET /api/v1/incidents` and `GET /api/v1/incidents/{incident_id}/events`.
6. Submit a healthy recovery snapshot and verify the incident resolves when that rule supports auto-resolution.

The Stage 16C result is:

`ForgeBox can detect unhealthy managed infrastructure and create incidents safely.`
