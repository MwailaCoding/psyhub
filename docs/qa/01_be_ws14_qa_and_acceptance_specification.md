# Workstream BE-WS14: Independent QA & Acceptance Specification

**Document Reference:** `PSYCHHUB-QA-WS14-01-SPEC`  
**Author:** Agent G00 (Independent QA Lead) & Agent G01 (API Contract Testing Specialist)  
**Governing Authority:** Agent 00 — Chief Architect & Backend Engineering Lead  
**Working Directory:** `docs/qa/`  
**Classification:** Quality Assurance & Governance Specification — Level 4 Internal Standard  
**Effective Date:** 2026-11-10  
**Version:** 1.0.0 (Wave 1 Release Baseline)

---

## 1. Document Control & Executive Governance

### 1.1 Authority Delegation & Mandate
Under the supreme authority of the PsychHub Phase 6 Chief Architect (Agent 00), Workstream **BE-WS14** is established as an autonomous, independent Quality Assurance and Verification authority operated by **Group G (Agents G00 through G07)**. 

Group G possesses an absolute, non-overrideable quality mandate across all engineering workstreams (**BE-WS01 through BE-WS13**). This mandate includes:
1. **Unilateral Veto Authority**: Group G maintains the binding authority to veto any code pull request, architectural schema modification, deployment pipeline execution, or milestone signoff that fails to satisfy the criteria defined in this specification.
2. **Independent Verification Principle**: No engineering workstream (Groups A through F) may verify or approve its own deliverables. Self-certification is expressly prohibited. All functional behavior, security boundaries, database invariants, and API contracts must be independently verified by Group G harnesses.
3. **Forensic Audit Powers**: Group G conducts adversarial inspections, penetration assertions, and forensic schema audits to detect any attempt to bypass quality gates, hardcode test assertions, circumvent database triggers, or substitute in-memory SQLite mocks for native PostgreSQL verification.

### 1.2 Program Scope & Workstream Coverage
Workstream BE-WS14 governs the verification of the entire PsychHub backend platform across all 6 core engineering domains:
- **BE-WS01 & BE-WS13 (Group A — Foundation & Core Infrastructure)**: Database session management, transaction-local Row-Level Security (RLS) context injection, connection pool sanitization, standard response/error envelopes, Cloudflare R2 storage abstraction, audit/domain event envelopes, and background job queuing.
- **BE-WS02, BE-WS03 & BE-WS04 (Group B — Identity, Verification & Professional Services)**: Multi-role user identity, session lifecycle, brute-force lockout, professional onboarding applications, credential verification, practice authorizations, and practitioner directory catalog.
- **BE-WS05 & BE-WS06 (Group C — Educational Marketplace & Learning Systems)**: Structured programmes, modules, lessons, resource attachments, learner enrolments, and learning progress state machines.
- **BE-WS07, BE-WS08 & BE-WS09 (Group D — Scheduling, Bookings & Telehealth Consultations)**: Temporal slot reservations, double-booking prevention, 15-minute reservation TTLs, Jitsi video meeting lifecycle, and participant recording consent verification.
- **BE-WS10 & BE-WS11 (Group E — Payments, Financial Obligations & General Ledger)**: Safaricom Daraja 2.0 M-Pesa STK Push, C2B/B2C webhook idempotency, financial obligations and allocations, refund ceilings, professional subscriptions, commission calculations, and immutable double-entry general ledger balancing.
- **BE-WS12 & BE-WS13 (Group F — Platform Administration, Moderation & Safeguarding)**: Granular staff RBAC (8 operational roles), curriculum-preserving content moderation, support/complaints lifecycle, air-gapped zero-trust safeguarding case isolation, sensitive access logging, DPA/GDPR Data Subject Requests (DSR), and statutory data retention holds.

---

## 2. Quality Objectives & Zero-Defect Policy

### 2.1 Core Quality Objectives
To guarantee the highest clinical, financial, and operational safety for vulnerable users and healthcare practitioners, BE-WS14 establishes five primary quality objectives:

