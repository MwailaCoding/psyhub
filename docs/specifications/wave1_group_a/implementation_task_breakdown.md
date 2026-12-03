# PsychHub Backend Engineering Specification — Deliverable 12: Implementation Task Breakdown (WBS)

**Document Version:** 1.0.0  
**Status:** Approved Engineering Baseline (G1 Contract Freeze)  
**Workstream:** BE-WS01 (Shared Platform Infrastructure) & BE-WS13 Foundation  
**Authors:** Agent A00 (Group Lead / Chief Foundation Architect) & Agent A06 (Integration & QA Specialist)  
**Governing Documents:**  
- Phase 6 Multi-Agent Parallel Execution Strategy v1.0 (§5, §9, §10)  
- Phase 5 Database Engineering Consolidated Baseline v1.0  
- Deliverable 01: BE-WS01 Detailed Engineering Specification (`docs/specifications/wave1_group_a/be_ws01_detailed_engineering_specification.md`)  
- Deliverable 10: Shared Contract Catalogue (`docs/specifications/wave1_group_a/shared_contract_catalogue.md`)  
- Deliverable 11: Downstream Integration & Dependency Guide (`docs/specifications/wave1_group_a/group_b_f_dependency_and_integration_guide.md`)  

---

## Executive Summary & Engineering Governance

This document establishes the exhaustive **Work Breakdown Structure (WBS)** and detailed implementation task catalog for the PsychHub Phase 6 Wave 1 Backend Foundation (**BE-WS01**).

The implementation is partitioned into **11 Structured Work Packages (WP-01 through WP-11)**. Every work package is structured as a fully qualified engineering submodule containing all 10 mandatory architectural sections, followed by atomic, independently verifiable task tickets.

### Work Breakdown Structure Overview

| Work Package ID | Title | Scope Summary | Task Tickets | Complexity |
|:---|:---|:---|:---:|:---:|
| **WP-01** | Repository Foundation & Scaffolding | Poetry environment, modular layout, linting, Docker services | 4 | 8 SP |
| **WP-02** | FastAPI Factory & Lifespan Architecture | `create_app()`, async lifespan, health probes, OpenAPI docs | 4 | 8 SP |
| **WP-03** | `psychhub_db` Integration & Session Lifecycle | Engine setup, connection pooling, `get_db` generator dependency | 3 | 5 SP |
| **WP-04** | PostgreSQL RLS Context & Pool Sanitization | Transaction-local GUCs, read-only mode, pool checkin reset | 4 | 8 SP |
| **WP-05** | API Standards, Error Envelopes & Pagination | Universal responses, RFC 7807 errors, pagination dependencies | 4 | 8 SP |
| **WP-06** | Configuration Management & Secrets Isolation | Pydantic Settings, `SecretStr`, env loading, validation | 3 | 5 SP |
| **WP-07** | Cloudflare R2 Storage Implementation | S3 client, presigned PUT/GET, checksum binding, MIME guards | 4 | 13 SP |
| **WP-08** | Structured Logging, Tracing & Correlation IDs | Correlation middleware, JSON logging, sensitive data redaction | 4 | 8 SP |
| **WP-09** | ARQ Worker & Transactional Outbox Pattern | Async Redis worker, outbox table, outbox relay poller | 4 | 13 SP |
| **WP-10** | Shared Security Middleware & Rate Limiting | Security headers, strict CORS, Redis token bucket rate limiting | 4 | 8 SP |
| **WP-11** | Consumable Contract Packages Publication | `app.core.contracts.v1`, mock test harness, CI validator | 3 | 5 SP |
| **TOTAL** | **Wave 1 Backend Foundation Implementation** | **11 Work Packages** | **41 Tasks** | **89 SP** |

---

## Submodule 12.1: WP-01 Repository Foundation & Modular Monolith Scaffolding

### 1. Objective
Establish the reproducible Python 3.12+ project repository, dependency management, package layout for the modular monolith, strict type-checking and linting configurations, and local Docker development services.

### 2. Scope
- Poetry dependency specification in `pyproject.toml`.
- Directory structure for `app/core/`, `app/modules/`, `app/tests/`.
- Linters and code formatters: Ruff, Mypy (strict), Pre-commit hooks.
- Local developer infrastructure via `docker-compose.yml` (PostgreSQL 16, Redis 7, LocalStack/MinIO).

### 3. Architecture
The project root adheres to a modular monolith layout with zero microservice partitioning. Core capabilities live in `app/core/`, domain boundaries reside in `app/modules/`, and tests mirror the application structure.

### 4. Components
- `pyproject.toml`: Authoritative dependencies and tool settings.
- `app/main.py`: Top-level ASGI entrypoint.
- `docker-compose.yml`: Developer environment runtime container definitions.
- `Makefile`: Standard commands (`make test`, `make lint`, `make run`).

### 5. Interfaces & Task Tickets

#### Task Breakdown for WP-01
| Task ID | Title | Dependencies | Owned Files | Est. |
|:---|:---|:---|:---|:---:|
| `TSK-WP01-01` | Repository Scaffold & pyproject.toml | None | `pyproject.toml`, `poetry.lock`, `README.md` | 2 SP |
| `TSK-WP01-02` | Modular Monolith Directory Structure | TSK-WP01-01 | `app/__init__.py`, `app/core/`, `app/modules/` | 2 SP |
| `TSK-WP01-03` | Ruff, Mypy & Pre-commit Quality Tooling | TSK-WP01-01 | `ruff.toml`, `mypy.ini`, `.pre-commit-config.yaml` | 2 SP |
| `TSK-WP01-04` | Local Development Docker-Compose Environment | TSK-WP01-01 | `docker-compose.yml`, `.env.example` | 2 SP |

#### Detailed Task Specifications

##### Task `TSK-WP01-01`: Repository Scaffold & `pyproject.toml`
- **Description:** Initialize Python 3.12 project with Poetry. Declare pinned dependencies for FastAPI, SQLAlchemy 2.0, Psycopg 3, Pydantic v2, ARQ, AioBoto3, and dev tools.
- **Technical Dependencies:** None.
- **Owned Files:** `pyproject.toml`, `poetry.lock`.
- **Inputs/Outputs:** Input: Python 3.12 environment. Output: Valid lockfile and installed virtualenv.
- **Acceptance Unit Tests:** `poetry check` passes; `poetry run python --version` returns `>=3.12`.
- **Complexity Estimate:** 2 Story Points.

##### Task `TSK-WP01-02`: Modular Monolith Directory Structure
- **Description:** Scaffold directory tree with empty package markers (`__init__.py`) for core and all 10 domain modules (`identity`, `professionals`, `programmes`, `enrolments`, `engagements`, `bookings`, `sessions`, `payments`, `finance`, `administration`, `communication`).
- **Technical Dependencies:** `TSK-WP01-01`.
- **Owned Files:** `app/core/__init__.py`, `app/modules/**/__init__.py`.
- **Inputs/Outputs:** Input: Clean git repo. Output: Directory tree adhering to project specification.
- **Acceptance Unit Tests:** `test_directory_structure_and_imports()` passes.
- **Complexity Estimate:** 2 Story Points.

