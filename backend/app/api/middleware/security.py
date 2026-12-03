"""
PsychHub Security Headers Middleware.

Injects HSTS, CSP, X-Frame-Options, X-Content-Type-Options into all outbound responses.
"""

from __future__ import annotations

from typing import Any
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from backend.app.core.security import get_security_headers


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Enforces standard transport security headers on all HTTP responses."""

    def __init__(self, app: Any) -> None:
        super().__init__(app)
        self.headers = get_security_headers()

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        response = await call_next(request)
        for header, value in self.headers.items():
            if header not in response.headers:
                response.headers[header] = value
        return response
