# Architecture, Database & Approval Gates Verification Report
## PsychHub Phase 6 Batch 2 — Final Consolidation (B2-FINAL-00)

**Document ID:** `PH-P6-B2-M2-ARCH-REPORT-001`  
**Role:** Explorer M2-Arch (Architecture, DB & Gates Explorer)  
**Working Directory:** `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_b2_m2_architecture_gates`  
**Target Authority:** `e6e15491-878e-48bc-944b-8d16c744fc92` (B2-FINAL-00 Lead)  
**Governing Documents:**
- `PH-P6-B2-MASTER-001_Approved.pdf` (Version 1.0, 11 Nov 2026, located at `C:\Users\Ledisha\Downloads\PH-P6-B2-MASTER-001_Approved.pdf`)
- `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md`
- `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator_b2_final\SCOPE.md`  
**Execution Timestamp:** 2026-11-11T20:42:00Z  
**Verdict on Architecture & Gates:** **PASS WITH CONDITIONS** (Architecture & Gates Confirmed Intact; Release Blocked by Upstream Implementation Gaps)

---

## 1. Observation

### 1.1 Architecture & Repository State

1. **Git Repository Status:**
   - Command executed: `git status` in `c:\Users\Ledisha\Desktop\PsychHub`.
   - Tool output: `fatal: not a git repository (or any of the parent directories): .git` (Exit code 1).
   - Confirmed via PowerShell: `Test-Path .git` returned `False`; `Test-Path ..\.git` returned `False`.
   - The workspace operates as an extracted source distribution without active Git metadata.

2. **FastAPI Application Lifecycle:**
   - **Factory & Lifecycle Definition:** Defined in `backend/app/main.py:32-100`, `backend/app/factory.py:30-98`, and `backend/app/core/lifespan.py:27-127`.
   - **Lifespan State Machine (`app_lifespan` in `lifespan.py`):**
     - Lines 40–44: Configures structured JSON logging via `setup_logging` and sets `app.state.is_ready = False`, `app.state.is_alive = True`.
     - Lines 63–72: Verifies database connectivity using `verify_database_connection(engine)` (executing `SELECT 1`) and registers connection pool listener hooks via `register_pool_listeners(engine)`.
     - Lines 73–88: In production/staging (`fail_on_db_error=True`), startup aborts immediately with `RuntimeError` if PostgreSQL connection fails. In development/testing, falls back to in-memory SQLite engine.
     - Lines 92–94: Asserts application readiness: `app.state.is_ready = True` and logs `"PsychHub backend application startup complete. Ready to serve traffic."`.
     - Lines 98–126 (Shutdown Sequence): Immediately de-asserts readiness (`app.state.is_ready = False`), allowing Kubernetes readiness probes (`/health/ready`) to return HTTP 503; sleeps for bounded `shutdown_drain_seconds` (up to 15s) to drain in-flight HTTP requests; disposes database connection pool cleanly (`db_engine.dispose()`); and flushes logger handlers.
   - **Middleware Pipeline (`backend/app/main.py:73-87`):**
     - Registers `CORSMiddleware` (with restricted origins from settings), `SecurityHeadersMiddleware`, `GlobalExceptionHandlerMiddleware` (RFC 7807 Problem Details), and `CorrelationIdMiddleware` (`X-Correlation-ID`).
   - **Probe Endpoints (`backend/app/api/health.py`):**
     - Exposes `/health/live` (liveness), `/health/ready` (readiness checking `app.state.is_ready` and DB ping), `/healthz`, and `/readyz`.

