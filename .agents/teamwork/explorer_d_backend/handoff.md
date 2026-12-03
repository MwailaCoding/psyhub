# Backend Exploration & Group D Architecture Handoff Report

**Document ID:** `HANDOFF-EXP-D-BACKEND-V1.0`  
**Agent:** `explorer_d_backend` (teamwork_explorer)  
**Parent Orchestrator:** `a3c50fdf-fae9-405c-84aa-c30356ac3829`  
**Working Directory:** `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_d_backend`  
**Date:** 2026-11-10T22:55:00Z  
**Status:** COMPLETE (Read-Only Technical Exploration)  

---

## 1. Observation

Direct investigation of the codebase revealed the following verbatim facts, file paths, line numbers, and tool execution outputs:

### 1.1 Repository Layout & Backend Structure
1. **FastAPI Application Factory (`backend/app/factory.py`)**:
   - `create_app(settings: Optional[AppSettings] = None, *, fail_on_db_error: Optional[bool] = None) -> FastAPI` (lines 30–98).
   - Middleware pipeline (lines 72–85): `CORSMiddleware`, `SecurityHeadersMiddleware`, `GlobalExceptionHandlerMiddleware`, `CorrelationIdMiddleware`.
   - Exception handlers registered via `register_exception_handlers(application)` (line 87).
   - Health probes mounted via `application.include_router(health_router)` (line 90).
   - Modular `/api/v1` router mounted via `application.include_router(get_v1_api_router())` (line 93).
   - Lifespan managed by `backend.app.core.lifespan.app_lifespan` (line 61).
2. **Application Entrypoint (`backend/app/main.py`)**:
   - `app = create_app()` (line 14).
   - `run()` binds Uvicorn to `0.0.0.0:8000` (lines 17–27).
3. **Master v1 Router Aggregator (`backend/app/api/v1/api_router.py`)**:
   - Master router `api_router = APIRouter(prefix="/api/v1")` (line 11).
   - Explicitly mounts Group B routers (lines 14–17): `identity_router`, `professionals_router`, `compliance_router`, `public_professionals_router`.
   - Mounts Group C (`marketplace`) and Group E (`payments`, `finance`) using guarded `try-except` blocks (lines 20–48).
   - Stubs for Group D exist in `backend/app/modules/bookings/` and `backend/app/modules/engagements/`, but are NOT yet included in `api_router.py`.
4. **Mandated 10-Module Layout**:
   - Group A test `backend/tests/unit/test_a01_app_lifecycle_and_structure.py` (lines 294–303) validates the exact 10 modular monolith packages:
     ```python
     "backend.app.modules.identity",
     "backend.app.modules.professionals",
     "backend.app.modules.marketplace",
     "backend.app.modules.learning",
     "backend.app.modules.engagements",
     "backend.app.modules.bookings",
     "backend.app.modules.payments",
     "backend.app.modules.finance",
     "backend.app.modules.administration",
     "backend.app.modules.communication"
     ```
   - All 10 modules currently exist in `backend/app/modules/`. Stubs for Group D (`engagements` and `bookings`) contain `router.py` and `interfaces.py`.

### 1.2 Shared Infrastructure from Group A
1. **Database Session Dependencies (`backend/app/api/dependencies/database.py` & `backend/app/core/database/dependencies.py`)**:
   - `get_db()` (`dependencies.py` lines 28–43): Request-scoped session from `SessionLocal()`, auto-rollback on exception, closed in `finally:`.
   - `get_rls_db()` (`dependencies.py` lines 45–68): RLS-scoped transactional session wrapping `transaction_context()`, committing on 2xx response, auto-rolling back on error.
   - `get_authenticated_rls_db()` (`backend/app/api/dependencies/database.py` lines 37–52): Authenticates caller via `get_current_principal` and sets session RLS context.
   - Aliases provided: `get_db_session`, `get_rls_db_session`, `get_read_only_db`, `get_async_db`.
   - Unit of work & transaction helpers (`backend/app/core/database/transactions.py`): `@transactional`, `savepoint()`, `transaction_context()`, `db_error_boundary()`, `translate_db_exception()`.
