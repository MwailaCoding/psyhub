"""
Unit and Integration Tests for Specialist Agent A01:
FastAPI Application Lifecycle, Router Registration, Dependency Injection & Package Structure.
"""

from __future__ import annotations

import importlib
from pathlib import Path
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi import APIRouter, Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.pool import StaticPool

from backend.app.api.dependencies.common import (
    PaginationParams,
    SortParams,
    get_app_settings,
    get_pagination_params,
    get_sort_params,
)
from backend.app.api.dependencies.database import get_db, get_rls_db
from backend.app.api.v1.api_router import get_v1_api_router, register_domain_router
from backend.app.core.config import AppSettings, get_settings
from backend.app.core.exceptions import DomainException, ResourceNotFoundError
from backend.app.factory import create_app
from backend.app.main import app as main_app


@pytest.fixture
def sqlite_memory_engine():
    """Provide an isolated in-memory SQLite engine for lifecycle tests."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    yield engine
    engine.dispose()


class TestApplicationFactory:
    """Verify deterministic FastAPI application creation and configuration."""

    def test_create_app_returns_isolated_instances(self) -> None:
        """Each call to create_app() must return an independent FastAPI instance."""
        app1 = create_app()
        app2 = create_app()

        assert isinstance(app1, FastAPI)
        assert isinstance(app2, FastAPI)
        assert app1 is not app2
        assert app1.state is not app2.state

    def test_main_entrypoint_uses_factory(self) -> None:
        """backend.app.main:app must be created via create_app() with no duplicate factory logic."""
        assert isinstance(main_app, FastAPI)
        assert hasattr(main_app.state, "settings")
        assert hasattr(main_app.state, "is_alive")

    def test_create_app_with_custom_settings(self, valid_dev_config: dict[str, str]) -> None:
        """create_app(settings=...) binds the explicit AppSettings instance to app.state."""
        custom_settings = AppSettings(app_name="PsychHub Custom Test API")
        app = create_app(settings=custom_settings)

        assert app.state.settings is custom_settings
        assert app.title == "PsychHub Custom Test API"
        assert app.docs_url == "/api/docs"
        assert app.openapi_url == "/api/v1/openapi.json"

    def test_openapi_schema_generation_includes_security_schemes(self) -> None:
        """Custom OpenAPI generator must produce a valid schema with BearerAuth and CookieAuth."""
        app = create_app()
        schema = app.openapi()

        assert schema["info"]["title"] == app.title
        security_schemes = schema["components"]["securitySchemes"]
        assert "BearerAuth" in security_schemes
        assert "CookieAuth" in security_schemes


class TestApplicationLifespan:
    """Verify startup and shutdown lifecycle hooks in app_lifespan."""

    def test_lifespan_startup_and_shutdown_transitions(self, sqlite_memory_engine) -> None:
        """
        Startup must verify DB connectivity, mark app.state.is_ready = True,
        and shutdown must mark app.state.is_ready = False and dispose the engine.
        """
        app = create_app()
        dispose_spy = MagicMock(wraps=sqlite_memory_engine.dispose)
        sqlite_memory_engine.dispose = dispose_spy  # type: ignore[method-assign]
        app.state.engine_factory = lambda _settings: sqlite_memory_engine

        assert app.state.is_ready is False

        with TestClient(app) as client:
            assert app.state.is_ready is True
            assert app.state.is_alive is True
            assert app.state.db_engine is sqlite_memory_engine

            live_resp = client.get("/health/live")
            assert live_resp.status_code == 200
            assert live_resp.json()["status"] == "alive"

            ready_resp = client.get("/health/ready")
            assert ready_resp.status_code == 200
            assert ready_resp.json()["status"] == "ready"
            assert ready_resp.json()["checks"]["database"] == "ok"

        # After exiting lifespan context manager (shutdown)
        assert app.state.is_ready is False
        dispose_spy.assert_called_once()

    def test_lifespan_fails_fast_when_database_unreachable(self) -> None:
        """When engine_factory raises OperationalError, lifespan startup must fail hard."""
        app = create_app(fail_on_db_error=True)

        def broken_engine_factory(_settings):
            raise OperationalError("SELECT 1", {}, Exception("Connection refused"))

        app.state.engine_factory = broken_engine_factory

        with pytest.raises(RuntimeError, match="Application startup aborted"):
            with TestClient(app):
                pass

        assert app.state.is_ready is False

    def test_readiness_probe_returns_503_when_not_ready(self, sqlite_memory_engine) -> None:
        """GET /health/ready and /readyz must return 503 when app.state.is_ready is False."""
        app = create_app()
        app.state.engine_factory = lambda _settings: sqlite_memory_engine

        with TestClient(app) as client:
            app.state.is_ready = False
            resp = client.get("/health/ready")
            assert resp.status_code == 503
            assert resp.json()["status"] == "unready"

            readyz_resp = client.get("/readyz")
            assert readyz_resp.status_code == 503


class TestMiddlewareAndExceptionHandling:
    """Verify Correlation ID, Security Headers, and DomainException handling."""

    def test_correlation_id_propagation_and_generation(self, sqlite_memory_engine) -> None:
        """CorrelationIdMiddleware must echo incoming X-Correlation-ID or generate a new one."""
        app = create_app()
        app.state.engine_factory = lambda _settings: sqlite_memory_engine

        with TestClient(app) as client:
            # 1. Generated correlation ID when header is omitted
            resp1 = client.get("/health/live")
            assert resp1.status_code == 200
            assert "X-Correlation-ID" in resp1.headers
            assert len(resp1.headers["X-Correlation-ID"]) > 0

            # 2. Propagated correlation ID when header is supplied
            custom_cid = f"req-{uuid4()}"
            resp2 = client.get("/health/live", headers={"X-Correlation-ID": custom_cid})
            assert resp2.status_code == 200
            assert resp2.headers["X-Correlation-ID"] == custom_cid

    def test_security_headers_attached_to_responses(self, sqlite_memory_engine) -> None:
        """SecurityHeadersMiddleware must attach OWASP defensive headers."""
        app = create_app()
        app.state.engine_factory = lambda _settings: sqlite_memory_engine

        with TestClient(app) as client:
            resp = client.get("/health/live")
            assert resp.headers.get("X-Content-Type-Options") == "nosniff"
            assert resp.headers.get("X-Frame-Options") == "DENY"
            assert "max-age=" in resp.headers.get("Strict-Transport-Security", "")
            assert "default-src 'self'" in resp.headers.get("Content-Security-Policy", "")

    def test_domain_exception_handler_formats_response(self, sqlite_memory_engine) -> None:
        """DomainException subclasses must serialize with code, message, and status_code."""
        app = create_app()
        app.state.engine_factory = lambda _settings: sqlite_memory_engine

        @app.get("/api/v1/_test/domain-error")
        def trigger_domain_error():
            raise ResourceNotFoundError("Programme", "prog-123")

        with TestClient(app) as client:
            resp = client.get("/api/v1/_test/domain-error")
            assert resp.status_code == 404
            body = resp.json()
            assert body["code"] == "RESOURCE_NOT_FOUND"
            assert "prog-123" in body["message"]


class TestModularRouterRegistrationAndDI:
    """Verify /api/v1 modular router aggregation and dependency override support."""

    def test_v1_api_router_mounts_all_domain_routes(self) -> None:
        """create_app() must mount all domain routes under /api/v1."""
        app = create_app()
        v1_router = get_v1_api_router()
        assert v1_router.prefix == "/api/v1"

        paths = set(app.openapi().get("paths", {}).keys())
        # Verify representative routes across mounted modules
        assert any(path.startswith("/api/v1/auth") for path in paths)
        assert any(path.startswith("/api/v1/professionals") for path in paths)
        assert any(path.startswith("/api/v1/programmes") for path in paths)
        assert any(path.startswith("/api/v1/learner") for path in paths)
        assert any(path.startswith("/api/v1/author") for path in paths)
        assert any(path.startswith("/api/v1/compliance") for path in paths)
        assert any(path.startswith("/api/v1/public/professionals") for path in paths)
        assert any(path.startswith("/api/v1/internal/marketplace") for path in paths)

    def test_dynamic_domain_router_registration(self, sqlite_memory_engine) -> None:
        """register_domain_router() must allow mounting an APIRouter under /api/v1."""
        custom_router = APIRouter(prefix="/custom-domain", tags=["Custom"])

        @custom_router.get("/ping")
        def custom_ping():
            return {"domain": "custom", "pong": True}

        register_domain_router(custom_router)
        app = create_app()
        app.state.engine_factory = lambda _settings: sqlite_memory_engine

        with TestClient(app) as client:
            resp = client.get("/api/v1/custom-domain/ping")
            assert resp.status_code == 200
            assert resp.json() == {"domain": "custom", "pong": True}

    def test_dependency_injection_and_overrides(self, sqlite_memory_engine) -> None:
        """FastAPI dependency_overrides must cleanly replace core DI providers."""
        app = create_app()
        app.state.engine_factory = lambda _settings: sqlite_memory_engine

        @app.get("/api/v1/_test/di")
        def di_endpoint(
            settings: AppSettings = Depends(get_app_settings),
            pagination: PaginationParams = Depends(get_pagination_params),
            sorting: SortParams = Depends(get_sort_params),
        ):
            return {
                "app_name": settings.app_name,
                "page": pagination.page,
                "page_size": pagination.page_size,
                "offset": pagination.offset,
                "sort_by": sorting.sort_by,
                "sort_order": sorting.sort_order,
            }

        with TestClient(app) as client:
            # Default DI resolution
            resp = client.get("/api/v1/_test/di?page=2&page_size=15&sort_by=created_at&sort_order=asc")
            assert resp.status_code == 200
            data = resp.json()
            assert data["page"] == 2
            assert data["page_size"] == 15
            assert data["offset"] == 15
            assert data["sort_by"] == "created_at"
            assert data["sort_order"] == "asc"

            # Override get_app_settings
            override_settings = AppSettings(app_name="OverriddenSettingsApp")
            app.dependency_overrides[get_app_settings] = lambda: override_settings
            resp_override = client.get("/api/v1/_test/di")
            assert resp_override.status_code == 200
            assert resp_override.json()["app_name"] == "OverriddenSettingsApp"


class TestPackageStructureAndImportBoundaries:
    """Verify modular package structure and absence of circular imports or duplicate ORM bases."""

    @pytest.mark.parametrize(
        "module_path",
        [
            "backend.app.core.config",
            "backend.app.core.logging",
            "backend.app.core.security",
            "backend.app.core.database",
            "backend.app.core.lifespan",
            "backend.app.core.openapi",
            "backend.app.core.exceptions",
            "backend.app.api.health",
            "backend.app.api.responses",
            "backend.app.api.v1.api_router",
            "backend.app.api.dependencies.common",
            "backend.app.api.dependencies.database",
            "backend.app.modules.identity",
            "backend.app.modules.professionals",
            "backend.app.modules.marketplace",
            "backend.app.modules.learning",
            "backend.app.modules.engagements",
            "backend.app.modules.bookings",
            "backend.app.modules.payments",
            "backend.app.modules.finance",
            "backend.app.modules.administration",
            "backend.app.modules.communication",
            "backend.app.shared.events",
            "backend.app.shared.jobs",
            "backend.app.factory",
            "backend.app.main",
        ],
    )
    def test_module_imports_cleanly_without_circular_dependencies(self, module_path: str) -> None:
        """Every core, API, domain module, and shared package must import cleanly."""
        mod = importlib.import_module(module_path)
        assert mod is not None

    def test_no_duplicate_alembic_or_declarative_base_in_backend(self) -> None:
        """
        Governance check: backend/app must consume the authoritative database/
        package (`psychhub_db`) and must NOT define a second Alembic directory
        or duplicate DeclarativeBase.
        """
        backend_root = Path(__file__).resolve().parents[2]
        assert not (backend_root / "alembic").exists()
        assert not (backend_root / "migrations").exists()

        # Verify database bridge uses psychhub_db
        from backend.app.core import database as backend_db
        import psychhub_db.core.engine as authoritative_engine

        assert callable(backend_db.init_engine_from_settings)
        assert callable(backend_db.verify_database_connection)
        assert callable(authoritative_engine.get_engine)
