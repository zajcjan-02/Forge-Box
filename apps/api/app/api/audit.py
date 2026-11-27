from __future__ import annotations

from typing import Any

from fastapi import Request
from sqlalchemy.orm import Session

from app.api.request_context import (
    get_correlation_id,
    get_request_id,
    get_request_ip_address,
    get_request_user_agent,
)
from app.services.audit_events import safe_record_audit_event


def safe_record_request_audit_event(
    db: Session,
    request: Request,
    *,
    event_type: str,
    actor_type: str,
    actor_id: str | None,
    actor_display: str | None,
    resource_type: str,
    resource_id: str | None,
    outcome: str,
    message: str,
    severity: str = "info",
    metadata: dict[str, Any] | None = None,
) -> None:
    safe_record_audit_event(
        db,
        {
            "event_type": event_type,
            "actor_type": actor_type,
            "actor_id": actor_id,
            "actor_display": actor_display,
            "resource_type": resource_type,
            "resource_id": resource_id,
            "outcome": outcome,
            "severity": severity,
            "correlation_id": get_correlation_id(request),
            "request_id": get_request_id(request),
            "message": message,
            "metadata": metadata or {},
            "ip_address": get_request_ip_address(request),
            "user_agent": get_request_user_agent(request),
        },
    )