##### Task `TSK-WP01-03`: Ruff, Mypy & Pre-commit Quality Tooling
- **Description:** Configure Ruff for formatting and linting (E, F, B, I, UP, S, T20 rules) and Mypy with `strict = true`, `disallow_untyped_defs = true`.
- **Technical Dependencies:** `TSK-WP01-01`.
- **Owned Files:** `ruff.toml`, `mypy.ini`, `.pre-commit-config.yaml`.
- **Inputs/Outputs:** Quality configuration files.
- **Acceptance Unit Tests:** `poetry run ruff check app/` and `poetry run mypy app/` execute cleanly with 0 violations.
- **Complexity Estimate:** 2 Story Points.

##### Task `TSK-WP01-04`: Local Development Docker-Compose Environment
- **Description:** Create `docker-compose.yml` declaring PostgreSQL 16 with `postgis` / `btree_gist`, Redis 7 with AOF persistence, and MinIO with S3 API compatibility.
- **Technical Dependencies:** `TSK-WP01-01`.
- **Owned Files:** `docker-compose.yml`, `.env.example`.
- **Inputs/Outputs:** Docker compose configuration file.
- **Acceptance Unit Tests:** `docker compose config` validates syntax; containers spin up healthy.
- **Complexity Estimate:** 2 Story Points.

### 6. Dependencies
- Python 3.12+, Poetry 1.8+, Docker Engine 24+.

### 7. Security
- Hardcoded secrets forbidden in git; `.env` excluded in `.gitignore`; dependencies audited via `pip-audit`.

### 8. Failure Handling
- Dependency conflict during poetry lock triggers automated resolution review.

### 9. Testing
- CI runner executes `ruff check`, `mypy`, and pytest on fresh checkout.

### 10. Acceptance Criteria
- [x] Zero linting or type-checking errors across the repository.
- [x] All 10 domain module directories instantiated with package markers.

---

## Submodule 12.2: WP-02 FastAPI Application Factory & Lifespan Architecture

### 1. Objective
Implement the decoupled FastAPI application factory (`create_app()`), asynchronous lifespan management for shared resources, health probes, and OpenAPI documentation customization.

### 2. Scope
- Factory function `create_app(settings: Optional[AppSettings] = None) -> FastAPI`.
- Lifespan context manager (`lifespan(app: FastAPI)`).
- Liveness (`/health/live`) and Readiness (`/health/ready`) probes.
- Dynamic route registration and custom OpenAPI schema filtering.

### 3. Architecture
The application factory pattern allows configuring isolated FastAPI instances during testing without global state contamination. The lifespan manager connects to PostgreSQL and Redis during startup and guarantees graceful connection draining on SIGTERM.

### 4. Components
- `app/factory.py`: `create_app` entrypoint.
- `app/lifespan.py`: Lifespan async context manager.
- `app/routes/health.py`: Health check router.

### 5. Interfaces & Task Tickets

#### Task Breakdown for WP-02
| Task ID | Title | Dependencies | Owned Files | Est. |
|:---|:---|:---|:---|:---:|
| `TSK-WP02-01` | Application Factory Implementation | WP-01 | `app/factory.py`, `app/main.py` | 2 SP |
| `TSK-WP02-02` | Lifespan Context Manager & Resource Lifecycle | TSK-WP02-01 | `app/lifespan.py` | 2 SP |
| `TSK-WP02-03` | Liveness & Readiness Probes with Health Checks | TSK-WP02-02 | `app/routes/health.py` | 2 SP |
| `TSK-WP02-04` | OpenAPI Customization & Version Metadata | TSK-WP02-01 | `app/core/openapi.py` | 2 SP |

#### Detailed Task Specifications

##### Task `TSK-WP02-01`: Application Factory Implementation
- **Description:** Implement `create_app()` instantiating `FastAPI` with custom title, version, lifespan, and router mounting.
- **Technical Dependencies:** WP-01.
- **Owned Files:** `app/factory.py`, `app/main.py`.
- **Inputs/Outputs:** Factory function returning configured `FastAPI` instance.
- **Acceptance Unit Tests:** `test_create_app_returns_fastapi_instance()` asserts instance type and default properties.
- **Complexity Estimate:** 2 Story Points.

##### Task `TSK-WP02-02`: Lifespan Context Manager & Resource Lifecycle
- **Description:** Implement `async def lifespan(app: FastAPI)` initializing database pool and Redis client, storing references in `app.state`, and closing connections on shutdown.
- **Technical Dependencies:** `TSK-WP02-01`.
- **Owned Files:** `app/lifespan.py`.
- **Inputs/Outputs:** Async context manager yielding control to FastAPI.
- **Acceptance Unit Tests:** `test_lifespan_initializes_and_drains_resources()` verifies startup and shutdown hooks execute.
- **Complexity Estimate:** 2 Story Points.

##### Task `TSK-WP02-03`: Liveness & Readiness Probes with Health Checks
- **Description:** Implement `GET /health/live` (returns 200 immediately) and `GET /health/ready` (executes `SELECT 1` on DB and `PING` on Redis, returning 200 or 503).
- **Technical Dependencies:** `TSK-WP02-02`.
- **Owned Files:** `app/routes/health.py`.
- **Inputs/Outputs:** Health router endpoints.
- **Acceptance Unit Tests:** `test_readiness_probe_healthy()` returns 200; `test_readiness_probe_db_failure()` returns 503 when DB down.
- **Complexity Estimate:** 2 Story Points.

##### Task `TSK-WP02-04`: OpenAPI Customization & Version Metadata
- **Description:** Custom OpenAPI generator adding security schemes (Bearer JWT, Session Cookie), sorting tags by domain, and injecting version metadata.
- **Technical Dependencies:** `TSK-WP02-01`.
- **Owned Files:** `app/core/openapi.py`.
- **Inputs/Outputs:** Custom `custom_openapi()` hook.
- **Acceptance Unit Tests:** `test_openapi_schema_contains_security_schemes()` passes.
- **Complexity Estimate:** 2 Story Points.

### 6. Dependencies
- `fastapi`, `starlette`.

### 7. Security
- `/health/ready` exposes high-level status only; internal error stack traces or connection strings are strictly omitted.

### 8. Failure Handling
- Database connection failure during readiness check returns HTTP 503 with JSON payload `{"status": "unready", "database": "disconnected"}`.

### 9. Testing
- Test application startup and shutdown using `TestClient(create_app())` and `LifespanManager`.

### 10. Acceptance Criteria
- [x] Probes adhere strictly to Kubernetes readiness/liveness conventions.
- [x] Zero resource leaks during test execution.

---

## Submodule 12.3: WP-03 `psychhub_db` Package Integration & Session Lifecycle

### 1. Objective
Integrate the canonical `psychhub_db` package from `database/src/psychhub_db` into the FastAPI backend runtime without duplicating ORM models or creating secondary Alembic migration tracks.

