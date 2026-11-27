from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any

TEMPLATE_PARAMETER_TYPE_STRING = "string"
TEMPLATE_PARAMETER_TYPE_NUMBER = "number"
TEMPLATE_PARAMETER_TYPE_BOOLEAN = "boolean"
TEMPLATE_PARAMETER_TYPE_ENUM = "enum"
TEMPLATE_PARAMETER_TYPE_HOSTNAME_LABEL = "hostname_label"
TEMPLATE_PARAMETER_TYPE_SLUG = "slug"
TEMPLATE_PARAMETER_TYPE_PORT_FROM_SAFE_RANGE = "port_from_safe_range"
TEMPLATE_PARAMETER_TYPE_SECRET = "secret"

ALLOWED_PLAIN_TEMPLATE_PARAMETER_TYPES = {
    TEMPLATE_PARAMETER_TYPE_STRING,
    TEMPLATE_PARAMETER_TYPE_NUMBER,
    TEMPLATE_PARAMETER_TYPE_BOOLEAN,
    TEMPLATE_PARAMETER_TYPE_ENUM,
    TEMPLATE_PARAMETER_TYPE_HOSTNAME_LABEL,
    TEMPLATE_PARAMETER_TYPE_SLUG,
    TEMPLATE_PARAMETER_TYPE_PORT_FROM_SAFE_RANGE,
}

ALLOWED_SECRET_TEMPLATE_PARAMETER_TYPES = {
    TEMPLATE_PARAMETER_TYPE_SECRET,
}

ALLOWED_TEMPLATE_PARAMETER_TYPES = (
    ALLOWED_PLAIN_TEMPLATE_PARAMETER_TYPES | ALLOWED_SECRET_TEMPLATE_PARAMETER_TYPES
)

RESERVED_TEMPLATE_PARAMETER_TYPES = {
    "file_secret",
    "certificate",
    "ssh_key",
    "oauth_client_secret",
}

FORBIDDEN_TEMPLATE_PARAMETER_TYPES = {
    "raw_env_map",
    "raw_compose_fragment",
    "raw_docker_args",
    "host_path",
    "volume_mount",
    "privileged_flag",
    "network_mode",
    "device",
    "capability",
}

SECRET_SOURCE_GENERATED = "generated"
SECRET_SOURCE_USER_PROVIDED = "user_provided"
SECRET_SOURCE_EXISTING_SECRET_REF = "existing_secret_ref"

ALLOWED_SECRET_SOURCE_TYPES = {
    SECRET_SOURCE_GENERATED,
    SECRET_SOURCE_USER_PROVIDED,
    SECRET_SOURCE_EXISTING_SECRET_REF,
}

REDACTED_SECRET_VALUE = "[REDACTED]"
TEMPLATE_PARAMETER_NAME_PATTERN = re.compile(r"^[a-z][a-z0-9_]{1,63}$")
TEMPLATE_HOSTNAME_LABEL_PATTERN = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
TEMPLATE_SLUG_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
TEMPLATE_SAFE_PORT_MIN = 1024
TEMPLATE_SAFE_PORT_MAX = 49151
_CAMEL_CASE_BOUNDARY_PATTERN = re.compile(r"([a-z0-9])([A-Z])")
_KEY_SPLIT_PATTERN = re.compile(r"[^a-z0-9]+")

_SENSITIVE_SINGLE_PART_KEYS = {
    "token",
    "secret",
    "password",
    "credential",
}
_SENSITIVE_MULTI_PART_KEYS = {
    ("api", "key"),
    ("private", "key"),
    ("agent", "token"),
    ("join", "token"),
    ("token", "hash"),
}
_KNOWN_TEMPLATE_PARAMETER_FIELDS = {
    "name",
    "type",
    "required",
    "description",
    "default",
    "max_length",
    "enum_values",
    "generated",
    "secret_source",
    "value",
}
_KNOWN_TEMPLATE_SECRET_FIELDS = {
    "name",
    "required",
    "description",
    "source",
}


def validate_template_parameter_type(value: str) -> str:
    if value is None:
        raise ValueError("Template parameter type is required.")
    if not isinstance(value, str):
        raise ValueError("Template parameter type must be a string.")

    candidate = value.strip()
    if not candidate:
        raise ValueError("Template parameter type is required.")

    if candidate in ALLOWED_TEMPLATE_PARAMETER_TYPES:
        return candidate
    if candidate in RESERVED_TEMPLATE_PARAMETER_TYPES:
        raise ValueError(
            f"Template parameter type '{candidate}' is reserved and not implemented in Stage 14A."
        )
    if candidate in FORBIDDEN_TEMPLATE_PARAMETER_TYPES:
        raise ValueError(f"Template parameter type '{candidate}' is not allowed.")
    raise ValueError(f"Unsupported template parameter type '{candidate}'.")


