# PsychHub Workstream BE-WS14: Independent Acceptance & Governance Checklist

**Document Reference:** `PSYCHHUB-QA-WS14-12-INDEPENDENT-ACCEPTANCE-CHECKLIST`  
**Classification:** Independent Quality Assurance & Governance Specification  
**Author:** Agent G07 — Independent Acceptance Reviewer & Governance Specialist  
**Governing Document:** `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md`  
**Target Program:** PsychHub Phase 6 Backend Engineering — Workstream BE-WS14 (QA & Acceptance Architecture)  
**Status:** Approved Engineering Standard  
**Date:** 2026-11-10  

---

## 1. Executive Summary & Purpose

The **Independent Acceptance & Governance Checklist** serves as the authoritative, non-negotiable verification gate that every Phase 6 backend workstream (Groups A through F) must pass before code, schemas, or APIs can be approved for integration, deployment, or milestone signoff.

In digital behavioral healthcare and clinical telehealth, software defects carry profound consequences: exposure of psychotherapy intake disclosures can lead to severe personal harm, failure of safeguarding crisis escalation can endanger life, and double-entry ledger corruptions violate statutory financial mandates.

Therefore, acceptance cannot rely on self-attestations by the authoring engineers. **Group G (Independent QA)** operates as an autonomous, adversarial verification authority. This document establishes:
1. **The 6 Independent Acceptance Gates (G0 through G5)**.
2. **Strict Anti-Cheating & Integrity Mandates** prohibiting hardcoding, facade mocks, or database bypasses.
3. **The PostgreSQL Live Verification Mandate**, explicitly rejecting SQLite passes as proof of PostgreSQL functionality.
4. **Mandatory Edge Case & Boundary Verification Requirements** extending beyond happy-path tests.
5. **Mock vs. Live Verification Taxonomy**, forbidding the misrepresentation of mocked tests as live integration passes.
6. **Reviewer Independence Criteria & Formal Signoff Governance**.

---

## 2. Integrity Mandate & Anti-Cheating Rules

