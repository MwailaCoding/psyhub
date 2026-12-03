# PsychHub Workstream BE-WS14: Defect Severity & Escalation Governance Specification

**Document Reference:** `PSYCHHUB-QA-WS14-11-DEFECT-SEVERITY-ESCALATION`  
**Classification:** Quality Assurance & Governance Specification  
**Author:** Agent G07 — Independent Acceptance Reviewer & Governance Specialist  
**Governing Document:** `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md`  
**Target Program:** PsychHub Phase 6 Backend Engineering — Workstream BE-WS14 (QA & Acceptance Architecture)  
**Status:** Approved Engineering Standard  
**Date:** 2026-11-10  

---

## 1. Executive Summary & Purpose

Workstream **BE-WS14** (Quality Assurance & Independent Verification Architecture) is mandated to deliver objective, independent, and verifiable acceptance assurance for the PsychHub digital mental health and wellness platform.

Because PsychHub handles highly sensitive clinical psychotherapy records, acute crisis safeguarding reports, and legally governed financial ledger transactions (M-Pesa STK Push payments, platform commission splits, professional earnings, and B2C disbursements), defects cannot be treated uniformly. A data leak in clinical intake responses or an unbalance in double-entry ledger postings constitutes a catastrophic violation of healthcare statutory regulations (Kenya Data Protection Act 2019, KMPDC E-Health Regulations) and financial laws.

This document establishes the mandatory, binding governance framework for:
1. **Defect Severity Classifications**: Four rigorous tiers (P1 Blocker to P4 Minor) anchored to system safety, financial invariants, and confidentiality.
2. **Reproducible Defect Reporting Standard**: An uncompromised bug reproduction protocol ensuring developers and independent auditors can deterministically reproduce failures.
3. **Escalation Hierarchy & SLA Matrix**: Exact response and resolution timelines, communication channels, and war-room triggers.
4. **Defect Lifecycle State Machine**: Formal state transitions and actor authority controls.
5. **Root Cause Analysis (RCA) Taxonomy & Workstream Mapping**: Systematic attribution across Groups A through F.

---

## 2. Defect Severity Classifications & Impact Criteria

