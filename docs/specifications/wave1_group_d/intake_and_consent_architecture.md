# BE-WS07: Intake & Consent Architecture Specification

**Document Reference**: `docs/specifications/wave1_group_d/intake_and_consent_architecture.md`  
**Deliverable**: Deliverable 5 (Intake & Consent Architecture)  
**Workstream**: BE-WS07 (Therapist–Client Relationships, Dynamic Intake & Versioned Consent)  
**Programme**: PsychHub Phase 6 Backend Engineering — Group D (Engagement, Availability, Scheduling & Live Telehealth)  
**Author**: Worker D-M1 (BE-WS07 Specification Engineer)  
**Reviewer**: Agent D00 (Group Lead / Domain Architect) & Agent D07 (Independent Domain QA)  
**Version**: 1.0.0 (Production-Grade Engineering Baseline)  
**Date / Timestamp**: 2026-11-10T16:30:00Z  
**Governing Baselines**: Phase 4 Technical Architecture, Phase 5 Database Baseline (`psychhub_db`), Alembic Migration `031e6e8c762e_initial_schema.py`, Row-Level Security Baseline `apply_rls.py`, Kenya Data Protection Act 2019, KMPDC Telemedicine Guidelines.

---

## 1. Executive Summary & Regulatory Foundations

This specification establishes the architectural blueprint for the two most sensitive, legally critical subsystems in the PsychHub mental health platform:
1. **The Dynamic Clinical Intake Questionnaire Engine**: A schema-driven assessment subsystem supporting dynamic question structures, draft auto-saving, immutable submission transitions, and field-level Row-Level Security.
2. **The Versioned Informed Consent Engine**: An immutable, non-repudiable consent subsystem capturing IP addresses, timestamps, and user agents across distinct legal, clinical, and telehealth consent domains.

### 1.1 Statutory & Regulatory Framework
Mental health consultations and data processing in Kenya and East Africa are strictly regulated:
- **Kenya Data Protection Act (DPA) 2019**:
  - *Section 25 (Data Protection Principles)*: Mandates transparency, purpose limitation, and data minimization.
  - *Section 29 & 30 (Processing of Sensitive Personal Data)*: Health data constitutes a special category requiring explicit, affirmative, unbundled consent.
  - *Section 32 (Conditions for Consent)*: Data controllers must bear the burden of proving that the data subject consented to the processing.
  - *Section 35 (Right of Access)*: Clients retain the right to inspect all intake submissions and consent records.
- **Kenya Medical Practitioners and Dentists Council (KMPDC)**:
  - Telemedicine rules mandate verified client identity, documented informed consent, duty of care boundaries, and a **minimum 7-year retention period** for medical records.
- **Ethical Guidelines (KPA & KCPA)**:
  - Confidentiality limits (immediate risk of self-harm, harm to others, child abuse) must be explicitly disclosed and consented to prior to therapeutic engagement.

---

## 2. Dynamic Intake Questionnaire Architecture

The dynamic intake engine enables administrators and licensed practitioners to author, deploy, and evaluate customized pre-consultation questionnaires without altering database schemas or requiring backend code deployments.

```mermaid
graph TD
    subgraph Template_Authoring["1. Form Definition Layer"]
        FormDef["IntakeForm (title, version, is_active)<br/>Optional: professional_profile_id (null=platform)"]
        Questions["IntakeQuestion[]<br/>(question_key, question_type, options, is_required, display_order)"]
        FormDef --> Questions
    end

    subgraph Client_Execution["2. Client Submission Pipeline"]
        SubHeader["IntakeSubmission<br/>(status: draft -> submitted -> reviewed)"]
        Responses["IntakeResponse[]<br/>(submission_id, question_id, response_value)<br/>Unique: (submission_id, question_id)"]
        SubHeader --> Responses
    end

    subgraph Security_Gate["3. Zero-Trust Access Boundary"]
        RLS["PostgreSQL RESTRICTIVE RLS<br/>p_intake_responses_access"]
        Audit["Sensitive Access Audit<br/>sensitive_access_events"]
        Responses --> RLS
        RLS --> Audit
    end
```

### 2.1 Form Template Architecture (`IntakeForm` & `IntakeQuestion`)
- **Scoping**:
  - **Platform Default Forms** (`professional_profile_id IS NULL`): Standardized, evidence-based questionnaires (e.g. general psychological intake, PHQ-9 / GAD-7 screeners) available to all practitioners.
  - **Practitioner-Customized Forms** (`professional_profile_id = <UUID>`): Bespoke questionnaires tailored to specialized modalities (e.g. couples therapy, trauma history, career counseling).
