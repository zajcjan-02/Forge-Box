# ForgeBox Stage 11B

## Title

Stage 11B is **Backend Backup Policies, Runs, and API**.

## Scope

Stage 11B adds backend persistence and APIs for requesting and tracking backup work.

It does not execute a real backup yet.

The agent-side archive implementation remains Stage 11C.

## What Stage 11B Stores

Stage 11B introduces three persisted backup records:

- `backup_policies`
- `backup_runs`
- `backup_events`

These records let ForgeBox remember:

- which deployment should be backed up
- which deployment-owned scopes are allowed
- which backup target type is allowed
- when a manual backup run was requested
- which job was queued for that run
- which status and events were recorded for the run

## Policy Model

A backup policy links directly to a ForgeBox deployment and inherits its trusted runtime ownership:

- `deployment_id`
- `agent_id`
- `node_id`
- `name`
- `target_type`
- `target_config_json`
- `scopes_json`
- `enabled`
- `created_at`
- `updated_at`

Stage 11B accepts only one target type:

- `local_agent_filesystem`

Known but rejected target types remain reserved:

- `s3`
- `minio`
- `ssh`
- `nfs`
- `external_drive`

## Target Restrictions

Stage 11B continues the Stage 11A safety rule: ForgeBox must not accept arbitrary host paths for backup storage.

The only accepted target config is:

```json
{
  "backup_root": "default"
}
```

Blocked config keys include path-like fields such as:

- `path`
- `paths`
- `root`
- `host_path`
- `source_path`
- `destination_path`
- `restore_path`

The physical backup root stays agent-side configuration, not user input.

## Allowed Scopes

Backup policies may include only ForgeBox-owned deployment scopes:

- `deployment_metadata`
- `deployment_compose_directory`
- `deployment_named_volumes`

Empty scopes and forbidden scopes are rejected.

## Manual Backup Runs

Manual backup run creation is exposed through:

`POST /api/v1/backup-policies/{policy_id}/runs`

When a run is created:

1. the policy must exist and be enabled
2. the linked deployment must still exist and not be removed
3. a `backup_runs` row is created with status `queued`
4. a `backup.deployment.create` job is queued
5. the job is linked back to the backup run
6. initial backup events are recorded

The queued job payload is intentionally minimal:

```json
{
  "backup_run_id": "run-id",
  "policy_id": "policy-id",
  "deployment_id": "deployment-id"
}
```

No arbitrary path input is allowed in the job payload.

## Run And Event Tracking

`backup_runs` stores the request and outcome envelope for a backup attempt, including:

- `status`
- `artifact_name`
- `artifact_path`
- `size_bytes`
- `checksum_sha256`
- `started_at`
- `completed_at`
- `error_message`
- `metadata_json`

`backup_events` stores chronological run events such as:

- record creation
- queued job creation
- status transitions
- runtime-reported success or failure
- error messages

Secret-like values are sanitized before they are persisted or returned by the API.

## API Endpoints

Stage 11B adds:

- `GET /api/v1/backup-policies`
- `POST /api/v1/backup-policies`
- `GET /api/v1/backup-policies/{policy_id}`
- `PATCH /api/v1/backup-policies/{policy_id}`
- `POST /api/v1/backup-policies/{policy_id}/runs`
- `GET /api/v1/backup-runs`
- `GET /api/v1/backup-runs/{run_id}`
- `GET /api/v1/backup-runs/{run_id}/events`

There are still no restore endpoints in Stage 11B.

## Status Integration

Backup job lifecycle hooks are now wired into backend job transitions so that:

- starting a backup job marks the linked backup run as `running`
- completing a backup job marks the linked backup run as `succeeded`
- failing a backup job marks the linked backup run as `failed`
- cancelling a backup job marks the linked backup run as `cancelled`
- rejecting a backup job records a failed backup run

This is still tracking only. No archive is created by the backend.

## Result

After Stage 11B, ForgeBox can define safe backup intent, queue manual backup requests, and track their status through the API, but the agent still does not execute real backup work.
