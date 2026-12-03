# PsychHub Backend Architecture & Cross-Group Integration Survey Report

**Document Reference:** `backend_survey_report.md`  
**Target Workstream:** Group E (Finance, Payments, Subscriptions, Ledger, Payouts)  
**Surveyed Codebase:** `backend/`, `app/`, `database/`, `tests/`  
**Author:** `explorer_e_survey_backend` (Exploration Specialist)  
**Reporting To:** Parent / Group E Lead (`46ee3521-a5d3-4960-b9b7-4d835a84167d`)  
**Date:** 2026-11-10T23:46:00Z  
**Status:** COMPLETE & AUTHORITATIVE  

---

## 1. Executive Summary & Architectural Overview

PsychHub is structured as a **Python 3.13 / FastAPI Modular Monolith** coupled with a standalone database package (`psychhub_db` v0.1.0) under `database/src/psychhub_db/`. The platform implements strict domain boundaries across workstream groups:
- **Group A (Foundations)**: Core auth, database session lifecycle, RFC 7807 problem details error handling, configuration management via `pydantic-settings` v2, transactional outbox primitives, and ASGI application factory.
- **Group B (Identity & Professional Management)**: Auth/sessions, RBAC permissions, professional applications, credential verification, and provider discovery.
- **Group C (Marketplace & Programmes)**: Content authoring, curriculum structure, paid checkout obligations, payment allocation consumers, and learning progress rollups.
- **Group D (Engagements & Bookings)**: Dynamic intake, versioned consent, slot availability holds (GiST constraints), booking negotiation, and payment fulfillment race resolution.
- **Group E (Finance & Payments - Target Group)**: Safaricom M-Pesa Daraja payment gateway integration, idempotent webhook ingress, pre-payment liability management (`FinancialObligation`), payment allocation (`PaymentAllocation`), tiered professional subscriptions, platform commissions calculation, double-entry general ledger, and professional payouts.

Group E has existing mount placeholders in `backend/app/modules/payments` and `backend/app/modules/finance`, pre-wired into `backend/app/api/v1/api_router.py`. All domain models for payments, obligations, subscriptions, commissions, ledger, and payouts are already defined in `psychhub_db.models.payments` and `psychhub_db.models.finance`.

---

## 2. Directory Structure & Layout under `backend/`

### 2.1 Monolith Top-Level Directory Topology

```
c:\Users\Ledisha\Desktop\PsychHub\
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   ├── dependencies/       # Reusable FastAPI Depends (auth, database, pagination)
│   │   │   ├── middleware/         # CorrelationId, SecurityHeaders, GlobalExceptionHandler
│   │   │   ├── v1/
│   │   │   │   └── api_router.py   # Master /api/v1 router aggregator
│   │   │   ├── health.py           # /health/live, /health/ready probes
│   │   │   └── responses.py        # StandardResponse, PaginatedResponse, ErrorResponse
│   │   ├── core/
│   │   │   ├── auth/               # Principal model, permissions map, password hashing
│   │   │   ├── database/           # Engine factory, RLS context, transaction utilities
│   │   │   ├── config.py           # Strongly-typed AppSettings, MpesaConfig, DbConfig
│   │   │   ├── database.py         # Session dependencies: get_db, get_rls_db, transaction_context
│   │   │   ├── exceptions.py       # RFC 7807 domain exception classes & DB mapping
│   │   │   ├── lifespan.py         # App lifespan startup/shutdown hooks
│   │   │   ├── logging.py          # Structured logging & correlation tracking
│   │   │   ├── openapi.py          # Custom OpenAPI schema generator
│   │   │   └── security.py         # CORS config & security headers
│   │   ├── modules/                # Domain bounded modules
│   │   │   ├── identity/           # Group B: Authentication, registration, password reset
│   │   │   ├── professionals/      # Group B: Credentials, compliance, profiles, services
│   │   │   ├── marketplace/        # Group C: Authoring, programmes, checkout, enrolments
│   │   │   ├── engagements/        # Group D: Clinical engagements, intake, consent
│   │   │   ├── bookings/           # Group D: Availability, reservations, bookings, outbox
│   │   │   ├── payments/           # Group E (Current stub): Payment initiation & callbacks
│   │   │   ├── finance/            # Group E (Current stub): Subscriptions, ledger, payouts
│   │   │   ├── administration/     # Platform administration
│   │   │   ├── communication/      # In-app notifications
│   │   │   └── learning/           # Progress tracking integration
│   │   ├── shared/                 # In-process shared contracts & interfaces
│   │   │   ├── events/             # IDomainEventBus interface
│   │   │   ├── jobs/               # IBackgroundJobEngine interface
│   │   │   └── audit/              # Shared auditing
│   │   ├── factory.py              # create_app() application factory
│   │   └── main.py                 # ASGI entrypoint & uvicorn runner
│   ├── pyproject.toml              # Pytest configuration & dependencies
│   └── tests/                      # Comprehensive test suites
│       ├── conftest.py             # Root test engine, db_session, client fixtures
│       ├── contracts/              # API contract validation tests
│       ├── e2e/                    # 4-tier E2E suites for Group B & Group D
│       ├── integration/            # RLS & PostgreSQL transaction tests
│       ├── marketplace/            # Comprehensive Group C test suite
│       └── unit/                   # Unit test suites (auth, config, bookings, etc.)
├── database/                       # Standalone package `psychhub_db`
│   ├── src/psychhub_db/
│   │   ├── core/                   # Base, session, connection engine
│   │   ├── models/                 # Authoritative SQLAlchemy ORM models
│   │   │   ├── payments/           # Payment, FinancialObligation, PaymentAllocation, Refund, Subscription, Commission, Earning
│   │   │   └── finance/            # LedgerAccount, LedgerTransaction, LedgerEntry, Payout, PayoutItem, ReconciliationRecord
│   │   └── seeds/run_seeds.py      # Seed data: providers, plans, commission rules, chart of accounts
│   └── venv/                       # Primary Python 3.13 test & execution virtualenv
└── app/core/                       # Core engine packages (events outbox, worker tasks)
```

