"""Role-Based Access Control (RBAC) & PostgreSQL Row-Level Security (RLS) Service.

Fulfills requirements F13 through F17:
- F13_RBAC_MULTI_ROLE: Assign and manage multiple roles per identity via user_roles.
- F14_RBAC_PERMISSION_EVAL: Dynamic in-memory permission evaluation (ROLE_PERMISSION_MAP, default-deny).
- F15_RBAC_PRO_ZERO_PRIV: Professional zero-privilege invariant: possessing role 'professional'
  does NOT confer practice permissions without an active verified authorization.
- F16_RLS_GUC_INJECTION: Transaction-local PostgreSQL RLS context injection (app.current_user_id, app.current_role).
- F17_RLS_CONN_CLEANUP: Connection pool checkin hook resetting session GUC variables.
"""

from __future__ import annotations

import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from types import MappingProxyType
from typing import Any, Generator, Iterable, Optional, Set

from sqlalchemy import Engine, event, func, select, text
from sqlalchemy.orm import Session

from psychhub_db.models.identity import Role, User, UserRole
from psychhub_db.models.professionals import ProfessionalAuthorization, ProfessionalProfile


# =============================================================================
# Custom RBAC Exceptions
# =============================================================================


class RBACError(Exception):
    """Base exception for RBAC and authorization errors."""

    def __init__(self, message: str, status_code: int = 403, code: str = "RBAC_ERROR"):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


class PermissionDeniedError(RBACError):
    """Raised when an identity lacks a required permission (HTTP 403)."""

    def __init__(
        self,
        message: str = "Permission denied: caller lacks required capability.",
        status_code: int = 403,
        code: str = "PERMISSION_DENIED",
    ):
        super().__init__(message=message, status_code=status_code, code=code)


class RoleNotFoundError(RBACError):
    """Raised when a specified role does not exist in the database (HTTP 404)."""

    def __init__(
        self,
        message: str = "Role not found.",
        status_code: int = 404,
        code: str = "ROLE_NOT_FOUND",
    ):
        super().__init__(message=message, status_code=status_code, code=code)


class DuplicateRoleError(RBACError):
    """Raised when attempting to assign a role that is already assigned to the user (HTTP 409)."""

    def __init__(
        self,
        message: str = "Role is already assigned to this user.",
        status_code: int = 409,
        code: str = "DUPLICATE_ROLE_ASSIGNMENT",
    ):
        super().__init__(message=message, status_code=status_code, code=code)


class ProfessionalNotAuthorizedError(RBACError):
    """Raised when a practitioner attempts practice actions without verified authorization (HTTP 403)."""

    def __init__(
        self,
        message: str = "Professional practitioner does not have an active verified practice authorization.",
        status_code: int = 403,
        code: str = "PROFESSIONAL_NOT_AUTHORIZED",
    ):
        super().__init__(message=message, status_code=status_code, code=code)


# =============================================================================
# Canonical System Roles & Authoritative Granular Permission Registry
# =============================================================================

# 10 Canonical System Roles + Approved Aliases
CANONICAL_ROLES: frozenset[str] = frozenset({
    "super_admin",
    "admin",
    "safeguarding_officer",
    "compliance_officer",
    "support_agent",
    "content_moderator",
    "finance_manager",
    "professional",
    "client",
    "learner",
})

