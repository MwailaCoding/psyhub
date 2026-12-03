"""Contract: Request Context Primitives (v1.0.0).

Defines strongly-typed request context models and FastAPI dependencies
capturing telemetry, actor principal, and execution context across the modular monolith.
"""

from __future__ import annotations

import contextvars
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID, uuid4
from fastapi import Request
from pydantic import BaseModel, Field

from backend.app.core.contracts.v1.auth import AuthenticatedPrincipal
from backend.app.core.logging import get_correlation_id

# Thread-safe / async-task-safe ContextVar holding the active RequestContext
request_context_ctx: contextvars.ContextVar[Optional[RequestContext]] = contextvars.ContextVar(
    "request_context", default=None
)


class RequestContext(BaseModel):
    """Authoritative request context encapsulating actor, telemetry, and network metadata."""

    correlation_id: UUID = Field(default_factory=uuid4, description="Correlation identifier for distributed tracing")
    request_id: Optional[str] = Field(default=None, description="Inbound client or gateway request identifier")
    client_ip: Optional[str] = Field(default=None, description="Resolved client IP address")
    user_agent: Optional[str] = Field(default=None, description="User-Agent string from request headers")
    principal: Optional[AuthenticatedPrincipal] = Field(default=None, description="Authenticated principal context if authenticated")
    tenant_id: Optional[UUID] = Field(default=None, description="Multi-tenant identifier if configured")
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), description="UTC arrival timestamp")

    @property
    def user_id(self) -> Optional[UUID]:
        """Convenience property extracting authenticated user ID."""
        return self.principal.id if self.principal else None

    @property
    def is_authenticated(self) -> bool:
        """True if request is associated with an active authenticated principal."""
        return self.principal is not None


def get_current_request_context() -> RequestContext:
    """Retrieve the active RequestContext from contextvars, or construct a default system context."""
    ctx = request_context_ctx.get()
    if ctx is not None:
        return ctx

    cid_str = get_correlation_id()
    cid = UUID(cid_str) if isinstance(cid_str, str) else cid_str
    fallback = RequestContext(correlation_id=cid)
    request_context_ctx.set(fallback)
    return fallback


def set_current_request_context(ctx: RequestContext) -> None:
    """Set the active RequestContext in contextvars."""
    request_context_ctx.set(ctx)


def get_request_context(request: Request) -> RequestContext:
    """FastAPI dependency resolving RequestContext from request.state or headers."""
    # Check if middleware already attached a context to request.state
    existing = getattr(request.state, "request_context", None)
    if isinstance(existing, RequestContext):
        return existing

    # Extract correlation id
    cid_val = getattr(request.state, "correlation_id", None)
    if not cid_val:
        header_cid = request.headers.get("X-Correlation-ID") or request.headers.get("X-Request-ID")
        if header_cid:
            try:
                cid_val = UUID(header_cid)
            except ValueError:
                cid_val = uuid4()
        else:
            cid_val = uuid4()

    # Extract client IP
    forwarded = request.headers.get("X-Forwarded-For")
    client_ip = forwarded.split(",")[0].strip() if forwarded else (request.client.host if request.client else None)
    user_agent = request.headers.get("User-Agent")
    request_id = request.headers.get("X-Request-ID")

    # Extract principal if auth dependency already populated request.state.principal
    principal = getattr(request.state, "principal", None)

    context = RequestContext(
        correlation_id=cid_val if isinstance(cid_val, UUID) else UUID(str(cid_val)),
        request_id=request_id,
        client_ip=client_ip,
        user_agent=user_agent,
        principal=principal,
    )
    request.state.request_context = context
    set_current_request_context(context)
    return context


__all__ = [
    "RequestContext",
    "get_current_request_context",
    "set_current_request_context",
    "get_request_context",
]
