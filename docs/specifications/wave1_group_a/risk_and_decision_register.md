# PsychHub Backend Engineering Specification — Deliverable 13: Risk & Architecture Decision Register

**Document Version:** 1.0.0  
**Status:** Approved Engineering Baseline  
**Workstream:** BE-WS01 (Backend Foundation & Architecture) & BE-WS13 (Shared Infrastructure Security)  
**Author:** Agent A06 (Security Foundation & Independent Technical Review) & Agent A00 (Group Lead / Foundation Architect)  
**Governing Documents:**  
- Phase 1 Product Definition & Functional Requirements  
- Phase 2 Functional Specification  
- Phase 3 Business Logic & Operational Workflows  
- Phase 4 Technical Architecture Specification  
- Phase 5 Database Engineering Consolidated Baseline v1.0  
- Phase 6 Backend Engineering Master Plan v1.0  
- Kenya Data Protection Act 2019 (DPA) & KMPDC E-Health Guidelines  

---

## Executive Summary & Governance Overview

The PsychHub digital mental wellness platform is a mission-critical healthcare application handling sensitive clinical records, therapist credentialing, child safeguarding reports, double-entry financial accounting, and real-time telehealth sessions. Delivering a platform of this complexity requires strict architectural governance, transparent risk management, and unambiguous architecture decision records (ADRs).

This document serves as the authoritative **Risk and Architecture Decision Register** for Phase 6 Wave 1 Group A (Backend Foundation & Shared Infrastructure). It establishes:
1. **The Technical & Operational Risk Register (R-01 through R-10)**: A comprehensive taxonomy of failure modes, threat vectors, concurrency hazards, and cross-team dependencies, complete with pre- and post-mitigation severity ratings, trigger conditions, mitigation strategies, and tested contingency procedures.
2. **Formal Architecture Decision Records (ADR-01 through ADR-08)**: The definitive record of foundational technical decisions, including the modular monolith topology, zero-duplication database consumption, Cloudflare R2 object storage, ARQ async worker with transactional outbox, synchronous SQLAlchemy sessions with AnyIO threadpool dispatch, default-deny RLS security alignment, Pydantic Settings isolation, and the 8 frozen shared contracts (`v1.0.0`).
3. **The Register of Unresolved Product & Commercial Decisions**: An inventory of business policy choices (such as commercial subscription pricing, platform commission rates, minor consent boundaries, and virus scanning engines) that are explicitly decoupled and isolated behind configuration flags and domain event abstractions to prevent premature code assumptions during Wave 1 and Wave 2.

```
┌────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│                        PSYCHHUB ARCHITECTURAL GOVERNANCE & RISK MANAGEMENT                             │
├───────────────────────────────────┬───────────────────────────────────┬────────────────────────────────┤
│ 1. RISK REGISTER (R-01 .. R-10)   │ 2. ARCHITECTURE DECISIONS (ADRs)  │ 3. UNRESOLVED POLICY DECISIONS │
├───────────────────────────────────┼───────────────────────────────────┼────────────────────────────────┤
│ R-01: Shared Contract Instability │ ADR-01: Modular Monolith Topology │ Decision 1: Commercial Tariffs │
│ R-02: RLS Connection Pool Leakage │ ADR-02: Direct `psychhub_db` Use  │ Decision 2: Commission Rates   │
│ R-03: Database Model Duplication  │ ADR-03: Cloudflare R2 Private S3  │ Decision 3: Minor Consent Age  │
│ R-04: Dual-Write Outbox Hazard    │ ADR-04: ARQ + Transaction Outbox  │ Decision 4: Antivirus Scanner  │
│ R-05: R2 Storage Exposure         │ ADR-05: Sync Sessions + AnyIO     │ Decision 5: Relationship Init  │
│ R-06: Double-Booking GiST Race    │ ADR-06: Default-Deny RLS Security │ Decision 6: Practice Status    │
│ R-07: Financial Ledger Imbalance  │ ADR-07: Pydantic Settings Guard   │                                │
│ R-08: PII / Secret Log Leakage    │ ADR-08: 8 Frozen Contracts v1.0.0 │                                │
│ R-09: Safeguarding RLS Bypass     │                                   │                                │
│ R-10: Cross-Group Spec Drift      │                                   │                                │
└───────────────────────────────────┴───────────────────────────────────┴────────────────────────────────┘
```

---

## Submodule 13.1: Technical & Operational Risk Management System

### 1. Objective
Establish an exhaustive, actionable, and continuous risk management framework for the backend foundation and downstream integration workstreams. This system identifies, quantifies, mitigates, and establishes contingency protocols for technical, operational, security, and architectural risks threatening platform stability, regulatory compliance, financial integrity, or clinical confidentiality.

### 2. Scope
- Quantitative risk assessment methodology and scoring matrix (1 to 25 scale).
- Catalog of ten primary technical risks (R-01 through R-10) spanning contract stability, multi-tenant connection pooling, database integrity, distributed message delivery, cloud storage access, concurrency anomalies, financial ledger balancing, log sanitization, safeguarding isolation, and specification drift.
- Pre-mitigation and post-mitigation risk scoring, trigger conditions, mitigation strategies, contingency plans, and named operational owners.
- Continuous risk monitoring metrics, escalation thresholds, and automated CI/CD guardrails.
- Excludes: General business, marketing, or investor financing risks outside the technical software engineering lifecycle.

### 3. Architecture
The Risk Management System utilizes a 5x5 Likelihood vs. Impact Matrix following ISO/IEC 27005 and OWASP Risk Assessment standards:

```
               LIKELIHOOD →
         1: Rare | 2: Unlikely | 3: Possible | 4: Likely | 5: Almost Certain
IMPACT ↓
5: Catastrophic ── [ 5 ]    [ 10 ]     [ 15 ]      [ 20 ]       [ 25 ] (CRITICAL)
4: Major        ── [ 4 ]    [  8 ]     [ 12 ]      [ 16 ]       [ 20 ] (HIGH)
3: Moderate     ── [ 3 ]    [  6 ]     [  9 ]      [ 12 ]       [ 15 ] (MEDIUM)
2: Minor        ── [ 2 ]    [  4 ]     [  6 ]      [  8 ]       [ 10 ] (LOW)
1: Negligible   ── [ 1 ]    [  2 ]     [  3 ]      [  4 ]       [  5 ] (LOW)
```

**Risk Score Formula:** $\text{Risk Score} = \text{Likelihood} \times \text{Impact}$  
- **Critical (Score 16–25):** Immediate architectural block. Implementation cannot proceed until mitigation is engineered and verified.
- **High (Score 10–15):** High-priority mitigation required prior to Wave 2 parallel domain execution.
- **Medium (Score 5–9):** Managed via standard CI/CD linting, automated testing, and operational runbooks.
- **Low (Score 1–4):** Monitored via standard system logging and routine telemetry.

```mermaid
stateDiagram-v2
    [*] --> Identified: Technical Audit / Survey
    Identified --> Analyzed: Likelihood & Impact Scoring
    Analyzed --> Mitigated: Architectural Invariant Implemented
    Mitigated --> Monitored: Automated CI / Telemetry Active
    Monitored --> Triggered: Threshold Exceeded / Anomaly Detected
    Triggered --> ContingencyActivated: Operational Runbook Executed
    ContingencyActivated --> Monitored: Incident Resolved & Post-Mortem
```

---

### 4. Components: Comprehensive Risk Catalog (R-01 through R-10)

