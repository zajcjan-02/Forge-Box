# ForgeBox Stage 11C

## Title

Stage 11C is **Agent Backup Executor for ForgeBox Deployments**.

## Scope

Stage 11C is the first stage where a ForgeBox agent can create a real local backup artifact for a deployment it owns.

This stage remains intentionally conservative:

- no restore exists
- no arbitrary host-path backup exists
- no bind-mount backup exists
- no host-root backup exists
- no Docker socket backup exists

## Execution Flow

The Stage 11C backup flow is:

1. the backend creates a `backup_runs` record and queues `backup.deployment.create`
2. the agent starts the job
3. the agent requests a sanitized backup execution context from the backend
4. the backend verifies the agent token, the backup-run ownership, and the job/run relationship
5. the agent validates the returned context again
6. the agent creates a local archive under its configured backup root
7. the agent reports success or failure back through agent-only backup-run endpoints
8. the backend marks the linked job and backup run succeeded or failed

Stage 11C uses dedicated agent endpoints for that flow:

- `POST /api/v1/agents/backup-runs/{run_id}/context`
- `POST /api/v1/agents/backup-runs/{run_id}/complete`
- `POST /api/v1/agents/backup-runs/{run_id}/fail`

## Agent Configuration

Stage 11C adds two agent settings:

- `FORGEBOX_BACKUP_ROOT=/var/lib/forgebox-agent/backups`
- `FORGEBOX_BACKUP_COMPRESSION=gzip`

The backup root is local agent configuration only. It is not accepted from the API payload or from backup policy input.

## Trusted Inputs

Stage 11C allows backup creation from only three trusted sources:

- ForgeBox deployment metadata
- the ForgeBox-owned runtime compose directory recorded for that deployment
- ForgeBox-created named Docker volumes when explicit trusted volume names are recorded in deployment metadata

The queued backup job payload stays minimal:

```json
{
  "backup_run_id": "run-id",
  "policy_id": "policy-id",
  "deployment_id": "deployment-id"
}
```

No path-like fields are accepted in that payload.

## Artifact Format

Stage 11C creates a local archive named:

```txt
<deployment-name>-<backup-run-id>.tar.gz
```

under:

```txt
FORGEBOX_BACKUP_ROOT/<deployment-name>/<backup-run-id>/
```

Each archive contains:

- `manifest.json`
- `deployment.json`
- `compose/` when the trusted compose directory exists
- `volumes/` when trusted named volumes were exported

`manifest.json` records:

- archive format version
- backup run and deployment identifiers
- requested scopes
- included files
- included volumes
- warnings for skipped content

If compose data or named volumes are unavailable, the manifest records that skip explicitly instead of guessing.

## Compose Directory Safety

The backend may return a compose directory only from deployment state already recorded by ForgeBox runtime jobs.

The agent validates that path again before use:

- the path must resolve under `FORGEBOX_AGENT_RUNTIME_DIR`
- paths outside the runtime root are rejected
- missing compose directories are skipped cleanly and recorded in `manifest.json`

This prevents backup creation from drifting into arbitrary host-path reads.

## Named Volume Handling

Stage 11C supports named-volume export only when trusted volume names are explicitly present in deployment metadata.

Unsafe or missing volume metadata is not guessed. If no trusted volume names are present, the backup still succeeds for metadata and compose content, and `manifest.json` records that the named-volume scope was skipped.

When a trusted named volume is exported, the agent uses a fixed Docker command shape with explicit arguments and no shell:

```txt
docker run --rm -v <volume_name>:/data:ro -v <backup_temp_dir>:/backup alpine:3.20 tar -czf /backup/<volume>.tar.gz -C /data .
```

Stage 11C does not back up:

- bind mounts
- `/var/run/docker.sock`
- all Docker volumes
- all containers
- arbitrary host directories

## Backend Status Updates

Stage 11C keeps Stage 11B run tracking and adds real agent execution results:

- starting the job marks the run `running`
- completing the backup stores `artifact_name`, `artifact_path`, `size_bytes`, and `checksum_sha256`
- failing the backup stores `error_message`
- success and failure both add backup events

The completion payload is intentionally narrow and contains artifact metadata only.

## Manual Test Flow

A manual local test for Stage 11C is:

1. create a backup policy for a deployment with `local_agent_filesystem`
2. create a manual backup run with `POST /api/v1/backup-policies/{policy_id}/runs`
3. let the agent poll and execute the queued `backup.deployment.create` job
4. inspect `GET /api/v1/backup-runs/{run_id}`
5. inspect `GET /api/v1/backup-runs/{run_id}/events`
6. inspect the resulting artifact under `FORGEBOX_BACKUP_ROOT/<deployment-name>/<backup-run-id>/`
7. open `manifest.json` inside the archive to confirm included and skipped content

## Docker Socket Warning

Stage 11C does not back up the Docker socket and does not expose it through backup policy input.

Named-volume export still depends on the local Docker CLI, so this stage should be treated as a conservative local-export mechanism, not as a general-purpose host backup facility.

## Result

After Stage 11C, ForgeBox can create conservative local backup artifacts for deployments it owns, while keeping backup scope limited to trusted deployment metadata, trusted runtime compose directories, and explicitly recorded safe named volumes.
