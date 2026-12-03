# Group G — BE-WS14 Independent QA, Integration & Acceptance
## Wave 1 Consolidated Deliverables Package

**Governing Body:** Independent Assurance Team (Group G: Agents G00–G07)  
**Program:** PsychHub Phase 6 Backend Engineering Programme  
**Target Recipient:** Agent 00 — Chief Architect & Backend Engineering Lead  
**Workstream:** BE-WS14 — Backend Integration, QA & Acceptance  
**Status:** Approved Wave 1 Baseline  

---

## 1. Executive Summary & Quality Mandate

Group G operates as the autonomous, independent quality assurance and verification authority for the PsychHub Phase 6 Backend Engineering programme. Group G holds an independent QA authority and unilateral veto power over code pull requests, architectural schema modifications, and deployment pipeline execution across Groups A through F.

In accordance with Wave 1 requirements, all 15 required engineering specifications, test architectures, and verification matrices have been formally authored and published in `docs/qa/`.

### Non-Negotiable Core Tenets:
1. **Absolute Independence:** Group G does not own the implementation code it verifies. Self-certification by Groups A–F is strictly prohibited.
2. **Native PostgreSQL Verification:** SQLite tests cannot and will not be accepted as proof of PostgreSQL behavior. Row-Level Security (RLS), GiST temporal exclusion constraints, database triggers, and transaction-local context (`app.current_user_id`) must be verified against native PostgreSQL 18.
3. **Financial Invariant Guarantees:** Double-entry ledger balance ($\sum \text{Debits} \equiv \sum \text{Credits}$), zero negative balances, strictly immutable transaction records, and 4-tier Daraja M-Pesa webhook idempotency.
4. **Zero-Trust Clinical & Safeguarding Isolation:** Air-gapped isolation of safeguarding cases, cryptographic URL authorization for Cloudflare R2 objects, and complete audit trail completeness.

---

## 2. Deliverables Register

| # | Deliverable Title | File Path | Focus & Core Invariants |
|:---|:---|:---|:---|
| **01** | **BE-WS14 QA & Acceptance Specification** | [`01_be_ws14_qa_and_acceptance_specification.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/qa/01_be_ws14_qa_and_acceptance_specification.md) | Quality governance, mandate, zero-defect policy (P1/P2), verification gates G1–G6, and role allocations (G00–G07). |
| **02** | **Master Test Strategy** | [`02_master_test_strategy.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/qa/02_master_test_strategy.md) | Multi-tier test pyramid (Unit, API, DB Integration, Contract, E2E, Security, Perf, Regression), environments, and tooling. |
| **03** | **Test Architecture Diagram** | [`03_test_architecture_diagram.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/qa/03_test_architecture_diagram.md) | Complete ASCII & Mermaid architectural topology, isolation boundaries, testcontainer orchestration, and CI/CD pipelines. |
| **04** | **API Contract Test Strategy** | [`04_api_contract_test_strategy.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/qa/04_api_contract_test_strategy.md) | OpenAPI 3.1.0 validation, Schemathesis fuzzing, RFC 7807 error envelopes, backward compatibility, and Pact consumer-driven tests. |
| **05** | **PostgreSQL Verification Matrix** | [`05_postgresql_verification_matrix.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/qa/05_postgresql_verification_matrix.md) | Native PostgreSQL 18 verification: RLS bypass assertions, GiST temporal exclusion constraints, triggers, session variables, and roles. |
| **06** | **Cross-Module Workflow Test Catalogue** | [`06_cross_module_workflow_test_catalogue.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/qa/06_cross_module_workflow_test_catalogue.md) | End-to-end multi-step test specifications across all 15 core business workflows from onboarding to DSRs. |
| **07** | **Security & Privacy Test Matrix** | [`07_security_and_privacy_test_matrix.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/qa/07_security_and_privacy_test_matrix.md) | BOLA/IDOR assertions, vertical/horizontal privilege escalation, RLS omissions, safeguarding isolation, and legal hold locks. |
| **08** | **Financial Integrity Test Matrix** | [`08_financial_integrity_test_matrix.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/qa/08_financial_integrity_test_matrix.md) | 4-tier payment idempotency, ledger conservation, zero-deletion rules, refund ceilings, and payout reconciliation. |
| **09** | **Concurrency Test Matrix** | [`09_concurrency_test_matrix.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/qa/09_concurrency_test_matrix.md) | Race conditions in slot reservations (GiST vs `SELECT FOR UPDATE`), duplicate webhook callbacks, and wallet debit contention. |
| **10** | **Performance & Reliability Strategy** | [`10_performance_and_reliability_test_strategy.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/qa/10_performance_and_reliability_test_strategy.md) | Latency percentiles (p95/p99), Locust/k6 load profiles, connection pool exhaustion, Redis/storage outage recovery, and health checks. |
| **11** | **Defect Severity & Escalation Rules** | [`11_defect_severity_and_escalation_rules.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/qa/11_defect_severity_and_escalation_rules.md) | P1–P4 severity taxonomy, evidence standards, SLA response/resolution windows, escalation matrix, and blocker veto procedures. |
| **12** | **Independent Acceptance Checklist** | [`12_independent_acceptance_checklist.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/qa/12_independent_acceptance_checklist.md) | Mandatory sign-off criteria for milestone gates G1 through G6. Prohibits approval on happy-path or mocked integrations. |
| **13** | **Group A–F Test Dependency Register** | [`13_group_a_f_test_dependency_register.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/qa/13_group_a_f_test_dependency_register.md) | Exhaustive dependency mapping across Groups A through F, detailing test prerequisites, mock boundaries, and verified live gates. |
| **14** | **G5 Backend Acceptance Report Template**| [`14_g5_backend_acceptance_report_template.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/qa/14_g5_backend_acceptance_report_template.md) | Formal artifact template for Gate G5 Backend Acceptance certification, summarizing test telemetry and defect status. |
| **15** | **G6 Frontend Readiness Checklist** | [`15_g6_frontend_readiness_checklist.md`](file:///c:/Users/Ledisha/Desktop/PsychHub/docs/qa/15_g6_frontend_readiness_checklist.md) | Readiness verification for frontend handoff (Gate G6), covering contract freeze, mock servers, error predictability, and auth lifecycles. |

---

## 3. Agent Responsibilities & Allocation (Group G)

- **Agent G00 — Independent QA Lead:** Program-level quality oversight, gate approvals, veto execution, and Chief Architect coordination.
- **Agent G01 — API & Contract Testing:** OpenAPI 3.1.0 conformance, RFC 7807 problem details, breaking change detection, and wire contracts.
- **Agent G02 — Database & PostgreSQL Verification:** Live PostgreSQL 18 testcontainers, RLS policy verification, GiST exclusions, and trigger validation.
- **Agent G03 — Cross-Module Workflow Testing:** End-to-end integration workflows, business process state machines, and cross-group lifecycle tests.
- **Agent G04 — Financial Integrity & Concurrency:** Double-entry ledger audit, M-Pesa webhook idempotency, race condition assertions, and payout locks.
- **Agent G05 — Security & Privacy Testing:** Adversarial penetration tests, privilege escalation checks, safeguarding case isolation, and DSR audits.
- **Agent G06 — Performance & Reliability:** Latency benchmarks, connection pool behavior, Chaos/fault injection, and job retry resilience.
- **Agent G07 — Independent Acceptance Reviewer:** Objective gate sign-offs, defect escalation audits, and G5/G6 release readiness validation.
