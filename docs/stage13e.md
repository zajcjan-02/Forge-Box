# ForgeBox Stage 13E

## Title

Stage 13E is **Frontend Login, Session UX, and Protected App Shell**.

## What Changed

Stage 13C protected backend endpoints.

Stage 13D hardened and audited backend auth.

Stage 13E adds the frontend auth flow required to use that backend model from the ForgeBox web app.

Implemented in this stage:

- a `/login` page for human users
- same-origin frontend auth proxy routes under `apps/web/app/api/auth/*`
- centralized frontend auth helpers in `apps/web/lib/auth-client.ts`
- shared token and session storage helpers in `apps/web/lib/auth-session.ts`
- automatic Bearer token attachment for authenticated frontend requests
- middleware-based redirect protection for app routes
- an auth-aware app shell that shows the current user, role badge, and logout control
- centralized `401` and `403` handling for existing client-side action buttons
- frontend tests covering login, storage, redirects, shell rendering, and permission/error handling

## Login Flow

The current browser flow is:

1. user visits `/login`
2. user submits email and password
3. the frontend posts to the same-origin Next route `POST /api/auth/login`
4. that route proxies to backend `POST /api/v1/auth/login`
5. on success, the frontend stores the returned access token and current-user snapshot
6. the frontend redirects to the dashboard or requested app route

Related frontend auth proxy routes:

- `POST /api/auth/login`
- `GET /api/auth/me`
- `POST /api/auth/logout`
- `GET /api/auth/status`

These proxy routes keep browser auth calls same-origin so the frontend does not depend on cross-origin backend calls.

## Protected UI Behavior

Protected app routes now require a frontend session in normal UX.

Current behavior:

- visiting an app route without a stored token redirects to `/login`
- the shell hides itself on `/login`
- the protected shell shows current user name, email, role badge, and logout button
- client-side action buttons use a shared authenticated fetch helper instead of duplicating auth-header logic
- `401` responses clear the local session and send the browser back to `/login`
- `403` responses stay on the current page and show a readable permission-denied error

## Token Storage Strategy

Stage 13E uses the simplest frontend-compatible local-dev strategy:

- in-memory access token
- `localStorage` access token mirror
- non-httpOnly browser cookie mirror used only so Next middleware, server components, and Next route handlers can see the token

This is intentionally a development convenience, not the preferred long-term browser security model.

Preferred future improvement:

- httpOnly cookie-backed browser session

Current limitation:

- the token is still readable by frontend JavaScript because Stage 13E does not add backend cookie-session support

## Bootstrap Admin

The frontend login flow assumes Stage 13B bootstrap admin setup is available when no users exist.

Bootstrap environment variables:

- `FORGEBOX_BOOTSTRAP_ADMIN_EMAIL`
- `FORGEBOX_BOOTSTRAP_ADMIN_PASSWORD`
- `FORGEBOX_BOOTSTRAP_ADMIN_NAME`

If the users table is empty and those env vars are present, backend startup creates the initial admin user.

## Testing

Frontend verification commands used for this stage:

- `npm test -- --watch=false` in `apps/web`
- `npm run build` in `apps/web`

Cross-service verification expected by the stage contract:

- `python -m pytest tests` in `apps/api`
- `python -m pytest tests` in `apps/agent`

Frontend auth tests now cover:

- login page rendering
- login helper usage
- successful login token storage
- invalid-credentials UI
- shell current-user rendering
- logout/session clearing helpers
- unauthenticated route redirect behavior
- Bearer token attachment for authenticated fetches
- `401` session clearing
- `403` permission-denied messaging
- no access-token display in UI assertions

## Current Limitations

Stage 13E intentionally does not add:

- user-management screens
- password reset
- self-registration
- OAuth or OIDC
- refresh-token UX
- role-management UI
- httpOnly cookie sessions

## Result

ForgeBox now has a working login flow and a protected frontend shell backed by the Stage 13 backend auth model.