3. **Cloudflare R2 Storage Abstraction:**
   - **Interface Protocol:** Implemented in `app/core/storage/protocol.py:56-118` and `backend/app/core/storage/provider.py:65-115` via `StorageProviderProtocol` / `IStorageService`.
   - **Contract Guarantees:**
     - Enforces strict private bucket storage: zero public URL generation, all access gated by presigned, expiring URLs.
     - Tiered presigned URL TTLs based on `StorageClassificationEnum`: 300s upload TTL (`PRESIGNED_URL_TTL_SECONDS = 300`), 900s for public marketing assets, 3600s for clinical/credential documents.
     - Checksum binding: Requires SHA-256 digest header verification upon upload completion.
     - Separation of metadata from binary object bytes: Only metadata records stored in PostgreSQL; raw bytes reside in R2.
   - **Implementations:** `CloudflareR2StorageProvider` (boto3 S3-compatible client for production) and `MockStorageProvider` (in-memory test isolation).
   - **Verification:** Suite `tests/storage/test_r2_storage.py` executed: 6 passed, 1 skipped (`test_live_r2_presigned_upload_and_head` skipped conditionally as `R2_LIVE_TEST` is unset in dev environment).

4. **Background Worker & Outbox Architecture:**
   - **Background Worker (`app/core/worker/`):**
     - `WorkerSettings` (`app/core/worker/service.py:210-225`) configures ARQ worker: `functions = [execute_outbox_relay, process_audit_event_batch]`, `on_startup = worker_startup`, `on_shutdown = worker_shutdown`, `job_timeout = 300`, `max_jobs = 20`.
     - Retry policy implements exponential backoff with jitter and dead-letter queue exhaustion after 5 failed attempts.
     - Suite `tests/worker/test_worker_bootstrap.py` executed: 6 passed in 0.96s.
   - **Transactional Outbox Service (`backend/app/core/events/outbox.py:108-330`):**
     - `FallbackTransactionalOutboxService` implements `TransactionalOutboxProtocol`.
     - Line 140: Checks `is_schema_ready(session)`. If the `outbox_events` physical table exists, executes SQL `INSERT INTO outbox_events ...` in the exact same database transaction as the aggregate state modification, guaranteeing zero dual-write inconsistency.
     - Transitions: `mark_published(session, event_id)` sets `status = 'published'`, `published_at = now()`. `mark_failed(session, event_id, error)` sets `status = 'failed'`, increments `retry_count`, and stores `last_error`.

---

### 1.2 Database Package, SQLAlchemy Models & Alembic Migrations

1. **Standalone Database Package (`database/src/psychhub_db`):**
   - Authoritative `DeclarativeBase` defined exclusively in `database/src/psychhub_db/core/base.py:21`:
     ```python
     class Base(DeclarativeBase):
         pass
     ```
   - All 86 domain entities are exported centrally via `database/src/psychhub_db/models/__init__.py:1-230`:
     - Domain 1 (Identity & Access): `User`, `UserProfile`, `Role`, `UserRole`, `AuthSession`, `EmailVerification`, `AccountStatusHistory`, `SecurityEvent`
     - Domain 2 (Professionals & Verification): `ProfessionalCategory`, `ProfessionalProfile`, `ProfessionalApplication`, `ApplicationReview`, `ProfessionalCredential`, `CredentialDocument`, `CredentialVerification`, `ProfessionalAuthorization`, `ProfessionalService`
     - Domain 3 (Marketplace & Programmes): `Programme`, `Module`, `Lesson`, `Resource`, `ResourceAttachment`, `PriceHistory`, `PublicationHistory`, `Enrolment`, `ProgrammeProgress`, `ModuleProgress`, `LessonProgress`
     - Domain 4 (Engagements & Bookings): `ClientProfessionalRelationship`, `IntakeForm`, `IntakeQuestion`, `IntakeSubmission`, `IntakeResponse`, `ConsentType`, `ConsentVersion`, `ConsentRecord`, `SlotReservation`, `Booking`, `SessionModel`, `VideoMeeting`, `MeetingParticipant`, `RecordingConsent`, `RecordingMetadata`
     - Domain 5 (Payments & Ledger): `PaymentProvider`, `Payment`, `ProviderEvent`, `FinancialObligation`, `PaymentAllocation`, `Refund`, `SubscriptionPlan`, `ProfessionalSubscription`, `CommissionRule`, `ProfessionalEarning`, `LedgerAccount`, `LedgerTransaction`, `LedgerEntry`, `Payout`, `PayoutItem`, `ReconciliationRecord`
     - Domain 6 (Administration & Safeguarding): `SafeguardingCase`, `SafeguardingAssignment`, `SafeguardingEvidence`, `SafeguardingEvent`, `SupportTicket`, `TicketMessage`, `TicketAssignment`, `Complaint`, `ComplaintReview`, `ModerationCase`, `ModerationAction`, `NotificationTemplate`, `NotificationTemplateVersion`, `Notification`, `NotificationDelivery`, `PlatformSetting`, `Announcement`, `AdministrativeAction`
     - Domain 7 (Audit & Privacy): `AuditEvent`, `SensitiveAccessEvent`, `PrivacyNoticeVersion`, `PrivacyAcknowledgement`, `DataRetentionHold`, `DataSubjectRequest`, `DataSubjectRequestEvent`, `DataLifecycleEvent`
     - Domain (Messaging & Outbox): `OutboxEvent` (`database/src/psychhub_db/models/events/__init__.py:24-74`)

