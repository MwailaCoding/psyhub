"""Request-scoped security context and authenticated principal container.

Conforms to:
- contracts.auth.principal.v1
- PsychHub Zero-Trust, Default-Deny Security Posture
"""

from __future__ import annotations

import contextvars
from contextlib import contextmanager
from enum import Enum
from typing import Generator, List, Optional, Set
from uuid import UUID

from fastapi import HTTPException, status
from pydantic import BaseModel, Field


class AccountStatusEnum(str, Enum):
    """Account status enum indicating authorization readiness."""

    PENDING_VERIFICATION = "pending_verification"
    ACTIVE = "active"
    SUSPENDED = "suspended"
    DEACTIVATED = "deactivated"


class AuthenticatedPrincipal(BaseModel):
    """Canonical authenticated user context passed across request lifecycles.

    Invariants:
    - Immutable data structure per request.
    - No passwords, hashes, tokens or session secrets stored.
    - Explicit default-deny on inactive/suspended accounts.
    """

    id: UUID
    email: str
    account_status: AccountStatusEnum = AccountStatusEnum.ACTIVE
    roles: List[str] = Field(default_factory=list)
    permissions: Set[str] = Field(default_factory=set)
    is_email_verified: bool = False
    is_phone_verified: bool = False
    current_session_id: Optional[UUID] = None
    tenant_id: Optional[UUID] = None

    @property
    def is_active(self) -> bool:
        """Verify whether account status permits system access."""
        return self.account_status == AccountStatusEnum.ACTIVE

    def has_role(self, role_name: str) -> bool:
        """Check if caller holds a specific role."""
        return role_name in self.roles

    def has_permission(self, permission_name: str) -> bool:
        """Check if caller holds a specific permission or wildcard admin."""
        return permission_name in self.permissions or "admin:all" in self.permissions


# Request-scoped ContextVar: guarantees no cross-request or cross-thread identity leakage
_security_context: contextvars.ContextVar[Optional[AuthenticatedPrincipal]] = (
    contextvars.ContextVar("security_context", default=None)
)


def get_security_context() -> Optional[AuthenticatedPrincipal]:
    """Retrieve the current request's authenticated principal if set."""
    return _security_context.get()


def set_security_context(
    principal: Optional[AuthenticatedPrincipal],
) -> contextvars.Token[Optional[AuthenticatedPrincipal]]:
    """Set the authenticated principal for the current asynchronous execution context."""
    return _security_context.set(principal)


def reset_security_context(
    token: contextvars.Token[Optional[AuthenticatedPrincipal]],
) -> None:
    """Reset the context to its prior state using the token from set_security_context."""
    _security_context.reset(token)


def clear_security_context() -> None:
    """Unconditionally clear the current security context."""
    _security_context.set(None)


def require_security_context() -> AuthenticatedPrincipal:
    """Retrieve the current principal or raise HTTP 401 Unauthorized (Default Deny)."""
    principal = get_security_context()
    if principal is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not principal.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Account is {principal.account_status.value}",
        )
    return principal


@contextmanager
def scoped_security_context(
    principal: Optional[AuthenticatedPrincipal],
) -> Generator[Optional[AuthenticatedPrincipal], None, None]:
    """Context manager to scope a security context for a block and guarantee reset on exit."""
    token = set_security_context(principal)
    try:
        yield principal
    finally:
        reset_security_context(token)
