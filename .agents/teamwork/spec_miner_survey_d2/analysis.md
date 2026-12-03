# Cross-Group Specification & Contract Mining Analysis Report
**Document Identifier:** `PSYCHHUB-P6-GROUP-D-SURVEY-02`  
**Agent:** Spec Miner D-Survey-2 (Cross-Group Specification Miner)  
**Working Directory:** `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_survey_d2\`  
**Target Output Path:** `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_survey_d2\analysis.md`  
**Governing Documents:** Phase 5 Database Baseline (`psychhub-db`), Group A Frozen Contracts (`SPEC-BE-WS01-DEL-05`, `DEL-10`, `DEL-11`), Group E Specifications (`PSYCHHUB-P6-WS10-*`), Group F Consolidated Specifications (`PSYCHHUB-SPEC-BE-NOTIF-CATALOGUE`, `06_Safeguarding_*`, `08_Audit_*`), and Phase 6 Original Requirements.

---

## 1. Executive Summary & Scope of Investigation

This report provides an exhaustive, authoritative technical survey of the interfaces, contracts, database models, event schemas, security constraints, and testing frameworks established by **Groups A, B, E, F, and G** in the PsychHub workspace.

The core objective is to define the exact integration boundaries and interface contracts governing **Group D (BE-WS07 Therapist–Client Relationships & Intake, BE-WS08 Availability & Unified Booking, and BE-WS09 Live Sessions, Jitsi & Jibri R2 Recording)**.

### Architectural Core Invariants Identified:
1. **Strict Tripartite Lifecycle Isolation**: Booking state (`bookings.status`), Payment financial state (`payments.status`, `financial_obligations.status`), and Teleconsultation Session state (`sessions.session_status`) are strictly decoupled across distinct entities. Neither payments nor sessions are embedded into bookings.
2. **Zero-Binary PostgreSQL Storage**: In accordance with Group A and Phase 5 contracts, PostgreSQL stores metadata, foreign keys, checksums, and opaque URIs (`storage_ref`) only. Raw video binaries, audio, and intake document uploads flow directly between clients/Jibri and Cloudflare R2 via presigned PUT/GET URLs.
3. **Database-Level Concurrency Double-Booking Prevention**: Concurrency conflicts on slot reservation are prevented at the database level by PostgreSQL GiST exclusion constraint `ex_slot_reservations_no_overlap` on table `slot_reservations` using extension `btree_gist`. Application logic catches PostgreSQL error code `23P01` (`exclusion_violation`) and maps it to HTTP `409 Conflict`.
4. **Mandatory Non-Superadmin Row-Level Security (RLS)**: Client intake questionnaires (`intake_responses`) and sensitive safeguarding records are gated by PostgreSQL RESTRICTIVE RLS policies evaluated using transaction-local settings (`SET LOCAL app.current_user_id`, `SET LOCAL app.current_role`). Superadmin bypass is eliminated.
5. **Decoupled Asynchronous Inter-Module Integration**: All cross-boundary domain notifications and fulfilment events (e.g., `payment.fulfilled`, `booking.session.confirmed`, `clinical.intake.submitted`) are emitted via the PostgreSQL Transactional Outbox pattern (`outbox_events`), guaranteeing zero dual-write anomalies.

---

## 2. Features Discovered Table

| # | Category | Feature | Description | Inputs | Outputs | Error Behavior | Discovered Via |
|---|---|---|---|---|---|---|---|
| 1 | Group A: Storage | Provider-Independent Storage Protocol | Interface `IStorageService` defining presigned PUT, presigned GET, head_object, delete_object, copy_object, and streaming | `PresignedUploadRequest`, `PresignedDownloadRequest`, `storage_ref` | `PresignedUploadResponse`, `PresignedDownloadResponse`, `ObjectMetadataDTO` | `StorageObjectNotFoundError` (404), `StorageProviderException` (500) | `docs/specifications/wave1_group_a/shared_contract_catalogue.md` §10.4, `storage_abstraction_architecture_diagram.md` §5.1 |
| 2 | Group A: Storage | Presigned Upload with SHA-256 Checksum Binding | Client obtains presigned S3 PUT URL cryptographically binding `x-amz-checksum-sha256` and `Content-Type` for direct client-to-R2 upload | Classification, filename, MIME, size, SHA-256 hex | Upload URL, canonical `storage_ref`, mandatory headers, expiry | R2 rejects mismatch with HTTP 400 `InvalidDigest`; invalid MIME raises 422 `StorageValidationError` | `storage_abstraction_architecture_diagram.md` §5.2 |
| 3 | Group A: Storage | Tiered Presigned Download TTL | Short-lived signed GET URLs scaled to resource sensitivity: 5m (safeguarding), 10m (intake), 15m (credentials & recordings), 24h (public resources) | `storage_ref`, `requester_user_id`, `purpose_reason` (mandatory for safeguarding/intake) | Download URL, `expires_at`, `Content-Disposition: attachment` | Expired URL yields R2 403 `Request has expired`; missing reason yields 422 | `shared_contract_catalogue.md` §10.4, `storage_abstraction_architecture_diagram.md` §5.3 |
| 4 | Group A: Storage | Asynchronous Virus Scanning & Object Lifecycle | Two-phase upload confirmation (`confirm-upload`); background worker scans stream via ClamAV; transitions `pending_scan` -> `available` or `quarantined` | `storage_ref`, declared MIME | Updated status in `storage_objects`, security incident event if infected | Infected file relocated to isolated quarantine bucket; download blocked | `storage_abstraction_architecture_diagram.md` §5.4 |
| 5 | Group A: Storage | Two-Phase Decoupled Deletion & Legal Hold Override | Safe deletion using transactional outbox (`storage.object.purge`) and worker S3 delete; blocked if active hold exists in `data_retention_holds` | `storage_ref`, `requested_by_user_id`, `reason` | `202 Accepted`, status -> `deletion_pending` -> `deleted` | Active legal hold raises HTTP 409 Conflict (`LEGAL_HOLD_ACTIVE`) | `storage_abstraction_architecture_diagram.md` §5.6 |
| 6 | Group A: Database | Transaction-Local RLS Context Propagation | FastAPI dependency `get_rls_db` sets transaction-local GUCs (`app.current_user_id`, `app.current_role`) via `set_config(..., is_local=true)` | `user_id`, `role`, `tenant_id` | Scoped SQLAlchemy `Session` with active RLS | Connection checkout/checkin automatically executes `RESET ALL` to prevent pool leakage | `shared_contract_catalogue.md` §10.1, `database/src/psychhub_db/security/apply_rls.py` |
| 7 | Group A: Database | Read-Only Transaction Enforcement | Sessions opened with `read_only=True` issue `SET TRANSACTION READ ONLY` | `read_only=True` flag | Read-only transactional session | DML attempts (`INSERT`/`UPDATE`/`DELETE`) trigger PostgreSQL error 25006 | `shared_contract_catalogue.md` §10.1 |
| 8 | Group A: API | Standard Uniform API Envelopes | Standardized REST response wrappers: `StandardResponse[T]` for single items, `PaginatedResponse[T]` for collections, `ErrorResponse` for 4xx/5xx | Data payload, pagination metadata, correlation ID | JSON with `meta`, `data` or `items` + `pagination` | Handled via global exception handler masking SQL in production | `shared_contract_catalogue.md` §10.3 |
| 9 | Group A: Auth | Authenticated Principal Dependency Injection | Decoupled user identity container `AuthenticatedPrincipal` with role/permission guard factories (`require_roles`, `require_permissions`) | Bearer token / session cookie (`psychhub_session`) | `AuthenticatedPrincipal(id, email, roles, permissions, is_active)` | Missing/invalid token raises 401; missing role raises 403; suspended account raises 403 | `shared_contract_catalogue.md` §10.2 |
| 10 | Group A: Events | Transactional Outbox Pattern | Inter-module messaging via atomic persistence of `DomainEventEnvelope[T]` into database table `outbox_events` | `session`, `DomainEventEnvelope` | Outbox row persisted in caller's transaction | Rollback of business transaction rolls back outbox event simultaneously | `shared_contract_catalogue.md` §10.6 |
| 11 | Group A: Jobs | Background Task Execution with Idempotency Key | Async task queuing via ARQ/Redis with deterministic `job_id`, `JobRetryPolicy`, exponential backoff, and DLQ | `JobSubmission(job_name, job_id, payload, priority, retry_policy)` | Assigned `job_id`, execution status | Retries exhausted transitions job to `dead_lettered` and alerts on-call | `shared_contract_catalogue.md` §10.7 |
| 12 | Group B: Identity | Central User Account & Status Lifecycle | User entity with email normalization, password hashing, failed attempt tracking, and 30-min lockout after 5 failures | Email, password, phone | User record (`users`) with status `pending_verification` -> `active` | 5 failed logins triggers account lockout (`locked_until`); duplicate email raises 409 | `database/src/psychhub_db/models/identity/__init__.py` |
| 13 | Group B: Identity | Professional Profile & Service Catalogue | Professional directory profile linked 1:1 to User; defines hourly rates, duration, and list of `ProfessionalService` offerings | Profile fields, hourly rate, services | `ProfessionalProfile`, `ProfessionalService` | Price < 0 or duration <= 0 violates check constraints `ck_pro_service_*` | `database/src/psychhub_db/models/professionals/__init__.py` |
| 14 | Group B: Authz | Role Hierarchy & System Roles | System roles: `client`, `professional`, `admin`, `supervisor`, `safeguarding_lead`, `safeguarding_officer`, `financial_controller`, `moderator` | Role assignment via `user_roles` | Granular role authorization | Unauthorized access rejected at route guard (`403 Forbidden`) | `database/src/psychhub_db/models/identity/__init__.py`, `roles.sql` |
| 15 | Group B: Authz | Clinical Intake Response RLS Policy | RESTRICTIVE RLS policy on `intake_responses` isolating records to submitting client, assigned active therapist, or superadmin | `app.current_user_id`, `app.current_role` | Permitted rows returned | Non-authorized users receive exactly 0 rows (no leakage of existence) | `database/src/psychhub_db/security/apply_rls.py`, `tests/security/test_rls_isolation.py` |
| 16 | Group B: Authz | Consent Record Auditability & RLS | RESTRICTIVE RLS policy on `consent_records` isolating consent history to the user themselves or compliance/superadmin | `app.current_user_id`, `app.current_role` | Permitted consent rows | Unauthorized queries return 0 rows | `database/src/psychhub_db/security/apply_rls.py` |
| 17 | Group E: Finance | Strict Booking vs. Payment Decoupling | Booking and payment states are completely independent entities connected only via `FinancialObligation` and `PaymentAllocation` | Target entity (`booking`), amount, due date | `FinancialObligation`, `PaymentAllocation`, `Payment` | Direct FKs between payments and bookings are strictly prohibited | `docs/specifications/phase6/group_e/payment_lifecycle_diagram.md` §1, `financial_obligation_and_allocation_model.md` |
| 18 | Group E: Finance | Slot Reservation Expiration TTL | 15-minute reservation TTL (`due_date = created_at + 15m`). If unpaid, obligation cancels and slot reservation releases | Reservation timestamp | Status transition: `reserved` -> `expired` / `released` | Payment arriving after TTL becomes `unallocated_payment` flagged for refund | `payment_lifecycle_diagram.md` §5.1, `financial_obligation_and_allocation_model.md` §5.3 |
| 19 | Group E: Finance | Fulfilment Signaling via `payment.fulfilled` | Payment allocation settling obligation emits `payment.fulfilled` CloudEvent; Group D consumes event to confirm booking | Settled payment & obligation | CloudEvent `payment.fulfilled(target_type='booking', target_id=booking_id)` | Failure in downstream consumer retried via idempotent outbox poller | `financial_obligation_and_allocation_model.md` §6 |
| 20 | Group E: Finance | Double-Entry Balanced Ledger Posting | Every financial movement posts balanced debits and credits; enforced by database trigger `check_ledger_transaction_balance()` | Ledger transaction and entries | Balanced entries in `finance.ledger_entries` | Debits != Credits raises PostgreSQL trigger exception and aborts transaction | `docs/specifications/wave1_group_a/group_b_f_dependency_and_integration_guide.md` §5, `031e6e8c762e_initial_schema.py` |
| 21 | Group F: Ops | Clinical Notification Events | 5 clinical notifications in catalogue: `booking_confirmed`, `session_reminder_24h`, `session_reminder_1h`, `intake_submitted_alert`, `safeguarding_alert` | Domain event payloads | Multi-channel dispatch (`email`, `sms`, `in_app`, `push`) | Critical alerts bypass quiet hours and user toggles unconditionally | `docs/specifications/wave1_group_f/07_Notification_Catalogue_and_Event_Mapping.md` §3.2 |
| 22 | Group F: Ops | Immutable Audit Event Logging | Append-only logging to `audit_events`; database trigger blocks UPDATE and DELETE | `AuditEventEnvelope` | Audit record persisted | SQL UPDATE or DELETE triggers database trigger exception | `shared_contract_catalogue.md` §10.5, `08_Audit_Event_Architecture.md` |
| 23 | Group F: Ops | Sensitive Access Logging with Mandatory Reason | Clinical intake, safeguarding evidence, and session recording access logged to `sensitive_access_events` with mandatory `access_reason` (min 10 chars) | `SensitiveAccessEventEnvelope` | Access audit log row | Empty reason raises 422 Unprocessable Entity; clinical notes in metadata blocked | `shared_contract_catalogue.md` §10.5, `09_Sensitive_Access_Logging_Specification.md` |
| 24 | Group F: Ops | Safeguarding Zero-Trust RLS & Blind Escalation | Safeguarding cases restricted to assigned officers/leads via RLS; support tickets blind-escalated without leaving clinical narrative in support | Ticket ID, risk category, narrative | Isolated `safeguarding_cases` row, closed/sanitized support ticket | Non-safeguarding staff receive 0 rows upon querying safeguarding tables | `docs/specifications/wave1_group_f/06_Safeguarding_Access_and_Escalation_Model.md` |
| 25 | Group F: Ops | Data Retention Legal Holds | Statutory hold placed on records (`data_retention_holds`) during active safeguarding, litigation, or regulatory inquiries | `target_entity_id`, `hold_type`, `hold_reason` | Active hold record | GDPR / DPA erasure requests rejected with HTTP 409 Conflict | `06_Safeguarding_Access_and_Escalation_Model.md` §3.3, `storage_abstraction_architecture_diagram.md` §5.6 |
| 26 | Group G: QA | PostgreSQL GiST Exclusion Constraint Verification | PostgreSQL-native verification of `ex_slot_reservations_no_overlap` on `slot_reservations` using `btree_gist` extension | Overlapping time intervals for same professional | Error 23P01 (`exclusion_violation`) | SQLite silently allows overlap; SQLite tests explicitly rejected for concurrency proof | `database/tests/concurrency/test_booking_slot_exclusion.py`, Alembic `031e6e8c762e_initial_schema.py` |
| 27 | Group G: QA | Transactional Test Isolation Harness | `db_session` fixture uses connection savepoints and automatic rollback; `transaction_context` manages transaction-local RLS simulation | Test case execution | Clean database state after each test | Context leak prevention asserts GUC is null on subsequent connection | `database/tests/conftest.py`, `tests/security/test_rls_isolation.py` |

---

## 3. Edge Cases Discovered Table

| # | Feature | Input / Condition | Observed / Documented Behavior |
|---|---|---|---|
| 1 | Double-Booking Prevention | Client 2 requests reservation `[10:30, 11:30)` while Client 1 holds active reservation `[10:00, 11:00)` for same therapist | PostgreSQL raises GiST exclusion constraint error `23P01` (`ex_slot_reservations_no_overlap`). Backend rolls back transaction and returns HTTP `409 Conflict` with code `SLOT_ALREADY_RESERVED`. |
| 2 | Back-to-Back Slot Reservation | Client 1 reserves `[10:00, 11:00)` and Client 2 reserves `[11:00, 12:00)` for same therapist | Half-open intervals `[start, end)` do not overlap at boundary points (`11:00`). Both reservations succeed without collision. |
| 3 | Concurrent Slots for Different Therapists | Client 1 and Client 2 reserve identical time window `[10:00, 11:00)` for different therapists | GiST exclusion index predicates on `professional_profile_id WITH =`. Both reservations succeed concurrently. |
| 4 | Stale Reservation Expiration | Slot reserved at $T_0$, no payment completed by $T_0 + 15\text{m}$ | Background sweeper or reservation check flips status from `reserved` to `expired`. Exclusion constraint predicate `WHERE (status IN ('reserved', 'confirmed'))` stops matching; slot becomes immediately available for other clients. |
| 5 | Late Payment on Expired Slot | Client pays M-Pesa prompt after 15-minute TTL; obligation already marked `cancelled` | Payment transitions to `completed` in gateway records, but allocation fails to attach to cancelled obligation. Payment is marked `unallocated_payment` and routed to clearing variance queue for automatic M-Pesa B2C refund or wallet credit. |
| 6 | Partial Payment Callback | Client sends manual M-Pesa transfer of KES 1,800 for a KES 2,000 session | Allocation records KES 1,800; obligation status becomes `partially_paid`. Booking remains unconfirmed. Client notified of KES 200 deficit. Booking slot held for grace period before release if unpaid. |
| 7 | Excess Overpayment Callback | Client transfers KES 3,500 for a KES 3,000 session | KES 3,000 is allocated to satisfy target obligation (`status = 'paid'`); booking is confirmed. The surplus KES 500 is credited to `Customer Unearned Revenue / Escrow` as unallocated client credit. |
| 8 | Tampered Checksum on Binary Upload | Client negotiates presigned PUT URL with declared SHA-256 hash $H_1$, but uploads binary bytes hashing to $H_2$ | Cloudflare R2 compares received stream hash against signed `x-amz-checksum-sha256` header; rejects transfer with HTTP 400 `InvalidDigest` / `SignatureDoesNotMatch`. Object never enters production store. |
| 9 | Upload MIME Header Spoofing | Attacker uploads Windows PE `.exe` executable renamed to `intake_assessment.pdf` | Upload succeeds to S3; client confirms upload; ARQ virus scanner worker inspects first 32 magic bytes. Initial bytes `4D 5A` (`MZ`) contradict declared MIME `application/pdf` (`%PDF-`). Object is instantly moved to isolated quarantine bucket and security alert emitted. |
| 10 | Recording Playback without Consent | Therapist attempts download of session recording where Client's `recording_consents` record is missing or `decision = 'denied'` | API route dependency evaluates consent prerequisites. Fails authorization with HTTP 403 Forbidden. Download URL is not generated. |
| 11 | Recording Failure during Live Session | Jibri recording process crashes midway through a 50-minute session; no MP4 file is written to R2 | In accordance with Group D mandatory restrictions, recording failure does NOT invalidate the completed session. `sessions.session_status` transitions to `completed`; `recordings.recording_status` is marked `failed`; therapist and client still receive attendance credit. |
| 12 | Safeguarding Evidence Erasure Attempt | Accused practitioner submits Kenya DPA Section 40 "Right to Erasure" request covering all records | Background DSR processor inspects `data_retention_holds`. Finds active `safeguarding_hold` linked to the practitioner. Erasure request is rejected with HTTP 409 Conflict (`LEGAL_HOLD_ACTIVE`). |
| 13 | RLS Context Omission on Pooled Connection | API handler acquires database connection from pool but omits `get_rls_db` dependency (no `SET LOCAL`) | Restrictive RLS policies on `intake_responses` and `safeguarding_cases` evaluate `current_setting('app.current_user_id', true)` to `NULL` or empty string. Query safely returns 0 rows (fail-secure default). |
| 14 | Cross-Connection Pool GUC Leakage | Transaction 1 sets `app.current_user_id = X` and completes. Connection is returned to `QueuePool`. Transaction 2 checks out connection without setting user | Connection pool event listeners execute `RESET ALL` on connection checkin/checkout. Transaction 2 reads null setting; zero cross-tenant context leakage. |
| 15 | Unbalanced Ledger Transaction | Payment allocation attempts to post DEBIT of KES 3,000 to Cash and CREDIT of KES 2,500 to Revenue | PostgreSQL trigger `check_ledger_transaction_balance()` evaluates `SUM(debit) != SUM(credit)`. Trigger raises exception; entire transaction rolls back; no unbalanced ledger state can ever persist. |

---

## 4. Group A: Storage, Database, API & Security Contracts

### 4.1 Storage Contracts (`contracts.storage.provider.v1`, `SPEC-BE-WS01-DEL-05`)
- **Cloudflare R2 Bucket Topology**:
  - Production Private Bucket: `psychhub-production-media` (Zero public read access; all access via presigned URLs).
  - Isolated Quarantine Bucket: `psychhub-quarantine-isolated` (Air-gapped bucket for malware or spoofed uploads).
  - Public CDN Domain: `media.psychhub.co.ke` (Read-only edge caching for public wellness psychoeducational content).
- **Canonical Storage Reference URI Syntax**:
  ```text
  r2://<bucket-name>/<classification-namespace>/<entity-id>/<object-uuid>.<extension>
  ```
  - For Group D Session Recordings:
    `r2://psychhub-production-media/session_recording/<session_id>/<recording_uuid>.mp4`
  - For Group D Clinical Intake Documents:
    `r2://psychhub-production-media/clinical_intake/<relationship_id>/<intake_uuid>.pdf`
