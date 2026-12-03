# PsychHub Frontend–Backend Integration Risks & Mitigation Plan

**Task:** PH-IMPL-003  
**Audit Date:** 2026-12-04  
**Scope:** Architectural, security, persistence, contract, and operational risks discovered during the PsychHub backend audit that affect connecting a new frontend repository.

---

## Risk Severity Summary

| Severity | Count | Key Themes |
|---|---:|---|
| **P0 — Critical / Launch Blockers** | 7 | Missing `db.commit()` across 5 modules, mocked R2 storage + SHA-256 mismatch, missing email/SMS dispatch + token bugs, PostgreSQL `AS RESTRICTIVE` RLS policy lock-out, unpersisted in-memory domain stores, missing worker/cron process, unimplemented admin users/KPI endpoints |
| **P1 — High / Integration Traps** | 8 | Auth/cookie & missing `/auth/refresh` contract drift, inconsistent error/success envelopes, stale `docs/specifications/openapi.json`, RBAC role-slug drift, GiST stale hold blocking, Jitsi hardcoded secret & unguarded status, Daraja polling/B2C/refund gaps, `APP-01`/`intake` authorization gaps |
| **P2 — Medium / Functional & UX Gaps** | 6 | Hardcoded practitioner dashboard metrics, directory filter & vanity slug bugs, `X-Idempotency-Key` ignored on 10/12 booking endpoints, notification preferences no-op & pagination total bugs, DSR erasure missing `User.phone_number`, legacy test suite regressions |

---

## P0 — Critical Blockers (Must Resolve Before Live Frontend E2E)

### RISK-01: Five Core Domain Modules Never Commit Database Transactions Under Real HTTP Requests
- **Evidence:** `backend/app/core/database/dependencies.py:28-43` (`get_db`) yields `SessionLocal()` (`autoflush=False`) and calls `session.close()` in `finally:` without `commit()`. Static scan shows `commit()=0` in `identity` (`flush=11`), `professionals` (`flush=20`), `engagements` (`flush=16`), `communication` (`flush=12`), and `administration` (`flush=44`). None use `get_authenticated_rls_db`.
- **Frontend Impact:** Registering a user, logging in, submitting a professional application, completing intake/consent, opening a support ticket, or creating a safeguarding case returns HTTP `200`/`201` while **silently rolling back all rows** as soon as the HTTP response finishes.
- **Mitigation:** Switch those routers to `get_authenticated_rls_db` / `get_rls_db` (for public writes like `/auth/register`) or add explicit `db.commit()` boundaries matching `bookings`, `payments`, `finance`, and `marketplace`.

### RISK-02: Cloudflare R2 Object Storage Is Mocked & Credential Presigned URLs Sign Invalid Checksums
- **Evidence:** `backend/app/api/dependencies/storage.py:5` instantiates `CloudflareR2StorageProvider()` (`backend/app/core/storage/provider.py:170-349`) with hardcoded defaults (`account_id="mock_r2_account"`, `access_key_id="mock_r2_key"`, `secret_access_key="mock_r2_secret"`), ignoring `settings.storage`. `verify_object_exists()` returns `True` unconditionally. Additionally, `CredentialUploadUrlRequest` (`professionals/schemas.py:31-35`) lacks `sha256_checksum`, so `professionals/service.py:185` signs `x-amz-checksum-sha256: 0000...0000`, and `professionals/service.py:234` instantiates a separate mock provider for avatars (with no DB `avatar_url` column to persist the uploaded asset). Meanwhile, a real `boto3` implementation sits unused in root `app/core/storage/r2.py`.
- **Frontend Impact:** Direct browser `PUT` uploads to presigned R2 URLs fail in real environments (mock hostname + `0000...0000` checksum mismatch), and practitioner avatars cannot be saved.
- **Mitigation:** Wire `get_storage_provider()` to `settings.storage` + root `app/core/storage/r2.py` (plus a real local-disk dev adapter when `STORAGE_PROVIDER=local`), pass client `sha256_checksum` on upload intent, and add `avatar_url` + confirm endpoint for profiles.

