# Stage 14F

Stage 14F closes the Stage 14 rollout with resilience coverage, leak regression tests, and final security documentation.

## Final Behavior

- stored secrets remain backend-managed and encrypted at rest
- template deploys submit `secret_id` references instead of plaintext
- the agent-only execution-context route resolves those references to plaintext only for the authenticated agent that owns the deployment job
- public backend responses and frontend JSON views redact sensitive keys and sensitive values instead of only hiding the key names
- the Stage 9C endpoint matrix now covers the Stage 14 secret endpoints, parameterized template deploys, and the agent execution-context route

## How Secrets Work

1. A user creates a secret through the backend or web UI with a write-only plaintext value.
2. The backend stores only encrypted secret material plus safe metadata.
3. Template deploy requests reference stored secrets by `secret_id`.
4. The agent requests deployment execution context for its job and receives template parameters plus the resolved secret plaintext needed for runtime execution.
5. Runtime logs, API responses, stored job results, deployment metadata, and frontend JSON blocks redact sensitive keys and values unless the route is explicitly allowed to expose plaintext to the authenticated agent.

## Redaction Contract

- token-like strings such as `fb_agent_*` and `fb_join_*` are sanitized to `[redacted-token]`
- sensitive JSON keys are replaced with `[redacted-key-N]`
- values under sensitive keys are replaced with `[REDACTED]`
- Stage 14F regression coverage now explicitly guards against leaks of:
  - plaintext secret values
  - `encrypted_value`
  - `agent_token`
  - `join_token`
  - `token_hash`
  - password values
  - API key values

## How To Test

Backend fast checks:

- `python -m py_compile app\core\security.py tests\test_template_parameter_contracts.py tests\test_endpoint_resilience_matrix.py tests\test_deployment_services.py`
- `python -m pytest tests/test_template_parameter_contracts.py -x -vv`
- `python -m pytest tests/test_endpoint_resilience_matrix.py::test_every_endpoint_has_exactly_five_cases tests/test_endpoint_resilience_matrix.py::test_every_endpoint_has_three_success_and_two_bad_request_cases tests/test_endpoint_resilience_matrix.py::test_endpoint_matrix_covers_all_application_routes tests/test_endpoint_resilience_matrix.py::test_endpoint_matrix_covers_all_gateway_routes tests/test_endpoint_resilience_matrix.py::test_every_gateway_endpoint_has_three_success_and_two_bad_request_cases -x -vv`

Agent checks:

- `python -m py_compile forgebox_agent\security.py tests\test_template_parameter_contracts.py tests\test_jobs.py`
- `python -m pytest tests/test_template_parameter_contracts.py tests/test_jobs.py -x -vv`

Frontend checks:

- `npm test -- --watch=false`

DB-backed backend suites still require a reachable Postgres instance.

## Remaining Risks And Limitations

- full DB-backed backend API verification was still environment-dependent during this pass because local Postgres was unavailable
- the execution-context route intentionally returns plaintext secrets to the authenticated agent, so that endpoint needs to remain tightly scoped and monitored
- Stage 14 still does not add secret reveal, rotation, external vault integrations, or file/certificate secret types