- **Presigned Upload Protocol (PUT)**:
  - Direct client-to-R2 data path completely bypassing FastAPI server memory.
  - S3 Signature Version 4 (`s3v4`), regional endpoint `auto`, path-style addressing (`https://<account_id>.r2.cloudflarestorage.com/<bucket>/<key>`).
  - Cryptographic binding: Request MUST supply `x-amz-checksum-sha256` (base64 of hex SHA-256) and `Content-Type`.
  - Max file size for `session_recording`: **500 MB (524,288,000 bytes)**.
  - Max file size for `clinical_intake`: **20 MB (20,971,520 bytes)**.
  - Upload URL TTL: 30 minutes (1800s) for recordings; 10 minutes (600s) for intake documents.
- **Tiered Presigned Download Protocol (GET)**:
  - Download TTL for `session_recording`: **15 minutes (900 seconds)** with `ResponseContentDisposition: attachment`.
  - Download TTL for `clinical_intake`: **10 minutes (600 seconds)** with `ResponseContentDisposition: attachment`.
  - Mandatory audit logging: Every generation of a download URL for recordings or intake documents writes an immutable event to `sensitive_access_events`.
- **Zero-Binary PostgreSQL Storage Constraint**:
  - The database table `recordings` (and operational registry `storage_objects`) stores only scalar metadata: `storage_ref`, `file_size_bytes`, `duration_seconds`, `mime_type`, `sha256_checksum`, `recording_status`.
  - Storing binaries (`BYTEA` or `LargeBinary`) in PostgreSQL is strictly prohibited.