2. **PostgreSQL Error Translation (`backend/app/core/database/transactions.py` lines 58–105)**:
   - Intercepts PostgreSQL `23P01` (`ex_slot_reservations_no_overlap` / `exclusion constraint`) and translates directly to `SlotUnavailableConflictError` (lines 70–73).
   - Intercepts `23505` (unique violation) -> `DuplicateResourceConflictError` (lines 75–76).
   - Intercepts `40001`/`40P01` (serialization/deadlock) -> `ConcurrentModificationError` (lines 91–92).
   - Intercepts `P0001` (triggers) -> `ConsentRequiredError`, `LedgerImbalanceError`, `ImmutableEntityModificationError`.
3. **Response Envelopes & Pagination (`backend/app/core/contracts/v1/api.py` & `backend/app/api/responses.py`)**:
   - `StandardResponse[T]`: `{"meta": ResponseMeta, "data": T}`.
   - `PaginatedResponse[T]`: `{"meta": ResponseMeta, "pagination": PaginationMeta, "items": List[T]}`.
   - `PaginationParams`: `page: int = Field(1, ge=1)`, `page_size: int = Field(20, ge=1, le=100)`, with `.offset` and `.limit` properties.
   - `ErrorResponse`: RFC 7807 problem details envelope with `meta: ResponseMeta`, `error_code: str`, `message: str`, `details: List[ErrorDetail]`, `code: str`.
   - Helpers: `success_response()`, `paginated_response()`, `cursor_paginated_response()`, `empty_response()`, `action_response()`, `error_response()`.
4. **Configuration & Settings (`backend/app/core/config.py`)**:
   - `AppSettings` (Pydantic Settings v2) accessed via `get_settings()` and cache cleared via `clear_settings_cache()`.
   - Environment discrimination: `AppEnvironment` (`development`, `testing`, `staging`, `production`).
   - Secret masking: `SecretStr` across all database URLs, API keys, and secret tokens.
   - Prohibits default secrets in staging/production via `INSECURE_SECRETS_BLACKLIST` (lines 42–65).
5. **Security Headers (`backend/app/api/middleware/security.py`)**:
   - `SecurityHeadersMiddleware` automatically adds HSTS, CSP, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `X-XSS-Protection: 0`, and `Referrer-Policy: strict-origin-when-cross-origin`.

### 1.3 Identity & Principal from Group B
1. **AuthenticatedPrincipal (`backend/app/core/contracts/auth.py` lines 17–57)**:
   - Schema: `id: UUID`, `email: str`, `account_status: AccountStatusEnum`, `roles: List[str]`, `permissions: Set[str]`, `is_email_verified: bool`, `is_phone_verified: bool`, `current_session_id: Optional[UUID]`, `tenant_id: Optional[UUID]`.
   - Methods: `principal.has_role(role_name)`, `principal.has_permission(permission_name)`, `.primary_role`, `.is_active`.
2. **Principal Resolution (`backend/app/api/dependencies/auth.py` lines 119–221)**:
   - Reads cookie `psychhub_session` or `Authorization: Bearer <token>` (lines 109–116).
   - Computes SHA-256 hash `t_hash = hash_token(token)` and looks up `AuthSession` where `session_token_hash == t_hash`, `is_revoked == False`, and `expires_at > now`.
   - Enforces 7-day absolute expiration limit (`created_at + 7 days`).
   - Checks `user.account_status` (suspended/deactivated users rejected with `AccountStatusError`).
   - Resolves roles from `UserRole` -> `Role.name`.
   - Resolves granular permissions using `ROLE_PERMISSIONS_MAP` (lines 25–106).
   - Injects PostgreSQL transaction-local RLS GUC: `set_transaction_rls_context(session=db, user_id=principal.id, role=principal.primary_role)` (lines 214–218).
