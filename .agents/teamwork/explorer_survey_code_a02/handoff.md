# PsychHub Backend Codebase Survey & Architectural Inventory
## Explorer Investigation Report: Shared Schemas, API Conventions, Contracts, and Core Plumber Baseline (A02)

**Agent**: `explorer_survey_code_a02`  
**Date**: 2026-11-10  
**Target Milestone**: Phase 6 Wave 1 Group A — Shared Contracts & API Conventions (WS02 / A02)  
**Status**: Comprehensive Read-Only Codebase & Contract Survey Complete  

---

## 1. Observation

Direct empirical observations from inspecting the active workspace (`c:\Users\Ledisha\Desktop\PsychHub`):

### 1.1 Repository Structure & Package Root Topology
- **Top-Level Directory Inventory**:
  Direct execution of directory listing and file search across `c:\Users\Ledisha\Desktop\PsychHub` revealed:
  - `.agents/`: Agent workspaces, logs, and coordination metadata.
  - `database/`: Standalone authoritative database engineering package (`psychhub-db`).
  - `docs/`: Complete engineering specifications (`docs/specifications/wave1_group_a/`, `docs/qa/`, `docs/specifications/wave1_group_b/`, etc.).
  - `scripts/`: Verification harnesses (`scripts/verify_wave1_group_a.py`, `scripts/stress_test_wave1_group_a.py`).
  - `backend/`: **Currently absent from filesystem.**
- **Empirical Boundary Verification (`scripts/verify_wave1_group_a.py:341-368`)**:
  Running `py scripts/verify_wave1_group_a.py` executed 5 automated test suites:
  - Test 1 (File Existence & Substantiveness): 14/14 specification markdown files verified (>10 KB each).
  - Test 2 (10-Section Structural Compliance): 54 submodules checked (10/10 sections each, 100% compliant).
  - Test 3 (8 Shared Contracts Verification): All 8 contracts verified (9 Protocols, 23 Pydantic Schemas).
  - Test 4 (Python AST Syntax Validation): 64/64 extracted Python code blocks parsed cleanly without syntax errors.
  - Test 5 (Repository Boundary Verification):
    ```
    [PASS] backend/ directory does not exist (zero backend feature code committed).
    [PASS] database/alembic/versions/ contains only baseline: ['031e6e8c762e_initial_schema.py']
    OVERALL EMPIRICAL VERDICT: APPROVE
    ```
- **Planned Backend Package Layout** (`docs/specifications/wave1_group_a/backend_repository_architecture_diagram.md:153-238`):
  ```
  backend/
  ├── pyproject.toml                         # Poetry package root referencing psychhub-db
  ├── README.md                              # Backend setup guide
  ├── app/                                   # Application source root
  │   ├── __init__.py
  │   ├── main.py                            # ASGI entrypoint
  │   ├── factory.py                         # create_app() factory
  │   ├── lifespan.py                        # Startup/shutdown context manager
  │   ├── core/                              # Foundational plumbing & contracts
  │   │   ├── config/                        # AppSettings (Pydantic Settings v2)
  │   │   ├── database/                      # psychhub_db bridge & session providers
  │   │   ├── contracts/v1/                  # 8 Frozen Shared Contracts
  │   │   ├── api/                           # Envelopes, pagination, exceptions, handlers
  │   │   ├── logging/                       # Correlation ID, structured JSON, redaction
  │   │   ├── security/                      # Headers, CORS, rate limiting
  │   │   └── openapi.py                     # OpenAPI customization
  │   ├── api/                               # Transport layer & router aggregation
  │   │   ├── v1/api_router.py               # Aggregated /api/v1 router
  │   │   └── dependencies/                  # Reusable Depends providers
  │   ├── modules/                           # Autonomous domain packages
  │   │   ├── identity/                      # Group B
  │   │   ├── professionals/                 # Group B
  │   │   ├── marketplace/                   # Group C
  │   │   ├── learning/                      # Group C
  │   │   ├── engagements/                   # Group D
  │   │   ├── bookings/                      # Group D
  │   │   ├── payments/                      # Group E
  │   │   ├── finance/                       # Group E
  │   │   ├── administration/                # Group F
  │   │   └── communication/                 # Group F
  │   └── shared/                            # Infrastructure service adapters
  │       ├── storage/                       # Cloudflare R2 client
  │       ├── audit/                         # Audit dispatcher
  │       ├── events/                        # Outbox repository & event bus
  │       └── jobs/                          # ARQ background worker client
  └── tests/                                 # Automated test suites
      ├── conftest.py
      ├── unit/
      ├── integration/
      ├── contracts/
      └── mocks/                             # In-memory mock contract providers
  ```

