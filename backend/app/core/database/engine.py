"""
Database Engine & Connection Pool Lifecycle Module.

Binds the FastAPI backend runtime to the authoritative psychhub_db engine interfaces:
- create_db_engine, get_engine, dispose_engine, register_pool_listeners.
- Configures QueuePool sizing, recycle intervals, and pre-ping health checks from AppSettings.
- Enforces zero runtime DDL (no Base.metadata.create_all() or runtime migrations).
"""

from __future__ import annotations

import logging
from typing import Any, Optional, TYPE_CHECKING

from sqlalchemy import Engine, text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from psychhub_db.core.config import (
    DatabaseSettings,
    ensure_windows_libpq,
    get_settings as get_db_package_settings,
)
from psychhub_db.core.engine import (
    create_db_engine as _create_engine,
    dispose_engine as _dispose_engine,
    get_engine as _get_engine,
    register_pool_listeners,
)
from psychhub_db.core.session import SessionLocal

if TYPE_CHECKING:
    from backend.app.core.config import AppSettings, DatabaseConfig

logger = logging.getLogger(__name__)

# Ensure Windows libpq DLL directory is registered
ensure_windows_libpq()

_backend_engine: Optional[Engine] = None
_async_engine: Optional[AsyncEngine] = None


def init_engine_from_settings(settings: Optional[AppSettings] = None, **kwargs: Any) -> Engine:
    """
    Instantiate and configure the SQLAlchemy Engine from application settings.
    Rebinds SessionLocal so all subsequent sessions use the configured engine.
    """
    global _backend_engine

    if settings is not None:
        db_cfg: DatabaseConfig = settings.database
        url_str = db_cfg.url.get_secret_value()
        engine = _create_engine(
            url=url_str,
            echo=db_cfg.echo,
            pool_pre_ping=db_cfg.pool_pre_ping,
            pool_size=db_cfg.pool_size,
            max_overflow=db_cfg.max_overflow,
            pool_timeout=db_cfg.pool_timeout,
            pool_recycle=db_cfg.pool_recycle,
            **kwargs,
        )
    else:
        engine = _create_engine(**kwargs)

    _backend_engine = engine
    SessionLocal.configure(bind=engine)
    return engine


def get_backend_engine(reload: bool = False, **kwargs: Any) -> Engine:
    """Retrieve the active backend SQLAlchemy Engine, falling back to psychhub_db's default engine."""
    global _backend_engine
    if _backend_engine is None or reload:
        if _backend_engine is not None and reload:
            _backend_engine.dispose()
        _backend_engine = _get_engine(reload=reload, **kwargs)
        SessionLocal.configure(bind=_backend_engine)
    return _backend_engine


def set_backend_engine(engine: Engine) -> None:
    """Explicitly bind a custom or test Engine as the active backend engine and rebind SessionLocal."""
    global _backend_engine
    _backend_engine = engine
    SessionLocal.configure(bind=engine)


def dispose_backend_engine() -> None:
    """Dispose the active backend engine and psychhub_db's singleton engine cleanly."""
    global _backend_engine
    if _backend_engine is not None:
        _backend_engine.dispose()
        _backend_engine = None
    _dispose_engine()


def verify_database_connection(engine: Optional[Engine] = None) -> bool:
    """Execute a lightweight pre-ping query (SELECT 1) to verify database connectivity."""
    target_engine = engine or get_backend_engine()
    with target_engine.connect() as conn:
        result = conn.execute(text("SELECT 1"))
        return result.scalar() == 1


def get_async_engine(url: Optional[str] = None, reload: bool = False, **kwargs: Any) -> AsyncEngine:
    """Retrieve or initialize an AsyncEngine for optional async database session workflows."""
    global _async_engine
    if _async_engine is None or reload:
        db_settings: DatabaseSettings = get_db_package_settings()
        target_url = url or db_settings.get_async_url()
        _async_engine = create_async_engine(
            target_url,
            echo=db_settings.echo,
            pool_pre_ping=db_settings.pool_pre_ping,
            **kwargs,
        )
    return _async_engine


__all__ = [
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
    "_create_engine",
    "_get_engine",
    "_dispose_engine",
]
