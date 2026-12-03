# PsychHub Backend Remediation Register (`PH-IMPL-004`)

**Task:** `PH-IMPL-004` — Backend Stabilization & Integration Readiness  
**Created:** 2026-12-04  
**Last Updated:** 2026-12-04  
**Baseline:** [INTEGRATION_RISKS.md](file:///C:/Users/Ledisha/Desktop/PsychHub/docs/architecture/INTEGRATION_RISKS.md) (`7` P0, `8` P1, `6` P2)  
**Overall Gate Status:** `PLAN_SUBMITTED — AWAITING LEAD ARCHITECT APPROVAL BEFORE CODE MODIFICATION`

---

## 1. Deliverable Status Tracker

| Deliverable | Planned Path | Workstream Owner | Status |
|---|---|---|---|
| `BACKEND_REMEDIATION_PLAN.md` | [BACKEND_REMEDIATION_PLAN.md](file:///C:/Users/Ledisha/Desktop/PsychHub/docs/architecture/BACKEND_REMEDIATION_PLAN.md) | Lead / Architecture | `DRAFTED (Awaiting Sign-off)` |
| `BACKEND_REMEDIATION_REGISTER.md` | [BACKEND_REMEDIATION_REGISTER.md](file:///C:/Users/Ledisha/Desktop/PsychHub/docs/architecture/BACKEND_REMEDIATION_REGISTER.md) | All (`WS-01`–`WS-06`) | `ACTIVE BASELINE` |
| `API_CONTRACT_V1.md` | `docs/api/API_CONTRACT_V1.md` | `WS-05` | `PENDING_PLAN_APPROVAL` |
| `AUTHORIZATION_VERIFICATION_REPORT.md` | `docs/architecture/AUTHORIZATION_VERIFICATION_REPORT.md` | `WS-02` / `WS-06` | `PENDING_EXECUTION` |
| `BACKGROUND_PROCESSING_REPORT.md` | `docs/architecture/BACKGROUND_PROCESSING_REPORT.md` | `WS-04` / `WS-06` | `PENDING_EXECUTION` |
| `UPDATED_TEST_RESULTS.md` | `docs/qa/UPDATED_TEST_RESULTS.md` | `WS-06` | `PENDING_EXECUTION` |
| `BACKEND_STABILIZATION_REPORT.md` | `docs/architecture/BACKEND_STABILIZATION_REPORT.md` | `WS-06` | `PENDING_EXECUTION` |

---

## 2. Pre-Execution Infrastructure & Governance Blockers

| ID | Blocker | Current Observed State | Resolution Required Before Worktree Execution | Status |
|---|---|---|---|---|
| **BLK-01** | Git repository not initialized | `git status` returns `fatal: not a git repository`; Git `2.56.0.windows.4` is installed | Lead Architect approval to `git init -b main` + baseline commit so separate `git worktree` branches (`Rule 5`) can be created | `BLOCKED_DECISION` |
| **BLK-02** | Schema changes vs `APP-05` linearity | `c3f20a6b1c03` (`87` tables) lacks `email_verifications.purpose`, availability rules, idempotency store, engagement extensions, notification preferences, profile `avatar_url`/`slug` | Lead Architect approval for linear Alembic migrations (`ARCH-02`) before `WS-01`–`WS-04` implement schema-dependent fixes | `BLOCKED_DECISION` |
| **BLK-03** | Redis not running locally | `localhost:6379` TCP test failed (`TcpTestSucceeded: False`); `arq 0.28.0` and `redis 5.3.1` are installed | Decide Docker/local Redis startup vs DB/synchronous ARQ test runner fallback (`ARCH-03`) | `BLOCKED_DECISION` |
| **BLK-04** | Cloud/sandbox `.env` credentials absent | `backend/.env` absent; no live R2, Brevo, Africa's Talking, Daraja sandbox, or Jitsi server credentials configured locally | Approve adapter strategy (`local` storage + `console` comms + env-gated R2/Brevo/AT/Jitsi HTTP clients) or supply `.env` test credentials (`ARCH-04`) | `BLOCKED_DECISION` |

---

## 3. Remediation Item Register (21 Audit Risks)

### 3.1 P0 — Critical Launch Blockers (`7` Items)

| Risk ID | Title | Workstream | Primary Code / Schema Targets | Plan Status | QA Verification Evidence |
|---|---|---|---|---|---|
| **RISK-01** | 5 Core Domain Modules Never Commit (`get_db` flush-only) | `WS-01` | `core/database/dependencies.py`, routers for `identity`, `professionals`, `engagements`, `communication`, `administration`, `safeguarding` | `PLANNED` | Pending real PostgreSQL non-savepoint multi-request commit test |
| **RISK-02** | Cloudflare R2 Storage Mocked + `0*64` Credential Checksum + No Avatar Persistence | `WS-03` (+ `ARCH-02`) | `api/dependencies/storage.py`, `core/storage/provider.py`, `app/core/storage/r2.py`, `professionals/{schemas.py,service.py}`, `marketplace/author_service.py` | `PLANNED` | Pending `local`/R2 upload-intent → PUT → `verify_object_exists` → download verification |
| **RISK-03** | Zero Email/SMS Delivery + `verification_token_debug` Leak + Discarded Reset Token + Cross-Purpose Token Bug | `WS-02` + `WS-03` (+ `ARCH-02`) | `identity/{router.py,service.py,schemas.py}`, `email_verifications.purpose`, `communication/*`, `core/config.py` | `PLANNED` | Pending email/reset dispatch test & cross-purpose token rejection test |
| **RISK-04** | PostgreSQL RLS Uses `AS RESTRICTIVE` Without `AS PERMISSIVE` + `roles.sql` Non-Existent Tables | `WS-01` | `database/src/psychhub_db/security/apply_rls.py`, `roles.sql`, `database/tests/security/test_rls_isolation.py` | `PLANNED` | Pending real PostgreSQL `SET ROLE db_app` + `set_config` RLS enforcement test |
| **RISK-05** | In-Memory Stores (`_AVAILABILITY_RULES_STORE`, `_IDEMPOTENCY_STORE`, `EngagementExtensionRepository`) | `WS-04` (+ `ARCH-02`) | `bookings/service.py`, `engagements/repository.py`, new relational models/tables | `PLANNED` | Pending restart/fresh-session PostgreSQL durability test |
| **RISK-06** | No Background Worker / Scheduler (`lazy_expire_reservations` uncalled; `ingest_outbox_events` broken; no sub/auth expiry) | `WS-04` + `WS-03` | `core/worker/*`, `app/core/worker/*`, `communication/service.py:818-870`, `bookings/service.py`, `finance/subscription_service.py`, `professionals/service.py` | `PLANNED` | Pending slot expiry, outbox ingestion, and sub/auth sweeper execution tests |
| **RISK-07** | Missing Admin User Directory, Admin KPIs & Portal Self-Service Endpoints | `WS-05` + `WS-02` + `WS-03` | `docs/api/API_CONTRACT_V1.md`, `administration/router.py`, `professionals/router.py`, `finance/router.py`, `payments/router.py`, `identity/router.py` | `PLANNED` | Pending `ARCH-07` scope approval + `API_CONTRACT_V1.md` spec sync |

### 3.2 P1 — High-Severity Integration Traps (`8` Items)

| Risk ID | Title | Workstream | Primary Code / Schema Targets | Plan Status | QA Verification Evidence |
|---|---|---|---|---|---|
| **RISK-08** | Auth Contract Drift (No `/auth/refresh`, Hardcoded `secure=True`, Unverified Login, No Rate Limiter) | `WS-02` + `WS-05` | `identity/{router.py,service.py}`, `core/config.py`, `API_CONTRACT_V1.md` | `PLANNED` | Pending `ARCH-06` decision + cookie/rate-limit/unverified login tests |
| **RISK-09** | Inconsistent Success/Error Envelopes & Static `docs/specifications/openapi.json` Drift (`239` vs `241`) | `WS-05` | `api/middleware/error_handler.py`, `docs/specifications/openapi.json`, `docs/api/API_CONTRACT_V1.md` | `PLANNED` | Pending `ARCH-05` decision + live vs static OpenAPI zero-diff test |
| **RISK-10** | RBAC Role-Slug Drift Across `run_seeds.py`, `ROLE_PERMISSIONS_MAP`, `OPERATIONAL_STAFF_ROLES` & Guards | `WS-02` | `run_seeds.py`, `api/dependencies/auth.py`, `core/auth/permissions.py`, `administration/service.py`, `communication/service.py` | `PLANNED` | Pending unified role RBAC test matrix in `AUTHORIZATION_VERIFICATION_REPORT.md` |
| **RISK-11** | Live Telehealth (Jitsi) Hardcoded Secret & Missing `session_status`/Time Guard | `WS-02` | `engagements/{live_sessions.py,audit.py}`, `core/config.py` | `PLANNED` | Pending env-backed Jitsi secret + cancelled/completed session `403` tests |
| **RISK-12** | Payment Gaps (No STK Query, No `/initiate` Idempotency, Unknown Provider Fallback, Manual B2C/Refunds) | `WS-05` | `payments/{router.py,service.py,client.py}`, `API_CONTRACT_V1.md` | `PLANNED` | Pending `/initiate` idempotency & unknown-provider rejection tests + contract notes |
| **RISK-13** | Missing Authorization & Audit Guards (`intake/review`, `intake/get`, `safeguarding/get`, `complaints`, `announcements`, `relationships/accept`, `X-Test-User-Id`) | `WS-02` | `engagements/{router.py,service.py}`, `administration/{router.py,service.py,safeguarding_router.py}`, `core/auth/dependencies.py` | `PLANNED` | Pending negative security tests for every listed endpoint |
| **RISK-14** | Silent `try/except Exception: pass` Router Mounting & Silent In-Memory SQLite Startup Fallback | `WS-01` | `api/v1/api_router.py`, `core/lifespan.py` | `PLANNED` | Pending startup failure / router import integrity tests |
| **RISK-15** | Duplicate Route Surfaces (`61` hidden aliases, `/administration` vs `/admin` vs `/support`) & `Booking.cancellation_reason` Overloading | `WS-05` | `API_CONTRACT_V1.md`, `administration/router.py`, `bookings/service.py` | `PLANNED` | Pending canonical endpoint documentation in `API_CONTRACT_V1.md` |

### 3.3 P2 — Medium-Severity Functional & Maintenance Risks (`6` Items)

| Risk ID | Title | Workstream | Primary Code / Schema Targets | Plan Status | QA Verification Evidence |
|---|---|---|---|---|---|
| **RISK-16** | Availability Slot Weekday Double-Match Bug, Ignored `custom_hours`, Reschedule Self-Collision | `WS-04` | `bookings/service.py` | `PLANNED` | Pending deterministic slot-count, override, & reschedule overlap tests |
| **RISK-17** | `X-Idempotency-Key` Ignored on 10/12 Booking Endpoints & Programme Checkout | `WS-04` + `WS-05` | `bookings/router.py`, `bookings/service.py`, `marketplace/{router.py,enrolment_service.py}` | `PLANNED` | Pending replay idempotency tests across booking & checkout actions |
| **RISK-18** | `GET /public/professionals` Ignores `category`/`currency` Filters; Dashboard Hardcodes `0`/`0.00` | `WS-03` | `professionals/service.py` | `PLANNED` | Pending directory filter & dashboard SQL aggregation tests |
| **RISK-19** | `PUT /communication/preferences` No-Op Stub & Unfiltered Pagination Totals (`notifications`, `dsrs`, `audit-events`) | `WS-03` + `WS-02` | `communication/service.py`, `administration/privacy_service.py` | `PLANNED` | Pending preference persistence + filtered pagination total accuracy tests |
| **RISK-20** | DSR Erasure Scrubs `UserProfile.phone_number` Instead of `User.phone_number` | `WS-02` | `administration/privacy_service.py` | `PLANNED` | Pending `test_execute_account_erasure` assertion on `users.phone_number` |
| **RISK-21** | `120` Stale `backend/tests/unit/` Failures (`106` Missing DOB + `14` Stale Batch-1 404 Assertions) | `WS-06` | `backend/tests/unit/test_f01..f05_*.py`, `test_b03..b04_*.py`, `test_adversarial_security_g01_g06.py` | `PLANNED` | Pending full clean re-run logged in `UPDATED_TEST_RESULTS.md` |

---

## 4. Current Baseline Test Evidence (Before PH-IMPL-004 Modifications)

Executed on `2026-12-04` with `database\venv\Scripts\pytest.exe` (zero backend code edited):
- `pytest database/tests -q --tb=no`: **`114 passed, 0 failed`** (`11.06s`)
- `pytest tests -q --tb=no`: **`30 passed, 1 skipped, 0 failed`** (`3.63s`)
- `pytest backend/tests -q --tb=no`: **`812 passed, 120 failed`** (`356.34s`, all `120` failures in 9 legacy `backend/tests/unit/` files; `100%` pass across `e2e/`, `wave2_e2e/`, `integration/`, `contracts/`, and `marketplace/`).