- **Two-Phase Decoupled Deletion**:
  - Soft-delete marks record `deletion_pending` in `storage_objects` and inserts `storage.object.purge` event into `outbox_events` in the same transaction.
  - Asynchronous worker calls S3 `delete_object` and marks status `deleted`.
  - Legal hold check against `data_retention_holds` blocks deletion with HTTP `409 Conflict` if an active hold exists.
  - Statutory retention: 7 years for psychotherapy session recordings and clinical notes (KMPDC regulations).

### 4.2 Database Standards & Multi-Tenant RLS (`contracts.database.session.v1`, `psychhub_db`)
- **Primary Keys**: Universally `UUID(as_uuid=True)`, generated via `default=uuid.uuid4`.
- **Standard Audit Timestamps**: `created_at` (TIMESTAMPTZ default UTC), `updated_at` (TIMESTAMPTZ default UTC, onupdate UTC).
- **Row-Level Security (RLS)**:
  - Enabled on `intake_responses`, `consent_records`, `safeguarding_cases`, `safeguarding_evidence`, and `credential_documents`.
  - Enforced via `FORCE ROW LEVEL SECURITY` (applies even to table owners).
  - Runtime application user `db_app` is created with `NOBYPASSRLS`.
- **Transaction-Local Setting Propagation**:
  - Executed within active transaction:
    ```sql
    SELECT set_config('app.current_user_id', :user_id, true);
    SELECT set_config('app.current_role', :role, true);
    SELECT set_config('app.current_tenant_id', :tenant_id, true);
    ```
  - Parameter `is_local=true` guarantees GUCs revert immediately on COMMIT or ROLLBACK.
  - Connection pool listeners on `QueuePool` execute `RESET ALL` upon checkin/checkout.

