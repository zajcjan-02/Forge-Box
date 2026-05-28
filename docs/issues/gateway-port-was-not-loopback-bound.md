# Gateway Port Was Not Loopback Bound

## Description
The local gateway was published with Docker's broad host bind syntax instead of a loopback-only bind.

## Failed Endpoint / Area
`docker-compose.yml` `gateway` service host port publishing for `http://localhost:8080`

## Expected Behavior
The Stage 10 gateway should remain local-development-only and bind the published host port to loopback.

## Actual Behavior
The Compose file used `8080:8080`, which publishes the gateway port more broadly than `localhost`-only on the host.

## Possible Cause
Stage 10C added the published gateway port using the common short syntax and did not pin the bind address to `127.0.0.1`.

## Fix
Changed the gateway port mapping to `127.0.0.1:8080:8080` and added a regression test that audits the Compose and bootstrap gateway contract.

## Regression Test
`apps/api/tests/test_gateway_stack_contract.py::test_gateway_service_is_loopback_only_and_admin_is_not_host_published`

## Retest
Reran the gateway regression tests and `docker compose config` after the Compose change.