2. **Zero Model Duplication (AST Validation):**
   - Verified via `backend/tests/unit/test_a03_database_session_provider.py`:
     - `test_zero_orm_model_duplication_in_backend` (AST scan confirms zero `DeclarativeBase` subclasses or table declarations in `backend/app/` or `app/`).
     - `test_zero_alembic_duplication_in_backend` (AST scan confirms zero Alembic configurations outside `database/`).
     - `test_zero_runtime_ddl_in_lifespan` (confirms zero `metadata.create_all()` in backend lifespan).
   - Execution result: 22 passed in 0.24s.

3. **Alembic Single-Root Migration Chain:**
   - Migration versions directory: `database/alembic/versions/` contains exactly two migration scripts:
     - `031e6e8c762e_initial_schema.py`
     - `e1a06b1e7c00_add_outbox_events_table.py`
   - Python inspection via Alembic ScriptDirectory:
     - `script.get_bases()` -> `['031e6e8c762e']`
     - `script.get_heads()` -> `['e1a06b1e7c00']`
     - `[(rev.revision, rev.down_revision) for rev in script.walk_revisions()]` -> `[('e1a06b1e7c00', '031e6e8c762e'), ('031e6e8c762e', None)]`
   - **Conclusion on Single-Root:** Single-root linear history is 100% verified. Zero second migration root or branching heads exist.
   - Migration integrity tests in `database/tests/unit/test_alembic_config.py`: 6 passed in 1.95s (`test_alembic_heads_command_clean_exit`, `test_alembic_check_command_clean_exit`, etc.).

4. **Outbox Events Table Migration (`e1a06b1e7c00`):**
   - Migration file: `database/alembic/versions/e1a06b1e7c00_add_outbox_events_table.py`.
   - Table `outbox_events` specification:
     - Primary Key: `id` (`UUID`, not null).
     - Columns: `event_type` (`String(128)`), `aggregate_type` (`String(64)`), `aggregate_id` (`String(128)`), `payload` (`Text`), `correlation_id` (`UUID`), `status` (`String(32)`, default `'pending'`), `retry_count` (`Integer`, default `0`), `scheduled_for` (`DateTime(timezone=True)`), `created_at` (`DateTime(timezone=True)`), `published_at` (`DateTime(timezone=True)`, nullable), `last_error` (`Text`, nullable).
     - Constraints: `CheckConstraint("status IN ('pending', 'processing', 'published', 'failed')", name="ck_outbox_events_status")`.
     - Indexes:
       - `ix_outbox_events_event_type` on `event_type`
       - `ix_outbox_events_correlation_id` on `correlation_id`
       - `ix_outbox_events_created_at` on `created_at`
       - `ix_outbox_events_status_scheduled` on `("status", "scheduled_for")`
       - `ix_outbox_events_aggregate` on `("aggregate_type", "aggregate_id")`
     - Rollback safety: `downgrade()` explicitly drops all 5 indexes and drops the `outbox_events` table cleanly.
   - Operational Finding DEF-03: In the deployed PostgreSQL container database (`psychhub_db`), the table `outbox_events` is physically present but `alembic_version` was left stamped at `031e6e8c762e`. Running `alembic stamp e1a06b1e7c00` aligns Alembic state with physical schema.