### 4.3 Base API Conventions & Envelope Standards (`contracts.api.response_conventions.v1`)
- **OpenAPI 3.1 Compliance**: Strict schemas, typed Pydantic v2 models.
- **Single-Resource Envelope**:
  ```json
  {
    "meta": {
      "correlation_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
      "timestamp": "2026-11-10T18:40:00Z",
      "status_code": 200
    },
    "data": { ... }
  }
  ```
- **Paginated Collection Envelope**:
  ```json
  {
    "meta": { "correlation_id": "...", "timestamp": "...", "status_code": 200 },
    "pagination": {
      "page": 1,
      "page_size": 20,
      "total_items": 105,
      "total_pages": 6,
      "has_next": true,
      "has_prev": false
    },
    "items": [ ... ]
  }
  ```
  - Pagination parameters: `page >= 1` (default 1), `page_size >= 1, <= 100` (default 20). Offset = `(page - 1) * page_size`.
- **Error Envelope (RFC 7807 Compliant)**:
  ```json
  {
    "meta": { "correlation_id": "...", "timestamp": "...", "status_code": 409 },
    "error_code": "SLOT_ALREADY_RESERVED",
    "message": "The selected appointment time is no longer available. Please select another slot.",
    "details": [
      { "field": "start_time", "message": "Overlaps with an active reservation", "code": "EXCLUSION_CONFLICT" }
    ]
  }
  ```
- **Standard Error Codes**: `RESOURCE_NOT_FOUND` (404), `VALIDATION_FAILED` (422), `CONFLICT` (409), `BUSINESS_RULE_VIOLATION` (400), `UNAUTHORIZED` (401), `FORBIDDEN` (403), `INTERNAL_SERVER_ERROR` (500).

### 4.4 Security Contracts & Authenticated Principal DI (`contracts.auth.principal.v1`)
- **AuthenticatedPrincipal Model**:
  - `id`: UUID (matches `users.id`)
  - `email`: str
  - `account_status`: `AccountStatusEnum` (`pending_verification`, `active`, `suspended`, `deactivated`)
  - `roles`: `List[str]`
  - `permissions`: `Set[str]`
  - `is_email_verified`: bool
  - `is_phone_verified`: bool
  - `current_session_id`: Optional[UUID]
