"""
PsychHub FastAPI Modular Monolith Application Entrypoint & Application Factory.

Constructs and configures the FastAPI Modular Monolith application instance
with deterministic startup/shutdown lifecycle (`app_lifespan`), middleware
pipeline (`CorrelationIdMiddleware`, `SecurityHeadersMiddleware`, CORS),
RFC 7807 global exception handling, health/readiness probes, and modular
`/api/v1` router registration points.
"""

from __future__ import annotations

from typing import Optional
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

from backend.app.api.health import router as health_router
from backend.app.api.middleware.correlation import CorrelationIdMiddleware
from backend.app.api.middleware.error_handler import (
    GlobalExceptionHandlerMiddleware,
    register_exception_handlers,
)
from backend.app.api.middleware.security import SecurityHeadersMiddleware
from backend.app.api.v1.api_router import get_v1_api_router
from backend.app.core.config import AppSettings, get_settings
from backend.app.core.lifespan import app_lifespan
from backend.app.core.openapi import TAGS_METADATA, custom_openapi_schema
from backend.app.core.security import get_cors_configuration


def create_app(
    settings: Optional[AppSettings] = None,
    *,
    fail_on_db_error: Optional[bool] = None,
) -> FastAPI:
    """
    Deterministic FastAPI Application Factory.

    Args:
        settings: Optional explicit `AppSettings` override for testing or custom boot.
        fail_on_db_error: Optional flag controlling whether startup fails hard if
            initial database pre-ping fails. Defaults to True when an explicit
            `engine_factory` is injected or in production/staging environments.

    Returns:
        Configured `FastAPI` application instance.
    """
    resolved_settings = settings or get_settings()

    is_prod = False
    if hasattr(resolved_settings, "is_production_like"):
        is_prod = bool(resolved_settings.is_production_like)

    application = FastAPI(
        title=getattr(resolved_settings, "app_name", "PsychHub Clinical & Wellness Platform API"),
        version=getattr(resolved_settings, "app_version", "1.0.0"),
        description="PsychHub Digital Mental Wellness Marketplace & Learning Platform — Modular Monolith API",
        docs_url=None if is_prod else "/api/docs",
        redoc_url=None if is_prod else "/api/redoc",
        openapi_url=None if is_prod else "/api/v1/openapi.json",
        openapi_tags=TAGS_METADATA,
        lifespan=app_lifespan,
    )

    # 1. Bind initial state prior to lifespan execution
    application.state.settings = resolved_settings
    application.state.is_alive = True
    application.state.is_ready = False
    if fail_on_db_error is not None:
        application.state.fail_on_db_error = fail_on_db_error

    # 2. Register Middleware Pipeline
    cors_config = get_cors_configuration(resolved_settings)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=cors_config["allow_origins"],
        allow_credentials=cors_config["allow_credentials"],
        allow_methods=cors_config["allow_methods"],
        allow_headers=cors_config["allow_headers"],
        expose_headers=cors_config["expose_headers"],
        max_age=cors_config["max_age"],
    )
    application.add_middleware(SecurityHeadersMiddleware)
    application.add_middleware(GlobalExceptionHandlerMiddleware)
    application.add_middleware(CorrelationIdMiddleware)

    # 3. Register RFC 7807 Exception Handlers
    register_exception_handlers(application)

    # 4. Mount Infrastructure Probes (/health/live, /health/ready, /healthz, /readyz)
    application.include_router(health_router)

    # 5. Mount Modular /api/v1 Domain Routers
    application.include_router(get_v1_api_router())

    # 6. Bind Custom OpenAPI Schema Generator
    application.openapi = lambda: custom_openapi_schema(application)  # type: ignore[method-assign]

    return application


# Global application ASGI instance
app = create_app()


def run() -> None:
    """Entrypoint for starting the Uvicorn ASGI server."""
    settings = get_settings()
    uvicorn.run(
        "backend.app.main:app",
        host=getattr(settings.server, "host", "0.0.0.0"),
        port=getattr(settings.server, "port", 8000),
        reload=bool(getattr(settings, "app_debug", False)),
        factory=False,
    )


if __name__ == "__main__":
    run()

__all__ = ["app", "create_app", "run"]
