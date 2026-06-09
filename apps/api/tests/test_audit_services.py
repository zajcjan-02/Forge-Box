from datetime import UTC, datetime

import pytest

from app.schemas.audit import AuditEventCreate, AuditEventListFilters
from app.services.audit_events import (
    get_audit_event,
    list_audit_events,
    record_audit_event,
    record_audit_event_from_payload,
    safe_record_audit_event,
)
from app.services.audit_exceptions import AuditValidationError


def _audit_event_payload(
    *,
    event_type: str = "job.created",
    actor_type: str = "user",
    actor_id: str = "user-123",
    resource_type: str = "job",
    resource_id: str = "job-123",
    outcome: str = "success",
    message: str = "Audit event recorded.",
    metadata: dict[str, object] | None = None,
) -> AuditEventCreate:
    return AuditEventCreate(
        event_type=event_type,
        actor_type=actor_type,
        actor_id=actor_id,
        actor_display="Test User",
        resource_type=resource_type,
        resource_id=resource_id,
        outcome=outcome,
        severity="info",
        correlation_id="corr-123",
        request_id="req-123",
        message=message,
        metadata=metadata or {"plain": "ok"},
        ip_address="127.0.0.1",
        user_agent="pytest",
    )


def test_record_audit_event_redacts_metadata_before_persistence(db_session) -> None:
    event = record_audit_event(
        db_session,
        _audit_event_payload(
            metadata={
                "plain": "ok",
                "password": "super-secret",
                "nested": {"authorization_header": "Bearer fb_agent_secret_token"},
            }
        ),
    )

    assert event.metadata_json == {
        "plain": "ok",
        "password": "[REDACTED]",
        "nested": {"authorization_header": "[REDACTED]"},
    }
    assert event.request_id == "req-123"
    assert event.correlation_id == "corr-123"
    assert event.actor_display == "Test User"


def test_record_audit_event_rejects_oversized_metadata(db_session) -> None:
    with pytest.raises(AuditValidationError):
        record_audit_event_from_payload(
            db_session,
            {
                **_audit_event_payload().model_dump(),
                "metadata": {"blob": "x" * (16 * 1024 + 1)},
            },
        )


def test_list_audit_events_filters_and_detail_lookup_work(db_session) -> None:
    first = record_audit_event(
        db_session,
        _audit_event_payload(
            event_type="job.created",
            resource_id="job-1",
            correlation_id="corr-1",
            metadata={"index": 1},
        ),
    )
    second = record_audit_event(
        db_session,
        _audit_event_payload(
            event_type="deployment.lifecycle_requested",
            resource_type="deployment",
            resource_id="deployment-2",
            correlation_id="corr-2",
            message="Lifecycle requested.",
            metadata={"index": 2, "action": "refresh"},
        ),
    )

    filtered = list_audit_events(
        db_session,
        AuditEventListFilters(event_type="deployment.lifecycle_requested", correlation_id="corr-2", limit=50),
    )
    found = get_audit_event(db_session, second.id)

    assert [event.id for event in filtered] == [second.id]
    assert found is not None
    assert found.id == second.id
    assert get_audit_event(db_session, first.id) is not None


def test_safe_record_audit_event_rolls_back_and_returns_none_on_failure(monkeypatch) -> None:
    class FakeSession:
        def __init__(self) -> None:
            self.rollback_calls = 0

        def rollback(self) -> None:
            self.rollback_calls += 1

    def _explode(db, payload):
        raise RuntimeError("audit persistence exploded")

    monkeypatch.setattr("app.services.audit_events.record_audit_event_from_payload", _explode)
    db = FakeSession()

    result = safe_record_audit_event(
        db,
        {
            "event_type": "job.created",
            "actor_type": "user",
            "resource_type": "job",
            "outcome": "success",
            "message": "Job created.",
            "metadata": {},
        },
    )

    assert result is None
    assert db.rollback_calls == 1
