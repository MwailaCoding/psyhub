# PsychHub Existing Backend Capability Audit

**Task:** PH-IMPL-003  
**Audit Date:** 2026-12-04  
**Scope:** Read-only inspection of `backend/`, `database/`, `app/`, `tests/`, and `docs/` (zero backend code modifications).

---

## 1. Executive Summary

The PsychHub backend is a **FastAPI Modular Monolith** (Python >=3.12, SQLAlchemy 2.0, PostgreSQL 18.6 via `psycopg` v3, Pydantic v2, Argon2id) backed by an 11-domain, **87-table** relational schema package (`database/src/psychhub_db`, 6 linear Alembic migrations) and exposing **302 HTTP route operations** (`241` visible in live `/api/v1/openapi.json` + `61` hidden aliases/probes).

While the domain models, schema constraints, and test suites are extensive, **runtime integration with a real frontend currently faces four structural blockers** that are masked by the unit/E2E test harness:

1. **Missing `db.commit()` in 5 of 9 active API modules:** `identity`, `professionals`, `engagements`, `communication`, and `administration` call `db.flush()` only while depending on `get_db()` (`backend/app/core/database/dependencies.py:28-43`), which closes the `SessionLocal()` session without committing (rolling back uncommitted transactions on response completion). Tests pass only because `conftest.py` overrides `get_db` with an open savepoint `db_session`.
2. **Mocked / Unwired External Integrations:**
   - **Cloudflare R2 (`backend/app/api/dependencies/storage.py:5`):** Instantiates `CloudflareR2StorageProvider()` with hardcoded mock credentials (`mock_r2_account`, `mock_r2_key`, `mock_r2_secret`) and stubbed `verify_object_exists() -> True`. A real `boto3` R2 client exists in root `app/core/storage/r2.py`, but is not wired into FastAPI.
   - **Email (Brevo) & SMS (Africa's Talking):** Config models exist (`backend/app/core/config.py:327-350`), but zero client/SDK/HTTP delivery code exists anywhere in the codebase. Registration verification and password reset tokens are never emailed.
   - **Jitsi Live Telehealth (`backend/app/modules/engagements/live_sessions.py:60-65`):** Mints HS256 JWTs locally using hardcoded dev constants (`meet.psychhub.co.ke`, `psychhub-dev-telehealth-jwt-secret-key-32chars`) with no environment configuration or live Jitsi server verification.
   - **M-Pesa Daraja:** STK Push (`backend/app/modules/payments/client.py:84-162`) has real `httpx` HTTP calls (with dev/test mock fallback), **but** payment status polling never calls Daraja STK Query, B2C payouts do not exist (payouts are manual/ledger-only), refunds do not call Daraja reversal, and card gateways are unimplemented.
3. **No Background Worker / Scheduler Process:** `backend/app/core/lifespan.py` launches zero background tasks or cron jobs. `outbox_events` rows are never consumed automatically, `SubscriptionService.expire_elapsed_subscriptions()` runs only lazily on API reads, and `ProfessionalAuthorization` has no expiration sweeper.
4. **In-Memory Non-Persistent Domain State:** Practitioner availability rules (`bookings/service.py:59`), booking idempotency keys (`bookings/service.py:56`), and engagement extensions—collaborative objectives, non-EHR session summaries, follow-up activities, and shared resources (`engagements/repository.py:428-628`)—are stored in process-local Python dictionaries instead of PostgreSQL.

---

## 2. Backend Framework & Architecture

### 2.1 Application Entrypoints & Lifecycle
- **ASGI Factory & Entrypoint:** `backend/app/factory.py` (`create_app`) and `backend/app/main.py` (`app = create_app()`, `run()` via Uvicorn on `0.0.0.0:8000`).
- **Lifespan (`backend/app/core/lifespan.py:28-126`):**
  - Resolves `ValidatedAppSettings`, configures JSON/console logging, initializes SQLAlchemy engine, runs `verify_database_connection()`, and registers pool listeners.
  - **Local Fallback Hazard:** In `development` / `testing`, if PostgreSQL connection fails on startup, `lifespan.py:83-88` silently falls back to `sqlite:///:memory:` (which lacks PostgreSQL GiST constraints, RLS, triggers, and `UUID` arrays). In `staging` / `production`, DB failure aborts startup (`fail_on_db_error=True`).
  - Shutdown sets `app.state.is_ready = False` (`/health/ready` returns `503`), sleeps `shutdown_drain_seconds` (`0.1s` default), and disposes the engine pool.
- **OpenAPI & Docs (`backend/app/factory.py:57-62`, `backend/app/core/openapi.py`):**
  - Non-production serves Swagger UI at `/api/docs`, ReDoc at `/api/redoc`, and schema at `/api/v1/openapi.json` (disabled in `staging`/`production`).
  - Defines `BearerAuth` (opaque token) and `CookieAuth` (`psychhub_session`) security schemes.
  - **Static Spec Drift:** `docs/specifications/openapi.json` has **239** operations; live `app.openapi()` has **241** operations (`POST /api/v1/finance/subscriptions/checkout` and `POST /api/v1/finance/subscriptions/cancel` are missing from the static file).

### 2.2 Middleware Pipeline & Error Envelopes
Registered in `backend/app/factory.py:72-87` (Starlette executes last-added middleware outermost):
1. `CorrelationIdMiddleware` (`backend/app/api/middleware/correlation.py`) — outermost; binds/propagates `X-Correlation-ID` and `X-Request-ID`.
2. `GlobalExceptionHandlerMiddleware` (`backend/app/api/middleware/error_handler.py:23-49`) — catches unhandled exceptions as `500 INTERNAL_SERVER_ERROR` (`ErrorResponse`).
3. `SecurityHeadersMiddleware` (`backend/app/api/middleware/security.py`) — injects `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `HSTS`, `CSP`, `Referrer-Policy`, `Permissions-Policy`.
4. `CORSMiddleware` (`backend/app/core/security.py:54-78`) — `allow_credentials=True`, origins from `CORS_ORIGINS` (default `["http://localhost:3000"]`).

**Error Envelope Inconsistency (`backend/app/api/middleware/error_handler.py:51-108`):**
- `PsychHubAPIException` / `DomainException` returns `{"code": ..., "error_code": ..., "message": ..., ...details_dict}` (no `meta`).
- `RequestValidationError` (`422`) and string `StarletteHTTPException` return `ErrorResponse` (`{"meta": {...}, "error_code": ..., "message": ..., "details": [...]}` — no top-level `code`).
- Dict-detail `HTTPException` (used by `api/dependencies/auth.py:153-195`) returns `{"code": ..., "message": ...}` directly (no `error_code`, no `meta`).

**Success Envelope Inconsistency:**
- `engagements`, `bookings`, `payments`, `finance`, `communication`, and `administration` use `StandardResponse[T]` / `PaginatedResponse[T]` / `ActionResponse` (`meta` + `data` / `items` + `pagination`).
- `identity` and `professionals` return **raw DTOs or raw lists** (except `GET /api/v1/public/professionals`, which uses `PaginatedResponse`).
- `marketplace` returns **raw DTOs or raw lists** (except `GET /api/v1/programmes`, which uses `PaginatedResponse`).
- `POST /api/v1/payments/mpesa/callback` returns a raw Daraja dict (`{"ResultCode": 0, "ResultDesc": "Success", "data": ...}`).

### 2.3 Split-Brain `app/` vs `backend/app/` Package Structure
Root `app/` is **not dead legacy code**—`backend/app/` actively depends on it when `PYTHONPATH` includes repo root:
- `backend/app/core/events/__init__.py:3` re-exports `FallbackTransactionalOutboxService` from `app.core.events.outbox`.
- `backend/app/core/database/rls.py:37` attempts `from app.core.security.context import get_security_context`.
- `backend/app/shared/audit/service.py:11` imports `from app.core.exceptions import SensitiveAccessDeniedError` (broken: `app/core/exceptions.py` does not exist).
- `backend/app/modules/learning/router.py` (6 lines) is an empty, unmounted stub; all learning progress routes live in `backend/app/modules/marketplace/router.py`.
- `backend/app/api/v1/api_router.py:47-92` mounts `marketplace`, `payments`, `finance`, `administration`, `safeguarding`, and `communication` inside `try ... except Exception: pass`, silently swallowing import failures on startup.

---

## 3. Authentication, Session Management & Authorization

### 3.1 Authentication & Sessions (`backend/app/modules/identity/*`, `backend/app/api/dependencies/auth.py`)
- **Password Hashing:** Argon2id (`time_cost=3, memory_cost=65536, parallelism=4, hash_len=32, salt_len=16`, `backend/app/core/security.py:24-30`). Password policy requires 12–128 chars with upper, lower, digit, and special character.
- **Age Gate (`POST /api/v1/auth/register`):** Mandatory `date_of_birth` (`1900-01-01` to today). Under-13 is rejected (`422 INELIGIBLE_AGE`); `13–17` is tagged `"13-17"`; `18+` is `"18+"`. `account_intent` (`client` | `professional`) is only logged in `security_events` and does **not** create a `ProfessionalProfile`.
- **Sessions:** Opaque 32-byte `secrets.token_urlsafe(32)` hashed with SHA-256 into `auth_sessions` (`backend/app/api/dependencies/auth.py:159-212`). Supports `psychhub_session` cookie (checked first) or `Authorization: Bearer <token>`.
  - **Dual Expiry:** 24-hour sliding idle timeout capped by a 7-day absolute lifetime from `created_at`.
  - **Brute-Force Lockout:** 5 failed logins lock the account for 15 minutes (`423 ACCOUNT_LOCKED` with `Retry-After`).
- **Auth & Security Defects:**
  - `POST /api/v1/auth/refresh` (documented in `docs/qa/15_g6_frontend_readiness_checklist.md`) **does not exist**.
  - `POST /api/v1/auth/register` exposes `verification_token_debug` unconditionally in JSON responses (`identity/router.py:65`), even in production.
  - `POST /api/v1/auth/forgot-password` discards the generated reset token (`identity/router.py:230-235`) and sends no email.
  - **Cross-Purpose Token Vulnerability:** `email_verifications` lacks a `purpose`/`token_type` column, so registration tokens can reset passwords and reset tokens can verify emails.
  - **Unverified Logins Allowed:** `pending_verification` users can log in and access `get_current_principal` endpoints (including `/professionals/applications` and `/payments/obligations/{id}`).
  - **Hardcoded Cookie Flags:** `identity/router.py:121-129` hardcodes `secure=True`, ignoring `settings.security.session_cookie_secure` (breaks cookies over plain HTTP local dev).
  - **Rate Limiting Unimplemented:** `rate_limit_login_per_minute` (`config.py:184`) has zero middleware/limiter enforcement.
  - **Missing User Self-Service:** No resend-verification, change-password, `PATCH /users/me` profile update, client avatar, phone verification, active session list/revoke-one, MFA, or OAuth.

### 3.2 Authorization, RBAC & RLS
- **Two Auth Dependency Modules:**
  - `backend/app/api/dependencies/auth.py` (DB-backed session lookup) is used by **all** active routes across all 12 router files.
  - `backend/app/core/auth/dependencies.py:89-120` contains an unguarded `X-Test-User-Id` header bypass. **Confirmed unused by any router** (only the `AuthenticatedPrincipal` type symbol is imported in `finance` and `payments`), though leaving it in `backend/app/core/auth/` poses a future regression risk.
- **RBAC Drift:** `ROLE_PERMISSIONS_MAP` (`api/dependencies/auth.py:25-126`) defines 12 role keys, `core/auth/permissions.py` defines 11 `SystemRole` enums, `run_seeds.py` seeds 10 `roles` rows (omitting `platform_admin` and `safeguarding_lead`), and route guards reference unseeded/unmapped slugs (`finance_manager`, `admin`, `operations_director`, `communications_specialist`, `complaints_officer`, `content_moderator`). Additionally, `require_roles` grants `super_admin` a global bypass, whereas `require_admin_roles` (`administration/router.py:104-121`) forbids `super_admin`.
- **PostgreSQL RLS (`database/src/psychhub_db/security/apply_rls.py` & `roles.sql`):**
  - `get_current_principal` sets transaction-local GUCs (`app.current_user_id`, `app.current_role`, `app.current_tenant_id`) via `set_config(..., is_local=true)`, and pool `on_checkin` executes `RESET ALL`.
  - **CRITICAL RLS Policy Bug:** `apply_rls.py:40-128` defines all 5 RLS policies (`safeguarding_cases`, `safeguarding_evidence`, `intake_responses`, `consent_records`, `credential_documents`) as `AS RESTRICTIVE` **with zero `AS PERMISSIVE` policies**. In PostgreSQL, enforcing RLS with only `RESTRICTIVE` policies denies **all rows to all roles** under `db_app`. Moreover, `apply_rls.py` authorizes `super_admin` and omits `safeguarding_lead` (opposite of Group F runtime rules), and `roles.sql:155-167` revokes non-existent table names (`safeguarding_case_assignments`, `safeguarding_evidence_references`, `password_resets`) from `db_reporting`.

---

## 4. Domain-by-Domain Implementation Summary

### 4.1 Professionals & Compliance (`backend/app/modules/professionals/*`)
- **Supported:** Application draft/submit/withdraw (`POST /professionals/applications*`), credential registration & upload URL intent, compliance claim/approve/reject/request-changes/document-view (with mandatory `X-Access-Reason >= 10` chars + `SensitiveAccessEvent`), authorization suspend/revoke (plus reinstate in `administration/router.py`), 3-factor eligibility gate (`eligibility.py`: active `User` + valid non-expired `ProfessionalAuthorization` + active in-window `ProfessionalSubscription`), profile CRUD, publish/unpublish, services CRUD (including `KES 0.00` pro-bono), and public directory search/detail.
- **Gaps:**
  - `GET /professionals/categories` does not exist (categories are seeded in DB only).
  - `GET /compliance/applications` review queue listing does not exist.
  - `GET /public/professionals` ignores `category` and `currency` query params and hardcodes `category_name="Mental Health Specialist"`.
  - No `slug` or `avatar_url` column exists on `professional_profiles` (avatar presigned URL cannot be saved to profile; vanity lookup falls back to `ILIKE` on `professional_title`).
  - `GET /professionals/me/dashboard` hardcodes `total_bookings_completed=0` and `estimated_net_earnings=0.00`.
  - `CredentialUploadUrlRequest` lacks `sha256_checksum`, causing `service.py:185` to sign `"0"*64` into SigV4 URLs.
  - `approve`/`reject`/`request-info` do not validate prior `application.status`, and `request-info` / `document-view` lack self-review checks.

### 4.2 Engagements, Intake, Consents & Live Sessions (`backend/app/modules/engagements/*`)
- **Supported:** 5-state relationship machine (`pending` -> `active` -> `paused` -> `closed` -> `reopened` -> `active`), APP-01 trigger guard (`confirmed_session_attended` wired in `BookingService.record_attendance`; `direct_api_create` returns `403 RELATIONSHIP_CREATION_BLOCKED_APP01`), dynamic intake forms/submissions/autosave/finalization lock, versioned consent types/grants/verification/withdrawal, and Jitsi join-token minting (`POST /sessions/{id}/join-token`).
- **Gaps & Policy Blocks:**
  - Collaborative objectives, non-EHR session summaries, follow-up activities, and shared resources are **in-memory only** (`EngagementExtensionRepository` Python dicts).
  - `PATCH /engagements/relationships/{id}` is a no-op; `resume_relationship` has no route; `accept_relationship` allows clients to self-accept.
  - `POST /intake/submissions/{id}/review` has **no role or participant check** and does not trigger APP-01 `clinical_intake_completed`. `GET /intake/submissions/{id}` validates `access_reason` but never calls `record_sensitive_access()`.
  - No endpoint to list a user's intake submissions (`GET /intake/submissions`) or consent records (`GET /consents/records`).
  - **Session Recording & Jibri:** Unconditionally fail-closed (`403 RECORDING_PROHIBITED`) across all 7 recording endpoints, `CloudflareR2StorageProvider`, and DB trigger `trg_check_recording_consent`.
  - **Consultation Chat:** Not implemented anywhere.

### 4.3 Bookings & Availability (`backend/app/modules/bookings/*`)
- **Supported:** Availability rules & slot calculation (public slots + service listing), 15-min slot holds backed by PostgreSQL GiST exclusion constraint `ex_slot_reservations_no_overlap` (`23P01` -> `409 SLOT_ALREADY_RESERVED`), direct reserve & request-only bookings, `GET /bookings` list & detail, 3-way negotiation (`accept`/`reject`/`counter-propose`/`counter/accept`/`counter/decline`), payment-gated confirmation (`402` if unpaid), 24h-cutoff atomic rescheduling, cancellation with `full_refund`/`no_refund` eligibility calculation, attendance recording, and M-Pesa callback fulfilment (`PaymentIntegrationService` with late-payment Case A re-acquire / Case B conflict refund).
- **Gaps & Bugs:**
  - `_AVAILABILITY_RULES_STORE` and `_IDEMPOTENCY_STORE` are **in-memory dicts**; `X-Idempotency-Key` is only enforced on `/reserve` and `/request` (ignored on the other 10 endpoints declaring it).
  - `BookingRepository.lazy_expire_reservations()` is **never called**—expired `'reserved'` holds remain in the partial GiST index and block new bookings indefinitely without a sweeper.
  - Slot generator (`bookings/service.py:215-218`) double-matches weekdays `0..4`, emitting duplicate slots, and `custom_hours` overrides are unimplemented.
  - Booking does not auto-create a `FinancialObligation`; frontend must call `POST /payments/obligations` then `POST /payments/initiate`.

### 4.4 Marketplace & Learning (`backend/app/modules/marketplace/*`, `learning/*`)
- **Supported:** Full PostgreSQL-persisted authoring (`author_router`: programmes, modules, two-phase reordering, lessons, resource presigned URLs, publish/unpublish/archive, price/publication history, progress reconciliation), public catalogue & preview lessons (`public_programmes_router`), free enrolment (`POST /programmes/{slug}/enroll`), paid checkout (`POST /programmes/{slug}/checkout` creating `pending_payment` enrolment + `FinancialObligation`), learner dashboard/syllabus/heartbeat/completion (`learner_router`), and internal payment/moderation event handlers.
- **Gaps:** `learning/router.py` is an empty unmounted stub; `CheckoutInitRequest.idempotency_key` & `return_url` are unused; quizzes/assessments/certificates are explicitly prohibited; **programme reviews/ratings** and **community forums** do not exist in DB or API.

### 4.5 Payments & Finance (`backend/app/modules/payments/*`, `finance/*`)
- **Supported:** Obligation creation/lookup, Daraja STK Push initiation (real `httpx` OAuth + STK Push in staging/prod; mock in dev/test), constant-time `?secret=` webhook callback (`POST /payments/mpesa/callback`) with `ProviderEvent` SHA-256 idempotency, acyclic `FOR UPDATE` locking, double-entry GL (`is_posted` + DB balance/immutability triggers), `therapist_annual_kes` (`KES 2,000/yr`) subscription checkout/activate/cancel/me, commission calculation (`10%`), earnings listing, maker-checker payout batch create/approve/confirm/fail, COA/transaction listing, and internal GL reconciliation.
- **Gaps:** No `GET /payments`, `GET /payments/obligations`, `GET /payments/refunds`, `GET /finance/payouts`, or `GET /finance/subscriptions/events` endpoints; no active Daraja STK Query fallback; no Daraja B2C payout execution (manual confirm/fail only); no Daraja refund reversal; no card gateway; no therapist self-service payout request or earnings KPI summary; `POST /payments/initiate` lacks idempotency key and silently falls back to M-Pesa on unknown `provider_code`.

### 4.6 Communication & Notifications (`backend/app/modules/communication/*`)
- **Supported:** In-app notification inbox (`GET /notifications`, `unread-count`, `mark-read`, `mark-all-read`) and staff notification templates (21-event catalogue, Jinja2 `SandboxedEnvironment` + SSTI blocklist, preview, seed-catalogue).
- **Gaps:** Missing `db.commit()`; no Brevo or Africa's Talking client; no WebSockets/SSE; `PUT /preferences` is a no-op stub (no DB table, no `GET /preferences`); `ingest_outbox_events` has 3 fatal bugs (`dict` vs attribute access, `error_message` kwarg mismatch, event-name mismatch); `is_read` filter omitted from pagination `total`.

### 4.7 Administration, Support, Moderation, Privacy & Safeguarding (`backend/app/modules/administration/*`)
- **Supported:** Staff directory/create/detail/status/roles/unlock, platform settings (secret masking), announcements, administrative actions log, moderation cases & programme/practitioner suspension/reinstatement, support tickets + internal-note isolation + blind escalation to safeguarding, formal complaints + reviews + practice suspension referral, privacy notices + acknowledgements, DSR lifecycle + erasure execution, retention/legal holds, forward hash-chained audit events + verification, and air-gapped safeguarding (`/api/v1/safeguarding/*` blocking `platform_admin` and `super_admin`).
- **Gaps:** Missing `db.commit()` across all 125 routes; **no general `GET /administration/users` client/pro directory**; **no admin dashboard/KPI endpoints**; `GET /administration/announcements/active` is unauthenticated even for `?cohort=staff`; `POST /complaints` allows spoofing `complainant_user_id`; `execute_account_erasure` updates `UserProfile.phone_number` (wrong model—column is on `User`), leaving `User.phone_number` un-scrubbed; `GET /safeguarding/cases/{case_id}` skips sensitive access logging if `access_reason` is omitted.

---

## 5. Database Schema & Migrations (`database/`)

- **Package:** `psychhub-db` v`0.1.0` (`database/pyproject.toml`), Alembic (`database/alembic/env.py`), **87 SQLAlchemy models** across 11 domain packages:
  - `identity` (8), `professionals` (9), `marketplace` (8), `learning` (3), `engagements` (8), `bookings` (7), `payments` (11), `finance` (6), `administration` (18), `audit` (8), `events` (1).
- **6 Linear Migrations (`database/alembic/versions/`):**
  1. `031e6e8c762e` (`initial_schema`): 85 tables, `btree_gist`, `pgcrypto`, `ex_slot_reservations_no_overlap`, initial ledger/recording triggers.
  2. `e1a06b1e7c00` (`add_outbox_events_table`): `outbox_events` (#86).
  3. `f2c06b2e8d00` (`remove_payout_minimum_floor`): removes `>= 1000.00` payout floor; requires `> 0.00`.
  4. `a1d08e4f9a01` (`wave2_batch_a_commercial_foundation`): `'pending'` subscription status + `payment_allocation_id`.
  5. `b2e19f5a0b02` (`wave2_commercial_lifecycle_and_integrity`): `subscription_events` (#87), payment/subscription partial unique indexes, maker-checker payout constraints, per-currency ledger balance & posted-immutability triggers.
  6. `c3f20a6b1c03` (`harden_ledger_immutability_trigger`, **HEAD**): blocks PK mutation on posted `ledger_transactions`.
- **Seeds (`database/src/psychhub_db/seeds/run_seeds.py`):** Seeds 10 `roles`, 5 `professional_categories`, 3 `payment_providers`, 4 `subscription_plans` (only `therapist_annual_kes` active), 3 `commission_rules` (2 active at 10%), 5 `consent_types`, 4 `notification_templates`, and 8 `ledger_accounts`. Does **not** seed `intake_forms`, `consent_versions`, `privacy_notice_versions`, `platform_settings`, or test user accounts.

---

## 6. Existing Test Suites & Observed Execution Results

All three pytest suites were executed read-only on 2026-12-04 using `database\venv\Scripts\pytest.exe`:

| Suite | Command | Result | Duration | Notes |
|---|---|---|---:|---|
| **Backend (`backend/tests`)** | `pytest backend/tests -q --tb=no` | **812 passed, 120 failed** (932 total) | 343.85s | **100% pass** across all `e2e/`, `wave2_e2e/`, `integration/`, `contracts/`, and `marketplace/` suites. Failures are confined to 9 legacy `tests/unit/` files. |
| **Database (`database/tests`)** | `pytest database/tests -q --tb=no` | **114 passed, 0 failed** | 9.42s | Tests schema, Alembic, GiST concurrency, ledger triggers, and RLS simulation. |
| **Root Core (`tests/`)** | `pytest tests -q --tb=no` | **30 passed, 1 skipped** | 3.37s | Tests root `app/core/*` (`outbox`, `r2` [1 skipped], `security`, `worker`). |

**Breakdown of the 120 `backend/tests/unit/` Failures (Directly Observed):**
- **106 failures** (`test_f01_admin_rbac.py`: 33, `test_f03_support_safeguarding.py`: 24, `test_f01_adversarial_challenge.py`: 14, `test_adversarial_security_g01_g06.py`: 9, `test_f05_f06_audit_privacy_retention.py`: 9, `test_f04_communication.py`: 8, `test_b03_applications_and_credentials.py`: 4, `test_b03_applications_and_evidence.py`: 3, `test_b04_verification_and_authorization.py`: 2): Legacy tests call `IdentityService.register_user(...)` directly without `date_of_birth`, raising `422 MISSING_DATE_OF_BIRTH` after the 2026-11-24 DOB mandate.
- **14 failures** (`test_adversarial_security_g01_g06.py::test_missing_defect_routes_return_404_honestly`): Stale Batch 1 assertions expecting `404` on Group D live-session and Group F routes that were implemented in Batch 2.

---

## 7. Environment Configuration Summary

Observed in `.env.example`, `backend/.env.example`, `database/.env.example`, and `backend/app/core/config.py`:
- **Fail-Closed `ValidatedAppSettings` (`staging` / `production`):** Prohibits `APP_DEBUG=true`, `SESSION_COOKIE_SECURE=false`, blacklisted/short (<32 char) `APP_SECRET_KEY`, wildcard or `localhost`/`127.0.0.1` `CORS_ORIGINS`, local/SQLite `DATABASE_URL`, empty `REDIS_URL`, `STORAGE_PROVIDER` in `("local", "memory")` (production), weak `R2_SECRET_ACCESS_KEY`, and `MPESA_ENVIRONMENT != "production"` (production).
- **Config-to-Code Gaps:** `RATE_LIMIT_LOGIN_PER_MINUTE`, `STORAGE_*` / `R2_*` (ignored by `api/dependencies/storage.py`), `REDIS_URL` / `WORKER_*` (no worker process), `EMAIL_*` / `BREVO_*`, `SMS_*` / `AFRICASTALKING_*`, and `SENTRY_DSN` are parsed into `AppSettings` without active runtime wiring. Jitsi configuration has no settings slice at all.

---

## 8. Recommendation for Connecting the New Frontend Repository

**Verdict: Connect via a phased, contract-first integration—do NOT point a live frontend directly at an unmodified backend Uvicorn process yet.**

1. **Pre-Integration Backend Stabilization Gate (Must Fix Before Live E2E):**
   - **Transaction Persistence:** Switch mutating routes in `identity`, `professionals`, `engagements`, `communication`, and `administration` from passive `get_db` to `get_authenticated_rls_db` / explicit `db.commit()` (and resolve the `AS RESTRICTIVE`-without-`PERMISSIVE` policy bug in `apply_rls.py` before enforcing DB RLS).
   - **Storage & Comms Wiring:** Wire `backend/app/api/dependencies/storage.py` to `settings.storage` (using real `boto3` R2 or a real local-disk dev adapter), fix `CredentialUploadUrlRequest` SHA-256 signing, and wire email/SMS delivery (at minimum console/outbox dev delivery for verification & password-reset tokens, and remove `verification_token_debug` outside `development`/`testing`).
   - **Persist In-Memory Stores & Add Sweeper:** Move `bookings` availability rules/idempotency and `engagements` objectives/summaries/activities/resources to PostgreSQL; call `lazy_expire_reservations()` or run an ARQ worker for GiST holds, outbox ingestion, and subscription/authorization expiry.
2. **Frontend Repository Integration Strategy:**
   - **Generate API Client from Live `/api/v1/openapi.json` (not stale `docs/specifications/openapi.json`):** Only live `app.openapi()` includes `/api/v1/finance/subscriptions/checkout` and `/cancel` (241 routes). Normalize the 3 backend error shapes and dual response styles (raw DTOs vs `StandardResponse[T]`) inside a single typed API client adapter.
   - **Session Auth Strategy:** Until `SESSION_COOKIE_SECURE` respects `AppSettings` and `/auth/refresh` is added (or formally dropped in favor of sliding 24h/7d session cookies), standardize the frontend on **HttpOnly cookie auth (`credentials: "include"`) over HTTPS/same-site proxy** (e.g., Next.js BFF rewrite `/api/*` -> backend) rather than storing `session_token` in `localStorage`.
   - **Scope Alignment:** Gate or defer unimplemented UI flows documented in `docs/references/REFERENCE_GAPS.md` (reviews, forums, certificates, session recording, in-app therapist chat, card checkout, automated M-Pesa B2C payouts, admin user directory & analytics KPIs) behind feature flags until backend endpoints exist.

**Status:** Deliverables ready for **Lead Architect Review**.
