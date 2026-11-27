from __future__ import annotations

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_engine, get_session_factory
from app.main import create_app
from app.models.user import User
from app.services.auth import create_bootstrap_admin_if_needed, create_user, count_users, verify_password

AUTH_SECRET = "stage13b-test-secret"
TEST_DATABASE_URL = "postgresql+psycopg://forgebox:forgebox@localhost:5432/forgebox"


def _create_test_client(
    monkeypatch: pytest.MonkeyPatch,
    *,
    auth_secret: str | None = AUTH_SECRET,
    bootstrap_email: str | None = None,
    bootstrap_password: str | None = None,
    bootstrap_name: str | None = None,
) -> TestClient:
    monkeypatch.setenv("DATABASE_URL", TEST_DATABASE_URL)
    monkeypatch.setenv("FORGEBOX_SECRET_KEY", "hkonNxr8KU-IRdxQh1sU1HDGcFgH6EvS8zxd7HzUvIA=")
    if auth_secret is None:
        monkeypatch.delenv("FORGEBOX_AUTH_SECRET_KEY", raising=False)
    else:
        monkeypatch.setenv("FORGEBOX_AUTH_SECRET_KEY", auth_secret)
    monkeypatch.setenv("FORGEBOX_AUTH_TOKEN_EXPIRE_MINUTES", "720")

    if bootstrap_email is None:
        monkeypatch.delenv("FORGEBOX_BOOTSTRAP_ADMIN_EMAIL", raising=False)
    else:
        monkeypatch.setenv("FORGEBOX_BOOTSTRAP_ADMIN_EMAIL", bootstrap_email)
    if bootstrap_password is None:
        monkeypatch.delenv("FORGEBOX_BOOTSTRAP_ADMIN_PASSWORD", raising=False)
    else:
        monkeypatch.setenv("FORGEBOX_BOOTSTRAP_ADMIN_PASSWORD", bootstrap_password)
    if bootstrap_name is None:
        monkeypatch.delenv("FORGEBOX_BOOTSTRAP_ADMIN_NAME", raising=False)
    else:
        monkeypatch.setenv("FORGEBOX_BOOTSTRAP_ADMIN_NAME", bootstrap_name)

    get_settings.cache_clear()
    get_engine.cache_clear()
    get_session_factory.cache_clear()
    return TestClient(create_app())


def _get_user_by_email(db_session: Session, email: str) -> User | None:
    return db_session.scalar(select(User).where(User.email == email.strip().lower()))


def _create_login_user(
    db_session: Session,
    *,
    email: str = "admin@example.com",
    password: str = "VerySecurePassword123",
    name: str = "Admin User",
    role: str = "admin",
    is_active: bool = True,
) -> User:
    return create_user(
        db_session,
        email=email,
        name=name,
        password=password,
        role=role,
        is_active=is_active,
    )


