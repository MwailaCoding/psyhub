# Handoff Report: Deliverables 8–14 Quality & Adversarial Review
## Group C: Marketplace & Learning (BE-WS05 & BE-WS06)

**Handoff Identifier:** `PH-P6-HANDOFF-REVIEWER-C-002`  
**From:** `reviewer_p6_c_2` (Deliverables 8–14 Reviewer & Adversarial Critic)  
**To:** `cb205930-e081-4cd9-99c1-05a44a1a2a44` (Backend Lead / Orchestrator)  
**Date:** November 10, 2026  
**Verdict:** **REQUEST_CHANGES**

---

## 1. Observation

Direct empirical observations were gathered from `c:\Users\Ledisha\teamwork_projects\psychhub_group_c\psychhub_group_c_backend_specification.md`, `c:\Users\Ledisha\Desktop\PsychHub\database\alembic\versions\031e6e8c762e_initial_schema.py`, and `c:\Users\Ledisha\Desktop\PsychHub\database\src\psychhub_db\models\`:

1. **Document Duplication Anomaly:**
   - At line 2124 of `psychhub_group_c_backend_specification.md`:
     `**[END OF GROUP C CONSOLIDATED SPECIFICATION PACKAGE — PH-P6-SPEC-GROUP-C-001]**`
   - Immediately at line 2129, a second iteration of Section 10 begins (`## 10. Deliverable 9: Database Entity Mapping to Phase 5`) and continues to line 3193 (`## 17. Document Control & Formal Handoff Notice`).
   - Consequently, Deliverables 9 through 14 exist twice in the same file: lines 1528–2128 (an abbreviated draft) and lines 2129–3193 (an expanded, authoritative implementation).

2. **API Endpoint Catalogue Compliance (Deliverable 8):**
   - Section 9 (lines 974 to 1527) contains exactly 33 fully specified endpoints (`#### 1. POST /api/v1/author/programmes` through `#### 33. GET /api/v1/learner/dashboard`), exceeding the $\ge 25$ requirement.
   - Every endpoint includes HTTP method, full URI path, summary, auth role/scope, request payload/query params, and response status codes with JSON examples.

3. **Phase 5 Database Mapping Alignment (Deliverable 9):**
   - In Section 10 (lines 2129–2398), all 11 domain models (`programmes`, `modules`, `lessons`, `resources`, `resource_attachments`, `price_history`, `publication_history`, `enrolments`, `programme_progress`, `module_progress`, `lesson_progress`) map 1:1 to models in `psychhub_db.models.marketplace` and `learning`.
   - Table names `price_history` and `publication_history` match Phase 5 models. Check constraints `ck_programme_price_positive`, `ck_programme_pricing_type`, `ck_programme_pub_status`, `ck_prog_progress_pct`, and `ck_lesson_progress_status` match verbatim.

4. **Missing Database Unique Constraint Misrepresented in Section 10.3:**
   - Section 10.3 line 2290 states:
     `- Indexes & Unique Constraints: ix_enrolments_user_programme: UNIQUE (user_id, programme_id) enforces purchase idempotency and single entitlement per learner.`
   - In `database/alembic/versions/031e6e8c762e_initial_schema.py` (lines 959–971), `enrolments` has NO unique index or constraint on `(user_id, programme_id)`.
   - UDR-C-02 (lines 2083 and 3045) acknowledges: `The physical enrolments table in 031e6e8c762e_initial_schema.py lacks a database-level UNIQUE(user_id, programme_id) constraint. Current Assumption: Uniqueness is enforced at the FastAPI service layer using SELECT ... FOR UPDATE locks.`

5. **Payment Event Consumer Edge Case (Re-Purchase Entitlement Drop):**
   - Section 11.4 (lines 2568–2580) specifies consumer logic for `payment.allocation.completed`:
     - Checks if `enrolments` record with `(user_id, programme_id)` exists.
     - If found with `status == 'active'`, event is acknowledged as an idempotent duplicate (no-op).
     - If not found, a new row is inserted.
   - If a learner previously purchased a programme and subsequently received a refund (`status == 'revoked'`), and later re-purchases: the record *is found*, but `status != 'active'`. Both conditions fail, and the event acknowledges without reactivating the enrolment.

