# BE-WS07: Therapist–Client Engagement, Intake & Consent Detailed Engineering Specification

**Document Reference**: `docs/specifications/wave1_group_d/be_ws07_therapist_client_engagement_spec.md`  
**Deliverable**: Deliverable 1 (BE-WS07 Detailed Engineering Specification)  
**Workstream**: BE-WS07 (Therapist–Client Relationships, Dynamic Intake, Versioned Consent & Engagement Artifacts)  
**Programme**: PsychHub Phase 6 Backend Engineering — Group D (Engagement, Availability, Scheduling & Live Telehealth)  
**Author**: Worker D-M1 (BE-WS07 Specification Engineer)  
**Reviewer**: Agent D00 (Group Lead / Domain Architect) & Agent D07 (Independent Domain QA)  
**Version**: 1.0.0 (Production-Grade Engineering Baseline)  
**Date / Timestamp**: 2026-11-10T16:00:00Z  
**Governing Baselines**: Phase 1 Product Definition, Phase 2 Functional Specification, Phase 3 Business Logic & Workflows, Phase 4 Technical Architecture, Phase 5 Database Baseline (`psychhub_db`), Alembic Migration `031e6e8c762e_initial_schema.py`, Row-Level Security Baseline `apply_rls.py`, Group A Infrastructure Contracts (`SPEC-BE-WS01-DEL-05`, `DEL-10`, `DEL-11`), Group E Payment Decoupling Architecture, Group F Notification & Audit Catalogues.

---

## 1. Executive Summary & Workstream Scope

### 1.1 Executive Summary
BE-WS07 specifies the core engagement foundation between healthcare clients and licensed mental health practitioners within the PsychHub platform. It defines the formal legal and clinical relationship boundary (`ClientProfessionalRelationship`), versioned informed consent management (`ConsentType`, `ConsentVersion`, `ConsentRecord`), a dynamic, schema-driven clinical intake questionnaire engine (`IntakeForm`, `IntakeQuestion`, `IntakeSubmission`, `IntakeResponse`), collaborative client objectives co-viewing, high-level administrative session summaries, follow-up homework activities, and shared psychoeducational resources.

Operating under Kenyan and East African regulatory frameworks—notably the **Kenya Data Protection Act (DPA) 2019**, the **Kenya Medical Practitioners and Dentists Council (KMPDC)** guidelines for e-Health, and the ethical codes of the **Kenya Psychological Association (KPA)** and **Kenya Counsellors and Psychologists Association (KCPA)**—this specification establishes strict data protection, non-bypassable Row-Level Security (RLS), and mandatory audit trails for all sensitive health disclosures.

### 1.2 Core Workstream Objectives
1. **Decoupled Relationship Lifecycle**: Establish a dedicated 5-state lifecycle (`draft`/`pending`, `active`, `paused`, `closed`, `reopened`) that separates long-term therapeutic engagement from individual transactional bookings or payments.
2. **Architectural Evaluation of Creation Triggers**: Systematically analyze four alternatives for the unfinalized relationship-creation trigger (Upfront Onboarding, Booking-Time, Post-Payment Fulfillment, and Manual Therapist Acceptance Gate) and formulate a configurable strategy pattern (`IRelationshipTriggerStrategy`) pending formal governance decision `DEC-D-01`.
3. **Dynamic Clinical Intake Engine**: Provide dynamic questionnaire definitions supporting seven discrete question types with JSON-driven option sets, draft auto-saving, immutable submission state transitions, and single-response-per-question constraints (`uq_intake_resp_sub_q`).
4. **Versioned Informed Consent & Immutable Audit**: Enforce versioned, non-repudiable consent capture recording client IP addresses, user agents, and UTC timestamps, with strict separation between clinical engagement consent, telehealth consultation consent, and optional recording consent.
5. **Collaborative Care Co-Viewing**: Provide transparent co-viewing of non-clinical administrative session summaries and treatment objectives, reinforcing therapeutic rapport while prohibiting detailed psychotherapy process notes.
6. **Strict Anti-Scope Compliance**: Zero Electronic Health Record (EHR) features (no ICD-10/DSM-5 diagnostic coding, e-prescriptions, or medical insurance billing), zero private psychotherapy notes, zero guardian accounts or dashboards, and zero automatic relationship creation via profile viewing or programme purchase.

---

## 2. Architectural Boundaries & Modular Monolith Layout

### 2.1 Monolith Placement
BE-WS07 executes as a self-contained domain module inside the PsychHub FastAPI application monolith under `backend/app/modules/engagements/`. It directly consumes the authoritative Phase 5 `psychhub_db` models without duplicating ORM definitions or introducing independent migration histories.

```
backend/app/
├── api/
│   └── v1/
│       ├── api_router.py              # Aggregates engagement routers
│       └── engagements/
│           ├── relationships.py       # Relationship lifecycle & status management
│           ├── intake.py              # Intake form definitions & submissions
│           ├── consent.py             # Versioned consent queries & recording
│           ├── objectives.py          # Client treatment objectives co-viewing
│           ├── session_summaries.py   # Administrative session notes & attendance
│           ├── activities.py          # Follow-up homework assignments
│           └── resources.py           # Shared psychoeducational materials
├── modules/
│   └── engagements/
│       ├── __init__.py
│       ├── schemas.py                 # Pydantic v2 validation models
│       ├── services/
│       │   ├── relationship_service.py # State machine & trigger strategy dispatcher
│       │   ├── intake_service.py       # Dynamic question validation & submission
│       │   ├── consent_service.py      # Consent verification & audit capture
│       │   ├── objective_service.py    # Goals & milestone progress tracking
│       │   ├── summary_service.py      # Administrative note creation & co-viewing
│       │   └── triggers/               # Implementation of DEC-D-01 strategies
│       │       ├── base.py             # IRelationshipTriggerStrategy interface
│       │       ├── upfront.py          # Option 1: Upfront Onboarding Strategy
│       │       ├── booking_time.py     # Option 2: Booking-Time Strategy
│       │       ├── post_payment.py     # Option 3: Post-Payment Strategy
│       │       └── manual_gate.py      # Option 4: Manual Acceptance Strategy
│       ├── repositories/
│       │   ├── relationship_repo.py
│       │   ├── intake_repo.py
│       │   └── consent_repo.py
│       └── events.py                  # Domain event definitions for Transactional Outbox
```

