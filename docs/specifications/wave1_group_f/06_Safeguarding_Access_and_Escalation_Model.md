# BE-WS12: Safeguarding Access and Escalation Model

**Document Reference**: `docs/specifications/wave1_group_f/06_Safeguarding_Access_and_Escalation_Model.md`  
**Workstream**: BE-WS12 (Administration & Platform Operations)  
**Programme**: PsychHub Phase 6 Backend Engineering — Group F (Platform Administration, Moderation, Support & Safeguarding)  
**Author**: Specialist Operations & Safeguarding Architect (Agent F03 / Agent F_WORKER_M1)  
**Version**: 1.0.0 (Implementation-Ready Engineering Baseline)  
**Date / Timestamp**: 2026-11-10T16:30:00Z  
**Governing Baselines**: Phase 1 Product Definition, Phase 2 Functional Specification, Phase 3 Business Logic & Operational Workflows, Phase 4 Technical Architecture, Phase 5 Database Engineering Baseline (`psychhub_db`), Alembic Migration `031e6e8c762e_initial_schema.py` (lines 554–576, 872–910), PostgreSQL Security Hardening `roles.sql`, Row-Level Security Engine `apply_rls.py`, Kenya Children Act 2022, Kenya Data Protection Act (DPA) 2019, Kenya Medical Practitioners and Dentists Council (KMPDC) Code of Conduct.

---

## 1. Executive Summary & Zero-Trust Safeguarding Principles

### 1.1 Executive Summary
Within the PsychHub mental wellness ecosystem, safeguarding represents a critical, life-safety operational capability. It governs the immediate detection, containment, investigation, and reporting of severe harm, suicidal ideation, child exploitation, vulnerable adult abuse, and serious professional misconduct. 

Because safeguarding disclosures contain acutely sensitive clinical disclosures, unverified allegations, contemporaneous investigator notes, and forensic evidence, exposing safeguarding records to general platform administrators, customer service representatives, or reporting dashboards violates data protection principles and statutory mandates.

This specification defines the **Zero-Trust Safeguarding Isolation and Escalation Model**. It enforces:
1. **Cryptographic and Architectural Air-Gapping**: Absolute database row-level security (RLS) isolation denying access to non-safeguarding staff, including general platform administrators and business intelligence reporting roles.
2. **Decoupled Blind Escalation**: A one-way handoff protocol allowing front-line support and complaints agents to escalate suspect incidents into safeguarding without retaining visibility into the resulting safeguarding case or evidence.
3. **Statutory Retention Invariant**: Immediate automatic imposition of an immutable legal hold (`hold_type = 'safeguarding_hold'`) upon the creation of severe safeguarding cases, permanently neutralizing data subject erasure requests until formal legal discharge.
4. **Forensic Evidence Offloading**: Cloudflare R2 private bucket storage with SHA-256 integrity verification, storing only cryptographic metadata within PostgreSQL.

---

## 2. Threat Model & Safeguarding Boundary Matrix

### 2.1 Threat Vectors & Mitigations
| Threat Vector | Description | Architectural & Operational Mitigation |
|---|---|---|
| **Malicious Staff Surveillance** | Platform administrator or customer support agent browses safeguarding records out of curiosity or personal interest. | **Strict RLS Default-Deny**: PostgreSQL engine drops all queries where `app.current_role` is not `safeguarding_lead` or `safeguarding_officer`. Superadmin bypass is eliminated. |
| **Data Leakage via BI / Analytics** | Reporting analyst queries reporting replica or automated dashboard and aggregates safeguarding case counts by client name or practitioner. | **Explicit Role Revoke**: The `db_reporting` user is explicitly denied SELECT permissions on `safeguarding_cases`, `safeguarding_assignments`, `safeguarding_events`, and `safeguarding_evidence` in `roles.sql`. |
| **DSR Erasure Destruction of Evidence** | A practitioner accused of grooming or a client facing criminal investigation issues a GDPR / Kenya DPA "Right to be Forgotten" erasure request to destroy incriminating files. | **Automated Legal Hold Trigger**: Ingestion of a safeguarding case automatically inserts a row in `data_retention_holds`. Erasure processing checks active holds and fails with HTTP 409 Conflict. |
| **Evidence Tampering or Repudiation** | An internal or external actor attempts to modify interview notes or replace attached audio recordings after the fact. | **Append-Only Event Ledger & SHA-256 Hashing**: `safeguarding_events` is immutable. Evidence files in R2 require a matching SHA-256 checksum in `safeguarding_evidence` verified on ingest and access. |
| **Unconscious Retaliation via Support Ticket** | A client reports abuse by a therapist; support staff replies via ordinary ticket, tipping off the therapist or exposing the client to coercive backlash. | **Blind Escalation & Redacted Ticket Handoff**: Support ticket is closed or sanitized; narrative is excised into a private safeguarding case; client is contacted exclusively via certified safeguarding protocols. |