### 2.2 Canonical Module Internal Structure

Every fully implemented domain module across Groups B, C, and D follows an established design pattern:
1. `router.py`:
   - Defines one or more `APIRouter` instances with explicit `prefix` and `tags`.
   - Uses `Depends(get_db)` to obtain request-scoped SQLAlchemy sessions.
   - Enforces authentication using `Depends(get_current_principal)` or `Depends(require_roles(...))` / `Depends(require_permissions(...))`.
   - Returns standardized responses via `StandardResponse[T]`, `PaginatedResponse[T]`, or specialized DTO models with explicit HTTP status codes.
2. `schemas.py`:
   - Strongly-typed Pydantic v2 `BaseModel` schemas for requests, responses, and internal event payloads.
   - Uses `ConfigDict(from_attributes=True)` for seamless ORM mapping.
3. `service.py` (or specialized `<domain>_service.py` files):
   - Encapsulates pure domain business logic and state machine transitions.
   - Enforces business invariants, validates inputs, and coordinates database mutations.
   - Emits events or calls cross-module interfaces.
4. `repository.py`:
   - Encapsulates direct database queries, filters, and pessimistic locking (`with_for_update()`).
5. `interfaces.py`:
   - Abstract Base Classes (`ABC`) exposing domain methods for other modules without tight coupling.
   - Defines custom domain exception types specific to the module.

### 2.3 Existing Group E Placeholder Layout

Currently, Group E has minimal stub files:
- `backend/app/modules/payments/router.py`: Declares `router = APIRouter(prefix="/payments", tags=["Financial Obligations & M-Pesa Transactions"])`.
- `backend/app/modules/payments/interfaces.py`: Declares `IPaymentsDomainService(ABC)`.
- `backend/app/modules/finance/router.py`: Declares `router = APIRouter(prefix="/finance", tags=["Financial Obligations & M-Pesa Transactions"])`.
- `backend/app/modules/finance/interfaces.py`: Declares `IFinanceDomainService(ABC)`.

Both routers are already conditionally imported and mounted in `backend/app/api/v1/api_router.py` lines 57–68.

---

## 3. Group A Shared Foundations

### 3.1 Authentication & Authorization Context

- **Location**: `backend/app/core/auth/`
- **Identity Container**: `AuthenticatedPrincipal` (`backend/app/core/auth/dependencies.py:47-87`)
  ```python
  class AuthenticatedPrincipal(BaseModel):
      id: UUID
      email: str
      account_status: AccountStatusEnum = AccountStatusEnum.ACTIVE
      roles: List[str] = Field(default_factory=list)
      permissions: Set[str] = Field(default_factory=set)
      is_authenticated: bool = True
      is_email_verified: bool = False
      is_phone_verified: bool = False
      current_session_id: Optional[UUID] = None
      tenant_id: Optional[UUID] = None
  ```