6. **Endpoint URI Inconsistency for Playback Heartbeat:**
   - Section 9.3 line 1445: `POST /api/v1/learner/programmes/{slug}/lessons/{lesson_slug}/heartbeat`.
   - Section 12.1 line 2667, Section 13.3 line 2849, Section 15 line 3095: `POST /api/v1/learner/programmes/{slug}/lessons/{lesson_slug}/progress`.

7. **Non-Existent Table Reference in Failure Recovery:**
   - Section 13.2 line 2836 references `SELECT storage_ref FROM draft_upload_intents`.
   - Table `draft_upload_intents` does not exist in `031e6e8c762e_initial_schema.py`.

8. **Test Strategy and SQLite Prohibition:**
   - Section 14.2 explicitly mandates a live PostgreSQL 16+ instance and prohibits SQLite for all database-backed integration tests, citing lack of RLS, absence of `SET LOCAL`, lack of NUMERIC/UUID precision, and lack of `SELECT ... FOR UPDATE`.

9. **Wave 1 Restrictions Integrity Check:**
   - Zero application code files exist in `c:\Users\Ledisha\Desktop\PsychHub\database\` or code directories.
   - Zero changes have been made to repository git branches.
   - Zero out-of-scope features (quizzes, certificates, AI tutoring, clinical relationships) are included.

---

## 2. Logic Chain

1. **Document Duplication (from Observation 1):** Virtual finisher `worker_m1_group_c_gen2` was instructed to append Sections 10 through 17 under the assumption that predecessor `worker_m1_group_c` stopped at line 1527. However, the predecessor had already drafted Sections 10 through 17 up to line 2125. The resulting document contains two competing versions of the second half of the specification, with a premature `[END OF GROUP C CONSOLIDATED SPECIFICATION PACKAGE]` at line 2124. This introduces unacceptable ambiguity for Gate G1 review and backend implementers.
2. **Entitlement Drop Bug (from Observation 5):** The event consumer branching strictly tests `if status == 'active'` or `if not found`. In relational state machines, an entity transitioning to `'revoked'` remains present in the database. When the consumer drops re-activations on previously revoked rows, the user experiences a verified deduction on M-Pesa with permanent access lock-out.
3. **Telemetry URI Divergence (from Observation 6):** API endpoint specification (Endpoint 30) defines `/heartbeat`, whereas the security matrix and failure scenario define `/progress`. If unchecked, client applications sending heartbeats will receive 404 Not Found from backend routers routed to `/heartbeat`.
4. **Relational Schema Integrity (from Observation 4 and 7):** Claiming `ix_enrolments_user_programme` exists as an active database constraint contradicts both the actual Alembic migration and Group C's own UDR-C-02. Similarly, querying `draft_upload_intents` in a janitor job assumes an unmigrated table, violating Wave 1 constraints.
5. **Core Architectural Excellence (from Observations 2, 3, 8, 9):** All core domain models, the 33 API endpoints, presigned Cloudflare R2 storage integration, discrete lesson completion, draft isolation, and PostgreSQL RLS transaction context are thoroughly, accurately, and impressively designed. No integrity violations or fraudulentfacades exist.
6. **Verdict Determination:** Because the issues identified (document duplication, re-purchase event drop, and URI divergence) represent significant specification defects that will directly break implementation code if not remediated, the appropriate verdict is **REQUEST_CHANGES**, accompanied by an exact, actionable 6-point checklist.

---

## 3. Caveats

- **Scope Boundary**: This review focused exclusively on Deliverables 8 through 14 (Sections 9 through 17). Deliverables 1 through 7 were evaluated only where cross-section contracts interface directly with Deliverables 8–14.
- **Wave 1 Read-Only Enforcement**: In accordance with Wave 1 rules, the reviewer did not edit the specification document or modify any repository files. All remediations are submitted as actionable instructions to the parent orchestrator.
- **Group E Asynchronous Dependency**: Event payloads for `payment.allocation.completed` were evaluated based on standard outbox event schemas published by Group E.

---

## 4. Conclusion

**Verdict: REQUEST_CHANGES**

The specification `c:\Users\Ledisha\teamwork_projects\psychhub_group_c\psychhub_group_c_backend_specification.md` is technically rich, structurally robust, and mathematically sound in its core domain architecture. However, before formal Gate G1 sign-off, the following targeted remediations must be executed:

1. **Excise Lines 1528 to 2128**: Delete the redundant draft block of Sections 10 through 17, allowing the authoritative expanded version (lines 2129–3193) to cleanly follow Section 9.3.
2. **Fix Re-Purchase Reactivation**: In Section 11.4 (lines 2570–2579), update `payment.allocation.completed` consumer logic to reactivate enrolments when `status IN ('revoked', 'suspended', 'cancelled')`.
3. **Standardize Heartbeat URI**: Standardize on `POST /api/v1/learner/programmes/{slug}/lessons/{lesson_slug}/heartbeat` in Section 12.1 (line 2667), Section 13.3 (line 2849), and Section 15 (line 3095).
4. **Reconcile Enrolment Constraint in Section 10.3**: Update line 2290 to clarify that `(user_id, programme_id)` uniqueness is enforced via application row locks in Wave 1 pending a Wave 2 migration (aligning with UDR-C-02).
5. **Reconcile Janitor Storage Reference**: Replace `draft_upload_intents` in Section 13.2 with Redis TTL cache or null storage references in `resources`.
6. **Harmonize Enrolment Status Enum**: Unify `enrolments.status` options across Section 6 and Section 10 to include `pending_payment` and `cancelled`.

---

## 5. Verification Method

To independently verify the findings and observations documented in this report:

1. **Verify Section Duplication & Redundant Draft:**
   ```powershell
   powershell -Command "Select-String -Path 'c:\Users\Ledisha\teamwork_projects\psychhub_group_c\psychhub_group_c_backend_specification.md' -Pattern '## 10\. Deliverable 9' | Select-Object -Property LineNumber, Line"
   powershell -Command "Select-String -Path 'c:\Users\Ledisha\teamwork_projects\psychhub_group_c\psychhub_group_c_backend_specification.md' -Pattern 'END OF GROUP C CONSOLIDATED' | Select-Object -Property LineNumber, Line"
   ```
   *Expected Output:* Matches at Line 1531 and Line 2129; End marker at Line 2124.

2. **Verify Missing Enrolment DB Unique Constraint:**
   ```powershell
   powershell -Command "Select-String -Path 'c:\Users\Ledisha\Desktop\PsychHub\database\alembic\versions\031e6e8c762e_initial_schema.py' -Pattern 'op\.create_table\(''enrolments''' -Context 0,15"
   ```
   *Expected Output:* Displays table definition without unique constraint on `(user_id, programme_id)`.

3. **Verify Heartbeat vs Progress URI Inconsistency:**
   ```powershell
   powershell -Command "Select-String -Path 'c:\Users\Ledisha\teamwork_projects\psychhub_group_c\psychhub_group_c_backend_specification.md' -Pattern 'lessons/.*(heartbeat|progress)' | Select-Object -Property LineNumber, Line"
   ```
   *Expected Output:* Line 1445 displays `heartbeat`, while Lines 1978, 2667, 2849, and 3095 display `progress`.

4. **Verify Total Endpoint Count $\ge 25$:**
   ```powershell
   powershell -Command "(Get-Content -Path 'c:\Users\Ledisha\teamwork_projects\psychhub_group_c\psychhub_group_c_backend_specification.md')[973..1527] | Select-String -Pattern '^\#\#\#\# \d+\.' | Measure-Object"
   ```
   *Expected Output:* Count = 33.

---
*Handoff authored and certified by `reviewer_p6_c_2`.*
