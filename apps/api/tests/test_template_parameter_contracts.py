import pytest

from app.core.security import (
    REDACTED_SECRET_VALUE,
    contains_sensitive_key,
    redact_sensitive_mapping,
    sanitize_json_mapping,
)
from app.schemas.app_template import AppTemplateRead
from app.templates.contracts import (
    ALLOWED_SECRET_SOURCE_TYPES,
    SECRET_SOURCE_GENERATED,
    SECRET_SOURCE_EXISTING_SECRET_REF,
    validate_secret_source_type,
    validate_template_parameters,
    validate_template_runtime_parameter_values,
    validate_template_runtime_secret_references,
    validate_template_secret_definitions,
)


def test_allowed_template_parameter_types_and_secret_sources_are_accepted() -> None:
    validated = validate_template_parameters(
        [
            {
                "name": "site_name",
                "type": "string",
                "required": True,
                "default": "ForgeBox App",
                "max_length": 80,
            },
            {
                "name": "replica_count",
                "type": "number",
                "required": False,
                "default": 2,
            },
            {
                "name": "enable_tls",
                "type": "boolean",
                "required": False,
                "default": True,
            },
            {
                "name": "plan_tier",
                "type": "enum",
                "required": True,
                "enum_values": ["small", "large"],
                "default": "small",
            },
            {
                "name": "subdomain",
                "type": "hostname_label",
                "required": True,
                "default": "forgebox",
            },
            {
                "name": "project_slug",
                "type": "slug",
                "required": True,
                "default": "forgebox-app",
            },
            {
                "name": "http_port",
                "type": "port_from_safe_range",
                "required": False,
                "default": 18081,
            },
            {
                "name": "admin_password",
                "type": "secret",
                "required": True,
                "generated": True,
                "secret_source": SECRET_SOURCE_GENERATED,
            },
        ]
    )

    assert [parameter["type"] for parameter in validated] == [
        "string",
        "number",
        "boolean",
        "enum",
        "hostname_label",
        "slug",
        "port_from_safe_range",
        "secret",
    ]
    assert {
        validate_secret_source_type(source) for source in ALLOWED_SECRET_SOURCE_TYPES
    } == ALLOWED_SECRET_SOURCE_TYPES


@pytest.mark.parametrize(
    ("parameter_type", "expected_message"),
    [
        ("custom_object", "Unsupported template parameter type"),
        ("raw_env_map", "not allowed"),
        ("host_path", "not allowed"),
    ],
)
def test_template_parameter_contract_rejects_unknown_and_forbidden_types(
    parameter_type: str,
    expected_message: str,
) -> None:
    with pytest.raises(ValueError, match=expected_message):
        validate_template_parameters(
            [
                {
                    "name": "bad_parameter",
                    "type": parameter_type,
                    "required": True,
                }
            ]
        )


def test_template_parameter_contract_rejects_unsafe_and_duplicate_names() -> None:
    with pytest.raises(ValueError, match="must match"):
        validate_template_parameters(
            [
                {
                    "name": "AdminPassword",
                    "type": "secret",
                    "required": True,
                }
            ]
        )

    with pytest.raises(ValueError, match="Duplicate template parameter name"):
        validate_template_parameters(
            [
                {"name": "site_name", "type": "string", "required": True},
                {"name": "site_name", "type": "string", "required": False},
            ]
        )


def test_template_parameter_contract_rejects_secret_defaults_and_unknown_secret_sources() -> None:
    with pytest.raises(ValueError, match="default plaintext values"):
        validate_template_parameters(
            [
                {
                    "name": "admin_password",
                    "type": "secret",
                    "required": True,
                    "default": "plaintext",
                }
            ]
        )

    with pytest.raises(ValueError, match="Unsupported secret source type"):
        validate_template_parameters(
            [
                {
                    "name": "admin_password",
                    "type": "secret",
                    "required": True,
                    "secret_source": "vault",
                }
            ]
        )

    with pytest.raises(ValueError, match="must not include runtime value fields"):
        validate_template_parameters(
            [
                {
                    "name": "admin_password",
                    "type": "secret",
                    "required": True,
                    "value": "plaintext-secret",
                }
            ]
        )


def test_template_secret_definitions_accept_existing_secret_refs_only() -> None:
    validated = validate_template_secret_definitions(
        [
            {
                "name": "admin_password",
                "required": True,
                "source": SECRET_SOURCE_EXISTING_SECRET_REF,
                "description": "Admin password reference.",
            }
        ]
    )

    assert validated == [
        {
            "name": "admin_password",
            "required": True,
            "source": SECRET_SOURCE_EXISTING_SECRET_REF,
            "description": "Admin password reference.",
        }
    ]

    with pytest.raises(ValueError, match="existing_secret_ref"):
        validate_template_secret_definitions(
            [
                {
                    "name": "generated_password",
                    "required": True,
                    "source": "generated",
                }
            ]
        )


def test_runtime_parameter_values_apply_defaults_and_reject_missing_or_invalid_values() -> None:
    parameters = [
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
    ]

    validated = validate_template_runtime_parameter_values(
        parameters,
        {"site_name": "ForgeBox Demo"},
    )
    assert validated == {
        "site_name": "ForgeBox Demo",
        "http_port": 18091,
    }

    with pytest.raises(ValueError, match="site_name"):
        validate_template_runtime_parameter_values(parameters, {})

    with pytest.raises(ValueError, match="number"):
        validate_template_runtime_parameter_values(
            [{"name": "replicas", "type": "number", "required": True}],
            {"replicas": "two"},
        )


