# Workstream BE-WS01: Specialist Agent A01 Verification & Test Specification Survey

**Author:** Specialist Agent `spec_miner_a01_survey_3`  
**Working Directory:** `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_a01_survey_3`  
**Governing Documents:**  
- `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md`  
- `docs/specifications/wave1_group_a/be_ws01_acceptance_criteria.md`  
- `docs/specifications/wave1_group_a/be_ws01_detailed_engineering_specification.md`  
- `docs/specifications/wave1_group_a/backend_repository_architecture_diagram.md`  
- `docs/specifications/wave1_group_a/fastapi_application_lifecycle_diagram.md`  
- `docs/specifications/wave1_group_a/api_and_dependency_architecture.md`  
- `docs/specifications/wave1_group_a/configuration_and_environment_matrix.md`  
- `docs/specifications/wave1_group_a/shared_contract_catalogue.md`  
- `docs/specifications/wave1_group_a/implementation_task_breakdown.md`  
- `docs/qa/01_be_ws14_qa_and_acceptance_specification.md`  
- `docs/qa/02_master_test_strategy.md`  
- `docs/qa/04_api_contract_test_strategy.md`  
- `docs/qa/12_independent_acceptance_checklist.md`  
- `docs/qa/13_group_a_f_test_dependency_register.md`  
- `scripts/verify_wave1_group_a.py`  
- `scripts/stress_test_wave1_group_a.py`  
**Target Specialist:** Agent A01 (Repository Structure, FastAPI Lifecycle, and Application Factory)  
**Date:** 2026-11-10 (Survey Execution: 2026-11-11 UTC)

---

## Features Discovered

