# Stage 16D

Stage 16D is a backend and agent hardening pass over the Stage 16C health pipeline.

It does not add frontend product behavior and does not touch `apps/web/`.

## What Was Refactored

- the backend alert evaluator now uses a small removed-deployment quieting path for deployment-scoped rules
- generic target iteration for wide alert rules is now explicitly ordered instead of relying on database default row order
- the agent loop now separates health-report failure handling from the outer generic retry path
- the agent health path is split more clearly into snapshot collection and snapshot submission

## Bugs Found And Fixed

- health-report transport failures could escape into the outer agent loop error handler and force a generic five-second retry path
- removed deployments could keep deployment-scoped incidents alive even after ForgeBox had intentionally removed the deployment from management

Related issue docs:

- `docs/issues/stage16-health-report-failure-could-stall-agent-loop.md`
- `docs/issues/stage16-removed-deployment-alerts-could-stay-open.md`

## Noise-Control Summary

Stage 16D keeps Stage 16C behavior but makes it quieter:

- repeated health-report failures no longer derail the rest of the agent loop
- failed health submissions now wait for the configured health interval instead of retrying through the generic outer error path
- removed deployments resolve deployment-scoped alert noise instead of keeping old incidents active forever
- repeated recovery evaluations stay single-resolve and do not append duplicate resolve events

## Backend Audit Summary

The Stage 16D audit covered:

- deterministic alert evaluation ordering
- deployment removal behavior
- cooldown and duplicate-incident behavior
- stale-agent evaluation using backend time instead of agent payload timestamps
- secret redaction in incident and health payloads
- agent ownership checks for health ingestion

## Agent Audit Summary

The Stage 16D audit covered:

- Docker unavailable behavior
- deployment removed mid-check behavior
- health payload secret avoidance
- `shell=True` absence in health-related runtime paths
- report failure handling inside the scheduler loop

## Known Limitations

- Stage 16D still does not add arbitrary probes, notification delivery, or frontend health pages
- backend health API execution still depends on the local Postgres test environment
- there is still no dedicated payload-size cap for health snapshot metadata beyond schema validation and redaction

## Why Frontend Was Not Touched

Stage 16D is intentionally backend and agent only. The goal is to make Stage 16C safe and quiet before any UI starts depending on the health and incident surfaces.

## Remaining Technical Debt

- backend health evaluator coverage still depends on DB-backed tests that need a local Postgres instance
- incident re-observation events remain intentionally conservative to avoid adding noise before a frontend timeline exists
- health metadata size control is still policy-by-schema rather than a dedicated per-report budget

The Stage 16D result is:

`Stage 16C works the same, but health and alert logic is safer, quieter, and better tested.`
