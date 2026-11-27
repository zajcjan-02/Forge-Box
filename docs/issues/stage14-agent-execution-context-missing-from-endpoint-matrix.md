# Stage 14 Agent Execution Context Was Missing From The Endpoint Matrix

## Description
The Stage 14 endpoint resilience matrix did not cover the agent-only template execution-context route that delivers parameter values and resolved secret plaintext to the agent.

## Failed Endpoint
`POST /api/v1/agents/deployments/{deployment_id}/execution-context`

## Expected Behavior
The endpoint matrix should include this route with the standard Stage 9C shape:

- 3 success cases
- 2 bad-request cases
- success assertions tailored to the one route that is explicitly allowed to return plaintext secret values to the authenticated agent

## Actual Behavior
The route existed in the application router, but the Stage 9C matrix coverage test failed because no endpoint spec covered it.

## Possible Cause
Stage 14C added the execution-context route after the earlier matrix work, and the matrix spec list was not updated when the new endpoint landed.

## Fix
Added a dedicated Stage 14 execution-context spec to `apps/api/tests/test_endpoint_resilience_matrix.py` with:

- 3 success cases
- 2 bad-request cases
- explicit assertions for the allowed plaintext secret response shape
- structural coverage so the global route-to-matrix contract passes again

## Regression Test
`apps/api/tests/test_endpoint_resilience_matrix.py::test_endpoint_matrix_covers_all_application_routes`

## Retest
The Stage 9C structural matrix checks were rerun after the fix and passed.
