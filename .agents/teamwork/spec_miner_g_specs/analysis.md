# Upstream Group A–F Engineering Specifications & Shared Contracts Survey
## Comprehensive Specification Mining & Contract Testing Investigation for BE-WS14

**Document Reference:** `PSYCHHUB-QA-WS14-SPEC-MINER-G01-ANALYSIS`  
**Author:** Agent G01 — API and Contract Testing Investigator (role: `teamwork_spec_miner`)  
**Working Directory:** `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_g_specs\`  
**Target Program:** PsychHub Phase 6 Backend Engineering — Workstream BE-WS14 (QA & Acceptance Assurance)  
**Governing User Request:** `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md`  
**Status:** Complete Authoritative Engineering Survey  
**Date:** 2026-11-10  

---

## 1. Executive Summary & Purpose

Workstream **BE-WS14** (Quality Assurance & Independent Verification Architecture) serves as the independent verification, testing, and acceptance authority for the PsychHub digital mental health and wellness platform. As Agent G01 (API and Contract Testing Investigator), this comprehensive survey investigates, mines, and documents all upstream architectural specifications, shared interface contracts, data models, security parameters, error formats, and behavioral invariants delivered by:
- **Group A (Foundation & Shared Infrastructure)**: BE-WS01 & BE-WS13 Foundation
- **Group E (Payments, Subscriptions, General Ledger & Payouts)**: BE-WS10 & BE-WS11
- **Group F (Platform Administration, Moderation, Support, Safeguarding & Shared Services)**: BE-WS12 & BE-WS13 Operational
- **Cross-Group Integration Interfaces**: Interfacing with Group B (Identity & Access), Group C (Marketplace & Learning), and Group D (Engagements, Bookings & Telehealth).

This investigation establishes the definitive specification baseline required to construct the **BE-WS14 Master Test Strategy**, **API Contract Test Strategy**, and **Group A–F Test Dependency Register**.

---

## 2. Upstream Specification Survey: Group A Foundation Architecture & Shared Contracts

### 2.1 The 8 Authoritative Shared Contracts (`docs/specifications/wave1_group_a/shared_contract_catalogue.md`)
Group A defines 8 canonical, immutable shared contracts versioned at `v1.0.0` within `app.core.contracts.v1` using Python 3.12+ `@runtime_checkable` Protocols and Pydantic v2 models:

1. **Contract 1: Database Session & Transaction Access Contract (`contracts.database.session.v1`)**:
   - **Protocols**: `TransactionContextProtocol`, `DatabaseSessionProviderProtocol`.
   - **Dependencies**: `get_db()`, `get_rls_db()`, `transaction_context()`, `get_async_db()`.
   - **Guarantees**: Synchronous `Session` over thread-safe `QueuePool` using native psycopg 3 C-extensions dispatched via AnyIO threadpool (`anyio.to_thread.run_sync`). Transaction-local Row-Level Security (RLS) parameter injection (`SET LOCAL app.current_user_id`, `SET LOCAL app.current_role`, `SET LOCAL app.current_tenant_id`) with `is_local = true`. Automatic transaction commit on HTTP 2xx exit; automatic rollback on exception. Deterministic pool checkin listener executing `RESET ALL` and clearing GUCs in autocommit mode to prevent connection pool poisoning. Read-only transaction enforcement (`SET TRANSACTION READ ONLY`) throwing PostgreSQL error `25006` on write attempts.
   - **PostgreSQL Invariant**: Explicitly mandates PostgreSQL for testing RLS, GiST constraints, and triggers; SQLite tests are rejected as proof of PostgreSQL behavior.

2. **Contract 2: Authenticated Principal & Authorization Dependency Interface (`contracts.auth.principal.v1`)**:
   - **Model**: `AuthenticatedPrincipal` (`id: UUID`, `email: str`, `account_status: AccountStatusEnum`, `roles: List[str]`, `permissions: Set[str]`, `is_email_verified: bool`, `is_phone_verified: bool`, `current_session_id: Optional[UUID]`, `tenant_id: Optional[UUID]`).
   - **Account Status Enum**: `pending_verification`, `active`, `suspended`, `deactivated`.
   - **Dependencies / Guards**: `get_current_principal`, `get_optional_principal`, `require_active_principal`, `require_roles(allowed_roles)`, `require_permissions(required_permissions)`, `require_ownership_or_roles(...)`.
   - **Security Rules**: No superadmin wildcard bypass exists for clinical/safeguarding records. Missing/invalid tokens return `401 Unauthorized` with `WWW-Authenticate: Bearer`. Suspended accounts return `403 Forbidden` (`ACCOUNT_SUSPENDED`). Clock skew tolerance is 30 seconds.

3. **Contract 3: API Errors & Response Conventions Contract (`contracts.api.response_conventions.v1`)**:
   - **Envelopes**:
     - Single Resource: `StandardResponse[T]` inheriting from `BaseEnvelope` (`success: bool = True`, `request_id: str` [UUIDv4], `timestamp: str` [ISO-8601 UTC], `data: T`, `meta: Dict[str, Any]`).
     - Offset Paginated Collection: `OffsetPaginatedResponse[T]` (`success: bool = True`, `request_id: str`, `timestamp: str`, `data: List[T]`, `meta: OffsetPaginationMeta` [page ge 1, page_size ge 1 le 100, total_items, total_pages, has_next, has_prev]).
     - Cursor Paginated Collection: `CursorPaginatedResponse[T]` (`success: bool = True`, `request_id: str`, `timestamp: str`, `data: List[T]`, `meta: CursorPaginationMeta` [cursor: Optional[str], limit ge 1 le 100, has_more, next_cursor, prev_cursor]).
     - Canonical Error Envelope: `ErrorResponse` (`success: bool = False`, `request_id: str`, `timestamp: str`, `error: ErrorInfo` [code: str, message: str, details: List[ErrorDetail] with field, message, code]).
   - **Pagination Invariants**: Offset parameters `page >= 1`, `page_size >= 1` capped at `100` (default 20). Offset formula: `(page - 1) * page_size`. Cursor pagination uses opaque Base64 encoded tokens. Sorting uses `sort_by` and `order=asc|desc` validated against whitelist.
   - **Data Sanitization**: Production environments mask raw SQL statements and filesystem paths from error messages.

4. **Contract 4: Cloudflare R2 Storage Provider Contract (`contracts.storage.provider.v1`)**:
   - **Protocol**: `StorageProviderProtocol` (`generate_presigned_upload`, `generate_presigned_download`, `verify_object_exists`, `get_object_metadata`, `delete_object`, `copy_object`).
   - **Zero Binary Rule**: Zero binary files stored in PostgreSQL; database stores metadata only (`storage_ref`, `mime_type`, `file_size_bytes`, `sha256_checksum`).
   - **Storage Classifications**: `public_resource`, `credential_document`, `clinical_intake`, `safeguarding_evidence`, `session_recording`.
   - **Upload Invariants**: Client uploads directly via presigned PUT. Upload signatures bind SHA-256 hex checksum (`x-amz-checksum-sha256`) and content-type. Max file size: 500 MB (524,288,000 bytes).
   - **Download TTLs**: `public_resource`: 24h; `credential_document`: 15m; `clinical_intake`: 10m; `safeguarding_evidence`: **5m** (strictly logged in sensitive access logs); `session_recording`: 15m.

5. **Contract 5: Audit Event Envelope Contract (`contracts.events.audit.v1`)**:
   - **Models**:
     - `AuditEventEnvelope` mapping to `audit_events` table (`id`, `event_type`, `actor_user_id`, `actor_role`, `action`, `resource_type`, `resource_id`, `outcome`, `correlation_id`, `ip_address`, `user_agent`, `metadata_json`, `created_at`).
     - `SensitiveAccessEventEnvelope` mapping to `sensitive_access_events` table (`id`, `accessor_user_id`, `accessor_role`, `target_data_domain`, `target_record_id`, `access_reason` [min length 10], `action_type`, `ip_address`, `accessed_at`).
   - **Outcome Enum**: `success`, `failure`, `denied`, `error`.
   - **Sensitive Data Domains**: `safeguarding`, `intake`, `recording`, `credential_document`.
   - **Immutability Invariant**: Database triggers prohibit `UPDATE` and `DELETE` on audit tables. Clinical narratives and session disclosures are strictly excluded from metadata.

6. **Contract 6: Domain Event Envelope Contract (`contracts.events.domain.v1`)**:
   - **Model**: `DomainEventEnvelope[T]` (`event_id: UUID`, `event_type: str`, `version: str = "1.0.0"`, `producer_module: str`, `occurred_at: datetime`, `correlation_id: UUID`, `causation_id: Optional[UUID]`, `data: T`).
   - **Protocols**: `DomainEventPublisherProtocol` (`publish`, `publish_transactional`), `DomainEventSubscriberProtocol` (`subscribe`).
   - **Transactional Outbox**: Solves the distributed dual-write hazard. `publish_transactional` inserts event into `outbox_events` within the caller's active database transaction. Polling worker uses `SELECT ... FOR UPDATE SKIP LOCKED` to dispatch events to Redis/ARQ without lock contention.

7. **Contract 7: Background Job Interface Contract (`contracts.jobs.background.v1`)**:
   - **Models**: `JobSubmission` (`job_name`, `job_id` [idempotency key], `payload`, `priority`, `retry_policy`, `delay`, `timeout_seconds`), `JobRetryPolicy` (`max_retries: int = 3`, `backoff_base_seconds: int = 10`, `exponential_backoff: bool = True`, `max_backoff_seconds: int = 3600`), `JobExecutionStatus`.
   - **Priority Enum**: `low`, `default`, `high`, `critical`.
   - **Status Enum**: `queued`, `running`, `completed`, `failed`, `dead_lettered`.
   - **Protocol**: `BackgroundJobServiceProtocol` (`enqueue`, `get_status`, `cancel`).
   - **Jittered Backoff & DLQ**: Jittered exponential delay calculation: $\min(T_{\text{max}}, T_{\text{base}} \times 2^{\text{attempt}} + \text{jitter})$. Exhausted jobs transition to Dead Letter Queue (`dead_letter_jobs` table).

8. **Contract 8: Configuration Access Contract (`contracts.config.access.v1`)**:
   - **Models**: `AppSettings` (frozen Pydantic Settings v2 container), `DatabaseConfig`, `SecurityConfig`, `StorageConfig`, `WorkerConfig`.
   - **Environments**: `development`, `testing`, `staging`, `production`.
   - **Protocol**: `ConfigurationProviderProtocol`.
   - **Security Invariant**: All secrets encapsulated in `pydantic.SecretStr` (rendered as `**********`). Production requires `app_debug=False` and forbids wildcard CORS (`*`) or non-HTTPS origins.

### 2.2 API Routing & Composable Dependency Architecture (`api_and_dependency_architecture.md`)
- **Routing Topology**: Top-level root router mounted strictly at `/api/v1`. Operational health endpoints (`/healthz`, `/readyz`) mounted unversioned at root.
- **Prefix Isolation**: All 11 domain route prefixes mounted under `/api/v1` (`/auth`, `/users`, `/professionals`, `/programmes`, `/bookings`, `/sessions`, `/payments`, `/admin`, `/safeguarding`, `/notifications`, `/audit`). Safeguarding routes (`/api/v1/safeguarding`) are strictly isolated from administrative routes (`/api/v1/admin`).
- **Middleware Pipeline (Execution Order)**:
  1. `TrustedHostMiddleware`: Validates `Host` against `allowed_hosts` (returns 400 on spoofed Host).
  2. `RequestSizeLimitMiddleware`: Rejects requests exceeding `max_request_body_bytes` (10 MB standard) with `413 Payload Too Large`.
  3. `CORSMiddleware`: Whitelisted origins, explicit methods and headers, credentials support. Wildcard origins forbidden in staging/production.
  4. `SecurityHeadersMiddleware`: Injects HSTS, CSP, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, and `Permissions-Policy`.
  5. `CorrelationIdMiddleware`: Extracts or generates `X-Request-ID` / `X-Correlation-ID` (UUIDv4), binds to Python `contextvars.ContextVar`, sets `SET LOCAL app.current_request_id` in DB, and attaches to outbound headers.
  6. `SlidingWindowRateLimiterMiddleware`: Redis Lua token bucket rate limiter.
  7. `GlobalExceptionHandler`: Intercepts unhandled exceptions and validation errors, serializing them into normalized `ErrorResponse` payloads.
- **Structured Logging & PII Redaction**: `JSONLogFormatter` serializes single-line JSON logs. `PIIRedactionFilter` unconditionally masks 24 sensitive keys (passwords, tokens, national IDs, Kenyan phone numbers, psychotherapy clinical notes, M-Pesa passkeys) with `***REDACTED***`.

### 2.3 Database Integration & Transaction Architecture (`database_integration_architecture_diagram.md`)
- **Single Database Authority**: Backend monolith installs and consumes `psychhub-db>=0.1.0` as an external package. No duplicate ORM models in `backend/`. Single Alembic migration authority in `database/alembic/`.
- **Least-Privilege Multi-Role Model**:
  - `db_app`: Zero DDL (no `CREATE`, `ALTER`, `DROP`); DML only (`SELECT`, `INSERT`, `UPDATE`, `DELETE`); `NOBYPASSRLS`. Application runtime connects exclusively as `db_app`.
  - `db_migrator`: Full DDL/DML for out-of-band CI/CD migrations.
  - `db_reporting`: `SELECT` on non-sensitive tables only; revoked from 11 sensitive tables; `NOBYPASSRLS`.
  - `db_backup`: `pg_read_all_data`, `BYPASSRLS` for `pg_dump`.
  - `db_test`: Integration testing role.
- **Connection Pool Matrix (`QueuePool`)**:
  - `pool_size`: 10 persistent connections.
  - `max_overflow`: 20 surge connections (maximum 30 physical connections).
  - `pool_timeout`: 30.0s (raises `TimeoutError` mapped to HTTP `503 Service Unavailable` with `Retry-After: 5`).
  - `pool_recycle`: 1800s (30 minutes).
  - `pool_pre_ping`: `True` (transparently recycles dead connections).
- **Lifecycle Event Hooks**:
  - `on_connect`: Sets UTC timezone and UTF8 client encoding.
  - `on_checkin`: Two-layer sanitization: executes `RESET ALL` and clears custom GUCs (`app.current_user_id`, `app.current_role`, `app.current_tenant_id`) in autocommit mode. If an error occurs, `connection_record.invalidate()` destroys the connection.
- **Transaction & Unit of Work Lifecycle**:
  - `transaction_context(session=None, read_only=False)`: Manages root transaction, nested savepoints via `session.begin_nested()`, and read-only mode (`SET TRANSACTION READ ONLY;`).
  - Clean route exit commits transaction; unhandled exception triggers rollback.

### 2.4 Security Foundation Architecture (`security_foundation_specification.md`)
- **Sliding-Window Rate Limiter**: Redis ZSET atomic Lua script removing timestamps outside sliding window.
  - Tier 1: `auth_sensitive` — 10 requests / 60s (fail-closed: returns 503 if Redis down).
  - Tier 2: `public_catalog` — 100 requests / 60s (fail-open if Redis down).
  - Tier 3: `authenticated_api` — 300 requests / 60s.
  - Tier 4: `internal_webhook` — 600 requests / 60s.
  - Rate limit rejection: HTTP `429 Too Many Requests` with RFC 6585 headers (`Retry-After`, `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Reset`).
- **Brute Force Defense**: Combines Client IP + SHA256(Email) to defeat distributed credential stuffing. 5 failed login attempts locks account for 30 minutes (`locked_until`).

### 2.5 Configuration & Background Processing (`configuration_and_environment_matrix.md`, `background_processing_recommendation.md`)
- **Configuration Hierarchy**: Strongly-typed Pydantic Settings with nested delimiters (`__`). Fail-fast startup validation aborts immediately if mandatory variables are missing.
- **Queue Technology Selection**: ARQ + Redis selected over Celery (disqualified due to sync prefork, Windows breakage, and heavy footprint) and FastAPI BackgroundTasks (disqualified due to process-crash loss hazard).
- **Transactional Outbox Table (`outbox_events`)**: `(id, event_type, routing_queue, idempotency_key, payload, status, retry_count, max_retries, last_error, created_at, scheduled_for, published_at)`. Partial covering index on `(scheduled_for, created_at) WHERE status = 'pending'`. Unique index on `idempotency_key`.

---

## 3. Upstream Specification Survey: Group E Payments & Financial Integrity

### 3.1 Payments & Transaction Processing (`be_ws10_detailed_engineering_specification.md`, `mpesa_integration_architecture.md`, `payment_lifecycle_diagram.md`)
- **Domain Entitlement Decoupling**: Payment state machine is strictly decoupled from booking states (`bookings.status` in Group D) and enrolment states (`programme_enrolments.status` in Group C). Payment code never directly updates booking or enrolment tables.
- **Zero-Browser-Redirect Rule**: Client-side return URLs (`/booking/success?status=success`) serve only as a visual polling screen. Entitlements are unlocked exclusively via cryptographically verified backend provider callbacks or confirmed status queries.
- **Financial Obligation Management (`financial_obligations`)**:
  - Unpaid liability created prior to payment.
  - Status enum: `pending`, `partially_paid`, `paid`, `cancelled`, `waived`.
  - Clinical booking TTL: 15-minute expiration deadline matching `SlotReservation.expires_at`.
  - Expiry daemon cancels expired obligations. If a payment callback arrives after TTL expiration, funds are marked as unallocated customer credit or refunded via B2C; they are never allocated to cancelled reservations.
- **Safaricom Daraja 2.0 Integration**:
  - OAuth 2.0 Token Caching: Cached in Redis with 3000s TTL (expires 10 minutes prior to provider 3599s TTL) with mutex lock (`lock:daraja:token_refresh`).
  - STK Push (Lipa Na M-Pesa): Dispatches push prompt. Password generated dynamically: `Base64(Shortcode + Passkey + Timestamp)`.
  - Phone Number Normalization: Strict E.164 normalization for Kenya: `^(?:254|\+254|0)?([71][0-9]{8})$` -> formatted to `2547XXXXXXXX` or `2541XXXXXXXX`. Invalid numbers rejected with HTTP `400 Bad Request` (`INVALID_PHONE_NUMBER`).
  - CIDR IP Whitelist: Inbound webhooks strictly filtered against Safaricom subnets: `196.201.214.0/24`, `196.201.213.114/32`. Non-matching requests return `403 Forbidden`.
  - Sub-3000ms Webhook Ingress SLA: Safaricom enforces a 5,000ms hard timeout. Fast path (< 500ms): verifies signature, parses `CheckoutRequestID` and `ResultCode`, inserts raw event into `provider_events` (`processing_status = 'received'`), commits immediately, returns HTTP 200 `{ "ResultCode": 0, "ResultDesc": "Callback received successfully" }`, and hands off settlement to an asynchronous background worker.
- **4-Tier Defensive Idempotency Strategy**:
  1. *Tier 1 (Ingress Unique Constraint)*: `provider_events.idempotency_key` unique constraint (`mpesa_stk_{CheckoutRequestID}_{ResultCode}`). Duplicate callback raises `IntegrityError`, rolls back, logs warning, and returns HTTP 200 to suppress provider retry.
  2. *Tier 2 (Row-Level Pessimistic Locking)*: Worker executes `SELECT * FROM payments WHERE payment_reference = :ref FOR UPDATE`. If `status` is already `completed` or `refunded`, duplicate processing terminates immediately.
  3. *Tier 3 (Domain Entity Unique Constraints)*: `uq_professional_earnings_allocation_id` ensures one allocation yields at most one earning record; `uq_payout_items_earning_id` ensures earnings are paid out once.
  4. *Tier 4 (General Ledger Unique Transaction Reference)*: `uq_ledger_transactions_transaction_reference` (`TXN-PAY-{MpesaReceiptNumber}`) guarantees double-entry ledger rejects duplicate postings.
- **Payment Lifecycle States (`payments.status`)**:
  - `initiated` -> `pending` -> `completed` / `failed` / `cancelled` / `refunded`.
  - ResultCode taxonomy: `0` = Success; `1` = Insufficient Funds; `1032` = Request Cancelled by User; `1037` = DS Timeout / Unreachable; `2001` = Wrong PIN.
- **Active Status Polling Fallback**: Payments remaining in `pending` after 90 seconds are polled via `/mpesa/stkpushquery/v1/query`.
- **Allocation Engine**:
  - Full payment (`amount >= balance_due`): Inserts `PaymentAllocation`, marks obligation `paid`, emits `payment.fulfilled` domain event. Excess amount credited to unallocated balance.
  - Partial payment (`amount < balance_due`): Inserts `PaymentAllocation`, marks obligation `partially_paid`. Withholds fulfilment domain event until balance fully satisfied.
- **Refund Invariants**:
  - Strict refund ceiling: $\sum \text{Refund.amount} \le \text{Payment.amount}$.
  - Every refund references `payment_id` and specific `payment_allocation_id`. Dual authorization required for refunds > KES 10,000.

### 3.2 Subscriptions, Commissions & Double-Entry Ledger (`be_ws11_detailed_engineering_specification.md`)
- **Professional Subscriptions**:
  - Tiers: `basic_pro` (KES 2,500/mo), `standard_pro` (KES 5,000/mo), `premium_pro` (KES 9,000/mo).
  - Lifecycle: `active` -> `past_due` (7-day grace period on failed renewal) -> `expired` (entitlements revoked, profile de-indexed) / `cancelled`.
  - Dunning Schedule: Day 0 initial STK push; Day 2 Retry #1; Day 5 Retry #2; Day 7 final expiration.
- **On-Demand Invoice Synthesis**: Database contains no `invoices` table (Wave 1 schema freeze). Invoices are synthesized dynamically by joining `financial_obligations`, `payments`, and `payment_allocations`. Reference algorithm: `INV-YYYYMM-{obligation.id[:8]}`.
- **Platform Commission Rules**:
  - Standard session commission: 10.00% on 1-on-1 consultations.
  - Standard programme commission: 15.00% on educational courses.
  - Premium session commission: 7.00% discounted rate for `premium_pro` subscribers.
  - Net earning invariant (`ck_earning_net_calculation`): $\text{net\_earning} = \text{gross\_amount} - \text{platform\_commission} - \text{processing\_fee}$.
- **Double-Entry General Ledger (8 Canonical Accounts)**:
  - `1000 Cash & Payment Clearing` (Asset, Debit normal)
  - `1100 Accounts Receivable - Clients` (Asset, Debit normal)
  - `2000 Accounts Payable - Professionals` (Liability, Credit normal)
  - `2100 Customer Unearned Revenue / Escrow` (Liability, Credit normal)
  - `4000 Platform Commission Revenue` (Revenue, Credit normal)
  - `4100 Subscription Revenue` (Revenue, Credit normal)
  - `5000 Payment Gateway Processing Fees` (Expense, Debit normal)
  - `5100 Refunds & Adjustments Expense` (Expense, Debit normal)
- **Database Ledger Invariants**:
  - Transaction Balance Trigger (`trg_ledger_transaction_balance`): Enforces $\text{COUNT(entries)} \ge 2$ and $\sum \text{Debits} = \sum \text{Credits}$ before `is_posted = True`.
  - Posted Immutability Trigger (`trg_ledger_entry_immutable`): Rejects `UPDATE` or `DELETE` on entries of posted transactions.

---

## 4. Upstream Specification Survey: Group F Administration, Operations & Governance

### 4.1 Granular Administrative RBAC & Staff Management (`01_BE_WS12_Detailed_Engineering_Specification.md`)
- **Deprecation of Superadmin**: Eliminates monolithic `super_admin` bypass across all services and RLS policies. Decomposes privileges into 8 bounded roles:
  1. `platform_admin`: Staff account status, user lockouts, platform settings, announcements, non-safeguarding operational logs. Prohibited from clinical, safeguarding, or financial ledgers.
  2. `compliance_officer`: Formal complaints, audit and sensitive access logs, statutory retention holds, DSR reviews.
  3. `credential_verifier`: Professional onboarding applications, statutory board registry checks (KPA, KMPDC, KCPA), practice authorizations.
  4. `content_moderator`: Educational programmes, lessons, resources, and public profiles review.
  5. `support_agent`: Support tickets, customer replies, internal staff notes (`is_internal_note = True`), blind safeguarding escalation. Prohibited from safeguarding cases once escalated.
  6. `complaints_officer`: Disciplinary dispute investigations, party interviews, sanction recommendations, blind safeguarding escalation.
  7. `safeguarding_lead`: Executive oversight of all safeguarding cases, officer assignment, statutory notifications (Police, CPS), legal holds.
  8. `safeguarding_officer`: Crisis intervention and management of actively assigned cases only via `safeguarding_assignments`.
- **Staff Account Security Lifecycle**:
  - Status: `pending_verification` -> `active` -> `suspended` / `deactivated`.
  - Account suspension immediately revokes all active sessions in `auth_sessions` (`is_revoked = True`).
  - Brute-force lockout: 5 consecutive failed logins sets `locked_until = now() + 30 minutes`. Admin reset clears counter and timestamp.
  - Operational audit logging: Every administrative mutation records an entry in `administrative_actions`.
- **Curriculum-Preserving Content Moderation**:
  - Suspending a course sets `programmes.publication_status = 'suspended'` and logs `publication_history`.
  - Entire underlying curriculum hierarchy (`programme_modules`, `module_lessons`, resources) is strictly preserved for learner continuity and audit.

### 4.2 Multi-Channel Communication & Operational Shared Services (`02_BE_WS13_Operational_Shared_Services_Specification.md`, `07_Notification_Catalogue_and_Event_Mapping.md`)
- **Multi-Channel Orchestration**: Channels: `in_app`, `email`, `sms`, `push`.
- **Template Governance**: Jinja2 templates stored in `notification_templates` with immutable version history in `notification_template_versions`. Rendered snapshots frozen in `notifications`.
- **Delivery State Machine (`notification_deliveries`)**:
  - `pending` -> `sent` -> `delivered` / `failed` / `bounced`.
  - Jittered exponential backoff retries. Exhausted jobs route to Dead Letter Queue.
- **Provider-Agnostic Interface**: Outbound communication uses abstract `CommunicationProviderClient` Protocol. Wave 1 uses in-memory mock transports. Webhooks ingest bounce/delivery events via signed HMAC-SHA256 endpoints.
- **The 21 Production Notification Events**:
  - *Security (4)*: `auth_password_reset` (CRITICAL, <5s), `auth_mfa_code` (CRITICAL, <5s), `auth_new_login_alert` (HIGH, <30s), `account_locked_alert` (CRITICAL, <5s). Mandatory non-opt-outable.
  - *Clinical (5)*: `booking_confirmed` (HIGH), `session_reminder_24h` (HIGH), `session_reminder_1h` (HIGH), `safeguarding_alert` (CRITICAL), `intake_submitted_alert` (MEDIUM).
  - *Financial (4)*: `payment_receipt` (HIGH), `payout_completed` (HIGH), `payout_failed` (HIGH), `subscription_renewed` (MEDIUM). Mandatory non-opt-outable.
  - *Administrative & Moderation (4)*: `pro_application_approved` (HIGH), `pro_application_rejected` (HIGH), `moderation_warning` (HIGH), `support_ticket_reply` (MEDIUM).
  - *Operational (2)*: `platform_maintenance_alert` (MEDIUM), `dsr_request_completed` (HIGH).
  - *Marketing (2)*: `programme_recommendation` (LOW), `monthly_wellness_newsletter` (LOW). Affirmative opt-in required under Kenya DPA 2019.

### 4.3 Zero-Trust Safeguarding Isolation & Escalation (`06_Safeguarding_Access_and_Escalation_Model.md`)
- **Air-Gapped Safeguarding RLS Policy**:
  - `safeguarding_cases` forced RLS: Accessible strictly when `app.current_role = 'safeguarding_lead'` OR (`app.current_role = 'safeguarding_officer'` AND user is assigned via `safeguarding_assignments`).
  - General administrators (`platform_admin`), support agents, complaints officers, and reporting roles (`db_reporting`) receive 0 rows.
  - API returns `404 Not Found` (rather than 403) to unauthorized callers to prevent case existence enumeration.
- **Blind Escalation Protocol**: Support agents or complaints officers escalate suspect tickets/complaints via `/api/v1/support/tickets/{id}/escalate-to-safeguarding`. The ticket is sanitized and closed; the caller receives a confirmation acknowledgment but **never receives the safeguarding case ID or reference code**.
- **Automated Statutory Retention Hold**: Immediate ingestion of high-risk safeguarding cases automatically creates a record in `data_retention_holds` (`hold_type = 'safeguarding_hold'`).
- **Forensic Evidence Storage**: Cloudflare R2 private bucket storage. PostgreSQL stores only metadata (`sha256_checksum`, `file_size_bytes`, `storage_ref`). Download URL TTL is strictly 5 minutes (300 seconds), logged synchronously in `sensitive_access_events`.

### 4.4 Cryptographic Audit Event Architecture (`08_Audit_Event_Architecture.md`)
- **Universal Audit Event Envelope**: Maps to `audit_events`. Mandatory synchronous recording for all governance mutations.
- **SHA-256 Cryptographic Hash Chaining Protocol**:
  - Stored inside `metadata_json._integrity`: `{"version": "1.0", "chain_seq": N, "prev_hash": "...", "hash": "..."}`.
  - Forward hash chain: $H_i = \text{SHA-256}(H_{i-1} \parallel \text{CanonicalJSON}(E_i))$.
  - Mathematical integrity detects retrofitted row updates, deletions, or out-of-order insertions.
- **Database Engine Immutability**: Application role `db_app` granted `SELECT, INSERT` only. Mutation rejection trigger `trg_audit_events_immutability` blocks `UPDATE` and `DELETE` at the database engine level.

### 4.5 Sensitive Access Logging & Clinical Redaction (`09_Sensitive_Access_Logging_Specification.md`)
- **Synchronous Sensitive Logging**: Dedicated table `sensitive_access_events`.
- **4 Protected Domains**: `safeguarding`, `intake`, `recording`, `credential_document`.
- **Mandatory Justification**: Endpoints require `access_reason` parameter (minimum 10 characters). Missing or trivial reasons rejected with HTTP `422 Unprocessable Entity`.
- **Clinical Redaction Invariant**: Log records *who* accessed *what*, *when*, from *where*, and for *what stated reason*. Under no circumstances does the log contain sensitive clinical disclosures, therapy notes, psychometric answers, or presigned R2 tokens (presigned URLs stripped to bare object key).

### 4.6 Privacy Notices & Data Subject Requests (`10_Privacy_and_Data_Subject_Request_Lifecycle.md`)
- **Privacy Notice Versioning**: `privacy_notice_versions` and immutable `privacy_acknowledgements`.
- **Middleware Consent Gate**: When a new privacy version is activated (`is_active = True`), an authentication middleware gate checks if the user has acknowledged the active version. Unacknowledged users are blocked with HTTP `403 Forbidden` (`PRIVACY_NOTICE_ACKNOWLEDGEMENT_REQUIRED`) until explicit acknowledgement is posted.
- **DSR State Machine**:
  - Governs 5 statutory request types under Kenya DPA Section 40: `access`, `erasure`, `rectification`, `restriction`, `portability`.
  - Statuses: `received` -> `verifying_identity` -> `in_progress` -> `completed` / `rejected`.
  - Statutory 30-day countdown deadline (`deadline_date = requested_at + 30 days`).
  - Legal Hold Precedence: Erasure requests check `data_retention_holds`. If an active hold exists (`safeguarding_hold`, `clinical_retention_hold`, `tax_investigation`), erasure is rejected with HTTP `409 Conflict` (`ERR_ACTIVE_HOLD_BLOCKS_ERASURE`). Non-retainable data undergoes irreversible pseudonymization.

---

## 5. API Contract Testing Requirements & Technical Invariants

For BE-WS14 to achieve 100% comprehensive contract testing across Groups A through F, the following exact verification standards must be enforced:

### 5.1 OpenAPI & Schema Validation Standards
1. **OpenAPI 3.1.0 Conformance**: The `/openapi.json` schema generated by the FastAPI application factory must validate against OpenAPI 3.1.0 specifications with zero schema errors or dangling `$ref` pointers.
2. **Operation ID & Tag Registry**: Every endpoint must have a globally unique `operationId` and map strictly to the authoritative `OpenAPITag` enum (`Authentication & Sessions`, `User Profiles & Identity`, `Professional Directory & Practices`, `Educational Programmes & Modules`, `Scheduling & Slot Reservations`, `Clinical Telehealth Sessions`, `Financial Obligations & M-Pesa Transactions`, `Platform Operations & Staff Governance`, `Safeguarding Operations & Evidence`, `Notifications & User Communications`, `System Audit & Compliance Records`, `System Health & Observability`).
3. **Envelope Compliance**:
   - Single resources must serialize into `StandardResponse[T]` matching:
     ```json
     {
       "success": true,
       "request_id": "<UUIDv4>",
       "timestamp": "<ISO-8601-UTC>",
       "data": { ... },
       "meta": { ... }
     }
     ```
   - Collection endpoints must serialize into `OffsetPaginatedResponse[T]` or `CursorPaginatedResponse[T]`.
   - Error responses must serialize into `ErrorResponse` matching:
     ```json
     {
       "success": false,
       "request_id": "<UUIDv4>",
       "timestamp": "<ISO-8601-UTC>",
       "error": {
         "code": "<STRING_CODE>",
         "message": "<HUMAN_MESSAGE>",
         "details": [
           { "field": "<FIELD>", "message": "<MSG>", "code": "<VALIDATION_CODE>" }
         ]
       }
     }
     ```
4. **Header Contracts**:
   - Inbound requests: `Authorization: Bearer <JWT>`, `X-Request-ID` / `X-Correlation-ID` (UUIDv4), `Idempotency-Key` (for mutations).
   - Outbound responses: `X-Request-ID` echoed or generated; mandatory security defense headers: `Strict-Transport-Security`, `Content-Security-Policy`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy`.