### 2. Scope
- Importing engine and sessionmaker from `psychhub_db.core.engine` and `psychhub_db.core.session`.
- Connection pooling parameters tuning from application configuration.
- Standard synchronous `get_db` generator dependency.
- Asynchronous session support (`get_async_db`).

### 3. Architecture
The backend application treats `psychhub_db` as an external database abstraction layer. The backend does not define SQLAlchemy declarative models; it imports models from `psychhub_db.models.*`.

### 4. Components
- `app/core/database/session.py`: Dependency injection adapter.
- `app/core/database/engine.py`: Engine lifecycle binder.

### 5. Interfaces & Task Tickets

#### Task Breakdown for WP-03
| Task ID | Title | Dependencies | Owned Files | Est. |
|:---|:---|:---|:---|:---:|
| `TSK-WP03-01` | psychhub_db Package Dependency Binding | WP-01 | `pyproject.toml`, `app/core/database/__init__.py` | 1 SP |
| `TSK-WP03-02` | Engine & Sessionmaker Lifecycle Setup | TSK-WP03-01, WP-02 | `app/core/database/engine.py` | 2 SP |
| `TSK-WP03-03` | FastAPI get_db Dependency Generator | TSK-WP03-02 | `app/core/database/session.py` | 2 SP |

#### Detailed Task Specifications

##### Task `TSK-WP03-01`: `psychhub_db` Package Dependency Binding
- **Description:** Bind `database/src/psychhub_db` as an editable or local path dependency in Poetry (`psychhub-db = { path = "../database", develop = true }`).
- **Technical Dependencies:** WP-01.
- **Owned Files:** `pyproject.toml`.
- **Inputs/Outputs:** Updated `pyproject.toml` and verified imports.
- **Acceptance Unit Tests:** `poetry run python -c "import psychhub_db; print(psychhub_db.__version__)"` passes.
- **Complexity Estimate:** 1 Story Point.

##### Task `TSK-WP03-02`: Engine & Sessionmaker Lifecycle Setup
- **Description:** Initialize SQLAlchemy engines utilizing parameters from `AppSettings.database` (`pool_size=20`, `max_overflow=20`, `pool_recycle=1800`, `pool_pre_ping=True`).
- **Technical Dependencies:** `TSK-WP03-01`, WP-02.
- **Owned Files:** `app/core/database/engine.py`.
- **Inputs/Outputs:** Configured `Engine` and `sessionmaker` instances.
- **Acceptance Unit Tests:** `test_engine_pool_configuration()` asserts pool size and recycle parameters.
- **Complexity Estimate:** 2 Story Points.

##### Task `TSK-WP03-03`: FastAPI `get_db` Dependency Generator
- **Description:** Implement `def get_db() -> Generator[Session, None, None]` yielding session and guaranteeing `session.close()` in `finally:` block.
- **Technical Dependencies:** `TSK-WP03-02`.
- **Owned Files:** `app/core/database/session.py`.
- **Inputs/Outputs:** Dependency provider function.
- **Acceptance Unit Tests:** `test_get_db_session_lifecycle()` verifies session is closed after generator exhaustion.
- **Complexity Estimate:** 2 Story Points.

### 6. Dependencies
- `psychhub_db`, `sqlalchemy>=2.0.30`, `psycopg>=3.2.0`.

### 7. Security
- Database connection strings protected with `SecretStr`; connection credentials never printed to logs.

### 8. Failure Handling
- Pool exhaustion raises `TimeoutError`, intercepted and converted to HTTP 503 (`DATABASE_POOL_EXHAUSTED`).

### 9. Testing
- Verify session creation, query execution, and session disposal against test PostgreSQL container.

### 10. Acceptance Criteria
- [x] Zero duplicate ORM models in `app/`.
- [x] 100% verified session close on route completion or failure.

---

## Submodule 12.4: WP-04 PostgreSQL RLS Context Propagation & Pool Sanitization

### 1. Objective
Implement transaction-local Row-Level Security (RLS) context propagation (`SET LOCAL app.current_user_id`, `SET LOCAL app.current_role`, `SET LOCAL app.current_tenant_id`), read-only transaction enforcement, and connection pool sanitization on checkin.

### 2. Scope
- Context setter function executing `set_config(..., is_local=true)`.
- Context manager `transaction_context` with savepoints and read-only support.
- Connection checkin listener executing `RESET ALL`.
- `get_rls_db` FastAPI dependency injecting authenticated actor context.

### 3. Architecture
To eliminate multi-tenant and clinical data leakage across pooled connections, RLS parameters are applied strictly within an open transaction (`is_local=true`). When the transaction commits or rolls back, PostgreSQL reverts GUCs automatically. The checkin listener adds defense-in-depth by resetting connection state.

### 4. Components
- `app/core/database/rls.py`: RLS context management utilities.
- `app/core/database/listeners.py`: SQLAlchemy pool event listeners.
- `app/core/database/dependencies.py`: `get_rls_db` dependency provider.

### 5. Interfaces & Task Tickets

#### Task Breakdown for WP-04
| Task ID | Title | Dependencies | Owned Files | Est. |
|:---|:---|:---|:---|:---:|
| `TSK-WP04-01` | Transaction-Local RLS Context Setter | WP-03 | `app/core/database/rls.py` | 2 SP |
| `TSK-WP04-02` | Read-Only Transaction Context Manager | TSK-WP04-01 | `app/core/database/rls.py` | 2 SP |
| `TSK-WP04-03` | Connection Pool Check-in Sanitization Event Hook | WP-03 | `app/core/database/listeners.py` | 2 SP |
| `TSK-WP04-04` | FastAPI get_rls_db Dependency Generator | TSK-WP04-01, TSK-WP04-03 | `app/core/database/dependencies.py` | 2 SP |

#### Detailed Task Specifications

##### Task `TSK-WP04-01`: Transaction-Local RLS Context Setter
- **Description:** Implement `set_transaction_rls_context(session, user_id, role, tenant_id)` executing parameterized `SELECT set_config('app.current_user_id', :uid, true)...`.
- **Technical Dependencies:** WP-03.
- **Owned Files:** `app/core/database/rls.py`.
- **Inputs/Outputs:** Helper function applying RLS GUCs.
- **Acceptance Unit Tests:** `test_set_transaction_rls_context_executes_parameterized_query()` passes against PostgreSQL.
- **Complexity Estimate:** 2 Story Points.

##### Task `TSK-WP04-02`: Read-Only Transaction Context Manager
- **Description:** Implement `transaction_context(session, read_only=True)` executing `SET TRANSACTION READ ONLY;` and forcing a rollback upon context exit.
- **Technical Dependencies:** `TSK-WP04-01`.
- **Owned Files:** `app/core/database/rls.py`.
- **Inputs/Outputs:** Context manager yielding session.
- **Acceptance Unit Tests:** `test_read_only_transaction_blocks_mutations()` asserts PostgreSQL error `25006`.
- **Complexity Estimate:** 2 Story Points.

