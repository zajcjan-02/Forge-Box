from __future__ import annotations

from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.audit import safe_record_request_audit_event
from app.audit.contracts import (
    AUDIT_ACTOR_TYPE_USER,
    AUDIT_EVENT_AUTH_ACCESS_DENIED,
    AUDIT_OUTCOME_DENIED,
    AUDIT_RESOURCE_TYPE_AUTH,
)
from app.core.authz import AUTH_ERROR_STATUS_DETAILS, has_permission, is_known_permission
from app.core.authz import ROLE_ADMIN
from app.core.config import Settings, get_settings
from app.core.endpoint_permissions import (
    AUTH_CLASSIFICATION_AGENT,
    AUTH_CLASSIFICATION_HUMAN,
    AUTH_CLASSIFICATION_PUBLIC,
    EndpointPermission,
    get_endpoint_permission,
)
from app.db.session import get_db_session
from app.models.user import User
from app.services.auth import (
    AuthConfigurationError,
    AuthenticationError,
    INVALID_AUTHENTICATION_MESSAGE,
    get_current_user_from_token,
)

_AUTHENTICATED_USER_STATE_KEY = "_forgebox_authenticated_user"
_AUTHENTICATED_TOKEN_STATE_KEY = "_forgebox_authenticated_token"

ENDPOINT_AUTHORIZATION_NOT_CONFIGURED_MESSAGE = "Endpoint authorization is not configured."
INSUFFICIENT_PERMISSION_MESSAGE = "Insufficient permissions."


def _raise_unauthenticated(detail: str = INVALID_AUTHENTICATION_MESSAGE) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def _raise_forbidden() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail=INSUFFICIENT_PERMISSION_MESSAGE,
    )


def _extract_bearer_token(authorization: str | None) -> str:
    if authorization is None:
        raise _raise_unauthenticated()

    scheme, _, credentials = authorization.partition(" ")
    if scheme.lower() != "bearer" or not credentials:
        raise _raise_unauthenticated()
    return credentials


def _get_request_endpoint_permission(request: Request) -> EndpointPermission:
    route = request.scope.get("route")
    route_path = getattr(route, "path", None)
    entry = get_endpoint_permission(request.method.upper(), route_path or request.url.path)
    if entry is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=ENDPOINT_AUTHORIZATION_NOT_CONFIGURED_MESSAGE,
        )
    return entry


def _get_cached_authenticated_user(request: Request, token: str) -> User | None:
    cached_user = getattr(request.state, _AUTHENTICATED_USER_STATE_KEY, None)
    cached_token = getattr(request.state, _AUTHENTICATED_TOKEN_STATE_KEY, None)
    if isinstance(cached_user, User) and cached_token == token:
        return cached_user
    return None


def _cache_authenticated_user(request: Request, token: str, user: User) -> User:
    setattr(request.state, _AUTHENTICATED_TOKEN_STATE_KEY, token)
    setattr(request.state, _AUTHENTICATED_USER_STATE_KEY, user)
    return user


def _authenticate_request_user(
    request: Request,
    *,
    authorization: str | None,
    db: Session,
    settings: Settings,
) -> User:
    token = _extract_bearer_token(authorization)
    cached_user = _get_cached_authenticated_user(request, token)
    if cached_user is not None:
        return cached_user

    try:
        user = get_current_user_from_token(db, token, settings)
    except AuthConfigurationError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except AuthenticationError as exc:
        raise _raise_unauthenticated(str(exc)) from exc

    return _cache_authenticated_user(request, token, user)


def require_authenticated_user(
    request: Request,
    authorization: Annotated[str | None, Header(alias="Authorization")] = None,
    db: Annotated[Session, Depends(get_db_session)] = None,
    settings: Annotated[Settings, Depends(get_settings)] = None,
) -> User:
    return _authenticate_request_user(
        request,
        authorization=authorization,
        db=db,
        settings=settings,
    )


