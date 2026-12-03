# BE-WS07: Therapist–Client Relationship Lifecycle & State Machine Architecture

**Document Reference**: `docs/specifications/wave1_group_d/therapist_client_relationship_lifecycle_diagram.md`  
**Deliverable**: Deliverable 4 (Therapist–Client Relationship Lifecycle Diagram)  
**Workstream**: BE-WS07 (Therapist–Client Relationships & Clinical Engagement)  
**Programme**: PsychHub Phase 6 Backend Engineering — Group D (Engagement, Availability, Scheduling & Live Telehealth)  
**Author**: Worker D-M1 (BE-WS07 Specification Engineer)  
**Reviewer**: Agent D00 (Group Lead / Domain Architect) & Agent D07 (Independent Domain QA)  
**Version**: 1.0.0 (Production-Grade Engineering Baseline)  
**Date / Timestamp**: 2026-11-10T16:15:00Z  
**Governing Baselines**: Phase 4 Technical Architecture, Phase 5 Database Baseline (`psychhub_db`), Alembic Migration `031e6e8c762e_initial_schema.py`, Row-Level Security Baseline `apply_rls.py`, Decision Item `DEC-D-01` (Relationship-Creation Trigger Strategy).

---

## 1. Executive Summary & Diagram Suite Scope

This specification establishes the authoritative visual and behavioral state machine models governing the therapeutic engagement between clients and healthcare practitioners on the PsychHub platform (`ClientProfessionalRelationship`). 

In digital behavioral health, the therapeutic alliance is a regulated, continuous medical relationship that exists independently of transactional appointments. This document formalizes:
1. **The Core 5-State Machine**: `draft`/`pending`, `active`, `paused`, `closed`, and `reopened`.
2. **Detailed Interaction Sequence Diagrams**:
   - Relationship initiation and the 4 creation trigger alternatives (`DEC-D-01`).
   - Dynamic clinical intake questionnaire lifecycle and review.
   - Pausing and resuming care protocols.
   - Discharge, mutual termination, and statutory record archiving.
   - Re-engagement and consent refresh workflows.
   - Emergency safeguarding escalation and administrative locking.
3. **Exhaustive State Transition Matrix**: Defining triggers, guards, role permissions, side effects, outbox events, and concurrency failure recoveries for every state transition.

---

## 2. Master Relationship Lifecycle State Machine

The entity `ClientProfessionalRelationship` (table `client_professional_relationships`) transitions through five discrete lifecycle states.

```mermaid
stateDiagram-v2
    [*] --> Draft_Pending: Trigger Strategy (Option 1, 2, 3, or 4)
    
    state Draft_Pending {
        [*] --> IntakeAssigned
        IntakeAssigned --> IntakeSubmitted: Client Submits Intake
        IntakeSubmitted --> ReviewPending: Awaiting Clinician Triage
    }

    Draft_Pending --> Active: Clinician Accepts (Option 4) / Auto-Confirmed (Options 2, 3)
    Draft_Pending --> Closed: Clinician Declines / Client Withdraws / Timeout Expired

    state Active {
        [*] --> CareUnderway
        CareUnderway --> ObjectiveTracking: Goals Defined
        CareUnderway --> SessionAdmin: Summaries Authored
    }

    Active --> Paused: Temporary Inactivity / Client or Pro Initiated
    Paused --> Active: Care Resumed / Mutual Agreement
    Paused --> Closed: Administrative Closure / Discharge

    Active --> Closed: Planned Discharge / Mutual Termination / Safeguarding Revocation
    
    state Closed {
        [*] --> ArchivedReadOnly
        ArchivedReadOnly --> StatutoryRetention: 7-Year Legal Hold
    }

    Closed --> Reopened: Re-engagement Request + Consent Refresh
    Reopened --> Active: Clinician Re-Acceptance
    Reopened --> Closed: Re-engagement Declined
```

