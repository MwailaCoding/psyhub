Execute as G00, the independent Quality Assurance and Release Verification Lead for PsychHub Phase 6 Batch 2, coordinating specialist responsibilities internally (G01–G07) to independently verify whether the Batch 2 implementation delivered by Group D (Wave 7 Live Sessions) and Group F (Wave 8 Administration and Operations) is technically correct, secure, integrated, compliant with approved requirements, sufficiently tested, and ready for release against governing document `PH-P6-B2-MASTER-001_Approved.pdf`.

Working directory: c:\Users\Ledisha\Desktop\PsychHub
Integrity mode: demo
The team must NOT: directly modify or patch implementation code in Group D or Group F modules instead of logging findings in the defect register.

## Reference Material & Governing Documents
- Governing document: `PH-P6-B2-MASTER-001_Approved.pdf` (locate across local workspace; if absent, document its absence as an explicit release condition/blocker per governing instructions).
- Batch 1 closure reports and integration records in `docs/closure/`.
- Group D consolidated handoff (`GROUP_D_FINAL_HANDOFF_REPORT.md` and Wave 7 live session deliverables).
- Group F consolidated specifications and handoffs in `docs/specifications/wave1_group_f/`.
- Target codebase: Audit the current local workspace files in `c:\Users\Ledisha\Desktop\PsychHub`.

## Requirements

### R1. Initial Repository and Dependency Audit
- Establish the actual system state before executing tests by inspecting FastAPI application lifecycle, Next.js frontend structure, PostgreSQL schema and SQLAlchemy models, independent `database/` package, Alembic migration history, Group A foundation, Group B identity/RBAC, Group C marketplace, Group D bookings/sessions, Group E finance, Group F administration, workers, outbox, and R2 storage abstraction.
- Verify the Batch 1 `outbox_events` migration condition; establish whether formal migration exists and is applied.
- Produce a dependency and integration map identifying existing components, newly implemented components, shared dependencies, missing integrations, contract mismatches, unresolved Batch 1 conditions, and release blockers.

### R2. G01 — API and Contract Verification
- Verify Group D and Group F route registration, schemas, authentication, authorization, status codes, validation, error responses, pagination, filtering, idempotency, OpenAPI documentation, and frontend-to-backend integration.
- Test that protected endpoints reject unauthenticated requests, unauthorized access is blocked, administrative endpoints enforce server-side permissions, invalid payloads are rejected, error responses do not leak secrets or internal info, and Group D and Group F introduce no conflicting routes or incompatible schemas.
- Deliver an API verification matrix identifying duplicated endpoints, inconsistent response structures, undocumented APIs, and missing authorization checks.

### R3. G02 — Database and Migration Verification
- Independently verify SQLAlchemy model registration, schema ownership, foreign keys, unique constraints, check constraints, indexes, transaction boundaries, cascading behavior, audit relationships, migration ordering, and upgrade/downgrade behavior.
- Verify that Group F reuses existing Group A and Group B infrastructure instead of creating duplicate identity, audit, storage, or event systems.
- Run migration checks against a clean database and representative existing schema; confirm single-root history, correct ordering, rollback behavior, and that existing data is not silently destroyed.
- Deliver a database and migration verification report.

### R4. G03 — End-to-End Application Verification
- Test complete user and administrator workflows across integrated applications.
- Group D Live Sessions: Verify meeting provisioning for eligible confirmed bookings, rejection of ineligible bookings, credential/token protection, join/leave event handling, callback idempotency, separation of meeting/appointment/session/attendance lifecycles, clinical session verification workflow, and recording strictly disabled unless APP-04 and applicable consent are approved. Inspect actual Jitsi/Jibri integration and deployment configuration.
- Group F Administration & Operations: Verify authorized staff console access, server-side RBAC, role assignment/revocation, moderation queues, support ticketing, safeguarding case isolation from ordinary support, notification generation from source domain events without duplicate deliveries, audit event generation for sensitive actions, privacy request review/fulfillment, legal hold deletion prevention, and authorized data exports.
- Deliver an end-to-end workflow matrix with pass/fail results and reproducible evidence.

### R5. G04 — Financial and Entitlement Boundary Verification
- Verify boundaries between Group E financial services and Groups C, D, and F.
- Verify that Group F cannot independently create payment settlements, administrative actions cannot silently alter ledger balances, moderation decisions do not create financial entitlements, booking confirmation is not treated as payment settlement, payment success is not inferred from frontend redirects, duplicate payment events do not produce duplicate allocations, and refunds follow authoritative financial state.
- Inspect actual Batch 1 Group E implementation status; document every dependency preventing end-to-end financial verification.

### R6. G05 — Concurrency, Reliability, and Failure Recovery
- Test application under realistic failure and concurrency conditions: concurrent/duplicate booking attempts, duplicate webhook/callback delivery, concurrent administrative updates, notification retries, worker interruption/restart, failed meeting provisioning, transaction rollback, outbox recovery, repeated privacy requests, concurrent moderation, and temporary R2/Jitsi service unavailability.
- Verify retries are safe, state transitions remain consistent, failures leave recoverable records, and identify race conditions, deadlocks, lost updates, or unbounded retries.

