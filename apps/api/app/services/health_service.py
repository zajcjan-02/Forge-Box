from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from app.health.contracts import (
    redact_alert_payload,
    redact_incident_payload,
    validate_incident_status_transition,
    validate_probe_definition_shape,
)
from app.schemas.health import AlertEvent, AlertRule, HealthCheck, Incident

HEALTH_CONTRACT_ONLY_MESSAGE = (
    "Stage 16A defines health, alert, and incident contracts only. "
    "ForgeBox does not execute probes, trigger alerts, or create incidents yet."
)


class HealthContractService:
    """Stage 16A contract-only validation service."""

    def validate_health_check(self, payload: Mapping[str, object]) -> HealthCheck:
        return HealthCheck.model_validate(payload)

    def validate_alert_rule(self, payload: Mapping[str, object]) -> AlertRule:
        return AlertRule.model_validate(payload)

    def validate_alert_event(self, payload: Mapping[str, object]) -> AlertEvent:
        return AlertEvent.model_validate(payload)

    def validate_incident(self, payload: Mapping[str, object]) -> Incident:
        return Incident.model_validate(payload)

    def validate_probe_definition(self, payload: object) -> dict[str, Any]:
        return validate_probe_definition_shape(payload)

    def validate_incident_transition(
        self,
        old_status: object,
        new_status: object,
    ) -> tuple[str, str]:
        return validate_incident_status_transition(old_status, new_status)

    def sanitize_alert_payload(self, payload: object) -> dict[str, Any]:
        return redact_alert_payload(payload)

    def sanitize_incident_payload(self, payload: object) -> dict[str, Any]:
        return redact_incident_payload(payload)

    def execute_probe(self, payload: Mapping[str, object]) -> None:
        del payload
        raise NotImplementedError(HEALTH_CONTRACT_ONLY_MESSAGE)

    def create_incident(self, payload: Mapping[str, object]) -> None:
        del payload
        raise NotImplementedError(HEALTH_CONTRACT_ONLY_MESSAGE)