- **Fast-Path Test Headers**:
  `get_optional_principal` inspects test headers allowing mocked callers without database auth tokens:
  - `X-Test-User-Id`: UUID string of caller.
  - `X-Test-Roles`: Comma-delimited roles (e.g. `client`, `professional`, `financial_controller`, `super_admin`).
  - `X-Test-Account-Status`: `active`, `suspended`, etc.
- **FastAPI Route Guards**:
  - `get_current_principal`: Requires authenticated caller; raises HTTP 401 `AuthenticationError`.
  - `require_authenticated_user`: Verifies caller is authenticated AND active (HTTP 403 on suspended).
  - `require_roles(*roles)`: Factory verifying at least one role matches (e.g. `require_roles("financial_controller", "super_admin")`).
  - `require_permissions(*permissions)`: Factory verifying all granular permissions.
- **Canonical Roles & Financial Permissions**:
  Defined in `backend/app/core/auth/permissions.py`:
  - `financial_controller`: Possesses `"finance:ledger:read"`, `"finance:commission:configure"`, `"payout:batch:approve"`, `"finance:audit:read"`.
  - `professional`: Possesses `"earnings:read:self"`, `"payout:request:self"`.
  - `client`: Possesses `"booking:create:self"`, `"programme:enrol:self"`.
  - `super_admin`: Possesses wildcard `"admin:all"`.

### 3.2 Database Session & Transaction Boundary

- **Location**: `backend/app/core/database.py` and `backend/app/api/dependencies/database.py`
- **Primary Session Dependency**: `get_db()` yields a clean SQLAlchemy session terminating on request exit.
- **RLS-Aware Dependency**: `get_rls_db()` and `get_authenticated_rls_db()` inject PostgreSQL transaction-local GUCs (`request.jwt.claim.sub`, `request.jwt.claim.role`).
- **Context Manager**: `transaction_context()` provides programmatic transactional boundaries:
  ```python
  with transaction_context() as session:
      # atomic unit of work
  ```
- **Error Boundary**: `db_error_boundary` and `translate_db_exception` catch PostgreSQL error codes (e.g., 23505 unique constraint, 23P01 exclusion constraint, 23514 check constraint, 23503 foreign key) and convert them to domain exceptions.

### 3.3 RFC 7807 Error Envelopes & Domain Exceptions

- **Base Class**: `PsychHubAPIException(HTTPException)` in `backend/app/core/exceptions.py:8-79`.
- **Pre-defined Financial & Ledger Exceptions**:
  - `LedgerImbalanceError(DomainException)`: status 422, code `"LEDGER_IMBALANCE"`.
  - `ImmutableEntityModificationError(DomainException)`: status 403, code `"IMMUTABLE_ENTITY_MODIFICATION"`.
  - `DuplicateResourceConflictError(DomainException)`: status 409, code `"DUPLICATE_RESOURCE"`.
  - `ConflictError`: status 409, code `"CONFLICT"`.
  - `ValidationError`: status 422, code `"VALIDATION_ERROR"`.
  - `NotFoundError`: status 404, code `"NOT_FOUND"`.
  - `AuthorizationError`: status 403, code `"FORBIDDEN"`.
  - `AuthenticationError`: status 401, code `"AUTHENTICATION_FAILED"`.
- **Middleware Translation**:
  `GlobalExceptionHandlerMiddleware` and `register_exception_handlers(app)` in `backend/app/api/middleware/error_handler.py` ensure all exceptions are formatted as standardized JSON error envelopes.

### 3.4 Response Serialization Envelopes

- **Location**: `backend/app/api/responses.py`
- **Single Resource**: `StandardResponse[T]` via `success_response(data=...)`
- **Paginated Collection**: `PaginatedResponse[T]` via `paginated_response(items=..., total_items=..., page=..., page_size=...)`
- **Cursor Paginated**: `CursorPaginatedResponse[T]` via `cursor_paginated_response(...)`
- **Error Response**: `ErrorResponse` via `error_response(...)`

### 3.5 Configuration Management & M-Pesa Settings

- **Location**: `backend/app/core/config.py`
- **Class**: `AppSettings` (singleton via `get_settings()`)
- **M-Pesa Settings**: `MpesaConfig` (`settings.mpesa`):
  - `environment`: `"sandbox"` or `"production"`.
  - `consumer_key`: `SecretStr`.
  - `consumer_secret`: `SecretStr`.
  - `passkey`: `SecretStr`.
  - `shortcode`: string (default `"174379"`).
  - `callback_url`: string (default `"https://api.psychhub.ke/api/v1/payments/mpesa/callback"`).
  - `webhook_secret`: `Optional[SecretStr]`.
