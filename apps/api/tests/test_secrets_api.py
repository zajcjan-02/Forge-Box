from uuid import uuid4

import pytest

from app.core.config import get_settings


def _secret_payload(
    *,
    name: str = "gitea-admin-password",
    description: str | None = "Admin password for Gitea",
    value: str = "super-secret-value",
    scope: str = "global",
) -> dict[str, object]:
    payload: dict[str, object] = {
        "name": name,
        "value": value,
        "scope": scope,
    }
    if description is not None:
        payload["description"] = description
    return payload


def _assert_secret_response_safe(
    response,
    *,
    plaintext_value: str | None = None,
    expect_deleted: bool | None = None,
) -> None:
    body = response.json()

    assert response.status_code in {200, 201}
    assert "value" not in body
    assert "encrypted_value" not in body
    assert "token_hash" not in body
    assert body["scope"] == "global"
    assert isinstance(body["metadata"], dict)

    if plaintext_value is not None:
        assert plaintext_value not in response.text
    if expect_deleted is True:
        assert body["deleted_at"] is not None
    if expect_deleted is False:
        assert body["deleted_at"] is None


def test_secret_api_create_list_detail_and_delete_expose_metadata_only(client) -> None:
    payload = _secret_payload(
        name="gitea-admin-password",
        description="Admin password for Gitea",
        value="forgebox-stage14b-plaintext",
    )

    create_response = client.post("/api/v1/secrets", json=payload)
    secret_id = create_response.json()["id"]
    list_response = client.get("/api/v1/secrets?limit=50")
    detail_response = client.get(f"/api/v1/secrets/{secret_id}")
    reveal_response = client.get(f"/api/v1/secrets/{secret_id}/plaintext")
    delete_response = client.delete(f"/api/v1/secrets/{secret_id}")
    deleted_detail_response = client.get(f"/api/v1/secrets/{secret_id}")

    _assert_secret_response_safe(create_response, plaintext_value=str(payload["value"]), expect_deleted=False)
    _assert_secret_response_safe(detail_response, plaintext_value=str(payload["value"]), expect_deleted=False)
    _assert_secret_response_safe(delete_response, plaintext_value=str(payload["value"]), expect_deleted=True)
    assert list_response.status_code == 200
    assert [item["id"] for item in list_response.json()] == [secret_id]
    assert [item["name"] for item in list_response.json()] == [str(payload["name"])]
    assert all("value" not in item and "encrypted_value" not in item for item in list_response.json())
    assert str(payload["value"]) not in list_response.text
    assert "encrypted_value" not in list_response.text
    assert reveal_response.status_code == 404
    assert deleted_detail_response.status_code == 404


@pytest.mark.parametrize(
    "payload",
    [
        _secret_payload(name="Invalid Name"),
        {
            "name": "missing-secret-value",
            "description": "Missing value field",
            "scope": "global",
        },
        _secret_payload(name="reserved-secret-scope", scope="deployment"),
    ],
)
def test_secret_api_rejects_invalid_payloads(client, payload: dict[str, object]) -> None:
    response = client.post("/api/v1/secrets", json=payload)

    assert response.status_code == 400
    assert "detail" in response.json()
    assert "super-secret-value" not in response.text


def test_secret_api_returns_clear_conflict_when_encryption_key_missing(
    client,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("FORGEBOX_SECRET_KEY", raising=False)
    get_settings.cache_clear()

    try:
        response = client.post(
            "/api/v1/secrets",
            json=_secret_payload(name=f"missing-key-{uuid4().hex[:8]}", value="missing-key-secret"),
        )
    finally:
        get_settings.cache_clear()

    assert response.status_code == 409
    assert response.json() == {
        "detail": "Secret encryption is not configured. Set FORGEBOX_SECRET_KEY to a valid Fernet key."
    }
