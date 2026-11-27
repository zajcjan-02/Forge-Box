# ForgeBox Stage 12B

## Title

Stage 12B is **Backend Restore Runs and API**.

## Scope

Stage 12B makes non-destructive restore intent persistent in the backend.

ForgeBox can now:

- accept a request to restore a backup as a new deployment
- create a restore run record
- queue a restore job for the target agent
- record restore events
- expose restore run status through the API

Stage 12B still does not execute restore work.

## Restore Run Model

Stage 12B adds two persisted tables:

- `restore_runs`
- `restore_events`

`restore_runs` stores the request and tracking envelope for a restore attempt, including:

- source backup run
- source deployment
- target agent and node
- optional future target deployment id
- queued restore job id
- restore mode
- requested new deployment name
- copied artifact reference
- timestamps
- error message
- sanitized metadata

`restore_events` stores the restore timeline:

- record creation
- queued job creation
- status changes
- runtime-reported results
- validation or failure messages

Secret-like values are sanitized before they are stored or returned.

## Restore-As-New Flow

The Stage 12B backend flow is:

1. validate the source backup run exists
2. require backup status `succeeded` or `verified`
3. require artifact metadata to exist
4. require restore mode `restore_as_new_deployment`
5. validate the target agent exists
6. reject cross-node restore requests
7. validate the new deployment name
8. reject duplicate active deployment names on the target agent
9. create a `restore_runs` row with status `queued`
10. queue `restore.deployment.create_new`
11. record initial restore events

The queued restore job payload is intentionally narrow:

```json
{
  "restore_run_id": "restore-run-id",
  "backup_run_id": "backup-run-id",
  "new_deployment_name": "whoami-restored"
}
```

No artifact paths, Docker options, shell fields, or host paths are accepted in that payload.

## Backend API

Stage 12B adds:

- `POST /api/v1/restore-runs`
- `GET /api/v1/restore-runs`
- `GET /api/v1/restore-runs/{restore_run_id}`
- `GET /api/v1/restore-runs/{restore_run_id}/events`
- `POST /api/v1/backup-runs/{backup_run_id}/restore-as-new`

The generic `POST /api/v1/restore-runs` request uses:

```json
{
  "backup_run_id": "backup-run-id",
  "target_agent_id": "agent-id",
  "new_deployment_name": "whoami-restored",
  "mode": "restore_as_new_deployment"
}
```

The endpoint-specific `restore-as-new` request uses:

```json
{
  "target_agent_id": "agent-id",
  "new_deployment_name": "whoami-restored"
}
```

## Validation Rules

Stage 12B rejects:

- missing backup run
- backup runs that are not `succeeded` or `verified`
- backup runs without artifact metadata
- unknown target agents
- cross-node restore requests
- unsafe deployment names
- duplicate active deployment names
- destructive restore modes
- payloads containing `host_path`
- payloads containing `target_path`
- payloads containing `volume_name`
- payloads containing `compose_yaml`
- payloads containing `command` or `shell`

This keeps restore limited to a tracked, non-destructive request envelope.

## Why No Restore Happens Yet

The backend now knows how to request and track a restore, but Stage 12B still does not:

- extract archives
- write files
- create runtime directories
- create Docker volumes
- start restored deployments
- overwrite existing deployments

That execution work remains blocked until the agent-side restore executor is added.

## Next Stage

Stage 12C is where the agent receives trusted restore context and performs the first real restore shape:

```txt
restore backup as a new deployment
```

The backend work in Stage 12B exists to make that later execution path explicit, auditable, and non-destructive from the start.
