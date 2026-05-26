# ForgeBox Stage 10A

## Title

Stage 10A is **Gateway Route Domain and Safety Contracts**.

## Why Stage 10 Is Split

Gateway routing introduces a new infrastructure boundary for ForgeBox: sending local traffic to deployed applications.

That boundary needs to be defined safely before any runtime behavior is added. Stage 10 is therefore split so the project can lock down:

- what a gateway route is
- which route slugs are allowed
- how public paths and local URLs are derived
- which user-supplied fields are forbidden
- how future config generation will be shaped

Stage 10A adds only those contracts. It does not start or configure a gateway.

## What Stage 10A Adds

Stage 10A adds backend-only domain helpers for:

- gateway route status constants
- route slug validation
- public path derivation
- local URL derivation
- forbidden gateway request-key validation
- safe upstream validation for internal config preview inputs
- deterministic gateway config preview generation
- an upstream derivation contract placeholder for later stages

This stage does not add runtime behavior.

## Route Slug Rules

Gateway route slugs must match:

```txt
^[a-z0-9][a-z0-9-]{1,61}[a-z0-9]$
```

Examples that are allowed:

```txt
whoami-demo
my-app-1
forgebox-test
```

Examples that are rejected:

```txt
Whoami
app_name
app.name
app/name
../etc/passwd
bad;rm-rf
-app
app-
a
```

The intent is simple: only lowercase slug-shaped route names are accepted.

## Public Path And Local URL Derivation

Stage 10A defines these derivations:

```txt
route slug   -> public path                -> local URL
whoami-demo  -> /apps/whoami-demo          -> http://localhost:8080/apps/whoami-demo
```

The helper validates the route slug before building the path or URL.

This prevents path traversal, dot segments, extra separators, and similar unsafe input from being converted into a gateway path.

## Forbidden Gateway Inputs

Users must not submit proxy-target or gateway-config fields.

Stage 10A rejects fields such as:

```txt
target_url
upstream_url
caddy_config
caddyfile
reverse_proxy
proxy_target
host
hostname
port
scheme
path
headers
tls
certificate
private_key
command
shell
```

The intended future request shape remains:

```json
{
  "deployment_id": "deployment-id",
  "route_slug": "whoami-demo"
}
```

ForgeBox must derive everything else from trusted deployment metadata.

## Why Arbitrary Upstreams Are Forbidden

Allowing a user to submit `target_url` or `upstream_url` would turn a gateway route into a generic proxy primitive.

That would break the ForgeBox safety model because it could target:

- metadata services
- host-only services
- non-ForgeBox applications
- arbitrary internal or external destinations

Stage 10A therefore defines the contract that upstreams are deployment-derived and trusted, not user-selected.

## Why Caddy Is Not Started Yet

Stage 10A intentionally does not:

- add a gateway service
- write or apply a Caddyfile
- call a gateway admin API
- expose new ports
- proxy traffic

That work is delayed until the route contracts and validation rules are fixed in place.

## What Later Stage 10 Steps Add

Stage 10B will add backend persistence, gateway route APIs, and deterministic config generation from stored route records.

Stage 10C will add the local Caddy gateway service, safe config apply behavior, and the first real local path-based proxying flow.

Stage 10D will add frontend route-management UI so users can create, apply, disable, and remove gateway routes from the deployment pages.

Stage 10E will add endpoint-matrix coverage, gateway stabilization work, refactor cleanup, and final safety auditing for the full Stage 10 feature set.

## Result

After Stage 10A, ForgeBox knows the safety rules for gateway routes, but it still cannot create or apply routes yet.
