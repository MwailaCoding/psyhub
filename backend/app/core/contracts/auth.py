"""Contract 2: Authenticated Principal & Authorization Protocol (v1.0.0)."""
from __future__ import annotations

from enum import Enum
from typing import Any, Callable, List, Optional, Protocol, Set, runtime_checkable
from uuid import UUID
from pydantic import BaseModel, Field


class AccountStatusEnum(str, Enum):
    PENDING_VERIFICATION = "pending_verification"
    ACTIVE = "active"
    SUSPENDED = "suspended"
    DEACTIVATED = "deactivated"


class AuthenticatedPrincipal(BaseModel):
    """Canonical authenticated user context passed across request lifecycles."""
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
        return self.account_status == AccountStatusEnum.ACTIVE

    @property
    def user_id(self) -> UUID:
        return self.id

    @property
    def session_id(self) -> Optional[UUID]:
        return self.current_session_id

    @property
    def email_verified(self) -> bool:
        return self.is_email_verified

    @property
    def primary_role(self) -> str:
        priority_hierarchy = [
            "super_admin",
            "platform_admin",
            "clinical_director",
            "safeguarding_lead",
            "compliance_officer",
            "financial_controller",
            "finance_manager",
            "operations_director",
            "safeguarding_officer",
            "credential_verifier",
            "complaints_officer",
            "content_moderator",
            "moderator",
            "communications_specialist",
            "support_agent",
            "professional",
            "client",
        ]
        for priority_role in priority_hierarchy:
            if priority_role in self.roles:
                return priority_role
        return self.roles[0] if self.roles else "client"

    def has_role(self, role_name: str) -> bool:
        return role_name in self.roles

    def has_permission(self, permission_name: str) -> bool:
        return permission_name in self.permissions or "admin:all" in self.permissions or "compliance:all" in self.permissions


@runtime_checkable
class IAuthorizationService(Protocol):
    """Protocol for dependency-injected authorization checks."""

    def require_active_principal(self) -> Callable[..., AuthenticatedPrincipal]:
        """FastAPI dependency requiring active verified principal."""
        ...

    def require_roles(self, allowed_roles: List[str]) -> Callable[..., AuthenticatedPrincipal]:
        """FastAPI dependency requiring at least one specified role."""
        ...

    def require_permissions(self, required_permissions: List[str]) -> Callable[..., AuthenticatedPrincipal]:
        """FastAPI dependency requiring all specified permissions."""
        ...
