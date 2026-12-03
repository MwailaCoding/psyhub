## 2026-11-10T17:26:16Z

You are worker_m1_group_c_r3 (Group C Specification Precision Remediator) representing Group C in PsychHub Phase 6 Backend Engineering.
Your working directory is: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_m1_group_c_r3
Your parent conversation ID is: cb205930-e081-4cd9-99c1-05a44a1a2a44

MANDATORY FIRST STEP: Read c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md.

TARGET FILE TO EDIT:
`c:\Users\Ledisha\teamwork_projects\psychhub_group_c\psychhub_group_c_backend_specification.md`

MANDATORY INTEGRITY WARNING:
DO NOT CHEAT. All implementations must be genuine. DO NOT hardcode test results, create dummy/facade implementations, or circumvent the intended task. A teamwork_auditor will independently verify your work. Integrity violations WILL be detected and your work WILL be rejected.

WRITE OWNERSHIP:
- You own exclusively: `c:\Users\Ledisha\teamwork_projects\psychhub_group_c\psychhub_group_c_backend_specification.md` and your own working directory `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_m1_group_c_r3\`.
- STRICT RESTRICTION: Do NOT touch or modify any repository files in `c:\Users\Ledisha\Desktop\PsychHub\database\` or source tree.

EXACT REMEDIATION TASKS:
Perform a clean, high-precision update on `c:\Users\Ledisha\teamwork_projects\psychhub_group_c\psychhub_group_c_backend_specification.md`:
1. **Deduplication (DEF-C-01)**:
   Notice that lines ~1538 to 2136 contain an abbreviated earlier draft of Sections 10 through 17 ending with `**[END OF GROUP C CONSOLIDATED SPECIFICATION PACKAGE — PH-P6-SPEC-GROUP-C-001]**` at line 2133, immediately followed at line 2138 by the complete, authoritative Section 10 (`## 10. Deliverable 9: Database Entity Mapping to Phase 5`).
   Excise lines 1538 through 2136 cleanly so that Section 9 (API Catalog) transitions directly and smoothly into the authoritative Section 10 (`## 10. Deliverable 9: Database Entity Mapping to Phase 5`). Ensure zero duplicate sections or premature termination markers remain in the file.
2. **Re-Purchase Entitlement Reactivation (DEF-C-04)**:
   In Section 11.4 and Section 6.3, update the payment confirmation event consumer (`payment.allocation.completed` / `payment.fulfilled`) so that if an enrolment already exists with `status == 'revoked'` (from a previous refund), the consumer reactivates the enrolment: updates `enrolment.status = 'active'`, updates `enrolment.payment_allocation_id = payload.allocation_id`, sets `enrolment.enrolled_at = NOW()`, and restores progress access.
3. **Remove Ghost State 'REMOVED' (DEF-C-03)**:
   In Section 5.1 (Publishing Lifecycle State Machine), replace the ghost state `'REMOVED'` with valid states matching the PostgreSQL check constraint `ck_programme_pub_status IN ('draft', 'published', 'archived', 'suspended')`. Administrative take-down transitions to `'suspended'`, and author removal transitions to `'archived'`.
4. **Harmonize Enrolment Status Enums (DEF-C-02)**:
   Harmonize all references to enrolment status across Sections 6.1, 10, and 11 to consistently reflect: `'pending_payment'`, `'active'`, `'completed'`, `'cancelled'`, `'revoked'`.
5. **Endpoint URI Consistency (DEF-C-05)**:
   In Sections 12, 13, and 15, update all references from `.../progress` to `POST /api/v1/learner/programmes/{slug}/lessons/{lesson_slug}/heartbeat` matching Endpoint 30 in Section 9.3.
6. **Physical DB Constraint Clarification (DEF-C-06)**:
   In Section 10.3, clarify that while `enrolments` has an index on `(user_id, programme_id)`, the uniqueness in Phase 5 is enforced at the application service level via pessimistic row locks (`SELECT ... FOR UPDATE`), and formal database-level constraint `uq_enrolment_user_programme` is scheduled for Wave 2 Alembic migration as documented in UDR-C-02.
7. **Pessimistic Locking on Progress Rollups (DEF-C-07)**:
   In Section 7.2 and Section 12, explicitly specify that during lesson completion, the transaction acquires a pessimistic lock (`SELECT ... FOR UPDATE`) on `ProgrammeProgress` and `ModuleProgress` before recalculating completed lesson counts and percentage rollups to prevent lost updates under concurrent completions.
8. **Fix Table References in Failure Recovery (DEF-C-08)**:
   In Section 13.2, replace phantom table reference `draft_upload_intents` with `resources` (specifically querying unattached or unconfirmed resources where `created_at < NOW() - INTERVAL '24 hours'`).
9. **Fix Reconciliation SQL Query (DEF-C-09)**:
   In Section 13.5, fix the progress reconciliation query to compute progress percentage using the programme's actual total lesson count (`pp.total_lessons_count` or subquery `(SELECT COUNT(*) FROM lessons WHERE ...)`), rather than `COUNT(lp.id)`.

DELIVERY & REPORTING:
1. Save the remediated master specification to `c:\Users\Ledisha\teamwork_projects\psychhub_group_c\psychhub_group_c_backend_specification.md`.
2. Write `handoff.md` in `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_m1_group_c_r3\handoff.md`.
3. Send a message to your parent (`cb205930-e081-4cd9-99c1-05a44a1a2a44`) summarizing all completed remediations.
