# Stage 16E

Stage 16E turns the existing Stage 16 backend and agent health work into an operator-facing UI.

Stage 16A defined the safety contract. Stage 16B added persistent health, alert-rule, and incident APIs. Stage 16C connected agent reporting and evaluation. Stage 16D hardened the backend and agent loop. Stage 16E adds the health dashboard, incident workflow pages, alert-rule pages, and frontend test coverage that sit on top of that existing API surface.

## What Stage 16E Adds

- `/health` dashboard for recent system health
- `/incidents` list view with simple query-param filters
- `/incidents/{incident_id}` detail view with timeline and lifecycle actions
- `/alert-rules` list view for predefined safe rules
- `/alert-rules/{rule_id}` detail view with latest target health and related incidents
- `/alert-rules/new` curated create flow for safe rule types only
- latest health and related incident sections on node, agent, deployment, job, backup-run, and restore-run detail pages
- frontend proxy routes for alert-rule creation and incident lifecycle actions

## Health Dashboard

The dashboard now shows:

- overall health summary
- healthy, degraded, unhealthy, and stale counts
- active critical incidents
- recent incidents
- stale agents
- unhealthy deployments
- recent health snapshots

The page uses existing Stage 16 APIs and handles empty states, API errors, and unknown health statuses without crashing.

## Incidents UI

The incident list shows:

- title
- severity
- status
- target
- first seen
- last seen
- rule link

Supported filters:

- `status`
- `severity`
- `target_type`

The incident detail page shows:

- lifecycle summary
- target and rule links
- acknowledged, resolved, and closed timestamps
- event timeline
- redacted incident and event metadata

Supported lifecycle actions:

- `acknowledge`
- `resolve`
- `close`

Only valid actions render for the current incident state.

## Alert Rules UI

Stage 16E keeps the rule-creation surface intentionally narrow.

The create form supports only these predefined rule types:

- `agent_stale`
- `deployment_not_running`
- `job_failed`
- `backup_failed`
- `restore_failed`

It does not expose:

- custom commands
- custom URLs
- custom hosts or IPs
- custom expressions
- raw JSON editors for dangerous thresholds

That boundary keeps the web UI aligned with the Stage 16 safety model instead of turning the product into an arbitrary probe runner.

## Endpoint Matrix Note

Stage 16E does not add new FastAPI endpoints. It consumes the Stage 16 health, alert-rule, and incident routes that already exist in the backend.

The endpoint resilience matrix remains responsible for:

- all health snapshot routes
- alert-rule CRUD and manual evaluation routes
- incident list, detail, event, acknowledge, resolve, and close routes
- agent health ingestion routes

## Why Notifications Are Still Not Included

External notification delivery is still intentionally out of scope.

ForgeBox can now surface incidents clearly inside the product, but Stage 16E still does not add:

- email notifications
- webhooks
- PagerDuty or Slack integrations
- public status pages

That keeps the health feature set useful without widening credential handling, delivery retries, or outbound integration complexity before the core incident model is stable.

## Manual Test Flow

One safe manual flow is:

1. Start the stack and open the web app.
2. Create or use an existing safe alert rule such as `agent_stale` or `deployment_not_running`.
3. Generate a matching failure condition or submit a test health snapshot through the existing backend flow.
4. Open `/health` and verify the dashboard cards, incidents, and snapshots update.
5. Open `/incidents` and confirm filtering by `status`, `severity`, or `target_type`.
6. Open an incident detail page and verify events plus redacted metadata.
7. Use `acknowledge`, `resolve`, or `close` where valid and confirm the page refreshes into the new lifecycle state.
8. Open `/alert-rules` and `/alert-rules/{rule_id}` to verify safe rule details, related incidents, and latest target health.

## Known Limitations

- there are still no external notification channels
- there is still no UI for reserved backend-only probe types
- there is still no arbitrary command, URL, host, or expression probe surface
- full DB-backed backend regression execution still depends on local Postgres and Docker availability

The Stage 16E result is:

`ForgeBox users can see system health, understand incidents, and manage predefined alert rules from the UI.`