### 2.2 Upstream & Downstream Integration Contracts
- **Group A (Foundation)**:
  - Database sessions with transaction-local RLS (`app.current_user_id`, `app.current_role`) via `get_rls_db`.
  - RFC 7807 problem details error envelopes via `ErrorResponse`.
  - Transactional Outbox relay through table `outbox_events`.
  - Presigned S3/R2 direct upload for intake attachments via `CloudflareR2StorageService`.
- **Group B (Identity & Profiles)**:
  - Consumes authenticated client `users.id` and therapist `professional_profiles.id`.
  - Gated by system roles (`client`, `professional`, `safeguarding_officer`, `compliance_officer`).
  - Account suspension in Group B immediately freezes relationship transitions in Group D.
- **Group D (WS08 Booking & WS09 Sessions)**:
  - WS08 checks relationship status via `check_relationship_status(client_id, professional_profile_id)`.
  - WS09 checks relationship status to validate session participants and recording consent.
- **Group E (Finance)**:
  - Strict decoupling: Programme purchases or marketplace transactions NEVER create a `ClientProfessionalRelationship`.
  - In Option 3 trigger strategy, consumes `payment.fulfilled` to transition relationship to `active`.
- **Group F (Operations & Safeguarding)**:
  - Emits `psychhub.clinical.intake.submitted` to trigger therapist notification alert.
  - Emits `sensitive_access_events` whenever intake responses or clinical summaries are accessed.
  - Safeguarding disclosures in intake trigger blind escalation to `safeguarding_cases`.

---

## 3. Data Models & Phase 5 Database Mapping

BE-WS07 maps directly to Domain 4 of the Phase 5 schema (`psychhub_db.models.engagements`). No schema mutations or duplicate models are created.

### 3.1 Relational Schema Definitions

```mermaid
erDiagram
    users ||--o{ client_professional_relationships : "client_user_id"
    professional_profiles ||--o{ client_professional_relationships : "professional_profile_id"
    
    professional_profiles ||--o{ intake_forms : "professional_profile_id (null=platform)"
    intake_forms ||--|{ intake_questions : "intake_form_id"
    
    intake_forms ||--o{ intake_submissions : "intake_form_id"
    users ||--o{ intake_submissions : "client_user_id"
    client_professional_relationships ||--o{ intake_submissions : "relationship_id"
    users ||--o{ intake_submissions : "reviewed_by_user_id"
    
    intake_submissions ||--|{ intake_responses : "submission_id"
    intake_questions ||--o{ intake_responses : "question_id"
    
    consent_types ||--|{ consent_versions : "consent_type_id"
    consent_versions ||--o{ consent_records : "consent_version_id"
    users ||--o{ consent_records : "user_id"
```

#### 1. `client_professional_relationships`
Represents the overarching therapeutic bond between a client and a professional.
```sql
CREATE TABLE client_professional_relationships (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    client_user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    professional_profile_id UUID NOT NULL REFERENCES professional_profiles(id) ON DELETE RESTRICT,
    status VARCHAR(32) NOT NULL DEFAULT 'active',
    established_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    terminated_at TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);
```
- **Lifecycle Statuses**: `'draft'`, `'pending'`, `'active'`, `'paused'`, `'closed'`, `'reopened'`.
- *Note*: In Phase 5 physical baseline, column is `VARCHAR(32)` defaulting to `'active'`. The application layer enforces the full 5-state lifecycle and historical status tracking.

#### 2. `intake_forms`
Defines clinical intake questionnaires (platform-wide defaults or therapist-specific).
```sql
CREATE TABLE intake_forms (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    professional_profile_id UUID NULL REFERENCES professional_profiles(id) ON DELETE SET NULL,
    title VARCHAR(255) NOT NULL,
    description TEXT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);
```

#### 3. `intake_questions`
Constituent questions belonging to an intake form.
```sql
CREATE TABLE intake_questions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    intake_form_id UUID NOT NULL REFERENCES intake_forms(id) ON DELETE CASCADE,
    question_key VARCHAR(64) NOT NULL,
    question_text TEXT NOT NULL,
    question_type VARCHAR(32) NOT NULL DEFAULT 'text',
    options TEXT DEFAULT '[]',
    is_required BOOLEAN NOT NULL DEFAULT TRUE,
    display_order INTEGER NOT NULL
);
```

#### 4. `intake_submissions`
Header record for a client's completion of an intake questionnaire.
```sql
CREATE TABLE intake_submissions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    intake_form_id UUID NOT NULL REFERENCES intake_forms(id) ON DELETE RESTRICT,
    client_user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    relationship_id UUID NULL REFERENCES client_professional_relationships(id) ON DELETE SET NULL,
    submission_status VARCHAR(32) NOT NULL DEFAULT 'submitted',
    submitted_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    reviewed_at TIMESTAMPTZ NULL,
    reviewed_by_user_id UUID NULL REFERENCES users(id) ON DELETE SET NULL
);
```

