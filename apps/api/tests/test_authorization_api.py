from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID, uuid4

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.authorization import require_permission
from app.core.authz import PERMISSION_USERS_MANAGE, ROLE_ADMIN, ROLE_OPERATOR, ROLE_VIEWER
from app.core.config import get_settings
from app.main import app
from app.models.agent import Agent
from app.models.node import Node
from app.models.user import User
from app.services.auth import (
    INACTIVE_USER_TOKEN_MESSAGE,
    INVALID_AUTHENTICATION_MESSAGE,
    create_access_token,
    create_user,
)
from app.services.backups import create_backup_policy, create_manual_backup_run
from app.services.deployments import create_pending_smoke_deployment
from app.services.jobs import complete_job, mark_job_started, poll_next_job_for_agent
from app.services.token_utils import hash_token


def _auth_headers(
    db_session: Session,
    *,
    role: str,
    name: str | None = None,
    password: str = "VerySecurePassword123",
) -> dict[str, str]:
    user = create_user(
        db_session,
        email=f"{role}-{uuid4().hex[:8]}@example.com",
        name=name or f"{role.title()} User",
        password=password,
        role=role,
    )
    access_token, _ = create_access_token(user, get_settings())
    return {"Authorization": f"Bearer {access_token}"}


def _create_agent(
    db_session: Session,
    *,
    name: str = "auth-agent",
    status: str = "online",
) -> tuple[Agent, str]:
    now = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
    node = Node(
        name=f"{name}-{uuid4().hex[:6]}",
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


def _dispatch_job_by_id(db_session: Session, *, agent: Agent, agent_token: str, job_id: UUID) -> None:
    for _ in range(10):
        dispatched = poll_next_job_for_agent(db_session, agent_id=agent.id, agent_token=agent_token)
        assert dispatched is not None
        if dispatched.id == job_id:
            return
    raise AssertionError(f"Job {job_id} was not dispatched for agent {agent.id}.")


def _create_restoreable_backup_run(db_session: Session) -> tuple[Agent, str, str]:
    agent, agent_token = _create_agent(db_session, name="restore-auth-agent")
    deployment = create_pending_smoke_deployment(db_session, agent.id)
    policy = create_backup_policy(
        db_session,
        deployment_id=deployment.id,
        name=f"restore-source-{uuid4().hex[:8]}",
        target_type="local_agent_filesystem",
        scopes=["deployment_metadata", "deployment_compose_directory"],
    )
    backup_run, backup_job = create_manual_backup_run(db_session, policy_id=policy.id)
    _dispatch_job_by_id(db_session, agent=agent, agent_token=agent_token, job_id=backup_job.id)
    mark_job_started(db_session, agent_id=agent.id, agent_token=agent_token, job_id=backup_job.id)
    complete_job(
        db_session,
        agent_id=agent.id,
        agent_token=agent_token,
        job_id=backup_job.id,
        result={
            "message": "Backup archive created.",
            "artifact_name": "restore-source.tar.gz",
            "artifact_path": f"/var/lib/forgebox-agent/backups/{deployment.name}/{backup_run.id}/restore-source.tar.gz",
            "size_bytes": 4096,
            "checksum_sha256": "a" * 64,
        },
    )
    return agent, agent_token, str(backup_run.id)


def _job_create_request(db_session: Session) -> tuple[str, dict[str, object] | None]:
    agent, _ = _create_agent(db_session, name="jobs-auth-agent")
    return (
        "/api/v1/jobs",
        {
            "agent_id": str(agent.id),
            "type": "agent.ping",
            "payload": {},
        },
    )


def _deployment_refresh_request(db_session: Session) -> tuple[str, dict[str, object] | None]:
    agent, _ = _create_agent(db_session, name="deployments-auth-agent")
    deployment = create_pending_smoke_deployment(db_session, agent.id)
    return (f"/api/v1/deployments/{deployment.id}/refresh", None)


def _backup_policy_request(db_session: Session) -> tuple[str, dict[str, object] | None]:
    agent, _ = _create_agent(db_session, name="backups-auth-agent")
    deployment = create_pending_smoke_deployment(db_session, agent.id)
    return (
        "/api/v1/backup-policies",
        {
            "deployment_id": str(deployment.id),
            "name": f"backup-policy-{uuid4().hex[:8]}",
            "target_type": "local_agent_filesystem",
            "scopes": ["deployment_metadata", "deployment_compose_directory"],
        },
    )


def _restore_run_request(db_session: Session) -> tuple[str, dict[str, object] | None]:
    agent, _, backup_run_id = _create_restoreable_backup_run(db_session)
    return (
        f"/api/v1/backup-runs/{backup_run_id}/restore-as-new",
        {
            "target_agent_id": str(agent.id),
            "new_deployment_name": f"restored-{uuid4().hex[:8]}",
        },
    )


def _secret_create_request(db_session: Session) -> tuple[str, dict[str, object] | None]:
    del db_session
    return (
        "/api/v1/secrets",
        {
            "name": f"auth-secret-{uuid4().hex[:8]}",
            "description": "Authorization contract secret",
            "value": "authorization-secret-value",
            "scope": "global",
        },
    )


MANAGE_ROUTE_BUILDERS = (
    _job_create_request,
    _deployment_refresh_request,
    _backup_policy_request,
    _restore_run_request,
    _secret_create_request,
)


def _permission_test_app() -> FastAPI:
    permission_app = FastAPI()

    @permission_app.get("/users/manage")
    def users_manage_endpoint(
        current_user: Annotated[User, Depends(require_permission(PERMISSION_USERS_MANAGE))],
    ) -> dict[str, str]:
        return {"email": current_user.email, "role": current_user.role}

    return permission_app


def test_missing_token_returns_401(configured_database: str) -> None:
    del configured_database

    with TestClient(app) as client:
        response = client.get("/api/v1/system/info")

    assert response.status_code == 401
    assert response.json() == {"detail": INVALID_AUTHENTICATION_MESSAGE}
    assert response.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize(
    "authorization_header",
    [
        "",
        "Bearer",
        "Bearer ",
        "Token nope",
        "Basic abc123",
    ],
)
def test_malformed_authorization_header_returns_consistent_401(
    configured_database: str,
    authorization_header: str,
) -> None:
    del configured_database

    with TestClient(app) as client:
        response = client.get("/api/v1/system/info", headers={"Authorization": authorization_header})

    assert response.status_code == 401
    assert response.json() == {"detail": INVALID_AUTHENTICATION_MESSAGE}
    assert response.headers["www-authenticate"] == "Bearer"


def test_authenticated_viewer_can_access_read_endpoint(
    configured_database: str,
    db_session: Session,
) -> None:
    del configured_database
    headers = _auth_headers(db_session, role=ROLE_VIEWER)

    with TestClient(app) as client:
        response = client.get("/api/v1/system/info", headers=headers)

    assert response.status_code == 200
    assert response.json()["name"] == "ForgeBox API"


@pytest.mark.parametrize(
    "build_request",
    MANAGE_ROUTE_BUILDERS,
    ids=["jobs", "deployments", "backups", "restores", "secrets"],
)
def test_viewer_cannot_manage_protected_endpoints(
    configured_database: str,
    db_session: Session,
    build_request,
) -> None:
    del configured_database
    headers = _auth_headers(db_session, role=ROLE_VIEWER)
    path, payload = build_request(db_session)

    with TestClient(app) as client:
        response = client.post(path, headers=headers, json=payload)

    assert response.status_code == 403
    assert response.json() == {"detail": "Insufficient permissions."}


@pytest.mark.parametrize(
    "build_request",
    MANAGE_ROUTE_BUILDERS,
    ids=["jobs", "deployments", "backups", "restores", "secrets"],
)
def test_operator_can_manage_jobs_deployments_backups_and_restores(
    configured_database: str,
    db_session: Session,
    build_request,
) -> None:
    del configured_database
    headers = _auth_headers(db_session, role=ROLE_OPERATOR)
    path, payload = build_request(db_session)

    with TestClient(app) as client:
        response = client.post(path, headers=headers, json=payload)

    assert response.status_code == 201


@pytest.mark.parametrize(
    "build_request",
    MANAGE_ROUTE_BUILDERS,
    ids=["jobs", "deployments", "backups", "restores", "secrets"],
)
def test_admin_can_access_protected_manage_endpoints(
    configured_database: str,
    db_session: Session,
    build_request,
) -> None:
    del configured_database
    headers = _auth_headers(db_session, role=ROLE_ADMIN)
    path, payload = build_request(db_session)

    with TestClient(app) as client:
        response = client.post(path, headers=headers, json=payload)

    assert response.status_code == 201


def test_operator_cannot_manage_users_permission(
    configured_database: str,
    db_session: Session,
) -> None:
    del configured_database
    headers = _auth_headers(db_session, role=ROLE_OPERATOR)

    with TestClient(_permission_test_app()) as client:
        response = client.get("/users/manage", headers=headers)

    assert response.status_code == 403
    assert response.json() == {"detail": "Insufficient permissions."}


def test_admin_can_manage_users_permission(
    configured_database: str,
    db_session: Session,
) -> None:
    del configured_database
    headers = _auth_headers(db_session, role=ROLE_ADMIN)

    with TestClient(_permission_test_app()) as client:
        response = client.get("/users/manage", headers=headers)

    assert response.status_code == 200
    assert response.json()["role"] == ROLE_ADMIN


def test_public_health_and_status_endpoints_remain_public(configured_database: str) -> None:
    del configured_database

    with TestClient(app) as client:
        live_response = client.get("/health/live")
        versioned_live_response = client.get("/api/v1/health/live")
        status_response = client.get("/api/v1/auth/status")

    assert live_response.status_code == 200
    assert versioned_live_response.status_code == 200
    assert status_response.status_code == 200


def test_login_endpoint_remains_public(
    configured_database: str,
    db_session: Session,
) -> None:
    del configured_database
    create_user(
        db_session,
        email="public-login@example.com",
        name="Public Login",
        password="VerySecurePassword123",
        role=ROLE_ADMIN,
    )

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/auth/login",
            json={"email": "public-login@example.com", "password": "VerySecurePassword123"},
        )

    assert response.status_code == 200
    assert response.json()["token_type"] == "bearer"


