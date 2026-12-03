"""
PsychHub Backend Database Integration Package (Specialist Agent A03).

Integrates the independent psychhub_db package into the FastAPI backend through
its supported public interfaces without duplicating ORM models, migration history,
or Alembic configuration.
"""

from __future__ import annotations

from backend.app.core.database.dependencies import (
    DefaultDatabaseSessionProvider,
    default_session_provider,
    get_async_db,
    get_db,
    get_db_session,
    get_read_only_db,
    get_rls_db,
    get_rls_db_session,
)
from backend.app.core.database.engine import (
    DatabaseSettings,
    _create_engine,
    _dispose_engine,
    _get_engine,
    dispose_backend_engine,
    ensure_windows_libpq,
    get_async_engine,
    get_backend_engine,
    get_db_package_settings,
    init_engine_from_settings,
    set_backend_engine,
    verify_database_connection,
)
from backend.app.core.database.listeners import (
    initialize_connection_on_connect,
    register_pool_listeners,
    sanitize_connection_on_checkin,
)
from backend.app.core.database.rls import (
    GUC_ROLE,
    GUC_TENANT_ID,
    GUC_USER_ID,
    clear_session_rls_context,
    get_current_rls_gucs,
    set_session_rls_context,
    set_transaction_rls_context,
)
from backend.app.core.database.session import (
    SessionLocal,
    get_session_factory,
    transaction_context,
    transactional_rls_context,
)
from backend.app.core.database.transactions import (
    db_error_boundary,
    savepoint,
    transactional,
    translate_db_exception,
)

__all__ = [
    # Engine & Pool Lifecycle
    "DatabaseSettings",
    "ensure_windows_libpq",
    "get_db_package_settings",
    "init_engine_from_settings",
    "get_backend_engine",
    "set_backend_engine",
    "dispose_backend_engine",
    "verify_database_connection",
    "get_async_engine",
    "register_pool_listeners",
    "sanitize_connection_on_checkin",
    "initialize_connection_on_connect",
    "_create_engine",
    "_get_engine",
    "_dispose_engine",
    # Session & Context Managers
    "SessionLocal",
    "get_session_factory",
    "transaction_context",
    "transactional_rls_context",
    # FastAPI Dependencies & Session Provider
    "get_db",
    "get_rls_db",
    "get_read_only_db",
    "get_db_session",
    "get_rls_db_session",
    "get_async_db",
    "DefaultDatabaseSessionProvider",
    "default_session_provider",
    # RLS Context Propagation (A05 Coordination)
    "GUC_USER_ID",
    "GUC_ROLE",
    "GUC_TENANT_ID",
    "set_transaction_rls_context",
    "set_session_rls_context",
    "clear_session_rls_context",
    "get_current_rls_gucs",
    # Transaction Boundary Helpers & Error Translation
    "transactional",
    "savepoint",
    "translate_db_exception",
    "db_error_boundary",
]
