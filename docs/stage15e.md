# Stage 15E - Frontend Activity Timeline, Filters, Endpoint Matrix, and Docs

Stage 15E adds the first frontend audit timeline for ForgeBox operators.

## What shipped

- Added a new `/activity` page in the web app with newest-first audit events.
- Added a new `/activity/[id]` detail page for a single audit record.
- Added exact-match filter controls for `event_type`, `actor_type`, `resource_type`, `outcome`, and `severity`.
- Preserved scoped `actor_id`, `resource_id`, and `correlation_id` query filters when arriving from linked detail pages.
- Added lightweight filtered `Open activity` links from deployment, job, agent, backup run, restore run, and secret detail pages.
- Added frontend audit API helpers in `apps/web/lib/api.ts` and matching types in `apps/web/lib/api-types.ts`.
- Hardened frontend display sanitization so inline bearer/password/session-like values and traceback-style text do not leak in audit UI rendering.

## Verification

- Added web tests for the activity list and activity detail pages, including empty, unknown-value, redaction, and API-error states.
- Extended existing web detail-page tests to cover filtered activity links.
- Extended frontend redaction tests for inline sensitive strings and JSON rendering.
- Re-checked the backend endpoint resilience matrix for:
  - `GET /api/v1/audit-events`
  - `GET /api/v1/audit-events/{audit_event_id}`
  - `POST /api/v1/agents/audit-events`

No backend matrix edits were required during Stage 15E because those audit endpoints were already present with the required three success cases and two `400 bad_request` cases each.

## Out of scope

- No live activity streaming or websocket updates.
- No export, SIEM forwarding, alerting, retention, or download flow.
- No new audit event taxonomy beyond the existing Stage 15A-15D contracts.
