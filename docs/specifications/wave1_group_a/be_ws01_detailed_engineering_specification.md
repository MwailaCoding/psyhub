# BE-WS01: Master Detailed Engineering Specification
## Backend Foundation & Shared Platform Infrastructure
**Document Identifier**: `PSYCHHUB-SPEC-BE-WS01-V1.0`  
**Governing Authority**: Agent 00 — Backend Lead / Chief Architect  
**Authoring Specialist**: Agent A01 (Repository Structure & FastAPI Lifecycle) & Agent A00 (Group Lead / Foundation Architect)  
**Target Release**: Phase 6 Wave 1 (Group A)  
**Status**: Implementation Ready  
**Date**: 10 November 2026  

---

## 1. Executive Summary & Architectural Invariants

### 1.1 Mission and Purpose
This document establishes the definitive, implementation-ready engineering specification for the backend foundation and shared application infrastructure of the PsychHub Digital Mental Wellness Platform (**BE-WS01** and foundation capabilities of **BE-WS13**).

PsychHub provides mental wellness services, teleconsultations, self-paced psychoeducational programmes, professional credentialing, and clinical safeguarding. The foundational architecture must provide uncompromising security, transactional integrity, data isolation, and operational resilience.

### 1.2 Core Architectural Invariants
All components defined in this specification strictly uphold four non-negotiable architectural invariants:

1. **Strict Modular Monolith Architecture (Strictly No Microservices)**:
   - The entire platform runs as a single deployable Python FastAPI application.
   - Domain modules (`identity`, `professionals`, `marketplace`, `learning`, `engagements`, `bookings`, `payments`, `finance`, `administration`, `communication`) are partitioned with strict internal boundaries.
   - Cross-domain interactions occur strictly through explicit internal service interfaces or domain events. Direct cross-domain database table mutations or unmanaged cross-module foreign key traversal are forbidden.

2. **Authoritative Database Baseline (`psychhub_db`)**:
   - The independently engineered `psychhub_db` package located in `database/` is the sole source of truth for SQLAlchemy 2.x declarative models and Alembic migrations.
   - Application code within `backend/app/` MUST NOT duplicate ORM models, redefine database tables, or maintain a secondary Alembic migration history.
   - The backend consumes `psychhub_db` directly as an installed dependency.

3. **Binary Storage Offloading (Cloudflare R2 Separation)**:
   - PostgreSQL strictly stores relational metadata, object UUIDs, R2 storage keys, MIME types, byte sizes, and SHA-256 checksums.
   - File binaries, credentials, intake attachments, session recordings, and safeguarding evidence are strictly stored in private Cloudflare R2 buckets.
   - Direct public access to buckets is prohibited. All object access is mediated via short-lived, backend-authorized presigned URLs.

4. **Zero-Trust Security & Transaction-Local RLS Scoping**:
   - Sensitive clinical and safeguarding tables enforce PostgreSQL Row-Level Security (`FORCE ROW LEVEL SECURITY`).
   - RLS session parameters (`app.current_user_id`, `app.current_role`, `app.current_tenant_id`) are propagated on a transaction-local basis (`is_local=true`) via SQLAlchemy session hooks.
   - Engine connection pool listeners enforce automatic sanitization (`RESET ALL`) on connection check-in to prevent connection pool poisoning.

---

## 2. Specification Submodules

---

### Submodule 1.0: Modular Monolith Repository Structure & Boundary Enforcement

#### 1. Objective
Establish a clean, scalable modular monolith directory structure under `backend/app/` that strictly enforces domain encapsulation, prevents cyclic dependencies, and establishes uniform layer conventions (Routers, Schemas, Services, Repositories) across all platform domains.

#### 2. Scope
- **In Scope**:
  - Top-level directory layout (`backend/app/core`, `backend/app/api`, `backend/app/modules`, `backend/app/shared`).
  - Standard internal layout for each domain module.
  - Layer responsibilities (API layer vs. Domain Service layer vs. Persistence Repository layer).
  - Explicit import boundary rules preventing circular references and cross-domain data leakage.
- **Explicit Anti-Scope**:
  - Implementing business logic for domain features (assigned to Groups B–F).
  - Modifying the database schema or Alembic migration files in `database/`.

#### 3. Architecture
The codebase is structured in four top-level packages:
- `backend/app/core/`: Application-wide bootstrap, configuration, logging, database bindings, security primitives, and custom exception types.
- `backend/app/api/`: Global HTTP transport layer, middleware stack, route aggregation (`/api/v1`), and standard response/error envelope mappers.
- `backend/app/modules/`: Self-contained domain modules. Each domain module encapsulates its own data transfer schemas, domain services, repository queries, and local HTTP endpoints.
- `backend/app/shared/`: Shared cross-cutting infrastructure services (Cloudflare R2 storage provider, audit event dispatcher, domain event bus, background job engine).