def require_permission(permission: str) -> Callable[..., User]:
    if not is_known_permission(permission):
        raise ValueError(f"Unknown permission: {permission}")

    def _require(
        request: Request,
        db: Annotated[Session, Depends(get_db_session)],
        current_user: Annotated[User, Depends(require_authenticated_user)],
    ) -> User:
        if not has_permission(current_user.role, permission):
            _record_access_denied_audit_event(
                db,
                request,
                current_user,
                reason="missing_required_permission",
                required_permissions=[permission],
            )
            raise _raise_forbidden()
        return current_user

    return _require


def require_any_permission(*permissions: str) -> Callable[..., User]:
    if not permissions:
        raise ValueError("At least one permission is required.")
    unknown_permissions = [permission for permission in permissions if not is_known_permission(permission)]
    if unknown_permissions:
        joined_unknown_permissions = ", ".join(sorted(unknown_permissions))
        raise ValueError(f"Unknown permissions: {joined_unknown_permissions}")

    def _require(
        request: Request,
        db: Annotated[Session, Depends(get_db_session)],
        current_user: Annotated[User, Depends(require_authenticated_user)],
    ) -> User:
        if not any(has_permission(current_user.role, permission) for permission in permissions):
            _record_access_denied_audit_event(
                db,
                request,
                current_user,
                reason="missing_any_required_permission",
                required_permissions=list(permissions),
            )
            raise _raise_forbidden()
        return current_user

    return _require


def require_admin_user(
    request: Request,
    db: Annotated[Session, Depends(get_db_session)],
    current_user: Annotated[User, Depends(require_authenticated_user)],
) -> User:
    if current_user.role != ROLE_ADMIN:
        _record_access_denied_audit_event(
            db,
            request,
            current_user,
            reason="admin_only_route",
            required_permissions=["role:admin"],
        )
        raise _raise_forbidden()
    return current_user


def enforce_request_authorization(
    request: Request,
    authorization: Annotated[str | None, Header(alias="Authorization")] = None,
    db: Annotated[Session, Depends(get_db_session)] = None,
    settings: Annotated[Settings, Depends(get_settings)] = None,
) -> None:
    endpoint_permission = _get_request_endpoint_permission(request)
    if endpoint_permission.auth_classification in {
        AUTH_CLASSIFICATION_PUBLIC,
        AUTH_CLASSIFICATION_AGENT,
    }:
        return

    if endpoint_permission.auth_classification != AUTH_CLASSIFICATION_HUMAN:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=AUTH_ERROR_STATUS_DETAILS.get(409, "Unknown endpoint authorization state."),
        )
    if endpoint_permission.required_permission is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=ENDPOINT_AUTHORIZATION_NOT_CONFIGURED_MESSAGE,
        )

    current_user = _authenticate_request_user(
        request,
        authorization=authorization,
        db=db,
        settings=settings,
    )
    if not has_permission(current_user.role, endpoint_permission.required_permission):
        _record_access_denied_audit_event(
            db,
            request,
            current_user,
            reason="endpoint_permission_denied",
            required_permissions=[endpoint_permission.required_permission],
        )
        raise _raise_forbidden()


def _record_access_denied_audit_event(
    db: Session,
    request: Request,
    current_user: User,
    *,
    reason: str,
    required_permissions: list[str],
) -> None:
    safe_record_request_audit_event(
        db,
        request,
        event_type=AUDIT_EVENT_AUTH_ACCESS_DENIED,
        actor_type=AUDIT_ACTOR_TYPE_USER,
        actor_id=str(current_user.id),
        actor_display=current_user.name,
        resource_type=AUDIT_RESOURCE_TYPE_AUTH,
        resource_id=request.url.path,
        outcome=AUDIT_OUTCOME_DENIED,
        severity="warning",
        message="Access denied for protected endpoint.",
        metadata={
            "http_method": request.method,
            "path": request.url.path,
            "required_permissions": required_permissions,
            "role": current_user.role,
            "reason": reason,
        },
    )
