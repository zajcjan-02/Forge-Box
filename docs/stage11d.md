# ForgeBox Stage 11D

## Title

Stage 11D is **Backup UI, Verification, and Resilience Matrix Update**.

## Scope

Stage 11D makes the Stage 11B and 11C backup flow visible from the ForgeBox dashboard and adds safe artifact verification.

This stage remains intentionally conservative:

- no restore exists
- no overwrite or in-place recovery exists
- no browser download flow exists for local agent artifacts
- no arbitrary backup path input exists
- no cloud upload or encryption UI exists

## User-Facing UI

Stage 11D adds four backup pages:

- `/backup-policies`
- `/backup-policies/[id]`
- `/backup-runs`
- `/backup-runs/[id]`

The main navigation now includes a `Backups` entry, and deployment detail pages include a `Backups` section with:

- linked backup policies
- manual backup buttons
- recent backup runs for that deployment

## Backup Policy Flow

The backup policy list page lets users:

- create a policy from a deployment selector
- name the policy
- choose trusted scopes
- keep the target type fixed to `local_agent_filesystem`

The UI does not accept arbitrary target paths. Backup root selection remains agent-side configuration only.

The policy detail page shows:

- policy metadata
- linked deployment
- scopes
- target metadata
- recent runs
- a manual backup button
- enable and disable control

## Backup Run Flow

The backup run list page shows:

- status
- policy
- deployment
- created, started, and completed timestamps
- artifact size

The backup run detail page shows:

- artifact name
- storage label and recorded artifact path
- checksum
- size
- linked create job
- latest verification job
- metadata
- event history

If the artifact is only stored on the agent filesystem, the UI labels it clearly as local agent storage and does not pretend the browser can download it.

## Verification Flow

Stage 11D activates `backup.deployment.verify` end to end.

The verification flow is:

1. the user opens a completed backup run
2. the user clicks `Verify backup artifact`
3. the backend creates a `backup.deployment.verify` job
4. the agent fetches trusted backup-run context from the backend
5. the agent verifies the stored archive without restoring it
6. the backend records `verified` or `verification_failed`
7. the run event history records the request and outcome

Verification is non-destructive. The agent may:

- check that the artifact file exists
- verify the recorded size
- recompute and compare checksum
- open the archive
- require `manifest.json` and `deployment.json`
- validate manifest and deployment payload structure

Verification does not:

- restore files
- write deployment data back to runtime directories
- extract volumes into place
- overwrite existing deployment state

## Testing

Stage 11D should be tested with:

1. create a backup policy from the web UI
2. queue a manual backup from the policy page or deployment page
3. wait for the agent to complete the backup
4. open the backup run page and inspect artifact metadata and events
5. queue `Verify backup artifact`
6. confirm the run moves to `verified` or `verification_failed`

Automated coverage in this stage includes:

- backend tests for verify job creation and run state updates
- agent tests for non-destructive verification success and failure cases
- web tests for backup pages, controls, safe display, and empty states
- Stage 9C resilience matrix coverage for the verify endpoint and backup API surface

## Result

After Stage 11D, ForgeBox can create, display, and verify local deployment backups, but it still cannot restore them.