---

## 3. Case Ingestion & Risk Classification Lifecycle

### 3.1 Ingestion Sources
Safeguarding cases originate through four bounded intake vectors:
1. **Direct Clinical Flagging**: Mental health professionals flagging urgent risk during or immediately following a live session.
2. **Automated Content Triage**: Chat/intake keyword and semantic classifier triggers indicating severe distress, self-harm, or child endangerment.
3. **Support & Complaints Blind Escalation**: Front-line support agents or complaints officers escalating a ticket/complaint via the `/api/v1/support/tickets/{id}/escalate-to-safeguarding` endpoint.
4. **Direct Whistleblower / Safeguarding Hotline**: Emergency web endpoint or external statutory referral (e.g., KMPDC, National Police Service, Childline Kenya 116).

### 3.2 Reference Code Format
Every case receives an immutable, collision-resistant reference code satisfying unique constraint `uq_safeguarding_cases_reference`:
```
Format: SG-YYYYMMDD-XXXX
Example: SG-20261110-C9E1
```
Generated via cryptographically secure pseudo-random uppercase alphanumeric characters (excluding ambiguous characters `0`, `O`, `1`, `I`) prefixed with the UTC date stamp.

### 3.3 Risk Level Taxonomy & SLA Invariants
The `safeguarding_cases` table enforces constraint `ck_sg_risk_level`:
`risk_level IN ('immediate_harm', 'high_risk', 'moderate_risk', 'low_risk')`.

| Risk Tier | Operational Trigger Conditions | First Officer Contact SLA | Statutory Escalation Window | Automated DB & Platform Action |
|---|---|---|---|---|
| `immediate_harm` | Active suicide attempt, acute life endangerment, severe domestic violence in progress, immediate child sexual abuse. | **15 Minutes** | **1 Hour** (Childline 116 / National Police Service) | - Insert `data_retention_holds` (`hold_type = 'safeguarding_hold'`)<br>- Page on-call `safeguarding_lead` via SMS/Push<br>- Lock affected live video/chat sessions if active |
| `high_risk` | Credible threats of self-harm, severe neglect of minors, serious physical practitioner assault allegations. | **1 Hour** | **4 Hours** (Statutory Boards / KMPDC Ethics) | - Insert `data_retention_holds`<br>- Auto-assign secondary reviewing officer<br>- Restrict practitioner's new booking calendar |
| `moderate_risk` | Historical abuse disclosures without present danger, professional boundary crossing, emotional coercion. | **4 Hours** | **24 Hours** (Internal Review Board) | - Normal queue triage<br>- Hold placed only if formal investigation opened |
| `low_risk` | General distress, non-clinical welfare check request, minor dispute with safeguarding ambiguity. | **12 Hours** | N/A (Standard Care Plan) | - Queue triage within 24 hours |

---

## 4. Designated Officer Assignment & Case Access Control

### 4.1 Granular Assignment Model (`safeguarding_assignments`)
Access to a safeguarding case is not universally shared even among safeguarding staff. PsychHub enforces a two-tier access boundary:
1. **Safeguarding Lead (`safeguarding_lead`)**: Overall oversight, case assignment authority, statutory reporting approval, and closure review.
2. **Safeguarding Officer (`safeguarding_officer`)**: Primary investigative officer assigned to specific cases via `safeguarding_assignments`.

