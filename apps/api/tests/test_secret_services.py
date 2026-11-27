from uuid import UUID

import pytest

from app.core.config import get_settings
from app.models.secret import Secret
from app.services.auth import create_user
from app.services.secret_constants import SECRET_ENCRYPTION_VERSION_FERNET_V1, SECRET_SCOPE_GLOBAL
from app.services.secret_exceptions import SecretConfigurationError, SecretValidationError
from app.services.secrets import (
    create_secret,
    delete_secret,
    get_secret,
    get_secret_plaintext_for_internal_use,
    list_secrets,
)


def _create_secret_owner(db_session) -> UUID:
    user = create_user(
        db_session,
        email="secret-owner@example.com",
        name="Secret Owner",
        password="VerySecurePassword123",
        role="admin",
    )
    return user.id


def test_create_secret_stores_encrypted_value_and_internal_decrypt_round_trips(db_session) -> None:
    owner_id = _create_secret_owner(db_session)
    plaintext_value = "super-secret-value-123"

    secret = create_secret(
        db_session,
        name="gitea-admin-password",
        description="Admin password for Gitea",
        value=plaintext_value,
        scope=SECRET_SCOPE_GLOBAL,
        created_by_user_id=owner_id,
    )

    stored_secret = db_session.get(Secret, secret.id)

    assert stored_secret is not None
    assert stored_secret.created_by_user_id == owner_id
    assert stored_secret.encrypted_value != plaintext_value
    assert plaintext_value not in stored_secret.encrypted_value
    assert stored_secret.encryption_version == SECRET_ENCRYPTION_VERSION_FERNET_V1
    assert get_secret_plaintext_for_internal_use(db_session, secret.id) == plaintext_value


def test_delete_secret_soft_deletes_and_hides_secret_from_active_queries(db_session) -> None:
    secret = create_secret(
        db_session,
        name="whoami-admin-password",
        description=None,
        value="delete-me-secret",
        scope=SECRET_SCOPE_GLOBAL,
        created_by_user_id=_create_secret_owner(db_session),
    )

    deleted_secret = delete_secret(db_session, secret_id=secret.id)
    stored_secret = db_session.get(Secret, secret.id)

    assert deleted_secret.deleted_at is not None
    assert stored_secret is not None
    assert stored_secret.deleted_at is not None
    assert get_secret(db_session, secret.id) is None
    assert list_secrets(db_session, limit=50) == []


def test_create_secret_rejects_invalid_name(db_session) -> None:
    with pytest.raises(SecretValidationError, match="must match"):
        create_secret(
            db_session,
            name="Invalid Name",
            description=None,
            value="not-stored",
            scope=SECRET_SCOPE_GLOBAL,
            created_by_user_id=None,
        )


def test_create_secret_requires_configured_key_when_missing(
    db_session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("FORGEBOX_SECRET_KEY", raising=False)
    get_settings.cache_clear()

    try:
        with pytest.raises(SecretConfigurationError, match="FORGEBOX_SECRET_KEY"):
            create_secret(
                db_session,
                name="missing-key-secret",
                description=None,
                value="top-secret",
                scope=SECRET_SCOPE_GLOBAL,
                created_by_user_id=None,
            )
    finally:
        get_settings.cache_clear()
