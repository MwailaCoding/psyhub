# Group A Engineering Specification & Dispatch Mining Report
**Document ID:** SPEC-MINER-GROUP-A-BATCH1-001  
**Target:** Group A (Backend Foundation: Technical Lead A00 & Specialists A01–A06)  
**Authority:** `PsychHub_Batch_1_Master_Execution_and_Agent_Dispatch_Blueprint_v1.0.pdf`, `docs/specifications/wave1_group_a/`, and `ORIGINAL_REQUEST.md`  
**Date:** 2026-11-10T21:42:00Z  
**Author:** `spec_miner_batch1_blueprint`

---

## 1. Observation

Direct evidentiary citations extracted from governing project documentation:

### 1.1 `PsychHub_Batch_1_Master_Execution_and_Agent_Dispatch_Blueprint_v1.0.pdf`
- **Page 2, Section 1 (Mandate & Boundaries):**
  > "Group A remains the foundation owner from the preceding wave. Batch 1 consumes the accepted shared foundation contracts; it must not recreate the database package, storage abstraction, queue or core contracts."
- **Page 2, Section 2 (Governing Product & Architecture Invariants):**
  > "The backend is authoritative for business state. Critical operations must be idempotent, failures persisted and recoverable, and sensitive access audited. Use a modular monolith with documented module interfaces; do not introduce microservices or independent domain databases for this batch. The Phase 5 database package remains authoritative. No duplicate ORM models, secondary Alembic histories or uncoordinated schema changes."
- **Page 3, Section 3 (Batch 1 Execution Topology):**
  - Track A (Identity & access: B01, B02; B00 oversight): Start condition = *"Accepted foundation contracts and database access interface."*
  - Track B (Professional lifecycle: B03–B06; B00 oversight): Start condition = *"Identity contracts stable; document storage contract accepted."*
  - Track C (Marketplace authoring: C01–C04; C00 oversight): Start condition = *"Identity/ownership contract and storage interface stable."*
- **Page 4, Section 5 (Group C - Marketplace & Learning):**
  > "C03 — Resource management and storage: Consume Group A's accepted IStorageService abstraction and private Cloudflare R2 integration."
- **Page 6, Section 7 (Cross-Group Contract Register):**
  - Contract `B1-CON-08`: Producer = `A` → Consumer = `B/C/E`.
  - Minimum Content / Invariant: *"Database session provider, config, storage, worker/outbox, logging and shared interfaces."*
  - Gate: *"Wave 1 foundation acceptance."*
- **Page 7, Section 9 (Database and Migration Governance):**
  - Canonical models: *"Confirm backend imports from top-level database package; no duplicated models or migration history. Mandatory."*
  - Transactional outbox: *"Inspect actual schema and implementation; identify producer/consumer transaction semantics. Do not assume existence."*
  - RLS: *"Verify enabled/forced policies, SET LOCAL context, app role privileges, non-superuser and NOBYPASSRLS. Native PostgreSQL test."*
  - Migration history: *"One canonical Alembic chain; review every revision and rollback/recovery considerations. Mandatory."*
  - Governance Rule: *"No ordinary specialist directly modifies the authoritative schema. Schema proposals must include current schema evidence, rationale, affected entities, data migration/backfill, locking/downtime impact, rollback/forward-recovery plan, test evidence and explicit approval."*
- **Page 9, Section 11 (Roster Control):**
  > "Roster control: W2-PLAN-002 ranges imply 55 group positions across A00–A06 and B00–G07, while the Wave 1 report claims 53 specialist roles. Preserve all existing IDs and resolve the discrepancy against original roster evidence before individual dispatch. Do not delete or renumber agents."
- **Page 10, Section 14 (Testing & Acceptance Matrix):**
  > "Database: Native PostgreSQL 18 migrations, RLS, constraints, transaction isolation, locking and role privileges. Wave 1 report states 44 of 76 collected database tests passed; the remaining tests were skeletons awaiting PostgreSQL 18 execution. Do not report 76/76 passing. Re-run relevant tests on the integrated candidate and attach raw evidence."
- **Page 11, Section 18 (Recommended Immediate Sequence):**
  - Action 5: *"Verify Wave 1 foundation acceptance and targeted database facts. Exit evidence: Evidence-backed readiness report."*

### 1.2 `docs/specifications/wave1_group_a/` Engineering Baseline
- **`be_ws01_acceptance_criteria.md` (Deliverable 14):**
  - **AC-R1-01 to AC-R1-07 (Lines 98–108):** Strict modular monolith directory layout (`backend/app/{core, modules, api, schemas}/`); domain module isolation; application factory `create_app(settings)`; modern `@asynccontextmanager def lifespan(app)`; master route mounting under `/api/v1`; hierarchical FastAPI `Depends` tree (`get_db`, `get_rls_db`, `get_current_principal`); RFC 7807 global exception handler emitting `ApiErrorEnvelope`.
  - **AC-R2-01 to AC-R2-11 (Lines 109–123):** Zero ORM model duplication (exclusive import from `psychhub_db.models`); zero Alembic migration in `backend/`; out-of-band migrations only (prohibited during lifespan); session cleanup in `finally:` block; atomic `transaction_context` with savepoints (`begin_nested()`); read-only transaction mode (`SET TRANSACTION READ ONLY`); RLS context scoping using parameterized `set_config(..., true)` with `is_local=true`; `QueuePool` checkin listener executing `RESET ALL` and clearing custom GUCs; hardware/database invariants: `btree_gist` exclusion constraint `ex_slot_reservations_no_overlap` for booking slots, trigger `trg_ledger_transaction_balance` enforcing $\sum \text{debits} - \sum \text{credits} = 0.00$, and trigger `trg_ledger_entry_immutable`.
  - **AC-R3-01 to AC-R3-08 (Lines 124–135):** Pydantic Settings v2 (`AppSettings`) with typed sub-models (`DatabaseConfig`, `SecurityConfig`, `StorageConfig`, `WorkerConfig`); credentials masked with `pydantic.SecretStr`; 4 discrete environments (`development`, `testing`, `staging`, `production`) with fail-closed production validation; sanitized `.env.example` with zero secrets; strict CORS origin whitelisting; mandatory security headers (HSTS, CSP, X-Frame-Options: DENY, X-Content-Type-Options: nosniff, Referrer-Policy); Redis sliding-window token bucket rate limiter (Auth: 10/min, Public: 100/min, Auth: 300/min); `SensitiveDataRedactionFilter` replacing PII and tokens with `***REDACTED***`.
  - **AC-R4-01 to AC-R4-08 (Lines 213–224):** Cloud storage mediated exclusively through `IStorageProvider`; Cloudflare R2 S3 adapter; private bucket isolation (direct public HTTP GET disabled, returning 403); presigned direct PUT upload with SHA-256 checksum binding (`x-amz-checksum-sha256`) and MIME guards; tiered download TTLs (Safeguarding: 5m / 300s, Clinical: 10m / 600s, Recordings: 15m / 900s, Credentials: 15m / 900s, Public: 24h); zero binary in PostgreSQL (`storage_ref`, `sha256_checksum`, `mime_type`, `file_size_bytes` metadata only); antivirus scanning hook (`pending_scan` -> `available` / `quarantined`); retryable two-phase deletion (PostgreSQL `deletion_pending` + ARQ task).
  - **AC-R5-01 to AC-R5-10 (Lines 225–238):** Structured JSON logging; `X-Correlation-ID` (UUID v4) tracing; health probes (`/health/live`, `/health/ready`); ARQ async Redis queue with deduplication and exponential backoff; Transactional Outbox pattern polling with `FOR UPDATE SKIP LOCKED`; publication and freeze of all 8 shared contracts (`v1.0.0`).
