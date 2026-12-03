# PsychHub Backend Stabilization & Integration Readiness Plan

**Task:** `PH-IMPL-004`  
**Date:** 2026-12-04  
**Status:** `PROPOSED — AWAITING LEAD ARCHITECT APPROVAL`  
**Audit Baseline:** [BACKEND_AUDIT.md](file:///C:/Users/Ledisha/Desktop/PsychHub/docs/architecture/BACKEND_AUDIT.md), [INTEGRATION_RISKS.md](file:///C:/Users/Ledisha/Desktop/PsychHub/docs/architecture/INTEGRATION_RISKS.md), [FEATURE_CAPABILITY_MATRIX.md](file:///C:/Users/Ledisha/Desktop/PsychHub/docs/api/FEATURE_CAPABILITY_MATRIX.md), [API_ENDPOINT_INVENTORY.md](file:///C:/Users/Ledisha/Desktop/PsychHub/docs/api/API_ENDPOINT_INVENTORY.md)  
**Governing Baseline:** [PH-P6-GOV-ACT-001-AUTHORIZATION-AND-ACTIVATION-REPORT.md](file:///C:/Users/Ledisha/Desktop/PsychHub/docs/closure/PH-P6-GOV-ACT-001-AUTHORIZATION-AND-ACTIVATION-REPORT.md) (`APP-01`–`APP-05`)

---

## 1. Objective & Non-Negotiable Constraints

Stabilize the existing PsychHub FastAPI + PostgreSQL modular monolith (`241` OpenAPI operations / `302` route pairs, `87` relational tables, linear Alembic head `c3f20a6b1c03`) so that a real frontend repository can integrate reliably without silent rollbacks, data loss, broken storage/email/background processing, or RLS lockouts.

1. **No Backend Rebuild:** Patch and stabilize existing modules in place while preserving existing domain logic and test suites (`812` currently passing backend tests, `114` database tests, `30` root tests).
2. **Preserve Approved Governance & Clinical Invariants (`APP-01`–`APP-05`):**
   - `APP-01`: Automated `ClientProfessionalRelationship` creation only on clinical triggers (`confirmed_session_attended`, `clinical_intake_completed`); non-clinical creation triggers remain blocked (`403`).
   - `APP-02`: Decoupled double-entry ledger, dynamic commission calculation (`10%`/`15%`), maker-checker payout batches, and ledger isolation from moderation/complaints.
   - `APP-03`: Under-13 registration permanently blocked; 13–17 direct self-consent only (`guardian_proxy` strictly forbidden).
   - `APP-04`: Non-EHR operational boundary preserved; recording endpoints fail closed (`403 RECORDING_PROHIBITED`) per current runtime contract unless explicitly lifted by governance.
   - `APP-05`: Single-root linear Alembic migration history (`031e6e8c762e` → `c3f20a6b1c03`) preserved with zero branch/head forks.
   - Air-gapped safeguarding isolation: `platform_admin` and `super_admin` remain strictly blocked from `/api/v1/safeguarding/*`.
3. **No Invented APIs:** Missing portal endpoints are explicitly catalogued against portal specs in `WS-05` (`API_CONTRACT_V1.md`) and routed only as approved additive read/self-service gaps—never fabricated to mock screens.
4. **Worktree Isolation & Plan Approval Gate:** **No edits to `backend/`, `database/`, `app/`, or `tests/` begin until the Lead Architect approves this plan, Git initialization for worktrees, schema migration scope, and shared architectural decisions in §2.**

---

## 2. Pre-Execution Blockers & Shared-Architecture Decisions Required from Lead Architect

Directly observed during dependency and environment verification on `2026-12-04`:

| ID | Blocker / Architectural Decision | Directly Observed Evidence | Options / Recommended Decision | Impacted Workstreams |
|---|---|---|---|---|
| **ARCH-01** | **Workspace Has No `.git` Repository (Blocks Rule 5 Worktrees)** | `git --version` is `2.56.0.windows.4`, **but** `git status` returns `fatal: not a git repository (or any of the parent directories): .git`. Rule 5 mandates separate Git worktrees. | **Recommend:** Initialize Git (`git init -b main`) after extending `.gitignore` to exclude local caches/backups (or tracking code/docs cleanly), create a tagged baseline commit `ph-impl-004-baseline`, then create per-workstream worktrees (`ws01`..`ws06`). | All (`WS-01`–`WS-06`) |
| **ARCH-02** | **Linear Alembic Schema Additions (`APP-05` Preservation)** | Fixing `RISK-02` (`avatar_url`/`slug`), `RISK-03` (`email_verifications.purpose`), `RISK-05` (in-memory availability rules, idempotency keys, engagement extensions), and `RISK-19` (`notification_preferences`) touches schema beyond the 87 current tables (`head=c3f20a6b1c03`). | **Recommend:** Authorize **two coordinated linear Alembic migrations** merged first on a single schema-owner worktree before code worktrees start (or one consolidated `ws00-schema` pre-stage):<br>1. `d4a10c7c2d04`: `email_verifications.purpose` (`'email_verification'` \| `'password_reset'`), `users` erasure support if needed, `professional_profiles.avatar_url` & `slug`.<br>2. `e5b21d8d3e05`: `availability_rules`, `idempotency_records`, `engagement_objectives`, `engagement_session_summaries`, `engagement_follow_up_activities`, `engagement_shared_resources`, `notification_preferences`. | `WS-01`, `WS-02`, `WS-03`, `WS-04` |
| **ARCH-03** | **Redis Offline on Local Machine (`localhost:6379`)** | `Test-NetConnection localhost -Port 6379` returned `TcpTestSucceeded: False` (no Redis service running locally); `arq 0.28.0` and `redis 5.3.1` are installed in `database/venv`, and `backend/.env` does not exist yet. | **Options:**<br>(A) Provision local/Docker Redis at `localhost:6379` so real ARQ worker + Redis rate limiter execute end-to-end.<br>(B) Implement real ARQ worker + Redis rate limiter against Redis **plus** an explicit synchronous/PostgreSQL-backed fallback test runner (`run_once` / DB polling) while gating live Redis worker startup on Redis availability. **Recommend (B) + Docker/local Redis startup if available.** | `WS-02`, `WS-04`, `WS-06` |
| **ARCH-04** | **Unprovisioned External Credentials (R2, Brevo, Africa's Talking, Daraja Sandbox, Jitsi)** | `backend/.env` does not exist (only `.env.example` & `backend/.env.example`). Zero Brevo/Africa's Talking HTTP code exists; `app/core/storage/r2.py` exists (`boto3 1.44.0`) but isn't wired; Jitsi secret is hardcoded (`live_sessions.py:64`). | **Recommend:** Wire real HTTP/boto3 adapters (`boto3` R2 + real `local` disk dev storage adapter; Brevo REST v3 via `httpx` + `console` dev transport; Africa's Talking REST via `httpx` + `console` dev transport; env-backed Jitsi config with production fail-closed checks). Without real cloud/sandbox API keys provided in `.env`, automated tests verify real protocol behavior via sandbox HTTP mocks / `local` disk / `console` transport, and live cloud checks are explicitly marked `BLOCKED_EXTERNAL_CREDENTIALS` under the Acceptance Gate unless Lead Architect supplies test credentials. | `WS-03`, `WS-04`, `WS-06` |
| **ARCH-05** | **JSON Envelope & Error Normalization (`RISK-09`)** | `identity`, `professionals`, and `marketplace` return raw DTOs/lists, whereas `engagements`, `bookings`, `payments`, `finance`, `communication`, and `administration` use `StandardResponse[T]`. `error_handler.py` emits 3 distinct JSON shapes. `812` passing backend tests assert current shapes. | **Options:**<br>(A) Normalize `error_handler.py` so every error includes both `code` and `error_code` + `meta` + `message` (backwards-compatible additive fields), while preserving existing success payload shapes and documenting exact per-module envelopes in `API_CONTRACT_V1.md` + a typed Frontend API Client Adapter spec.<br>(B) Wrap `identity`/`professionals`/`marketplace` responses in `StandardResponse[T]` (breaks existing Group B/C backend tests unless rewritten). **Recommend (A) non-breaking additive error fields + Frontend Integration Adapter specification.** | `WS-05`, `WS-06` |
| **ARCH-06** | **Policy for `pending_verification` Sessions & `/auth/refresh` (`RISK-08`)** | Currently `pending_verification` users can log in (`identity/service.py:274`) and access `get_current_principal` endpoints (`/professionals/applications`, `/payments/obligations/{id}`). `15_g6_frontend_readiness_checklist.md` expects `/auth/refresh`, which does not exist. | **Recommend:**<br>1. Keep opaque DB sessions (`psychhub_session` cookie + Bearer) with 24h idle / 7d max lifetime; either **drop `/auth/refresh`** formally in `API_CONTRACT_V1.md` or add a session-extension alias `POST /api/v1/auth/refresh` returning `LoginResponse` without JWT drift.<br>2. Decide whether `pending_verification` users may log in strictly to view `/auth/me` + verify/resend email, while gating `/professionals/applications` and `/payments/obligations/{id}` behind `require_active_principal` (`email_verified=True`). | `WS-02`, `WS-05` |
| **ARCH-07** | **Missing Frontend-Expected Endpoints Scope (`RISK-07`, `RISK-18`, `WS-05`)** | Backend lacks `GET /professionals/categories`, `GET /compliance/applications`, `GET /administration/users`, `GET /finance/payouts`, `GET /payments`, admin KPIs, `GET /intake/submissions`, `GET /consents/records`, `POST /auth/resend-verification`, `POST /auth/change-password`. | **Recommend:** Add minimal read/self-service endpoints required to unblock core portal flows **only where explicitly listed in approved specs & signed off by Lead Architect in `WS-05`** (`categories`, `compliance/applications`, `administration/users`, `payouts` list, `resend-verification`), while flagging out-of-scope features (`reviews`, `forums`, `certificates`, `consultation chat`, `card payments`, `recording`) as deferred/disabled in UI. | `WS-02`, `WS-03`, `WS-05` |

---

## 3. Dependency Graph & Worktree Ownership Boundaries

To guarantee zero merge conflicts across parallel Git worktrees (Rule 5), changes execute in **3 gated waves** with strict file-ownership isolation:

```mermaid
flowchart LR
    G0["Lead Architect Sign-Off & Git Init (main)"] --> S0["Stage 0: Linear Alembic Schema (ws00-schema)"]
    S0 --> WS1["WS-01: DB & RLS Integrity (ws01/db-tx-rls)"]
    S0 --> WS2["WS-02: Auth & RBAC (ws02/auth-rbac)"]
    S0 --> WS3["WS-03: Storage & Comms (ws03/storage-comms)"]
    S0 --> WS4["WS-04: Persistence & Worker (ws04/persistence-worker)"]
    WS1 --> WS5["WS-05: API Contract V1 (ws05/api-contract)"]
    WS2 --> WS5
    WS3 --> WS5
    WS4 --> WS5
    WS5 --> WS6["WS-06: Independent QA & Stabilization Report (ws06/qa)"]
```

### 3.1 Exclusive File Ownership Matrix (Zero Overlap Rule)

| Worktree Branch | Exclusive Owned Files / Directories | Shared Files (Modified ONLY in Stage / Merge Order) | Risks Addressed |
|---|---|---|---|
| **Stage 0** (`ws00/schema`) | `database/src/psychhub_db/models/**`, `database/alembic/versions/**` | Requires `ARCH-02` Lead Architect approval before creation | Foundation for `RISK-02`, `RISK-03`, `RISK-05`, `RISK-19` |
| **WS-01** (`ws01/db-tx-rls`) | `backend/app/core/database/dependencies.py`, `backend/app/core/database/rls.py`, `backend/app/api/dependencies/database.py`, `backend/app/core/lifespan.py` (DB startup check), `backend/app/api/v1/api_router.py` (remove silent `try/except`), `database/src/psychhub_db/security/apply_rls.py`, `database/src/psychhub_db/security/roles.sql`, `database/tests/security/test_rls_isolation.py` | Router `Depends(get_db)` -> commit-safe session dependency in `identity`, `professionals`, `engagements`, `communication`, `administration`, `safeguarding` (pure session/commit wiring only) | `RISK-01` (P0), `RISK-04` (P0), `RISK-14` (P1) |
| **WS-02** (`ws02/auth-rbac`) | `backend/app/modules/identity/**`, `backend/app/api/dependencies/auth.py`, `backend/app/core/auth/**`, `backend/app/core/security.py`, `backend/app/core/config.py` (security/Jitsi settings), `database/src/psychhub_db/seeds/run_seeds.py`, `backend/app/modules/engagements/audit.py`, `backend/app/modules/engagements/live_sessions.py`, `backend/app/modules/administration/privacy_service.py` | Auth guard additions on `intake/router.py`, `engagements/router.py`, `administration/{router.py,service.py,safeguarding_router.py}` coordinated post-`WS-01` merge | `RISK-03` tokens (P0), `RISK-08` (P1), `RISK-10` (P1), `RISK-11` (P1), `RISK-13` (P1), `RISK-20` (P2) |
| **WS-03** (`ws03/storage-comms`) | `backend/app/api/dependencies/storage.py`, `backend/app/core/storage/**`, `app/core/storage/**`, `backend/app/modules/communication/**`, `backend/app/modules/professionals/{schemas.py,service.py}` (upload SHA-256, avatar URL, directory filter, dashboard), `backend/app/modules/marketplace/author_service.py` (storage verification) | Hooks into `IdentityService` email dispatch interface (via protocol/outbox contract agreed with `WS-02`) | `RISK-02` (P0), `RISK-03` delivery (P0), `RISK-18` (P2), `RISK-19` (P2) |
| **WS-04** (`ws04/persistence-worker`) | `backend/app/modules/bookings/**`, `backend/app/modules/engagements/repository.py`, `backend/app/core/events/**`, `app/core/events/**`, `backend/app/core/worker/**`, `app/core/worker/**`, `backend/app/modules/finance/subscription_service.py` (expiry sweep hook) | Worker CLI script (`scripts/` or `backend/app/core/worker/main.py`) | `RISK-05` (P0), `RISK-06` (P0), `RISK-16` (P2), `RISK-17` (P2) |
| **WS-05** (`ws05/api-contract`) | `docs/api/API_CONTRACT_V1.md`, `docs/specifications/openapi.json`, `backend/app/api/middleware/error_handler.py` (per `ARCH-05`), `backend/app/modules/payments/{router.py,service.py}` (idempotency + unknown `provider_code` rejection + canonical prefix notes) | Any Lead-Architect-approved missing read endpoints (`categories`, `compliance/applications`, `administration/users`, `finance/payouts`) | `RISK-07` (P0), `RISK-09` (P1), `RISK-12` (P1), `RISK-15` (P1) |
| **WS-06** (`ws06/qa`) | `backend/tests/**`, `database/tests/**`, `tests/**`, `docs/architecture/{AUTHORIZATION_VERIFICATION_REPORT.md,BACKGROUND_PROCESSING_REPORT.md,BACKEND_STABILIZATION_REPORT.md}`, `docs/qa/UPDATED_TEST_RESULTS.md` | Runs only after `WS-01`..`WS-05` merge to `main` and inspects unmodified production paths alongside tests | All (`P0`/`P1`/`P2` verification & `RISK-21`) |

---

## 4. Detailed Workstream Execution Plans & Acceptance Evidence

### WS-01: Database and Transaction Integrity (`RISK-01`, `RISK-04`, `RISK-14`)
- **Remediation Steps:**
  1. Inspect `get_db()` vs `get_authenticated_rls_db()` (`backend/app/core/database/dependencies.py:28-140`) and ensure unit-test savepoint fixtures in `backend/tests/conftest.py` remain compatible when routes commit or use context-managed transaction wrappers.
  2. Replace passive `get_db` in mutating/RLS-bound routers (`identity`, `professionals`, `engagements`, `communication`, `administration`, `safeguarding`) with commit-on-clean-exit / rollback-on-exception transaction boundaries + RLS GUC injection (`set_config(..., is_local=true)`).
  3. Fix `database/src/psychhub_db/security/apply_rls.py`: replace standalone `AS RESTRICTIVE` policies on `safeguarding_cases`, `safeguarding_evidence`, `intake_responses`, `consent_records`, and `credential_documents` with valid `AS PERMISSIVE` policies (removing unauthorized `super_admin` safeguarding bypass and adding `safeguarding_lead` + assigned `safeguarding_officer`).
  4. Fix `roles.sql:155-167` table names (`safeguarding_assignments`, `safeguarding_evidence`, remove non-existent `password_resets`) and re-apply grants/RLS to PostgreSQL.
  5. Remove silent `except Exception: pass` around router mounting in `backend/app/api/v1/api_router.py:47-92` and prevent unflagged SQLite fallback in `lifespan.py` when `APP_ENV` expects PostgreSQL.
- **Verification Evidence Required:**
  - Dedicated real-PostgreSQL test (no `conftest.py` savepoint rollback override!) creating a user via HTTP `POST /api/v1/auth/register`, reading it in a brand-new connection, creating a credential/application, intake response, notification, support ticket, and safeguarding case, confirming durability across requests.
  - Real PostgreSQL RLS verification executing `SET ROLE db_app` + `SELECT set_config(...)` against `safeguarding_cases`, `safeguarding_evidence`, `intake_responses`, `consent_records`, and `credential_documents` verifying both positive owner/officer access and cross-user / `platform_admin` denial.

### WS-02: Authentication and Authorization (`RISK-03` tokens, `RISK-08`, `RISK-10`, `RISK-11`, `RISK-13`, `RISK-20`)
- **Remediation Steps:**
  1. Differentiate verification vs reset tokens via `email_verifications.purpose` (`email_verification` | `password_reset`) and validate purpose strictly in `verify_email` and `reset_password`.
  2. Remove `verification_token_debug` from `RegisterResponse` outside `development`/`testing` (or restrict strictly to out-of-band test hooks/console mail), and emit reset tokens via email/outbox instead of discarding in `identity/router.py:230-235`.
  3. Bind `Set-Cookie` attributes in `identity/router.py:121-129` to `settings.security` (`session_cookie_secure`, `session_cookie_httponly`, `session_cookie_samesite`).
  4. Enforce login rate limiting (`RATE_LIMIT_LOGIN_PER_MINUTE`) and resolve `pending_verification` access boundary per `ARCH-06`.
  5. Reconcile role slugs across `run_seeds.py` (`platform_admin`, `safeguarding_lead`, `finance_manager`, `operations_director`, `communications_specialist`, `complaints_officer`, `content_moderator`, `clinical_director`, `credential_verifier`), `ROLE_PERMISSIONS_MAP`, `SystemRole`, `OPERATIONAL_STAFF_ROLES`, and route guards (`communication/service.py:487,555`, `administration/router.py`, `finance/router.py`, `payments/router.py`).
  6. Gate/remove `backend/app/core/auth/dependencies.py` (`X-Test-User-Id`), add missing guards on `/intake/submissions/{id}/review`, `/engagements/relationships/{id}/accept`, `POST /complaints` (`complainant_user_id` spoofing), `GET /announcements/active?cohort=staff`, and `SensitiveAccessEvent` writes on `GET /intake/submissions/{id}` and `GET /safeguarding/cases/{case_id}` (requiring non-empty access reason).
  7. Externalize Jitsi settings to `AppSettings` (fail-closed in `staging`/`production`), validate session status (`scheduled`/`active`) + time window in `verify_live_telehealth_authorized`, and fix `privacy_service.execute_account_erasure` to scrub `User.phone_number`.
- **Verification Evidence Required:** `AUTHORIZATION_VERIFICATION_REPORT.md` backed by automated matrix tests covering cross-purpose token rejection, unverified-user restrictions, RBAC role parity (`platform_admin` blocked from safeguarding, `super_admin` blocked from admin routes per governance), `X-Test-User-Id` rejection outside test harness, and Jitsi status/time guards.

### WS-03: Storage and Communications (`RISK-02`, `RISK-03` delivery, `RISK-18`, `RISK-19`)
- **Remediation Steps:**
  1. Refactor `backend/app/api/dependencies/storage.py` to select concrete provider from `settings.storage.provider`:
     - `r2`: wrap real `boto3` adapter (`app/core/storage/r2.py` or equivalent in `backend/app/core/storage/`) using `R2_*` settings (`region_name="auto"`, `s3v4` path-style, real `head_object` for `verify_object_exists`), keeping fail-closed `SESSION_RECORDING` rejection.
     - `local`: real disk-backed development adapter under `STORAGE_LOCAL_ROOT` with presigned local upload/download route or real filesystem `verify_object_exists`.
     - `mock`: explicit testing-only adapter (`app_env == "testing"` or explicit `STORAGE_PROVIDER=mock`), prohibited in `staging`/`production`.
  2. Update `CredentialUploadUrlRequest` (`professionals/schemas.py`) so client-provided `sha256_checksum` is signed cleanly (with backwards-compatible default or strict validation per API contract) and wire `professionals/service.py:234` through `storage: StorageProviderProtocol` instead of direct mock instantiation; persist `avatar_url` if `ARCH-02` migration is approved.
  3. Implement email & SMS delivery adapters (`EmailProviderProtocol`: Brevo `/v3/smtp/email` via `httpx` + `console`/in-memory capture transport for dev/tests; `SmsProviderProtocol`: Africa's Talking REST client via `httpx` + `console` dev transport + documented config requirements) and wire `register` / `forgot-password` / `resend-verification` notifications.
  4. Fix `communication/service.py` bugs: apply `is_read` filter to pagination `total`, persist `update_notification_preferences` (+ add `GET /communication/preferences`), and fix `ingest_outbox_events` attribute/kwarg/event-name bugs.
  5. Fix `professionals/service.py` directory `category` & `currency` filters (and replace hardcoded dashboard 0s with real SQL aggregates from `bookings` & `professional_earnings` if in scope).
- **Verification Evidence Required:** Upload-intent → PUT → `verify_object_exists` → credential create → compliance presigned download verification using real `local` disk adapter (and mocked HTTP `boto3`/S3v4 unit checks; live R2 only if credentials supplied), plus end-to-end email verification & password-reset token generation/dispatch/consumption tests.

### WS-04: Persistence and Background Processing (`RISK-05`, `RISK-06`, `RISK-16`, `RISK-17`)
- **Remediation Steps:**
  1. Replace `_AVAILABILITY_RULES_STORE` and `_IDEMPOTENCY_STORE` (`bookings/service.py:56-59`) with PostgreSQL persistence (`availability_rules` & `idempotency_records` tables approved in `ARCH-02`).
  2. Replace `EngagementExtensionRepository` Python dicts (`engagements/repository.py:428-628`) with PostgreSQL repositories & models (`engagement_objectives`, `engagement_session_summaries`, `engagement_follow_up_activities`, `engagement_shared_resources`).
  3. Fix `bookings/service.py`: weekday double-match (`weekday_idx + 1`), `custom_hours` date override evaluation, reschedule self-reservation overlap exclusion, enforce `X-Idempotency-Key` across mutating booking/checkout endpoints, and invoke `BookingRepository.lazy_expire_reservations()` on availability & reservation paths.
  4. Implement production ARQ worker configuration & task runner (`backend/app/core/worker/` + `app/core/worker/`):
     - Job/cron 1: `expire_slot_reservations` (expires elapsed `reserved` `SlotReservation` rows freeing GiST slots).
     - Job/cron 2: `process_outbox_events` (reads `outbox_events` using `SKIP LOCKED` / row-status transitions and dispatches to `communication_service`).
     - Job/cron 3: `sweep_expired_subscriptions_and_authorizations` (calls `SubscriptionService.expire_elapsed_subscriptions()` + expires lapsed `ProfessionalAuthorization` records + emits outbox warnings).
- **Verification Evidence Required:** `BACKGROUND_PROCESSING_REPORT.md` proving data survives `BookingService` / process re-instantiation (fresh DB session, cleared module globals), GiST slot recovery after reservation expiry without sleep hacks, deterministic outbox event processing & retry/DLQ state transitions, and subscription/authorization expiry execution.

### WS-05: API Contract Readiness (`RISK-07`, `RISK-09`, `RISK-12`, `RISK-15`)
- **Remediation Steps:**
  1. Apply Lead Architect `ARCH-05` decision (`error_handler.py` additive error normalization) and verify `POST /payments/initiate` idempotency + strict `provider_code` validation (`RISK-12`).
  2. Resolve any Lead-Architect-approved `ARCH-07` missing endpoints (`GET /professionals/categories`, `GET /compliance/applications`, `GET /administration/users`, `GET /finance/payouts`) without inventing unsupported workflows.
  3. Regenerate `docs/specifications/openapi.json` directly from live `backend.app.main.create_app().openapi()` (zero diff against `/api/v1/openapi.json`).
  4. Publish canonical `docs/api/API_CONTRACT_V1.md` documenting: auth cookie vs Bearer flow, session lifecycle, every module's response envelope, standardized error format + error codes, exact canonical endpoints (excluding deprecated hidden aliases), role permissions matrix, and explicit **Portal-to-Endpoint Mapping & Unimplemented Scope Register** (Public → Client → Professional → Admin).
- **Verification Evidence Required:** Zero diff between live `app.openapi()` and `docs/specifications/openapi.json`; contract tests passing against `error_handler.py` and regenerated spec.

### WS-06: Independent QA (`RISK-21` + Full Acceptance Gate)
- **Remediation Steps:**
  1. Execute clean runs of `database/tests`, `tests/`, and `backend/tests` against **real PostgreSQL 18**.
  2. Update the `120` broken legacy tests in `backend/tests/unit/` (106 missing-`date_of_birth` helper setups + 14 stale Batch-1 404 expectations) **only after confirming the underlying features work properly**, or record explicit classification if any edge case remains intentionally blocked.
  3. Run new standalone (non-savepoint-override) PostgreSQL HTTP integration tests verifying real commits, real `SET ROLE db_app` RLS policies, storage upload/download, email/SMS dev/live adapters, and background job execution.
  4. Author `AUTHORIZATION_VERIFICATION_REPORT.md`, `BACKGROUND_PROCESSING_REPORT.md`, `UPDATED_TEST_RESULTS.md`, and final `BACKEND_STABILIZATION_REPORT.md` + finalized `BACKEND_REMEDIATION_REGISTER.md`.

---

## 5. Acceptance Gate Mapping to Deliverables

| Acceptance Gate Criterion | Verification Mechanism | Target Deliverable |
|---|---|---|
| All 7 P0 issues fixed or explicitly blocked with approved fallback | Every `P0` item in Register `VERIFIED_FIXED` or `BLOCKED_APPROVED` | [BACKEND_REMEDIATION_REGISTER.md](file:///C:/Users/Ledisha/Desktop/PsychHub/docs/architecture/BACKEND_REMEDIATION_REGISTER.md) |
| Critical authentication & authorization tests pass | RBAC matrix, cross-purpose token test, `X-Test-User-Id` guard, Jitsi checks | `docs/architecture/AUTHORIZATION_VERIFICATION_REPORT.md` |
| Database writes persist across real HTTP requests | Multi-request non-savepoint PostgreSQL FastAPI/Uvicorn integration test | `docs/architecture/BACKEND_STABILIZATION_REPORT.md` |
| RLS behavior verified against real PostgreSQL (`db_app`) | `SET ROLE db_app` + `set_config` test on all 5 RLS tables | `docs/architecture/AUTHORIZATION_VERIFICATION_REPORT.md` & `database/tests/security/test_rls_isolation.py` |
| Storage & required comms workflows verified | Local/R2 presigned upload+verify+download; email verification & reset delivery | `docs/architecture/BACKEND_STABILIZATION_REPORT.md` |
| Booking expiry & background event processing verified | Slot reservation expiry freeing GiST slots, outbox processing, sub/auth expiry | `docs/architecture/BACKGROUND_PROCESSING_REPORT.md` |
| API contract approved & live OpenAPI synced | Zero drift vs live `app.openapi()`, canonical adapters & gap mapping | `docs/api/API_CONTRACT_V1.md` & `docs/specifications/openapi.json` |
| Full suites re-run & classified | Re-run logs with exact counts for `database/tests`, `tests/`, `backend/tests` | `docs/qa/UPDATED_TEST_RESULTS.md` |