- **Security Guardrails**:
  - In staging and production, `INSECURE_SECRETS_BLACKLIST` blocks startup if placeholder secrets or `app_debug=True` are used.
  - SecretStr prevents secrets from leaking in string reprs or logs.

---

## 4. Cross-Group Integration & Fulfilment Patterns

Group E is the authoritative financial clearinghouse for PsychHub. It clears customer liabilities (`FinancialObligation`) and notifies consuming groups without mutating their domain models directly.

### 4.1 Group C (Programme Marketplace & Enrolments) Integration

Group C implements a dedicated internal event ingress router:
- **Router Prefix**: `/api/v1/internal/marketplace` (`backend/app/modules/marketplace/router.py:93-96`)
- **Consumer Endpoint**: `POST /api/v1/internal/marketplace/events/payment-allocated`
- **Payload Contract**: `PaymentAllocationEventPayload` (`backend/app/modules/marketplace/schemas.py:497-511`):
  ```python
  class PaymentAllocationEventPayload(BaseModel):
      event_id: Optional[UUID] = None
      event_type: str = Field(default="payment.allocation.completed")
      payment_allocation_id: Optional[UUID] = None
      financial_obligation_id: Optional[UUID] = None
      payment_transaction_id: Optional[UUID] = None
      payer_user_id: UUID
      target_entity_type: str = Field(default="programme_enrolment")
      target_entity_id: UUID = Field(..., description="Programme UUID or Enrolment UUID")
      programme_id: Optional[UUID] = None
      allocated_amount: Decimal = Field(default=Decimal("0.00"))
      currency: str = Field(default="KES")
      occurred_at: Optional[datetime] = None
  ```
- **Service Handler**: `MarketplaceEnrolmentService.process_payment_allocation_event(db, payload)` (`backend/app/modules/marketplace/enrolment_service.py:751-865`)
  - **Invariants Enforced by Group C**:
    1. Locks payer row (`User`) and enrolment row with `with_for_update()`.
    2. Validates that `payment_allocation_id` exists in the `payment_allocations` database table.
    3. Validates that `allocation.obligation_id` matches a `financial_obligations` row belonging to `payer_user_id`.
    4. Validates that `allocation.allocated_amount >= programme.price`.
    5. Checks idempotency: if enrolment is already `active` or `completed`, returns `200 OK` idempotently without creating duplicate rows.
    6. If previously `pending_payment`, `revoked`, or `cancelled`, transitions to `active`.
    7. Strictly refrains from creating any `ClientProfessionalRelationship`.
- **Refund Revocation Endpoint**:
  `POST /api/v1/internal/marketplace/events/payment-refunded`
  - Accepts `PaymentRefundEventPayload` (`backend/app/modules/marketplace/schemas.py:513-523`).
  - Revokes enrolment access if a full refund is executed.

### 4.2 Group D (Bookings & Consultations) Integration

Group D implements a specialized payment integration service to manage booking settlement and late payment race conditions:
- **Service**: `PaymentIntegrationService` in `backend/app/modules/bookings/payment_integration.py:86-199`.
- **Direct Event Model**: `PaymentFulfilledEvent`:
  ```python
  class PaymentFulfilledEvent(BaseModel):
      event_id: Optional[UUID] = None
      event_type: str = "payment.fulfilled"
      target_id: UUID = Field(description="UUID of the target booking to fulfill")
      payment_reference: str = Field(description="External payment gateway / M-Pesa transaction reference")
      amount: Optional[Decimal] = None
      currency: Optional[str] = "KES"
      paid_at: Optional[datetime] = None
  ```
- **Alternative HTTP Endpoint**: `POST /api/v1/bookings/{id}/confirm` accepting `BookingConfirmDTO` with `payment_reference` or `payment_settlement_reference`.
- **Concurrency & Late Payment Race Handling**:
  Group D handles three distinct settlement scenarios:
  1. **Timely Payment (Active 15-Minute Hold)**:
     - Upgrades `slot_reservations.status` to `confirmed`.
     - Upgrades `bookings.status` to `confirmed`.
     - Automatically provisions a stub `SessionModel` (`session_status="scheduled"`).
     - Emits `psychhub.clinical.booking.confirmed` to the transactional outbox.
  2. **Late Payment Case A (Hold Expired, but Slot Still Free)**:
     - Atomically re-acquires reservation with status `confirmed`.
     - Confirms booking and provisions session stub.
  3. **Late Payment Case B (Hold Expired, Slot Claimed by Another Client)**:
     - Strictly refrains from double-booking.
     - Leaves booking cancelled and marks payment unallocated.
     - Emits `psychhub.clinical.booking.expired_payment_conflict` into `outbox_events` for automated refund routing in Group E.
  4. **Idempotency**:
     - If booking is already `confirmed`, returns outcome `ALREADY_CONFIRMED` idempotently without creating duplicate sessions or outbox events.