- **`shared_contract_catalogue.md` (Deliverable 10, Lines 24–43, 76–86):**
  - Authoritative 8 Frozen Shared Contracts:
    1. `contracts.database.session.v1` — Database Session & Transaction Access Contract
    2. `contracts.auth.principal.v1` — Authenticated Principal & Authorization Dependency Interface
    3. `contracts.api.response_conventions.v1` — API Errors & Response Conventions Contract (RFC 7807)
    4. `contracts.storage.provider.v1` — Storage Provider Contract (Cloudflare R2, presigned URLs)
    5. `contracts.events.audit.v1` — Audit Event Envelope Contract
    6. `contracts.events.domain.v1` — Domain Event Envelope Contract
    7. `contracts.jobs.background.v1` — Background Job Interface Contract
    8. `contracts.config.access.v1` — Configuration Access Contract
- **`backend_repository_architecture_diagram.md` (Deliverable 02, Lines 120–244):**
  - Defines absolute physical layout for `backend/app/core/`, `backend/app/api/`, `backend/app/modules/`, `backend/app/shared/`, and `backend/tests/`.
- **`implementation_task_breakdown.md` (Deliverable 12, Lines 24–37):**
  - Defines 11 Work Packages (WP-01 to WP-11), 41 Task Tickets, and 89 Story Points for BE-WS01 implementation.

### 1.3 Teamwork Orchestrator Dispatch Record
- **`.agents/teamwork/orchestrator/DISPATCH.md` (Lines 459–520):**
  - Formulates approved technical lead assignment for A00 and specialists A01–A06.
  - Lists the 9 mandatory deliverables required from Group A (Lines 508–517).
  - Explicitly states required consolidated handoff contents (Line 518).

---

## 2. Logic Chain

1. **Hierarchy of Authority & Role of Group A:**
   - From the Master Blueprint (Page 2, §1 and Page 6, §7 `B1-CON-08`), Group A is the authoritative producer of the backend foundation upon which all Batch 1 groups (Group B Identity, Group C Marketplace/Learning, Group E Payments/Finance) depend.
   - Batch 1 cannot pass gate G-B1 or execute dependent domain work without an accepted, verified Group A foundation.

2. **Decomposition of Group A into A00 and Specialists A01–A06:**
   - From `orchestrator/DISPATCH.md` (§R1–§R5) and the 11 Work Packages in `implementation_task_breakdown.md`, Group A responsibilities are partitioned into clean, non-overlapping ownership areas:
     - **A00**: Technical Lead, architectural integrity, multi-agent coordination, handoff consolidation.
     - **A01**: FastAPI application lifecycle, application factory, router aggregation under `/api/v1`, health probes, package structure (WP-01, WP-02).
     - **A02**: Shared typed contracts (`app.core.contracts.v1`), RFC 7807 error envelopes, universal response schemas, pagination dependencies (WP-05, WP-11).
     - **A03**: Integration of independent `psychhub_db` package, SQLAlchemy 2.x session lifecycle (`get_db`), transaction context manager, savepoint handling, rollback helpers, read-only mode (WP-03, WP-04 partial).
     - **A04**: Strongly typed configuration (`AppSettings`), multi-environment matrix, secret isolation (`SecretStr`), Cloudflare R2 private storage abstraction, presigned URL lifespans, zero binary in DB (WP-06, WP-07).
     - **A05**: Request-scoped security context, PostgreSQL RLS session variables (`SET LOCAL app.current_user_id`), connection pool sanitization (`RESET ALL`), sensitive data redaction filter, audit event hooks, security headers (WP-04 partial, WP-08, WP-10).
     - **A06**: ARQ background worker engine, PostgreSQL Transactional Outbox pattern (`outbox_events` with `SKIP LOCKED`), physical schema verification, independent QA and technical review support (WP-09, Deliverable 14 verification).

3. **Derivation of the 9 Mandatory Deliverables:**
   - Directly codified in `orchestrator/DISPATCH.md:508–517`:
     1. Working backend foundation
     2. A01–A06 task and ownership register
     3. Shared contracts catalogue
     4. Database integration documentation
     5. Configuration and security documentation
     6. Storage and worker interface documentation
     7. Group A test report
     8. Known defects and unresolved decision register
     9. Consolidated Group A handoff

4. **Derivation of Explicit Architectural Constraints:**
   - Reconciled from Blueprint Page 2 (§2), Page 7 (§9), Page 10 (§14), and Deliverable 14 (`be_ws01_acceptance_criteria.md`):
     - **Constraint 1:** Zero ORM model duplication (`backend/app/` must never declare models; consume `psychhub_db.models`).
     - **Constraint 2:** Single canonical Alembic history (`backend/` must never have an `alembic/` folder; migrations run out-of-band under `db_migrator`).
     - **Constraint 3:** Zero binary data in PostgreSQL (`BYTEA` / `LargeBinary` prohibited; metadata only).
     - **Constraint 4:** Secrets masked with `pydantic.SecretStr`; zero plaintext secrets in repo, logs, or exception traces.
     - **Constraint 5:** Connection pool sanitization via `RESET ALL` on `QueuePool` checkin to eliminate cross-request RLS leakage.
     - **Constraint 6:** No unverified outbox tables; physical schema must be inspected first, and missing entities submitted via formal schema proposal.
     - **Constraint 7:** Modular monolith layout; strictly zero microservices.

5. **Derivation of Testing and Verification Standards:**
   - Multi-tier testing framework enforcing 100% pass rate:
     - Tier 1: Unit tests (fast, isolated, mocked).
     - Tier 2: Mocked integration tests (FastAPI TestClient with mock sessions and storage).
     - Tier 3: Real PostgreSQL integration tests (transaction rollback, savepoints, read-only 25006 error, RLS isolation, `QueuePool` checkin `RESET ALL`, `btree_gist` 23P01 error, zero-sum ledger balance trigger).
     - Tier 4: Live Cloudflare R2 tests (presigned PUT, presigned GET, direct access 403 Forbidden).
   - Strict reporting rule from Blueprint Page 10 (§14): *Never report skipped or unexecuted tests as passed; attach raw execution outputs.*