### RISK-03: Zero Email/SMS Delivery (Registration Verification & Password Reset Are Non-Functional) + Security Token Leaks
- **Evidence:**
  - `EmailConfig` (`brevo_*`) and `SmsConfig` (`africastalking_*`) in `backend/app/core/config.py:327-350` have zero client/HTTP implementations in `backend/app`.
  - `IdentityService.register_user` and `IdentityService.forgot_password` never invoke `communication_service` or `outbox_events`.
  - `POST /api/v1/auth/register` (`identity/router.py:65`) returns `verification_token_debug` unconditionally (even in `production`), while `POST /api/v1/auth/forgot-password` (`identity/router.py:230-235`) discards the reset token entirely.
  - `email_verifications` (`database/src/psychhub_db/models/identity/__init__.py:124-135`) has no `purpose`/`token_type` column, allowing a 24h email verification token to reset a password and a 15m reset token to verify an email.
- **Frontend Impact:** Users cannot complete email verification (without reading the debug field) or password recovery at all, and there is no resend-verification flow.
- **Mitigation:** Add a `purpose` column to `email_verifications`, remove `verification_token_debug` outside `development`/`testing`, wire Brevo/Africa's Talking (or dev console adapter), and add `POST /api/v1/auth/resend-verification`.

### RISK-04: PostgreSQL RLS Policies Use `AS RESTRICTIVE` Without Any `AS PERMISSIVE` Policy
- **Evidence:** `database/src/psychhub_db/security/apply_rls.py:40-128` applies `AS RESTRICTIVE` policies on `safeguarding_cases`, `safeguarding_evidence`, `intake_responses`, `consent_records`, and `credential_documents` with zero `AS PERMISSIVE` policies. It also authorizes `super_admin` and omits `safeguarding_lead` (contradicting `safeguarding_router.py`), and `database/src/psychhub_db/security/roles.sql:155-167` revokes non-existent table names (`safeguarding_case_assignments`, `safeguarding_evidence_references`, `password_resets`) from `db_reporting`.
- **Frontend Impact:** Deploying against PostgreSQL as `db_app` with `apply_rls.py` enabled will cause PostgreSQL to return **0 rows / deny inserts** on all 5 RLS-protected tables for every user.
- **Mitigation:** Convert the 5 policies to `AS PERMISSIVE`, align role predicates with Group F (`safeguarding_lead`, `safeguarding_officer`), and fix table names in `roles.sql`.

### RISK-05: In-Memory Domain Stores Cause Silent Data Loss Across Restarts and Multi-Worker Deployments
- **Evidence:**
  - `EngagementExtensionRepository` (`backend/app/modules/engagements/repository.py:428-628`) stores collaborative objectives, non-EHR session summaries, follow-up activities, and shared resources in process-local Python dicts.
  - `bookings/service.py:56-59` stores `_AVAILABILITY_RULES_STORE` (weekly hours, overrides, buffer, notice) and `_IDEMPOTENCY_STORE` in module-level dicts.
- **Frontend Impact:** Therapist schedules, blackout dates, session summaries, objectives, activities, and shared resources vanish on server restart or diverge across Uvicorn workers.
- **Mitigation:** Persist availability rules/overrides, idempotency keys, and engagement extensions in PostgreSQL tables.

### RISK-06: No Background Worker / Cron Scheduler Process
- **Evidence:** `backend/app/core/lifespan.py` starts zero workers/schedulers; root `app/core/worker/tasks.py` only has 2 no-op tasks; `communication/tasks.py` is unreferenced and stubbed; `communication/service.py:818-870` (`ingest_outbox_events`) has 3 runtime bugs (attribute access on dicts, wrong `mark_failed` kwarg `error_message`, mismatched event names/payload keys).
- **Frontend Impact:**
  - Expired 15-minute `SlotReservation` holds (`status='reserved'`) are never cleared (`lazy_expire_reservations()` is never called), permanently blocking time slots in PostgreSQL's `ex_slot_reservations_no_overlap` GiST index.
  - Lapsed subscriptions and `ProfessionalAuthorization` records are not proactively expired/notified.
  - `outbox_events` (`payment.fulfilled`, `payment.refunded`, `payout.processing`, `payout.settled`) accumulate unprocessed.