---

## 5. Event & Message Publishing Architecture

### 5.1 Outbox & Event Publishing Mechanism

1. **Transactional Outbox Table**:
   - The authoritative table is `outbox_events` (`app/core/events/outbox.py:24` and `backend/app/modules/bookings/outbox.py:36`).
   - Columns: `id` (UUID), `event_type` (VARCHAR), `aggregate_type` (VARCHAR), `aggregate_id` (VARCHAR), `payload` (JSON/TEXT), `correlation_id` (UUID), `status` (VARCHAR), `created_at` (TIMESTAMPTZ).
   - If the physical table is present, events are written via `INSERT` in the active database transaction session.
   - If the table is absent, the fallback adapter logs an architectural gap and retains events in `session.info['outbox_events']` / in-memory buffer to prevent runtime exceptions.
2. **CloudEvents v1.0 Standard Event Schemas**:
   Per `docs/specifications/phase6/group_e/api_and_event_contract_catalogue.md`, Group E must emit:
   - **`payment.fulfilled`** (Topic: `events.payments.fulfilled`):
     ```json
     {
       "specversion": "1.0",
       "id": "evt_<uuid>",
       "source": "/psychhub/payments/allocation-engine",
       "type": "payment.fulfilled",
       "time": "<iso8601>",
       "datacontenttype": "application/json",
       "data": {
         "payment_id": "<uuid>",
         "obligation_id": "<uuid>",
         "payer_user_id": "<uuid>",
         "obligation_type": "programme_enrolment | session_booking | subscription_fee",
         "target_type": "programme | session | subscription",
         "target_id": "<uuid>",
         "amount_settled": 5000.00,
         "currency": "KES",
         "provider_receipt": "SKL1029384",
         "settled_at": "<iso8601>"
       }
     }
     ```
   - **`payment.failed`** (Topic: `events.payments.failed`):
     Emitted on rejected STK push, insufficient funds, or wrong PIN.
   - **`payout.disbursed`** (Topic: `events.payouts.disbursed`):
     Emitted on successful M-Pesa B2C payout disbursement.

### 5.2 Background Worker Infrastructure

- **ARQ Worker Service**: `app/core/worker/` provides `IBackgroundJobEngine` and `JobSubmission`.
- **Redis Connection**: Configured via `settings.worker.redis_url`.
- In-memory mock service is used in testing environments to preserve hermetic execution.

---

## 6. Existing API Routers & Registration Points

### 6.1 Application Factory & Lifespan

The application is constructed via `create_app()` in `backend/app/factory.py` (and re-exported in `backend/app/main.py`):
1. Loads settings via `get_settings()`.
2. Initializes lifespan (`backend/app/core/lifespan.py`).
3. Attaches middleware pipeline:
   - `CORSMiddleware`
   - `SecurityHeadersMiddleware`
   - `GlobalExceptionHandlerMiddleware`
   - `CorrelationIdMiddleware`
4. Registers exception handlers: `register_exception_handlers(application)`.
5. Mounts infrastructure health probes: `/health/live`, `/health/ready`, `/healthz`, `/readyz`.
6. Mounts master `/api/v1` router aggregator via `application.include_router(get_v1_api_router())`.

### 6.2 Router Registry (`backend/app/api/v1/api_router.py`)

All domain routers are mounted under the `/api/v1` prefix:

| Module / Domain | Router Variable | Prefix Under `/api/v1` | Status |
|:---|:---|:---|:---:|
| **Identity** | `identity_router` | `/auth` | Active |
| **Professionals** | `professionals_router` | `/professionals` | Active |
| **Professionals Compliance** | `compliance_router` | `/professionals/compliance` | Active |
| **Public Professionals** | `public_professionals_router` | `/public/professionals` | Active |
| **Engagements** | `engagements_router` | `/engagements` | Active |
| **Intake** | `intake_router` | `/intake` | Active |
| **Consents** | `consents_router` | `/consents` | Active |
| **Sessions** | `sessions_router` | `/sessions` | Active |
| **Bookings** | `bookings_router` | `/bookings` | Active |
| **Availability** | `availability_router` | `/availability` | Active |
| **Marketplace Authoring** | `author_router` | `/author/programmes` | Active |
| **Public Programmes** | `public_programmes_router` | `/programmes` | Active |
| **Learner Progress** | `learner_router` | `/learner` | Active |
| **Internal Marketplace** | `internal_marketplace_router` | `/internal/marketplace` | Active |
| **Workflow Aliases** | `workflow_alias_router` | *(root `/api/v1`)* | Active |
| **Payments (Group E)** | `payments_router` | `/payments` | **Stub (Ready for Implementation)** |
| **Finance (Group E)** | `finance_router` | `/finance` | **Stub (Ready for Implementation)** |

---

## 7. Testing Setup & Harness

### 7.1 Framework, Runner, and Environment

- **Test Framework**: `pytest 9.2.0`, `anyio 4.16.0` / `pytest-asyncio`.
- **Test Runner**: Python 3.13 venv at `database\venv\Scripts\python.exe`.
- **Verification Command (Verified Working)**:
  ```powershell
  & "database\venv\Scripts\python.exe" -m pytest backend/tests/unit/test_config.py -v
  ```
  *(Execution result: 33 passed in 0.89s)*.
- **Root Configuration**: `backend/pyproject.toml`
  ```toml
  [tool.pytest.ini_options]
  testpaths = ["tests"]
  pythonpath = ["app", ".", "..", "../database/src"]
  ```

### 7.2 Test Topology & Fixtures in `backend/tests/conftest.py`

- `test_engine`:
  - Attempts PostgreSQL connection to `DEFAULT_TEST_DB_URL` (`postgresql+psycopg://postgres:2030@localhost:5432/psychhub_db`).
  - Automatically falls back to `sqlite:///:memory:` if PostgreSQL is unreachable.
  - Calls `Base.metadata.create_all(engine)` ensuring all registered ORM models are created.
- `db_session`:
  - Function-scoped transactional session.
  - Employs savepoints (`join_transaction_mode="create_savepoint"`).
  - Automatically rolls back on teardown ensuring zero cross-test database contamination.
- `client`:
  - FastAPI `TestClient` initialized with `create_app()`.
  - Injects `app.dependency_overrides[get_db] = _override_get_db` pointing to the isolated `db_session`.
  - Clears dependency overrides on exit.

### 7.3 Auth Mocking & Test Client Conventions

Two auth testing conventions are established:
1. **Opaque-Box E2E Helper (`e2e_user_factory`)**:
   - Registers user via `POST /api/v1/auth/register`.
   - Verifies email via `POST /api/v1/auth/verify-email`.
   - Authenticates via `POST /api/v1/auth/login`.
   - Returns headers: `{"Authorization": "Bearer <session_token>"}`.
2. **Fast-Path Test Headers (Unit & Integration Tests)**:
   - Uses request headers directly handled by `get_optional_principal`:
     ```python
     headers = {
         "X-Test-User-Id": str(user_id),
         "X-Test-Roles": "financial_controller,platform_admin",
         "X-Test-Account-Status": "active",
     }
     response = client.get("/api/v1/finance/ledger/accounts", headers=headers)
     ```
3. **Mocking Safaricom Daraja Provider**:
   - In accordance with R1 acceptance criteria, testing must use mocked Daraja fixtures rather than live sandbox credentials.
   - Unit tests mock external HTTP calls (e.g. `httpx.post` to Daraja OAuth and STK push endpoints).
   - Ingress webhook simulation posts JSON callback payloads directly to `POST /api/v1/payments/callbacks/mpesa/stk`.

---

## 8. Database Package & Authoritative Models for Group E

The models for Group E are already authored and registered in the database package:

### 8.1 Models under `database/src/psychhub_db/models/payments/__init__.py`

1. **`PaymentProvider` (`payment_providers`)**:
   - `id`, `code` (`mpesa_c2b`, `mpesa_b2c`, `card_gateway`), `name`, `provider_type`, `configuration_ref`, `is_active`, `created_at`.
2. **`Payment` (`payments`)**:
   - `id`, `payment_reference` (unique string, e.g. `PAY-20261110-XXXX`), `provider_id`, `payer_user_id`, `amount` (Numeric 12,2), `currency` (default `"KES"`), `payment_purpose` (`programme_purchase`, `session_payment`, `subscription_payment`, `top_up`), `status` (`initiated`, `pending`, `completed`, `failed`, `cancelled`, `refunded`), `failure_reason`, `created_at`, `updated_at`.
   - Constraints: `ck_payment_positive_amount`, `ck_payment_status`, `ck_payment_purpose`.