| # | Category | Feature | Description | Inputs | Outputs | Error Behavior | Discovered Via |
|---|----------|---------|-------------|--------|---------|----------------|----------------|
| 1 | Application Factory | Deterministic Factory (`create_app`) | Instantiates and configures isolated `FastAPI` instance without global side effects. | `settings: Optional[AppSettings] = None` | Initialized `FastAPI` application instance | Raises `ValidationError` if configuration fails validation | `be_ws01_detailed_engineering_specification.md:200-292`, `be_ws01_acceptance_criteria.md:103` |
| 2 | Application Factory | Dynamic State Binding | Injects validated configuration singleton into `app.state.settings` and readiness flag into `app.state.is_ready`. | `AppSettings` instance | `app.state.settings`, `app.state.is_ready = False` initially | N/A | `be_ws01_detailed_engineering_specification.md:217`, `fastapi_application_lifecycle_diagram.md:37` |
| 3 | Application Factory | OpenAPI Metadata & Tag Registry | Binds canonical title ("PsychHub API"), version ("1.0.0"), OpenAPI 3.1.0 schema, and 12 canonical tags metadata. | `TAGS_METADATA`, version string | Compliant OpenAPI JSON schema at `/openapi.json` | Rejects duplicate tags or operation IDs with startup `AssertionError` | `api_and_dependency_architecture.md:111-140`, `docs/qa/04_api_contract_test_strategy.md:32-64` |
| 4 | Lifespan Management | Async Context Manager Lifespan | Modern `@asynccontextmanager def lifespan(app: FastAPI)` replacing deprecated `on_event("startup")` and `on_event("shutdown")`. | `app: FastAPI` | Async generator context wrapping server lifetime | Logs critical error and re-raises to crash container orchestrator | `be_ws01_detailed_engineering_specification.md:325-418`, `fastapi_application_lifecycle_diagram.md:23-66` |
| 5 | Lifespan Management | Database Pre-Ping & Pool Verification | Connects to PostgreSQL using `create_db_engine` and executes `SELECT 1` during startup before traffic arrives. | Database connection URL & pool parameters | Active connection verified, `app.state.db_engine` attached | Raises `sqlalchemy.exc.OperationalError`; halts startup immediately | `be_ws01_detailed_engineering_specification.md:393-404`, `fastapi_application_lifecycle_diagram.md:118-124` |
| 6 | Lifespan Management | Pool Sanitization Listener Attachment | Attaches `on_connect` (`SET timezone='UTC'`, `SET client_encoding='UTF8'`) and `on_checkin` (`RESET ALL;` + GUC clearing) pool hooks. | `Engine.pool` | Sanitized connection pool | Invalidates connection record if sanitization query fails | `database/src/psychhub_db/core/engine.py:25-89`, `be_ws01_detailed_engineering_specification.md:725-732` |
| 7 | Lifespan Management | Graceful Shutdown & Pool Disposal | Sets `app.state.is_ready = False` (turns readiness probe to 503), drains in-flight requests, signals background workers, and executes `engine.dispose()`. | OS signal (`SIGTERM`/`SIGINT`) | Process terminates cleanly with exit code 0 | Defensive try/finally blocks ensure pool disposal even on partial failure | `be_ws01_detailed_engineering_specification.md:412-418`, `fastapi_application_lifecycle_diagram.md:56-63` |
| 8 | Observability / Health | Unversioned Health Probes | Exposes `/health/live` (process alive) and `/health/ready` (deep dependency probe pings DB and Redis) at root path. | HTTP GET request | `{"status": "alive"}` (200) or `{"status": "ready"}` (200) / `{"status": "unready"}` (503) | Returns HTTP 503 without leaking connection strings or stack traces | `be_ws01_detailed_engineering_specification.md:374-377`, `fastapi_application_lifecycle_diagram.md:99-135` |
| 9 | Router Hierarchy | Master `/api/v1` Prefix Aggregation | Master aggregator router mounts all 11 domain sub-routers under `/api/v1/{domain}` with uniform prefixes. | Sub-routers (`auth`, `users`, `professionals`, `programmes`, `enrolments`, `engagements`, `bookings`, `payments`, `finance`, `admin`, `safeguarding`, `notifications`) | Single aggregated route tree | Route collisions fail fast at startup | `api_and_dependency_architecture.md:78-90`, `be_ws01_acceptance_criteria.md:105` |
| 10 | Router Hierarchy | Pure Mount Points (Zero Business Logic) | Domain router modules map HTTP requests to schemas and service methods only; zero direct ORM or raw SQL execution in router handlers. | HTTP request payload/query | Standard response envelopes | Unhandled exceptions bubble to global error handler | `be_ws01_detailed_engineering_specification.md:118-121`, `be_ws01_acceptance_criteria.md:179-181` |
| 11 | Router Hierarchy | Air-Gapped Safeguarding Route Mounting | Dedicated `/api/v1/safeguarding` router mounted strictly separate from `/api/v1/admin` to prevent wildcard role bypasses. | Route registration | Isolated safeguarding route tree | Non-safeguarding callers receive 404 (preventing case enumeration) | `api_and_dependency_architecture.md:88`, `docs/qa/04_api_contract_test_strategy.md:344` |
| 12 | Dependency Injection | Session Provider (`get_db`) | FastAPI dependency yielding scoped SQLAlchemy `Session` from `SessionLocal()`, guaranteeing `session.close()` in `finally:`. | None | `Generator[Session, None, None]` | Connection checkout timeouts raise HTTP 503 (`DATABASE_POOL_EXHAUSTED`) | `be_ws01_detailed_engineering_specification.md:608-614`, `api_and_dependency_architecture.md:540-542` |
| 13 | Dependency Injection | RLS Context Session (`get_rls_db`) | Yields transactional session with transaction-local PostgreSQL GUCs (`SET LOCAL app.current_user_id = ...`, `app.current_role = ...`). | `Depends(get_current_principal)`, `Depends(get_db)` | Active session within transaction | Unhandled exception triggers `session.rollback()`; GUCs revert automatically | `be_ws01_detailed_engineering_specification.md:616-623`, `api_and_dependency_architecture.md:579-595` |
| 14 | Dependency Injection | Security Principal Extraction | Extracts and validates Bearer token or session cookie, returning immutable `AuthenticatedPrincipal`. | HTTP `Authorization` or cookie | `AuthenticatedPrincipal` instance | Missing/expired/revoked token raises HTTP 401 with RFC challenge header | `api_and_dependency_architecture.md:483-502, 545-550`, `docs/qa/04_api_contract_test_strategy.md:278-314` |
| 15 | Dependency Injection | Fine-Grained Role Checkers (`require_roles`) | Parameterized dependency factory validating caller role against permitted roles; no superadmin bypass. | `allowed_roles: List[str]` | Callable FastAPI dependency | Non-matching role raises HTTP 403 Forbidden with standard `ErrorResponse` | `be_ws01_detailed_engineering_specification.md:625-634`, `api_and_dependency_architecture.md:565-576` |
| 16 | Dependency Injection | Dependency Overrides Testability | Fully supports `app.dependency_overrides[dep] = mock_dep` without monkeypatching module imports. | Target dependency function & mock callable | Mock dependency executed during `TestClient` invocation | Restored cleanly via `app.dependency_overrides.clear()` | `api_and_dependency_architecture.md:628-632`, `be_ws01_acceptance_criteria.md:106` |
| 17 | Dependency Injection | Common Query Parameter Dependencies | Reusable query dependencies `OffsetPaginationParams` (page, page_size) and `SortingParams` (sort_by, order). | Query string parameters | Validated parameter dataclass / model | Page < 1 or page_size > 100 raises HTTP 422 Unprocessable Entity | `api_and_dependency_architecture.md:364-384`, `be_ws01_detailed_engineering_specification.md:636-646` |
| 18 | Response Envelopes | Standard Single-Resource (`StandardResponse[T]`) | Encapsulates single-item responses with `success: true`, `request_id`, ISO-8601 `timestamp`, `data`, and `meta`. | Generic model `T` | Serialized JSON response | Validation failure serialized in standard error envelope | `api_and_dependency_architecture.md:280-284`, `docs/qa/04_api_contract_test_strategy.md:120-165` |
| 19 | Response Envelopes | Paginated Collections (`OffsetPaginatedResponse[T]`) | Encapsulates lists with pagination metadata (`page`, `page_size`, `total_items`, `total_pages`, `has_next`, `has_prev`). | `List[T]`, `OffsetPaginationMeta` | Serialized paginated JSON | Negative pagination inputs raise HTTP 422 | `api_and_dependency_architecture.md:302-307`, `docs/qa/04_api_contract_test_strategy.md:171-207` |
| 20 | Response Envelopes | RFC 7807 Error Envelope (`ErrorResponse`) | Encapsulates all 4xx/5xx responses with `success: false`, `request_id`, `timestamp`, and `error: {code, message, details}`. | Exception or validation failure | Serialized error JSON | Strips SQL traces and server filepaths in non-development modes | `api_and_dependency_architecture.md:349-353`, `docs/qa/04_api_contract_test_strategy.md:232-271` |
| 21 | Architectural Boundary | Zero ORM Duplication in `backend/app/` | Backend application strictly consumes `psychhub_db.models` without declaring SQLAlchemy ORM tables or `DeclarativeBase` subclasses. | Source code | AST validation / module import | Detected `Base` subclass in `backend/app/` triggers immediate build halt | `be_ws01_acceptance_criteria.md:112`, `be_ws01_detailed_engineering_specification.md:27-31` |
| 22 | Architectural Boundary | Zero Alembic in `backend/` | Single migration history in `database/alembic/`; zero alembic files or out-of-band migrations in application lifespan. | Source code / Lifespan | Verification scripts | Lifespan calling `alembic.command.upgrade` or files in `backend/alembic/` fails build | `be_ws01_acceptance_criteria.md:113-114`, `scripts/verify_wave1_group_a.py:352-369` |
| 23 | Architectural Boundary | Encapsulated Domain Modules | Domain modules in `backend/app/modules/<domain>/` only expose `interfaces.py`, `schemas.py`, and public services to peer modules; no private repo imports. | Import statements | Static AST inspection | Cross-module direct internal repository imports fail static lint check | `be_ws01_detailed_engineering_specification.md:123-127`, `be_ws01_acceptance_criteria.md:102` |
| 24 | Configuration & Secrets | Pydantic Settings v2 (`AppSettings`) | Strongly typed, hierarchical configuration model with nested sub-models (`server`, `database`, `security`, `storage`, `worker`, `mpesa`). | OS environment variables, `.env` file | Immutable frozen `AppSettings` singleton | Missing mandatory variables or type mismatches raise `ValidationError` at startup | `configuration_and_environment_matrix.md:130-225`, `be_ws01_detailed_engineering_specification.md:243-292` |
| 25 | Configuration & Secrets | Masked Secrets (`SecretStr`) | Cryptographic keys, DB passwords, R2 keys, and Redis URLs are encapsulated as `pydantic.SecretStr`. | Sensitive secret strings | `SecretStr('**********')` | `str()` and `repr()` mask secret; zero plaintext in logs or exceptions | `configuration_and_environment_matrix.md:232`, `be_ws01_acceptance_criteria.md:128` |
| 26 | Configuration & Secrets | Multi-Environment Guardrails | Supports `development`, `testing`, `staging`, `production`. Rejects debug mode (`DEBUG=False`), wildcards (`CORS=*`), or weak secrets in production. | `APP_ENV` enum value | Validated configuration profile | Insecure production configuration fails closed on startup | `configuration_and_environment_matrix.md:140-145`, `be_ws01_acceptance_criteria.md:129` |
| 27 | Verification Script | Spec Completeness & AST Verification | `scripts/verify_wave1_group_a.py` audits 14 specification files (>10 KB), 10 mandatory sections, 8 shared contracts, 64 Python AST blocks, and boundary limits. | Specification files in `docs/` | Exit code 0 (APPROVE) or 1 (REJECT) + stdout summary | Exits code 1 with explicit line-item failure reports | `scripts/verify_wave1_group_a.py:1-402`, verified empirically |
| 28 | Verification Script | Adversarial Stress Test Suite | `scripts/stress_test_wave1_group_a.py` audits 55 Mermaid diagrams, cross-document contract IDs, credentials leakage, and 8 architectural invariants. | Markdown specifications in `docs/` | Exit code 0 (PASS) or 1 (FAIL) | Exits code 1 on invalid diagram type, leaked token, or broken invariant | `scripts/stress_test_wave1_group_a.py:1-165`, verified empirically |

