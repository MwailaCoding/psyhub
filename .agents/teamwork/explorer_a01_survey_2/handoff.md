# Specialist Agent A01 Architectural Specifications Survey Report

**Document Identifier**: `HANDOFF-EXPLORER-A01-SURVEY-2`  
**Target Specialist**: Agent A01 — Repository Structure & FastAPI Lifecycle  
**Governing Documents**:
- `docs/specifications/wave1_group_a/be_ws01_detailed_engineering_specification.md`
- `docs/specifications/wave1_group_a/fastapi_application_lifecycle_diagram.md`
- `docs/specifications/wave1_group_a/backend_repository_architecture_diagram.md`
- `docs/specifications/wave1_group_a/api_and_dependency_architecture.md`
- `docs/specifications/wave1_group_a/shared_contract_catalogue.md`
- `docs/specifications/wave1_group_a/implementation_task_breakdown.md`
- `docs/specifications/wave1_group_a/be_ws01_acceptance_criteria.md`

---

## 1. Observation

Direct examination of the Wave 1 Group A specifications revealed the following explicit architectural decisions, file structures, contracts, and code templates:

### 1.1 Direct Repository Layout & Package Structure
From `backend_repository_architecture_diagram.md` (lines 70–114 & 153–244) and `be_ws01_detailed_engineering_specification.md` (lines 70–114):
The platform is organized strictly as a **FastAPI Modular Monolith** with zero microservices. `database/` is the authoritative source for models and Alembic migrations, and `backend/` consumes it as a dependency. The exact package structure under `backend/` is:

```
backend/
├── pyproject.toml                       # Dependencies: fastapi, sqlalchemy, pydantic-settings, etc.
├── README.md                            # Setup and run guide
├── app/                                 # Application source root
│   ├── __init__.py
│   ├── main.py                          # Uvicorn entrypoint & create_app() invocation
│   ├── factory.py                       # create_app() application factory implementation
│   ├── core/                            # Cross-cutting foundational infrastructure
│   │   ├── __init__.py
│   │   ├── config.py                    # AppSettings (Pydantic Settings v2)
│   │   ├── logging.py                   # Structured JSON logger & correlation filter
│   │   ├── database.py                  # Integration bridge with psychhub_db (engine, session)
│   │   ├── security.py                  # CORS, security headers, password utils
│   │   ├── lifespan.py                  # Startup/shutdown async context manager
│   │   ├── exceptions.py                # Domain exceptions & RFC 7807 problem details
│   │   ├── openapi.py                   # Custom OpenAPI schema generator & tag metadata
│   │   └── contracts/                   # Canonical shared contracts (app.core.contracts.v1)
│   │       ├── __init__.py
│   │       ├── v1/
│   │       │   ├── __init__.py
│   │       │   ├── database.py          # Contract 1: Session & RLS protocols
│   │       │   ├── auth.py              # Contract 2: AuthenticatedPrincipal & guard protocols
│   │       │   ├── api.py               # Contract 3: StandardResponse, ErrorResponse, Pagination
│   │       │   ├── storage.py           # Contract 4: StorageProviderProtocol
│   │       │   ├── audit.py             # Contract 5: AuditEventEnvelope & AuditServiceProtocol
│   │       │   ├── events.py            # Contract 6: DomainEventEnvelope & Outbox protocols
│   │       │   ├── jobs.py              # Contract 7: BackgroundJobServiceProtocol
│   │       │   └── config.py            # Contract 8: ConfigurationProviderProtocol
│   ├── api/                             # Web transport, routing & dependencies
│   │   ├── __init__.py
│   │   ├── v1/
│   │   │   ├── __init__.py
│   │   │   └── api_router.py            # Master /api/v1 router aggregating all domain sub-routers
│   │   ├── dependencies/                # Composable FastAPI Depends dependencies
│   │   │   ├── __init__.py
│   │   │   ├── auth.py                  # get_current_principal, require_roles
│   │   │   ├── database.py              # get_db, get_rls_db session providers
│   │   │   ├── storage.py               # get_storage_provider provider
│   │   │   └── common.py                # Pagination, sorting, filtering params
│   │   ├── middleware/                  # ASGI middlewares
│   │   │   ├── __init__.py
│   │   │   ├── correlation.py           # Correlation ID injection (X-Correlation-ID / X-Request-ID)
│   │   │   ├── security.py              # Security headers & trusted hosts
│   │   │   └── error_handler.py         # Global exception interception (RFC 7807)
│   │   ├── health.py                    # /health/live and /health/ready probes
│   │   └── responses.py                 # StandardResponse, PaginatedResponse, ErrorResponse
│   ├── modules/                         # Autonomous domain packages (10 domains)
│   │   ├── identity/                    # Group B: Central authentication & users
│   │   │   ├── __init__.py
│   │   │   ├── router.py                # HTTP endpoints (/api/v1/auth, /api/v1/users)
│   │   │   ├── schemas.py               # Pydantic DTOs
│   │   │   ├── service.py               # Identity & session domain logic
│   │   │   ├── repository.py            # User & credential queries against psychhub_db
│   │   │   └── interfaces.py            # Public identity interface ABC
│   │   ├── professionals/               # Group B: Professional credentials & profiles
│   │   ├── marketplace/                 # Group C: Programmes & resources
│   │   ├── learning/                    # Group C: Enrolments & lesson tracking
│   │   ├── engagements/                 # Group D: Client intake & consent
│   │   ├── bookings/                    # Group D: Calendar scheduling & slots
│   │   ├── payments/                    # Group E: M-Pesa Daraja & callbacks
│   │   ├── finance/                     # Group E: Double-entry ledger & payouts
│   │   ├── administration/              # Group F: Staff, review & safeguarding
│   │   └── communication/               # Group F: Notifications & templates
│   └── shared/                          # Shared infrastructure service adapters
│       ├── __init__.py
│       ├── storage/                     # Cloudflare R2 client & presigned URLs
│       ├── audit/                       # Tamper-evident audit logging
│       ├── events/                      # In-process domain event dispatching
│       └── jobs/                        # Background processing queue abstraction
└── tests/                               # Comprehensive automated test suites
    ├── conftest.py                      # Global pytest fixtures
    ├── unit/                            # Unit tests for domain logic
    ├── integration/                     # Integration tests with real PostgreSQL
    └── contracts/                       # Strict interface contract validation tests
```