### State Semantic Definitions:
- **`draft` / `pending`**: Initial staging state. Relationship entity exists in PostgreSQL, but therapeutic bond is not legally active. Clinical duty of care is restricted to intake triage. Consultation sessions cannot be conducted.
- **`active`**: Fully established therapeutic engagement. Timestamp `established_at` is fixed. Client can book consultations directly. Clinician can review intakes, co-view objectives, author administrative summaries, and assign homework activities.
- **`paused`**: Temporary dormancy (vacations, medical leave, financial pause). Blocks new booking reservations while preserving read-only access to historical session summaries and objectives for both parties.
- **`closed` / `terminated`**: Formal cessation of therapeutic relationship. Timestamp `terminated_at` is recorded. Client cannot book appointments with this professional without undergoing re-engagement triage. Records are retained in read-only archive for 7 years under KMPDC rules.
- **`reopened`**: Re-engagement bridge state. Triggered when an existing client requests care from a former therapist after closure. Requires mandatory consent re-validation and intake freshness evaluation.

---

## 3. Sequence Diagram 1: Relationship Creation & Initiation (4 Trigger Strategies)

The diagram below details the operational interactions contrasting the four trigger strategies evaluated under Decision `DEC-D-01`.

```mermaid
sequenceDiagram
    autonumber
    actor Client
    actor Therapist
    participant Portal as Client/Pro Portal
    participant API as Engagements Service (WS07)
    participant Booking as Booking Engine (WS08)
    participant Finance as Payment Engine (Group E)
    participant DB as PostgreSQL Database
    participant Outbox as outbox_events

    alt Option 1: Upfront Onboarding Strategy (REJECTED)
        Client->>Portal: 1. Click "Start Care with Therapist" on Profile
        Portal->>API: POST /api/v1/engagements/relationships (pro_id)
        API->>DB: INSERT INTO client_professional_relationships (status='active')
        Note over API,DB: HIGH RISK: Creates premature legal duty of care before clinical triage
    else Option 2: Booking-Time Strategy (STRONG CANDIDATE)
        Client->>Portal: 1. Select consultation slot & click "Book"
        Portal->>Booking: POST /api/v1/bookings/reserve (service_id, slot)
        Booking->>API: notify_booking_reservation(client_id, pro_id)
        API->>DB: INSERT INTO client_professional_relationships (status='pending')
        Booking->>Finance: Create FinancialObligation (15m TTL)
    else Option 3: Post-Payment Fulfillment Strategy (VIABLE FOR DIRECT)
        Finance->>API: CloudEvent: payment.fulfilled (target_type='booking')
        API->>DB: INSERT INTO client_professional_relationships (status='active', established_at=NOW())
        API->>Outbox: INSERT INTO outbox_events (event_type='psychhub.clinical.relationship.activated')
    else Option 4: Manual Therapist Acceptance Gate (RECOMMENDED BASELINE)
        Client->>Portal: 1. Submit Engagement & Intake Request
        Portal->>API: POST /api/v1/engagements/relationships (pro_id, intake_answers)
        API->>DB: INSERT INTO client_professional_relationships (status='pending')
        API->>Outbox: INSERT INTO outbox_events (event_type='psychhub.clinical.relationship.initiated')
        API-->>Therapist: Alert: New Client Triage Request Pending
        Therapist->>Portal: 2. Review Intake Answers (RLS Protected)
        Therapist->>Portal: 3. Click "Accept Client into Care"
        Portal->>API: POST /api/v1/engagements/relationships/{id}/accept
        API->>DB: UPDATE client_professional_relationships SET status='active', established_at=NOW()
        API->>Outbox: INSERT INTO outbox_events (event_type='psychhub.clinical.relationship.activated')
        API-->>Client: Notification: Engagement Accepted. You may now schedule appointments.
    end
```

---

## 4. Sequence Diagram 2: Dynamic Intake Questionnaire Lifecycle & Review Flow

The dynamic questionnaire engine supports auto-saving drafts and enforcing an immutability lock upon final submission.