3. **Route Guards (`backend/app/api/dependencies/auth.py`)**:
   - `require_active_principal` / `require_active_user`: Enforces `account_status == 'active'`.
   - `require_roles(*roles)`: Enforces user possesses at least one listed role (bypassed for `platform_admin` / `super_admin`).
   - `require_permissions(*permissions)`: Enforces code-defined granular permissions.
4. **Professional Resolution Pattern**:
   - In Group B (`backend/app/modules/professionals/router.py`), a practitioner is resolved from `principal.id`:
     `profile = ProfessionalServiceManager.get_or_create_profile(db, principal.id)`
   - Practice authorization status is checked against `ProfessionalAuthorization`:
     `authorization_status == 'authorized'` and `expires_at > now()`.

### 1.4 Database Concurrency & Models from `psychhub_db`
1. **Database Models Consumed**:
   - `psychhub_db.models.bookings`: `SlotReservation`, `Booking`, `SessionModel`, `VideoMeeting`, `MeetingParticipant`, `RecordingConsent`, `RecordingMetadata`.
   - `psychhub_db.models.engagements`: `ClientProfessionalRelationship`, `IntakeForm`, `IntakeQuestion`, `IntakeSubmission`, `IntakeResponse`, `ConsentType`, `ConsentVersion`, `ConsentRecord`.
   - `psychhub_db.models.professionals`: `ProfessionalProfile`, `ProfessionalService`, `ProfessionalAuthorization`.
2. **PostgreSQL GiST Exclusion Constraint**:
   - Defined in `database/alembic/versions/031e6e8c762e_initial_schema.py` (lines 1301–1309):
     ```sql
     ALTER TABLE slot_reservations
     ADD CONSTRAINT ex_slot_reservations_no_overlap
     EXCLUDE USING gist (
         professional_profile_id WITH =,
         tstzrange(start_time, end_time) WITH &&
     )
     WHERE (status IN ('reserved', 'confirmed'));
     ```
   - Half-open intervals `[start_time, end_time)` allow back-to-back adjacent slots (e.g. `[10:00, 11:00)` and `[11:00, 12:00)`) without conflict.
   - Competing overlapping reservations for the same professional raise PostgreSQL error `23P01`, intercepted and translated to `SlotUnavailableConflictError` (HTTP 409).
3. **Verified Database Regression Tests**:
   - `database/tests/concurrency/test_booking_slot_exclusion.py`: 4 passed in 0.92s.
   - `database/tests/e2e/test_workflow_06_07_intake_booking_concurrency.py`: 1 passed in 0.90s.

### 1.5 Test Harness & Environment
1. **Pytest Setup (`backend/pyproject.toml`)**:
   ```toml
   [tool.pytest.ini_options]
   testpaths = ["tests"]
   pythonpath = ["app", ".", "..", "../database/src"]
   ```
2. **Test Runner**:
   - Executable: `& "C:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\pytest.exe"` (Python 3.13.14, pytest 9.2.0).
3. **Fixtures (`backend/tests/conftest.py`)**:
   - `test_engine`: PostgreSQL test database (`DEFAULT_TEST_DB_URL`) with SQLite fallback.
   - `db_session`: Function-scoped session running within a savepoint (`join_transaction_mode="create_savepoint"`), guaranteeing automatic rollback after each test.
   - `client`: `TestClient(create_app())` with `get_db` dependency overridden to return `db_session`.

---

## 2. Logic Chain

From the observed facts to the proposed Group D implementation plan:

1. **Modular Monolith Layout**:
   - *Observation*: Group A tests explicitly check `backend.app.modules.engagements` and `backend.app.modules.bookings` (`test_a01_app_lifecycle_and_structure.py:298-299`), and stubs exist in those exact folders.
   - *Logic*: Group D backend code must be implemented within `backend/app/modules/engagements/` and `backend/app/modules/bookings/` rather than creating a non-standard `backend/app/domains/` directory.

