"""PostgreSQL Row-Level Security (RLS) Context Propagation Adapter.

Features:
- Transaction-local GUC binding via set_config(..., is_local=true)
- Verified against actual psychhub_db RLS policies:
    * app.current_user_id
    * app.current_role
    * app.current_tenant_id
- Default-deny semantics: Missing context sets empty values, blocking access under RLS
- Safe pool cleanup: Works alongside psychhub_db connection pool listeners
"""

from __future__ import annotations

import logging
from typing import Dict, Optional
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.security.context import AuthenticatedPrincipal

logger = logging.getLogger(__name__)

# Verified RLS GUC names defined in psychhub_db
GUC_USER_ID = "app.current_user_id"
GUC_ROLE = "app.current_role"
GUC_TENANT_ID = "app.current_tenant_id"


def set_session_rls_context(
    session: Session,
    principal: Optional[AuthenticatedPrincipal] = None,
    override_role: Optional[str] = None,
) -> None:
    """Propagate authenticated identity into transaction-local PostgreSQL settings.

    Uses set_config(name, value, is_local=true).
    Invariants:
    1. Transaction-local: Automatically reverts upon COMMIT or ROLLBACK.
    2. Default-deny: If principal is None, empty strings are set so RLS policies deny access.
    3. Safe parameter binding: Uses SQLAlchemy parameterized queries to prevent SQL injection.
    """
    bind = session.get_bind()
    dialect_name = bind.dialect.name if bind else "postgresql"

    # For SQLite or non-PostgreSQL engines in basic unit tests, safely no-op
    if dialect_name != "postgresql":
        return

    user_id_str = ""
    role_str = ""
    tenant_id_str = ""

    if principal is not None:
        user_id_str = str(principal.id)
        tenant_id_str = str(principal.tenant_id) if principal.tenant_id else ""

        if override_role:
            if principal.has_role(override_role):
                role_str = override_role
            else:
                logger.warning(
                    "Principal %s attempted to use role %s not assigned in %s",
                    principal.id,
                    override_role,
                    principal.roles,
                )
                role_str = ""
        elif principal.roles:
            role_str = principal.roles[0]

    stmt = text(
        f"SELECT "
        f"set_config('{GUC_USER_ID}', :user_id, true), "
        f"set_config('{GUC_ROLE}', :role, true), "
        f"set_config('{GUC_TENANT_ID}', :tenant_id, true)"
    )

    session.execute(
        stmt,
        {
            "user_id": user_id_str,
            "role": role_str,
            "tenant_id": tenant_id_str,
        },
    )


def clear_session_rls_context(session: Session) -> None:
    """Clear transaction-local RLS context variables explicitly."""
    bind = session.get_bind()
    if bind and bind.dialect.name == "postgresql":
        stmt = text(
            f"SELECT "
            f"set_config('{GUC_USER_ID}', '', true), "
            f"set_config('{GUC_ROLE}', '', true), "
            f"set_config('{GUC_TENANT_ID}', '', true)"
        )
        session.execute(stmt)


def get_current_rls_gucs(session: Session) -> Dict[str, str]:
    """Inspect current values of RLS GUCs in the active session transaction (for testing/diagnostics)."""
    bind = session.get_bind()
    if not bind or bind.dialect.name != "postgresql":
        return {GUC_USER_ID: "", GUC_ROLE: "", GUC_TENANT_ID: ""}

    stmt = text(
        f"SELECT "
        f"current_setting('{GUC_USER_ID}', true) AS user_id, "
        f"current_setting('{GUC_ROLE}', true) AS role, "
        f"current_setting('{GUC_TENANT_ID}', true) AS tenant_id"
    )
    result = session.execute(stmt).mappings().first()
    if result:
        return {
            GUC_USER_ID: result["user_id"] or "",
            GUC_ROLE: result["role"] or "",
            GUC_TENANT_ID: result["tenant_id"] or "",
        }
    return {GUC_USER_ID: "", GUC_ROLE: "", GUC_TENANT_ID: ""}