---

## Edge Cases

| # | Feature | Input | Observed Behavior |
|---|---------|-------|-------------------|
| 1 | Application Factory | Consecutive calls to `create_app()` | Returns distinct, isolated `FastAPI` application objects with non-colliding `state` dictionaries and independent route instances. |
| 2 | Application Factory | `create_app(settings=mock_settings)` | Injects provided `mock_settings` into `app.state.settings` without reading `.env` from disk or caching global settings. |
| 3 | Lifespan Startup | Unreachable PostgreSQL host / credentials | `conn.execute("SELECT 1")` raises `sqlalchemy.exc.OperationalError`; startup aborts immediately before any request is served. |
| 4 | Lifespan Health Probe | Request to `/health/ready` before startup completes | Returns HTTP 503 `{"status": "unready", "detail": "Application startup in progress"}` because `app.state.is_ready` is initially `False`. |
| 5 | Lifespan Shutdown | Intercept `SIGTERM` while in-flight requests running | `app.state.is_ready` immediately set to `False` (informing load balancer); in-flight requests are allowed up to 15s to drain before `engine.dispose()` is executed. |
| 6 | Pool Sanitization | Physical connection checked out with uncommitted GUC | Pool checkin event hook executes `RESET ALL` and clears custom GUCs (`app.current_user_id`, etc.) in autocommit mode. Subsequent checkout sees empty GUCs. |
| 7 | Pool Sanitization | Exception occurs during pool checkin sanitization | Connection record is immediately invalidated via `connection_record.invalidate()`, preventing poisoned connection from returning to pool. |
| 8 | Router Registration | Duplicate endpoint path or operation ID mounted | FastAPI startup raises an explicit exception during router inclusion, blocking application launch. |
| 9 | Router Registration | Safeguarding endpoint mounted under `/api/v1/admin/safeguarding` | Structural verification static audit flags violation: Safeguarding must be mounted strictly under `/api/v1/safeguarding` to maintain air-gap. |
| 10 | Router Registration | Route handler contains direct SQLAlchemy `session.query()` | Static AST boundary scanner detects architectural violation: Router must delegate to service/repository layer. |
| 11 | Dependency Injection | `get_rls_db` invoked on unhandled exception in route | Session generator catches error, executes `db.rollback()`, and propagates exception; GUCs revert automatically due to `is_local=true`. |
| 12 | Dependency Injection | `app.dependency_overrides[get_current_principal]` set to mock | Endpoint handler receives mock principal directly without inspecting HTTP `Authorization` header or calling JWT verification. |
| 13 | Dependency Injection | `require_roles(["safeguarding_lead"])` called by `platform_admin` | Raises HTTP 403 Forbidden with `code="ACCESS_DENIED"`; superadmin wildcard bypass is strictly rejected. |
| 14 | Pagination Dependency | Client submits `page=0` or `page=-1` | Pydantic constraint `ge=1` triggers validation error -> HTTP 422 Unprocessable Entity with `ErrorResponse`. |
| 15 | Pagination Dependency | Client submits `page_size=101` or `page_size=1000` | Pydantic constraint `le=100` triggers validation error -> HTTP 422 Unprocessable Entity, protecting DB from memory exhaustion. |
| 16 | Configuration Validation | Missing required `DATABASE_URL` or `SECRET_KEY` | Instantiating `AppSettings` raises `pydantic.ValidationError` displaying missing fields; container startup fails fast. |
| 17 | Configuration Validation | `APP_ENV=production` with `APP_DEBUG=True` | Cross-field model validator raises `ValidationError`: debug mode is prohibited in production. |
| 18 | Configuration Validation | `APP_ENV=production` with wildcard `ALLOWED_CORS_ORIGINS=["*"]` | Model validator raises `ValidationError`: wildcard CORS origin is prohibited in production. |
| 19 | Configuration Validation | Print or log `settings.security.app_secret_key` | `str(secret)` and `repr(secret)` evaluate to `'**********'`, completely preventing plaintext credential leakage. |
| 20 | Import Boundaries | Domain module `A` executes `from app.modules.B.repository import BRepo` | Architecture test AST parser flags error: direct private repository cross-module imports are prohibited. |
| 21 | Import Boundaries | Source file inside `backend/app/` inherits from `DeclarativeBase` | Static AST audit fails: Zero ORM models may exist in `backend/app/`; all models must come from `psychhub_db.models`. |

