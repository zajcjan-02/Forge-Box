import re

from forgebox_agent.templates.contracts import validate_template_parameters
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

TEMPLATES: dict[str, TemplateDefinition] = {
    WHOAMI_TEMPLATE.id: WHOAMI_TEMPLATE,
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
    return template


def render_compose_for_template(template_id: str, deployment_name: str) -> str:
    validate_template_deployment_name(deployment_name)
    template = get_template(template_id)
    if template is None:
        raise ValueError("Unknown app template.")

    port_lines = "\n".join(
        f'      - "{port.host_port}:{port.container_port}"'
        for port in template.default_ports
    )
    return (
        "services:\n"
        f"  {template.service_name}:\n"
        f"    image: {template.image}\n"
        "    restart: unless-stopped\n"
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