| Objective ID | Objective Title | Target Metric | Verification Method |
|:---|:---|:---|:---|
| **QO-01** | **API Contract Conformance** | 100% compliance with OpenAPI 3.1.0 specifications; 0 dangling `$ref` pointers; 0 untyped response payloads. | Automated Schemathesis fuzzing and Spectral OpenAPI schema validation. |
| **QO-02** | **Zero Unhandled Server Exceptions** | 0 unhandled `500 Internal Server Error` responses across all endpoints under boundary, malformed, or malicious input fuzzing. | Negative test suites asserting uniform `ErrorResponse` RFC 7807 problem details serialization. |
| **QO-03** | **Database Invariant Integrity** | 100% enforcement of all database-level security policies (RLS), temporal exclusion constraints (GiST), and balancing triggers (PL/pgSQL). | Live PostgreSQL 18 testcontainers harness executing concurrent adversarial queries. |
| **QO-04** | **Financial Ledger Conservation** | $\sum \text{Debits} \equiv \sum \text{Credits}$ across all posted transactions; 0 negative balances; zero direct updates/deletions on posted entries. | Automated general ledger invariant audit harness. |
| **QO-05** | **Zero Privilege Escalation** | 0 horizontal (IDOR/BOLA) or vertical privilege escalation vulnerabilities across 8 staff roles and 2 platform user roles. | Automated RBAC/RLS boundary penetration matrix across every authenticated route. |

### 2.2 Zero-Defect Policy for P1 / P2 Issues
PsychHub operates under a **Strict Zero-Defect Policy** for all Severity 1 (Blocker) and Severity 2 (Major) defects. 
- **Release Gating**: No release candidate, pull request merge, or gate milestone (G1 through G6) may be approved or deployed to staging/production if a single P1 or P2 defect remains unresolved.
- **Waiver Prohibition**: Neither engineering leads nor product owners possess the authority to waive, downgrade, or defer a P1 or P2 defect. All P1/P2 issues must be remedied by code/schema corrections and verified by re-running the automated Group G regression suite.

### 2.3 Defect Severity Classification & Resolution SLAs

```
                      ┌──────────────────────────────────────────────┐
                      │          Defect Severity Hierarchy           │
                      └──────────────────────┬───────────────────────┘
                                             │
             ┌───────────────────────────────┼───────────────────────────────┐
             ▼                               ▼                               ▼
 ┌───────────────────────┐       ┌───────────────────────┐       ┌───────────────────────┐
 │ P1: Blocker/Critical  │       │       P2: Major       │       │       P3: Minor       │
 ├───────────────────────┤       ├───────────────────────┤       ├───────────────────────┤
 │ SLA: 4 Hours          │       │ SLA: 24 Hours         │       │ SLA: 5 Business Days  │
 │ - Ledger Imbalance    │       │ - Non-Critical Flow   │       │ - Edge UI Glitch      │
 │ - Data Corruption     │       │ - Degraded Auth Fail  │       │ - Inconsistent Error  │
 │ - RLS/Privilege Leak  │       │ - Outbox Worker Delay │       │   Message Detail      │
 │ - 500 on Main Flows   │       │ - Rate Limit Glitch   │       │ - Non-blocking Log    │
 └───────────────────────┘       └───────────────────────┘       └───────────────────────┘
```

The detailed defect taxonomy is defined as follows:

1. **P1 — Blocker / Critical**:
   - *Definition*: Systemic crash, unhandled 500 error on core workflows, Row-Level Security bypass, unauthorized disclosure of clinical or safeguarding data, double-booking occurrence, financial ledger imbalance ($\sum \text{Debits} \ne \sum \text{Credits}$), duplicate payment settlement without idempotency lock, or loss of audit event immutability.
   - *Resolution SLA*: Maximum **4 hours** to hotfix and verify. Deployment freeze activated immediately.