### 1.2 Pydantic Versions and Existing Models
- **Pydantic Version in Use**:
  - `database/pyproject.toml:19`: `"pydantic>=2.0.0,<3.0.0"`
  - `database/requirements.txt:6`: `pydantic>=2.0.0,<3.0.0`
  - `database/venv/Lib/site-packages/`: Confirmed `pydantic-2.14.3` installed in virtual environment.
  - Phase 6 Specifications (`implementation_task_breakdown.md:422, 493`): Mandates `pydantic>=2.7.0` and `pydantic-settings>=2.2.0`.
  - **Verdict**: Pydantic v2 is strictly and exclusively in use. Pydantic v1 is NOT used anywhere.
- **Existing Models in `database/src/psychhub_db`**:
  - `psychhub_db.core.base`: Declarative base `Base(DeclarativeBase)` with deterministic constraint naming (`POSTGRES_NAMING_CONVENTION`), `UUIDPrimaryKeyMixin`, `TimestampMixin`.
  - `psychhub_db.core.types`: Custom TypeDecorators `StrictNumeric`, `CurrencyCode`, `DateTimeRange`, `UTCDateTime`, and `@dataclass(frozen=True) class Money`.
  - `psychhub_db.core.config`: `@dataclass(frozen=True) class DatabaseSettings`.
  - `psychhub_db.models`: 57 SQLAlchemy 2.0 ORM entities across 10 subpackages:
    1. `identity`: `User`, `UserProfile`, `Role`, `UserRole`, `AuthSession`, `EmailVerification`, `AccountStatusHistory`, `SecurityEvent`
    2. `professionals`: `ProfessionalCategory`, `ProfessionalProfile`, `ProfessionalApplication`, `ApplicationReview`, `ProfessionalCredential`, `CredentialDocument`, `CredentialVerification`, `ProfessionalAuthorization`, `ProfessionalService`
    3. `marketplace`: `Programme`, `Module`, `Lesson`, `Resource`, `ResourceAttachment`, `PriceHistory`, `PublicationHistory`, `Enrolment`
    4. `learning`: `ProgrammeProgress`, `ModuleProgress`, `LessonProgress`
    5. `engagements`: `ClientProfessionalRelationship`, `IntakeForm`, `IntakeQuestion`, `IntakeSubmission`, `IntakeResponse`, `ConsentType`, `ConsentVersion`, `ConsentRecord`
    6. `bookings`: `SlotReservation`, `Booking`, `SessionModel`, `VideoMeeting`, `MeetingParticipant`, `RecordingConsent`, `RecordingMetadata`
    7. `payments`: `PaymentProvider`, `Payment`, `ProviderEvent`, `FinancialObligation`, `PaymentAllocation`, `Refund`, `SubscriptionPlan`, `ProfessionalSubscription`, `CommissionRule`, `ProfessionalEarning`
    8. `finance`: `LedgerAccount`, `LedgerTransaction`, `LedgerEntry`, `Payout`, `PayoutItem`, `ReconciliationRecord`
    9. `administration`: `SafeguardingCase`, `SafeguardingAssignment`, `SafeguardingEvidence`, `SafeguardingEvent`, `SupportTicket`, `TicketMessage`, `TicketAssignment`, `Complaint`, `ComplaintReview`, `ModerationCase`, `ModerationAction`, `NotificationTemplate`, `NotificationTemplateVersion`, `Notification`, `NotificationDelivery`, `PlatformSetting`, `Announcement`, `AdministrativeAction`
    10. `audit`: `AuditEvent`, `SensitiveAccessEvent`, `PrivacyNoticeVersion`, `PrivacyAcknowledgement`, `DataRetentionHold`, `DataSubjectRequest`, `DataSubjectRequestEvent`, `DataLifecycleEvent`
  - **Direct Observation**: Zero Pydantic models currently exist in `database/src/psychhub_db/`. All existing models are SQLAlchemy 2.x ORM models.