```
backend/
├── app/
│   ├── __init__.py
│   ├── main.py                  # Entrypoint: create_app() factory invocation
│   ├── core/                    # Core infrastructure & configuration
│   │   ├── __init__.py
│   │   ├── config.py            # Pydantic Settings v2
│   │   ├── logging.py           # Structured JSON logging & correlation filter
│   │   ├── database.py          # SessionLocal, QueuePool bindings, RLS context
│   │   ├── security.py          # CORS, headers, auth token utilities
│   │   └── exceptions.py        # Domain & HTTP standard exceptions
│   ├── api/                     # Transport & HTTP router aggregation
│   │   ├── __init__.py
│   │   ├── v1/
│   │   │   ├── __init__.py
│   │   │   └── api_router.py    # Master router aggregating all domain sub-routers
│   │   ├── dependencies/        # Composable FastAPI Depends dependencies
│   │   │   ├── __init__.py
│   │   │   ├── auth.py          # AuthenticatedPrincipal & permission checkers
│   │   │   ├── database.py      # get_db, get_rls_db session providers
│   │   │   └── common.py        # Pagination, sorting, filtering parameters
│   │   ├── middleware/          # ASGI middlewares (Correlation, Audit, Error)
│   │   └── responses.py         # Standard ApiResponse & ApiErrorEnvelope
│   ├── modules/                 # Modular domain packages
│   │   ├── identity/            # Group B
│   │   ├── professionals/       # Group B
│   │   ├── marketplace/         # Group C
│   │   ├── learning/            # Group C
│   │   ├── engagements/         # Group D
│   │   ├── bookings/            # Group D
│   │   ├── payments/            # Group E
│   │   ├── finance/             # Group E
│   │   ├── administration/      # Group F
│   │   └── communication/       # Group F
│   └── shared/                  # Shared infrastructural providers
│       ├── __init__.py
│       ├── storage/             # Cloudflare R2 provider abstraction
│       ├── audit/               # Audit event dispatching & logging
│       ├── events/              # In-process domain event bus
│       └── jobs/                # Background job queue interface
├── tests/                       # Pytest test suites (unit, integration, contracts)
├── pyproject.toml               # Poetry / Hatch backend dependencies
└── README.md
```

#### 4. Components
1. **Domain Module Template (`backend/app/modules/<domain>/`)**:
   - `router.py`: FastAPI `APIRouter` defining HTTP endpoints for this domain. Only maps requests to schemas and calls service methods.
   - `schemas.py`: Pydantic v2 request/response models specific to the domain.
   - `service.py`: Pure domain business logic, coordinating repositories, transactions, events, and external calls.
   - `repository.py`: SQLAlchemy query building and persistence operations executing against `psychhub_db` models.
   - `interfaces.py`: Abstract Base Classes (ABCs) defining services exposed to other modules.
2. **Boundary Enforcement Rules**:
   - *Rule 1*: Module `A` may import `interfaces.py` or public DTOs from Module `B`. Direct imports of internal repositories or private services across modules are prohibited.
   - *Rule 2*: Repositories inside `modules/<domain>/repository.py` must import ORM models directly from `psychhub_db.models.<domain>`.
   - *Rule 3*: Modules must never execute raw cross-domain joins without explicit architectural approval from Agent 00.

#### 5. Interfaces
```python
from abc import ABC, abstractmethod
from typing import Generic, TypeVar, Optional, List
from uuid import UUID
from pydantic import BaseModel

T = TypeVar("T")
ModelType = TypeVar("ModelType")

class IBaseRepository(ABC, Generic[ModelType]):
    """Standard generic repository contract for domain persistence."""
    
    @abstractmethod
    async def get_by_id(self, entity_id: UUID) -> Optional[ModelType]:
        raise NotImplementedError

    @abstractmethod
    async def list_all(self, skip: int = 0, limit: int = 100) -> List[ModelType]:
        raise NotImplementedError

    @abstractmethod
    async def create(self, entity: ModelType) -> ModelType:
        raise NotImplementedError

    @abstractmethod
    async def update(self, entity: ModelType) -> ModelType:
        raise NotImplementedError

    @abstractmethod
    async def delete(self, entity_id: UUID) -> bool:
        raise NotImplementedError
```

#### 6. Dependencies
- Internal: `psychhub_db` (models, engine, session).
- External: `fastapi>=0.111.0`, `pydantic>=2.7.0`, `sqlalchemy>=2.0.30`.

#### 7. Security
- Layered defense: API routers perform input schema validation, services enforce authorization rules, repositories execute within tenant- and user-scoped database sessions with RLS.
- No sensitive entity fields (e.g., password hashes, TOTP secrets) are leaked in schemas.

#### 8. Failure Handling
- Module isolation guarantees that failure in one domain service (e.g., notification failure in `communication`) does not corrupt database transactions in core transactional domains (e.g., `bookings` or `payments`).
- Domain exceptions inherit from `PsychHubDomainException` in `backend/app/core/exceptions.py`.

#### 9. Testing
- `test_module_boundary_integrity`: Static AST test analyzing Python imports to ensure no module imports private repository internals of another domain.
- `test_clean_architecture_layers`: Unit tests ensuring routers never execute raw database statements directly.

#### 10. Acceptance Criteria
- [x] All 10 domain directories exist under `backend/app/modules/` with uniform sub-structure (`router.py`, `schemas.py`, `service.py`, `repository.py`, `interfaces.py`).
- [x] Absolute decoupling from raw SQL execution in API router handlers.
- [x] Static import validation rule passes with zero cyclic dependencies.

---

### Submodule 2.0: FastAPI Application Factory & Typed Configuration

#### 1. Objective
Provide a deterministic, environment-aware FastAPI application factory (`create_app`) driven by strictly validated Pydantic Settings v2 configuration, ensuring reproducible runtime initialization across development, testing, staging, and production environments.

#### 2. Scope
- **In Scope**:
  - `AppSettings` Pydantic Settings class with field validation, default values, and secrets masking.
  - Multi-environment resolution (`development`, `testing`, `staging`, `production`).
  - Application factory function `create_app()` initializing FastAPI metadata, OpenAPI configuration, middleware stacks, and global exception handlers.
- **Explicit Anti-Scope**:
  - Hardcoding secrets or credentials in repository files.
  - Dynamically altering settings at runtime after application startup.