### 5.2 Authentication & Authorization Checks
1. **Bearer Token Validation**:
   - Valid JWT signed with configured key (`ES256`/`HS256`) resolves to `AuthenticatedPrincipal`.
   - Expired token (`exp < now()`) raises HTTP `401 Unauthorized` with `code="CREDENTIALS_EXPIRED"`.
   - Tampered token signature raises HTTP `401 Unauthorized` with `code="INVALID_CREDENTIALS"`.
   - Missing token raises HTTP `401 Unauthorized` with `WWW-Authenticate: Bearer` and `code="AUTHENTICATION_REQUIRED"`.
   - 30-second clock skew tolerance window enforced.
2. **Account Status Verification**:
   - `account_status == 'suspended'` raises HTTP `403 Forbidden` (`ACCOUNT_SUSPENDED`).
   - `account_status == 'deactivated'` raises HTTP `403 Forbidden` (`ACCOUNT_DEACTIVATED`).
   - `account_status == 'pending_verification'` blocked from verified actions.
   - Brute-force locked account (`locked_until > now()`) raises HTTP `423 Locked` (`ACCOUNT_LOCKED`).
3. **Session Revocation Verification**:
   - Revoked session (`auth_sessions.is_revoked = True`) raises HTTP `401 Unauthorized` (`SESSION_REVOKED`).
