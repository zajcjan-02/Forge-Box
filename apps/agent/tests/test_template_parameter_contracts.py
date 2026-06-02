import pytest

from forgebox_agent.security import (
    REDACTED_SECRET_VALUE,
    contains_sensitive_key,
    redact_sensitive_mapping,
)
from forgebox_agent.templates.contracts import (
    validate_template_parameters,
    validate_template_runtime_parameter_values,
)


def test_agent_side_template_parameter_contract_rejects_unknown_types() -> None:
    with pytest.raises(ValueError, match="Unsupported template parameter type"):
        validate_template_parameters(
            [
                {
                    "name": "bad_parameter",
                    "type": "custom_object",
                    "required": True,
                }
            ]
        )


def test_agent_side_redaction_helper_redacts_secret_like_keys() -> None:
    redacted = redact_sensitive_mapping(
        {
            "service": {
                "admin_password": "secret-value",
                "nested": [
                    {"token_hash": "deadbeef"},
                    {"privateKey": "-----BEGIN PRIVATE KEY-----"},
                ],
            }
        }
    )

    assert redacted == {
        "service": {
            "admin_password": REDACTED_SECRET_VALUE,
            "nested": [
                {"token_hash": REDACTED_SECRET_VALUE},
                {"privateKey": REDACTED_SECRET_VALUE},
            ],
        }
    }
    assert contains_sensitive_key("privateKey") is True


def test_agent_side_runtime_parameter_values_reject_secret_like_keys_unless_template_defined() -> None:
    with pytest.raises(ValueError, match="admin_password"):
        validate_template_runtime_parameter_values(
            [],
            {"admin_password": "plaintext-secret"},
        )

    validated = validate_template_runtime_parameter_values(
        [
            {
                "name": "admin_password",
                "type": "secret",
                "required": True,
                "generated": True,
            }
        ],
        {"admin_password": "plaintext-secret"},
    )

    assert validated == {"admin_password": "plaintext-secret"}
