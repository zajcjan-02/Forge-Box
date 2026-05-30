# Restore Completion Could Partially Register Deployment

## Description
The agent restore completion flow could create and commit a restored deployment record before the linked restore job was actually allowed to complete.

## Failed Endpoint
`POST /api/v1/agents/restore-runs/{restore_run_id}/complete`

## Expected Behavior
If restore completion is rejected because the linked job is still queued or otherwise in an invalid state, the backend should reject the request without creating or linking a running deployment record.

## Actual Behavior
A valid-looking restore completion payload could stage the restored deployment first and only then hit a job-state conflict, leaving a partially registered deployment behind.

## Possible Cause
The restore service committed target deployment creation inside the restore-target helper before `complete_job()` validated and committed the linked restore job transition.

## Fix
The restore target deployment is now staged in the same session as restore job completion, and the session is rolled back if `complete_job()` fails. Additional regression coverage now verifies that invalid completion attempts leave no target deployment behind.

## Regression Test
`apps/api/tests/test_agent_restores_api.py::test_complete_restore_run_endpoint_does_not_create_target_deployment_when_job_not_started`

## Retest
The targeted restore API suite, the endpoint matrix, and the full backend suite were rerun after the fix.