4. **Granular RBAC Permission Verification**:
   - Test every endpoint against authorized and unauthorized roles.
   - Negative role assertions: Calling `/api/v1/safeguarding/cases/{id}` with `platform_admin`, `support_agent`, or `client` returns `403 Forbidden` or `404 Not Found`.
   - Verify that no wildcard superadmin bypass exists.

### 5.3 Pagination and Filtering Verification
1. **Offset Pagination Boundary Verification**:
   - `page=1, page_size=20`: Valid, returns items 0–19.
   - `page_size=100`: Max allowed page size, returns up to 100 items.
   - `page_size=101`: Exceeds ceiling, raises HTTP `422 Unprocessable Entity`.
   - `page=0` or `page=-1`: Violates `ge=1`, raises HTTP `422 Unprocessable Entity`.
   - Empty collection: `total_items=0`, `total_pages=0`, `has_next=False`, `has_prev=False`, `items=[]`.
   - Math verification: For $N$ total items and page size $S$, $\text{total\_pages} = \lceil N / S \rceil$. Assert `has_next = (page < total_pages)` and `has_prev = (page > 1)`.
2. **Cursor Pagination Boundary Verification**:
   - `cursor=None`: Returns first batch up to `limit` items and `next_cursor`.
   - Opaque token verification: Decode Base64 cursor to assert timestamp/ID ordering.
   - Malformed cursor: Altering cursor string raises HTTP `400 Bad Request` (`INVALID_CURSOR`).