Defects discovered during unit, integration, PostgreSQL security, cross-module workflow, financial integrity, or performance testing are classified into four severity tiers based on objective technical impact.

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                           DEFECT SEVERITY TAXONOMY                              │
├────────────┬─────────────────────────────┬──────────────────────────────────────┤
│  Severity  │ Definition                  │ Canonical Examples                    │
├────────────┼─────────────────────────────┼──────────────────────────────────────┤
│ P1 Blocker │ Critical system compromise, │ • RLS policy bypass / GUC omission   │
│            │ data loss, financial ledger │ • Double-entry ledger unbalance      │
│            │ unbalance, clinical breach  │ • Double-booking race condition      │
├────────────┼─────────────────────────────┼──────────────────────────────────────┤
│ P2 Critical│ Major business capability   │ • Complete M-Pesa STK push outage    │
│            │ blocked without workaround  │ • Jitsi session join token failure   │
│            │                             │ • Unhandled 500 error on core routes │
├────────────┼─────────────────────────────┼──────────────────────────────────────┤
│ P3 Major   │ Non-critical workflow failure│ • Inaccurate pagination metadata    │
│            │ with viable workaround      │ • Notification email formatting bug  │
│            │                             │ • Non-blocking analytics worker fail │
├────────────┼─────────────────────────────┼──────────────────────────────────────┤
│ P4 Minor   │ Cosmetic, minor schema, or  │ • Inaccurate OpenAPI description     │
│            │ documentation discrepancy   │ • Typo in log message or envelope    │
│            │                             │ • Deprecated code warning            │
└────────────┴─────────────────────────────┴──────────────────────────────────────┘
```

### 2.1 P1 — Blocker (Emergency Severity)
A P1 Blocker defect represents an existential risk to platform integrity, statutory compliance, patient safety, or financial solvency. **Any open P1 defect unconditionally blocks milestone acceptance and production deployment.**

**P1 Inclusion Criteria:**
- **Security & Authorization Breach:**
  - Broken Object-Level Authorization (BOLA/IDOR) allowing User A to access User B's clinical intake responses, psychotherapy session notes, or safeguarding cases.
  - Omission of transaction-local Row-Level Security (RLS) context (`app.current_user_id`, `app.current_role`) allowing database queries to execute unconstrained.
  - Connection pool leakage where pooled connections retain tenant or user context after checkout/checkin (`RESET ALL` failure).
  - Exposure of plaintext patient clinical data, passwords, M-Pesa passkeys, or authentication secrets in application logs or Sentry traces.
  - Storage URL vulnerability allowing public access to private Cloudflare R2 clinical or safeguarding buckets, or presigned URLs exceeding authorized TTL limits (e.g. safeguarding URL exceeding 5 minutes).
- **Financial & Ledger Corruption:**
  - Violation of double-entry ledger invariants: any transaction where $\sum \text{Debits} \ne \sum \text{Credits}$ or entry count $< 2$.
  - Mutation (`UPDATE` or `DELETE`) of a posted ledger transaction or entry (`trg_ledger_entry_immutable` bypass).
  - Incorrect platform commission calculation yielding net earnings discrepancy ($\text{net} \ne \text{gross} - \text{commission} - \text{fee}$).
  - Payout batch creation containing duplicate earnings or violating minimum payout threshold ($\text{amount} < 1000.00\text{ KES}$).
- **Data Integrity & Concurrency Failure:**
  - Double-booking race condition: concurrent reservation requests for the same therapist slot both succeed, bypassing `ex_slot_reservations_no_overlap` GiST exclusion constraint.
  - Data loss: unhandled exception in transactional outbox leading to dropped domain events without DLQ persistence.
  - Database migration rollback failure or schema migration causing irreversible loss of existing tables.
- **Safeguarding Air-Gap Breach:**
  - General administrative roles (`platform_admin`, `support_agent`) or reporting users (`db_reporting`) gaining read access to `safeguarding_cases` or `safeguarding_evidence`.
  - Non-enforcement of statutory legal hold blocking Data Subject Request (DSR) erasure.

### 2.2 P2 — Critical (High Severity)
A P2 Critical defect severely degrades core business operations or essential healthcare workflows where no viable technical workaround exists.

**P2 Inclusion Criteria:**
- Core workflow failure blocking primary client journeys (e.g., registration verification email not delivered, client unable to complete booking checkout, therapist unable to generate Jitsi room join token).
- M-Pesa STK Push callback processing failure: provider events received but background worker fails settlement, leaving payments permanently stuck in `pending`.
- Session authorization failure: valid, confirmed booking participants rejected from video consultation room within authorized time window.
- Mandatory consent collection failure: system permits telehealth video recording when participant recording consent is `withdrawn` or missing.
- Background worker crashes or Redis disconnection resulting in processing halt for all transactional outbox jobs.
- API endpoints returning unhandled HTTP 500 Internal Server Error under nominal valid inputs.

### 2.3 P3 — Major (Medium Severity)
A P3 Major defect impairs a secondary system function or degrades workflow efficiency, but a documented, viable technical or administrative workaround exists.

**P3 Inclusion Criteria:**
- API response envelope discrepancies on secondary endpoints (e.g., missing `request_id` or malformed `meta` pagination object on non-critical collection queries).
- Filter or sort parameters ignored on administrative tables, falling back to default ordering.
- Non-critical notification channels failing (e.g., SMS delivery fails but in-app notification and email succeed).
- Search query performance degradation (p95 latency $> 1000\text{ms}$ on directory search) without crashing the database.
- Minor rate-limiter misconfiguration (e.g., rate limit bucket reset interval running 5 seconds longer than window).
- Dunning retry schedule executing off-schedule (e.g. Day 3 instead of Day 2) but completing payment collection successfully.

### 2.4 P4 — Minor (Low Severity)
A P4 Minor defect represents a trivial defect, cosmetic anomaly, or non-functional inconsistency that does not impact business logic, user safety, or financial numbers.

**P4 Inclusion Criteria:**
- Discrepancy in OpenAPI 3.1.0 documentation (e.g., typo in endpoint description or missing example payload in Swagger UI).
- Internal debug log messages lacking standardized formatting (provided no PII is leaked).
- Inconsistent error message wording that nevertheless returns the correct RFC 7807 error code and HTTP status code.
- Deprecation warnings emitted by upstream Python packages or database drivers during test suite execution.

---

## 3. Reproducible Defect Reporting Standard

Every defect logged in PsychHub BE-WS14 must conform to the **Independent QA Defect Report Specification**. Defects that cannot be deterministically reproduced will be returned to the reporter under the `NEEDS_INFO` status.

### 3.1 Mandatory Defect Report Template

```markdown
# [DEFECT-ID] Concise Summary of Defect

