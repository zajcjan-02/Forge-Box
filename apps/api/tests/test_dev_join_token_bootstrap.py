from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.main import app
from app.models.agent_join_token import AgentJoinToken
from app.services.agents import DEV_JOIN_TOKEN_DESCRIPTION
from app.services.token_utils import hash_token


def test_startup_bootstraps_reusable_dev_join_token_when_enabled(
    configured_database: str,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw_token = "fb_join_dev_stage2_change_me"
    monkeypatch.setenv("FORGEBOX_ENABLE_DEV_JOIN_TOKEN", "true")
    monkeypatch.setenv("FORGEBOX_DEV_JOIN_TOKEN", raw_token)
    get_settings.cache_clear()

    with TestClient(app):
        pass

    join_token = db_session.scalar(
        select(AgentJoinToken).where(AgentJoinToken.token_hash == hash_token(raw_token))
    )

    assert join_token is not None
    assert join_token.description == DEV_JOIN_TOKEN_DESCRIPTION
    assert join_token.is_reusable is True
    assert join_token.used_at is None
    assert join_token.revoked_at is None
    assert join_token.expires_at is None


def test_startup_dev_join_token_bootstrap_is_idempotent(
    configured_database: str,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw_token = "fb_join_dev_stage2_change_me"
    token_hash = hash_token(raw_token)
    db_session.add(
        AgentJoinToken(
            token_hash=token_hash,
            description="Old description",
            expires_at=datetime.now(UTC) - timedelta(minutes=5),
            used_at=datetime.now(UTC) - timedelta(minutes=4),
            revoked_at=datetime.now(UTC) - timedelta(minutes=3),
            is_reusable=False,
        )
    )
    db_session.commit()

    monkeypatch.setenv("FORGEBOX_ENABLE_DEV_JOIN_TOKEN", "true")
    monkeypatch.setenv("FORGEBOX_DEV_JOIN_TOKEN", raw_token)
    get_settings.cache_clear()

    with TestClient(app):
        pass

    join_token = db_session.scalar(
        select(AgentJoinToken).where(AgentJoinToken.token_hash == token_hash)
    )
    join_token_count = db_session.scalar(
        select(func.count()).select_from(AgentJoinToken).where(AgentJoinToken.token_hash == token_hash)
    )

    assert join_token_count == 1
    assert join_token is not None
    assert join_token.description == DEV_JOIN_TOKEN_DESCRIPTION
    assert join_token.is_reusable is True
    assert join_token.used_at is None
    assert join_token.revoked_at is None
    assert join_token.expires_at is None