# Code-Defined Permission Registry conforming to BE-WS02 and Deliverable 10 specifications
_RAW_ROLE_PERMISSION_MAP: dict[str, frozenset[str]] = {
    # 1. Standard platform client
    "client": frozenset({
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
        "services:browse",
        "professionals:search",
    }),
    # 2. Registered professional practitioner (clinical privileges require formal authorization)
    "professional": frozenset({
        "identity:read:self",
        "profile:read:self",
        "profile:write:self",
        "session:manage:self",
        "pro_profile:read:self",
        "pro_profile:write:self",
        "service:manage:self",
        "services:manage",
        "availability:manage",
        "bookings:read_assigned",
        "clinical_note:read:assigned",
        "clinical_note:write:assigned",
        "intake:read:assigned",
        "earnings:read:self",
        "payout:request:self",
        "safeguarding:report:create",
    }),
    # 3. Super administrator (universal access, barring PostgreSQL RLS restrictive safeguarding)
    "super_admin": frozenset({
        "*",
        "admin:all",
        "identity:read:all",
        "identity:status:write",
        "role:assign:all",
        "system:feature_flags:manage",
        "audit:all",
    }),
    # 4. Operational platform administrator (strictly barred from clinical notes & safeguarding cases)
    "admin": frozenset({
        "identity:read:all",
        "identity:status:write",
        "role:assign:staff",
        "system:feature_flags:manage",
        "audit:security_events:read",
        "admin:users:manage",
        "admin:roles:assign",
        "admin:audit:view",
        "admin:system:configure",
    }),
    # 5. Safeguarding investigator / lead
    "safeguarding_officer": frozenset({
        "safeguarding:read:assigned",
        "safeguarding:write:assigned",
        "safeguarding:note:create",
        "safeguarding:evidence:read:assigned",
        "safeguarding:read:all",
        "safeguarding:write:all",
        "safeguarding:assign",
        "safeguarding:escalate",
        "safeguarding:evidence:read:all",
        "safeguarding:evidence:write:all",
        "crisis:intervene",
    }),
    # 6. Compliance & credential verification specialist
    "compliance_officer": frozenset({
        "pro_app:read:all",
        "pro_app:review",
        "credential:read:all",
        "credential:verify",
        "audit:sensitive_access:create",
        "admin:professionals:read_applications",
        "admin:professionals:verify_license",
        "admin:credentials:view_private_documents",
        "admin:authorizations:issue",
        "admin:authorizations:restrict",
        "admin:authorizations:suspend",
        "admin:authorizations:revoke",
    }),
    # 7. Customer support agent
    "support_agent": frozenset({
        "identity:read:non_sensitive",
        "profile:read:public",
        "support_ticket:manage",
        "booking:read:metadata",
    }),
    # 8. Content & community moderator
    "content_moderator": frozenset({
        "forum:read",
        "forum:moderate",
        "review:moderate",
        "user_flag:review",
        "programme:review",
    }),
    # 9. Finance manager / controller
    "finance_manager": frozenset({
        "finance:ledger:read",
        "finance:commission:configure",
        "payout:batch:approve",
        "finance:audit:read",
        "earnings:read:all",
    }),
    # 10. Educational learner
    "learner": frozenset({
        "programme:enrol:self",
        "programme:read:enrolled",
        "programme:progress:write",
        "courses:enroll",
    }),
}

# Alias mappings for terminology compatibility across specifications
_RAW_ROLE_PERMISSION_MAP["platform_admin"] = _RAW_ROLE_PERMISSION_MAP["admin"]
_RAW_ROLE_PERMISSION_MAP["moderator"] = _RAW_ROLE_PERMISSION_MAP["content_moderator"]
_RAW_ROLE_PERMISSION_MAP["financial_controller"] = _RAW_ROLE_PERMISSION_MAP["finance_manager"]
_RAW_ROLE_PERMISSION_MAP["safeguarding_lead"] = _RAW_ROLE_PERMISSION_MAP["safeguarding_officer"]
_RAW_ROLE_PERMISSION_MAP["credential_verifier"] = frozenset({
    "admin:professionals:read_applications",
    "admin:professionals:verify_license",
    "admin:credentials:view_private_documents",
    "admin:applications:request_changes",
    "credential:read:all",
    "credential:verify",
})
_RAW_ROLE_PERMISSION_MAP["clinical_director"] = frozenset({
    "pro_app:read:all",
    "pro_app:review",
    "credential:read:all",
    "pro_auth:grant",
    "pro_auth:revoke",
    "pro_auth:restrict",
    "clinical_audit:read",
    "audit:sensitive_access:create",
})
_RAW_ROLE_PERMISSION_MAP["supervisor"] = _RAW_ROLE_PERMISSION_MAP["clinical_director"]

# Immutable public mapping proxy
ROLE_PERMISSION_MAP: MappingProxyType[str, frozenset[str]] = MappingProxyType(_RAW_ROLE_PERMISSION_MAP)


# =============================================================================
# Authenticated Principal Dataclass
# =============================================================================


@dataclass(frozen=True)
class AuthenticatedPrincipal:
    """Canonical representation of an authenticated user with evaluated capabilities."""

    user_id: uuid.UUID
    email: str
    account_status: str
    roles: frozenset[str]
    permissions: frozenset[str]

    def has_permission(self, permission: str) -> bool:
        """Evaluates whether the principal possesses a specific permission (with wildcard support)."""
        if "*" in self.permissions or "admin:all" in self.permissions:
            return True
        return permission in self.permissions

    def has_role(self, role: str) -> bool:
        """Checks if the principal possesses a given role."""
        return role in self.roles

    def has_any_role(self, roles: Iterable[str]) -> bool:
        """Checks if the principal possesses at least one of the specified roles."""
        return any(r in self.roles for r in roles)

    def is_active(self) -> bool:
        """Checks whether the principal's account status is active."""
        return self.account_status == "active"


