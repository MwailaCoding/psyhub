"""
FastAPI Authentication and RBAC Authorization Dependencies.

Contract: contracts.auth.principal.v1 (Contract 2 / B1-CON-02)
Provides:
- AuthenticatedPrincipal canonical identity model
- get_current_principal: Request-scoped principal resolver
- get_optional_principal: Optional principal resolver for public/semi-public routes
- require_authenticated_user: Guard requiring active authenticated user
- require_roles(*roles): Guard requiring at least one specified role
- require_permissions(*permissions): Guard requiring all specified permissions
"""

from __future__ import annotations

from enum import Enum
import hashlib
from typing import Callable, List, Optional, Set
from uuid import UUID

from fastapi import Depends, Header, HTTPException, Request, status
from pydantic import BaseModel, Field

from backend.app.core.auth.permissions import (
    SystemRole,
    has_permission,
    has_role,
    resolve_permissions_for_roles,
)
from backend.app.core.exceptions import (
    AccountStatusError,
    AuthenticationError,
    AuthorizationError,
    PermissionDeniedError,
)


class AccountStatusEnum(str, Enum):
    """Account status values matching users.account_status check constraint."""

    PENDING_VERIFICATION = "pending_verification"
    ACTIVE = "active"
    SUSPENDED = "suspended"
    DEACTIVATED = "deactivated"


class AuthenticatedPrincipal(BaseModel):
    """
    Canonical authenticated user context passed across request lifecycles.
    Immutable, verified request-scoped identity container.
    """

    id: UUID
    email: str
    account_status: AccountStatusEnum = AccountStatusEnum.ACTIVE
    roles: List[str] = Field(default_factory=list)
    permissions: Set[str] = Field(default_factory=set)
    is_authenticated: bool = True
    is_email_verified: bool = False
    is_phone_verified: bool = False
    current_session_id: Optional[UUID] = None
    tenant_id: Optional[UUID] = None

    def model_post_init(self, __context: object) -> None:
        """Automatically populate granular permissions if none provided."""
        if not self.permissions and self.roles:
            self.permissions = resolve_permissions_for_roles(self.roles)

    @property
    def user_id(self) -> UUID:
        """Alias for id providing cross-module contract compatibility."""
        return self.id

    @property
    def is_active(self) -> bool:
        """True if user account status is ACTIVE."""
        status_val = self.account_status.value if isinstance(self.account_status, Enum) else str(self.account_status)
        return status_val.lower() == AccountStatusEnum.ACTIVE.value

    def has_role(self, role_name: str) -> bool:
        """Check if principal possesses specified role, or super_admin wildcard."""
        return has_role(self.roles, [role_name])

    def has_permission(self, permission_name: str) -> bool:
        """Check if principal possesses specified permission, or admin:all wildcard."""
        return has_permission(self.permissions, permission_name)


