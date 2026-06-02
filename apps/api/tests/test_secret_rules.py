import pytest

from app.core.security import REDACTED_SECRET_VALUE
from app.services.secret_exceptions import SecretValidationError
from app.services.secret_rules import redact_secret_response_mapping, validate_secret_scope


def test_redact_secret_response_mapping_redacts_blocked_fields_recursively() -> None:
    redacted = redact_secret_response_mapping(
        {
            "id": "secret-1",
            "value": "super-secret-value",
            "nested": {
                "encrypted_value": "gAAAAABpsecretciphertext",
                "password": "admin-password",
                "metadata": {"safe": "ok"},
            },
            "list_items": [
                {"token_hash": "hash-value"},
                {"note": "visible"},
            ],
        }
    )

    assert redacted == {
        "id": "secret-1",
        "value": REDACTED_SECRET_VALUE,
        "nested": {
            "encrypted_value": REDACTED_SECRET_VALUE,
            "password": REDACTED_SECRET_VALUE,
            "metadata": {"safe": "ok"},
        },
        "list_items": [
            {"token_hash": REDACTED_SECRET_VALUE},
            {"note": "visible"},
        ],
    }


def test_validate_secret_scope_rejects_reserved_stage14b_scope() -> None:
    with pytest.raises(SecretValidationError, match="reserved"):
        validate_secret_scope("deployment")