To guarantee uncompromising engineering honesty, the following rules are binding upon all engineers, agents, and reviewers across Phase 6. Every deliverable and test execution is subject to independent verification by a **Forensic Auditor**.

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                        CORE INTEGRITY MANDATE (NO CHEATING)                     │
├─────────────────────────────────────────────────────────────────────────────────┤
│ 1. REAL LOGIC MANDATE: Every implementation must maintain real state and        │
│    produce genuine runtime behavior. Dummy or facade implementations that       │
│    produce correct-looking outputs without authentic logic are prohibited.      │
│ 2. ZERO HARDCODING: Tests must never assert against hardcoded mock strings or   │
│    fabricated returns in application source code.                               │
│ 3. DATABASE CONSTRAINT FIDELITY: Tests must never disable, bypass, or mock out  │
│    PostgreSQL database constraints, foreign keys, triggers, or RLS policies    │
│    to achieve a passing test result.                                            │
│ 4. ZERO FABRICATION: Test execution logs, coverage metrics, and verification    │
│    artifacts must be generated directly by tool executions. Fabricating test    │
│    outputs constitutes immediate grounds for milestone rejection.              │
└─────────────────────────────────────────────────────────────────────────────────┘
```

### 2.1 Concrete Violations and Rejection Penalties

| Violation Code | Description of Prohibited Action | Detection Mechanism | Consequence |
|---|---|---|---|
| **VIO-01** | Hardcoding return values in FastAPI route handlers to satisfy test assertions without querying the database or executing business logic. | Static code analysis, AST diffing against database schema models. | Immediate rejection of PR, audit investigation, zero milestone credit. |
| **VIO-02** | Creating dummy class facades that mimic service protocols without persisting state or executing domain rules. | State mutability testing, concurrency stress, database verification inspection. | Workstream gate blocked until genuine implementation is delivered. |
| **VIO-03** | Disabling PostgreSQL triggers (`ALTER TABLE ... DISABLE TRIGGER`) or bypassing Row-Level Security in test fixtures. | Forensic query audit log inspection, trigger execution verification suites. | Test run marked VOID; mandatory re-execution with enforced constraints. |
| **VIO-04** | Citing SQLite test runs as proof that PostgreSQL Row-Level Security, GiST exclusion constraints, or GUC variables function correctly. | Test harness runner configuration check (`DATABASE_URL` inspection). | Immediate invalidation of database acceptance criteria. |
| **VIO-05** | Marking an external integration (e.g. Safaricom Daraja M-Pesa STK push) as "Live Verified" when only in-memory mock responses were executed. | Mock registry audit, network traffic logging, provider credential validation. | Demotion of verification status from Live to Mocked; gate withheld. |

---

## 3. The PostgreSQL Live Verification Mandate (The "SQLite Rejection Rule")

### 3.1 Technical Rationale: Why SQLite Fails to Verify PsychHub Invariants
SQLite is an exceptional embedded relational engine, but it **fundamentally lacks** the database-level security and concurrency constructs upon which PsychHub's data integrity depends:
1. **Row-Level Security (RLS):** SQLite has zero native support for `CREATE POLICY`, `ENABLE ROW LEVEL SECURITY`, or `FORCE ROW LEVEL SECURITY`. In an SQLite environment, any user can query all rows of `safeguarding_cases`, `safeguarding_evidence`, or `intake_responses`.
2. **Transaction-Local GUC Variables:** PostgreSQL evaluates RLS policies against session configuration parameters set via `set_config('app.current_user_id', ..., true)`. SQLite does not implement transaction-local GUC settings; queries attempting to read `current_setting('app.current_user_id')` will crash with syntax errors unless mocked out by application hooks.
3. **Temporal GiST Exclusion Constraints (`btree_gist`):** PsychHub prevents double-booking via `ex_slot_reservations_no_overlap` on `slot_reservations`. This requires PostgreSQL's `btree_gist` extension and native `tstzrange` interval math. SQLite has no exclusion constraints; concurrent slot inserts that would fail with `23P01` in PostgreSQL succeed silently in SQLite!
4. **PL/pgSQL Triggers & Balance Validation:** The double-entry general ledger uses PostgreSQL PL/pgSQL triggers (`trg_ledger_transaction_balance` and `trg_ledger_entry_immutable`) to enforce $\sum \text{Debits} = \sum \text{Credits}$ and prevent posted entry mutations. SQLite trigger syntax differs substantially and cannot execute PostgreSQL PL/pgSQL procedures.
5. **Connection Pool Sanitization:** The SQLAlchemy QueuePool checkin listener executes `RESET ALL` and clears custom GUCs. In SQLite, `RESET ALL` is an illegal syntax error.

### 3.2 Binding Policy: The SQLite Rejection Rule
> **MANDATORY POLICY:** Any acceptance test report or workstream deliverable that cites SQLite test execution as evidence for:
> - Row-Level Security (RLS) enforcement
> - GiST exclusion constraint validation
> - Double-entry ledger zero-sum triggers
> - Transaction-local GUC propagation (`app.current_user_id`, `app.current_role`)
> - Database role permission boundaries (`db_app`, `db_reporting`)
> **WILL BE REJECTED IMMEDIATELY AS LEGALLY VOID.**
> All database and security acceptance gates MUST execute against a live PostgreSQL 15+ instance (e.g. dedicated Linux testcontainer or managed staging database).

---

## 4. The 6 Independent Acceptance Gates (G0 through G5)

To transition from specification to production readiness, every backend component must successfully pass through six sequential acceptance gates:

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                     THE 6 INDEPENDENT ACCEPTANCE GATES                          │
├───────┬────────────────────────────┬────────────────────────────────────────────┤
│ Gate  │ Name                       │ Mandatory Focus Area                       │
├───────┼────────────────────────────┼────────────────────────────────────────────┤
│ G0    │ Specification & Contract   │ OpenAPI 3.1.0 schemas, Shared Contracts    │
│       │ Freezing                   │ C1-C8, Phase 5 DB model alignment.         │
├───────┼────────────────────────────┼────────────────────────────────────────────┤
│ G1    │ Code Quality & Schema      │ Strict typing (mypy --strict), clean ruff  │
│       │ Integrity                  │ linting, reversible Alembic migrations.    │
├───────┼────────────────────────────┼────────────────────────────────────────────┤
│ G2    │ Multi-Tier Test Pyramid    │ Unit & integration test execution, 85%+    │
│       │ Execution                  │ statement coverage, zero flaky tests.      │
├───────┼────────────────────────────┼────────────────────────────────────────────┤
│ G3    │ Adversarial Edge Case &    │ Boundary values, failure injection, race   │
│       │ Concurrency Testing        │ condition tests, double-booking attacks.   │
├───────┼────────────────────────────┼────────────────────────────────────────────┤
│ G4    │ Native PostgreSQL Security │ Live PostgreSQL 15+ execution: RLS air-gap,│
│       │ & Ledger Audit             │ GiST exclusion, PL/pgSQL ledger triggers.  │
├───────┼────────────────────────────┼────────────────────────────────────────────┤
│ G5    │ Formal Acceptance Signoff  │ Zero open P1/P2 defects, Independent QA    │
│       │ & Milestone Handoff        │ verification report submitted to Agent 00. │
└───────┴────────────────────────────┴────────────────────────────────────────────┘
```