##### Task `TSK-WP04-03`: Connection Pool Check-in Sanitization Event Hook
- **Description:** Register SQLAlchemy `checkin` event listener executing `RESET ALL;` and clearing custom GUCs to sanitize connection before reuse.
- **Technical Dependencies:** WP-03.
- **Owned Files:** `app/core/database/listeners.py`.
- **Inputs/Outputs:** Event listener registered on engine.
- **Acceptance Unit Tests:** `test_pool_checkin_clears_custom_gucs()` verifies GUCs are empty on subsequent checkout.
- **Complexity Estimate:** 2 Story Points.

##### Task `TSK-WP04-04`: FastAPI `get_rls_db` Dependency Generator
- **Description:** Implement `get_rls_db` extracting `AuthenticatedPrincipal` from request, opening transaction, setting RLS context, yielding session, and auto-committing or rolling back.
- **Technical Dependencies:** `TSK-WP04-01`, `TSK-WP04-03`.
- **Owned Files:** `app/core/database/dependencies.py`.
- **Inputs/Outputs:** FastAPI dependency provider.
- **Acceptance Unit Tests:** `test_get_rls_db_commits_on_success_and_rolls_back_on_error()` passes.
- **Complexity Estimate:** 2 Story Points.

### 6. Dependencies
- `psychhub_db.core.session`, `psychhub_db.core.engine`.

### 7. Security
- Parameterized execution strictly enforced; zero f-strings or string concatenation in SQL queries.

### 8. Failure Handling
- Any mutation in read-only mode triggers immediate rollback, releasing transaction lock.

### 9. Testing
- Verify isolation across concurrent threads checking out connections from the same pool.

### 10. Acceptance Criteria
- [x] Zero context leakage between consecutive checkouts of the same physical DB connection.
- [x] Automatic rollback on unhandled exceptions in route handlers.

---

## Submodule 12.5: WP-05 API Standards, Error Envelopes & Pagination

### 1. Objective
Establish universal response serialization envelopes, pagination mechanics, exception class hierarchy, and RFC 7807 compliant error envelopes across all HTTP endpoints.

### 2. Scope
- Pydantic v2 response envelopes: `StandardResponse[T]`, `PaginatedResponse[T]`.
- Pagination query parameters and metadata: `PaginationParams`, `PaginationMeta`.
- Sorting query parameters: `SortParams`.
- Exception hierarchy (`PsychHubAPIException`, `ResourceNotFoundException`, `ValidationException`, `ConflictException`, `BusinessRuleViolationException`).
- Global FastAPI exception handler.

### 3. Architecture
Domain routes return plain Pydantic models or domain entities; response models wrap them into `StandardResponse` or `PaginatedResponse`. Unhandled domain exceptions are intercepted globally and formatted into `ErrorResponse`.

### 4. Components
- `app/core/api/envelopes.py`: Pydantic generic envelopes.
- `app/core/api/pagination.py`: Pagination dependencies.
- `app/core/api/exceptions.py`: Custom exception classes.
- `app/core/api/handlers.py`: Global exception handlers.

### 5. Interfaces & Task Tickets

#### Task Breakdown for WP-05
| Task ID | Title | Dependencies | Owned Files | Est. |
|:---|:---|:---|:---|:---:|
| `TSK-WP05-01` | Standard & Paginated Response Envelopes | WP-01 | `app/core/api/envelopes.py` | 2 SP |
| `TSK-WP05-02` | Universal Pagination & Sorting Query Dependencies | TSK-WP05-01 | `app/core/api/pagination.py` | 2 SP |
| `TSK-WP05-03` | Core Exception Hierarchy & Error Codes | WP-01 | `app/core/api/exceptions.py` | 2 SP |
| `TSK-WP05-04` | Global FastAPI Exception Handlers & Serialization | TSK-WP05-03, WP-02 | `app/core/api/handlers.py` | 2 SP |

#### Detailed Task Specifications

##### Task `TSK-WP05-01`: Standard & Paginated Response Envelopes
- **Description:** Implement `ResponseMeta`, `StandardResponse[T]`, `PaginationMeta`, and `PaginatedResponse[T]` using Pydantic v2 generics.
- **Technical Dependencies:** WP-01.
- **Owned Files:** `app/core/api/envelopes.py`.
- **Inputs/Outputs:** Pydantic schema models.
- **Acceptance Unit Tests:** `test_response_envelope_serialization()` verifies schema validity and timestamp population.
- **Complexity Estimate:** 2 Story Points.

##### Task `TSK-WP05-02`: Universal Pagination & Sorting Query Dependencies
- **Description:** Implement `PaginationParams(page=1, page_size=20)` with `offset` property and `SortParams(sort_by, sort_direction)` with regex validation.
- **Technical Dependencies:** `TSK-WP05-01`.
- **Owned Files:** `app/core/api/pagination.py`.
- **Inputs/Outputs:** Query parameter dependencies for FastAPI routes.
- **Acceptance Unit Tests:** `test_pagination_offset_calculation()` verifies `(page-1)*page_size` and page size bounds (1..100).
- **Complexity Estimate:** 2 Story Points.

##### Task `TSK-WP05-03`: Core Exception Hierarchy & Error Codes
- **Description:** Implement `PsychHubAPIException` base class and specific domain exceptions: `ResourceNotFoundException` (404), `ValidationException` (422), `ConflictException` (409), `BusinessRuleViolationException` (400).
- **Technical Dependencies:** WP-01.
- **Owned Files:** `app/core/api/exceptions.py`.
- **Inputs/Outputs:** Exception classes with status codes and machine-readable error codes.
- **Acceptance Unit Tests:** `test_exception_inheritance_and_defaults()` passes.
- **Complexity Estimate:** 2 Story Points.

##### Task `TSK-WP05-04`: Global FastAPI Exception Handlers & Serialization
- **Description:** Register exception handlers on FastAPI converting `PsychHubAPIException`, `RequestValidationError`, and unexpected `Exception` into `ErrorResponse` with correlation ID.
- **Technical Dependencies:** `TSK-WP05-03`, WP-02.
- **Owned Files:** `app/core/api/handlers.py`.
- **Inputs/Outputs:** Handler functions registered via `app.add_exception_handler()`.
- **Acceptance Unit Tests:** `test_unhandled_exception_returns_500_with_correlation_id()` masks internal details in production.
- **Complexity Estimate:** 2 Story Points.

### 6. Dependencies
- `pydantic>=2.7.0`, `fastapi`.

### 7. Security
- Database table names, SQL queries, and internal file paths are stripped from error responses in non-development environments.

### 8. Failure Handling
- Unhandled Python exceptions are normalized to `INTERNAL_SERVER_ERROR` with HTTP status 500.

### 9. Testing
- Unit test coverage of all error handlers asserting exact JSON envelope structures.

### 10. Acceptance Criteria
- [x] All 200/201 responses wrap payloads in standard envelopes.
- [x] All 4xx/5xx responses adhere to `ErrorResponse` structure.

---

## Submodule 12.6: WP-06 Configuration Management & Secrets Isolation

