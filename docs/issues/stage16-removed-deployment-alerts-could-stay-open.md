# Stage 16 Removed Deployment Alerts Could Stay Open

## Description
Stage 16C deployment-scoped alert evaluators could continue treating a removed deployment as failing because they looked at historical deployment snapshots, jobs, or backup runs without first checking whether ForgeBox had already removed the deployment from management.

## Impact

- `deployment_not_running` incidents could stay open after a deployment was intentionally removed
- deployment-scoped failure rules could keep re-evaluating removed resources and update incident noise forever
- alert state could drift away from the deployment lifecycle stored by ForgeBox

## Fix

- Stage 16D adds a removed-deployment quieting path for deployment-scoped alert evaluation
- removed deployments now evaluate as cleared conditions for deployment runtime, job-failure, and backup-failure rules
- active incidents can auto-resolve once the deployment is removed instead of staying noisy

## Regression Test

- `apps/api/tests/test_health_api.py::test_removed_deployment_resolves_active_incident_and_stays_quiet`

## Retest

- `python -m pytest apps/api/tests/test_health_api.py -q -x`
