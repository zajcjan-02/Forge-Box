from datetime import UTC, datetime
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.agent import Agent
from app.models.node import Node
from app.models.secret import Secret
from app.services.app_templates import create_template_deployment_job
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


def test_agent_template_execution_context_returns_plaintext_only_to_assigned_agent(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, raw_token = _create_agent(db_session)
    secret = create_secret(
        db_session,
        name="whoami-admin-password",
        description="Whoami admin password",
        value="stored-secret-value",
        scope=SECRET_SCOPE_GLOBAL,
        created_by_user_id=None,
    )
    deployment, job = create_template_deployment_job(
        db_session,
        template_id="whoami-parameterized",
        agent_id=agent.id,
        deployment_name="whoami-parameterized-demo",
        parameters={"site_name": "ForgeBox Demo"},
        secrets={"admin_password": {"secret_id": str(secret.id)}},
    )

    response = client.post(
        f"/api/v1/agents/deployments/{deployment.id}/execution-context",
        json={
            "agent_id": str(agent.id),
            "agent_token": raw_token,
            "job_id": str(job.id),
        },
    )

    refreshed_secret = db_session.get(Secret, secret.id)

    assert response.status_code == 200
    assert response.json() == {
        "job_id": str(job.id),
        "deployment_id": str(deployment.id),
        "template_id": "whoami-parameterized",
        "deployment_name": "whoami-parameterized-demo",
        "runtime_deployment_id": "whoami-parameterized-demo",
        "parameters": {"site_name": "ForgeBox Demo"},
        "secrets": {"admin_password": "stored-secret-value"},
    }
    assert refreshed_secret is not None
    assert refreshed_secret.last_used_at is not None


def test_agent_template_execution_context_rejects_wrong_agent_and_bad_token(
    client: TestClient,
    db_session: Session,
) -> None:
    agent, raw_token = _create_agent(db_session, name="alpha-agent")
    other_agent, other_raw_token = _create_agent(db_session, name="beta-agent")
    secret = create_secret(
        db_session,
        name="whoami-admin-password",
        description="Whoami admin password",
        value="stored-secret-value",
        scope=SECRET_SCOPE_GLOBAL,
        created_by_user_id=None,
    )
    deployment, job = create_template_deployment_job(
        db_session,
        template_id="whoami-parameterized",
        agent_id=agent.id,
        deployment_name="whoami-parameterized-demo",
        parameters={"site_name": "ForgeBox Demo"},
        secrets={"admin_password": {"secret_id": str(secret.id)}},
    )

    wrong_agent_response = client.post(
        f"/api/v1/agents/deployments/{deployment.id}/execution-context",
        json={
            "agent_id": str(other_agent.id),
            "agent_token": other_raw_token,
            "job_id": str(job.id),
        },
    )
    bad_token_response = client.post(
        f"/api/v1/agents/deployments/{deployment.id}/execution-context",
        json={
            "agent_id": str(agent.id),
            "agent_token": "fb_agent_invalid",
            "job_id": str(job.id),
        },
    )

    assert wrong_agent_response.status_code == 403
    assert bad_token_response.status_code == 401