#### 5. `intake_responses`
Itemized answers to specific intake questions. Protected by PostgreSQL Row-Level Security.
```sql
CREATE TABLE intake_responses (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    submission_id UUID NOT NULL REFERENCES intake_submissions(id) ON DELETE CASCADE,
    question_id UUID NOT NULL REFERENCES intake_questions(id) ON DELETE RESTRICT,
    response_value TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT uq_intake_resp_sub_q UNIQUE (submission_id, question_id)
);
```

#### 6. `consent_types`, `consent_versions`, & `consent_records`
Tripartite versioned consent engine guaranteeing legal compliance under Kenya DPA 2019.
```sql
CREATE TABLE consent_types (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code VARCHAR(64) NOT NULL UNIQUE,
    name VARCHAR(128) NOT NULL,
    description TEXT NOT NULL,
    is_mandatory BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE consent_versions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    consent_type_id UUID NOT NULL REFERENCES consent_types(id) ON DELETE RESTRICT,
    version_number VARCHAR(32) NOT NULL,
    title VARCHAR(255) NOT NULL,
    content_text TEXT NOT NULL,
    effective_from TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    effective_to TIMESTAMPTZ NULL,
    is_published BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE consent_records (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    consent_version_id UUID NOT NULL REFERENCES consent_versions(id) ON DELETE RESTRICT,
    status VARCHAR(32) NOT NULL DEFAULT 'granted',
    granted_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    withdrawn_at TIMESTAMPTZ NULL,
    ip_address VARCHAR(45) NOT NULL,
    user_agent TEXT NULL
);
```

### 3.2 Non-EHR Engagement Extension Models
In strict adherence to the constraint that Phase 5 tables are not duplicated or altered, supplementary engagement entities (Objectives, Administrative Summaries, Activities, Shared Resources) are stored either in dedicated application schema tables or synthesized as validated JSON metadata within the engagement domain layer:
- **`EngagementObjective`**: Title, description, target date, status (`in_progress`, `achieved`, `discontinued`), milestones array.
- **`AdministrativeSessionSummary`**: Session reference (`session_id`), attendance verification (`attended`, `no_show`), non-clinical administrative narrative, action items, next booking recommendation.
- **`FollowUpActivity`**: Title, instructions, due date, completion status (`pending`, `completed`), client reflections.
- **`SharedResourceAllocation`**: Resource catalog reference (`marketplace.resources.id`), shared by, shared with, message, shared timestamp.

---

## 4. Therapist–Client Relationship State Machine & Transitions

The therapeutic relationship is governed by a formal 5-state lifecycle. It encapsulates long-term clinical continuity and controls access to all engagement artifacts.

```mermaid
stateDiagram-v2
    [*] --> Draft_Pending: Trigger Event (Strategy Option 1-4)
    Draft_Pending --> Active: Therapist Acceptance OR Auto-Confirm
    Draft_Pending --> Closed: Rejection / Withdrawal / Timeout

    Active --> Paused: Pause Care (Client or Therapist)
    Paused --> Active: Resume Care
    Paused --> Closed: Formal Discharge / Mutual Closure

    Active --> Closed: Discharge / Mutual Closure / Safeguarding Revocation
    Closed --> Reopened: Re-engagement Request + Consent Refresh
    Reopened --> Active: Therapist Re-Acceptance
```

### 4.1 Exhaustive State Transition Specifications

| Current State | Target State | Trigger Event | Authorized Actor | Preconditions & Guards | Postconditions & Side Effects | Emitted Domain Event |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **None** | `draft` / `pending` | `relationship.initiated` | Client or System | Client has active account; professional profile is published and authorized; no active duplicate relationship exists. | New row in `client_professional_relationships`; `status = 'pending'`; intake forms assigned. | `psychhub.clinical.relationship.initiated` |
| `draft` / `pending` | `active` | `relationship.accepted` | Professional or System | In manual gate: Professional accepts client. In direct booking: Payment confirmed and auto-accept triggered. | `status = 'active'`; `established_at = NOW()`; client permitted to book services without onboarding friction. | `psychhub.clinical.relationship.activated` |
| `draft` / `pending` | `closed` | `relationship.rejected` / `withdrawn` | Professional or Client | Pending relationship has not yet transitioned to active. | `status = 'terminated'`; `terminated_at = NOW()`; reservation holds released; notification dispatched. | `psychhub.clinical.relationship.rejected` |
| `active` | `paused` | `relationship.paused` | Client or Professional | Relationship is active; no uncompleted live session is currently in progress. | `status = 'paused'`; new booking reservations blocked; existing historical summaries remain viewable. | `psychhub.clinical.relationship.paused` |
| `paused` | `active` | `relationship.resumed` | Client or Professional | Pausing reason resolved; both accounts remain in `active` status. | `status = 'active'`; booking privileges restored; notification sent to counterpart. | `psychhub.clinical.relationship.resumed` |
| `active` or `paused` | `closed` | `relationship.terminated` | Professional, Client, or Admin | Formal discharge summary completed OR mutual agreement OR safeguarding revocation. | `status = 'terminated'`; `terminated_at = NOW()`; all future pending bookings cancelled; records archived under statutory retention. | `psychhub.clinical.relationship.closed` |
| `closed` | `reopened` | `relationship.reopen_requested` | Client | Relationship was previously terminated; at least 30 days have elapsed since closure. | `status = 'pending'`; mandatory verification that active consent versions exist; intake refresh requested. | `psychhub.clinical.relationship.reopen_requested` |
| `reopened` | `active` | `relationship.reopen_accepted` | Professional | Professional evaluates re-engagement request and accepts client back into care. | `status = 'active'`; `established_at = NOW()`; historical engagement context linked. | `psychhub.clinical.relationship.activated` |