```
                    ┌─────────────────────────────────────────┐
                    │      Incoming Safeguarding Case         │
                    │         (SG-YYYYMMDD-XXXX)              │
                    └────────────────────┬────────────────────┘
                                         │
                                         ▼
                    ┌─────────────────────────────────────────┐
                    │   Safeguarding Lead Triage & Intake     │
                    │         (app.current_role =             │
                    │          'safeguarding_lead')           │
                    └────────────────────┬────────────────────┘
                                         │
                     Assigns Case to Certified Officer
                                         │
                                         ▼
                    ┌─────────────────────────────────────────┐
                    │       safeguarding_assignments         │
                    ├─────────────────────────────────────────┤
                    │ - case_id: UUID                         │
                    │ - officer_user_id: UUID                 │
                    │ - assigned_by: UUID                     │
                    │ - role_in_case: 'lead' | 'investigator' │
                    │ - is_active: TRUE                       │
                    └────────────────────┬────────────────────┘
                                         │
                     PostgreSQL RLS Grants Row-Level Access
                                         │
                                         ▼
                    ┌─────────────────────────────────────────┐
                    │   Assigned Safeguarding Officer         │
                    │   - Conducts client risk assessment     │
                    │   - Uploads R2 evidence metadata        │
                    │   - Appends immutable event logs        │
                    └─────────────────────────────────────────┘
```

### 4.2 Database Constraints & Uniqueness
Under Alembic lines 872–885:
- Unique constraint `uq_sg_assign_case_officer`: Ensures an officer cannot be assigned multiple active duplicate roles on the same case (`(case_id, officer_user_id)`).
- Check constraint `ck_sg_assign_role`: Ensures `role_in_case IN ('lead', 'primary_investigator', 'peer_reviewer', 'external_liaison')`.

---

## 5. PostgreSQL Row-Level Security (RLS) Policy Architecture

### 5.1 Elimination of Superadmin Bypass
In legacy systems, `super_admin` roles possessed unrestricted `BYPASSRLS` attributes or policy exceptions (`OR current_setting('app.current_role') = 'super_admin'`). Under PsychHub Phase 6 engineering standards:
- The database user connecting to PostgreSQL is `db_app_user` (or `db_worker_user`), which **does not** have the `BYPASSRLS` privilege.
- Session context is set per transaction:
  ```sql
  SET LOCAL app.current_user_id = 'c4b8e1a2-5f6d-4e8a-9c1b-2d3e4f5a6b7c';
  SET LOCAL app.current_role = 'safeguarding_officer';
  ```

### 5.2 RLS Policies for Safeguarding Tables
The RLS engine (`apply_rls.py`) applies the following mandatory policies:

#### 1. Policy on `safeguarding_cases`
```sql
CREATE POLICY p_safeguarding_cases_access ON safeguarding_cases
FOR ALL
USING (
    -- 1. Safeguarding Leads can view and triage all cases
    current_setting('app.current_role', true) = 'safeguarding_lead'
    OR
    -- 2. Safeguarding Officers can ONLY view cases where actively assigned
    (
        current_setting('app.current_role', true) = 'safeguarding_officer'
        AND EXISTS (
            SELECT 1 FROM safeguarding_assignments sa
            WHERE sa.case_id = safeguarding_cases.id
              AND sa.officer_user_id = current_setting('app.current_user_id', true)::uuid
              AND sa.is_active = TRUE
        )
    )
);
```

#### 2. Policy on `safeguarding_evidence` and `safeguarding_events`
```sql
CREATE POLICY p_safeguarding_evidence_access ON safeguarding_evidence
FOR ALL
USING (
    current_setting('app.current_role', true) = 'safeguarding_lead'
    OR
    (
        current_setting('app.current_role', true) = 'safeguarding_officer'
        AND EXISTS (
            SELECT 1 FROM safeguarding_assignments sa
            WHERE sa.case_id = safeguarding_evidence.case_id
              AND sa.officer_user_id = current_setting('app.current_user_id', true)::uuid
              AND sa.is_active = TRUE
        )
    )
);

CREATE POLICY p_safeguarding_events_access ON safeguarding_events
FOR SELECT
USING (
    current_setting('app.current_role', true) = 'safeguarding_lead'
    OR
    (
        current_setting('app.current_role', true) = 'safeguarding_officer'
        AND EXISTS (
            SELECT 1 FROM safeguarding_assignments sa
            WHERE sa.case_id = safeguarding_events.case_id
              AND sa.officer_user_id = current_setting('app.current_user_id', true)::uuid
              AND sa.is_active = TRUE
        )
    )
);
```

