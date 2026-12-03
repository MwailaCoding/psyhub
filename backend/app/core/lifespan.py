"""
PsychHub Application Lifespan State Machine.

Orchestrates:
1. Startup: Config validation, structured logging, DB pre-ping, pool listener attachment, readiness assertion.
2. Serving: In-flight request handling under active readiness.
3. Teardown: Immediate unreadiness assertion (HTTP 503), bounded in-flight draining, DB pool disposal, log flush.
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from typing import AsyncGenerator, Callable, Optional
from fastapi import FastAPI
from sqlalchemy import Engine, create_engine

from backend.app.core.config import AppEnvironment, AppSettings, get_settings
from backend.app.core.database import (
    init_engine_from_settings,
    register_pool_listeners,
    set_backend_engine,
    verify_database_connection,
)
from backend.app.core.logging import setup_logging


@asynccontextmanager
async def app_lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """FastAPI async lifespan context manager governing startup and shutdown."""
    settings: Optional[AppSettings] = getattr(app.state, "settings", None)
    if settings is None:
        settings = get_settings()
        app.state.settings = settings

    app_env = getattr(settings, "app_env", getattr(settings, "environment", AppEnvironment.DEVELOPMENT))
    log_cfg = getattr(settings, "logging", None)
    log_level = getattr(log_cfg, "level", "INFO") if log_cfg else "INFO"
    json_logs = (getattr(log_cfg, "format", "json") == "json") if log_cfg else True

    app_logger = setup_logging(level=log_level, json_logs=json_logs)
    app.state.logger = app_logger
    app.state.is_ready = False
    app.state.is_alive = True

    env_val = app_env.value if hasattr(app_env, "value") else str(app_env)
    app_logger.info(
        "Initializing PsychHub FastAPI application...",
        extra={"props": {"environment": env_val}},
    )

    engine_factory: Optional[Callable[[AppSettings], Engine]] = getattr(
        app.state, "engine_factory", None
    )
    fail_on_db_error: bool = getattr(
        app.state,
        "fail_on_db_error",
        app_env in (AppEnvironment.PRODUCTION, AppEnvironment.STAGING),
    )

    # If a pre-configured db_engine isn't already attached, initialize and pre-ping
    existing_engine: Optional[Engine] = getattr(app.state, "db_engine", None)
    if existing_engine is None:
        try:
            if engine_factory is not None:
                engine = engine_factory(settings)
            else:
                engine = init_engine_from_settings(settings)

            verify_database_connection(engine)
            register_pool_listeners(engine)
            app.state.db_engine = engine
            app_logger.info("Database connectivity verified and pool listeners registered.")
        except Exception as exc:
            app_logger.error(
                "Database startup pre-ping failed: %s",
                str(exc),
                exc_info=True,
            )
            if fail_on_db_error or engine_factory is not None:
                raise RuntimeError(
                    f"Application startup aborted due to database connectivity failure: {exc}"
                ) from exc
            # In local dev/test when PostgreSQL is offline, fall back to in-memory SQLite engine
            fallback_engine = create_engine("sqlite:///:memory:")
            verify_database_connection(fallback_engine)
            register_pool_listeners(fallback_engine)
            set_backend_engine(fallback_engine)
            app.state.db_engine = fallback_engine
            app_logger.critical(
                "DATABASE UNAVAILABLE: Falling back to ephemeral in-memory SQLite for %s startup.",
                env_val,
            )
    else:
        verify_database_connection(existing_engine)

    # Mark application as ready to receive traffic
    app.state.is_ready = True
    app_logger.info("PsychHub backend application startup complete. Ready to serve traffic.")

    try:
        yield
    finally:
        # --- SHUTDOWN PHASE ---
        app_logger.info("Initiating graceful shutdown sequence...")
        # 1. Immediately mark unready so /health/ready returns HTTP 503
        app.state.is_ready = False

        # 2. Allow bounded drain period for active in-flight requests
        drain_timeout = float(getattr(app.state, "shutdown_drain_seconds", 0.0))
        if drain_timeout > 0:
            await asyncio.sleep(min(drain_timeout, 15.0))

        # 3. Dispose database engine connection pool cleanly
        db_engine = getattr(app.state, "db_engine", None)
        if db_engine is not None:
            try:
                app_logger.info("Disposing database connection pool...")
                db_engine.dispose()
                app_logger.info("Database connection pool disposed cleanly.")
            except Exception as exc:
                app_logger.warning("Error during database engine disposal: %s", str(exc))

        # 4. Flush logger handlers
        for handler in app_logger.handlers:
            try:
                handler.flush()
            except Exception:
                pass

        app_logger.info("PsychHub backend graceful shutdown complete.")