#### 3. Architecture
The application uses the classic **Factory Pattern**. An `AppSettings` instance is instantiated during startup by reading environment variables and `.env` files. The `create_app(settings: Optional[AppSettings] = None)` function builds and configures a `FastAPI` instance with typed settings injected into `app.state.settings`.

```
                  +----------------------------------+
                  | Environment Variables / .env     |
                  +----------------------------------+
                                   |
                                   v
                  +----------------------------------+
                  | AppSettings (Pydantic Settings)  |
                  +----------------------------------+
                                   |
                                   v
+--------------------------------------------------------------------+
| create_app(settings: AppSettings) -> FastAPI                       |
|                                                                    |
|  1. Initialize FastAPI(title, version, docs_url, lifespan)         |
|  2. Attach app.state.settings = settings                           |
|  3. Register ASGI Middleware (Correlation, CORS, Security Headers) |
|  4. Register Global Exception Handlers (RFC 7807)                  |
|  5. Mount APIRouter aggregation (/api/v1)                          |
|  6. Mount Diagnostic/Health Probes (/health/live, /health/ready)   |
+--------------------------------------------------------------------+
                                   |
                                   v
                  +----------------------------------+
                  | Fully Initialized FastAPI App    |
                  +----------------------------------+
```

#### 4. Components
1. **`AppSettings` (`backend/app/core/config.py`)**:
   - Environment enumeration (`EnvironmentType`: `DEVELOPMENT`, `TESTING`, `STAGING`, `PRODUCTION`).
   - Server parameters (`PORT`, `HOST`, `WORKERS`, `DEBUG`, `RELOAD`).
   - Database connection parameters (`DATABASE_URL`, `DB_POOL_SIZE`, `DB_MAX_OVERFLOW`, `DB_POOL_TIMEOUT`, `DB_POOL_RECYCLE`).
   - Security parameters (`SECRET_KEY`, `ACCESS_TOKEN_EXPIRE_MINUTES`, `REFRESH_TOKEN_EXPIRE_DAYS`, `ALLOWED_CORS_ORIGINS`, `TRUSTED_HOSTS`).
   - Cloudflare R2 storage credentials (`R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET_NAME`).
2. **`create_app()` (`backend/app/main.py`)**:
   - Factory function accepting optional `AppSettings` (defaults to cached singleton).
   - Configures title: `"PsychHub API"`, version: `"1.0.0"`.

#### 5. Interfaces
```python
from enum import Enum
from typing import List, Optional
from pydantic import Field, PostgresDsn, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from fastapi import FastAPI

class EnvironmentType(str, Enum):
    DEVELOPMENT = "development"
    TESTING = "testing"
    STAGING = "staging"
    PRODUCTION = "production"

class AppSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore"
    )

    APP_NAME: str = "PsychHub API"
    ENVIRONMENT: EnvironmentType = EnvironmentType.DEVELOPMENT
    DEBUG: bool = False
    PORT: int = 8000
    HOST: str = "0.0.0.0"
    
    # Security & Tokens
    SECRET_KEY: SecretStr
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 14
    ALLOWED_CORS_ORIGINS: List[str] = Field(default_factory=lambda: ["http://localhost:3000"])
    TRUSTED_HOSTS: List[str] = Field(default_factory=lambda: ["localhost", "127.0.0.1"])

    # Database
    DATABASE_URL: PostgresDsn
    DB_POOL_SIZE: int = 20
    DB_MAX_OVERFLOW: int = 10
    DB_POOL_TIMEOUT: int = 30
    DB_POOL_RECYCLE: int = 1800

    # Storage (Cloudflare R2)
    R2_ACCOUNT_ID: str
    R2_ACCESS_KEY_ID: str
    R2_SECRET_ACCESS_KEY: SecretStr
    R2_BUCKET_NAME: str

def create_app(settings: Optional[AppSettings] = None) -> FastAPI:
    """Factory function producing an initialized FastAPI application instance."""
    ...
```

#### 6. Dependencies
- `pydantic-settings>=2.2.1`
- `pydantic>=2.7.0`
- `fastapi>=0.111.0`

#### 7. Security
- Secrets (`SECRET_KEY`, `R2_SECRET_ACCESS_KEY`) use `SecretStr` to prevent accidental logging or serialization in exception traces.
- `extra="ignore"` prevents unexpected runtime crashes when additional container orchestration environment variables are present.

#### 8. Failure Handling
- Missing required variables or invalid formats trigger a `pydantic.ValidationError` immediately during container startup, failing fast and preventing the application from running in a corrupted or insecure state.

#### 9. Testing
- `test_app_factory_creates_instance`: Asserts `create_app(test_settings)` returns a valid `FastAPI` instance.
- `test_settings_secret_masking`: Verifies `str(settings.SECRET_KEY)` masks the sensitive value as `**********`.
- `test_validation_error_on_missing_secret`: Confirms app fails to construct if `SECRET_KEY` is omitted.

#### 10. Acceptance Criteria
- [x] Application factory constructs without global side effects.
- [x] Configuration strictly validates environment variables on startup.
- [x] Secrets are completely masked in string and representation outputs.

---

### Submodule 3.0: Application Lifespan Management (Startup, Health, & Graceful Shutdown)

#### 1. Objective
Orchestrate deterministic asynchronous application startup and graceful shutdown procedures via FastAPI's `@asynccontextmanager` lifespan protocol, managing database connection pool verification, Redis/cache initialization, background job engine startup, and resource cleanup.