#### 3. Strict Non-Safeguarding Role Query Behavior
When any other role—such as `platform_admin`, `support_agent`, `content_moderator`, or `client`—executes:
```sql
SELECT * FROM safeguarding_cases;
```
The PostgreSQL engine evaluates the policy predicate to `FALSE`, returning exactly **0 rows**. No exceptions, no leak of primary keys, and no indication that a case exists for that user ID.

---

## 6. Private Evidence Storage & Integrity Verification

### 6.1 Storage Separation Model (Group A Boundary)
Safeguarding evidence (call transcripts, clinical screening questionnaires, voice messages, chat screenshots, medical discharge letters) is strictly prohibited from storage in database BYTEA or text columns.
- **Binary Storage**: Private, restricted Cloudflare R2 bucket (`s3://psychhub-safeguarding-evidence-prod/`).
- **Database Tracking (`safeguarding_evidence`)**: Stores only metadata, encryption keys references, and cryptographic digests:
  - `id`: UUID (Primary Key)
  - `case_id`: UUID (Foreign Key -> `safeguarding_cases.id`)
  - `storage_ref`: VARCHAR(512) (Opaque URI, e.g., `r2://psychhub-sg-evidence/2026/11/SG-20261110-C9E1/doc-01.enc`)
  - `file_name`: VARCHAR(255)
  - `mime_type`: VARCHAR(100)
  - `file_size_bytes`: BIGINT
  - `sha256_checksum`: VARCHAR(64) (Hex-encoded SHA-256 digest)
  - `uploaded_by`: UUID (Foreign Key -> `users.id`)
  - `created_at`: TIMESTAMPTZ

### 6.2 Pre-Signed URL & Checksum Flow
```mermaid
sequenceDiagram
    autonumber
    actor Officer as Safeguarding Officer
    participant API as FastAPI Backend (/api/v1/safeguarding)
    participant DB as PostgreSQL (safeguarding_evidence)
    participant Audit as sensitive_access_events
    participant R2 as Cloudflare R2 Private Bucket

    Officer->>API: POST /cases/{id}/evidence (file metadata + SHA-256)
    API->>API: Verify Officer assignment via RLS & RBAC
    API->>DB: INSERT INTO safeguarding_evidence (metadata, checksum)
    API->>API: Generate Presigned PUT URL (TTL = 15 min, SSE-KMS)
    API-->>Officer: Return Presigned URL & upload session
    Officer->>R2: PUT encrypted file directly to Presigned URL
    Officer->>API: POST /cases/{id}/evidence/{ev_id}/verify-upload
    API->>R2: HEAD object (verify size & SHA-256 metadata)
    API->>DB: UPDATE safeguarding_evidence SET is_verified = TRUE
    API->>Audit: Log sensitive_access_event (action='upload_evidence', evidence_id)
    API-->>Officer: Upload confirmed
```

---

## 7. Blind Escalation Protocol from Support & Complaints

### 7.1 The Blind Escalation Problem
When a customer support ticket or client complaint reveals an immediate suicide risk or child abuse disclosure, ordinary staff must escalate the incident immediately. However:
1. Customer support staff are not trained safeguarding practitioners.
2. If the ticket remains open in the general queue, junior agents or supervisors can read clinical trauma details.
3. If an abusive partner or practitioner accesses the user's shared email, ticket resolution notifications could trigger violence.