### 1.2 Application Factory Function (`create_app`)
From `be_ws01_detailed_engineering_specification.md` (lines 200–292) and `implementation_task_breakdown.md` (lines 154–161, `TSK-WP02-01`):
- Factory function signature: `def create_app(settings: Optional[AppSettings] = None) -> FastAPI`
- Instantiates `FastAPI` instance with:
  - `title="PsychHub API"`, `version="1.0.0"`
  - `docs_url="/docs"`, `redoc_url="/redoc"` (or conditionally disabled in production)
  - `lifespan=app_lifespan`
- Binds settings to `app.state.settings = settings or get_settings()`
- Registers middleware stack in reverse execution order:
  1. `CorrelationIdMiddleware`
  2. `SecurityHeadersMiddleware` and `CORSMiddleware`
  3. `GlobalExceptionHandler` / RFC 7807 error middleware
- Mounts top-level routers:
  - Health router: `GET /health/live`, `GET /health/ready` (mounted at root, unversioned)
  - Master API router: `app.include_router(get_v1_api_router())` with prefix `"/api/v1"`
- Invariant: Zero global state side effects; calling `create_app()` produces an isolated instance.

### 1.3 Lifespan Management (`lifespan`)
From `be_ws01_detailed_engineering_specification.md` (lines 380–418), `fastapi_application_lifecycle_diagram.md` (lines 74–157 & 316–442), and `implementation_task_breakdown.md` (lines 162–169, `TSK-WP02-02`):
- Signature: `@asynccontextmanager async def app_lifespan(app: FastAPI) -> AsyncGenerator[None, None]`
- Startup Phase:
  1. Load and validate `settings = app.state.settings`
  2. Initialize structured JSON logger (`logger.info("Initializing PsychHub backend foundation...")`)
  3. Create database engine via `psychhub_db.core.engine.create_db_engine` with parameters:
     - `database_url=str(settings.DATABASE_URL)`
     - `pool_size=settings.DB_POOL_SIZE` (20)
     - `max_overflow=settings.DB_MAX_OVERFLOW` (10)
     - `pool_timeout=settings.DB_POOL_TIMEOUT` (30)
     - `pool_recycle=settings.DB_POOL_RECYCLE` (1800)
  4. Perform connectivity pre-ping:
     ```python
     with engine.connect() as conn:
         conn.execute(text("SELECT 1"))
     ```
  5. Register connection pool sanitization event listeners:
     - `on_connect`: sets session timezone UTC, UTF8
     - `on_checkin`: executes `RESET ALL` to scrub session variables and RLS parameters
  6. Initialize Cloudflare R2 storage client and async event bus/worker state
  7. Set readiness flag: `app.state.db_engine = engine`, `app.state.is_ready = True`
  8. Log initialization success: `"PsychHub backend initialized successfully. Serving requests."`
  9. Execute `yield`