#### Risk R-01: Shared Contract Instability Breaking Downstream Domain Teams
- **Risk ID:** R-01
- **Category:** Architecture & Governance
- **Description:** Uncoordinated mutations or breaking schema modifications to shared contracts (Contracts 1–8) after Wave 1 publication, causing compilation failures, serialization crashes, or runtime protocol drift across Groups B, C, D, E, and F.
- **Pre-mitigation Severity:** Critical (Likelihood: 4, Impact: 5, Score: 20)
- **Impact:** Systemic blocking of all parallel Wave 2 engineering teams; broken API contracts; failed cross-module event delivery.
- **Likelihood:** High if individual domain engineers make ad-hoc modifications to `app/core/contracts/`.
- **Pre-mitigation Risk Level:** Critical
- **Mitigation Strategy:**
  1. Freeze all 8 shared contracts at `v1.0.0` upon G1 approval.
  2. Implement strict Semantic Versioning (`MAJOR.MINOR.PATCH`). Wave 1 and Wave 2 strictly prohibit backwards-incompatible breaking changes to `v1.0.0`.
  3. Enforce code ownership in repository using `CODEOWNERS`: only Agent 00 (Chief Architect) and Agent A00 have commit authority on `backend/app/core/contracts/`.
  4. Implement an automated Contract Compatibility CI job that verifies Pydantic schemas and TypeScript definitions against frozen JSON schemas.
- **Contingency Plan:**
  1. Immediate automated revert of any unapproved PR modifying contract files.
  2. Fallback to pinned contract version tags in internal package references.
  3. Emergency escalation to Agent 00 for architectural arbitrament.
- **Owner:** Agent A00 (Group Lead) & Agent 00 (Chief Architect)
- **Trigger Conditions:** Any PR touching files inside `app/core/contracts/` without an approved RFC or version bump.
- **Current Status:** Mitigated (Contracts specified and frozen at `v1.0.0`). Post-mitigation Score: 4 (Likelihood: 1, Impact: 4, Level: Low).

---

#### Risk R-02: PostgreSQL Connection Pool Poisoning or RLS Context Leakage Across Requests
- **Risk ID:** R-02
- **Category:** Database & Security
- **Description:** Physical database connections checked out from SQLAlchemy's `QueuePool` retain transaction-local session configuration variables (`app.current_user_id`, `app.current_role`, `app.current_tenant_id`) across subsequent HTTP requests, causing User B to execute queries under User A's identity and bypassing Row-Level Security isolation.
- **Pre-mitigation Severity:** Critical (Likelihood: 4, Impact: 5, Score: 20)
- **Impact:** Catastrophic multi-tenant data leakage; unauthorized exposure of clinical intake forms, patient psychotherapy notes, or child safeguarding files.
- **Likelihood:** High in connection-pooled web applications if session cleanup is neglected.
- **Pre-mitigation Risk Level:** Critical
- **Mitigation Strategy:**
  1. Two-Layer Defense-in-Depth Architecture:
     - **Layer 1 (PostgreSQL Transaction Engine):** All GUC parameters are set with `is_local=true` via parameterized `SELECT set_config('app.current_user_id', :uid, true)`. PostgreSQL automatically rolls back local GUCs upon transaction `COMMIT` or `ROLLBACK`.
     - **Layer 2 (SQLAlchemy Pool Sanitization Listener):** Attach an `on_checkin` pool listener in `psychhub_db.core.engine` that runs `RESET ALL;` and explicitly overwrites GUCs to empty strings in autocommit mode upon connection return.
  2. Connection Invalidation: If the sanitization listener encounters any error, it immediately calls `connection_record.invalidate()`, forcing the physical socket closed and terminating the connection.
  3. Mandate `pool_pre_ping=True` to eliminate stale connections.
- **Contingency Plan:**
  1. Trigger immediate pool drain and reconnection recycling upon detection of any GUC discrepancy.
  2. Automated alerting to SecOps channel if `app.current_user_id` is ever non-empty upon checkout.
- **Owner:** Agent A02 (Database Architect)
- **Trigger Conditions:** An active checkout reporting non-null `current_setting('app.current_user_id', true)` prior to route-level context injection.
- **Current Status:** Mitigated (Empirically verified in `database/tests/concurrency/challenge_pool.py`). Post-mitigation Score: 2 (Likelihood: 1, Impact: 2, Level: Low).

---

#### Risk R-03: Duplication of Database Package Models or Secondary Alembic Migration History
- **Risk ID:** R-03
- **Category:** Database Architecture
- **Description:** Domain engineers in Groups B–F re-declare SQLAlchemy ORM models inside `backend/app/modules/` or initialize a secondary Alembic migration environment (`alembic init`), leading to dual-schema drift, broken foreign key constraints, and split-brain migration histories.
- **Pre-mitigation Severity:** Critical (Likelihood: 4, Impact: 5, Score: 20)
- **Impact:** Database deployment failures; runtime deserialization errors; corrupt relational integrity; migration deadlocks.
- **Likelihood:** High if development teams lack strict repository linting and import boundaries.
- **Pre-mitigation Risk Level:** Critical
- **Mitigation Strategy:**
  1. Strict single-source-of-truth mandate: All ORM models reside exclusively in the standalone `psychhub_db` package (`database/src/psychhub_db/`).
  2. The backend modular monolith installs `psychhub_db` as an internal dependency (`pip install -e ../database` or pre-built wheel).
  3. Implement an automated AST linting script (`verify_zero_model_duplication.py`) in CI that scans `backend/app/` for subclasses of `DeclarativeBase` or imports of `alembic` outside the root `database/` directory.
  4. Prohibit runtime migrations inside FastAPI lifespan startup; all migrations run out-of-band via CI/CD pipelines under the `db_migrator` role.
- **Contingency Plan:**
  1. Automated CI rejection of any commit introducing SQLAlchemy table definitions in `backend/`.
  2. Immediate deletion of any secondary `alembic/` directory created in `backend/`.
- **Owner:** Agent A02 (Database Architect) & Agent 00 (Chief Architect)
- **Trigger Conditions:** Git commit adding `@table` or `__tablename__` inside `backend/`.
- **Current Status:** Mitigated (Architectural policy established; verification rules defined). Post-mitigation Score: 2 (Likelihood: 1, Impact: 2, Level: Low).

---

#### Risk R-04: Dual-Write Hazard Causing Lost Notifications or Phantom Jobs in Async Queue
- **Risk ID:** R-04
- **Category:** Reliability & Distributed Messaging
- **Description:** An HTTP endpoint updates entity state in PostgreSQL and subsequently enqueues an asynchronous background job into Redis/ARQ. If Redis is unreachable, network partitions occur, or the application crashes between the two calls, the state is persisted but the background task (email notification, payout batch, video transcode) is permanently lost. Conversely, enqueuing first risks processing phantom jobs if the database transaction aborts.
- **Pre-mitigation Severity:** High (Likelihood: 4, Impact: 4, Score: 16)
- **Impact:** Unfulfilled learner enrolments; silent notification failures; uncollected booking deposits; customer support escalation.
- **Likelihood:** High under production loads with network jitter or intermittent Redis restarts.
- **Pre-mitigation Risk Level:** High
- **Mitigation Strategy:**
  1. Mandate the **PostgreSQL Transactional Outbox Pattern** for all state-critical cross-domain events and notifications.
  2. The initiating domain service writes the business state mutation and an `outbox_events` record within the **exact same ACID database transaction**.
  3. A dedicated ARQ worker poller queries pending outbox events using `SELECT ... FOR UPDATE SKIP LOCKED`, pushes tasks to Redis/ARQ, and marks the outbox record as `published`.
  4. If Redis is offline, events accumulate safely in PostgreSQL and drain automatically once Redis connectivity recovers.
- **Contingency Plan:**
  1. Outbox backlog monitoring: Alert if pending outbox events older than 60 seconds exceed 100 records.
  2. Manual or automated outbox replay CLI (`manage_jobs.py replay-outbox`) to redrive unprocessed events.
- **Owner:** Agent A05 (Logging, Observability & Background Processing)
- **Trigger Conditions:** Pending outbox event count > 500 or oldest pending event age > 5 minutes.
- **Current Status:** Mitigated (Pattern specified in `background_processing_recommendation.md`). Post-mitigation Score: 3 (Likelihood: 1, Impact: 3, Level: Low).

---

