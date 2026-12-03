# Plan: PsychHub Phase 6 Batch 2 Independent QA & Release Verification (G00)

## Document Reference: `PH-P6-B2-G00-MASTER-PLAN`
## Governing Document: `PH-P6-B2-MASTER-001_Approved.pdf` (Version 1.0, 11 Nov 2026)

---

## 1. Objectives & Mandate
Independently verify whether the Batch 2 implementation delivered by Group D (Wave 7 Live Sessions) and Group F (Wave 8 Administration and Operations) is technically correct, secure, integrated, compliant with approved requirements, sufficiently tested, and ready for release against governing document `PH-P6-B2-MASTER-001_Approved.pdf`.

### Non-Negotiable Operational Constraints:
1. The team must NOT directly modify or patch implementation code in Group D or Group F modules; all defects must be recorded in the Defect Register.
2. Re-use completed survey artifacts on disk (`spec_miner_g00_governance`, `explorer_g00_test_catalog`, `docs/closure/`, `docs/qa/`).
3. Execute actual test suites locally; never mark mocked or unexecuted tests as passing live integration tests.
4. Independent verification across all 20 minimum verification areas (VA-01 through VA-20).
5. Comprehensive audit of approval gates APP-01 through APP-05.
6. Deliver one consolidated report `PH-P6-B2-G00-INDEPENDENT-QA-AND-RELEASE-REPORT` with all 21 required sections and exactly one defensible verdict.

---

## 2. Verification Workstreams & Milestone Decomposition

### Milestone 1: Initial Repository State, Dependency Map & Test Execution Baseline
- **Focus**: R1, VA-01, VA-02, VA-03, VA-04.
- **Roles**: G07 (Repo & Test Lead), G02 (Database Specialist).
- **Deliverables**: Complete dependency and integration map; test catalog assessment; physical `outbox_events` migration verification; execution of baseline test suites.

### Milestone 2: API Contracts, Database Invariants & Migrations Verification
- **Focus**: R2, R3, VA-02, VA-03, VA-04, VA-05, VA-06, VA-08, VA-14, VA-18.
- **Roles**: G01 (API Contract Specialist), G02 (Database & Migration Specialist).
- **Deliverables**: API contract verification matrix for Group D and Group F routes, parameters, schemas, and error responses; database schema & migration report covering single-root Alembic history and rollback safety.

### Milestone 3: End-to-End Workflows, Live Sessions, Admin Operations & Financial Boundaries
- **Focus**: R4, R5, VA-09, VA-10, VA-11, VA-12, VA-13, VA-15, VA-19.
- **Roles**: G03 (E2E & Operations Specialist), G04 (Financial Boundary Specialist).
- **Deliverables**: End-to-end workflow verification matrix (Group D live sessions, Jitsi/Jibri, recording restrictions; Group F administration, moderation, support, safeguarding, notifications); financial boundary verification report documenting Group E ledger immutability and lack of administrative payment authorities.

### Milestone 4: Concurrency, Failure Recovery, Security & Safeguarding Verification
- **Focus**: R6, R7, VA-07, VA-14, VA-16, VA-17, VA-18, VA-20.
- **Roles**: G05 (Concurrency Specialist), G06 (Security & Safeguarding Specialist).
- **Deliverables**: Concurrency & resilience report (GiST exclusion double-booking prevention, webhook replay, worker restart, outbox recovery); security and safeguarding audit (server-side RBAC, air-gapped safeguarding RLS, secret scrubbing, legal hold override).

### Milestone 5: Governance Gates (APP-01..05), Defect Register & Consolidated Release Report
- **Focus**: R8, R9, R10, All VA-01..20.
- **Roles**: G00 Lead, G07 Release Specialist, Forensic Auditor.
- **Deliverables**: Independent verification of APP-01 through APP-05; comprehensive Defect Register with standard severity levels; release readiness checklist; consolidated report `PH-P6-B2-G00-INDEPENDENT-QA-AND-RELEASE-REPORT` with all 21 mandatory sections and final release verdict.

### Milestone 6: Multi-Agent Review, Adversarial Stress Testing & Audit Certification
- **Focus**: Reviewer, Challenger, and Forensic Auditor verification.
- **Roles**: 2 Reviewers (`teamwork_reviewer`), 2 Challengers (`teamwork_challenger`), 1 Forensic Auditor (`teamwork_auditor`).
- **Deliverables**: Comprehensive review verdicts, challenge assessments, clean forensic audit report verifying genuine verification and zero cheating.