- **Guard Dependencies**:
  - `require_active_principal()`
  - `require_roles(["client"])` / `require_roles(["professional"])`
  - `require_ownership_or_roles(...)`
- **Session Authentication**: Cookie `psychhub_session`, 7-day duration, ES256/HS256 tokens.

### 4.5 Domain Events & Transactional Outbox Relay (`contracts.events.domain.v1`)
- **Standard Outbox Event Envelope**:
  ```python
  class DomainEventEnvelope(BaseModel, Generic[T]):
      event_id: UUID = Field(default_factory=uuid4)
      event_type: str # Dot-notated name, e.g. "booking.session.confirmed"
      version: str = "1.0.0"
      producer_module: str # e.g. "bookings", "clinical"
      occurred_at: datetime
      correlation_id: UUID
      causation_id: Optional[UUID] = None
      data: T
  ```
- **Transactional Persistence**: Emitted via `publisher.publish_transactional(session, event)`, inserting into table `outbox_events` in the caller's active database transaction. Eliminates distributed dual-write failure.

### 4.6 Background Jobs (`contracts.jobs.background.v1`)
- ARQ Redis worker integration (`psychhub_jobs`).
- Deterministic idempotency key: `job_id` (e.g. `reap-slot-reservation-{reservation_id}`).
- Exponential backoff retry policy (`JobRetryPolicy(max_retries=3, backoff_base_seconds=10)`).
- Fatal retries routed to Dead-Letter Queue (DLQ).

---

## 5. Group B: Identity, Profiles & Access Control

### 5.1 Identity Models & User Accounts (`psychhub_db.models.identity`)
- **`users` Table**:
  - `id`: UUID (PK)
  - `email`: VARCHAR(255) (Unique, lowercase validated via `@validates("email")`, functional index `ix_users_lower_email`)
  - `password_hash`: VARCHAR(255)
  - `account_status`: VARCHAR(32) (`ck_user_status`: `pending_verification`, `active`, `suspended`, `deactivated`)
  - `email_verified`: BOOLEAN (default False)
  - `phone_number`: VARCHAR(32) (nullable)
  - `phone_verified`: BOOLEAN (default False)
  - `failed_login_attempts`: INTEGER (default 0; triggers lockout at $\ge 5$)
  - `locked_until`: TIMESTAMPTZ (30-minute lock window)
- **`user_profiles` Table**:
  - `id`: UUID (PK)
  - `user_id`: UUID (FK -> `users.id`, unique, ondelete CASCADE)
  - `first_name`: VARCHAR(100), `last_name`: VARCHAR(100), `display_name`: VARCHAR(100)
  - `timezone`: VARCHAR(64) (default `'Africa/Nairobi'`)
  - `locale`: VARCHAR(10) (default `'en'`)

### 5.2 Professional Profiles & Services (`psychhub_db.models.professionals`)
- **`professional_profiles` Table**:
  - `id`: UUID (PK) — **Crucial Distinction**: Group D bookings and slot reservations link to `professional_profile_id` (`professional_profiles.id`), NOT `users.id`!
  - `user_id`: UUID (FK -> `users.id`, unique, ondelete CASCADE) — Links professional profile to identity.
  - `professional_title`: VARCHAR(128) (e.g. "Licensed Clinical Psychologist")
  - `bio`: TEXT
  - `consultation_duration_minutes`: INTEGER (default 60)
  - `default_hourly_rate`: NUMERIC(12, 2)
  - `currency`: VARCHAR(3) (default `'KES'`)
  - `is_published`: BOOLEAN (default False; only published professionals are visible for direct booking)
- **`professional_services` Table**:
  - `id`: UUID (PK) — Target of `SlotReservation.service_id` and `Booking.service_id`.
  - `professional_profile_id`: UUID (FK -> `professional_profiles.id`, ondelete CASCADE)
  - `title`: VARCHAR(255)
  - `description`: TEXT
  - `service_type`: VARCHAR(32) (e.g. `'individual_therapy'`, `'couples_counselling'`, `'clinical_assessment'`)
  - `duration_minutes`: INTEGER (`ck_pro_service_duration`: `duration_minutes > 0`)
  - `price`: NUMERIC(12, 2) (`ck_pro_service_price`: `price >= 0`)
  - `currency`: VARCHAR(3) (default `'KES'`)
  - `is_active`: BOOLEAN (default True)

### 5.3 Role Hierarchy & RBAC Framework
- System roles registered in `roles`:
  - `client`: Consumer seeking therapy or educational programmes.
  - `professional`: Licensed therapist, counsellor, or psychologist offering services.
  - `admin`: Operational administrator managing catalogue, moderation, and users.
  - `supervisor`: Senior clinical supervisor reviewing associate practitioners.
  - Specialized roles: `safeguarding_lead`, `safeguarding_officer`, `financial_controller`, `moderator`.
- **Mandatory Restriction Compliance**:
  - Group D must **NEVER** introduce guardian accounts or guardian dashboards.
  - No `guardian` role exists in the role hierarchy.

### 5.4 ABAC & Relationship-Scoped Clinical Authorization
- **RLS Policy on `intake_responses` (`p_intake_responses_access`)**:
  - Accessible ONLY if:
    1. Caller is `super_admin`, OR
    2. Submitter is caller (`intake_submissions.client_user_id == current_user_id`), OR
    3. Caller is the assigned professional via an **active** relationship:
       ```sql
       EXISTS (
           SELECT 1 FROM client_professional_relationships rel
           JOIN professional_profiles pp ON pp.id = rel.professional_profile_id
           WHERE rel.id = sub.relationship_id
             AND pp.user_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
             AND rel.status = 'active'
       )
       ```
- **RLS Policy on `consent_records` (`p_consent_records_access`)**:
  - Accessible ONLY if caller is the consenting user (`consent_records.user_id == current_user_id`) or compliance officer/superadmin.
- **ABAC Rule for Live Video Sessions**:
  - Authorization to generate a Jitsi join token requires caller to be either `sessions.client_user_id` or `sessions.professional_user_id`.

---

## 6. Group E: Financial Integrity, Payments & Fulfilment Boundary

### 6.1 Strict Lifecycle Decoupling: Booking vs. Payment
In strict compliance with Group E architecture (`PSYCHHUB-P6-WS10-DIAG-01` §1):
- A `Booking` represents a clinical appointment commitment in the scheduling domain.
- A `Payment` represents a monetary transaction in the payment gateway domain.
- A `FinancialObligation` represents the legal liability owed for that booking.
- **Mandatory Restriction**: Booking and payment states are **NEVER** merged into a single enum or table column.
  - `Booking.status`: `'pending_payment'`, `'confirmed'`, `'rescheduled'`, `'cancelled'`, `'completed'`, `'no_show'`.
  - `Payment.status`: `'initiated'`, `'pending'`, `'completed'`, `'failed'`, `'cancelled'`, `'refunded'`.
  - `FinancialObligation.status`: `'pending'`, `'partially_paid'`, `'paid'`, `'cancelled'`, `'waived'`.

