# Stage 15D

Stage 15D is a backend-and-agent audit hardening pass. It does not change frontend product behavior and does not add the Stage 15 timeline UI.

## What Was Audited

- backend audit persistence and query handling
- backend audit hooks used by auth, secrets, jobs, deployments, backups, and restores
- agent audit submission and lifecycle event emission
- cross-system correlation and actor/resource consistency between backend jobs and agent-reported events

## What Was Refactored

- the backend agent audit ingest path now validates event/resource shape before persistence
- the backend agent audit ingest path now verifies that agent-reported `job`, `deployment`, `backup_run`, `restore_run`, `agent`, and `node` resources belong to the authenticated agent when those resource types are used
- the backend audit service now rejects mismatched job correlation IDs on agent-submitted job and run events when a linked job already has a correlation ID
- backend and agent audit message sanitizers now reuse the same secret-aware redaction behavior already used for audit metadata strings

## Bugs Fixed

- agent audit ingest previously authenticated the agent token but did not verify that the referenced audited resource belonged to that agent
- audit messages previously redacted ForgeBox token patterns but could still persist inline bearer-style or password-style values

## Regression Coverage Added

- backend contract tests for audit-message redaction
- backend API tests for:
  - agent audit ownership rejection
  - agent audit correlation mismatch rejection
  - agent audit event/resource-type mismatch rejection
  - secret creation still succeeding when audit persistence fails
  - job creation still succeeding when audit persistence fails
- backend unit coverage for `safe_record_audit_event()` rollback-and-suppress behavior
- agent contract tests for audit-message redaction
- agent client tests to ensure sanitized audit messages are submitted
- agent job-runner tests for redacted backup and restore failure audit metadata
- Stage 9C endpoint matrix updates so the agent audit route uses real owned resources instead of placeholder IDs

## Known Limitations

- audit reads are still backend-only; there is still no frontend activity timeline in Stage 15D
- deployment-scoped agent runtime audit events verify deployment ownership, but they do not attempt to infer a single originating job because deployments can legitimately accumulate multiple jobs over time
- full DB-backed backend regression execution still depends on local Postgres availability

## Why Frontend Was Not Touched

Stage 15D is explicitly a backend/agent refactor and security-audit stage. The work stays in backend services, agent code, tests, and docs so the upcoming timeline stage can build on a cleaner and safer audit foundation.
