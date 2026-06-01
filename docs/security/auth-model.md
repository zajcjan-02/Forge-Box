# Auth Model

## Status

Stage 13B implements backend human-user authentication.

ForgeBox can now:

- create a bootstrap admin on startup when configured
- log in a human user
- issue a Bearer JWT
- return the current authenticated user
- report safe auth setup state

It still does not enforce authentication or authorization across the existing control-plane endpoints.

The current source of truth is:

- `apps/api/app/core/authz.py`
- `apps/api/app/core/endpoint_permissions.py`

## Auth Domains

ForgeBox has two auth domains and they must remain separate.

### Human Auth

Human users now authenticate to the backend API with email and password.

Implemented Stage 13B routes:

- `POST /api/v1/auth/login`
- `POST /api/v1/auth/logout`
- `GET /api/v1/auth/me`
- `GET /api/v1/auth/status`

Stage 13B uses Bearer JWTs for API auth.

### Agent Auth

Agents already use their own trust path:

- join token for registration bootstrap
- agent token for ongoing authenticated agent calls

Human auth must not:

- bypass agent token verification
- replace agent token verification
- be accepted on agent-only endpoints

## Roles

| Role | Purpose | Access summary |
| --- | --- | --- |
| `admin` | Full platform administrator | All known permissions through `*` |
| `operator` | Infrastructure operator | Read and manage infrastructure, deployments, gateway, backups, restores, jobs, agents, join tokens, and template deploys |
| `viewer` | Read-only observer | Read-only access to system, nodes, agents, jobs, deployments, templates, gateway, backups, restores, and audit |

Operator intentionally cannot:

- manage users
- change auth settings

Viewer intentionally cannot:

- create jobs
- deploy templates
- start, stop, restart, or remove deployments
- create join tokens
- trigger backup or restore actions
- change gateway routes

## Permissions

The central permission catalog is:

- `system.read`
- `nodes.read`
- `nodes.manage`
- `agents.read`
- `agents.manage`
- `agent_join_tokens.manage`
- `jobs.read`
- `jobs.manage`
- `deployments.read`
- `deployments.manage`
- `templates.read`
- `templates.deploy`
- `gateway.read`
- `gateway.manage`
- `backups.read`
- `backups.manage`
- `restores.read`
- `restores.manage`
- `users.read`
- `users.manage`
- `audit.read`

Permission decision rules:

- the permission list is centralized
- route files should not invent permission strings inline
- unknown roles resolve to no permissions
- unknown permissions are denied
- `admin` wildcard access applies only to known permissions

## Route Protection Classes

Every application endpoint is tagged with one of these classifications:

| Classification | Meaning |
| --- | --- |
| `public` | No auth planned for that route |
| `human` | Route will later require a human session plus a permission check |
| `agent` | Route stays on the existing agent-auth path |

Public routes in Stage 13A:

- health probes used by Docker and service monitoring

Agent routes in Stage 13A:

- registration bootstrap
- heartbeats
- metrics and host-info submission
- job polling and job state updates
- backup and restore agent callbacks

Human routes in Stage 13A:

- all remaining control-plane API routes

## Bootstrap Admin Contract

Bootstrap admin creation is implemented in Stage 13B.

Environment variables:

- `FORGEBOX_BOOTSTRAP_ADMIN_EMAIL`
- `FORGEBOX_BOOTSTRAP_ADMIN_PASSWORD`
- `FORGEBOX_BOOTSTRAP_ADMIN_NAME`

Required behavior:

- only create the bootstrap admin when no users exist
- never log the bootstrap password
- validate the bootstrap password before creating the account
- expose a setup-required state if there are no users and no bootstrap config
- do not support self-registration

Stage 13B behavior:

- if the users table is empty and all bootstrap env vars are present, startup creates an `admin` user
- if the users table already has any row, startup does nothing
- if the users table is empty and the bootstrap env vars are missing, startup continues and `/api/v1/auth/status` reports `bootstrap_required: true`

## Session Strategy

Stage 13B implements the first step of this direction:

- primary API auth: `Authorization: Bearer <jwt>`
- logout is stateless and does not blacklist tokens
- optional later browser convenience: http-only cookie
- refresh tokens are out of scope for Stage 13B

Relevant env vars:

- `FORGEBOX_AUTH_SECRET_KEY`
- `FORGEBOX_AUTH_TOKEN_EXPIRE_MINUTES`

Docker Compose currently provides a development secret by default. That value is only for local development and must be changed in real deployments.

## Password Policy

Minimum Stage 13 password rules:

- at least 12 characters
- not empty
- not equal to the user email

Hashing policy:

- preferred: `argon2id`
- acceptable fallback: `bcrypt`

Forbidden examples:

- plaintext storage
- raw SHA256 without a real password-hashing algorithm
- reversible encryption

## Auth Error Contract

Standard auth-related response meanings:

| Status | Meaning |
| --- | --- |
| `400` | Malformed auth request |
| `401` | Unauthenticated |
| `403` | Authenticated but insufficient permission |
| `404` | Resource missing |
| `409` | Conflicting setup or user state |

Error messages should stay low-disclosure.

Good example:

- `Invalid credentials`

Bad example:

- `Password hash mismatch for user admin@example.com`

## Audit Events

Stage 13A defines future auth audit event names:

- `user_login_succeeded`
- `user_login_failed`
- `user_logout`
- `bootstrap_admin_created`
- `user_created`
- `user_role_changed`
- `permission_denied`

Persistence and UI for those events are out of scope in Stage 13A.

## Not Yet Implemented

Current limitations after Stage 13B:

- route middleware
- endpoint enforcement
- frontend login flows
- refresh tokens
- OAuth or OIDC
- email invites
- password reset
- two-factor auth
