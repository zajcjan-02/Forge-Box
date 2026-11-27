# ForgeBox Stage 9B

## Title

Stage 9B is **Refactor, Logic Audit, and Stabilization Gate**.

## What Stage 9B Changed

Stage 9B does not add product functionality.

It focuses on:

- validation consolidation
- sensitive-data redaction hardening
- agent job boundary cleanup
- regression coverage for security-sensitive paths
- documentation of current module boundaries

The main code changes are:

- added backend security helpers in `apps/api/app/core/security.py`
- centralized backend blocked runtime payload keys into that security module
- sanitized generic backend JSON response fields for jobs, deployments, deployment events, and node host info
- sanitized stored job results and host-info metadata before persistence
- extracted agent job-type and payload validation into `apps/agent/forgebox_agent/job_rules.py`
- added agent-side security helpers in `apps/agent/forgebox_agent/security.py`
- sanitized agent runtime log messages, failure reasons, and completed runtime results before they leave the agent
- expanded frontend redaction coverage in `apps/web/lib/safe-display.ts`
- added Stage 9B regression tests across backend, agent, and frontend

## What Was Intentionally Not Changed

Stage 9B did not add:

- new API endpoints
- new job types
- new deployment actions
- new templates
- new services in `docker compose`
- new runtime adapter capabilities
- database migrations

The Stage 9 public workflow remains the same:

- queue jobs from the API
- execute allowlisted runtime actions in the agent
- reconcile deployment status in the backend
- render the same pages and controls in the frontend

## Current Backend Boundaries

The backend route handlers were audited and are already mostly thin.

Current boundary summary:

- `api/v1/*`
  - request parsing
  - service invocation
  - HTTP error translation
- `services/agents.py`
  - registration
  - token verification
  - heartbeat
  - metrics submission
- `services/jobs.py`
  - job creation
  - agent-authenticated job transitions
  - linked deployment validation
- `services/job_rules.py`
  - job payload and log validation
- `services/deployments.py`
  - deployment lifecycle orchestration
  - deployment/job/event linkage
  - runtime result reconciliation
- `services/deployment_rules.py`
  - deployment validation and metadata sanitization
- `services/node_host_info.py`
  - local host-info collection
  - authenticated remote host-info submission
- `core/security.py`
  - blocked runtime payload keys
  - token-text redaction
  - recursive JSON redaction for sensitive keys and token-like values

The route layer still contains repeated `try/except` blocks for HTTP mapping, but not business logic. That repetition was left in place because removing it was lower value than tightening the sensitive-data paths.

## Current Agent Boundaries

The agent job and runtime boundaries were cleaned up without changing behavior.

Current boundary summary:

- `main.py`
  - loop orchestration
  - identity/bootstrap flow
  - heartbeat/metrics/job polling cadence
- `client.py`
  - HTTP transport to the API
- `jobs.py`
  - polling
  - job execution dispatch
  - runtime result handling
- `job_rules.py`
  - supported job types
  - payload validation for template deploy and lifecycle jobs
- `runtime/docker_compose.py`
  - Docker Compose command execution
  - runtime-directory safety checks
  - lifecycle command mapping
- `security.py`
  - token-text redaction
  - recursive result/log JSON sanitization

The runtime adapter behavior was intentionally not expanded. Stage 9 lifecycle operations remain fixed, allowlisted Docker Compose actions only.

## Current Frontend Structure

The frontend structure was audited and only lightly adjusted.

Current boundary summary:

- `lib/api.ts`
  - typed fetch helpers for backend resources and action routes
- `lib/safe-display.ts`
  - token-like text redaction
  - recursive redaction of sensitive JSON keys before display
- `components/ui/JsonBlock.tsx`
  - safe rendering of generic JSON objects
- `components/status/StatusBadge.tsx`
  - centralized status rendering, including unknown statuses
- detail pages under `app/*/[id]/page.tsx`
  - fetch data
  - compose cards/sections
  - delegate raw-object rendering to `JsonBlock`

No pages were added in Stage 9B.

## Security Audit Summary

Stage 9B explicitly audited:

- blocked runtime payload keys
- agent-authenticated job ownership
- deployment lifecycle rejection for removed deployments
- Docker runtime path safety
- token/hash exposure in backend JSON responses
- token-like data exposure in agent logs and runtime failure paths
- frontend JSON rendering of secret-shaped fields
- Docker socket policy in compose

### Bugs fixed

1. Generic backend JSON fields could expose secret-shaped keys and token-like values.

Affected surfaces included:

- job detail results
- deployment metadata
- deployment event metadata
- node host-info metadata

Fix:

- recursive JSON redaction now happens in backend storage-sensitive paths and response serialization paths

2. Agent runtime failures and runtime results could echo token-like values into agent logs or outbound completion/failure payloads.

Fix:

- runtime log lines, runtime failure messages, and runtime result payloads are sanitized before being logged or sent back to the API

### Verified policy that remains unchanged

- raw join tokens are not stored in the DB
- raw agent tokens are not stored in the DB
- agent-authenticated job endpoints still verify both token validity and job ownership
- `shell=True` is still not used for runtime subprocess execution
- only the agent uses the Docker socket policy for Docker management

## Test Coverage Summary

Stage 9B added or tightened regression coverage for:

- job detail response redaction
- node host-info metadata redaction
- removed deployment lifecycle rejection across all Stage 9 actions
- app-template deploy rejection of runtime override fields
- agent runtime result redaction before completion
- agent runtime failure/log redaction
- runtime path-escape rejection
- frontend safe-display helper recursion and key redaction

Existing coverage from earlier stages continues to cover:

- token hashing and registration flows
- agent-authenticated heartbeat/metrics/host-info/job endpoints
- deployment lifecycle transitions
- runtime adapter safety and command construction
- status badge fallback behavior
- node detail hostname labeling
- JsonBlock display safety

## Known Limitations

Stage 9B does not solve:

- auth or RBAC
- live deployment updates
- log streaming
- redeploy/update flows
- secret management beyond defensive redaction
- removal of all route-layer error-mapping repetition
- shared cross-app constants between backend and agent packaging

The backend and agent still duplicate some job-type strings because they are separate deployable applications. That duplication is reduced and organized, but not eliminated across app boundaries.

## Recommended Next Stage

The next stage should build on the stabilized Stage 9 foundation rather than reopen core cleanup again.

The most practical next step is deeper deployment visibility or controlled redeploy/update flows, using the same existing safety boundary:

- backend validates trusted actions
- agent executes fixed allowlisted runtime operations
- frontend renders sanitized status and result data