2. **Router Integration**:
   - *Observation*: `backend/app/api/v1/api_router.py` is the central mount point for all `/api/v1` routes.
   - *Logic*: Group D routers must export `router` instances in `backend/app/modules/engagements/router.py` and `backend/app/modules/bookings/router.py`, and be registered in `api_router.py`.
   - *Routing Taxonomy*:
     - `engagements/router.py`:
       - `/api/v1/engagements/*` (relationships, objectives, session summaries, activities, resources)
       - `/api/v1/intake/*` (forms, submissions, answers, reviews)
       - `/api/v1/consents/*` (types, versions, records, withdrawal)
     - `bookings/router.py`:
       - `/api/v1/availability/*` (practitioner slots, working hours, availability rules)
       - `/api/v1/bookings/*` (reserve, request, list, get, confirm, accept, reject, counter, reschedule, cancel, attendance)

3. **Database & ORM Governance**:
   - *Observation*: All required tables for Group D (`slot_reservations`, `bookings`, `sessions`, `client_professional_relationships`, `intake_forms`, `intake_questions`, `intake_submissions`, `intake_responses`, `consent_types`, `consent_versions`, `consent_records`) already exist in PostgreSQL and are defined in `psychhub_db.models`.
   - *Logic*: Group D must import models directly from `psychhub_db.models.bookings` and `psychhub_db.models.engagements`. Do NOT define duplicate ORM models or create new Alembic migrations.

4. **Concurrency & Slot Reservation Lifecycle**:
   - *Observation*: PostgreSQL GiST exclusion constraint `ex_slot_reservations_no_overlap` is active on `slot_reservations` for `status IN ('reserved', 'confirmed')`, and `backend/app/core/database/transactions.py` translates error `23P01` to `SlotUnavailableConflictError` (HTTP 409).
   - *Logic*: Direct booking must follow a 2-step reservation pattern:
     1. `POST /api/v1/bookings/reserve`: Inserts `SlotReservation` with `status='reserved'` and `expires_at = now + 15m`. If overlapping, database raises 23P01 -> returns HTTP 409 `SLOT_ALREADY_RESERVED`.
     2. `POST /api/v1/bookings/confirm` or `POST /api/v1/bookings/request`: Binds reservation to `Booking` with immutable `price_snapshot` and transitions `SlotReservation.status` to `'confirmed'`.
     3. A background sweeper or query-time filter treats `expires_at < now` as expired, freeing the slot.

5. **APP-01 Relationship Creation Restriction**:
   - *Observation*: `ORIGINAL_REQUEST.md` R1 and `unresolved_decision_register.md` DEC-D-01 require relationship creation triggers to remain blocked pending signed approval.
   - *Logic*: Implement the `IRelationshipTriggerStrategy` interface. Default strategy must be `BlockedTriggerStrategy` (or `ManualApprovalTriggerStrategy`), ensuring registration, profile browsing, referrals, programme purchases, and unconfirmed bookings NEVER automatically create rows in `client_professional_relationships`. Document the blocked behavior clearly.

6. **Scope Boundaries**:
   - *Observation*: R6 explicitly excludes under-13 access, guardian accounts/linking, clinical process notes (full EHR), automated diagnoses, and Jitsi/Jibri live video/recording infrastructure from Batch 1.
   - *Logic*:
     - Exclude BE-WS09 (Jitsi and Jibri meeting-room provisioning, headless recording orchestration, R2 recording uploads) from implementation.
     - Ensure intake questions and session summaries do not include clinical process notes or diagnostic classification charts.
     - Reject under-13 access at API boundary using existing `IneligibleAgeError` (422).

