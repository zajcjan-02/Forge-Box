import re

APP_TEMPLATE_DEPLOYMENT_NAME_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{1,61}[a-z0-9]$")


def validate_template_deployment_name(name: str) -> None:
    if not isinstance(name, str):
        raise ValueError("deployment_name must be a string.")

    candidate = name.strip()
    if not candidate:
        raise ValueError("deployment_name is required.")

    if not APP_TEMPLATE_DEPLOYMENT_NAME_PATTERN.fullmatch(candidate):
        raise ValueError(
            "deployment_name must match ^[a-z0-9][a-z0-9-]{1,61}[a-z0-9]$."
        )
