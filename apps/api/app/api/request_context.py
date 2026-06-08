from __future__ import annotations

from collections.abc import Callable
from uuid import uuid4

from fastapi import Request, Response

from app.audit.contracts import (
    AUDIT_CORRELATION_ID_HEADER,
    AUDIT_REQUEST_ID_HEADER,
    sanitize_audit_optional_text,
    sanitize_correlation_id,
    sanitize_request_id,
)

REQUEST_ID_STATE_KEY = "_forgebox_request_id"
CORRELATION_ID_STATE_KEY = "_forgebox_correlation_id"


def get_request_id(request: Request) -> str | None:
    value = getattr(request.state, REQUEST_ID_STATE_KEY, None)
    return value if isinstance(value, str) else None


def get_correlation_id(request: Request) -> str | None:
    value = getattr(request.state, CORRELATION_ID_STATE_KEY, None)
    return value if isinstance(value, str) else None


def get_request_ip_address(request: Request) -> str | None:
    client = request.client
    if client is None:
        return None
    return sanitize_audit_optional_text(
        client.host,
        field_name="ip_address",
        max_length=255,
    )


def get_request_user_agent(request: Request) -> str | None:
    return sanitize_audit_optional_text(
        request.headers.get("user-agent"),
        field_name="user_agent",
        max_length=1024,
    )


async def request_context_middleware(
    request: Request,
    call_next: Callable[[Request], Response],
) -> Response:
    request_id = _resolve_request_id(request.headers.get(AUDIT_REQUEST_ID_HEADER))
    correlation_id = _resolve_correlation_id(request.headers.get(AUDIT_CORRELATION_ID_HEADER))

    setattr(request.state, REQUEST_ID_STATE_KEY, request_id)
    setattr(request.state, CORRELATION_ID_STATE_KEY, correlation_id)

    response = await call_next(request)
    response.headers[AUDIT_REQUEST_ID_HEADER] = request_id
    response.headers[AUDIT_CORRELATION_ID_HEADER] = correlation_id
    return response


def _resolve_request_id(raw_value: str | None) -> str:
    try:
        sanitized = sanitize_request_id(raw_value)
    except ValueError:
        sanitized = None
    return sanitized or str(uuid4())


def _resolve_correlation_id(raw_value: str | None) -> str:
    try:
        sanitized = sanitize_correlation_id(raw_value)
    except ValueError:
        sanitized = None
    return sanitized or str(uuid4())
