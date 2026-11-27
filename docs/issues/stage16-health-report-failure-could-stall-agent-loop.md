# Stage 16 Health Report Failure Could Stall Agent Loop

## Description
Stage 16C ran health collection and submission inside the main agent loop without isolating report failures. If deployment-target listing or health snapshot submission raised, the exception escaped to the outer loop handler.

## Impact

- a temporary health-report transport failure could trigger the generic `Agent loop error` path
- the loop would fall back to the hardcoded five-second retry instead of the configured health interval
- job polling and other scheduled work in that iteration could be skipped
- repeated failures could create noisy logs even though the rest of the agent was still healthy

## Fix

- Stage 16D isolates health snapshot submission failures inside the health branch of the loop
- failed health submissions now log a dedicated warning and still mark the health interval as attempted
- heartbeat, metrics, and job polling continue on their normal schedule

## Regression Test

- `apps/agent/tests/test_main.py::test_health_report_failure_does_not_abort_loop_or_retry_every_five_seconds`

## Retest

- `python -m pytest apps/agent/tests/test_main.py -q`
