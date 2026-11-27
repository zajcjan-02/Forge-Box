# Stage 15B

Stage 15B gives ForgeBox a backend audit log store and an admin query API.

## What was added

- additive `audit_events` table plus Stage 15B Alembic migration
- backend audit event service helpers for record/list/detail
- request middleware that attaches safe `X-Request-ID` and `X-Correlation-ID` values to every request and response
- admin-only audit query routes:
  - `GET /api/v1/audit-events`
  - `GET /api/v1/audit-events/{audit_event_id}`
- explicit audit hooks for:
  - `auth.login_success`
  - `auth.login_failure`
  - `auth.logout`
  - `auth.access_denied`
  - `secret.created`
  - `secret.deleted`
  - `secret.used_for_deployment`
  - `deployment.created`
  - `deployment.lifecycle_requested`
  - `deployment.removed`
  - `job.created`
  - `job.cancelled`
  - `backup.run_created`
  - `restore.run_created`
  - `gateway_route.created`
  - `gateway_route.disabled`
  - `gateway_route.removed`

## Stored fields

Each audit row stores:

- event type
- actor type, actor id, and optional actor display
- resource type and resource id
- outcome and severity
- correlation id and request id
- human-readable message
- redacted `metadata_json`
- optional IP address and user agent
- creation timestamp

## Redaction rules

Audit rows are sanitized before persistence.

- secret-like metadata keys are replaced with `[REDACTED]`
- token-like string values are redacted
- traceback-like strings are redacted
- serialized metadata is capped at 16 KB
- unsafe request or correlation IDs are replaced with generated UUID values

Plaintext secret values are not stored in audit rows.

## Query API behavior

Stage 15B keeps audit reads conservative.

- authenticated admin users can list and read audit events
- non-admin users receive `403`
- list filters support `event_type`, `actor_type`, `actor_id`, `resource_type`, `resource_id`, `outcome`, `severity`, `correlation_id`, and `limit`
- default `limit` is `50`
- maximum `limit` is `200`

## Request ID behavior

Every request now gets:

- `X-Request-ID`
- `X-Correlation-ID`

If the incoming value is valid, ForgeBox preserves it. If it is missing or unsafe, ForgeBox replaces it with a generated safe identifier and returns the safe value in the response headers.

## Limitations

- audit reads are backend-only; there is no frontend activity timeline yet
- agent-originated generic audit reporting is still out of scope
- there is no export, retention, SIEM shipping, or immutable storage in Stage 15B
- `deployment.removed` is currently recorded when removal is requested through the backend API, not after runtime confirmation from an agent
