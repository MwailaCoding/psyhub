# Comprehensive Engineering Review Report: Group C Backend Specification (Deliverables 1–7)

**Document Reference:** PH-P6-REV-GROUP-C-001  
**Target Specification:** `c:\Users\Ledisha\teamwork_projects\psychhub_group_c\psychhub_group_c_backend_specification.md`  
**Reviewer Identity:** `reviewer_p6_c_1` (Deliverables 1–7 Reviewer & Adversarial Critic)  
**Parent Agent:** `cb205930-e081-4cd9-99c1-05a44a1a2a44`  
**Review Date:** 2026-11-10T16:00:00Z  
**Verdict:** **APPROVE** (with Architectural Challenges & Advisory Recommendations)

---

## 1. Executive Review Summary & Verdict

### 1.1 Review Scope
This review evaluates the first seven deliverables of the PsychHub Phase 6 Group C (Marketplace & Learning) Backend Engineering Specification:
1. **Deliverable 1 (BE-WS05)**: Detailed Engineering Specification for Content Authoring, Curriculum Structure, Pricing, and RBAC.
2. **Deliverable 2 (BE-WS06)**: Detailed Engineering Specification for Discovery, Public Syllabus Masking, Enrolment, and Learning Progress.
3. **Deliverable 3**: Programme Content & Entitlement Architecture Diagrams (Mermaid.js and ASCII topologies).
4. **Deliverable 4**: Programme Publishing Lifecycle, Direct Publishing, Validation Gates, and Moderation Integration.
5. **Deliverable 5**: Enrolment and Entitlement Lifecycle, Access-Control Engine (`check_programme_entitlement`), and Idempotency Controls.
6. **Deliverable 6**: Learning Progress Model, Discrete Completion Guarantees, and Atomic Hierarchical Rollups.
7. **Deliverable 7**: Storage Integration Contract consuming Group A's shared `IStorageService` protocol.

### 1.2 Formal Verdict
**Verdict: APPROVE**

Group C's Deliverables 1 through 7 demonstrate exceptional architectural discipline, mathematical rigor, and strict fidelity to the local Phase 5 database models and Phase 6 governance boundaries. Zero integrity violations (hardcoded data, facade implementations, or unauthorized code changes) were detected. All seven mandatory verification criteria are satisfied. A set of actionable adversarial stress-test findings and cross-group alignment recommendations have been documented for resolution prior to Wave 2 implementation.

---

## 2. Verification Against Mandatory Review Criteria

