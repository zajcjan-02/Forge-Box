from forgebox_agent.templates import (
    get_template,
    render_compose_for_template,
    validate_template_deployment_name,
)


def test_known_and_unknown_templates_are_resolved_safely() -> None:
    template = get_template("whoami")

    assert template is not None
    assert template.id == "whoami"
    assert get_template("missing-template") is None


def test_rendered_whoami_compose_uses_trusted_image_and_ports() -> None:
    compose_text = render_compose_for_template("whoami", "whoami-demo")

    assert "traefik/whoami:v1.10" in compose_text
    assert '"18081:80"' in compose_text
    assert "forgebox.template_id" in compose_text
    assert "whoami-demo" in compose_text
    assert "nginx:latest" not in compose_text


def test_parameterized_template_render_uses_trusted_env_file_and_ports() -> None:
    compose_text = render_compose_for_template(
        "whoami-parameterized",
        "whoami-parameterized-demo",
        parameters={"site_name": "ForgeBox Demo"},
        secrets={"admin_password": "stored-secret-value"},
        env_file_name=".env",
    )

    assert "traefik/whoami:v1.10" in compose_text
    assert '"18091:80"' in compose_text
    assert "env_file" in compose_text
    assert "nginx:latest" not in compose_text


def test_invalid_and_traversal_deployment_names_are_rejected() -> None:
    for value in ["../bad", "Bad_Name", "bad name"]:
        try:
            validate_template_deployment_name(value)
        except ValueError:
            continue
        raise AssertionError(f"Expected deployment name {value!r} to be rejected.")