### 1.3 Request Context Models & Middleware
- **Existing in `psychhub_db.core.session`**:
  - `set_transaction_rls_context(session, user_id, role, tenant_id)` (`session.py:43-82`): Injects transaction-local GUCs via `SELECT set_config('app.current_user_id', :user_id, true), set_config('app.current_role', :role, true), set_config('app.current_tenant_id', :tenant_id, true)`.
  - `transaction_context(...)` (`session.py:84-150`): Transaction context manager supporting nested savepoints (`begin_nested()`), read-only transactions (`SET TRANSACTION READ ONLY`), and automatic rollback on error.
  - `get_db()` (`session.py:152-162`): FastAPI generator yielding `SessionLocal()`.
  - `get_rls_db(...)` (`session.py:164-175`): FastAPI generator yielding transactional session scoped to RLS context.
- **Connection Sanitization in `psychhub_db.core.engine`**:
  - `register_pool_listeners(target_engine)` (`engine.py:25-95`): Event listeners on SQLAlchemy `QueuePool`:
    - `on_connect`: Sets `SET timezone = 'UTC';` and `SET client_encoding = 'UTF8';`.
    - `on_checkin`: Executes `RESET ALL; SELECT set_config('app.current_user_id', '', false), set_config('app.current_role', '', false), set_config('app.current_tenant_id', '', false);` to eliminate context leakage across pooled physical connections.
- **Specified Request Context & Middleware for Backend**:
  - `CorrelationIdMiddleware` (`app/core/logging/correlation.py`): Ingests or generates UUID `X-Correlation-ID`, sets `contextvars.ContextVar("correlation_id")`, appends header to response (`api_and_dependency_architecture.md:687-750`).
  - `ResponseMeta` (`shared_contract_catalogue.md:417-422`): Pydantic v2 schema carrying `correlation_id: UUID`, `timestamp: datetime`, `status_code: int`.
  - `AuthenticatedPrincipal` (`shared_contract_catalogue.md:265-286`): Request-scoped authenticated actor DTO carrying `id: UUID`, `email: str`, `account_status: AccountStatusEnum`, `roles: List[str]`, `permissions: Set[str]`, `is_email_verified: bool`, `is_phone_verified: bool`, `current_session_id: Optional[UUID]`, `tenant_id: Optional[UUID]`.

### 1.4 Error Models, Exceptions & Handlers
- **Specified Base & Domain Exceptions** (`implementation_task_breakdown.md:405-412`):
  - `PsychHubAPIException(Exception)`: Root API exception with `status_code: int`, `error_code: str`, `message: str`, `details: List[ErrorDetail]`.
  - `ResourceNotFoundException`: HTTP 404, error code `RESOURCE_NOT_FOUND`.
  - `ValidationException`: HTTP 422, error code `VALIDATION_ERROR`.
  - `ConflictException`: HTTP 409, error code `CONFLICT`.
  - `BusinessRuleViolationException`: HTTP 400, error code `BUSINESS_RULE_VIOLATION`.
  - `StorageProviderException`: HTTP 502/500, error code `STORAGE_ERROR`.