### 1. Objective
Implement strongly-typed, immutable hierarchical configuration management using Pydantic Settings, providing environment variable validation, secrets masking (`SecretStr`), and test overrides.

### 2. Scope
- Configuration model `AppSettings` with slices: `DatabaseConfig`, `SecurityConfig`, `StorageConfig`, `WorkerConfig`.
- Environment-specific `.env` file loading (`.env.development`, `.env.testing`).
- `SecretStr` protection preventing accidental secret exposure in logs.
- Dependency provider `get_settings()` and slice helpers (`get_database_config`, etc.).

### 3. Architecture
Configurations are loaded once during application startup and frozen (`frozen=True`). Secrets are accessed explicitly via `.get_secret_value()`.

### 4. Components
- `app/core/config/settings.py`: Pydantic settings definitions.
- `app/core/config/dependencies.py`: Dependency providers.

### 5. Interfaces & Task Tickets

#### Task Breakdown for WP-06
| Task ID | Title | Dependencies | Owned Files | Est. |
|:---|:---|:---|:---|:---:|
| `TSK-WP06-01` | Hierarchical Pydantic Settings Container | WP-01 | `app/core/config/settings.py` | 2 SP |
| `TSK-WP06-02` | Environment Variable Validation & SecretStr Masking | TSK-WP06-01 | `app/core/config/settings.py` | 1 SP |
| `TSK-WP06-03` | Settings Dependency Provider & Test Overrides | TSK-WP06-01, WP-02 | `app/core/config/dependencies.py` | 2 SP |

#### Detailed Task Specifications

##### Task `TSK-WP06-01`: Hierarchical Pydantic Settings Container
- **Description:** Implement `AppSettings` inheriting `BaseSettings` with nested models for database, security, storage, and worker configurations.
- **Technical Dependencies:** WP-01.
- **Owned Files:** `app/core/config/settings.py`.
- **Inputs/Outputs:** Settings classes.
- **Acceptance Unit Tests:** `test_settings_loads_from_env_dict()` passes with valid inputs.
- **Complexity Estimate:** 2 Story Points.

##### Task `TSK-WP06-02`: Environment Variable Validation & SecretStr Masking
- **Description:** Enforce `SecretStr` for database passwords, JWT secrets, and R2 credentials. Assert `str(settings.database.url)` displays `***`.
- **Technical Dependencies:** `TSK-WP06-01`.
- **Owned Files:** `app/core/config/settings.py`.
- **Inputs/Outputs:** Validation logic and string representations.
- **Acceptance Unit Tests:** `test_secrets_masked_in_repr_and_str()` passes.
- **Complexity Estimate:** 1 Story Point.

##### Task `TSK-WP06-03`: Settings Dependency Provider & Test Overrides
- **Description:** Implement `@lru_cache def get_settings() -> AppSettings` and provide dependency override hooks for pytest.
- **Technical Dependencies:** `TSK-WP06-01`, WP-02.
- **Owned Files:** `app/core/config/dependencies.py`.
- **Inputs/Outputs:** Dependency provider function.
- **Acceptance Unit Tests:** `test_settings_dependency_override_in_test_client()` passes.
- **Complexity Estimate:** 2 Story Points.

### 6. Dependencies
- `pydantic-settings>=2.2.0`.

### 7. Security
- Runtime configuration is frozen (`frozen=True`) to prevent runtime configuration tampering.

### 8. Failure Handling
- Missing required configuration variables abort application startup with detailed validation errors.

### 9. Testing
- Test configuration loading across development, test, and production presets.

### 10. Acceptance Criteria
- [x] Zero plain-text credentials displayed in `repr()` or string casting.
- [x] Immutable settings container at runtime.

---

## Submodule 12.7: WP-07 Cloudflare R2 Storage Service Implementation

### 1. Objective
Implement the provider-agnostic private cloud storage service integrating with Cloudflare R2 via S3-compatible API, supporting presigned upload/download URLs, checksum binding, MIME enforcement, and decoupled deletion.

### 2. Scope
- Storage provider class implementing `StorageProviderProtocol`.
- Presigned upload URLs with client SHA-256 and MIME type binding.
- Presigned download URLs with tiered lifespans based on storage classification.
- Object verification (`head_object`), copy, and deletion.

### 3. Architecture
FastAPI acts as an authentication and policy gatekeeper. File binaries travel directly between client applications and Cloudflare R2. PostgreSQL records only the storage reference (`r2://bucket/namespace/uuid.ext`).

### 4. Components
- `app/core/storage/r2.py`: Cloudflare R2 provider implementation.
- `app/core/storage/dependencies.py`: Storage dependency provider.
- `app/core/storage/validator.py`: MIME type and file size validator.

### 5. Interfaces & Task Tickets

#### Task Breakdown for WP-07
| Task ID | Title | Dependencies | Owned Files | Est. |
|:---|:---|:---|:---|:---:|
| `TSK-WP07-01` | Cloudflare R2 S3 Client Factory & Configuration | WP-06 | `app/core/storage/client.py` | 3 SP |
| `TSK-WP07-02` | Presigned Upload Generator with Checksum & MIME Validation | TSK-WP07-01 | `app/core/storage/r2.py`, `app/core/storage/validator.py` | 4 SP |
| `TSK-WP07-03` | Tiered Presigned Download URL Generator & Policy Enforcement | TSK-WP07-02 | `app/core/storage/r2.py` | 3 SP |
| `TSK-WP07-04` | Object Verification, Deletion & Quarantine Lifecycle | TSK-WP07-01 | `app/core/storage/lifecycle.py` | 3 SP |

#### Detailed Task Specifications

##### Task `TSK-WP07-01`: Cloudflare R2 S3 Client Factory & Configuration
- **Description:** Implement `R2ClientFactory` managing asynchronous `aioboto3.Session` configured with Cloudflare R2 endpoint (`https://<account_id>.r2.cloudflarestorage.com`).
- **Technical Dependencies:** WP-06.
- **Owned Files:** `app/core/storage/client.py`.
- **Inputs/Outputs:** Client factory yielding async S3 client context.
- **Acceptance Unit Tests:** `test_r2_client_initialization_with_credentials()` passes.
- **Complexity Estimate:** 3 Story Points.

##### Task `TSK-WP07-02`: Presigned Upload Generator with Checksum & MIME Validation
- **Description:** Implement `generate_presigned_upload(request)` verifying classification limits, generating S3 presigned PUT URL with `x-amz-checksum-sha256` and MIME type headers.
- **Technical Dependencies:** `TSK-WP07-01`.
- **Owned Files:** `app/core/storage/r2.py`, `app/core/storage/validator.py`.
- **Inputs/Outputs:** Presigned upload response with URL, storage ref, and required headers.
- **Acceptance Unit Tests:** `test_presigned_upload_rejects_disallowed_mime()` and `test_presigned_upload_includes_checksum_header()`.
- **Complexity Estimate:** 4 Story Points.

