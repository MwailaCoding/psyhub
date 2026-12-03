"""FastAPI Security and Authorization Dependencies.

Implements:
- IAuthorizationService Protocol from contracts.auth.principal.v1
- SecurityContextMiddleware for request-scoped contextvar binding
- Default-deny role and permission guards
"""

from __future__ import annotations

import logging
from typing import Any, Callable, List, Optional, Set
from uuid import UUID

from fastapi import Depends, HTTPException, Request, Response, status
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from app.core.security.context import (
    AccountStatusEnum,
    AuthenticatedPrincipal,
    get_security_context,
    reset_security_context,
    set_security_context,
)

logger = logging.getLogger(__name__)


def get_current_principal(request: Request) -> Optional[AuthenticatedPrincipal]:
    """Retrieve the current principal from request state or request-scoped contextvar."""
    if hasattr(request.state, "principal") and isinstance(request.state.principal, AuthenticatedPrincipal):
        return request.state.principal
    return get_security_context()


def require_active_principal(
    principal: Optional[AuthenticatedPrincipal] = Depends(get_current_principal),
) -> AuthenticatedPrincipal:
    """Dependency verifying the caller is authenticated and in ACTIVE status."""
    if principal is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not principal.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Account status '{principal.account_status.value}' prohibits this operation",
        )
    return principal


def require_roles(allowed_roles: List[str]) -> Callable[[AuthenticatedPrincipal], AuthenticatedPrincipal]:
    """FastAPI dependency factory enforcing that the authenticated principal holds at least one allowed role."""

    def _role_checker(
        principal: AuthenticatedPrincipal = Depends(require_active_principal),
    ) -> AuthenticatedPrincipal:
        for role in allowed_roles:
            if principal.has_role(role):
                return principal

        logger.warning(
            "Access denied: principal %s has roles %s, but required one of %s",
            principal.id,
            principal.roles,
            allowed_roles,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access forbidden: insufficient role privileges",
        )

    return _role_checker


def require_permissions(
    required_permissions: List[str],
) -> Callable[[AuthenticatedPrincipal], AuthenticatedPrincipal]:
    """FastAPI dependency factory enforcing that the authenticated principal holds all specified permissions."""

    def _permission_checker(
        principal: AuthenticatedPrincipal = Depends(require_active_principal),
    ) -> AuthenticatedPrincipal:
        for perm in required_permissions:
            if not principal.has_permission(perm):
                logger.warning(
                    "Access denied: principal %s missing required permission %s",
                    principal.id,
                    perm,
                )
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Access forbidden: missing required permission '{perm}'",
                )
        return principal

    return _permission_checker


def require_resource_ownership(
    resource_id_param: str,
    lookup_callable: Callable[[UUID, Any], Optional[UUID]],
    override_roles: Optional[List[str]] = None,
) -> Callable[..., AuthenticatedPrincipal]:
    """FastAPI dependency verifying principal owns target entity or holds an approved override role."""

    async def _ownership_checker(
        request: Request,
        principal: AuthenticatedPrincipal = Depends(require_active_principal),
    ) -> AuthenticatedPrincipal:
        # Check if caller has an override role (e.g., safeguarding_lead or admin)
        if override_roles:
            for role in override_roles:
                if principal.has_role(role):
                    return principal

        # Extract target resource ID from path parameters
        raw_id = request.path_params.get(resource_id_param)
        if not raw_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Missing resource identifier parameter '{resource_id_param}'",
            )

        try:
            target_id = UUID(str(raw_id))
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid UUID format for parameter '{resource_id_param}'",
            )

        # Execute ownership lookup
        owner_id = lookup_callable(target_id, request)
        if owner_id is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Target resource not found",
            )

        if owner_id != principal.id:
            logger.warning(
                "Cross-resource ownership violation: caller %s attempted access to resource owned by %s",
                principal.id,
                owner_id,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access forbidden: you do not have ownership of this resource",
            )

        return principal

    return _ownership_checker


class SecurityContextMiddleware(BaseHTTPMiddleware):
    """ASGI Middleware ensuring that request security context is isolated per request.

    - Initializes request-scoped contextvar.
    - Synchronizes request.state.principal with contextvar.
    - Guarantees complete cleanup in finally block so connection pools and worker threads
      cannot retain identity across requests.
    """

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        principal = getattr(request.state, "principal", None)
        token = set_security_context(principal)
        try:
            response = await call_next(request)
            return response
        finally:
            reset_security_context(token)


class MockPrincipalProvider:
    """Mock principal factory for integration tests and development."""

    @staticmethod
    def create(
        user_id: Optional[UUID] = None,
        email: str = "test.user@psychhub.example",
        account_status: AccountStatusEnum = AccountStatusEnum.ACTIVE,
        roles: Optional[List[str]] = None,
        permissions: Optional[Set[str]] = None,
        tenant_id: Optional[UUID] = None,
    ) -> AuthenticatedPrincipal:
        import uuid

        return AuthenticatedPrincipal(
            id=user_id or uuid.uuid4(),
            email=email,
            account_status=account_status,
            roles=roles or ["client"],
            permissions=permissions or set(),
            is_email_verified=True,
            is_phone_verified=True,
            tenant_id=tenant_id,
        )