#### Risk R-05: Cloudflare R2 Private Access Compromise or Direct Public URL Leakage
- **Risk ID:** R-05
- **Category:** Cloud Storage & Security
- **Description:** Unintended public bucket exposure or leakage of long-lived presigned URLs for private files (clinical intake attachments, psychotherapist license credentials, session video recordings, or child safeguarding evidence) stored in Cloudflare R2.
- **Pre-mitigation Severity:** Critical (Likelihood: 3, Impact: 5, Score: 15)
- **Impact:** Massive regulatory violation of Kenya Data Protection Act 2019; severe patient harm; loss of medical practice accreditation; legal liabilities.
- **Likelihood:** Moderate if storage bucket policies or URL generation parameters are misconfigured.
- **Pre-mitigation Risk Level:** High
- **Mitigation Strategy:**
  1. **Strict Bucket Privacy:** All Cloudflare R2 buckets are configured as strictly private. Public access, direct website hosting, and public bucket browsing are permanently disabled at the Cloudflare API level.
  2. **Short-Lived Presigned URLs:** Access is granted exclusively via short-lived, HMAC-signed presigned URLs generated on-demand following strict backend authorization:
     - Safeguarding evidence: 5 minutes (300 seconds) TTL.
     - Clinical intake attachments: 10 minutes (600 seconds) TTL.
     - Credential documents: 15 minutes (900 seconds) TTL.
     - Session recordings: 15 minutes (900 seconds) TTL.
  3. **Zero Binary Storage in PostgreSQL:** PostgreSQL stores only relational metadata (storage reference URI, file size, SHA-256 hash, MIME type). Raw binary bytes are never stored in the database.
  4. **Upload Checksum Binding:** Presigned upload URLs require the client to supply `x-amz-checksum-sha256`, preventing post-upload file substitution attacks.
- **Contingency Plan:**
  1. Emergency R2 bucket policy re-assertion script to lock down all buckets immediately.
  2. S3 credential rotation procedure to invalidate any compromised API tokens within 5 minutes.
- **Owner:** Agent A04 (Storage Architecture) & Agent A06 (Security Review)
- **Trigger Conditions:** Any R2 GET request succeeding without a valid `X-Amz-Signature` or any upload lacking SHA-256 checksum binding.
- **Current Status:** Mitigated (Storage contract and lifespans frozen). Post-mitigation Score: 3 (Likelihood: 1, Impact: 3, Level: Low).

---

#### Risk R-06: Double-Booking Concurrency Regression on Therapist Slot Reservations
- **Risk ID:** R-06
- **Category:** Concurrency & Booking
- **Description:** High-concurrency race condition where two clients simultaneously attempt to reserve the same therapist time slot, resulting in overlapping bookings, double-charging, and scheduling conflicts.
- **Pre-mitigation Severity:** Critical (Likelihood: 4, Impact: 4, Score: 16)
- **Impact:** Degraded clinical service delivery; therapist reputational damage; customer dissatisfaction; refund processing overhead.
- **Likelihood:** High under flash-traffic or high-demand therapist schedules if handled only by application-level checks.
- **Pre-mitigation Risk Level:** High
- **Mitigation Strategy:**
  1. **Database-Enforced Hardware Lock:** Concurrency protection is anchored at the database hardware/storage level using PostgreSQL's `btree_gist` extension and an exclusion constraint (`ex_slot_reservations_no_overlap` on `slot_reservations`):
     ```sql
     CONSTRAINT ex_slot_reservations_no_overlap
     EXCLUDE USING gist (
         professional_profile_id WITH =,
         tstzrange(start_time, end_time) WITH &&
     ) WHERE (status IN ('reserved', 'confirmed'));
     ```
  2. Half-open intervals `[start, end)` guarantee that adjacent slots (e.g. 10:00–11:00 and 11:00–12:00) never collide, while overlapping slots immediately abort with PostgreSQL error `23P01` (`exclusion_violation`).
  3. The backend API exception handler catches `exclusion_violation` and maps it cleanly to RFC 7807 `409 Conflict` (`SLOT_UNAVAILABLE`).
- **Contingency Plan:**
  1. Automated client notification to pick an alternative slot without charging their payment method.
  2. Hold-expiration worker continuously releases abandoned holds past their 15-minute reservation TTL.
- **Owner:** Agent A02 (Database Architect) & Group D Lead
- **Trigger Conditions:** Concurrent booking attempts for the same therapist profile with overlapping time intervals.
- **Current Status:** Mitigated (Constraint active in Phase 5 schema). Post-mitigation Score: 2 (Likelihood: 1, Impact: 2, Level: Low).

---

#### Risk R-07: Double-Entry Financial Ledger Imbalance or Posted Entry Corruption
- **Risk ID:** R-07
- **Category:** Financial Integrity
- **Description:** A software defect, rounding error, or partial transaction failure attempts to post an unbalanced journal entry where total debits do not equal total credits, or attempts to mutate/delete a previously posted financial transaction.
- **Pre-mitigation Severity:** Critical (Likelihood: 3, Impact: 5, Score: 15)
- **Impact:** Compromised accounting audits; regulatory sanctions by the Central Bank of Kenya / KRA; financial loss; incorrect therapist payout batches.
- **Likelihood:** Moderate without strict relational trigger enforcement.
- **Pre-mitigation Risk Level:** High
- **Mitigation Strategy:**
  1. **Zero-Sum Ledger Trigger:** PostgreSQL trigger `trg_ledger_transaction_balance` executes BEFORE UPDATE on `ledger_transactions`. When `is_posted` transitions to `TRUE`, the trigger computes $\sum \text{debits} - \sum \text{credits}$. If the difference is non-zero, the database aborts the transaction with an uncatchable exception.
  2. **Posted Immutability Trigger:** PostgreSQL trigger `trg_ledger_entry_immutable` blocks any `UPDATE` or `DELETE` statement against `ledger_entries` once the parent transaction is posted.
  3. **Strict Monetary Types:** All financial amounts utilize the custom `StrictNumeric` type in `psychhub_db`, rejecting Python `float` drift and applying Banker's Rounding (`ROUND_HALF_EVEN`) to exactly two decimal places.
  4. **Currency Safety:** The `Money` composite value object enforces that debits and credits cannot be cross-balanced across differing ISO currency codes.
- **Contingency Plan:**
  1. If a ledger trigger fires, the entire database transaction rolls back automatically.
  2. Postings can only be corrected through explicit reversing transactions (contra-entries), preserving full audit history.
- **Owner:** Agent A02 (Database Architect) & Group E Lead
- **Trigger Conditions:** Any ledger post where debits != credits or any attempted update to a posted entry.
- **Current Status:** Mitigated (Triggers verified in Phase 5 baseline). Post-mitigation Score: 2 (Likelihood: 1, Impact: 2, Level: Low).

---

#### Risk R-08: PII, Clinical Intake Data, or Auth Tokens Leaked into Telemetry or Error Logs
- **Risk ID:** R-08
- **Category:** Privacy & Compliance
- **Description:** Unhandled exceptions, debug logging, or third-party APM traces accidentally capture sensitive personal data, Kenyan National ID numbers, telephone numbers (MSISDN), passwords, M-Pesa secrets, or clinical intake notes, writing them to log files or external monitoring dashboards.
- **Pre-mitigation Severity:** High (Likelihood: 4, Impact: 4, Score: 16)
- **Impact:** Violation of Kenya Data Protection Act 2019; unauthorized surveillance; patient blackmail risk; security breach.
- **Likelihood:** High if logging uses default string interpolation without structured redaction.
- **Pre-mitigation Risk Level:** High
- **Mitigation Strategy:**
  1. **Telemetry Redaction Filter:** Implement `SensitiveDataRedactionFilter` across all structured JSON log formatters and Sentry exception handlers. The filter matches sensitive keys (`password`, `token`, `secret`, `intake_response`, `notes`, `national_id`, `card_number`) and applies regex matching against Kenyan national ID formats and MSISDNs, replacing values with `***REDACTED***`.
  2. **RFC 7807 Error Envelope:** In non-development environments, the global exception handler strips all internal database driver error messages, SQL queries, and Python stack traces before returning the error response to the client.
  3. **Pydantic Secret Masking:** All sensitive configuration fields are typed as `pydantic.SecretStr`, ensuring that `repr()`, string casting, and config dumps display `**********`.