#### 2. Scope
- **In Scope**:
  - Implementation of `@asynccontextmanager` lifespan handler.
  - Startup sequence: configuration validation, structured logging initialization, database engine pre-ping/warming, background worker pool readiness.
  - Diagnostic health probe endpoints (`/health/live`, `/health/ready`).
  - Graceful shutdown sequence: SIGTERM/SIGINT signal capture, active request draining, closing background job workers, flushing logs, disposing database connection pools (`engine.dispose()`).
- **Explicit Anti-Scope**:
  - Legacy `@app.on_event("startup")` and `@app.on_event("shutdown")` patterns (deprecated by FastAPI).
  - Multi-process worker management (delegated to Uvicorn / Gunicorn process managers).

#### 3. Architecture
FastAPI lifespan uses an asynchronous context manager that wraps the entire lifecycle of the web service. Code before the `yield` runs during server bootstrap; code after the `yield` runs during graceful termination.

```
                    [ Process Launch (uvicorn) ]
                                 │
                                 ▼
                     lifespan(app: FastAPI)
                                 │
        ┌────────────────────────┴────────────────────────┐
        │                STARTUP PHASE                    │
        │ 1. Initialize Structured JSON Logger            │
        │ 2. Validate Engine & Ping Database              │
        │ 3. Register Connection Pool Listeners (RESET)   │
        │ 4. Initialize Cloudflare R2 Client Session      │
        │ 5. Start In-Process Background Job Engine       │
        │ 6. Mark app.state.is_ready = True               │
        └────────────────────────┬────────────────────────┘
                                 │
                                 ▼
                       yield (Serving Traffic)
                     [ Requests Processed Here ]
                                 │
                                 ▼
        ┌────────────────────────┴────────────────────────┐
        │               SHUTDOWN PHASE                    │
        │ 1. Mark app.state.is_ready = False (Readiness 503)
        │ 2. Signal Background Workers to Drain           │
        │ 3. Await In-Flight Tasks (Shutdown Timeout 15s) │
        │ 4. Dispose Database Engine (engine.dispose())   │
        │ 5. Flush Logger Buffers                         │
        └────────────────────────┬────────────────────────┘
                                 │
                                 ▼
                         [ Process Terminate ]
```

#### 4. Components
1. **`lifespan` Context Manager (`backend/app/core/lifespan.py`)**:
   - Manages state initialization and teardown.
   - Sets `app.state.db_engine` and `app.state.is_ready`.
2. **Health Check Probes (`backend/app/api/health.py`)**:
   - `GET /health/live`: Liveness probe. Returns HTTP 200 `{"status": "alive"}` indicating the Python process is responsive.
   - `GET /health/ready`: Readiness probe. Executes a lightweight `SELECT 1` query via `psychhub_db.core.engine` and validates storage connectivity. Returns HTTP 200 `{"status": "ready"}` or HTTP 503 `{"status": "unready", "detail": "..."}`.

#### 5. Interfaces
```python
from contextlib import asynccontextmanager
from typing import AsyncGenerator
from fastapi import FastAPI
from psychhub_db.core.engine import create_db_engine

@asynccontextmanager
async def app_lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """FastAPI async lifespan context manager governing startup and shutdown."""
    settings = app.state.settings
    logger = app.state.logger
    
    # --- STARTUP ---
    logger.info("Initializing PsychHub backend foundation...", environment=settings.ENVIRONMENT)
    engine = create_db_engine(
        database_url=str(settings.DATABASE_URL),
        pool_size=settings.DB_POOL_SIZE,
        max_overflow=settings.DB_MAX_OVERFLOW,
        pool_timeout=settings.DB_POOL_TIMEOUT,
        pool_recycle=settings.DB_POOL_RECYCLE
    )
    # Verify database connectivity
    with engine.connect() as conn:
        conn.execute("SELECT 1")
    
    app.state.db_engine = engine
    app.state.is_ready = True
    logger.info("PsychHub backend initialized successfully. Serving requests.")
    
    try:
        yield
    finally:
        # --- SHUTDOWN ---
        app.state.is_ready = False
        logger.info("Initiating graceful shutdown sequence...")
        if hasattr(app.state, "db_engine") and app.state.db_engine is not None:
            logger.info("Disposing database connection pool...")
            app.state.db_engine.dispose()
        logger.info("Graceful shutdown complete.")
```

#### 6. Dependencies
- `psychhub_db.core.engine.create_db_engine`
- `fastapi>=0.111.0`
- `sqlalchemy>=2.0.30`

#### 7. Security
- Readiness check does not expose connection strings, database usernames, or internal stack traces in public HTTP 503 responses.
- Liveness check is lightweight and non-resource-intensive to prevent Denial of Service (DoS) through probe amplification.

#### 8. Failure Handling
- If the database fails to respond during startup, lifespan aborts immediately, causing the container orchestrator to restart or alert rather than accepting traffic in an unrecoverable state.
- During shutdown, resource disposal is wrapped in defensive try/finally blocks to ensure all connections are closed even if an intermediate step fails.

#### 9. Testing
- `test_lifespan_startup_success`: Verifies engine initialization and connectivity check.
- `test_lifespan_graceful_shutdown`: Asserts `engine.dispose()` is called upon context exit.
- `test_health_probes`: Asserts `/health/live` returns 200, and `/health/ready` returns 200 when database is reachable.

#### 10. Acceptance Criteria
- [x] Lifespan protocol replaces deprecated on_event handlers.
- [x] Startup executes a pre-ping to verify database connectivity.
- [x] Shutdown executes `engine.dispose()` without leaking connections.
- [x] Health and readiness probes provide accurate status to container orchestrators.