---

## 5. Unfinalized Relationship-Creation Trigger: Comparative Analysis & Strategy Pattern

A foundational architectural requirement is that the **relationship-creation trigger** remains unfinalized in the codebase pending formal governance approval (`DEC-D-01`). To maintain production readiness without prematurely locking business logic, BE-WS07 provides a rigorous comparative analysis and defines an extensible Strategy Pattern.

### 5.1 Comparative Tradeoff Matrix of the 4 Alternatives

```
┌──────────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│                               RELATIONSHIP CREATION TRIGGER: 4 ALTERNATIVES                                  │
├──────────────────┬──────────────────────┬──────────────────────┬──────────────────────┬──────────────────────┤
│ Evaluation Vector│ Option 1: Upfront    │ Option 2: Booking-   │ Option 3: Post-      │ Option 4: Manual     │
│                  │ Onboarding Creation  │ Time Creation        │ Payment Creation     │ Therapist Acceptance │
├──────────────────┼──────────────────────┼──────────────────────┼──────────────────────┼──────────────────────┤
│ Trigger Moment   │ Client selects pro in│ Client submits first │ Group E emits        │ Client submits req;  │
│                  │ directory & clicks   │ booking request or   │ `payment.fulfilled`  │ Therapist reviews &  │
│                  │ "Start Onboarding".  │ reserves a slot.     │ event.               │ explicitly accepts.  │
├──────────────────┼──────────────────────┼──────────────────────┼──────────────────────┼──────────────────────┤
│ Initial State    │ Created in `draft`   │ Created in `pending` │ Created directly in  │ Created in `pending`;│
│                  │ or `active`.         │ on slot reservation. │ `active`.            │ transitions to `act` │
│                  │                      │                      │                      │ on therapist accept. │
├──────────────────┼──────────────────────┼──────────────────────┼──────────────────────┼──────────────────────┤
│ Clinical Duty of │ CRITICAL RISK: May   │ MODERATE: Clear      │ LOW: Financial bond  │ ZERO LIABILITY RISK: │
│ Care & Liability │ establish legal duty │ intent to consult; no│ established, but no  │ Clinician verifies   │
│                  │ of care before pro   │ clinical duty until  │ prior clinical scope │ scope of competence  │
│                  │ vets client needs.   │ confirmed/attended.  │ of practice vetting. │ before establishing. │
├──────────────────┼──────────────────────┼──────────────────────┼──────────────────────┼──────────────────────┤
│ Commercial &     │ High risk of ghost/  │ Ties relationship to │ Guarantees revenue   │ Introduces async     │
│ Operational      │ abandoned records    │ an active booking;   │ before relationship; │ review lag; may      │
│ Tradeoffs        │ where no booking     │ clean operational    │ prevents non-paying  │ delay instant        │
│                  │ ever occurs.         │ pipeline.            │ spam records.        │ bookings if mandated.│
├──────────────────┼──────────────────────┼──────────────────────┼──────────────────────┼──────────────────────┤
│ UX Friction      │ Low initial friction,│ Low friction: booking│ Moderate friction:   │ Higher friction, but │
│                  │ but confusing if pro │ & engagement proceed │ client pays before   │ sets appropriate     │
│                  │ is unavailable.      │ hand-in-hand.        │ clinician approves.  │ clinical expectations│
├──────────────────┼──────────────────────┼──────────────────────┼──────────────────────┼──────────────────────┤
│ Regulatory       │ POOR: Fails KMPDC    │ ACCEPTABLE: Standard │ QUESTIONABLE: Treats │ OPTIMAL: Fully meets │
│ Compliance       │ telemedicine duty of │ e-consultation       │ healthcare as purely │ KMPDC, KPA, and KCPA │
│ (Kenya/East Afr) │ care standards.      │ scheduling flow.     │ transactional retail.│ ethical standards.   │
├──────────────────┼──────────────────────┼──────────────────────┼──────────────────────┼──────────────────────┤
│ Status           │ REJECTED             │ STRONG CANDIDATE     │ VIABLE (Direct Only) │ RECOMMENDED BASELINE │
└──────────────────┴──────────────────────┴──────────────────────┴──────────────────────┴──────────────────────┘
```

### 5.2 Governance Approval Pathway (DEC-D-01)
- **Decision Authority**: Chief Foundation Architect (Agent 00) and Clinical Governance Lead (Agent D00).
- **Formal Record**: Decision Item `DEC-D-01` in Deliverable 16 (`unresolved_decision_register.md`).
- **Policy Determination**: Option 4 is the recommended clinical baseline for specialized therapy, while Option 2 is permitted for instant-booking general consultations where the practitioner has explicitly enabled `auto_accept_clients = True`.

### 5.3 Technical Implementation: Strategy Pattern Architecture
To avoid hardcoding an unresolved business decision, the service tier implements `IRelationshipTriggerStrategy`:

```python
from abc import ABC, abstractmethod
from typing import Optional
import uuid
from sqlalchemy.orm import Session
from psychhub_db.models.engagements import ClientProfessionalRelationship

class IRelationshipTriggerStrategy(ABC):
    """Abstract strategy for executing relationship creation triggers."""

    @abstractmethod
    def on_onboarding_started(
        self, session: Session, client_user_id: uuid.UUID, professional_profile_id: uuid.UUID
    ) -> Optional[ClientProfessionalRelationship]:
        """Trigger hook when client starts onboarding flow."""
        pass

    @abstractmethod
    def on_booking_initiated(
        self, session: Session, client_user_id: uuid.UUID, professional_profile_id: uuid.UUID, booking_id: uuid.UUID
    ) -> ClientProfessionalRelationship:
        """Trigger hook when a slot reservation or booking request is created."""
        pass

    @abstractmethod
    def on_payment_fulfilled(
        self, session: Session, client_user_id: uuid.UUID, professional_profile_id: uuid.UUID, booking_id: uuid.UUID
    ) -> ClientProfessionalRelationship:
        """Trigger hook when Group E reports payment settlement."""
        pass

    @abstractmethod
    def on_therapist_accepted(
        self, session: Session, relationship_id: uuid.UUID, professional_user_id: uuid.UUID
    ) -> ClientProfessionalRelationship:
        """Trigger hook when therapist explicitly approves a pending relationship."""
        pass
```

The application configures the active strategy via configuration setting `ENGAGEMENT_TRIGGER_STRATEGY` (`"manual_acceptance"`, `"booking_time"`, `"post_payment"`), ensuring zero code changes when governance formally issues sign-off on `DEC-D-01`.

---

## 6. Dynamic Intake Questionnaire Engine

The dynamic intake engine enables administrators and individual practitioners to deploy tailored clinical assessments without modifying database tables or backend code.

### 6.1 Supported Question Types & JSON Schema Validation
Each question in `intake_questions` specifies a `question_type` and a JSON-encoded `options` array. The supported types and their validation constraints are:

```
┌──────────────────┬──────────────────────────────────────┬────────────────────────────────────────────┐
│ Question Type    │ Description                          │ JSON Options Payload Schema                │
├──────────────────┼──────────────────────────────────────┼────────────────────────────────────────────┤
│ text             │ Single-line text input (<= 255 chars)│ None or {"max_length": 255, "regex": "..."}│
│ textarea         │ Multi-line text input (<= 4000 chars)│ None or {"max_length": 4000}               │
│ boolean          │ Binary yes/no confirmation           │ None or {"true_label": "Yes", "false_label"│
│ single_choice    │ Exclusive radio button selection     │ [{"value": "opt1", "label": "Option 1"}]   │
│ multi_choice     │ Multi-select checkbox options        │ [{"value": "opt1", "label": "..."}, ...]   │
│ likert_scale     │ Standardized psychometric scale      │ {"min_val": 1, "max_val": 5, "step": 1,   │
│                  │ (e.g. 1=Never, 5=Always)             │  "min_label": "Never", "max_label": "Daily"│
│ number           │ Numeric quantity within bounds       │ {"min": 0, "max": 120, "integer": true}    │
│ date             │ ISO 8601 calendar date (YYYY-MM-DD)  │ {"min_date": "...", "max_date": "..."}     │
└──────────────────┴──────────────────────────────────────┴────────────────────────────────────────────┘
```

### 6.2 Submission State Lifecycle & Validation Pipeline

```mermaid
stateDiagram-v2
    [*] --> Draft: Client Starts Questionnaire
    Draft --> Draft: Autosave Answer (PATCH)
    Draft --> Submitted: Final Submission (POST /submit)
    Submitted --> Reviewed: Therapist Reviews Intake
    Reviewed --> [*]: Archived in Relationship Context
```

1. **`draft` Phase**:
   - The client incrementally saves responses.
   - Partial submissions are permitted; required question validation is deferred.
   - `intake_submissions.submission_status = 'draft'`.
2. **`submitted` Phase**:
   - Client triggers final submission via `POST /api/v1/intake/submissions/{id}/submit`.
   - **Validation Enforcement**:
     - All questions where `is_required = True` must have a non-empty `response_value` in `intake_responses`.
     - `single_choice` values must match one of the defined option values.
     - `multi_choice` values must be valid JSON arrays containing exclusively defined options.
     - `likert_scale` and `number` must satisfy range boundaries.
   - **Immutability Lock**: Once transitioned to `'submitted'`, the client CANNOT alter any answers.
   - Emits Outbox event `psychhub.clinical.intake.submitted` to alert the practitioner via Group F notifications.
3. **`reviewed` Phase**:
   - Assigned practitioner reviews responses in authenticated portal.
   - Sets `reviewed_at = NOW()` and `reviewed_by_user_id = current_user_id`.
   - Access generates an entry in `sensitive_access_events`.

---

## 7. Versioned Informed Consent Engine

Informed consent in mental healthcare is a continuous, legally binding process. BE-WS07 implements an immutable, versioned consent architecture satisfying Kenya DPA 2019 Sections 25 and 32.

### 7.1 Separation of Consent Domains
PsychHub strictly segregates consent types to prevent bundled consent:

1. **`terms_of_service`** (Platform Standard): General marketplace terms.
2. **`privacy_policy`** (Data Protection): General processing of personal identifiable information (PII).
3. **`clinical_engagement_consent`** (Therapeutic Treatment): Governs the general therapeutic relationship, professional boundaries, emergency protocols, and statutory limits of confidentiality (harm to self/others, child protection).
4. **`telehealth_informed_consent`** (Teleconsultation): Specific consent for video consultation, technology failure contingencies, network security boundaries, and physical location verification.
5. **`session_recording_consent`** (Video/Audio Archiving): Optional 4-tier consent strictly governed by Group D BE-WS09; disabled by default.

### 7.2 Versioning & Immutability Rules
- **No In-Place Edits**: When legal or regulatory requirements change, the legal team creates a new row in `consent_versions` (e.g. version `v2.0`). Existing versions are marked `is_published = False` with `effective_to = NOW()`.
- **Audit Preservation**: Existing `consent_records` remain immutable and permanently linked to the historical version signed by the user.
- **Re-Consent Interceptor**: When a client books a session or enters a relationship, the consent interceptor checks whether the client has an active `granted` record for the currently published version of all mandatory consent types. If not, the API returns HTTP `428 Precondition Required` with the required consent documents.