- **Contingency Plan:**
  1. Immediate log sanitization runbook to purge offending log streams from centralized Elasticsearch/CloudWatch storage.
  2. Incident response assessment to determine whether notification to the Office of the Data Protection Commissioner (ODPC) is legally mandated.
- **Owner:** Agent A06 (Security Review) & Agent A05 (Logging & Observability)
- **Trigger Conditions:** Detection of unmasked PII tokens in log monitoring pipelines.
- **Current Status:** Mitigated (Redaction filters and Pydantic SecretStr enforced). Post-mitigation Score: 3 (Likelihood: 1, Impact: 3, Level: Low).

---

#### Risk R-09: Unauthorized Access to Isolated Clinical Safeguarding Cases
- **Risk ID:** R-09
- **Category:** Clinical Safeguarding & Security
- **Description:** Standard platform administrators, customer support representatives, or unauthorized staff members view, export, or modify confidential child/vulnerable adult safeguarding reports or evidence files.
- **Pre-mitigation Severity:** Critical (Likelihood: 3, Impact: 5, Score: 15)
- **Impact:** Breach of legal child protection duty; compromise of ongoing police investigations; clinical trauma to victims; catastrophic reputational collapse.
- **Likelihood:** Moderate without rigid multi-layered authorization barriers.
- **Pre-mitigation Risk Level:** High
- **Mitigation Strategy:**
  1. **Strict PostgreSQL Row-Level Security:** Tables `safeguarding_cases` and `safeguarding_evidence` are locked down with `RESTRICTIVE` RLS policies. Access is strictly denied to all users, including general platform administrators. Access is permitted solely to users who have the role `safeguarding_officer` AND are actively assigned to that specific case in `safeguarding_assignments`.
  2. **No Superadmin Bypass:** In accordance with the Phase 5 baseline, `super_admin` possesses ZERO global bypass for safeguarding records.
  3. **Evidence Download Constraints:** Presigned download URLs for safeguarding evidence have a strict maximum TTL of 5 minutes (300 seconds).
  4. **Mandatory Sensitive Access Logging:** Every retrieval of a safeguarding record requires a typed access justification and is immutably logged to `sensitive_access_events`.
- **Contingency Plan:**
  1. Immediate administrative suspension of any account attempting unauthorized access to safeguarding endpoints.
  2. Automatic trigger of an urgent internal safeguarding alert to the Designated Safeguarding Lead (DSL).
- **Owner:** Agent A06 (Security Review) & Group F Lead
- **Trigger Conditions:** Any query to `safeguarding_cases` where the caller is not an active assigned officer.
- **Current Status:** Mitigated (RLS policies and sensitive access logging specified). Post-mitigation Score: 2 (Likelihood: 1, Impact: 2, Level: Low).

---

#### Risk R-10: Specification Drift or Contract Divergence Across Groups B–F
- **Risk ID:** R-10
- **Category:** Program Governance & Integration
- **Description:** Domain engineering teams (Groups B–F) introduce diverging interpretations, local contract modifications, or inconsistent REST conventions during Wave 2 implementation, resulting in integration failures during Wave 3 assembly.
- **Pre-mitigation Severity:** High (Likelihood: 4, Impact: 4, Score: 16)
- **Impact:** Delayed Wave 3 integration merges; expensive rework across multiple teams; incompatible event payloads; release gate rejection by Group G.
- **Likelihood:** High in a multi-agent parallel execution program without centralized governance.
- **Pre-mitigation Risk Level:** High
- **Mitigation Strategy:**
  1. Centralized governance: Agent 00 (Chief Architect) retains sole authority over interface standards, shared contracts, and integration gates.
  2. Group A publishes the definitive `group_b_f_dependency_and_integration_guide.md` providing end-to-end code recipes, typed interfaces, and mock fixtures for every shared contract.
  3. Group G (Independent QA) executes automated contract verification suites (`test_contract_compatibility.py`) checking OpenAPI schemas and event payloads against the frozen `shared_contract_catalogue.md`.
  4. Mandatory G1 consolidation gate: No domain group may begin code implementation until their domain specification is verified against Group A's published contracts.
- **Contingency Plan:**
  1. Wave 2 pause: If contract drift is detected, Agent 00 halts implementation on the diverging workstream until alignment is re-established.
  2. Group G defect escalation: Any interface mismatch is filed as a P1 blocking defect.
- **Owner:** Agent A00 (Group Lead) & Agent 00 (Chief Architect)
- **Trigger Conditions:** Contract verification test failure during pull request evaluation.
- **Current Status:** Mitigated (Contracts frozen, integration guides published). Post-mitigation Score: 3 (Likelihood: 1, Impact: 3, Level: Low).

---

### 5. Interfaces
- **Risk Reporting Protocol:** Standardized JSON telemetry schema for operational risk events:
  ```json
  {
    "risk_id": "R-02",
    "timestamp": "2026-11-10T15:30:00Z",
    "component": "psychhub_db.core.engine",
    "trigger_condition": "Connection checkin GUC non-empty",
    "action_taken": "connection_record.invalidate()",
    "severity": "CRITICAL",
    "correlation_id": "f47ac10b-58cc-4372-a567-0e02b2c3d479"
  }
  ```
- **Operational Metrics:** Prometheus metrics tracking risk mitigation health:
  - `psychhub_risk_triggers_total{risk_id="R-02"}`
  - `psychhub_outbox_lag_seconds`
  - `psychhub_pool_invalidated_connections_total`

### 6. Dependencies
- **Upstream:** Phase 5 Database Package (`psychhub_db`), PostgreSQL 16+ server engine, Cloudflare R2 API, Redis 7+ server.
- **Downstream:** Groups B, C, D, E, F (consumers of mitigations); Group G (independent verification).

### 7. Security
All risk mitigation strategies align with the Kenya Data Protection Act 2019, KMPDC E-Health Guidelines, and OWASP Top 10 API Security Risks (2023).

### 8. Failure Handling
When a trigger condition activates:
1. Automated containment (e.g., connection invalidation, outbox retry, request rejection with 409/429).
2. Telemetry emission to centralized logging with `CRITICAL` or `ERROR` level.
3. Notification dispatched to designated operational owner.
4. Post-mortem review within 24 hours to update risk score or mitigation strategy.

### 9. Testing
- Concurrency challenge tests simulating 100 simultaneous slot reservations (`test_concurrency_double_booking.py`).
- Connection pool sanitization verification simulating 1,000 rapid checkouts across alternating user contexts (`test_pool_sanitization.py`).
- Outbox fault-injection test disconnecting Redis during high-volume database commits (`test_outbox_resilience.py`).

### 10. Acceptance Criteria
- [x] All 10 risks (R-01 through R-10) are cataloged with complete metadata, owners, triggers, and contingency plans.
- [x] Likelihood and impact ratings are quantified before and after mitigation.
- [x] Every mitigation is mapped to a verified architectural invariant or automated test.
- [x] Zero unmitigated risks remain at Critical or High severity.

---

## Submodule 13.2: Architecture Decision Records (ADR-01 through ADR-08)

### 1. Objective
Provide the authoritative, immutable engineering rationale, context, evaluation of alternatives, consequences, and compliance rules for the eight governing architecture decisions of the PsychHub backend platform.

### 2. Scope
Formal Architecture Decision Records ADR-01 through ADR-08:
- ADR-01: Python FastAPI Modular Monolith (Rejecting Microservices)
- ADR-02: Direct Consumption of Standalone `psychhub_db` Package (Prohibiting Model Duplication)
- ADR-03: Cloudflare R2 S3-Compatible Private Storage with PostgreSQL Metadata Only
- ADR-04: ARQ (Async Redis Queue) + PostgreSQL Transactional Outbox Pattern
- ADR-05: Synchronous Session with AnyIO Threadpool Dispatch
- ADR-06: Default-Deny Authorization and RLS Context Alignment (No Safeguarding Bypass)
- ADR-07: Pydantic Settings with Strict Environment Isolation
- ADR-08: 8 Versioned Shared Contracts (`v1.0.0`) for Groups B–F

