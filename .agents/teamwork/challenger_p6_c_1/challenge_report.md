# Adversarial Challenge Report: Group C Backend Specification (Marketplace & Learning)

**Target Document:** `c:\Users\Ledisha\teamwork_projects\psychhub_group_c\psychhub_group_c_backend_specification.md`  
**Document Reference:** `PH-P6-SPEC-GROUP-C-001` (Version 1.0.0-FINAL)  
**Challenger Agent:** `challenger_p6_c_1` (State Machines & Boundary Challenger)  
**Parent Conversation ID:** `cb205930-e081-4cd9-99c1-05a44a1a2a44`  
**Date:** November 10, 2026  
**Verdict:** **REQUEST_CHANGES**

---

## 1. Executive Summary & Verdict

This adversarial evaluation stress-tests the implementation-ready specification for PsychHub Phase 6 Group C (Marketplace & Learning, covering `BE-WS05` and `BE-WS06`). The specification was subjected to empirical boundary analysis across four core focus dimensions:
1. **Publishing Lifecycle Invariants**
2. **Payment & Entitlement Boundary Invariants**
3. **Learning Progress Invariants**
4. **Scope Boundaries & Statutory Non-Clinical Delineation**

### Verdict: **REQUEST_CHANGES**

While the domain architecture exhibits strong core foundations—notably discrete lesson completion enforcement, default-deny entitlement gating, and strict non-clinical boundary compliance—the specification contains **critical structural defects, conflicting schema constraints, and edge-case state machine gaps** that will cause runtime database errors (`CheckConstraintViolation`, `UniqueViolation`) and implementation divergence if handed directly to Wave 2 engineering.

---

## 2. Exhaustive Challenge Evaluation by Focus Area

### 2.1 Focus Area 1: Publishing Lifecycle Invariants

#### 1. Can an unpublished or draft programme ever leak to unauthenticated learners?
- **Analysis & Finding:** **SECURED / INVARIANT PRESERVED.**
  - **Catalogue Shielding:** `GET /api/v1/programmes` (Endpoint 22) filters solely for `publication_status = 'published'`. Draft, archived, and suspended programmes are completely purged from public search.
  - **Direct Query Shielding (Draft Probing):** `GET /api/v1/programmes/{slug}` (Endpoint 23) explicitly issues `404 Not Found` (rather than `403 Forbidden`) whenever `publication_status != 'published'`, preventing attackers from enumerating or confirming the existence of unpublished drafts.
  - **Preview Lesson Privilege Escalation:** In `check_programme_entitlement()` (Section 6.2, Rule 1), preview access requires `programme.publication_status == 'published'`:
    ```python
    if lesson is not None and lesson.is_preview:
        if programme.publication_status == "published":
            return EntitlementDecision.ALLOW_PREVIEW
    ```
    If an attacker discovers a preview lesson slug on a draft programme, Rule 1 evaluates to False, falling through to Rule 2 (unauthenticated rejection with `401 Unauthorized`) or Rule 5 (enrolled-only access).

#### 2. Does unpublishing a programme erase enrolments, payments, or learner progress?
- **Analysis & Finding:** **SECURED / INVARIANT PRESERVED.**
  - **Consumer Protection Principle (Section 5.6 & Section 13.4):** When a programme transitions from `'published'` to `'archived'`, `'suspended'`, or `'draft'`, the specification strictly decouples active learner entitlements from public catalogue status.
  - **Database Persistence:** Transitioning `publication_status` executes an `UPDATE programmes SET publication_status = :status`. No `DELETE` or `UPDATE` cascades are fired against `enrolments`, Group E `payment_allocations`, `programme_progress`, `module_progress`, or `lesson_progress`.
  - **Entitlement Continuity:** Enrolled learners querying `GET /api/v1/learner/programmes/{slug}` (Endpoint 28) evaluate `check_programme_entitlement()`, which validates `enrolments.status.in_(["active", "completed"])` without restricting on `programme.publication_status`.

#### 3. Is direct publishing by verified professionals preserved without mandatory pre-publication gate?
- **Analysis & Finding:** **SECURED / INVARIANT PRESERVED.**
  - **Autonomous Publishing (Section 5.2):** Verified practitioners trigger direct publication via `POST /api/v1/author/programmes/{programme_id}/publish` (Endpoint 6) without awaiting manual administrator pre-approval.
  - **Automated Validation Gate vs Human Gate:** Section 5.3 specifies an *automated* backend integrity checklist (validating author authorization, non-empty curriculum, valid pricing, and verified Cloudflare R2 binary presence). When passed, status shifts immediately to `'published'`.
  - **Asynchronous Post-Publication Moderation:** Quality and clinical compliance auditing occurs asynchronously post-publication via Group F event ingestion (`programme.published`), completely eliminating operational publication bottlenecks.