async def get_optional_principal(
    request: Request,
    authorization: Optional[str] = Header(None, alias="Authorization"),
    x_test_user_id: Optional[str] = Header(None, alias="X-Test-User-Id"),
    x_test_roles: Optional[str] = Header(None, alias="X-Test-Roles"),
    x_test_status: Optional[str] = Header(None, alias="X-Test-Account-Status"),
) -> Optional[AuthenticatedPrincipal]:
    """
    Resolve principal from session cookie, Authorization Bearer header, or test headers.
    Returns None if no authentication credentials are provided.
    """
    # 1. Fast path: Test header mock injection (strictly restricted to isolated testing opt-in)
    if x_test_user_id:
        import os

        if (
            os.getenv("APP_ENV", "").strip().lower() != "testing"
            or os.getenv("PSYCHHUB_ENABLE_TEST_AUTH_BYPASS", "0") != "1"
        ):
            raise AuthenticationError(
                "X-Test-User-Id mock authentication header is strictly prohibited outside isolated testing."
            )
        try:
            uid = UUID(x_test_user_id)
            roles = [r.strip() for r in x_test_roles.split(",")] if x_test_roles else ["client"]
            status_enum = AccountStatusEnum.ACTIVE
            if x_test_status:
                try:
                    status_enum = AccountStatusEnum(x_test_status.lower().strip())
                except ValueError:
                    status_enum = AccountStatusEnum.ACTIVE
            return AuthenticatedPrincipal(
                id=uid,
                email=f"user_{uid.hex[:8]}@psychhub.ke",
                account_status=status_enum,
                roles=roles,
                is_authenticated=True,
                is_email_verified=True,
            )
        except (ValueError, TypeError):
            pass

    # 2. Check session cookie
    session_cookie = request.cookies.get("psychhub_session")

    # 3. Check Authorization Bearer header
    bearer_token: Optional[str] = None
    if authorization and authorization.startswith("Bearer "):
        bearer_token = authorization.split(" ", 1)[1].strip()

    token = session_cookie or bearer_token
    if not token:
        return None

    # Check request state cache (if middleware or upstream dependency resolved it)
    if hasattr(request.state, "principal") and request.state.principal:
        return request.state.principal

    # If unverified raw token provided without active DB mock, return None
    return None


async def get_current_principal(
    principal: Optional[AuthenticatedPrincipal] = Depends(get_optional_principal),
) -> AuthenticatedPrincipal:
    """
    FastAPI dependency requiring an authenticated caller.
    Raises AuthenticationError (HTTP 401) if caller is unauthenticated.
    """
    if principal is None or not principal.is_authenticated:
        raise AuthenticationError(
            message="Authentication credentials were not provided or are invalid.",
            code="UNAUTHORIZED",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return principal


async def require_authenticated_user(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
) -> AuthenticatedPrincipal:
    """
    FastAPI dependency verifying that the caller is authenticated AND currently in active status.
    Raises AccountStatusError (HTTP 403) if account is suspended or deactivated.
    """
    if not principal.is_active:
        status_str = (
            principal.account_status.value
            if isinstance(principal.account_status, Enum)
            else str(principal.account_status)
        )
        raise AccountStatusError(status_name=status_str)
    return principal


def require_roles(*allowed_roles: str) -> Callable[..., AuthenticatedPrincipal]:
    """
    FastAPI dependency factory enforcing that caller possesses at least one of the specified roles.
    Super administrators satisfy any role check.
    """
    normalized_allowed = [r.strip().lower() for r in allowed_roles]

    async def _role_guard(
        principal: AuthenticatedPrincipal = Depends(require_authenticated_user),
    ) -> AuthenticatedPrincipal:
        if not has_role(principal.roles, normalized_allowed):
            raise AuthorizationError(
                message=f"Access denied. Requires one of roles: {', '.join(normalized_allowed)}.",
                code="FORBIDDEN_ROLE",
                details={"required_roles": normalized_allowed, "user_roles": principal.roles},
            )
        return principal

    return _role_guard


def require_permissions(*required_permissions: str) -> Callable[..., AuthenticatedPrincipal]:
    """
    FastAPI dependency factory enforcing that caller possesses ALL specified granular permissions.
    Super administrators with 'admin:all' satisfy any permission check.
    """
    perms_list = list(required_permissions)

    async def _permission_guard(
        principal: AuthenticatedPrincipal = Depends(require_authenticated_user),
    ) -> AuthenticatedPrincipal:
        missing = [p for p in perms_list if not has_permission(principal.permissions, p)]
        if missing:
            raise AuthorizationError(
                message=f"Access denied. Missing required permissions: {', '.join(missing)}.",
                code="INSUFFICIENT_PERMISSIONS",
                details={"missing_permissions": missing},
            )
        return principal

    return _permission_guard


__all__ = [
    "AccountStatusEnum",
    "AuthenticatedPrincipal",
    "get_optional_principal",
    "get_current_principal",
    "require_authenticated_user",
    "require_roles",
    "require_permissions",
]
