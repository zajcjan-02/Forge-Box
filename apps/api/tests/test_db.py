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
    monkeypatch.setenv("FORGEBOX_AUTH_SECRET_KEY", "test-auth-secret")
    monkeypatch.setenv("FORGEBOX_SECRET_KEY", "hkonNxr8KU-IRdxQh1sU1HDGcFgH6EvS8zxd7HzUvIA=")
    monkeypatch.setenv("FORGEBOX_AUTH_TOKEN_EXPIRE_MINUTES", "720")
    monkeypatch.delenv("FORGEBOX_BOOTSTRAP_ADMIN_EMAIL", raising=False)
    monkeypatch.delenv("FORGEBOX_BOOTSTRAP_ADMIN_PASSWORD", raising=False)
    monkeypatch.delenv("FORGEBOX_BOOTSTRAP_ADMIN_NAME", raising=False)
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


def test_stage11b_backup_tables_exist_after_migration(configured_database: str) -> None:
    inspector = inspect(get_engine())
    backup_policy_columns = {column["name"] for column in inspector.get_columns("backup_policies")}
    backup_run_columns = {column["name"] for column in inspector.get_columns("backup_runs")}
    backup_event_columns = {column["name"] for column in inspector.get_columns("backup_events")}

    assert inspector.has_table("backup_policies") is True
    assert inspector.has_table("backup_runs") is True
    assert inspector.has_table("backup_events") is True
    assert {
        "deployment_id",
        "agent_id",
        "node_id",
        "name",
        "target_type",
        "target_config_json",
        "scopes_json",
        "enabled",
    } <= backup_policy_columns
    assert {
        "policy_id",
        "deployment_id",
        "agent_id",
        "node_id",
        "job_id",
        "status",
        "artifact_name",
    } <= backup_run_columns
    assert {
        "backup_run_id",
        "level",
        "event_type",
        "message",
    } <= backup_event_columns


def test_stage12b_restore_tables_exist_after_migration(configured_database: str) -> None:
    inspector = inspect(get_engine())
    restore_run_columns = {column["name"] for column in inspector.get_columns("restore_runs")}
    restore_event_columns = {column["name"] for column in inspector.get_columns("restore_events")}

    assert inspector.has_table("restore_runs") is True
    assert inspector.has_table("restore_events") is True
    assert {
        "backup_run_id",
        "source_deployment_id",
        "target_agent_id",
        "target_node_id",
        "job_id",
        "mode",
        "new_deployment_name",
        "status",
        "artifact_name",
    } <= restore_run_columns
    assert {
        "restore_run_id",
        "level",
        "event_type",
        "message",
    } <= restore_event_columns


def test_stage13b_user_table_exists_after_migration(configured_database: str) -> None:
    inspector = inspect(get_engine())
    user_columns = {column["name"] for column in inspector.get_columns("users")}

    assert inspector.has_table("users") is True
    assert {
        "email",
        "name",
        "password_hash",
        "role",
        "is_active",
        "last_login_at",
    } <= user_columns


def test_stage14b_secret_table_exists_after_migration(configured_database: str) -> None:
    inspector = inspect(get_engine())
    secret_columns = {column["name"] for column in inspector.get_columns("secrets")}

    assert inspector.has_table("secrets") is True
    assert {
        "name",
        "description",
        "scope",
        "encrypted_value",
        "encryption_version",
        "created_by_user_id",
        "created_at",
        "updated_at",
        "last_used_at",
        "deleted_at",
        "metadata_json",
    } <= secret_columns


def test_stage16b_health_tables_exist_after_migration(configured_database: str) -> None:
    inspector = inspect(get_engine())
    health_snapshot_columns = {column["name"] for column in inspector.get_columns("health_snapshots")}
    alert_rule_columns = {column["name"] for column in inspector.get_columns("alert_rules")}
    incident_columns = {column["name"] for column in inspector.get_columns("incidents")}
    incident_event_columns = {column["name"] for column in inspector.get_columns("incident_events")}

    assert inspector.has_table("health_snapshots") is True
    assert inspector.has_table("alert_rules") is True
    assert inspector.has_table("incidents") is True
    assert inspector.has_table("incident_events") is True
    assert {
        "target_type",
        "target_id",
        "status",
        "summary",
        "observed_at",
        "source",
        "metadata_json",
    } <= health_snapshot_columns
    assert {
        "name",
        "rule_type",
        "severity",
        "target_type",
        "target_id",
        "enabled",
        "threshold_json",
        "cooldown_seconds",
        "created_by_user_id",
        "metadata_json",
    } <= alert_rule_columns
    assert {
        "rule_id",
        "target_type",
        "target_id",
        "severity",
        "status",
        "title",
        "summary",
        "first_seen_at",
        "last_seen_at",
        "acknowledged_at",
        "resolved_at",
        "closed_at",
        "metadata_json",
    } <= incident_columns
    assert {
        "incident_id",
        "event_type",
        "level",
        "message",
        "actor_type",
        "actor_id",
        "metadata_json",
    } <= incident_event_columns