- **Versioning**: Each form carries an integer `version`. When questions are modified or reordered, a new form version is created to ensure existing submissions remain linked to the exact question phrasing active at the time of submission.

### 2.2 Question Types, Schemas & Validation Rules
The system enforces strict type validation at the API service layer before persisting answers to `intake_responses.response_value`:

```
┌──────────────────┬─────────────────┬────────────────────────────────────────┬────────────────────────────────────────┐
│ Question Type    │ Value Storage   │ JSON Options Configuration             │ Pydantic Validation Rule               │
├──────────────────┼─────────────────┼────────────────────────────────────────┼────────────────────────────────────────┤
│ text             │ Plain Text      │ {"max_length": 255, "regex": "..."}    │ len(v) <= max_length; regex matches    │
├──────────────────┼─────────────────┼────────────────────────────────────────┼────────────────────────────────────────┤
│ textarea         │ Multiline Text  │ {"max_length": 4000}                   │ len(v) <= 4000 chars                   │
├──────────────────┼─────────────────┼────────────────────────────────────────┼────────────────────────────────────────┤
│ boolean          │ "true" / "false"│ {"true_label": "Yes", "false_label": "No"}| v.lower() in ("true", "false")         │
├──────────────────┼─────────────────┼────────────────────────────────────────┼────────────────────────────────────────┤
│ single_choice    │ Option Value    │ [{"value": "val1", "label": "Label 1"},| v in [opt.value for opt in options]   │
│                  │                 │  {"value": "val2", "label": "Label 2"}]│                                        │
├──────────────────┼─────────────────┼────────────────────────────────────────┼────────────────────────────────────────┤
│ multi_choice     │ JSON Array of   │ [{"value": "opt1", "label": "..."},    │ json.loads(v) is list; all elements    │
│                  │ Values          │  {"value": "opt2", "label": "..."}]    │ exist in options                       │
├──────────────────┼─────────────────┼────────────────────────────────────────┼────────────────────────────────────────┤
│ likert_scale     │ String Integer  │ {"min_val": 1, "max_val": 5, "step": 1,| int(v) between min_val and max_val    │
│                  │                 │  "min_label": "Never", "max_label": ""}│                                        │
├──────────────────┼─────────────────┼────────────────────────────────────────┼────────────────────────────────────────┤
│ number           │ String Number   │ {"min": 0, "max": 120, "integer": true}| float(v) or int(v) within [min, max]  │
├──────────────────┼─────────────────┼────────────────────────────────────────┼────────────────────────────────────────┤
│ date             │ ISO 8601 Date   │ {"min_date": "...", "max_date": "..."} │ datetime.strptime(v, "%Y-%m-%d")       │
└──────────────────┴─────────────────┴────────────────────────────────────────┴────────────────────────────────────────┘
```

### 2.3 Submission State Lifecycle & Immutability Lock

```mermaid
stateDiagram-v2
    [*] --> Draft: Client Starts Questionnaire
    
    state Draft {
        [*] --> PartialEntry
        PartialEntry --> Autosave: Incremental Answer PATCH
        Autosave --> PartialEntry
    }

    Draft --> Submitted: Client Finalizes (POST /submit)
    
    state Submitted {
        [*] --> ValidationGate
        ValidationGate --> ImmutablyLocked: All Required Questions Satisfied
        ImmutablyLocked --> NotificationDispatched: Outbox Event Emitted
    }

    Submitted --> Reviewed: Clinician Triage Review Completed
    Reviewed --> [*]: Archived in Relationship Record
```

#### Detailed Phase Rules:
1. **`draft` Phase**:
   - `submission_status = 'draft'`.
   - Client can update answers incrementally via `PATCH /api/v1/intake/submissions/{id}/answers`.
   - Validation for required fields is deferred to enable multi-session completion.
2. **`submitted` Phase**:
   - Client executes `POST /api/v1/intake/submissions/{id}/submit`.
   - **Validation Enforcement**: The service checks that every `IntakeQuestion` belonging to the form with `is_required = True` possesses a corresponding valid answer in `intake_responses`.
   - **Immutability Lock**: Database rejects any further updates from the client.
   - Emits Outbox domain event: `psychhub.clinical.intake.submitted`.
3. **`reviewed` Phase**:
   - Practitioner reviews submission in authenticated clinical view.
   - Updates `submission_status = 'reviewed'`, sets `reviewed_at = NOW()` and `reviewed_by_user_id = current_user_id`.

