# Adversarial Challenge Report: PsychHub Group C Backend Specification

**Target Document**: `c:\Users\Ledisha\teamwork_projects\psychhub_group_c\psychhub_group_c_backend_specification.md`  
**Inspected Models**: `c:\Users\Ledisha\Desktop\PsychHub\database\src\psychhub_db\models\marketplace\` & `learning\`  
**Challenger**: `challenger_p6_c_2` (Integration & Schema Challenger)  
**Date**: November 10, 2026  
**Parent Conversation ID**: `cb205930-e081-4cd9-99c1-05a44a1a2a44`  

---

## Challenge Summary

**Overall Risk Assessment**: **CRITICAL**  
**Verdict**: **REQUEST_CHANGES**

The specification prepared for Group C (Marketplace & Learning, BE-WS05 & BE-WS06) presents extensive domain mapping and thorough functional descriptions. However, empirical inspection and adversarial verification against the Phase 5 database package (`psychhub_db` v1.0.0) reveal **critical concurrency vulnerabilities**, **a mathematically corrupted reconciliation routine**, **phantom database tables**, **unverified database constraint claims**, and **severe internal document concatenation resulting in conflicting contracts**.

---

## Challenges

### [Critical] Challenge 1: Broken Webhook Idempotency & Race Condition on Concurrent `payment.allocation.completed` Deliveries

- **Assumption Challenged**:
  Section 13.1 (lines 2801–2822) claims that duplicate and concurrent `payment.allocation.completed` webhook events are safely serialized and handled idempotently via:
  ```sql
  SELECT id, status FROM enrolments 
  WHERE user_id = :debtor_id AND programme_id = :target_id 
  FOR UPDATE;
  ```
  with the explicit guarantee:
  > *"1. The composite unique constraint `(user_id, programme_id)` on `enrolments` acts as the ultimate database barrier."*  
  > *"2. The `SELECT ... FOR UPDATE` row lock serializes simultaneous concurrent arrivals of duplicate webhooks."*

- **Attack Scenario & Empirical Proof**:
  1. Under PostgreSQL `READ COMMITTED` isolation (mandated in line 2801), `SELECT ... FOR UPDATE` locks **only existing rows**. When a learner purchases a programme for the first time, no row exists in `enrolments`.
  2. If an upstream payment gateway emits concurrent webhooks (or network retries arrive within milliseconds), Thread A and Thread B both execute `SELECT ... FOR UPDATE`. Both queries return **zero rows**, acquiring **zero locks**.
  3. Both Thread A and Thread B proceed to Step 3b (`INSERT INTO enrolments ...`).
  4. Direct introspection of `psychhub_db.models.marketplace.Enrolment` and migration `031e6e8c762e_initial_schema.py` reveals:
     - **`enrolments` HAS NO UNIQUE CONSTRAINT OR UNIQUE INDEX ON `(user_id, programme_id)`**.
     - Only primary key `id` and foreign keys to `users.id` and `programmes.id` exist.
  5. Empirical execution of concurrent insertions under this exact schema confirmed:
     ```
     Total enrolments inserted for same user and programme: 2
     Result: Duplicate rows exist in DB because table lacks UNIQUE(user_id, programme_id)!
     ```
  6. Thread A and Thread B will each insert an active enrolment. Thread A then inserts into `programme_progress` (for `enrolment_A.id`), and Thread B inserts into `programme_progress` (for `enrolment_B.id`).

- **Blast Radius**:
  The learner receives duplicate entitlements. Future queries (`SELECT ... FROM enrolments WHERE user_id = :u AND programme_id = :p`) return multiple rows, crashing application routes with `MultipleResultsFound` or desynchronizing progress metrics across split enrolment IDs.

- **Mitigation**:
  1. Because Wave 1 restricts altering Phase 5 database schemas, the specification **MUST NOT** rely on a non-existent database constraint or a naked `SELECT ... FOR UPDATE` on empty rows.
  2. Mandate **PostgreSQL transaction-level advisory locks** keyed on the hash of the entity pair:
     ```sql
     SELECT pg_advisory_xact_lock(hashtext(:user_id || ':' || :programme_id));
     ```
     This strictly serializes concurrent workers before querying `enrolments`, guaranteeing that Thread B waits until Thread A commits.
  3. Submit an explicit Wave 2 schema change request to add `UniqueConstraint('user_id', 'programme_id', name='uq_enrolments_user_programme')`.

---

### [Critical] Challenge 2: Mathematically Inverted & Destructive Reconciliation Query in Section 13.5

- **Assumption Challenged**:
  Section 13.5 (lines 2905–2916) defines an asynchronous self-healing Celery/ARQ maintenance query to detect and repair discrepancies in `programme_progress.progress_percentage`:
  ```sql
  SELECT pp.enrolment_id, pp.progress_percentage, 
         ROUND((COUNT(lp.id) FILTER (WHERE lp.status = 'completed')::NUMERIC / COUNT(lp.id)::NUMERIC) * 100, 2) AS calculated_pct
  FROM programme_progress pp
  JOIN lesson_progress lp ON lp.enrolment_id = pp.enrolment_id
  GROUP BY pp.enrolment_id, pp.progress_percentage
  HAVING pp.progress_percentage != ROUND((COUNT(lp.id) FILTER (WHERE lp.status = 'completed')::NUMERIC / COUNT(lp.id)::NUMERIC) * 100, 2);
  ```

- **Attack Scenario & Empirical Proof**:
  1. In the Group C data architecture, `lesson_progress` rows are created lazily when a user visits or interacts with a lesson.
  2. Suppose a programme contains **10 lessons**. A learner enrolls, accesses Lesson 1, and marks it completed. There is now **1 row** in `lesson_progress` (`status='completed'`).
  3. The specification's formula evaluates:
     - `COUNT(lp.id) FILTER (WHERE lp.status = 'completed')` = 1
     - `COUNT(lp.id)` = 1
     - `calculated_pct` = `(1 / 1) * 100` = **100.00%**!
     - True progress should be: `(1 / 10) * 100` = **10.00%**!
  4. The weekly reconciliation worker would detect a discrepancy between `10.00%` and `100.00%` and overwrite the learner's progress to `100.00%` (`is_completed = TRUE`), prematurely completing the programme for learners who only finished their first lesson!
  5. Furthermore, for newly enrolled learners who have not yet accessed any lesson, `JOIN lesson_progress` yields **0 rows**, completely bypassing them or dividing by zero if converted to an outer join without null guards.

- **Blast Radius**:
  Automatic, silent corruption of progress tracking across all active enrolments during maintenance jobs.

- **Mitigation**:
  Rewrite the reconciliation query to calculate progress against `pp.total_lessons_count` (or against active published lessons in `lessons`):
  ```sql
  SELECT pp.enrolment_id, pp.progress_percentage,
         ROUND((COUNT(lp.id) FILTER (WHERE lp.status = 'completed')::NUMERIC / NULLIF(pp.total_lessons_count, 0)::NUMERIC) * 100, 2) AS calculated_pct
  FROM programme_progress pp
  LEFT JOIN lesson_progress lp ON lp.enrolment_id = pp.enrolment_id
  GROUP BY pp.enrolment_id, pp.progress_percentage, pp.total_lessons_count
  HAVING pp.total_lessons_count > 0 
     AND pp.progress_percentage != ROUND((COUNT(lp.id) FILTER (WHERE lp.status = 'completed')::NUMERIC / pp.total_lessons_count::NUMERIC) * 100, 2);
  ```

---

### [High] Challenge 3: Phantom Table `draft_upload_intents` in Section 13.2 Violating Zero-Schema-Change Invariant

- **Assumption Challenged**:
  Section 13.2 (lines 2833–2840) specifies a nightly garbage collection janitor job:
  ```sql
  SELECT storage_ref FROM draft_upload_intents 
  WHERE status = 'awaiting_upload' 
    AND created_at < NOW() - INTERVAL '24 hours';
  ```

- **Attack Scenario & Empirical Proof**:
  1. Full recursive AST inspection of the entire `psychhub_db` repository confirms that table `draft_upload_intents` **does not exist**.
  2. Executing this maintenance job against the database will fail immediately with `psycopg2.errors.UndefinedTable: relation "draft_upload_intents" does not exist`.
  3. This contradicts the foundational attestation in Section 10.1 and Section 16 that Group C introduces *"ZERO new database tables, ZERO duplicate SQLAlchemy models, and ZERO custom schema extensions"*.

- **Blast Radius**:
  Automated janitor tasks fail with unhandled exceptions. Orphaned storage tracking is broken.

- **Mitigation**:
  Align upload cleanup with actual Phase 5 entities (`resources` records unreferenced by `resource_attachments`), or leverage Cloudflare R2 bucket lifecycle rules (which natively expire uncompleted multipart uploads or temporary upload prefixes after 24 hours) without querying a non-existent database table.

---

### [High] Challenge 4: Schema Parity Hallucinations Across `enrolments`, `lessons`, and `programmes`

- **Assumption Challenged**:
  Section 10 claims 1:1 parity with Phase 5 PostgreSQL models and documents constraints as active database schema.

- **Observed Discrepancies**:
  1. **`enrolments` Table**:
     - Line 1549 & Line 2286 claim check constraints: `CK: enrolment_type IN ('free', 'paid')` and `CK: status IN ('active', 'completed', 'revoked', 'expired')` (line 1549) vs `status IN ('active', 'suspended', 'revoked', 'completed')` (line 2286).
     - Line 2290 claims unique index: `ix_enrolments_user_programme: UNIQUE (user_id, programme_id)`.
     - **Empirical Reality**: The Phase 5 `Enrolment` model has **no check constraints**, **no unique constraint**, and **no indexes**.
  2. **`lessons` Table**:
     - Lines 1544, 1627–1628 claim check constraints: `ck_lesson_content_type` (`content_type IN ('video', 'article', 'audio')`) and `ck_lesson_duration_seconds` (`duration_seconds >= 0`).
     - **Empirical Reality**: The Phase 5 `Lesson` model contains **no check constraints**.
  3. **`programmes` Table**:
     - Line 1581 names the status check constraint `ck_programme_publication_status`.
     - **Empirical Reality**: The model in `psychhub_db.models.marketplace` names it `ck_programme_pub_status`.

- **Blast Radius**:
  Developers writing unit tests or application code relying on PostgreSQL to reject invalid statuses (or negative durations) will find that the database accepts them without error unless application-level Pydantic validators are strictly specified and enforced.

- **Mitigation**:
  Update Section 10 to accurately document the physical Phase 5 schema. Clarify that validations for `enrolment.status`, `enrolment.enrolment_type`, `lesson.content_type`, and `lesson.duration_seconds` are **application-level invariants** enforced by FastAPI/Pydantic schemas rather than PostgreSQL DDL check constraints.

---

### [Medium] Challenge 5: Severe Document Duplication & Divergent Sections (Dual Sections 10–17)

- **Assumption Challenged**:
  The specification is expected to be a clean, non-duplicated engineering standard.

- **Observed Duplication**:
  - Lines 1531–2128 contain an earlier draft of Deliverables 9–14 (Sections 10 to 17), ending with a sign-off at line 2124.
  - Lines 2129–3193 append a second, expanded iteration of Deliverables 9–14 (Sections 10 to 17).
  - This results in two competing Section 10s, Section 11s, Section 12s, Section 13s, Section 14s, Section 15s, Section 16s, and Section 17s within the same document.

- **Resulting Inconsistencies & Contradictions**:
  1. **Storage Interface Contract**:
     - Section 8.1 (lines 888–925) defines `verify_object_exists(bucket, object_key) -> ObjectMetadata` and returns `str` for presigned download.
     - Section 11.2 (lines 2449–2482) defines `check_object_exists(bucket_alias, object_key) -> bool` and returns `PresignedDownloadResponse`.
     - Section 8.2 defines object keys as `marketplace/programmes/...` while Section 11.2 defines keys as `media/programmes/...`.
  2. **Endpoint 30 Path Mismatch**:
     - Section 9 (line 1445) defines: `POST /api/v1/learner/programmes/{slug}/lessons/{lesson_slug}/heartbeat`.
     - Section 13.3 (line 2849) and Section 15 UDR-C-04 (line 3095) specify: `POST /api/v1/learner/programmes/{slug}/lessons/{lesson_slug}/progress`.
  3. **Global Path Prefix Drift**:
     - Sections 2, 7, and 8 reference paths with `/v1/...` (e.g., lines 940, 946, 952).
     - Section 9 establishes `/api/v1/...` as the authoritative global prefix.
  4. **Checkout Response Contract**:
     - Section 9 Endpoint 26 (lines 1386–1399) returns direct M-Pesa STK push parameters (`paybill`, `account_reference`, `prompt_type`).
     - Section 11.4 (lines 2539–2544) states Group E returns a hosted redirect `checkout_session_url`.

- **Blast Radius**:
  Engineering teams implementing from different sections will build incompatible endpoints and discordant integration adapters.

- **Mitigation**:
  Consolidate the specification into a single linear sequence. Prune the stale earlier block (lines 1531–2128), reconcile the storage protocol method names and return types with Group A, harmonize Endpoint 30 to `/heartbeat` (or `/progress`), and standardize on `/api/v1/`.

---

### [Medium] Challenge 6: Lesson Slug Resolution Ambiguity Without Scoping Constraints

- **Assumption Challenged**:
  Endpoints 29, 30, and 31 resolve lessons via URL path:
  `/api/v1/learner/programmes/{slug}/lessons/{lesson_slug}`.

- **Observed Vulnerability**:
  1. In the Phase 5 schema, `lessons.slug` has **no unique constraint** either globally, per-programme, or per-module. (Only `UniqueConstraint("module_id", "display_order")` exists).
  2. If an author titles two lessons "Overview" in Module 1 and Module 2, both will receive slug `overview`.
  3. While Endpoint 24 includes `{module_order}` (`/modules/{module_order}/lessons/{lesson_slug}/preview`), Endpoints 29, 30, and 31 omit `{module_order}` entirely.
  4. A query `WHERE p.slug = :prog_slug AND l.slug = :lesson_slug` will return multiple lesson records.

- **Blast Radius**:
  Non-deterministic lesson retrieval, broken video player loading, and progress checkpoints attributed to the wrong lesson.

- **Mitigation**:
  Explicitly mandate in Section 2.3 and Section 9 Endpoint 14 that lesson slugs must be unique within a programme, enforced by an application-level uniqueness validation check before insert or update.

---

## Stress Test Results

| Test Scenario | Evaluated Invariant | Expected Behavior | Actual Behavior in Spec | Status |
|---|---|---|---|:---:|
| **Concurrent Payment Webhooks** | Idempotency on `payment.allocation.completed` under READ COMMITTED | Exactly 1 enrolment created; 2nd request rejected/ignored | `SELECT ... FOR UPDATE` locks 0 rows; both insert; DB lacks UNIQUE constraint | **FAIL** |
| **Progress Reconciler Execution** | Mathematical accuracy of `calculated_pct` for partially attempted courses | Recalculate based on total lessons in course (1 of 10 = 10%) | Divides by `COUNT(lp.id)` (1 of 1 = 100%); inflates progress to 100% | **FAIL** |
| **Nightly Garbage Collection** | Clean up abandoned storage uploads in Cloudflare R2 | Query valid DB tables or R2 bucket lifecycle | Queries non-existent table `draft_upload_intents`; fails with UndefinedTable | **FAIL** |
| **Database DDL Integrity** | Schema parity between Section 10 and Phase 5 SQLAlchemy models | Exact match on columns, types, and DDL constraints | Claims 5 non-existent DB constraints on `enrolments` and `lessons` | **FAIL** |
| **Storage Contract Protocol** | Unambiguous shared interface with Group A | Single authoritative method signature and key format | Drift between Section 8 (`verify_object_exists`) and Section 11 (`check_object_exists`) | **FAIL** |
| **Checkout Flow Contract** | Client payment initialization | Consistent contract between Group C and Group E | Endpoint 26 specifies M-Pesa STK push; Section 11.4 specifies hosted URL | **FAIL** |

---

## Unchallenged Areas

- **Programme Content Tree Hierarchy (Section 2.2, Section 4)**: The 4-tier model (Programme $\rightarrow$ Module $\rightarrow$ Lesson $\rightarrow$ Resource) is robust, elegant, and fully aligned with relational database best practices.
- **Direct Publishing & Versioning Policy (Section 5, UDR-C-03)**: The direct publishing model with pre-publication checklist and additive-only modification policy is well thought out and protects active learners.
- **Discrete Completion Enforcement (Section 7, Section 13.3)**: The principle that streaming or viewing never automatically marks a lesson completed is rigorously preserved across all layers.
- **Storage Boundary Discipline (Section 8)**: Group C strictly avoids direct imports of `boto3` or Cloudflare R2 SDKs, maintaining modularity.

---

## Required Modifications for Sign-Off

To achieve **APPROVAL (Gate G1)**, the authoring group must execute the following revisions:

1. **Fix Concurrency Control in Section 13.1 & Section 11.4**:
   - Replace the ineffective `SELECT ... FOR UPDATE` on empty rows with a transaction-scoped PostgreSQL advisory lock:
     `SELECT pg_advisory_xact_lock(hashtext(:user_id || ':' || :programme_id));`
   - Document that application-level locking is required due to the absence of `UNIQUE(user_id, programme_id)` in Phase 5 `enrolments`.
2. **Correct Reconciliation Query in Section 13.5**:
   - Update the SQL query to calculate percentage against `pp.total_lessons_count` with `LEFT JOIN` and zero-division guards.
3. **Eliminate Phantom Table `draft_upload_intents`**:
   - Remove SQL references to `draft_upload_intents` in Section 13.2. Rely on `resources` unattached queries or Cloudflare R2 native bucket lifecycle policies.
4. **Correct Database Schema Annotations in Section 10**:
   - Accurately document the Phase 5 schema, removing claims of database-level check constraints on `enrolments` and `lessons`. Specify them as application-level validations.
5. **Deduplicate the Master Specification**:
   - Remove lines 1531–2128 to eliminate duplicate sections.
   - Harmonize Endpoint 30 path naming (`/heartbeat` vs `/progress`).
   - Harmonize Group A storage service method signatures (`check_object_exists` vs `verify_object_exists`) and response schemas.
   - Harmonize Endpoint 26 checkout response with Group E's contract.