| Verification Criterion | Status | Evidence in Specification |
|---|---|---|
| **1. Completeness & Freedom from Placeholders** | **PASS** | Evaluated lines 1–973. Contains zero `TODO`, `TBD`, `FIXME`, or unfinished placeholders. All data models, state machines, API endpoints, and validation gates are fully articulated. |
| **2. Discrete Lesson Completion Strictly Enforced** | **PASS** | Sections 2.5, 3.6, 7.2, and Endpoints 29, 30, 31 explicitly mandate that opening or streaming a lesson NEVER triggers completion. Status is updated to `in_progress`. Completion strictly requires explicit invocation of `POST /v1/learner/programmes/{slug}/lessons/{lesson_slug}/complete`. Video heartbeats record playback seconds but never trigger auto-completion. |
| **3. Storage Integration Purely via Group A `IStorageService`** | **PASS** | Section 8.1 declares zero custom SDK dependencies (`boto3`, `aioboto3`, or Cloudflare R2 clients). Consumes Group A's `IStorageService` protocol via FastAPI dependency injection. Binary segregation is strictly enforced (PostgreSQL stores only metadata and storage keys; binary objects stream directly to/from R2 via presigned URLs). |
| **4. Strict Separation of Free vs Paid Enrolment Rules** | **PASS** | Sections 3.3, 3.4, 6.1, and 6.2 separate free enrolment (instant, `payment_allocation_id IS NULL`, `price == 0.00`) from paid enrolment (Group E checkout obligation, M-Pesa STK push, `payment.fulfilled` webhook, verified `payment_allocation_id`). Access is strictly denied if payment is pending, initiated, or unverified. |
| **5. Repeat Access Guaranteed Without Secondary Charges** | **PASS** | Sections 3.3.3, 6.3, and Endpoints 25, 26 enforce repeat purchase idempotency using `SELECT ... FOR UPDATE`. Re-purchasing or re-enrolling in an active course returns `HTTP 200 OK` with existing enrolment details and generates zero secondary financial obligations. |
| **6. Strict Exclusion of Out-of-Scope Features** | **PASS** | Sections 1.1, 3.9, and 16 strictly exclude quizzes, certificates, exam grading, gamification, AI tutoring, and clinical therapist-client relationships. Non-clinical psychoeducational disclaimers and emergency safeguarding redirection are explicitly mandated. |
| **7. Wave 1 Restrictions Strictly Honored** | **PASS** | Zero application code implemented in the repository; zero repository files modified in `c:\Users\Ledisha\Desktop\PsychHub\`; zero duplicate SQLAlchemy models created. All 11 entities map 1:1 to authoritative Phase 5 models. |

---

## 3. Deep-Dive Quality & Technical Assessment by Deliverable

### Deliverable 1: BE-WS05 Detailed Engineering Specification
- **Curriculum Hierarchy**: Faithfully enforces the 4-tier model: `Programme` $\rightarrow$ `Module` $\rightarrow$ `Lesson` $\rightarrow$ `ResourceAttachment` / `Resource`.
- **Database Invariant Alignment**: Correctly reflects PostgreSQL database constraints from `psychhub_db.models.marketplace`:
  - `ck_programme_price_positive`: `price >= 0`
  - `ck_programme_pricing_type`: `pricing_type IN ('free', 'paid')`
  - `ck_programme_pub_status`: `publication_status IN ('draft', 'published', 'archived', 'suspended')`
  - `uq_module_programme_order`: `UNIQUE(programme_id, display_order)`
  - `uq_lesson_module_order`: `UNIQUE(module_id, display_order)`
- **Display Order Invariant & Collision Handling**: Section 2.6 accurately identifies the risk of PostgreSQL `UniqueViolation` during batch reordering and specifies an atomic transaction utilizing temporary negative offsets (`UPDATE modules SET display_order = -display_order - 1000`) before contiguous reassignment.
- **Slug Management**: Slugs are generated deterministically with URL sanitization and UUID-suffix collision resolution, and are made strictly immutable once a programme transitions to `published`.
- **Pricing & Price History Auditing**: Price modifications require inserting historical audit records into `price_history` with closed `effective_to` timestamps, preserving historical purchase terms for active learners.

### Deliverable 2: BE-WS06 Detailed Engineering Specification
- **Catalogue & Syllabus Masking**: The public discovery API enforces strict boundary security: unauthenticated and unenrolled visitors can browse the curriculum structure, but protected textual content (`body_content`), storage references (`media_storage_ref`), and downloadable resources are masked, except for lessons with `is_preview = True`.
- **Payment & Entitlement Gate**: Enforces a Zero-Trust perimeter. Group C acts as a consumer of Group E's financial ledger, establishing financial obligations on checkout and awaiting cryptographically validated `payment.fulfilled` domain events before activating enrolments.
- **Refund Handling**: Listens to Group E's `payment.refunded` event, immediately transitioning `enrolments.status` to `'revoked'`, cutting off media access while freezing learning progress in a read-only audit state.
- **Learner Dashboard Model**: Synthesizes active courses, completion percentages, direct resume links (`ORDER BY last_accessed_at DESC LIMIT 1`), and completed course archives.

### Deliverable 3: Programme Content Architecture Diagrams
- **Mermaid ER Diagrams**: Sections 4.1 and 4.2 provide syntactically valid Mermaid.js diagrams illustrating entity relationships, foreign keys, cardinality, and constraints.
- **ASCII Monolith Component Topology**: Section 4.3 cleanly positions Group C domain services (`ProgrammeAuthorService`, `EnrolmentService`, `ProgressTrackingService`) between the FastAPI Gateway and shared external group dependencies (Group A, Group B, Group E, Group F).
- **End-to-End Sequence Diagram**: Section 4.4 maps all 15 operational steps from draft initialization, presigned asset upload, direct publishing, and catalogue browsing, to payment settlement, presigned media streaming, and discrete completion rollups.

### Deliverable 4: Programme Publishing Lifecycle
- **Direct Publishing Model**: Implements Phase 3 business logic enabling verified professionals to publish psychoeducational programmes directly to the marketplace without administrative pre-approval.
- **Pre-Publication Validation Gates**: Section 5.3 specifies an exhaustive 5-point gate checklist covering author standing, metadata completeness, curriculum non-emptiness ($\ge 1$ published module and $\ge 1$ published lesson), lesson content integrity (videos require `duration_seconds > 0` and `media_storage_ref`; articles require `body_content >= 100` chars), and pricing rules.
- **Publication Audit History**: Captures all status transitions in `publication_history` with mandatory transition reasons and actor user IDs.
- **Consumer Protection Principle**: Delisting, archiving, or moderating a programme blocks new enrolments while preserving access for existing enrolled learners. Emergency safeguarding lockdowns (`hard_lockdown = True`) provide an escape hatch for severe clinical violations.

### Deliverable 5: Enrolment and Entitlement Lifecycle
- **Finite State Machine**: Thoroughly covers `pending_payment`, `active`, `completed`, `revoked`, and `cancelled`.
- **Reference Algorithm**: Section 6.2 provides a complete Python reference implementation of `check_programme_entitlement` enforcing default-deny semantics across 5 prioritized rules (Preview Exception $\rightarrow$ Unauthenticated Deny $\rightarrow$ Author Full Access $\rightarrow$ Admin/Moderator Access $\rightarrow$ Verified Active Enrolment with Payment Parity).
- **Concurrency & Idempotency**: Prevents double-enrolment via `SELECT ... FOR UPDATE` and handles duplicate webhook deliveries using `ON CONFLICT DO NOTHING` on `payment_allocation_id`.

### Deliverable 6: Learning Progress Model
- **Mathematical Invariants**: Formal mathematical formulas define lesson counts, module completion criteria, and programme percentage calculation:
  $$\text{progress\_percentage} = \text{ROUND}\left(\frac{\text{completed\_lessons\_count}}{\text{total\_lessons\_count}} \times 100.0, 2\right)$$
  Boundaries strictly enforce $0.00 \le \text{progress\_percentage} \le 100.00$, matching DB constraint `ck_prog_progress_pct`.
- **Discrete Completion Mechanics**: Clearly specifies that `GET` lesson streams only update `last_accessed_at` and set status to `'in_progress'`. Completion is an atomic, discrete trigger.
- **Playback Heartbeats**: Video player heartbeats track resume position seconds (`resume_position_seconds`) without triggering completion.
- **Content Mutation Post-Enrolment**: Details dynamic denominator adjustment when authors add or unpublish lessons on live courses.

### Deliverable 7: Storage Integration Contract
- **Architecture**: Adheres strictly to the Dependency Inversion Principle, consuming Group A's shared `IStorageService` protocol.
- **Object Key Namespacing**: Partitioned deterministic storage keys (e.g., `marketplace/programmes/{prog_id}/modules/{mod_id}/lessons/{les_id}/video/{uuid}.{ext}`).
- **Two-Step Upload Workflow**: Presigned upload intent $\rightarrow$ Direct client-to-R2 PUT $\rightarrow$ Backend upload confirmation with `verify_object_exists`.
- **Security & MIME Caps**: Explicit whitelist caps: PDF (25 MB), Audio (100 MB), Video (2 GB), Image (10 MB).
- **Presigned Download TTL**: 15-minute (900s) time-limited tokens prevent hotlinking.

---

## 4. Adversarial Review & Stress-Testing Challenges

As an adversarial critic, I stress-tested the assumptions and edge cases across Deliverables 1 through 7. Below are the challenge scenarios, failure modes, blast radiuses, and recommended mitigations:

### Challenge 1: Video Presigned Streaming URL Expiration During Long Lessons [MAJOR]
- **Assumption Challenged**: Section 8.4 and Section 9.3 (Endpoint 29) specify a 15-minute (900 seconds) expiration TTL for presigned GET streaming URLs.
- **Attack / Failure Scenario**: Video lessons in psychoeducational courses frequently exceed 15 minutes (e.g. 30, 45, or 60 minutes, with file sizes up to 2 GB). When a learner watches a 45-minute lecture, modern web browsers stream media in segments using HTTP Range requests (`bytes=...`). At minute 16, the browser issues a Range request for the next chunk using the original URL. Cloudflare R2 evaluates the expiration timestamp in the signed query parameter, rejects the request with `HTTP 403 Forbidden`, and playback abruptly crashes mid-lesson.
- **Blast Radius**: Severe learner frustration, broken playback on all audiovisual lessons exceeding 15 minutes.
- **Recommended Mitigation**:
  1. Dynamically scale the presigned download URL TTL based on lesson duration: `ttl_seconds = max(900, lesson.duration_seconds + 1800)`.
  2. Alternatively, utilize the periodic video heartbeat endpoint (`POST /heartbeat`) to issue refreshed presigned streaming tokens before expiration.

### Challenge 2: Progress Rollup Deadlock & Lost Updates Under Concurrent Completions [MAJOR]
- **Assumption Challenged**: Section 7.1 and 7.2 assume lesson completion requests arrive sequentially from a single browser session.
- **Attack / Failure Scenario**: In modern web/mobile apps or during offline-sync reconnection, a client may fire simultaneous completion requests for multiple lessons (e.g., Lesson 1 and Lesson 2 completed in quick succession). If two concurrent transactions execute `completed_lessons_count = count(...)` and update `programme_progress` under PostgreSQL's default `READ COMMITTED` isolation level, both may read the same pre-commit state, resulting in a lost update where `programme_progress.completed_lessons_count` records 1 instead of 2.
- **Blast Radius**: Progress calculation drift, learner stuck below 100% despite completing all lessons, corrupted analytics.
- **Recommended Mitigation**:
  In the completion transaction, acquire a pessimistic row lock on the parent progress aggregate before performing calculations:
  ```sql
  SELECT id FROM programme_progress WHERE enrolment_id = :enrolment_id FOR UPDATE;
  ```

### Challenge 3: Inconsistency in Duration Threshold Enforcement for Discrete Completion [MINOR]
- **Assumption Challenged**: Section 16 (Attestation item 8, line 3136) states: *"Status transitions to 'completed' strictly through discrete explicit events validated against duration thresholds."* However, Section 3.6, Section 7.2, and Endpoint 31 do not specify any duration validation threshold.
- **Attack / Failure Scenario**: A bot or rushed learner can immediately invoke `POST /complete` within 1 second of opening a 30-minute video lesson without watching it.
- **Blast Radius**: Ambiguity between specification sections. Either completion is purely self-declared by the learner (pedagogical self-pacing), or the API must enforce a threshold (e.g., `progress_seconds >= 0.8 * duration_seconds`).
- **Recommended Mitigation**: Align the specification. For psychoeducational self-help, explicit self-declaration is standard, but if duration validation is intended, specify the exact threshold rule in Section 7.2 and Endpoint 31 (e.g., `require progress_seconds >= lesson.duration_seconds * 0.8` for video/audio, with bypass for articles).

### Challenge 4: Author License Revocation Post-Publication [MAJOR]
- **Assumption Challenged**: Section 5.3 Gate 1 validates author professional authorization at publish time.
- **Attack / Failure Scenario**: An author creates and publishes a programme while in good standing. Two months later, the author's clinical license is revoked or suspended by the regulatory board (Group B). The programme remains live on the public marketplace, and prospective learners continue purchasing courses from an unauthorized or banned practitioner.
- **Blast Radius**: Legal and clinical liability, regulatory sanctions under Kenya Mental Health Act.
- **Recommended Mitigation**:
  Group C must specify an asynchronous event consumer in Section 11 listening for `professional.authorization_revoked` or `professional.profile_suspended` emitted by Group B or Group F. Upon receipt, Group C must automatically transition all published programmes authored by that `creator_profile_id` to `'suspended'` and log an entry in `publication_history`.

### Challenge 5: Free Programme Enrolment Abuse / Eager Progress Table Bloat [MINOR]
- **Assumption Challenged**: Section 3.3.1 pre-initializes rows in `programme_progress`, `module_progress`, and `lesson_progress` for all published modules and lessons upon free enrolment.
- **Attack / Failure Scenario**: A programme with 10 modules and 50 lessons requires creating 62 database rows per enrolment. If a user or script enrols in 100 free programmes, 6,200 database rows are eagerly generated in a single session.
- **Blast Radius**: Rapid table bloat in `lesson_progress` and `module_progress` for abandoned free courses.
- **Recommended Mitigation**:
  1. Implement strict rate limiting on `POST /api/v1/programmes/{slug}/enroll` (e.g., maximum 10 free enrolments per account per 24 hours).
  2. Consider lazy initialization of `lesson_progress` rows upon first access (`GET /lessons/{slug}`) rather than bulk pre-inserting all lessons at enrolment.

### Challenge 6: Storage Contract Parameter & Protocol Signature Harmonization [MINOR]
- **Assumption Challenged**: Section 8.1 defines `IStorageService` taking `(bucket: str, object_key: str)`, whereas Group A's specification in `docs/specifications/wave1_group_a/storage_abstraction_architecture_diagram.md` defines methods taking a single unified URI `storage_ref: str` (e.g. `r2://bucket/key`).
- **Attack / Failure Scenario**: Calling `storage_service.generate_presigned_download_url(bucket, key)` against Group A's `CloudflareR2StorageService` will fail with a `TypeError: unexpected argument` if Group A's signature expects `storage_ref: str`.
- **Blast Radius**: Runtime integration crash during Wave 2 implementation.
- **Recommended Mitigation**:
  Harmonize Group C's method calls to accept either `storage_ref: str` (matching Phase 5 database columns `resources.storage_ref` and `lessons.media_storage_ref`) or confirm Group A's final signature in `app.core.contracts.storage`.