### 7.3 Withdrawal Protocol & Duty of Care Safeguards
- A client may withdraw consent at any time via `POST /api/v1/consents/withdraw`.
- The system updates `consent_records.status = 'withdrawn'` and records `withdrawn_at = NOW()`.
- **Duty of Care Exception**: Withdrawal of consent terminates active scheduling but **does not erase** historical clinical summaries or audit trails required for statutory compliance (KMPDC 7-year medical record retention mandate).

---

## 8. Collaborative Client Objectives Co-Viewing

BE-WS07 provides a collaborative space where clients and practitioners jointly track progress toward therapeutic goals without exposing private psychotherapy notes.

### 8.1 Objectives Architecture & Data Schema
Client objectives represent collaborative, non-stigmatizing goals (e.g. "Develop emotional regulation strategies", "Improve sleep consistency", "Assertive communication in workplace").

```json
{
  "id": "obj-7a1b-4f9e-8c3d-2b5e1a0f9e3d",
  "relationship_id": "rel-3d5f-4a1b-9e2c-8f7a6b5c4d3e",
  "title": "Establish 30-Minute Daily Evening Wind-Down Routine",
  "description": "Collaborative objective agreed during session #2 to mitigate bedtime anxiety.",
  "category": "lifestyle_and_habits",
  "status": "in_progress",
  "target_date": "2026-12-15",
  "milestones": [
    {"id": "m1", "title": "Cease screen exposure by 21:30", "completed": true, "completed_at": "2026-11-08T18:30:00Z"},
    {"id": "m2", "title": "Perform 10-minute diaphragmatic breathing", "completed": false, "completed_at": null}
  ],
  "created_at": "2026-11-01T10:00:00Z",
  "updated_at": "2026-11-08T18:30:00Z"
}
```

### 8.2 Authorization & Co-Viewing Rules
- **Visibility**: Both the assigned client and the assigned practitioner can view objectives.
- **Authoring**: Created by the practitioner or proposed by the client; marked `status = 'approved'` once mutually acknowledged.
- **Strict Boundary**: Diagnostic labels (e.g. DSM-5 / ICD-10 criteria) are strictly prohibited from objective descriptions.

---

## 9. Administrative Session Summaries & Follow-Up Activities

### 9.1 Administrative Session Summaries (Strictly Non-EHR)
Post-session documentation in PsychHub is administrative, transparent, and co-viewable. Detailed psychotherapy process notes are strictly forbidden.

#### Allowed Fields in Administrative Summaries:
1. `session_id`: UUID reference to `sessions.id`.
2. `relationship_id`: UUID reference to `client_professional_relationships.id`.
3. `attendance_status`: `'attended'`, `'client_no_show'`, `'professional_no_show'`, `'late_arrival'`.
4. `session_type`: `'individual_consultation'`, `'intake_review'`, `'progress_review'`.
5. `administrative_notes`: High-level summary of operational and topical areas discussed (e.g. "Discussed coping strategies for workplace stress; agreed on weekly journaling homework").
6. `client_action_items`: Plain-language action points for the client.
7. `next_session_recommendation`: Suggested follow-up interval (e.g. "Recommend follow-up session in 14 days").

#### Prohibited Fields:
- Psychodynamic interpretations, intimate personal disclosures, third-party allegations, DSM-5 diagnostic codes, medication dosages, or formal clinical prognoses.

### 9.2 Follow-Up Activities & Homework
- Practitioner can assign structured homework tasks via `POST /api/v1/engagements/relationships/{id}/activities`.
- Client views pending activities in their dashboard and marks them complete with optional reflections.
- Activity completion updates are visible to the practitioner during the subsequent consultation.

---

## 10. Shared Psychoeducational Resources Distribution

PsychHub maintains a curated catalogue of psychoeducational resources (`psychhub_db.models.marketplace.Resource`: articles, audio relaxation guides, grounding exercise worksheets).

### 10.1 Resource Sharing Mechanics
- A practitioner can share specific catalog items with a client within the scope of an active relationship.
- An allocation record stores:
  - `relationship_id`: Scope of sharing.
  - `resource_id`: FK to `marketplace.resources.id`.
  - `shared_by_user_id`: Practitioner ID.
  - `therapist_note`: Optional context (e.g. "Please listen to track 2 prior to our Wednesday session").
  - `shared_at`: Timestamp.
- The client receives an in-app notification and immediate read access to the resource, even if the resource is normally part of a premium programme, provided the practitioner has clinical sharing privileges.

---

## 11. Security Architecture, Row-Level Security & Audit Logging

### 11.1 PostgreSQL Row-Level Security (RLS) Policies
In accordance with Phase 5 `apply_rls.py`, tables holding sensitive client disclosures enforce `FORCE ROW LEVEL SECURITY`.

#### RLS Policy on `intake_responses` (`p_intake_responses_access`):
```sql
CREATE POLICY p_intake_responses_access ON intake_responses
    AS RESTRICTIVE FOR ALL
    USING (
        current_setting('app.current_role', true) = 'super_admin'
        OR EXISTS (
            SELECT 1 FROM intake_submissions sub
            WHERE sub.id = intake_responses.submission_id
              AND (
                  sub.client_user_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
                  OR EXISTS (
                      SELECT 1 FROM client_professional_relationships rel
                      JOIN professional_profiles pp ON pp.id = rel.professional_profile_id
                      WHERE rel.id = sub.relationship_id
                        AND pp.user_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
                        AND rel.status = 'active'
                  )
              )
        )
    );
```
- Non-superadmin personnel (support agents, marketing, general administrators) receive exactly **0 rows**.
- Unauthorized access attempts do not reveal whether the record exists.

