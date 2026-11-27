# Stage 12E

Stage 12E adds the user-facing restore flow on top of the Stage 12C and 12D backend and agent work.

## What shipped

- `/restore-runs` lists queued, running, failed, and succeeded restore runs.
- `/restore-runs/[id]` shows restore status, backup source, source deployment, target deployment, linked job, error state, metadata, and restore events.
- `/backup-runs/[id]` now exposes a restore form when the backup is eligible:
  - status is `succeeded` or `verified`
  - `artifact_path` exists
- `/deployments/[id]` now shows restored-from provenance when a deployment came from a restore flow.
- The primary navigation now includes `Restores`.

## Restore UI Flow

The backup run detail page is the entry point for manual restore.

The form is intentionally constrained:

- target agent
- new deployment name
- fixed mode: `restore as new deployment`

The warning is explicit in the UI:

`This creates a new deployment. It will not overwrite the original deployment.`

The web app posts through a local Next route:

- `POST /api/backup-runs/[id]/restore-as-new`

That route forwards to the backend restore endpoint:

- `POST /api/v1/backup-runs/{backup_run_id}/restore-as-new`

Successful submissions return links to:

- the restore run detail page
- the linked job

## Safety Model

Stage 12E keeps the existing Stage 12 restore safety boundaries visible in the UI:

- restore only as a new deployment
- no overwrite restore
- no restore into an existing deployment
- no destructive mode selector
- no cross-node restore UI

The backup detail page only offers restore when the artifact already exists and the source backup finished in a restoreable state.

## Inspecting Results

Use `/restore-runs` to browse restore history.

Use `/restore-runs/[id]` to inspect:

- restore status
- linked backup run
- source deployment
- target deployment
- linked job
- restore events
- sanitized restore metadata

If the restore succeeds and the target deployment record exists, the detail page shows `Open restored deployment`.

The deployment detail page also shows:

- `restored_from_backup_run_id`
- `restored_from_restore_run_id`
- volume restore status or notes when present

## Endpoint Matrix Update

`apps/api/tests/test_endpoint_resilience_matrix.py` was updated for the restore detail and event endpoints so the matrix exercises a completed restore run, not only queued, running, and failed states.

The Stage 12E matrix refinement keeps the restore endpoint contract aligned with the new UI expectations:

- successful restore detail returns a linked target deployment
- successful restore events include the terminal runtime and status transition history

Every restore endpoint in the matrix still follows the Stage 12 requirement of three `success` cases and two `bad_request` cases.

## Limitations

Still out of scope after Stage 12E:

- overwrite restore
- restore to existing deployment
- selective restore
- arbitrary file restore
- point-in-time restore
- cross-node restore UI
- artifact upload or download flows
- scheduler-based restore orchestration