2. **P2 — Major**:
   - *Definition*: Failure of a secondary workflow (e.g., course progress calculation incorrect, notification delivery delayed, non-critical background task failure, rate limiter rejecting legitimate traffic), contract violation in optional metadata, or missing index causing latency degradation exceeding SLOs.
   - *Resolution SLA*: Maximum **24 hours** to resolve. Prevents milestone completion.
3. **P3 — Minor**:
   - *Definition*: Inconsistent error code string, minor pagination boundary edge case (e.g., missing `prev_cursor` on initial page), or non-critical logging formatting discrepancy not exposing PII.
   - *Resolution SLA*: Maximum **5 business days** or scheduled in next sprint.
4. **P4 — Low / Trivial**:
   - *Definition*: Typographical errors in API documentation, cosmetic formatting irregularities, or code comment ambiguities.
   - *Resolution SLA*: Resolved in routine backlog maintenance.

---

## 3. Testing Pyramid & Multi-Tier Verification Architecture

BE-WS14 organizes verification across a rigorous 6-layer testing pyramid, ensuring that verification is conducted at the lowest possible layer while providing 100% confidence across integrated distributed components:

```
                                  ▲
                                 / \
                                /   \
                               /     \
                              /       \
                             /   E2E   \        <-- Tier 4: 15 Cross-Module E2E User Journeys
                            /  Workflow \           (Real PG, Outbox Relay, Full State Machines)
                           /-------------\
                          /   Security    \     <-- Tier 5: RBAC Matrix, RLS Penetration,
                         /   & Performance \        BOLA/IDOR, Locust Load & Pool Starvation
                        /-------------------\
                       /  PostgreSQL Native  \  <-- Tier 3: Live PG 18, Testcontainers, Alembic,
                      /      Integration      \     RLS Restrictive, GiST Exclusions, Triggers
                     /-------------------------\
                    /        API Contract       \   <-- Tier 2: Schemathesis Fuzzing, OpenAPI 3.1,
                   /       & Response Schemas    \      Envelopes, 4-Tier Idempotency, Backward Diff
                  /-------------------------------\
                 /            Unit & Pure          \ <-- Tier 1: Domain Calculators, Pydantic Models,
                /             Domain Logic          \    State Machines, Token Signers, Encryption
               /-------------------------------------\
```

### 3.1 Layer Responsibilities & Distribution

1. **Tier 1: Unit & Domain Logic Testing (Target: ~50% of total test count)**:
   - *Scope*: Isolated execution of pure functions, Pydantic v2 validation models, commission calculation formulas, E.164 phone number sanitization, financial allocation math, JWT token generation/parsing, password hashing (Argon2id / bcrypt), and state machine transition tables.
   - *Characteristics*: Zero I/O, zero network calls, execution speed < 1ms per test.
2. **Tier 2: API Contract & Response Convention Testing (Target: ~20% of total test count)**:
   - *Scope*: Verifies every HTTP route against the OpenAPI 3.1.0 specification. Validates envelope encapsulation (`StandardResponse[T]`, `OffsetPaginatedResponse[T]`, `CursorPaginatedResponse[T]`, `ErrorResponse`), header propagation (`X-Request-ID`), query parameter boundaries (`page_size` $\le 100$), and backward compatibility diffs.
   - *Tooling*: Schemathesis stateful runner, Spectral CLI, and Pytest ASGI Client (`httpx.AsyncClient`).
3. **Tier 3: Native PostgreSQL Integration Testing (Target: ~15% of total test count)**:
   - *Scope*: Execution against a real PostgreSQL 18 container running the authoritative Alembic schema migrations. Verifies Row-Level Security policies on 5 tables, GiST temporal exclusion constraints on slot reservations, PL/pgSQL balancing triggers, transaction-local GUC injection (`set_config(..., true)`), and connection pool checkin sanitization (`RESET ALL`).
   - *Mandate*: **Strict rejection of SQLite**. No database test may execute against SQLite.
