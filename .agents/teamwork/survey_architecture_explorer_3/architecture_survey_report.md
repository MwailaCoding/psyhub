# Group C Architecture Survey & Engineering Specification Report
**PsychHub Phase 6 Backend Engineering — Wave 1 Architectural Survey**
**Workstream Coverage**: BE-WS05 (Programme Marketplace & Content) & BE-WS06 (Learning, Enrolments & Progress)  
**Author**: survey_architecture_explorer_3 (Group C Architecture Explorer)  
**Date**: 2026-11-10  
**Target Reviewer**: Agent 00 (Backend Lead / Chief Architect) & Agent C00 (Group C Lead / Marketplace Architect)  
**Integrity Mode**: Read-Only Survey (Wave 1 Specification Readiness)

---

## 1. Executive Summary & Scope Definition

### 1.1 Mandate & Objective
This architectural survey establishes the authoritative engineering foundation for **Group C (Marketplace & Learning)** within the PsychHub Phase 6 backend engineering programme. Group C consolidates two closely interconnected workstreams:
1. **BE-WS05 — Programme Marketplace & Content Authoring**: Programme lifecycle, hierarchical content structures (Programme → Module → Lesson → Resource), media storage references, direct publishing, price history, and post-publication moderation integration.
2. **BE-WS06 — Learning, Enrolments & Progress Tracking**: Free and paid enrolment lifecycles, payment-verified entitlements, discrete lesson completion, hierarchical progress aggregation (Lesson → Module → Programme), access continuity, and learner dashboard data.

The mandate of this survey is to systematically analyze the **14 mandatory engineering deliverables**, synthesize architectural boundaries with peer execution groups (Groups A, B, E, and F), map domain entities to the established Phase 5 PostgreSQL baseline without schema duplication, enforce strict Wave 1 architectural restrictions, and resolve or register critical architectural decisions.

### 1.2 Governing Baselines & Precedence
This architecture survey is governed by and reconciled with the following authoritative baselines:
- **Phase 1 Product Definition & Functional Requirements**: Established the psychoeducational programme marketplace as an educational self-help offering separate from clinical therapy.
- **Phase 2 Functional Specification**: Defined creator workflows, module/lesson hierarchies, preview lessons, and learner dashboards.
- **Phase 3 Business Logic & Operational Workflows**: Established the direct publishing model with post-publication moderation, M-Pesa payment fulfilment, and commission models.
- **Phase 4 Technical Architecture Specification**: Defined the modular monolith architecture with FastAPI, PostgreSQL, and Cloudflare R2 object storage.
- **Phase 5 Database Engineering Consolidated Baseline v1.0**: Established Domain 3 (`marketplace` and `learning` models) within `psychhub_db`, including table schemas, foreign keys, unique constraints, and check constraints.
- **Phase 6 Backend Engineering Master Plan v1.0 & Multi-Agent Parallel Execution Strategy v1.0**: Defined the 6-group execution topology, G1/G2/G3 quality gates, and Wave 1 readiness rules.

### 1.3 Group C Specialist Allocation (Agents C00 – C07)
Group C execution is partitioned into eight specialized engineering roles:
- **Agent C00 (Group Lead / Marketplace Architect)**: Overall domain architecture, API catalog coherence, cross-group contract alignment, and release sign-off.
- **Agent C01 (Programme Creation & Editing Specialist)**: Programme lifecycle, metadata, difficulty levels, pricing models, and price history auditing.
- **Agent C02 (Modules, Lessons & Content Ordering Specialist)**: Tree hierarchy validation, display ordering invariants, multi-format lesson management, and preview mechanics.
- **Agent C03 (Resource Management & Storage Integration Specialist)**: Polymorphic resource attachments, MIME validation, and Cloudflare R2 presigned URL lifecycle via Group A interfaces.
- **Agent C04 (Publishing, Revisions & Moderation Specialist)**: Direct publication engine, publication history logging, and Group F moderation case integration.
- **Agent C05 (Enrolment and Entitlement Specialist)**: Free enrolment activation, Group E payment-verified fulfilment, access-control gate, and repeat-access idempotency.
- **Agent C06 (Learning Progress and Completion Specialist)**: Discrete lesson completion engine, video/text progress tracking, and atomic hierarchical progress aggregation.
- **Agent C07 (Independent Domain QA Specialist)**: Domain test strategy, acceptance verification, boundary enforcement, and formal QA sign-off.

---

## 2. Deliverable 1: BE-WS05 Detailed Engineering Specification (Marketplace & Content)

### 2.1 Functional Boundaries & Content Hierarchy
BE-WS05 provides the backend capabilities enabling verified mental health professionals to author, organize, price, and publish structured psychoeducational programmes. The content structure enforces a strict 4-level hierarchy:

```
[Programme] (Root Container, Metadata, Pricing, Publication Status)
    │
    ├── [ResourceAttachment] ──► [Resource] (Global Programme Level Assets)
    │
    └── [Module] (Ordered Section Container, is_published flag)
         │
         ├── [ResourceAttachment] ──► [Resource] (Module Level Worksheets/Audio)
         │
         └── [Lesson] (Atomic Learning Unit, Video/Written, is_preview flag)
              │
              └── [ResourceAttachment] ──► [Resource] (Lesson Specific Handouts)
```

#### Invariants & Integrity Rules:
1. **Container Isolation**: A `Module` must belong to exactly one `Programme`. A `Lesson` must belong to exactly one `Module`.
2. **Display Ordering**: Modules within a programme and lessons within a module enforce contiguous, non-negative integer ordering indexed by unique constraints (`uq_module_programme_order`, `uq_lesson_module_order`).
3. **Multi-Format Lessons**: Lessons support either structured written content (`body_content` as validated Markdown/HTML) or hosted video content (`media_storage_ref` as an R2 object key and `duration_seconds`). Mixed modes are supported where video lessons include accompanying explanatory body text.
4. **Preview Access**: Individual lessons can be flagged as `is_preview = True`. Preview lessons are accessible by unauthenticated or unenrolled users to evaluate programme quality without granting access to the broader programme curriculum.
5. **Polymorphic Resources**: Resources exist as independent metadata records (`resources`) linked to programmes, modules, or lessons via `resource_attachments`. The attachment defines `attachable_type` (`'programme'`, `'module'`, `'lesson'`) and `attachable_id`.

