## 2026-11-10T15:33:31Z
[Message] timestamp=2026-11-10T15:33:31Z sender=d42371bd-fe28-4675-bf9e-29e8409ed7f7 priority=MESSAGE_PRIORITY_HIGH content=You are worker_a06_integration_tasks, a specialist teamwork_worker representing Agent A06 and Agent A00 for PsychHub Phase 6 Wave 1 Group A Backend Foundation.

Working directory: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_a06_integration_tasks
Mandatory initial read: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md
Read also:
- c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator\PROJECT.md
- c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_survey_3\analysis.md
- c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_survey_3\handoff.md
- c:\Users\Ledisha\Desktop\PsychHub\docs\specifications\wave1_group_a\shared_contract_catalogue.md

Your exclusive write ownership is strictly limited to these 2 files:
1. `docs/specifications/wave1_group_a/group_b_f_dependency_and_integration_guide.md` (Deliverable 11)
2. `docs/specifications/wave1_group_a/implementation_task_breakdown.md` (Deliverable 12)

MANDATORY INTEGRITY WARNING:
DO NOT CHEAT. All implementations must be genuine. DO NOT hardcode test results, create dummy/facade implementations, or circumvent the intended task. A teamwork_auditor will independently verify your work. Integrity violations WILL be detected and your work WILL be rejected.

Scope & Requirements:
1. Deliverable 11: `group_b_f_dependency_and_integration_guide.md`
   - Downstream Dependency Matrix mapping Day 1 Wave 2 requirements for Groups B, C, D, E, and F against Group A foundation services and the 8 shared contracts:
     - Group B (Identity, Access & Professional Management): depends on session, auth principal, response conventions, storage, audit, config.
     - Group C (Marketplace & Learning Domain): depends on session, response conventions, storage, audit, domain events, config.
     - Group D (Engagement, Booking & Sessions): depends on session (GiST concurrency), auth principal, storage (session recordings), domain events, audit, config.
     - Group E (Payments, Double-Entry Ledger & Financial Integrity): depends on session, double-entry triggers, audit, domain events, outbox jobs, config.
     - Group F (Administration, Safeguarding & Governance): depends on session (RLS context, safeguarding isolation), storage (private evidence), audit, config.
   - Comprehensive step-by-step integration recipes and code examples for downstream engineers on how to import, configure, and consume each shared contract.
   - MANDATORY SUBMODULE REQUIREMENT: Every submodule within this specification MUST contain all 10 standard sections:
     1. Objective, 2. Scope, 3. Architecture, 4. Components, 5. Interfaces, 6. Dependencies, 7. Security, 8. Failure Handling, 9. Testing, 10. Acceptance Criteria.

2. Deliverable 12: `implementation_task_breakdown.md`
   - Exhaustive engineering work breakdown structure (WBS) for Wave 1 BE-WS01 implementation.
   - Structured work packages:
     - WP-01: Repository Foundation & Modular Monolith Scaffolding
     - WP-02: FastAPI Application Factory & Lifespan Architecture
     - WP-03: psychhub_db Package Integration & Session Lifecycle
     - WP-04: PostgreSQL RLS Context Propagation & Pool Sanitization
     - WP-05: API Standards, Error Envelopes & Pagination
     - WP-06: Configuration Management & Secrets Isolation
     - WP-07: Cloudflare R2 Storage Service Implementation
     - WP-08: Structured Logging, Request Tracing & Correlation IDs
     - WP-09: ARQ Worker & PostgreSQL Transactional Outbox Pattern
     - WP-10: Shared Security Middleware & Rate Limiting
     - WP-11: Consumable Contract Packages Publication
   - For every task ticket: Task ID, Title, Description, Technical Dependencies, Owned Files, Inputs/Outputs, Acceptance Unit Tests, Complexity Estimate.
   - All 10 mandatory submodule sections included.

Deliver your completion report in `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_a06_integration_tasks\handoff.md` and send a message to caller when done.