def test_agent_heartbeat_still_works_without_human_jwt(
    configured_database: str,
    db_session: Session,
) -> None:
    del configured_database
    agent, agent_token = _create_agent(db_session, name="heartbeat-auth-agent")

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/agents/heartbeat",
            json={
                "agent_id": str(agent.id),
                "agent_token": agent_token,
                "status": "online",
            },
        )

    assert response.status_code == 200
    assert response.json()["agent_id"] == str(agent.id)


def test_agent_job_polling_still_works_without_human_jwt(
    configured_database: str,
    db_session: Session,
) -> None:
    del configured_database
    agent, agent_token = _create_agent(db_session, name="poll-auth-agent")

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/agents/jobs/poll",
            json={
                "agent_id": str(agent.id),
                "agent_token": agent_token,
            },
        )

    assert response.status_code == 200
    assert response.json() == {"job": None}


def test_human_jwt_cannot_bypass_invalid_agent_token(
    configured_database: str,
    db_session: Session,
) -> None:
    del configured_database
    agent, _ = _create_agent(db_session, name="invalid-agent-token")
    headers = _auth_headers(db_session, role=ROLE_ADMIN)

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/agents/jobs/poll",
            headers=headers,
            json={
                "agent_id": str(agent.id),
                "agent_token": "fb_agent_wrong",
            },
        )

    assert response.status_code in {401, 403}