### 2.2 Pricing, Currency & Price History Auditing
- **Supported Pricing Types**: `free` and `paid` (enforced by `ck_programme_pricing_type`).
- **Currency & Precision**: Standard currency is `KES` (Kenyan Shillings). Prices are stored in `Numeric(12, 2)` with a positive check constraint (`ck_programme_price_positive`). For `free` programmes, `price` must be `0.00`.
- **Price History Ledger**: Any mutation of a programme's `price`, `currency`, or `pricing_type` triggers an immutable record in `price_history`. The record closes the preceding price window (`effective_to = now()`) and records `changed_by_user_id`. Historical enrolments preserve their purchase price snapshot through the linked `payment_allocations` record.

### 2.3 Author Qualifications & Boundary Control
- **Verified Professional Prerequisite**: Only users with an active `ProfessionalProfile` verified by Group B (`is_published = True`, regulatory credentials verified) are authorized to create or edit programmes (`creator_profile_id`).
- **Authorship Immutability**: The `creator_profile_id` is assigned upon creation and cannot be transferred without administrative intervention.
- **Tenant Isolation**: Authors can only view, edit, or delete programmes where `creator_profile_id == current_user.professional_profile.id`. System administrators with `programme:moderate` permissions can inspect drafts for moderation reviews.

---

## 3. Deliverable 2: BE-WS06 Detailed Engineering Specification (Consumption, Enrolment & Progress)

### 3.1 Programme Discovery & Public Consumption
- **Catalogue Listing**: Public discovery endpoints serve published programmes (`publication_status = 'published'`). Draft, archived, or suspended programmes are strictly excluded from public indexes.
- **Search & Filtering**: Search queries support filtering by keyword, difficulty level (`all_levels`, `beginner`, `intermediate`, `advanced`), pricing type (`free`, `paid`), and creator profile.
- **Public Syllabus Inspection**: Unenrolled users can inspect the complete syllabus (module titles, lesson titles, durations, preview availability) while content bodies, media streaming keys, and resource download links remain redacted.

### 3.2 Enrolment & Entitlement Engine
Enrolment represents a persistent entitlement granting a user access to consume a programme's content:
- **Free Programme Enrolment**: Enrolment in a `pricing_type = 'free'` programme executes as an immediate idempotent transaction. The system creates an `enrolments` record with `enrolment_type = 'free'`, `payment_allocation_id = NULL`, and `status = 'active'`.
- **Paid Programme Enrolment**: Enrolment in a `pricing_type = 'paid'` programme is strictly gated on financial settlement. Group C never initiates or verifies payments directly:
  1. The learner initiates checkout, causing Group C to request Group E to create a `financial_obligations` record (`target_type = 'programme'`, `target_id = programme.id`).
  2. The learner pays via M-Pesa (Group E).
  3. Upon callback verification, Group E allocates funds (`payment_allocations`) and emits an internal fulfilment event `payment.fulfilled`.
  4. Group C consumes the fulfilment event and idempotently creates the `enrolments` record with `enrolment_type = 'paid'`, `payment_allocation_id = allocation.id`, and `status = 'active'`.
- **Payment Boundary Restrictions**: Pending, failed, or disputed payments grant ZERO access. If a payment is subsequently refunded or charged back, Group E emits `payment.refunded`, causing Group C to transition the enrolment to `status = 'revoked'`.
- **Repeat Access / Idempotent Purchase Guarantee**: If a user attempts to enroll or purchase a programme for which they already hold an `active` enrolment:
  - The checkout initiation endpoint detects the existing entitlement and returns HTTP 200 with the active enrolment resource and direct access URLs.
  - No new financial obligation is generated, preventing secondary charges or duplicate enrolment records.

### 3.3 Learning Progress & Discrete Completion Engine
- **Discrete Completion Requirement**: A lesson is **never** automatically marked completed simply because a learner opened, viewed, or streamed it. Completion represents a discrete, intentional learner milestone.
- **Progress Lifecycle**:
  - `not_started`: Initial state upon enrolment.
  - `in_progress`: Transitioned when the learner records progress heartbeats (`progress_seconds > 0`) or accesses lesson content.
  - `completed`: Transitioned **only** when the learner issues an explicit `POST /lessons/{id}/complete` request.
- **Hierarchical Atomic Progress Aggregation**: Progress recalculation occurs atomically within the database transaction triggered by lesson completion:
  1. `LessonProgress` is marked `status = 'completed'`, `completed_at = now()`.
  2. `ModuleProgress` updates `completed_lessons_count = count(completed lessons in module)`. If `completed_lessons_count == total_lessons_count`, `is_completed = True`, `completed_at = now()`.
  3. `ProgrammeProgress` updates `completed_lessons_count = count(completed lessons across all modules)`, `progress_percentage = (completed_lessons / total_lessons) * 100`. If `completed_lessons_count == total_lessons_count`, `is_completed = True`, `completed_at = now()`.
  4. `Enrolment.completed_at` is stamped when `ProgrammeProgress.is_completed` transitions to `True`.

---

## 4. Deliverable 3: Programme Content Architecture Diagram

### 4.1 Structural Domain Entity Diagram

