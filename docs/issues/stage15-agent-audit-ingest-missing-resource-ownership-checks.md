# Issue

Stage 15C authenticated agent audit submissions but did not verify that the referenced audited resource actually belonged to the authenticated agent.

## Impact

- an authenticated agent could submit audit rows that referenced another agent's job, deployment, backup run, or restore run
- this could create misleading or spoofed audit trails across agents

## Fix

- Stage 15D adds resource-type and ownership verification in backend agent audit ingest
- job and run submissions now also reject mismatched correlation IDs when a linked backend job already has one

## Scope

- backend-only security hardening
- no frontend behavior change
