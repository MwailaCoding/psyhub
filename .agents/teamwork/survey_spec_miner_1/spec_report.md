# Group C Baseline Specification Mining Report

**Project**: PsychHub Digital Mental Wellness Platform  
**Programme**: Phase 6 Backend Engineering — Wave 1 Specification  
**Author**: `survey_spec_miner_1` (Baseline Spec Miner, Group C)  
**Parent Orchestrator**: `cb205930-e081-4cd9-99c1-05a44a1a2a44`  
**Date**: 2026-11-10  
**Status**: APPROVED BASELINE / DISCOVERY COMPLETE  

---

## 1. Executive Summary & Authoritative Sources

### 1.1 Purpose & Mandate
This specification report provides the authoritative baseline mining and technical survey for **Group C (Marketplace & Learning)** of PsychHub Phase 6 Backend Engineering. It consolidates and verifies:
1. The **Phase 5 Database Engineering Consolidated Baseline v1.0** and the canonical `psychhub_db` physical schema, establishing exact table schemas, columns, types, keys, constraints, enums, indexes, and relationships for Domain 3 (Marketplace & Learning) and all intersecting domains.
2. The **Phase 6 Multi-Agent Parallel Execution Strategy v1.0**, establishing the Group C delivery mandate, workstream charters (BE-WS05 and BE-WS06), internal agent allocations (Agents C00 through C07), cross-group boundaries (Groups A, B, E, F), Wave 1 architectural restrictions, and formal acceptance criteria.

### 1.2 Authoritative Source Documents & Artifacts
The findings in this report have been extracted directly and verified against:
- `C:\Users\Ledisha\Downloads\PsychHub_Phase_5_Database_Engineering_Consolidated_Baseline_v1.0.pdf` (Phase 5 DB Baseline)
- `C:\Users\Ledisha\Downloads\PsychHub_Phase_6_Multi_Agent_Parallel_Execution_Strategy_v1.0.pdf` (Phase 6 Strategy)
- `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md` (Governing Request Baseline)
- `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator_1\DISPATCH.md` (Group C Charter & Agent Allocation)
- `c:\Users\Ledisha\Desktop\PsychHub\database\src\psychhub_db\models\marketplace\__init__.py` (SQLAlchemy Marketplace Models)
- `c:\Users\Ledisha\Desktop\PsychHub\database\src\psychhub_db\models\learning\__init__.py` (SQLAlchemy Learning Models)
- `c:\Users\Ledisha\Desktop\PsychHub\database\src\psychhub_db\models\identity\__init__.py` (SQLAlchemy Identity Models)
- `c:\Users\Ledisha\Desktop\PsychHub\database\src\psychhub_db\models\professionals\__init__.py` (SQLAlchemy Professional Models)
- `c:\Users\Ledisha\Desktop\PsychHub\database\src\psychhub_db\models\payments\__init__.py` (SQLAlchemy Payment Models)
- `c:\Users\Ledisha\Desktop\PsychHub\database\alembic\versions\031e6e8c762e_initial_schema.py` (Canonical Alembic Migration)
- `c:\Users\Ledisha\Desktop\PsychHub\database\src\psychhub_db\seeds\run_seeds.py` (Idempotent Reference Seeds)
- `c:\Users\Ledisha\Desktop\PsychHub\database\src\psychhub_db\security\apply_rls.py` (PostgreSQL RLS Policies)

---

## 2. Phase 6 Multi-Agent Parallel Execution Strategy: Group C Mandate

### 2.1 Group C Mission & Scope Overview
Per Section 4 (Proposed Execution Groups) of the Phase 6 Execution Strategy, **Group C — Marketplace & Learning** consolidates workstreams **BE-WS05** and **BE-WS06** into a unified, coherent domain.

- **Group C Purpose**: Deliver programme authoring, publishing, enrolment, entitlement, and learner progress as one connected domain.
- **Governing Principle**: Separate specification readiness (Wave 1) from implementation readiness (Wave 2). Domain groups prepare detailed designs, contracts, and mock adapters while the foundation group (Group A) stabilizes shared infrastructure.

### 2.2 Workstream Breakdown

#### Workstream BE-WS05: Programme Marketplace & Content
- **Objective**: Design complete backend engineering specifications for programme creation, content authoring, hierarchy management, media resource attachment, pricing, and lifecycle transitions.
- **Core Capabilities**:
  1. **Programme Authoring & Metadata**: Title, slug, summary, description, difficulty level (`all_levels`, etc.), pricing model (`free` vs. `paid`), price and currency (`KES`).
  2. **Content Hierarchy**: Strict four-tier hierarchy: `Programme → Modules → Lessons → Resources`.
  3. **Module & Lesson Management**: Display ordering (`display_order`), slug generation, published toggles (`is_published`), duration tracking (`duration_seconds`), and preview flags (`is_preview`).
  4. **Multi-Format Content Delivery**: Written text lessons (`body_content`), video lessons (`media_storage_ref`), audio lessons, downloadable PDFs, and external links.
  5. **Resource Management**: Standalone resource inventory (`resources`) with polymorphic attachment (`resource_attachments`) to programmes, modules, or lessons while enforcing parent consistency.
  6. **Lifecycle & Publishing**: Direct self-publishing model for authorized professionals; draft, published, archived, and suspended states; price change auditing (`price_history`); publication status auditing (`publication_history`).
  7. **Moderation Integration**: Integration with Group F post-publication moderation workflows; unpublishing preserves existing enrolments and learner progress history.

#### Workstream BE-WS06: Learning, Enrolments & Progress
- **Objective**: Design complete backend engineering specifications for learner access control, payment-verified entitlements, progress tracking, and access continuity.
- **Core Capabilities**:
  1. **Enrolment Lifecycle**: Free and paid programme enrolments (`enrolments`), linking to verified payment allocations (`payment_allocation_id`), status tracking (`active`, `completed`, `cancelled`, `suspended`).
  2. **Payment-Verified Entitlement**: Enrolment strictly gated behind verified provider payments; pending or failed payments grant zero access.
  3. **Repeat Access Protection**: Repeat access to already-purchased programmes must be idempotent and never charge the learner twice.
  4. **Granular Progress Tracking**: Three-tier progress structure: `programme_progress`, `module_progress`, and `lesson_progress`.
  5. **Discrete Lesson Completion Invariant**: Merely opening or viewing a lesson **must not** automatically mark it completed. Completion requires an explicit, discrete user trigger or verified watch completion.
  6. **Rollup Metrics**: Automated calculation of completed lesson counts, total lesson counts, and progress percentages (`0.00%` to `100.00%`).
  7. **Learner Dashboard & Continuity**: Last activity tracking (`last_accessed_at`), completion timestamps (`completed_at`), and uninterrupted access continuity following non-destructive creator content revisions.

### 2.3 Group C Specialist Agent Allocation (Agents C00 – C07)
Per `orchestrator_1/DISPATCH.md` and Phase 6 Strategy Section 7, Group C is organized into eight specialist agent roles:

| Agent ID | Role Title | Core Functional Responsibility |
|:---|:---|:---|
| **Agent C00** | Group Lead / Marketplace Architect | Overall architectural governance for Group C; cross-group contract synchronization; deliverable consolidation; dependency management with Agent 00. |
| **Agent C01** | Programme Creation & Editing | Programme metadata, slugs, descriptions, pricing configuration, price history tracking, creator profile validation, and draft lifecycle management. |
| **Agent C02** | Modules, Lessons & Content Ordering | Structural hierarchy (`Programme → Modules → Lessons`), display ordering constraints, slug resolution, preview lesson configuration, and duration accounting. |
| **Agent C03** | Resource Management & Storage Integration | Resource cataloging, polymorphic attachments (`resource_attachments`), parent consistency enforcement, and Cloudflare R2 storage integration via Group A's shared storage abstraction. |
| **Agent C04** | Publishing, Revisions & Moderation | Publication state machine (`draft`, `published`, `archived`, `suspended`), direct publishing rules, publication history tracking, and Group F moderation integration (unpublishing/reinstatement). |
| **Agent C05** | Enrolment and Entitlement | Free and paid enrolment state management, payment-verified entitlement verification (Group E integration), duplicate enrolment prevention, and repeat-access idempotency. |
| **Agent C06** | Learning Progress and Completion | Progress hierarchy (`lesson_progress`, `module_progress`, `programme_progress`), enforcement of discrete lesson completion (anti-auto-complete), rollup metric calculations, and learner dashboard contracts. |
| **Agent C07** | Independent Domain QA | Objective verification of all Group C specifications against Phase 1–5 baselines, Phase 6 Wave 1 restrictions, test strategy creation, risk cataloging, and formal sign-off. |

### 2.4 Cross-Group Boundaries and Dependencies

#### 1. Boundary with Group A (Foundation & Shared Infrastructure)
- **Shared Storage Interface**: Group C **never** interacts directly with Cloudflare R2 SDKs or configures raw S3 credentials. Group C strictly consumes Group A's shared `StorageService` interface to request upload presigned URLs, verify object existence, extract file metadata (size, MIME type), and generate short-lived private download URLs.
- **Database Session & Transactions**: Group C consumes Group A's database session lifecycle, transaction context managers, and transaction-local RLS context propagation (`SET LOCAL app.current_user_id`, `SET LOCAL app.current_role`).
- **API Standards & Common Conventions**: Group C adopts Group A's standard HTTP error envelopes, RFC 7807 problem details, correlation ID propagation (`X-Correlation-ID`), and standardized pagination/sorting query conventions.
- **Logging & Background Jobs**: Group C dispatches asynchronous events (such as progress rollup recalculations or storage cleanup) through Group A's background job interface.

#### 2. Boundary with Group B (Identity & Professional Domain)
- **Identity Context**: Group C consumes authenticated principal tokens and active role contexts from Group B.
- **Creator Eligibility**: Only authenticated users with an active account (`account_status = 'active'`) and an authorized professional profile (`professional_profiles` with `professional_authorizations.authorization_status = 'authorized'`) are permitted to author and publish programmes.
- **Learner Eligibility**: Any active platform user (`account_status = 'active'`) possessing the `learner` role can enrol in programmes.
- **Role Isolation**: A user's professional role does **not** grant administrative access to marketplace catalogue moderation or other professionals' draft programmes.

#### 3. Boundary with Group E (Payments & Finance)
- **Obligation Generation**: For paid programmes, Group C issues a financial obligation request to Group E containing `debtor_user_id`, `amount_due`, `currency`, `target_type='programme'`, and `target_id`.
- **Payment Verification**: Group C **never** marks an enrolment active based solely on a frontend redirect or client-side confirmation. Enrolment activation requires a verified payment confirmation and valid `payment_allocation_id` from Group E.
- **Idempotency**: Duplicate payment callbacks or webhook retries from M-Pesa or card gateways must correlate to existing payment allocations and never generate duplicate enrolments.
- **Refund & Revocation**: If Group E registers a refund or chargeback against a payment allocation, Group E emits a payment revocation event, triggering Group C to transition the corresponding enrolment status to `revoked`/`cancelled` while preserving progress audit history.
- **Commission & Tariffs**: Group C does not define or hardcode platform commission rates. Commercial seed values (e.g., 15% programme commission in Phase 5 seeds vs. 10% in Phase 3 proposal) remain gated by Group E and Product Owner approval.

#### 4. Boundary with Group F (Administration, Moderation & Communications)
- **Post-Publication Moderation**: Group C adheres to the established direct publication model. Once published by a professional, the programme is available in the public catalogue. Group F content moderators can review reported or live programmes.
- **Moderation Actions**: When Group F issues an administrative takedown or suspension (`moderation_cases` / `moderation_actions`), Group C updates `programmes.publication_status = 'suspended'` and logs an entry in `publication_history`.
- **Learner Continuity Invariant**: Administrative suspension or unpublishing hides the programme from new discovery and purchase, but **must not** delete existing enrolments, payments, or learner progress records.
- **Notification Events**: Group C publishes domain events (e.g. `programme.published`, `enrolment.created`, `programme.completed`) that Group F's communication subsystem consumes to deliver templated emails and in-app notifications.

### 2.5 Wave 1 Architectural Restrictions & Prohibitions
To ensure integrity and prevent architectural drift, Group C operates under strict Wave 1 guardrails:
1. **No Application Feature Code**: Group C must not implement backend application code, endpoint routers, or business logic services in Wave 1.
2. **No Repository Modification**: The backend codebase repository must remain untouched during Wave 1.
3. **No Schema Alteration or Duplication**: Group C must not modify PostgreSQL schemas, edit Alembic migrations, or duplicate SQLAlchemy models. The standalone `psychhub_db` package is authoritative.
4. **No Storage Duplication**: Group C must not instantiate private storage buckets, custom boto3 clients, or direct R2 connections.
5. **Never Invent Payment Success**: No mocked or assumed payment success is permitted in production flows. Paid entitlements require verified provider evidence.
6. **No Scope Inflation**: The following features are explicitly **excluded from MVP** and must not be specified or designed:
   - Quizzes, tests, or graded assignments
   - Certificates of completion or credential issuance
   - AI tutoring, conversational chatbots, or automated assistants
   - Live group webinars (covered under Domain 4 / Live Sessions)
   - Multi-instructor revenue splitting or co-authoring
7. **Therapy Separation Invariant**: A programme purchase **does not** create a therapist-client relationship. Clinical therapy intake, informed consent, and confidential sessions remain strictly separated in Domain 4.
8. **Discrete Completion Invariant**: Merely opening, scrolling, or loading a lesson must never mark it completed. Completion requires an explicit discrete completion signal.
9. **Repeat Access Invariant**: Re-accessing or resuming an already-purchased programme must never prompt or require additional payment.

---

## 3. Phase 5 Database Engineering Physical Schema Specification

### 3.1 Architectural Schema Standards
Per Phase 5 Consolidated Baseline Section 12:
- **Primary Keys**: Universally Unique Identifiers (UUID v4) via PostgreSQL `UUID`.
- **Foreign Keys**: Explicit relational references enforcing relational integrity with designated cascading actions (`ON DELETE CASCADE` or `RESTRICT`).
- **Monetary Values**: `NUMERIC(12, 2)` accompanied by an explicit ISO 4217 three-letter currency code (`VARCHAR(3)`, default `'KES'`).
- **Timestamps**: `TIMESTAMPTZ` (SQLAlchemy `DateTime(timezone=True)`) stored in UTC.
- **State Fields**: Controlled lowercase strings validated by SQL Check Constraints.
- **File References**: PostgreSQL stores metadata and Cloudflare R2 object reference strings (`VARCHAR(512)`); binary objects are never stored in the database.