# =============================================================================
# Role Assignment & Query Service
# =============================================================================


def assign_role_to_user(
    session: Session,
    user_id: uuid.UUID,
    role_name: str,
    assigned_by_user_id: Optional[uuid.UUID] = None,
) -> UserRole:
    """Assigns a role to an identity.

    Fulfills F13_RBAC_MULTI_ROLE: Supports multiple roles per identity,
    enforces unique constraint per (user_id, role_id).
    """
    normalized_role = role_name.strip().lower()

    # Query role
    role = session.execute(
        select(Role).where(func.lower(Role.name) == normalized_role)
    ).scalar_one_or_none()

    if not role:
        # Check if it's a known canonical role; if so, create it idempotently
        if normalized_role in CANONICAL_ROLES or normalized_role in _RAW_ROLE_PERMISSION_MAP:
            role = Role(
                id=uuid.uuid4(),
                name=normalized_role,
                description=f"System role {normalized_role}",
                is_system_role=True,
                created_at=datetime.now(timezone.utc),
            )
            session.add(role)
            session.flush()
        else:
            raise RoleNotFoundError(f"Role '{role_name}' does not exist.")

    # Check for existing assignment
    existing = session.execute(
        select(UserRole).where(
            UserRole.user_id == user_id,
            UserRole.role_id == role.id,
        )
    ).scalar_one_or_none()

    if existing:
        raise DuplicateRoleError(f"Role '{normalized_role}' is already assigned to user {user_id}.")

    user_role = UserRole(
        id=uuid.uuid4(),
        user_id=user_id,
        role_id=role.id,
        assigned_at=datetime.now(timezone.utc),
        assigned_by_user_id=assigned_by_user_id,
    )
    session.add(user_role)
    session.flush()
    return user_role


def revoke_role_from_user(session: Session, user_id: uuid.UUID, role_name: str) -> bool:
    """Revokes a role assignment from an identity."""
    normalized_role = role_name.strip().lower()
    role = session.execute(
        select(Role).where(func.lower(Role.name) == normalized_role)
    ).scalar_one_or_none()

    if not role:
        return False

    user_role = session.execute(
        select(UserRole).where(
            UserRole.user_id == user_id,
            UserRole.role_id == role.id,
        )
    ).scalar_one_or_none()

    if user_role:
        session.delete(user_role)
        session.flush()
        return True
    return False


def get_user_roles(session: Session, user_id: uuid.UUID) -> frozenset[str]:
    """Retrieves all active roles assigned to a user."""
    role_names = session.execute(
        select(Role.name)
        .join(UserRole, UserRole.role_id == Role.id)
        .where(UserRole.user_id == user_id)
    ).scalars().all()
    return frozenset(role_names)


# =============================================================================
# Permission Resolution & Default-Deny Evaluation
# =============================================================================


def evaluate_permissions(session: Session, user_id: uuid.UUID) -> frozenset[str]:
    """Resolves the union of granular permissions across all roles assigned to an identity.

    Fulfills F14_RBAC_PERMISSION_EVAL: Default-deny if user has no assigned roles.
    """
    roles = get_user_roles(session, user_id)
    if not roles:
        return frozenset()

    permissions: set[str] = set()
    for role_name in roles:
        role_perms = ROLE_PERMISSION_MAP.get(role_name, frozenset())
        permissions.update(role_perms)

    if "super_admin" in roles:
        permissions.add("*")
        permissions.add("admin:all")

    return frozenset(permissions)


def has_permission(session: Session, user_id: uuid.UUID, required_permission: str) -> bool:
    """Evaluates whether an identity possesses a specific permission token (default-deny)."""
    user_permissions = evaluate_permissions(session, user_id)
    if "*" in user_permissions or "admin:all" in user_permissions:
        return True
    return required_permission in user_permissions


def check_permission(session: Session, user_id: uuid.UUID, required_permission: str) -> None:
    """Asserts that an identity possesses a specific capability; raises PermissionDeniedError otherwise."""
    if not has_permission(session, user_id, required_permission):
        raise PermissionDeniedError(
            f"Permission denied: caller lacks required capability '{required_permission}'."
        )