### 3. Architecture
Each Architecture Decision Record follows the standardized Michael Nygard format:
1. **Title & Status:** Canonical identifier and lifecycle state (`Approved / Invariant`).
2. **Context:** Technical, business, and operational drivers prompting the decision.
3. **Decision:** Explicit statement of the chosen architectural direction.
4. **Alternatives Considered:** Technical evaluation of rejected options with specific reasons for disqualification.
5. **Consequences (Positive, Negative, Neutral):** Anticipated operational, development, and architectural impacts.
6. **Invariants & Compliance Rules:** Strict boundaries enforced in code, CI/CD pipelines, and review gates.

---

### 4. Components: The 8 Architecture Decision Records

#### ADR-01: Python FastAPI Modular Monolith (Rejecting Microservices)
- **Status:** Approved / Permanent Invariant
- **Date:** 2026-11-10
- **Context:**
  PsychHub requires rapid development, strict data consistency across healthcare workflows (e.g. reserving a therapist slot and generating a payment obligation), shared security context, and lean operational overhead. A microservices architecture was proposed during early Phase 3 discussions.
- **Decision:**
  Adopt a **Python FastAPI Modular Monolith** architecture deployed as a single unified service. The application codebase is organized into isolated, cohesive domain modules inside `backend/app/modules/` (identity, professionals, marketplace, learning, engagements, bookings, payments, finance, administration, communication). All inter-module communication occurs via in-process service interfaces, shared typed contracts, or local domain events.
- **Alternatives Considered:**
  1. *Microservices (Independent Deployments per Domain):* Rejected. Introduces distributed transaction overhead (Sagas, 2PC), network latency, complex service meshes, operational deployment fragility, distributed failure modes, and massive difficulty in maintaining ACID integrity for double-entry financial ledger balances and GiST slot exclusion constraints.
  2. *Traditional Monolith (Unstructured Layered Django/Flask):* Rejected. Lacks strict module boundaries, leading to spaghetti dependencies, circular imports, and untyped ORM leakage across domain layers.
- **Consequences:**
  - *Positive:* Single deployable artifact; trivial local development on developer workstations; zero network serialization overhead for internal calls; atomic database transactions across module boundaries; unified logging, tracing, and security pipelines.
  - *Negative:* Requires disciplined module boundary enforcement to prevent tight coupling; requires horizontal scaling of the entire monolith rather than individual hot functions.
  - *Neutral:* Standardized dependency injection used to supply module interfaces.
- **Invariants & Compliance Rules:**
  - Direct database queries spanning multiple domain tables without going through proper repository interfaces or domain events are prohibited.
  - Distributing modules into independent network services or separate repositories is strictly forbidden.

---

#### ADR-02: Direct Consumption of Standalone `psychhub_db` Package (Prohibiting Model Duplication)
- **Status:** Approved / Permanent Invariant
- **Date:** 2026-11-10
- **Context:**
  Phase 5 delivered a production-ready, heavily verified database engineering package located in `database/` (`psychhub_db` v0.1.0) containing 85 SQLAlchemy 2.x declarative models, custom types (`StrictNumeric`, `Money`, `DateTimeRange`), Alembic migrations, and security policies. In some multi-team projects, backend developers recreate ORM models inside application folders, creating severe synchronization failures.
- **Decision:**
  The backend modular monolith must consume `psychhub_db` directly as a first-class internal library (`from psychhub_db.models...`, `from psychhub_db.core...`). Backend engineers are **strictly prohibited** from re-declaring ORM models or initializing a secondary Alembic migration environment in `backend/`.
- **Alternatives Considered:**
  1. *Duplicate Models in `backend/app/models/`:* Rejected. Guarantees schema drift, duplicates maintenance effort, breaks type consistency, and invalidates Phase 5 automated database verification tests.
  2. *Automatic Code Generation from DB Schema (sqlacodegen):* Rejected. Loses custom type decorators (`StrictNumeric`, `Money`), relationship configurations, and documentation docstrings.
- **Consequences:**
  - *Positive:* 100% schema consistency between database and application; single Alembic migration timeline; immediate reuse of pre-built pool listeners and RLS helpers.
  - *Negative:* Backend developers must install `database/` in editable mode (`pip install -e ../database`) during local development.
  - *Neutral:* Database schema alterations require an explicit, separately approved database engineering process.
- **Invariants & Compliance Rules:**
  - No `alembic init` or migration scripts inside `backend/`.
  - No subclasses of `DeclarativeBase` declared outside `database/src/psychhub_db`.
  - CI scanner rejects any PR introducing duplicate table definitions.

---

#### ADR-03: Cloudflare R2 S3-Compatible Private Storage with PostgreSQL Metadata Only
- **Status:** Approved / Permanent Invariant
- **Date:** 2026-11-10
- **Context:**
  The platform processes large binary files including professional credential PDFs, clinical intake questionnaires, high-resolution session video recordings, and safeguarding evidence. Storing binaries in PostgreSQL leads to database bloat, expensive backups, and connection exhaustion, while traditional AWS S3 incurs prohibitive egress fees. Legacy configuration templates contained references to Cloudinary.
- **Decision:**
  Standardize exclusively on **Cloudflare R2** via an S3-compatible abstraction layer (`IStorageProvider`). PostgreSQL stores strictly relational metadata (storage reference URI, file size, MIME type, SHA-256 checksum). All Cloudflare R2 buckets are private. Access is granted exclusively through short-lived presigned upload and download URLs generated after backend authorization. Cloudinary is deprecated and purged.
- **Alternatives Considered:**
  1. *PostgreSQL `BYTEA` Columns:* Rejected. Bloats database backups, degrades WAL replication performance, and exhausts database connection memory.
  2. *AWS S3 Standard:* Rejected. High data egress costs when streaming large session recordings (video/audio) and downloading large course materials.
  3. *Cloudinary:* Rejected. Legacy template leftover; unsuitable for HIPAA/DPA compliant private clinical evidence and safeguarding document storage.
- **Consequences:**
  - *Positive:* Zero data egress bandwidth fees; database remains lean and performant; fine-grained access control with tiered presigned URL TTLs.
  - *Negative:* Direct uploads require a two-phase commit pattern (request presigned URL -> upload to R2 -> notify backend to save metadata).
  - *Neutral:* Requires AWS SDK (`boto3` / `aioboto3`) configured with Cloudflare R2 endpoint URLs.
- **Invariants & Compliance Rules:**
  - No binary file data may be stored in PostgreSQL columns.
  - No Cloudflare R2 bucket may be made publicly readable.
  - Download presigned URLs must not exceed their designated tier TTL (5 min for safeguarding, 10 min for clinical, 15 min for recordings/credentials).

---

#### ADR-04: ARQ (Async Redis Queue) + PostgreSQL Transactional Outbox Pattern
- **Status:** Approved / Permanent Invariant
- **Date:** 2026-11-10
- **Context:**
  Background tasks (sending emails/SMS, video transcoding, Jibri recording ingestion, ledger reconciliation) must execute reliably without blocking HTTP request threads. Traditional setups suffer from the dual-write hazard (committing to DB but failing to enqueue to Redis, or vice-versa).
- **Decision:**
  Adopt **ARQ (Async Redis Queue)** as the primary background worker engine, combined with a **PostgreSQL Transactional Outbox Pattern** for all state-critical cross-domain events and notifications. Cross-module mutations write the business record and an `outbox_events` record within the same atomic database transaction. An ARQ worker polls and dispatches outbox events.
- **Alternatives Considered:**
  1. *Celery:* Rejected. Heavy footprint (~100MB/worker); fundamentally synchronous multiprocessing architecture that conflicts with async event loops; poor Windows developer workstation compatibility; complex configuration.
  2. *FastAPI BackgroundTasks:* Rejected. In-process tasks run inside the web server process; if the web server restarts or crashes, all enqueued tasks are permanently lost; lacks retry backoff, scheduling, and distributed workers.
  3. *Redis Queue (RQ):* Rejected. Uses `os.fork()` which fails on Windows; incompatible with modern Python `asyncio`.
