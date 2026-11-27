from fastapi import HTTPException, Request, status
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute

from app.core.security import sanitize_text


def is_application_request_path(path: str) -> bool:
    return path.startswith("/api/v1/") or path.startswith("/health/")


def reject_unexpected_query_params(request: Request) -> None:
    route = request.scope.get("route")
    if not isinstance(route, APIRoute):
        return

    allowed_query_params = {parameter.alias for parameter in route.dependant.query_params}
    unexpected_params = sorted(set(request.query_params.keys()) - allowed_query_params)
    if not unexpected_params:
        return

    if len(unexpected_params) == 1:
        detail = f"Unexpected query parameter: {unexpected_params[0]}."
    else:
        joined = ", ".join(unexpected_params)
        detail = f"Unexpected query parameters: {joined}."

    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)


async def request_validation_exception_to_bad_request(
    request: Request,
    exc: RequestValidationError,
):
    if not is_application_request_path(request.url.path):
        return await request_validation_exception_handler(request, exc)

    detail = [
        {
            "type": error.get("type", "value_error"),
            "loc": [str(part) for part in error.get("loc", ())],
            "msg": sanitize_text(str(error.get("msg", "Invalid request."))),
        }
        for error in exc.errors()
    ]
    if not detail:
        detail = [{"type": "value_error", "loc": [], "msg": "Invalid request."}]

    return JSONResponse(status_code=status.HTTP_400_BAD_REQUEST, content={"detail": detail})
