# ForgeBox Stage 11A

## Title

Stage 11A is **Backup Safety Contracts and Domain Design**.

## Why Stage 11 Is Split

Backups introduce a new trust boundary for ForgeBox: selecting which deployment-owned data may be copied later.

That boundary must be pinned down before any backup or restore implementation exists. Stage 11 is therefore split into:

- Stage 11A: safety contracts, backup terminology, validation rules, and fake agent interfaces
- Stage 11B: backend backup policies, runs, and API
- Stage 11C: agent-side backup execution for ForgeBox deployments
- Stage 11D: UI, verification, and resilience-matrix integration

Stage 11A does **not** create archives, copy data, restore data, or upload artifacts.

## Safety Principle

ForgeBox must never back up arbitrary host paths.

Stage 11A allows only deployment-owned targets:

- ForgeBox-owned deployment metadata
- ForgeBox-owned deployment compose directory
- ForgeBox-created named Docker volumes already recorded in deployment metadata

Stage 11A explicitly forbids:

- `/`
- `~`
- `/home`
- `/etc`
- `/var/run/docker.sock`
- arbitrary host bind mounts
- user-provided host paths
- path traversal
- Docker volumes not created or owned by ForgeBox

## Backup Concepts Added

Stage 11A adds schema and type definitions for:

- `BackupPolicy`
- `BackupRun`
- `BackupArtifact`
- `BackupTarget`
- `BackupScope`
- `BackupEvent`

These are domain contracts only. They are not persisted yet.

## Statuses And Job Types

Centralized backup statuses now exist:

- `pending`
- `queued`
- `running`
- `succeeded`
- `failed`
- `cancelled`
- `verifying`
- `verified`
- `verification_failed`
- `expired`
- `deleted`
- `unknown`

Centralized backup job types now exist:

- `backup.deployment.create`
- `backup.deployment.verify`

Stage 11A only validates these job payloads. It does not execute real backup work.

## Target Types

The only accepted backup target type in Stage 11A is:

- `local_agent_filesystem`

Reserved target types are known but rejected for now:

- `s3`
- `minio`
- `ssh`
- `nfs`
- `external_drive`

This keeps the first backup contract local and explicit instead of opening arbitrary transport or storage paths.

## Allowed Scopes

Stage 11A accepts only:

- `deployment_metadata`
- `deployment_compose_directory`
- `deployment_named_volumes`

Stage 11A rejects:

- `host_path`
- `arbitrary_directory`
- `raw_docker_socket`
- `all_docker_volumes`
- `all_containers`
- `system_backup`

The intent is simple: backups are scoped to ForgeBox-managed deployment assets, never to general host state.

## Path Safety

Stage 11A adds shared backup path-safety helpers for:

- safe relative logical names
- artifact-name validation
- path-traversal rejection
- safe join under a configured backup root

The helpers enforce:

- no absolute user-provided paths
- no `..`
- no empty names
- no path separators in logical names
- only safe filename characters
- resolved output must stay under the configured backup root

This means later stages can compose archive paths without allowing callers to escape the trusted root.

## Archive Metadata Contract

Stage 11A defines the expected archive metadata shape for later stages:

```json
{
  "format_version": "1",
  "forgebox_version": "0.1.0",
  "deployment_id": "deployment-id",
  "deployment_name": "whoami-demo",
  "template_id": "whoami",
  "created_at": "2026-05-23T12:00:00Z",
  "scopes": [
    "deployment_metadata",
    "deployment_compose_directory",
    "deployment_named_volumes"
  ],
  "files": [],
  "volumes": []
}
```

No secret material should be included in archive metadata unless a later stage explicitly introduces an encrypted design for it.

## Agent Skeleton

The agent now includes a dedicated `backup/` package with:

- request and result models
- path-safety helpers
- a `BackupExecutor` protocol
- a deterministic fake executor

The fake executor only validates the contract. It does not:

- call Docker
- create archives
- read backup artifacts
- restore data

## Why Restore Is Deferred

Restore is more dangerous than backup creation because it can overwrite trusted deployment state, mutate volumes, or replace files.

Stage 11A therefore does not add:

- restore job types
- restore payloads
- overwrite behavior
- archive extraction
- volume replay
- destructive mutation flows

That work stays blocked until the backup target contract is fixed and tested first.

## Result

After Stage 11A, ForgeBox understands what a safe backup is allowed to target, but it still cannot copy or restore data.