---

## 5. Workstream Acceptance Checklists

### 5.1 Gate G0: Specification & Interface Contract Freeze
*Applicable to all workstreams (Groups A through F).*

| # | Acceptance Criterion | Verification Method | Pass/Fail Standard |
|---|---|---|---|
| G0.1 | Shared Contracts (C1–C8) are strictly implemented without modifications to contract interfaces. | AST inspection of `app.core.contracts.v1` and protocol implementations. | 100% adherence to Pydantic v2 schemas and `@runtime_checkable` Protocols. |
| G0.2 | OpenAPI 3.1.0 schema generated with zero dangling `$ref` pointers or syntax errors. | `vacuum-cli` or `spectral` linting against generated `/openapi.json`. | Zero schema validation errors or warnings. |
| G0.3 | All API routes mounted strictly under `/api/v1` with authoritative domain tag assignment. | Route tree inspection in FastAPI application factory. | 100% of functional endpoints prefixed with `/api/v1/`. |
| G0.4 | Phase 5 database models from `psychhub-db>=0.1.0` reused without duplication in `backend/`. | Codebase grep search for duplicate `declarative_base()` or entity definitions. | Zero duplicate ORM models in application repository. |
| G0.5 | All mandatory architectural boundaries respected (no under-13 registration, no guardian modules, no unapproved regulatory bodies). | Static specification and code audit. | Zero boundary violations. |

---

### 5.2 Gate G1: Code Quality, Typing & Database Schema Migrations
*Applicable to backend implementation repositories.*

| # | Acceptance Criterion | Verification Method | Pass/Fail Standard |
|---|---|---|---|
| G1.1 | Python codebase passes static type checking under strict mode. | Execute `mypy --strict backend/ database/`. | Zero type errors across all modules. |
| G1.2 | Codebase adheres to strict PEP 8 and formatting standards without linter overrides. | Execute `ruff check .` and `ruff format --check .`. | Zero linting errors; zero unapproved `# noqa` or `# type: ignore` comments. |
| G1.3 | Alembic schema migrations are strictly reversible and bidirectional. | Execute `alembic upgrade head`, followed by `alembic downgrade -1`, followed by `alembic upgrade head`. | Schema upgrades, downgrades, and re-upgrades cleanly without orphan constraints. |
| G1.4 | Database naming conventions strictly followed (`ix_`, `uq_`, `ck_`, `fk_`, `pk_`). | Review Alembic migration script against `psychhub_db.core.base.Base.metadata`. | 100% compliance with standardized PostgreSQL naming convention. |
| G1.5 | Database secrets encapsulated in `pydantic.SecretStr` and excluded from serialization. | Execute model dump / JSON serialization check. | Secret values rendered as `**********` in all logs and outputs. |

---

### 5.3 Gate G2: Multi-Tier Test Pyramid Execution & Coverage
*Applicable to unit, contract, and integration test suites.*

| # | Acceptance Criterion | Verification Method | Pass/Fail Standard |
|---|---|---|---|
| G2.1 | Minimum statement test coverage achieved across domain business logic. | Execute `pytest --cov=backend --cov=psychhub_db --cov-report=term-missing`. | Minimum **85% statement coverage** overall; minimum **95% coverage** on finance/ledger. |
| G2.2 | API Contract Tests assert envelope conformity across 100% of public endpoints. | Execute API contract test harness against running test server. | 100% of endpoints return `StandardResponse`, `OffsetPaginatedResponse`, or `ErrorResponse`. |
| G2.3 | All authentication and authorization guards tested for positive and negative roles. | Role permission matrix test suite execution. | 100% of negative role calls return HTTP 403 Forbidden or 401 Unauthorized. |
| G2.4 | Zero flaky or nondeterministic tests across consecutive test executions. | Execute `pytest --count=3` on test suites. | Three consecutive passes with zero timing-dependent failures. |
| G2.5 | Test execution time optimized; background jobs and async operations properly awaited. | Test suite duration measurement. | Unit suite runs in $\le 60\text{s}$; integration suite runs in $\le 180\text{s}$. |

---

