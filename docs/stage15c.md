# Stage 15C

Stage 15C extends the Stage 15 audit pipeline to the agent side. ForgeBox agents can now report their own job, runtime, backup, and restore audit events back to the backend, and backend-created jobs carry a correlation ID that links control-plane requests to those agent-side events.

## What Stage 15C Adds

- a new agent-authenticated audit ingest route: `POST /api/v1/agents/audit-events`
- backend validation that infers the audit actor from the authenticated agent instead of trusting client-supplied actor fields
- job-level `correlation_id` storage and exposure through job reads plus agent poll responses
- correlation propagation from human request handlers that create jobs
- agent-side audit submission client support
- agent-side audit emission for:
  - `agent.job.polled`
  - `agent.job.started`
  - `agent.job.completed`
  - `agent.job.failed`
  - `agent.job.rejected`
  - `agent.runtime.action_started`
  - `agent.runtime.action_completed`
  - `agent.runtime.action_failed`
  - `agent.backup.started`
  - `agent.backup.completed`
  - `agent.backup.failed`
  - `agent.restore.started`
  - `agent.restore.completed`
  - `agent.restore.failed`
- backend and agent regression coverage for redaction, correlation propagation, and failure isolation

## Agent Audit Ingest Contract

The new agent route accepts:

- `agent_id`
- `agent_token`
- `event_type`
- `resource_type`
- `resource_id`
- `outcome`
- `severity`
- `correlation_id`
- `message`
- `metadata`

The backend does not accept client-supplied `actor_type` or `actor_id` for this route. The saved audit event always uses:

- `actor_type = "agent"`
- `actor_id = <authenticated agent id>`
- `actor_display = <authenticated agent name>`

The route also updates `last_seen_at` for the authenticated agent and its linked node.

## Correlation ID Flow

Stage 15C adds a nullable `jobs.correlation_id` column. When a human API request creates a job, the backend now copies the current `X-Correlation-ID` request context value into that job record.

That value is then returned in:

- normal job read responses
- template deploy, backup, restore, and runtime helper job payloads
- agent poll responses

The agent reuses that same `correlation_id` when it reports audit events about the job, which makes it possible to trace:

1. the original human request
2. the queued backend job
3. the agent execution lifecycle
4. the final job result and any stored audit rows

## Redaction Rules

Stage 15C keeps the Stage 15A and 14F safety contract in both directions:

- the agent redacts audit metadata before submitting it
- the backend redacts the submitted metadata again before storing it
- raw `agent_token`, `join_token`, secret values, tracebacks, and bearer-style headers must not survive into persisted audit rows

The agent audit submission path is best-effort. If the audit POST fails, the agent logs a safe warning and continues processing the job instead of blocking the loop.

## What Stage 15C Does Not Add

- frontend audit timeline screens
- external audit shipping, export, or retention controls
- new deployment/runtime behavior outside correlation and audit reporting
- arbitrary client control over agent audit actor identity

## Verification Focus

Stage 15C should now be verified across three areas:

- backend API tests for the new agent audit route and job correlation propagation
- agent tests for audit submission, emitted event sequences, and non-fatal audit failures
- endpoint inventory and Stage 9C matrix coverage for the new route
