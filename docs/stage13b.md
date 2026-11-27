# ForgeBox Stage 13B

## Title

Stage 13B is **Backend User Auth, Sessions, and Bootstrap Admin**.

## What Changed

Stage 13B adds backend human-user authentication without locking down the rest of the API.

Implemented in this stage:

- `users` database table
- password hashing with `argon2id`
- bootstrap-admin creation on API startup
- Bearer JWT access tokens
- `POST /api/v1/auth/login`
- `GET /api/v1/auth/me`
- `POST /api/v1/auth/logout`
- `GET /api/v1/auth/status`
- backend tests for auth bootstrapping, login, token claims, and current-user lookup

Authorization enforcement across the existing control-plane routes is still deferred to Stage 13C.

## User Model

Stage 13B adds a `users` table with:

- `id`
- `email`
- `name`
- `password_hash`
- `role`
- `is_active`
- `last_login_at`
- `created_at`
- `updated_at`

Important behavior:

- emails are normalized to lowercase
- email is unique
- password hashes are never returned by the API
- role is constrained to known Stage 13A roles
- inactive users cannot log in

## Password Hashing

Passwords are hashed with `argon2id`.

Stage 13B does not store plaintext passwords and does not use manual SHA256 or reversible encryption.

The current helpers live in:

- `apps/api/app/services/auth.py`

## Bootstrap Admin

On API startup, ForgeBox now checks whether the `users` table is empty.

If no users exist and all three env vars are present, it creates a bootstrap admin:

- `FORGEBOX_BOOTSTRAP_ADMIN_EMAIL`
- `FORGEBOX_BOOTSTRAP_ADMIN_PASSWORD`
- `FORGEBOX_BOOTSTRAP_ADMIN_NAME`

Bootstrap behavior:

- only runs when there are no users
- normalizes the email
- validates the password before hashing
- assigns role `admin`
- is idempotent across restarts because subsequent startups see a non-empty users table

If no users exist and bootstrap env vars are not set, the API still boots and `GET /api/v1/auth/status` reports that setup is still required.

## JWT Strategy

Stage 13B uses Bearer JWTs for backend human auth.

Relevant env vars:

- `FORGEBOX_AUTH_SECRET_KEY`
- `FORGEBOX_AUTH_TOKEN_EXPIRE_MINUTES`

Token claims include:

- `sub`
- `email`
- `role`
- `iat`
- `exp`

No password hash is included in the token.

Docker Compose now provides a development auth secret by default. That secret is only for local development and must be changed for real use.

## Login Flow

Current flow:

1. `POST /api/v1/auth/login` with email and password
2. receive a Bearer token plus safe user fields
3. call `GET /api/v1/auth/me` with `Authorization: Bearer <token>`
4. optionally call `POST /api/v1/auth/logout`

Logout is intentionally stateless in Stage 13B:

- it validates the presented bearer token
- it returns `{"status":"ok"}`
- it does not blacklist tokens yet

## Auth Status

`GET /api/v1/auth/status` returns only safe setup state:

- `auth_enabled`
- `has_users`
- `bootstrap_required`

It does not expose secrets, hashes, or bootstrap passwords.

## Not Implemented Yet

Stage 13B intentionally does not add:

- authorization enforcement across the existing app
- refresh tokens
- password reset
- self-registration
- user-management CRUD
- frontend login UI

## Result

After Stage 13B, ForgeBox can authenticate human users and return the current user, but authorization is not enforced across the rest of the application yet.
