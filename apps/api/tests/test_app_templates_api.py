from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.agent import Agent
from app.models.node import Node
from app.services.secret_constants import SECRET_SCOPE_GLOBAL
from app.services.secrets import create_secret
from app.services.token_utils import hash_token


def _create_agent(
    db_session: Session,
    *,
    name: str = "simulated-agent",
    status: str = "online",
) -> tuple[Agent, str]:
    now = datetime(2026, 5, 23, 10, 0, tzinfo=UTC)
    node = Node(
        name=f"{name}-{uuid4()}",
        hostname=name,
        role="worker",
        status=status,
        runtime="unknown",
        is_local=False,
        os_name="Linux",
        os_version="6.x",
        architecture="x86_64",
        last_seen_at=now,
    )
    db_session.add(node)
    db_session.flush()

    raw_token = f"fb_agent_{uuid4().hex}"
    agent = Agent(
        node_id=node.id,
        name=name,
        version="0.1.0",
        status=status,
        token_hash=hash_token(raw_token),
        last_seen_at=now,
        registered_at=now,
    )
    db_session.add(agent)
    db_session.commit()
    db_session.refresh(agent)
    return agent, raw_token


def test_list_app_templates_returns_builtin_templates_without_compose_yaml(client: TestClient) -> None:
    response = client.get("/api/v1/app-templates")

    assert response.status_code == 200
    assert response.json() == [
        {
            "id": "whoami",
            "name": "Whoami",
            "version": "1.0.0",
            "description": "Small HTTP service for testing deployments.",
            "runtime": "docker_compose",
            "category": "testing",
            "is_builtin": True,
            "is_deployable": True,
        },
        {
            "id": "whoami-parameterized",
            "name": "Whoami Parameterized",
            "version": "1.0.0",
            "description": "Whoami with validated parameters and injected secret-backed environment values.",
            "runtime": "docker_compose",
            "category": "testing",
            "is_builtin": True,
            "is_deployable": True,
        },
    ]
    assert "compose" in response.json()[0]["runtime"]
    assert "compose_yaml" not in response.text


def test_get_known_and_unknown_app_template_detail(client: TestClient) -> None:
    detail_response = client.get("/api/v1/app-templates/whoami")
    missing_response = client.get("/api/v1/app-templates/missing-template")

    assert detail_response.status_code == 200
    assert detail_response.json()["id"] == "whoami"
    assert detail_response.json()["requires"] == {
        "docker": True,
        "compose": True,
        "minimum_memory_mb": 64,
    }
    assert detail_response.json()["default_ports"] == [
        {
            "name": "http",
            "container_port": 80,
            "host_port": 18081,
            "protocol": "tcp",
        }
    ]
    assert detail_response.json()["secrets"] == []
    assert "compose_yaml" not in detail_response.text
    assert missing_response.status_code == 404