```mermaid
sequenceDiagram
    autonumber
    actor Client
    actor Therapist
    participant UI as Frontend App
    participant API as Intake API (WS07)
    participant DB as PostgreSQL Database
    participant Outbox as outbox_events
    participant Notif as Notification Worker (Group F)

    Client->>UI: 1. Open Assigned Intake Form
    UI->>API: GET /api/v1/intake/forms/{id}
    API->>DB: SELECT * FROM intake_forms JOIN intake_questions WHERE id={id}
    API-->>UI: 200 OK (Form metadata, questions, JSON options, validation rules)

    Client->>UI: 2. Input partial answers (Question 1, Question 2)
    UI->>API: PATCH /api/v1/intake/submissions/{sub_id}/answers
    API->>DB: UPSERT INTO intake_responses (submission_id, question_id, response_value)
    Note over DB: submission_status remains 'draft'

    Client->>UI: 3. Click "Complete & Submit Intake"
    UI->>API: POST /api/v1/intake/submissions/{sub_id}/submit
    API->>API: Validate required questions & option constraints
    API->>DB: UPDATE intake_submissions SET submission_status='submitted', submitted_at=NOW()
    Note over DB: Submission is now IMMUTABLY LOCKED against client edits
    API->>Outbox: INSERT INTO outbox_events (event_type='psychhub.clinical.intake.submitted')
    API-->>UI: 200 OK (Submission confirmed)

    Outbox->>Notif: Relay: psychhub.clinical.intake.submitted
    Notif-->>Therapist: Dispatch Clinical Alert: New Intake Submitted

    Therapist->>UI: 4. Open Intake Review Dashboard
    UI->>API: GET /api/v1/intake/submissions/{sub_id} (Header: Reason="Clinical Triage")
    Note over API,DB: RLS Policy p_intake_responses_access checks active relationship
    API->>DB: SELECT * FROM intake_responses WHERE submission_id={sub_id}
    API->>DB: INSERT INTO sensitive_access_events (domain='intake', reason='Clinical Triage')
    API-->>UI: 200 OK (Clinical responses displayed)

    Therapist->>UI: 5. Mark Intake as Reviewed
    UI->>API: POST /api/v1/intake/submissions/{sub_id}/review
    API->>DB: UPDATE intake_submissions SET submission_status='reviewed', reviewed_at=NOW(), reviewed_by_user_id={therapist_id}
    API-->>UI: 200 OK (Status updated)
```

---

## 5. Sequence Diagram 3: Pausing & Resuming Care Protocols

Clients or practitioners may place a relationship on temporary hold without severing therapeutic continuity.

```mermaid
sequenceDiagram
    autonumber
    actor Initiator as Client or Therapist
    actor Counterpart as Other Party
    participant Portal as Web/Mobile App
    participant API as Engagements Service (WS07)
    participant Booking as Booking Engine (WS08)
    participant DB as PostgreSQL Database
    participant Outbox as outbox_events

    Initiator->>Portal: 1. Click "Pause Therapeutic Care" (Provide reason: e.g. Travel)
    Portal->>API: PATCH /api/v1/engagements/relationships/{id} (status='paused', reason='Travel')
    
    API->>Booking: Check active sessions in progress
    Note over API,Booking: Guard: Cannot pause if session is actively in progress
    
    API->>DB: UPDATE client_professional_relationships SET status='paused', updated_at=NOW()
    API->>Booking: Release unconfirmed future reservation holds
    API->>Outbox: INSERT INTO outbox_events (event_type='psychhub.clinical.relationship.paused')
    API-->>Portal: 200 OK (Relationship Paused)
    
    Outbox-->>Counterpart: Notification: Relationship paused by counterpart

    Note over Initiator,Counterpart: Care is paused. Booking new sessions is BLOCKED. Historical records remain READ-ONLY.

    Initiator->>Portal: 2. Click "Resume Therapeutic Care"
    Portal->>API: PATCH /api/v1/engagements/relationships/{id} (status='active')
    API->>DB: Verify both user accounts are in 'active' status
    API->>DB: UPDATE client_professional_relationships SET status='active', updated_at=NOW()
    API->>Outbox: INSERT INTO outbox_events (event_type='psychhub.clinical.relationship.resumed')
    API-->>Portal: 200 OK (Relationship Restored to Active)
    Outbox-->>Counterpart: Notification: Relationship resumed. Booking scheduling enabled.
```