- **Mitigation:** Stand up an ARQ worker using `WorkerConfig.redis_url`, fix `ingest_outbox_events`, invoke `lazy_expire_reservations()` on slot/reserve paths, and schedule periodic sweepers.

### RISK-07: Missing Admin Users Directory, Admin KPI Dashboard, and Frontend-Expected User Self-Service Endpoints
- **Evidence:**
  - **Admin Portal gaps:** No `GET /api/v1/administration/users` (only `/staff`), no admin KPI/analytics endpoints, no `GET /api/v1/compliance/applications` review queue, no `GET /api/v1/finance/payouts`, no `GET /api/v1/payments*` list endpoints, no `GET /api/v1/professionals/categories`.
  - **Client/Pro Portal gaps:** No `POST /api/v1/auth/refresh`, no `POST /api/v1/auth/change-password`, no `PATCH /api/v1/users/me`, no client avatar, no `GET /api/v1/intake/submissions` or `GET /api/v1/consents/records` list, no consultation chat, no reviews/forums/certificates (latter out of Phase 1 scope).
- **Frontend Impact:** Admin screens (`ADM-01`, `ADM-U01`, `ADM-P01`, `ADM-F02`/`F04`) and Client/Pro profile/categories flows (`PUB-04`, `TH-02`, `CLI-S16`) cannot be fully wired without adding these read/self-service endpoints or scoping them out.

---

## P1 — High-Severity Integration Traps

### RISK-08: Auth Contract Drift (`POST /auth/refresh`, Cookie `Secure` Flag, Unverified Login, Missing Rate Limiting)
- **Evidence:** `docs/qa/15_g6_frontend_readiness_checklist.md` documents Bearer JWT + `POST /api/v1/auth/refresh`, whereas the actual backend uses opaque 24h-idle / 7d-absolute DB sessions with **no `/auth/refresh` endpoint**. `identity/router.py:121-129` hardcodes `secure=True` on `psychhub_session` (ignoring `settings.security.session_cookie_secure`), which prevents browsers from storing cookies on `http://localhost` over plain HTTP; simultaneously, `LoginResponse` returns `session_token` in JSON. `identity/service.py:274` allows `pending_verification` users to log in and submit professional applications. `rate_limit_login_per_minute` (`config.py:184`) is unimplemented.
- **Mitigation:** Bind cookie attributes from `settings.security`, block or restrict unverified sessions as required by product policy, align frontend auth client to cookie-via-BFF-proxy (or Bearer if cross-origin), and wire Redis-backed login rate limiting.

### RISK-09: Inconsistent JSON Success & Error Envelopes + Static `openapi.json` Drift
- **Evidence:**
  - Success responses mix `StandardResponse[T]` / `PaginatedResponse[T]` (`engagements`, `bookings`, `payments`, `finance`, `communication`, `administration`) with raw DTOs/lists (`identity`, `professionals`, `marketplace`, plus `mpesa/callback`).
  - Errors emit 3 distinct JSON shapes (`error_handler.py:54-108`): `{code, error_code, message, ...}` (`DomainException`), `{meta, error_code, message, details}` (`RequestValidationError`/HTTP strings), and `{code, message}` (auth `HTTPException`s).
  - `docs/specifications/openapi.json` lacks `POST /api/v1/finance/subscriptions/checkout` and `/cancel` (239 vs 241 live operations).
- **Mitigation:** Generate frontend TypeScript types from live `/api/v1/openapi.json`, and normalize all 3 error shapes and dual success wrappers inside one frontend HTTP client interceptor.