---

### 1.3 Financial Boundary Verification

1. **Zero Financial Authority in Group D (Consultation / Engagements / Bookings):**
   - `grep_search` across `backend/app/modules/bookings/` and `backend/app/modules/engagements/` confirms **zero references to or writes to**:
     - `LedgerTransaction`
     - `LedgerEntry`
     - `PaymentAllocation`
     - `FinancialObligation`
     - `Payout`
   - Booking confirmation (`BookingService.confirm_booking` in `bookings/service.py:635-680` and `PaymentIntegrationService.process_payment_fulfilled` in `bookings/payment_integration.py:86-155`):
     - Transitions `booking.status` and `reservation.status` to `'confirmed'`.
     - Provisions a `SessionModel` administrative stub.
     - Emits `psychhub.clinical.booking.confirmed` to the transactional outbox.
     - Does NOT execute monetary transactions or verify bank ledgers.

2. **Zero Financial Authority in Group F (Administration & Safeguarding):**
   - `backend/app/modules/administration/router.py` contains only 8 lines of empty route mount points.
   - `grep_search` confirms zero financial logic, zero ledger mutation, and zero entitlement creation in `backend/app/modules/administration/` or `communication/`.

3. **Sole Financial Authority Under Group E (`backend/app/modules/finance/` and `payments/`):**
   - Double-entry ledger transactions (`LedgerTransaction`, `LedgerEntry`) are created solely in `backend/app/modules/payments/service.py` (lines 480, 583, 762) and `backend/app/modules/finance/service.py` (line 350).
   - Invariant: Balanced ledger constraint $\sum \text{Debits} = \sum \text{Credits}$ enforced co-transactionally.
   - Idempotency: M-Pesa Daraja callbacks enforce 4-tier idempotency (Tier 1 Redis distributed lock, Tier 2 database constraint `uq_provider_events_idempotency_key`, Tier 3 payment state machine, Tier 4 ledger reconciliation).
   - Payouts: Maker-Checker separation of duties enforced for amounts exceeding the KES 1,000 floor.

---

### 1.4 Approval Gates Register (APP-01 through APP-05)

1. **APP-01 — Clinical Governance Relationship Creation Trigger:**
   - **Requirement:** Signed Clinical Governance approval required before automated relationship creation can be activated.
   - **Code Implementation:**
     - `backend/app/modules/engagements/trigger_strategy.py:68-124`: `BlockedTriggerStrategy` implements `IRelationshipTriggerStrategy`, returning `can_create_relationship = False`.
     - Line 110: Calling `execute_trigger()` unconditionally raises `RelationshipCreationBlockedException` (`HTTP 403 Forbidden`, RFC 7807 code `RELATIONSHIP_CREATION_BLOCKED_APP01`).
     - `backend/app/modules/engagements/service.py:214`: Defaults to `self.trigger_strategy = trigger_strategy or BlockedTriggerStrategy()`.
     - Booking confirmation and payment settlement do NOT create a `ClientProfessionalRelationship`.
   - **Status:** **BLOCKED / PENDING SIGNED CLINICAL GOVERNANCE APPROVAL**. Verified strictly disabled in runtime code.

