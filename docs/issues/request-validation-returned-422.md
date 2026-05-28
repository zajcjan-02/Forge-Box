# Request Validation Returned 422

## Description
Malformed backend API requests were returning FastAPI's default `422 Unprocessable Entity` instead of the Stage 9C-required `400 Bad Request`.

## Failed Endpoint
`POST /api/v1/agent-join-tokens`

## Expected Behavior
Validation failures on `/api/v1/*` and `/health/*` should return `400` with a controlled JSON error body.

## Actual Behavior
Malformed payloads such as an invalid `expires_in_minutes` type returned `422`.

## Possible Cause
The application did not register a request-validation exception handler, so FastAPI's default validation response leaked through.

## Fix
Added a shared `RequestValidationError` handler for application API and health routes that converts malformed-request validation failures to sanitized `400` responses. Updated existing backend tests that intentionally exercised those validation paths.

## Regression Test
`apps/api/tests/test_endpoint_resilience_matrix.py::test_endpoint_resilience_matrix[POST /api/v1/agent-join-tokens-invalid_expiry_type]`

## Retest
The full endpoint resilience matrix was rerun after the fix.