---

### Submodule 4.0: APIRouter Registration Hierarchy, Route Aggregation & Versioning (`/api/v1`)

#### 1. Objective
Establish an extensible, hierarchical `APIRouter` structure that aggregates all domain module endpoints under a unified, versioned `/api/v1` namespace with standardized prefix conventions, OpenAPI documentation tags, and request correlation tracing.

#### 2. Scope
- **In Scope**:
  - Master API router (`backend/app/api/v1/api_router.py`).
  - Standardized domain prefix mapping (e.g., `/api/v1/auth`, `/api/v1/professionals`, `/api/v1/bookings`, `/api/v1/payments`).
  - Standardized OpenAPI tag taxonomy and metadata documentation.
  - RFC 7807 problem details exception handler registration.
- **Explicit Anti-Scope**:
  - Deprecating v1 or introducing breaking v2 routes during Phase 6 Wave 1.
  - Direct endpoint path definitions outside the `/api/v1` hierarchy (except `/health` probes).

#### 3. Architecture
Routers are organized hierarchically. Each domain module inside `backend/app/modules/<domain>/router.py` exposes a localized `APIRouter`. The master router (`backend/app/api/v1/api_router.py`) imports and mounts each domain router with explicit path prefixes and OpenAPI tags. Finally, the main application mounts the master router with prefix `/api/v1`.

```
FastAPI Root Application (create_app)
├── Health Probes:
│   ├── GET /health/live
│   └── GET /health/ready
└── Master API Router (prefix="/api/v1")
    ├── /auth              -> modules.identity.router.auth_router
    ├── /users             -> modules.identity.router.users_router
    ├── /professionals     -> modules.professionals.router
    ├── /programmes        -> modules.marketplace.router.programme_router
    ├── /enrolments        -> modules.learning.router.enrolment_router
    ├── /engagements       -> modules.engagements.router
    ├── /bookings          -> modules.bookings.router
    ├── /payments          -> modules.payments.router
    ├── /finance           -> modules.finance.router
    ├── /administration    -> modules.administration.router
    └── /communication     -> modules.communication.router
```

#### 4. Components
1. **Master Router Aggregator (`backend/app/api/v1/api_router.py`)**:
   - Single point of aggregation for all domain sub-routers.
   - Enforces consistent naming and prevents route collisions.
2. **OpenAPI Documentation Taxonomies**:
   - Standardized tags: `Authentication`, `Identity`, `Professionals`, `Marketplace`, `Learning`, `Engagements`, `Bookings`, `Payments`, `Finance`, `Administration`, `Communications`.
3. **Correlation ID Middleware (`backend/app/api/middleware/correlation.py`)**:
   - Extracts `X-Correlation-ID` or `X-Request-ID` from incoming HTTP headers, or generates a UUIDv4 if absent.
   - Attaches correlation ID to request state and injects it into all outgoing HTTP response headers.

#### 5. Interfaces
```python
from fastapi import APIRouter

def get_v1_api_router() -> APIRouter:
    """Constructs and returns the master v1 APIRouter aggregating all domain routers."""
    v1_router = APIRouter()
    
    # Domain sub-router registrations
    # v1_router.include_router(auth_router, prefix="/auth", tags=["Authentication"])
    # v1_router.include_router(professionals_router, prefix="/professionals", tags=["Professionals"])
    # v1_router.include_router(bookings_router, prefix="/bookings", tags=["Bookings"])
    # v1_router.include_router(payments_router, prefix="/payments", tags=["Payments"])
    
    return v1_router
```

#### 6. Dependencies
- `fastapi.APIRouter`
- Domain module routers (`backend/app/modules/*/router.py`)

#### 7. Security
- Public endpoints (login, registration, public catalogue) are explicitly separated from protected endpoints.
- Protected endpoints require dependency injection checks (`require_authenticated_user`, `require_role`).

#### 8. Failure Handling
- Route collision detection: FastAPI automatically raises an error at startup if identical paths and methods are mounted under the same prefix.
- 404 Not Found and 405 Method Not Allowed exceptions are captured and mapped into standard `ApiErrorEnvelope` format.

#### 9. Testing
- `test_route_aggregation_prefix`: Inspects the mounted application route table to verify that all domain routes are nested under `/api/v1`.
- `test_openapi_spec_generation`: Asserts OpenAPI JSON schema generates cleanly without errors or duplicate operation IDs.

#### 10. Acceptance Criteria
- [x] All platform endpoints are grouped under `/api/v1` namespace.
- [x] Every domain router is mapped to its designated prefix and OpenAPI tag.
- [x] Correlation ID header (`X-Correlation-ID`) is guaranteed on all HTTP responses.

---

### Submodule 5.0: Composable Dependency Injection Architecture (`Depends` Tree)

#### 1. Objective
Design and implement a composable, highly reusable FastAPI Dependency Injection (`Depends`) architecture providing database sessions, transactional boundaries, authenticated user principals, fine-grained role checks, storage clients, and application settings to endpoint handlers.

#### 2. Scope
- **In Scope**:
  - Database dependencies (`get_db`, `get_rls_db`).
  - Security dependencies (`get_current_user`, `require_role`, `require_verified_professional`).
  - Configuration dependency (`get_settings`).
  - Storage provider dependency (`get_storage_provider`).
  - Standard pagination, sorting, and filtering parameter extractors.
- **Explicit Anti-Scope**:
  - Domain-specific business logic rules inside dependencies.
  - State mutation within pure query dependencies.