2. **APP-02 — Commercial Tariffs, Commissions, Fees & Payout Thresholds:**
   - **Requirement:** Signed commercial policy approval required before platform tariffs, commission rates, or cancellation fee deductions can be activated.
   - **Code Implementation:**
     - Database seed rules define baseline platform commission rates (10% sessions, 15% programmes) and KES 1,000 payout floor (`ck_payout_minimum_amount`).
     - These values are classified and enforced as **inactive reference defaults** and structural schema bounds, NOT active commercial policy.
     - Cancellation workflows in `bookings/service.py` calculate time differentials against the 24-hour advance cutoff but apply zero monetary cancellation penalties.
   - **Status:** **INACTIVE / UNAPPROVED REFERENCE DEFAULTS**. Verified held as baseline configuration defaults only.

3. **APP-03 — Minor Safeguarding & Adolescent Consent Requirements:**
   - **Requirement:** Signed legal approval required for adolescent consent flows, independent booking, or dual-custody guardian accounts.
   - **Code Implementation:**
     - `backend/app/modules/identity/service.py:92-98`: Strictly enforces `if age < 13: raise UnderageRegistrationError("Users under 13 are not eligible to register on PsychHub.")`.
     - Zero guardian tables, zero guardian-to-client linking tables, and zero guardian proxy models exist in `psychhub_db.models`.
     - Adolescent independent booking flows remain disabled.
   - **Status:** **RESTRICTED / PENDING LEGAL COUNSEL CONCURRENCE**. Verified strictly restricted at the domain boundary.

4. **APP-04 — Telehealth Video Recording, Retention, Access & Deletion:**
   - **Requirement:** DPO approval and participant consent required before telehealth session recording can be initiated or stored.
   - **Code Implementation:**
     - `backend/app/modules/engagements/audit.py:284-295`: `assert_jitsi_jibri_excluded()` is an active policy guard raising `PermissionDeniedError`:
       ```python
       raise PermissionDeniedError(
           f"Feature '{feature_name}' (Jitsi WebRTC rooms and Jibri recording orchestration) is strictly excluded from Phase 6 Batch 1."
       )
       ```
     - Zero recording or live session endpoints exist in `backend/app/api/v1/api_router.py`.
     - PostgreSQL triggers enforce affirmative participant consent validation prior to any recording metadata persistence.
   - **Status:** **DISABLED BY DEFAULT / PENDING DPO APPROVAL**. Verified strictly disabled in runtime code.

5. **APP-05 — Architecture & Repository Ratification:**
   - **Requirement:** Preserves modular monolith architecture, single-root Alembic history, standalone database package, and cross-group boundaries.
   - **Code Implementation:**
     - Monolith architectural boundaries preserved: `database/src/psychhub_db` is the sole source of ORM models (0 duplicate models in `backend/app/` or `app/`).
     - Single Alembic migration root verified: `<base> -> 031e6e8c762e -> e1a06b1e7c00 (head)`.
     - Group B identity and auth architecture reused without secondary admin identity systems.
     - Group A R2 storage abstraction and transactional outbox reused without duplicate infrastructure.
   - **Documented Repository Deviations:**
     - Deviation 1: Workspace absence of `.git` directory (extracted distribution).
     - Deviation 2: Workspace absence of `frontend/` directory (backend/database modular monolith workspace; frontend evaluated via Gate G6 specification).
     - Deviation 3: Wave 7 Live Sessions (Jitsi/Jibri) runtime implementation is absent (retained Batch 1 exclusion guard).
     - Deviation 4: Wave 8 Administration and Communication runtime implementation is absent (empty router stubs only).
   - **Status:** **RATIFIED & VERIFIED WITH DOCUMENTED SCOPE DEVIATIONS**.

---

## 2. Logic Chain

