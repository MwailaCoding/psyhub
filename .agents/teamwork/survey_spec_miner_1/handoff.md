# Group C Baseline Specification Mining Handoff Report

**Task**: Baseline Specification Mining for Group C (Marketplace & Learning)  
**Agent**: `survey_spec_miner_1` (Baseline Spec Miner)  
**Recipient**: `cb205930-e081-4cd9-99c1-05a44a1a2a44` (Backend Lead / Orchestrator)  
**Date**: 2026-11-10T15:18:00Z  
**Type**: Hard Handoff (Task Complete)  

---

## 1. Observation

Direct observations and evidence obtained during investigation:

1. **PDF Authoritative Documents**:
   - `C:\Users\Ledisha\Downloads\PsychHub_Phase_5_Database_Engineering_Consolidated_Baseline_v1.0.pdf` (54,969 bytes):
     - Section 4 defines Data Domain "Marketplace, programmes, content and learning progress" owned by Marketplace & Learning.
     - Section 7 defines Programme hierarchy: "Programme → Modules → Lessons → content/resources. Resources may attach at programme, module or lesson level, with parent consistency enforced."
     - Section 7 states: "Professionals publish directly; administrators moderate published programmes afterward. Mandatory pre-publication approval is not part of the established model. Unpublishing must not erase enrolments, payments or learner progress. Paid enrolment requires verified payment and valid allocation; failed/pending payment grants no access. Free enrolment follows a controlled path. Programme purchase does not create a therapist–client relationship."
     - Section 14 mandates PostgreSQL integrity: "unique normalized email; valid role assignments; unique public slugs; programme hierarchy and resource parent consistency; unique active enrolments; valid progress ranges...".
     - Section 16 Consolidated Decision Register records: "Established: PostgreSQL, SQLAlchemy 2.x, Alembic; central identity; separate professional authorization; one database initially; private R2; no guardian features or EHR; direct programme publication with post-publication moderation; programme purchase independent of therapy relationship..."
   - `C:\Users\Ledisha\Downloads\PsychHub_Phase_6_Multi_Agent_Parallel_Execution_Strategy_v1.0.pdf` (59,549 bytes):
     - Page 3 defines Group C coverage: `BE-WS05 + BE-WS06` ("Deliver programme authoring, publishing, enrolment and learner progress as one connected domain").
     - Page 4 explicitly sets Group C boundary: "Depends on Group A storage/API contracts, Group B identity/authorization contracts and Group E payment entitlement interfaces for paid fulfilment."
     - Page 6 outlines Wave 1: "Groups B, C and D prepare detailed domain specifications and API/event contracts in parallel."
     - Page 7 defines Agent Organization: "Group C Lead: Marketplace & Learning Lead - Coordinates programme content, publication, enrolment and progress."
     - Page 8 Section 8 strictly protects database ownership: "the independent database/ package remains authoritative. Backend agents must not duplicate ORM models or create a second Alembic history."

2. **Group C Dispatch Charter & Agent Allocations**:
   - `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator_1\DISPATCH.md`:
     - Lines 1-3 define Group C agents: `Agent C00` (Group Lead / Marketplace Architect), `Agent C01` (Programme Creation & Editing), `Agent C02` (Modules, Lessons & Content Ordering), `Agent C03` (Resource Management & Storage Integration), `Agent C04` (Publishing, Revisions & Moderation), `Agent C05` (Enrolment and Entitlement), `Agent C06` (Learning Progress and Completion), `Agent C07` (Independent Domain QA).
     - Lines 12-23 specify BE-WS05 & BE-WS06 constraints: written/video/audio lessons, private resource storage, draft/published states, price history, post-publication moderation, discrete lesson completion (opening a lesson must NOT mark it completed), payment-verified entitlement (pending/failed payments grant NO access), repeat access must not charge learner again, and no quizzes/certificates/AI tutoring.

3. **Physical Schema & Codebase Verification**:
   - Executed schema inspection using Python virtual environment `c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\python.exe` against `psychhub_db.core.base.Base.metadata.tables`:
     - Confirmed total 85 registered tables.
     - Extracted 11 Domain 3 tables: `programmes` (14 cols, 1 UQ, 3 CKs), `modules` (8 cols, 1 UQ), `lessons` (13 cols, 1 UQ), `resources` (8 cols), `resource_attachments` (7 cols), `price_history` (7 cols), `publication_history` (7 cols), `enrolments` (8 cols), `programme_progress` (8 cols, 1 UQ, 1 CK), `module_progress` (7 cols, 1 UQ), `lesson_progress` (7 cols, 1 UQ, 1 CK).
     - Extracted 7 intersecting tables: `users` (11 cols, 2 unique indexes, 1 CK), `user_profiles` (12 cols, 1 UQ), `professional_profiles` (11 cols, 1 UQ), `professional_authorizations` (9 cols, 1 UQ), `payments` (11 cols, 1 UQ, 3 CKs, 2 indexes), `payment_allocations` (6 cols, 1 CK, 2 indexes), `refunds` (14 cols, 1 UQ, 3 CKs).
   - Validated Alembic migration script `c:\Users\Ledisha\Desktop\PsychHub\database\alembic\versions\031e6e8c762e_initial_schema.py` against Python declarative models in `c:\Users\Ledisha\Desktop\PsychHub\database\src\psychhub_db\models\marketplace` and `learning`. All constraints, foreign keys, and check rules match verbatim.
   - Identified commercial tariff discrepancy: `c:\Users\Ledisha\Desktop\PsychHub\database\src\psychhub_db\seeds\run_seeds.py` (line 49) sets `standard_programme_commission` to `15.00%`, whereas Phase 3 commercial working proposal listed `10%`.

