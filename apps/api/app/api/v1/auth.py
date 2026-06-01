from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.authorization import require_authenticated_user
from app.core.config import Settings, get_settings
from app.db.session import get_db_session
from app.models.user import User
from app.schemas.auth import (
    AuthLoginRequest,
    AuthLoginResponse,
    AuthLogoutResponse,
    AuthStatusResponse,
    AuthUserRead,
)
from app.services.auth import (
    AuthConfigurationError,
    InvalidCredentialsError,
    authenticate_user,
    create_access_token,
    get_auth_status,
    record_login_success,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=AuthLoginResponse)
def login_endpoint(
    payload: AuthLoginRequest,
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthLoginResponse:
    try:
        user = authenticate_user(db, payload.email, payload.password)
        access_token, expires_at = create_access_token(user, settings)
    except InvalidCredentialsError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    except AuthConfigurationError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    user = record_login_success(db, user)
    return AuthLoginResponse(
        access_token=access_token,
        token_type="bearer",
        expires_at=expires_at,
        user=AuthUserRead.model_validate(user),
    )


@router.get("/me", response_model=AuthUserRead)
def get_current_user_endpoint(
    current_user: Annotated[User, Depends(require_authenticated_user)],
) -> AuthUserRead:
    return AuthUserRead.model_validate(current_user)


@router.post("/logout", response_model=AuthLogoutResponse)
def logout_endpoint(
    current_user: Annotated[User, Depends(require_authenticated_user)],
) -> AuthLogoutResponse:
    del current_user
    return AuthLogoutResponse(status="ok")


@router.get("/status", response_model=AuthStatusResponse)
def auth_status_endpoint(
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthStatusResponse:
    status_read = get_auth_status(db, settings)
    return AuthStatusResponse(
        auth_enabled=status_read.auth_enabled,
        has_users=status_read.has_users,
        bootstrap_required=status_read.bootstrap_required,
    )
