from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import sanitize_json_mapping
from app.models.secret import Secret
from app.services.secret_constants import (
    DEFAULT_SECRETS_LIMIT,
    SECRET_ENCRYPTION_VERSION_FERNET_V1,
)
from app.services.secret_exceptions import (
    SecretConfigurationError,
    SecretConflictError,
    SecretNotFoundError,
)
from app.services.secret_rules import (
    normalize_secrets_limit,
    validate_secret_description,
    validate_secret_name,
    validate_secret_plaintext_value,
    validate_secret_scope,
)

SECRET_KEY_REQUIRED_MESSAGE = (
    "Secret encryption is not configured. Set FORGEBOX_SECRET_KEY to a valid Fernet key."
)
SECRET_KEY_INVALID_MESSAGE = "FORGEBOX_SECRET_KEY must be a valid Fernet key."
SECRET_DECRYPTION_FAILED_MESSAGE = (
    "Stored secret could not be decrypted with the configured FORGEBOX_SECRET_KEY."
)


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _base_secret_query(*, include_deleted: bool = False):
    query = select(Secret)
    if not include_deleted:
        query = query.where(Secret.deleted_at.is_(None))
    return query


def _require_secret_fernet() -> Fernet:
    settings = get_settings()
    if not settings.forgebox_secret_key:
        raise SecretConfigurationError(SECRET_KEY_REQUIRED_MESSAGE)
    try:
        return Fernet(settings.forgebox_secret_key.encode("utf-8"))
    except (TypeError, ValueError) as exc:
        raise SecretConfigurationError(SECRET_KEY_INVALID_MESSAGE) from exc


def _get_secret_or_raise(
    db: Session,
    secret_id: UUID,
    *,
    include_deleted: bool = False,
) -> Secret:
    secret = db.scalar(_base_secret_query(include_deleted=include_deleted).where(Secret.id == secret_id))
    if secret is None:
        raise SecretNotFoundError("Secret not found.")
    return secret


def list_secrets(
    db: Session,
    *,
    limit: int = DEFAULT_SECRETS_LIMIT,
) -> list[Secret]:
    query = _base_secret_query().order_by(
        Secret.created_at.desc(),
        Secret.updated_at.desc(),
        Secret.id.desc(),
    ).limit(normalize_secrets_limit(limit))
    return list(db.scalars(query).all())


def get_secret(db: Session, secret_id: UUID) -> Secret | None:
    return db.scalar(_base_secret_query().where(Secret.id == secret_id))


def create_secret(
    db: Session,
    *,
    name: str,
    description: str | None,
    value: str,
    scope: str,
    created_by_user_id: UUID | None,
) -> Secret:
    validated_name = validate_secret_name(name)
    validated_description = validate_secret_description(description)
    validated_value = validate_secret_plaintext_value(value)
    validated_scope = validate_secret_scope(scope)

    existing_secret = db.scalar(select(Secret).where(Secret.name == validated_name))
    if existing_secret is not None:
        raise SecretConflictError("A secret with this name already exists.")

    encrypted_value = _require_secret_fernet().encrypt(validated_value.encode("utf-8")).decode("utf-8")
    now = _utc_now()
    secret = Secret(
        name=validated_name,
        description=validated_description,
        scope=validated_scope,
        encrypted_value=encrypted_value,
        encryption_version=SECRET_ENCRYPTION_VERSION_FERNET_V1,
        created_by_user_id=created_by_user_id,
        created_at=now,
        updated_at=now,
        last_used_at=None,
        deleted_at=None,
        metadata_json=sanitize_json_mapping({}),
    )
    db.add(secret)
    db.commit()
    db.refresh(secret)
    return secret


def delete_secret(
    db: Session,
    *,
    secret_id: UUID,
) -> Secret:
    secret = _get_secret_or_raise(db, secret_id)
    now = _utc_now()
    secret.deleted_at = now
    secret.updated_at = now
    db.commit()
    db.refresh(secret)
    return secret


def get_secret_plaintext_for_internal_use(db: Session, secret_id: UUID) -> str:
    secret = _get_secret_or_raise(db, secret_id)
    try:
        plaintext = _require_secret_fernet().decrypt(secret.encrypted_value.encode("utf-8"))
    except InvalidToken as exc:
        raise SecretConfigurationError(SECRET_DECRYPTION_FAILED_MESSAGE) from exc
    return plaintext.decode("utf-8")