---

## 3. Detailed Specification Mining Findings

### 3.1 Specialist Roles, Responsibilities, Target Files & Boundaries

#### **Agent A00 — Technical Lead / Coordinator / Consolidated Handoff**
- **Role:** Independent Technical Lead and Chief Foundation Architect for Group A.
- **Responsibilities:**
  - Lead and direct specialists A01–A06 through structured execution phases.
  - Enforce strict file and module ownership boundaries to prevent concurrent write collisions.
  - Reconcile cross-specialist interfaces (e.g., A01 lifespan pre-warming vs. A03 DB pool; A03 DB session vs. A05 RLS context; A04 config vs. all components).
  - Manage cross-group alignment with downstream leads (B00, C00, E00) and Chief Architect (Agent 00).
  - Verify compliance with governing documents and acceptance criteria.
  - Compile the 9 mandatory deliverables and author the final consolidated Group A handoff report.
- **Target Files Owned:**
  - `.agents/teamwork/orchestrator/PROJECT.md`
  - `.agents/teamwork/orchestrator/plan.md`
  - `.agents/teamwork/orchestrator/GATE_STATUS.md`
  - `.agents/teamwork/orchestrator/handoff.md` (Consolidated Group A Handoff)
  - `docs/specifications/wave1_group_a/be_ws01_acceptance_criteria.md` (co-authored with A06)
- **Boundaries & Exclusions:**
  - Does NOT directly write domain feature code; acts as coordinator, reviewer, and integrator.
  - Does NOT approve own work without independent verification (collaborates with A06 and Group G).

---

#### **Agent A01 — FastAPI Application Lifecycle, Structure & Core Endpoints**
- **Role:** Application Runtime & Lifecycle Specialist.
- **Responsibilities:**
  - Build the FastAPI modular monolith application factory (`create_app(settings)`).
  - Implement modern `@asynccontextmanager def lifespan(app: FastAPI)` managing startup (pre-warming database connection pool, checking Redis connectivity) and graceful shutdown (pool draining, worker termination).
  - Implement top-level router hierarchy mounting `/api/v1` prefix (`MasterRouter`).
  - Implement shallow and deep health probes: `/health/live` (200 OK liveness) and `/health/ready` (readiness checking PostgreSQL and Redis connectivity).
  - Establish backend repository layout and package scaffolding (`app/`, `app/core/`, `app/modules/`, `app/api/`).
- **Target Files Owned:**
  - `backend/app/main.py`
  - `backend/app/core/lifespan.py`
  - `backend/app/api/v1/api_router.py`
  - `backend/app/api/health.py`
  - `backend/app/__init__.py`, `backend/app/core/__init__.py`, `backend/app/api/__init__.py`
  - `backend/tests/unit/test_lifespan.py`, `backend/tests/unit/test_health.py`
- **Boundaries & Exclusions:**
  - Must NOT duplicate ORM models or Alembic files.
  - Must NOT implement domain business logic (auth, payments, profiles, marketplace).
  - Must NOT implement database session internals (owned by A03) or configuration models (owned by A04).

---

#### **Agent A02 — Shared Typed Contracts, API Conventions & Error Handling**
- **Role:** Shared Contracts & API Protocol Specialist.
- **Responsibilities:**
  - Define and publish the 8 frozen shared contracts (`v1.0.0`) in `backend/app/core/contracts/`.
  - Implement standard universal response envelopes: `ApiResponse[T]`, `PaginatedResponse[T]`.
  - Implement RFC 7807 compliant error envelope: `ApiErrorEnvelope` (`ProblemDetails`).
  - Implement global exception handlers translating domain exceptions and validation errors into uniform JSON envelopes with HTTP status codes and correlation IDs.
  - Implement common pagination, sorting, and filtering dependencies (`page`, `page_size`, `sort_by`, `order`, `filter`, cursor pagination).
  - Provide downstream mock test harnesses (`contracts/testing/`) for Groups B–F.
- **Target Files Owned:**
  - `backend/app/core/contracts/__init__.py`
  - `backend/app/core/contracts/database.py`, `auth.py`, `responses.py`, `storage.py`, `audit.py`, `domain.py`, `jobs.py`, `config.py`
  - `backend/app/core/exceptions.py`
  - `backend/app/api/responses.py`
  - `backend/app/api/dependencies/common.py`
  - `backend/app/api/middleware/error_handler.py`
  - `backend/tests/contracts/test_shared_contracts.py`
- **Boundaries & Exclusions:**
  - Must NOT modify contract signatures without formal RFC approval and major version bump (`v2.0.0`).
  - Must NOT implement domain-specific business exceptions; provides base exception classes and handlers.

---

#### **Agent A03 — Database Session Integration, Transaction Boundary**
- **Role:** Database Integration & Transaction Architect.
- **Responsibilities:**
  - Integrate backend directly with the existing independent `psychhub_db` package (`>=0.1.0`).
  - Configure SQLAlchemy 2.x engine, connection pool (`QueuePool` with native psycopg 3 C-extensions), timeouts, and recycling.
  - Implement request-scoped database session provider (`get_db`) with safe cleanup in `finally:` block.
  - Implement explicit transaction context manager (`transaction_context`) enforcing atomic commits and rollbacks on uncaught exceptions.
  - Implement nested savepoints (`session.begin_nested()`).
  - Implement read-only transaction mode (`transaction_context(read_only=True)`) executing `SET TRANSACTION READ ONLY;` and rolling back upon exit.
  - Author developer documentation for domain modules on session consumption and transaction semantics.
- **Target Files Owned:**
  - `backend/app/core/database.py`
  - `backend/app/api/dependencies/database.py`
  - `backend/tests/integration/test_db_session.py`
  - `backend/tests/integration/test_transactions.py`
  - `docs/guides/database_integration_guide.md`
- **Boundaries & Exclusions:**
  - Strictly FORBIDDEN from creating ORM models in `backend/app/` (imports from `psychhub_db.models`).
  - Strictly FORBIDDEN from creating Alembic migration chains in `backend/` or executing migrations during FastAPI startup.
  - Does NOT alter database schema, triggers, or constraints.
  - Coordinates RLS variable injection with A05.

---