- **Specified Error Response Schema (RFC 7807 Compliant)** (`shared_contract_catalogue.md:447-460`):
  - `ErrorDetail`: `field: Optional[str]`, `message: str`, `code: str`.
  - `ErrorResponse`: `meta: ResponseMeta`, `error_code: str`, `message: str`, `details: List[ErrorDetail]`.
- **Specified Global Exception Handler** (`implementation_task_breakdown.md:413-420`):
  - Translates `PsychHubAPIException`, `RequestValidationError`, and unexpected exceptions into `ErrorResponse`.
  - **Security Guardrail**: When `app_env != 'development'`, database SQL fragments, stack traces, and internal filenames are masked to prevent information disclosure.

### 1.5 Pagination Primitives, Query Helpers & Response Envelopes
- **Specified Envelopes** (`shared_contract_catalogue.md:424-445`):
  - `StandardResponse[T]`: `meta: ResponseMeta`, `data: T`.
  - `PaginatedResponse[T]`: `meta: ResponseMeta`, `pagination: PaginationMeta`, `items: List[T]`.
- **Specified Metadata & Parameters** (`shared_contract_catalogue.md:430-476`):
  - `PaginationMeta`: `page: int` (>=1), `page_size: int` (1..100), `total_items: int` (>=0), `total_pages: int` (>=0), `has_next: bool`, `has_prev: bool`.
  - `PaginationParams`: `page: int = 1` (ge=1), `page_size: int = 20` (ge=1, le=100). Property `offset -> int: (page - 1) * page_size`.
  - `SortParams`: `sort_by: str = "created_at"`, `sort_direction: str = "desc"` (regex `^(asc|desc)$`).
- **Mathematical Helpers**:
  - `total_pages = (total_items + page_size - 1) // page_size`
  - `has_next = page < total_pages`
  - `has_prev = page > 1`

### 1.6 The 8 Shared Contracts Inventory
Documented in `docs/specifications/wave1_group_a/shared_contract_catalogue.md` and verified by `scripts/verify_wave1_group_a.py`:

| Contract ID | Name | Type | Key Protocols / Schemas | Version |
|:---|:---|:---|:---|:---:|
| `contracts.database.session.v1` | DB Session & Transaction | Provider / Protocol | `TransactionContextProtocol`, `DatabaseSessionProviderProtocol` | v1.0.0 |
| `contracts.auth.principal.v1` | Authenticated Principal | Model & Protocol | `AuthenticatedPrincipal`, `AccountStatusEnum`, `IAuthorizationService` | v1.0.0 |
| `contracts.api.response_conventions.v1` | API Responses & Errors | Generic Schemas | `StandardResponse[T]`, `PaginatedResponse[T]`, `ErrorResponse`, `PaginationParams` | v1.0.0 |
| `contracts.storage.provider.v1` | Cloudflare R2 Storage | Provider & Schemas | `StorageProviderProtocol`, `PresignedUploadRequest/Response`, `PresignedDownloadRequest/Response` | v1.0.0 |
| `contracts.events.audit.v1` | Audit Event Envelope | Schemas & Protocol | `AuditEventEnvelope`, `SensitiveAccessEventEnvelope`, `AuditServiceProtocol` | v1.0.0 |
| `contracts.events.domain.v1` | Domain Event Envelope | Generic Schemas & Protocols | `DomainEventEnvelope[T]`, `DomainEventPublisherProtocol`, `DomainEventSubscriberProtocol` | v1.0.0 |
| `contracts.jobs.background.v1` | Background Job Interface | Schemas & Protocol | `JobSubmission`, `JobRetryPolicy`, `JobExecutionStatus`, `BackgroundJobServiceProtocol` | v1.0.0 |
| `contracts.config.access.v1` | Configuration Access | Models & Protocol | `AppSettings`, `DatabaseConfig`, `SecurityConfig`, `StorageConfig`, `WorkerConfig`, `ConfigurationProviderProtocol` | v1.0.0 |

---

## 2. Logic Chain