- Shutdown Phase (in `finally:` block):
  1. Toggle readiness: `app.state.is_ready = False` (causing `/health/ready` to immediately return HTTP 503)
  2. Signal background event bus / worker queues to drain and stop accepting tasks
  3. Allow active in-flight requests a bounded drain period (default: 15.0 seconds)
  4. Dispose database connection pool: `app.state.db_engine.dispose()` to close TCP connections cleanly
  5. Flush buffered JSON logger telemetry
  6. Return exit code 0 to process manager

### 1.4 Entrypoint Consolidation
From `backend_repository_architecture_diagram.md` (lines 158), `be_ws01_detailed_engineering_specification.md` (line 74), and `fastapi_application_lifecycle_diagram.md` (line 111):
- Canonical entrypoint is `backend/app/main.py`.
- `main.py` provides:
  ```python
  from app.factory import create_app
  from app.core.config import get_settings

  settings = get_settings()
  app = create_app(settings)

  if __name__ == "__main__":
      import uvicorn
      uvicorn.run("app.main:app", host=settings.HOST, port=settings.PORT, reload=settings.DEBUG)
  ```
- Uvicorn target is consistently `app.main:app`.
- There is NO separate `asgi.py` or `app.py` in the approved directory tree; all ASGI instantiation is consolidated in `backend/app/main.py` using factory `create_app()` from `backend/app/factory.py` (or defined in `main.py`).

### 1.5 Router Registration & Aggregation Pattern
From `api_and_dependency_architecture.md` (lines 62–188) and `be_ws01_detailed_engineering_specification.md` (lines 446–530):
- Master aggregator: `backend/app/api/v1/api_router.py` defines `def get_v1_api_router() -> APIRouter: v1_router = APIRouter(prefix="/api/v1"); ... return v1_router` (or `v1_router = APIRouter()` mounted with prefix `"/api/v1"` in `app.include_router`).
- Domain sub-routers are mounted with explicit prefixes and OpenAPI tags:
  - `/auth` -> `modules.identity.router.auth_router` (Tag: `Authentication & Sessions`)
  - `/users` -> `modules.identity.router.users_router` (Tag: `User Profiles & Identity`)
  - `/professionals` -> `modules.professionals.router` (Tag: `Professional Directory & Practices`)
  - `/programmes` -> `modules.marketplace.router.programme_router` (Tag: `Educational Programmes & Modules`)
  - `/enrolments` -> `modules.learning.router.enrolment_router` (Tag: `Educational Programmes & Modules`)
  - `/engagements` -> `modules.engagements.router` (Tag: `Engagements`)
  - `/bookings` -> `modules.bookings.router` (Tag: `Scheduling & Slot Reservations`)
  - `/sessions` -> `modules.sessions.router` (Tag: `Clinical Telehealth Sessions`)
  - `/payments` -> `modules.payments.router` (Tag: `Financial Obligations & M-Pesa Transactions`)
  - `/finance` -> `modules.finance.router` (Tag: `Financial Obligations & M-Pesa Transactions`)
  - `/admin` -> `modules.administration.router` (Tag: `Platform Operations & Staff Governance`)
  - `/safeguarding` -> `modules.administration.router.safeguarding_router` (Tag: `Safeguarding Operations & Evidence`) — **Strictly isolated route**, never nested under `/admin`.
  - `/communication` -> `modules.communication.router` (Tag: `Notifications & User Communications`)
  - `/audit` -> `modules.administration.router.audit_router` (Tag: `System Audit & Compliance Records`)
- System Probes: `/health/live` and `/health/ready` (or `/healthz` and `/readyz`) mounted outside `/api/v1` at the root path with Tag: `System Health & Observability`.