7. **Decoupled Architecture & Financial Boundary**:
   - *Observation*: DEC-D-03 states cancellation fees and refunds belong to Group E.
   - *Logic*: In `POST /api/v1/bookings/{id}/cancel`, Group D transitions booking state (`cancelled_by_client`, `cancelled_by_professional`) and restores slot reservation, but does NOT calculate or hardcode penalty amounts or refund percentages.

---

## 3. Caveats

1. **Jitsi & Jibri Video Infrastructure**: BE-WS09 specifications in `docs/specifications/wave1_group_d/be_ws09_live_sessions_jitsi_recording_spec.md` detail live telehealth, JWT generation, and headless Jibri recording. However, `ORIGINAL_REQUEST.md` R6 explicitly excludes Jitsi and Jibri from Batch 1. Therefore, those components are excluded from the target Group D implementation plan.
2. **APP-01 Restriction**: Automatic relationship creation remains blocked. Only manually authorized relationships or independently authorized queries should be enabled until the Clinical Governance Board provides formal sign-off.
3. **Group E Payment Integration**: Live Group E payment endpoints are not fully implemented. Cross-group tests must use controlled mock fixtures for payment verification callbacks without tightly coupling booking state to payment processing.

---

## 4. Conclusion & Group D Target Architecture Plan

### 4.1 Recommended Package Structure for Group D

```
backend/app/modules/
├── engagements/
│   ├── __init__.py                # Package exports (router, services)
│   ├── interfaces.py              # IEngagementsDomainService protocol
│   ├── schemas.py                 # Pydantic v2 DTOs (Relationships, Intake, Consents, Summaries, Objectives)
│   ├── repository.py              # SQLAlchemy queries for engagements domain
│   ├── service.py                 # EngagementService, IntakeService, ConsentService
│   ├── trigger_strategy.py        # IRelationshipTriggerStrategy & BlockedTriggerStrategy (DEC-D-01 / APP-01)
│   └── router.py                  # FastAPI APIRouter mounting /engagements, /intake, /consents
└── bookings/
    ├── __init__.py                # Package exports (router, services)
    ├── interfaces.py              # IBookingsDomainService protocol
    ├── schemas.py                 # Pydantic v2 DTOs (SlotReservation, Booking, Availability, Reschedule, Cancel)
    ├── repository.py              # SQLAlchemy queries for bookings & slot reservations
    ├── service.py                 # BookingService, AvailabilityService, SlotReservationService
    └── router.py                  # FastAPI APIRouter mounting /bookings and /availability
```

### 4.2 Endpoint Mapping Matrix for Group D