---

### 3.2 Domain 3: Marketplace & Content Tables

#### Table 1: `programmes`
- **Model Class**: `psychhub_db.models.marketplace.Programme`
- **Table Name**: `programmes`
- **Purpose**: Master entity for educational wellness programmes authored by verified professionals.

| Column Name | PostgreSQL Type | Nullable | PK | Default | Foreign Key | Description |
|:---|:---|:---:|:---:|:---|:---|:---|
| `id` | `UUID` | No | Yes | `uuid.uuid4` | None | Primary identifier |
| `creator_profile_id` | `UUID` | No | No | None | `professional_profiles.id` | Reference to owning professional profile |
| `slug` | `VARCHAR(255)` | No | No | None | None | URL-safe unique public identifier |
| `title` | `VARCHAR(255)` | No | No | None | None | Programme title |
| `summary` | `TEXT` | No | No | None | None | Short promotional summary |
| `description` | `TEXT` | No | No | None | None | Detailed course syllabus and description |
| `pricing_type` | `VARCHAR(16)` | No | No | `'paid'` | None | Pricing classification: `'free'` or `'paid'` |
| `price` | `NUMERIC(12, 2)` | No | No | `0.00` | None | Current listing price |
| `currency` | `VARCHAR(3)` | No | No | `'KES'` | None | ISO 4217 currency code |
| `difficulty_level` | `VARCHAR(32)` | No | No | `'all_levels'` | None | Difficulty level (e.g., beginner, intermediate) |
| `publication_status` | `VARCHAR(32)` | No | No | `'draft'` | None | Current lifecycle status |
| `published_at` | `TIMESTAMPTZ` | Yes | No | None | None | Timestamp of first publication |
| `created_at` | `TIMESTAMPTZ` | No | No | `utcnow()` | None | Record creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | No | No | `utcnow()` | None | Record modification timestamp |

- **Constraints**:
  - `uq_programmes_slug`: `UNIQUE (slug)`
  - `ck_programme_price_positive`: `CHECK (price >= 0)`
  - `ck_programme_pricing_type`: `CHECK (pricing_type IN ('free', 'paid'))`
  - `ck_programme_pub_status`: `CHECK (publication_status IN ('draft', 'published', 'archived', 'suspended'))`
- **ORM Relationships**:
  - `modules`: `relationship("Module", back_populates="programme", order_by="Module.display_order")`

---

#### Table 2: `modules`
- **Model Class**: `psychhub_db.models.marketplace.Module`
- **Table Name**: `modules`
- **Purpose**: Structural thematic sections dividing a programme into sequential units.

| Column Name | PostgreSQL Type | Nullable | PK | Default | Foreign Key | Description |
|:---|:---|:---:|:---:|:---|:---|:---|
| `id` | `UUID` | No | Yes | `uuid.uuid4` | None | Primary identifier |
| `programme_id` | `UUID` | No | No | None | `programmes.id ON DELETE CASCADE` | Owning parent programme |
| `title` | `VARCHAR(255)` | No | No | None | None | Module title |
| `description` | `TEXT` | Yes | No | None | None | Module overview / learning objectives |
| `display_order` | `INTEGER` | No | No | None | None | Sequential ordering index within programme |
| `is_published` | `BOOLEAN` | No | No | `True` | None | Visibility toggle |
| `created_at` | `TIMESTAMPTZ` | No | No | `utcnow()` | None | Creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | No | No | `utcnow()` | None | Modification timestamp |

- **Constraints**:
  - `uq_module_programme_order`: `UNIQUE (programme_id, display_order)`
- **ORM Relationships**:
  - `programme`: `relationship("Programme", back_populates="modules")`
  - `lessons`: `relationship("Lesson", back_populates="module", order_by="Lesson.display_order")`

---

#### Table 3: `lessons`
- **Model Class**: `psychhub_db.models.marketplace.Lesson`
- **Table Name**: `lessons`
- **Purpose**: Discrete learning units containing instructional text, video, or audio content.

| Column Name | PostgreSQL Type | Nullable | PK | Default | Foreign Key | Description |
|:---|:---|:---:|:---:|:---|:---|:---|
| `id` | `UUID` | No | Yes | `uuid.uuid4` | None | Primary identifier |
| `module_id` | `UUID` | No | No | None | `modules.id ON DELETE CASCADE` | Owning parent module |
| `title` | `VARCHAR(255)` | No | No | None | None | Lesson title |
| `slug` | `VARCHAR(255)` | No | No | None | None | URL slug within module |
| `content_type` | `VARCHAR(32)` | No | No | `'video'` | None | Instructional medium (`video`, `written`, `audio`) |
| `body_content` | `TEXT` | Yes | No | None | None | Markdown/HTML body for text lessons |
| `media_storage_ref` | `VARCHAR(512)` | Yes | No | None | None | Cloudflare R2 object reference key |
| `duration_seconds` | `INTEGER` | No | No | `0` | None | Estimated or recorded duration in seconds |
| `display_order` | `INTEGER` | No | No | None | None | Sequential ordering index within module |
| `is_preview` | `BOOLEAN` | No | No | `False` | None | Free preview accessibility toggle |
| `is_published` | `BOOLEAN` | No | No | `True` | None | Visibility toggle |
| `created_at` | `TIMESTAMPTZ` | No | No | `utcnow()` | None | Creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | No | No | `utcnow()` | None | Modification timestamp |

- **Constraints**:
  - `uq_lesson_module_order`: `UNIQUE (module_id, display_order)`
- **ORM Relationships**:
  - `module`: `relationship("Module", back_populates="lessons")`

---

#### Table 4: `resources`
- **Model Class**: `psychhub_db.models.marketplace.Resource`
- **Table Name**: `resources`
- **Purpose**: Catalogue of downloadable files, worksheets, reading guides, and supplemental learning assets.

| Column Name | PostgreSQL Type | Nullable | PK | Default | Foreign Key | Description |
|:---|:---|:---:|:---:|:---|:---|:---|
| `id` | `UUID` | No | Yes | `uuid.uuid4` | None | Primary identifier |
| `title` | `VARCHAR(255)` | No | No | None | None | Resource title |
| `description` | `TEXT` | Yes | No | None | None | Summary of resource utility |
| `resource_type` | `VARCHAR(32)` | No | No | `'pdf'` | None | File category (`pdf`, `worksheet`, `link`) |
| `storage_ref` | `VARCHAR(512)` | Yes | No | None | None | Cloudflare R2 storage key or external URL |
| `file_size_bytes` | `INTEGER` | Yes | No | None | None | File size in bytes |
| `mime_type` | `VARCHAR(100)` | Yes | No | None | None | MIME type string (e.g. `application/pdf`) |
| `created_at` | `TIMESTAMPTZ` | No | No | `utcnow()` | None | Ingestion timestamp |

---