### 6.2 Financial Obligations & Payment Allocation Engine (`financial_obligation_and_allocation_model.md`)
- **`financial_obligations` Schema**:
  - `id`: UUID (PK)
  - `debtor_user_id`: UUID (FK -> `users.id`) — The client incurring the fee.
  - `obligation_type`: VARCHAR(32) — `'booking_session'` for Group D appointments.
  - `target_type`: VARCHAR(32) — `'booking'`.
  - `target_id`: UUID — The `bookings.id`.
  - `amount_due`: NUMERIC(12, 2) (`amount_due > 0`)
  - `amount_paid`: NUMERIC(12, 2) (`amount_paid >= 0`)
  - `status`: VARCHAR(32) (`pending`, `partially_paid`, `paid`, `cancelled`, `waived`)
  - `due_date`: TIMESTAMPTZ — Expiration deadline ($T_0 + 15\text{ minutes}$).
- **`payment_allocations` Schema**:
  - `id`: UUID (PK)
  - `payment_id`: UUID (FK -> `payments.id`)
  - `obligation_id`: UUID (FK -> `financial_obligations.id`)
  - `allocated_amount`: NUMERIC(12, 2) (`allocated_amount > 0`)
  - `currency`: VARCHAR(3) (default `'KES'`)
  - `allocated_at`: TIMESTAMPTZ

### 6.3 End-to-End Fulfilment Flow for Group D
```mermaid
sequenceDiagram
    autonumber
    actor Client
    participant GroupD as Group D (Booking Engine)
    participant DB as PostgreSQL
    participant GroupE as Group E (Payment & Obligation Engine)
    participant Outbox as outbox_events Table
    participant Poller as Outbox Relay Worker

    Client->>GroupD: 1. POST /api/v1/bookings/reserve (service_id, start_time, end_time)
    GroupD->>DB: 2. INSERT INTO slot_reservations (status='reserved', expires_at=NOW()+15m)
    Note over DB: GiST constraint ex_slot_reservations_no_overlap prevents double-booking
    GroupD->>DB: 3. INSERT INTO bookings (status='pending_payment', price_snapshot)
    GroupD->>GroupE: 4. Create FinancialObligation (target_type='booking', target_id=booking_id, amount_due=price, due_date=NOW()+15m)
    GroupE->>DB: 5. INSERT INTO financial_obligations (status='pending')
    GroupD-->>Client: 6. 201 Created (booking_reference, reservation_id, obligation_id, payment_window=15m)

    Client->>GroupE: 7. POST /api/v1/payments/initiate (obligation_id, msisdn)
    GroupE->>GroupE: 8. Trigger Safaricom M-Pesa STK Push
    Note over Client,GroupE: Client enters M-Pesa PIN on handset

    GroupE->>DB: 9. Callback received -> payments.status = 'completed'
    GroupE->>DB: 10. INSERT INTO payment_allocations (allocated_amount=price)
    GroupE->>DB: 11. UPDATE financial_obligations SET status='paid', amount_paid=price
    GroupE->>Outbox: 12. INSERT INTO outbox_events (event_type='payment.fulfilled', target_type='booking', target_id=booking_id)

    Poller->>Outbox: 13. Poll pending events (FOR UPDATE SKIP LOCKED)
    Poller->>GroupD: 14. Dispatch CloudEvent: payment.fulfilled
    GroupD->>DB: 15. UPDATE bookings SET status='confirmed'
    GroupD->>DB: 16. UPDATE slot_reservations SET status='confirmed'
    GroupD->>DB: 17. INSERT INTO sessions (booking_id, session_status='scheduled')
    GroupD->>Outbox: 18. INSERT INTO outbox_events (event_type='psychhub.clinical.booking.confirmed')
```

### 6.4 Double-Entry Balanced Ledger Posting
- Group E automatically posts balanced ledger entries upon payment completion:
  - DEBIT `1010-CASH-MPESA` (+Amount)
  - CREDIT `2010-UNEARNED-REVENUE` (-Amount)
- Database trigger `check_ledger_transaction_balance()` verifies $\sum \text{Debits} = \sum \text{Credits}$.
- In accordance with Group D scope, Group D does **NOT** post ledger entries directly; financial ledger postings belong exclusively to Group E.

---

## 7. Group F: Communications, Audit & Safeguarding

### 7.1 Notification Catalogue Events Relevant to Group D (`PSYCHHUB-SPEC-BE-NOTIF-CATALOGUE`)
Group D is the producer or direct beneficiary of four core notification events in the Group F catalogue:

1. **`booking_confirmed` (Event 05)**:
   - **Trigger**: Group D sets `booking.status = 'confirmed'`.
   - **Priority**: `HIGH` ($< 10\text{s}$ SLA).
   - **Emitting Event**: `psychhub.clinical.booking.confirmed`.
   - **Recipients**: Dual dispatch to both `Client` and `Professional`.
   - **Channels**: `in_app,email`.
   - **Opt-Out**: Mandatory non-opt-outable (Kenya DPA Section 30 service fulfillment).
   - **Schema Variables**: `booking_reference`, `recipient_role`, `other_party_name`, `session_start_time`, `session_type`, `meeting_url`.
   - **Privacy Rule**: Strictly ZERO clinical notes, symptoms, or diagnostic impressions.

2. **`session_reminder_24h` (Event 06)**:
   - **Trigger**: Cron job identifies confirmed session starting in $24 \pm 0.5\text{ hours}$.
   - **Priority**: `HIGH`.
   - **Emitting Event**: `psychhub.clinical.session.reminder_24h`.
   - **Recipients**: Client and Professional.
   - **Channels**: `in_app,email,sms`.
   - **Schema Variables**: `other_party_name`, `start_time`, `meeting_url`.

3. **`session_reminder_1h` (Event 07)**:
   - **Trigger**: Cron job identifies confirmed session starting in $60 \pm 5\text{ minutes}$.
   - **Priority**: `HIGH` ($< 10\text{s}$ SLA).
   - **Emitting Event**: `psychhub.clinical.session.reminder_1h`.
   - **Recipients**: Client and Professional.
   - **Channels**: `sms,push,in_app`.
   - **Urgency Rule**: **Bypasses Quiet Hours** due to immediate time sensitivity.
   - **Schema Variables**: `other_party_name`, `start_time`, `meeting_url`.

4. **`intake_submitted_alert` (Event 09)**:
   - **Trigger**: Client completes and submits questionnaire (`intake_submissions`).
   - **Priority**: `MEDIUM`.
   - **Emitting Event**: `psychhub.clinical.intake.submitted`.
   - **Recipient**: Assigned Professional.
   - **Channels**: `in_app,email`.
   - **Schema Variables**: `client_alias`, `submitted_at`, `intake_url`.
   - **Privacy Rule**: Raw answers and medical history are strictly excluded; links to authenticated clinical dashboard.