3. **`ProviderEvent` (`provider_events`)**:
   - `id`, `provider_id`, `event_id`, `idempotency_key` (unique string), `event_type`, `payload` (Text), `processing_status` (`received`, `processing`, `processed`, `failed`, `duplicate`), `error_details`, `processed_at`, `created_at`.
   - Critical for defensive webhook idempotency.
4. **`FinancialObligation` (`financial_obligations`)**:
   - `id`, `debtor_user_id`, `obligation_type`, `target_type` (`programme`, `session`, `subscription`), `target_id`, `amount_due`, `amount_paid` (default 0.00), `currency`, `status` (`pending`, `partially_paid`, `paid`, `cancelled`, `waived`), `due_date`, `created_at`, `updated_at`.
   - Constraints: `ck_obligation_positive_amount`, `ck_obligation_paid_non_negative`, `ck_obligation_status`.
5. **`PaymentAllocation` (`payment_allocations`)**:
   - `id`, `payment_id`, `obligation_id`, `allocated_amount`, `currency`, `allocated_at`.
   - Constraint: `allocated_amount > 0`.
6. **`Refund` (`refunds`)**:
   - `id`, `refund_reference`, `payment_id`, `payment_allocation_id`, `amount`, `currency`, `refund_type` (`full`, `partial`), `status` (`approved`, `processing`, `completed`, `failed`, `rejected`), `reason`, `requested_by_user_id`, `approved_by_user_id`, `provider_refund_reference`.
7. **`SubscriptionPlan` (`subscription_plans`)**:
   - `id`, `plan_code` (`basic_pro`, `standard_pro`, `premium_pro`), `name`, `description`, `billing_interval` (`monthly`, `quarterly`, `annual`), `price`, `currency`, `features`, `is_active`.
8. **`ProfessionalSubscription` (`professional_subscriptions`)**:
   - `id`, `professional_profile_id`, `plan_id`, `status` (`active`, `past_due`, `cancelled`, `expired`), `current_period_start`, `current_period_end`, `cancel_at_period_end`, `cancelled_at`.
9. **`CommissionRule` (`commission_rules`)**:
   - `id`, `rule_name`, `target_type` (`session`, `programme`), `percentage_rate`, `fixed_fee`, `currency`, `effective_from`, `effective_to`, `is_active`.
10. **`ProfessionalEarning` (`professional_earnings`)**:
    - `id`, `professional_profile_id`, `source_type` (`session`, `programme`), `source_id`, `allocation_id` (unique), `commission_rule_id`, `gross_amount`, `platform_commission`, `processing_fee`, `net_earning`, `currency`, `status` (`accrued`, `available`, `paid_out`, `reversed`).
    - Constraint: `net_earning = gross_amount - platform_commission - processing_fee`.

### 8.2 Models under `database/src/psychhub_db/models/finance/__init__.py`

1. **`LedgerAccount` (`ledger_accounts`)**:
   - `id`, `account_code` (unique string, e.g. `1000`, `1100`, `2000`, `2100`, `4000`, `4100`, `5000`, `5100`), `account_name`, `account_type` (`asset`, `liability`, `equity`, `revenue`, `expense`), `normal_balance` (`debit`, `credit`), `currency`.
2. **`LedgerTransaction` (`ledger_transactions`)**:
   - `id`, `transaction_reference`, `transaction_type` (`payment_received`, `commission_earned`, `professional_payout`, `refund_issued`, `adjustment`, `reversal`), `description`, `source_document_type`, `source_document_id`, `is_posted`, `posted_at`, `voided_at`, `voided_by_transaction_id`.
3. **`LedgerEntry` (`ledger_entries`)**:
   - `id`, `transaction_id`, `account_id`, `entry_type` (`debit`, `credit`), `amount` (Numeric 12,2 > 0), `currency`, `description`, `sequence_order`.
   - Invariant: Zero-sum balance across debits and credits when `is_posted = True`.
4. **`Payout` (`payouts`)**:
   - `id`, `payout_reference`, `professional_profile_id`, `total_amount` (>= 1000.00 KES minimum payout threshold), `currency`, `payout_provider` (`mpesa_b2c`), `provider_payout_reference`, `status` (`scheduled`, `processing`, `completed`, `failed`, `cancelled`), `failure_reason`, `initiated_at`, `completed_at`.
