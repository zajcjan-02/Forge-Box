# ForgeBox Stage 12C

## Title

Stage 12C is **Agent Restore Executor to New Deployment**.

## Scope

Stage 12C is the first restore stage that performs real execution.

ForgeBox can now:

- accept a queued `restore.deployment.create_new` job
- let the target agent request trusted restore context from the backend
- validate the backup artifact before any extraction work starts
- reject unsafe archive members
- create a new ForgeBox-owned runtime directory
- re-render a trusted template instead of executing backed-up Compose directly
- start the restored deployment as a new deployment
- report success or failure back to the backend
- let the backend create and link the restored deployment record

Stage 12C still does not support destructive restore.

## Restore-As-New Flow

The Stage 12C agent flow is:

1. poll `restore.deployment.create_new`
2. call `POST /api/v1/agents/restore-runs/{restore_run_id}/context`
3. validate the restore run and artifact metadata
4. require the artifact path to stay under the configured backup root
5. open the archive safely
6. require `manifest.json` and `deployment.json`
7. reject dangerous archive entries
8. read `template_id` from the backup manifest
9. require that template to exist in the trusted local template registry
10. create `FORGEBOX_AGENT_RUNTIME_DIR/compose/<new_deployment_name>`
11. write restore reference files under that runtime directory
12. deploy from the trusted local template registry with project name `<new_deployment_name>`
13. call `start`, then `complete` or `fail` on the backend restore-run agent endpoints

The restored deployment is always a new deployment name.

The original deployment is never overwritten.

## Safe Archive Rules

Stage 12C never blindly extracts the restore tarball.

The agent rejects archive members that are:

- absolute paths
- path traversal paths such as `..`
- symlinks
- hardlinks
- device entries
- unsupported tar member types

The archive is treated as reference data only.

Allowed content is limited to the restore metadata envelope:

- `manifest.json`
- `deployment.json`
- `compose/`
- `volumes/`

Dangerous members fail the restore before any deployment is created.

## Trusted Template Rendering

Stage 12C does not execute backed-up Compose YAML as the source of truth.

Instead it:

1. reads `template_id` from `manifest.json`
2. validates the template exists in the trusted local template registry
3. renders a fresh deployment from that trusted template
4. starts it under the new deployment name

The backed-up Compose directory can still be kept as restore reference material, but it is not executed directly.

This is why Stage 12C also extends backup manifests to carry `template_id`.

If the backup points to an unknown template, restore fails safely.

## Backend Restore Endpoints

Stage 12C adds agent-auth restore lifecycle endpoints:

- `POST /api/v1/agents/restore-runs/{restore_run_id}/context`
- `POST /api/v1/agents/restore-runs/{restore_run_id}/start`
- `POST /api/v1/agents/restore-runs/{restore_run_id}/complete`
- `POST /api/v1/agents/restore-runs/{restore_run_id}/fail`

These endpoints verify:

- agent token is valid
- restore run belongs to that agent
- linked job belongs to that restore run
- restore result is limited to a safe backend-owned contract

On success, the backend creates or updates the target deployment record only from trusted and validated fields.

## Volume Restore Behavior

Stage 12C does not restore named volume contents yet.

If a backup contains volume payloads, the restore result marks volume restoration as:

- `skipped`

and reports the limitation explicitly in the restore result and restore events.

This keeps Stage 12C non-destructive while still allowing metadata and template-based deployment recovery.

## Manual Test

A minimal manual validation flow is:

1. deploy a template-backed app
2. create and verify a backup run
3. request restore-as-new with a fresh deployment name
4. let the agent process `restore.deployment.create_new`
5. confirm the restore run becomes `succeeded`
6. confirm the target deployment is linked and `running`
7. confirm the restored runtime directory is under `runtime/compose/<new_deployment_name>`

## Known Limits

Stage 12C still does not:

- restore over an existing deployment
- restore arbitrary host paths
- restore cross-node from remote storage
- restore original named volume contents
- recreate DNS or gateway routes automatically
- handle app-specific database restore logic

## Result

After Stage 12C, ForgeBox can safely restore a backup as a new deployment, but it still cannot overwrite anything.
