# 5-Component Handoff Report: Integration & Schema Review (Group C)

**Agent**: `challenger_p6_c_2` (Integration & Schema Challenger)  
**Parent Conversation ID**: `cb205930-e081-4cd9-99c1-05a44a1a2a44`  
**Target Specification**: `c:\Users\Ledisha\teamwork_projects\psychhub_group_c\psychhub_group_c_backend_specification.md`  
**Inspected Repository Models**: `database/src/psychhub_db/models/marketplace/` and `learning/`  
**Verdict**: **REQUEST_CHANGES**

---

## 1. Observation

Direct observations from AST inspection, schema introspection, and empirical script execution:

1. **Absence of Unique Constraint & Check Constraints on `enrolments`**:
   - In `database/src/psychhub_db/models/marketplace/__init__.py` lines 151–162 and Alembic migration `031e6e8c762e_initial_schema.py` lines 959–970:
     ```python
     class Enrolment(Base):
         __tablename__ = "enrolments"
         id: Mapped[uuid.UUID] = mapped_column(...)
         user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
         programme_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("programmes.id", ondelete="CASCADE"), nullable=False)
         enrolment_type: Mapped[str] = mapped_column(String(16), default="paid", nullable=False)
         payment_allocation_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), nullable=True)
         status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)
         enrolled_at: Mapped[datetime] = mapped_column(...)
         completed_at: Mapped[Optional[datetime]] = mapped_column(...)
     ```
   - Python table inspection output:
     `Enrolment unique constraints: []`  
     `Enrolment check constraints: []`  
     `Enrolment indexes: []`  
   - Specification claim in lines 2289–2290:
     `- Indexes & Unique Constraints:`  
     `  - ix_enrolments_user_programme: UNIQUE (user_id, programme_id) enforces purchase idempotency and single entitlement per learner.`  
   - Specification claim in line 2820:
     `"1. The composite unique constraint (user_id, programme_id) on enrolments acts as the ultimate database barrier."`

2. **Concurrency Race Condition Simulation**:
   - Python simulation of Section 13.1 under READ COMMITTED with `SELECT ... FOR UPDATE` followed by `INSERT`:
     ```
     Total enrolments inserted for same user and programme: 2
     Result: Duplicate rows exist in DB because table lacks UNIQUE(user_id, programme_id)!
     ```

3. **Reconciliation Query Mathematical Discrepancy (Section 13.5)**:
   - Target query at lines 2909–2914:
     `SELECT pp.enrolment_id, pp.progress_percentage, ROUND((COUNT(lp.id) FILTER (WHERE lp.status = 'completed')::NUMERIC / COUNT(lp.id)::NUMERIC) * 100, 2) AS calculated_pct FROM programme_progress pp JOIN lesson_progress lp ON lp.enrolment_id = pp.enrolment_id ...`
   - Empirical test result:
     ```
     Course has 10 lessons.
     Learner has accessed and completed 1 lesson.
     Spec's SQL Query formula computes: 100.0%
     True progress is: 10.0%
     Discrepancy: Spec computes 100.0% completion for a student who only finished 1 of 10 lessons!
     ```

4. **Phantom Table Query (Section 13.2)**:
   - Line 2836: `SELECT storage_ref FROM draft_upload_intents WHERE status = 'awaiting_upload' AND created_at < NOW() - INTERVAL '24 hours';`
   - Python check: `Is 'draft_upload_intents' in DB tables? False`.

5. **Internal Document Duplication & Section Desynchronization**:
   - Lines 1531–2128 contain an earlier version of Sections 10–17 ending at line 2124 with `[END OF GROUP C CONSOLIDATED SPECIFICATION PACKAGE — PH-P6-SPEC-GROUP-C-001]`.
   - Lines 2129–3193 contain a second, appended version of Sections 10–17.
   - Discrepancy: Endpoint 30 is named `/heartbeat` in Section 9 (line 1445), but named `/progress` in Section 13.3 (line 2849) and Section 15 UDR-C-04 (line 3095).
   - Discrepancy: Storage protocol method name is `verify_object_exists` in Section 8.1 (line 910) vs `check_object_exists` in Section 11.2 (line 2474).
   - Discrepancy: Checkout response in Section 9 Endpoint 26 (lines 1386–1399) returns direct M-Pesa STK push credentials, whereas Section 11.4 (lines 2539–2544) states Group E returns `checkout_session_url`.

---

## 2. Logic Chain

1. **From Observation 1 & 2 to Concurrency Breakdown**:
   - The specification guarantees idempotent webhook processing based on two premises: (a) `SELECT ... FOR UPDATE` row locks, and (b) a composite unique constraint `ix_enrolments_user_programme`.
   - Premise (a) is invalid for first-time enrolments because PostgreSQL `SELECT ... FOR UPDATE` under READ COMMITTED locks only existing matching rows; when 0 rows match, 0 locks are taken.
   - Premise (b) is invalid because Phase 5 database models and migrations contain no unique constraint or unique index on `(user_id, programme_id)`.
   - Therefore, concurrent webhook calls for the same user and programme will execute concurrent inserts into `enrolments`, creating duplicate records and corrupting enrolment state.

