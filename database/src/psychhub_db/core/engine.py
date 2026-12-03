"""
Database Engine & Connection Pool Module.
Manages SQLAlchemy 2.x Engine creation, connection pooling, and lifecycle event
listeners to guarantee zero context leakage across pooled database connections.
"""

from __future__ import annotations

import logging
from typing import Any
from sqlalchemy import create_engine, event, Engine
from sqlalchemy.pool import Pool, QueuePool

from psychhub_db.core.config import get_settings, DatabaseSettings, ensure_windows_libpq

logger = logging.getLogger(__name__)

# Ensure Windows libpq DLL is registered before engine creation
ensure_windows_libpq()

# Module-level engine caches
_sync_engine: Engine | None = None


def register_pool_listeners(target_engine: Engine) -> None:
    """
    Attach security and cleanup event listeners to the connection pool.
    Guarantees that session GUCs and transaction states are sanitized between checkouts.
    """

    @event.listens_for(target_engine.pool, "connect")
    def on_connect(dbapi_connection: Any, connection_record: Any) -> None:
        """
        Configure baseline parameters for each newly created physical connection.
        Enforces UTC time zone and UTF-8 encoding.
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

    @event.listens_for(target_engine.pool, "checkin")
    def on_checkin(dbapi_connection: Any, connection_record: Any) -> None:
        """
        Sanitize connection state upon return to the pool.
        Executes RESET ALL to eliminate any lingering session variables (SET vs SET LOCAL),
        custom GUCs (app.current_user_id, app.current_role), or temporary settings.
        If an error occurs, the connection is invalidated to prevent pool poisoning.
        """
        try:
            if dbapi_connection is None:
                return

            # Clear any dangling transaction state
            if hasattr(dbapi_connection, "rollback"):
                dbapi_connection.rollback()

            # Execute RESET ALL and clear custom GUCs in autocommit mode so settings are persisted
            # and status is left in IDLE (0) without deallocating psycopg's client-cached prepared statements.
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
                "Error sanitizing connection on pool checkin; invalidating connection: %s", exc
            )
            connection_record.invalidate()

    @event.listens_for(target_engine.pool, "checkout")
    def on_checkout(dbapi_connection: Any, connection_record: Any, connection_proxy: Any) -> None:
        """Diagnostic hook on checkout."""
        if logger.isEnabledFor(logging.DEBUG):
            logger.debug("Database connection checked out from pool.")


def create_db_engine(
    url: str | None = None,
    settings: DatabaseSettings | None = None,
    pool_class: type[Pool] | None = None,
    **kwargs: Any,
) -> Engine:
    """
    Create a configured SQLAlchemy 2.x Engine with QueuePool and security listeners.

    Args:
        url: Explicit connection URL. Defaults to settings.get_sync_url().
        settings: DatabaseSettings instance. Defaults to get_settings().
        pool_class: Pool class override (e.g. NullPool for migrations/CLI).
        **kwargs: Additional parameters forwarded to create_engine.
    """
    cfg = settings or get_settings()
    db_url = url or cfg.get_sync_url()

    engine_kwargs: dict[str, Any] = {
        "echo": cfg.echo,
        "echo_pool": cfg.echo_pool,
        "pool_pre_ping": cfg.pool_pre_ping,
    }

    if pool_class is not None:
        engine_kwargs["poolclass"] = pool_class
    elif "sqlite" in db_url:
        from sqlalchemy.pool import StaticPool
        engine_kwargs["poolclass"] = StaticPool
    else:
        engine_kwargs.update({
            "poolclass": QueuePool,
            "pool_size": cfg.pool_size,
            "max_overflow": cfg.max_overflow,
            "pool_timeout": cfg.pool_timeout,
            "pool_recycle": cfg.pool_recycle,
        })

    engine_kwargs.update(kwargs)
    engine = create_engine(db_url, **engine_kwargs)

    # Attach pool lifecycle listeners
    register_pool_listeners(engine)

    return engine


def get_engine(reload: bool = False, **kwargs: Any) -> Engine:
    """Retrieve or initialize the singleton synchronous Engine."""
    global _sync_engine
    if _sync_engine is None or reload:
        if _sync_engine is not None:
            _sync_engine.dispose()
        _sync_engine = create_db_engine(**kwargs)
    return _sync_engine


def dispose_engine() -> None:
    """Dispose singleton engine and all connections in the pool."""
    global _sync_engine
    if _sync_engine is not None:
        _sync_engine.dispose()
        _sync_engine = None