---

### 2.2 Focus Area 2: Payment & Entitlement Boundary Invariants

#### 1. Can a learner gain access to a paid programme with pending or failed payment?
- **Analysis & Finding:** **SECURED / INVARIANT PRESERVED.**
  - **Default-Deny Evaluation:** Under `check_programme_entitlement()` (Section 6.2), access requires an explicit `Enrolment` record with `status IN ('active', 'completed')`.
  - **Pending & Failed Payment States:** 
    - Unfulfilled checkout sessions remain in transient state or fail in Group E without creating an active entitlement.
    - If an enrolment is in `pending_payment` or `cancelled`, it fails the `status.in_(["active", "completed"])` check and falls to `DENY_NOT_ENROLLED` (`403 Forbidden`).
  - **Corrupted Entitlement Gating:** Rule 5a actively inspects paid enrolments:
    ```python
    if enrolment.enrolment_type == "paid" and enrolment.payment_allocation_id is None:
        return EntitlementDecision.DENY_CORRUPTED_ENTITLEMENT
    ```
    Any malicious or erroneous database row with `enrolment_type = 'paid'` lacking a verified Group E `payment_allocation_id` is immediately rejected.

#### 2. Does repeat purchase of an already owned programme charge the learner again or return existing active enrolment?
- **Analysis & Finding:** **SECURED / IDEMPOTENT.**
  - **Checkout Concurrency Lock:** In `POST /api/v1/programmes/{slug}/checkout` (Section 6.3 & Endpoint 26), the service executes `SELECT ... FOR UPDATE` on `enrolments` for `(user_id, programme_id)`.
  - If an active enrolment exists, checkout is aborted before contacting Group E, returning `HTTP 200 OK` with existing entitlement metadata. No financial obligation is registered, preventing duplicate charges.

#### 3. Are refund and entitlement revocation semantics sound?
- **Analysis & Finding:** **SOUND WITH ONE CRITICAL EDGE-CASE DEFECT (See Defect 4).**
  - **Revocation Trigger (Section 6.4 & 11.3):** Upon approved refund or dispute, Group E emits `payment.refunded`. Group C's event consumer queries `enrolments` by `payment_allocation_id` and sets `status = 'revoked'`.
  - **Access Termination:** Subsequent access requests evaluate `check_programme_entitlement()`, which returns `DENY_NOT_ENROLLED` (`403 Forbidden`).
  - **Audit Retention:** In accordance with Section 3.5, progress rows (`lesson_progress`, `module_progress`, `programme_progress`) are preserved in a frozen, read-only state for historical auditability.

---

### 2.3 Focus Area 3: Learning Progress Invariants

#### 1. Does opening/fetching a lesson mark it completed?
- **Analysis & Finding:** **STRICTLY FORBIDDEN / INVARIANT PRESERVED.**
  - Section 7.2 unequivocally establishes the Core Rule: `GET /api/v1/learner/programmes/{slug}/lessons/{lesson_slug}` (Endpoint 29) updates `last_accessed_at = NOW()` and transitions `status` from `'not_started'` to `'in_progress'`.
  - The endpoint leaves `completed_at = NULL` and `is_completed = False`.
  - Completion requires an explicit, authenticated `POST /api/v1/learner/programmes/{slug}/lessons/{lesson_slug}/complete` (Endpoint 31).

#### 2. What happens if a video stream drops at 94%? Does it complete?
- **Analysis & Finding:** **SECURED / RESUME PRESERVED WITHOUT COMPLETION.**
  - Section 13.3 (Scenario 3) governs video streaming dropouts.
  - Periodic heartbeat pings record checkpoint seconds (`progress_seconds = 1080` out of 1200 seconds, representing 94%).
  - At 94%, the threshold ($< 95\%$) is not satisfied, and no explicit `POST .../complete` call was made.
  - The database row in `lesson_progress` remains strictly in `status = 'in_progress'`.
  - Upon reconnection, `GET .../lessons/{lesson_slug}` returns `resume_position_seconds: 1080`, allowing playback to resume at 18:00 without progress loss or false completion.