### 5.4 Gate G3: Adversarial Boundary, Race Condition & Edge Case Verification
*Mandatory verification beyond happy-path tests.*

| # | Acceptance Criterion | Verification Method | Pass/Fail Standard |
|---|---|---|---|
| G3.1 | **Pagination Boundary Values:** Requests with `page_size=0`, `page_size=101`, `page=-1` handled gracefully. | Boundary test execution on collection endpoints. | `page_size > 100` returns HTTP 422; `page < 1` returns HTTP 422; `page_size=100` returns valid data. |
| G3.2 | **SQL Injection via Order By:** Inputs like `sort_by="created_at; DROP TABLE users;"` tested. | Execute adversarial query string injection suite. | Injection attempts rejected with HTTP 422 via strict column whitelist validation. |
| G3.3 | **Double-Booking Race Condition:** 20 concurrent threads attempting to reserve the exact same therapist slot simultaneously. | Multithreaded concurrency test harness using `concurrent.futures`. | Exactly **1 thread succeeds** (`HTTP 200/201`); **19 threads fail** with PostgreSQL `23P01` mapped to HTTP 409 Conflict. |
| G3.4 | **M-Pesa Webhook Replay & Duplicate Ingress:** 10 identical STK push callback webhooks delivered in parallel. | Concurrent HTTP POST replay test against webhook endpoint. | Exactly **1 webhook processes settlement**; **9 webhooks return HTTP 200** with duplicate acknowledgment without double-crediting. |
| G3.5 | **Fault Injection (Redis Disconnection):** Redis killed during Tier 1 `auth_sensitive` rate limiter check. | Chaos test stopping Redis service during auth request. | System fails closed: returns HTTP 503 Service Unavailable, refusing to allow un-throttled logins. |
| G3.6 | **Fault Injection (Cloudflare R2 Outage):** Storage provider returns HTTP 500 during presigned URL generation. | Mock network fault injection on `StorageProviderProtocol`. | Application returns structured HTTP 502/503 `ErrorResponse` without raw stack trace or credential leak. |

---

### 5.5 Gate G4: Native PostgreSQL Security, RLS & Financial Invariants
*Must execute against a live PostgreSQL 15+ engine.*

| # | Acceptance Criterion | Verification Method | Pass/Fail Standard |
|---|---|---|---|
| G4.1 | **Safeguarding Air-Gap Isolation:** Platform administrator (`platform_admin`) queries `safeguarding_cases`. | Connect as `db_app`, inject `SET LOCAL app.current_role = 'platform_admin'`, execute `SELECT * FROM safeguarding_cases;`. | Query returns **0 rows** under RLS policy `p_safeguarding_cases_access`. |
| G4.2 | **Assigned Safeguarding Officer Access:** Officer assigned to Case A queries Case A and Case B. | Set `app.current_user_id` to officer UUID; query both cases. | Case A returns **1 row**; Case B returns **0 rows**. |
| G4.3 | **Intake Response BOLA Defense:** Client B queries Client A's intake responses. | Set `app.current_user_id` to Client B; query Client A's submission responses. | Query returns **0 rows** under RLS policy `p_intake_responses_access`. |
| G4.4 | **Connection Pool Sanitization:** Check out connection, set GUC `app.current_user_id`, commit, return connection to pool. Check out next connection. | Query `current_setting('app.current_user_id', true)` on newly checked-out connection. | Returns empty string `""`. Pool checkin listener executed `RESET ALL` successfully. |
| G4.5 | **Exclusion Constraint Engine Validation:** Direct SQL insert of two overlapping `held` or `confirmed` slot reservations. | Execute SQL `INSERT INTO slot_reservations ...` with overlapping `tstzrange` timestamps. | PostgreSQL engine throws error `23P01 (exclusion_violation)` via `ex_slot_reservations_no_overlap`. |
| G4.6 | **Ledger Zero-Sum Balance Trigger:** Transaction with $\text{Debits} \ne \text{Credits}$ updated to `is_posted = true`. | Execute SQL `UPDATE ledger_transactions SET is_posted = true WHERE id = ...;`. | PostgreSQL engine aborts transaction with trigger error `Transaction entries must balance`. |
| G4.7 | **Posted Ledger Immutability:** Attempt to `UPDATE` or `DELETE` an entry belonging to a posted transaction. | Execute SQL `DELETE FROM ledger_entries WHERE id = ...;`. | Trigger `trg_ledger_entry_immutable` raises exception: `Cannot modify posted ledger entry`. |
| G4.8 | **Dual-Party Recording Consent Trigger:** Attempt to insert `recordings` metadata where participant consent was withdrawn. | Execute SQL `INSERT INTO recordings ...` linked to withdrawn consent. | Trigger `trg_check_recording_consent` raises exception, blocking recording ingestion. |
| G4.9 | **Legal Hold Overriding DSR Erasure:** Data subject request for erasure submitted for user under active legal hold. | Invoke DSR erasure service for user with active row in `data_retention_holds`. | Service rejects erasure with HTTP 409 Conflict (`ERR_ACTIVE_HOLD_BLOCKS_ERASURE`); user data preserved. |