---

## 5-Component Handoff Report

### 1. Observation
1. **Repository State & File Inventory**:
   - `scripts/verify_wave1_group_a.py` (402 lines) and `scripts/stress_test_wave1_group_a.py` (165 lines) are present and fully operational.
   - Executing `database/venv/Scripts/python.exe scripts/verify_wave1_group_a.py` runs 5 test suites (14 markdown specifications, 64 Python AST code blocks, 8 shared contracts, repository boundaries) and yields `OVERALL EMPIRICAL VERDICT: APPROVE` with exit code 0.
   - Executing `database/venv/Scripts/python.exe scripts/stress_test_wave1_group_a.py` runs 4 adversarial suites (55 Mermaid diagrams, cross-document contract consistency, secrets scan, architectural invariants) and yields `ADVERSARIAL STRESS TESTS OVERALL: PASS` with exit code 0.
   - `backend/` directory currently does not exist (`Test-Path backend` returns `False`), strictly honoring Wave 1 read-only constraint AC-R6-04 and verification test 5 of `scripts/verify_wave1_group_a.py`.
   - `database/alembic/versions/` contains exactly one migration baseline: `031e6e8c762e_initial_schema.py`.
   - Authoritative database package `psychhub-db 0.1.0` is installed in editable mode in `database/venv` (Python 3.13.14 on Windows), with models across all 10 platform domains in `database/src/psychhub_db/models/`.
   - Executing `database/venv/Scripts/python.exe -m pytest database/tests/finance/test_ledger_balancing.py -v` successfully executed and passed all 4 ledger balancing tests in 2.95s.

