# Stage 9C

## What Stage 9C Adds

Stage 9C adds a backend-only endpoint resilience matrix for the FastAPI application.

The matrix lives in:

`apps/api/tests/test_endpoint_resilience_matrix.py`

It is the single main Stage 9C test file and covers every backend application endpoint exposed by the FastAPI app.

## How The Matrix Works

The matrix introspects the live FastAPI route table and compares it against the declared endpoint specs.

Each covered `(method, path)` pair must have exactly:

- `3` success cases
- `2` malformed-request cases

The malformed-request cases must return:

- `400 Bad Request`

The matrix also asserts:

- no application endpoint is missing from the matrix
- no stale matrix entry remains after a route is removed
- no case returns an unexpected `5xx`
- all responses are valid JSON for these endpoints
- response bodies do not leak sensitive credential material

## Endpoint Inclusion Rules

Included:

- `/health/*`
- `/api/v1/*`

Excluded:

- `/docs`
- `/redoc`
- `/openapi.json`
- framework/static asset routes

Each HTTP method and path combination is treated as a separate endpoint.

## Why Every Endpoint Has Five Requests

The Stage 9C contract is intentionally rigid.

Three success cases make sure the happy path is not tested only once.

Two malformed-request cases force each endpoint to prove that invalid client input is handled consistently and does not fall through to default framework behavior or an internal server error.

## Malformed Requests Return 400

Stage 9C standardizes malformed-request handling for application API routes and health routes.

Two backend changes support that:

- undeclared query parameters are rejected with `400`
- `RequestValidationError` responses for `/api/v1/*` and `/health/*` are converted from FastAPI's default `422` to sanitized `400`

Missing resources still use `404`.

State conflicts still use `409`.

Stage 9C only changes malformed-request handling, not normal business-state semantics.

## Secret Leak Policy

The matrix recursively inspects JSON responses for obvious secret-shaped data, token hashes, and raw ForgeBox token prefixes.

Two direct bootstrap responses are intentionally allowed to return raw credentials once because that behavior existed before Stage 9C and is required for client bootstrapping:

- `POST /api/v1/agent-join-tokens` may return the raw join token once
- `POST /api/v1/agents/register` may return the raw agent token once

Even for those responses, token hashes remain forbidden.

## Issue Documents

When the matrix finds a real backend bug, Stage 9C requires an issue document under `docs/issues/`.

Each issue document records:

- the failing endpoint
- expected versus actual behavior
- likely cause
- the fix
- the regression test
- confirmation that the full matrix was rerun

Current Stage 9C issue docs:

- `docs/issues/unexpected-query-params-accepted.md`
- `docs/issues/request-validation-returned-422.md`

## Running The Matrix

From the repository root:

```bash
python -m pytest apps/api/tests/test_endpoint_resilience_matrix.py
```

To rerun from the start and stop at the first failure during debugging:

```bash
python -m pytest apps/api/tests/test_endpoint_resilience_matrix.py -x -vv
```

## Adding Future Endpoints

When a new backend endpoint is added:

1. add one new `EndpointSpec` entry in `apps/api/tests/test_endpoint_resilience_matrix.py`
2. define exactly `3` success cases and `2` malformed `400` cases
3. rerun the matrix
4. keep the route inventory test passing

If the route inventory test fails, the matrix and the application routes are out of sync.

## Limitations

- The matrix is backend API coverage only; it does not test the frontend.
- Runtime and deployment helpers are tested at the API/job-creation layer and do not require Docker.
- The matrix is designed around malformed-request resilience, not exhaustive authorization or conflict-state coverage.