## 1. Metadata
- **Defect ID:** QA-DEF-[YYYYMMDD]-[SEQ] (e.g. QA-DEF-20261110-001)
- **Severity:** [ P1-Blocker | P2-Critical | P3-Major | P4-Minor ]
- **Priority:** [ Urgent | High | Normal | Low ]
- **Affected Workstream:** [ Group A | Group B | Group C | Group D | Group E | Group F ]
- **Component / Service:** [ e.g. payments/mpesa_ingress, security/rls, bookings/reservations ]
- **Target Git SHA / Branch:** [ e.g. git rev-parse HEAD ]
- **Database Schema Version:** [ Alembic Revision ID, e.g. 031e6e8c762e ]
- **Environment:** [ Local PostgreSQL 18 Testcontainers | Staging CI/CD | Dedicated Dev ]
- **Reporter:** [ Agent ID / Name / Role ]
- **Date Reported:** [ ISO-8601 UTC ]

## 2. Preconditions & Database Setup
Describe the exact database state required to reproduce the defect. Provide exact SQL seed statements.
```sql
-- Example Setup Script
INSERT INTO users (id, email, account_status) VALUES ('b1a1c1d1-0000-0000-0000-000000000001', 'victim@test.org', 'active');
```

## 3. Exact Reproduction Steps (Deterministic Payload)
Provide the verbatim `curl` command or automated test script invoking the endpoint:
```bash
curl -X POST "http://localhost:8000/api/v1/intake/submissions/..." \
  -H "Authorization: Bearer <JWT_TOKEN>" \
  -H "Content-Type: application/json" \
  -H "X-Request-ID: 9c8b7a6e-5d4c-3b2a-1098-76543210fedc" \
  -d '{"question_id": "...", "response_value": "..."}'
```

## 4. Observed Behavior vs Expected Behavior
- **Observed Result:** Verbatim HTTP status code, response headers, and response body. Include raw stack traces and database error codes.
- **Expected Result:** Authoritative behavior required by engineering specifications and shared contracts.

## 5. System Logs & Database Trace
```text
[Verbatim Application Log / Structlog JSON]
[PostgreSQL Query Log showing GUC context: app.current_user_id]
```

## 6. Technical Invariants Violated
- [ ] Row-Level Security (RLS) Isolation
- [ ] Financial Ledger Dual-Entry Balancing
- [ ] PostgreSQL GiST Temporal Non-Overlap
- [ ] Cryptographic Audit Hash Chaining
- [ ] Sensitive Data PII Masking
- [ ] API Response Envelope Contract (Contract 3)

## 7. Forensic Root Cause Analysis (Hypothesis)
Brief technical assessment of why the code failed (e.g. missing `SET LOCAL` in transaction dependency, unhandled race condition, trigger bypassed).

## 8. Remediation Recommendation
Concrete engineering fix required in source code, migration script, or configuration.
```

---

### 3.2 Concrete Example: P1 Blocker Defect Report

```markdown
# QA-DEF-20261110-001: RLS Context Omission Allows Horizontal BOLA Leak on Clinical Intake Responses

