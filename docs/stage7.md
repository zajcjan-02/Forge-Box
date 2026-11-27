# ForgeBox Stage 7

## Title

Stage 7 is **Safe App Template Registry Foundation**.

## What Stage 7 Adds

Stage 7 extends the existing ForgeBox runtime flow from one hardcoded smoke app to a small built-in app template registry.

The main additions are:

- a built-in app template registry exposed by the API
- a deployable `whoami` template
- strict backend validation for template deployment requests
- a new allowlisted runtime job type: `runtime.compose.deploy_template`
- an agent-side local trusted template registry
- agent-side Compose rendering from trusted local definitions
- frontend catalog pages for browsing templates and deploying them to an agent

Stage 7 keeps the existing job, deployment, and agent/runtime flow:

```txt
UI/API creates runtime job
agent polls job
agent validates job type and payload
agent renders trusted local Compose
agent runs allowlisted docker compose command
backend stores job/deployment status
frontend shows result
```

## Template Registry Concept

Stage 7 does not accept arbitrary application definitions from users.

Instead, ForgeBox exposes built-in metadata from a curated registry and deploys templates only by trusted template ID.

Current built-in template:

- `whoami`

The API exposes metadata only. The agent keeps its own local trusted definitions and renders Compose from those definitions locally.

## Why Arbitrary Compose YAML Is Not Allowed

Stage 7 is intentionally not:

- Compose YAML upload
- custom image deployment
- custom port mapping
- custom volume mapping
- arbitrary environment injection

This restriction is the core safety boundary.

The backend sends only:

```json
{
  "template_id": "whoami",
  "deployment_name": "whoami-demo"
}
```

The agent never executes Compose YAML received from the API. It renders Compose from its own trusted local template registry.

## Built-In Template

### `whoami`

- name: `Whoami`
- version: `1.0.0`
- runtime: `docker_compose`
- image: `traefik/whoami:v1.10`
- container port: `80`
- host port: `18081`

This is separate from the Stage 5 smoke app, which still uses port `18080`.

## Backend Endpoints

Stage 7 adds:

```txt
GET  /api/v1/app-templates
GET  /api/v1/app-templates/{template_id}
POST /api/v1/app-templates/{template_id}/deploy
```

The deploy endpoint:

- validates the template exists
- validates the agent exists
- validates the deployment name
- rejects duplicate non-removed deployment names for the same agent
- creates a deployment record
- creates a linked runtime job

## Template Deployment Flow

The Stage 7 template deployment flow is:

1. Open the app template catalog in the UI.
2. Open the `whoami` template detail page.
3. Select an existing agent.
4. Provide a safe deployment name such as `whoami-demo`.
5. Submit the deploy form.
6. ForgeBox creates a deployment record and queues `runtime.compose.deploy_template`.
7. The agent validates the payload again.
8. The agent renders trusted local Compose for the known template.
9. The agent runs `docker compose -p <deployment_name> -f <compose_file> up -d`.
10. The backend updates the linked deployment to `running` or `failed`.

## Frontend Pages

Stage 7 adds:

```txt
/app-templates
/app-templates/[template_id]
```

The navigation now includes `App Templates`.

The template detail page exposes only:

- agent selector
- deployment name input
- deploy button

It does not expose:

- image field
- ports field
- volumes field
- environment field
- Compose YAML field

## Agent Local Template Registry

The agent keeps a local built-in registry under:

```txt
apps/agent/forgebox_agent/templates/
```

This registry:

- allowlists known template IDs
- validates deployment names
- renders trusted Compose locally
- prevents backend payloads from becoming arbitrary Compose execution

## Safety Model

Stage 7 relies on defense in depth:

- the backend validates template IDs
- the backend validates deployment names
- the backend restricts payload keys for `runtime.compose.deploy_template`
- the agent validates template IDs independently
- the agent validates deployment names independently
- the agent rejects unsafe payload keys before starting the job
- the agent renders Compose from local trusted definitions only
- Docker commands still use fixed argument lists with `shell=False`

## Deploying `whoami`

Start the stack:

```bash
docker compose up
```

Then use the UI:

1. Open `http://localhost:3000/app-templates`.
2. Open `Whoami`.
3. Select the simulated agent.
4. Enter a safe name such as `whoami-demo`.
5. Click `Deploy template`.
6. Open the returned deployment and job links.
7. When the deployment is `running`, visit `http://localhost:18081`.

## How To Test

Frontend:

```bash
cd apps/web
npm test
npm run build
```

Backend:

```bash
cd apps/api
python -m pytest tests
```

Agent:

```bash
cd apps/agent
python -m pytest tests
```

Compose:

```bash
docker compose config
docker compose up -d
docker compose ps
```

## Current Limitations

Stage 7 is intentionally limited.

It does not provide:

- arbitrary Compose YAML
- custom images
- custom host ports
- custom volumes
- custom environment variables
- user-defined templates
- template downloads or marketplaces
- generic stop/remove actions for template deployments
- app updates or upgrade flows

## Next Likely Stage

The next likely stage should build on the template registry rather than bypass it.

Reasonable next steps include:

- adding more curated built-in templates
- adding safe template-specific lifecycle actions
- improving deployment detail views for template instances
- introducing carefully scoped template parameters only where explicitly planned