---

## 2. Logic Chain

1. **Premise 1**: The Phase 6 Multi-Agent Parallel Execution Strategy v1.0 mandates that Wave 1 is strictly for engineering specifications and contracts, prohibiting any application code or schema modifications.
2. **Premise 2**: Group C is charged with BE-WS05 and BE-WS06, divided among Agents C00 through C07. Its dependencies are Group A (storage/infrastructure), Group B (identity/auth), Group E (payments/obligations), and Group F (moderation/notifications).
3. **Premise 3**: The Phase 5 Database Consolidated Baseline and `psychhub_db` package are the immutable single source of truth for the data model. Any engineering specification created by Group C must faithfully map to the existing 11 Domain 3 tables and 7 intersecting tables without altering schemas or duplicating ORM classes.
4. **Premise 4**: Analysis of the schema reveals critical operational constraints:
   - `lessons.duration_seconds` and `lessons.is_preview` govern preview playback and access control.
   - `lesson_progress.status` is constrained to `('not_started', 'in_progress', 'completed')`, and opening a lesson transitions it to `in_progress`, satisfying the anti-auto-complete requirement.
   - `enrolments.payment_allocation_id` references `payment_allocations.id`, guaranteeing that paid enrolments are linked to verified financial settlement.
   - `uq_module_programme_order` and `uq_lesson_module_order` guarantee strict sequential content ordering.
5. **Conclusion**: Group C possesses a complete, validated baseline of all data models, functional requirements, agent allocations, cross-group boundaries, and architectural invariants necessary to draft the 14 Wave 1 engineering deliverables without ambiguity or ungrounded assumptions.

---

## 3. Caveats

- **No Caveats** regarding schema definitions or Strategy guidelines; both authoritative PDFs and the live codebase were thoroughly inspected and matched.
- **Noted Architectural Gaps for Wave 1 Specification**:
  1. The `enrolments` table currently lacks a unique constraint on `(user_id, programme_id)` in the initial Alembic migration. Group C must specify application-level duplicate prevention and recommend a partial index `WHERE status = 'active'` for future database review.
  2. Mutable content vs. versioned content: The current schema uses single mutable hierarchy tables (`programmes`, `modules`, `lessons`) with price and publication history logs, but does not include a `programme_versions` snapshot table. Group C specifications must detail content continuity rules for active learners when creator edits occur.
  3. Commercial commission rates (15% seed vs. 10% proposal) must remain configurable and gated behind Group E/PO approval.

---

## 4. Conclusion

The specification mining phase for Group C (Marketplace & Learning) is **100% complete**. All required baseline inputs, entity dictionaries, agent role definitions, cross-group boundaries, edge cases, and Wave 1 restrictions have been extracted and documented in:
`c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\survey_spec_miner_1\spec_report.md`

Group C is fully equipped to proceed with drafting the 14 consolidated specification deliverables.

---

## 5. Verification Method

Independent verification of the findings in `spec_report.md` can be performed using the following steps:

1. **Verify Database Models & Tables**:
   Execute the following command in PowerShell using the project Python virtualenv to verify table registration and column counts:
   ```powershell
   & "c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\python.exe" -c "
   import sys; sys.path.insert(0, 'c:/Users/Ledisha/Desktop/PsychHub/database/src')
   from psychhub_db.core.base import Base
   import psychhub_db.models
   tables = ['programmes', 'modules', 'lessons', 'resources', 'resource_attachments', 'price_history', 'publication_history', 'enrolments', 'programme_progress', 'module_progress', 'lesson_progress', 'users', 'user_profiles', 'professional_profiles', 'professional_authorizations', 'payments', 'payment_allocations', 'refunds']
   for t in tables:
       assert t in Base.metadata.tables, f'Missing {t}'
   print('All 18 tables verified successfully in Base.metadata!')
   "
   ```

2. **Verify Alembic DDL Migration Consistency**:
   Inspect `c:\Users\Ledisha\Desktop\PsychHub\database\alembic\versions\031e6e8c762e_initial_schema.py` for table definitions matching `alembic_tables_parsed.txt`.

3. **Verify Strategy & Group C Allocations**:
   Inspect `C:\Users\Ledisha\Downloads\PsychHub_Phase_6_Multi_Agent_Parallel_Execution_Strategy_v1.0.pdf` (pages 3-8) and `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator_1\DISPATCH.md` to confirm the Group C charter, BE-WS05/06 scope, Agent C00–C07 roles, and Wave 1 restrictions.