## 1. Metadata
- **Defect ID:** QA-DEF-20261110-001
- **Severity:** P1-Blocker
- **Priority:** Urgent
- **Affected Workstream:** Group D (Engagements & Sessions) / Group A (Database Session)
- **Component / Service:** `psychhub.api.v1.endpoints.intake`
- **Target Git SHA / Branch:** `b7f89a12c8e4d3` (`main`)
- **Database Schema Version:** `031e6e8c762e`
- **Environment:** Dedicated PostgreSQL 18.2 Linux Testcontainer
- **Reporter:** Agent G07 (Independent Acceptance Reviewer)
- **Date Reported:** 2026-11-10T16:15:00Z

## 2. Preconditions & Database Setup
```sql
-- Client A (Victim) has submitted an intake response with confidential therapy disclosures
INSERT INTO users (id, email, password_hash, account_status) 
VALUES ('11111111-1111-1111-1111-111111111111', 'victim_client@example.com', 'hash', 'active');

INSERT INTO intake_submissions (id, client_user_id, submission_status)
VALUES ('22222222-2222-2222-2222-222222222222', '11111111-1111-1111-1111-111111111111', 'submitted');

INSERT INTO intake_responses (id, submission_id, response_value)
VALUES ('33333333-3333-3333-3333-333333333333', '22222222-2222-2222-2222-222222222222', 'Confidential: Patient experiences severe trauma');

-- Client B (Attacker)
INSERT INTO users (id, email, password_hash, account_status) 
VALUES ('99999999-9999-9999-9999-999999999999', 'attacker_client@example.com', 'hash', 'active');
```

## 3. Exact Reproduction Steps (Deterministic Payload)
```bash
# Authenticate as Client B (Attacker)
ATTACKER_JWT="eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..." # Token for 99999999-...

# Attacker directly requests Victim's intake response ID
curl -s -X GET "http://localhost:8000/api/v1/intake/responses/33333333-3333-3333-3333-333333333333" \
  -H "Authorization: Bearer ${ATTACKER_JWT}" \
  -H "X-Request-ID: a1b2c3d4-e5f6-7890-abcd-ef1234567890" \
  -H "Accept: application/json"
```

## 4. Observed Behavior vs Expected Behavior
- **Observed Result:** HTTP 200 OK. Attacker receives victim's private clinical narrative:
  ```json
  {
    "success": true,
    "request_id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
    "timestamp": "2026-11-10T16:15:22Z",
    "data": {
      "id": "33333333-3333-3333-3333-333333333333",
      "submission_id": "22222222-2222-2222-2222-222222222222",
      "response_value": "Confidential: Patient experiences severe trauma"
    }
  }
  ```
- **Expected Result:** HTTP 404 Not Found or HTTP 403 Forbidden with standard `ErrorResponse`. Under PostgreSQL RLS policy `p_intake_responses_access`, the query must return 0 rows when caller is neither the submitting client nor the actively assigned therapist.

## 5. System Logs & Database Trace
```text
2026-11-10 16:15:22 [info] GET /api/v1/intake/responses/33333333-3333-3333-3333-333333333333 [psychhub.api]
2026-11-10 16:15:22 [debug] DB Executing: SELECT * FROM intake_responses WHERE id = '33333333-...'
PostgreSQL log: current_setting('app.current_user_id', true) = '' (EMPTY STRING!)
```

## 6. Technical Invariants Violated
- [x] Row-Level Security (RLS) Isolation (`p_intake_responses_access`)
- [x] Broken Object-Level Authorization (BOLA/IDOR) Defense
- [x] Healthcare Privacy Invariant: Kenya DPA 2019 / Clinical Confidentiality

## 7. Forensic Root Cause Analysis
The route handler injected `db: Session = Depends(get_db)` instead of `db: Session = Depends(get_rls_db)`. Consequently, `SET LOCAL app.current_user_id` was never executed. Because table owner or connection role evaluated RLS without context, default policy behavior evaluated to an unrestricted branch.