def validate_secret_source_type(value: str) -> str:
    if value is None:
        raise ValueError("Secret source type is required.")
    if not isinstance(value, str):
        raise ValueError("Secret source type must be a string.")

    candidate = value.strip()
    if not candidate:
        raise ValueError("Secret source type is required.")
    if candidate not in ALLOWED_SECRET_SOURCE_TYPES:
        raise ValueError(f"Unsupported secret source type '{candidate}'.")
    return candidate


def validate_template_parameter_name(value: str) -> str:
    if value is None:
        raise ValueError("Template parameter name is required.")
    if not isinstance(value, str):
        raise ValueError("Template parameter name must be a string.")

    candidate = value.strip()
    if not candidate:
        raise ValueError("Template parameter name is required.")
    if not TEMPLATE_PARAMETER_NAME_PATTERN.fullmatch(candidate):
        raise ValueError(
            "Template parameter name must match ^[a-z][a-z0-9_]{1,63}$."
        )
    return candidate


def contains_sensitive_key(key: object) -> bool:
    parts = _key_parts(key)
    if not parts:
        return False
    if any(part in _SENSITIVE_SINGLE_PART_KEYS for part in parts):
        return True
    return any((parts[index], parts[index + 1]) in _SENSITIVE_MULTI_PART_KEYS for index in range(len(parts) - 1))


def redact_sensitive_value(value: Any) -> Any:
    if isinstance(value, Mapping):
        return redact_sensitive_mapping(value)
    if isinstance(value, list):
        return [redact_sensitive_value(item) for item in value]
    return value


def redact_sensitive_mapping(data: Mapping[str, Any] | None) -> dict[str, Any]:
    if data is None:
        return {}

    redacted: dict[str, Any] = {}
    for raw_key, raw_value in data.items():
        key = str(raw_key)
        if contains_sensitive_key(key):
            redacted[key] = REDACTED_SECRET_VALUE
            continue
        redacted[key] = redact_sensitive_value(raw_value)
    return redacted


def validate_template_parameters(
    parameters: Sequence[Mapping[str, Any]] | None,
) -> list[dict[str, Any]]:
    if parameters is None:
        return []
    if not isinstance(parameters, Sequence) or isinstance(parameters, (str, bytes)):
        raise ValueError("parameters must be a JSON array of parameter objects.")

    validated: list[dict[str, Any]] = []
    seen_names: set[str] = set()
    for raw_parameter in parameters:
        if not isinstance(raw_parameter, Mapping):
            raise ValueError("Each template parameter must be a JSON object.")

        unknown_fields = sorted(set(raw_parameter) - _KNOWN_TEMPLATE_PARAMETER_FIELDS)
        if unknown_fields:
            raise ValueError(
                f"Template parameter field '{unknown_fields[0]}' is not allowed."
            )

        if "value" in raw_parameter:
            raise ValueError("Template parameter metadata must not include runtime value fields.")

        name = validate_template_parameter_name(raw_parameter.get("name"))
        if name in seen_names:
            raise ValueError(f"Duplicate template parameter name '{name}' is not allowed.")
        seen_names.add(name)

        parameter_type = validate_template_parameter_type(raw_parameter.get("type"))
        required = _validate_required_field(raw_parameter.get("required", False))
        description = _validate_optional_description(raw_parameter.get("description"))

        validated_parameter: dict[str, Any] = {
            "name": name,
            "type": parameter_type,
            "required": required,
        }
        if description is not None:
            validated_parameter["description"] = description

        if parameter_type == TEMPLATE_PARAMETER_TYPE_SECRET:
            _apply_secret_parameter_rules(raw_parameter, validated_parameter)
        else:
            _apply_plain_parameter_rules(parameter_type, raw_parameter, validated_parameter)

        validated.append(validated_parameter)

    return validated


