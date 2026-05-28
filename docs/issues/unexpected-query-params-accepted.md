# Unexpected Query Parameters Were Accepted

## Description
Pure no-input backend endpoints accepted undeclared query parameters instead of rejecting malformed requests.

## Failed Endpoint
`GET /health/live`

## Expected Behavior
Requests with unexpected query parameters should return `400 Bad Request`.

## Actual Behavior
`GET /health/live?unexpected=1` returned `200 OK`.

## Possible Cause
The API routers did not enforce a strict query contract, so FastAPI ignored undeclared query keys by default.

## Fix
Added a shared request-validation dependency that inspects the matched FastAPI route and rejects undeclared query parameters with `400`.

## Regression Test
`apps/api/tests/test_endpoint_resilience_matrix.py::test_endpoint_resilience_matrix[GET /health/live-unexpected_query]`

## Retest
The full endpoint resilience matrix was rerun after the fix.