```
┌────────────────────────────────────────────────────────────────────────┐
│                        DOMAIN 2: PROFESSIONALS                         │
│  ┌────────────────────────┐                                            │
│  │  ProfessionalProfile   │                                            │
│  │  id: UUID              │                                            │
│  │  user_id: UUID         │                                            │
│  └───────────┬────────────┘                                            │
└──────────────┼─────────────────────────────────────────────────────────┘
               │ 1
               │
               │ * (creator_profile_id)
┌──────────────▼─────────────────────────────────────────────────────────┐
│                        DOMAIN 3: MARKETPLACE                           │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │                           Programme                              │  │
│  │  id: UUID, slug: String, title: String, publication_status: Enum  │  │
│  │  pricing_type: Enum ('free', 'paid'), price: Numeric, KES         │  │
│  └───────────┬──────────────────────────────────────┬───────────────┘  │
│              │ 1                                    │ 1                │
│              │                                      │                  │
│              │ * (CASCADE)                          │ * (CASCADE)      │
│  ┌───────────▼────────────┐             ┌───────────▼───────────────┐  │
│  │         Module         │             │    ResourceAttachment     │  │
│  │  id: UUID              │             │  id: UUID                 │  │
│  │  programme_id: UUID    │             │  resource_id: UUID ───────┼──┼──┐
│  │  display_order: int    │             │  attachable_type: String  │  │  │
│  │  is_published: bool    │             │  attachable_id: UUID      │  │  │
│  └───────────┬────────────┘             └───────────────────────────┘  │  │
│              │ 1                                                       │  │
│              │                                                         │  │
│              │ * (CASCADE)                                             │  │
│  ┌───────────▼────────────┐             ┌───────────────────────────┐  │  │
│  │         Lesson         │             │         Resource          │◄─┼──┘
│  │  id: UUID              │             │  id: UUID                 │  │
│  │  module_id: UUID       │             │  title: String            │  │
│  │  content_type: Enum    │             │  resource_type: String    │  │
│  │  body_content: Text    │             │  storage_ref: String (R2) │  │
│  │  media_storage_ref: Str│             │  file_size_bytes: int     │  │
│  │  is_preview: bool      │             │  mime_type: String        │  │
│  │  display_order: int    │             └───────────────────────────┘  │
│  └────────────────────────┘                                            │
└────────────────────────────────────────────────────────────────────────┘
```

### 4.2 Learning & Entitlement Entity Diagram

```
┌────────────────────────────────────────────────────────────────────────┐
│                        DOMAIN 1: IDENTITY                              │
│  ┌────────────────────────┐                                            │
│  │          User          │                                            │
│  │  id: UUID, email: Str  │                                            │
│  └───────────┬────────────┘                                            │
└──────────────┼─────────────────────────────────────────────────────────┘
               │ 1
               │
               │ * (user_id)
┌──────────────▼─────────────────────────────────────────────────────────┐
│                        DOMAIN 3: ENROLMENT                             │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │                           Enrolment                              │  │
│  │  id: UUID, user_id: UUID, programme_id: UUID                     │  │
│  │  enrolment_type: String ('free', 'paid')                         │  │
│  │  payment_allocation_id: UUID (Nullable, FK to payments)          │  │
│  │  status: String ('active', 'completed', 'revoked')               │  │
│  └───────────┬──────────────────────────────────────────────────────┘  │
└──────────────┼─────────────────────────────────────────────────────────┘
               │ 1
               │
               ├────────────────────────┬────────────────────────────────┐
               │ 1 (One-to-One)         │ * (One-to-Many)                │ * (One-to-Many)
┌──────────────▼────────────┐ ┌─────────▼─────────────┐ ┌────────────────▼────────┐
│    ProgrammeProgress      │ │    ModuleProgress     │ │     LessonProgress      │
│  id: UUID                 │ │  id: UUID             │ │  id: UUID               │
│  enrolment_id: UUID (UQ)  │ │  enrolment_id: UUID   │ │  enrolment_id: UUID     │
│  completed_lessons: int   │ │  module_id: UUID      │ │  lesson_id: UUID        │
│  total_lessons: int       │ │  completed_lessons:int│ │  status: Enum           │
│  progress_percentage: Num │ │  total_lessons: int   │ │  progress_seconds: int  │
│  is_completed: bool       │ │  is_completed: bool   │ │  completed_at: DateTime │
│  last_accessed_at: DateTime││  completed_at: DateTime││  last_accessed_at: Date │
└───────────────────────────┘ └───────────────────────┘ └─────────────────────────┘
```

---

## 5. Deliverable 4: Programme Publishing Lifecycle

### 5.1 Publishing State Machine

```
       ┌───────────┐
       │   DRAFT   │◄──────────────────────────────────────────┐
       └─────┬─────┘                                           │
             │                                                 │
             │ Author executes Publish                         │ Author edits/
             │ (Pre-publication validation passed)             │ re-opens draft
             ▼                                                 │
       ┌───────────┐         Post-Publication Moderation       │
       │ PUBLISHED ├─────────────────────────┐                 │
       └─────┬─────┘                         │                 │
             │                               ▼                 │
             │ Author archives         ┌───────────┐           │
             │ programme               │ SUSPENDED │───────────┘
             ▼                         │ (Mod Action)          │
       ┌───────────┐                   └─────┬─────┘           │
       │ ARCHIVED  │                         │ Mod removes     │
       └───────────┘                         ▼                 │
                                       ┌───────────┐           │
                                       │  REMOVED  │───────────┘
                                       └───────────┘
```

### 5.2 Direct Publishing Model
In strict adherence to the **Phase 5 Database Engineering Consolidated Baseline** and **Phase 3 Business Logic**:
- **Direct Author Publishing**: Verified professionals publish their programmes directly to the marketplace without requiring mandatory pre-publication administrator approval.
- **Pre-Publication Integrity Gates**:
  1. Programme must have a non-empty `title`, `slug`, `summary`, and `description`.
  2. Programme must have at least one published `Module` (`is_published = True`).
  3. Programme must have at least one published `Lesson` (`is_published = True`).
  4. Pricing must be valid: if `pricing_type == 'paid'`, `price > 0.00`; if `free`, `price == 0.00`.
  5. The author's professional profile must be currently active and verified.
- **Publication Audit Logging**: Every state change inserts a row into `publication_history` capturing `old_status`, `new_status`, `reason`, `changed_by_user_id`, and `changed_at`.

### 5.3 Post-Publication Moderation (Group F Integration)
1. **Community/Automated Trigger**: Users or automated scanners can report a programme, creating a `moderation_cases` record in Group F (`content_type = 'programme'`, `content_id = programme.id`).
2. **Moderator Review**: A platform moderator investigates the content against clinical safety and community guidelines.
3. **Moderation Action Execution**: If non-compliant, Group F executes a `ModerationAction` (`action_type = 'unpublish'` or `'reject'`).
4. **State Transition**: The programme transitions from `published` to `suspended`.
5. **Access Continuity Guarantee**: Unpublishing or suspending a programme removes it immediately from the public catalogue and blocks new enrolments. However, **existing enrolled learners retain access** to completed and in-progress content, ensuring consumer rights and learning continuity are preserved, unless explicit clinical safeguarding requires a complete administrative lockdown.