def validate_template_secret_definitions(
    secrets: Sequence[Mapping[str, Any]] | None,
) -> list[dict[str, Any]]:
    if secrets is None:
        return []
    if not isinstance(secrets, Sequence) or isinstance(secrets, (str, bytes)):
        raise ValueError("secrets must be a JSON array of secret definition objects.")

    validated: list[dict[str, Any]] = []
    seen_names: set[str] = set()
    for raw_secret in secrets:
        if not isinstance(raw_secret, Mapping):
            raise ValueError("Each template secret definition must be a JSON object.")

        unknown_fields = sorted(set(raw_secret) - _KNOWN_TEMPLATE_SECRET_FIELDS)
        if unknown_fields:
            raise ValueError(
                f"Template secret definition field '{unknown_fields[0]}' is not allowed."
            )

        name = validate_template_parameter_name(raw_secret.get("name"))
        if name in seen_names:
            raise ValueError(f"Duplicate template secret name '{name}' is not allowed.")
        seen_names.add(name)

        source = validate_secret_source_type(raw_secret.get("source"))
        if source != SECRET_SOURCE_EXISTING_SECRET_REF:
            raise ValueError("Only existing_secret_ref secret sources are supported in Stage 14C.")

        validated_secret: dict[str, Any] = {
            "name": name,
            "required": _validate_required_field(raw_secret.get("required", False)),
            "source": source,
        }
        description = _validate_optional_description(raw_secret.get("description"))
        if description is not None:
            validated_secret["description"] = description
        validated.append(validated_secret)

    return validated


def validate_template_runtime_parameter_values(
    parameters: Sequence[Mapping[str, Any]] | None,
    values: Mapping[str, Any] | None,
) -> dict[str, Any]:
    validated_parameters = validate_template_parameters(parameters)
    if values is None:
        raw_values: Mapping[str, Any] = {}
    else:
        if not isinstance(values, Mapping):
            raise ValueError("Template parameter values must be a JSON object.")
        raw_values = values

    allowed_names = {parameter["name"] for parameter in validated_parameters}
    unexpected_names = set()
    for raw_name in raw_values:
        name = str(raw_name).strip()
        if name not in allowed_names:
            unexpected_names.add(name)
    if unexpected_names:
        unexpected_name = sorted(unexpected_names)[0]
        if contains_sensitive_key(unexpected_name):
            raise ValueError(
                f"Runtime parameter '{unexpected_name}' is not allowed unless defined by the template."
            )
        raise ValueError(f"Runtime parameter '{unexpected_name}' is not defined by the template.")

    resolved: dict[str, Any] = {}
    for parameter in validated_parameters:
        name = parameter["name"]
        if name in raw_values:
            resolved[name] = _validate_runtime_parameter_value(parameter, raw_values[name])
            continue
        if "default" in parameter:
            resolved[name] = parameter["default"]
            continue
        if parameter["required"]:
            raise ValueError(f"Runtime parameter '{name}' is required by the template.")
    return resolved


def validate_template_runtime_secret_references(
    secrets: Sequence[Mapping[str, Any]] | None,
    values: Mapping[str, Any] | None,
) -> dict[str, dict[str, Any]]:
    validated_secrets = validate_template_secret_definitions(secrets)
    if values is None:
        raw_values: Mapping[str, Any] = {}
    else:
        if not isinstance(values, Mapping):
            raise ValueError("Template secret references must be a JSON object.")
        raw_values = values

    allowed_names = {secret["name"] for secret in validated_secrets}
    unexpected_names = set()
    for raw_name in raw_values:
        name = str(raw_name).strip()
        if name not in allowed_names:
            unexpected_names.add(name)
    if unexpected_names:
        unexpected_name = sorted(unexpected_names)[0]
        raise ValueError(f"Runtime secret reference '{unexpected_name}' is not defined by the template.")

    resolved: dict[str, dict[str, Any]] = {}
    for secret_definition in validated_secrets:
        name = secret_definition["name"]
        if name not in raw_values:
            if secret_definition["required"]:
                raise ValueError(f"Runtime secret reference '{name}' is required by the template.")
            continue

        raw_reference = raw_values[name]
        if not isinstance(raw_reference, Mapping):
            raise ValueError(f"Runtime secret reference '{name}' must be a JSON object.")

        unknown_fields = sorted(set(raw_reference) - {"secret_id"})
        if unknown_fields:
            raise ValueError(
                f"Runtime secret reference '{name}' field '{unknown_fields[0]}' is not allowed."
            )

        secret_id = raw_reference.get("secret_id")
        if secret_id is None:
            raise ValueError(f"Runtime secret reference '{name}' must include secret_id.")
        if isinstance(secret_id, str) and not secret_id.strip():
            raise ValueError(f"Runtime secret reference '{name}' must include secret_id.")

        resolved[name] = {"secret_id": secret_id}

    return resolved