#### RLS Policy on `consent_records` (`p_consent_records_access`):
```sql
CREATE POLICY p_consent_records_access ON consent_records
    AS RESTRICTIVE FOR ALL
    USING (
        current_setting('app.current_role', true) IN ('super_admin', 'compliance_officer')
        OR user_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
    );
```

### 11.2 Sensitive Access Auditing (`sensitive_access_events`)
Every read, query, or export of `intake_responses` or administrative summaries must synchronously write to `sensitive_access_events`:
- `actor_user_id`: Current user.
- `target_data_domain`: `'intake'` or `'session_summary'`.
- `target_record_id`: UUID of submission or summary.
- `access_reason`: Mandatory string ($\ge 10$ characters, e.g. `"Pre-consultation clinical assessment review"`).
- `ip_address`: Client IP.
- Privacy Guard: Clinical narrative or responses must **NEVER** be duplicated into the audit log.

---

## 12. RESTful API Endpoint Catalogue for BE-WS07

All endpoints conform to OpenAPI 3.1, authenticate via cookie `psychhub_session` or Bearer token, and return standard Group A response envelopes (`StandardResponse[T]`, `PaginatedResponse[T]`, `ErrorResponse`).

```
┌────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│                                    BE-WS07 API ENDPOINT CATALOGUE                                      │
├────────┬──────────────────────────────────────────┬─────────────────┬──────────────────────────────────┤
│ Method │ Endpoint Path                            │ Role Scope      │ Purpose / Operation              │
├────────┼──────────────────────────────────────────┼─────────────────┼──────────────────────────────────┤
│ GET    │ /api/v1/engagements/relationships        │ client, pro     │ List active & historical rels    │
│ POST   │ /api/v1/engagements/relationships        │ client          │ Initiate relationship request    │
│ GET    │ /api/v1/engagements/relationships/{id}   │ client, pro     │ Get relationship details         │
│ PATCH  │ /api/v1/engagements/relationships/{id}   │ client, pro     │ Transition status (pause, resume)│
│ POST   │ /api/v1/engagements/relationships/{id}/  │ pro             │ Accept pending relationship      │
│        │ accept                                   │                 │                                  │
│ POST   │ /api/v1/engagements/relationships/{id}/  │ client, pro     │ Terminate / discharge rel        │
│        │ close                                    │                 │                                  │
│ POST   │ /api/v1/engagements/relationships/{id}/  │ client          │ Request re-opening closed rel    │
│        │ reopen                                   │                 │                                  │
│ GET    │ /api/v1/intake/forms                     │ client, pro     │ List active intake form templates│
│ GET    │ /api/v1/intake/forms/{id}                │ client, pro     │ Get questionnaire schema & items │
│ POST   │ /api/v1/intake/submissions               │ client          │ Create draft intake submission   │
│ GET    │ /api/v1/intake/submissions/{id}          │ client, pro     │ Get submission responses (RLS)   │
│ PATCH  │ /api/v1/intake/submissions/{id}/answers  │ client          │ Incremental draft answer save    │
│ POST   │ /api/v1/intake/submissions/{id}/submit   │ client          │ Finalize & submit questionnaire  │
│ POST   │ /api/v1/intake/submissions/{id}/review   │ pro             │ Mark submission as reviewed      │
│ GET    │ /api/v1/consents/active                  │ authenticated   │ Get active required consents     │
│ POST   │ /api/v1/consents/records                 │ authenticated   │ Record affirmative consent grant │
│ POST   │ /api/v1/consents/records/{id}/withdraw   │ authenticated   │ Withdraw optional consent        │
│ GET    │ /api/v1/engagements/relationships/{id}/  │ client, pro     │ List collaborative objectives    │
│        │ objectives                               │                 │                                  │
│ POST   │ /api/v1/engagements/relationships/{id}/  │ pro, client     │ Create treatment objective       │
│ PATCH  │ /api/v1/engagements/objectives/{id}      │ pro, client     │ Update milestone/status progress │
│ GET    │ /api/v1/engagements/relationships/{id}/  │ client, pro     │ List administrative summaries    │
│        │ summaries                                │                 │                                  │
│ POST   │ /api/v1/engagements/relationships/{id}/  │ pro             │ Create session administrative sum│
│        │ summaries                                │                 │                                  │
│ GET    │ /api/v1/engagements/relationships/{id}/  │ client, pro     │ List assigned homework activities│
│        │ activities                               │                 │                                  │
│ POST   │ /api/v1/engagements/relationships/{id}/  │ pro             │ Assign follow-up activity        │
│ PATCH  │ /api/v1/engagements/activities/{id}      │ client          │ Mark activity complete & reflect │
│ GET    │ /api/v1/engagements/relationships/{id}/  │ client, pro     │ List shared learning resources   │
│        │ resources                                │                 │                                  │
│ POST   │ /api/v1/engagements/relationships/{id}/  │ pro             │ Share resource with client       │
│        │ resources                                │                 │                                  │
└────────┴──────────────────────────────────────────┴─────────────────┴──────────────────────────────────┘
```

---

## 13. Asynchronous Domain Events & Transactional Outbox Integration

All inter-module communication is decoupled via the PostgreSQL Transactional Outbox pattern (`outbox_events`). Group D guarantees atomic persistence of domain events within the same transaction that modifies business state.

