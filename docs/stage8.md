# ForgeBox Stage 8

## Title

Stage 8 is **Host and Environment Detail Foundation**.

## What Stage 8 Adds

Stage 8 separates ForgeBox node identity from host and environment metadata so the UI no longer treats a container hostname as if it were the physical machine name.

The main additions are:

- a dedicated `node_host_info` table
- local control-plane host info refresh
- authenticated agent host info submission
- best-effort container and environment detection
- optional configured host display names
- node source and agent freshness detection
- a reorganized node detail page with clearer sections and labels

## Why This Stage Exists

Inside Docker, values such as:

```txt
282c3ae53057
```

are often container hostnames, not physical or VM hostnames.

ForgeBox now distinguishes:

- ForgeBox node name
- host display name
- environment hostname
- container hostname
- source / linked agent state
- runtime capabilities
- metrics state

If ForgeBox only knows the environment hostname from inside a container, it says so directly.

## Data Model

Stage 8 adds:

```txt
node_host_info
```

This table stores refreshable metadata such as:

- `host_display_name`
- `environment_hostname`
- `container_hostname`
- `os_name`
- `os_version`
- `kernel_version`
- `architecture`
- `machine`
- `cpu_model`
- `cpu_physical_cores`
- `cpu_logical_cores`
- `memory_total_bytes`
- `environment_type`
- `is_containerized`
- `runtime`
- `docker_available`
- `docker_version`
- `compose_available`
- `compose_version`
- `metadata_json`
- `collected_at`

## Host Identity Rules

Stage 8 follows one rule strictly:

```txt
Do not fake physical host identity.
```

If the process is inside a container, the UI labels the reported hostname as the environment hostname and, when detected, also as the container hostname.

Optional display labels can be configured through environment variables, but these remain labels only.

## Environment Variables

API / local control plane:

```txt
FORGEBOX_HOST_DISPLAY_NAME=local-control-plane-host
FORGEBOX_ENVIRONMENT_TYPE=container
FORGEBOX_AGENT_STALE_AFTER_SECONDS=60
```

Agent:

```txt
FORGEBOX_HOST_DISPLAY_NAME=simulated-agent-host
FORGEBOX_ENVIRONMENT_TYPE=container
FORGEBOX_HOST_INFO_REFRESH_ON_STARTUP=true
```

In the development Compose file, these labels are set explicitly so the local UI is less confusing.

## API Endpoints

Stage 8 adds:

- `GET /api/v1/nodes/{node_id}/host-info`
- `POST /api/v1/nodes/local/refresh-host-info`
- `POST /api/v1/agents/host-info`

Behavior notes:

- `GET /api/v1/nodes/{node_id}/host-info` returns `{ "host_info": null }` when the node exists but host info has not been collected yet.
- `POST /api/v1/nodes/local/refresh-host-info` collects host info from the API process environment.
- `POST /api/v1/agents/host-info` authenticates with `agent_id` and `agent_token` and stores host info against the authenticated agent node only.

## Agent Submission Flow

On startup, after the agent loads or registers its identity, it now:

1. collects host and environment info
2. submits it through `POST /api/v1/agents/host-info`
3. continues the existing heartbeat, metrics, and job polling loops even if host info submission fails

Startup logs now include:

- identity loaded or registered
- host info collected
- host info submitted or failed
- heartbeat loop active
- metrics loop active
- job polling active

Agent tokens are not logged.

## Frontend Node Detail Sections

The node detail page is reorganized into:

- `Overview`
- `Host / Environment`
- `Runtime Capabilities`
- `Latest Metrics`
- `Recent Metrics`
- `Linked Agent / Source`

Important labels now include:

- `Node name`
- `Host display name`
- `Environment hostname`
- `Container hostname`
- `Source`
- `Managed by agent`
- `Agent status`
- `Host info collected`
- `Metrics collected`

The page also shows a warning when the node is containerized:

```txt
The environment hostname may be the container hostname, not the physical host.
```

## Refresh Actions

Local control-plane nodes support:

- `Refresh local host info`
- `Refresh local metrics`

Remote nodes do not expose those local refresh buttons.

## Container Detection Limitations

Container detection is best-effort only.

Current signals include:

- `/.dockerenv`
- `/proc/1/cgroup`
- explicit environment overrides

Stage 8 does not add:

- privileged host inspection
- host root mounts
- SSH discovery
- remote command execution

## Current Limitations

- ForgeBox still cannot guarantee the physical host identity from inside a container.
- Environment type detection is intentionally conservative and may remain `unknown`.
- Runtime capability data may still be incomplete if Docker or Compose are unavailable in the running environment.
- Node detail pages show the latest collected data; they do not introduce real-time updates.

## Next Likely Stage

The next practical direction is to build on the clearer node/source model rather than bypass it, for example by improving deployment/runtime visibility or adding more curated operational workflows.