3. **Sorting Verification**:
   - `sort_by`: Permissible model attribute (e.g. `created_at`, `amount`).
   - `order`: Must be `asc` or `desc`.
   - SQL Injection protection: `sort_by="created_at; DROP TABLE users;"` must be caught by whitelist validation and raise HTTP `422 Unprocessable Entity`.
4. **Filter Parameter Verification**:
   - Date range filters (`start_date`, `end_date`): ISO-8601 UTC strings. Invalid strings raise HTTP 422.
   - Enum filters: Permissible values only.

### 5.4 API Contract Compatibility and Backward-Compatibility Rules
1. **Semantic Versioning & URL Prefixing**: All stable APIs reside under `/api/v1`. Breaking changes require a formal G-gate RFC review and a bump to `/api/v2`.
2. **Backward-Compatible (Permitted) Mutations**:
   - Adding new optional query parameters with sensible defaults.
   - Adding new optional fields to request bodies.
   - Adding new fields to response data objects (clients must ignore unknown fields; `extra="ignore"`).
   - Adding new endpoints or router paths.
   - Adding new enum members to output types (provided client falls back to default/unknown).
3. **Breaking (Prohibited in v1) Mutations**:
   - Removing or renaming existing fields in request or response envelopes.
   - Changing existing field data types (e.g., integer to string).
   - Making an optional field mandatory.
   - Tightening input constraints (e.g., lowering `page_size` max below 100).
   - Changing HTTP status codes for existing failure modes (e.g., changing 401 to 403).
   - Changing the structure of `BaseEnvelope` or `ErrorResponse`.
   - Removing endpoints or changing route paths.

---

## 6. Upstream Test Dependency Register (Groups A–F)