### 7.2 Blind Escalation State Machine & Data Handoff
```mermaid
stateDiagram-v2
    [*] --> Ticket_Active: Support Ticket Open in General Queue
    Ticket_Active --> Blind_Escalation_Triggered: Agent clicks "Escalate to Safeguarding"
    
    state Blind_Escalation_Triggered {
        [*] --> Ingest_Safeguarding_Case: Create SG-YYYYMMDD-XXXX
        Ingest_Safeguarding_Case --> Copy_Evidence_To_R2: Move attachments to Private SG Bucket
        Copy_Evidence_To_R2 --> Impose_Legal_Hold: Auto-create data_retention_holds
        Impose_Legal_Hold --> Sanitize_Original_Ticket: Redact narrative & mark blind
    }
    
    Blind_Escalation_Triggered --> Ticket_Sealed: Ticket Status = 'escalated_to_safeguarding'
    Ticket_Sealed --> [*]: Support Agent access revoked (0 rows / Redacted)
```

### 7.3 Step-by-Step Escalation Execution
1. **API Invocation**: Support agent calls `POST /api/v1/support/tickets/{id}/escalate-to-safeguarding` with `{ "risk_level": "immediate_harm", "escalation_notes": "Client stated intent to consume lethal dose." }`.
2. **Transaction Isolation**:
   - Creates a new `safeguarding_cases` row: `affected_user_id = ticket.user_id`, `risk_level = 'immediate_harm'`, `summary = escalation_notes`.
   - Links original reference in `safeguarding_cases.metadata_json`: `{"originating_ticket_id": ticket.id}`.
   - Updates `support_tickets`:
     - Sets `status = 'closed'` or `'escalated_safeguarding'`.
     - Replaces description/notes in support ticket with: `"[REDACTED BY SAFEGUARDING COMPLIANCE - CASE REFERENCE ENCRYPTED]"`.
     - Appends an internal note: `"Ticket escalated to Safeguarding Unit on 2026-11-10 16:30 UTC. Ordinary support processing terminated."`
   - Immediately invokes `data_retention_holds` service to apply an un-erasable legal hold.
3. **Communication Lock**: All transactional email notifications for this support ticket are suppressed. The user is contacted exclusively through emergency safeguarding protocol (voice telephone or designated safe contact channel).

---

## 8. Immutable Event Ledger & Forensic Audit Trail

### 8.1 Schema Invariants (`safeguarding_events`)
Under Alembic schema lines 886–896:
- `id`: UUID (Primary Key)
- `case_id`: UUID (Foreign Key -> `safeguarding_cases.id`)
- `event_type`: VARCHAR(100) (`ck_sg_event_type`: `case_created`, `officer_assigned`, `risk_reassessed`, `evidence_uploaded`, `statutory_notification_dispatched`, `case_closed`)
- `actor_user_id`: UUID (Foreign Key -> `users.id`)
- `details`: JSONB
- `created_at`: TIMESTAMPTZ

### 8.2 Database Immutability Trigger
To prevent retroactive tampering, even by a compromised administrative account, a PostgreSQL trigger rejects any `UPDATE` or `DELETE` operations on `safeguarding_events`:
```sql
CREATE OR REPLACE FUNCTION fn_prevent_safeguarding_events_mutation()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'ImmutableTableError: safeguarding_events records cannot be updated or deleted. Case: %, Event ID: %', 
        OLD.case_id, OLD.id
        USING ERRCODE = '23505';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER tr_prevent_safeguarding_events_mutation
BEFORE UPDATE OR DELETE ON safeguarding_events
FOR EACH ROW
EXECUTE FUNCTION fn_prevent_safeguarding_events_mutation();
```

---

## 9. Statutory Notification & Mandatory External Reporting

### 9.1 Kenyan Regulatory & Legal Mandates
PsychHub operates under strict statutory reporting obligations:
1. **Kenya Children Act 2022 (Section 21 & Section 145)**: Mandatory reporting of child abuse, sexual exploitation, or severe neglect to the Director of Children's Services or National Police Service within **24 hours**.
2. **KMPDC Code of Conduct for Telemedicine**: Mandatory referral of imminent harm or suicide risk to local emergency psychiatric facilities.
3. **Kenya DPA 2019 Section 30**: Lawful processing of sensitive personal data (health and mental state) without explicit consent where required for the **vital interests** of the data subject or another natural person.