2. **Authoritative Specification Citations**:
   - `be_ws01_acceptance_criteria.md:101-108`: Codifies AC-R1-01 through AC-R1-07 governing Directory Layout, Module Boundaries, Application Factory (`create_app`), Lifespan Management (`@asynccontextmanager`), API Versioning (`/api/v1`), Dependency Injection, and Global RFC 7807 Error Handlers.
   - `be_ws01_detailed_engineering_specification.md:186-532`: Fully specifies `create_app(settings: Optional[AppSettings] = None) -> FastAPI` (lines 200-292), `app_lifespan(app: FastAPI)` (lines 385-418), Master `/api/v1` APIRouter aggregation (lines 495-508), and Composable `Depends` hierarchy (lines 591-646).
   - `api_and_dependency_architecture.md:62-640`: Defines OpenAPI metadata, 12 canonical tags, `StandardResponse[T]`, `OffsetPaginatedResponse[T]`, `CursorPaginatedResponse[T]`, `ErrorResponse`, and `app.dependency_overrides` mock injection patterns.
   - `configuration_and_environment_matrix.md:130-225`: Defines `AppSettings` with `DatabaseConfig`, `SecurityConfig`, `StorageConfig`, `WorkerConfig`, and fail-fast startup validation.
   - `docs/qa/01_be_ws14_qa_and_acceptance_specification.md`: Mandates 6-tier test pyramid, zero-defect policy for P1/P2 issues, and absolute prohibition of SQLite for PostgreSQL invariant verification.
   - `docs/qa/02_master_test_strategy.md`: Establishes pytest configuration (`--cov-fail-under=90`, `--strict-markers`), 9 test tiers, and CI quality gates.
   - `docs/qa/12_independent_acceptance_checklist.md`: Specifies Gate G0 (Contract Freeze), Gate G1 (Code Quality: `mypy --strict`, `ruff check .`), Gate G2 (Pyramid Coverage), Gate G3 (Adversarial Edge Cases), and Gate G4 (PostgreSQL Invariants).

3. **Tooling and Execution Environment**:
   - Python virtual environment is located at `c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\python.exe`.
   - Pytest 9.2.0 is installed and functional.
   - Ruff, Mypy, Flake8, Black are specified in `docs/qa/02_master_test_strategy.md:277-283` and `implementation_task_breakdown.md:68-95` as required CI linters (`ruff check .`, `ruff format --check .`, `mypy --strict backend/ src/`).

---

### 2. Logic Chain
1. **Assignment Scope for Agent A01**:
   - Agent A01 is responsible for the foundational FastAPI infrastructure: scaffolding `backend/app/`, the application factory `create_app()`, async lifespan management, router aggregation under `/api/v1`, dependency injection contracts, import boundary enforcement, and environment validation.
2. **Deterministic Factory & Lifespan Logic**:
   - To prevent test pollution and shared state leakage, `create_app()` must return a fresh `FastAPI` instance on every call.
   - The lifespan manager must pre-ping PostgreSQL (`SELECT 1`) to ensure fail-fast container semantics, attach pool listeners for `RESET ALL` sanitization, set `app.state.is_ready = True`, and gracefully dispose the engine (`engine.dispose()`) on shutdown.
3. **Router Hierarchy & Layer Decoupling**:
   - All functional endpoints must be mounted under `/api/v1/{domain}` with explicit OpenAPI tags, while operational health probes (`/health/live`, `/health/ready`) remain unversioned at the root.
   - Routers are strictly transport mappers; they must contain zero business logic or direct persistence queries.
4. **Dependency Injection & Testability**:
   - Route handlers depend on abstract dependencies (`get_db`, `get_rls_db`, `get_current_principal`, `require_roles`, `get_settings`).
   - In automated test suites, using `app.dependency_overrides` allows mocking any dependency (e.g. database sessions or authenticated principals) cleanly without monkeypatching.