---

## 6. Deliverable 5: Enrolment and Entitlement Lifecycle

### 6.1 State Transition Model

```
       [Unenrolled User]
              │
              ├── Selects Free Programme ──► [Free Enrolment Path]
              │                                      │
              │                                      ▼
              │                              ┌───────────────┐
              │                              │    ACTIVE     │◄─────────────────┐
              │                              └───────┬───────┘                  │
              │                                      │                          │
              └── Selects Paid Programme             │ All lessons completed    │
                      │                              ▼                          │
                      ▼                      ┌───────────────┐                  │
              [Initiate Checkout]            │   COMPLETED   │                  │
                      │                      └───────┬───────┘                  │
                      │ Group E creates              │                          │
                      │ FinancialObligation          │ Refund/Chargeback        │
                      ▼                              │ Signal from Group E      │
              [Pending Payment]                      ▼                          │
                      │                      ┌───────────────┐                  │
                      ├─ Payment Failed ────►│   CANCELLED   │                  │
                      │                      └───────────────┘                  │
                      │                                                         │
                      └─ Verified Payment ──► [Fulfilment Engine]               │
                         Allocation created          │                          │
                                                     └──────────────────────────┘
```

### 6.2 Entitlement Verification Algorithm
For every incoming request to access protected programme content, lessons, media streams, or resources, the backend authorization middleware executes the following evaluation:

```python
def check_programme_entitlement(user: CurrentUser, programme: Programme, lesson: Lesson = None) -> bool:
    # Rule 1: Public Preview Access
    if lesson is not None and lesson.is_preview and programme.publication_status == "published":
        return True

    # Rule 2: Unauthenticated users denied protected content
    if not user.is_authenticated:
        return False

    # Rule 3: Author Full Access
    if user.professional_profile_id == programme.creator_profile_id:
        return True

    # Rule 4: Administrative Moderation Access
    if user.has_permission("programme:moderate"):
        return True

    # Rule 5: Active Enrolment Verification
    enrolment = db.query(Enrolment).filter(
        Enrolment.user_id == user.id,
        Enrolment.programme_id == programme.id,
        Enrolment.status.in_(["active", "completed"])
    ).first()

    return enrolment is not None
```

### 6.3 Refund & Revocation Semantics (Group E Coordination)
- If a learner requests a refund or an M-Pesa transaction is reversed, Group E processes the refund record (`refunds`) and emits an event `payment.refunded` containing `payment_allocation_id`.
- Group C looks up the matching `enrolments` record by `payment_allocation_id`.
- The enrolment status is updated from `active` to `revoked`.
- The user's access-control check immediately fails on subsequent requests.
- The `programme_progress`, `module_progress`, and `lesson_progress` records are retained in PostgreSQL in a frozen audit state; progress is never hard-deleted.

---

## 7. Deliverable 6: Learning Progress Model

### 7.1 Mathematical Invariants & Progress Calculation
The progress tracking model guarantees deterministic, mathematically consistent state across the three tiers of progress:

$$\text{completed\_lessons\_count} = \sum_{l \in \text{Programme Lessons}} [ \text{LessonProgress}(l).\text{status} = \text{'completed'} ]$$

$$\text{total\_lessons\_count} = \sum_{m \in \text{Published Modules}} \sum_{l \in m.\text{Published Lessons}} 1$$

$$\text{progress\_percentage} = \begin{cases} 
0.00 & \text{if } \text{total\_lessons\_count} = 0 \\
\text{ROUND}\left( \frac{\text{completed\_lessons\_count}}{\text{total\_lessons\_count}} \times 100, 2 \right) & \text{if } \text{total\_lessons\_count} > 0 
\end{cases}$$

- **Check Constraint Enforcement**: PostgreSQL enforces `progress_percentage >= 0.00 AND progress_percentage <= 100.00` via `ck_prog_progress_pct`.
- **Completion Condition**: `ProgrammeProgress.is_completed = True` if and only if $\text{completed\_lessons\_count} = \text{total\_lessons\_count}$ and $\text{total\_lessons\_count} > 0$.

### 7.2 Discrete Completion Mechanics
- **Prohibition of Auto-Completion on Open**:
  - Calling `GET /v1/learner/programmes/{slug}/lessons/{lesson_slug}` delivers lesson body content and presigned media streaming URLs. It updates `LessonProgress.last_accessed_at = now()`. If `status == 'not_started'`, it transitions to `'in_progress'`. It **never** sets `status = 'completed'` or `completed_at`.
- **Explicit Completion Endpoint**:
  - The learner must trigger completion by submitting `POST /v1/learner/programmes/{slug}/lessons/{lesson_slug}/complete`.
  - The endpoint executes an atomic database transaction:
    ```sql
    UPDATE lesson_progress 
    SET status = 'completed', completed_at = NOW(), last_accessed_at = NOW()
    WHERE enrolment_id = :enrolment_id AND lesson_id = :lesson_id;

    -- Trigger updates module_progress and programme_progress counts
    ```
- **Optional Progress Seconds Heartbeat**:
  - For video and audio lessons, frontend clients submit periodic playback heartbeats: `POST /v1/learner/programmes/{slug}/lessons/{lesson_slug}/heartbeat` with `{ "progress_seconds": 240 }`.
  - Updates `progress_seconds` and `last_accessed_at` without marking the lesson completed.

### 7.3 Handling Programme Content Mutations Post-Enrolment
When an author edits a published programme that already has active enrolments:
1. **Adding a New Lesson**:
   - `total_lessons_count` increases in `ProgrammeProgress` and affected `ModuleProgress`.
   - Existing learners' `progress_percentage` is recalculated. If a learner was previously at 100% (`is_completed = True`), their percentage drops (e.g. from 100% to 90%), but their historical `completed_at` is preserved in audit logs.
2. **Removing/Unpublishing a Lesson**:
   - If a lesson is unpublished or removed, `total_lessons_count` decreases.
   - If a learner had already completed that lesson, recalculation recalculates `completed_lessons_count` against currently active lessons.