- **Consequences:**
  - *Positive:* 100% native `asyncio` synergy with FastAPI; ultra-lightweight memory footprint (~30MB/worker); zero dual-write loss; seamless execution on Windows and Linux; native job deduplication via `job_id`.
  - *Negative:* Requires running an ARQ worker process alongside the FastAPI server; requires maintaining the `outbox_events` table and poller.
  - *Neutral:* Reuses the Redis instance already required for rate limiting.
- **Invariants & Compliance Rules:**
  - Cross-module business events must be written to `outbox_events` within the initiating transaction rather than dispatched fire-and-forget over the network.
  - All background job arguments must be JSON-serializable primitives (no raw ORM instances).

---

#### ADR-05: Synchronous Session with AnyIO Threadpool Dispatch
- **Status:** Approved / Permanent Invariant
- **Date:** 2026-11-10
- **Context:**
  SQLAlchemy 2.x supports both synchronous `Session` and asynchronous `AsyncSession`. While `AsyncSession` offers non-blocking I/O on async loops, it disables lazy loading, requires greenlet wrappers, introduces significant complexity when handling connection pool checkin hooks (`RESET ALL`), and complicates transaction-local RLS scoping.
- **Decision:**
  Standardize the primary database access pattern on **Synchronous SQLAlchemy `Session` via `QueuePool`**. FastAPI path operations are declared as `def` (standard synchronous functions) and automatically dispatched by FastAPI to worker threads via AnyIO (`anyio.to_thread.run_sync`). The session contract retains future-proof hooks for `AsyncSession` where streaming requires it.
- **Alternatives Considered:**
  1. *Pure AsyncSession Everywhere (`async def` with `await db.execute()`):* Rejected for baseline. AsyncSession introduces greenlet stack traces, complicates connection checkin sanitization listeners, breaks implicit relationship loading, and increases bug probability in domain teams.
  2. *Raw Psycopg 3 Async Connection Pool:* Rejected. Lacks ORM mapping, unit of work tracking, and model lifecycle management.
- **Consequences:**
  - *Positive:* Proven stability with `psychhub_db`; flawless connection pool sanitization on checkin; simple transaction management (`transaction_context`); transparent support for nested savepoints.
  - *Negative:* Requires OS worker threads; thread pool size must be tuned alongside database `pool_size`.
  - *Neutral:* Endpoints requiring non-blocking HTTP or external I/O can still be declared `async def` and execute synchronous DB calls via threadpool dispatch.
- **Invariants & Compliance Rules:**
  - Synchronous database calls must not be executed directly on the main asyncio event loop without thread offloading.
  - Standard route handlers interacting with the database must be declared as `def endpoint(db: Session = Depends(get_rls_db))`.

---

#### ADR-06: Default-Deny Authorization and RLS Context Alignment (No Safeguarding Bypass)
- **Status:** Approved / Permanent Invariant
- **Date:** 2026-11-10
- **Context:**
  PsychHub handles confidential mental health, clinical intake, and sensitive child safeguarding reports. Relying solely on application-level authorization decorators risks catastrophic data leakage if an endpoint route omits an authorization check. Furthermore, generic `superadmin` bypasses create severe insider threat risks.
- **Decision:**
  Enforce a **Two-Tiered Default-Deny Security Posture**:
  1. *Application Layer:* All API routes deny unauthenticated access by default unless explicitly decorated with `@public_route`. Role and permission dependencies (`require_roles`, `require_permissions`) enforce RBAC/ABAC at the route gateway.
  2. *Database Layer:* Sensitive tables (`safeguarding_cases`, `safeguarding_evidence`, `intake_responses`, `consent_records`, `credential_documents`) enforce PostgreSQL Row-Level Security (`FORCE ROW LEVEL SECURITY`). The connection context is established via `set_transaction_rls_context(session, user_id, role)`.
  3. *Zero Superadmin Bypass for Safeguarding:* In accordance with the Phase 5 baseline, `super_admin` possesses ZERO global bypass for safeguarding records. Access requires the role `safeguarding_officer` and an active case assignment in `safeguarding_assignments`.
- **Alternatives Considered:**
  1. *Application-Only Security (No DB RLS):* Rejected. A single omitted route guard or SQL injection flaw exposes the entire database.
  2. *Superadmin Global Bypass Policy:* Rejected. Violates healthcare safeguarding protocols and creates unacceptable compliance liability under the Kenya Data Protection Act 2019.
- **Consequences:**
  - *Positive:* Defense-in-depth; clinical and safeguarding records remain protected even if application code contains defects; full regulatory compliance.
  - *Negative:* Queries against RLS tables without an established context return empty sets; tests must simulate realistic authenticated user contexts.
  - *Neutral:* Unauthenticated routes use plain `get_db()`, while authenticated routes use `get_rls_db()`.
- **Invariants & Compliance Rules:**
  - No database policy may grant unconditional access to `safeguarding_cases`.
  - All authenticated endpoints must inject `AuthenticatedPrincipal` and use `get_rls_db`.

---

#### ADR-07: Pydantic Settings with Strict Environment Isolation
- **Status:** Approved / Permanent Invariant
- **Date:** 2026-11-10
- **Context:**
  Configuration errors, secret leakage in code repositories, and environment misconfigurations (e.g. running development settings in staging) represent major operational failure modes. Legacy configuration files (`backend.env`) contained template artifacts ("Butter Me Nau API", Cloudinary credentials).
- **Decision:**
  Manage all application configuration using **Pydantic Settings v2** (`AppSettings`), partitioned into typed, immutable slices (`DatabaseConfig`, `SecurityConfig`, `StorageConfig`, `WorkerConfig`). Configuration values are loaded strictly from the environment, validated at startup, and frozen (`frozen=True`). All secrets are typed as `pydantic.SecretStr` to prevent leakage in string casts, logs, or exceptions. Legacy naming artifacts are normalized to PsychHub standards.
- **Alternatives Considered:**
  1. *Raw `os.environ` / `python-dotenv`:* Rejected. Lacks type validation, type coercion, default enforcement, and secret masking.
  2. *JSON/YAML Config Files:* Rejected. Risks committing plain-text secrets into version control; violates 12-Factor App principles.
- **Consequences:**
  - *Positive:* Fail-fast startup if mandatory environment variables are missing; secrets masked automatically (`repr=False`); immutable runtime configuration.
  - *Negative:* Adding new configuration variables requires updating the Pydantic Settings schema.
  - *Neutral:* Dynamic platform runtime settings (e.g. maintenance banner) reside in the `platform_settings` database table, not application settings.
- **Invariants & Compliance Rules:**
  - No plain-text secrets in repository files or `.env.example`.
  - All secret fields must use `SecretStr`.
  - Application factory must fail startup immediately if required environment variables are invalid.

---

#### ADR-08: 8 Versioned Shared Contracts (`v1.0.0`) for Groups B–F
- **Status:** Approved / Permanent Invariant
- **Date:** 2026-11-10
- **Context:**
  Phase 6 executes across 6 parallel implementation groups (Groups A–F) plus Group G QA. Without clear, immutable contract boundaries published on Day 1 of Wave 2, downstream domain teams will create incompatible database sessions, inconsistent error envelopes, custom storage helpers, and fragmented event models.
- **Decision:**
  Group A publishes **8 Versioned Shared Contracts (`v1.0.0`)** in `app/core/contracts/` serving as the canonical interface baseline for Groups B–F:
  1. `contracts.database.session.v1` (`IDatabaseContext`)
  2. `contracts.auth.principal.v1` (`IAuthContext`)
  3. `contracts.api.response.v1` (`IApiResponseEnvelope`)
  4. `contracts.storage.provider.v1` (`IStorageProvider`)
  5. `contracts.events.audit.v1` (`IAuditEventEnvelope`)
  6. `contracts.events.domain.v1` (`IDomainEventEnvelope`)
  7. `contracts.jobs.background.v1` (`IBackgroundJobEngine`)
  8. `contracts.config.access.v1` (`IAppConfiguration`)
  All contracts are published with complete Pydantic schemas, typed Protocols, and mock dependency injectors.