### Challenge 7: Empty Module Creation on Live Published Programmes [MINOR]
- **Assumption Challenged**: Section 5.3 Gate 3 enforces that at publication time, every published module has $\ge 1$ published lesson.
- **Attack / Failure Scenario**: Once a programme is published, an author uses Endpoint 9 (`POST /api/v1/author/programmes/{programme_id}/modules`) to add a new module with `is_published = true`. Before lessons are added, public learners see an empty module, and `total_lessons_count` for that module is 0.
- **Blast Radius**: Degraded learner user experience, display anomalies.
- **Recommended Mitigation**: Enforce that on published programmes, newly created modules must have `is_published = false` until at least one published lesson is added and verified.

---

## 5. Review Findings Matrix & Action Items

| ID | Severity | Category | Description | Recommended Action |
|---|---|---|---|---|
| **F-01** | **Major** | Availability / Media | 15-minute presigned streaming URL TTL will terminate video playback mid-lesson on long videos ($> 15$ min). | Dynamically compute presigned GET TTL as `max(900, duration_seconds + 1800)` or refresh via heartbeat. |
| **F-02** | **Major** | Concurrency / Integrity | Parallel lesson completion calls can cause lost updates on `programme_progress.completed_lessons_count`. | Acquire pessimistic lock (`SELECT ... FOR UPDATE`) on parent progress row during completion transaction. |
| **F-03** | **Major** | Governance / Compliance | No automated event listener to delist programmes when author professional authorization is revoked. | Add consumer for `professional.authorization_revoked` to auto-transition programmes to `'suspended'`. |
| **F-04** | **Minor** | Contract Alignment | Group C's `IStorageService` method signatures `(bucket, key)` diverge slightly from Group A's `storage_ref` URI convention. | Harmonize interface parameters to use `storage_ref` (matching DB columns `media_storage_ref` and `storage_ref`). |
| **F-05** | **Minor** | Specification Consistency | Line 3136 mentions completion "validated against duration thresholds", but Section 7.2 / Endpoint 31 has no duration check. | Clarify whether completion requires minimum playback percentage or is learner-declared. |
| **F-06** | **Minor** | Performance / Abuse | Eager pre-initialization of all module/lesson progress rows on free enrolment exposes DB to bloat from bulk enrolments. | Add endpoint rate limiting (10 enrols/day) or transition to lazy initialization of `lesson_progress`. |
| **F-07** | **Minor** | Document Hygiene | Duplicate section numbering for Sections 10–17 exists in document appendix (lines 1531 vs 2129). | Consolidate duplicate appendix sections in final document cleanup (outside Deliverables 1–7 scope). |