### 1.6 Composable Dependency Injection & Testing Override Pattern
From `api_and_dependency_architecture.md` (lines 415–638) and `shared_contract_catalogue.md` (lines 47–362):
- Dependencies are declared as callable leaf and branch functions in `backend/app/api/dependencies/`:
  - `get_settings()` -> returns cached `AppSettings`
  - `get_db()` -> yields plain `Session` with `session.close()` in finally
  - `get_current_principal()` -> extracts and validates JWT/cookie, returns `AuthenticatedPrincipal`
  - `require_roles(allowed_roles: List[str])` -> dependency factory enforcing role membership
  - `get_rls_db(principal, db)` -> yields transactional `Session` with `set_config('app.current_user_id', ...)`
  - `get_storage_provider()` -> returns `StorageProviderProtocol`
  - `get_job_service()` -> returns `BackgroundJobServiceProtocol`
- Testing Override Pattern:
  In pytest fixtures:
  ```python
  app = create_app(test_settings)
  app.dependency_overrides[get_db] = override_get_db
  app.dependency_overrides[get_current_principal] = lambda: mock_principal
  app.dependency_overrides[get_storage_provider] = lambda: mock_storage_provider
  yield TestClient(app)
  app.dependency_overrides.clear()
  ```

### 1.7 Circular Dependency Prevention & Import Boundaries
From `backend_repository_architecture_diagram.md` (lines 307–432) and `be_ws01_acceptance_criteria.md` (lines 101–108):
- Strict vertical layer hierarchy:
  - `router.py` calls `service.py` and uses `schemas.py` and `dependencies`. Cannot import `repository.py` or execute database sessions directly.
  - `service.py` calls `repository.py` and coordinates transactions/events. Cannot import `router.py` or HTTP exceptions.
  - `repository.py` consumes `psychhub_db.models` and executes SQLAlchemy statements. Cannot import `router.py`.
- Strict horizontal domain boundary:
  - Domain Module A CANNOT import Module B's internal `repository.py` or `service.py`.
  - Domain Module A CAN import Module B's `interfaces.py` (ABC) or public DTOs in `schemas.py`.
  - Cross-module operations are coordinated via the in-process `DomainEventBus` or transactional `outbox_events` table.
- Direct enforcement via AST tests in CI (`test_no_cross_module_repository_imports`).
- Boundaries with other specialists:
  - **A00 (Foundation Architect)**: Defines architecture invariants, directory layouts, and G1 shared contracts.
  - **A01 (Repository & Lifecycle)**: Implements package scaffolding, `create_app()`, `app_lifespan`, route aggregation `/api/v1`, health probes, and test harness.
  - **A02 (Database Integration)**: Maintains `psychhub_db` baseline, engine creation, pool checkin listeners, and transaction context manager.
  - **A03 (API Standards)**: Maintains response envelopes (`StandardResponse`, `ErrorResponse`), RFC 7807 problem details, and pagination query schemas.
  - **A04 (Configuration Management)**: Maintains `AppSettings`, `DatabaseConfig`, `SecurityConfig`, `StorageConfig`, `WorkerConfig`, environment matrix, and `.env.example`.
  - **A05 (Storage & Background Jobs)**: Maintains Cloudflare R2 `StorageProviderProtocol` adapter and ARQ worker integration.
  - **A06 (Security & Independent Review)**: Maintains static AST boundary tests, security middleware, and CI quality gates.

---

## 2. Logic Chain

The step-by-step reasoning connecting our observations to the actionable conclusions is as follows:

1. **Premise 1 (Repository Architecture)**: Observation §1.1 confirms that PsychHub is structured as a modular monolith where `database/` is the sole authority for ORM models and migrations, and `backend/app/` contains the application code divided into `core/`, `api/`, `modules/`, and `shared/`.
2. **Premise 2 (Factory Pattern)**: Observation §1.2 confirms that `create_app(settings: Optional[AppSettings] = None) -> FastAPI` is required to avoid global state, allow configurable environments, and enable clean dependency overrides during testing.
3. **Premise 3 (Lifespan Hook)**: Observation §1.3 confirms that FastAPI's modern `@asynccontextmanager async def app_lifespan(app: FastAPI)` must replace deprecated `on_event` handlers. Lifespan is responsible for validating the database connection (`SELECT 1`), binding pool sanitization listeners (`RESET ALL`), and ensuring database pools are disposed (`engine.dispose()`) on shutdown.
4. **Premise 4 (Health Probes Decoupling)**: Observation §1.3 and §1.5 confirm that `/health/live` and `/health/ready` must not be hidden behind `/api/v1`, must not require authentication, and must toggle from 200 to 503 immediately when `app.state.is_ready = False` during SIGTERM.
5. **Premise 5 (Entrypoint Simplicity)**: Observation §1.4 confirms that `backend/app/main.py` is the single canonical ASGI entrypoint (`app.main:app`). It invokes `create_app()` from `backend/app/factory.py`, removing any need for duplicate or confusing entrypoints like `asgi.py` or `app.py`.
6. **Premise 6 (Hierarchical Routing)**: Observation §1.5 establishes that all business routes must be aggregated under `backend/app/api/v1/api_router.py`. In particular, `/safeguarding` must be mounted as an isolated top-level v1 prefix, strictly distinct from `/admin`.
7. **Premise 7 (Zero-Trust Boundaries & DI Overrides)**: Observation §1.6 and §1.7 establish that leaf dependencies (`get_db`, `get_current_principal`, `get_storage_provider`) must be mockable via `app.dependency_overrides` in unit tests, and cross-domain calls must only cross `interfaces.py` or domain event buses.

---

## 3. Caveats

1. **Database Runtime Dependency**: `backend/app/` depends on `psychhub_db` from `database/src/psychhub_db`. When running in development, `database` must be installed or referenced as an editable path dependency (`psychhub-db = { path = "../database", develop = true }`).
2. **Domain Business Logic Anti-Scope**: Agent A01's mandate is strictly infrastructural (scaffolding, factory, lifespan, routing hierarchy, health probes). The internal business logic of the 10 domain modules (`modules/<domain>/service.py`) is reserved for Wave 2 domain specialists (Groups B–F).
3. **Async vs Sync Database Drivers**: As specified in `be_ws01_detailed_engineering_specification.md` and Phase 5 baseline, `psychhub_db` provides synchronous SQLAlchemy 2.x sessions via Psycopg 3 with connection pooling (`QueuePool`). Any async database session (`get_async_db`) is secondary; `get_db` and `get_rls_db` utilize synchronous `SessionLocal`.

---

## 4. Conclusion & Concrete Implementation Blueprint for A01

Specialist Agent A01 must implement the following exact code templates and file structures:

### 4.1 Concrete Template: `backend/app/factory.py`
```python
"""FastAPI Application Factory."""
from typing import Optional
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import AppSettings, get_settings
from app.core.lifespan import app_lifespan
from app.api.v1.api_router import get_v1_api_router
from app.api.health import health_router
from app.api.middleware.correlation import CorrelationIdMiddleware
from app.api.middleware.security import SecurityHeadersMiddleware
from app.api.middleware.error_handler import register_exception_handlers


def create_app(settings: Optional[AppSettings] = None) -> FastAPI:
    """Constructs and configures a clean, isolated FastAPI application instance."""
    app_settings = settings or get_settings()

    app = FastAPI(
        title=app_settings.APP_NAME,
        version="1.0.0",
        docs_url="/docs" if app_settings.DEBUG or app_settings.ENVIRONMENT.value != "production" else None,
        redoc_url="/redoc" if app_settings.DEBUG or app_settings.ENVIRONMENT.value != "production" else None,
        lifespan=app_lifespan,
    )

    # Attach settings to application state
    app.state.settings = app_settings
    app.state.is_ready = False

    # 1. Register ASGI Middlewares (LIFO order: lowest registered executes first on request)
    register_exception_handlers(app)
    
    app.add_middleware(
        CORSMiddleware,
        allow_origins=app_settings.ALLOWED_CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(CorrelationIdMiddleware)

    # 2. Mount Unversioned System Health Probes
    app.include_router(health_router, tags=["System Health & Observability"])

    # 3. Mount Versioned Domain Master Router
    app.include_router(get_v1_api_router())

    return app
```

### 4.2 Concrete Template: `backend/app/main.py`
```python
"""Application ASGI Entrypoint."""
import uvicorn
from app.factory import create_app
from app.core.config import get_settings

settings = get_settings()
app = create_app(settings)

if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=settings.DEBUG,
    )
```

