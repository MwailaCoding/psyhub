"""
Canonical System Roles and Granular RBAC Permissions Registry.

Contract: contracts.auth.principal.v1 (Contract 2 / B1-CON-02)
Governing Specifications:
- Wave 1 Group B Deliverable 10 (Authorization & Access Control Matrix)
- Shared Contract Catalogue §10.2

Defines:
- 11 Canonical System Roles: client, professional, support_agent, moderator, compliance_officer,
  clinical_director, safeguarding_officer, safeguarding_lead, financial_controller,
  platform_admin, super_admin.
- ROLE_PERMISSIONS_MAP: Code-defined granular permission registry.
- Permission resolution functions for multi-role principals.
"""

from __future__ import annotations

from enum import Enum
from types import MappingProxyType
from typing import Iterable, Set


class SystemRole(str, Enum):
    """Authoritative canonical system roles across PsychHub."""

    CLIENT = "client"
    PROFESSIONAL = "professional"
    SUPPORT_AGENT = "support_agent"
    MODERATOR = "moderator"
    COMPLIANCE_OFFICER = "compliance_officer"
    CLINICAL_DIRECTOR = "clinical_director"
    SAFEGUARDING_OFFICER = "safeguarding_officer"
    SAFEGUARDING_LEAD = "safeguarding_lead"
    FINANCIAL_CONTROLLER = "financial_controller"
    PLATFORM_ADMIN = "platform_admin"
    SUPER_ADMIN = "super_admin"


# Set of canonical system role strings
CANONICAL_ROLES: frozenset[str] = frozenset(role.value for role in SystemRole)

# Code-Defined Permission Registry conforming to domain:action[:scope] taxonomy
ROLE_PERMISSIONS_MAP: MappingProxyType[str, frozenset[str]] = MappingProxyType({
    SystemRole.CLIENT.value: frozenset({
        "identity:read:self",
        "profile:read:self",
        "profile:write:self",
        "session:manage:self",
        "intake:submit:self",
        "intake:read:self",
        "booking:create:self",
        "booking:read:self",
        "programme:enrol:self",
        "programme:read:enrolled",
        "forum:read",
        "forum:post",
        "safeguarding:report:create",
    }),

    SystemRole.PROFESSIONAL.value: frozenset({
        "identity:read:self",
        "profile:read:self",
        "profile:write:self",
        "session:manage:self",
        "pro_profile:read:self",
        "pro_profile:write:self",
        "service:manage:self",
        "consultation:host:assigned",
        "clinical_note:read:assigned",
        "clinical_note:write:assigned",
        "intake:read:assigned",
        "earnings:read:self",
        "payout:request:self",
        "safeguarding:report:create",
    }),

    SystemRole.SUPPORT_AGENT.value: frozenset({
        "identity:read:non_sensitive",
        "profile:read:public",
        "support_ticket:manage",
        "booking:read:metadata",
    }),

    SystemRole.MODERATOR.value: frozenset({
        "forum:read",
        "forum:moderate",
        "review:moderate",
        "user_flag:review",
    }),

    SystemRole.COMPLIANCE_OFFICER.value: frozenset({
        "pro_app:read:all",
        "pro_app:review",
        "credential:read:all",
        "credential:verify",
        "audit:sensitive_access:create",
    }),

    SystemRole.CLINICAL_DIRECTOR.value: frozenset({
        "pro_app:read:all",
        "pro_app:review",
        "credential:read:all",
        "pro_auth:grant",
        "pro_auth:revoke",
        "pro_auth:restrict",
        "clinical_audit:read",
        "audit:sensitive_access:create",
    }),

    SystemRole.SAFEGUARDING_OFFICER.value: frozenset({
        "safeguarding:read:assigned",
        "safeguarding:write:assigned",
        "safeguarding:note:create",
        "safeguarding:evidence:read:assigned",
    }),

    SystemRole.SAFEGUARDING_LEAD.value: frozenset({
        "safeguarding:read:all",
        "safeguarding:write:all",
        "safeguarding:assign",
        "safeguarding:escalate",
        "safeguarding:evidence:read:all",
        "safeguarding:evidence:write:all",
    }),

    SystemRole.FINANCIAL_CONTROLLER.value: frozenset({
        "finance:ledger:read",
        "finance:commission:configure",
        "payout:batch:approve",
        "finance:audit:read",
    }),

    SystemRole.PLATFORM_ADMIN.value: frozenset({
        "identity:read:all",
        "identity:status:write",
        "role:assign:staff",
        "system:feature_flags:manage",
        "audit:security_events:read",
        # NOTE: Platform admin is strictly barred from clinical notes & safeguarding cases!
    }),

    SystemRole.SUPER_ADMIN.value: frozenset({
        "admin:all",  # Evaluated by principal.has_permission as universal wildcard
        # NOTE: Database PostgreSQL RLS strictly bars super_admin from safeguarding tables!
    }),
})


def resolve_permissions_for_roles(roles: Iterable[str]) -> Set[str]:
    """
    Compute the union of all granular permissions granted by the supplied roles.

    Multi-role identities possess the algebraic union of permissions across all their active roles.
    """
    resolved: set[str] = set()
    for role in roles:
        role_cleaned = role.strip().lower()
        if role_cleaned in ROLE_PERMISSIONS_MAP:
            resolved.update(ROLE_PERMISSIONS_MAP[role_cleaned])
    return resolved


def has_role(principal_roles: Iterable[str], required_roles: Iterable[str]) -> bool:
    """
    Check if a principal possesses at least one of the required roles, or super_admin.
    """
    p_roles = {r.strip().lower() for r in principal_roles}
    if SystemRole.SUPER_ADMIN.value in p_roles:
        return True
    req = {r.strip().lower() for r in required_roles}
    return bool(p_roles & req)


def has_permission(principal_permissions: Iterable[str], required_permission: str) -> bool:
    """
    Check if a principal possesses a specific granular permission, or wildcard 'admin:all'.
    """
    p_perms = set(principal_permissions)
    if "admin:all" in p_perms:
        return True
    return required_permission in p_perms


__all__ = [
    "SystemRole",
    "CANONICAL_ROLES",
    "ROLE_PERMISSIONS_MAP",
    "resolve_permissions_for_roles",
    "has_role",
    "has_permission",
]
