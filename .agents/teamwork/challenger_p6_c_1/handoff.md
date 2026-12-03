# Handoff Report: Group C Backend Specification Adversarial Challenge

**Document Identifier:** `PH-P6-HANDOFF-CHALLENGER-C-001`  
**From:** `challenger_p6_c_1` (State Machines & Boundary Challenger)  
**To:** `cb205930-e081-4cd9-99c1-05a44a1a2a44` (Backend Lead / Orchestrator)  
**Date:** November 10, 2026  
**Verdict:** **REQUEST_CHANGES**

---

## 1. Observation

Direct empirical observations made against `c:\Users\Ledisha\teamwork_projects\psychhub_group_c\psychhub_group_c_backend_specification.md`, `c:\Users\Ledisha\Desktop\PsychHub\database\alembic\versions\031e6e8c762e_initial_schema.py`, and `c:\Users\Ledisha\Desktop\PsychHub\database\src\psychhub_db\models\marketplace\__init__.py`:

1. **Document Duplication Anomaly:**
   - At line 2124 of `psychhub_group_c_backend_specification.md`, the document declares:  
     `**[END OF GROUP C CONSOLIDATED SPECIFICATION PACKAGE — PH-P6-SPEC-GROUP-C-001]**`
   - Immediately at line 2129, a second instance of Section 10 begins (`## 10. Deliverable 9: Database Entity Mapping to Phase 5`) and continues to line 3193 (`## 17. Document Control & Formal Handoff Notice`).
   - Consequently, Deliverables 9 through 14 exist twice within the identical specification file, with conflicting contents.

2. **Enrolment State Constraint Discrepancies:**
   - Section 6.1 (lines 708, 739–743) specifies 5 enrolment states: `pending_payment`, `active`, `completed`, `revoked`, and `cancelled`.
   - Section 10.2 (Part 1, line 1549) defines: `CK: enrolment_type IN ('free', 'paid'), status IN ('active', 'completed', 'revoked', 'expired')`.
   - Section 10.2 (Part 2, line 2286) defines: `Check: IN ('active', 'suspended', 'revoked', 'completed')`.
   - Phase 5 physical database schema (`031e6e8c762e_initial_schema.py` line 965):
     `sa.Column('status', sa.String(length=32), nullable=False)` with NO database check constraint.
   - Neither Part 1 nor Part 2 includes `pending_payment` or `cancelled`.

3. **Ghost State `'REMOVED'` in Publishing State Machine:**
   - Section 5.1 (lines 620–622) depicts:
     `SUSPENDED -> Permanent Removal Action -> REMOVED -> Author edits to draft -> DRAFT`
   - Physical check constraint on `programmes.publication_status` in Phase 5 DB (`031e6e8c762e_initial_schema.py` line 911 and Section 10.2 line 1581 / line 2166):
     `ck_programme_pub_status: CHECK (publication_status IN ('draft', 'published', 'archived', 'suspended'))`. State `'REMOVED'` does not exist in PostgreSQL.

4. **Unhandled Re-Enrolment Edge Case in Payment Event Consumer:**
   - Section 11.3 (lines 1892–1896) and Section 11.3 Part 2 (lines 2542–2548) define `payment.fulfilled` event handling:
     ```
     1. Group C checks if enrolments record with (user_id, programme_id) already exists.
     2. If found with status == 'active', the event is acknowledged immediately (idempotent no-op).
     3. If not found, Group C inserts enrolments(user_id, programme_id, status='active', payment_allocation_id=allocation_id...).
     ```
   - If a learner previously received a refund (`status == 'revoked'`) and later re-purchases the course: the record *is* found (so Step 3 does not execute), but `status != 'active'` (so Step 2 does not match). The event acknowledges without reactivating the entitlement.

