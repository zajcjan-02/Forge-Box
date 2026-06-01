# ForgeBox Stage 13A

## Title

Stage 13A is **Authentication and Authorization Safety Contracts**.

## What Changed

Stage 13A does not turn authentication on.

It adds the contract that later stages will enforce:

- centralized role constants
- centralized permission constants
- a central role-to-permission matrix
- a code-backed endpoint permission inventory
- contract tests for permission decisions and route coverage
- Stage 13A auth documentation

The new backend contract lives in:

- `apps/api/app/core/authz.py`
- `apps/api/app/core/endpoint_permissions.py`

The new backend tests live in:

- `apps/api/tests/test_authz_contract.py`
- `apps/api/tests/test_endpoint_permissions_contract.py`

## Human And Agent Auth

ForgeBox now has an explicit split between:

- human-user auth
- agent auth

Human users will later authenticate with a login/session flow.

Agents keep their existing trust model:

- join token for bootstrap registration
- agent token for ongoing agent API calls

Stage 13A documents that these domains must stay separate. Human auth must not replace agent token checks, and human sessions must not be usable as agent credentials.

## Role And Permission Model

Stage 13A defines three roles:

- `admin`
- `operator`
- `viewer`

The permission catalog is centralized and includes:

- system, nodes, agents, jobs, deployments, templates, gateway, backups, restores, users, and audit permissions
- `templates.deploy` as a distinct action permission
- `agent_join_tokens.manage` as a distinct security-sensitive permission

The role matrix is intentionally fail-closed:

- `admin` uses `*` for all known permissions
- `operator` can operate infrastructure but cannot manage users
- `viewer` has read-only access
- unknown roles have no permissions
- unknown permissions are denied, even when the role contains `*`

## Endpoint Inventory

Stage 13A adds a route inventory that covers every non-framework FastAPI endpoint and classifies each route as:

- `public`
- `human`
- `agent`

The inventory does not enforce anything yet. It is a planning and testing artifact for later stages.

Current route coverage is validated by `apps/api/tests/test_endpoint_permissions_contract.py`.

## Bootstrap And Session Design

Stage 13A defines, but does not implement, the bootstrap-admin path:

- `FORGEBOX_BOOTSTRAP_ADMIN_EMAIL`
- `FORGEBOX_BOOTSTRAP_ADMIN_PASSWORD`
- `FORGEBOX_BOOTSTRAP_ADMIN_NAME`

Planned behavior for Stage 13B:

- bootstrap admin runs only when no users exist
- no self-registration path exists
- missing bootstrap config should surface a setup-required state

Session strategy is also defined, but not implemented:

- primary API strategy: Bearer JWT
- possible later frontend convenience layer: http-only cookie
- no refresh-token work in Stage 13A

Password policy is documented for later enforcement:

- minimum length: 12
- not empty
- not equal to the email
- preferred hash: `argon2id`
- acceptable fallback: `bcrypt`

## Not Implemented Yet

Stage 13A intentionally does not add:

- user tables
- login/logout/me endpoints
- password hashing
- session issuance
- auth middleware
- permission checks on live routes
- frontend login UX

Existing Stage 0-12 behavior should remain unchanged.

## Result

After Stage 13A, ForgeBox has a clear auth and RBAC blueprint, but the application still behaves as it did before auth enforcement.