#### Table 5: `resource_attachments`
- **Model Class**: `psychhub_db.models.marketplace.ResourceAttachment`
- **Table Name**: `resource_attachments`
- **Purpose**: Polymorphic junction table attaching resources to programmes, modules, or lessons while maintaining programme parent integrity.

| Column Name | PostgreSQL Type | Nullable | PK | Default | Foreign Key | Description |
|:---|:---|:---:|:---:|:---|:---|:---|
| `id` | `UUID` | No | Yes | `uuid.uuid4` | None | Primary identifier |
| `resource_id` | `UUID` | No | No | None | `resources.id ON DELETE CASCADE` | Referenced resource asset |
| `programme_id` | `UUID` | No | No | None | `programmes.id ON DELETE CASCADE` | Enforcing parent programme context |
| `attachable_type` | `VARCHAR(32)` | No | No | None | None | Target entity type (`programme`, `module`, `lesson`) |
| `attachable_id` | `UUID` | No | No | None | None | Target entity UUID |
| `display_order` | `INTEGER` | No | No | `0` | None | Display sequence among attached resources |
| `created_at` | `TIMESTAMPTZ` | No | No | `utcnow()` | None | Attachment creation timestamp |

---

#### Table 6: `price_history`
- **Model Class**: `psychhub_db.models.marketplace.PriceHistory`
- **Table Name**: `price_history`
- **Purpose**: Immutable audit trail of programme pricing adjustments over time.

| Column Name | PostgreSQL Type | Nullable | PK | Default | Foreign Key | Description |
|:---|:---|:---:|:---:|:---|:---|:---|
| `id` | `UUID` | No | Yes | `uuid.uuid4` | None | Primary identifier |
| `programme_id` | `UUID` | No | No | None | `programmes.id ON DELETE CASCADE` | Referenced programme |
| `price` | `NUMERIC(12, 2)` | No | No | None | None | Historical price point |
| `currency` | `VARCHAR(3)` | No | No | None | None | Currency identifier (`KES`) |
| `effective_from` | `TIMESTAMPTZ` | No | No | `utcnow()` | None | Start timestamp of pricing validity |
| `effective_to` | `TIMESTAMPTZ` | Yes | No | None | None | End timestamp of pricing validity |
| `changed_by_user_id` | `UUID` | No | No | None | `users.id` | User actor responsible for change |

---

#### Table 7: `publication_history`
- **Model Class**: `psychhub_db.models.marketplace.PublicationHistory`
- **Table Name**: `publication_history`
- **Purpose**: Immutable audit log of programme publication lifecycle transitions.

| Column Name | PostgreSQL Type | Nullable | PK | Default | Foreign Key | Description |
|:---|:---|:---:|:---:|:---|:---|:---|
| `id` | `UUID` | No | Yes | `uuid.uuid4` | None | Primary identifier |
| `programme_id` | `UUID` | No | No | None | `programmes.id ON DELETE CASCADE` | Referenced programme |
| `old_status` | `VARCHAR(32)` | No | No | None | None | Pre-transition status |
| `new_status` | `VARCHAR(32)` | No | No | None | None | Post-transition status |
| `reason` | `TEXT` | Yes | No | None | None | Rationale for transition / moderation note |
| `changed_by_user_id` | `UUID` | No | No | None | `users.id` | User actor (creator or moderator) |
| `changed_at` | `TIMESTAMPTZ` | No | No | `utcnow()` | None | Event timestamp |

---

#### Table 8: `enrolments`
- **Model Class**: `psychhub_db.models.marketplace.Enrolment`
- **Table Name**: `enrolments`
- **Purpose**: Learner entitlement record granting access to a specific programme.

| Column Name | PostgreSQL Type | Nullable | PK | Default | Foreign Key | Description |
|:---|:---|:---:|:---:|:---|:---|:---|
| `id` | `UUID` | No | Yes | `uuid.uuid4` | None | Primary identifier |
| `user_id` | `UUID` | No | No | None | `users.id ON DELETE CASCADE` | Enrolled learner user |
| `programme_id` | `UUID` | No | No | None | `programmes.id ON DELETE CASCADE` | Enrolled programme |
| `enrolment_type` | `VARCHAR(16)` | No | No | `'paid'` | None | Entitlement basis: `'free'` or `'paid'` |
| `payment_allocation_id` | `UUID` | Yes | No | None | None | Foreign reference to `payment_allocations.id` |
| `status` | `VARCHAR(32)` | No | No | `'active'` | None | Enrolment status (`active`, `completed`, `cancelled`) |
| `enrolled_at` | `TIMESTAMPTZ` | No | No | `utcnow()` | None | Enrolment initiation timestamp |
| `completed_at` | `TIMESTAMPTZ` | Yes | No | None | None | Final programme completion timestamp |

- **Schema Finding & Architectural Note**: In the Phase 5 schema, `enrolments.payment_allocation_id` is defined as a `UUID` column without a formal DDL Foreign Key constraint to prevent circular migration dependencies with Domain 5 (`payments`). The application layer and integration contracts enforce that paid enrolments require a valid `payment_allocations.id`. Furthermore, business invariants mandate unique active enrolments per `(user_id, programme_id)`.

---

### 3.3 Domain 3 (cont): Learning Progress Tables

#### Table 9: `programme_progress`
- **Model Class**: `psychhub_db.models.learning.ProgrammeProgress`
- **Table Name**: `programme_progress`
- **Purpose**: Top-level learning progress rollup for an enrolment.

| Column Name | PostgreSQL Type | Nullable | PK | Default | Foreign Key | Description |
|:---|:---|:---:|:---:|:---|:---|:---|
| `id` | `UUID` | No | Yes | `uuid.uuid4` | None | Primary identifier |
| `enrolment_id` | `UUID` | No | No | None | `enrolments.id ON DELETE CASCADE` | 1-to-1 link to learner enrolment |
| `completed_lessons_count` | `INTEGER` | No | No | `0` | None | Number of completed lessons |
| `total_lessons_count` | `INTEGER` | No | No | `0` | None | Total active lessons in programme |
| `progress_percentage` | `NUMERIC(5, 2)` | No | No | `0.00` | None | Percentage complete (`0.00` to `100.00`) |
| `is_completed` | `BOOLEAN` | No | No | `False` | None | Programme completion indicator |
| `last_accessed_at` | `TIMESTAMPTZ` | No | No | `utcnow()` | None | Learner last activity timestamp |
| `completed_at` | `TIMESTAMPTZ` | Yes | No | None | None | Timestamp when 100% was attained |

- **Constraints**:
  - `uq_programme_progress_enrolment_id`: `UNIQUE (enrolment_id)`
  - `ck_prog_progress_pct`: `CHECK (progress_percentage >= 0.00 AND progress_percentage <= 100.00)`

---

#### Table 10: `module_progress`
- **Model Class**: `psychhub_db.models.learning.ModuleProgress`
- **Table Name**: `module_progress`
- **Purpose**: Intermediate progress rollup tracking completion of lessons within a specific module.

