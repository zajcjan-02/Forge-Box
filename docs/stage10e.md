# ForgeBox Stage 10E

## Title

Stage 10E is **Gateway Endpoint Matrix, Refactor, and Stabilization**.

## What Stage 10E Adds

Stage 10E does not add new gateway product features.

It closes Stage 10 with:

- gateway endpoint-matrix audit coverage
- gateway API regression coverage for disabled, removed, and unavailable apply flows
- stack-level safety checks for the gateway Compose and bootstrap Caddy contract
- a loopback-only bind for the published gateway host port
- small UI copy cleanup for the gateway overview page

## Endpoint Matrix Status

Gateway endpoints remain covered by the Stage 9C matrix:

```txt
GET  /api/v1/gateway/routes
GET  /api/v1/gateway/routes/{route_id}
POST /api/v1/deployments/{deployment_id}/gateway-route
POST /api/v1/gateway/routes/{route_id}/apply
POST /api/v1/gateway/routes/{route_id}/disable
POST /api/v1/gateway/routes/{route_id}/remove
GET  /api/v1/gateway/config/preview
POST /api/v1/gateway/config/apply
GET  /api/v1/gateway/health
```

Stage 10E adds explicit audit assertions that:

- the matrix still covers every actual gateway route discovered from the app router
- every gateway endpoint still has exactly 3 success cases
- every gateway endpoint still has exactly 2 bad-request `400` cases

The generic matrix still enforces:

- no unexpected `5xx` responses
- controlled `503` handling only where expected
- no token, hash, secret, or credential leaks in responses

## Gateway Safety Audit

Stage 10E verified and now tests these assumptions:

- Caddy admin is not host-published
- gateway port `8080` is loopback-bound for local development
- the API service has no Docker socket mount
- the gateway service has no Docker socket mount
- generated config stays deterministic
- generated config is still derived only from stored route records
- disabled and removed routes stay excluded from generated active config
- users still cannot submit arbitrary `upstream_url`
- users still cannot submit arbitrary Caddy config payloads

The root Compose gateway port is now:

```txt
127.0.0.1:8080:8080
```

That keeps the Stage 10 gateway local-only from the host side while preserving the existing `http://localhost:8080/apps/{route_slug}` flow.

## Gateway Behavior After Stage 10

After Stage 10E, the Stage 10 gateway behavior is:

- users can create route records only from ForgeBox deployments
- route slugs remain validated and conflict-checked
- upstream URLs remain deployment-derived and local/internal only
- route apply and config apply still push deterministic generated Caddyfile text through the internal admin API
- disabled and removed routes are excluded from active config output
- unavailable gateway failures still return controlled `503` errors without stack traces
- disabled and removed route apply attempts now have direct regression coverage for controlled `409` responses

## Manual Retest Flow

Recommended manual flow:

1. `docker compose up --build`
2. deploy the `whoami` template
3. create a gateway route
4. apply the route
5. open `http://localhost:8080/apps/{slug}`
6. disable the route
7. apply config
8. confirm the route is absent from active config preview
9. remove the route
10. run the endpoint matrix
11. run backend, frontend, and agent tests

## Known Limitations

Stage 10E does not change these existing limitations:

- routing is still local-only and path-based under `/apps/{route_slug}`
- no DNS, TLS, auth proxy, or public ingress is added
- complex apps may still require future base-path support work beyond stripped-prefix path proxying
- the broader live deploy -> agent -> whoami manual flow may still be blocked in local environments where the pre-existing agent heartbeat `404` issue prevents a working template deployment

## Recommended Stage 11

Recommended next-stage priorities:

- resolve the agent heartbeat/manual deployment gap so the full live route flow can be exercised end to end without workarounds
- decide whether future routing stays path-based or moves to subdomains
- add any next-layer gateway features only after preserving the current local-only safety guarantees

## Result

After Stage 10E, Stage 10 gateway routing is clean, resilient, tested, and ready for future expansion.