4. **Tier 4: Cross-Module Workflow E2E Testing (Target: ~5% of total test count)**:
   - *Scope*: Executes all 15 authoritative cross-module business workflows simulating complete multi-actor lifecycles (e.g., Client registers -> Practitioner applies -> Credential verified -> Service published -> Slot reserved -> M-Pesa STK push paid -> Allocation creates earning -> Ledger balanced -> Consultation completed -> Review published -> Payout itemized).
   - *Environment*: Real PostgreSQL, real Redis, and mocked external boundaries.
5. **Tier 5: Security, Privacy & Penetration Testing (Target: ~5% of total test count)**:
   - *Scope*: Automated penetration suite verifying Broken Object Level Authorization (BOLA), horizontal/vertical privilege escalation across 8 staff roles, air-gapped safeguarding case isolation, clinical PII log redaction, SHA-256 audit hash chain integrity, and DSR erasure blocking by active statutory legal holds.
6. **Tier 6: Performance, Concurrency & Reliability Testing (Target: ~5% of total test count)**:
   - *Scope*: Multi-threaded slot reservation concurrency races (asserting zero double-bookings), duplicate M-Pesa callback storming (asserting idempotency), connection pool starvation tests under 30-connection ceiling, Locust load generation against p95/p99 latency SLOs, and external service outage circuit-breaking.

---

## 4. Regulatory Compliance Standards

PsychHub operates in a strictly regulated healthcare and financial ecosystem. BE-WS14 integrates regulatory compliance directly into automated testing assertions.

### 4.1 Kenya Data Protection Act 2019 (DPA)
Tests must prove continuous compliance with the statutory provisions of the Office of the Data Protection Commissioner (ODPC) Kenya:
1. **Lawful Basis & Explicit Consent (Section 30)**:
   - Processing of health data (classified as sensitive personal data under Section 44) requires affirmative, recorded consent. Automated tests assert that clinical bookings and telehealth sessions cannot proceed without active `consent_records`.
   - Marketing communications require affirmative opt-in; default opt-in or pre-ticked checkboxes are asserted as violations.
2. **Data Subject Rights (DSR) Automation (Section 40)**:
   - Verification of the 5 statutory rights: Access, Rectification, Erasure, Restriction, and Portability.
   - Statutory 30-Day Deadline: Test assertions verify that `data_subject_requests.deadline_date` is computed as `requested_at + 30 days`.
   - Rejection on Active Holds: DSR erasure requests for clinical data or safeguarding records must be rejected with HTTP `409 Conflict` (`ERR_ACTIVE_HOLD_BLOCKS_ERASURE`) whenever an active record exists in `data_retention_holds`.
3. **Data Localization & Cross-Border Principles (Part VI)**:
   - Personal data processed in cloud object storage (Cloudflare R2) must maintain cryptographic bindings (SHA-256 hex checksums) and strictly bounded presigned download URL TTLs.

### 4.2 Kenya Medical Practitioners and Dentists Council (KMPDC) Clinical Ethics
Verification criteria enforce ethical rules established by KMPDC and KCPA (Kenya Counselors and Psychologists Association):
1. **Confidentiality of Clinical Records (KMPDC Rule 15)**:
   - Patient intake responses (`intake_responses`) and psychotherapy session notes are strictly inaccessible to platform administrative staff, support personnel, and marketing operators.
   - Forced RLS policies and API guard assertions verify that queries for clinical records executed by non-assigned users return HTTP 404 or empty sets.
2. **Mandatory Patient Consent for Video Recording (KMPDC Telehealth Guidelines)**:
   - Recording of clinical telehealth consultations is prohibited unless all participants grant affirmative consent.
   - Database trigger `trg_check_recording_consent` is tested to verify that inserting recording metadata into `recordings` without prior verified affirmative records in `recording_consents` raises PostgreSQL exception `EX001` and aborts the transaction.
3. **Statutory Medical Record Retention**:
   - Clinical notes, diagnostic summaries, and consultation logs must be preserved for a statutory minimum period (7 years for adults, age of majority + 7 years for minors).
   - Automated tests assert that clinical records cannot be deleted via general deletion endpoints and are protected by `clinical_retention_hold`.