1. **Premise 1 (Existing Repository State)**: The repository currently consists of `database/` (standalone `psychhub-db` package), `docs/` (engineering specifications), and `scripts/` (validation harnesses). No backend code exists in `backend/app/` yet.
2. **Premise 2 (Database Autonomy Invariant)**: In `docs/specifications/wave1_group_a/backend_repository_architecture_diagram.md:303`, the architecture dictates: *"Zero ORM model files exist inside backend/app/"*. All database tables and relational entities are strictly owned and exported by `psychhub_db`.
3. **Premise 3 (Session and RLS Reusability)**: In `database/src/psychhub_db/core/session.py`, `SessionLocal`, `transaction_context`, `set_transaction_rls_context`, `get_db`, and `get_rls_db` are already implemented and tested. Furthermore, `psychhub_db.core.engine` already registers `on_connect` and `on_checkin` pool listeners with `RESET ALL` and GUC clearing.
4. **Premise 4 (Pydantic v2 Uniformity)**: `database/pyproject.toml` and Phase 6 specifications establish `pydantic>=2.0.0` (specifically >=2.7.0). Contract 3 generic envelopes (`StandardResponse[T]`, `PaginatedResponse[T]`) and Contract 6 (`DomainEventEnvelope[T]`) use standard Pydantic v2 syntax (`model_validate`, `Generic[T]`, `model_config = SettingsConfigDict(...)`).
5. **Premise 5 (Contract Decoupling Strategy)**: To enable Groups B through F to develop in parallel during Wave 2 without merge blockades, Group A publishes `app.core.contracts.v1` exporting all 8 contracts, accompanied by `app/tests/mocks/contracts.py` (mock providers).
6. **Deduction (A02 Scope Definition)**:
   Agent A02 is responsible for:
   - Packaging and exporting the 8 versioned shared contracts in `backend/app/core/contracts/v1/`.
   - Implementing universal response serialization and pagination dependencies in `backend/app/core/api/envelopes.py` and `backend/app/core/api/pagination.py`.
   - Implementing core exception classes and RFC 7807 global exception handlers in `backend/app/core/api/exceptions.py` and `backend/app/core/api/handlers.py`.
   - Bridging `psychhub_db` session and RLS mechanics into backend dependencies (`backend/app/core/database/dependencies.py`).
   - Providing mock implementations for all 8 contracts in `backend/tests/mocks/contracts.py` and the contract immutability test in `backend/tests/contracts/test_contract_immutability.py`.

---

## 3. Caveats

1. **Pre-Implementation Stage**: Because the repository is at the end of Phase 5 / start of Phase 6, `backend/` has not yet been populated. The contracts currently exist as frozen, tested Python AST specifications in `docs/specifications/wave1_group_a/shared_contract_catalogue.md`.
2. **`outbox_events` Table**: In the Phase 5 initial schema migration (`031e6e8c762e_initial_schema.py`), `outbox_events` is not yet present. As documented in `background_processing_recommendation.md:252` and WBS WP-09 (`TSK-WP09-03`), `app/core/events/outbox.py` defines and manages the outbox repository without mutating baseline Alembic migrations.
3. **DatabaseSettings vs AppSettings**: `psychhub_db.core.config.DatabaseSettings` is a standard Python dataclass with local PostgreSQL defaults. In the backend, A04/A02 will consume `AppSettings.database` (a Pydantic v2 model using `SecretStr`) to instantiate the engine dynamically.
4. **Mock vs Real Adapters**: During Wave 1, domain modules rely on mock providers (`MockPrincipalProvider`, `MockStorageProvider`, etc.) until downstream specialized groups (Group B for auth, Group A specialized workers for R2 and ARQ) implement concrete infrastructure adapters.

---

## 4. Conclusion

### 4.1 Reusable vs. Duplicate Inventory Assessment

