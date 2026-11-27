from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.audit import safe_record_request_audit_event
from app.audit.contracts import (
    AUDIT_ACTOR_TYPE_ANONYMOUS,
    AUDIT_ACTOR_TYPE_USER,
    AUDIT_EVENT_AUTH_LOGIN_FAILURE,
    AUDIT_EVENT_AUTH_LOGIN_SUCCESS,
    AUDIT_EVENT_AUTH_LOGOUT,
    AUDIT_OUTCOME_FAILURE,
    AUDIT_OUTCOME_SUCCESS,
    AUDIT_RESOURCE_TYPE_AUTH,
)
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
    normalize_email,
    record_login_success,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=AuthLoginResponse)
def login_endpoint(
    request: Request,
    payload: AuthLoginRequest,
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthLoginResponse:
    normalized_email = normalize_email(payload.email)
    try:
        user = authenticate_user(db, payload.email, payload.password)
        access_token, expires_at = create_access_token(user, settings)
    except InvalidCredentialsError as exc:
        safe_record_request_audit_event(
            db,
            request,
            event_type=AUDIT_EVENT_AUTH_LOGIN_FAILURE,
            actor_type=AUDIT_ACTOR_TYPE_ANONYMOUS,
            actor_id=normalized_email,
            actor_display=payload.email,
            resource_type=AUDIT_RESOURCE_TYPE_AUTH,
            resource_id="login",
            outcome=AUDIT_OUTCOME_FAILURE,
            severity="warning",
            message="User login failed.",
            metadata={"email": normalized_email},
        )
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    except AuthConfigurationError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    user = record_login_success(db, user)
    safe_record_request_audit_event(
        db,
        request,
        event_type=AUDIT_EVENT_AUTH_LOGIN_SUCCESS,
        actor_type=AUDIT_ACTOR_TYPE_USER,
        actor_id=str(user.id),
        actor_display=user.name,
        resource_type=AUDIT_RESOURCE_TYPE_AUTH,
        resource_id="login",
        outcome=AUDIT_OUTCOME_SUCCESS,
        message="User login succeeded.",
        metadata={"email": user.email, "role": user.role},
    )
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
    request: Request,
    db: Annotated[Session, Depends(get_db_session)],
    current_user: Annotated[User, Depends(require_authenticated_user)],
) -> AuthLogoutResponse:
    safe_record_request_audit_event(
        db,
        request,
        event_type=AUDIT_EVENT_AUTH_LOGOUT,
        actor_type=AUDIT_ACTOR_TYPE_USER,
        actor_id=str(current_user.id),
        actor_display=current_user.name,
        resource_type=AUDIT_RESOURCE_TYPE_AUTH,
        resource_id="logout",
        outcome=AUDIT_OUTCOME_SUCCESS,
        message="User logout acknowledged.",
        metadata={"email": current_user.email, "role": current_user.role},
    )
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