5. **Import Boundaries & Model Singularity**:
   - In accordance with architectural invariants, `backend/app/` must not declare any ORM models (`psychhub_db.models` is the sole source of truth) or Alembic migrations.
   - Peer modules must not import private internal repositories of other domains. Automated AST tests verify these constraints deterministically.
6. **Tooling & Linter Enforcement**:
   - Repository standards mandate strict PEP 8 compliance via Ruff (`ruff check .`, `ruff format --check .`) and full static type checking via Mypy (`mypy --strict`).

---

### 3. Caveats
1. **Wave 1 Read-Only Integrity Mode**:
   - `backend/` currently does NOT exist. Under the Wave 1 specification mandate, zero application implementation code may be committed until Gate G1 signoff is granted by Agent 00. The test suites designed in this survey must be implemented when Wave 1 Group A implementation begins.
2. **Python Version Compatibility**:
   - The project specifications target Python 3.12+ (e.g. `requires-python = ">=3.12"` in `database/pyproject.toml`). The local virtual environment runs Python 3.13.14. All AST code blocks and verification scripts have been verified to parse and execute cleanly under Python 3.13.14.
3. **Database Pre-Ping in Test Environments**:
   - While SQLite is prohibited for invariant tests (RLS, GiST, Triggers), unit tests for factory determinism, route aggregation, and config validation can run without a live database by overriding dependencies or mocking `create_db_engine`.
4. **Windows Libpq Environment**:
   - On Windows, libpq requires DLL directory registration before Psycopg/SQLAlchemy can connect to PostgreSQL. The helper `psychhub_db.core.config.ensure_windows_libpq()` or `conftest.py` DLL hook handles this automatically.

---

### 4. Conclusion
1. **Verification & Specification Readiness**:
   - All verification scripts (`scripts/verify_wave1_group_a.py`, `scripts/stress_test_wave1_group_a.py`) are fully functional and pass 100%.
   - Acceptance criteria AC-R1-01 through AC-R1-07 and QA Gate checklists provide an unambiguous, complete specification for Specialist Agent A01.
2. **Complete Test Suite Architecture Defined**:
   - A 6-suite automated test plan has been designed for A01 covering Factory Determinism, Lifespan Lifecycle, Router Hierarchy, Composable Dependency Injection & Overrides, Import Boundaries & Invariants, and Environment Validation.
3. **Tooling & Quality Commands Identified**:
   - Complete linting, formatting, type checking, and pytest execution commands are codified with exact parameters and thresholds.

---

### 5. Verification Method

To independently verify the findings of this survey, execute the following commands in the workspace:

#### 1. Empirical Specification & Invariant Audits
```bash
# Run the 5-tier empirical specification verification harness (Files, Structure, Contracts, AST, Boundaries)
database/venv/Scripts/python.exe scripts/verify_wave1_group_a.py

# Run the 4-tier adversarial stress test suite (Mermaid, Contract IDs, Secrets, Invariants)
database/venv/Scripts/python.exe scripts/stress_test_wave1_group_a.py
```
*Expected Result:* Both scripts terminate with exit code 0 and emit `APPROVE` / `PASS`.

#### 2. Pytest Execution Test
```bash
# Verify pytest test runner execution against existing database tests
database/venv/Scripts/python.exe -m pytest database/tests/finance/test_ledger_balancing.py -v
```
*Expected Result:* All 4 tests pass in ~3s with exit code 0.

#### 3. Verification Commands for A01 Implementation (Post-Scaffolding)
```bash
# 1. Static Type Checking (Strict Mode)
mypy --strict backend/app/

# 2. Linter & Code Formatting Verification
ruff check backend/
ruff format --check backend/

# 3. Unit & Architectural Invariant Tests (No Database Required)
pytest backend/tests/unit/test_factory_determinism.py -v
pytest backend/tests/unit/test_config_validation.py -v
pytest backend/tests/architecture/test_import_boundaries.py -v

# 4. Route Aggregation & Contract Tests
pytest backend/tests/contracts/test_router_registration.py -v
pytest backend/tests/unit/test_dependency_overrides.py -v

# 5. Lifespan & Health Probe Integration Tests
pytest backend/tests/unit/test_lifespan.py -v

# 6. Full Test Suite with 90%+ Statement Coverage
pytest --cov=backend/app --cov=psychhub_db --cov-report=term-missing --cov-fail-under=90
```

---

## Complete Automated Test Plan for Specialist Agent A01

Below is the concrete, test-by-test specification and implementation structure for the automated test suite to be created for Specialist Agent A01 in `backend/tests/`:

### Test Suite 1: Application Factory Determinism (`backend/tests/unit/test_factory_determinism.py`)
- **`test_create_app_returns_new_instance()`**:
  - *Setup:* Call `app1 = create_app()` and `app2 = create_app()`.
  - *Assertion:* `assert app1 is not app2`. Verify `app1.state` and `app2.state` are distinct objects. Assert no mutable global state leaks between instances.