### RISK-10: RBAC Role-Slug Drift Between Seeds, Permission Registry & Route Guards
- **Evidence:** `run_seeds.py` seeds 10 roles (missing `platform_admin` and `safeguarding_lead`). `ROLE_PERMISSIONS_MAP` (`api/dependencies/auth.py:25-126`) omits `finance_manager`, `admin`, `operations_director`, `communications_specialist`, and `complaints_officer` (used in route guards). `administration/service.py:94-104` (`OPERATIONAL_STAFF_ROLES`) omits `finance_manager`, `operations_director`, and `communications_specialist`. `communication/service.py:487,555` blocks `operations_director` even though `communication/router.py` permits it. `require_roles` grants `super_admin` global bypass while `require_admin_roles` forbids `super_admin`.
- **Mitigation:** Unify canonical role slugs across `run_seeds.py`, `ROLE_PERMISSIONS_MAP`, `OPERATIONAL_STAFF_ROLES`, and route guards before onboarding staff accounts.

### RISK-11: Live Telehealth (Jitsi) Hardcoded Secret & Missing Session-Status Guard
- **Evidence:** `engagements/live_sessions.py:60-65` hardcodes `JWT_SECRET = "psychhub-dev-telehealth-jwt-secret-key-32chars"` and `JITSI_DOMAIN = "meet.psychhub.co.ke"` (no config slice in `config.py`). `verify_live_telehealth_authorized` (`engagements/audit.py:299-320`) fails to check `session_status` (cancelled/completed sessions can mint join tokens) or the advertised 45-minute join window. Recording endpoints are permanently `403 RECORDING_PROHIBITED`, and `POST /internal/recording-worker/webhook` has no auth check.
- **Mitigation:** Externalize Jitsi domain/issuer/audience/secret into `AppSettings` (with production fail-closed checks), enforce `session_status in ("scheduled", "active")` + time window in `verify_live_telehealth_authorized`, and keep recording UI hidden/disabled.

### RISK-12: Payment Operational Gaps (Daraja Polling, Refunds, B2C Payouts, `initiate` Idempotency)
- **Evidence:** `GET /payments/{id}/status` never queries Safaricom STK Push Query if a callback is lost. `POST /payments/initiate` has no `Idempotency-Key` guard (double-click creates duplicate `PENDING` payments/STK pushes) and silently falls back to `mpesa_c2b` on unknown `provider_code`. `POST /payments/refunds` and `POST /finance/payouts/{id}/approve` do not invoke Daraja B2C/Reversal APIs (payouts require out-of-band disbursement + manual `POST /confirm`). No card gateway exists.
- **Mitigation:** Add client idempotency on `/payments/initiate`, add Daraja STK Query fallback for stale pending payments, treat payouts as manual/batch-confirmed in Admin Finance UI until B2C is built, and hide card payment tabs.

### RISK-13: Missing Authorization & Sensitive-Access Audit Guards on Specific Endpoints
- **Evidence:**
  - `POST /api/v1/intake/submissions/{id}/review` (`engagements/router.py:519`) only requires `require_active_principal`—any user can mark any submission reviewed.
  - `GET /api/v1/intake/submissions/{id}` (`engagements/service.py:785`) never calls `record_sensitive_access()`.
  - `GET /api/v1/safeguarding/cases/{case_id}` (`safeguarding_router.py:143`) skips `log_sensitive_access_event` if `access_reason` is omitted.
  - `POST /api/v1/administration/complaints` (`administration/service.py:1708`) allows any caller to specify another user's `complainant_user_id`.
  - `GET /api/v1/administration/announcements/active` (`administration/router.py:456`) allows unauthenticated callers to pass `?cohort=staff`.
  - `POST /api/v1/engagements/relationships/{id}/accept` (`engagements/router.py:141`) allows clients to self-accept.
  - `backend/app/core/auth/dependencies.py:92-120` still retains an unguarded `X-Test-User-Id` header bypass in the codebase (though unused by current routers).