---

## 6. Sequence Diagram 4: Discharge & Relationship Closure

Formal closure terminates the therapeutic engagement and archives all records for statutory compliance.

```mermaid
sequenceDiagram
    autonumber
    actor Therapist
    actor Client
    participant Portal as Professional Portal
    participant API as Engagements Service (WS07)
    participant Booking as Booking Engine (WS08)
    participant DB as PostgreSQL Database
    participant Outbox as outbox_events
    participant GroupF as Governance Engine (Group F)

    Therapist->>Portal: 1. Complete Final Consultation & Select "Discharge Client"
    Portal->>API: POST /api/v1/engagements/relationships/{id}/close (discharge_summary, reason='Goals Met')
    
    API->>API: Guard: Verify caller is assigned therapist
    API->>Booking: Cancel any future scheduled bookings
    Booking->>DB: UPDATE bookings SET status='cancelled', cancellation_reason='Relationship closed'
    
    API->>DB: UPDATE client_professional_relationships SET status='terminated', terminated_at=NOW()
    API->>DB: Persist non-EHR administrative discharge summary
    API->>Outbox: INSERT INTO outbox_events (event_type='psychhub.clinical.relationship.closed')
    API-->>Portal: 200 OK (Relationship Terminated & Archived)

    Outbox->>GroupF: Event: psychhub.clinical.relationship.closed
    GroupF->>DB: Tag records with 7-year statutory retention hold (KMPDC compliance)
    Outbox-->>Client: Notification: Therapeutic engagement concluded. Discharge summary available.
```

---

## 7. Sequence Diagram 5: Re-Engagement & Re-Opening Flow

Clients returning to a former therapist after relationship closure undergo re-engagement verification.

```mermaid
sequenceDiagram
    autonumber
    actor Client
    actor Therapist
    participant UI as Client App
    participant API as Engagements Service (WS07)
    participant Consent as Consent Service
    participant DB as PostgreSQL Database
    participant Outbox as outbox_events

    Client->>UI: 1. Click "Resume Care with Previous Therapist"
    UI->>API: POST /api/v1/engagements/relationships/{id}/reopen
    
    API->>DB: SELECT * FROM client_professional_relationships WHERE id={id}
    API->>API: Guard: Verify status == 'terminated'
    
    API->>Consent: check_active_consent_compliance(client_id)
    alt Mandatory Consent Outdated or Missing
        Consent-->>API: Status: Consent Refresh Required
        API-->>UI: 428 Precondition Required (List of pending consent documents)
        Client->>UI: Grant Updated Telehealth & Clinical Consent
        UI->>Consent: POST /api/v1/consents/records (affirmative grant)
    end

    API->>DB: Check intake submission freshness (Submitted > 6 months ago?)
    alt Intake Stale (> 6 months)
        API->>DB: Assign refreshed intake questionnaire
        API-->>UI: Prompt: Please update your intake details
        Client->>UI: Submit updated intake questionnaire
    end

    API->>DB: UPDATE client_professional_relationships SET status='pending'
    API->>Outbox: INSERT INTO outbox_events (event_type='psychhub.clinical.relationship.reopen_requested')
    API-->>UI: 200 OK (Re-opening request sent to therapist)

    Therapist->>UI: 2. Review Re-engagement Request & Updated Intake
    Therapist->>UI: 3. Click "Accept Re-engagement"
    UI->>API: POST /api/v1/engagements/relationships/{id}/accept
    API->>DB: UPDATE client_professional_relationships SET status='active', established_at=NOW()
    API->>Outbox: INSERT INTO outbox_events (event_type='psychhub.clinical.relationship.activated')
    API-->>UI: 200 OK (Relationship Restored to Active)
```

---

## 8. Sequence Diagram 6: Emergency Safeguarding Escalation & Administrative Lockdown

When an acute safeguarding risk is detected in intake answers or sessions, administrative lockdown is enforced.