| Column Name | PostgreSQL Type | Nullable | PK | Default | Foreign Key | Description |
|:---|:---|:---:|:---:|:---|:---|:---|
| `id` | `UUID` | No | Yes | `uuid.uuid4` | None | Primary identifier |
| `enrolment_id` | `UUID` | No | No | None | `enrolments.id ON DELETE CASCADE` | Referenced enrolment |
| `module_id` | `UUID` | No | No | None | `modules.id ON DELETE CASCADE` | Referenced module |
| `completed_lessons_count` | `INTEGER` | No | No | `0` | None | Completed lessons in this module |
| `total_lessons_count` | `INTEGER` | No | No | `0` | None | Total lessons in this module |
| `is_completed` | `BOOLEAN` | No | No | `False` | None | Module completion flag |
| `completed_at` | `TIMESTAMPTZ` | Yes | No | None | None | Module completion timestamp |

- **Constraints**:
  - `uq_module_progress_enrolment`: `UNIQUE (enrolment_id, module_id)`

---

#### Table 11: `lesson_progress`
- **Model Class**: `psychhub_db.models.learning.LessonProgress`
- **Table Name**: `lesson_progress`
- **Purpose**: Atomic tracking record for individual lesson consumption and discrete completion status.

| Column Name | PostgreSQL Type | Nullable | PK | Default | Foreign Key | Description |
|:---|:---|:---:|:---:|:---|:---|:---|
| `id` | `UUID` | No | Yes | `uuid.uuid4` | None | Primary identifier |
| `enrolment_id` | `UUID` | No | No | None | `enrolments.id ON DELETE CASCADE` | Referenced enrolment |
| `lesson_id` | `UUID` | No | No | None | `lessons.id ON DELETE CASCADE` | Referenced lesson |
| `status` | `VARCHAR(32)` | No | No | `'not_started'` | None | Status: `'not_started'`, `'in_progress'`, `'completed'` |
| `progress_seconds` | `INTEGER` | No | No | `0` | None | Video playback position / reading duration |
| `completed_at` | `TIMESTAMPTZ` | Yes | No | None | None | Discrete completion timestamp |
| `last_accessed_at` | `TIMESTAMPTZ` | No | No | `utcnow()` | None | Last interaction timestamp |

- **Constraints**:
  - `uq_lesson_progress_enrolment`: `UNIQUE (enrolment_id, lesson_id)`
  - `ck_lesson_progress_status`: `CHECK (status IN ('not_started', 'in_progress', 'completed'))`

---

### 3.4 Intersecting Core Entities

#### Table 12: `users`
- **Model Class**: `psychhub_db.models.identity.User`
- **Table Name**: `users`
- **Intersection Context**: Master user identity for programme creators, learners, price adjusters, and moderators.

| Column Name | PostgreSQL Type | Nullable | PK | Default | Constraints / Indexes |
|:---|:---|:---:|:---:|:---|:---|
| `id` | `UUID` | No | Yes | `uuid.uuid4` | PK |
| `email` | `VARCHAR(255)` | No | No | None | `ix_users_email` (Unique), `ix_users_lower_email` (Unique) |
| `password_hash` | `VARCHAR(255)` | No | No | None | Argon2id hash |
| `account_status` | `VARCHAR(32)` | No | No | `'pending_verification'` | `ck_users_ck_user_status`: `('pending_verification', 'active', 'suspended', 'deactivated')` |
| `email_verified` | `BOOLEAN` | No | No | `False` | Verification flag |
| `phone_number` | `VARCHAR(32)` | Yes | No | None | Optional phone number |
| `phone_verified` | `BOOLEAN` | No | No | `False` | Phone verification flag |
| `failed_login_attempts`| `INTEGER` | No | No | `0` | Lockout tracking |
| `locked_until` | `TIMESTAMPTZ` | Yes | No | None | Lockout expiration |
| `created_at` | `TIMESTAMPTZ` | No | No | `utcnow()` | Account creation |
| `updated_at` | `TIMESTAMPTZ` | No | No | `utcnow()` | Last update |

---

#### Table 13: `user_profiles`
- **Model Class**: `psychhub_db.models.identity.UserProfile`
- **Table Name**: `user_profiles`
- **Intersection Context**: Learner personal details, display name, and localization settings.

| Column Name | PostgreSQL Type | Nullable | PK | Default | Foreign Key & Constraints |
|:---|:---|:---:|:---:|:---|:---|
| `id` | `UUID` | No | Yes | `uuid.uuid4` | PK |
| `user_id` | `UUID` | No | No | None | `users.id ON DELETE CASCADE`, `UNIQUE (user_id)` |
| `first_name` | `VARCHAR(100)` | No | No | None | Learner given name |
| `last_name` | `VARCHAR(100)` | No | No | None | Learner surname |
| `display_name` | `VARCHAR(100)` | Yes | No | None | Public display handle |
| `date_of_birth` | `DATE` | Yes | No | None | Age verification |
| `age_bracket` | `VARCHAR(16)` | Yes | No | None | Demographic bracket |
| `timezone` | `VARCHAR(64)` | No | No | `'Africa/Nairobi'` | Learner IANA timezone |
| `locale` | `VARCHAR(10)` | No | No | `'en'` | Interface language |
| `bio` | `TEXT` | Yes | No | None | Personal biography |
| `created_at` | `TIMESTAMPTZ` | No | No | `utcnow()` | Profile creation |
| `updated_at` | `TIMESTAMPTZ` | No | No | `utcnow()` | Profile update |

---

#### Table 14: `professional_profiles`
- **Model Class**: `psychhub_db.models.professionals.ProfessionalProfile`
- **Table Name**: `professional_profiles`
- **Intersection Context**: Directly referenced by `programmes.creator_profile_id`. Links author to professional identity.

| Column Name | PostgreSQL Type | Nullable | PK | Default | Foreign Key & Constraints |
|:---|:---|:---:|:---:|:---|:---|
| `id` | `UUID` | No | Yes | `uuid.uuid4` | PK |
| `user_id` | `UUID` | No | No | None | `users.id ON DELETE CASCADE`, `UNIQUE (user_id)` |
| `professional_title` | `VARCHAR(128)` | No | No | None | E.g. "Clinical Psychologist", "Counsellor" |
| `headline` | `VARCHAR(255)` | Yes | No | None | Marketplace listing tagline |
| `bio` | `TEXT` | No | No | None | Clinical / educational background |
| `consultation_duration_minutes` | `INTEGER` | No | No | `60` | Direct session length |
| `default_hourly_rate` | `NUMERIC(12, 2)` | No | No | None | Professional hourly fee |
| `currency` | `VARCHAR(3)` | No | No | `'KES'` | Fee currency |
| `is_published` | `BOOLEAN` | No | No | `False` | Directory visibility |
| `created_at` | `TIMESTAMPTZ` | No | No | `utcnow()` | Profile creation |
| `updated_at` | `TIMESTAMPTZ` | No | No | `utcnow()` | Profile update |

---

#### Table 15: `professional_authorizations`
- **Model Class**: `psychhub_db.models.professionals.ProfessionalAuthorization`
- **Table Name**: `professional_authorizations`
- **Intersection Context**: Governs whether a professional is legally authorized to author, publish, and sell programmes.