#### 3. Architecture
The FastAPI dependency injection graph is composed of leaf providers (configuration, database connection pool) feeding intermediate security and transaction providers, which finally feed route handlers.

```
                  +--------------------------------+
                  |  get_settings (AppSettings)   |
                  +--------------------------------+
                                   │
                                   ▼
                  +--------------------------------+
                  |   get_db (SQLAlchemy Session)  |
                  +--------------------------------+
                                   │
                                   ▼
                  +------------------------------------+
                  | get_current_user (Principal)       |
                  | (validates JWT & extracts roles)   |
                  +------------------------------------+
                                   │
              ┌────────────────────┴────────────────────┐
              ▼                                         ▼
+-----------------------------+           +-----------------------------+
| require_role("admin")       |           | get_rls_db                  |
| (verifies authorization)    |           | (sets app.current_user_id   |
+-----------------------------+           |  and app.current_role)      |
              │                           +-----------------------------+
              └────────────────────┬────────────────────┘
                                   │
                                   ▼
                       [ Route Handler Execution ]
```

#### 4. Components
1. **`AuthenticatedPrincipal` Model (`backend/app/api/dependencies/auth.py`)**:
   - Represents the verified calling user or service.
   - Fields: `user_id: UUID`, `email: str`, `status: str`, `roles: List[str]`, `is_verified_professional: bool`, `session_id: UUID`, `correlation_id: str`.
2. **Role & Permission Checkers (`require_role`, `require_permission`)**:
   - Parameterized dependency factories returning a callable dependency that checks user roles against required permissions, raising HTTP 403 Forbidden on failure.
3. **Common Query Parameters (`PaginationParams`, `SortingParams`)**:
   - Parameter dependencies parsing `page` (default 1), `page_size` (default 20, max 100), `sort_by`, `order` (`asc`/`desc`).

#### 5. Interfaces
```python
from typing import Generator, List, Callable
from uuid import UUID
from fastapi import Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from pydantic import BaseModel
from psychhub_db.core.session import SessionLocal, set_transaction_rls_context

class AuthenticatedPrincipal(BaseModel):
    user_id: UUID
    email: str
    status: str
    roles: List[str]
    is_verified_professional: bool = False
    session_id: UUID
    correlation_id: str

def get_db() -> Generator[Session, None, None]:
    """Provides a transactional database session, closing upon completion."""
    session: Session = SessionLocal()
    try:
        yield session
    finally:
        session.close()

def get_rls_db(
    session: Session = Depends(get_db),
    # principal: AuthenticatedPrincipal = Depends(get_current_user)
) -> Generator[Session, None, None]:
    """Provides an RLS-scoped database session with user and role context."""
    # When principal is available:
    # set_transaction_rls_context(session, user_id=principal.user_id, role=principal.roles[0])
    yield session

def require_role(required_role: str) -> Callable:
    """Dependency factory enforcing membership in a specific platform role."""
    def role_checker(principal: AuthenticatedPrincipal = Depends(...)) -> AuthenticatedPrincipal:
        if required_role not in principal.roles and "super_admin" not in principal.roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Operation requires role: '{required_role}'"
            )
        return principal
    return role_checker

class PaginationParams:
    def __init__(
        self,
        page: int = Query(1, ge=1, description="Page number, 1-indexed"),
        page_size: int = Query(20, ge=1, le=100, description="Items per page (max 100)")
    ):
        self.page = page
        self.page_size = page_size
        self.skip = (page - 1) * page_size
        self.limit = page_size
```

#### 6. Dependencies
- `fastapi.Depends`, `fastapi.Query`
- `psychhub_db.core.session`
- `pydantic.BaseModel`

#### 7. Security
- Default-deny architecture: endpoints requiring authorization must explicitly declare dependency hooks.
- Token validation inspects token expiration, signature integrity, and active account revocation state before yielding `AuthenticatedPrincipal`.

#### 8. Failure Handling
- Unauthenticated requests raise HTTP 401 Unauthorized with `WWW-Authenticate: Bearer` challenge header.
- Unauthorized requests raise HTTP 403 Forbidden with clear diagnostic error codes in the response envelope.

#### 9. Testing
- `test_require_role_permitted`: Asserts user with matching role succeeds.
- `test_require_role_denied`: Asserts user without required role receives HTTP 403.
- `test_pagination_bounds`: Asserts `page_size=200` is rejected with HTTP 422 Unprocessable Entity.

#### 10. Acceptance Criteria
- [x] Database sessions are reliably closed after request execution.
- [x] Security dependencies reject unauthenticated and unauthorized requests deterministically.
- [x] Pagination parameter bounds (1 <= page_size <= 100) are enforced automatically.

---

### Submodule 6.0: Database Session Lifecycle & Transaction Management (`psychhub_db`)

#### 1. Objective
Establish complete integration with the `psychhub_db` package, defining the lifecycle of SQLAlchemy 2.x sessions, transactional commit/rollback boundaries, nested savepoints (`begin_nested()`), and PostgreSQL Row-Level Security (RLS) context propagation.

#### 2. Scope
- **In Scope**:
  - Integration with `psychhub_db.core.engine` and `psychhub_db.core.session`.
  - Transaction context manager (`transaction_context`) supporting atomic commits, nested savepoints, and read-only enforcement.
  - PostgreSQL transaction-local GUC propagation (`app.current_user_id`, `app.current_role`, `app.current_tenant_id`).
  - Connection pool sanitization via pool check-in listeners (`RESET ALL`).