4. **Professional Credential Verification Before Practice**:
   - A practitioner account cannot publish services, accept bookings, or access clinical intake tools until statutory board verification (KMPDC / KCPA licensing) is confirmed by a `credential_verifier` staff member and an active record is created in `professional_authorizations`.

### 4.3 General Data Protection Regulation (GDPR) Cross-Border Principles
For international users and cross-border consultations:
1. **Data Minimization (Article 5(1)(c))**: API payloads returned to clients and administrative screens must omit unneeded clinical details and sensitive PII.
2. **Cryptographic Audit Hash Chaining (Article 32)**: Audit events in `audit_events` must prove non-repudiation and forward immutability using SHA-256 hash chaining stored within `metadata_json._integrity`. Any tampering with historical logs must be detected by the verification harness.

---

## 5. Explicit Wave 1 Boundaries & Non-Negotiables

To ensure laser focus on architectural verification and prevent scope creep, BE-WS14 enforces five strict Wave 1 operational boundaries:

### 5.1 Independent QA Assurance Only (Zero Application Implementation)
- **Constraint**: Group G is exclusively an independent quality assurance and verification architecture team. 
- **Rule**: Group G shall **NOT** implement backend FastAPI application code, write business controllers, modify existing database models in `psychhub_db`, or alter Alembic migration scripts during Wave 1. All engineering implementations belong to Groups A through F.
- **Deliverables Limit**: Group G deliverables are restricted to verification architecture, test strategy, contract testing specifications, database verification matrices, test suites, and governance checklists within `docs/qa/`.

### 5.2 Prohibition of SQLite as Proof of Database Behavior
- **Constraint**: SQLite does not support PostgreSQL Row-Level Security (`ALTER TABLE ... FORCE ROW LEVEL SECURITY`), PostgreSQL GiST temporal exclusion indexes (`USING gist (professional_profile_id WITH =, time_range WITH &&)`), transaction-local configuration parameters (`set_config('app.current_user_id', ..., true)`), or PL/pgSQL procedural triggers (`CREATE TRIGGER ... EXECUTE FUNCTION`).
- **Rule**: SQLite execution passes **CANNOT** be submitted, cited, or accepted as evidence of compliance for any test asserting database invariants, security isolation, concurrency exclusion, or financial balancing. Any test suite exhibiting SQLite fallback behavior (such as `conftest.py` falling back to `sqlite:///:memory:`) shall be deemed a test integrity failure.

### 5.3 Prohibition Against Marking Mocks as Live Integrations
- **Constraint**: In Wave 1, external third-party integrations (Safaricom Daraja 2.0, Cloudflare R2, Twilio/Resend email) are mocked at the network boundary.
- **Rule**: Mock adapters must be explicitly declared and verified using contract-based mock verification harnesses. Under no circumstances may a test harness simulate live API execution by hardcoding static success responses without exercising realistic adapter serialization, header validation, and error-handling code paths.

### 5.4 Identity and Demographic Boundaries
- **Constraint**: The identity architecture models one central account with multiple roles.
- **Rule**:
  - No guardian accounts, guardian dashboards, or guardian-management modules shall be specified or accepted.
  - No registration eligibility for individuals under the age of 13 shall be assumed or tested.
  - Creation of an account does **not** automatically grant professional privileges or establish a therapist-client relationship.

### 5.5 Traceability and Integrity Mandate
- **Rule**: All test assertions, fixtures, and execution scripts must maintain genuine state. Hardcoded test results, facade implementations that bypass database execution, or fabricated test output logs are classified as severe integrity violations subject to immediate rejection by the Forensic Auditor.

---

## 6. Verification Governance & Audit Attestation