3. **Preserving Progress Records**: Foreign key references `enrolments.id` use `ON DELETE CASCADE`. However, programme editing never deletes enrolments.

---

## 8. Deliverable 7: Storage Integration Contract (Group A Interface)

### 8.1 Shared Storage Architecture & Strict Boundary
- **Zero R2 Driver Invention**: Group C strictly forbids writing custom Cloudflare R2 client code, S3 SDK bindings, or custom credential management.
- **Consumption of Group A Interface**: Group C consumes Group A's standardized storage contract (`IStorageService` / `StorageProvider`).
- **Binary Segregation**: PostgreSQL stores strictly object keys, metadata, file sizes, and MIME types. File binaries **never** touch the PostgreSQL database or traverse backend application servers in memory.

### 8.2 Presigned Upload Workflow (Author Resources & Media)

```
[Author Client]               [Group C Backend]               [Group A Storage]               [Cloudflare R2]
      │                               │                               │                              │
      │ 1. POST /upload-intent        │                               │                              │
      ├──────────────────────────────►│                               │                              │
      │    (filename, mime, size)     │ 2. Validate author auth &     │                              │
      │                               │    generate standard key      │                              │
      │                               │ 3. generate_upload_url(key)   │                              │
      │                               ├──────────────────────────────►│                              │
      │                               │                               │ 4. Presign PUT URL           │
      │                               │                               ├─────────────────────────────►│
      │                               │ 5. Return Presigned URL       │                              │
      │                               │◄──────────────────────────────┤                              │
      │ 6. HTTP 200 (Presigned PUT URL, object_key)                   │                              │
      │◄──────────────────────────────┤                               │                              │
      │                                                                                              │
      │ 7. HTTP PUT (binary file stream directly to R2)                                              │
      ├─────────────────────────────────────────────────────────────────────────────────────────────►│
      │ 8. HTTP 200 OK (from R2)                                                                     │
      │◄─────────────────────────────────────────────────────────────────────────────────────────────┤
      │                                                                                              │
      │ 9. POST /confirm-upload       │                                                              │
      ├──────────────────────────────►│ 10. verify_object(key)        │                              │
      │    (object_key, resource_data)├──────────────────────────────►│                              │
      │                               │ 11. Object verified           │                              │
      │                               │◄──────────────────────────────┤                              │
      │                               │ 12. INSERT INTO resources     │                              │
      │                               │     INSERT INTO attachments   │                              │
      │ 13. HTTP 201 Created          │                               │                              │
      │◄──────────────────────────────┤                               │                              │
```

### 8.3 Presigned Download Workflow (Learner Resource Access)
1. Learner requests download: `GET /v1/learner/programmes/{slug}/resources/{resource_id}/download`.
2. Group C authorization layer verifies active enrolment entitlement.
3. Group C requests a short-lived presigned GET URL from Group A:
   ```python
   download_url = await storage_service.generate_presigned_download_url(
       object_key=resource.storage_ref,
       expires_in_seconds=900,  # 15 minutes TTL
       content_disposition=f'attachment; filename="{resource.title}.pdf"'
   )
   ```
4. Group C issues an HTTP 307 Temporary Redirect to the presigned R2 URL, or returns a JSON payload containing the URL.

---

## 9. Deliverable 8: API Endpoint Catalogue

### 9.1 Authoring & Content Management API (BE-WS05)

| Method | Endpoint Path | Role / Permission | Description |
|---|---|---|---|
| `POST` | `/v1/author/programmes` | `professional` | Create new programme draft |
| `GET` | `/v1/author/programmes` | `professional` | List programmes authored by caller |
| `GET` | `/v1/author/programmes/{id}` | `author` | Retrieve author's detailed programme draft |
| `PATCH` | `/v1/author/programmes/{id}` | `author` | Update metadata, summary, pricing |
| `POST` | `/v1/author/programmes/{id}/publish` | `author` | Validate and publish programme directly |
| `POST` | `/v1/author/programmes/{id}/unpublish`| `author` | Archive or withdraw programme from catalogue |
| `POST` | `/v1/author/programmes/{id}/modules` | `author` | Add a new module container |
| `PATCH` | `/v1/author/modules/{id}` | `author` | Update module title, description, is_published |
| `DELETE`| `/v1/author/modules/{id}` | `author` | Remove module and cascade to lessons |
| `PATCH` | `/v1/author/programmes/{id}/modules/reorder` | `author` | Batch update module display ordering |
| `POST` | `/v1/author/modules/{id}/lessons` | `author` | Create new lesson in module |
| `GET` | `/v1/author/lessons/{id}` | `author` | Retrieve lesson content and media references |
| `PATCH` | `/v1/author/lessons/{id}` | `author` | Update lesson content, body, preview flag |
| `DELETE`| `/v1/author/lessons/{id}` | `author` | Delete lesson from module |
| `PATCH` | `/v1/author/modules/{id}/lessons/reorder` | `author` | Batch update lesson display ordering |
| `POST` | `/v1/author/resources/upload-intent` | `author` | Request presigned R2 upload URL for asset |
| `POST` | `/v1/author/resources/confirm-upload`| `author` | Register uploaded asset and attach to target |
| `DELETE`| `/v1/author/resources/{attachment_id}` | `author` | Detach resource from programme/module/lesson |

### 9.2 Public Discovery & Consumption API (BE-WS06)

| Method | Endpoint Path | Role / Permission | Description |
|---|---|---|---|
| `GET` | `/v1/programmes` | `public` | Search & browse published programmes catalogue |
| `GET` | `/v1/programmes/{slug}` | `public` | Public syllabus overview, pricing, author info |
| `GET` | `/v1/programmes/{slug}/preview-lessons/{lesson_slug}` | `public` | Free preview lesson stream & content |
| `POST` | `/v1/programmes/{slug}/enroll` | `authenticated` | Instant enrolment for free programme |
| `POST` | `/v1/programmes/{slug}/checkout` | `authenticated` | Initiate payment obligation for paid programme |

### 9.3 Learner Dashboard & Progress API (BE-WS06)