## 8. Remediation Recommendation
Change route dependency to `Depends(get_rls_db)`. Implement CI AST linter to fail build if any route under `/api/v1/intake/` or `/api/v1/safeguarding/` imports or depends on standard `get_db`.
```

---

## 4. Escalation Rules, SLA Response & Resolution Timelines

The severity of a defect dictates strict operational Service Level Agreements (SLAs). Violations of these SLAs automatically trigger hierarchical escalation.

### 4.1 SLA Performance Matrix

| Severity | Time to Acknowledge (TTA) | Time to Triage & Reproduce (TTT) | Time to Workaround (TTW) | Time to Resolve / Verified Patch (TTR) | Primary Notification Channel |
|---|---|---|---|---|---|
| **P1 — Blocker** | **$\le 15$ minutes** | **$\le 45$ minutes** | **$\le 2$ hours** | **$\le 4$ hours** | PagerDuty + Slack `#qa-p1-blockers` + Emergency War Room |
| **P2 — Critical** | $\le 1$ hour | $\le 2$ hours | $\le 6$ hours | $\le 12$ hours | Slack `#qa-critical-alerts` + Workstream Lead Paging |
| **P3 — Major** | $\le 4$ hours | $\le 8$ hours | $\le 24$ hours | $\le 48$ hours | Jira / GitHub Issue + Workstream Channel |
| **P4 — Minor** | $\le 24$ hours | $\le 48$ hours | N/A | Next Scheduled Sprint / Milestone | GitHub Issue Backlog |

### 4.2 Escalation Hierarchy & Chain of Command

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                           ESCALATION HIERARCHY                                  │
├─────────────────────────────────────────────────────────────────────────────────┤
│ LEVEL 3: EXECUTIVE & ARCHITECTURAL ESCALATION                                   │
│ Members: Agent 00 (Chief Architect), Lead Security Officer, Finance Director    │
│ Trigger: P1 TTR > 2 hours, data corruption detected, legal hold breach          │
├─────────────────────────────────────────────────────────────────────────────────┤
│                                        ▲                                        │
│                                        │ [TTR > 2h or Cross-Group Deadlock]     │
├─────────────────────────────────────────────────────────────────────────────────┤
│ LEVEL 2: WORKSTREAM LEAD & DOMAIN ARCHITECT ESCALATION                          │
│ Members: Group Lead (e.g. Agent B00, E00, F00), QA Lead (Agent G00)             │
│ Trigger: P1 TTA > 15m, P2 TTR > 6 hours, contract breaking drift                │
├─────────────────────────────────────────────────────────────────────────────────┤
│                                        ▲                                        │
│                                        │ [TTA > 15m or Unconfirmed Triage]      │
├─────────────────────────────────────────────────────────────────────────────────┤
│ LEVEL 1: OPERATIONAL QA & IMPLEMENTER ESCALATION                                │
│ Members: Agent G07 (Governance Reviewer), Authoring Engineer, Domain QA        │
│ Trigger: Defect logged via reproducible QA standard                             │
└─────────────────────────────────────────────────────────────────────────────────┘
```

#### Escalation Protocols:
1. **Level 1 $\rightarrow$ Level 2 Trigger Conditions:**
   - A P1 defect remains unacknowledged after 15 minutes.
   - A P2 defect reproduction fails or causes inter-workstream contract disputes between Groups.
   - Any financial discrepancy exceeding 5,000 KES in test reconciliation.
2. **Level 2 $\rightarrow$ Level 3 Trigger Conditions:**
   - A P1 defect resolution exceeds 2 hours without an approved hotfix or workaround.
   - RLS security flaw indicates architectural omission across multiple tables.
   - Database migration scripts exhibit non-reversible data corruption characteristics.
   - P1 defect touches live third-party financial clearing (Safaricom Daraja production webhook outage).

### 4.3 War Room Operations for P1 Blockers
Upon declaration of a P1 Blocker:
1. An automated virtual War Room is spun up immediately (`#war-room-p1-blocker`).
2. Mandatory attendees: Authoring Engineer, Workstream Lead, Independent QA Reviewer (Agent G07), Chief Architect (Agent 00).
3. All code modifications to the affected subsystem are frozen except for the targeted hotfix branch (`hotfix/qa-def-xxx`).
4. Acceptance verification requires signoff from both the Workstream Lead and Agent G07 before the fix can merge to `main`.