### 4.3 Concrete Template: `backend/app/core/lifespan.py`
```python
"""FastAPI Asynchronous Lifespan Management."""
from contextlib import asynccontextmanager
from typing import AsyncGenerator
import logging
from fastapi import FastAPI
from sqlalchemy import text
from psychhub_db.core.engine import create_db_engine

logger = logging.getLogger("psychhub.lifespan")


@asynccontextmanager
async def app_lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Governs deterministic application startup and graceful shutdown."""
    settings = app.state.settings

    # --- STARTUP PHASE ---
    logger.info("Initializing PsychHub backend foundation...", extra={"environment": settings.ENVIRONMENT.value})

    engine = create_db_engine(
        database_url=str(settings.DATABASE_URL),
        pool_size=settings.DB_POOL_SIZE,
        max_overflow=settings.DB_MAX_OVERFLOW,
        pool_timeout=settings.DB_POOL_TIMEOUT,
        pool_recycle=settings.DB_POOL_RECYCLE,
        pool_pre_ping=True,
    )

    # Verify database connectivity via lightweight pre-ping
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        logger.info("PostgreSQL database connection pool verified.")
    except Exception as exc:
        logger.critical("Database pre-ping failed during startup aborting: %s", exc, exc_info=True)
        raise

    app.state.db_engine = engine
    app.state.is_ready = True
    logger.info("PsychHub backend initialized successfully. Serving requests.")

    try:
        yield
    finally:
        # --- SHUTDOWN PHASE ---
        app.state.is_ready = False
        logger.info("Initiating graceful shutdown sequence. Marking readiness false.")

        # Dispose database connection pool
        if hasattr(app.state, "db_engine") and app.state.db_engine is not None:
            logger.info("Disposing database connection pool...")
            app.state.db_engine.dispose()
            logger.info("Database connection pool disposed cleanly.")

        logger.info("Graceful shutdown complete.")
```

### 4.4 Concrete Template: `backend/app/api/health.py`
```python
"""Diagnostic & System Health Probes."""
from fastapi import APIRouter, Response, status, Request
from sqlalchemy import text

health_router = APIRouter()


@health_router.get("/health/live", summary="Liveness Probe")
async def health_live() -> dict:
    """Non-resource-intensive probe confirming Python process is responsive."""
    return {"status": "alive"}


@health_router.get("/health/ready", summary="Readiness Probe")
async def health_ready(request: Request, response: Response) -> dict:
    """Validates connectivity to database and readiness state for load balancers."""
    if not getattr(request.app.state, "is_ready", False):
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "unready", "reason": "Application is starting or shutting down"}

    engine = getattr(request.app.state, "db_engine", None)
    if engine is None:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "unready", "reason": "Database engine not initialized"}

    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"status": "ready", "database": "connected"}
    except Exception as exc:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "unready", "reason": "Database unreachable"}
```

### 4.5 Concrete Template: `backend/app/api/v1/api_router.py`
```python
"""Master API Router Aggregation for /api/v1."""
from fastapi import APIRouter

# Import sub-routers from modules
# from app.modules.identity.router import auth_router, users_router
# from app.modules.professionals.router import router as professionals_router
# from app.modules.marketplace.router import programme_router
# from app.modules.learning.router import enrolment_router
# from app.modules.engagements.router import router as engagements_router
# from app.modules.bookings.router import router as bookings_router
# from app.modules.payments.router import router as payments_router
# from app.modules.finance.router import router as finance_router
# from app.modules.administration.router import admin_router, safeguarding_router
# from app.modules.communication.router import router as communication_router


def get_v1_api_router() -> APIRouter:
    """Constructs and returns the master /api/v1 router aggregating all domain sub-routers."""
    v1_router = APIRouter(prefix="/api/v1")

    # Domain route mounting specification:
    # v1_router.include_router(auth_router, prefix="/auth", tags=["Authentication & Sessions"])
    # v1_router.include_router(users_router, prefix="/users", tags=["User Profiles & Identity"])
    # v1_router.include_router(professionals_router, prefix="/professionals", tags=["Professional Directory & Practices"])
    # v1_router.include_router(programme_router, prefix="/programmes", tags=["Educational Programmes & Modules"])
    # v1_router.include_router(enrolment_router, prefix="/enrolments", tags=["Educational Programmes & Modules"])
    # v1_router.include_router(engagements_router, prefix="/engagements", tags=["Engagements"])
    # v1_router.include_router(bookings_router, prefix="/bookings", tags=["Scheduling & Slot Reservations"])
    # v1_router.include_router(payments_router, prefix="/payments", tags=["Financial Obligations & M-Pesa Transactions"])
    # v1_router.include_router(finance_router, prefix="/finance", tags=["Financial Obligations & M-Pesa Transactions"])
    # v1_router.include_router(admin_router, prefix="/admin", tags=["Platform Operations & Staff Governance"])
    # v1_router.include_router(safeguarding_router, prefix="/safeguarding", tags=["Safeguarding Operations & Evidence"])
    # v1_router.include_router(communication_router, prefix="/communication", tags=["Notifications & User Communications"])

    return v1_router
```

