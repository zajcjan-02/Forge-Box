# ForgeBox Stage 12A

## Title

Stage 12A is **Restore Safety Contracts and Non-Destructive Restore Design**.

## Why Restore Is Split

Restore is more dangerous than backup creation because it can overwrite trusted deployment state, replace files, or replay volume data into the wrong place.

ForgeBox therefore splits restore into smaller stages:

- Stage 12A: restore contracts, validators, fake executor, and documentation
- Stage 12B: backend restore runs and restore API
- Stage 12C: agent restore executor that creates a new deployment from a backup
- Stage 12D: restore refactor and logic audit
- Stage 12E: restore UI and resilience coverage

Stage 12A does not restore anything yet.

## First Restore Rule

The first supported restore shape must be:

```txt
restore backup as a new deployment
```

It must not be:

```txt
overwrite the original deployment
```

That means the first safe restore path is:

- create a new deployment name
- create a new ForgeBox-owned runtime directory
- create new ForgeBox-owned Docker volumes
- validate restore metadata before any later runtime start

Overwrite restore remains forbidden until a later stage explicitly introduces and audits it.

## Restore Modes

Stage 12A accepts only:

- `restore_as_new_deployment`

Stage 12A knows but rejects:

- `restore_over_existing_deployment`
- `restore_files_only`
- `restore_volume_only`
- `restore_to_external_path`

This keeps the first restore contract non-destructive.

## Restore Statuses

Central restore statuses now exist:

- `pending`
- `queued`
- `running`
- `succeeded`
- `failed`
- `cancelled`
- `validating`
- `validated`
- `validation_failed`
- `starting_restored_deployment`
- `unknown`

These statuses are defined now so later stages do not invent ad hoc restore state values.

## Restore Job Types

Stage 12A defines, but does not execute:

- `restore.deployment.create_new`
- `restore.deployment.validate_backup`

Forbidden restore job types remain outside the allowlist:

- `restore.deployment.overwrite`
- `restore.host.path`
- `restore.volume.raw`

Stage 12A deliberately does not expose restore through the current generic job flow.

## Restore Target Contract

A restore target must include:

- `backup_run_id`
- `new_deployment_name`
- `restore_mode`
- `target_agent_id`

`new_deployment_name` uses the same safe deployment name contract as earlier stages:

```txt
^[a-z0-9][a-z0-9-]{1,61}[a-z0-9]$
```

Examples that must be rejected:

- `../bad`
- `bad/name`
- `BadName`
- `bad_name`
- `bad name`
- `bad;rm-rf`

## Forbidden Restore Payload Keys

Restore payloads reject dangerous user-controlled keys such as:

- `host_path`
- `target_path`
- `restore_path`
- `absolute_path`
- `volume_name`
- `raw_volume`
- `compose_yaml`
- `image`
- `ports`
- `volumes`
- `environment`
- `env`
- `command`
- `shell`
- `privileged`
- `network_mode`
- `devices`
- `cap_add`
- `cap_drop`

The same reject list exists on both the backend and agent restore contract.

## Backup Artifact Eligibility

A backup artifact is eligible for restore only when the contract shape says:

- the backup run exists
- the backup run status is `succeeded` or `verified`
- artifact metadata exists
- manifest metadata exists
- `manifest.format_version` is supported
- deployment metadata exists
- restore scopes are recognized
- manifest entries do not contain absolute paths
- manifest entries do not contain path traversal
- `template_id` is known or a later stage declares a safe fallback policy

Stage 12A validates this shape only. It does not open archives or extract files yet.

## Agent Restore Skeleton

The agent now has a dedicated `restore/` package with:

- safety helpers
- request and result models
- a `RestoreExecutor` protocol
- a deterministic fake executor

The fake executor validates the contract and returns explicit non-destructive flags. It does not:

- read backup archives
- write files
- create Docker volumes
- create deployments
- call Docker

## Result

After Stage 12A, ForgeBox has a strict restore safety contract and a non-destructive restore design, but it still cannot restore data.