5. **Endpoint URI Divergence:**
   - Section 9.3 (Endpoint 30, line 1445) defines: `POST /api/v1/learner/programmes/{slug}/lessons/{lesson_slug}/heartbeat`.
   - Section 12.1 (line 1978), Section 13.3 (line 2849), and Section 15.3 (line 3095) specify: `POST /api/v1/learner/programmes/{slug}/lessons/{lesson_slug}/progress`.

6. **Missing DB Constraint Misrepresented as Existing Index:**
   - Section 10.2 Part 2 (line 2290) lists: `ix_enrolments_user_programme: UNIQUE (user_id, programme_id)`.
   - Migration `031e6e8c762e_initial_schema.py` (lines 959–971) and UDR-C-02 (lines 2083, 3045) confirm that `enrolments` lacks any database-level unique constraint on `(user_id, programme_id)`.

7. **Validated Core Invariants:**
   - Discrete Completion: `GET /lessons/{lesson_slug}` leaves `LessonProgress.status = 'in_progress'` and `completed_at = NULL`. Marking complete strictly requires explicit `POST .../complete`.
   - Video Dropout: Heartbeats checkpoint `progress_seconds` (e.g. 1080s of 1200s = 94%); streaming drop does not trigger completion; resume time is preserved.
   - Draft Isolation: Anonymous queries to `GET /programmes/{slug}` return `404 Not Found` when `publication_status != 'published'`. Preview access requires `published` status.
   - Unpublishing Continuity: Unpublishing or archival does not delete enrolments, payments, or progress. Entitlement remains valid for existing learners.
   - Scope Boundaries: Quizzes, certificates, AI tutoring, and clinical doctor-patient relationships are strictly excluded.

---

## 2. Logic Chain

1. **From Observation 1 (Document Duplication):** An earlier virtual worker authored Sections 10 through 17 in abbreviated form up to line 2125; a finisher virtual worker (`worker_m1_group_c_gen2`) authored an expanded version of Sections 10 through 17 from line 2129 to 3193 without removing the preceding draft block. This introduces two conflicting contracts within a single authoritative specification document.
2. **From Observation 2 (Enrolment Status Discrepancies):** Section 6.1 requires `pending_payment` and `cancelled` states during paid checkout lifecycles. If backend developers implement either Section 10 Part 1 (`active`, `completed`, `revoked`, `expired`) or Section 10 Part 2 (`active`, `suspended`, `revoked`, `completed`), any code writing `pending_payment` or `cancelled` will trigger a PostgreSQL `CheckConstraintViolation`.
3. **From Observation 3 (Ghost State `'REMOVED'`):** Section 5.1 includes `'REMOVED'` in the ASCII state transition diagram. Because the underlying Phase 5 PostgreSQL check constraint only allows `'draft'`, `'published'`, `'archived'`, and `'suspended'`, any service code attempting to persist `'removed'` will fail with a database error.
4. **From Observation 4 (Re-Purchase Consumer Failure):** The `payment.fulfilled` consumer logic only handles "not found" (insert) or "active" (no-op). A learner re-purchasing a previously refunded programme (`status = 'revoked'`) will have their payment captured by Group E, but Group C will drop the re-activation, leaving the user in an unentitled state.
5. **From Observation 5 (URI Divergence):** Frontend client teams building against Section 9.3 (`/heartbeat`) will conflict with integration tests or backend middleware routed to `/progress` from Sections 12 and 13.
6. **From Observation 6 (Database Constraint Misrepresentation):** Claiming `UNIQUE (user_id, programme_id)` exists in PostgreSQL while UDR-C-02 acknowledges it is absent causes incorrect architectural assumptions regarding concurrency handling.
7. **From Observation 7 (Sound Core Architectural Invariants):** The core security rules, discrete completion mechanics, and non-clinical legal disclaimers are thoroughly designed and mathematically sound. The defects identified are technical specification inconsistencies and edge cases that must be corrected.

---

## 3. Caveats