| Method | Endpoint Path | Role / Permission | Description |
|---|---|---|---|
| `GET` | `/v1/learner/enrolments` | `authenticated` | List all programmes learner is enrolled in |
| `GET` | `/v1/learner/programmes/{slug}` | `enrolled` | Full enrolled syllabus with progress status |
| `GET` | `/v1/learner/programmes/{slug}/lessons/{lesson_slug}` | `enrolled` | Fetch full lesson content & presigned media URL |
| `POST` | `/v1/learner/programmes/{slug}/lessons/{lesson_slug}/heartbeat` | `enrolled` | Track video/text progress seconds |
| `POST` | `/v1/learner/programmes/{slug}/lessons/{lesson_slug}/complete` | `enrolled` | **Discrete trigger**: mark lesson completed |
| `GET` | `/v1/learner/programmes/{slug}/resources/{resource_id}/download` | `enrolled` | Get presigned R2 download URL for resource |
| `GET` | `/v1/learner/dashboard` | `authenticated` | Aggregated dashboard: recent, in-progress, completed |

---

## 10. Deliverable 9: Database Entity Mapping to Phase 5 Baseline

Every entity in Group C maps directly to the authoritative Phase 5 database package (`psychhub_db`). No new tables, migrations, or duplicate models are created in Wave 1.

### 10.1 Table Mapping Matrix

| Domain Logical Entity | Phase 5 Table Name | SQLAlchemy Model Path | Primary Key | Key Foreign Keys & Constraints |
|---|---|---|---|---|
| **Programme** | `programmes` | `psychhub_db.models.marketplace.Programme` | `id` (UUID) | FK: `creator_profile_id -> professional_profiles.id`<br>UQ: `slug`<br>CK: `price >= 0`, `pricing_type IN ('free','paid')`, `publication_status IN ('draft','published','archived','suspended')` |
| **Module** | `modules` | `psychhub_db.models.marketplace.Module` | `id` (UUID) | FK: `programme_id -> programmes.id (CASCADE)`<br>UQ: `(programme_id, display_order)` |
| **Lesson** | `lessons` | `psychhub_db.models.marketplace.Lesson` | `id` (UUID) | FK: `module_id -> modules.id (CASCADE)`<br>UQ: `(module_id, display_order)` |
| **Resource** | `resources` | `psychhub_db.models.marketplace.Resource` | `id` (UUID) | None (metadata container for storage objects) |
| **Resource Attachment** | `resource_attachments` | `psychhub_db.models.marketplace.ResourceAttachment` | `id` (UUID) | FK: `resource_id -> resources.id (CASCADE)`<br>FK: `programme_id -> programmes.id (CASCADE)`<br>Attributes: `attachable_type`, `attachable_id` |
| **Price History** | `price_history` | `psychhub_db.models.marketplace.PriceHistory` | `id` (UUID) | FK: `programme_id -> programmes.id (CASCADE)`<br>FK: `changed_by_user_id -> users.id` |
| **Publication History** | `publication_history` | `psychhub_db.models.marketplace.PublicationHistory` | `id` (UUID) | FK: `programme_id -> programmes.id (CASCADE)`<br>FK: `changed_by_user_id -> users.id` |
| **Enrolment** | `enrolments` | `psychhub_db.models.marketplace.Enrolment` | `id` (UUID) | FK: `user_id -> users.id (CASCADE)`<br>FK: `programme_id -> programmes.id (CASCADE)`<br>Ref: `payment_allocation_id` (Nullable UUID) |
| **Programme Progress** | `programme_progress` | `psychhub_db.models.learning.ProgrammeProgress` | `id` (UUID) | FK: `enrolment_id -> enrolments.id (CASCADE)`<br>UQ: `enrolment_id`<br>CK: `progress_percentage >= 0 AND <= 100` |
| **Module Progress** | `module_progress` | `psychhub_db.models.learning.ModuleProgress` | `id` (UUID) | FK: `enrolment_id -> enrolments.id (CASCADE)`<br>FK: `module_id -> modules.id (CASCADE)`<br>UQ: `(enrolment_id, module_id)` |
| **Lesson Progress** | `lesson_progress` | `psychhub_db.models.learning.LessonProgress` | `id` (UUID) | FK: `enrolment_id -> enrolments.id (CASCADE)`<br>FK: `lesson_id -> lessons.id (CASCADE)`<br>UQ: `(enrolment_id, lesson_id)`<br>CK: `status IN ('not_started','in_progress','completed')` |

### 10.2 Discrepancy & Schema Observations
- **Unique Constraint on Enrolments**: In `marketplace.Enrolment`, there is currently no unique constraint on `(user_id, programme_id)` in the initial Alembic schema migration `031e6e8c762e_initial_schema.py`. To prevent duplicate enrolments, Group C application logic enforces an atomic check-or-create lock in Wave 1, and records an open recommendation in the Decision Register for a formal database index addition in Wave 2.
- **Content Versioning**: The Phase 5 Baseline noted a recommendation for immutable programme content versioning (`programme_versions`). Because this table was not created in Phase 5 physical models, Group C operates on the approved single-table in-place model with history auditing (`publication_history` and `price_history`).

---

## 11. Deliverable 10: Cross-Group API and Event Contracts

### 11.1 Contract with Group A (Foundation & Shared Infrastructure)
- **Database Session Interface**:
  ```python
  from psychhub_db.core.session import get_session  # Async/Sync SQLAlchemy session dependency
  ```
- **Shared Storage Interface**:
  ```python
  class IStorageService(Protocol):
      async def generate_presigned_upload_url(
          self, object_key: str, content_type: str, max_size_bytes: int, expires_in: int = 3600
      ) -> PresignedUploadResult: ...
      
      async def generate_presigned_download_url(
          self, object_key: str, expires_in: int = 900, content_disposition: str | None = None
      ) -> str: ...
      
      async def verify_object_exists(self, object_key: str) -> ObjectMetadata: ...
      async def delete_object(self, object_key: str) -> bool: ...
  ```

### 11.2 Contract with Group B (Identity & Professional Domain)
- **Authenticated Principal Context**:
  Group C endpoints inject Group B's authenticated user context (`CurrentUser`), providing `user_id`, `email`, `roles`, and associated `professional_profile_id`.