def test_agent_token_cannot_be_used_as_human_bearer_jwt(
    configured_database: str,
    db_session: Session,
) -> None:
    del configured_database
    _, agent_token = _create_agent(db_session, name="agent-token-as-jwt")

    with TestClient(app) as client:
        response = client.get("/api/v1/system/info", headers={"Authorization": f"Bearer {agent_token}"})

    assert response.status_code == 401
    assert response.json() == {"detail": INVALID_AUTHENTICATION_MESSAGE}
    assert "fb_agent_" not in response.text


def test_inactive_user_is_rejected_by_auth_dependency(
    configured_database: str,
    db_session: Session,
) -> None:
    del configured_database
    user = create_user(
        db_session,
        email="inactive-auth@example.com",
        name="Inactive Auth User",
        password="VerySecurePassword123",
        role=ROLE_ADMIN,
    )
    access_token, _ = create_access_token(user, get_settings())
    user.is_active = False
    db_session.commit()

    with TestClient(app) as client:
        response = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access_token}"})

    assert response.status_code == 401
    assert response.json() == {"detail": INVALID_AUTHENTICATION_MESSAGE}


def test_same_token_reflects_role_change_on_next_request(
    configured_database: str,
    db_session: Session,
) -> None:
    del configured_database
    user = create_user(
        db_session,
        email="role-change@example.com",
        name="Role Change User",
        password="VerySecurePassword123",
        role=ROLE_OPERATOR,
    )
    access_token, _ = create_access_token(user, get_settings())
    headers = {"Authorization": f"Bearer {access_token}"}
    agent, _ = _create_agent(db_session, name="role-change-agent")

    with TestClient(app) as client:
        first_response = client.post(
            "/api/v1/jobs",
            headers=headers,
            json={
                "agent_id": str(agent.id),
                "type": "agent.ping",
                "payload": {},
            },
        )

        user.role = ROLE_VIEWER
        db_session.commit()
        second_response = client.post(
            "/api/v1/jobs",
            headers=headers,
            json={
                "agent_id": str(agent.id),
                "type": "agent.ping",
                "payload": {},
            },
        )

    assert first_response.status_code == 201
    assert second_response.status_code == 403
    assert second_response.json() == {"detail": "Insufficient permissions."}


def test_access_token_creation_rejects_inactive_user(db_session: Session) -> None:
    user = create_user(
        db_session,
        email="inactive-token@example.com",
        name="Inactive Token User",
        password="VerySecurePassword123",
        role=ROLE_ADMIN,
        is_active=False,
    )

    with pytest.raises(ValueError, match=INACTIVE_USER_TOKEN_MESSAGE):
        create_access_token(user, get_settings())