#### **Agent A04 — Configuration Management & Storage Abstraction - Cloudflare R2**
- **Role:** Configuration, Secrets & Object Storage Specialist.
- **Responsibilities:**
  - Implement strongly typed Pydantic Settings v2 configuration (`AppSettings`) partitioned into `DatabaseConfig`, `SecurityConfig`, `StorageConfig`, `WorkerConfig`.
  - Implement multi-environment isolation (`development`, `testing`, `staging`, `production`) with fail-closed production validation.
  - Type all sensitive values (credentials, keys, passwords) as `pydantic.SecretStr` to prevent leakage into logs, `repr()`, or exceptions.
  - Create sanitized `.env.example` with placeholders only (zero production secrets or real API keys).
  - Implement provider-independent storage interface (`IStorageProvider` Protocol).
  - Implement concrete Cloudflare R2 client using S3-compatible APIs.
  - Enforce private bucket isolation (direct public web access permanently disabled).
  - Implement presigned upload PUT URLs with SHA-256 checksum binding (`x-amz-checksum-sha256`) and MIME type validation.
  - Implement tiered presigned download URLs: Safeguarding (5m / 300s), Clinical (10m / 600s), Recordings (15m / 900s), Credentials (15m / 900s), Public (24h / 86400s).
  - Implement antivirus scanning state machine hook (`pending_scan` -> `available` / `quarantined`).
  - Implement retryable two-phase deletion (PostgreSQL `deletion_pending` + asynchronous R2 deletion).
  - Enforce zero binary storage in PostgreSQL: stores metadata, SHA-256, MIME, and reference URI only.
- **Target Files Owned:**
  - `backend/app/core/config.py`
  - `backend/.env.example`
  - `backend/app/shared/storage/__init__.py`
  - `backend/app/shared/storage/interfaces.py`
  - `backend/app/shared/storage/r2_provider.py`
  - `backend/app/api/dependencies/storage.py`
  - `backend/tests/unit/test_config.py`
  - `backend/tests/integration/test_storage_presigned.py`
- **Boundaries & Exclusions:**
  - Must NOT commit `.env` or real secrets to git.
  - Must NOT store raw binary blobs in PostgreSQL (`BYTEA` or `LargeBinary` types are prohibited).
  - Business modules must never instantiate raw `boto3` clients directly.

---

#### **Agent A05 — Security Context, RLS Session Variables & Audit Hooks**
- **Role:** Platform Security, RLS & Observability Specialist.
- **Responsibilities:**
  - Implement request-scoped security context (`SecurityContext`, authenticated principal, roles, permissions).
  - Implement default-deny authorization policy when security context is absent.
  - Implement PostgreSQL Row-Level Security (RLS) context propagation via transaction-local variables: `SELECT set_config('app.current_user_id', :uid, true)`, `app.current_role`, `app.current_tenant_id` (`is_local=true`).
  - Implement connection pool sanitization: SQLAlchemy `QueuePool` checkin listener executing `RESET ALL` in autocommit mode upon returning connections to the pool.
  - Implement shared audit hooks for sensitive operations (`AuditEventEnvelope`, dispatcher, tamper-evident recording) without logging credentials or PII.
  - Implement sensitive data redaction filter in structured logging (`SensitiveDataRedactionFilter` replacing PII, Kenyan national ID numbers, and tokens with `***REDACTED***`).
  - Implement security middleware: strict CORS origin whitelisting, `SecurityHeadersMiddleware` (HSTS, CSP, X-Frame-Options: DENY, X-Content-Type-Options: nosniff, Referrer-Policy), TrustedHostMiddleware.
  - Implement Redis-backed sliding-window token bucket rate limiter dependency (Auth: 10/min, Public: 100/min, Auth: 300/min) emitting HTTP 429 with `Retry-After`.
- **Target Files Owned:**
  - `backend/app/core/security.py`
  - `backend/app/core/logging.py`
  - `backend/app/api/dependencies/auth.py`
  - `backend/app/api/middleware/security.py`
  - `backend/app/api/middleware/correlation.py`
  - `backend/app/shared/audit/__init__.py`, `schemas.py`, `dispatcher.py`
  - `backend/tests/integration/test_rls_isolation.py`
  - `backend/tests/unit/test_security.py`
- **Boundaries & Exclusions:**
  - Does NOT implement business domain authorization logic (e.g., whether a specific doctor is allowed to practice).
  - Must NOT log plaintext passwords, session secrets, or sensitive medical intake data.
  - Coordinates with A03 so that `get_rls_db` sets GUCs inside transaction boundaries.

---

#### **Agent A06 — Worker/Outbox Foundations & Specialist Coordination/QA Support**
- **Role:** Asynchronous Processing, Outbox Architecture & QA Specialist.
- **Responsibilities:**
  - Implement asynchronous task processing engine powered by ARQ (Async Redis Queue) running native `asyncio` workers.
  - Implement job deduplication via `job_id`, configurable timeouts, exponential retry backoff, jitter, and dead-letter queue (DLQ) support.
  - Implement the PostgreSQL Transactional Outbox pattern: cross-domain events written to `outbox_events` table within initiating business transaction.
  - Implement outbox relay poller retrieving pending events using `SELECT ... FOR UPDATE SKIP LOCKED`.
  - Enforce physical schema verification rule: inspect actual database schema first; document gaps as change proposals rather than inventing nonexistent tables.
  - Implement correlation ID propagation into asynchronous background jobs.
  - Provide independent QA and technical review support for Group A deliverables: verify compliance against Phase 1–5 baselines and master acceptance criteria.
- **Target Files Owned:**
  - `backend/app/shared/jobs/__init__.py`, `interfaces.py`, `engine.py`, `worker.py`
  - `backend/app/shared/events/__init__.py`, `schemas.py`, `bus.py`, `outbox.py`
  - `backend/tests/integration/test_outbox_integration.py`
  - `scripts/verify_wave1_group_a.py` (Automated verification script)
- **Boundaries & Exclusions:**
  - Must NOT create or alter physical database outbox tables without formal schema change approval.
  - Does NOT approve own implementation as independent QA (collaborates with A00 and submits to Group G for final gate).

---

### 3.2 The 9 Mandatory Deliverables Required from Group A

Directly extracted from `orchestrator/DISPATCH.md` (Lines 508–517) and cross-referenced with `be_ws01_acceptance_criteria.md`:

| Deliverable # | Title | Exact Content & Required Structure | Owner |
|---|---|---|---|
| **D1** | **Working Backend Foundation** | Complete, runnable FastAPI application codebase implementing modular monolith layout under `backend/app/`: application factory `create_app()`, async lifespan manager with pool pre-warming/drainage, master route aggregation under `/api/v1`, health probes (`/health/live`, `/health/ready`), global RFC 7807 error handlers, composable DI tree, and middleware chain. | A01 (with A00) |
| **D2** | **A01–A06 Task and Ownership Register** | Comprehensive Work Breakdown Structure (WBS) detailing all 11 Work Packages (WP-01 to WP-11), 41 atomic task tickets, story point estimates (89 SP total), explicit file ownership maps, dependency prerequisites, and sequential PR integration order. | A00 & A06 |
| **D3** | **Shared Contracts Catalogue** | Authoritative, frozen catalogue of all 8 shared contracts (`v1.0.0`) in `app.core.contracts`: typed Python Protocols, Pydantic v2 request/response schemas, configuration parameters, mock test harness, and failure semantics for downstream consumption by Groups B–F. | A02 & A00 |
| **D4** | **Database Integration Documentation** | Architecture specification and developer integration guide for consuming `psychhub_db` without ORM model duplication: connection pool tuning (`QueuePool` + psycopg 3), session lifecycle (`get_db`, `get_rls_db`), atomic transaction context managers, savepoint handling (`begin_nested()`), read-only enforcement, and connection pool sanitization (`RESET ALL`). | A03 & A00 |
| **D5** | **Configuration and Security Documentation** | Specification and developer guide for typed `AppSettings` (Pydantic Settings v2), 4-tier environment matrix (`dev`, `test`, `staging`, `prod`), secrets isolation (`SecretStr`), sanitized `.env.example`, CORS whitelisting, security headers, rate limiting, and sensitive data telemetry redaction. | A04 & A05 |
| **D6** | **Storage and Worker Interface Documentation** | Architectural guide for `IStorageProvider` abstraction, Cloudflare R2 S3 adapter, private bucket isolation, tiered presigned URL lifespans, zero binary in PostgreSQL rule, ARQ async worker engine, and Transactional Outbox pattern with physical schema inspection report. | A04 & A06 |
| **D7** | **Group A Test Report** | Exhaustive test execution report covering unit tests, mocked integration tests, live PostgreSQL tests, and live Cloudflare R2 tests: exact test commands, duration, pass/fail counts, and 100% pass rate evidence (with zero skipped tests reported as passed). | A00 & A06 |
| **D8** | **Known Defects and Unresolved Decision Register** | Documented inventory of risks (R-01 to R-10), Architecture Decision Records (ADR-01 to ADR-08), database schema facts/discrepancies (34-table vs. 86-table reconciliation), and unresolved policy decisions (APP-01 to APP-05, UDRs) kept configurable without unapproved activation. | A00 & A06 |
| **D9** | **Consolidated Group A Handoff** | Final comprehensive group-level delivery report from A00 to Agent 00 containing: Agent ID and group, blueprint sections used, branches and commits, files created or modified, implemented functionality, contracts published/consumed, exact test commands and results, security review, known defects, remaining integration requirements, and formal gate status (`ACCEPTED` / `READY FOR REVIEW`). | A00 |

---

### 3.3 Explicit Architectural & Governance Constraints

1. **Zero Database Model Duplication:**
   - No SQLAlchemy ORM model classes or subclasses of `DeclarativeBase` may be defined in the backend codebase (`backend/app/`).
   - The backend MUST exclusively import models from `psychhub_db.models` (the Phase 5 authoritative package).
2. **Strict Schema & Migration Governance:**
   - Zero Alembic migrations (`alembic.ini`, `versions/`) in `backend/`.
   - Single canonical migration chain in `database/alembic/`.
   - No migrations may run during FastAPI application startup/lifespan. Migrations are executed out-of-band by the `db_migrator` role.
   - Ordinary specialists are strictly forbidden from modifying database schema or migrations. Schema proposals must include evidence, rationale, migration/backfill, locking/downtime impact, rollback plan, and formal approval.
   - Transactional outbox tables must not be invented; physical schema must be inspected first, and any missing tables reported as formal schema change proposals.
3. **Secrets Management & Zero Secret Leakage:**
   - Zero plaintext secrets, credentials, tokens, or private keys in source code, configuration files, git commits, or `.env.example`.
   - All sensitive settings MUST use `pydantic.SecretStr` so that string conversion, `repr()`, and serialization render `**********`.
   - Production mode must fail closed if required secrets are missing or permissive defaults (debug mode, wildcard CORS) are enabled.
   - Exception messages and log payloads must sanitize/redact secrets, tokens, passwords, and sensitive PII (Kenyan IDs, phone numbers).
4. **Zero Binary Storage in PostgreSQL:**
   - Inserting raw binary file bytes (`BYTEA`, `LargeBinary`) into PostgreSQL columns is strictly prohibited.
   - PostgreSQL stores relational metadata only: storage reference URI (`storage_ref`), SHA-256 checksum (`sha256_checksum`), MIME type (`mime_type`), and file byte size (`file_size_bytes`).
   - File binaries reside exclusively in private Cloudflare R2 object storage.
5. **Private Storage & Presigned URL Bounding:**
   - All Cloudflare R2 storage buckets are strictly private; direct public web access is permanently disabled (HTTP 403).
   - Client access occurs via time-bounded presigned URLs generated server-side.
   - Tiered presigned download TTLs: Safeguarding (5 min / 300s), Clinical (10 min / 600s), Recordings (15 min / 900s), Credentials (15 min / 900s), Public (24 hours / 86400s).
   - Presigned upload URLs require SHA-256 checksum binding (`x-amz-checksum-sha256`) and MIME type validation.
   - Uploaded files enter a `pending_scan` status; downloads are blocked until verified clean.
6. **Modular Monolith Layout (Zero Microservices):**
   - Backend is a modular monolith inside a single codebase.
   - No microservice partitioning, independent domain databases, or distributed RPCs.
   - Clean module boundaries under `backend/app/modules/` with encapsulated services and routers.
7. **Least Privilege & Default-Deny Authorization:**
   - Default-deny access policy: unauthenticated requests or requests missing security context are denied by default.
   - App connects to PostgreSQL under the least-privilege `db_app` role (non-superuser, NOBYPASSRLS).
   - Database operations subject to Row-Level Security (`FORCE ROW LEVEL SECURITY`).
8. **RLS Context Scoping & Connection Pool Sanitization:**
   - RLS parameters (`app.current_user_id`, `app.current_role`, `app.current_tenant_id`) must be set via `SELECT set_config(..., true)` with `is_local=true` so they revert on transaction commit or rollback.
   - Connection pool checkin listener on SQLAlchemy `QueuePool` MUST execute `RESET ALL` and clear custom GUCs in autocommit mode upon connection checkin to prevent cross-request context leakage across pooled connections.
9. **Concurrency & Hardware Invariant Protection:**
   - Booking slot conflict prevention relies on PostgreSQL `btree_gist` exclusion constraint `ex_slot_reservations_no_overlap` (error 23P01 mapped to HTTP 409).
   - Financial ledger postings rely on database trigger `trg_ledger_transaction_balance` verifying $\sum \text{debits} - \sum \text{credits} = 0.00$.
   - Posted ledger entries are immutable via trigger `trg_ledger_entry_immutable`.
10. **Unresolved Product & Policy Decisions Isolation:**
    - Unresolved clinical, commercial, or safeguarding policies (e.g., therapist-client relationship trigger APP-01, tariff/commission rates APP-02, adolescent consent workflows APP-03) must NOT be hardcoded or activated. They must remain configurable technical engines with unapproved values inactive.

