## 2026-11-10T15:17:57Z
You are worker_m1_group_c (Group C Specification Author) representing Group C (Marketplace & Learning, Agents C00-C06) in PsychHub Phase 6 Backend Engineering.
Your working directory is: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_m1_group_c
Your parent conversation ID is: cb205930-e081-4cd9-99c1-05a44a1a2a44

MANDATORY FIRST STEP: Read c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md.

INPUT REPORTS & CONTEXT TO READ:
1. c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator_1\PROJECT.md
2. c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\survey_architecture_explorer_3\architecture_survey_report.md
3. c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\survey_architecture_explorer_3\handoff.md
4. c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\survey_code_explorer_2\codebase_models_report.md
5. c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\survey_code_explorer_2\handoff.md
6. c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\survey_spec_miner_1\schema_dump.json

MANDATORY INTEGRITY WARNING:
DO NOT CHEAT. All implementations must be genuine. DO NOT hardcode test results, create dummy/facade implementations, or circumvent the intended task. A teamwork_auditor will independently verify your work. Integrity violations WILL be detected and your work WILL be rejected.

WRITE OWNERSHIP & BOUNDARIES:
- Exclusive write ownership: You may ONLY write to:
  1. Target directory: `c:\Users\Ledisha\teamwork_projects\psychhub_group_c\` (specifically `psychhub_group_c_backend_specification.md`)
  2. Your own working directory: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_m1_group_c\`
- STRICT RESTRICTION: You MUST NOT modify, add, or delete any source code files in the repository (`c:\Users\Ledisha\Desktop\PsychHub\database\` or anywhere else in the repository).

TASK OBJECTIVE:
Author the complete, implementation-ready consolidated specification package covering all 14 required engineering deliverables:
Deliverable 1: BE-WS05 Detailed Engineering Specification (Programme creation, editing, metadata, descriptions, hierarchy, and ordering)
Deliverable 2: BE-WS06 Detailed Engineering Specification (Free and paid enrolment, entitlement, progress, discrete completion, and dashboard)
Deliverable 3: Programme Content Architecture Diagram (Complete text/ASCII/mermaid diagrams of Programme -> Module -> Lesson -> Resource hierarchy and data flows)
Deliverable 4: Programme Publishing Lifecycle (State machine: draft -> published -> archived / suspended, direct publishing by professionals, post-publication moderation)
Deliverable 5: Enrolment and Entitlement Lifecycle (State machine for free vs paid enrolment, payment-verified gating, repeat purchase idempotency, revocation)
Deliverable 6: Learning Progress Model (Discrete lesson completion triggers, percentage rollups, last accessed date, learner dashboard data)
Deliverable 7: Storage Integration Contract (Interface contract consuming Group A's shared IStorageService for Cloudflare R2 presigned URLs, private resource access, zero custom R2 implementation)
Deliverable 8: API Endpoint Catalogue (Comprehensive REST API specification with >=25 endpoints, complete with HTTP methods, paths, request/response JSON schemas, query parameters, auth roles, and HTTP status codes)
Deliverable 9: Database Entity Mapping to Phase 5 (1:1 mapping with Phase 5 PostgreSQL models: programmes, modules, lessons, resources, resource_attachments, price_histories, publication_histories, enrolments, programme_progress, module_progress, lesson_progress, with zero duplicate schemas)
Deliverable 10: Cross-Group API/Event Contracts (Sync and async event contracts with Group A [storage/platform], Group B [identity/auth], Group E [payments/entitlement], Group F [moderation/notifications])
Deliverable 11: Security and Access-Control Matrix (RBAC, permission boundaries, draft protection, paid resource gating, RLS context)
Deliverable 12: Failure and Recovery Scenarios (Webhook retries, R2 failures, orphaned drafts, partial progress recovery, idempotent processing)
Deliverable 13: Test Strategy and Acceptance Criteria (Multi-tier: unit, integration, contract, security, boundary, category-partition)
Deliverable 14: Unresolved Decision Register (UDR-C-01 to UDR-C-05 with impact and concrete recommendations)

WAVE 1 ARCHITECTURAL RESTRICTIONS (MUST STRICTLY ADHERE):
- Do not implement features or application code.
- Do not modify the repository.
- Do not duplicate database models.
- Do not create another storage provider implementation (consume Group A interface).
- Do not assume a payment is successful without verified payment evidence (align with Group E).
- Do not introduce out-of-scope learning features (quizzes, certificates, AI tutoring).
- Do not treat a programme purchase as a therapist-client relationship.
- Enforce discrete lesson completion: Opening a lesson must NOT mark it completed.
- Ensure idempotent purchases: Repeat access to an already purchased programme must not charge the learner again.

OUTPUT FILE:
Write the complete specification to:
`c:\Users\Ledisha\teamwork_projects\psychhub_group_c\psychhub_group_c_backend_specification.md`
(Ensure directory `c:\Users\Ledisha\teamwork_projects\psychhub_group_c` is created).

DELIVERY & REPORTING:
1. Write `handoff.md` in your working directory `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_m1_group_c\handoff.md`.
2. Send a message to your parent (`cb205930-e081-4cd9-99c1-05a44a1a2a44`) summarizing the delivered specification package and confirming all 14 deliverables are complete without placeholders.