---

### 5.6 Gate G5: Final Acceptance Signoff & Milestone Handoff
*The formal handoff from Independent QA to Agent 00.*

| # | Acceptance Criterion | Verification Method | Pass/Fail Standard |
|---|---|---|---|
| G5.1 | Zero open P1 (Blocker) defects across the entire platform. | Defect management register audit. | **Zero (0) open P1 defects.** |
| G5.2 | Zero open P2 (Critical) defects across the entire platform. | Defect management register audit. | **Zero (0) open P2 defects.** |
| G5.3 | All P3 (Major) defects have approved, documented workarounds signed by Agent 00. | Workaround verification audit. | 100% of open P3 defects have verified workarounds. |
| G5.4 | Upstream Test Dependency Register (Deliverable 13) has zero unresolved blocking dependencies. | Cross-workstream dependency audit. | All consumer-provider contracts validated. |
| G5.5 | Frontend Readiness Checklist (Deliverable 15) fully satisfied for G6 UI teams. | Frontend readiness audit (OpenAPI, Prism mocks, test accounts). | 100% frontend prerequisites verified. |
| G5.6 | Formal Backend Acceptance Report (Deliverable 14) generated, attested, and signed by Agent G07. | Document delivery in `docs/qa/`. | Complete report submitted to Agent 00. |

---

## 6. Mock vs. Live Verification Hierarchy

To prevent confusion and prohibit the misrepresentation of test fidelity, all test executions must report their **Verification Level** according to the following taxonomy:

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                     MOCK VS. LIVE VERIFICATION TAXONOMY                         │
├─────────┬───────────────────────────┬───────────────────────────────────────────┤
│ Level   │ Classification            │ Technical Description                     │
├─────────┼───────────────────────────┼───────────────────────────────────────────┤
│ Level 1 │ Schema / Unit Mock        │ In-memory mocks (unittest.mock), schema   │
│         │                           │ validation only, zero network or DB.      │
├─────────┼───────────────────────────┼───────────────────────────────────────────┤
│ Level 2 │ Sandboxed Emulation       │ Local emulator (e.g. Prism mock server,   │
│         │                           │ moto S3, fake Redis in-memory).           │
├─────────┼───────────────────────────┼───────────────────────────────────────────┤
│ Level 3 │ Real Container Dependency │ Real PostgreSQL 15+ container, real Redis │
│         │                           │ container. Mandatory for DB/RLS gates.    │
├─────────┼───────────────────────────┼───────────────────────────────────────────┤
│ Level 4 │ Live Staging Integration  │ Real external APIs (Safaricom Daraja      │
│         │                           │ Sandbox, Cloudflare R2 staging bucket).   │
└─────────┴───────────────────────────┴───────────────────────────────────────────┘
```

### Mandatory Reporting Rule:
> **PROHIBITION:** It is strictly forbidden to classify a test as "Integration Complete" or "Verified" if it only executed at Level 1 or Level 2 when Level 3 or Level 4 is mandated by Gate G4. In all acceptance reports, each test suite must explicitly state its Verification Level (e.g., `Level 3: Live PostgreSQL Container`).

---

## 7. Reviewer Independence Criteria & Conflict of Interest Governance

To protect the integrity of the acceptance process:
1. **Organizational Independence:**
   - Reviewers from Group G (specifically Agent G07) must **not** be the author or co-author of the code, migration, or endpoint being evaluated.
   - Group G reports directly to Agent 00 (Chief Architect) and has absolute authority to issue a **Veto** on any workstream that fails the acceptance gates.
2. **Adversarial Mandate:**
   - The primary objective of Independent QA is not merely to confirm that the happy path works, but to actively attempt to break the system via invalid inputs, race conditions, privilege escalation, and simulated hardware/network faults.
3. **Signoff Authority:**
   - Acceptance cannot be granted verbally or via casual chat. It requires the completion, formal attestation, and cryptographic check of the **Backend Acceptance Report** (Deliverable 14).