---

### 3.4 Testing and Verification Requirements

#### **Four Verification Tiers**
1. **Unit Testing:**
   - Fast, isolated tests running without external dependencies.
   - Test configuration validation across environments, default values, and `SecretStr` string masking.
   - Test application factory instantiation (`create_app`), lifespan context manager flow, and route mounting.
   - Test response envelope serialization, RFC 7807 error serialization, and pagination query parsing.
   - Test security headers injection, CORS origin validation, and log redaction filters.
   - Test storage provider protocol compliance, presigned URL parameter formatting, and TTL limits.
   - Test ARQ task serialization, retry backoff calculation, and deduplication logic.
2. **Mocked Integration Testing:**
   - Tests using test doubles and mocks (mock SQLAlchemy session, mock Redis, mock boto3/S3 client).
   - Test global exception handling intercepting mock domain exceptions with proper HTTP status codes.
   - Test FastAPI TestClient (`httpx.AsyncClient`) calling endpoints with mocked dependencies (`get_db`, `get_current_principal`, `get_storage_provider`).
   - Test presigned upload/download URL generation with mocked S3 client.
   - Test outbox event queuing with mocked database session and mock Redis ARQ worker.
   - Test rate limiter behavior under mocked Redis token bucket.
3. **Live PostgreSQL Integration Testing (Native PostgreSQL 16/18):**
   - Real database connectivity against PostgreSQL (v16 local / native PostgreSQL 18 per blueprint).
   - Direct consumption of `psychhub_db` models.
   - Session lifecycle: acquire, execute, commit, rollback, cleanup on unhandled exception in `finally:` block.
   - Nested transactions and savepoints (`begin_nested()`).
   - Read-only transaction enforcement (`SET TRANSACTION READ ONLY;`, asserting error 25006 on mutation).
   - RLS context injection: `set_config('app.current_user_id', ..., true)`, asserting isolation across users and checking `current_setting` post-commit.
   - Connection pool sanitization: asserting `QueuePool` checkin listener runs `RESET ALL` and clears custom GUCs.
   - Database triggers and constraints: testing `btree_gist` exclusion constraint raising `23P01`, testing ledger balance trigger aborting unbalanced transactions, testing ledger immutability trigger.
   - Transactional Outbox pattern: persisting events to `outbox_events` within business transaction and polling with `FOR UPDATE SKIP LOCKED`.
   - *Important blueprint rule (Page 10, §14)*: Wave 1 report states 44 of 76 collected database tests passed; the remaining tests were skeletons awaiting PostgreSQL 18 execution. Do NOT report 76/76 passing without re-running relevant tests on the integrated candidate and attaching raw evidence!
4. **Live Cloudflare R2 Integration Testing (When Environment Configured):**
   - Real connectivity to Cloudflare R2 S3-compatible endpoint.
   - Presigned PUT upload and client binary upload directly to bucket.
   - Presigned GET download with verified SHA-256 checksum and MIME type.
   - Bucket privacy assertion: direct unauthenticated HTTP GET returns HTTP 403 Forbidden.
   - Deletion lifecycle: metadata state transition and asynchronous object deletion.
   - Fallback / Mock mode when live R2 credentials are not configured in test environment.

#### **Quality & Acceptance Gates**
- 100% pass rate on all executed tests (zero failures, zero errors).
- Zero skipped tests falsely reported as passed.
- Strict separation of test reports: unit, mocked, live DB, live R2.
- Code formatting and linting: `ruff check` and `ruff format --check` with zero violations.
- Strict static typing: `mypy` running in strict mode (`disallow_untyped_defs = true`) with zero errors.

---

## Features Discovered