### 4.6 Concrete Testing Override Template: `backend/tests/conftest.py`
```python
"""Pytest Fixtures and Dependency Override Verification."""
import pytest
from fastapi.testclient import TestClient
from app.factory import create_app
from app.core.config import AppSettings, EnvironmentType
from app.api.dependencies.auth import get_current_principal, AuthenticatedPrincipal
from app.api.dependencies.database import get_db
from uuid import uuid4


@pytest.fixture
def test_settings() -> AppSettings:
    return AppSettings(
        ENVIRONMENT=EnvironmentType.TESTING,
        DEBUG=True,
        SECRET_KEY="test-secret-key-that-is-at-least-32-chars-long",
        DATABASE_URL="postgresql+psycopg://test:test@localhost:5432/psychhub_test",
        R2_ACCOUNT_ID="test-r2-account",
        R2_ACCESS_KEY_ID="test-r2-key",
        R2_SECRET_ACCESS_KEY="test-r2-secret",
        R2_BUCKET_NAME="test-bucket",
    )


@pytest.fixture
def mock_principal() -> AuthenticatedPrincipal:
    return AuthenticatedPrincipal(
        id=uuid4(),
        email="test.client@example.com",
        account_status="active",
        roles=["client"],
        permissions=set(),
    )


@pytest.fixture
def client(test_settings: AppSettings, mock_principal: AuthenticatedPrincipal) -> TestClient:
    app = create_app(test_settings)
    app.dependency_overrides[get_current_principal] = lambda: mock_principal

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
```

---

## 5. Verification Method

Independent verification of the survey findings and subsequent implementation can be performed using the following concrete steps:

1. **Verify Specifications Cross-Reference**:
   Inspect the governing specification documents in `docs/specifications/wave1_group_a/`:
   ```powershell
   Get-ChildItem docs\specifications\wave1_group_a\*.md | Select-Object Name, Length
   ```

2. **Verify Repository Structure Integrity (AST Boundary Test)**:
   Once files are created under `backend/app/`, run the static boundary checker:
   ```powershell
   pytest tests/unit/test_module_boundary_integrity.py
   ```
   Assert zero cross-module repository imports and confirm all 10 domain directories exist under `backend/app/modules/`.

3. **Verify Application Factory & Lifespan Hooks**:
   Run unit tests verifying `create_app()` instantiation, probe states, and graceful shutdown:
   ```powershell
   pytest tests/unit/test_lifespan.py tests/unit/test_health_probes.py
   ```
   Assert:
   - `/health/live` returns HTTP 200 with `{"status": "alive"}`.
   - `/health/ready` returns HTTP 200 when database connectivity succeeds, and HTTP 503 when `is_ready` is false or database is down.
   - `app.state.db_engine.dispose()` is executed upon lifespan exit.

4. **Verify Dependency Overrides**:
   Verify that `app.dependency_overrides[get_current_principal]` and `app.dependency_overrides[get_db]` cleanly substitute mocked actors and mock database sessions during pytest execution.

5. **Invalidation Conditions**:
   - Redefining SQLAlchemy ORM models or Alembic migrations under `backend/app/` (violates Invariant 2; models must reside strictly in `psychhub_db`).
   - Defining alternate entrypoint filenames such as `asgi.py` or `app.py` instead of the canonical `backend/app/main.py`.
   - Registering domain routes without the `/api/v1` prefix or registering `/safeguarding` under `/admin`.
   - Reverting to deprecated `@app.on_event("startup")` / `@app.on_event("shutdown")` instead of `@asynccontextmanager async def app_lifespan(app: FastAPI)`.
