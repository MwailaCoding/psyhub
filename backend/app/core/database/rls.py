"""
PostgreSQL Row-Level Security (RLS) Context Propagation Module.

Coordinates with Specialist Agent A05 (Security Context & Principal DI) and
the authoritative psychhub_db package to enforce:
1. Transaction-local GUC binding via parameterized set_config(..., is_local=true):
   - app.current_user_id
   - app.current_role
   - app.current_tenant_id
2. Strict default-deny semantics: Missing or unauthenticated context sets empty
   strings (""), causing RLS policies using NULLIF(current_setting(...), '') to deny access.
3. Role override validation: Verifies principal actually holds the requested role before binding.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from psychhub_db.core.session import set_transaction_rls_context as _db_set_transaction_rls_context

logger = logging.getLogger(__name__)

# Canonical RLS GUC names defined in psychhub_db
GUC_USER_ID = "app.current_user_id"
GUC_ROLE = "app.current_role"
GUC_TENANT_ID = "app.current_tenant_id"


def _resolve_active_context_principal() -> Optional[Any]:
    """Attempt to resolve request-scoped AuthenticatedPrincipal from A05's ContextVar if active."""
    try:
        from app.core.security.context import get_security_context
        return get_security_context()
    except Exception:
        return None


def set_transaction_rls_context(
    session: Session,
    user_id: Optional[UUID | str] = None,
    role: Optional[str] = None,
    tenant_id: Optional[UUID | str] = None,
) -> None:
    """
    Execute transaction-local configuration setters for PostgreSQL Row-Level Security.
    Uses PostgreSQL's set_config(name, value, is_local=true) with parameterized bindings.
    """
    _db_set_transaction_rls_context(
        session=session,
        user_id=user_id,
        role=role,
        tenant_id=tenant_id,
    )


def set_session_rls_context(
    session: Session,
    principal: Optional[Any] = None,
    override_role: Optional[str] = None,
    user_id: Optional[UUID | str] = None,
    role: Optional[str] = None,
    tenant_id: Optional[UUID | str] = None,
) -> None:
    """
    Propagate authenticated principal or explicit identity claims into transaction-local RLS GUCs.

    Invariants:
    1. Transaction-local (is_local=true): Reverts automatically upon COMMIT or ROLLBACK.
    2. Default-deny: If principal and explicit claims are None, sets empty strings ("")
       so PostgreSQL RLS policies deny access (0 rows).
    3. Role verification: If override_role is supplied alongside a principal, verifies the
       principal possesses that role; otherwise sets role to "" and logs a warning.
    """
    bind = session.get_bind()
    dialect_name = bind.dialect.name if bind else "postgresql"
    if dialect_name != "postgresql":
        return

    resolved_principal = principal
    if resolved_principal is None and user_id is None and role is None and tenant_id is None:
        resolved_principal = _resolve_active_context_principal()

    resolved_user_id = str(user_id) if user_id is not None else ""
    resolved_role = str(role) if role is not None else ""
    resolved_tenant_id = str(tenant_id) if tenant_id is not None else ""

    if resolved_principal is not None:
        if not resolved_user_id and getattr(resolved_principal, "id", None) is not None:
            resolved_user_id = str(resolved_principal.id)
        if not resolved_tenant_id and getattr(resolved_principal, "tenant_id", None) is not None:
            resolved_tenant_id = str(resolved_principal.tenant_id)

        if override_role is not None:
            has_role_fn = getattr(resolved_principal, "has_role", None)
            roles_list = getattr(resolved_principal, "roles", []) or []
            is_authorized_role = (
                has_role_fn(override_role)
                if callable(has_role_fn)
                else (override_role in roles_list)
            )
            if is_authorized_role:
                resolved_role = str(override_role)
            else:
                logger.warning(
                    "Principal %s attempted to activate unassigned RLS role '%s' (assigned: %s)",
                    getattr(resolved_principal, "id", "unknown"),
                    override_role,
                    roles_list,
                )
                resolved_role = ""
        elif not resolved_role:
            primary = getattr(resolved_principal, "primary_role", None)
            roles_list = getattr(resolved_principal, "roles", []) or []
            if primary:
                resolved_role = str(primary)
            elif roles_list:
                resolved_role = str(roles_list[0])

    _db_set_transaction_rls_context(
        session=session,
        user_id=resolved_user_id,
        role=resolved_role,
        tenant_id=resolved_tenant_id,
    )


def clear_session_rls_context(session: Session) -> None:
    """Explicitly clear transaction-local RLS context variables to empty strings."""
    _db_set_transaction_rls_context(
        session=session,
        user_id="",
        role="",
        tenant_id="",
    )


def get_current_rls_gucs(session: Session) -> Dict[str, str]:
    """Inspect current values of RLS GUCs in the active session transaction."""
    bind = session.get_bind()
    if not bind or bind.dialect.name != "postgresql":
        return {GUC_USER_ID: "", GUC_ROLE: "", GUC_TENANT_ID: ""}

    stmt = text(
        f"SELECT "
        f"current_setting('{GUC_USER_ID}', true) AS user_id, "
        f"current_setting('{GUC_ROLE}', true) AS role, "
        f"current_setting('{GUC_TENANT_ID}', true) AS tenant_id"
    )
    row = session.execute(stmt).mappings().first()
    if row:
        return {
            GUC_USER_ID: row["user_id"] or "",
            GUC_ROLE: row["role"] or "",
            GUC_TENANT_ID: row["tenant_id"] or "",
        }
    return {GUC_USER_ID: "", GUC_ROLE: "", GUC_TENANT_ID: ""}


__all__ = [
    "GUC_USER_ID",
    "GUC_ROLE",
    "GUC_TENANT_ID",
    "set_transaction_rls_context",
    "set_session_rls_context",
    "clear_session_rls_context",
    "get_current_rls_gucs",
]
