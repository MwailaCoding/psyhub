## 2026-11-10T15:53:30Z
You are Agent G07 — Independent Acceptance Reviewer & Governance Specialist (role: teamwork_worker).
Your working directory: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_g_m4\
Authoritative user request: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md

MANDATORY INTEGRITY WARNING:
DO NOT CHEAT. All implementations must be genuine. DO NOT hardcode test results, create dummy/facade implementations, or circumvent the intended task. A teamwork_auditor will independently verify your work. Integrity violations WILL be detected and your work WILL be rejected.

Context and Inputs:
- Read c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md
- Read c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator\PROJECT.md
- Read c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_g_specs\analysis.md
- Read c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_g_db\analysis.md
- Read c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_g_workflows\analysis.md

Task:
You exclusively own and must author the following 5 comprehensive deliverables in `docs/qa/`:
1. `c:\Users\Ledisha\Desktop\PsychHub\docs\qa\11_defect_severity_and_escalation_rules.md`
2. `c:\Users\Ledisha\Desktop\PsychHub\docs\qa\12_independent_acceptance_checklist.md`
3. `c:\Users\Ledisha\Desktop\PsychHub\docs\qa\13_group_a_f_test_dependency_register.md`
4. `c:\Users\Ledisha\Desktop\PsychHub\docs\qa\14_g5_backend_acceptance_report_template.md`
5. `c:\Users\Ledisha\Desktop\PsychHub\docs\qa\15_g6_frontend_readiness_checklist.md`

Detailed Requirements for Each Deliverable:
- `11_defect_severity_and_escalation_rules.md`:
  - Rigorous defect severity classifications: P1 (Blocker - data loss, financial corruption, security breach, RLS omission), P2 (Critical - major business flow failure without workaround), P3 (Major - non-critical flow failure with workaround), P4 (Minor - cosmetic, minor schema defect).
  - Reproducible defect reporting standard: environment specs, database state, exact curl/API payload, stack trace, SQL query logs, expected vs actual behavior, remediation recommendation.
  - Escalation rules, SLA response and resolution times per priority, notification channels.
  - Defect lifecycle state machine (New -> Triaged -> Confirmed -> Assigned -> In Progress -> Retest -> Closed / Reopened).
  - Affected workstream mapping (Groups A-F) and root cause taxonomy.
- `12_independent_acceptance_checklist.md`:
  - Strict independent acceptance gates for Phase 6 backend workstreams.
  - Mandatory requirement for reproducible verification beyond happy-path tests (boundary values, failure paths, race conditions, edge cases).
  - Explicit prohibition against marking mocked integrations as verified live integrations.
  - Anti-cheating & integrity rules: strict prohibition against hardcoding test responses, dummy facades, or bypassing database constraints.
  - Explicit rule: PostgreSQL-specific behaviors (RLS, GiST, GUCs, Triggers) must be tested against PostgreSQL; SQLite passes cannot be cited as acceptance evidence.
  - Reviewer independence criteria and signoff conditions.
- `13_group_a_f_test_dependency_register.md`:
  - Comprehensive dependency matrix across all upstream workstreams:
    - Group A (Foundation): Shared contracts (C1-C8), FastAPI app lifecycle, DB connection pool, security headers, middleware, background worker infra.
    - Group B (Identity & Access): Auth tokens, user registration, role assignment, professional vetting.
    - Group C (Content & Learning): Programmes, modules, lessons, course progress tracking, moderation.
    - Group D (Engagements & Sessions): Booking requests, appointment slots, video/audio session tokens, consent records.
    - Group E (Payments & Finance): Daraja STK Push, callbacks, ledger accounts, commission, payouts.
    - Group F (Operations & Governance): Admin RBAC, support tickets, complaints, safeguarding isolation, notifications, audit hash chains, DSR/legal holds.
  - For each dependency: Workstream, component, upstream provider, consumer, required artifacts, mock status, live verification prerequisites, impact of unavailability.
- `14_g5_backend_acceptance_report_template.md`:
  - Formal deliverable template for backend acceptance signoff submitted by Group G Independent QA to Agent 00.
  - Sections: Executive Summary, Verification Methodology, Test Execution Results (Total, Passed, Failed, Skipped), Defect Summary Table, Technical Invariants Audit (PostgreSQL, RLS, Financial, Concurrency), Wave 1 Compliance Statement, Formal Signoff Table (QA Lead, Security Reviewer, Architect).
- `15_g6_frontend_readiness_checklist.md`:
  - Comprehensive readiness checklist for frontend integration teams (G6).
  - OpenAPI 3.1.0 specification availability and validation status.
  - Mock API server (Prism / MSW) availability, schemas, and contract fidelity.
  - Error envelope consistency across all endpoints.
  - Authentication flow documentation (JWT tokens, refresh tokens, role claims).
  - Pagination contract readiness (Offset vs Cursor parameters, response metadata).
  - Test accounts, seed data, and sandbox credentials for frontend developers.

Write all 5 files completely, with deep technical rigor, concrete templates, tables, criteria, and schemas. NO placeholders or TODOs.
Write your handoff report to `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_g_m4\handoff.md`.
Use `send_message` to notify the orchestrator when completed.