| Column Name | PostgreSQL Type | Nullable | PK | Default | Foreign Key & Constraints |
|:---|:---|:---:|:---:|:---|:---|
| `id` | `UUID` | No | Yes | `uuid.uuid4` | PK |
| `professional_profile_id` | `UUID` | No | No | None | `professional_profiles.id ON DELETE CASCADE`, `UNIQUE` |
| `authorization_status` | `VARCHAR(32)` | No | No | `'pending'` | Status (`pending`, `authorized`, `suspended`, `expired`) |
| `authorized_by_user_id` | `UUID` | No | No | None | `users.id` (Compliance / Admin officer) |
| `authorized_at` | `TIMESTAMPTZ` | No | No | `utcnow()` | Verification approval timestamp |
| `expires_at` | `TIMESTAMPTZ` | No | No | None | Annual credential expiry date |
| `restrictions` | `TEXT` | Yes | No | None | Specific practice restrictions |
| `created_at` | `TIMESTAMPTZ` | No | No | `utcnow()` | Authorization creation |
| `updated_at` | `TIMESTAMPTZ` | No | No | `utcnow()` | Authorization update |

---

#### Table 16: `payments`
- **Model Class**: `psychhub_db.models.payments.Payment`
- **Table Name**: `payments`
- **Intersection Context**: Inbound financial transactions funding programme purchases.

| Column Name | PostgreSQL Type | Nullable | PK | Default | Foreign Key & Constraints |
|:---|:---|:---:|:---:|:---|:---|
| `id` | `UUID` | No | Yes | `uuid.uuid4` | PK |
| `payment_reference` | `VARCHAR(64)` | No | No | None | `UNIQUE (payment_reference)` |
| `provider_id` | `UUID` | No | No | None | `payment_providers.id` |
| `payer_user_id` | `UUID` | No | No | None | `users.id` |
| `amount` | `NUMERIC(12, 2)` | No | No | None | `ck_payments_ck_payment_positive_amount: (amount > 0)` |
| `currency` | `VARCHAR(3)` | No | No | `'KES'` | Currency |
| `payment_purpose` | `VARCHAR(32)` | No | No | `'programme_purchase'` | `('programme_purchase', 'session_payment', 'subscription_payment', 'top_up')` |
| `status` | `VARCHAR(32)` | No | No | `'initiated'` | `('initiated', 'pending', 'completed', 'failed', 'cancelled', 'refunded')` |
| `failure_reason` | `TEXT` | Yes | No | None | Provider error details |
| `created_at` | `TIMESTAMPTZ` | No | No | `utcnow()` | `ix_payments_created_at` |
| `updated_at` | `TIMESTAMPTZ` | No | No | `utcnow()` | Index: `ix_payments_payer_status (payer_user_id, status)` |

---

#### Table 17: `payment_allocations`
- **Model Class**: `psychhub_db.models.payments.PaymentAllocation`
- **Table Name**: `payment_allocations`
- **Intersection Context**: Directly referenced by `enrolments.payment_allocation_id`. Links confirmed payment to programme obligation.

| Column Name | PostgreSQL Type | Nullable | PK | Default | Foreign Key & Constraints |
|:---|:---|:---:|:---:|:---|:---|
| `id` | `UUID` | No | Yes | `uuid.uuid4` | PK |
| `payment_id` | `UUID` | No | No | None | `payments.id`, `ix_allocations_payment` |
| `obligation_id` | `UUID` | No | No | None | `financial_obligations.id`, `ix_allocations_obligation` |
| `allocated_amount` | `NUMERIC(12, 2)` | No | No | None | `ck_payment_allocations_ck_alloc_positive_amount: (allocated_amount > 0)` |
| `currency` | `VARCHAR(3)` | No | No | `'KES'` | Currency |
| `allocated_at` | `TIMESTAMPTZ` | No | No | `utcnow()` | Timestamp of allocation |

---

#### Table 18: `refunds`
- **Model Class**: `psychhub_db.models.payments.Refund`
- **Table Name**: `refunds`
- **Intersection Context**: Reversal transactions that trigger entitlement revocation or access suspension in Group C.

| Column Name | PostgreSQL Type | Nullable | PK | Default | Foreign Key & Constraints |
|:---|:---|:---:|:---:|:---|:---|
| `id` | `UUID` | No | Yes | `uuid.uuid4` | PK |
| `refund_reference` | `VARCHAR(64)` | No | No | None | `UNIQUE (refund_reference)` |
| `payment_id` | `UUID` | No | No | None | `payments.id` |
| `payment_allocation_id` | `UUID` | No | No | None | `payment_allocations.id` |
| `amount` | `NUMERIC(12, 2)` | No | No | None | `ck_refunds_ck_refund_positive_amount: (amount > 0)` |
| `currency` | `VARCHAR(3)` | No | No | `'KES'` | Currency |
| `refund_type` | `VARCHAR(16)` | No | No | `'full'` | `ck_refunds_ck_refund_type: ('full', 'partial')` |
| `status` | `VARCHAR(32)` | No | No | `'approved'` | `ck_refunds_ck_refund_status: ('approved', 'processing', 'completed', 'failed', 'rejected')` |
| `reason` | `TEXT` | No | No | None | Justification for refund |
| `requested_by_user_id` | `UUID` | No | No | None | `users.id` |
| `approved_by_user_id` | `UUID` | Yes | No | None | `users.id` |
| `provider_refund_reference` | `VARCHAR(128)` | Yes | No | None | External provider transaction ID |
| `created_at` | `TIMESTAMPTZ` | No | No | `utcnow()` | Request timestamp |
| `processed_at` | `TIMESTAMPTZ` | Yes | No | None | Completion timestamp |

---

## 4. Features Discovered

The following features have been extracted through comprehensive probing of the Phase 5 Database Engineering Baseline, the Phase 6 Execution Strategy, and the live Python codebase:

## Features Discovered
| # | Category | Feature | Description | Inputs | Outputs | Error Behavior | Discovered Via |
|---|----------|---------|-------------|--------|---------|----------------|----------------|
| 1 | BE-WS05 Content | Programme Drafting & Authoring | Professionals create programme draft shell with title, description, and difficulty level | `creator_profile_id`, `title`, `summary`, `description`, `difficulty_level` | Programme UUID, `publication_status='draft'`, initial timestamp | Returns error if creator is not authorized professional | Phase 5 PDF §7, `programmes` model |
| 2 | BE-WS05 Content | Slug Generation & Uniqueness | Unique public URL slug assigned to programme for discovery | `slug` string | Guaranteed unique public slug | Fails with `uq_programmes_slug` violation if duplicate | Alembic migration, `programmes.slug` |
| 3 | BE-WS05 Content | Programme Pricing Configuration | Support for free and paid programmes with explicit currency and non-negative amounts | `pricing_type` ('free'/'paid'), `price`, `currency` | Stored price and pricing type | Check constraint violation if `price < 0` or invalid type | `ck_programme_price_positive`, `ck_programme_pricing_type` |
| 4 | BE-WS05 Content | Price History Auditing | Automatic recording of all price changes with effective date range and actor attribution | `programme_id`, `price`, `currency`, `changed_by_user_id` | `price_history` record with `effective_from` | Fails if `programme_id` or user does not exist | `price_history` model, Phase 5 PDF §4 |
| 5 | BE-WS05 Content | Module Structural Ordering | Thematic grouping of lessons within a programme ordered by sequential display integer | `programme_id`, `title`, `display_order` | `modules` record with validated order | Fails with `uq_module_programme_order` if duplicate order in programme | `uq_module_programme_order`, Phase 5 PDF §7 |
| 6 | BE-WS05 Content | Lesson Typology & Text Content | Support for written markdown/HTML lessons with duration and ordering | `module_id`, `title`, `content_type='written'`, `body_content` | `lessons` record | Fails with `uq_lesson_module_order` if duplicate order in module | `lessons` model, Phase 6 Strategy §3 |
| 7 | BE-WS05 Content | Video/Audio Media Lesson References | Storage of private Cloudflare R2 object reference keys for video/audio lessons | `module_id`, `media_storage_ref`, `duration_seconds` | `lessons` record with storage pointer | Validation error if storage ref is malformed or invalid | `lessons.media_storage_ref`, Phase 5 PDF §2 |
| 8 | BE-WS05 Content | Free Lesson Preview Flag | Ability to mark specific lessons as freely accessible previews before purchase | `is_preview=True` boolean | Publicly streamable preview lesson | Denies playback if not marked preview and user un-enrolled | `lessons.is_preview`, Phase 6 Strategy WS05 |
| 9 | BE-WS05 Content | Standalone Resource Catalog | Uploading and tracking supplemental PDFs, guides, and worksheets | `title`, `resource_type`, `storage_ref`, `file_size_bytes`, `mime_type` | `resources` record | Fails if storage key or mandatory metadata missing | `resources` model, Phase 5 PDF §7 |
| 10 | BE-WS05 Content | Polymorphic Resource Attachments | Attaching resources at programme, module, or lesson level with parent consistency | `resource_id`, `programme_id`, `attachable_type`, `attachable_id`, `display_order` | `resource_attachments` record | Foreign key cascade failure if referenced entity deleted | `resource_attachments` model |
| 11 | BE-WS05 Content | Direct Self-Publishing Lifecycle | Authorized professionals directly publish programmes without pre-moderation approval | `programme_id`, actor UUID | `publication_status='published'`, `published_at=utcnow()` | Fails if creator credentials expired or professional unauthorized | Phase 5 PDF §7, `ck_programme_pub_status` |
| 12 | BE-WS05 Content | Publication History & Moderation Audit | Recording status transitions (`draft` -> `published` -> `suspended`) and reasons | `programme_id`, `old_status`, `new_status`, `reason`, `changed_by_user_id` | `publication_history` audit record | Fails if invalid status transition attempted | `publication_history` model, Phase 5 PDF §10 |
| 13 | BE-WS05 Content | Content Unpublishing Protection | Unpublishing a programme hides it from public discovery while preserving enrolled learner access | `publication_status='archived'/'suspended'` | Updated status; active enrolments remain accessible | Strict invariant: must not delete enrolments or progress | Phase 5 PDF §7, Phase 6 Strategy WS05 |
| 14 | BE-WS06 Learning | Free Programme Enrolment | Controlled enrolment path for free programmes without financial obligation | `user_id`, `programme_id`, `enrolment_type='free'` | `enrolments` record with `status='active'`, progress initialized | Fails if programme is paid or user account inactive | `enrolments` model, Phase 5 PDF §7 |
| 15 | BE-WS06 Learning | Paid Payment-Verified Enrolment | Enrolment requiring verified provider payment allocation before entitlement activation | `user_id`, `programme_id`, `enrolment_type='paid'`, `payment_allocation_id` | `enrolments` record linked to allocation | Denies access if payment is pending, failed, or unverified | `enrolments.payment_allocation_id`, Phase 6 Strategy WS06 |
| 16 | BE-WS06 Learning | Repeat Access Idempotency | Enrolled learner re-accessing purchased programme resumes without second payment | `user_id`, `programme_id` | Returns existing active enrolment and progress snapshot | Rejects secondary checkout/obligation generation | Phase 6 Strategy WS06, ORIGINAL_REQUEST.md |
| 17 | BE-WS06 Learning | Lesson Progress Tracking | Tracking reading duration, playback position, and initial access | `enrolment_id`, `lesson_id`, `progress_seconds`, `status` | `lesson_progress` record | Fails with `uq_lesson_progress_enrolment` on duplicate enrolment/lesson | `lesson_progress` model |
| 18 | BE-WS06 Learning | Discrete Lesson Completion Trigger | Explicit learner or system trigger marking a lesson completed (anti-auto-complete) | `enrolment_id`, `lesson_id`, completion event | `status='completed'`, `completed_at=utcnow()` | Disallows auto-completion merely on opening lesson | Phase 6 Strategy WS06, `ck_lesson_progress_status` |
| 19 | BE-WS06 Learning | Rollup Module Progress Recalculation | Recalculating completed lesson count and completion state when a lesson finishes | `enrolment_id`, `module_id` | Updated `module_progress.completed_lessons_count`, `is_completed` | Fails with `uq_module_progress_enrolment` on duplicate key | `module_progress` model |
| 20 | BE-WS06 Learning | Rollup Programme Progress Recalculation | Recalculating overall progress percentage and final programme completion | `enrolment_id` | `progress_percentage`, `is_completed`, `completed_at` | Fails with `ck_prog_progress_pct` if percentage < 0 or > 100 | `programme_progress` model, `ck_prog_progress_pct` |
| 21 | BE-WS06 Learning | Learner Dashboard & Activity Snapshot | Aggregation of active enrolments, completion percentages, and last access dates | `user_id` | List of enrolled programmes, progress bars, last accessed lesson | Returns empty list if no active enrolments | Phase 6 Strategy WS06, `programme_progress.last_accessed_at` |
| 22 | BE-WS06 Learning | Enrolment Revocation on Refund | Suspension or cancellation of enrolment when full refund is processed in Group E | Refund completed event, `payment_allocation_id` | `enrolments.status='cancelled'`, progress preserved | Does not delete progress records; preserves auditability | Phase 5 PDF §9, Phase 6 Strategy WS06 |
| 23 | Cross-Domain | Group A Shared Storage Abstraction | Cloudflare R2 private bucket upload/download authorization via presigned URLs | `storage_ref`, user context | Authorized presigned URL with short-lived expiration | Unauthorized error if user has no valid enrolment/ownership | Phase 6 Strategy §4 (Group A Boundary) |
| 24 | Cross-Domain | Creator Authorization & Credential Expiry | Gating programme authoring and publishing behind valid professional authorizations | `user_id`, `professional_profiles.id` | Verification of `professional_authorizations.authorization_status` | Returns 403 Forbidden if authorization is expired or revoked | Phase 5 PDF §6, `professional_authorizations` |
| 25 | Cross-Domain | Post-Publication Moderation Cases | Group F moderators reviewing published content and issuing suspensions | `programme_id`, moderation case | Moderation action, programme status updated to `suspended` | Preserves all learner progress and enrolment history | Phase 5 PDF §10, Phase 6 Strategy Group F |
| 26 | Cross-Domain | Post-Publication Notification Triggers | Emitting domain events for notifications (published, enrolled, completed) | Domain event envelope | Dispatched notification task to Group F template engine | Drops event or logs dead-letter if malformed payload | Phase 6 Strategy §9, `run_seeds.py` |

---

## 5. Edge Cases & Invariants

