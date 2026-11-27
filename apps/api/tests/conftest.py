import os
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from app.core.authz import ROLE_ADMIN
from app.core.config import get_settings
from app.db.session import get_engine, get_session_factory
from app.main import app
from app.services.auth import create_access_token, create_user

TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://forgebox:forgebox@localhost:5432/forgebox",
)


def _cleanup_database(session: Session) -> None:
    table_names = {
        "agent_join_tokens",
        "agents",
        "audit_events",
        "backup_events",
        "backup_policies",
        "backup_runs",
        "deployment_events",
        "deployments",
        "gateway_routes",
        "health_snapshots",
        "alert_rules",
        "incidents",
        "incident_events",
        "job_logs",
        "jobs",
        "node_host_info",
        "node_metric_snapshots",
        "nodes",
        "restore_events",
        "restore_runs",
        "secrets",
        "users",
    }
    existing_tables = set(inspect(session.bind).get_table_names())
    tables_to_truncate = sorted(table_names & existing_tables)

    if not tables_to_truncate:
        return

    joined_tables = ", ".join(tables_to_truncate)
    session.execute(text(f"TRUNCATE TABLE {joined_tables} RESTART IDENTITY CASCADE"))
    session.commit()


@pytest.fixture
def configured_database(monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    monkeypatch.setenv("DATABASE_URL", TEST_DATABASE_URL)
    monkeypatch.setenv("FORGEBOX_AUTH_SECRET_KEY", "test-auth-secret")
    monkeypatch.setenv("FORGEBOX_SECRET_KEY", "hkonNxr8KU-IRdxQh1sU1HDGcFgH6EvS8zxd7HzUvIA=")
    monkeypatch.setenv("FORGEBOX_AUTH_TOKEN_EXPIRE_MINUTES", "720")
    monkeypatch.delenv("FORGEBOX_ENABLE_DEV_JOIN_TOKEN", raising=False)
    monkeypatch.delenv("FORGEBOX_DEV_JOIN_TOKEN", raising=False)
    monkeypatch.delenv("FORGEBOX_BOOTSTRAP_ADMIN_EMAIL", raising=False)
    monkeypatch.delenv("FORGEBOX_BOOTSTRAP_ADMIN_PASSWORD", raising=False)
    monkeypatch.delenv("FORGEBOX_BOOTSTRAP_ADMIN_NAME", raising=False)
    get_settings.cache_clear()
    get_engine.cache_clear()
    get_session_factory.cache_clear()
    yield TEST_DATABASE_URL
    get_settings.cache_clear()
    get_engine.cache_clear()
    get_session_factory.cache_clear()


@pytest.fixture
def db_session(configured_database: str) -> Iterator[Session]:
    session_factory = get_session_factory()

    with session_factory() as session:
        _cleanup_database(session)
        yield session
        _cleanup_database(session)


def _default_admin_authorization_header(db_session: Session) -> str:
    user = create_user(
        db_session,
        email="test-admin@example.com",
        name="Test Admin",
        password="VerySecurePassword123",
        role=ROLE_ADMIN,
    )
    access_token, _ = create_access_token(user, get_settings())
    return f"Bearer {access_token}"


@pytest.fixture
def client(configured_database: str, db_session: Session) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        test_client.headers["Authorization"] = _default_admin_authorization_header(db_session)
        yield test_client