| Dependency ID | Consumer Group(s) | Upstream Provider Group | Contract / Interface | Test Suite Impact | Required Test Fixtures / Mock Services | Verification Command / Target |
|:---|:---|:---|:---|:---|:---|:---|
| **DEP-A01-DB** | B, C, D, E, F | **Group A** | `contracts.database.session.v1` (`get_db`, `get_rls_db`, `transaction_context`) | All integration & PostgreSQL tests | Real PostgreSQL 18 instance with `psychhub_db>=0.1.0` schema installed. QueuePool connection pool. | `pytest database/tests/security/test_rls_isolation.py` |
| **DEP-A02-AUTH**| C, D, E, F | **Group A / B** | `contracts.auth.principal.v1` (`AuthenticatedPrincipal`, `require_roles`) | All authenticated API tests | `MockPrincipalProvider`, JWT test signer fixture with valid ES256/HS256 keys, expired token fixture, tampered token fixture. | `pytest backend/tests/test_auth_guards.py` |
| **DEP-A03-API** | B, C, D, E, F | **Group A** | `contracts.api.response_conventions.v1` (`StandardResponse`, `ErrorResponse`, pagination) | All endpoint response contract tests | OpenAPI 3.1.0 schema validator, Pydantic response serializer fixtures. | `pytest backend/tests/test_openapi_conformance.py` |
| **DEP-A04-R2** | B, C, D, F | **Group A** | `contracts.storage.provider.v1` (`StorageProviderProtocol`) | Document & media upload tests | Mock S3 / Cloudflare R2 client (`aioboto3` mock), presigned URL validator, SHA-256 fixture. | `pytest backend/tests/test_storage_contracts.py` |
| **DEP-A05-AUD** | B, C, D, E, F | **Group A** | `contracts.events.audit.v1` (`AuditEventEnvelope`, `AuditServiceProtocol`) | Compliance & audit tests | Append-only `audit_events` table fixture, SHA-256 hash chain verification harness. | `pytest database/tests/audit/test_hash_chain.py` |
| **DEP-A06-OUT** | C, D, E, F | **Group A** | `contracts.events.domain.v1` (`DomainEventEnvelope`, `publish_transactional`) | Cross-module asynchronous workflow tests | `outbox_events` table fixture, mock event subscriber, outbox poller daemon test harness. | `pytest backend/tests/test_outbox_relay.py` |
| **DEP-A07-JOB** | C, D, E, F | **Group A** | `contracts.jobs.background.v1` (`BackgroundJobServiceProtocol`, `JobSubmission`) | Asynchronous job & DLQ tests | Test Redis instance (or in-memory mock), ARQ test worker context, DLQ inspector. | `pytest backend/tests/test_background_jobs.py` |
| **DEP-A08-CFG** | B, C, D, E, F | **Group A** | `contracts.config.access.v1` (`AppSettings`, `get_settings`) | App startup & configuration tests | Test environment variable matrix (`.env.test`), SecretStr masking fixture. | `pytest backend/tests/test_config_validation.py` |
| **DEP-B01-ID** | C, D, E, F | **Group B** | User identity, verification status, role assignment | End-to-end user workflows | Seeded test users: client, practitioner, platform_admin, safeguarding_lead. | `pytest database/tests/e2e/test_workflow_01_registration_rbac.py` |
| **DEP-B02-PRO**| C, D | **Group B** | Verified professional profiles, practice categories | Programme authoring, booking availability | Verified professional profile fixture with valid statutory authorization. | `pytest database/tests/e2e/test_workflow_02_professional_verification.py` |
| **DEP-C01-PRG**| E | **Group C** | Programme listings, pricing, enrolment status | Programme purchase & settlement | Published programme fixture with configured KES price. | `pytest database/tests/e2e/test_workflow_04_programme_enrolment.py` |
| **DEP-D01-RES**| E | **Group D** | Slot reservations, 15-minute TTL, double-booking exclusion | Booking checkout & fulfilment | Reserved slot fixture with 15-min expiration window and GiST exclusion constraint. | `pytest database/tests/concurrency/test_booking_concurrency.py` |
| **DEP-E01-PAY**| C, D | **Group E** | `FinancialObligation`, `PaymentAllocation`, domain event `payment.fulfilled` | Fulfilment entitlement unlocking | Mock Daraja STK Push server, M-Pesa webhook callback fixture, C2B confirmation fixture. | `pytest database/tests/payments/test_mpesa_integration.py` |
| **DEP-E02-LED**| F | **Group E** | `LedgerTransaction`, `LedgerEntry`, balanced double-entry triggers | Financial reconciliation & dispute resolution | Chart of accounts seed fixtures (Accounts 1000–5100), ledger balance verification suite. | `pytest database/tests/finance/test_ledger_invariants.py` |
| **DEP-F01-NOT**| B, C, D, E | **Group F** | `BE-WS13` Notification catalogue (21 events), delivery state machine | User communication tracking | In-memory communication transport fixture, template renderer test harness. | `pytest backend/tests/test_notification_catalogue.py` |
| **DEP-F02-SAF**| D | **Group F** | Safeguarding cases, blind escalation, statutory retention hold | Crisis escalation & legal hold enforcement | Blind escalation fixture, RLS isolation verification suite, DSR erasure block test. | `pytest database/tests/security/test_safeguarding_isolation.py` |

---

## 7. Features Discovered Table