### 7.2 Audit Trail & Sensitive Access Logging
- **Standard System Audits (`audit_events`)**:
  - Captures booking creations, rescheduling, cancellations, and status changes.
  - Immutability trigger: Prohibits `UPDATE` and `DELETE`.
- **Sensitive Access Audits (`sensitive_access_events`)**:
  - Gated access for clinical intake questionnaires and session recording playback.
  - Mandatory field: `access_reason` (string, $\ge 10$ characters).
  - Target domains: `'intake'`, `'recording'`.
  - Action types: `'read'`, `'download'`.
  - Privacy guard: Clinical notes or disclosures must **NEVER** be passed into `metadata_json`.

### 7.3 Safeguarding Isolation & Blind Escalation (`06_Safeguarding_Access_and_Escalation_Model.md`)
- If during a consultation, intake assessment, or messaging interaction a client discloses acute suicidal ideation, child abuse, or immediate harm:
  - Clinician or system flags incident into `safeguarding_cases`.
  - Risk levels (`ck_sg_risk_level`): `immediate_harm` (15m SLA), `high_risk` (1h SLA), `moderate_risk` (4h SLA), `low_risk` (12h SLA).
  - Ingestion of `immediate_harm` or `high_risk` automatically triggers:
    1. Insertion of `data_retention_holds` (`hold_type = 'safeguarding_hold'`).
    2. High-priority notification `safeguarding_alert` to on-call safeguarding officers.
    3. Restricted RLS isolation: All general administrators, customer service staff, and BI reporting roles are completely blocked from viewing the case or evidence.

---

## 8. Group G: QA Standards & PostgreSQL Verification Requirements

### 8.1 PostgreSQL-Exclusive Verification Mandate
As established in `ORIGINAL_REQUEST.md` (Group G Requirement R2) and proven in `database/tests/concurrency/test_booking_slot_exclusion.py`:
- **PostgreSQL Features Mandatory for Verification**:
  1. **GiST Exclusion Constraints (`btree_gist`)**: Prevents overlapping slot reservations (`ex_slot_reservations_no_overlap`). SQLite lacks exclusion constraints and interval types (`tstzrange`), allowing overlapping slots to pass silently.
  2. **Row-Level Security (RLS)**: Enforces clinical intake and safeguarding isolation. SQLite does not support RLS.
  3. **Transaction-Local Settings (`SET LOCAL`)**: Tests must verify context propagation and pool reset across checkout boundaries.
  4. **PostgreSQL Triggers**: Double-entry ledger balance checking and audit immutability triggers.
- **Rule**: Tests running against SQLite CANNOT be accepted as proof of PostgreSQL behavior!

### 8.2 Test Harness Architecture (`database/tests/conftest.py`)
- **Connection Isolation**: Tests utilize the `db_session` fixture, which joins transactions using savepoints (`create_savepoint`) and issues a deterministic rollback at test completion.
- **RLS Simulation Context**: The `transaction_context` helper executes:
  ```python
  with transaction_context(session, user_id=uid, role="client") as sess:
      # Executes within SET LOCAL app.current_user_id and app.current_role
  ```
- **Concurrency Test Pattern**: Multi-session concurrency tests use independent database connections or sessions to simulate race conditions and assert exclusion violation handling (`psycopg.errors.ExclusionViolation` / SQLAlchemy `IntegrityError` with code `23P01`).

---

## 9. Consolidated Group D Integration Contract Matrix

### 9.1 Shared Types & Enumerations Catalog

```python
# =============================================================================
# Group D Shared Enumerations & Canonical Types
# =============================================================================
from enum import Enum

class RelationshipStatusEnum(str, Enum):
    ACTIVE = "active"
    PAUSED = "paused"
    TERMINATED = "terminated"

class IntakeSubmissionStatusEnum(str, Enum):
    DRAFT = "draft"
    SUBMITTED = "submitted"
    REVIEWED = "reviewed"

class SlotReservationStatusEnum(str, Enum):
    RESERVED = "reserved"       # Held during 15-minute checkout window
    CONFIRMED = "confirmed"     # Payment completed; booking confirmed
    RELEASED = "released"       # User released or cancelled hold
    EXPIRED = "expired"         # 15-minute TTL elapsed without payment

class BookingTypeEnum(str, Enum):
    DIRECT_BOOKING = "direct_booking"
    BOOKING_REQUEST = "booking_request"

class BookingStatusEnum(str, Enum):
    PENDING_PAYMENT = "pending_payment"   # Slot held; awaiting payment allocation
    PENDING_APPROVAL = "pending_approval" # Booking request awaiting therapist review
    CONFIRMED = "confirmed"               # Paid and scheduled
    RESCHEDULED = "rescheduled"           # New time slot allocated
    CANCELLED = "cancelled"               # Cancelled by client or professional
    COMPLETED = "completed"               # Session held successfully
    NO_SHOW = "no_show"                   # Client or professional failed to attend

class SessionStatusEnum(str, Enum):
    SCHEDULED = "scheduled"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    ABANDONED = "abandoned"

class VideoMeetingStatusEnum(str, Enum):
    CREATED = "created"
    ACTIVE = "active"
    ENDED = "ended"

class ParticipantRoleEnum(str, Enum):
    HOST = "host"               # Professional therapist
    PARTICIPANT = "participant" # Client
    OBSERVER = "observer"       # Clinical supervisor (if authorized)

class RecordingConsentDecisionEnum(str, Enum):
    GRANTED = "granted"
    DENIED = "denied"
    REVOKED = "revoked"

class RecordingStatusEnum(str, Enum):
    PENDING_UPLOAD = "pending_upload"
    PENDING_SCAN = "pending_scan"
    STORED = "stored"           # Clean and available for playback
    FAILED = "failed"           # Jibri failure (does not invalidate session!)
    QUARANTINED = "quarantined"
    DELETED = "deleted"
```

### 9.2 External Foreign Key Boundaries Matrix

