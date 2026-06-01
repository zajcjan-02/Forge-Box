from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from jwt import InvalidTokenError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.authz import MIN_PASSWORD_LENGTH, ROLE_ADMIN, is_known_role
from app.core.config import Settings
from app.models.user import User

INVALID_CREDENTIALS_MESSAGE = "Invalid credentials."
INVALID_AUTHENTICATION_MESSAGE = "Invalid authentication credentials."
AUTH_NOT_CONFIGURED_MESSAGE = "Authentication is not configured."
INACTIVE_USER_TOKEN_MESSAGE = "Inactive users cannot receive access tokens."
ACCESS_TOKEN_ALGORITHM = "HS256"

_password_hasher = PasswordHasher()


class InvalidCredentialsError(Exception):
    pass


class AuthenticationError(Exception):
    pass


class AuthConfigurationError(Exception):
    pass


@dataclass(frozen=True)
class AuthStatus:
    auth_enabled: bool
    has_users: bool
    bootstrap_required: bool


@dataclass(frozen=True)
class AccessTokenClaims:
    subject: UUID
    email: str
    role: str
    issued_at: datetime
    expires_at: datetime


def _utc_now() -> datetime:
    return datetime.now(UTC)


def normalize_email(email: str) -> str:
    return email.strip().lower()


def validate_password(password: str, email: str) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters long.")
    if normalize_email(password) == normalize_email(email):
        raise ValueError("Password must not match the email address.")


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def count_users(db: Session) -> int:
    return int(db.scalar(select(func.count()).select_from(User)) or 0)


def has_any_users(db: Session) -> bool:
    return count_users(db) > 0


def get_auth_status(db: Session, settings: Settings) -> AuthStatus:
    has_users = has_any_users(db)
    return AuthStatus(
        auth_enabled=bool(settings.forgebox_auth_secret_key),
        has_users=has_users,
        bootstrap_required=not has_users,
    )


def create_user(
    db: Session,
    *,
    email: str,
    name: str,
    password: str,
    role: str,
    is_active: bool = True,
) -> User:
    normalized_email = normalize_email(email)
    normalized_name = name.strip()
    if not normalized_name:
        raise ValueError("User name must not be empty.")
    if not is_known_role(role):
        raise ValueError("Unknown user role.")

    validate_password(password, normalized_email)
    user = User(
        email=normalized_email,
        name=normalized_name,
        password_hash=hash_password(password),
        role=role,
        is_active=is_active,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def create_bootstrap_admin_if_needed(db: Session, settings: Settings) -> User | None:
    if has_any_users(db):
        return None

    email = settings.forgebox_bootstrap_admin_email
    password = settings.forgebox_bootstrap_admin_password
    name = settings.forgebox_bootstrap_admin_name

    if not email or not password or not name:
        return None

    return create_user(
        db,
        email=email,
        name=name,
        password=password,
        role=ROLE_ADMIN,
        is_active=True,
    )


def authenticate_user(db: Session, email: str, password: str) -> User:
    normalized_email = normalize_email(email)
    user = db.scalar(select(User).where(User.email == normalized_email))
    if user is None or not user.is_active:
        raise InvalidCredentialsError(INVALID_CREDENTIALS_MESSAGE)
    if not verify_password(password, user.password_hash):
        raise InvalidCredentialsError(INVALID_CREDENTIALS_MESSAGE)
    return user


def _require_auth_secret(settings: Settings) -> str:
    if not settings.forgebox_auth_secret_key:
        raise AuthConfigurationError(AUTH_NOT_CONFIGURED_MESSAGE)
    return settings.forgebox_auth_secret_key


def _require_user_is_active_for_token(user: User) -> None:
    if not user.is_active:
        raise ValueError(INACTIVE_USER_TOKEN_MESSAGE)


def build_access_token_claims(user: User, settings: Settings) -> AccessTokenClaims:
    _require_user_is_active_for_token(user)

    now = _utc_now()
    expires_at = now + timedelta(minutes=settings.forgebox_auth_token_expire_minutes)
    return AccessTokenClaims(
        subject=user.id,
        email=user.email,
        role=user.role,
        issued_at=now,
        expires_at=expires_at,
    )


def _serialize_access_token_claims(claims: AccessTokenClaims) -> dict[str, object]:
    return {
        "sub": str(claims.subject),
        "email": claims.email,
        "role": claims.role,
        "iat": claims.issued_at,
        "exp": claims.expires_at,
    }


def encode_access_token_claims(claims: AccessTokenClaims, settings: Settings) -> str:
    secret = _require_auth_secret(settings)
    payload = _serialize_access_token_claims(claims)
    return jwt.encode(payload, secret, algorithm=ACCESS_TOKEN_ALGORITHM)


def decode_access_token(token: str, settings: Settings) -> AccessTokenClaims:
    secret = _require_auth_secret(settings)
    try:
        payload = jwt.decode(token, secret, algorithms=[ACCESS_TOKEN_ALGORITHM])
    except InvalidTokenError as exc:
        raise AuthenticationError(INVALID_AUTHENTICATION_MESSAGE) from exc

    raw_sub = payload.get("sub")
    raw_email = payload.get("email")
    raw_role = payload.get("role")
    raw_iat = payload.get("iat")
    raw_exp = payload.get("exp")

    try:
        subject = UUID(str(raw_sub))
        email = normalize_email(str(raw_email))
        role = str(raw_role).strip()
    except (TypeError, ValueError) as exc:
        raise AuthenticationError(INVALID_AUTHENTICATION_MESSAGE) from exc

    if not email or not role or raw_iat is None or raw_exp is None:
        raise AuthenticationError(INVALID_AUTHENTICATION_MESSAGE)

    try:
        issued_at = datetime.fromtimestamp(float(raw_iat), tz=UTC)
        expires_at = datetime.fromtimestamp(float(raw_exp), tz=UTC)
    except (TypeError, ValueError, OSError) as exc:
        raise AuthenticationError(INVALID_AUTHENTICATION_MESSAGE) from exc

    return AccessTokenClaims(
        subject=subject,
        email=email,
        role=role,
        issued_at=issued_at,
        expires_at=expires_at,
    )


def create_access_token(user: User, settings: Settings) -> tuple[str, datetime]:
    claims = build_access_token_claims(user, settings)
    return encode_access_token_claims(claims, settings), claims.expires_at


def record_login_success(db: Session, user: User) -> User:
    user.last_login_at = _utc_now()
    db.commit()
    db.refresh(user)
    return user


def get_current_user_from_token(db: Session, token: str, settings: Settings) -> User:
    claims = decode_access_token(token, settings)
    user = db.scalar(select(User).where(User.id == claims.subject))
    if user is None or not user.is_active:
        raise AuthenticationError(INVALID_AUTHENTICATION_MESSAGE)
    return user