| # | Category | Feature | Description | Inputs | Outputs | Error Behavior | Discovered Via |
|---|----------|---------|-------------|--------|---------|----------------|----------------|
| 1 | DB Session | Dynamic RLS Context Injection | Automatically sets transaction-local GUCs (`app.current_user_id`, `app.current_role`) per request with `is_local=true`. | `user_id: UUID`, `role: str` | Scoped SQLAlchemy `Session` | Connection returns to pool; `RESET ALL` clears variables | `shared_contract_catalogue.md` §10.1 |
| 2 | DB Session | Read-Only Transaction Enforcement | Sets `SET TRANSACTION READ ONLY` on read endpoints, preventing accidental mutations. | `read_only=True` flag | Read-only session | Mutating SQL raises PostgreSQL error `25006` (`read_only_sql_transaction`) | `shared_contract_catalogue.md` §10.1 |
| 3 | DB Pool | Pool Checkin Autocommit Sanitization | Connection pool checkin listener executes `RESET ALL` and GUC clearing in autocommit mode. | Checked-in physical connection | Pristine connection returned to QueuePool | On error, connection is invalidated immediately | `database_integration_architecture_diagram.md` §4.3 |
| 4 | DB Pool | Dead Connection Pre-Ping | Pool pre-ping (`pool_pre_ping=True`) verifies socket liveness via `SELECT 1` on checkout. | Connection checkout | Verified active connection | Dead socket dropped transparently without 500 error | `database_integration_architecture_diagram.md` §4.3 |
| 5 | DB Tx | Programmatic Nested Savepoints | Context manager `transaction_context` creates savepoints via `session.begin_nested()`. | Active transactional session | Nested savepoint context | Exception rolls back to savepoint; outer tx survives | `database_integration_architecture_diagram.md` §4.4 |
| 6 | Auth / RBAC | Role Membership Guard Factory | `require_roles(allowed_roles)` verifies caller holds at least one permissible operational role. | `allowed_roles: List[str]`, principal | Injected `AuthenticatedPrincipal` | Missing role raises HTTP `403 Forbidden` | `shared_contract_catalogue.md` §10.2 |
| 7 | Auth / RBAC | Resource Ownership or Role Guard | `require_ownership_or_roles(...)` enforces ownership check with administrative override roles. | Resource ID, lookup callable, override roles | Injected `AuthenticatedPrincipal` | Non-owner non-admin raises HTTP `403 Forbidden` | `shared_contract_catalogue.md` §10.2 |
| 8 | Auth / RBAC | Account Status Verification | Enforces account status (`pending_verification`, `active`, `suspended`, `deactivated`). | Inbound user token claims | Active caller principal | Suspended account raises HTTP `403 Forbidden` (`ACCOUNT_SUSPENDED`) | `security_foundation_specification.md` §8.3 |
| 9 | Auth / RBAC | Brute-Force Lockout & Reset | Tracks failed logins; locks account for 30 minutes after 5 failures (`failed_login_attempts >= 5`). | Login attempts / Admin unlock request | Locked state / Reset confirmation | Locked account raises HTTP `423 Locked` (`ACCOUNT_LOCKED`) | `01_BE_WS12_Detailed_Engineering_Specification.md` §4.2 |
| 10 | Auth / RBAC | Session Killswitch | Immediate administrative revocation of active user sessions in `auth_sessions`. | `user_id`, revocation reason | `is_revoked = True` in DB | Revoked session token raises HTTP `401 Unauthorized` | `01_BE_WS12_Detailed_Engineering_Specification.md` §4.1 |
| 11 | API Envelopes | Standardized Success Envelope | Wraps single entity responses in `StandardResponse[T]` with `request_id` and timestamp. | Resource entity `data: T`, optional `meta` | HTTP 200/201 JSON envelope | Serialization failure raises HTTP `500` | `api_and_dependency_architecture.md` §6.2 |
| 12 | API Envelopes | Offset-Based Pagination | Standard collection envelope calculating `total_pages`, `has_next`, `has_prev`. | `page: int >= 1`, `page_size: int (1..100)` | `OffsetPaginatedResponse[T]` | `page_size > 100` raises HTTP `422 Unprocessable Entity` | `api_and_dependency_architecture.md` §6.2 |
| 13 | API Envelopes | Cursor-Based Pagination | Opaque token stream pagination for audit feeds and activity logs. | `cursor: Optional[str]`, `limit: int (1..100)` | `CursorPaginatedResponse[T]` | Tampered cursor raises HTTP `400 Bad Request` (`INVALID_CURSOR`) | `api_and_dependency_architecture.md` §6.2 |
| 14 | API Envelopes | Canonical Error Envelope | Intercepts 4xx/5xx exceptions and returns uniform `ErrorResponse` with RFC 7807 problem details. | Exception instance, request context | HTTP 4xx/5xx `ErrorResponse` | Masks SQL and stack traces in production | `api_and_dependency_architecture.md` §6.2 |
| 15 | Middleware | Request Tracing Propagation | `CorrelationIdMiddleware` extracts or generates `X-Request-ID` (UUIDv4) and injects into DB & logs. | Inbound `X-Request-ID` / `X-Correlation-ID` | Outbound `X-Request-ID` header | Invalid UUID replaced with fresh UUIDv4 silently | `api_and_dependency_architecture.md` §6.4 |
| 16 | Middleware | PII & Secret Redaction Filter | `PIIRedactionFilter` recursively scans logs and masks Kenyan IDs, MSISDNs, passwords, and tokens. | Raw log records & extra dicts | Sanitized JSON log line | Unserializable objects replaced with safe placeholder | `api_and_dependency_architecture.md` §6.4 |
| 17 | Middleware | Trusted Host Validation | `TrustedHostMiddleware` validates `Host` header against `allowed_hosts`. | Inbound HTTP request `Host` | Passed to next middleware | Spoofed Host returns HTTP `400 Bad Request` | `security_foundation_specification.md` §8.1 |
| 18 | Middleware | Request Size Limiting | `RequestSizeLimitMiddleware` rejects bodies exceeding `max_request_body_bytes` (10 MB). | Inbound request stream | Passed to next middleware | Size exceeded returns HTTP `413 Payload Too Large` | `security_foundation_specification.md` §8.1 |
| 19 | Middleware | Defense Security Headers | Injects HSTS, CSP, X-Frame-Options: DENY, X-Content-Type-Options: nosniff, Referrer-Policy. | Outbound HTTP response | Response with 7 security headers | Missing config aborts startup | `security_foundation_specification.md` §8.1 |
| 20 | Rate Limiting | Sliding-Window Quota Limiting | Atomic Redis Lua script enforcing sliding-window rate limit across 4 priority tiers. | Client IP / Principal UUID / Route | RateLimitResult (allowed, remaining) | Quota exceeded raises HTTP `429 Too Many Requests` | `security_foundation_specification.md` §8.2 |
| 21 | Rate Limiting | Fail-Closed on Auth Routes | Auth endpoints (`/login`, `/password-reset`) fail closed if Redis connection drops. | Auth request during Redis outage | Rejected with HTTP 503 | Prevents unmetered brute-force attempts | `security_foundation_specification.md` §8.2 |
| 22 | Storage | Direct-to-R2 Presigned Upload | Generates presigned PUT URL bound to SHA-256 hex checksum and content-type. Max 500 MB. | `file_name`, `mime_type`, `sha256`, `size` | Presigned PUT URL & canonical `storage_ref` | Disallowed MIME raises `StorageValidationError` | `shared_contract_catalogue.md` §10.4 |
| 23 | Storage | Tiered Presigned Download TTL | Generates short-lived download URL with tiered expiry (Safeguarding: 5m, Clinical: 10m). | `storage_ref`, requester user ID, reason | Presigned GET URL with strict TTL | Unauthorized request returns HTTP `403 Forbidden` | `shared_contract_catalogue.md` §10.4 |
| 24 | Storage | Zero Binary DB Invariant | Relational DB stores metadata only (`storage_ref`, `sha256`, `mime_type`); zero binary blobs. | Upload confirmation | Metadata row inserted in DB | Binary upload to DB rejected by schema constraint | `shared_contract_catalogue.md` §10.4 |
| 25 | Outbox | Transactional Outbox Pattern | Writes cross-module domain events to `outbox_events` table inside caller's ACID transaction. | DB session, `DomainEventEnvelope` | Outbox event row inserted | Rolling back caller tx rolls back outbox row | `background_processing_recommendation.md` §9.2 |
| 26 | Outbox | Concurrent Non-Blocking Relay | Poller uses `SELECT ... FOR UPDATE SKIP LOCKED` to push events to ARQ queue. | Outbox pending batch query | Events enqueued in Redis | Redis crash keeps rows pending in PostgreSQL | `background_processing_recommendation.md` §9.2 |
| 27 | Background | Priority Queue Partitioning | Partitions asynchronous tasks across `critical`, `high`, `default`, `low` queues. | `JobSubmission` with `JobPriority` | ARQ job enqueued in Redis | Queue saturation applies worker concurrency limits | `background_processing_recommendation.md` §9.4 |
| 28 | Background | Jittered Exponential Backoff | Computes delay: $\min(T_{\text{max}}, T_{\text{base}} \times 2^{\text{attempt}} + \text{jitter})$ preventing thundering herd. | Failed job attempt counter | Rescheduled job with calculated delay | Max retries exceeded routes to Dead Letter Queue | `background_processing_recommendation.md` §9.3 |
| 29 | Background | Dead Letter Queue (DLQ) Logging | Tasks exhausting retries are moved to `dead_letter_jobs` table with stack traces. | Permanently failed job context | Row inserted in `dead_letter_jobs` | Triggers high-priority Sentry alert | `background_processing_recommendation.md` §9.4 |
| 30 | Config | Fail-Fast Settings Validation | Validates typed application settings at startup; rejects missing mandatory variables. | OS environment variables / `.env` | Validated frozen `AppSettings` | Startup aborts immediately with validation error | `configuration_and_environment_matrix.md` §7.4 |
| 31 | Config | SecretStr Credential Masking | All passwords, tokens, and keys stored as `SecretStr`; string representation is `**********`. | Sensitive credentials | Masked config object | Plaintext leakage prevented in log outputs | `configuration_and_environment_matrix.md` §7.1 |
| 32 | Payments | Decoupled Payment State Machine | Payments lifecycle (`initiated` -> `pending` -> `completed` / `failed` / `cancelled` / `refunded`) separate from bookings. | Initiation request / Gateway callback | Payment record state transition | Direct update to booking status forbidden | `be_ws10_detailed_engineering_specification.md` §8.1 |
| 33 | Payments | Pre-Payment Financial Liability | Formal `FinancialObligation` tracks liability before payment attempt. | `debtor_user_id`, `amount_due`, `due_date` | `FinancialObligation` row (status: pending) | Expired TTL cancels obligation | `be_ws10_detailed_engineering_specification.md` §4.1 |
| 34 | Payments | 15-Minute Booking Reservation TTL | Slot reservations held for exactly 15 minutes; sweep daemon cancels expired obligations. | Expiration sweep daemon | Expired obligations marked `cancelled` | Payment arriving after TTL credited or refunded | `be_ws10_detailed_engineering_specification.md` §4.4 |
| 35 | Payments | Phone Number Normalization | Normalizes Kenyan MSISDNs (`07...`, `+2547...`) to canonical 12-digit format `2547XXXXXXXX`. | Raw phone string | Normalized 12-digit string | Invalid prefix raises HTTP `400 Bad Request` | `be_ws10_detailed_engineering_specification.md` §5.1 |
| 36 | Payments | Daraja OAuth Token Caching | Caches M-Pesa bearer token in Redis with 3000s TTL (expires 10m before 3599s provider expiry). | Client credentials | Cached OAuth token | Mutex lock prevents concurrent token stampedes | `mpesa_integration_architecture.md` §3.1 |
| 37 | Payments | Dynamic STK Password Generation | Generates Base64 password: `Base64(Shortcode + Passkey + Timestamp)` in EAT (UTC+3). | Shortcode, passkey, current EAT time | Base64 password string | Clock drift rejects STK push dispatch | `mpesa_integration_architecture.md` §3.2 |
| 38 | Payments | Sub-3000ms Callback Ingress SLA | Fast ACK path saves raw event to `provider_events` and returns HTTP 200 to Safaricom in <500ms. | Inbound STK callback payload | HTTP 200 `{ResultCode: 0}` returned | Settlement handed off asynchronously to worker | `be_ws10_detailed_engineering_specification.md` §7.4 |
| 39 | Payments | Ingress Webhook CIDR IP Whitelist | Enforces client IP filter matching Safaricom CIDR blocks (`196.201.214.0/24`, `196.201.213.114`). | Client IP from trusted proxy | Allowed callback dispatch | Non-whitelisted IP returns HTTP `403 Forbidden` | `be_ws10_detailed_engineering_specification.md` §7.1 |
| 40 | Payments | 4-Tier Defensive Idempotency | Unique `idempotency_key`, `SELECT FOR UPDATE` row lock, entity unique constraint, ledger txn reference. | Gateway callback payload | Exactly-once financial settlement | Duplicate webhook returns HTTP 200; suppresses retry | `be_ws10_detailed_engineering_specification.md` §9.1 |
| 41 | Payments | Active Status Polling Fallback | Polling worker queries `/mpesa/stkpushquery/v1/query` for payments stalled in `pending` > 90s. | Stalled pending payments | Resolved status (`completed` or `failed`) | Timeout marks payment failed; releases hold | `be_ws10_detailed_engineering_specification.md` §12.2 |
| 42 | Payments | Prohibition of Browser Redirect Fulfilment | Client return URL strictly polling screen; entitlements unlocked exclusively by backend provider evidence. | Client navigation to return URL | Polling status JSON | Direct client-side fulfilment request rejected | `be_ws10_detailed_engineering_specification.md` §10.2 |
| 43 | Payments | Payment Allocation & Fulfilment | Maps payment funds to obligations via `payment_allocations`. Emits `payment.fulfilled` on full settlement. | Completed payment, obligation | `PaymentAllocation` row; status='paid' | Partial payment withholds fulfilment signal | `be_ws10_detailed_engineering_specification.md` §10.1 |
| 44 | Payments | Hard Refund Ceiling Invariant | Enforces $\sum \text{Refund.amount} \le \text{Payment.amount}$. Dual authorization required for >KES 10,000. | Refund request payload | `Refund` row inserted; reversal ledger posted | Excess refund raises HTTP `400 Bad Request` | `be_ws10_detailed_engineering_specification.md` §11.1 |
| 45 | Subscriptions | Professional Subscription Lifecycle | Tiered billing (`basic_pro`, `standard_pro`, `premium_pro`), 7-day grace period on renewal failure. | Subscription plan selection / STK push | Subscription status (`active`, `past_due`, `expired`) | Grace period elapsed revokes directory listing | `be_ws11_detailed_engineering_specification.md` §2.2 |
| 46 | Subscriptions | On-Demand Invoice Synthesis | Dynamically synthesizes tax invoices by joining obligations, payments, and allocations (no `invoices` table). | Obligation ID, authenticated user | Generated PDF / JSON invoice view | Wave 1 schema freeze preserved | `be_ws11_detailed_engineering_specification.md` §2.4 |
| 47 | Commissions | Deterministic Platform Fee Calculation | Computes commission (10% standard session, 15% course, 7% premium session) and net earnings. | Completed consultation / course sale | Calculated platform commission & net earning | Invariant `net = gross - comm - fee` enforced | `be_ws11_detailed_engineering_specification.md` §3.1 |
| 48 | Ledger | Balanced Double-Entry Bookkeeping | 8 canonical accounts (1000–5100). Trigger `trg_ledger_transaction_balance` enforces zero-sum balance. | `LedgerTransaction`, `LedgerEntry` items | Posted ledger transaction (`is_posted=True`) | Unbalanced entries reject post with SQL exception | `be_ws11_detailed_engineering_specification.md` §4.2 |
| 49 | Ledger | Posted Entry Immutability | Trigger `trg_ledger_entry_immutable` rejects `UPDATE` or `DELETE` on posted transactions. | SQL mutation attempt on posted entry | Blocked by PostgreSQL trigger | Raises SQLSTATE exception `28000` | `be_ws11_detailed_engineering_specification.md` §4.2 |
| 50 | Admin RBAC | 8 Granular Operational Roles | Least-privilege roles (`platform_admin`, `compliance_officer`, `credential_verifier`, etc.). | Staff user role assignments | Role-bounded operational access | Superadmin bypass eliminated | `01_BE_WS12_Detailed_Engineering_Specification.md` §3.2 |
| 51 | Admin Moderation | Curriculum-Preserving Takedown | Course suspension sets `publication_status = 'suspended'` while preserving modules and lessons. | Moderation takedown action | Course unpublished; hierarchy intact | Permanent deletion of curriculum blocked | `01_BE_WS12_Detailed_Engineering_Specification.md` §6.3 |
| 52 | Admin Support | Internal Staff Note Isolation | Staff messages flagged `is_internal_note = True` are filtered from client views. | Support ticket message with flag | Message stored in `ticket_messages` | Non-staff querying internal note receives 403/hidden | `01_BE_WS12_Detailed_Engineering_Specification.md` §6.4 |
| 53 | Safeguarding | Zero-Trust RLS Case Isolation | `safeguarding_cases` accessible strictly to `safeguarding_lead` or assigned `safeguarding_officer`. | Safeguarding case query | Full case record returned | Unauthorized role returns 0 rows / HTTP 404 | `06_Safeguarding_Access_and_Escalation_Model.md` §5.2 |
| 54 | Safeguarding | Blind Escalation Protocol | Support/complaints staff escalate incident to safeguarding without receiving generated case ID. | Ticket escalation request | Success confirmation; case ID concealed | Support agent access to ticket revoked | `06_Safeguarding_Access_and_Escalation_Model.md` §6.1 |
| 55 | Safeguarding | Automatic Statutory Retention Hold | High-risk safeguarding incident triggers active `safeguarding_hold` in `data_retention_holds`. | Severe incident creation | Legal hold row inserted | Blocks subsequent DSR erasure requests | `06_Safeguarding_Access_and_Escalation_Model.md` §7.1 |
| 56 | Notifications | 21 Production Notification Catalogue | Multi-channel dispatch (`in_app`, `email`, `sms`, `push`) across 6 functional domains. | Domain event trigger payload | Notification delivery row created | Priority queues enforce delivery SLAs (<5s to 15m) | `07_Notification_Catalogue_and_Event_Mapping.md` §2.2 |
| 57 | Notifications | DPA 2019 Mandatory vs Opt-Out Rules | Security and financial notifications mandatory non-opt-outable; marketing requires affirmative opt-in. | User preference update payload | Updated preference flags | Attempt to disable security alerts returns HTTP 400 | `02_BE_WS13_Operational_Shared_Services_Specification.md` §7.1 |
| 58 | Audit | SHA-256 Hash Chaining Protocol | Stores blockchain-style cryptographic sequence proof ($H_i = \text{SHA-256}(H_{i-1} \parallel \dots)$) in `metadata_json`. | Audit event insertion | Chained integrity block recorded | Tampered historical row breaks chain validation | `08_Audit_Event_Architecture.md` §4.2 |
| 59 | Sensitive Audit | Granular Sensitive Access Logging | Synchronously records access to 4 sensitive domains (`safeguarding`, `intake`, `recording`, `credentials`). | Access request + `access_reason` (min 10 chars) | Row in `sensitive_access_events` | Missing justification raises HTTP `422` | `09_Sensitive_Access_Logging_Specification.md` §5.1 |
| 60 | Sensitive Audit | Clinical Payload Redaction Boundary | Logs actor, resource ID, and stated reason, but strictly scrubs clinical notes and presigned tokens. | Access telemetry record | Sanitized audit record | PHI leakage into logs prevented | `09_Sensitive_Access_Logging_Specification.md` §4.1 |
| 61 | Privacy | Privacy Notice Middleware Gate | Authenticated middleware blocks requests with HTTP 403 if active privacy notice unacknowledged. | User request + active notice version | Allowed dispatch or HTTP 403 gate | Returns `PRIVACY_NOTICE_ACKNOWLEDGEMENT_REQUIRED` | `10_Privacy_and_Data_Subject_Request_Lifecycle.md` §2.3 |
| 62 | Privacy | Statutory DSR State Machine | Manages Access, Erasure, Rectification, Restriction, Portability under Kenya DPA 2019 Section 40. | DSR submission request | DSR row with 30-day countdown deadline | Active legal hold blocks erasure with HTTP `409` | `10_Privacy_and_Data_Subject_Request_Lifecycle.md` §3.1 |