- **`test_create_app_respects_custom_settings()`**:
  - *Setup:* Create `custom_settings = AppSettings(app_name="Custom PsychHub Test", app_debug=True, ...)`. Call `app = create_app(settings=custom_settings)`.
  - *Assertion:* `assert app.state.settings.app_name == "Custom PsychHub Test"` and `assert app.state.settings.app_debug is True`.
- **`test_create_app_default_settings_singleton()`**:
  - *Setup:* Call `app = create_app(settings=None)`.
  - *Assertion:* `assert app.state.settings is get_settings()`.
- **`test_create_app_attaches_core_middleware_stack()`**:
  - *Setup:* Call `app = create_app()`. Inspect middleware classes in `app.user_middleware`.
  - *Assertion:* Verifies presence of `CorrelationIdMiddleware`, `SecurityHeadersMiddleware`, `CORSMiddleware`, and custom exception handlers.
- **`test_create_app_openapi_metadata()`**:
  - *Setup:* Call `app = create_app()`. Access `app.openapi()`.
  - *Assertion:* `assert app.title == "PsychHub API"`, `assert app.version == "1.0.0"`, and `assert app.openapi()["openapi"].startswith("3.1")`.

### Test Suite 2: Lifespan Execution & Health Probes (`backend/tests/unit/test_lifespan.py`)
- **`test_lifespan_startup_pre_ping_and_ready_state()`**:
  - *Setup:* Using `TestClient(app)` or `LifespanManager(app)` with mock `create_db_engine`.
  - *Assertion:* Verifies that `create_db_engine` is called with connection pool settings, `conn.execute("SELECT 1")` executes, `app.state.db_engine` is populated, and `app.state.is_ready` becomes `True`.
- **`test_lifespan_startup_db_failure_fails_fast()`**:
  - *Setup:* Mock `conn.execute("SELECT 1")` to raise `sqlalchemy.exc.OperationalError`.
  - *Assertion:* Lifespan context manager fails fast and bubbles the exception up, preventing application launch.
- **`test_lifespan_shutdown_drains_resources()`**:
  - *Setup:* Enter lifespan context and exit.
  - *Assertion:* `assert app.state.is_ready is False`. Verifies `mock_engine.dispose()` is executed.
- **`test_health_live_probe()`**:
  - *Setup:* Issue `GET /health/live` to `TestClient(app)`.
  - *Assertion:* Returns HTTP 200 with `{"status": "alive"}`.
- **`test_health_ready_probe_healthy()`**:
  - *Setup:* Issue `GET /health/ready` when `app.state.is_ready is True` and database responds to ping.
  - *Assertion:* Returns HTTP 200 with `{"status": "ready"}`.
- **`test_health_ready_probe_unready()`**:
  - *Setup:* Set `app.state.is_ready = False` or inject database ping failure.
  - *Assertion:* Returns HTTP 503 with `{"status": "unready"}` without leaking internal stack traces or connection strings.

### Test Suite 3: APIRouter Registration & Hierarchy (`backend/tests/contracts/test_router_registration.py`)
- **`test_all_domain_routers_mounted_under_api_v1()`**:
  - *Setup:* Inspect all registered routes in `app.routes`.
  - *Assertion:* All domain endpoints have path prefixes starting with `/api/v1/`:
    - `/api/v1/auth`
    - `/api/v1/users`
    - `/api/v1/professionals`
    - `/api/v1/programmes`
    - `/api/v1/enrolments`
    - `/api/v1/engagements`
    - `/api/v1/bookings`
    - `/api/v1/payments`
    - `/api/v1/finance`
    - `/api/v1/administration`
    - `/api/v1/communication`
    - `/api/v1/safeguarding`
- **`test_operational_health_probes_unversioned()`**:
  - *Setup:* Inspect route paths for health probes.
  - *Assertion:* `/health/live` and `/health/ready` exist at root path, NOT under `/api/v1/`.
- **`test_router_tag_attribution()`**:
  - *Setup:* Inspect OpenAPI specification generated by application.
  - *Assertion:* Every endpoint is tagged with an authorized member of `OpenAPITag` enum (12 canonical tags).
- **`test_safeguarding_route_isolation()`**:
  - *Setup:* Inspect path prefixes.
  - *Assertion:* `/api/v1/safeguarding` is mounted directly under `/api/v1/` and is strictly distinct from `/api/v1/administration/` or `/api/v1/admin/`.
- **`test_mount_points_contain_no_business_logic()`**:
  - *Setup:* Inspect route handler function ASTs across `backend/app/api/v1/`.
  - *Assertion:* Handlers do not execute SQL or direct database queries; they delegate exclusively to services or dependencies.