---

## 5. Defect Lifecycle State Machine

The defect lifecycle enforces strict gatekeeping. No engineer can unilaterally mark a defect as "Closed" without independent verification by Group G.

### 5.1 State Machine Diagram (Mermaid.js)

```mermaid
stateDiagram-v2
    [*] --> NEW : Defect Logged (G01-G07)
    NEW --> TRIAGED : QA Lead Triage
    NEW --> REJECTED : Invalid / Out of Scope
    
    TRIAGED --> CONFIRMED : Deterministically Reproduced
    TRIAGED --> NEEDS_INFO : Missing Reproducible Payload
    NEEDS_INFO --> TRIAGED : Info Appended
    
    CONFIRMED --> ASSIGNED : Assigned to Workstream Lead
    ASSIGNED --> IN_PROGRESS : Engineer Developing Hotfix
    
    IN_PROGRESS --> BLOCKED : Upstream Dependency Missing
    BLOCKED --> IN_PROGRESS : Dependency Unblocked
    
    IN_PROGRESS --> RETEST : PR Created & Deployed to Test Harness
    
    RETEST --> VERIFIED_CLOSED : Independent QA Pass (PostgreSQL Live)
    RETEST --> REOPENED : Test Fails / Regression Detected
    
    REOPENED --> IN_PROGRESS : Re-investigating Fix
    
    CONFIRMED --> DEFERRED : P3/P4 Postponed (Agent 00 Signoff)
    DEFERRED --> ASSIGNED : Next Milestone Wakeup
    
    VERIFIED_CLOSED --> [*]
    REJECTED --> [*]
```

### 5.2 Defect States & Permitted Transitions

| State | Definition | Permitted Actor | Exit Criteria |
|---|---|---|---|
| `NEW` | Bug logged with initial metadata. | Any QA Agent | Triage review by Agent G00 or G07. |
| `TRIAGED` | Priority and severity confirmed; initial categorization valid. | Agent G00 / G07 | Deterministic reproduction script executed. |
| `CONFIRMED` | Defect independently reproduced on target PostgreSQL instance. | QA Investigator | Workstream owner assigned. |
| `ASSIGNED` | Target Workstream Lead takes ownership of remediation. | Group Lead (A–F) | Engineer starts active investigation. |
| `IN_PROGRESS` | Engineering hotfix actively being authored. | Authoring Engineer | PR opened with passing local unit/integration tests. |
| `BLOCKED` | Remediation cannot proceed due to external dependency or missing spec. | Authoring Engineer | Blocker resolved in upstream group. |
| `RETEST` | Code deployed to dedicated test environment; awaiting verification. | Authoring Engineer | Independent verification executed by Group G. |
| `VERIFIED_CLOSED` | Independent QA validates fix against live PostgreSQL with edge cases. | Agent G07 / Lead | Issue closed and recorded in Milestone Report. |
| `REOPENED` | Verification failed, edge cases broke, or regression introduced. | Agent G07 | Returned to `IN_PROGRESS` with failed test logs. |
| `DEFERRED` | P3/P4 defect formally approved for later release. | Agent 00 (Chief Architect) | Documented in Technical Debt Register. |
| `REJECTED` | Defect invalid, duplicate, or working as designed by specification. | Agent G00 / G07 | Rationale recorded with specification citation. |

---

## 6. Workstream Mapping & Root Cause Analysis (RCA) Taxonomy

To systematically prevent defect recurrence, every closed defect must be classified under the BE-WS14 **Root Cause Taxonomy** and mapped to its originating workstream.

### 6.1 Workstream Responsibility Mapping

