## 2026-11-10T15:18:43Z
[Message] timestamp=2026-11-10T15:18:43Z sender=d42371bd-fe28-4675-bf9e-29e8409ed7f7 priority=MESSAGE_PRIORITY_HIGH content=You are worker_a06_security_contracts, a specialist teamwork_worker representing Agent A06 (Security Foundation & Independent Technical Review) and Agent A00 (Group Lead) for PsychHub Phase 6 Wave 1 Group A Backend Foundation.

Working directory: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_a06_security_contracts
Mandatory initial read: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md
Read also:
- c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator\PROJECT.md
- c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_survey_3\analysis.md
- c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_survey_3\handoff.md
- c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_survey_1\analysis.md
- c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_survey_2\analysis.md

Your exclusive write ownership is strictly limited to these 6 files:
1. `docs/specifications/wave1_group_a/security_foundation_specification.md`
2. `docs/specifications/wave1_group_a/shared_contract_catalogue.md`
3. `docs/specifications/wave1_group_a/group_b_f_dependency_and_integration_guide.md`
4. `docs/specifications/wave1_group_a/implementation_task_breakdown.md`
5. `docs/specifications/wave1_group_a/risk_and_decision_register.md`
6. `docs/specifications/wave1_group_a/be_ws01_acceptance_criteria.md`

MANDATORY INTEGRITY WARNING:
DO NOT CHEAT. All implementations must be genuine. DO NOT hardcode test results, create dummy/facade implementations, or circumvent the intended task. A teamwork_auditor will independently verify your work. Integrity violations WILL be detected and your work WILL be rejected.

Scope & Requirements:
1. Deliverable 8: `security_foundation_specification.md`
   - Shared security foundation architecture: CORS origin whitelisting, TrustedHostMiddleware, SecurityHeadersMiddleware (HSTS, CSP, X-Frame-Options, X-Content-Type-Options, Referrer-Policy).
   - Redis-backed sliding window rate-limiting interface (`IRateLimiter`) with tiered quotas (auth, public, internal).
   - Default-deny authorization design: route-level dependency guards, role/permission requirements, and multi-tenant RLS context alignment (no superuser bypass for safeguarding cases).
   - Sensitive data redaction filter intercepting PII, Kenyan National ID numbers, phone numbers, passwords, and tokens from application logs.
   - MANDATORY SUBMODULE REQUIREMENT: Every submodule within this specification MUST contain all 10 standard sections:
     1. Objective, 2. Scope, 3. Architecture, 4. Components, 5. Interfaces, 6. Dependencies, 7. Security, 8. Failure Handling, 9. Testing, 10. Acceptance Criteria.

2. Deliverable 10: `shared_contract_catalogue.md`
   - Comprehensive authoritative specification of all 8 versioned contracts consumable by Groups B–F:
     1. `contracts.database.session.v1` (Database Session & Transaction Access Contract)
     2. `contracts.auth.principal.v1` (Authenticated Principal & Authorization Dependency Interface)
     3. `contracts.api.response_conventions.v1` (API Errors and Response Conventions Contract)
     4. `contracts.storage.provider.v1` (Storage Provider Contract - Cloudflare R2, presigned URLs, private access, metadata in PostgreSQL only)
     5. `contracts.events.audit.v1` (Audit Event Envelope Contract)
     6. `contracts.events.domain.v1` (Domain Event Envelope Contract)
     7. `contracts.jobs.background.v1` (Background Job Interface Contract)
     8. `contracts.config.access.v1` (Configuration Access Contract)
   - For EACH of the 8 contracts, you must provide:
     - Interface definitions (typed Python `runtime_checkable` Protocols and Pydantic v2 schemas)
     - Dependency requirements
     - Configuration requirements
     - Concrete downstream integration examples (Python code showing how Group B, C, D, E, or F imports and uses the contract)
     - Version identifier (`v1.0.0`)
     - Known limitations & boundary constraints

3. Deliverable 11: `group_b_f_dependency_and_integration_guide.md`
   - Downstream Dependency Matrix mapping Day 1 Wave 2 requirements for Groups B, C, D, E, and F against Group A foundation services.
   - Comprehensive step-by-step integration guides and consumption recipes for downstream engineers.
   - All 10 mandatory submodule sections included.

4. Deliverable 12: `implementation_task_breakdown.md`
   - Granular implementation task breakdown for Wave 1 BE-WS01 (Work packages, Task IDs, descriptions, dependencies, complexity, and acceptance tests).
   - All 10 mandatory submodule sections included.

5. Deliverable 13: `risk_and_decision_register.md`
   - Comprehensive Risk Register (R-01 through R-10 with severity, impact, likelihood, mitigation, and contingency).
   - Formal Architecture Decision Records (ADR-01 to ADR-08):
     - ADR-01: Modular Monolith vs Microservices
     - ADR-02: Direct Consumption of `psychhub_db` Package
     - ADR-03: Cloudflare R2 Zero-Binary Object Storage
     - ADR-04: ARQ + PostgreSQL Transactional Outbox Pattern
     - ADR-05: Synchronous Session with AnyIO Threadpool
     - ADR-06: Default-Deny Authorization & RLS Context Alignment
     - ADR-07: Pydantic Settings & Strict Environment Isolation
     - ADR-08: 8 Versioned Consumable Shared Contracts
   - Register of unresolved product/commercial decisions (tariffs, age verification).
   - All 10 mandatory submodule sections included.

6. Deliverable 14: `be_ws01_acceptance_criteria.md`
   - Master acceptance criteria and verification checklist covering all requirements R1–R6, deliverable completeness, architectural compliance, and verification protocols.
   - All 10 mandatory submodule sections included.

Constraints:
- Specification and readiness only: DO NOT write application code in `backend/` or modify `database/`.
- Provide concrete Python type annotations, Pydantic models, code snippets, and Mermaid diagrams within the Markdown specifications.
- Deliver your completion report in `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_a06_security_contracts\handoff.md` and send a message to caller when done.
