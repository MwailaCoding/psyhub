"""
PsychHub Correlation Tracking Middleware.

Extracts X-Correlation-ID / X-Request-ID from incoming headers or generates
a new UUIDv4, binds it to request contextvars, and injects it into responses.
"""

from __future__ import annotations

import uuid
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from backend.app.core.logging import set_correlation_id


class CorrelationIdMiddleware(BaseHTTPMiddleware):
    """Middleware attaching a unique correlation ID to every request and response."""

    HEADER_NAME = "X-Correlation-ID"
    ALT_HEADER_NAME = "X-Request-ID"

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        # Check incoming headers or generate new UUID
        correlation_id = (
            request.headers.get(self.HEADER_NAME)
            or request.headers.get(self.ALT_HEADER_NAME)
            or str(uuid.uuid4())
        )

        # Store in contextvars and request state
        set_correlation_id(correlation_id)
        request.state.correlation_id = correlation_id

        # Traverse pipeline
        response = await call_next(request)

        # Attach to outbound response headers
        response.headers[self.HEADER_NAME] = correlation_id
        response.headers[self.ALT_HEADER_NAME] = correlation_id
        return response