def test_bootstrap_admin_created_when_no_users_exist(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with _create_test_client(
        monkeypatch,
        bootstrap_email="Admin@Example.com",
        bootstrap_password="BootstrapPassword123",
        bootstrap_name="Bootstrap Admin",
    ):
        pass

    user = _get_user_by_email(db_session, "admin@example.com")
    assert user is not None
    assert user.role == "admin"
    assert user.is_active is True
    assert user.password_hash != "BootstrapPassword123"
    assert "BootstrapPassword123" not in user.password_hash
    assert verify_password("BootstrapPassword123", user.password_hash) is True


def test_bootstrap_admin_not_duplicated_on_restart(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client_factory = dict(
        bootstrap_email="Admin@Example.com",
        bootstrap_password="BootstrapPassword123",
        bootstrap_name="Bootstrap Admin",
    )

    with _create_test_client(monkeypatch, **client_factory):
        pass
    get_settings.cache_clear()
    with _create_test_client(monkeypatch, **client_factory):
        pass

    users = list(db_session.scalars(select(User)).all())
    assert len(users) == 1
    assert users[0].email == "admin@example.com"


def test_bootstrap_admin_rejects_weak_password_without_creating_user(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", TEST_DATABASE_URL)
    monkeypatch.setenv("FORGEBOX_SECRET_KEY", "hkonNxr8KU-IRdxQh1sU1HDGcFgH6EvS8zxd7HzUvIA=")
    monkeypatch.setenv("FORGEBOX_AUTH_SECRET_KEY", AUTH_SECRET)
    monkeypatch.setenv("FORGEBOX_AUTH_TOKEN_EXPIRE_MINUTES", "720")
    monkeypatch.setenv("FORGEBOX_BOOTSTRAP_ADMIN_EMAIL", "admin@example.com")
    monkeypatch.setenv("FORGEBOX_BOOTSTRAP_ADMIN_PASSWORD", "short")
    monkeypatch.setenv("FORGEBOX_BOOTSTRAP_ADMIN_NAME", "Bootstrap Admin")
    get_settings.cache_clear()

    with pytest.raises(ValueError, match="Password must be at least"):
        create_bootstrap_admin_if_needed(db_session, get_settings())

    assert count_users(db_session) == 0


def test_login_succeeds_with_valid_credentials(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _create_login_user(db_session, email="Admin@Example.com")

    with _create_test_client(monkeypatch) as client:
        response = client.post(
            "/api/v1/auth/login",
            json={"email": "ADMIN@example.com", "password": "VerySecurePassword123"},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert isinstance(body["access_token"], str)
    assert "password_hash" not in body
    assert body["user"] == {
        "id": body["user"]["id"],
        "email": "admin@example.com",
        "name": "Admin User",
        "role": "admin",
    }


def test_login_fails_with_wrong_password(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _create_login_user(db_session)

    with _create_test_client(monkeypatch) as client:
        response = client.post(
            "/api/v1/auth/login",
            json={"email": "admin@example.com", "password": "WrongPassword123"},
        )

    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid credentials."}


def test_login_fails_with_unknown_email(monkeypatch: pytest.MonkeyPatch) -> None:
    with _create_test_client(monkeypatch) as client:
        response = client.post(
            "/api/v1/auth/login",
            json={"email": "missing@example.com", "password": "VerySecurePassword123"},
        )

    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid credentials."}


def test_inactive_user_cannot_log_in(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _create_login_user(db_session, is_active=False)

    with _create_test_client(monkeypatch) as client:
        response = client.post(
            "/api/v1/auth/login",
            json={"email": "admin@example.com", "password": "VerySecurePassword123"},
        )

    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid credentials."}


def test_login_token_contains_expected_safe_claims(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user = _create_login_user(db_session)

    with _create_test_client(monkeypatch) as client:
        response = client.post(
            "/api/v1/auth/login",
            json={"email": "admin@example.com", "password": "VerySecurePassword123"},
        )

    token = response.json()["access_token"]
    payload = jwt.decode(token, AUTH_SECRET, algorithms=["HS256"])

    assert payload["sub"] == str(user.id)
    assert payload["email"] == "admin@example.com"
    assert payload["role"] == "admin"
    assert "iat" in payload
    assert "exp" in payload
    assert "password_hash" not in payload


def test_auth_me_returns_current_user_with_valid_token(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _create_login_user(db_session)

    with _create_test_client(monkeypatch) as client:
        login_response = client.post(
            "/api/v1/auth/login",
            json={"email": "admin@example.com", "password": "VerySecurePassword123"},
        )
        token = login_response.json()["access_token"]
        response = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 200
    assert response.json()["email"] == "admin@example.com"
    assert "password_hash" not in response.json()


def test_auth_me_rejects_missing_token(monkeypatch: pytest.MonkeyPatch) -> None:
    with _create_test_client(monkeypatch) as client:
        response = client.get("/api/v1/auth/me")

    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid authentication credentials."}


def test_auth_me_rejects_invalid_token(monkeypatch: pytest.MonkeyPatch) -> None:
    with _create_test_client(monkeypatch) as client:
        response = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer invalid-token"})

    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid authentication credentials."}


def test_logout_returns_ok_for_valid_token(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _create_login_user(db_session)

    with _create_test_client(monkeypatch) as client:
        login_response = client.post(
            "/api/v1/auth/login",
            json={"email": "admin@example.com", "password": "VerySecurePassword123"},
        )
        token = login_response.json()["access_token"]
        response = client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_malformed_login_returns_400(monkeypatch: pytest.MonkeyPatch) -> None:
    with _create_test_client(monkeypatch) as client:
        response = client.post("/api/v1/auth/login", json={"email": "admin@example.com"})

    assert response.status_code == 400
    assert "detail" in response.json()


def test_auth_status_reports_setup_required_without_exposing_secrets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with _create_test_client(monkeypatch, auth_secret=None) as client:
        response = client.get("/api/v1/auth/status")

    assert response.status_code == 200
    assert response.json() == {
        "auth_enabled": False,
        "has_users": False,
        "bootstrap_required": True,
    }
    assert AUTH_SECRET not in response.text
    assert "password" not in response.text.lower()


def test_agent_registration_does_not_require_human_jwt_yet(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _create_login_user(db_session)

    with _create_test_client(monkeypatch) as client:
        login_response = client.post(
            "/api/v1/auth/login",
            json={"email": "admin@example.com", "password": "VerySecurePassword123"},
        )
        auth_headers = {"Authorization": f"Bearer {login_response.json()['access_token']}"}
        join_token_response = client.post(
            "/api/v1/agent-join-tokens",
            json={"description": "agent auth regression", "expires_in_minutes": 60, "is_reusable": False},
            headers=auth_headers,
        )
        join_token = join_token_response.json()["token"]
        response = client.post(
            "/api/v1/agents/register",
            json={
                "join_token": join_token,
                "hostname": "stage13b-agent",
                "os_name": "Linux",
                "os_version": "6.x",
                "architecture": "x86_64",
                "agent_version": "0.1.0",
            },
        )

    assert login_response.status_code == 200
    assert join_token_response.status_code == 201
    assert response.status_code == 201
    assert "agent_token" in response.json()