| Component | Location | Reusability Assessment | Action for A02 |
|:---|:---|:---|:---|
| **ORM Models (57 entities)** | `psychhub_db.models.*` | **Reusable 100% as-is**. Never re-declare ORM classes in `backend/app/`. | Import directly from `psychhub_db.models` when needed. |
| **Custom Column Types** | `psychhub_db.core.types` (`Money`, `StrictNumeric`, `UTCDateTime`, `DateTimeRange`) | **Reusable 100% as-is**. | Reference directly; do not duplicate monetary or temporal logic. |
| **Session & RLS Utilities** | `psychhub_db.core.session` (`SessionLocal`, `transaction_context`, `set_transaction_rls_context`) | **Reusable 100% as-is**. | Re-export or wrap into `app/core/database/dependencies.py`. |
| **Connection Pool Sanitizer** | `psychhub_db.core.engine` (`register_pool_listeners`, `on_checkin`) | **Reusable 100% as-is**. | Automatically bound during `create_db_engine()`. |
| **Application Settings** | `psychhub_db.core.config` (dataclass) | **Needs Formalization** for backend. | Replaced by `AppSettings` (Pydantic Settings v2 with `SecretStr`) in `app/core/config/`. Owned by A04. |
| **Shared Contracts (8 Contracts)** | `docs/specifications/wave1_group_a/shared_contract_catalogue.md` | **Ready for Materialization**. Fully validated in AST. | Materialize as Python modules in `backend/app/core/contracts/v1/`. Owned by A02. |
| **API Response Envelopes** | Specified in Contract 3 & WP-05 | **New Implementation Required**. | Implement `StandardResponse[T]`, `PaginatedResponse[T]`, `PaginationParams` in `app/core/api/`. Owned by A02. |
| **Exception Hierarchy & Handlers** | Specified in Contract 3 & WP-05 | **New Implementation Required**. | Implement `PsychHubAPIException`, domain subclasses, and global RFC 7807 handlers in `app/core/api/`. Owned by A02. |
| **Correlation Middleware** | Specified in WP-08 | **New Implementation Required**. | Implement `CorrelationIdMiddleware` with `contextvars` in `app/core/logging/`. Owned by A01/A02. |

### 4.2 File Ownership Matrix

```
PsychHub Phase 6 Wave 1 Group A Ownership Boundaries
├── A00 (Chief Architect & Group Lead):
│   ├── Overall architectural governance & WBS enforcement
│   └── docs/specifications/wave1_group_a/*
├── A01 (FastAPI Factory & Lifecycle):
│   ├── backend/pyproject.toml (poetry scaffold)
│   ├── backend/app/main.py
│   ├── backend/app/factory.py (create_app)
│   ├── backend/app/lifespan.py (async resource startup/drain)
│   ├── backend/app/routes/health.py (/health/live, /health/ready)
│   └── backend/app/core/openapi.py
├── A02 (Shared Schemas, API Conventions, Contracts, DB Integration) [OUR SPECIALTY]:
│   ├── backend/app/core/contracts/v1/ (all 8 shared contracts)
│   │   ├── __init__.py (frozen exports & __all__)
│   │   ├── database.py (contracts.database.session.v1)
│   │   ├── auth.py (contracts.auth.principal.v1)
│   │   ├── api.py (contracts.api.response_conventions.v1)
│   │   ├── storage.py (contracts.storage.provider.v1)
│   │   ├── audit.py (contracts.events.audit.v1)
│   │   ├── events.py (contracts.events.domain.v1)
│   │   ├── jobs.py (contracts.jobs.background.v1)
│   │   └── config.py (contracts.config.access.v1)
│   ├── backend/app/core/api/ (response envelopes, pagination, exceptions, handlers)
│   │   ├── envelopes.py (ResponseMeta, StandardResponse, PaginatedResponse)
│   │   ├── pagination.py (PaginationParams, SortParams, PaginationMeta)
│   │   ├── exceptions.py (PsychHubAPIException and subclasses)
│   │   └── handlers.py (global exception handler)
│   ├── backend/app/core/database/ (integration adapters for psychhub_db)
│   │   ├── engine.py
│   │   ├── session.py
│   │   └── dependencies.py (get_db, get_rls_db)
│   └── backend/tests/
│       ├── mocks/contracts.py (MockStorageProvider, MockAuditService, etc.)
│       └── contracts/test_contract_immutability.py
├── A03 / A05 (Background Worker & Outbox / Security Middleware):
│   ├── backend/app/core/worker/ (ARQ worker & job client)
│   ├── backend/app/core/events/ (Outbox repository & relay poller)
│   └── backend/app/core/security/ (headers.py, cors.py, rate_limiter.py)
├── A04 (Configuration & Environment Matrix):
│   ├── backend/app/core/config/settings.py (AppSettings, DatabaseConfig, etc.)
│   ├── backend/app/core/config/dependencies.py (get_settings)
│   └── .env.example
├── A06 (Integration & Independent Review):
│   └── backend/tests/contracts/, backend/tests/security/, CI gate verification
└── Wave 2 Implementation Groups (Autonomous Domain Modules):
    ├── Group B: backend/app/modules/identity/, professionals/
    ├── Group C: backend/app/modules/marketplace/, learning/
    ├── Group D: backend/app/modules/engagements/, bookings/
    ├── Group E: backend/app/modules/payments/, finance/
    └── Group F: backend/app/modules/administration/, communication/
```