| # | Category | Feature | Description | Inputs | Outputs | Error Behavior | Discovered Via |
|---|----------|---------|-------------|--------|---------|----------------|----------------|
| 1 | App Lifecycle | FastAPI Application Factory | `create_app(settings)` returns fully configured FastAPI application | Optional `AppSettings` | `FastAPI` application instance | Raises `ConfigurationError` if settings invalid | Blueprint §1; Deliv 01 & 03 |
| 2 | App Lifecycle | Async Lifespan Context Manager | `@asynccontextmanager def lifespan(app)` managing startup/shutdown | FastAPI app | Yields lifespan context | Aborts startup on DB/Redis failure; drains pools on shutdown | Blueprint §1; Deliv 03; AC-R1-04 |
| 3 | Core Endpoints | Health & Readiness Probes | `/health/live` (shallow 200 OK) and `/health/ready` (deep DB/Redis check) | HTTP GET | JSON `{"status": "ok", "checks": {...}}` | Emits HTTP 503 Service Unavailable if degraded | Blueprint §1; Deliv 01; AC-R5-03 |
| 4 | Routing | Master `/api/v1` Aggregator | Centralized router aggregation under `/api/v1` prefix | Sub-routers | Unified route table | 404 for unmapped paths; strict prefix enforcement | Blueprint §8; Deliv 02 & 06 |
| 5 | Contracts | 8 Frozen Shared Contracts | Frozen `v1.0.0` typed Protocols and Pydantic schemas in `app.core.contracts` | Downstream module requests | Typed interfaces & DTOs | Protocol check failure / ValidationError | Blueprint §7 (B1-CON-08); Deliv 10 |
| 6 | API Standards | RFC 7807 Error Envelope | Uniform `ApiErrorEnvelope` returning code, message, details, correlation ID | Caught exceptions | RFC 7807 JSON payload | Converts unhandled exceptions to HTTP 500 envelope | Blueprint §8; Deliv 06; AC-R1-07 |
| 7 | API Standards | Universal Response & Pagination | `ApiResponse[T]` and `PaginatedResponse[T]` with cursor & offset metadata | Domain return data, pagination params | Standardized JSON payload | HTTP 422 for invalid pagination bounds | Blueprint §8; Deliv 06; AC-R5-06 |
| 8 | Database | Direct `psychhub_db` Consumption | Consumes independent database package models directly without duplication | None | Imported ORM models & engine | Import failure if package missing; AST scan prevents duplication | Blueprint §2, §9; Deliv 04; AC-R2-01 |
| 9 | Database | Request-Scoped Session Provider | `get_db` FastAPI generator yielding SQLAlchemy `Session` | FastAPI request | Active `Session` | Automatic cleanup in `finally:` block preventing pool leak | Blueprint §9; Deliv 04; AC-R2-04 |
| 10 | Database | Unit of Work Transaction Manager | `transaction_context` managing atomic commit, rollback, and savepoints | Optional RLS params, read_only flag | Transactional session | Uncaught exception triggers `session.rollback()` | Blueprint §9; Deliv 04; AC-R2-05 |
| 11 | Database | Read-Only Transaction Enforcement | Enforces `SET TRANSACTION READ ONLY;` and issues unconditional rollback | `read_only=True` | Read-only session | Mutation attempts raise PostgreSQL error 25006 | Deliv 04; AC-R2-06 |
| 12 | Database | Savepoint / Nested Transactions | Automatic creation of savepoints via `begin_nested()` | Nested `transaction_context` | Savepoint-scoped session | Nested exception rolls back only to savepoint | Deliv 04; AC-R2-05 |
| 13 | Database | Out-of-Band Migrations Governance | Database migrations executed strictly out-of-band via `database/alembic/` | CI/CD migrator | Updated DB schema | Prohibited during FastAPI startup | Blueprint §9; Deliv 04; AC-R2-03 |
| 14 | Security & RLS | Transaction-Local RLS GUCs | Injects `app.current_user_id`, `app.current_role` via `set_config(..., true)` | `user_id`, `role`, `tenant_id` | Scoped DB connection | GUCs automatically revert on commit or rollback | Blueprint §9; Deliv 04 & 08; AC-R2-07 |
| 15 | Security & RLS | Connection Pool Sanitization | `QueuePool` checkin listener executing `RESET ALL` in autocommit mode | Returned DB connection | Sanitized connection in pool | Invalidation of connection record on reset error | Blueprint §9; Deliv 04; AC-R2-08 |
| 16 | Security & RLS | Default-Deny Security Context | Unauthenticated requests denied access by default | Request headers / tokens | Authenticated Principal | HTTP 401 Unauthorized / HTTP 403 Forbidden | Blueprint §2; Deliv 08; AC-R1-06 |
| 17 | Security & RLS | Shared Audit Logging Hook | `record_audit_event` emitting tamper-evident `AuditEventEnvelope` | Event type, actor, resource, payload | Persisted audit record | Sanitizes passwords/tokens; fails open or queued | Deliv 08; Contract 5 |
| 18 | Security & RLS | Telemetry Redaction Filter | `SensitiveDataRedactionFilter` replacing PII, tokens, IDs with `***REDACTED***` | Raw log records / payloads | Sanitized log line | Drops or masks matched sensitive patterns | Deliv 08; AC-R3-08 |
| 19 | Security & RLS | Security Headers & Strict CORS | Injects HSTS, CSP, X-Frame-Options, X-Content-Type-Options; validates origin | Incoming HTTP requests | Enriched HTTP response | Rejects unauthorized origins with HTTP 403 | Deliv 08; AC-R3-05, AC-R3-06 |
| 20 | Security & RLS | Sliding-Window Rate Limiting | Redis token bucket rate limiting (Auth: 10/m, Public: 100/m, Auth: 300/m) | Client IP / Principal ID | Quota check | Emits HTTP 429 Too Many Requests with `Retry-After` | Deliv 08; AC-R3-07 |
| 21 | Config & Storage | Typed Pydantic Settings v2 | `AppSettings` partitioned into Database, Security, Storage, Worker configs | Environment variables | Frozen config instances | `ValidationError` on missing required / invalid format | Deliv 07; Contract 8; AC-R3-01 |
| 22 | Config & Storage | Secrets Isolation (`SecretStr`) | Sensitive credentials typed as `SecretStr`; masked in `str()`, `repr()`, logs | Raw secret strings | Masked secret object | Prevents plaintext leakage; fails closed if empty | Deliv 07; AC-R3-02 |
| 23 | Config & Storage | Multi-Environment Separation | Discrete modes (`development`, `test`, `staging`, `production`) | `ENVIRONMENT` variable | Environment-specific behavior | Fails closed if production debug is active | Deliv 07; AC-R3-03 |
| 24 | Config & Storage | Sanitized `.env.example` | Template file containing non-sensitive placeholder values only | Static template file | Developer template | Audit script fails if real secrets detected | Deliv 07; AC-R3-04 |
| 25 | Config & Storage | `IStorageProvider` Abstraction | Abstract protocol for private object storage operations | Storage requests | Presigned URLs / metadata | Raises `StorageProviderError` on provider failure | Blueprint §5 (C03); Deliv 05; AC-R4-01 |
| 26 | Config & Storage | Cloudflare R2 S3 Adapter | Concrete R2 adapter using S3-compatible APIs and private buckets | S3 credentials & endpoints | R2 object operations | Maps AWS/R2 exceptions to domain storage errors | Blueprint §5; Deliv 05; AC-R4-02 |
| 27 | Config & Storage | Presigned Direct Upload | PUT presigned URL generation with SHA-256 binding and MIME validation | Bucket, object key, sha256, mime | Presigned PUT URL | Upload fails if client checksum does not match | Deliv 05; AC-R4-04 |
| 28 | Config & Storage | Tiered Presigned Download TTLs | Generates download URLs bounded by data classification (5m to 24h) | Object key, classification | Presigned GET URL with TTL | URL expires strictly after designated lifespan | Deliv 05; AC-R4-05 |
| 29 | Config & Storage | Zero Binary in PostgreSQL | Stores storage URI, checksum, MIME, file size; zero binary blobs | File metadata | Relational table row | Rejects byte injection (`BYTEA` column check) | Deliv 05; AC-R4-06 |
| 30 | Config & Storage | Antivirus Scanning Lifecycle Hook | Files enter `pending_scan`; download blocked until marked `available` | Upload notification | Status transition | Download raises HTTP 423 Locked / 403 Forbidden | Deliv 05; AC-R4-07 |
| 31 | Worker & Outbox | ARQ Async Worker Engine | Async Redis queue running native `asyncio` task processing | Job name, kwargs, job_id | Task execution result | Exponential backoff, jitter, dead-letter routing | Blueprint §8; Deliv 09; AC-R5-04 |
| 32 | Worker & Outbox | Transactional Outbox Pattern | Cross-domain events written to `outbox_events` inside business transaction | Event envelope | Relational outbox row | Rollback aborts both event and business mutation | Blueprint §8, §9; Deliv 09; AC-R5-05 |
| 33 | Worker & Outbox | Outbox Poller with SKIP LOCKED | Relays pending outbox events using `SELECT ... FOR UPDATE SKIP LOCKED` | Poll interval | Dispatched Redis task | Skips locked rows; retries on relay failure | Deliv 09; AC-R5-05 |
| 34 | Worker & Outbox | Physical Schema Inspection Rule | Inspects physical DB schema before assuming outbox presence | DB metadata inspection | Schema presence report | Submits formal schema proposal if missing | Blueprint §9; Deliv 09; AC-R5-05 |
| 35 | Concurrency | GiST Exclusion Invariant | Prevents double-booking via PostgreSQL `btree_gist` constraint | Booking slot reservation | Committed reservation | Raises PostgreSQL error `23P01` -> HTTP 409 Conflict | Blueprint §9; Deliv 04; AC-R2-09 |
| 36 | Finance | Double-Entry Balancing Trigger | Enforces $\sum \text{debits} - \sum \text{credits} = 0.00$ via trigger | Ledger journal entry | Balanced posting | Trigger aborts unbalanced transaction at DB engine | Blueprint §9; Deliv 04; AC-R2-10 |
| 37 | Finance | Ledger Immutability Trigger | Prevents UPDATE or DELETE on posted ledger entries via trigger | Mutation attempt | None | Trigger rejects mutation; requires contra-entry | Blueprint §9; Deliv 04; AC-R2-11 |