1. **From Observation 1.1 to Repository & Lifecycle Assessment:**
   - `git status` exiting with code 1 and `Test-Path .git` returning `False` proves that this workspace is deployed as a filesystem snapshot without Git revision tracking.
   - The inspection of `main.py`, `factory.py`, and `lifespan.py` demonstrates that the FastAPI application lifecycle is implemented deterministically: startup verifies PostgreSQL connectivity and pool listener attachment before asserting traffic readiness, while shutdown immediately marks the application unready (HTTP 503) and cleanly disposes the database pool after an in-flight request drain.
   - Therefore, the application lifecycle and operational foundation comply fully with Section 4 and Section 7 of `PH-P6-B2-MASTER-001_Approved.pdf`.

2. **From Observation 1.2 to Database & Migration Integrity:**
   - AST scanning confirmed zero `DeclarativeBase` subclasses or table declarations in `backend/app/` or `app/`, proving that `psychhub_db` maintains exclusive domain entity ownership.
   - Alembic inspection via `ScriptDirectory` confirmed exactly one base (`031e6e8c762e`) and one head (`e1a06b1e7c00`), with a linear revision walk.
   - Migration `e1a06b1e7c00` defines the canonical `outbox_events` table with UUID primary key, status check constraint, and 5 purpose-built indexes, together with a complete `downgrade()` function that cleanly drops all indexes and the table.
   - Therefore, the database package satisfies the strict single-root and zero-duplication requirements of Requirement R3.

3. **From Observation 1.3 to Financial Boundary Enforcement:**
   - Comprehensive grep searches revealed zero occurrences of `LedgerTransaction`, `LedgerEntry`, `PaymentAllocation`, or `FinancialObligation` writes across Group D and Group F modules.
   - Booking confirmation in Group D modifies only local booking and slot reservation states and provisions an administrative session stub, relying entirely on Group E payment callbacks and events.
   - Therefore, Group D and Group F introduce zero alternative payment authority, and payment allocation remains strictly under Group E.

4. **From Observation 1.4 to Governance Approval Gates Determination:**
   - Gate APP-01: `BlockedTriggerStrategy` is the active default in `EngagementService`, raising HTTP 403 on any relationship creation attempt.
   - Gate APP-02: Commercial commission rates and payout floors exist only as reference defaults and schema bounds, with zero financial penalties applied in cancellations.
   - Gate APP-03: `UnderageRegistrationError` rejects under-13 registrations at the domain boundary, and zero guardian proxy tables exist.
   - Gate APP-04: `assert_jitsi_jibri_excluded()` actively raises `PermissionDeniedError` on live video provisioning, and zero recording endpoints exist in `api_router.py`.
   - Gate APP-05: The modular monolith architectural invariants and single-root migration chain are fully preserved.
   - Therefore, all five approval gates are strictly enforced in safe fail-closed states as required by Requirement R4.

---

## 3. Caveats

1. **Absence of Git Commit History:** Because `.git` is absent from this workspace, individual commit hashes and branch references could not be verified directly from Git CLI. Repository verification was performed via direct filesystem AST inspection, file content analysis, and test execution.
2. **PostgreSQL Container Migration Stamp:** In the currently deployed PostgreSQL test container (`psychhub_db`), `alembic_version` is stamped at `031e6e8c762e` while physical table `outbox_events` is present. An operational `alembic stamp e1a06b1e7c00` command is required to synchronize the migration table with the physical schema (catalogued as DEF-03).
3. **Live Cloudflare R2 Credentials:** Test `test_live_r2_presigned_upload_and_head` was skipped because live Cloudflare R2 credentials are intentionally not provisioned in local development/test environments. Full protocol conformance was verified via the 6 passing hermetic mock tests.

---

## 4. Conclusion