### 6.1 Multi-Agent Independent Review & Forensic Audit Process
Every deliverable produced under BE-WS14 must undergo a multi-layered verification review prior to milestone signoff:
1. **Authoring Lead (Agents G00 / G01)**: Formulates specifications, testing harnesses, and contract assertions.
2. **Peer Reviewers (Agents G02, G03, G04, G05, G06)**: Independent domain reviewers audit database invariants, workflow catalogues, financial matrices, security assertions, and performance benchmarks against upstream contracts.
3. **Independent Acceptance Reviewer (Agent G07)**: Reviews deliverables against the Master Acceptance Checklist (`docs/qa/12_independent_acceptance_checklist.md`).
4. **Adversarial Challengers**: Conducts negative testing, boundary stress tests, and fuzzing to identify unhandled edge cases.
5. **Forensic Auditor (Zero-Tolerance Veto)**: Audits the repository for compliance with integrity mandates, confirms absence of SQLite passes, verifies real PostgreSQL execution logs, and executes static analysis to confirm zero placeholders or TODO markers.

### 6.2 Acceptance Deliverables Index for BE-WS14
Workstream BE-WS14 delivers 15 comprehensive quality assurance artifacts located strictly in `docs/qa/`:

| Deliverable ID | File Path | Scope & Core Responsibility |
|:---|:---|:---|
| **01** | `docs/qa/01_be_ws14_qa_and_acceptance_specification.md` | QA Authority, Objectives, Zero-Defect Policy, Testing Pyramid & Regulations |
| **02** | `docs/qa/02_master_test_strategy.md` | 9-Tier Testing Methodology, Testcontainers, Mocking Boundaries, CI/CD Gates |
| **03** | `docs/qa/03_test_architecture_diagram.md` | Multi-Tier Test Harness, PG Lifecycle, Contract Pipeline & Outbox Diagrams |
| **04** | `docs/qa/04_api_contract_test_strategy.md` | OpenAPI 3.1.0 Specs, Envelopes, RBAC Matrix, Pagination & Compatibility |
| **05** | `docs/qa/05_postgresql_verification_matrix.md` | RLS Policies, GiST Exclusion Constraints, Triggers & Pool Sanitization |
| **06** | `docs/qa/06_cross_module_workflow_test_catalogue.md` | Comprehensive Test Scenarios for all 15 End-to-End Business Workflows |
| **07** | `docs/qa/07_security_and_privacy_test_matrix.md` | BOLA/IDOR, Air-Gapped Safeguarding, Clinical Redaction & Audit Chaining |
| **08** | `docs/qa/08_financial_integrity_test_matrix.md` | Double-Entry Balancing, 4-Tier Idempotency, Refunds & Payout Thresholds |
| **09** | `docs/qa/09_concurrency_test_matrix.md` | Temporal GiST Races, Distributed Locks & Connection Contention |
| **10** | `docs/qa/10_performance_and_reliability_test_strategy.md` | Locust Load Profiles, p95/p99 SLOs, Pool Starvation & Circuit Breakers |
| **11** | `docs/qa/11_defect_severity_and_escalation_rules.md` | Defect Lifecycle, SLAs, Escalation Workflows & Root Cause Analysis |
| **12** | `docs/qa/12_independent_acceptance_checklist.md` | Rigorous Gate Criteria, Anti-Cheat Rules & Verification Checklists |
| **13** | `docs/qa/13_group_a_f_test_dependency_register.md` | Inter-Group Contract Dependencies, Fixtures & Target Verification Commands |
| **14** | `docs/qa/14_g5_backend_acceptance_report_template.md` | Formal G5 Signoff Audit Document Template for Agent 00 Gate Approval |
| **15** | `docs/qa/15_g6_frontend_readiness_checklist.md` | API Contract Readiness, Schemas, Test Fixtures & Mock Servers for Frontend |

---

## 7. Signoff and Attestation

This specification represents the authoritative quality baseline for Workstream BE-WS14. All subsequent testing strategies, matrices, and execution scripts must strictly align with the principles, boundaries, and standards set forth herein.

**Approved by:**  
Agent G00 — Independent QA Lead  
Agent G01 — API Contract Testing Specialist  
Agent 00 — Chief Architect & Backend Engineering Lead (Authorizing Authority)