| Group D Entity | Foreign Key Column | Target External Entity | Target Module / Group | Constraint / OnDelete Policy | Architectural Context |
|---|---|---|---|---|---|
| `slot_reservations` | `client_user_id` | `users.id` | Group B (Identity) | `RESTRICT` | Identifies client user holding reservation |
| `slot_reservations` | `professional_profile_id` | `professional_profiles.id` | Group B (Profiles) | `RESTRICT` | Identifies professional offering the slot |
| `slot_reservations` | `service_id` | `professional_services.id` | Group B (Profiles) | `RESTRICT` | Links service duration & pricing |
| `bookings` | `client_user_id` | `users.id` | Group B (Identity) | `RESTRICT` | Identifies client booking the appointment |
| `bookings` | `professional_profile_id` | `professional_profiles.id` | Group B (Profiles) | `RESTRICT` | Identifies professional providing session |
| `bookings` | `service_id` | `professional_services.id` | Group B (Profiles) | `RESTRICT` | Snapshot source for price & duration |
| `bookings` | `slot_reservation_id` | `slot_reservations.id` | Group D (Internal) | `RESTRICT` (Unique, Nullable) | Links reservation hold to confirmed booking |
| `sessions` | `booking_id` | `bookings.id` | Group D (Internal) | `RESTRICT` (Unique) | 1:1 link between booking and live session |
| `sessions` | `professional_user_id` | `users.id` | Group B (Identity) | `RESTRICT` | Professional user identity for video auth |
| `sessions` | `client_user_id` | `users.id` | Group B (Identity) | `RESTRICT` | Client user identity for video auth |
| `client_professional_relationships` | `client_user_id` | `users.id` | Group B (Identity) | `RESTRICT` | Client in therapeutic relationship |
| `client_professional_relationships` | `professional_profile_id` | `professional_profiles.id` | Group B (Profiles) | `RESTRICT` | Professional in relationship |
| `intake_submissions` | `client_user_id` | `users.id` | Group B (Identity) | `RESTRICT` | Client submitting intake questionnaire |
| `intake_submissions` | `relationship_id` | `client_professional_relationships.id` | Group D (Internal) | `RESTRICT` (Nullable) | Links intake to therapeutic relationship |
| `intake_submissions` | `reviewed_by_user_id` | `users.id` | Group B (Identity) | `RESTRICT` (Nullable) | Professional who reviewed submission |
| `consent_records` | `user_id` | `users.id` | Group B (Identity) | `CASCADE` | User signing consent version |
| `recording_consents` | `session_id` | `sessions.id` | Group D (Internal) | `CASCADE` | Session linked to recording consent |
| `recording_consents` | `user_id` | `users.id` | Group B (Identity) | `RESTRICT` | Participant giving/withholding consent |
| `recording_consents` | `consent_record_id` | `consent_records.id` | Group D (Internal) | `RESTRICT` | Immutable legal consent audit record |
| `recordings` | `session_id` | `sessions.id` | Group D (Internal) | `CASCADE` | Live session that was recorded |
| `recordings` | `recording_consent_id` | `recording_consents.id` | Group D (Internal) | `RESTRICT` | Proves affirmative consent prior to recording |
| `financial_obligations` *(Group E)* | `target_id` | `bookings.id` | Group D (Target) | Logical FK (`target_type='booking'`) | Links payment obligation to Group D booking |

### 9.3 Inbound & Outbound Event Names & Schemas

#### Inbound Events Consumed by Group D:
1. **`payment.fulfilled`** (Produced by Group E Allocation Engine):
   - **Trigger**: Customer payment completes and settles `financial_obligations` row.
   - **Routing Filter**: `obligation_type == 'booking_session'` AND `target_type == 'booking'`.
   - **Payload**:
     ```json
     {
       "payment_id": "UUID",
       "obligation_id": "UUID",
       "target_id": "UUID", // booking_id
       "amount_settled": 4500.00,
       "currency": "KES",
       "settled_at": "2026-11-10T18:35:00Z"
     }
     ```
   - **Action**: Transition `bookings.status = 'confirmed'`, `slot_reservations.status = 'confirmed'`, provision `sessions.id`.

#### Outbound Events Emitted by Group D:
1. **`psychhub.clinical.booking.confirmed`**:
   - **Emitted When**: Booking confirmed and scheduled.
   - **Consumers**: Group F Notification Service (`booking_confirmed` template), calendar syncer.
   - **Payload**: `booking_id`, `booking_reference`, `client_user_id`, `professional_user_id`, `start_time`, `end_time`, `service_title`.
2. **`psychhub.clinical.booking.cancelled`**:
   - **Emitted When**: Booking cancelled by client, professional, or TTL expiration.
   - **Consumers**: Group F (SMS/Email alerts), Group E (Refund trigger if previously paid).
3. **`psychhub.clinical.intake.submitted`**:
   - **Emitted When**: Client submits questionnaire responses.
   - **Consumers**: Group F (`intake_submitted_alert` to professional).
4. **`psychhub.clinical.session.reminder_24h` / `psychhub.clinical.session.reminder_1h`**:
   - **Emitted When**: Cron scheduler identifies upcoming session windows.
   - **Consumers**: Group F Notification Service (SMS, Email, Push dispatch).
5. **`psychhub.clinical.session.recording.ready`**:
   - **Emitted When**: Jibri completes upload, Cloudflare R2 confirms head_object, and virus scan passes.
   - **Consumers**: Group D (Playback authorization), Group F (Audit log).

### 9.4 Mandatory Restriction Verification Checklist for Group D

- [x] **Restriction 1: Do not create guardian accounts or guardian dashboards.**
  - *Verification*: Model inspection proves no guardian table, role, or dashboard endpoint exists. Client and Professional are the primary account entities.
- [x] **Restriction 2: Do not turn the system into an EHR.**
  - *Verification*: Detailed psychotherapy progress notes (SOAP/DAP notes), diagnostic billing codes (ICD-10/DSM-5), and medication charting are excluded. Only high-level session summaries, intake submissions, and objectives are modeled.
- [x] **Restriction 3: Do not assume a programme purchase creates a therapeutic relationship.**
  - *Verification*: Programme enrolment (Group C) and `ClientProfessionalRelationship` (Group D) are strictly decoupled. Purchasing a self-paced course creates zero therapeutic liability or relationship row.
- [x] **Restriction 4: Do not assume a booking request creates a confirmed session.**
  - *Verification*: Unified booking architecture treats booking requests as `pending_approval`. A session is provisioned ONLY after professional acceptance and payment fulfillment.
- [x] **Restriction 5: Do not merge payment, booking and session states.**
  - *Verification*: Discrete schemas: `bookings.status`, `payments.status`, `financial_obligations.status`, and `sessions.session_status` operate independently.
- [x] **Restriction 6: Do not record without explicit required consent.**
  - *Verification*: Jibri recording is disabled by default. Affirmative `recording_consents` rows are required for both participants before recording orchestration activates.
- [x] **Restriction 7: Do not store recording binaries in PostgreSQL.**
  - *Verification*: All video binaries flow directly to Cloudflare R2 (`r2://...`). Relational table `recordings` stores scalar metadata and SHA-256 hashes only.
- [x] **Restriction 8: Do not invent retention, cancellation or no-show policies.**
  - *Verification*: All retention policies cite statutory mandates (KMPDC 7-year medical record retention, Kenya DPA 2019, Children Act 2022). Unresolved business policies are relegated to the Unresolved Decision Register.
- [x] **Restriction 9: Do not modify the repository during Wave 1.**
  - *Verification*: All deliverables are documentation and specification artifacts. Zero product code or migrations altered.
