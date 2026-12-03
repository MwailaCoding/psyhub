"""Database integration and RLS propagation public interfaces."""

from app.core.database.dependencies import (
    DatabaseSessionProviderProtocol,
    TransactionContextProtocol,
    get_async_db,
    get_db,
    get_db_session,
    get_read_only_db,
    get_rls_db,
    transaction_context,
    transactional,
    transactional_rls_context,
)
from app.core.database.rls import (
    GUC_ROLE,
    GUC_TENANT_ID,
    GUC_USER_ID,
    clear_session_rls_context,
    get_current_rls_gucs,
    set_session_rls_context,
)
from psychhub_db.core.session import SessionLocal, set_transaction_rls_context

__all__ = [
    "SessionLocal",
    "DatabaseSessionProviderProtocol",
    "TransactionContextProtocol",
    "get_db",
    "get_db_session",
    "get_rls_db",
    "get_read_only_db",
    "get_async_db",
    "transaction_context",
    "transactional_rls_context",
    "transactional",
    "GUC_ROLE",
    "GUC_TENANT_ID",
    "GUC_USER_ID",
    "clear_session_rls_context",
    "get_current_rls_gucs",
    "set_session_rls_context",
    "set_transaction_rls_context",
]