5. **`PayoutItem` (`payout_items`)**:
   - `id`, `payout_id`, `earning_id` (unique), `amount`, `currency`.
6. **`ReconciliationRecord` (`reconciliation_records`)**:
   - `id`, `reconciliation_reference`, `reconciliation_type`, `period_start`, `period_end`, `currency`, `expected_total`, `actual_total`, `discrepancy`, `status` (`pending_review`, `balanced`, `discrepancy_found`, `resolved`), `notes`, `performed_by_user_id`.

---

## 9. Group E Implementation Architecture Recommendations

Based on this comprehensive survey, Group E implementation should be divided into the two pre-registered module boundaries:

### Module 1: `backend/app/modules/payments/` (BE-WS10)
- **Scope**: Payment initiation, Safaricom Daraja STK Push, webhook callback ingestion, idempotency protection, liability obligations, payment allocation, refunds, and fulfilment dispatch.
- **Files to implement**:
  - `schemas.py`: Request/Response schemas for payment initiation, status, Daraja STK push callback payload, refund requests, and internal obligation DTOs.
  - `repository.py`: `PaymentRepository` encapsulating queries on `Payment`, `FinancialObligation`, `PaymentAllocation`, `ProviderEvent`, and `Refund`.
  - `daraja_client.py`: Mockable Daraja API client handling OAuth token caching, STK push initiation, and signature verification.
  - `service.py`: `PaymentService` implementing:
    * `initiate_payment(db, payload, principal)`
    * `process_stk_callback(db, raw_payload, idempotency_key)`
    * `allocate_payment(db, payment_id, obligation_id, amount)`
    * `dispatch_fulfilment_events(db, allocation)`: calls Group C `/api/v1/internal/marketplace/events/payment-allocated` and Group D `PaymentIntegrationService.process_payment_fulfilled(event)`.
    * `process_refund(db, payload, principal)`
  - `router.py`: Exposes:
    * `POST /api/v1/payments/initiate`
    * `GET /api/v1/payments/{id}/status`
    * `POST /api/v1/payments/callbacks/mpesa/stk` (Sub-3000ms SLA, validates idempotency key)
    * `POST /api/v1/payments/refund`
    * `GET /api/v1/payments/obligations/{id}`

### Module 2: `backend/app/modules/finance/` (BE-WS11)
- **Scope**: Subscriptions, commissions policy engine, double-entry general ledger, professional earnings, payout batches, reconciliation.
- **Files to implement**:
  - `schemas.py`: Subscription management DTOs, commission policy schemas, ledger journal DTOs, payout batch compile/approve schemas, reconciliation DTOs.
  - `repository.py`: `FinanceRepository` encapsulating queries on `LedgerAccount`, `LedgerTransaction`, `LedgerEntry`, `ProfessionalSubscription`, `CommissionRule`, `ProfessionalEarning`, `Payout`, and `ReconciliationRecord`.
  - `ledger_service.py`: `LedgerService` enforcing:
    * Balanced double-entry posting invariant (`sum(debits) == sum(credits)`).
    * Immutability of posted entries.
    * Reversal and adjustment mechanics.
  - `subscription_service.py`: `SubscriptionService` managing plan listings, subscription creation, renewal, cancellation, and past_due grace periods.
  - `commission_service.py`: `CommissionEngine` calculating platform commissions, gateway processing fees, and net earnings with historical rate snapshots.
  - `payout_service.py`: `PayoutService` handling compilation of payout batches (>= 1,000 KES threshold) and two-person Maker-Checker approval workflow.
  - `router.py`: Exposes:
    * `GET /api/v1/finance/subscriptions/plans`
    * `POST /api/v1/finance/subscriptions/subscribe`
    * `GET /api/v1/finance/subscriptions/me`
    * `POST /api/v1/finance/subscriptions/{id}/cancel`
    * `GET /api/v1/finance/earnings/me`
    * `POST /api/v1/finance/payouts/batches/compile` (Maker)
    * `POST /api/v1/finance/payouts/batches/{id}/approve` (Checker)
    * `GET /api/v1/finance/ledger/accounts`
    * `GET /api/v1/finance/ledger/transactions`
    * `POST /api/v1/finance/reconciliation/run`

---

## 10. Conclusion & Handoff Readiness

The PsychHub backend architecture is exceptionally well-engineered, with robust foundations in Group A and mature integration interfaces already implemented in Groups B, C, and D. Group E has a clear, unambiguous blueprint to complete the financial engine of PsychHub with zero architectural gaps.