def validate_template_runtime_secret_values(
    secrets: Sequence[Mapping[str, Any]] | None,
    values: Mapping[str, Any] | None,
) -> dict[str, str]:
    validated_secrets = validate_template_secret_definitions(secrets)
    if values is None:
        raw_values: Mapping[str, Any] = {}
    else:
        if not isinstance(values, Mapping):
            raise ValueError("Template secret values must be a JSON object.")
        raw_values = values

    allowed_names = {secret["name"] for secret in validated_secrets}
    unexpected_names = set()
    for raw_name in raw_values:
        name = str(raw_name).strip()
        if name not in allowed_names:
            unexpected_names.add(name)
    if unexpected_names:
        unexpected_name = sorted(unexpected_names)[0]
        raise ValueError(f"Runtime secret value '{unexpected_name}' is not defined by the template.")

    resolved: dict[str, str] = {}
    for secret_definition in validated_secrets:
        name = secret_definition["name"]
        if name not in raw_values:
            if secret_definition["required"]:
                raise ValueError(f"Runtime secret value '{name}' is required by the template.")
            continue
        resolved[name] = _validate_runtime_string(
            raw_values[name],
            field_name=f"Runtime secret value '{name}'",
            strip=False,
        )
    return resolved


def _apply_plain_parameter_rules(
    parameter_type: str,
    raw_parameter: Mapping[str, Any],
    validated_parameter: dict[str, Any],
) -> None:
    if "generated" in raw_parameter:
        raise ValueError("Only secret parameters may declare generated.")
    if "secret_source" in raw_parameter:
        raise ValueError("Only secret parameters may declare secret_source.")

    if parameter_type == TEMPLATE_PARAMETER_TYPE_ENUM:
        enum_values = _validate_enum_values(raw_parameter.get("enum_values"))
        validated_parameter["enum_values"] = enum_values
    elif "enum_values" in raw_parameter:
        raise ValueError("Only enum parameters may define enum_values.")

    if "max_length" in raw_parameter:
        validated_parameter["max_length"] = _validate_max_length(raw_parameter.get("max_length"))

    if "default" in raw_parameter:
        validated_parameter["default"] = _validate_plain_default(
            parameter_type,
            raw_parameter.get("default"),
            enum_values=validated_parameter.get("enum_values"),
        )


def _apply_secret_parameter_rules(
    raw_parameter: Mapping[str, Any],
    validated_parameter: dict[str, Any],
) -> None:
    if "default" in raw_parameter:
        raise ValueError("Secret parameters cannot define default plaintext values.")
    if "enum_values" in raw_parameter:
        raise ValueError("Secret parameters cannot define enum_values.")
    if "max_length" in raw_parameter:
        raise ValueError("Secret parameters cannot define max_length.")

    if "generated" in raw_parameter:
        generated = raw_parameter.get("generated")
        if not isinstance(generated, bool):
            raise ValueError("generated must be a boolean.")
        validated_parameter["generated"] = generated

    if "secret_source" in raw_parameter:
        validated_parameter["secret_source"] = validate_secret_source_type(
            raw_parameter.get("secret_source")
        )


def _validate_required_field(value: object) -> bool:
    if not isinstance(value, bool):
        raise ValueError("required must be a boolean.")
    return value


def _validate_optional_description(value: object) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("description must be a string.")
    candidate = value.strip()
    return candidate or None


