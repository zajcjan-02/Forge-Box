import os

import pytest
from sqlalchemy import inspect, text

from app.core.config import get_settings
from app.db.session import (
    database_is_ready,
    get_database_url,
    get_engine,
    get_session_factory,
)

TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://forgebox:forgebox@localhost:5432/forgebox",
)


@pytest.fixture
def configured_database(monkeypatch: pytest.MonkeyPatch) -> str:
    monkeypatch.setenv("DATABASE_URL", TEST_DATABASE_URL)
    get_settings.cache_clear()
    yield TEST_DATABASE_URL
    get_settings.cache_clear()


def test_database_url_uses_postgres_driver(configured_database: str) -> None:
    assert get_database_url() == configured_database
    assert get_database_url().startswith("postgresql+psycopg://")


def test_database_connection_succeeds(configured_database: str) -> None:
    assert database_is_ready() is True


def test_session_factory_can_execute_a_query(configured_database: str) -> None:
    session_factory = get_session_factory()

    with session_factory() as session:
        assert session.execute(text("SELECT 1")).scalar_one() == 1


def test_system_settings_table_exists_after_migration(configured_database: str) -> None:
    inspector = inspect(get_engine())

    assert inspector.has_table("system_settings") is True


def test_stage4_job_tables_exist_after_migration(configured_database: str) -> None:
    inspector = inspect(get_engine())

    assert inspector.has_table("jobs") is True
    assert inspector.has_table("job_logs") is True


def test_stage5b_deployment_tables_and_job_link_exist_after_migration(configured_database: str) -> None:
    inspector = inspect(get_engine())
    job_columns = {column["name"] for column in inspector.get_columns("jobs")}

    assert inspector.has_table("deployments") is True
    assert inspector.has_table("deployment_events") is True
    assert "deployment_id" in job_columns


def test_stage10b_gateway_route_table_exists_after_migration(configured_database: str) -> None:
    inspector = inspect(get_engine())
    gateway_route_columns = {column["name"] for column in inspector.get_columns("gateway_routes")}

    assert inspector.has_table("gateway_routes") is True
    assert {
        "deployment_id",
        "node_id",
        "agent_id",
        "route_slug",
        "public_path",
        "local_url",
        "upstream_url",
        "status",
    } <= gateway_route_columns