- **No Code Modifications Executed:** In strict compliance with the Phase 6 Wave 1 read-only rule, no implementation code in `psychhub_backend` or `psychhub_db` was modified.
- **Phase 5 Schema Authority:** Observations regarding database tables are based on the frozen Phase 5 baseline in `database/alembic/versions/031e6e8c762e_initial_schema.py` and `database/src/psychhub_db/models/`.
- **Group E Interface Dependency:** The `payment.fulfilled` contract was evaluated against Group E's published event schema in `docs/specifications/phase6/group_e/`.

---

## 4. Conclusion

**Verdict: REQUEST_CHANGES**

The specification `PH-P6-SPEC-GROUP-C-001` provides an exceptional, highly detailed domain architecture for Marketplace & Learning, with robust guarantees for discrete lesson completion, video resume checkpoints, autonomous direct publishing, and draft shielding. 

However, before Wave 2 implementation begins, Group C must address the following actionable remediations:
1. **Deduplicate File:** Remove the redundant draft block (lines 1531 – 2125), consolidating the expanded sections (lines 2129 – 3193) into the main document.
2. **Harmonize Enrolment Enums:** Unify `enrolments.status` definitions across Sections 6, 10, and 11 to match `('pending_payment', 'active', 'completed', 'revoked', 'cancelled')`.
3. **Remove Ghost State `'REMOVED'`:** Correct Section 5.1 diagram to conform to the PostgreSQL check constraint `('draft', 'published', 'archived', 'suspended')`.
4. **Fix Event Consumer Re-Activation:** Update Section 11.3 `payment.fulfilled` logic to handle existing records with `status IN ('revoked', 'cancelled')`, transitioning them back to `'active'`.
5. **Harmonize Telemetry URI:** Standardize Endpoint 30 on `/heartbeat` across all sections.
6. **Correct DB Constraint Documentation:** Clarify in Section 10.2 that `UNIQUE (user_id, programme_id)` is enforced at the application level during Wave 1 as documented in UDR-C-02.
7. **Mandate Rollup Locking:** Add explicit pessimistic locking (`SELECT ... FOR UPDATE`) in Section 13.5 for progress aggregations.

---

## 5. Verification Method

To independently verify the observations and findings in this report, execute the following commands and inspections:

1. **Verify Section Duplication:**
   ```powershell
   powershell -Command "Select-String -Path 'c:\Users\Ledisha\teamwork_projects\psychhub_group_c\psychhub_group_c_backend_specification.md' -Pattern '## 10\. Deliverable 9' | Select-Object -Property LineNumber, Line"
   ```
   *Expected output:* Confirms two lines (line 1531 and line 2129).

2. **Verify Ghost State `'REMOVED'` vs Phase 5 Check Constraint:**
   ```powershell
   powershell -Command "Select-String -Path 'c:\Users\Ledisha\teamwork_projects\psychhub_group_c\psychhub_group_c_backend_specification.md' -Pattern 'REMOVED'"
   powershell -Command "Select-String -Path 'c:\Users\Ledisha\Desktop\PsychHub\database\alembic\versions\031e6e8c762e_initial_schema.py' -Pattern 'ck_programme_pub_status'"
   ```
   *Expected output:* Line 621 shows `REMOVED`, while migration line 911 shows `CHECK (publication_status IN ('draft', 'published', 'archived', 'suspended'))`.

3. **Verify Enrolments Table Absence of Unique Constraint:**
   ```powershell
   powershell -Command "Select-String -Path 'c:\Users\Ledisha\Desktop\PsychHub\database\alembic\versions\031e6e8c762e_initial_schema.py' -Pattern 'op\.create_table\(''enrolments''' -Context 0,15"
   ```
   *Expected output:* Shows columns and foreign keys; confirms zero unique constraint on `(user_id, programme_id)`.

4. **Verify Heartbeat vs Progress URI Inconsistency:**
   ```powershell
   powershell -Command "Select-String -Path 'c:\Users\Ledisha\teamwork_projects\psychhub_group_c\psychhub_group_c_backend_specification.md' -Pattern 'lessons.*(heartbeat|progress)' | Select-Object -Property LineNumber, Line"
   ```
