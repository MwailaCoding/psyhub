"""Authentication & Authorization dependencies for FastAPI."""
from __future__ import annotations

from datetime import datetime, timezone, timedelta
from types import MappingProxyType
from typing import Any, Callable, List, Optional, Set, Union
from uuid import UUID

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.api.dependencies.database import get_db
from backend.app.core.contracts.auth import AccountStatusEnum, AuthenticatedPrincipal
from backend.app.core.exceptions import (
    AccountStatusError,
    InvalidCredentialsError,
    PermissionDeniedError,
)
from backend.app.core.security import hash_token
from psychhub_db.core.session import set_transaction_rls_context
from psychhub_db.models.identity import AuthSession, Role, User, UserRole

# Code-Defined Permission Registry matching Group B Deliverable 10
ROLE_PERMISSIONS_MAP = MappingProxyType({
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
    }),
    "professional": frozenset({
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
    "support_agent": frozenset({
        "identity:read:non_sensitive",
        "profile:read:public",
        "support_ticket:manage",
        "booking:read:metadata",
    }),
    "moderator": frozenset({
        "forum:read",
        "forum:moderate",
        "review:moderate",
        "user_flag:review",
    }),
    "compliance_officer": frozenset({
        "pro_app:read:all",
        "pro_app:review",
        "credential:read:all",
        "credential:verify",
        "audit:sensitive_access:create",
        "compliance:all",
    }),
    "credential_verifier": frozenset({
        "pro_app:read:all",
        "pro_app:review",
        "credential:read:all",
        "credential:verify",
        "audit:sensitive_access:create",
        "compliance:all",
    }),
    "clinical_director": frozenset({
        "pro_app:read:all",
        "pro_app:review",
        "credential:read:all",
        "pro_auth:grant",
        "pro_auth:revoke",
        "pro_auth:restrict",
        "clinical_audit:read",
        "audit:sensitive_access:create",
        "compliance:all",
    }),
    "safeguarding_officer": frozenset({
        "safeguarding:read:assigned",
        "safeguarding:write:assigned",
        "safeguarding:note:create",
        "safeguarding:evidence:read:assigned",
    }),
    "safeguarding_lead": frozenset({
        "safeguarding:read:all",
        "safeguarding:write:all",
        "safeguarding:assign",
        "safeguarding:escalate",
        "safeguarding:evidence:read:all",
        "safeguarding:evidence:write:all",
    }),
    "financial_controller": frozenset({
        "finance:ledger:read",
        "finance:commission:configure",
        "payout:batch:approve",
        "finance:audit:read",
    }),
    "finance_manager": frozenset({
        "finance:ledger:read",
        "payout:batch:create",
        "payout:batch:approve",
        "finance:audit:read",
    }),
    "content_moderator": frozenset({
        "forum:read",
        "forum:moderate",
        "review:moderate",
        "user_flag:review",
        "moderation:case:manage",
    }),
    "operations_director": frozenset({
        "admin:operations:read",
        "audit:security_events:read",
        "communication:template:manage",
    }),
    "communications_specialist": frozenset({
        "communication:template:manage",
        "communication:announcement:manage",
    }),
    "complaints_officer": frozenset({
        "complaints:review",
        "support_ticket:manage",
    }),
    "admin": frozenset({
        "identity:read:all",
        "identity:status:write",
        "admin:all",
    }),
    "learner": frozenset({
        "programme:enrol:self",
        "programme:read:enrolled",
    }),
    "platform_admin": frozenset({
        "identity:read:all",
        "identity:status:write",
        "role:assign:staff",
        "admin:all",
    }),
    "super_admin": frozenset({
        "admin:all",
        "compliance:all",
    }),
})


def _ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _extract_token(request: Request, authorization: Optional[str] = None) -> Optional[str]:
    """Extracts session token from cookie 'psychhub_session' or Bearer header."""
    cookie_token = request.cookies.get("psychhub_session")
    if cookie_token:
        return cookie_token.strip()
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return None


