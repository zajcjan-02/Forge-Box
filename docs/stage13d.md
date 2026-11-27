# ForgeBox Stage 13D

## Title

Stage 13D is **Backend/Auth Refactor and Security Audit, No Frontend**.

## What Was Audited

Stage 13D reviewed these backend auth areas:

- password hashing boundaries
- JWT creation and JWT verification boundaries
- current-user dependency isolation
- centralized permission checks
- route classification coverage and consistency
- human-auth versus agent-auth separation
- secret leakage in API responses and the endpoint matrix
- bootstrap admin safety and idempotency

## What Was Refactored

Stage 13D keeps Stage 13C behavior the same while cleaning up backend auth internals.

Implemented refactor work:

- isolated JWT claim construction and JWT claim decoding in `apps/api/app/services/auth.py`
- kept current-user resolution in `apps/api/app/api/authorization.py`
- kept permission decisions centralized in `apps/api/app/core/authz.py`
- added a public-route iterator in `apps/api/app/core/endpoint_permissions.py` for clearer audits and contracts
- tightened the Stage 9C/13C endpoint matrix so `access_token` is only allowed in login responses

## Bugs Found And Fixed

Stage 13D fixed one backend auth hardening gap:

- inactive users could be rejected at request-auth time but the lower-level token helper could still mint a JWT if called directly

Issue doc:

- `docs/issues/inactive-user-token-issuance.md`

Current behavior after the fix:

- inactive users cannot receive new access tokens
- a previously issued token is rejected once the user becomes inactive

## Route Classification Summary

ForgeBox backend routes remain split into three classes:

- `public`: health probes plus `POST /api/v1/auth/login` and `GET /api/v1/auth/status`
- `human`: all protected control-plane routes, including `GET /api/v1/auth/me` and `POST /api/v1/auth/logout`
- `agent`: agent registration, telemetry, job execution callbacks, and backup/restore agent callbacks

Audit assertions now verify:

- every application route is classified
- every human route has a mapped permission and passes through centralized authorization enforcement
- agent routes do not directly depend on the human current-user dependency
- agent tokens are rejected as human Bearer tokens
- human JWTs do not bypass agent-token checks

## Known Limitations

Stage 13D intentionally does not add:

- frontend login or logout UX
- refresh tokens
- cookie sessions
- user-management CRUD
- password reset
- OAuth or OIDC
- audit-log persistence for auth events

JWT role claims are still informational. Authorization uses the current database role on each request, so role changes take effect immediately on the next request with the same token.

## Why Frontend Was Not Touched

The stage contract explicitly required backend-only work. Stage 13D exists to harden and audit auth before any frontend login flow depends on it.

No product changes were made under `apps/web/`.

## Result

Stage 13C auth works the same, but backend auth code is cleaner, safer, and better tested.
