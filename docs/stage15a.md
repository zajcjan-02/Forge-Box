# Stage 15A

Stage 15A defines ForgeBox's audit event language and safety contract before any audit data is stored, queried, or shown in the UI.

## Why Audit Logging Matters

By Stage 14, ForgeBox can authenticate users, authorize actions, manage deployments, route traffic, back up data, restore deployments, and store secrets. At that point the platform needs a consistent answer to:

- who performed an action
- what changed
- when it happened
- whether it succeeded
- whether the actor was a user, an agent, or the system

Audit logging is only useful if it is safe. ForgeBox audit events must preserve investigation value without turning the audit trail into another place where secrets leak.

## What Stage 15A Adds

Stage 15A adds contract-only backend and agent groundwork:

- audit actor, resource, outcome, and severity constants
- a fixed audit event taxonomy
- a strict backend `AuditEvent` schema contract
- request and correlation ID header constants plus sanitizers
- audit metadata redaction and size validation helpers
- unit tests for taxonomy, redaction, and safety rules

Stage 15A does not add persistence, endpoints, middleware hooks, or frontend timeline screens.

## Event Taxonomy

The Stage 15A event naming convention is dot-separated lowercase segments, for example:

- `auth.login_success`
- `secret.created`
- `job.completed`
- `deployment.lifecycle_failed`
- `backup.run_created`
- `restore.run_completed`
- `gateway_route.apply_failed`

The backend contract defines required groups for:

- auth
- secret
- agent
- job
- deployment
- backup and restore
- gateway

## Actor, Resource, Outcome, and Severity Meanings

Actor types:

- `user`: authenticated human user
- `agent`: authenticated ForgeBox agent
- `system`: automated system action
- `anonymous`: unauthenticated request
- `unknown`: actor could not be resolved

Resource types:

- `node`
- `agent`
- `job`
- `deployment`
- `gateway_route`
- `app_template`
- `backup_policy`
- `backup_run`
- `restore_run`
- `secret`
- `user`
- `session`
- `auth`
- `system`

Outcomes:

- `success`
- `failure`
- `denied`
- `validation_error`
- `not_found`
- `conflict`
- `cancelled`
- `unknown`

Severities:

- `debug`
- `info`
- `warning`
- `error`
- `critical`

The default severity is `info`.

## Correlation ID Contract

Stage 15A defines the future request-tracing headers:

- `X-Request-ID`
- `X-Correlation-ID`

The sanitizers currently enforce:

- optional input
- safe string or UUID-like formatting
- maximum length limits
- rejection of newlines and control characters

Later stages can generate these values automatically when they are missing.

## Redaction Rules

Audit metadata is redacted recursively and must not preserve sensitive values. Stage 15A treats these categories as sensitive:

- token
- secret
- password
- credential
- api key
- private key
- session
- cookie
- authorization
- encrypted value
- ciphertext
- agent token
- join token
- token hash

Sensitive keys keep their metadata key name but replace the value with `[REDACTED]`. Token-like ForgeBox values embedded inside otherwise safe strings are normalized to `[redacted-token]`.

Audit metadata also:

- must remain JSON-compatible
- must use string keys
- rejects binary data
- rejects oversized serialized payloads above 16 KB
- redacts traceback-like or header-like secret strings instead of preserving them raw

## What Is Intentionally Not Persisted Yet

Stage 15A does not add:

- an audit database table
- audit API endpoints
- frontend activity timeline pages
- middleware-based automatic event logging
- agent event reporting to the backend
- retention, export, or SIEM integration

ForgeBox now has the audit vocabulary and safety rules, but not the storage pipeline.

## Next Stages

- Stage 15B: backend audit storage, hooks, and query API
- Stage 15C: agent audit reporting and correlation IDs
- Stage 15D: backend and agent audit refactor plus security audit
- Stage 15E: frontend activity timeline, filters, endpoint matrix, and docs