### 9.2 External Referral Workflow
1. The assigned `safeguarding_lead` reviews the evidence.
2. The lead selects the statutory reporting channel (`Childline Kenya 116`, `National Police Service SGBV Desk`, or `KMPDC Ethics Directorate`).
3. The platform records the dispatch in `safeguarding_events`:
   ```json
   {
     "agency_name": "Childline Kenya",
     "incident_report_ref": "CLK-2026-99482",
     "dispatched_by_officer_id": "7a3e8b1d-...",
     "dispatch_timestamp": "2026-11-10T16:45:00Z",
     "statutory_mandate": "Children Act 2022 Section 21"
   }
   ```
4. Clinical notes dispatched to statutory authorities are tracked in `sensitive_access_events` with justification `"statutory_mandatory_report"`.

---

## 10. Automatic Statutory Retention Hold Trigger

### 10.1 Interaction with Data Subject Requests (DSR)
Whenever a safeguarding case is logged with `risk_level IN ('immediate_harm', 'high_risk')`, the application transaction executes an atomic insert into `data_retention_holds`:
```sql
INSERT INTO data_retention_holds (
    id,
    user_id,
    hold_type,
    reason,
    applied_by,
    is_active,
    created_at,
    metadata_json
) VALUES (
    gen_random_uuid(),
    :affected_user_id,
    'safeguarding_hold',
    'Active safeguarding risk assessment under Kenya Children Act 2022 / KMPDC Regulations',
    :acting_officer_user_id,
    TRUE,
    NOW(),
    jsonb_build_object('safeguarding_case_id', :case_id, 'case_reference', :case_reference)
);
```

### 10.2 Erasure Invariant Rule
If the user later submits a GDPR / Kenya DPA Right to Erasure request:
1. The DSR worker queries `data_retention_holds` for `user_id = :request_user_id AND is_active = TRUE`.
2. An active `safeguarding_hold` is detected.
3. The erasure request is immediately transitioned to `rejected` with statutory citation:
   > *"Data erasure cannot be completed pursuant to Section 40(3) of the Kenya Data Protection Act 2019 and the Children Act 2022, as processing is necessary for compliance with a legal obligation and the establishment, exercise, or defense of legal claims."*

---

## 11. Verification Scenarios & Acceptance Criteria

### 11.1 Verification Test Scenarios
| Scenario ID | Test Description | Expected Result |
|---|---|---|
| **SG-TEST-01** | Platform Admin attempts `SELECT * FROM safeguarding_cases` via API and direct DB query. | API returns 403 Forbidden; direct SQL query returns 0 rows due to RLS. |
| **SG-TEST-02** | Support Agent submits `POST /api/v1/support/tickets/{id}/escalate-to-safeguarding`. | Safeguarding case created (`SG-XXXXXX`); original ticket redacted; agent receives 200 OK with confirmation; subsequent query by agent on case returns 403 Forbidden. |
| **SG-TEST-03** | Safeguarding Officer queries case to which they are NOT assigned. | Returns 404 Not Found (or 0 rows). |
| **SG-TEST-04** | Safeguarding Lead assigns Officer; Officer queries case again. | Full case details returned including evidence metadata. |
| **SG-TEST-05** | Compromised admin attempts `UPDATE safeguarding_events SET details = ...`. | PostgreSQL raises exception `fn_prevent_safeguarding_events_mutation()`; transaction aborts. |
| **SG-TEST-06** | User under active safeguarding hold submits DSR erasure request. | DSR is rejected with 409 Conflict / statutory justification; zero safeguarding data is purged. |

---

## 12. Cross-Group Contracts & Sign-Offs

- **Group A (Foundation)**: Consumes Celery background worker queues for statutory dispatch and Cloudflare R2 bucket credentials.
- **Group B (Identity)**: Consumes user identity records and practitioner licensing status.
- **Group D (Clinical & Consent)**: Coordinates session flag ingestion and telehealth clinical risk thresholds.
- **Group F (Operations QA)**: Signed off by Agent F07 (Independent Security & Operations QA).
