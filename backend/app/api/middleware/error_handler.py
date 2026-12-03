"""
PsychHub Global Exception Interception Middleware & Error Mapping.

Translates unhandled exceptions, validation errors, and domain exceptions
into standardized JSON envelopes while scrubbing sensitive database internals.
"""

from __future__ import annotations

from typing import Any
from fastapi import Request, status
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import JSONResponse, Response

from backend.app.api.responses import ErrorDetail, error_response
from backend.app.core.contracts.v1.errors import PsychHubAPIException
from backend.app.core.exceptions import DomainException
from backend.app.core.logging import logger


class GlobalExceptionHandlerMiddleware(BaseHTTPMiddleware):
    """Intercepts unhandled exceptions and wraps them in standard ErrorResponse."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        try:
            return await call_next(request)
        except Exception as exc:
            return handle_unhandled_exception(request, exc)


def handle_unhandled_exception(request: Request, exc: Exception) -> JSONResponse:
    """Map arbitrary exception to sanitized JSON response."""
    correlation_id = getattr(request.state, "correlation_id", "system")
    logger.error(
        "Unhandled exception in request pipeline: %s",
        str(exc),
        exc_info=True,
        extra={"props": {"correlation_id": correlation_id, "path": request.url.path}},
    )

    err = error_response(
        error_code="INTERNAL_SERVER_ERROR",
        message="An unexpected internal server error occurred.",
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )
    return JSONResponse(status_code=500, content=err.model_dump(mode="json"))


def register_exception_handlers(app: Any) -> None:
    """Register FastAPI-level exception handlers."""

    @app.exception_handler(PsychHubAPIException)
    @app.exception_handler(DomainException)
    async def api_exception_handler(request: Request, exc: PsychHubAPIException) -> JSONResponse:
        content: dict[str, Any] = {
            "code": exc.code,
            "error_code": exc.code,
            "message": exc.message,
            **getattr(exc, "details_dict", getattr(exc, "details", {})),
        }
        if getattr(exc, "details_list", None):
            content["details"] = [d.model_dump(mode="json") if hasattr(d, "model_dump") else d for d in exc.details_list]
        return JSONResponse(
            status_code=exc.status_code,
            content=content,
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        details = [
            ErrorDetail(
                field=" -> ".join(str(loc) for loc in err.get("loc", [])),
                message=err.get("msg", "Invalid input"),
                code=err.get("type", "validation_error"),
            )
            for err in exc.errors()
        ]
        err = error_response(
            error_code="VALIDATION_ERROR",
            message="Request input validation failed.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            details=details,
        )
        return JSONResponse(status_code=422, content=err.model_dump(mode="json"))

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        if isinstance(exc, (PsychHubAPIException, DomainException)):
            return await api_exception_handler(request, exc)
        if isinstance(exc.detail, dict):
            return JSONResponse(
                status_code=exc.status_code,
                content=exc.detail,
                headers=exc.headers,
            )
        err = error_response(
            error_code=f"HTTP_{exc.status_code}",
            message=str(exc.detail),
            status_code=exc.status_code,
        )
        return JSONResponse(
            status_code=exc.status_code,
            content=err.model_dump(mode="json"),
            headers=exc.headers,
        )