def test_app_template_deploy_endpoint_creates_deployment_and_job(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, _ = _create_agent(db_session)

    response = client.post(
        "/api/v1/app-templates/whoami/deploy",
        json={
            "agent_id": str(agent.id),
            "deployment_name": "whoami-demo",
        },
    )

    assert response.status_code == 201
    assert response.json()["deployment"]["name"] == "whoami-demo"
    assert response.json()["deployment"]["status"] == "pending"
    assert response.json()["deployment"]["runtime"] == "docker_compose"
    assert response.json()["deployment"]["metadata"] == {
        "template_id": "whoami",
        "template_name": "Whoami",
        "template_version": "1.0.0",
        "default_ports": [
            {
                "name": "http",
                "container_port": 80,
                "host_port": 18081,
                "protocol": "tcp",
            }
        ],
    }
    assert response.json()["job"]["type"] == "runtime.compose.deploy_template"
    assert response.json()["job"]["status"] == "queued"
    assert response.json()["job"]["payload"] == {
        "template_id": "whoami",
        "deployment_name": "whoami-demo",
        "deployment_id": response.json()["deployment"]["id"],
    }
    assert "compose_yaml" not in response.text
    assert "image" not in response.text


def test_app_template_deploy_endpoint_propagates_request_correlation_id(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, token = _create_agent(db_session)

    create_response = client.post(
        "/api/v1/app-templates/whoami/deploy",
        headers={"X-Correlation-ID": "template-correlation-123"},
        json={
            "agent_id": str(agent.id),
            "deployment_name": "whoami-correlation-demo",
        },
    )
    poll_response = client.post(
        "/api/v1/agents/jobs/poll",
        json={"agent_id": str(agent.id), "agent_token": token},
    )

    assert create_response.status_code == 201
    assert create_response.json()["job"]["correlation_id"] == "template-correlation-123"
    assert poll_response.status_code == 200
    assert poll_response.json()["job"]["id"] == create_response.json()["job"]["id"]
    assert poll_response.json()["job"]["correlation_id"] == "template-correlation-123"


def test_parameterized_template_deploy_endpoint_creates_safe_job_and_redacts_internal_bindings(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, _ = _create_agent(db_session)
    secret = create_secret(
        db_session,
        name="whoami-admin-password",
        description="Whoami admin password",
        value="stored-secret-value",
        scope=SECRET_SCOPE_GLOBAL,
        created_by_user_id=None,
    )

    response = client.post(
        "/api/v1/app-templates/whoami-parameterized/deploy",
        json={
            "agent_id": str(agent.id),
            "deployment_name": "whoami-parameterized-demo",
            "parameters": {"site_name": "ForgeBox Demo"},
            "secrets": {
                "admin_password": {"secret_id": str(secret.id)},
            },
        },
    )

    assert response.status_code == 201
    assert response.json()["deployment"]["metadata"] == {
        "template_id": "whoami-parameterized",
        "template_name": "Whoami Parameterized",
        "template_version": "1.0.0",
        "default_ports": [
            {
                "name": "http",
                "container_port": 80,
                "host_port": 18091,
                "protocol": "tcp",
            }
        ],
    }
    assert response.json()["job"]["payload"] == {
        "template_id": "whoami-parameterized",
        "deployment_name": "whoami-parameterized-demo",
        "deployment_id": response.json()["deployment"]["id"],
    }
    assert str(secret.id) not in response.text
    assert "stored-secret-value" not in response.text


def test_parameterized_template_deploy_endpoint_rejects_unknown_parameters_and_missing_required_secrets(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, _ = _create_agent(db_session)

    unknown_parameter_response = client.post(
        "/api/v1/app-templates/whoami-parameterized/deploy",
        json={
            "agent_id": str(agent.id),
            "deployment_name": "whoami-demo",
            "parameters": {"unknown_parameter": "bad"},
            "secrets": {},
        },
    )
    invalid_type_response = client.post(
        "/api/v1/app-templates/whoami-parameterized/deploy",
        json={
            "agent_id": str(agent.id),
            "deployment_name": "whoami-demo-2",
            "parameters": {"site_name": 42},
            "secrets": {},
        },
    )
    missing_secret_response = client.post(
        "/api/v1/app-templates/whoami-parameterized/deploy",
        json={
            "agent_id": str(agent.id),
            "deployment_name": "whoami-demo-3",
            "parameters": {"site_name": "ForgeBox Demo"},
            "secrets": {},
        },
    )

    assert unknown_parameter_response.status_code == 400
    assert "unknown_parameter" in unknown_parameter_response.text
    assert invalid_type_response.status_code == 400
    assert "site_name" in invalid_type_response.text
    assert missing_secret_response.status_code == 400
    assert "admin_password" in missing_secret_response.text


@pytest.mark.parametrize("deployment_name", ["Whoami", "../bad", "bad_name", "bad name", "bad;rm-rf"])
def test_app_template_deploy_endpoint_rejects_unsafe_deployment_names(
    client: TestClient,
    db_session: Session,
    deployment_name: str,
) -> None:
    agent, _ = _create_agent(db_session)

    response = client.post(
        "/api/v1/app-templates/whoami/deploy",
        json={
            "agent_id": str(agent.id),
            "deployment_name": deployment_name,
        },
    )

    assert response.status_code == 400


def test_app_template_deploy_endpoint_validates_template_and_agent(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, _ = _create_agent(db_session)

    missing_template = client.post(
        "/api/v1/app-templates/unknown-template/deploy",
        json={"agent_id": str(agent.id), "deployment_name": "whoami-demo"},
    )
    missing_agent = client.post(
        "/api/v1/app-templates/whoami/deploy",
        json={"agent_id": str(uuid4()), "deployment_name": "whoami-demo"},
    )

    assert missing_template.status_code == 404
    assert missing_agent.status_code == 404


def test_app_template_deploy_endpoint_rejects_duplicate_active_deployment_name(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, _ = _create_agent(db_session)

    first = client.post(
        "/api/v1/app-templates/whoami/deploy",
        json={"agent_id": str(agent.id), "deployment_name": "whoami-demo"},
    )
    second = client.post(
        "/api/v1/app-templates/whoami/deploy",
        json={"agent_id": str(agent.id), "deployment_name": "whoami-demo"},
    )

    assert first.status_code == 201
    assert second.status_code == 409


@pytest.mark.parametrize(
    "extra_payload",
    [
        {"compose_yaml": "services: {}"},
        {"image": "nginx:latest"},
        {"ports": ["80:80"]},
        {"volumes": ["/:/host"]},
        {"env": {"A": "B"}},
    ],
)
def test_app_template_deploy_endpoint_rejects_runtime_override_fields(
    client: TestClient,
    db_session: Session,
    extra_payload: dict[str, object],
) -> None:
    agent, _ = _create_agent(db_session)

    response = client.post(
        "/api/v1/app-templates/whoami/deploy",
        json={
            "agent_id": str(agent.id),
            "deployment_name": "whoami-demo",
            **extra_payload,
        },
    )

    assert response.status_code == 400
    assert "token_hash" not in response.text
