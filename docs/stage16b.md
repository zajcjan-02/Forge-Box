# Stage 16B

Stage 16B gives ForgeBox persistent backend state and APIs for health snapshots, alert rules, incidents, and incident events.

Stage 16A defined the contract and safety rules. Stage 16B stores those objects in the database and exposes human-facing API routes, but it still does not execute probes or evaluate alerts automatically.

## What Stage 16B Adds

- `health_snapshots`
- `alert_rules`
- `incidents`
- `incident_events`

The backend can now:

- store redacted health snapshots
- create alert rules from predefined safe rule types
- list and read alert rules
- create incidents through backend service helpers
- list incidents and incident history
- acknowledge, resolve, and close incidents through the API

## Health Snapshots

Health snapshots store:

- target type
- target id
- status
- summary
- observed timestamp
- source
- redacted metadata

Stage 16B adds:

- `GET /api/v1/health/snapshots`
- `GET /api/v1/health/targets/{target_type}/{target_id}/latest`

Snapshots are recorded through the backend service helper:

```python
record_health_snapshot(...)
```

There is still no external ingestion endpoint in this stage.

## Alert Rules

Alert rules store:

- name
- rule type
- severity
- target type
- target id
- enabled flag
- threshold json
- cooldown seconds
- creating user id
- redacted metadata

Stage 16B keeps alert rules intentionally narrow:

- only predefined rule types are accepted
- reserved rule types are rejected
- target ids must reference ForgeBox-owned resources when provided
- threshold json must match the selected rule type
- dangerous keys are rejected

API routes:

- `GET /api/v1/alert-rules`
- `POST /api/v1/alert-rules`
- `GET /api/v1/alert-rules/{rule_id}`
- `PATCH /api/v1/alert-rules/{rule_id}`
- `DELETE /api/v1/alert-rules/{rule_id}`

The delete route is a soft-disable behavior in this stage. It turns the rule off instead of hard-deleting the row.

## Incidents

Incidents store:

- linked rule id when present
- target type
- target id
- severity
- status
- title
- summary
- first seen timestamp
- last seen timestamp
- acknowledged, resolved, and closed timestamps
- redacted metadata

Incident events store:

- incident id
- event type
- level
- message
- actor type
- actor id
- redacted metadata

API routes:

- `GET /api/v1/incidents`
- `GET /api/v1/incidents/{incident_id}`
- `GET /api/v1/incidents/{incident_id}/events`
- `POST /api/v1/incidents/{incident_id}/acknowledge`
- `POST /api/v1/incidents/{incident_id}/resolve`
- `POST /api/v1/incidents/{incident_id}/close`

## Lifecycle Rules

Stage 16B enforces these action paths:

- acknowledge: `open -> acknowledged`
- resolve: `open -> resolved`, `acknowledged -> resolved`, `muted -> resolved`
- close: `resolved -> closed`

Forbidden transitions return `400`.

Each lifecycle action creates:

- an `incident_events` row
- an audit event when Stage 15 audit logging is available

## Why Probe Execution Is Still Missing

Stage 16B is storage and API only.

It does not add:

- live probe execution
- recurring evaluation loops
- arbitrary URL checks
- arbitrary command checks
- notifications

That separation is deliberate. ForgeBox can now manage health state safely without turning Stage 16B into a shell-execution or network-scanning feature.

The Stage 16B result is:

`ForgeBox can store and manage health states, alert rules, and incidents, but does not evaluate alerts yet.`
