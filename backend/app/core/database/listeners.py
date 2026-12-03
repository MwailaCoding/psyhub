"""
Database Connection Pool Lifecycle Listeners.

Wraps and exposes psychhub_db's connection pool event hooks for:
1. Baseline connection initialization (UTC timezone, UTF-8 encoding).
2. Connection checkin sanitization (rollback dangling state, autocommit RESET ALL, clear RLS GUCs).
3. Automatic connection invalidation on sanitization failure to prevent pool poisoning.
"""

from __future__ import annotations

import logging
from typing import Any
from sqlalchemy import Engine

from psychhub_db.core.engine import register_pool_listeners as _register_db_pool_listeners

logger = logging.getLogger(__name__)


def sanitize_connection_on_checkin(dbapi_connection: Any, connection_record: Any) -> None:
    """
    Sanitize physical DBAPI connection state upon return to the pool.
    Executes rollback, RESET ALL, and clears custom RLS GUCs in autocommit mode.
    Invalidates connection_record if any error occurs during sanitization.
    """
    try:
        if dbapi_connection is None:
            return

        if hasattr(dbapi_connection, "rollback"):
            dbapi_connection.rollback()

        if hasattr(dbapi_connection, "autocommit"):
            orig_autocommit = dbapi_connection.autocommit
            dbapi_connection.autocommit = True
            try:
                with dbapi_connection.cursor() as cursor:
                    cursor.execute(
                        "RESET ALL; "
                        "SELECT set_config('app.current_user_id', '', false), "
                        "       set_config('app.current_role', '', false), "
                        "       set_config('app.current_tenant_id', '', false);"
                    )
            finally:
                dbapi_connection.autocommit = orig_autocommit
        else:
            with dbapi_connection.cursor() as cursor:
                cursor.execute("RESET ALL;")
            if hasattr(dbapi_connection, "rollback"):
                dbapi_connection.rollback()
    except Exception as exc:
        logger.warning(
            "Error sanitizing database connection on pool checkin; invalidating connection: %s",
            exc,
        )
        if connection_record is not None and hasattr(connection_record, "invalidate"):
            connection_record.invalidate()


def initialize_connection_on_connect(dbapi_connection: Any, connection_record: Any) -> None:
    """
    Configure baseline session parameters for newly opened physical connections.
    Enforces UTC timezone and UTF8 client encoding.
    """
    try:
        if dbapi_connection is None:
            return
        with dbapi_connection.cursor() as cursor:
            cursor.execute("SET timezone = 'UTC';")
            cursor.execute("SET client_encoding = 'UTF8';")
        if hasattr(dbapi_connection, "rollback"):
            dbapi_connection.rollback()
    except Exception as exc:
        logger.warning("Failed to initialize baseline connection settings: %s", exc)


def register_pool_listeners(target_engine: Engine) -> None:
    """Attach security and cleanup event listeners to the SQLAlchemy Engine's pool."""
    _register_db_pool_listeners(target_engine)


__all__ = [
    "register_pool_listeners",
    "sanitize_connection_on_checkin",
    "initialize_connection_on_connect",
]