### 2.4 Intake Document Attachments & Direct R2 Presigned Upload
If an intake question requires medical history documents or prior psychological assessments:
- **Zero PostgreSQL Binaries**: Documents are NEVER stored in PostgreSQL.
- **Client-to-R2 Flow**:
  1. Client calls `POST /api/v1/intake/submissions/{id}/attachments/presign`.
  2. Service returns presigned S3/R2 PUT URL with cryptographically bound `x-amz-checksum-sha256` and MIME validation (`application/pdf`, `image/png`, `image/jpeg`). Max size: **20 MB**.
  3. Client uploads directly to `r2://psychhub-production-media/clinical_intake/{relationship_id}/{document_uuid}.pdf`.
  4. Background ARQ worker verifies SHA-256 and runs asynchronous ClamAV virus scan before marking the attachment available.

---

## 3. Versioned Informed Consent Architecture

Informed consent in mental health must be explicit, granular, version-controlled, and auditable. BE-WS07 completely dismantles the "single checkbox terms" anti-pattern in favor of an immutable tripartite consent model.

```mermaid
erDiagram
    consent_types ||--|{ consent_versions : "contains version history"
    consent_versions ||--o{ consent_records : "signed instances"
    users ||--o{ consent_records : "user grants"

    consent_types {
        UUID id PK
        VARCHAR code UK "e.g. telehealth_informed_consent"
        VARCHAR name
        TEXT description
        BOOLEAN is_mandatory
    }

    consent_versions {
        UUID id PK
        UUID consent_type_id FK
        VARCHAR version_number "e.g. v1.2"
        VARCHAR title
        TEXT content_text "Full legal disclosure"
        TIMESTAMPTZ effective_from
        TIMESTAMPTZ effective_to
        BOOLEAN is_published
    }

    consent_records {
        UUID id PK
        UUID user_id FK
        UUID consent_version_id FK
        VARCHAR status "granted | declined | withdrawn"
        TIMESTAMPTZ granted_at
        TIMESTAMPTZ withdrawn_at
        VARCHAR ip_address "Audit evidence"
        TEXT user_agent "Audit evidence"
    }
```

### 3.1 Domain-Specific Consent Types
PsychHub maintains five discrete consent codes in `consent_types`:

```
┌────────────────────────────────┬──────────────┬────────────────────────────────────────────────────────────┐
│ Consent Code                   │ Mandatory?   │ Scope & Regulatory Purpose                                 │
├────────────────────────────────┼──────────────┼────────────────────────────────────────────────────────────┤
│ terms_of_service               │ Mandatory    │ Platform terms, financial obligations, user conduct.       │
├────────────────────────────────┼──────────────┼────────────────────────────────────────────────────────────┤
│ privacy_policy                 │ Mandatory    │ PII data handling, Kenya DPA 2019 data subject rights.     │
├────────────────────────────────┼──────────────┼────────────────────────────────────────────────────────────┤
│ clinical_engagement_consent   │ Mandatory    │ Scope of therapeutic care, emergency self-harm protocol,  │
│                                │              │ statutory limits of confidentiality (KMPDC / KPA / KCPA).  │
├────────────────────────────────┼──────────────┼────────────────────────────────────────────────────────────┤
│ telehealth_informed_consent   │ Mandatory    │ Risks of digital teleconsultation, connectivity dropouts,  │
│                                │ (for video)  │ physical location verification in case of emergencies.     │
├────────────────────────────────┼──────────────┼────────────────────────────────────────────────────────────┤
│ session_recording_consent      │ Optional     │ Explicit dual-party consent for recording consultation     │
│                                │ (Disabled)   │ streams. Governed strictly under BE-WS09 4-tier model.     │
└────────────────────────────────┴──────────────┴────────────────────────────────────────────────────────────┘
```

### 3.2 Non-Repudiation Audit Capture
When a client records affirmative consent, the backend writes a new row to `consent_records`:
- `user_id`: Authenticated principal UUID.
- `consent_version_id`: Exact UUID of the active `consent_versions` record.
- `status`: `'granted'`.
- `granted_at`: Server-generated UTC timestamp (`clock_timestamp()`).
- `ip_address`: Direct client IP captured from trusted proxy headers (`X-Forwarded-For`).
- `user_agent`: Sanitized browser/device string.
- Database constraint: Modifying or deleting rows in `consent_records` is strictly prohibited by security policies.