- **Alternatives Considered:**
  1. *Ad-hoc Informal Agreements:* Rejected. Results in immediate cross-group blockers, breaking code merges, and integration chaos.
  2. *Post-Implementation Contract Extraction:* Rejected. Defeats the purpose of parallel multi-agent development.
- **Consequences:**
  - *Positive:* Downstream groups develop against stable, mockable interfaces; Group G writes contract verification suites immediately; zero implementation ambiguity.
  - *Negative:* Modifying contracts requires formal RFC review and Agent 00 sign-off.
  - *Neutral:* Contracts are versioned independently of domain business models.
- **Invariants & Compliance Rules:**
  - Contracts are frozen at `v1.0.0` for Wave 1 and Wave 2.
  - Domain groups must consume contracts via dependency injection or protocol imports, never bypassing them with custom utilities.

---

### 5. Interfaces
- **ADR Governance Protocol:** All ADRs are tracked in this register. Proposed amendments require an Architecture Decision Request submitted to Agent 00.
- **Programmatic Lint Enforcement:** Static analysis tools (`flake8-import-order`, `pytest-archon`, custom AST linters) enforce ADR invariants in CI/CD pipelines.

### 6. Dependencies
- FastAPI 0.111+, SQLAlchemy 2.0.30+, Psycopg 3.2+, Pydantic 2.7+, Redis 7+, AnyIO 4.4+, ARQ 0.25+.

### 7. Security
ADRs 02, 03, 06, and 07 directly implement the core security and data privacy mandates of the Kenya DPA 2019 and HIPAA security rules.

### 8. Failure Handling
If an implementation violates an approved ADR:
1. Automated CI build failure with an explicit ADR citation (e.g. `VIOLATION: ADR-02 Model Duplication Detected`).
2. Pull request blocked from merging.
3. Code author must refactor to comply with the ADR or submit a formal amendment to Agent 00.

### 9. Testing
- Automated architectural linting tests (`test_adr_compliance.py`) verifying:
  - Zero subclasses of `DeclarativeBase` in `backend/app/` (ADR-02).
  - All route handlers return `ApiResponse` or `PaginatedResponse` (ADR-08 / Contract 3).
  - Outbox table insertion occurs within domain transactions (ADR-04).
  - Presigned URL lifespans conform to security boundaries (ADR-03).

### 10. Acceptance Criteria
- [x] All 8 ADRs (ADR-01 through ADR-08) are fully documented with context, decisions, alternatives, and consequences.
- [x] Every ADR defines enforceable invariants and compliance rules.
- [x] No ADR leaves foundational architecture ambiguous.
- [x] ADRs are approved by Agent A00 and aligned with Agent 00 governance.

---

## Submodule 13.3: Register of Unresolved Product & Commercial Decisions

### 1. Objective
Identify, analyze, and safely isolate unresolved commercial, clinical, and regulatory policy decisions. This register ensures that engineering specifications provide clear architectural guardrails and configurable abstractions, preventing hardcoded assumptions in application code while awaiting formal executive or statutory determination.

### 2. Scope
Documentation and architectural isolation for six open product decisions:
- Decision 1: Commercial Subscription Tariffs & Billing Frequencies
- Decision 2: Platform Commission Rates on Sessions & Programmes
- Decision 3: Minor Age Verification & Under-13 Statutory Guardian Consent Boundary
- Decision 4: Synchronous vs. Asynchronous Antivirus Scanning Vendor
- Decision 5: Client-Professional Relationship Binding Event Lifecycle
- Decision 6: Professional Practice Authorization Suspension vs. Account Deactivation Decoupling

### 3. Architecture
To prevent product policy changes from causing breaking code rewrites, PsychHub employs **Policy Encapsulation & Configuration Decoupling**:

```
┌──────────────────────────────────────────────────────────────┐
│                  Application Business Logic                  │
└──────────────────────────────┬───────────────────────────────┘
                               │ Reads Policy at Runtime
                               ▼
┌──────────────────────────────────────────────────────────────┐
│ Policy Decoupling Layer                                      │
│                                                              │
│ - Pydantic Configuration / Database Settings Store           │
│ - Domain Event Subscriptions (Pluggable Event Handlers)      │
│ - Provider Interface Adapters (Strategy Pattern)             │
└──────────────────────────────┬───────────────────────────────┘
                               │
            ┌──────────────────┴──────────────────┐
            ▼                                     ▼
┌──────────────────────────────┐    ┌──────────────────────────┐
│ Default Recommended Posture  │    │ Future Policy Override   │
│ (Active Baseline in Wave 1)  │    │ (Zero Code Rewrites)     │
└──────────────────────────────┘    └──────────────────────────┘
```

---

### 4. Components: Catalog of Unresolved Decisions

#### Decision 1: Commercial Subscription Tariffs & Billing Frequencies
- **Decision ID:** DEC-01
- **Domain:** Commercial & Finance (Group E / BE-WS10)
- **Problem Statement:**
  Early Phase 3 strategy documents proposed a fixed commercial subscription tariff of KES 1,000 monthly / KES 10,000 annual for professional platform access. However, Phase 5 database seed scripts contain illustrative baseline figures, and executive commercial leadership has debated introducing tiered professional tiers (e.g. Basic, Pro, Clinic) and quarterly billing cycles.
- **Competing Options:**
  - *Option A:* Hardcode KES 1,000 monthly / KES 10,000 annual directly into subscription billing code.
  - *Option B:* Model subscription plans dynamically in database tables (`subscription_plans`, `subscription_prices`) with configuration-driven tariff defaults.
- **Impact Analysis:**
  Hardcoding tariffs in application code requires code deployments and database schema updates whenever pricing changes. Dynamic modeling allows commercial operations to adjust tariffs without engineering intervention.
- **Architectural Guardrail & Encapsulation:**
  - Group A's Contract 8 (`IAppConfiguration`) and Group E's database schema represent subscriptions dynamically via `plan_code`, `currency`, `amount`, and `billing_interval`.
  - Application code must never hardcode integer amounts for subscription fees.
- **Recommended Default Posture:**
  Adopt Option B. Configure default baseline tariffs (KES 1,000 monthly, KES 10,000 annual) in database seed records and configuration defaults, allowing instant runtime customization.

---

#### Decision 2: Platform Commission Rates on Sessions & Programmes
- **Decision ID:** DEC-02
- **Domain:** Finance & Ledger (Group E / BE-WS10, BE-WS11)
- **Problem Statement:**
  The platform charges a commission on professional clinical sessions and educational programme sales. Proposals range between a flat 10% commission, a graduated commission based on monthly booking volume (e.g. 15% for first 20 sessions, 10% thereafter), and differential rates for video sessions vs. asynchronous learning courses.
- **Competing Options:**
  - *Option A:* Hardcode a flat 10% commission multiplier (`Decimal("0.10")`) in ledger allocation calculations.
  - *Option B:* Implement a strategy-based `CommissionCalculatorProtocol` that loads commission rules from the `platform_settings` store or professional contract agreements.
- **Impact Analysis:**
  Financial ledger entries are immutable once posted. Calculating incorrect commission rates corrupts ledger allocations and requires complex manual contra-adjustments.
- **Architectural Guardrail & Encapsulation:**
  - The double-entry ledger engine in Group E must decouple fee calculation from journal entry posting.
  - The commission calculation interface accepts `(service_type, gross_amount, professional_id)` and returns a structured breakdown `(net_professional, platform_commission, tax_withheld)`.
- **Recommended Default Posture:**
  Implement Option B with a default flat 10% commission rule loaded from configuration, ready to support tiered rules when commercial terms are formalized.

---