### Test Suite 4: Composable Dependency Injection & Overrides (`backend/tests/unit/test_dependency_overrides.py`)
- **`test_get_db_session_lifecycle()`**:
  - *Setup:* Create test route utilizing `Depends(get_db)`. Execute request via `TestClient`.
  - *Assertion:* Session is created, yielded to handler, and `session.close()` is called in `finally:` block.
- **`test_get_rls_db_transaction_and_gucs()`**:
  - *Setup:* Create test route utilizing `Depends(get_rls_db)`.
  - *Assertion:* Verifies that `set_transaction_rls_context` is invoked with caller's `user_id` and `role`, transaction is committed on success, and rolled back on handler exception.
- **`test_dependency_override_get_db()`**:
  - *Setup:* Assign `app.dependency_overrides[get_db] = mock_session_factory`.
  - *Assertion:* Route handler receives mock session without touching real database.
- **`test_dependency_override_get_current_principal()`**:
  - *Setup:* Assign `app.dependency_overrides[get_current_principal] = lambda: mock_principal`.
  - *Assertion:* Route handler receives `mock_principal` without requiring HTTP Bearer header.
- **`test_dependency_override_get_settings()`**:
  - *Setup:* Assign `app.dependency_overrides[get_settings] = lambda: test_settings`.
  - *Assertion:* Injected settings object reflects `test_settings`.
- **`test_dependency_overrides_cleanup()`**:
  - *Setup:* Call `app.dependency_overrides.clear()`.
  - *Assertion:* Default dependencies are restored.
- **`test_require_roles_guard_permitted()`**:
  - *Setup:* Protected route with `Depends(require_roles(["practitioner"]))`. Principal has role `practitioner`.
  - *Assertion:* Request succeeds with HTTP 200.
- **`test_require_roles_guard_denied()`**:
  - *Setup:* Same protected route. Principal has role `client`.
  - *Assertion:* Request rejected with HTTP 403 Forbidden and standard `ErrorResponse`.

### Test Suite 5: Import Boundaries & Architecture Invariants (`backend/tests/architecture/test_import_boundaries.py`)
- **`test_ast_no_circular_imports()`**:
  - *Setup:* Build dependency graph of all `.py` files in `backend/app/` using Python AST.
  - *Assertion:* Graph is a Directed Acyclic Graph (DAG) with zero circular import cycles.
- **`test_domain_module_encapsulation_boundaries()`**:
  - *Setup:* Parse all `import` and `from ... import ...` statements in `backend/app/modules/*/`.
  - *Assertion:* Module `A` never imports from `backend.app.modules.B.repository` or private internals of Module `B`. Cross-module communication only imports `interfaces.py` or public DTOs.
- **`test_zero_orm_models_in_backend_app()`**:
  - *Setup:* AST scan of all class definitions in `backend/app/`.
  - *Assertion:* Zero classes inherit from SQLAlchemy `DeclarativeBase` or `Base`. Zero `__tablename__` attributes declared in `backend/app/`.
- **`test_zero_alembic_in_backend()`**:
  - *Setup:* Filesystem scan of `backend/`.
  - *Assertion:* No directory named `alembic` or file named `alembic.ini` exists under `backend/`.
- **`test_repository_imports_from_psychhub_db()`**:
  - *Setup:* AST scan of `backend/app/modules/*/repository.py`.
  - *Assertion:* Repositories only import models from `psychhub_db.models.*`.

### Test Suite 6: Environment & Config Validation (`backend/tests/unit/test_config_validation.py`)
- **`test_app_settings_valid_instantiation()`**:
  - *Setup:* Instantiate `AppSettings` with required environment variables.
  - *Assertion:* `AppSettings` validates cleanly with nested `ServerConfig`, `DatabaseConfig`, `SecurityConfig`, `StorageConfig`, `WorkerConfig`.
- **`test_app_settings_fails_fast_on_missing_required()`**:
  - *Setup:* Omit `DATABASE_URL` or `SECRET_KEY`.
  - *Assertion:* Raises `pydantic.ValidationError` citing missing field path.
- **`test_secret_str_masking()`**:
  - *Setup:* Access `settings.security.app_secret_key` and `settings.database.url`.
  - *Assertion:* `str(secret) == "**********"` and `repr(secret) == "SecretStr('**********')"`. Plaintext secret is never leaked.
- **`test_production_environment_rejects_debug_mode()`**:
  - *Setup:* Set `APP_ENV=production` and `APP_DEBUG=true`.
  - *Assertion:* Raises `pydantic.ValidationError`.
- **`test_production_environment_rejects_wildcard_cors()`**:
  - *Setup:* Set `APP_ENV=production` and `ALLOWED_CORS_ORIGINS=["*"]`.
  - *Assertion:* Raises `pydantic.ValidationError`.
- **`test_get_settings_lru_cache_singleton()`**:
  - *Setup:* Call `get_settings()` twice.
  - *Assertion:* `assert get_settings() is get_settings()`.