```mermaid
sequenceDiagram
    autonumber
    actor Clinician
    actor SafeguardingLead as Safeguarding Officer
    participant API as Clinical API
    participant Safeguard as Safeguarding Module (Group F)
    participant DB as PostgreSQL Database
    participant Storage as Cloudflare R2
    participant Outbox as outbox_events

    Clinician->>API: 1. Flag Intake or Session with "Immediate Harm" Risk
    API->>Safeguard: POST /api/v1/safeguarding/cases (risk_level='immediate_harm', narrative)
    
    Safeguard->>DB: INSERT INTO safeguarding_cases (isolated via RESTRICTIVE RLS)
    Safeguard->>DB: INSERT INTO data_retention_holds (hold_type='safeguarding_hold')
    Note over DB: Statutory hold locks records against GDPR/DPA erasure
    
    Safeguard->>Outbox: INSERT INTO outbox_events (event_type='psychhub.safeguarding.alert_raised')
    Outbox-->>SafeguardingLead: HIGH-PRIORITY SMS & Email Alert (Bypasses Quiet Hours)

    SafeguardingLead->>API: 2. Issue Administrative Quarantine on Relationship
    API->>DB: UPDATE client_professional_relationships SET status='paused', updated_at=NOW()
    API->>DB: Revoke pending booking reservations
    Note over DB: All general support agents & admins receive 0 rows upon querying safeguarding records
    API-->>Clinician: Emergency protocol initiated; on-call safeguarding lead assigned
```

---

## 9. Exhaustive State Transition Matrix

The table below provides the authoritative rules governing every valid state transition for `ClientProfessionalRelationship`.