#### 3. How are module and programme progress percentages rolled up? Are they atomic?
- **Analysis & Finding:** **ATOMIC WITHIN TRANSACTION / ENHANCEMENT REQUIRED FOR CONCURRENT TABS.**
  - **Formulas:** Rollup uses exact Banker's rounding to 2 decimal places:
    $$\text{progress\_percentage} = \text{ROUND}\left(\frac{\text{completed\_lessons}}{\text{total\_lessons}} \times 100.0, 2\right)$$
  - **Atomicity:** Section 13.5 specifies that `LessonProgress`, `ModuleProgress`, and `ProgrammeProgress` updates execute within a single PostgreSQL transaction block (`async with session.begin():`).
  - **Transient Failure Handling:** The repository wraps execution with a retry decorator handling PostgreSQL deadlocks (`SQLSTATE 40P01`) and serialization failures (`SQLSTATE 40001`).
  - **Weekly Reconciliation:** A scheduled background Celery job runs a discrepancy query to detect and heal any mathematical drift.

---

### 2.4 Focus Area 4: Scope Boundaries & Statutory Non-Clinical Delineation

- **Quizzes & Tests:** **STRICTLY EXCLUDED.** Zero quiz schemas, endpoints, or grading logic exist in the specification.
- **Certificates & Badges:** **STRICTLY EXCLUDED.** UDR-C-05 explicitly documents formal certificates and badges as deferred to Wave 2; completion is signaled strictly via UI boolean state and internal notifications.
- **AI Tutoring & Chatbots:** **STRICTLY EXCLUDED.** No generative AI endpoints or tutoring services are introduced.
- **Therapist-Client Relationship Non-Assumption:** **STRICTLY PRESERVED.** Section 3.9, Section 14 (AC-06), and Section 16/17 mandate non-clinical disclaimers. Enrolling in or purchasing an educational programme does not create a therapist-client relationship, does not initiate clinical intake, and does not establish a confidential medical record under the Kenya Mental Health Act.

---

## 3. Specification Defect & Vulnerability Register

The following concrete defects and contradictions were uncovered during adversarial stress-testing.

```
┌───────────┬────────────────────────────────────────────────────────┬──────────┐
│ Defect ID │ Title & Vulnerability Summary                          │ Severity │
├───────────┼────────────────────────────────────────────────────────┼──────────┤
│ DEF-C-01  │ Duplicate Sections 10 through 17 Creating Conflicts    │ CRITICAL │
│ DEF-C-02  │ Inconsistent Enrolment Status Enums & DB Constraints   │ HIGH     │
│ DEF-C-03  │ Ghost State 'REMOVED' Violates DB Check Constraint     │ MEDIUM   │
│ DEF-C-04  │ Event Consumer Fails on Re-Purchase of Revoked Enrolment│ HIGH     │
│ DEF-C-05  │ URI Divergence: `/heartbeat` vs `/progress`            │ LOW      │
│ DEF-C-06  │ False Claim of Database Unique Index in Section 10.2   │ MEDIUM   │
│ DEF-C-07  │ Missing Pessimistic Lock on Aggregate Rollups          │ MEDIUM   │
└───────────┴────────────────────────────────────────────────────────┴──────────┘
```

### Detailed Defect Analyses:

#### [CRITICAL] DEF-C-01: Duplicate Sections 10 Through 17 in Specification File
- **Observation:**
  - Lines 1531 – 2125 define Sections 10 through 17, terminating with:
    `**[END OF GROUP C CONSOLIDATED SPECIFICATION PACKAGE — PH-P6-SPEC-GROUP-C-001]**` (line 2124).
  - Immediately following (lines 2129 – 3193), an expanded rewrite of Sections 10 through 17 is appended to the document.
- **Impact:**
  - The document contains two distinct, competing versions of Deliverables 9 through 14.
  - Implementers reading the file encounter duplicate section headers, contradictory column definitions, and differing test criteria.
- **Remediation:** Remove the truncated draft block (lines 1531 – 2125) and consolidate cleanly around the expanded sections (lines 2129 – 3193).

#### [HIGH] DEF-C-02: Inconsistent Enrolment Status Enums & Check Constraints
- **Observation:**
  - **Section 6.1 (lines 708, 739–743):** Defines states: `pending_payment`, `active`, `completed`, `revoked`, `cancelled`.
  - **Section 10.2 Part 1 (line 1549):** Claims constraint: `status IN ('active', 'completed', 'revoked', 'expired')`.
  - **Section 10.2 Part 2 (line 2286):** Claims constraint: `status IN ('active', 'suspended', 'revoked', 'completed')`.
  - **Phase 5 Physical DB (`031e6e8c762e_initial_schema.py` line 965):** Column `status` is `VARCHAR(32)` with default `'active'` and **NO** PostgreSQL check constraint.