2. **From Observation 3 to Progress Reconciliation Inversion**:
   - `lesson_progress` records are instantiated lazily when a learner interacts with lessons.
   - In Section 13.5, the reconciliation query uses `COUNT(lp.id)` as the denominator for percentage calculation.
   - If a learner has interacted with 1 lesson out of 10 and completed it, `COUNT(lp.id) = 1` and `completed = 1`, resulting in `(1/1)*100 = 100%`.
   - Therefore, the scheduled maintenance job would erroneously overwrite learner progress from 10% to 100%, prematurely completing the programme.

3. **From Observation 4 to Architectural Boundary Violation**:
   - Group C explicitly attests to "ZERO new database tables" and zero schema modifications.
   - The operational query in Section 13.2 queries table `draft_upload_intents`.
   - Because `draft_upload_intents` does not exist in `psychhub_db`, any execution of this routine will fail with `UndefinedTable`, violating the zero-unsupported-schema boundary.

4. **From Observation 5 to Specification Ambiguity**:
   - The co-existence of two divergent versions of Sections 10 through 17 in the same file creates contradictions regarding endpoint URIs, storage signatures, and checkout contracts.
   - Backend engineers building against this document will encounter ambiguity regarding whether to implement `/heartbeat` or `/progress`, and how to interface with Group A and Group E.

---

## 3. Caveats

- **Scope Boundary**: Review focused strictly on Group C scope (`BE-WS05` and `BE-WS06`), storage boundaries with Group A, financial contracts with Group E, and schema parity with `psychhub_db.models.marketplace` and `learning`.
- **Database Engine Assumption**: Evaluated against PostgreSQL 18.x standard semantics under default READ COMMITTED isolation level as mandated in Section 1.2 and Section 13.1.
- **Wave 1 Constraints**: Assumed that Phase 5 database models cannot be modified during Wave 1; hence mitigations must focus on application-level locks and queries.

---

## 4. Conclusion

**Verdict: REQUEST_CHANGES**

The specification is rejected for Gate G1 sign-off until the following five items are corrected:
1. **Fix Webhook Concurrency Control**: Mandate PostgreSQL advisory locking (`pg_advisory_xact_lock`) on the composite key in Section 13.1, and submit a Wave 2 schema change request for `UniqueConstraint('user_id', 'programme_id')`.
2. **Correct Reconciliation SQL**: Rewrite the query in Section 13.5 to divide by `pp.total_lessons_count` with `LEFT JOIN` and zero-division protection.
3. **Remove Phantom Table**: Remove all references to `draft_upload_intents` in Section 13.2; utilize `resources` unattached queries or R2 bucket lifecycle rules.
4. **Correct Database Schema Annotations**: Update Section 10 to reflect that check constraints and unique constraints on `enrolments` and `lessons` are application-level validations, not PostgreSQL DDL.
5. **Deduplicate Master Document**: Prune lines 1531–2128 to eliminate duplicate sections and resolve naming discrepancies (`/heartbeat` vs `/progress`, storage method names, checkout response schemas).

---

## 5. Verification Method

To independently verify the observations and findings:

1. **Verify Database Model Constraints**:
   Run the following Python script using the workspace environment:
   ```powershell
   $env:PYTHONPATH="c:\Users\Ledisha\Desktop\PsychHub\database\src"
   & "c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\python.exe" -c "
   import psychhub_db.models.marketplace as mp
   print('Enrolment constraints:', [c.name for c in mp.Enrolment.__table__.constraints])
   print('Enrolment indexes:', [i.name for i in mp.Enrolment.__table__.indexes])
   "
   ```
   *Expected Output*: No unique constraints on `(user_id, programme_id)` and no check constraints on `enrolments`.

2. **Verify Phantom Table Absence**:
   ```powershell
   $env:PYTHONPATH="c:\Users\Ledisha\Desktop\PsychHub\database\src"
   & "c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\python.exe" -c "
   from psychhub_db.core.base import Base
   print('draft_upload_intents in DB:', 'draft_upload_intents' in Base.metadata.tables)
   "
   ```
   *Expected Output*: `draft_upload_intents in DB: False`.

3. **Verify Reconciliation Query Discrepancy**:
   Evaluate Section 13.5 query formula for a 10-lesson course with 1 completed lesson:
   `ROUND((1 / 1) * 100, 2) = 100.0%` vs true progress `ROUND((1 / 10) * 100, 2) = 10.0%`.

4. **Verify Document Duplication**:
   Check line 2124 and line 2129 of `psychhub_group_c_backend_specification.md` to confirm the duplicated section headers and conflicting definitions.