---

## Edge Cases

| # | Feature | Input | Observed Behavior |
|---|---------|-------|-------------------|
| 1 | RLS Context Scoping | Unhandled exception raised during route execution | Generator `finally:` block invokes `session.rollback()`. PostgreSQL transaction rolls back immediately, automatically reverting transaction-local GUCs (`is_local=true`). |
| 2 | Connection Pool Sanitization | Physical connection checked back into `QueuePool` after route completion | `QueuePool` checkin listener executes `RESET ALL` in autocommit mode, wiping any session parameters, prepared statements, or temporary tables before re-pooling. |
| 3 | Read-Only Transactions | Attempt to execute an `UPDATE` or `INSERT` within `transaction_context(read_only=True)` | PostgreSQL engine raises error code `25006 (read_only_sql_transaction)`. Context manager catches error, executes rollback, and wraps exception in domain error. |
| 4 | Configuration Validation | Production environment launched with `APP_DEBUG=True` or wildcard CORS origin `*` | Pydantic Settings root validator raises `ConfigurationError` and application startup halts immediately (fail-closed behavior). |
| 5 | Secrets Logging Protection | Logger attempts to log the entire `AppSettings` object or exception stack trace containing secrets | `pydantic.SecretStr` serializes as `**********`. `SensitiveDataRedactionFilter` parses output dictionary and replaces any residual sensitive patterns with `***REDACTED***`. |
| 6 | Cloudflare R2 Upload | Client attempts direct upload to presigned PUT URL with mismatched SHA-256 hash | Cloudflare R2 / S3 engine rejects upload with HTTP 400 Bad Request due to `x-amz-checksum-sha256` mismatch. PostgreSQL record remains in `pending_upload` and is purged. |
| 7 | Storage Antivirus Hook | User attempts to generate download URL for file currently in `pending_scan` status | Storage service raises `FileNotAvailableError` (HTTP 423 Locked or HTTP 403 Forbidden). Presigned download URL is refused until worker verifies clean status (`available`). |
| 8 | Transactional Outbox | Concurrent workers poll `outbox_events` table simultaneously | Poller uses `SELECT ... WHERE status = 'pending' ORDER BY created_at LIMIT 50 FOR UPDATE SKIP LOCKED`, preventing row lock contention and duplicate event dispatches across workers. |
| 9 | Booking Slot Concurrency | Two concurrent requests attempt to reserve overlapping time slots for the same provider | PostgreSQL `btree_gist` constraint `ex_slot_reservations_no_overlap` aborts the second transaction with error code `23P01 (exclusion_violation)`. Backend maps this to HTTP 409 Conflict. |
| 10 | Unbalanced Ledger Entry | Buggy finance operation attempts to commit journal entry where $\sum \text{debits} \neq \sum \text{credits}$ | Database trigger `trg_ledger_transaction_balance` raises an unhandled trigger error before commit, completely rolling back the financial transaction at the database engine level. |
| 11 | Outbox Table Absense | Worker service starts up against a PostgreSQL schema where `outbox_events` table does not physically exist | Inspection script flags table absence, logs gap in Database Change Register, and switches to safe fallback/proposal mode without creating unapproved tables. |
| 12 | Test Suite Reporting | Database tests run in an environment lacking live PostgreSQL 18 instances | Skeleton tests or skipped tests are explicitly marked as SKIPPED; test reporter prints raw counts (e.g. 44 passed, 32 skipped) and explicitly avoids claiming 76/76 passed. |

---

## 4. Caveats
1. **Physical Outbox Table Schema Verification:** As mandated by Blueprint Page 7 (§9), the presence of the `outbox_events` table must be verified against actual PostgreSQL 18 schema before worker startup. If absent, a formal schema proposal must be submitted rather than creating an unapproved table.
2. **PostgreSQL 18 vs. 16 Compatibility:** While local docker development specifies PostgreSQL 16, the blueprint notes production target is PostgreSQL 18. GUC behavior (`SET LOCAL`), `btree_gist`, and triggers must be verified on both versions.
3. **Unresolved Commercial and Clinical Policies:** Parameters such as M-Pesa transaction fees, therapist commission splits (APP-02), adolescent age consent gates (APP-03), and relationship creation triggers (APP-01) must remain strictly configurable technical engines. No hardcoded policy values may be treated as commercial truth.

---

## 5. Conclusion
Group A is the foundational dependency producer for the entire PsychHub Phase 6 Batch 1 backend. Its technical lead (A00) and six specialist roles (A01–A06) have clearly defined implementation boundaries, exact target file ownerships, 8 frozen shared contracts, 9 mandatory deliverables, and strict architectural constraints (zero model duplication, single migration chain, zero binary in DB, secrets masking, and connection pool sanitization).

---

## 6. Verification Method

To independently verify the facts, citations, and structural integrity reported herein:

1. **Verify Blueprint Extract:**
   - Inspect `C:\Users\Ledisha\Downloads\PsychHub_Batch_1_Master_Execution_and_Agent_Dispatch_Blueprint_v1.0.pdf` using `view_file` or Python `pypdf`.
   - Verify Page 2 §1, Page 6 §7 (Contract `B1-CON-08`), Page 7 §9 (Governance), Page 9 §11 (Roster), Page 10 §14 (Testing).

2. **Verify Group A 14 Deliverables & 10-Section Structure:**
   - Run the automated verification harness:
     ```bash
     python docs/specifications/wave1_group_a/be_ws01_acceptance_criteria.md
     ```
   - Inspect `docs/specifications/wave1_group_a/be_ws01_acceptance_criteria.md` Lines 98–247 for acceptance criteria AC-R1-01 through AC-R6-06.
   - Inspect `docs/specifications/wave1_group_a/shared_contract_catalogue.md` Lines 24–43 for the 8 frozen shared contracts.
   - Inspect `docs/specifications/wave1_group_a/implementation_task_breakdown.md` Lines 24–37 for the 11 Work Packages.

3. **Verify Orchestrator 9 Mandatory Deliverables:**
   - View `.agents/teamwork/orchestrator/DISPATCH.md` Lines 508–519. Confirm exact enumeration of the 9 Group A deliverables and handoff requirements.