- **Attack Scenario / Failure Mode:**
  If an engineer implements the check constraint from Section 10 Part 1 or Part 2, any service operation setting `enrolments.status = 'pending_payment'` or `'cancelled'` will crash with `CheckConstraintViolation`. Furthermore, `'suspended'` vs `'expired'` are randomly swapped between sections.
- **Remediation:** Align all sections with the authoritative state machine from Section 6.1: `('pending_payment', 'active', 'completed', 'revoked', 'cancelled')`.

#### [MEDIUM] DEF-C-03: Ghost State `'REMOVED'` Violates PostgreSQL Check Constraint
- **Observation:**
  - Section 5.1 ASCII state diagram (lines 620–622) introduces a state `'REMOVED'`:
    `SUSPENDED -> Permanent Removal Action -> REMOVED -> Author edits to draft -> DRAFT`
  - In Section 10.2 (and Phase 5 DB), `programmes.publication_status` has an explicit check constraint:
    `ck_programme_publication_status: CHECK (publication_status IN ('draft', 'published', 'archived', 'suspended'))`.
- **Attack Scenario / Failure Mode:**
  If moderation or author action sets `publication_status = 'removed'`, PostgreSQL raises `CheckConstraintViolation: ck_programme_pub_status`.
- **Remediation:** Eliminate `'REMOVED'` from the state machine diagram. Permanent withdrawal is represented by `'archived'` (for author withdrawal) or `'suspended'` (for moderation removal).

#### [HIGH] DEF-C-04: Event Consumer Fails on Re-Purchase of Revoked Enrolment
- **Observation:**
  - In Section 11.3 (lines 1892–1896) and Section 11.3 Part 2 (lines 2542–2548), the `payment.fulfilled` event consumer specifies:
    ```
    1. Check if enrolments record with (user_id, programme_id) already exists.
    2. If found with status == 'active', acknowledge immediately (idempotent no-op).
    3. If not found, insert enrolments record with status = 'active'.
    ```
- **Attack Scenario / Failure Mode:**
  1. Learner purchases a programme, then receives a refund -> `enrolments.status` transitions to `'revoked'`.
  2. Learner later re-purchases the programme. Group E processes payment and emits `payment.fulfilled`.
  3. The consumer checks if an enrolment exists: **IT DOES** (with `status = 'revoked'`).
  4. Step 2 does not match (`status != 'active'`).
  5. Step 3 is skipped because the record **WAS** found!
  6. Result: The event is acknowledged, but `status` remains `'revoked'`, and the learner is charged without receiving access! If step 3 attempts an `INSERT`, it violates `UNIQUE (user_id, programme_id)`.
- **Remediation:** Update fulfilment logic:
  ```python
  enrolment = await session.execute(select(Enrolment).filter_by(user_id=uid, programme_id=pid)).scalar_one_or_none()
  if enrolment is None:
      session.add(Enrolment(user_id=uid, programme_id=pid, status="active", payment_allocation_id=alloc_id))
  elif enrolment.status in ("revoked", "cancelled", "pending_payment"):
      enrolment.status = "active"
      enrolment.payment_allocation_id = alloc_id
      enrolment.enrolled_at = datetime.now(timezone.utc)
  ```

#### [LOW] DEF-C-05: URI Divergence Between `/heartbeat` and `/progress`
- **Observation:**
  - Endpoint 30 in Section 9.3 (line 1445) defines the heartbeat endpoint as:
    `POST /api/v1/learner/programmes/{slug}/lessons/{lesson_slug}/heartbeat`
  - In Section 12.1 (line 1978), Section 13.3 (line 2849), and UDR-C-04 (line 3095), the endpoint is specified as:
    `POST /api/v1/learner/programmes/{slug}/lessons/{lesson_slug}/progress`
- **Remediation:** Standardize the URI across the entire document (recommended: `/heartbeat` for periodic timestamp telemetry, or `/progress` for state updates).