- **Mitigation:** Patch these authorization/audit checks and delete or `APP_ENV == "testing"`-gate `core/auth/dependencies.py` before exposing the API to untrusted traffic.

### RISK-14: Hidden `try/except Exception: pass` Router Mounting & Silent SQLite Fallback
- **Evidence:** `backend/app/api/v1/api_router.py:47-92` silently swallows import exceptions for `marketplace`, `payments`, `finance`, `administration`, `safeguarding`, and `communication`. `backend/app/core/lifespan.py:83-88` silently falls back to `sqlite:///:memory:` in `development`/`testing` if PostgreSQL auth/connection fails.
- **Mitigation:** Remove silent `except Exception: pass` in `api_router.py`, and monitor `/health/ready` + DB startup logs so dev frontends do not unknowingly talk to an empty in-memory SQLite instance.

### RISK-15: Duplicate Route Surfaces & `Booking` Field Overloading
- **Evidence:** `administration/router.py` mounts 125 routes across `/administration/*`, `/admin/*`, and `/support/*` (54 hidden, 71 visible including duplicate `/administration/tickets*` and 4 `/admin/*` aliases), and `professionals/router.py` + `administration/router.py` expose two different professional suspend endpoints. In `bookings/service.py`, `Booking.cancellation_reason` is overloaded for client notes, therapist notes, rejection reasons, cancellation reasons, and attendance notes.
- **Mitigation:** Lock frontend to one canonical prefix per domain (`/api/v1/support/tickets*`, `/api/v1/administration/*`, `/api/v1/author/programmes/*`), and avoid assuming `Booking.cancellation_reason` always represents a cancellation reason.

---

## P2 — Medium-Severity Functional & Maintenance Risks

- **RISK-16 — Availability Slot Generator & GiST Hold Edge Cases (`bookings/service.py:215,1009`):** `b.day_of_week == weekday_idx or b.day_of_week == (weekday_idx + 1)` emits duplicate candidate slots on Mon–Thu; `custom_hours` overrides are unimplemented; `reserve_slot` ignores working hours/blackouts; rescheduling onto an overlapping time collides with the booking's own old reservation.
- **RISK-17 — `X-Idempotency-Key` Ignored on 10/12 Booking Endpoints & Checkout:** Only `POST /bookings/reserve` and `POST /bookings/request` enforce `X-Idempotency-Key`; `confirm`, `accept`, `reject`, `counter-propose`, `reschedule`, `cancel`, `attendance`, `PUT /rules`, and `POST /programmes/{slug}/checkout` ignore the header.
- **RISK-18 — Public Directory & Practitioner Dashboard Stubs (`professionals/service.py:751,1066`):** `GET /public/professionals` ignores `category` and `currency` filters, hardcodes `category_name`, and searches `professional_title` for vanity identifiers; `GET /professionals/me/dashboard` hardcodes `total_bookings_completed=0` and `estimated_net_earnings=0.00`.
- **RISK-19 — Notification Preferences & Pagination Bugs (`communication/service.py:889,945`):** `PUT /preferences` persists nothing (no DB table); `GET /notifications?is_read=false` returns unfiltered `total` count; `list_dsrs` and `list_audit_events` in `privacy_service.py` also omit filters from `total`.
- **RISK-20 — DSR Account Erasure Leaves `User.phone_number` Unscrubbed (`privacy_service.py:784-791`):** Sets `profile.phone_number = None` on `UserProfile` (wrong model; column lives on `User`), leaving PII in `users.phone_number`, and lacks DSR data export generation for `access`/`portability` requests.
- **RISK-21 — 120 Stale Unit Test Failures (`backend/tests/unit/`):** 106 unit tests fail because `IdentityService.register_user` calls omit mandatory `date_of_birth`, and 14 assertions in `test_adversarial_security_g01_g06.py` still expect 404 on Batch 2 endpoints. Update those fixtures so CI provides an accurate green signal.