---

## 8. Edge Cases Table

| # | Feature | Input | Observed Behavior |
|---|---------|-------|-------------------|
| 1 | DB Pool Sanitization | Physical connection checks in after transaction modified custom session variable via `SET app.current_user_id = 'user-1'`. | Autocommit pool listener executes `RESET ALL` and clears custom GUCs. Sequential checkout on the same physical connection reads `current_setting('app.current_user_id', true) == ""`. |
| 2 | Read-Only Transaction | Route with `read_only=True` executes SQL `UPDATE users SET email = 'hacked@example.com' WHERE id = :id`. | PostgreSQL rejects statement with error `25006` (`read_only_sql_transaction`). Context manager forces unconditional transaction rollback upon exit. |
| 3 | Nested Savepoint | Inner batch item in `transaction_context(session=session)` violates unique key constraint. | SQLAlchemy rolls back inner savepoint via `ROLLBACK TO SAVEPOINT`. Outer transaction remains valid and subsequent batch operations commit cleanly. |
| 4 | QueuePool Exhaustion | 31 concurrent requests hit database when `pool_size=10, max_overflow=20` and all 30 connections held for >30.0s. | `QueuePool` raises `sqlalchemy.exc.TimeoutError`. Error middleware catches exception and returns HTTP `503 Service Unavailable` with `Retry-After: 5` header. |
| 5 | Token Clock Skew | JWT token issued with `exp` timestamp exactly 25 seconds in the past. | Signature verification passes due to 30-second clock skew tolerance window. If `exp` is 31 seconds in past, raises HTTP `401 Unauthorized` (`CREDENTIALS_EXPIRED`). |
| 6 | Superadmin Safeguarding Probe | Caller authenticates with `platform_admin` role and queries `GET /api/v1/safeguarding/cases/{id}`. | Endpoint returns HTTP `404 Not Found` (concealing case existence). Underlying PostgreSQL RLS policy evaluates to 0 rows. Superadmin bypass is completely ineffective. |
| 7 | Pagination Overflow | Client queries `/api/v1/programmes?page=1&page_size=101`. | Pydantic query model validation fails on `le=100`. Returns HTTP `422 Unprocessable Entity` with `field="page_size"`, `code="value_error.less_than_equal"`. |
| 8 | Pagination Zero Rows | Client queries `/api/v1/programmes?category=nonexistent_genre`. | Returns HTTP 200 with `meta: {"page": 1, "page_size": 20, "total_items": 0, "total_pages": 0, "has_next": false, "has_prev": false}` and `items: []`. |
| 9 | Malformed Cursor | Client queries continuous feed with `cursor="invalid_tampered_base64_string"`. | Cursor decoding fails checksum validation. Returns HTTP `400 Bad Request` with `code="INVALID_CURSOR"`. |
| 10 | SQL Injection in Sorting | Client queries `/api/v1/users?sort_by=created_at;DROP+TABLE+users;`. | Model attribute whitelist rejects input. Returns HTTP `422 Unprocessable Entity` with `code="INVALID_SORT_FIELD"`. Raw SQL statement never reaches database engine. |
| 11 | Host Header Spoofing | Client sends HTTP request with header `Host: evil-attacker-phishing.com`. | `TrustedHostMiddleware` intercepts request before router dispatch. Returns HTTP `400 Bad Request` (`Invalid Host Header`). |
| 12 | Payload Size Bomb | Client streams 15 MB multipart JSON payload to `/api/v1/support/tickets`. | `RequestSizeLimitMiddleware` inspects `Content-Length > 10_485_760`. Immediately aborts request with HTTP `413 Payload Too Large` and `Connection: close`, protecting worker RAM. |
| 13 | Redis Down on Auth Route | Redis cluster experiences outage; client attempts `POST /api/v1/auth/login`. | Auth route enforces `fail_open=False`. Raises HTTP `503 Service Unavailable` (`SERVICE_UNAVAILABLE`). Unmetered brute force is prevented. |
| 14 | Redis Down on Catalog Route | Redis cluster experiences outage; client attempts `GET /api/v1/programmes`. | Catalog route enforces `fail_open=True`. Rate limiter logs warning alert and allows request through to prevent unnecessary public downtime. |
| 15 | Direct S3 Binary Upload | Client attempts to POST raw 50 MB video binary directly to FastAPI application server. | Route expects presigned upload negotiation (`POST /credentials/upload-url`). Raw binary upload rejected. Application returns upload URL for Cloudflare R2 direct PUT. |
| 16 | R2 Upload Checksum Mismatch | Client negotiates presigned upload with SHA-256 hash $H_A$, but uploads binary with hash $H_B$ to R2. | Cloudflare R2 verifies `x-amz-checksum-sha256` header on HTTP PUT. R2 rejects upload with HTTP 400. Confirmation endpoint reports `verify_object_exists = False`. |
| 17 | Safeguarding Evidence Presigned TTL | Safeguarding officer generates presigned download URL for evidence document. | URL generated with exact 300-second (5-minute) expiry. Access logged in `sensitive_access_events`. URL unusable after 301 seconds. |
| 18 | Dual-Write Database Failure | Booking creation succeeds in memory, outbox event prepared, but DB transaction aborts during commit. | Atomicity guarantees both booking and outbox row roll back together. Worker never receives event; dual-write phantom event is completely eliminated. |
| 19 | Outbox Redis Network Drop | Outbox relay poller locks 50 pending rows via `FOR UPDATE SKIP LOCKED`, but Redis connection times out. | Poller catches Redis exception and rolls back database transaction. Rows remain `pending` in PostgreSQL. Next poll cycle processes rows safely when Redis recovers. |
| 20 | Non-Retryable Job Error | Notification worker attempts email delivery to invalid domain syntax (e.g., `user@domain..com`). | Worker catches validation error and raises `NonRetryableJobError`. ARQ immediately skips exponential backoff retries and terminates task. |
| 21 | Startup with Missing Secret | Server starts up without `DATABASE_URL` or `APP_SECRET_KEY` in environment. | Pydantic Settings startup validation fails immediately. Process aborts with exit code 1 before binding HTTP socket. |
| 22 | Production Debug Flag Guard | Production environment (`app_env="production"`) configured with `app_debug=True` or `cors_origins=["*"]`. | Model validator in `AppSettings` detects security violation. Halts application initialization with descriptive error. |
| 23 | Non-Standard Phone Number | User submits checkout with phone number `0712-345-678` or `+254 712 345 678`. | Normalization regex removes spaces and hyphens, transforming to `254712345678`. |
| 24 | Foreign Phone Number | User submits checkout with UK phone number `+447911123456`. | Normalization regex rejects non-Kenyan prefix. Returns HTTP `400 Bad Request` (`INVALID_PHONE_NUMBER`). |
| 25 | Duplicate Webhook Ingress | Safaricom delivers identical STK Push callback 2 seconds after initial receipt. | Unique constraint `uq_provider_events_idempotency_key` raises `IntegrityError`. Transaction rolls back; endpoint immediately returns HTTP 200 `{ResultCode: 0}` to halt Safaricom retries. |
| 26 | Webhook Spoofing / Foreign IP | Malicious attacker sends forged M-Pesa STK callback from IP `197.232.1.5`. | CIDR IP whitelist filter detects IP outside `196.201.214.0/24`. Returns HTTP `403 Forbidden`. Payload never reaches payment processor. |
| 27 | Webhook Response Timeout (>5s) | Telecommunications network delay or slow DB write takes >5,000ms. | Fast ACK path decouples receipt from settlement: raw payload saved in <500ms; HTTP 200 returned immediately. Settlement handled asynchronously. |
| 28 | Stalled Payment (Dropped Webhook)| Customer enters correct PIN, funds debited by Safaricom, but webhook dropped due to internet outage. | Background reconciliation worker polls `/mpesa/stkpushquery/v1/query` after 90 seconds. Query confirms `ResultCode == 0`; payment settled identically to webhook. |
| 29 | Expired Booking Payment Arrival | Customer enters PIN 20 minutes after slot reservation, after 15-minute TTL sweep marked obligation `cancelled`. | Payment settles as `completed` (funds safe in merchant account), but allocation engine detects cancelled obligation. Funds credited to customer unallocated balance; slot not double-booked. |
| 30 | Browser Redirect Tampering | Malicious user enters PIN cancellation on phone, but manipulates browser to redirect to `/booking/success?status=completed`. | System enforces Zero-Browser-Redirect rule. Frontend status endpoint polls backend; backend verifies `payments.status == 'cancelled'`. Entitlement withheld. |
| 31 | Double Earning Credit Prevention | Payment allocation processed twice concurrently due to race condition. | Unique constraint `uq_professional_earnings_allocation_id` causes second transaction to fail, preventing double-crediting of therapist balance. |
| 32 | Unbalanced General Ledger Entry | Service attempts to post ledger transaction with Debit KES 1,000 and Credit KES 900. | Database trigger `trg_ledger_transaction_balance` throws exception: Debits != Credits. Transaction aborts. |
| 33 | Ledger Tampering Attempt | Database administrator attempts `UPDATE ledger_entries SET amount = 500 WHERE id = :id` on a posted entry. | Database trigger `trg_ledger_entry_immutable` executes `BEFORE UPDATE`, raises exception, and aborts statement. |
| 34 | Excessive Refund Attempt | Client requests KES 4,000 refund on a KES 3,000 settled consultation. | Refund service enforces refund ceiling $\sum \text{Refund} \le \text{Payment}$. Rejects request with HTTP `400 Bad Request` (`REFUND_EXCEEDS_PAYMENT_AMOUNT`). |
| 35 | Staff Account Brute Force | Attacker submits 5 incorrect passwords for an admin account within 2 minutes. | 5th failure sets `locked_until = now() + 30 minutes`. 6th attempt returns HTTP `423 Locked`. Lockout persists until time elapses or admin reset. |
| 36 | Session Revocation during Call | Platform admin suspends user account while user is in active video consultation. | Admin mutation updates `account_status = 'suspended'` and sets `auth_sessions.is_revoked = True`. Next API call by user returns HTTP `401 Unauthorized` (`SESSION_REVOKED`). |
| 37 | Curriculum Preservation on Moderation | Content moderator unpublishes an educational course due to clinical copyright dispute. | Programme `publication_status` set to `'suspended'`. Modules, lessons, and existing learner enrolments remain intact in DB. |
| 38 | Blind Safeguarding Escalation | Customer support agent escalates a ticket mentioning suicide ideation to safeguarding. | Ticket closed with status `escalated_to_safeguarding`. Support agent receives HTTP 200 acknowledgment without safeguarding case ID or reference code. |
| 39 | Mandatory Notification Opt-Out Attempt | User submits preference update setting `channel_email = False` for `security` alerts. | Preferences service detects mandatory non-opt-outable category under DPA Section 30. Returns HTTP `400 Bad Request` (`MANDATORY_ALERT_OPT_OUT_PROHIBITED`). |
| 40 | Cryptographic Audit Hash Tampering | Attacker with direct DB access alters `actor_role` from `'support_agent'` to `'platform_admin'` in row 500. | Forensic validation script traverses hash chain. At row 501, $H_{500} \ne \text{prev\_hash}_{501}$. Chain break detected immediately at sequence 500. |
| 41 | Sensitive Access without Justification | Practitioner requests download URL for patient intake form with `access_reason = "view"`. | Validation dependency enforces minimum 10 characters and non-trivial justification. Returns HTTP `422 Unprocessable Entity` (`INVALID_ACCESS_REASON`). |
| 42 | Unacknowledged Privacy Notice Gate | Platform enacts privacy notice `v2.0`; user logs in having acknowledged only `v1.0`. | Authentication middleware detects unacknowledged active version. Blocks request with HTTP `403 Forbidden` (`PRIVACY_NOTICE_ACKNOWLEDGEMENT_REQUIRED`). |
| 43 | DSR Erasure Blocked by Legal Hold | Client accused in active safeguarding investigation submits DSR right-to-be-forgotten erasure request. | DSR service checks `data_retention_holds`. Finds active `safeguarding_hold`. Rejects erasure with HTTP `409 Conflict` (`ERR_ACTIVE_HOLD_BLOCKS_ERASURE`). |

---

## 9. Conclusion & Next Steps for BE-WS14 QA Assurance

This comprehensive specification mining report documents the complete landscape of upstream engineering contracts, technical invariants, and failure handling mechanisms across Groups A, E, and F, as well as their lateral interfaces with Groups B, C, and D. 

The findings herein directly supply the authoritative criteria needed for:
1. Writing the **BE-WS14 Master Test Strategy** and **API Contract Test Strategy**.
2. Implementing automated contract testing suites verifying OpenAPI schemas, error envelopes, and authentication boundaries.
3. Establishing the **PostgreSQL Verification Matrix** ensuring database triggers, RLS policies, and exclusion constraints are tested strictly against PostgreSQL (explicitly rejecting SQLite).
4. Populating the **Group A–F Test Dependency Register** with exact fixture requirements and verification commands.