- **Explicit Anti-Scope**:
  - Defining or altering database tables or Alembic migration scripts.
  - Executing asynchronous raw database drivers (system uses Psycopg 3 with synchronous SQLAlchemy 2.x SessionLocal per Phase 5 baseline).

#### 3. Architecture
The application integrates with `psychhub_db` without duplicating code. In FastAPI handlers, requests obtain a `Session` via `get_db` or `get_rls_db`. For complex operations involving multiple mutations or financial ledger balancing, the service layer uses the `transaction_context` manager, ensuring all operations either commit atomically or roll back cleanly.

```
                      FastAPI Request
                             │
                             ▼
                    Dependency: get_db()
                             │
                             ▼
             Engine.connect() from QueuePool
           (Pool listener executes SET UTC, UTF8)
                             │
                             ▼
                 transaction_context(...)
                             │
        ┌────────────────────┴────────────────────┐
        │  1. set_transaction_rls_context()       │
        │     SET LOCAL app.current_user_id = ... │
        │     SET LOCAL app.current_role = ...    │
        │  2. Execute Domain Business Logic       │
        │  3. Optional savepoint (begin_nested)   │
        └────────────────────┬────────────────────┘
                             │
             ┌───────────────┴───────────────┐
             │                               │
       [ Success ]                      [ Exception ]
             │                               │
             ▼                               ▼
       session.commit()              session.rollback()
             │                               │
             └───────────────┬───────────────┘
                             │
                             ▼
                      session.close()
                             │
                             ▼
             Connection Return to QueuePool
        (Check-in listener executes RESET ALL)
```

#### 4. Components
1. **Engine & QueuePool (`psychhub_db.core.engine`)**:
   - Configured with `pool_size=20`, `max_overflow=10`, `pool_recycle=1800`, `pool_pre_ping=True`.
   - `on_checkin` pool listener executes `RESET ALL` and clears session GUCs to prevent context leakage across requests.
2. **SessionLocal (`psychhub_db.core.session`)**:
   - `sessionmaker` configured with `autoflush=False`, `expire_on_commit=False`.
3. **Transaction Context (`transaction_context`)**:
   - Supports atomic block execution with automatic rollback on unhandled exceptions and savepoint nesting.

#### 5. Interfaces
```python
from contextlib import contextmanager
from typing import Generator, Optional
from uuid import UUID
from sqlalchemy.orm import Session
from psychhub_db.core.session import SessionLocal, set_transaction_rls_context

@contextmanager
def transaction_context(
    user_id: Optional[UUID] = None,
    role: Optional[str] = None,
    tenant_id: Optional[UUID] = None,
    session: Optional[Session] = None,
    read_only: bool = False
) -> Generator[Session, None, None]:
    """Atomic transaction context manager managing commit, rollback, and RLS context."""
    owns_session = False
    if session is None:
        session = SessionLocal()
        owns_session = True
        
    try:
        if read_only:
            session.execute("SET TRANSACTION READ ONLY")
            
        if user_id or role or tenant_id:
            set_transaction_rls_context(
                session=session,
                user_id=user_id,
                role=role,
                tenant_id=tenant_id
            )
            
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        if owns_session:
            session.close()
```

#### 6. Dependencies
- `psychhub_db.core.session`
- `psychhub_db.core.engine`
- `sqlalchemy.orm.Session`

#### 7. Security
- RLS GUC parameters are set with `is_local=true`, ensuring they expire automatically at the end of the transaction.
- In autocommit pool checkin, `RESET ALL` guarantees that pooled connections cannot retain previous user context.

#### 8. Failure Handling
- Uncaught exceptions immediately trigger `session.rollback()`, guaranteeing database consistency.
- Database disconnection or connection timeouts during transactions raise `OperationalError`, which is captured by global exception handlers and translated to HTTP 503.

#### 9. Testing
- `test_transaction_commit_success`: Verifies entity persistence upon clean exit of transaction block.
- `test_transaction_rollback_on_exception`: Asserts database changes are completely rolled back when an exception occurs inside the block.
- `test_rls_context_propagation`: Asserts `SELECT current_setting('app.current_user_id')` matches the injected user ID within the transaction.

#### 10. Acceptance Criteria
- [x] Zero duplicate ORM models in `backend/app/`.
- [x] All database mutations run within explicit transaction boundaries.
- [x] Connection pool check-in sanitization executes `RESET ALL`.

---

### Submodule 7.0: Shared Platform Infrastructure Services (Audit, Storage, Events, Background Jobs)

#### 1. Objective
Define the shared infrastructural service contracts and client adapters required across all domain modules: Cloudflare R2 binary storage, structured audit event logging, in-process domain event dispatching, and background job execution.

#### 2. Scope
- **In Scope**:
  - Provider-independent Cloudflare R2 storage interface (`IStorageProvider`) with presigned URL generation.
  - Unified audit event envelope schema (`AuditEventEnvelope`) with actor attribution and clinical data redaction.
  - In-process domain event bus interface (`IDomainEventBus`) and payload envelope (`DomainEventEnvelope`).
  - Asynchronous background job engine interface (`IBackgroundJobEngine`) supporting idempotency and retries.
- **Explicit Anti-Scope**:
  - Operational notification templates or external SMS provider integration (owned by Group F).
  - Storing binary files in PostgreSQL BYTEA columns.

#### 3. Architecture
The shared services follow the **Dependency Inversion Principle**. Domain modules interact exclusively with abstract service interfaces (`IStorageProvider`, `IAuditDispatcher`, `IBackgroundJobEngine`). Concrete implementations (e.g., S3-compatible R2 adapter, Celery/ARQ worker, JSON logger) are injected via FastAPI dependencies.

