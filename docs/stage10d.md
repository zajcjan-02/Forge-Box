# ForgeBox Stage 10D

## Title

Stage 10D is **Frontend Gateway Route UI**.

## What Stage 10D Adds

Stage 10D exposes the Stage 10B and Stage 10C gateway backend through the web interface.

ForgeBox users can now:

- see gateway routes on deployment detail pages
- create a new route from the deployment page
- apply a route from the deployment page
- disable a route from the deployment page
- remove a route from the deployment page
- open the local URL directly from the UI
- review a global gateway routes page at `/gateway/routes`

Stage 10D remains local-only and does not add arbitrary upstream editing, DNS, TLS, or public exposure.

## Frontend API Helpers

The web app now includes helpers for:

```txt
getGatewayRoutes(filters?)
getGatewayRoute(id)
createDeploymentGatewayRoute(deploymentId, routeSlug)
applyGatewayRoute(routeId)
disableGatewayRoute(routeId)
removeGatewayRoute(routeId)
applyGatewayConfig()
getGatewayHealth()
```

The frontend still treats the backend as authoritative for route validation and safety checks.

## Deployment Detail UI

Each deployment detail page now includes a:

```txt
Gateway Routes
```

section that shows:

- route slug
- public path
- local URL
- status
- last applied timestamp
- created timestamp
- route actions

If no route exists yet, the page shows:

```txt
No gateway route configured.
```

The create form suggests a slug derived from the deployment name and keeps local validation conservative:

```txt
lowercase letters, numbers, and hyphens only
```

The backend still enforces the real validation contract.

## Route Actions

The deployment page now exposes:

```txt
Apply
Disable
Remove
Open
```

Behavior:

- `Apply` calls the route apply endpoint and updates the route row
- `Disable` updates the route record and then asks the backend to reload gateway config
- `Remove` updates the route record and then asks the backend to reload gateway config
- `Open` opens the local route URL in a new tab

If a disable or remove succeeds but the follow-up config reload fails, the UI keeps the route record update visible and shows a readable warning.

## Gateway Routes Page

Stage 10D adds:

```txt
/gateway/routes
```

The main navigation now includes:

```txt
Gateway
```

This page shows:

- gateway health from the backend health wrapper
- all known route records
- status badges
- deployment links
- local URL links
- created and last-applied timestamps

## Status Meanings

The UI displays route states directly from the backend:

- `pending`: route exists but has not been applied successfully yet
- `active`: route has been applied into gateway config
- `disabled`: route exists but is excluded from active config
- `failed`: reserved failure state from backend records
- `removed`: route record remains visible but should no longer be routed

The UI does not hide disabled, failed, or removed routes.

## Manual End-User Flow

Expected user flow:

1. open a deployment detail page
2. create a gateway route
3. apply the route
4. click the local URL or `Open`
5. optionally review all route records on `/gateway/routes`

Expected result:

```txt
ForgeBox users can manage local gateway routes from the UI.
```

## Known Limitations

Stage 10D does not change the Stage 10C runtime limitations:

- routes are still local-only
- upstreams are still deployment-derived
- apps may still break if they cannot tolerate stripped path prefixes under `/apps/{slug}`
- the UI does not expose raw Caddy config or arbitrary proxy targets

## Result

After Stage 10D, gateway route management is available from the frontend, centered on deployment detail pages and supported by a dedicated gateway overview page.