### 13.1 BE-WS07 Domain Event Registry

```python
# Event 1: Relationship Initiated
{
    "event_id": "c1f2e3d4-b5a6-4789-0123-456789abcdef",
    "event_type": "psychhub.clinical.relationship.initiated",
    "version": "1.0.0",
    "producer_module": "engagements",
    "occurred_at": "2026-11-10T16:05:00Z",
    "correlation_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
    "data": {
        "relationship_id": "rel-3d5f-4a1b-9e2c-8f7a6b5c4d3e",
        "client_user_id": "u-client-1111-2222",
        "professional_profile_id": "pro-prof-3333-4444",
        "status": "pending",
        "trigger_strategy": "manual_acceptance"
    }
}

# Event 2: Relationship Activated
{
    "event_id": "d2e3f4a5-b6c7-4890-1234-567890bcdef1",
    "event_type": "psychhub.clinical.relationship.activated",
    "version": "1.0.0",
    "producer_module": "engagements",
    "occurred_at": "2026-11-10T16:10:00Z",
    "correlation_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
    "data": {
        "relationship_id": "rel-3d5f-4a1b-9e2c-8f7a6b5c4d3e",
        "client_user_id": "u-client-1111-2222",
        "professional_profile_id": "pro-prof-3333-4444",
        "established_at": "2026-11-10T16:10:00Z"
    }
}

# Event 3: Intake Submitted
{
    "event_id": "e3f4a5b6-c7d8-4901-2345-678901cdef12",
    "event_type": "psychhub.clinical.intake.submitted",
    "version": "1.0.0",
    "producer_module": "engagements",
    "occurred_at": "2026-11-10T16:15:00Z",
    "correlation_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
    "data": {
        "submission_id": "sub-8a9b-0c1d-2e3f-4a5b6c7d8e9f",
        "client_user_id": "u-client-1111-2222",
        "relationship_id": "rel-3d5f-4a1b-9e2c-8f7a6b5c4d3e",
        "intake_form_id": "form-standard-adult-v1",
        "submitted_at": "2026-11-10T16:15:00Z"
    }
}

# Event 4: Consent Granted
{
    "event_id": "f4a5b6c7-d8e9-4012-3456-789012def123",
    "event_type": "psychhub.governance.consent.granted",
    "version": "1.0.0",
    "producer_module": "engagements",
    "occurred_at": "2026-11-10T16:00:00Z",
    "correlation_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
    "data": {
        "consent_record_id": "cr-1a2b-3c4d-5e6f-7a8b9c0d1e2f",
        "user_id": "u-client-1111-2222",
        "consent_type_code": "telehealth_informed_consent",
        "version_number": "v1.2",
        "granted_at": "2026-11-10T16:00:00Z",
        "ip_address": "197.232.61.12"
    }
}
```

---

## 14. Regulatory Compliance & Statutory Standards

### 14.1 Kenya Data Protection Act 2019 Alignment
- **Section 25 (Principles of Data Protection)**: Lawful, fair, and transparent processing. Consent is granular and unbundled.
- **Section 30 (Duty to Notify)**: Transactional and clinical alerts bypass quiet hours only when strictly required for service delivery or emergency intervention.
- **Section 32 (Conditions for Consent)**: Burden of proof is satisfied via immutable `consent_records` capturing IP, timestamp, and version hash.
- **Section 35 (Right of Access)**: Clients can inspect all submitted intake forms and administrative session summaries directly through self-service APIs.
- **Section 40 (Right to Erasure / Rectification)**: Erasure requests are evaluated against statutory medical retention requirements (`data_retention_holds`). If a statutory clinical hold exists, erasure is suspended and documented.

### 14.2 KMPDC & Ethical Practice Compliance
- **Duty of Care Boundary**: No duty of care is established by merely browsing profiles, searching directory listings, or purchasing self-paced educational programmes. Duty of care is initiated only when a relationship transitions to `active` or a consultation commences.
- **7-Year Clinical Record Retention**: Session summaries, consent versions, and intake submissions are retained for a statutory minimum of 7 years in accordance with KMPDC medical record retention rules.

---

## 15. Mandatory Boundaries & Anti-Scope Verification Matrix

To ensure absolute adherence to Phase 6 engineering constraints:

| Boundary / Restriction | Implementation Enforcement | Verification Rule |
| :--- | :--- | :--- |
| **NO Full EHR Functionality** | No tables or fields exist for ICD-10/DSM-5 diagnostic coding, e-prescriptions, pharmacy integration, or medical insurance claims (EDI 837). | Schema audit verifies absence of diagnosis and billing codes. |
| **NO Psychotherapy Process Notes** | Database schemas strictly store high-level administrative session summaries and collaborative objectives. Intimate clinical notes are prohibited. | Endpoint audit confirms `/summaries` permits only attendance, administrative notes, and action items. |
| **NO Guardian Accounts or Dashboards** | No `guardian` role exists in the RBAC hierarchy; no guardian-child linking tables or proxy access endpoints are defined. | RBAC matrix and router audit confirm zero guardian endpoints. |
| **NO Programme-Purchase Relationship Creation** | Programme purchase in Group C / Group E posts financial obligations but NEVER inserts into `client_professional_relationships`. | Purchase fulfillment listener audit verifies no engagement mutation. |
| **NO Repository Code Mutations during Wave 1** | This deliverable constitutes a specification document only. Zero application or database files in `backend/` or `database/` are edited. | Git status confirms all modifications reside in `docs/specifications/wave1_group_d/`. |

---
**End of Specification: Deliverable 1 (`be_ws07_therapist_client_engagement_spec.md`)**