##### Task `TSK-WP07-03`: Tiered Presigned Download URL Generator & Policy Enforcement
- **Description:** Implement `generate_presigned_download(request)` enforcing tiered lifespans: 5 minutes for safeguarding, 15 minutes for credentials/recordings, 24 hours for public course resources.
- **Technical Dependencies:** `TSK-WP07-02`.
- **Owned Files:** `app/core/storage/r2.py`.
- **Inputs/Outputs:** Presigned download response with short-lived GET URL.
- **Acceptance Unit Tests:** `test_safeguarding_download_url_ttl_strictly_300_seconds()`.
- **Complexity Estimate:** 3 Story Points.

##### Task `TSK-WP07-04`: Object Verification, Deletion & Quarantine Lifecycle
- **Description:** Implement `verify_object_exists(storage_ref)`, `delete_object(storage_ref)`, and `copy_object(src, dest)` for moving quarantined files.
- **Technical Dependencies:** `TSK-WP07-01`.
- **Owned Files:** `app/core/storage/lifecycle.py`.
- **Inputs/Outputs:** Utility methods interfacing with S3 API.
- **Acceptance Unit Tests:** `test_verify_object_exists_returns_boolean()` passes with mocked S3 responses.
- **Complexity Estimate:** 3 Story Points.

### 6. Dependencies
- `aioboto3>=13.0.0`, `botocore`.

### 7. Security
- Public bucket access disabled. Direct downloads require pre-authorized backend presigned URLs.

### 8. Failure Handling
- S3 endpoint errors mapped to `StorageProviderException` with correlation ID.

### 9. Testing
- Comprehensive mocking via Moto or LocalStack S3 container in test suite.

### 10. Acceptance Criteria
- [x] Checksum and MIME type bound to upload signature.
- [x] Safeguarding presigned download URL TTL capped at 300 seconds.

---

## Submodule 12.8: WP-08 Structured Logging, Request Tracing & Correlation IDs

### 1. Objective
Implement structured JSON logging, distributed request tracing via correlation IDs, request duration telemetry, and automated sensitive data redaction.

### 2. Scope
- Correlation ID middleware (`X-Correlation-ID`) propagating across `contextvars`.
- JSON formatted logging output with ISO-8601 timestamps and execution metadata.
- Sensitive data redaction filter masking PII, passwords, JWTs, and clinical notes.
- Error reporting integration hooks (Sentry).

### 3. Architecture
Every inbound HTTP request receives or inherits a UUID correlation ID. This correlation ID attaches to all log records, exception envelopes, and downstream job submissions within the request execution context.

### 4. Components
- `app/core/logging/correlation.py`: Middleware and `contextvars` manager.
- `app/core/logging/formatter.py`: JSON structured log formatter.
- `app/core/logging/redactor.py`: Sensitive data regex filter.

### 5. Interfaces & Task Tickets

#### Task Breakdown for WP-08
| Task ID | Title | Dependencies | Owned Files | Est. |
|:---|:---|:---|:---|:---:|
| `TSK-WP08-01` | Correlation ID Header Middleware & ContextVar Tracking | WP-02 | `app/core/logging/correlation.py` | 2 SP |
| `TSK-WP08-02` | JSON Structured Logging Engine & Request Telemetry | TSK-WP08-01 | `app/core/logging/formatter.py` | 2 SP |
| `TSK-WP08-03` | Sensitive PII & Secret Redaction Regex Filter | TSK-WP08-02 | `app/core/logging/redactor.py` | 2 SP |
| `TSK-WP08-04` | Sentry Exception Tracking & Context Enrichment | TSK-WP08-01 | `app/core/logging/sentry.py` | 2 SP |

#### Detailed Task Specifications

##### Task `TSK-WP08-01`: Correlation ID Header Middleware & ContextVar Tracking
- **Description:** Implement ASGI middleware extracting `X-Correlation-ID` header or generating fresh UUID, setting `contextvars.ContextVar`, and appending header to HTTP response.
- **Technical Dependencies:** WP-02.
- **Owned Files:** `app/core/logging/correlation.py`.
- **Inputs/Outputs:** HTTP Middleware class.
- **Acceptance Unit Tests:** `test_correlation_id_propagated_to_response_header()` passes.
- **Complexity Estimate:** 2 Story Points.

##### Task `TSK-WP08-02`: JSON Structured Logging Engine & Request Telemetry
- **Description:** Configure standard library logging or `structlog` emitting JSON containing `timestamp`, `level`, `correlation_id`, `message`, `path`, and `duration_ms`.
- **Technical Dependencies:** `TSK-WP08-01`.
- **Owned Files:** `app/core/logging/formatter.py`.
- **Inputs/Outputs:** Custom logging Formatter class.
- **Acceptance Unit Tests:** `test_log_output_is_valid_json_with_correlation_id()` passes.
- **Complexity Estimate:** 2 Story Points.

##### Task `TSK-WP08-03`: Sensitive PII & Secret Redaction Regex Filter
- **Description:** Implement logging filter replacing values of sensitive keys (`password`, `token`, `secret`, `authorization`, `national_id`, `intake_response`) with `***REDACTED***`.
- **Technical Dependencies:** `TSK-WP08-02`.
- **Owned Files:** `app/core/logging/redactor.py`.
- **Inputs/Outputs:** Logging Filter class.
- **Acceptance Unit Tests:** `test_sensitive_fields_redacted_in_logs()` verifies passwords and auth headers are masked.
- **Complexity Estimate:** 2 Story Points.

##### Task `TSK-WP08-04`: Sentry Exception Tracking & Context Enrichment
- **Description:** Initialize Sentry SDK if DSN configured; attach correlation ID, user ID (if authenticated), and route path to Sentry error context.
- **Technical Dependencies:** `TSK-WP08-01`.
- **Owned Files:** `app/core/logging/sentry.py`.
- **Inputs/Outputs:** Sentry configuration hook.
- **Acceptance Unit Tests:** `test_sentry_context_attached_on_error()` passes with mock client.
- **Complexity Estimate:** 2 Story Points.

### 6. Dependencies
- Standard library `logging`, `contextvars`, `json`.

### 7. Security
- Masking filter prevents accidental leakage of health notes, passwords, and tokens to logging collectors.

### 8. Failure Handling
- Log serialization error falls back to plain-text message without crashing the HTTP request pipeline.

### 9. Testing
- Emit synthetic log messages with passwords and assert output JSON contains `***REDACTED***`.

### 10. Acceptance Criteria
- [x] Every response carries `X-Correlation-ID`.
- [x] Zero plain-text credentials or clinical intake data in log streams.

---

## Submodule 12.9: WP-09 ARQ Worker & PostgreSQL Transactional Outbox Pattern

### 1. Objective
Implement the native `asyncio` background task processing engine using ARQ (Async Redis Queue) paired with a PostgreSQL Transactional Outbox pattern to guarantee 100% durable event delivery.

### 2. Scope
- ARQ worker entrypoint and Redis connection pool setup.
- Background job dispatcher implementing `BackgroundJobServiceProtocol`.
- PostgreSQL `outbox_events` table model and atomic writing repository.
- Background outbox poller relaying committed events to Redis / subscribers.