## Edge Cases
| # | Feature | Input / Trigger | Observed / Enforced Behavior |
|---|---------|-----------------|-----------------------------|
| 1 | Lesson Progress | Learner opens a lesson URL or streams initial 5 seconds of video | `lesson_progress.status` transitions from `'not_started'` to `'in_progress'`. Status **must not** become `'completed'`. Completion requires explicit learner completion action or verified full playback. |
| 2 | Enrolment Access | Learner who already owns active enrolment clicks "Buy Programme" again | System detects existing active enrolment for `(user_id, programme_id)`; aborts payment initiation; redirects learner directly to course dashboard without generating new obligation or charging learner. |
| 3 | Paid Enrolment | Webhook or browser redirect received for pending or failed payment | System verifies payment state with Group E. Because status is `'pending'` or `'failed'`, no enrolment is created or activated. Learner receives payment pending/failed notice. |
| 4 | Programme Pricing | Creator submits a draft programme with `price = -150.00` | Database rejects transaction immediately with check constraint violation `ck_programme_price_positive`. Price must be greater than or equal to 0.00. |
| 5 | Module Ordering | Creator attempts to assign `display_order = 1` to two different modules in the same programme | Database rejects operation with unique constraint violation `uq_module_programme_order` (`programme_id, display_order`). Module sequence numbers must be distinct. |
| 6 | Lesson Ordering | Creator attempts to insert a lesson with duplicate `display_order` within the same module | Database rejects operation with unique constraint violation `uq_lesson_module_order` (`module_id, display_order`). Lesson order within module must be unique. |
| 7 | Polymorphic Attachments | Creator attempts to attach a resource using a `programme_id` that does not match the parent module/lesson's programme | Application logic and foreign key consistency checks reject the attachment. Resource attachment requires parent programme consistency. |
| 8 | Content Lifecycle | Creator or moderator unpublishes or suspends a programme with 150 active enrolled learners | `programmes.publication_status` transitions to `'archived'` or `'suspended'`. Programme is removed from public marketplace and new purchases are blocked. However, all 150 existing enrolments remain `active`, and learners retain continuous dashboard access to complete lessons. |
| 9 | Content Revision | Creator adds a new lesson to a published module where an enrolled learner already had 100% completion | `programme_progress.total_lessons_count` increments. The learner's progress percentage is automatically recalculated (`completed / new_total * 100`). Progress percentage drops below 100%, and `is_completed` flag reverts to `False` until the new lesson is completed. |
| 10 | Payment Reversal | Group E processes a full refund for a programme purchase due to learner dispute | Group E emits payment refund completed event. Group C updates `enrolments.status = 'cancelled'`. Learner access to non-preview lessons is revoked. Historical progress records in `lesson_progress` are retained for compliance/audit. |
| 11 | Professional Expiry | A verified professional's annual credential expires (`professional_authorizations.expires_at < now()`) | Professional is prevented from publishing new programmes or updating draft programmes. However, their existing published programmes remain active in the catalogue unless explicitly moderated, and enrolled learners experience no interruption. |
| 12 | Deletion Cascades | A draft programme with draft modules and lessons is deleted by its creator | `modules` cascade deletes via `fk_modules_programme_id_programmes ON DELETE CASCADE`, which in turn cascade deletes `lessons` via `fk_lessons_module_id_modules ON DELETE CASCADE`. Associated `resource_attachments` cascade delete. Standalone `resources` remain in the catalog. |
| 13 | Progress Range Check | Buggy rollup script attempts to write `progress_percentage = 105.00` | Database check constraint `ck_prog_progress_pct` aborts transaction with error: `progress_percentage >= 0.00 AND progress_percentage <= 100.00`. |
| 14 | Lesson Status Integrity | Client attempts to patch `lesson_progress.status = 'skipped'` | Database check constraint `ck_lesson_progress_status` aborts transaction. Allowed statuses are strictly `'not_started'`, `'in_progress'`, and `'completed'`. |

---

## 6. Discrepancy & Unresolved Decision Analysis

### 6.1 Database Model vs. Baseline Specification Discrepancies
During mining and code exploration, the following key observations were noted between the Phase 5 PDF conceptual design and the physical implementation in `psychhub_db`:

1. **Enrolments Unique Active Constraint**:
   - *Phase 5 PDF Section 14*: Explicitly lists "unique active enrolments" under mandatory PostgreSQL integrity constraints.
   - *Physical Implementation*: The `enrolments` table has no explicit unique constraint or index on `(user_id, programme_id)` in Alembic migration `031e6e8c762e_initial_schema.py`.
   - *Impact & Recommendation*: In Wave 1 engineering specifications (BE-WS06), define application-level idempotency and recommend a partial unique index (`CREATE UNIQUE INDEX uq_active_enrolments ON enrolments (user_id, programme_id) WHERE status = 'active'`) for Phase 6 database review.

2. **`enrolments.payment_allocation_id` DDL Constraint**:
   - *Physical Implementation*: `payment_allocation_id` is defined as a plain `UUID` without a foreign key constraint to `payment_allocations.id`.
   - *Reason*: Avoids cross-domain circular DDL dependencies between Domain 3 and Domain 5 in the initial migration script.
   - *Specification Requirement*: Group C must enforce relational integrity at the service layer and validate foreign allocation references via Group E contracts.

3. **Programme Versioning Proposal**:
   - *Phase 5 PDF Section 5 & 16*: Mentions a proposed "Programme Version" structure to snapshot lesson content against which learner progress was recorded.
   - *Physical Implementation*: The initial physical schema in `031e6e8c762e_initial_schema.py` implements a mutable single-version hierarchy (`programmes → modules → lessons`) with `price_history` and `publication_history` tables, but without a dedicated `programme_versions` table.
   - *Recommendation*: Group C specifications must document the trade-offs of in-place content edits vs. immutable lesson versioning, recording this in the Unresolved Decision Register.

### 6.2 Commercial Tariff Discrepancy
- *Phase 3 Working Proposal*: Proposed a **10% programme platform commission**.
- *Phase 5 Seed Data (`run_seeds.py`, line 49)*: Sets `standard_programme_commission` to **15.00%** (`Decimal("15.00")`).
- *Wave 1 Rule*: Group C must not encode either 10% or 15% as a binding rule. Tariff governance belongs to Group E and Product Owner sign-off. Group C treats commercial terms as configurable parameters.

---

## 7. Delivery Handoff Checklist & Conclusion

- [x] Phase 5 Consolidated Baseline PDF fully analyzed for Domain 3 and intersecting entities.
- [x] Phase 6 Multi-Agent Parallel Execution Strategy PDF fully analyzed for Group C mandate, workstreams, boundaries, and restrictions.
- [x] All 11 Domain 3 tables completely extracted and documented (columns, types, PKs, FKs, UQs, CKs, indexes, relationships).
- [x] All 7 Intersecting tables completely extracted and documented.
- [x] Features Discovered table populated with 26 probed features.
- [x] Edge Cases & Invariants table populated with 14 edge cases.
- [x] Group C internal agent roles (C00 through C07) fully articulated.
- [x] Cross-group boundaries (A, B, E, F) and Wave 1 restrictions documented.
- [x] Discrepancies and open decisions recorded.

This concludes the authoritative specification mining report for Group C.