def _validate_max_length(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("max_length must be an integer.")
    if value < 1:
        raise ValueError("max_length must be greater than zero.")
    return value


def _validate_enum_values(value: object) -> list[str]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        raise ValueError("enum_values must be a JSON array of strings.")
    normalized: list[str] = []
    seen: set[str] = set()
    for raw_item in value:
        if not isinstance(raw_item, str):
            raise ValueError("enum_values must contain only strings.")
        candidate = raw_item.strip()
        if not candidate:
            raise ValueError("enum_values must contain only non-empty strings.")
        if candidate not in seen:
            normalized.append(candidate)
            seen.add(candidate)
    if not normalized:
        raise ValueError("enum_values must contain at least one value.")
    return normalized


def _validate_plain_default(
    parameter_type: str,
    value: object,
    *,
    enum_values: list[str] | None = None,
) -> str | int | float | bool | None:
    if value is None:
        return None

    if parameter_type in {
        TEMPLATE_PARAMETER_TYPE_STRING,
        TEMPLATE_PARAMETER_TYPE_HOSTNAME_LABEL,
        TEMPLATE_PARAMETER_TYPE_SLUG,
    }:
        if not isinstance(value, str):
            raise ValueError(f"default for {parameter_type} parameters must be a string.")
        return value

    if parameter_type == TEMPLATE_PARAMETER_TYPE_NUMBER:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("default for number parameters must be a number.")
        return value

    if parameter_type == TEMPLATE_PARAMETER_TYPE_BOOLEAN:
        if not isinstance(value, bool):
            raise ValueError("default for boolean parameters must be a boolean.")
        return value

    if parameter_type == TEMPLATE_PARAMETER_TYPE_PORT_FROM_SAFE_RANGE:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("default for port_from_safe_range parameters must be an integer.")
        return value

    if parameter_type == TEMPLATE_PARAMETER_TYPE_ENUM:
        if not isinstance(value, str):
            raise ValueError("default for enum parameters must be a string.")
        if enum_values is not None and value not in enum_values:
            raise ValueError("default for enum parameters must be present in enum_values.")
        return value

    raise ValueError(f"Unsupported template parameter type '{parameter_type}'.")


def _validate_runtime_parameter_value(
    parameter: Mapping[str, Any],
    value: object,
) -> Any:
    parameter_type = str(parameter["type"])
    name = str(parameter["name"])
    max_length = parameter.get("max_length")

    if parameter_type == TEMPLATE_PARAMETER_TYPE_STRING:
        return _validate_runtime_string(
            value,
            field_name=f"Runtime parameter '{name}'",
            max_length=max_length if isinstance(max_length, int) else None,
        )

    if parameter_type == TEMPLATE_PARAMETER_TYPE_SECRET:
        return _validate_runtime_string(
            value,
            field_name=f"Runtime parameter '{name}'",
            strip=False,
        )

    if parameter_type == TEMPLATE_PARAMETER_TYPE_ENUM:
        candidate = _validate_runtime_string(value, field_name=f"Runtime parameter '{name}'")
        enum_values = parameter.get("enum_values")
        if not isinstance(enum_values, list) or candidate not in enum_values:
            raise ValueError(f"Runtime parameter '{name}' must be one of the template enum values.")
        return candidate

    if parameter_type == TEMPLATE_PARAMETER_TYPE_HOSTNAME_LABEL:
        candidate = _validate_runtime_string(value, field_name=f"Runtime parameter '{name}'").lower()
        if not TEMPLATE_HOSTNAME_LABEL_PATTERN.fullmatch(candidate):
            raise ValueError(f"Runtime parameter '{name}' must be a safe hostname label.")
        return candidate

    if parameter_type == TEMPLATE_PARAMETER_TYPE_SLUG:
        candidate = _validate_runtime_string(value, field_name=f"Runtime parameter '{name}'").lower()
        if not TEMPLATE_SLUG_PATTERN.fullmatch(candidate):
            raise ValueError(f"Runtime parameter '{name}' must be a safe slug.")
        return candidate

    if parameter_type == TEMPLATE_PARAMETER_TYPE_NUMBER:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"Runtime parameter '{name}' must be a number.")
        return value

    if parameter_type == TEMPLATE_PARAMETER_TYPE_BOOLEAN:
        if not isinstance(value, bool):
            raise ValueError(f"Runtime parameter '{name}' must be a boolean.")
        return value

    if parameter_type == TEMPLATE_PARAMETER_TYPE_PORT_FROM_SAFE_RANGE:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"Runtime parameter '{name}' must be an integer port.")
        if not TEMPLATE_SAFE_PORT_MIN <= value <= TEMPLATE_SAFE_PORT_MAX:
            raise ValueError(
                f"Runtime parameter '{name}' must be between {TEMPLATE_SAFE_PORT_MIN} and {TEMPLATE_SAFE_PORT_MAX}."
            )
        return value

    raise ValueError(f"Unsupported template parameter type '{parameter_type}'.")


def _validate_runtime_string(
    value: object,
    *,
    field_name: str,
    strip: bool = True,
    max_length: int | None = None,
) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field_name} must be a string.")

    candidate = value.strip() if strip else value
    if not candidate:
        raise ValueError(f"{field_name} is required.")
    if any(character in candidate for character in ("\x00", "\r", "\n")):
        raise ValueError(f"{field_name} contains unsafe control characters.")
    if max_length is not None and len(candidate) > max_length:
        raise ValueError(f"{field_name} exceeds max_length of {max_length}.")
    return candidate


def _key_parts(key: object) -> list[str]:
    candidate = str(key).strip()
    if not candidate:
        return []
    normalized = _CAMEL_CASE_BOUNDARY_PATTERN.sub(r"\1_\2", candidate)
    return [part for part in _KEY_SPLIT_PATTERN.split(normalized.lower()) if part]
