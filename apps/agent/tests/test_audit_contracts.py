import json

import pytest

from forgebox_agent.audit import (
    AUDIT_CORRELATION_ID_HEADER,
    AUDIT_METADATA_MAX_BYTES,
    AUDIT_REQUEST_ID_HEADER,
    REDACTED_SECRET_VALUE,
    redact_audit_metadata,
    sanitize_correlation_id,
    sanitize_request_id,
    validate_audit_metadata,
)


def test_agent_audit_redaction_redacts_nested_tokens_and_secret_keys() -> None:
    redacted = redact_audit_metadata(
        {
            "message": "polled by fb_agent_registered_secret",
            "nested": {
                "join_token": "fb_join_secret",
                "authorization_header": "Bearer abcdefghijklmnop",
                "plain": "ok",
            },
        }
    )

    assert redacted == {
        "message": "polled by [redacted-token]",
        "nested": {
            "join_token": REDACTED_SECRET_VALUE,
            "authorization_header": REDACTED_SECRET_VALUE,
            "plain": "ok",
        },
    }


def test_agent_metadata_validation_rejects_huge_metadata() -> None:
    oversized = {"payload": "x" * (AUDIT_METADATA_MAX_BYTES + 1)}

    with pytest.raises(ValueError, match="serialized size limit"):
        validate_audit_metadata(oversized)


@pytest.mark.parametrize(
    ("header_name", "value"),
    [
        (AUDIT_CORRELATION_ID_HEADER, "bad\nvalue"),
        (AUDIT_REQUEST_ID_HEADER, "bad\rvalue"),
        (AUDIT_CORRELATION_ID_HEADER, "x" * 129),
    ],
)
def test_agent_correlation_id_sanitizers_reject_unsafe_values(
    header_name: str,
    value: str,
) -> None:
    with pytest.raises(ValueError):
        if header_name == AUDIT_REQUEST_ID_HEADER:
            sanitize_request_id(value)
        else:
            sanitize_correlation_id(value, header_name=header_name)


def test_agent_metadata_validation_removes_plaintext_token_like_values() -> None:
    sanitized = validate_audit_metadata(
        {
            "note": "runtime completed for fb_agent_runtime_secret",
            "details": {
                "trace": "Traceback (most recent call last): boom",
                "plain": "ok",
            },
        }
    )
    serialized = json.dumps(sanitized, sort_keys=True)

    assert "fb_agent_runtime_secret" not in serialized
    assert "[redacted-token]" in serialized
    assert REDACTED_SECRET_VALUE in serialized
    assert sanitized["details"]["plain"] == "ok"