#### Decision 3: Minor Age Verification & Under-13 Statutory Guardian Consent Boundary
- **Decision ID:** DEC-03
- **Domain:** Identity, Legal & Clinical Intake (Group B & Group D / BE-WS02, BE-WS07)
- **Problem Statement:**
  Under the Kenya Data Protection Act 2019 and the Children Act 2022, processing personal data of children requires verified parental or legal guardian consent. Specific ambiguity exists regarding the under-13 age verification protocol: whether under-13 users are entirely prohibited from independent account creation, or allowed under a strictly verified co-signed guardian account. Furthermore, the operational age threshold for independent tele-counseling (13 vs. 16 vs. 18 years) is under regulatory advisement with the KMPDC.
- **Competing Options:**
  - *Option A:* Complete platform prohibition for any user under age 13; users aged 13–17 require digital guardian consent before booking.
  - *Option B:* Allow registration from age 13+ independently, but block all under-18 users from scheduling clinical consultations without an active guardian relationship.
  - *Option C:* Dynamic age-tier evaluation (`under_13`, `minor_13_17`, `adult_18_plus`) requiring physical or OTP-verified guardian national ID for under-13 onboarding.
- **Impact Analysis:**
  Failing to enforce proper guardian verification for under-13 children constitutes a criminal breach of Section 33 of the Kenya DPA 2019. Overly rigid blocks may prevent vulnerable minors in distress from finding accredited emergency resources.
- **Architectural Guardrail & Encapsulation:**
  - Contract 2 (`AuthenticatedPrincipal`) exposes `age_bracket` (`child_under_13`, `minor_13_17`, `adult`) and optional `date_of_birth` rather than a boolean `is_minor`.
  - Group D clinical intake workflows enforce consent collection based on a configurable age policy evaluator (`IConsentPolicyEvaluator`).
- **Recommended Default Posture:**
  Adopt Option C with strict default protection: under-13 users cannot book 1-on-1 consultations without a verified guardian profile link; users aged 13–17 require electronic guardian consent; users 18+ have full independent access.

---

#### Decision 4: Synchronous vs. Asynchronous Antivirus Scanning Vendor
- **Decision ID:** DEC-04
- **Domain:** Storage & Security (Group A / BE-WS01, BE-WS13)
- **Problem Statement:**
  Files uploaded to Cloudflare R2 (credential PDFs, intake attachments, safeguarding evidence) must be scanned for malware and malicious macros. Cloudflare R2 does not execute synchronous virus scanning on presigned S3 PUT requests. A decision is pending on whether to integrate an open-source ClamAV daemon running in a container or utilize a commercial scanning API (e.g. VirusTotal, AWS GuardDuty, or Cloudflare Malware Scanning).
- **Competing Options:**
  - *Option A:* Containerized ClamAV worker deployed in the internal Docker/Kubernetes network.
  - *Option B:* Third-party SaaS API (VirusTotal / MetaDefender) called asynchronously.
- **Impact Analysis:**
  Synchronous scanning in HTTP upload handlers blocks client requests and exhausts threadpools. Asynchronous scanning requires an intermediate `pending_scan` object lifecycle state.
- **Architectural Guardrail & Encapsulation:**
  - Group A specifies an asynchronous state machine for uploaded files: `pending_scan` -> `available` or `quarantined`.
  - The storage abstraction (`IStorageProvider`) dispatches a generic background scan job (`jobs.scan_object`), abstracting the underlying scanning engine behind an `IAntivirusScanner` interface.
- **Recommended Default Posture:**
  Adopt an asynchronous containerized ClamAV worker for development and staging (zero external API cost), with a pluggable adapter ready to swap in a commercial SaaS API for production.

---

#### Decision 5: Client-Professional Relationship Binding Event Lifecycle
- **Decision ID:** DEC-05
- **Domain:** Engagements & Clinical Governance (Group D / BE-WS07, BE-WS08)
- **Problem Statement:**
  A formal `client_professional_relationships` record establishes legal therapeutic privilege and governs RLS visibility into clinical intake forms. Clinical stakeholders differ on when the relationship formally commences: upon client payment/booking confirmation (`booking.session.confirmed`) or only upon the professional explicitly accepting the client relationship or completing the initial intake session.
- **Competing Options:**
  - *Option A:* Relationship auto-created upon booking confirmation.
  - *Option B:* Relationship created in `pending_acceptance` state upon booking, requiring explicit therapist acceptance.
  - *Option C:* Relationship created upon conclusion of the first consultation session.
- **Impact Analysis:**
  If the relationship is created prematurely, an unverified therapist gains RLS access to client intake forms before agreeing to take the case. If delayed until session completion, the therapist cannot review intake questionnaires prior to the first session.
- **Architectural Guardrail & Encapsulation:**
  - Handled via Contract 6 Domain Events: Group D subscribes to `booking.session.confirmed` and manages relationship states (`requested`, `active`, `completed`, `terminated`).
  - Row-Level Security on `intake_responses` checks `rel.status = 'active'`, preventing access if the relationship is pending.
- **Recommended Default Posture:**
  Adopt Option B. The relationship record is created in `pending_intake_review` upon booking confirmation, granting the therapist read-only access to intake data, and transitions to `active` upon session commencement.

---

#### Decision 6: Professional Practice Authorization Suspension vs. Account Invalidation Decoupling
- **Decision ID:** DEC-06
- **Domain:** Administration & Professionals (Group B & Group F / BE-WS03, BE-WS12)
- **Problem Statement:**
  When a therapist's regulatory practicing license lapses or is placed under investigation by the Kenya Medical Practitioners and Dentists Council (KMPDC), their practice authorization must be revoked. However, stakeholders debated whether their central user account (`users`) should be suspended entirely or decoupled so they can continue accessing learning materials or support.
- **Competing Options:**
  - *Option A:* Suspend the user account (`user.account_status = 'suspended'`), instantly revoking all platform login privileges.
  - *Option B:* Decouple practice authorization (`professional_authorizations.is_active = FALSE`) from user account status, preventing service bookings while allowing the individual to log in as a standard user.
- **Impact Analysis:**
  Option A blocks therapists from viewing their historical tax earnings or submitting regulatory appeal documents. Option B maintains safe separation of concerns.
- **Architectural Guardrail & Encapsulation:**
  - The Phase 5 database models explicitly separate `users.account_status` from `professional_authorizations.is_active` and `professional_profiles.is_published`.
  - Contract 2 (`AuthenticatedPrincipal`) exposes both `account_status` and `is_verified_professional`, allowing endpoints to restrict clinical actions without invalidating user sessions.
- **Recommended Default Posture:**
  Adopt Option B. Regulatory license expiration suspends practice authorization (`is_active = false`) and unpublishes public directory listings, while account-level suspension is reserved for active security or fraud violations.

---

### 5. Interfaces
- **Policy Configuration Schema:** Pydantic schema for dynamic platform settings:
  ```python
  class PlatformCommercialPolicy(BaseModel):
      default_monthly_subscription_kes: Decimal = Decimal("1000.00")
      default_annual_subscription_kes: Decimal = Decimal("10000.00")
      flat_session_commission_rate: Decimal = Decimal("0.10")
      flat_programme_commission_rate: Decimal = Decimal("0.10")
      minor_guardian_consent_age_threshold: int = 18
      under_13_booking_prohibited: bool = True
      antivirus_scanner_mode: str = "clamav_async"
  ```

### 6. Dependencies
- Groups B, D, E, F (domain consumers of policies); `platform_settings` table in `psychhub_db`.

### 7. Security
All dynamic policy overrides require `super_admin` or `compliance_officer` credentials and are immutably logged to `audit_events` with actor attribution.

### 8. Failure Handling
If dynamic settings cannot be loaded from the database:
- System safely falls back to hardcoded conservative defaults (e.g. highest age threshold 18, under-13 booking prohibited, flat 10% commission, strict antivirus quarantine).

### 9. Testing
- Parametric unit tests verifying that business logic executes correctly across alternative configuration values (`test_policy_configuration_matrix.py`).

### 10. Acceptance Criteria
- [x] All six unresolved decisions are fully documented with impact analysis and recommended postures.
- [x] Every decision is isolated behind configuration settings or domain event contracts.
- [x] Zero unauthorized commercial or clinical defaults are hardcoded in application code.
- [x] Architecture preserves complete flexibility for executive leadership to finalize policies prior to Wave 3.