### 4.3 Recommended Action Plan for A02
1. **Module Package Structure**: Create `backend/app/core/contracts/v1/` and `backend/app/core/api/` as high-cohesion, isolated modules.
2. **Strict Protocol Enforcement**: Ensure all 9 protocols (`TransactionContextProtocol`, `DatabaseSessionProviderProtocol`, `IAuthorizationService`, `StorageProviderProtocol`, `AuditServiceProtocol`, `DomainEventPublisherProtocol`, `DomainEventSubscriberProtocol`, `BackgroundJobServiceProtocol`, `ConfigurationProviderProtocol`) use `@runtime_checkable` from Python's `typing` module.
3. **Pydantic v2 Generics**: Implement `StandardResponse[T]`, `PaginatedResponse[T]`, and `DomainEventEnvelope[T]` utilizing Pydantic v2's native generic model capabilities without importing deprecated `pydantic.generics.GenericModel`.
4. **Environment-Sensitive Error Masking**: In `handlers.py`, ensure that when `app_env != 'development'`, database query strings, file paths, and internal tracebacks are strictly redacted from `ErrorResponse`.
5. **Zero ORM Model Creation**: Prevent any re-declaration of SQLAlchemy declarative models in `backend/app/`. Import entity classes directly from `psychhub_db.models`.

---

## 5. Verification Method

### 5.1 Automated Script Verification
Run the Phase 6 empirical verification harness across the entire workspace:
```powershell
py scripts\verify_wave1_group_a.py
```
**Expected Output**:
- Test 1 (14 Files >10 KB): PASS
- Test 2 (10-Section Structural Compliance across all submodules): PASS
- Test 3 (8 Shared Contracts Verification): PASS (9 Protocols, 23 Schemas)
- Test 4 (Python AST Parsing of 64 code blocks): PASS (100% syntax validity)
- Test 5 (Repository Boundary Verification): PASS
- Verdict: APPROVE (Exit code 0)

### 5.2 Codebase Search Verification
Independently verify absence of ORM models in `backend/app/` and presence of Pydantic v2:
```powershell
# Verify zero ORM models in backend/app/
Get-ChildItem -Path backend\app -Recurse -Filter "*.py" | Select-String "DeclarativeBase"

# Verify Pydantic v2 version in database requirements
Select-String -Path database\pyproject.toml -Pattern "pydantic"
```

### 5.3 Invalidation Conditions
This analysis would be invalidated if:
1. The project decided to use Pydantic v1 (invalidates all Contract generic envelopes and settings models).
2. Direct ORM model definitions were permitted inside `backend/app/` (violates architectural boundary rules).
3. The 8 shared contracts were altered without a formal G-gate architectural review (violates G1 Contract Freeze).