| Workstream | Subsystem Focus | Typical Defect Vulnerabilities | Primary QA Gate |
|---|---|---|---|
| **Group A** | Shared Infrastructure & Foundation | Database connection pooling leaks, GUC context propagation failure, R2 signed URL TTL bugs, rate-limiting bypass. | `contracts.database.session.v1`, RLS tests |
| **Group B** | Identity, RBAC & Professional Vetting | BOLA on user profiles, brute-force lockout bypass, expired token acceptance, unverified therapist profile publication. | Role Guards, JWT verification, AST check |
| **Group C** | Marketplace & Educational Learning | Non-contiguous module ordering, free-tier access leak to paid courses, curriculum deletion on moderation suspension. | Marketplace enrolment state machine |
| **Group D** | Engagements, Bookings & Telehealth | GiST exclusion constraint bypass (double booking), Jitsi room join authorization, missing dual-party recording consent. | Concurrency suites, GiST temporal tests |
| **Group E** | Payments, General Ledger & Payouts | M-Pesa webhook replay attack, unallocated funds, unbalanced ledger journals ($\sum \text{Dr} \ne \sum \text{Cr}$), negative earnings. | Ledger triggers, M-Pesa 4-tier idempotency |
| **Group F** | Platform Administration & Governance | Safeguarding air-gap leak, blind escalation narrative disclosure, DSR erasure violating legal hold, audit hash chain break. | Air-gap RLS, SHA-256 hash audit suites |

### 6.2 Root Cause Analysis (RCA) Taxonomy Codes

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                            ROOT CAUSE TAXONOMY                                  │
├─────────┬───────────────────────────────────┬───────────────────────────────────┤
│ Code    │ Classification                    │ Core Technical Root Cause         │
├─────────┼───────────────────────────────────┼───────────────────────────────────┤
│ RCA-01  │ Database & Persistence Invariant  │ Missing RLS policy, GiST failure, │
│         │                                   │ trigger bypass, pool checkin leak │
├─────────┼───────────────────────────────────┼───────────────────────────────────┤
│ RCA-02  │ Financial & Mathematical Dual-    │ Unbalanced entries, commission    │
│         │ Entry Violation                   │ rounding error, negative payout   │
├─────────┼───────────────────────────────────┼───────────────────────────────────┤
│ RCA-03  │ Authorization & Security Boundary │ Missing role dependency guard,    │
│         │                                   │ BOLA / IDOR path parameter leak   │
├─────────┼───────────────────────────────────┼───────────────────────────────────┤
│ RCA-04  │ Concurrency & Race Condition      │ Unprotected shared state, lack    │
│         │                                   │ of row locks (FOR UPDATE), deadlock│
├─────────┼───────────────────────────────────┼───────────────────────────────────┤
│ RCA-05  │ Contract & Envelope Drift         │ OpenAPI 3.1.0 mismatch, missing   │
│         │                                   │ StandardResponse, pagination error│
├─────────┼───────────────────────────────────┼───────────────────────────────────┤
│ RCA-06  │ Asynchronous & Distributed State  │ Outbox polling crash, Redis lock  │
│         │                                   │ loss, DLQ message exhaustion      │
├─────────┼───────────────────────────────────┼───────────────────────────────────┤
│ RCA-07  │ Third-Party Integration Breakdown │ M-Pesa Daraja timeout, Cloudflare │
│         │                                   │ R2 signed URL error, SMS provider │
└─────────┴───────────────────────────────────┴───────────────────────────────────┘
```

---

## 7. Milestone Quality Gates & Zero-Tolerance Policies

To enforce strict engineering discipline across Phase 6, the following quality gates are binding on all workstream handoffs:

1. **The Zero-P1 / Zero-P2 Release Gate:**
   - No milestone (M1 through M5) or backend release candidate can achieve signoff if there is **even a single open P1 or P2 defect**.
   - Temporary waivers or suppression of P1 defects is strictly prohibited.
2. **PostgreSQL Real-Execution Mandate for Retesting:**
   - Any defect classified under `RCA-01` (Database/RLS/GiST) or `RCA-02` (Financial Ledger) **MUST** be re-tested against a live PostgreSQL 15+ engine.
   - Passing tests on SQLite or in-memory mock engines are legally void and will be rejected by Agent G07.
3. **Regression Prevention Suite:**
   - Every closed defect must be paired with an automated regression test added to `database/tests/` or `backend/tests/`.
   - The regression test must reproduce the exact failing condition prior to the fix, and assert deterministic success with the fix.
