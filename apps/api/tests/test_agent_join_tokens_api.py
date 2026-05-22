from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.agent_join_token import AgentJoinToken
from app.services.token_utils import hash_token


def _build_registration_payload(join_token: str, hostname: str = "simulated-agent") -> dict[str, str]:
    return {
        "join_token": join_token,
        "hostname": hostname,
        "os_name": "Linux",
        "os_version": "6.x",
        "architecture": "x86_64",
        "agent_version": "0.1.0",
    }


def test_create_join_token_returns_raw_token_and_stores_only_hash(
    client: TestClient,
    db_session: Session,
) -> None:
    response = client.post(
        "/api/v1/agent-join-tokens",
        json={
            "description": "Temporary dev token",
            "expires_in_minutes": 60,
            "is_reusable": False,
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["token"].startswith("fb_join_")
    assert "token_hash" not in body

    stored_token = db_session.scalar(
        select(AgentJoinToken).where(AgentJoinToken.id == UUID(body["id"]))
    )

    assert stored_token is not None
    assert stored_token.description == "Temporary dev token"
    assert stored_token.token_hash != body["token"]
    assert stored_token.token_hash == hash_token(body["token"])


def test_list_join_tokens_does_not_expose_raw_token_or_hash(
    client: TestClient,
) -> None:
    create_response = client.post(
        "/api/v1/agent-join-tokens",
        json={
            "description": "List-safe token",
            "expires_in_minutes": 60,
            "is_reusable": False,
        },
    )

    assert create_response.status_code == 201

    response = client.get("/api/v1/agent-join-tokens")

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["description"] == "List-safe token"
    assert "token" not in response.json()[0]
    assert "token_hash" not in response.json()[0]


def test_expired_join_token_cannot_register_agent(
    client: TestClient,
    db_session: Session,
) -> None:
    expired_token = "fb_join_expired_stage2"
    db_session.add(
        AgentJoinToken(
            token_hash=hash_token(expired_token),
            description="Expired token",
            expires_at=datetime.now(UTC) - timedelta(minutes=1),
            is_reusable=False,
        )
    )
    db_session.commit()

    response = client.post(
        "/api/v1/agents/register",
        json=_build_registration_payload(expired_token),
    )

    assert response.status_code in {401, 403}


def test_used_non_reusable_join_token_cannot_be_reused(
    client: TestClient,
) -> None:
    create_response = client.post(
        "/api/v1/agent-join-tokens",
        json={
            "description": "Single-use token",
            "expires_in_minutes": 60,
            "is_reusable": False,
        },
    )
    token = create_response.json()["token"]

    first_response = client.post(
        "/api/v1/agents/register",
        json=_build_registration_payload(token, hostname="worker-1"),
    )
    second_response = client.post(
        "/api/v1/agents/register",
        json=_build_registration_payload(token, hostname="worker-2"),
    )

    assert first_response.status_code == 201
    assert second_response.status_code in {401, 403}


def test_reusable_join_token_can_register_multiple_agents(
    client: TestClient,
) -> None:
    create_response = client.post(
        "/api/v1/agent-join-tokens",
        json={
            "description": "Reusable dev token",
            "expires_in_minutes": 60,
            "is_reusable": True,
        },
    )
    token = create_response.json()["token"]

    first_response = client.post(
        "/api/v1/agents/register",
        json=_build_registration_payload(token, hostname="worker-1"),
    )
    second_response = client.post(
        "/api/v1/agents/register",
        json=_build_registration_payload(token, hostname="worker-2"),
    )

    assert first_response.status_code == 201
    assert second_response.status_code == 201