def test_runtime_secret_references_reject_unknown_missing_and_invalid_shapes() -> None:
    secret_definitions = [
        {
            "name": "admin_password",
            "required": True,
            "source": SECRET_SOURCE_EXISTING_SECRET_REF,
        }
    ]

    validated = validate_template_runtime_secret_references(
        secret_definitions,
        {"admin_password": {"secret_id": "123e4567-e89b-12d3-a456-426614174000"}},
    )
    assert validated == {
        "admin_password": {"secret_id": "123e4567-e89b-12d3-a456-426614174000"}
    }

    with pytest.raises(ValueError, match="not defined by the template"):
        validate_template_runtime_secret_references(
            secret_definitions,
            {"database_password": {"secret_id": "123e4567-e89b-12d3-a456-426614174000"}},
        )

    with pytest.raises(ValueError, match="required by the template"):
        validate_template_runtime_secret_references(secret_definitions, {})

    with pytest.raises(ValueError, match="must include secret_id"):
        validate_template_runtime_secret_references(
            secret_definitions,
            {"admin_password": {}},
        )


def test_redact_sensitive_mapping_redacts_nested_secret_values() -> None:
    redacted = redact_sensitive_mapping(
        {
            "service": {
                "admin_password": "super-secret",
                "nested": [
                    {"api_key": "abc123"},
                    {"joinToken": "join-me"},
                    {"encrypted_value": "ciphertext"},
                ],
            }
        }
    )

    assert redacted == {
        "service": {
            "admin_password": REDACTED_SECRET_VALUE,
            "nested": [
                {"api_key": REDACTED_SECRET_VALUE},
                {"joinToken": REDACTED_SECRET_VALUE},
                {"encrypted_value": REDACTED_SECRET_VALUE},
            ],
        }
    }
    assert contains_sensitive_key("encrypted_value") is True


def test_redact_sensitive_mapping_does_not_redact_harmless_keys() -> None:
    payload = {
        "tokenizer": "bpe",
        "secretary": "ops",
        "api_version": "v1",
    }

    assert contains_sensitive_key("tokenizer") is False
    assert contains_sensitive_key("secretary") is False
    assert redact_sensitive_mapping(payload) == payload


def test_sanitize_json_mapping_redacts_sensitive_keys_and_values() -> None:
    sanitized = sanitize_json_mapping(
        {
            "message": "completed with fb_agent_runtime_secret",
            "encrypted_value": "ciphertext",
            "plaintext": "stored-secret-value",
            "nested": {
                "password": "super-secret",
                "api_key": "abc123",
                "plain": "ok",
            },
        }
    )

    serialized = str(sanitized)

    assert sanitized["message"] == "completed with [redacted-token]"
    assert sanitized["nested"]["plain"] == "ok"
    assert REDACTED_SECRET_VALUE in serialized
    assert "[redacted-key-" in serialized
    assert "encrypted_value" not in serialized
    assert "plaintext" not in serialized
    assert "password" not in serialized
    assert "api_key" not in serialized
    assert "ciphertext" not in serialized
    assert "stored-secret-value" not in serialized
    assert "super-secret" not in serialized
    assert "abc123" not in serialized


def test_template_metadata_response_does_not_include_secret_values() -> None:
    template = AppTemplateRead(
        id="parameterized-secret-template",
        name="Parameterized Secret Template",
        version="1.0.0",
        description="Template used to verify Stage 14A metadata contracts.",
        runtime="docker_compose",
        category="testing",
        is_builtin=True,
        is_deployable=True,
        requires={
            "docker": True,
            "compose": True,
            "minimum_memory_mb": 64,
        },
        default_ports=[
            {
                "name": "http",
                "container_port": 80,
                "host_port": 18091,
                "protocol": "tcp",
            }
        ],
        parameters=[
            {
                "name": "site_name",
                "type": "string",
                "required": True,
                "default": "ForgeBox",
                "max_length": 80,
            },
            {
                "name": "admin_password",
                "type": "secret",
                "required": True,
                "generated": True,
                "secret_source": SECRET_SOURCE_GENERATED,
            },
        ],
        secrets=[
            {
                "name": "admin_password",
                "required": True,
                "source": SECRET_SOURCE_EXISTING_SECRET_REF,
            }
        ],
    )
    response = template.model_dump(mode="json")

    assert response["parameters"] == [
        {
            "name": "site_name",
            "type": "string",
            "required": True,
            "default": "ForgeBox",
            "max_length": 80,
        },
        {
            "name": "admin_password",
            "type": "secret",
            "required": True,
            "generated": True,
            "secret_source": SECRET_SOURCE_GENERATED,
        },
    ]
    assert response["secrets"] == [
        {
            "name": "admin_password",
            "required": True,
            "source": SECRET_SOURCE_EXISTING_SECRET_REF,
        }
    ]
    assert "value" not in response["parameters"][1]
    assert "default" not in response["parameters"][1]