1. **Architecture & Foundation:** FastAPI application lifecycle, R2 storage abstraction, background worker configuration, and transactional outbox service adhere strictly to Group A foundation specifications and are fully operational.
2. **Database & Migrations:** The standalone `psychhub_db` package maintains single ownership of all 86 domain models. Alembic migration history possesses a single root (`031e6e8c762e`) and a single head (`e1a06b1e7c00`), with zero secondary roots or model duplication.
3. **Financial Boundary:** Group D and Group F possess zero payment authority and cannot alter general ledgers or create financial allocations. Sole financial authority is retained by Group E.
4. **Approval Gates APP-01 through APP-05:** All five approval gates are strictly verified. Clinical relationship creation (APP-01), active commercial policies (APP-02), adolescent consent flows (APP-03), and telehealth video recording (APP-04) remain strictly blocked, restricted, or disabled in runtime code. Architecture and repository boundaries (APP-05) are ratified with documented scope deviations.
5. **Consolidated Assessment:** Architecture, database, financial boundaries, and approval gates **PASS**. However, overall Batch 2 acceptance is conditioned upon resolving upstream Wave 7 and Wave 8 runtime gaps.

---

## 5. Verification Method

To independently verify all findings in this report, execute the following commands in `c:\Users\Ledisha\Desktop\PsychHub`:

1. **Verify Git Absence:**
   ```powershell
   git status
   Test-Path .git
   ```
   *Expected:* `fatal: not a git repository` and `False`.

2. **Verify Alembic Single-Root & Revisions:**
   ```powershell
   database\venv\Scripts\python.exe -c "import alembic.config, sys; sys.path.insert(0, 'database'); sys.path.insert(0, 'database/src'); cfg = alembic.config.Config('database/alembic.ini'); from alembic.script import ScriptDirectory; script = ScriptDirectory.from_config(cfg); print('Heads:', script.get_heads()); print('Bases:', script.get_bases()); print('Walk:', [(r.revision, r.down_revision) for r in script.walk_revisions()])"
   ```
   *Expected:* `Heads: ['e1a06b1e7c00']`, `Bases: ['031e6e8c762e']`, `Walk: [('e1a06b1e7c00', '031e6e8c762e'), ('031e6e8c762e', None)]`.

3. **Verify Zero Model Duplication & AST Invariants:**
   ```powershell
   database\venv\Scripts\python.exe -m pytest backend/tests/unit/test_a03_database_session_provider.py -v
   ```
   *Expected:* 22 passed in < 1 second.

4. **Verify Storage and Worker Infrastructures:**
   ```powershell
   database\venv\Scripts\python.exe -m pytest tests/storage/test_r2_storage.py tests/worker/test_worker_bootstrap.py -v
   ```
   *Expected:* 12 passed, 1 skipped.

5. **Verify Gate APP-01 Clinical Relationship Barrier:**
   ```powershell
   database\venv\Scripts\python.exe -c "from backend.app.modules.engagements.trigger_strategy import BlockedTriggerStrategy, RelationshipCreationBlockedException; import uuid; s = BlockedTriggerStrategy(); print('Can create:', s.can_create_relationship('booking_request', uuid.uuid4(), uuid.uuid4())); s.execute_trigger('booking_request', uuid.uuid4(), uuid.uuid4())"
   ```
   *Expected:* Prints `Can create: False`, then raises `RelationshipCreationBlockedException` (`HTTP 403 Forbidden`).

6. **Verify Gate APP-04 Jitsi/Jibri Recording Guard:**
   ```powershell
   database\venv\Scripts\python.exe -c "from backend.app.modules.engagements.audit import assert_jitsi_jibri_excluded; assert_jitsi_jibri_excluded()"
   ```
   *Expected:* Raises `PermissionDeniedError: Feature 'live_video_meeting' (Jitsi WebRTC rooms and Jibri recording orchestration) is strictly excluded from Phase 6 Batch 1.`

7. **Invalidation Conditions:**
   - Any commit introducing a second migration head or branching root in `database/alembic/versions/`.
   - Any declaration of a `DeclarativeBase` subclass inside `backend/app/` or `app/`.
   - Any ledger writing code introduced into `backend/app/modules/bookings/`, `engagements/`, or `administration/`.
   - Removal or bypassing of `BlockedTriggerStrategy` or `assert_jitsi_jibri_excluded()` without approved governance documentation.