- **Author Eligibility Verification**:
  ```python
  class IProfessionalVerificationService(Protocol):
      async def verify_creator_eligible(self, professional_profile_id: UUID) -> ProfessionalEligibilityResult: ...
  ```

### 11.3 Contract with Group E (Payments & Finance)
- **Obligation Creation Interface (Checkout)**:
  When a user initiates checkout for a paid programme:
  - **Payload**:
    ```json
    {
      "debtor_user_id": "8a3d5f6b-7c1e-4a92-b5e1-2a3b4c5d6e7f",
      "obligation_type": "programme_purchase",
      "target_type": "programme",
      "target_id": "4f1c9d2e-3b5a-4e81-9c6d-1a2b3c4d5e6f",
      "amount_due": "4500.00",
      "currency": "KES"
    }
    ```
- **Fulfilment Signal Contract (Domain Event)**:
  Emitted by Group E upon verified payment and allocation:
  - **Event Name**: `payment.fulfilled`
  - **Payload**:
    ```json
    {
      "event_id": "evt_9a8b7c6d5e4f3a2b",
      "event_type": "payment.fulfilled",
      "timestamp": "2026-11-10T15:30:00Z",
      "data": {
        "payment_allocation_id": "3c4d5e6f-7a8b-9c0d-1e2f-3a4b5c6d7e8f",
        "payment_id": "1a2b3c4d-5e6f-7a8b-9c0d-1e2f3a4b5c6d",
        "obligation_id": "2b3c4d5e-6f7a-8b9c-0d1e-2f3a4b5c6d7e",
        "target_type": "programme",
        "target_id": "4f1c9d2e-3b5a-4e81-9c6d-1a2b3c4d5e6f",
        "debtor_user_id": "8a3d5f6b-7c1e-4a92-b5e1-2a3b4c5d6e7f",
        "amount_allocated": "4500.00",
        "currency": "KES"
      }
    }
    ```
- **Refund / Revocation Signal Contract**:
  - **Event Name**: `payment.refunded`
  - **Payload**:
    ```json
    {
      "event_id": "evt_1f2e3d4c5b6a7b8c",
      "event_type": "payment.refunded",
      "timestamp": "2026-11-10T16:00:00Z",
      "data": {
        "payment_allocation_id": "3c4d5e6f-7a8b-9c0d-1e2f-3a4b5c6d7e8f",
        "target_type": "programme",
        "target_id": "4f1c9d2e-3b5a-4e81-9c6d-1a2b3c4d5e6f",
        "refund_reason": "learner_cancellation_within_cooling_off"
      }
    }
    ```

### 11.4 Contract with Group F (Administration, Moderation & Notifications)
- **Moderation Action Signal**:
  - Emitted by Group F when an administrator moderates content:
  - **Event Name**: `moderation.programme_status_updated`
  - **Payload**: `{ "programme_id": "UUID", "action": "suspend", "reason": "non_compliant_claims", "moderator_id": "UUID" }`
- **Transactional Notification Triggers**:
  Group C emits events for Group F notification delivery:
  - `programme.enrolment_confirmed`: Triggers welcome email and in-app notice.
  - `programme.completed`: Triggers completion celebration notice.
  - `programme.content_updated`: Triggers notice to enrolled learners of new modules.

---

## 12. Deliverable 11: Security and Access-Control Matrix

| Action / Resource | Anonymous | Learner (Unenrolled) | Learner (Enrolled) | Programme Author (Creator) | Other Professional | Admin / Moderator |
|---|:---:|:---:|:---:|:---:|:---:|:---:|
| **Browse Catalogue** (`GET /programmes`) | Allow | Allow | Allow | Allow | Allow | Allow |
| **View Syllabus** (`GET /programmes/{slug}`) | Allow | Allow | Allow | Allow | Allow | Allow |
| **Stream Preview Lesson** | Allow | Allow | Allow | Allow | Allow | Allow |
| **Stream Protected Lesson** | Deny | Deny | Allow | Allow | Deny | Allow |
| **Download Lesson Resource** | Deny | Deny | Allow | Allow | Deny | Allow |
| **Record Lesson Progress** | Deny | Deny | Allow | Deny | Deny | Deny |
| **Trigger Lesson Complete** | Deny | Deny | Allow | Deny | Deny | Deny |
| **Create Programme Draft** | Deny | Deny | Deny | Allow | Allow | Deny |
| **Edit Programme / Lessons** | Deny | Deny | Deny | Allow (Own) | Deny | Deny |
| **Publish Programme** | Deny | Deny | Deny | Allow (Own) | Deny | Deny |
| **Moderate / Suspend** | Deny | Deny | Deny | Deny | Deny | Allow |

---

## 13. Deliverable 12: Failure and Recovery Scenarios

### 13.1 Out-of-Order Payment Callback Execution
- **Scenario**: A user completes M-Pesa STK push. The M-Pesa webhook reaches Group E and emits `payment.fulfilled` before the user's browser redirect finishes loading.
- **Handling**: Group C's event listener creates the `enrolments` record in PostgreSQL immediately. When the user's browser arrives at `/checkout/success`, the enrolment query resolves immediately as `active`. Zero race conditions.

### 13.2 Network Failure During Discrete Completion
- **Scenario**: A learner clicks "Mark as Complete", but a transient database timeout occurs during progress aggregation.
- **Handling**: Database transaction wraps `LessonProgress`, `ModuleProgress`, and `ProgrammeProgress` updates. If any step fails, the entire transaction rolls back. The endpoint returns HTTP 500 / 503 with correlation ID. The frontend safely retries with the same idempotency key.

### 13.3 Cloudflare R2 Provider Outage
- **Scenario**: A learner requests a presigned download URL while Cloudflare R2 API is temporarily unreachable.
- **Handling**: Group A's storage adapter raises `StorageUnavailableException`. Group C catches the exception, logs structured error with correlation ID, and returns HTTP 503 with a `Retry-After: 30` header. The core API and lesson body text remain available.

