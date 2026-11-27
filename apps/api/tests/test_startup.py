import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.core.config import get_settings
from app.db.session import get_engine, get_session_factory
from app.main import app
from app.models.node import Node
from app.models.node_host_info import NodeHostInfo
from app.models.node_metric_snapshot import NodeMetricSnapshot
from app.models.user import User
from app.services.local_node import LOCAL_NODE_NAME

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
    get_engine.cache_clear()
    get_session_factory.cache_clear()
    yield TEST_DATABASE_URL
    get_settings.cache_clear()
    get_engine.cache_clear()
    get_session_factory.cache_clear()


@pytest.fixture
def clean_nodes(configured_database: str):
    session_factory = get_session_factory()

    with session_factory() as session:
        session.execute(delete(User))
        session.execute(delete(NodeHostInfo))
        session.execute(delete(NodeMetricSnapshot))
        session.execute(delete(Node))
        session.commit()

    yield

    with session_factory() as session:
        session.execute(delete(User))
        session.execute(delete(NodeHostInfo))
        session.execute(delete(NodeMetricSnapshot))
        session.execute(delete(Node))
        session.commit()


def test_backend_startup_ensures_local_node_exists(clean_nodes) -> None:
    with TestClient(app):
        pass

    session_factory = get_session_factory()

    with session_factory() as session:
        node = session.scalar(select(Node).where(Node.name == LOCAL_NODE_NAME))

    assert node is not None