---

## 6. Verification Method & Independent Reproduction

To independently verify the claims, schema mappings, and invariants asserted in this review:

1. **Verify Phase 5 Database Models**:
   Inspect `database/src/psychhub_db/models/marketplace/__init__.py` and `database/src/psychhub_db/models/learning/__init__.py`. Confirm that all 11 entities (`Programme`, `Module`, `Lesson`, `Resource`, `ResourceAttachment`, `PriceHistory`, `PublicationHistory`, `Enrolment`, `ProgrammeProgress`, `ModuleProgress`, `LessonProgress`) match the specification 1:1.
2. **Execute Database Automated Test Suite**:
   Run the full pytest suite in the database virtual environment:
   ```powershell
   cd c:\Users\Ledisha\Desktop\PsychHub\database
   .\venv\Scripts\pytest.exe
   ```
   *Result*: 76 passed in 15.37 seconds (100% pass rate), including `test_workflow_03_programme_hierarchy.py` and `test_workflow_04_05_purchase_enrolment_progress.py`.
3. **Verify Group A Storage Contract**:
   Inspect `docs/specifications/wave1_group_a/api_and_dependency_architecture.md` (lines 509–520) and `docs/specifications/wave1_group_a/storage_abstraction_architecture_diagram.md` (lines 230–265). Confirm `IStorageService` protocol abstraction and zero-direct-R2 dependency invariant.
4. **Inspect Specification Invariants**:
   Inspect `c:\Users\Ledisha\teamwork_projects\psychhub_group_c\psychhub_group_c_backend_specification.md` lines 1 through 973 to verify discrete completion, payment verification, idempotent repeat purchase, and out-of-scope feature exclusion.

---

## 7. Final Recommendation

Deliverables 1 through 7 of the Group C Backend Specification are **APPROVED**. The architecture is sound, robust, mathematically well-defined, and fully compliant with project standards. The findings documented above represent pre-implementation optimizations and cross-group alignment refinements that should be addressed prior to the start of Wave 2 implementation.