```
┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│                                       EXHAUSTIVE RELATIONSHIP STATE TRANSITION MATRIX                                                  │
├───────┬──────────────┬──────────────┬──────────────────────────┬──────────────┬────────────────────────────────┬───────────────────────┤
│ ID    │ Source State │ Target State │ Trigger Event            │ Actor Role   │ Preconditions / Guards         │ Emitted Outbox Event  │
├───────┼──────────────┼──────────────┼──────────────────────────┼──────────────┼────────────────────────────────┼───────────────────────┤
│ T-01  │ [*] (None)   │ pending      │ relationship.initiated   │ client,      │ Client account is active; pro  │ psychhub.clinical.    │
│       │              │              │                          │ system       │ profile published & authorized;│ relationship.initiated│
│       │              │              │                          │              │ no active rel exists.          │                       │
├───────┼──────────────┼──────────────┼──────────────────────────┼──────────────┼────────────────────────────────┼───────────────────────┤
│ T-02  │ pending      │ active       │ relationship.accepted    │ professional,│ Pro explicitly accepts (Opt 4) │ psychhub.clinical.    │
│       │              │              │                          │ system       │ OR direct book auto-confirm.   │ relationship.activated│
│       │              │              │                          │              │ Mandatory consents active.     │                       │
├───────┼──────────────┼──────────────┼──────────────────────────┼──────────────┼────────────────────────────────┼───────────────────────┤
│ T-03  │ pending      │ terminated   │ relationship.rejected    │ professional │ Pro rejects clinical triage or │ psychhub.clinical.    │
│       │              │              │                          │              │ scope of practice mismatch.    │ relationship.rejected │
├───────┼──────────────┼──────────────┼──────────────────────────┼──────────────┼────────────────────────────────┼───────────────────────┤
│ T-04  │ pending      │ terminated   │ relationship.withdrawn   │ client       │ Client cancels onboarding      │ psychhub.clinical.    │
│       │              │              │                          │              │ request before acceptance.     │ relationship.withdrawn│
├───────┼──────────────┼──────────────┼──────────────────────────┼──────────────┼────────────────────────────────┼───────────────────────┤
│ T-05  │ pending      │ terminated   │ relationship.timeout     │ system       │ 14 days elapsed without triage │ psychhub.clinical.    │
│       │              │              │                          │              │ review or booking payment.     │ relationship.expired  │
├───────┼──────────────┼──────────────┼──────────────────────────┼──────────────┼────────────────────────────────┼───────────────────────┤
│ T-06  │ active       │ paused       │ relationship.paused      │ client,      │ No live session actively in    │ psychhub.clinical.    │
│       │              │              │                          │ professional │ progress; reason provided.     │ relationship.paused   │
├───────┼──────────────┼──────────────┼──────────────────────────┼──────────────┼────────────────────────────────┼───────────────────────┤
│ T-07  │ paused       │ active       │ relationship.resumed     │ client,      │ Pausing condition resolved;    │ psychhub.clinical.    │
│       │              │              │                          │ professional │ both accounts remain active.   │ relationship.resumed  │
├───────┼──────────────┼──────────────┼──────────────────────────┼──────────────┼────────────────────────────────┼───────────────────────┤
│ T-08  │ active       │ terminated   │ relationship.closed      │ professional,│ Clinical discharge completed   │ psychhub.clinical.    │
│       │              │              │                          │ client, admin│ OR mutual agreement reached.   │ relationship.closed   │
├───────┼──────────────┼──────────────┼──────────────────────────┼──────────────┼────────────────────────────────┼───────────────────────┤
│ T-09  │ paused       │ terminated   │ relationship.closed      │ professional,│ Extended pause converted to    │ psychhub.clinical.    │
│       │              │              │                          │ client, admin│ permanent discharge.           │ relationship.closed   │
├───────┼──────────────┼──────────────┼──────────────────────────┼──────────────┼────────────────────────────────┼───────────────────────┤
│ T-10  │ terminated   │ pending      │ relationship.reopen_req  │ client       │ >= 30 days since closure;      │ psychhub.clinical.    │
│       │              │              │                          │              │ consents re-verified.          │ rel.reopen_requested  │
├───────┼──────────────┼──────────────┼──────────────────────────┼──────────────┼────────────────────────────────┼───────────────────────┤
│ T-11  │ pending      │ active       │ relationship.reopen_acc  │ professional │ Clinician approves             │ psychhub.clinical.    │
│       │ (reopened)   │              │                          │              │ re-engagement request.         │ relationship.activated│
├───────┼──────────────┼──────────────┼──────────────────────────┼──────────────┼────────────────────────────────┼───────────────────────┤
│ T-12  │ active       │ paused       │ safeguarding.quarantine  │ safeguarding_│ Immediate safeguarding risk    │ psychhub.safeguarding.│
│       │              │              │                          │ officer      │ requires relationship freeze.  │ case_quarantined      │
└───────┴──────────────┴──────────────┴──────────────────────────┴──────────────┴────────────────────────────────┴───────────────────────┘
```

---

## 10. Concurrency Controls & Rollback Guarantees

1. **Optimistic Locking via Timestamps**: Updates to `client_professional_relationships` check `updated_at`. Concurrent state mutations trigger an automatic refresh and re-evaluation to prevent race condition overrides.
2. **Transactional Outbox Atomic Commit**: State transitions and their associated `outbox_events` are committed inside a single database transaction (`session.commit()`). If writing the outbox event fails, the relationship status update rolls back simultaneously.
3. **Fail-Secure Default**: If an unhandled exception occurs during acceptance or pausing, the relationship remains in its prior state with zero half-applied mutations.

---

## 11. Mandatory Anti-Scope Compliance Verification

| Restriction | Engineering Guarantee |
| :--- | :--- |
| **NO Full EHR Functionality** | The state machine governs administrative engagement only; no clinical diagnostic state or insurance billing states exist. |
| **NO Psychotherapy Notes** | Transition side effects store only administrative discharge notes and attendance summaries; process notes are prohibited. |
| **NO Guardian Accounts / Dashboards** | All transitions are authorized strictly by direct `client` or `professional` users; zero proxy or guardian actors exist. |
| **NO Programme-Purchase Relationship Creation** | Programme purchase events NEVER trigger transition `T-01` or create relationships. |

---
**End of Specification: Deliverable 4 (`therapist_client_relationship_lifecycle_diagram.md`)**
