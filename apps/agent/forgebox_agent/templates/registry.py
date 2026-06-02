import re
from pathlib import Path
from typing import Any

from forgebox_agent.templates.contracts import (
    validate_template_parameters,
    validate_template_runtime_parameter_values,
    validate_template_runtime_secret_values,
    validate_template_secret_definitions,
)
from forgebox_agent.templates.types import TemplateDefinition, TemplatePort, TemplateRequirements

RUNTIME_NAME_DOCKER_COMPOSE = "docker_compose"

TEMPLATE_DEPLOYMENT_NAME_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{1,61}[a-z0-9]$")

WHOAMI_TEMPLATE = TemplateDefinition(
    id="whoami",
    name="Whoami",
    version="1.0.0",
    description="Small HTTP service for testing deployments.",
    runtime=RUNTIME_NAME_DOCKER_COMPOSE,
    category="testing",
    is_builtin=True,
    is_deployable=True,
    requires=TemplateRequirements(
        docker=True,
        compose=True,
        minimum_memory_mb=64,
    ),
    default_ports=(
        TemplatePort(
            name="http",
            container_port=80,
            host_port=18081,
            protocol="tcp",
        ),
    ),
    service_name="whoami",
    image="traefik/whoami:v1.10",
)

WHOAMI_PARAMETERIZED_TEMPLATE = TemplateDefinition(
    id="whoami-parameterized",
    name="Whoami Parameterized",
    version="1.0.0",
    description="Whoami with validated parameters and injected secret-backed environment values.",
    runtime=RUNTIME_NAME_DOCKER_COMPOSE,
    category="testing",
    is_builtin=True,
    is_deployable=True,
    requires=TemplateRequirements(
        docker=True,
        compose=True,
        minimum_memory_mb=64,
    ),
    default_ports=(
        TemplatePort(
            name="http",
            container_port=80,
            host_port=18091,
            protocol="tcp",
        ),
    ),
    service_name="whoami",
    image="traefik/whoami:v1.10",
    parameters=(
        {
            "name": "site_name",
            "type": "string",
            "required": True,
            "default": "ForgeBox Demo",
            "max_length": 80,
            "description": "Safe display name injected into the runtime environment.",
        },
    ),
    secrets=(
        {
            "name": "admin_password",
            "required": True,
            "source": "existing_secret_ref",
            "description": "Stored secret reference resolved only for the assigned agent at deploy time.",
        },
    ),
)

TEMPLATES: dict[str, TemplateDefinition] = {
    WHOAMI_TEMPLATE.id: WHOAMI_TEMPLATE,
    WHOAMI_PARAMETERIZED_TEMPLATE.id: WHOAMI_PARAMETERIZED_TEMPLATE,
}


def validate_template_deployment_name(name: str) -> None:
    if not isinstance(name, str):
        raise ValueError("deployment_name must be a string.")

    candidate = name.strip()
    if not candidate:
        raise ValueError("deployment_name is required.")

    if not TEMPLATE_DEPLOYMENT_NAME_PATTERN.fullmatch(candidate):
        raise ValueError(
            "deployment_name must match ^[a-z0-9][a-z0-9-]{1,61}[a-z0-9]$."
        )


def get_template(template_id: str) -> TemplateDefinition | None:
    template = TEMPLATES.get(template_id)
    if template is None:
        return None
    validate_template_parameters(template.parameters)
    validate_template_secret_definitions(template.secrets)
    return template


def render_compose_for_template(
    template_id: str,
    deployment_name: str,
    *,
    parameters: dict[str, Any] | None = None,
    secrets: dict[str, str] | None = None,
    env_file_name: str | None = None,
) -> str:
    validate_template_deployment_name(deployment_name)
    template = get_template(template_id)
    if template is None:
        raise ValueError("Unknown app template.")

    resolved_parameters = validate_template_runtime_parameter_values(template.parameters, parameters)
    resolved_secrets = validate_template_runtime_secret_values(template.secrets, secrets)
    if env_file_name is not None:
        candidate_env_file_name = Path(env_file_name).name
        if candidate_env_file_name != env_file_name:
            raise ValueError("env_file_name must be a file name relative to the compose project directory.")
    elif resolved_parameters or resolved_secrets:
        candidate_env_file_name = ".env"
    else:
        candidate_env_file_name = None

    port_lines = "\n".join(
        f'      - "{port.host_port}:{port.container_port}"'
        for port in template.default_ports
    )
    env_file_block = ""
    if candidate_env_file_name is not None:
        env_file_block = f"    env_file:\n      - {candidate_env_file_name}\n"
    return (
        "services:\n"
        f"  {template.service_name}:\n"
        f"    image: {template.image}\n"
        "    restart: unless-stopped\n"
        f"{env_file_block}"
        "    ports:\n"
        f"{port_lines}\n"
        "    labels:\n"
        '      forgebox.managed: "true"\n'
        f'      forgebox.deployment: "{deployment_name}"\n'
        f'      forgebox.template_id: "{template.id}"\n'
    )


def template_result_ports(template_id: str) -> list[dict[str, str]]:
    template = get_template(template_id)
    if template is None:
        raise ValueError("Unknown app template.")

    return [{"name": port.name, "url": port.url} for port in template.default_ports]