### 3.3 Re-Consent Interceptor & Gating Pipeline
When legal or clinical governance updates a consent document:
1. A new version row is inserted (e.g. `version_number = 'v2.0'`) and marked `is_published = True`. The prior version is updated with `effective_to = NOW()` and `is_published = False`.
2. When a client initiates an action (booking a session, entering waiting room, submitting intake):
   - The **Consent Verification Interceptor** queries `consent_records`:
     ```sql
     SELECT ct.code, cv.version_number
     FROM consent_types ct
     JOIN consent_versions cv ON cv.consent_type_id = ct.id AND cv.is_published = TRUE
     WHERE ct.is_mandatory = TRUE
       AND NOT EXISTS (
           SELECT 1 FROM consent_records cr
           WHERE cr.consent_version_id = cv.id
             AND cr.user_id = :current_user_id
             AND cr.status = 'granted'
       );
     ```
   - If any mandatory consent is missing or outdated, the interceptor immediately interrupts the request and returns **HTTP 428 Precondition Required** with a payload detailing the unacknowledged documents.

### 3.4 Consent Withdrawal & The 7-Year Medical Retention Invariant
Under Section 40 of the Kenya Data Protection Act 2019, a data subject has the right to withdraw consent. However, in behavioral healthcare, this right is bounded by clinical governance:
- **Withdrawal Action**:
  - The client submits `POST /api/v1/consents/records/{id}/withdraw`.
  - The record is updated: `status = 'withdrawn'`, `withdrawn_at = NOW()`.
- **Operational Impact**:
  - Client cannot schedule new consultations.
  - Active relationships are transitioned to `paused` or `terminated`.
- **Retention Invariant**:
  - In accordance with KMPDC statutory regulations, clinical intake records and past session summaries are **retained in cold archive for 7 years** to support medical-legal liability defense and clinical continuity.
  - Withdrawal of consent prevents future processing; it does NOT purge statutory health records.

---

## 4. Collaborative Objectives & Administrative Session Summaries

PsychHub facilitates therapeutic transparency through co-viewing non-clinical administrative records.

```mermaid
graph LR
    subgraph Collaborative_Artifacts["Shared Engagement Artifacts"]
        Obj["Client Objectives<br/>(title, target_date, status, milestones)"]
        Sum["Administrative Summaries<br/>(session_id, attendance, admin_notes, action_items)"]
        Act["Follow-Up Activities<br/>(title, instructions, due_date, reflections)"]
        Res["Shared Resources<br/>(resource_id, therapist_note, shared_at)"]
    end

    subgraph Boundaries["Strict Boundary Enforcement"]
        ProNotes["Psychotherapy Process Notes<br/>(Intimate interpretations, hypotheses)"]
        EHR["Full EHR Diagnostic Coding<br/>(ICD-10, DSM-5, e-prescriptions, insurance)"]
    end

    Collaborative_Artifacts -->|Co-viewable by Client & Therapist| SafeZone[Compliant PsychHub Core]
    Boundaries -.->|STRICTLY PROHIBITED| Blocked[Rejected / Out of Scope]
```

### 4.1 Client Objectives Architecture
- **Purpose**: Collaborative tracking of psychoeducational and behavioral milestones.
- **Attributes**: `id`, `relationship_id`, `title`, `description`, `category`, `status` (`in_progress`, `achieved`, `discontinued`), `target_date`, `milestones` (JSON array of checkpoints).
- **Access Control**: Both client and practitioner have read access. The practitioner can author and edit milestones; the client can check off milestones and record subjective progress notes.

### 4.2 Administrative Session Summaries Architecture
- **Purpose**: Transparent post-session documentation recording attendance, operational topics, agreed homework, and scheduling recommendations.
- **Attributes**: `id`, `session_id`, `relationship_id`, `attendance_status`, `administrative_notes`, `client_action_items`, `next_session_recommendation`.
- **Strict Anti-Scope Enforcement**:
  - The summary is explicitly visible to the client in their portal.
  - Field-level validation strictly blocks entering clinical diagnoses, psychodynamic interpretations, or private clinician impressions.

---

## 5. Security Architecture, Row-Level Security & Audit Logging

### 5.1 Row-Level Security (RLS) Implementation
In strict compliance with Phase 5 database hardening (`database/src/psychhub_db/security/apply_rls.py`), the tables `intake_responses` and `consent_records` enforce `FORCE ROW LEVEL SECURITY`.