def get_current_principal(
    request: Request,
    authorization: Optional[str] = Header(None),
    db: Session = Depends(get_db),
) -> AuthenticatedPrincipal:
    """FastAPI dependency resolving caller identity and roles."""
    token = _extract_token(request, authorization)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "UNAUTHORIZED", "message": "Authentication required."},
            headers={"WWW-Authenticate": "Bearer"},
        )

    t_hash = hash_token(token)
    now = datetime.now(timezone.utc)

    # 1. Lookup session
    stmt = (
        select(AuthSession)
        .where(
            AuthSession.session_token_hash == t_hash,
            AuthSession.is_revoked.is_(False),
            AuthSession.expires_at > now,
        )
    )
    session_row = db.execute(stmt).scalar_one_or_none()

    if not session_row:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_OR_EXPIRED_SESSION", "message": "Active session not found or expired."},
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Check 7-day absolute expiration from session creation
    created_at_utc = (
        session_row.created_at.replace(tzinfo=timezone.utc)
        if session_row.created_at and session_row.created_at.tzinfo is None
        else session_row.created_at
    )
    if created_at_utc and now > created_at_utc + timedelta(days=7):
        session_row.is_revoked = True
        session_row.revoked_at = now
        session_row.revocation_reason = "absolute_expiry"
        db.flush()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "SESSION_EXPIRED", "message": "Session exceeded 7-day absolute lifetime."},
            headers={"WWW-Authenticate": "Bearer"},
        )

    # 2. Lookup user and roles
    user = db.get(User, session_row.user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "USER_NOT_FOUND", "message": "User not found."},
        )

    if user.account_status in ("suspended", "deactivated"):
        raise AccountStatusError(user.account_status)

    # Sliding extension: extend expires_at by 24 hours bounded by 7d absolute ceiling
    created_at_utc = _ensure_utc(session_row.created_at) if session_row.created_at else now
    max_absolute_expiry = created_at_utc + timedelta(days=7)
    session_row.expires_at = min(now + timedelta(hours=24), max_absolute_expiry)
    db.flush()

    # 3. Resolve user roles
    roles_stmt = (
        select(Role.name)
        .join(UserRole, UserRole.role_id == Role.id)
        .where(UserRole.user_id == user.id)
    )
    role_names = [r[0] for r in db.execute(roles_stmt).all()]
    if not role_names:
        role_names = ["client"]

    # 4. Resolve permissions
    resolved_permissions: Set[str] = set()
    for r_name in role_names:
        perms = ROLE_PERMISSIONS_MAP.get(r_name, frozenset())
        resolved_permissions.update(perms)

    principal = AuthenticatedPrincipal(
        id=user.id,
        email=user.email,
        account_status=AccountStatusEnum(user.account_status),
        roles=role_names,
        permissions=resolved_permissions,
        is_email_verified=user.email_verified,
        is_phone_verified=user.phone_verified,
        current_session_id=session_row.id,
    )

    # 5. Propagate authenticated user and role context to PostgreSQL RLS
    set_transaction_rls_context(
        session=db,
        user_id=principal.id,
        role=principal.primary_role,
    )

    return principal


def get_optional_principal(
    request: Request,
    authorization: Optional[str] = Header(None),
    db: Session = Depends(get_db),
) -> Optional[AuthenticatedPrincipal]:
    """FastAPI dependency for endpoints with optional authentication."""
    try:
        return get_current_principal(request, authorization, db)
    except HTTPException:
        return None


def require_active_principal(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
) -> AuthenticatedPrincipal:
    """Enforces that authenticated user has account_status == 'active'."""
    if not principal.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "ACCOUNT_NOT_ACTIVE", "message": "Account must be verified and active."},
        )
    return principal


# Alias for backward/cross-module compatibility
require_active_user = require_active_principal


def require_roles(*roles_args: Union[str, List[str]]) -> Callable[..., AuthenticatedPrincipal]:
    """Dependency factory enforcing at least one matching role."""
    allowed_roles: List[str] = []
    for item in roles_args:
        if isinstance(item, list):
            allowed_roles.extend(item)
        else:
            allowed_roles.append(str(item))

    def _role_checker(
        principal: AuthenticatedPrincipal = Depends(require_active_principal),
    ) -> AuthenticatedPrincipal:
        if principal.has_role("super_admin"):
            return principal
        if not any(principal.has_role(role) for role in allowed_roles):
            raise PermissionDeniedError(f"Operation requires one of roles: {allowed_roles}")
        return principal

    return _role_checker


def require_permissions(*perm_args: Union[str, List[str]]) -> Callable[..., AuthenticatedPrincipal]:
    """Dependency factory enforcing all required permissions."""
    required_permissions: List[str] = []
    for item in perm_args:
        if isinstance(item, list):
            required_permissions.extend(item)
        else:
            required_permissions.append(str(item))

    def _permission_checker(
        principal: AuthenticatedPrincipal = Depends(require_active_principal),
    ) -> AuthenticatedPrincipal:
        for perm in required_permissions:
            if not principal.has_permission(perm):
                raise PermissionDeniedError(f"Missing required permission: {perm}")
        return principal

    return _permission_checker


def require_eligible_therapist_principal(
    principal: AuthenticatedPrincipal = Depends(require_roles(["professional"])),
    db: Session = Depends(get_db),
) -> AuthenticatedPrincipal:
    """FastAPI dependency enforcing professional role, clinical authorization, and active annual subscription."""
    from backend.app.modules.professionals.eligibility import require_eligible_therapist

    require_eligible_therapist(
        db,
        user_id=principal.id,
        for_share=True,
        action_description="access therapist commercial capabilities",
    )
    return principal