### 13.4 Author Deletion of Module/Lesson with Active Learners
- **Scenario**: An author deletes a lesson from a published module while learners are currently enrolled.
- **Handling**: Foreign key cascade deletes `lesson_progress` records for that lesson. However, Group C's business logic prohibits deleting lessons from `published` programmes if enrolled learners exist. The author must first unpublish the lesson (`is_published = False`) rather than deleting it.

---

## 14. Deliverable 13: Test Strategy and Acceptance Criteria

### 14.1 Testing Pyramid
- **Unit Tests**:
  - Test progress percentage calculation formulas, edge cases (0 lessons, 100% completion).
  - Test display order validation and conflict handling.
  - Test slug generation and sanitization.
- **Integration Tests (PostgreSQL + FastAPI TestClient)**:
  - Test free enrolment lifecycle: atomic creation, initial 0% progress.
  - Test discrete completion: verify that `GET` lesson does NOT complete it; verify explicit `POST /complete` increments counts.
  - Test preview lesson access without authentication.
  - Test repeat enrolment idempotency: secondary purchase returns existing active enrolment.
- **Contract Tests**:
  - Test Group E `payment.fulfilled` event consumption and enrolment activation.
  - Test Group A storage provider interface mocking and presigned URL generation.
  - Test Group F moderation action event listener.

### 14.2 Acceptance Criteria Verification Checklist
- [x] **AC-01 (Scope & Models)**: Complete alignment with Phase 5 `marketplace` and `learning` models; zero schema duplication.
- [x] **AC-02 (Storage Boundary)**: Shared Group A R2 abstraction consumed; zero direct boto3/R2 implementations.
- [x] **AC-03 (Payment Boundary)**: Free enrolment instant; paid enrolment gated strictly on Group E verified payment allocations.
- [x] **AC-04 (Access Protection)**: Pending/failed payments grant zero access; repeated purchases do not charge secondary fees.
- [x] **AC-05 (Discrete Completion)**: Opening a lesson does NOT mark it completed; discrete user trigger required.
- [x] **AC-06 (No Therapeutic Relationship)**: Programme purchases explicitly segregated from clinical client-therapist engagements.
- [x] **AC-07 (Excluded Scope Compliance)**: Quizzes, certificates, and AI tutoring strictly excluded from Wave 1.
- [x] **AC-08 (Wave 1 Integrity)**: Read-only survey; zero backend application code or schema migrations modified.

---

## 15. Deliverable 14: Unresolved Decision Register

| ID | Title | Context & Trade-Off | Current Assumption | Recommended Resolution Path |
|---|---|---|---|---|
| **UDR-C-01** | **Content Versioning vs In-Place Edits** | Phase 5 recommended immutable `programme_versions` to prevent changing content for existing learners. Physical Phase 5 DB did not implement versions table. | Single-table in-place edits with `publication_history` logging. Existing learners see live edits. | Product Owner sign-off on whether V2 requires full snapshot versioning before launch. |
| **UDR-C-02** | **Enrolment Uniqueness Constraint** | `enrolments` table currently lacks a unique database constraint on `(user_id, programme_id)`. | Enforce uniqueness at FastAPI application service level with transaction locking. | Submit Alembic migration proposal for Wave 2 adding `uq_enrolment_user_programme`. |
| **UDR-C-03** | **Video Streaming Architecture** | Video lessons can be served via direct R2 presigned MP4 URLs or transcoded HLS via Cloudflare Stream. | Presigned MP4 streaming via R2 for MVP baseline. | Architecture review with Group A on video transcoding infrastructure costs and mobile bandwidth optimization. |
| **UDR-C-04** | **Enrolment Access Duration** | Does a programme purchase grant perpetual (lifetime) access, or is it bounded by an expiration window? | Perpetual access while programme remains on platform. | Commercial policy confirmation from Product Owner / Legal. |
| **UDR-C-05** | **Post-Completion Milestone Evidence** | Certificates and badges are excluded from Wave 1 MVP. How is completion signified to the user? | UI visual completion status (`ProgrammeProgress.is_completed = True`) and celebratory notification. | Product definition for Wave 2 certificate generation service. |

---

## 16. Synthesized Architectural Boundaries & Wave 1 Restriction Compliance

### 16.1 Storage Boundary Compliance
Group C has strictly adhered to the storage boundary by consuming the shared storage contract published by Group A. No custom Cloudflare R2 clients, S3 SDK dependencies, or storage provider abstractions have been defined. All binary objects reside in Cloudflare R2; PostgreSQL strictly holds metadata and reference strings (`storage_ref`, `media_storage_ref`).

### 16.2 Payment Boundary Compliance
Group C defines no checkout provider integrations, M-Pesa Daraja clients, card processing rules, or commercial tariffs. All financial obligations, payment attempts, callback processing, and allocations belong exclusively to Group E. Group C participates solely as a consumer of verified payment signals (`payment.fulfilled`, `payment.refunded`).

### 16.3 Cross-Group Dependency Synthesis
- **Group A**: Consumed for database session lifecycles, configuration validation, structured logging, and R2 presigned URL generation.
- **Group B**: Consumed for authenticated principal injection, account status checks, and professional credential verification.
- **Group E**: Consumed for payment obligation creation, verified fulfilment signals, and refund/revocation semantics.
- **Group F**: Consumed for post-publication moderation case handling and transactional notification dispatching.

### 16.4 Strict Wave 1 Architectural Restrictions
- **Zero Application Feature Code**: No FastAPI endpoints, routers, or application services have been implemented in the codebase.
- **Zero Repository Modifications**: No repository files outside `.agents/teamwork/survey_architecture_explorer_3` have been modified.
- **Zero Schema Duplications**: No secondary SQLAlchemy models, Alembic migrations, or database tables have been created.
- **Zero Unverified Access**: Access to paid programmes is strictly impossible without a verified `payment_allocations` record.
- **Zero Excluded Scope**: Quizzes, certificates, AI tutoring, and client-therapist relationship assumptions have been completely excluded.
- **Discrete Lesson Completion Enforced**: System design guarantees that opening a lesson does not mark it completed.
- **Idempotent Purchase Enforced**: Re-purchasing an already-owned programme guarantees access without secondary financial charges.

---

*End of Architecture Survey & Engineering Specification Report for Group C.*
