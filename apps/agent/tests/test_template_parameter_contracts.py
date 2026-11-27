import pytest

from forgebox_agent.security import (
    REDACTED_SECRET_VALUE,
    contains_sensitive_key,
    redact_sensitive_mapping,
    sanitize_json_mapping,
)
from forgebox_agent.templates.contracts import (
    SECRET_SOURCE_EXISTING_SECRET_REF,
    validate_template_parameters,
    validate_template_runtime_parameter_values,
    validate_template_runtime_secret_values,
    validate_template_secret_definitions,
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
                    {"encrypted_value": "ciphertext"},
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
                {"encrypted_value": REDACTED_SECRET_VALUE},
            ],
        }
    }
    assert contains_sensitive_key("privateKey") is True
    assert contains_sensitive_key("encrypted_value") is True


def test_agent_side_json_sanitizer_redacts_sensitive_keys_and_values() -> None:
    sanitized = sanitize_json_mapping(
        {
            "message": "completed with fb_agent_runtime_secret",
            "ciphertext": "opaque-runtime-data",
            "nested": {
                "token_hash": "deadbeef",
                "private_key": "-----BEGIN PRIVATE KEY-----",
                "plain": "ok",
            },
        }
    )

    serialized = str(sanitized)

    assert sanitized["message"] == "completed with [redacted-token]"
    assert sanitized["nested"]["plain"] == "ok"
    assert REDACTED_SECRET_VALUE in serialized
    assert "[redacted-key-" in serialized
    assert "ciphertext" not in serialized
    assert "opaque-runtime-data" not in serialized
    assert "token_hash" not in serialized
    assert "deadbeef" not in serialized
    assert "private_key" not in serialized
    assert "BEGIN PRIVATE KEY" not in serialized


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


def test_agent_side_template_secret_definitions_and_values_require_existing_secret_refs() -> None:
    validated_definitions = validate_template_secret_definitions(
        [
            {
                "name": "admin_password",
                "required": True,
                "source": SECRET_SOURCE_EXISTING_SECRET_REF,
            }
        ]
    )

    assert validated_definitions == [
        {
            "name": "admin_password",
            "required": True,
            "source": SECRET_SOURCE_EXISTING_SECRET_REF,
        }
    ]

    validated_values = validate_template_runtime_secret_values(
        validated_definitions,
        {"admin_password": "stored-secret-value"},
    )
    assert validated_values == {"admin_password": "stored-secret-value"}

    with pytest.raises(ValueError, match="required by the template"):
        validate_template_runtime_secret_values(validated_definitions, {})

    with pytest.raises(ValueError, match="unsafe control characters"):
        validate_template_runtime_secret_values(
            validated_definitions,
            {"admin_password": "line1\nline2"},
        )


def test_agent_side_runtime_parameter_values_apply_defaults_and_reject_unsafe_values() -> None:
    validated = validate_template_runtime_parameter_values(
        [
            {
                "name": "site_name",
                "type": "string",
                "required": True,
                "max_length": 80,
            },
            {
                "name": "http_port",
                "type": "port_from_safe_range",
                "required": False,
                "default": 18091,
            },
        ],
        {"site_name": "ForgeBox Demo"},
    )

    assert validated == {
        "site_name": "ForgeBox Demo",
        "http_port": 18091,
    }

    with pytest.raises(ValueError, match="unsafe control characters"):
        validate_template_runtime_parameter_values(
            [{"name": "site_name", "type": "string", "required": True}],
            {"site_name": "ForgeBox\nDemo"},
        )
