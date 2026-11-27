# ForgeBox Stage 12D

## Title

Stage 12D is **Backend/Agent Restore Refactor and Logic Audit**.

## What Changed

Stage 12D does not add new restore features.

It refactors and hardens the existing Stage 12C restore path in two places:

- backend restore state and transaction handling
- agent restore cleanup and failure reporting

The user-visible restore shape is still:

```txt
restore backup as a new deployment
```

No frontend files were changed in this stage.

## Backend Refactor Summary

The backend restore audit focused on:

- restore run state transitions
- restore job and restore run linkage
- restore completion safety
- restore event sanitization
- deployment-link consistency

Stage 12D tightened restore mutation rules so terminal restore runs cannot be moved back into active execution states.

The backend also now stages target deployment creation in the same transaction as restore job completion. If restore completion is rejected, the session is rolled back so no partially registered running deployment remains in the database.

Regression coverage was added for:

- invalid restore-state transitions
- malformed restore completion metadata
- token redaction in restore success events
- queued-job completion rejection without creating a target deployment

## Agent Refactor Summary

The agent restore audit focused on:

- archive member safety
- runtime-directory safety
- overwrite prevention
- trusted template-only execution
- failure reporting clarity
- log hygiene

Stage 12D keeps the same trusted-template restore behavior, but cleans up the staged restore runtime directory when local runtime deployment fails before restore success is reported.

The agent job runner also now reports a clearer failure message when the local restore succeeds but backend completion reporting fails afterward. The restore is still treated as failed at the control-plane level, but the error now makes it explicit that manual reconciliation may be required.

Regression coverage was added for:

- hardlink archive rejection
- device archive rejection
- staged runtime cleanup after local runtime failure
- backend completion failure after local restore success

## Bugs Found And Fixed

Stage 12D fixed one confirmed backend bug:

- restore completion could partially register a running deployment before the linked restore job transition was accepted

Issue note:

- `docs/issues/restore-completion-could-partially-register-deployment.md`

Stage 12D also tightened internal restore transition guards so terminal restore runs cannot be moved back into active restore execution paths.

## Restore Safety Audit Summary

The audited Stage 12C restore path now has these confirmed properties:

- only `restore_as_new_deployment` exists
- restore payloads remain narrow and non-destructive
- agent ownership and job/run linkage are validated before restore mutations
- restore completion rejects malformed runtime metadata
- unsafe tar members are rejected, including symlink, hardlink, and device entries
- runtime directory overwrite is rejected
- trusted local templates are still used instead of executing backed-up Compose directly
- restore event and error text continue to redact token-like values
- restore code does not rely on `shell=True`

## Known Limitations

Stage 12D does not change Stage 12C limitations:

- no destructive restore mode exists
- no overwrite restore exists
- no named-volume content restore exists
- no automatic gateway or DNS recreation exists
- no app-specific database restore logic exists

If local restore succeeds but backend completion reporting fails, reconciliation is still manual. The new behavior makes that condition explicit, but it does not automatically roll back the local deployment.

## Remaining Technical Debt

Restore still has a few follow-up items for later stages:

- optional reconciliation or rollback strategy after backend reporting failure
- fuller restore reference capture if archived Compose content should be preserved on disk
- frontend restore UX and operator-facing recovery guidance

## Why Frontend Was Not Touched

Stage 12D is intentionally a backend and agent audit gate.

Restore execution needed to be safer and better tested before any frontend UI makes restore easy to trigger. Keeping `apps/web/` unchanged in this stage preserves that boundary.

## Result

After Stage 12D, Stage 12C restore works the same, but the backend and agent code are safer, cleaner, and better tested.