def get_authenticated_principal(session: Session, user: User) -> AuthenticatedPrincipal:
    """Constructs an AuthenticatedPrincipal with fully resolved roles and permissions."""
    roles = get_user_roles(session, user.id)
    permissions = evaluate_permissions(session, user.id)
    return AuthenticatedPrincipal(
        user_id=user.id,
        email=user.email,
        account_status=user.account_status,
        roles=roles,
        permissions=permissions,
    )


# =============================================================================
# Professional Role Zero-Privilege Invariant
# =============================================================================


def can_practice(session: Session, user_id: uuid.UUID) -> bool:
    """Enforces the Professional Zero-Privilege Invariant (F15_RBAC_PRO_ZERO_PRIV).

    Merely possessing the 'professional' role does NOT confer clinical practice privileges.
    A practitioner must have an active, verified ProfessionalAuthorization record
    with authorization_status == 'authorized' and expires_at > now().
    """
    roles = get_user_roles(session, user_id)
    if "professional" not in roles:
        return False

    # Look up professional profile
    profile = session.execute(
        select(ProfessionalProfile).where(ProfessionalProfile.user_id == user_id)
    ).scalar_one_or_none()

    if not profile:
        return False

    # Look up professional authorization
    auth = session.execute(
        select(ProfessionalAuthorization).where(
            ProfessionalAuthorization.professional_profile_id == profile.id
        )
    ).scalar_one_or_none()

    if not auth:
        return False

    now = datetime.now(timezone.utc)
    expires_at = auth.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    return auth.authorization_status == "authorized" and expires_at > now


def assert_can_practice(session: Session, user_id: uuid.UUID) -> None:
    """Asserts that a practitioner holds a verified and unexpired practice authorization.

    Raises ProfessionalNotAuthorizedError (HTTP 403) if authorization is missing or inactive.
    """
    if not can_practice(session, user_id):
        raise ProfessionalNotAuthorizedError(
            "Professional practitioner has not received verified practice authorization or authorization has expired."
        )


# =============================================================================
# Transaction-Local PostgreSQL Row-Level Security (RLS) Context Injection
# =============================================================================


def set_transaction_rls_context(
    session: Session,
    user_id: Optional[uuid.UUID | str] = None,
    role: Optional[str] = None,
    tenant_id: Optional[str] = None,
) -> None:
    """Injects transaction-local PostgreSQL session GUCs for RLS policy enforcement.

    Fulfills F16_RLS_GUC_INJECTION:
    Uses 'SELECT set_config(name, val, true)' or 'SET LOCAL' to guarantee variables
    are bound strictly to the current transaction and discard automatically on commit/rollback.
    """
    bind = session.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        if user_id is not None:
            session.execute(
                text("SELECT set_config('app.current_user_id', :uid, true);"),
                {"uid": str(user_id)},
            )
        else:
            session.execute(text("SELECT set_config('app.current_user_id', '', true);"))

        if role is not None:
            session.execute(
                text("SELECT set_config('app.current_role', :role, true);"),
                {"role": str(role)},
            )
        else:
            session.execute(text("SELECT set_config('app.current_role', '', true);"))

        if tenant_id is not None:
            session.execute(
                text("SELECT set_config('app.current_tenant_id', :tid, true);"),
                {"tid": str(tenant_id)},
            )


def reset_transaction_rls_context(session: Session) -> None:
    """Clears all session variables explicitly."""
    bind = session.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        session.execute(text("RESET ALL;"))


@contextmanager
def rls_context(
    session: Session,
    user_id: Optional[uuid.UUID | str] = None,
    role: Optional[str] = None,
    tenant_id: Optional[str] = None,
) -> Generator[Session, None, None]:
    """Context manager for executing database operations with transaction-scoped RLS context."""
    set_transaction_rls_context(session, user_id=user_id, role=role, tenant_id=tenant_id)
    try:
        yield session
    finally:
        # PostgreSQL automatically discards SET LOCAL variables on transaction commit/rollback
        pass


# =============================================================================
# Connection Pool Checkin Cleanup Hook (F17_RLS_CONN_CLEANUP)
# =============================================================================


def register_pool_cleanup(engine: Engine) -> None:
    """Registers an event listener on the connection pool to execute 'RESET ALL;' on checkin.

    Fulfills F17_RLS_CONN_CLEANUP: Guarantees no context leakage across pooled connections.
    """
    @event.listens_for(engine, "checkin")
    def _reset_on_checkin(dbapi_connection: Any, connection_record: Any) -> None:
        try:
            cursor = dbapi_connection.cursor()
            cursor.execute("RESET ALL;")
            cursor.close()
        except Exception:
            pass