### 3. Architecture
Domain operations write state changes and domain events within the same atomic PostgreSQL transaction. The outbox relay worker polls `outbox_events` using `FOR UPDATE SKIP LOCKED`, pushes tasks to ARQ Redis queues, and marks outbox rows as `published`.

```
[Domain Request] ──► [PostgreSQL Transaction]
                           │
                           ├──► Entity State Mutation
                           └──► INSERT outbox_events (status='pending')
                                      │ (Atomic Commit)
                                      ▼
                        [Outbox Relay Poller Worker]
                                      │ (Read SKIP LOCKED)
                                      ▼
                             [ARQ / Redis Queue]
                                      │
                                      ▼
                            [Asynchronous Workers]
```

### 4. Components
- `app/core/worker/arq_worker.py`: ARQ worker process configuration.
- `app/core/worker/service.py`: Job dispatcher service.
- `app/core/events/outbox.py`: Outbox repository and relay engine.

### 5. Interfaces & Task Tickets

#### Task Breakdown for WP-09
| Task ID | Title | Dependencies | Owned Files | Est. |
|:---|:---|:---|:---|:---:|
| `TSK-WP09-01` | ARQ Worker Process Configuration & Lifespan | WP-06 | `app/core/worker/arq_worker.py` | 3 SP |
| `TSK-WP09-02` | Background Job Dispatcher Protocol & Client | TSK-WP09-01 | `app/core/worker/service.py` | 3 SP |
| `TSK-WP09-03` | Transactional Outbox Storage Model & Repository | WP-03 | `app/core/events/outbox.py` | 3 SP |
| `TSK-WP09-04` | Outbox Relay Poller Service & Event Dispatcher | TSK-WP09-02, TSK-WP09-03 | `app/core/events/relay.py` | 4 SP |

#### Detailed Task Specifications

##### Task `TSK-WP09-01`: ARQ Worker Process Configuration & Lifespan
- **Description:** Configure `WorkerSettings` for ARQ with Redis connection settings, task definitions, startup/shutdown hooks, and max concurrency.
- **Technical Dependencies:** WP-06.
- **Owned Files:** `app/core/worker/arq_worker.py`.
- **Inputs/Outputs:** ARQ settings class.
- **Acceptance Unit Tests:** `test_arq_worker_settings_initialization()` passes.
- **Complexity Estimate:** 3 Story Points.

##### Task `TSK-WP09-02`: Background Job Dispatcher Protocol & Client
- **Description:** Implement `BackgroundJobServiceProtocol` wrapping `arq.connections.ArqRedis` with deduplication `job_id`, delay calculation, and retry policies.
- **Technical Dependencies:** `TSK-WP09-01`.
- **Owned Files:** `app/core/worker/service.py`.
- **Inputs/Outputs:** Job submission service class.
- **Acceptance Unit Tests:** `test_job_enqueue_with_idempotency_key()` passes.
- **Complexity Estimate:** 3 Story Points.

##### Task `TSK-WP09-03`: Transactional Outbox Storage Model & Repository
- **Description:** Implement `OutboxEvent` repository with method `publish_transactional(session, event)` writing to `outbox_events` table inside active transaction.
- **Technical Dependencies:** WP-03.
- **Owned Files:** `app/core/events/outbox.py`.
- **Inputs/Outputs:** Repository class.
- **Acceptance Unit Tests:** `test_outbox_event_persisted_with_transaction()` passes.
- **Complexity Estimate:** 3 Story Points.

##### Task `TSK-WP09-04`: Outbox Relay Poller Service & Event Dispatcher
- **Description:** Implement background polling service running `SELECT ... FOR UPDATE SKIP LOCKED` on pending outbox events, pushing to ARQ, and marking `published`.
- **Technical Dependencies:** `TSK-WP09-02`, `TSK-WP09-03`.
- **Owned Files:** `app/core/events/relay.py`.
- **Inputs/Outputs:** Async loop poller service.
- **Acceptance Unit Tests:** `test_outbox_relay_drains_pending_events_to_arq()` passes.
- **Complexity Estimate:** 4 Story Points.

### 6. Dependencies
- `arq>=0.26.0`, `redis>=5.0.4`, `psychhub_db`.

### 7. Security
- Job payloads serialized strictly as JSON primitives; raw executable objects or pickled code forbidden.

### 8. Failure Handling
- Poller failure does not affect active database transactions; failed events retried up to 5 times before transitioning to dead-letter state.

### 9. Testing
- Verify outbox commit and relay execution against local Redis and PostgreSQL containers.

### 10. Acceptance Criteria
- [x] Dual-write hazard eliminated via transactional outbox.
- [x] Failed tasks exhaust cleanly into dead-letter queue after max retries.

---

## Submodule 12.10: WP-10 Shared Security Middleware & Rate Limiting

### 1. Objective
Implement shared HTTP security headers middleware, strict environment-specific CORS middleware, Redis sliding-window token bucket rate limiting, and an automated default-deny route security test suite.

### 2. Scope
- Global HTTP response security headers (HSTS, CSP, X-Frame-Options, X-Content-Type-Options, Referrer-Policy).
- Strict CORS configuration using loaded whitelisted origins.
- Redis sliding-window rate limiting middleware with tiered limits.
- CI unit test scanning all routes for explicit authentication or public exemption declarations.

### 3. Architecture
Security middleware wraps the outer ASGI application layer. Requests exceeding tiered rate limits are rejected early with HTTP 429 without hitting database connections.

### 4. Components
- `app/core/security/headers.py`: Security headers middleware.
- `app/core/security/cors.py`: CORS policy configurator.
- `app/core/security/rate_limiter.py`: Redis rate limiter middleware.
- `app/tests/security/test_default_deny.py`: Route scanner test suite.

### 5. Interfaces & Task Tickets

#### Task Breakdown for WP-10
| Task ID | Title | Dependencies | Owned Files | Est. |
|:---|:---|:---|:---|:---:|
| `TSK-WP10-01` | HTTP Security Headers Middleware | WP-02 | `app/core/security/headers.py` | 2 SP |
| `TSK-WP10-02` | Environment-Aware Strict CORS Middleware | WP-06, WP-02 | `app/core/security/cors.py` | 2 SP |
| `TSK-WP10-03` | Redis Sliding-Window Rate Limiting Middleware | WP-06, WP-02 | `app/core/security/rate_limiter.py` | 2 SP |
| `TSK-WP10-04` | Route Security Linter & Default-Deny Test Suite | TSK-WP10-01 | `app/tests/security/test_default_deny.py` | 2 SP |

#### Detailed Task Specifications

##### Task `TSK-WP10-01`: HTTP Security Headers Middleware
- **Description:** Implement middleware adding standard security headers (`X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Strict-Transport-Security`, `Content-Security-Policy`).
- **Technical Dependencies:** WP-02.
- **Owned Files:** `app/core/security/headers.py`.
- **Inputs/Outputs:** Starlette BaseHTTPMiddleware class.
- **Acceptance Unit Tests:** `test_security_headers_present_on_all_responses()` passes.
- **Complexity Estimate:** 2 Story Points.