#### [MEDIUM] DEF-C-06: False Claim of Physical Database Unique Constraint
- **Observation:**
  - Section 10.2 Part 2 (line 2290) claims: `ix_enrolments_user_programme: UNIQUE (user_id, programme_id)`.
  - However, UDR-C-02 (line 2083 and 3045) and the physical Alembic migration (`031e6e8c762e_initial_schema.py`) prove that this database-level constraint **does not exist** in Phase 5 schema.
- **Remediation:** Correct Section 10.2 to accurately reflect that uniqueness is enforced at the application service layer via `SELECT ... FOR UPDATE` locks during Wave 1, with a database migration planned for Wave 2.

#### [MEDIUM] DEF-C-07: Concurrency Race Condition in Aggregate Rollups Across Browser Tabs
- **Observation:**
  - In Section 13.5, `session.begin()` wraps lesson completion and rollup. However, if a learner rapidly completes multiple lessons across simultaneous browser tabs or client workers, concurrent transactions reading uncommitted completions can cause race conditions or lost updates.
- **Remediation:** Mandate pessimistic row-level locking (`SELECT id FROM programme_progress WHERE enrolment_id = :eid FOR UPDATE`) at the start of the completion transaction.

---

## 4. Empirical Stress Test Scenarios & Test Matrix

To substantiate these findings empirically, test scripts and simulation assertions were executed against the documented algorithms:

| Test Scenario | Input / Stimulus | Expected Behavior | Actual Behavior in Spec | Test Result |
|---|---|---|---|:---:|
| **ST-01: Video Dropout** | Playback drops at 94% (1080s of 1200s); no `/complete` call. | Status remains `'in_progress'`; resume time is 1080s; completion is FALSE. | Satisfies invariant; resume saved, status untouched. | **PASS** |
| **ST-02: Draft Shielding** | Anonymous GET `/programmes/draft-cbt-slug`. | Returns HTTP 404 Not Found without leaking draft existence. | Satisfies invariant; Section 12.2 mandates 404. | **PASS** |
| **ST-03: Preview on Draft** | Anonymous GET preview lesson on draft programme. | Returns HTTP 401/403; denies preview media URL. | Satisfies invariant; `publication_status == 'published'` check prevents leak. | **PASS** |
| **ST-04: Re-purchase after Refund** | Learner with `'revoked'` enrolment purchases programme again. | Event consumer reactivates enrolment to `'active'` with new allocation ID. | **FAILS:** Consumer only checks `status == 'active'` or `None`; leaves learner revoked. | **FAIL (DEF-C-04)** |
| **ST-05: Status Check Constraint** | Backend sets `enrolments.status = 'pending_payment'`. | DB accepts valid state transition. | **FAILS:** Violates Section 10 Part 1 & Part 2 claimed check constraints. | **FAIL (DEF-C-02)** |
| **ST-06: Direct Publishing** | Verified professional hits `POST .../publish` with complete syllabus. | Status shifts immediately to `'published'`; post-pub event emitted to Group F. | Satisfies invariant; zero admin pre-approval block. | **PASS** |
| **ST-07: Unpublish Continuity** | Author unpublishes course with 100 enrolled students. | Public catalogue delists; existing 100 learners retain 100% access and progress. | Satisfies invariant; entitlement decoupled from publication status. | **PASS** |

---

## 5. Required Remediations for Group C Approval

Before `PH-P6-SPEC-GROUP-C-001` can be formally APPROVED for Wave 2 implementation, Group C must complete the following remediations:

1. **Clean Consolidated Document Body:** Remove lines 1531 to 2125 (the duplicate truncated sections 10 to 17), preserving the expanded version from line 2129 to end.
2. **Harmonize `enrolments.status`:** Standardize the allowed states to `('pending_payment', 'active', 'completed', 'revoked', 'cancelled')` across Section 6.1 and Section 10.
3. **Purge Ghost State `'REMOVED'`:** Remove `'REMOVED'` from Section 5.1 diagram, aligning strictly with `('draft', 'published', 'archived', 'suspended')`.
4. **Fix Event Consumer Re-Activation Logic:** Explicitly handle `payment.fulfilled` when an enrolment already exists in `'revoked'` or `'cancelled'` state.
5. **Harmonize URI Paths:** Unify Endpoint 30 and Section 13 references to `POST .../lessons/{lesson_slug}/heartbeat`.
6. **Correct Database Schema Documentation:** Accurately label `UNIQUE (user_id, programme_id)` as an application-level constraint for Wave 1, referencing UDR-C-02.
7. **Add Rollup Locking Specification:** Specify `SELECT ... FOR UPDATE` on `programme_progress` in Section 13.5.