| Method | Endpoint | Domain | Auth / Roles Required | Description |
|:---|:---|:---|:---|:---|
| **GET** | `/api/v1/engagements/relationships` | Engagements | `client`, `professional`, `clinical_director` | List caller's therapeutic relationships |
| **GET** | `/api/v1/engagements/relationships/{id}` | Engagements | Relationship participant | Get relationship detail by ID |
| **POST** | `/api/v1/engagements/relationships/{id}/pause` | Engagements | Relationship participant | Temporarily pause active relationship |
| **POST** | `/api/v1/engagements/relationships/{id}/close` | Engagements | Relationship participant | Terminate/close relationship |
| **GET** | `/api/v1/intake/forms` | Intake | Anonymous / Authenticated | List published intake questionnaires |
| **GET** | `/api/v1/intake/forms/{id}` | Intake | Anonymous / Authenticated | Get intake questionnaire questions |
| **POST** | `/api/v1/intake/submissions` | Intake | `client` | Create intake submission draft |
| **POST** | `/api/v1/intake/submissions/{id}/submit` | Intake | `client` (owner) | Finalize and lock intake submission |
| **GET** | `/api/v1/intake/submissions/{id}` | Intake | `client` (owner) or assigned `professional` | Retrieve intake submission and responses |
| **GET** | `/api/v1/consents/types` | Consents | Public / Authenticated | List mandatory/optional consent types |
| **POST** | `/api/v1/consents/records` | Consents | Authenticated User | Grant or record informed consent |
| **POST** | `/api/v1/consents/records/{id}/withdraw` | Consents | Consent Owner | Withdraw previously granted consent |
| **GET** | `/api/v1/availability/professionals/{id}/slots` | Availability | Public / Anonymous / Client | Calculate available slots accounting for working hours and existing reservations |
| **POST** | `/api/v1/bookings/reserve` | Bookings | `client` | Create 15-minute temporary slot hold (enforces GiST exclusion constraint) |
| **POST** | `/api/v1/bookings/request` | Bookings | `client` | Submit booking request requiring therapist review |
| **GET** | `/api/v1/bookings` | Bookings | Authenticated User | List caller's bookings (as client or professional) |
| **GET** | `/api/v1/bookings/{id}` | Bookings | Booking Participant | Get booking details with immutable price snapshot |
| **POST** | `/api/v1/bookings/{id}/confirm` | Bookings | `client` / System | Confirm reserved booking |
| **POST** | `/api/v1/bookings/{id}/accept` | Bookings | Assigned `professional` | Accept pending booking request |
| **POST** | `/api/v1/bookings/{id}/reject` | Bookings | Assigned `professional` | Decline pending booking request |
| **POST** | `/api/v1/bookings/{id}/reschedule` | Bookings | Booking Participant | Atomically move booking to new slot |
| **POST** | `/api/v1/bookings/{id}/cancel` | Bookings | Booking Participant | Cancel booking, release slot, preserve financial boundary |
| **POST** | `/api/v1/bookings/{id}/attendance` | Bookings | Assigned `professional` | Mark post-session attendance (`attended`, `no_show`) |

### 4.3 Key Architectural Invariants for Implementation
1. **APP-01 Invariant**: No endpoint or service automatically creates `ClientProfessionalRelationship` rows upon registration, profile browsing, programme purchases, referrals, or unconfirmed bookings. All relationship creation triggers remain blocked.
2. **Concurrency Invariant**: Slot reservations rely on PostgreSQL `ex_slot_reservations_no_overlap`. Overlapping attempts raise `SlotUnavailableConflictError` (HTTP 409).
3. **Decoupled Financial Invariant**: Booking cancellation does not calculate refund amounts or cancellation fees; it records cancellation state and emits lifecycle events for Group E.
4. **Anti-Scope Boundary**: Minors under 13 barred (422); no guardian models/dashboards; no clinical process notes; Jitsi/Jibri excluded from Batch 1.

---

## 5. Verification Method

To independently verify these findings, execute the following commands in PowerShell from the repository root:

```powershell
# 1. Verify module structure and absence of circular dependencies
& "C:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\pytest.exe" `
    backend\tests\unit\test_a01_app_lifecycle_and_structure.py `
    -k "test_module_imports_cleanly_without_circular_dependencies" -v

# 2. Verify Group B authentication and principal resolution tests
& "C:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\pytest.exe" `
    backend\tests\unit\test_b01_auth_and_sessions.py `
    backend\tests\unit\test_b02_roles_and_authorization.py -v

# 3. Verify PostgreSQL GiST exclusion constraint and double-booking rejection
& "C:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\pytest.exe" `
    database\tests\concurrency\test_booking_slot_exclusion.py -v

# 4. Verify end-to-end client intake, relationship, and booking lifecycle test
& "C:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\pytest.exe" `
    database\tests\e2e\test_workflow_06_07_intake_booking_concurrency.py -v
```

### Invalidation Conditions
- A change to `backend/app/modules/` introducing new top-level directories outside the 10 defined modules.
- Changes to `psychhub_db.models.bookings` or `psychhub_db.models.engagements` modifying table definitions or removing the `ex_slot_reservations_no_overlap` constraint.
- Modifications to `api_router.py` altering how domain routers are mounted.