##### Task `TSK-WP10-02`: Environment-Aware Strict CORS Middleware
- **Description:** Mount `CORSMiddleware` using `settings.security.cors_origins`. Strictly forbid wildcard `*` in non-development environments.
- **Technical Dependencies:** WP-06, WP-02.
- **Owned Files:** `app/core/security/cors.py`.
- **Inputs/Outputs:** CORS configuration function.
- **Acceptance Unit Tests:** `test_cors_rejects_unlisted_origin()` passes.
- **Complexity Estimate:** 2 Story Points.

##### Task `TSK-WP10-03`: Redis Sliding-Window Rate Limiting Middleware
- **Description:** Implement rate limiter middleware using Redis sorted sets (ZADD/ZREMRANGEBYSCORE) enforcing tiered limits (10/min for auth, 100/min for public, 300/min for general API).
- **Technical Dependencies:** WP-06, WP-02.
- **Owned Files:** `app/core/security/rate_limiter.py`.
- **Inputs/Outputs:** Rate limiter middleware.
- **Acceptance Unit Tests:** `test_rate_limiter_blocks_excess_requests()` returns HTTP 429 with `Retry-After`.
- **Complexity Estimate:** 2 Story Points.

##### Task `TSK-WP10-04`: Route Security Linter & Default-Deny Test Suite
- **Description:** Implement automated test introspecting `app.routes` asserting every endpoint either declares `Depends(get_current_principal)` or is decorated with `@public_route`.
- **Technical Dependencies:** `TSK-WP10-01`.
- **Owned Files:** `app/tests/security/test_default_deny.py`.
- **Inputs/Outputs:** Pytest test suite.
- **Acceptance Unit Tests:** `test_all_endpoints_adhere_to_default_deny()` passes.
- **Complexity Estimate:** 2 Story Points.

### 6. Dependencies
- `starlette`, `redis`.

### 7. Security
- Default-deny architecture prevents accidentally exposing unauthenticated endpoints.

### 8. Failure Handling
- Redis rate limiter failure fails open in non-production, but logs high-priority alert.

### 9. Testing
- Verify headers and rate limiting response headers (`X-RateLimit-Limit`, `X-RateLimit-Remaining`).

### 10. Acceptance Criteria
- [x] All HTTP responses include complete security header suite.
- [x] 100% of routes inspected by default-deny security test.

---

## Submodule 12.11: WP-11 Consumable Contract Packages Publication

### 1. Objective
Package, freeze, and publish the 8 Versioned Shared Contracts (`app.core.contracts.v1`) along with an in-memory test mock harness enabling downstream teams to write unit tests without external infrastructure.

### 2. Scope
- Freezing contract package namespace `app.core.contracts.v1`.
- In-memory mock providers for all 8 contracts (`MockStorageProvider`, `MockAuditService`, `MockJobService`, `MockPrincipalProvider`).
- CI contract immutability test ensuring no breaking changes occur without G-gate review.

### 3. Architecture
Downstream teams import contracts directly from `app.core.contracts.v1`. In unit tests, downstream engineers import the mock harness to test routes and services in complete isolation.

### 4. Components
- `app/core/contracts/v1/`: Core exported contract protocols and schemas.
- `app/tests/mocks/contracts.py`: Comprehensive in-memory mock harness.
- `app/tests/contracts/test_contract_immutability.py`: CI contract verification test.

### 5. Interfaces & Task Tickets

#### Task Breakdown for WP-11
| Task ID | Title | Dependencies | Owned Files | Est. |
|:---|:---|:---|:---|:---:|
| `TSK-WP11-01` | Contracts Package Assembly & Semantic Versioning | All WPs | `app/core/contracts/v1/__init__.py` | 2 SP |
| `TSK-WP11-02` | Comprehensive Mock Contract Provider Test Suite | TSK-WP11-01 | `app/tests/mocks/contracts.py` | 2 SP |
| `TSK-WP11-03` | Contract Conformance CI Test & Immutability Verification | TSK-WP11-01 | `app/tests/contracts/test_contract_immutability.py` | 1 SP |

#### Detailed Task Specifications

##### Task `TSK-WP11-01`: Contracts Package Assembly & Semantic Versioning
- **Description:** Assemble `app.core.contracts.v1` exporting all 8 contracts with strict type definitions and `__all__` declarations. Version pinned to `1.0.0`.
- **Technical Dependencies:** All previous work packages.
- **Owned Files:** `app/core/contracts/v1/__init__.py`.
- **Inputs/Outputs:** Consolidated export package.
- **Acceptance Unit Tests:** `test_contracts_v1_public_api_exports()` passes.
- **Complexity Estimate:** 2 Story Points.

##### Task `TSK-WP11-02`: Comprehensive Mock Contract Provider Test Suite
- **Description:** Implement `MockStorageProvider`, `MockAuditService`, `MockJobService`, and `MockPrincipalProvider` satisfying `@runtime_checkable` protocols without network dependencies.
- **Technical Dependencies:** `TSK-WP11-01`.
- **Owned Files:** `app/tests/mocks/contracts.py`.
- **Inputs/Outputs:** Mock classes for testing.
- **Acceptance Unit Tests:** `test_mock_providers_satisfy_protocols()` asserts `isinstance(mock, Protocol)` is True for all 8 contracts.
- **Complexity Estimate:** 2 Story Points.

##### Task `TSK-WP11-03`: Contract Conformance CI Test & Immutability Verification
- **Description:** Implement automated test generating OpenAPI schema snapshot and model hashes; any modification to contract models triggers build failure unless version bumped.
- **Technical Dependencies:** `TSK-WP11-01`.
- **Owned Files:** `app/tests/contracts/test_contract_immutability.py`.
- **Inputs/Outputs:** CI regression test.
- **Acceptance Unit Tests:** `test_contract_schema_checksum_matches_baseline()` passes.
- **Complexity Estimate:** 1 Story Point.

### 6. Dependencies
- Python 3.12 standard library, `pydantic>=2.7.0`.

### 7. Security
- Contract models cannot be monkey-patched or mutated at runtime.

### 8. Failure Handling
- Schema mismatch between contract version and baseline flags breaking change in CI.

### 9. Testing
- Verify all downstream integration recipes from Deliverable 11 run successfully against mock contract providers.

### 10. Acceptance Criteria
- [x] All 8 contracts importable from `app.core.contracts.v1`.
- [x] In-memory mock harness provides 100% protocol conformance.
- [x] Zero network dependencies required to run downstream domain unit tests.

---

## Conclusion & Implementation Schedule

The 11 Work Packages and 41 Task Tickets defined in this WBS provide the complete, unambiguous technical roadmap for BE-WS01 implementation. With an estimated total effort of **89 Story Points**, Group A is positioned to deliver a hardened, production-grade foundation that empowers Groups B through F to build domain capabilities simultaneously during Wave 2.