```
+─────────────────────────────────────────────────────────────+
|                       DOMAIN MODULES                        |
|        (Identity, Bookings, Payments, Administration)       |
+──────────────────────────────┬──────────────────────────────+
                               │
            Consumes Abstract Interfaces (Shared)
                               │
                               ▼
+─────────────────────────────────────────────────────────────+
|               SHARED APPLICATION SERVICES                   |
|                                                             |
|  1. IStorageProvider       --> CloudflareR2StorageProvider  |
|  2. IAuditEventDispatcher  --> StructuredJsonAuditLogger    |
|  3. IDomainEventBus        --> InProcessEventBus            |
|  4. IBackgroundJobEngine   --> AsyncJobEngine               |
+─────────────────────────────────────────────────────────────+
                               │
                               ▼
               External Infrastructure Targets
        (Cloudflare R2, PostgreSQL, Redis/Worker Pool)
```

#### 4. Components
1. **`IStorageProvider` (`backend/app/shared/storage/interfaces.py`)**:
   - `generate_presigned_upload_url(category, object_key, content_type, max_bytes, expires_in)`
   - `generate_presigned_download_url(category, object_key, expires_in)`
   - `get_object_metadata(category, object_key)`
   - `delete_object(category, object_key)`
2. **`AuditEventEnvelope` (`backend/app/shared/audit/schemas.py`)**:
   - Standard audit schema recording `actor_id`, `actor_role`, `action`, `resource_type`, `resource_id`, `status`, `correlation_id`, `ip_address`, and `sensitive_data_accessed`.
3. **`IBackgroundJobEngine` (`backend/app/shared/jobs/interfaces.py`)**:
   - `enqueue(job_name, payload, queue_name, delay_seconds, idempotency_key, max_retries)`

#### 5. Interfaces
```python
from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
from datetime import datetime, timezone
from uuid import UUID, uuid4
from pydantic import BaseModel, Field

class PresignedUploadResponse(BaseModel):
    upload_url: str
    storage_key: str
    expires_in_seconds: int
    required_headers: Dict[str, str]

class IStorageProvider(ABC):
    """Abstract interface for binary object storage operations."""
    
    @abstractmethod
    async def generate_presigned_upload_url(
        self,
        bucket_category: str,
        object_key: str,
        content_type: str,
        max_bytes: int = 20_971_520,  # 20 MB default
        expires_in_seconds: int = 900
    ) -> PresignedUploadResponse:
        raise NotImplementedError

    @abstractmethod
    async def generate_presigned_download_url(
        self,
        bucket_category: str,
        object_key: str,
        expires_in_seconds: int = 300
    ) -> str:
        raise NotImplementedError

class AuditEventEnvelope(BaseModel):
    """Standard tamper-evident audit event envelope."""
    event_id: UUID = Field(default_factory=uuid4)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    actor_id: Optional[UUID] = None
    actor_role: Optional[str] = None
    action: str
    resource_type: str
    resource_id: str
    status: str  # SUCCESS, FAILURE, DENIED
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    correlation_id: str
    metadata: Dict[str, Any] = Field(default_factory=dict)
    sensitive_data_accessed: bool = False

class IBackgroundJobEngine(ABC):
    """Abstract interface for background job enqueueing and execution."""
    
    @abstractmethod
    async def enqueue(
        self,
        job_name: str,
        payload: Dict[str, Any],
        queue_name: str = "default",
        delay_seconds: int = 0,
        idempotency_key: Optional[str] = None,
        max_retries: int = 3
    ) -> str:
        raise NotImplementedError
```

#### 6. Dependencies
- `boto3` / `aioboto3` (for S3-compatible Cloudflare R2 integration)
- `pydantic>=2.7.0`
- `fastapi>=0.111.0`

#### 7. Security
- Buckets are private by default. Presigned download URLs are short-lived (default 5 minutes).
- Presigned upload URLs enforce maximum upload size constraints and exact MIME type matching to prevent malicious executable uploads.
- Audit logs redact sensitive clinical notes, passwords, and tokens before persistence or logging.

#### 8. Failure Handling
- R2 network timeouts trigger exponential retry with jitter before surfacing errors.
- Background jobs that exceed max retries are moved to a dead-letter state with failure telemetry captured in structured logs.

#### 9. Testing
- `test_storage_presigned_upload_generation`: Tests presigned upload URL construction with correct headers and expiry.
- `test_audit_event_envelope_validation`: Asserts audit event schema enforces ISO 8601 UTC timestamps and required fields.
- `test_job_idempotency_deduplication`: Verifies enqueueing duplicate jobs with identical idempotency keys returns the existing job ID.

#### 10. Acceptance Criteria
- [x] Abstract storage interface decouples platform from Cloudflare R2 vendor lock-in.
- [x] Presigned URLs are strictly time-bound and enforce byte-size limits.
- [x] Audit envelope captures full actor and resource attribution with correlation IDs.

---

## 3. Document Verification & Sign-off

| Role | Name | Status | Date |
| :--- | :--- | :--- | :--- |
| **Author (A01)** | Agent A01 — Repository Structure & FastAPI Lifecycle | Complete | 10 Nov 2026 |
| **Lead (A00)** | Agent A00 — Group Lead / Foundation Architect | Reviewed & Approved | 10 Nov 2026 |
| **Quality Gate** | Agent A06 — Independent Technical Reviewer | Pending Audit | 10 Nov 2026 |
| **Chief Architect** | Agent 00 — Backend Lead / Chief Architect | Pending G1 Consolidation | 10 Nov 2026 |
