from app.schemas.app_template import (
    AppTemplateListItemRead,
    AppTemplatePortRead,
    AppTemplateRead,
    AppTemplateRequirementsRead,
)

WHOAMI_TEMPLATE = AppTemplateRead(
    id="whoami",
    name="Whoami",
    version="1.0.0",
    description="Small HTTP service for testing deployments.",
    runtime="docker_compose",
    category="testing",
    is_builtin=True,
    is_deployable=True,
    requires=AppTemplateRequirementsRead(
        docker=True,
        compose=True,
        minimum_memory_mb=64,
    ),
    default_ports=[
        AppTemplatePortRead(
            name="http",
            container_port=80,
            host_port=18081,
            protocol="tcp",
        )
    ],
)

APP_TEMPLATES: dict[str, AppTemplateRead] = {
    WHOAMI_TEMPLATE.id: WHOAMI_TEMPLATE,
}


def list_app_templates() -> list[AppTemplateListItemRead]:
    return [
        AppTemplateListItemRead(
            id=template.id,
            name=template.name,
            version=template.version,
            description=template.description,
            runtime=template.runtime,
            category=template.category,
            is_builtin=template.is_builtin,
            is_deployable=template.is_deployable,
        )
        for template in APP_TEMPLATES.values()
    ]


def get_app_template(template_id: str) -> AppTemplateRead | None:
    template = APP_TEMPLATES.get(template_id)
    if template is None:
        return None
    return AppTemplateRead.model_validate(template.model_dump(mode="json"))