### R7. G06 — Security, Privacy, and Safeguarding Verification
- Identity & Authorization: Verify server-side authentication, default-deny authorization, least privilege, role separation, session security, session revocation after staff suspension/deactivation, and protection against horizontal/vertical privilege escalation.
- Safeguarding: Verify restricted safeguarding case access, complete isolation from ordinary support tickets, audit coverage, and zero exposure of confidential clinical details.
- Privacy & Audit: Verify sensitive data is omitted from logs and notification payloads, private storage access is restricted, exports are audited, legal holds are respected, and audit integrity guarantees are evaluated without false immutability claims.
- Application Security: Test for broken access control, IDOR, injection, XSS, CSRF, insecure file access, secret leakage, and excessive information disclosure.

### R8. G07 — Performance and Release Readiness
- Verify application startup/shutdown, database connection handling, worker startup/recovery, health/readiness checks, configuration validation, secret management, logging/error reporting, storage availability, and external dependency handling.
- Execute tests against the local test harness, SQLite/PostgreSQL test databases, and local test fixtures / mock adapters where live third-party cloud infrastructure is unprovisioned, documenting the distinction between mocked integration and live production readiness.
- Produce a release-readiness checklist identifying outstanding operational requirements.

### R9. Governance and Approval Gates (APP-01 through APP-05)
- Independently verify the status of all five approval gates without manufacturing evidence or inferring approval from implementation:
  - APP-01 (Clinical Governance relationship-creation trigger): Block unapproved relationship creation.
  - APP-02 (Commercial approval for tariffs, commissions, payouts): Treat unapproved commercial values as inactive baseline/defaults.
  - APP-03 (Legal adolescent consent requirements): Keep affected functionality restricted.
  - APP-04 (DPO approval for recording, retention, access, deletion): Recording remains strictly disabled without approval.
  - APP-05 (Architecture and repository ratification): Verify against approved Batch 1 and Batch 2 architectural decisions.
- For every gate, report approval status, evidence available, affected components, implemented restrictions, and remaining release implications.

### R10. Defect Classification, Release Verdict, and Consolidated Handoff Report
- Execute test suites across all 20 minimum verification areas; never count a test as passing if skipped, mocked, not executed, or blocked.
- Classify defects by severity (Critical, High, Medium, Low, Informational) with unique finding IDs, reproduction steps, expected/actual behavior, evidence, and remediation recommendations. Do not silently fix Group D or Group F implementation defects.
- Render exactly one final release verdict: PASS, PASS WITH CONDITIONS, or FAIL based on defined criteria.
- Produce one consolidated Group G handoff document titled `PH-P6-B2-G00-INDEPENDENT-QA-AND-RELEASE-REPORT` containing all 21 mandatory sections.

## Acceptance Criteria

### Audit & Verification Execution
- [ ] Initial repository audit and dependency map are completed across FastAPI, Next.js, PostgreSQL/SQLAlchemy, `database/` package, Alembic migrations, workers, and outbox.
- [ ] Group D and Group F API contracts, route registrations, schemas, authentication, and authorization are verified and recorded in an API verification matrix.
- [ ] Database schema, constraints, indexes, single-root migration history, and rollback safety are verified on a clean database and documented.
- [ ] End-to-end workflows for Group D (meeting provisioning, token protection, callback idempotency, session verification, recording restrictions) and Group F (RBAC, moderation queues, support ticketing, safeguarding isolation, notifications, privacy requests, legal holds) are tested with pass/fail evidence.
- [ ] Financial boundaries between Group E and Groups C, D, and F are validated; Group F cannot alter ledger balances or create settlements.
- [ ] Concurrency and failure recovery testing covers duplicate bookings, duplicate webhooks, worker restarts, transaction rollbacks, and outbox recovery.
- [ ] Security, privacy, and safeguarding review confirms default-deny RBAC, safeguarding case isolation, credential protection, and lack of sensitive log leakage.
- [ ] Deployment and release readiness assesses startup/shutdown, health checks, configuration, secrets, and environment dependencies.

### Governance Approval Gates
- [ ] Status of APP-01 through APP-05 is independently verified with evidence; unapproved capabilities (relationship creation, unapproved commercial rates, adolescent flows, video recording) are confirmed restricted/disabled.

### Evidence & Reporting
- [ ] All 20 mandatory verification areas are assessed with actual commands, outputs, pass/fail/blocked status, and environment classifications without fabricated results.
- [ ] All identified defects are documented in a Defect Register with unique IDs, severity, affected component, evidence, and remediation without silent code patching.
- [ ] Exactly one defensible verdict (PASS, PASS WITH CONDITIONS, or FAIL) is rendered with complete justification.
- [ ] One consolidated report `PH-P6-B2-G00-INDEPENDENT-QA-AND-RELEASE-REPORT` containing all 21 required sections is delivered.