#### 1. Policy on `intake_responses`:
```sql
ALTER TABLE intake_responses ENABLE ROW LEVEL SECURITY;
ALTER TABLE intake_responses FORCE ROW LEVEL SECURITY;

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
- **Guaranteed Isolation**: A practitioner can view intake answers ONLY if they are linked via an active relationship.
- **General Support Agents & Administrators**: Receive **0 rows** unconditionally.

#### 2. Policy on `consent_records`:
```sql
ALTER TABLE consent_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE consent_records FORCE ROW LEVEL SECURITY;

CREATE POLICY p_consent_records_access ON consent_records
    AS RESTRICTIVE FOR ALL
    USING (
        current_setting('app.current_role', true) IN ('super_admin', 'compliance_officer')
        OR user_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
    );
```

### 5.2 Sensitive Access Auditing Protocol
Every query against `intake_responses` triggers an immutable audit log entry in `sensitive_access_events`:
- **Mandatory Reason**: API callers must supply an HTTP header `X-Access-Reason` ($\ge 10$ characters, e.g. `"Pre-session clinical assessment review"`). Requests lacking this header are rejected with **HTTP 422 Unprocessable Entity**.
- **Audit Columns**:
  - `actor_user_id`: UUID of accessing clinician.
  - `target_data_domain`: `'intake'`.
  - `target_record_id`: UUID of submission.
  - `access_reason`: Validated reason string.
  - `ip_address`: Clinician IP.
  - `accessed_at`: UTC timestamp.
- **Privacy Barrier**: Audit logs record metadata only; raw clinical disclosures are strictly excluded from audit entries.

---

## 6. Complete API Endpoint Catalogue for Intake & Consent

```
┌────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│                                 INTAKE & CONSENT API ENDPOINTS                                         │
├────────┬──────────────────────────────────────────┬─────────────────┬──────────────────────────────────┤
│ Method │ Endpoint Path                            │ Role Scope      │ Description / Operation          │
├────────┼──────────────────────────────────────────┼─────────────────┼──────────────────────────────────┤
│ GET    │ /api/v1/intake/forms                     │ client, pro     │ List available active forms      │
│ GET    │ /api/v1/intake/forms/{id}                │ client, pro     │ Fetch full form schema & questions│
│ POST   │ /api/v1/intake/forms                     │ admin, pro      │ Create new bespoke intake form   │
│ POST   │ /api/v1/intake/submissions               │ client          │ Initialize draft intake sub      │
│ GET    │ /api/v1/intake/submissions/{id}          │ client, pro     │ Read submission answers (RLS)    │
│ PATCH  │ /api/v1/intake/submissions/{id}/answers  │ client          │ Autosave partial answers (draft) │
│ POST   │ /api/v1/intake/submissions/{id}/submit   │ client          │ Finalize submission (locks edit) │
│ POST   │ /api/v1/intake/submissions/{id}/review   │ pro             │ Clinician marks intake reviewed  │
│ POST   │ /api/v1/intake/submissions/{id}/presign  │ client          │ Request R2 presigned PUT for docs│
│ GET    │ /api/v1/consents/types                   │ authenticated   │ List all consent types           │
│ GET    │ /api/v1/consents/active                  │ authenticated   │ Fetch currently active versions  │
│ GET    │ /api/v1/consents/my-records              │ authenticated   │ View user's historical consents  │
│ POST   │ /api/v1/consents/records                 │ authenticated   │ Record affirmative consent grant │
│ POST   │ /api/v1/consents/records/{id}/withdraw   │ authenticated   │ Withdraw optional consent        │
│ GET    │ /api/v1/consents/check-compliance        │ authenticated   │ Verify all mandatory consents met│
└────────┴──────────────────────────────────────────┴─────────────────┴──────────────────────────────────┘
```

---

## 7. Mandatory Anti-Scope Compliance Verification

| Restriction | Architectural Guarantee |
| :--- | :--- |
| **NO Full EHR Functionality** | Zero diagnostic criteria, zero DSM-5 / ICD-10 fields, zero e-prescriptions, zero insurance claims. |
| **NO Psychotherapy Notes** | The intake engine captures standardized questionnaires; session summaries store high-level administrative notes only. |
| **NO Guardian Accounts / Dashboards** | All consents and intake submissions are executed directly by the individual user; no guardian proxy models exist. |
| **NO Programme-Purchase Relationship Creation** | Purchasing a self-paced educational programme requires Terms and Privacy consent only; it never creates a clinical relationship or assigns clinical intake forms. |

---
**End of Specification: Deliverable 5 (`intake_and_consent_architecture.md`)**
