# PsychHub Phase 6 Wave 1 Group D: Domain Requirements & Boundary Analysis Report

**Document Identifier:** `ANALYSIS-BE-WS07-WS08-WS09-SURVEY-D3`  
**Author:** Explorer D-Survey-3 (Group D Domain Requirements & Boundary Explorer)  
**Governing Workstreams:** BE-WS07 (Therapist-Client Relationships & Engagement), BE-WS08 (Availability, Scheduling & Unified Booking), BE-WS09 (Live Sessions, Jitsi & Recording)  
**Target Milestone:** Wave 1 Survey & Consolidated Specification Architecture  
**Working Directory:** `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_survey_d3`  
**Classification:** Internal Technical Architecture & Requirements Synthesis  

---

## 1. Executive Summary & Domain Scope

The PsychHub digital mental health and wellness platform provides professional psychological support, licensed teletherapy consultations, structured psychoeducational programmes, and clinical engagement across East Africa (operating primarily under Kenyan regulatory frameworks including the Kenya Data Protection Act 2019 and KMPDC clinical standards).

Group D oversees the core clinical and engagement operational capabilities of the platform, structured into three primary workstreams:
1. **BE-WS07 — Therapist-Client Relationships & Engagement**: Governs the legal and clinical boundary of professional-client engagement, versioned informed consent, dynamic clinical intake questionnaires, high-level administrative session summaries, client objectives, and shared psychoeducational resources.
2. **BE-WS08 — Availability, Scheduling & Unified Booking**: Governs professional availability management, calendar buffers, overrides, a unified booking engine supporting both direct booking and booking request negotiations, and PostgreSQL-enforced concurrency guarantees preventing double-booking.
3. **BE-WS09 — Live Sessions, Jitsi Telehealth & Recording**: Governs real-time video consultation sessions, Jitsi Meet JWT provisioning, role authorization, headless Jibri recording orchestration, Cloudflare R2 zero-binary storage integration, and an explicit 4-tier consent model.

This investigation establishes the definitive requirements, domain boundaries, state machines, and architectural blueprint across all **17 mandatory deliverables** for `docs/specifications/wave1_group_d/`.

```mermaid
graph TD
    subgraph Group_D_Functional_Domains["Group D Domain Architecture"]
        WS07["BE-WS07: Therapist-Client Relationships<br/>• Relationship State Machine (5 States)<br/>• Unfinalized Creation Trigger Options<br/>• Dynamic Intake Forms & Versioned Consent<br/>• Administrative Session Summaries & Objectives<br/>• Strict Boundary: NO EHR, NO Notes, NO Guardians"]
        WS08["BE-WS08: Availability & Unified Booking<br/>• Working Hours, Buffers & Overrides<br/>• Unified Engine (Direct Booking + Requests)<br/>• Slot Reservation State Machine<br/>• PostgreSQL GiST Exclusion Constraint<br/>• Strict Isolation: Booking != Payment != Session"]
        WS09["BE-WS09: Live Sessions & Recording<br/>• Session Lifecycle (6 States)<br/>• Jitsi Room Provisioning & JWT Auth<br/>• 4-Tier Consent Model (Dual-Party)<br/>• Headless Jibri Recording Orchestration<br/>• Zero-Binary Cloudflare R2 Integration"]
    end

    subgraph Upstream_Downstream_Integrations["Inter-Group Integration Boundaries"]
        GA["Group A: Core Infrastructure<br/>(DB Pool, R2 Adapter, RFC 7807 Errors, Outbox)"]
        GB["Group B: Identity & Profiles<br/>(Users, Roles, Professional Profiles, Auth)"]
        GE["Group E: Finance & Payments<br/>(Financial Obligations, M-Pesa Callbacks, Refunds)"]
        GF["Group F: Governance & Operations<br/>(Notifications, Audit Events, Sensitive Logs, Safeguarding)"]
        GG["Group G: QA & Verification<br/>(PostgreSQL Concurrency Tests, Exclusion Verification)"]
    end

    WS07 --> GA
    WS07 --> GB
    WS07 --> GF
    WS08 --> GE
    WS08 --> GG
    WS09 --> GA
    WS09 --> GF
```

---

## 2. BE-WS07: Therapist-Client Relationships & Engagement Architecture

### 2.1 Relationship Lifecycle & State Machine Transitions

In PsychHub, a therapeutic engagement between an individual client user and a licensed professional practitioner is represented by the `ClientProfessionalRelationship` entity (table `client_professional_relationships` in `psychhub_db.models.engagements`).

The relationship lifecycle must be strictly decoupled from individual transactional bookings. A single relationship may span months or years and encompass dozens of distinct bookings, intake forms, and session summaries.

```mermaid
stateDiagram-v2
    [*] --> Draft_Pending: Initiation Event (Trigger Strategy)
    Draft_Pending --> Active: Mutual Acceptance / Verified Fulfillment
    Draft_Pending --> Terminated_Closed: Declined / Withdrawn / Expired

    Active --> Paused: Temporary Inactivity / Client or Pro Pause
    Paused --> Active: Resume Care / Re-activation
    Paused --> Terminated_Closed: Formal Discharge / Mutual Termination

    Active --> Terminated_Closed: Discharge / Mutual Closure / Safeguarding Revocation
    Terminated_Closed --> Reopened: Re-engagement Request + Consent Refresh
    Reopened --> Active: Professional Acceptance
```

#### Detailed State Definitions:
1. **`draft` / `pending`**:
   - Relationship record instantiated but not yet legally or clinically active.
   - Clinical intake forms may be submitted by client; scheduling may be proposed.
   - Formal consultation cannot take place; no clinical session summaries can be authored.
2. **`active`**:
   - The authoritative therapeutic bond is active. Timestamp `established_at` is populated.
   - Client can book services with the professional without re-onboarding.
   - Professional can review submitted intake forms, record session summaries, define client objectives, and share resources.
3. **`paused`**:
   - Temporary suspension of active care (e.g., client travelling, planned medical break, therapist sabbatical).
   - Prevents new booking reservations unless unpaused.
   - Historical records, prior session summaries, and completed intakes remain accessible read-only to both parties.
4. **`closed` / `terminated`**:
   - The therapeutic engagement has formally terminated (discharge completed, client achieved goals, referral to external specialist, or administrative closure).
   - Timestamp `terminated_at` is populated.
   - Client cannot book new sessions under this relationship. Historical summaries remain archived in accordance with statutory retention policies.
5. **`reopened`**:
   - Client seeks to re-engage with a former therapist after closure.
   - Requires verification of mandatory consent versions (`ConsentRecord`) and dynamic intake refresh if the previous intake exceeds clinical validity windows (e.g. > 6 months).

---

### 2.2 Unfinalized Relationship-Creation Trigger: Comparative Analysis & Tradeoff Matrix

A critical design requirement is that the **relationship-creation trigger** remains unfinalized in the codebase and must be evaluated systematically across concrete architectural options, detailing tradeoffs, legal/clinical implications, and the required governance approval pathway.

#### Architectural Options:

| Option | Trigger Mechanism | When `ClientProfessionalRelationship` is Created | Clinical & Legal Implications | User Experience (UX) | Recommendation & Viability |
|---|---|---|---|---|---|
| **Option 1: Upfront Onboarding Creation** | Client selects a professional from directory and clicks "Start Engagement" before booking. | Immediately upon client selection in directory. | **High Risk**: Creates a legal "duty of care" before therapist has reviewed client needs or availability; leaves ghost/abandoned relationships if client never books. | Low friction upfront, but high confusion if therapist is unavailable. | **Rejected**: Premature clinical obligation; creates orphan database records. |
| **Option 2: Booking-Time Creation (Pending)** | Client initiates a booking request or reserves a slot for a consultation. | Created in `draft`/`pending` status upon slot reservation or request creation. | **Moderate**: Clear intent to consult; no duty of care established until accepted/confirmed; ties relationship to a concrete interaction. | Natural flow: booking and relationship initiation occur together. | **Strong Candidate**: Clean operational coupling while maintaining distinct entity lifecycles. |
| **Option 3: Post-Payment Fulfillment Creation** | Payment allocation is confirmed by Group E (`payment.fulfilled` domain event). | Created directly in `active` status upon verified financial settlement. | **Commercial Alignment**: Prevents non-paying spam; guarantees client commitment. **Clinical Conflict**: Treats clinical care as purely transactional; does not allow therapist vetting before payment. | Friction: Client pays before therapist confirms clinical suitability. | **Viable for Direct Booking Only**; unsuited for specialized clinical intake where therapist must triage first. |
| **Option 4: Manual Therapist Acceptance Gate (Dual-Step)** | Client submits intake/request; relationship created in `pending`; therapist reviews and explicitly clicks "Accept Client". | Created in `pending` on request; transitions to `active` only upon therapist review and acceptance. | **Optimal Clinical Compliance**: Fully aligns with medical ethics (KMPDC / KPA). Therapist assesses scope of practice before establishing therapeutic relationship; eliminates unauthorized clinical liability. | Adds asynchronous review step, but guarantees high clinical safety and suitability. | **Recommended Architectural Baseline**: Supports both direct booking (auto-accept if instant book enabled) and clinical triage. |

#### Required Governance Approval Pathway:
- **Decision Authority**: Chief Foundation Architect (Agent 00) and Clinical Governance Lead (Agent D00).
- **Formal Record**: Logged as Decision Item `DEC-D-01` in Deliverable 16 (`16_Unresolved_Decision_Register.md`).
- **Implementation Strategy**: Group D must implement an abstract, strategy-pattern trigger interface (`IRelationshipTriggerStrategy`) that allows runtime or configuration-based switching between Option 2, Option 3, and Option 4 without breaking schema integrity or API contracts.

---

### 2.3 Authorization Boundaries & Role-Based Access Scopes

Access control across therapist-client artifacts must enforce strict horizontal and vertical privilege segregation:

```
┌───────────────────────────┬──────────────┬──────────────┬────────────────┬───────────────────────────┐
│ Resource / Artifact       │ Client       │ Professional │ Admin/Support  │ Safeguarding Officer      │
├───────────────────────────┼──────────────┼──────────────┼────────────────┼───────────────────────────┤
│ Intake Submissions        │ Owner (R/W*) │ Assigned (R) │ PROHIBITED (X) │ Break-Glass View Only (R) │
│ Administrative Summaries  │ Shared (R)   │ Author (R/W) │ PROHIBITED (X) │ Audit/Safeguarding Log (R)│
│ Client Objectives         │ Co-owner (R) │ Assigned(R/W)│ PROHIBITED (X) │ PROHIBITED (X)            │
│ Follow-Up Activities      │ Assignee(R/W)│ Author (R/W) │ PROHIBITED (X) │ PROHIBITED (X)            │
│ Shared Resources          │ Recipient (R)│ Sharer (R/W) │ Metadata (R)   │ Metadata (R)              │
│ Engagement History        │ Self (R)     │ Self (R)     │ Audit (R)      │ Incident (R)              │
└───────────────────────────┴──────────────┴──────────────┴────────────────┴───────────────────────────┘
* R/W* for Client on Intake Submissions applies only while status is 'draft'. Once 'submitted', it is strictly Read-Only.
```

- **PostgreSQL RLS Enforcement**: Group D relies on Group A's database session RLS GUC context (`app.current_user_id`, `app.current_role`). Cross-client data access attempts are rejected directly at the database engine level.
- **Sensitive Access Logging**: Any read or export of `intake_submissions` or clinical summaries logs a synchronous entry to `sensitive_access_events` with `target_data_domain = 'intake'`.

---

### 2.4 Intake Forms, Submissions, Dynamic Schemas & Versioned Consent

#### Dynamic Intake Forms:
The database models `IntakeForm`, `IntakeQuestion`, `IntakeSubmission`, and `IntakeResponse` (defined in `psychhub_db.models.engagements`) provide a flexible, schema-driven questionnaire engine:
- Supported `question_type` values: `text`, `multiline_text`, `single_choice`, `multiple_choice`, `likert_scale`, `date`, `numeric`.
- Options for choice types are stored as serialized JSON arrays in `options`.
- Submissions transition through: `draft` $\rightarrow$ `submitted` $\rightarrow$ `reviewed`.
- `uq_intake_resp_sub_q` unique constraint ensures an intake submission contains exactly one response per question.

#### Versioned Consent Architecture:
Mental health services mandate explicit, informed, and versioned consent under the Kenya Data Protection Act 2019 and telemedicine ethical guidelines:
- Entities: `ConsentType`, `ConsentVersion`, `ConsentRecord`.
- Canonical Consent Types:
  1. `terms_of_service` (Mandatory, platform-wide)
  2. `privacy_policy` (Mandatory, DPA compliance)
  3. `telehealth_informed_consent` (Mandatory before joining video consultations)
  4. `session_recording_consent` (Optional, explicit dual-party requirement)
  5. `data_sharing_consent` (Optional, anonymized research)
- Immutability: When a new `ConsentVersion` is published, existing `ConsentRecord` entries remain untouched. Users must accept the latest version before initiating new engagements. Each record captures `ip_address`, `user_agent`, `granted_at`, and optional `withdrawn_at`.

---

### 2.5 Client Objectives, Session Summaries, Follow-up Activities & Shared Resources

1. **Client Objectives**:
   - Structured goals established collaboratively during consultations (e.g. "Anxiety management techniques", "Sleep hygiene routine").
   - Tracked with attributes: `title`, `description`, `target_date`, `status` (`in_progress`, `achieved`, `discontinued`), and `milestones`.
2. **Session Summaries**:
   - High-level administrative summaries created post-session by the therapist.
   - Purpose: Record attendance, general discussion topics, agreed homework, and next appointment recommendations.
   - Visibility: Explicitly shared with the client to encourage engagement and therapeutic transparency.
3. **Follow-up Activities & Homework**:
   - Actionable tasks assigned to the client between sessions (e.g. journaling, mood tracking, breathing exercises).
   - Client can update completion status and personal reflections.
4. **Shared Resources**:
   - Curated psychoeducational articles, worksheets, and audio guides linked from the platform's `resources` catalogue (table `resources` in `psychhub_db.models.marketplace`) and shared securely within the engagement scope.

---

### 2.6 Mandatory Domain Boundaries (No EHR, No Psychotherapy Notes, No Guardians)

To comply with the 8 mandatory project restrictions and avoid regulatory overreach during Wave 1:
1. **NO Full EHR Functionality**:
   - PsychHub is a digital wellness and teletherapy engagement platform, NOT an Electronic Health Record (EHR) system.
   - Explicitly prohibited: ICD-10 or DSM-5 diagnostic coding, electronic medical prescription authoring, pharmacy integrations, medical insurance clearinghouse billing (EDI 837/835), lab order requisitions.
2. **NO Psychotherapy Notes**:
   - Under international clinical privacy standards (e.g. HIPAA §164.501, KMPDC ethics), detailed "psychotherapy process notes" (therapist's personal private notes recording intimate interpretations or hypotheses) carry unique liability and must NOT be stored in the shared cloud database.
   - PsychHub stores ONLY administrative session summaries and structured client objectives.
3. **NO Guardian Accounts or Guardian Dashboards**:
   - The platform supports only direct, individual user accounts (`client` and `professional`).
   - Guardian accounts, parent-child linking dashboards, proxy logins, and dependent profiles are strictly OUT OF SCOPE. All minors or dependent workflows are prohibited from platform self-service.

---

## 3. BE-WS08: Availability, Scheduling & Unified Booking Architecture

### 3.1 Professional Services, Working Hours, Availability Rules, Buffers & Overrides

1. **Professional Services**:
   - Model: `ProfessionalService` (table `professional_services` in `psychhub_db.models.professionals`).
   - Attributes: `title`, `service_type` (e.g. `individual_therapy`, `couples_therapy`, `consultation`), `duration_minutes` (e.g. 50, 60), `price`, `currency` (default `KES`), `is_active`.
2. **Weekly Recurring Working Hours**:
   - Weekly template defining professional availability per day of week (Monday through Sunday), start time, and end time.
   - Timezone Handling: All user interfaces display local professional time (default `Africa/Nairobi`), but all database storage, interval calculations, and exclusion constraints operate exclusively in UTC `TIMESTAMPTZ`.
3. **Session Buffers**:
   - Pre-session and post-session transition buffers (e.g. 10 or 15 minutes).
   - Slot computation algorithms automatically append buffer duration to consultation duration to ensure consecutive bookings do not overlap or induce clinician fatigue.
4. **Availability Overrides**:
   - Specific calendar blockouts: holidays, vacations, medical leaves, or bespoke availability slots that override weekly recurring templates.

---

### 3.2 Unified Booking Engine: Direct Booking and Booking Requests

The booking engine unifies two operational flows within a single, cohesive architectural model:
- **Direct Booking**: Instant slot booking where the professional has enabled direct scheduling for the service.
- **Booking Requests**: Asynchronous request flow where the client proposes a time, and the professional can accept, reject, or offer alternative times.

```mermaid
graph TD
    subgraph Client_Flow["Client Initiated Action"]
        Browse["Browse Professional Availability"]
        Choice{"Booking Type"}
        Browse --> Choice
        Choice -- "Direct Booking" --> DirectReserve["Reserve Slot (15-min Hold)<br/>Status: reserved"]
        Choice -- "Booking Request" --> ReqCreate["Create Booking Request<br/>Status: pending_approval"]
    end

    subgraph Direct_Engine["Direct Booking Path"]
        DirectReserve --> ExclCheck1{"PostgreSQL GiST Check<br/>ex_slot_reservations_no_overlap"}
        ExclCheck1 -- Conflict (23P01) --> FailConflict["409 Conflict: Slot Taken<br/>Suggest Alternatives"]
        ExclCheck1 -- Success --> PayOblig["Create Financial Obligation (Group E)<br/>Awaiting Payment"]
        PayOblig --> PayFulfilled{"payment.fulfilled?"}
        PayFulfilled -- Yes (Within 15 min) --> ConfirmDirect["Confirm Booking<br/>Status: confirmed<br/>Create Session"]
        PayFulfilled -- No (Expired) --> ExpireSlot["Expire Reservation<br/>Release Slot"]
    end

    subgraph Request_Engine["Booking Request Negotiation Path"]
        ReqCreate --> ProAction{"Professional Review"}
        ProAction -- "Accept" --> ProAccept["Approve Request<br/>Reserve Slot (15-min Hold)"]
        ProAction -- "Reject" --> ProReject["Reject Request<br/>Status: rejected"]
        ProAction -- "Propose Alternative" --> ProCounter["Counter Proposal<br/>Status: counter_proposed"]

        ProAccept --> PayObligReq["Generate Obligation (Group E)"]
        PayObligReq --> ConfirmDirect

        ProCounter --> ClientAction{"Client Review Counter"}
        ClientAction -- "Accept" --> ProAccept
        ClientAction -- "Decline" --> ProReject
    end
```

---

### 3.3 Slot Reservation State Machine, Negotiations & Time Proposals

#### Slot Reservation Lifecycle (`slot_reservations`):
- `reserved`: The time interval $[start\_time, end\_time)$ is temporarily held. Guarded by exclusion constraint. Has `expires_at` timestamp (default 15 minutes).
- `confirmed`: Payment verified or professional accepted. Permanent booking confirmed. Guarded by exclusion constraint.
- `released`: Cancelled voluntarily before expiration. Releases the GiST interval.
- `expired`: Background worker detected `expires_at < NOW()`. Releases the GiST interval.

#### Booking State Machine (`bookings`):
```
[pending_approval] ──(pro accepts)──> [approved] ──(payment fulfilled)──> [confirmed] ──(session ends)──> [completed]
       │                                     │                                 │
       ├──(pro rejects)──> [rejected]        └──(payment expires)──> [cancelled]├──(client cancels)──> [cancelled]
       │                                                                       └──(pro cancels)──> [cancelled]
       └──(pro counters)─> [counter_proposed] ──(client accepts)──> [approved]
                                 │
                                 └──(client declines)──> [rejected]
```

---

### 3.4 Concurrency Design: Phase 5 PostgreSQL Exclusion Constraint

Double-booking prevention is enforced at the PostgreSQL database engine level using the Phase 5 `btree_gist` exclusion constraint defined in `database/alembic/versions/031e6e8c762e_initial_schema.py`:

```sql
ALTER TABLE slot_reservations
ADD CONSTRAINT ex_slot_reservations_no_overlap
EXCLUDE USING gist (
    professional_profile_id WITH =,
    tstzrange(start_time, end_time) WITH &&
)
WHERE (status IN ('reserved', 'confirmed'));
```

#### Key Technical Invariants:
1. **Mathematical Half-Open Intervals**: Uses `tstzrange` with default half-open intervals $[start, end)$. Back-to-back appointments (e.g. $[10:00, 11:00)$ and $[11:00, 12:00)$) do NOT conflict.
2. **Partial Index Predicate**: The `WHERE (status IN ('reserved', 'confirmed'))` clause ensures that when a reservation transitions to `released` or `expired`, the schedule window is immediately liberated without requiring row deletion.
3. **Database Exception Mapping**:
   - PostgreSQL error code: `23P01` (`exclusion_violation`).
   - Group A / Group D exception handler catches `23P01` and raises `SlotUnavailableConflictException`.
   - Serialized as RFC 7807 problem details: HTTP `409 Conflict`, code `ERR_SLOT_ALREADY_RESERVED`, with metadata recommending the next three adjacent available slots.

---

### 3.5 Rescheduling, Cancellation Windows & No-Show Handling Hooks

To adhere strictly to the restriction against inventing business policies, Group D specifies the **technical mechanisms and configuration hooks** while leaving policy constants configurable:
1. **Rescheduling Mechanism**:
   - Atomic two-phase operation: Client selects new target slot $\rightarrow$ new `SlotReservation` created $\rightarrow$ original booking rescheduled $\rightarrow$ original slot reservation updated to `released`.
   - If new slot conflicts, transaction rolls back; original reservation remains intact.
2. **Cancellation Windows**:
   - Supported via configurable policy hooks (`cancellation_cutoff_hours`, e.g. 24h).
   - If cancelled within allowed window: booking status updated to `cancelled`, slot reservation released, domain event `booking.cancelled` emitted with `eligibility: full_refund`.
   - If cancelled past cutoff window: domain event emitted with `eligibility: late_cancellation_fee`. Group E handles all ledger postings.
3. **No-Show Handling Hooks**:
   - At session conclusion, therapist or system records attendance status: `attended`, `client_no_show`, `professional_no_show`.
   - Emits domain event `booking.no_show_recorded`. Group E processes forfeiture or compensation according to platform finance rules.

---

### 3.6 Strict Lifecycle Isolation: Booking != Payment != Session

Merging booking, payment, and session states creates severe coupling and distributed race conditions. PsychHub enforces strict isolation across three distinct state engines:

```
┌─────────────────────────────────────────────────────────────────────────────────────────────────┐
│                                  LIFECYCLE ISOLATION ARCHITECTURE                               │
├───────────────────────────────┬───────────────────────────────┬─────────────────────────────────┤
│ 1. BOOKING LIFECYCLE          │ 2. PAYMENT LIFECYCLE (GROUP E)│ 3. SESSION LIFECYCLE            │
│ (Entity: Booking)             │ (Entity: FinancialObligation) │ (Entity: SessionModel)          │
├───────────────────────────────┼───────────────────────────────┼─────────────────────────────────┤
│ - requested                   │ - pending                     │ - scheduled                     │
│ - approved                    │ - partially_paid              │ - waiting_room                  │
│ - reserved (slot hold)        │ - paid                        │ - active                        │
│ - confirmed                   │ - cancelled                   │ - completed                     │
│ - cancelled                   │ - waived                      │ - failed                        │
│ - completed                   │                               │ - cancelled                     │
└───────────────────────────────┴───────────────────────────────┴─────────────────────────────────┘
```

#### Communication Boundary:
- Communication between lifecycles occurs **exclusively via asynchronous domain events** relayed through the Outbox pattern.
- A payment failure (`payment.failed`) does NOT delete the booking record; it transitions the slot reservation to `expired` and booking to `cancelled`.
- A session technical dropout does NOT refund payment directly; it transitions session to `failed`, triggering a review event for administrative or refund assessment.

---

## 4. BE-WS09: Live Telehealth Sessions, Jitsi Provisioning & Recording Orchestration

### 4.1 Session Lifecycle & State Machine

Live video consultations are modeled by `SessionModel` (table `sessions` in `psychhub_db.models.bookings`).

```mermaid
stateDiagram-v2
    [*] --> Scheduled: Booking Confirmed
    Scheduled --> WaitingRoom: Participant Enters Room Window (T - 10m)
    WaitingRoom --> Active: Both Participants Connected (Consultation Begins)
    Scheduled --> Cancelled: Booking Cancelled Prior to Meeting

    Active --> Completed: Normal Session End (Actual Times Recorded)
    Active --> Failed: Critical Network Collapse / Technical Disconnect
    WaitingRoom --> Cancelled: No-show / Timeout Past Window
```

#### Session Status Definitions:
- `scheduled`: Session record generated upon confirmed booking.
- `waiting_room`: Participant has accessed the pre-meeting staging area (join window open 10 minutes prior to `start_time`).
- `active`: Both therapist and client authenticated and present in Jitsi room; `actual_start` timestamp logged.
- `completed`: Meeting concluded normally; `actual_end` timestamp logged.
- `failed`: Terminal failure due to platform outage, severe WebRTC transport collapse, or unresolvable connection failure.
- `cancelled`: Session aborted prior to commencement due to booking cancellation.

---

### 4.2 Jitsi Meeting Provisioning, Room Naming Schema & JWT Token Generation

1. **Room Naming Schema**:
   - Room names must be cryptographically random, collision-resistant, and non-enumerable to prevent brute-force room hopping.
   - Schema: `psychhub-session-{session_id}-{uuid4_hex_12}`.
   - Example: `psychhub-session-9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d-a7f8e3c12b4d`.
2. **Jitsi JWT Token Architecture**:
   - Authentication to the self-hosted Jitsi Meet cluster uses signed JWTs (RS256 with private key, or HS256 secret shared between backend and Jitsi).
   - Standard Jitsi Claims Payload:
     ```json
     {
       "iss": "psychhub-api",
       "aud": "jitsi-meet",
       "sub": "meet.psychhub.co.ke",
       "room": "psychhub-session-9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d-a7f8e3c12b4d",
       "nbf": 1794326400,
       "exp": 1794333600,
       "context": {
         "user": {
           "id": "u-4a2e-9c76-5d7d965e3b52",
           "name": "Dr. Jane Kamau",
           "email": "jane.kamau@psychhub.co.ke",
           "avatar": "https://media.psychhub.co.ke/avatars/pro_1.png"
         },
         "features": {
           "recording": false,
           "livestreaming": false,
           "screen-sharing": true
         }
       },
       "moderator": true
     }
     ```
3. **Participant Validation & Role Mapping**:
   - Only the assigned `professional_user_id` and `client_user_id` from `SessionModel` are permitted to receive join tokens.
   - `moderator: true` is granted strictly to the therapist (`professional_user_id`).
   - `moderator: false` is assigned to the client (`client_user_id`).
   - Third-party injection or unauthorized eavesdropping is strictly blocked.

---

### 4.3 4-Tier Explicit Consent Model & Dual-Party Recording Architecture

Recording video consultations of sensitive psychotherapy sessions represents the highest category of privacy risk. Group D enforces a **mandatory 4-tier consent model**:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        THE 4-TIER RECORDING CONSENT MODEL                              │
├──────────────┬─────────────────────────────┬───────────────────────────────────────────┤
│ Permission   │ Scope & Purpose             │ Governance & Dual-Party Rule              │
├──────────────┼─────────────────────────────┼───────────────────────────────────────────┤
│ Tier 1       │ Consent to Participate      │ Mandatory prior to entering Jitsi session.│
│              │ (Telehealth Consent)        │ Handled via versioned Telehealth Consent. │
├──────────────┼─────────────────────────────┼───────────────────────────────────────────┤
│ Tier 2       │ Consent to Record           │ DUAL CONSENT MANDATORY: Both the Client   │
│              │ (Capture Video/Audio Stream)│ AND the Professional must independently   │
│              │                             │ grant consent. Default is DISABLED.       │
├──────────────┼─────────────────────────────┼───────────────────────────────────────────┤
│ Tier 3       │ Consent to Access Recording │ Explicit permission to stream/view the    │
│              │ (Stream / Playback)         │ recording post-session. Can be revoked.   │
├──────────────┼─────────────────────────────┼───────────────────────────────────────────┤
│ Tier 4       │ Consent to Download         │ Independent secondary permission allowing │
│              │ (Local Export / File Save)  │ file download. Separate from streaming.   │
└──────────────┴─────────────────────────────┴───────────────────────────────────────────┘
```

#### Dual-Party Affirmative Invariant:
- Recording is **disabled by default** in all configurations.
- Jibri recording CANNOT be spawned unless both parties have granted Tier 2 consent.
- Enforced at the database level by PostgreSQL trigger `trg_check_recording_consent` on table `recordings` (defined in `031e6e8c762e_initial_schema.py`):
  ```sql
  CREATE OR REPLACE FUNCTION check_recording_consent_before_insert()
  RETURNS TRIGGER AS $$
  DECLARE
      v_consent_count INTEGER;
  BEGIN
      SELECT COUNT(*) INTO v_consent_count
      FROM recording_consents
      WHERE id = NEW.recording_consent_id AND decision = 'granted';

      IF v_consent_count = 0 THEN
          RAISE EXCEPTION 'Cannot create recording %: Valid granted recording consent % required', 
              NEW.id, NEW.recording_consent_id;
      END IF;
      RETURN NEW;
  END;
  $$ LANGUAGE plpgsql;
  ```

---

### 4.4 Jibri Recording Orchestration, Webhooks & Timeout Handling

```mermaid
sequenceDiagram
    autonumber
    participant Client as Client Browser
    participant Pro as Therapist Browser (Moderator)
    participant Jitsi as Jitsi Meet Bridge
    participant API as PsychHub Backend API
    participant Jibri as Jibri Recording Worker Pool
    participant R2 as Cloudflare R2 Private Bucket
    participant DB as PostgreSQL Database

    Note over Client,Pro: Both parties grant Tier 2 Consent
    Pro->>API: POST /sessions/{id}/recording/start
    API->>DB: Verify Dual Consent & Session Active
    API->>Jibri: Dispatch Start Command (Room Name, Token)
    Jibri->>Jitsi: Join Room as Hidden Recorder
    Jibri->>API: Webhook: recording_started
    API->>DB: Log recording status -> 'in_progress'
    API-->>Pro: 200 OK (Recording Indicator Active)

    Note over Client,Pro: Session Concludes
    Pro->>API: POST /sessions/{id}/recording/stop (or Room Empties)
    API->>Jibri: Dispatch Stop Command
    Jibri->>Jitsi: Leave Room & Finalize MP4
    Jibri->>API: Request Presigned Upload PUT URL
    API-->>Jibri: Presigned PUT (r2://.../recordings/...)
    Jibri->>R2: Stream Direct Binary Upload (SHA-256)
    Jibri->>API: Webhook: recording_completed (Metadata, Checksum, Duration)
    API->>DB: INSERT INTO recordings (Zero-Binary Metadata)
    API->>DB: Emit Sensitive Access Audit Log
```

#### Fault Tolerance & Timeout Protections:
- **Jibri Health Heartbeat**: Every 30 seconds, active Jibri instances post a heartbeat. If missed for 90 seconds, backend flags recording worker as unresponsive.
- **Session Overrun Timeout**: Hard cap of 90 minutes. If recording is not stopped manually, backend automatically issues a stop command to prevent disk exhaustion.

---

### 4.5 Private Cloudflare R2 Storage Integration & Zero-Binary Database Constraint

1. **Zero-Binary Mandate**:
   - PostgreSQL table `recordings` stores scalar metadata ONLY: `storage_ref`, `file_size_bytes`, `duration_seconds`, `mime_type` (`video/mp4`), `sha256_checksum`, `recording_status`.
   - Binary data (`BYTEA`) is strictly prohibited.
2. **Bucket Path Conventions**:
   - Bucket: `psychhub-production-media`
   - Key: `recordings/{session_id}/{recording_id}.mp4`
   - Complete URI: `r2://psychhub-production-media/recordings/{session_id}/{recording_id}.mp4`
3. **Presigned GET Access Control**:
   - Download or streaming URLs are cryptographically signed using Group A's `CloudflareR2StorageService`.
   - Max TTL: 15 minutes (900 seconds).
   - Access requires verifying Tier 3 (streaming) or Tier 4 (download) consent and active relationship.
   - Every GET URL request logs an entry to `sensitive_access_events` with `target_data_domain = 'recording'`.
4. **Retention, Deletion & Legal Hold Rules**:
   - Default lifecycle retention policy: 180 days (or as determined by clinical governance).
   - Purge process coordinates with Group F: before deleting an object from R2, backend queries `data_retention_holds`. If an active legal hold exists on the session or user, deletion is suspended.

---

### 4.6 Failure Tolerance & Session Integrity Invariant

**Core Domain Invariant**: *Recording failure MUST NOT automatically invalidate an otherwise completed session.*

If Jibri fails to launch, crashes mid-session, drops WebRTC frames, or fails during R2 upload:
1. The underlying clinical consultation is paramount: if the therapist and client engaged in therapeutic dialogue, the care was delivered.
2. `SessionModel.session_status` remains `completed`.
3. `RecordingMetadata.recording_status` transitions to `failed` with diagnostic error logging.
4. Professional earnings and financial obligations proceed normally (unless disputed by client).
5. A notification is dispatched to support/engineering to investigate Jibri cluster diagnostics.

---

## 5. Architectural Blueprint for the 17 Group D Deliverables

To guarantee **zero placeholder TODOs** across all 17 mandatory deliverables in `docs/specifications/wave1_group_d/`, each file is structured with complete, fully detailed technical specifications:

```
docs/specifications/wave1_group_d/
├── 01_BE_WS07_Therapist_Client_Engagement_Specification.md
├── 02_BE_WS08_Availability_Scheduling_Booking_Specification.md
├── 03_BE_WS09_Live_Sessions_Jitsi_Recording_Specification.md
├── 04_Therapist_Client_Relationship_Lifecycle_Diagram.md
├── 05_Intake_and_Consent_Architecture.md
├── 06_Booking_Lifecycle_Diagram.md
├── 07_Availability_and_Slot_Reservation_Architecture.md
├── 08_Jitsi_Meeting_Lifecycle_Diagram.md
├── 09_Jibri_Recording_Lifecycle_Diagram.md
├── 10_R2_Recording_Storage_Contract.md
├── 11_API_Endpoint_Catalogue.md
├── 12_Database_Entity_Mapping_to_Phase_5.md
├── 13_Authorization_and_Privacy_Matrix.md
├── 14_Concurrency_and_Idempotency_Test_Scenarios.md
├── 15_Failure_and_Recovery_Scenarios.md
├── 16_Unresolved_Decision_Register.md
└── 17_Acceptance_Criteria_and_Consolidated_Package.md
```

### Detailed Deliverable Breakdown:

#### Deliverable 01: `01_BE_WS07_Therapist_Client_Engagement_Specification.md`
- **Scope**: Full engineering specification for therapist-client relationships, dynamic intake questionnaires, informed consent, client objectives, session summaries, follow-up activities, and shared resources.
- **Key Sections**:
  1. System context & relationship domain boundaries.
  2. Data models & SQLAlchemy entity definitions (`ClientProfessionalRelationship`, `IntakeForm`, `IntakeQuestion`, `IntakeSubmission`, `IntakeResponse`, `ConsentType`, `ConsentVersion`, `ConsentRecord`).
  3. Dynamic schema validation engine for intake questions.
  4. Client objectives & milestone tracking.
  5. Administrative session summaries (co-viewing, non-EHR).
  6. Shared resource distribution.
  7. Kenyan Data Protection Act 2019 compliance & audit logging.

#### Deliverable 02: `02_BE_WS08_Availability_Scheduling_Booking_Specification.md`
- **Scope**: Full engineering specification for availability rules, working hours, unified booking engine (direct + request), slot reservation engine, and rescheduling/cancellation mechanisms.
- **Key Sections**:
  1. Professional service definition & pricing rules.
  2. Availability calendar engine (recurring hours, buffers, overrides).
  3. Unified booking architecture (state machines for direct booking vs booking requests).
  4. Negotiation protocol (accept, reject, counter-proposal).
  5. Concurrency control via PostgreSQL `btree_gist` exclusion constraint.
  6. Cancellation windows & no-show handling hooks (un-invented policies).
  7. Strict lifecycle isolation (Booking != Payment != Session).

#### Deliverable 03: `03_BE_WS09_Live_Sessions_Jitsi_Recording_Specification.md`
- **Scope**: Full engineering specification for Jitsi Meet telehealth sessions, JWT token provisioning, role authorization, headless Jibri recording, 4-tier consent model, Cloudflare R2 storage, and failure fault tolerance.
- **Key Sections**:
  1. Session lifecycle state machine (`scheduled` to `completed`/`failed`).
  2. Cryptographic room naming schema & Jitsi JWT generation.
  3. Participant validation & moderator role assignment.
  4. Explicit 4-tier consent model & dual-party requirement.
  5. Headless Jibri recording agent orchestration & webhook ingestion.
  6. Zero-binary Cloudflare R2 storage architecture & presigned URLs.
  7. Session integrity invariant (recording failure != session failure).

#### Deliverable 04: `04_Therapist_Client_Relationship_Lifecycle_Diagram.md`
- Complete Mermaid state diagrams and sequence flows for relationship transitions: `draft`/`pending` $\rightarrow$ `active` $\rightarrow$ `paused` $\rightarrow$ `closed` $\rightarrow$ `reopened`.
- State transition tables with triggers, preconditions, postconditions, and emitted domain events.

#### Deliverable 05: `05_Intake_and_Consent_Architecture.md`
- End-to-end architectural design for dynamic intake questionnaire rendering, JSON payload parsing, immutable consent versioning, and client goal tracking.
- Schema definitions, validation rules, and sensitive access logging sequences.

#### Deliverable 06: `06_Booking_Lifecycle_Diagram.md`
- Mermaid sequence and state diagrams contrasting the Direct Booking flow with the Booking Request Negotiation flow.
- Exact event triggers, timeout loops, and transition points across all states.

#### Deliverable 07: `07_Availability_and_Slot_Reservation_Architecture.md`
- Technical deep dive into slot calculation algorithms, buffer aggregation, time range interval algebra, and PostgreSQL GiST exclusion constraint mechanics.
- Step-by-step concurrency race resolution diagrams.

#### Deliverable 08: `08_Jitsi_Meeting_Lifecycle_Diagram.md`
- Architectural diagrams mapping client and professional browser connection flows, JWT issuance, Jitsi bridge signaling, waiting room polling, and session conclusion.

#### Deliverable 09: `09_Jibri_Recording_Lifecycle_Diagram.md`
- Detailed sequence diagram of Jibri recorder allocation, dual consent validation, room entry, stream capture, direct R2 upload, and metadata persistence.

#### Deliverable 10: `10_R2_Recording_Storage_Contract.md`
- Definitive Cloudflare R2 storage contract: bucket structure, S3 presigned URL generation, SSE-S3 encryption, zero-binary PostgreSQL schema mapping, and legal hold retention hooks.

#### Deliverable 11: `11_API_Endpoint_Catalogue.md`
- Complete RESTful API catalogue for Group D across `/api/v1/engagements`, `/api/v1/availability`, `/api/v1/bookings`, and `/api/v1/sessions`.
- Full request/response schemas, Pydantic validation models, auth scopes, query parameters, and RFC 7807 error envelopes.

#### Deliverable 12: `12_Database_Entity_Mapping_to_Phase_5.md`
- Explicit mapping matrix connecting all Group D entities to Phase 5 SQLAlchemy models in `psychhub_db` without duplicating ORM classes or altering schema migrations.

#### Deliverable 13: `13_Authorization_and_Privacy_Matrix.md`
- Exhaustive RBAC and relationship-scoped permission matrix across all 10 system roles and all Group D endpoints/resources, including RLS context rules and sensitive access audit requirements.

#### Deliverable 14: `14_Concurrency_and_Idempotency_Test_Scenarios.md`
- Production-grade concurrency test specifications: simultaneous slot reservation races, PostgreSQL `23P01` error handling, back-to-back half-open interval tests, idempotency key replay tests, and expired hold releases.

#### Deliverable 15: `15_Failure_and_Recovery_Scenarios.md`
- Failure analysis and recovery protocols: Jibri crash during active session, M-Pesa payment timeout during slot hold, client network disconnect, R2 upload timeout, and database reconnection recovery.

#### Deliverable 16: `16_Unresolved_Decision_Register.md`
- Authoritative register of all open domain decisions, spearheaded by Decision `DEC-D-01` (Relationship Creation Trigger Mechanism), detailing evaluated alternatives, clinical/legal tradeoffs, and required approval pathways.

#### Deliverable 17: `17_Acceptance_Criteria_and_Consolidated_Package.md`
- Master acceptance checklist covering all 17 deliverables, compliance with the 8 mandatory restrictions, zero-TODO verification, and consolidated summary for submission to Agent 00.

---

## 6. Cross-Group Integration & Dependency Contracts

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        CROSS-GROUP CONTRACT INTERFACE MAP                              │
├─────────┬──────────────────────┬───────────────────────────────────────────────────────┤
│ Group   │ Interface Type       │ Interaction Specification                             │
├─────────┼──────────────────────┼───────────────────────────────────────────────────────┤
│ Group A │ Database & Storage   │ • Consumes `get_db` and `get_rls_db` session provider.│
│         │ Infrastructure       │ • Cloudflare R2 adapter (`CloudflareR2StorageService`)│
│         │                      │ • RFC 7807 Problem Details error formatting.          │
│         │                      │ • Outbox pattern for asynchronous event relay.        │
├─────────┼──────────────────────┼───────────────────────────────────────────────────────┤
│ Group B │ Identity & Security  │ • Resolves authenticated `user_id` and role claims.   │
│         │                      │ • Validates `professional_profiles` published status. │
│         │                      │ • Enforces RBAC permissions (`client`, `professional`).│
├─────────┼──────────────────────┼───────────────────────────────────────────────────────┤
│ Group E │ Finance & Payments   │ • Creates `FinancialObligation` for consultation fees.│
│         │                      │ • Consumes `payment.fulfilled` event to confirm slots.│
│         │                      │ • Emits `booking.cancelled` to trigger refund engine. │
│         │                      │ • Emits `session.completed` for therapist payout log. │
├─────────┼──────────────────────┼───────────────────────────────────────────────────────┤
│ Group F │ Operations & Admin   │ • Emits notification events (`booking_confirmed`, etc)│
│         │                      │ • Writes to `audit_events` and `sensitive_access_...`.│
│         │                      │ • Checks `data_retention_holds` prior to R2 deletion. │
│         │                      │ • Safeguarding escalation integration for intake flags│
├─────────┼──────────────────────┼───────────────────────────────────────────────────────┤
│ Group G │ Independent QA       │ • Concurrency test suites verifying exclusion limits. │
│         │                      │ • API contract verification against OpenAPI 3.1.      │
│         │                      │ • PostgreSQL integration tests (rejecting SQLite).    │
└─────────┴──────────────────────┴───────────────────────────────────────────────────────┘
```

---

## 7. Verification of Mandatory Restrictions (The 8 Strict Prohibitions)

Group D specifications strictly adhere to all 8 mandatory project restrictions:

1. **Restriction 1: Do not create guardian accounts or guardian dashboards.**
   - *Verification*: Only independent direct accounts (`client`, `professional`) are supported. No guardian entities, parent dashboard routes, or dependent proxy models exist in the architecture.
2. **Restriction 2: Do not turn the system into an EHR.**
   - *Verification*: No diagnostic coding (ICD/DSM), no medical e-prescriptions, no clinical lab orders, and no clinical psychotherapy notes. Only administrative session summaries, client objectives, and dynamic intake forms.
3. **Restriction 3: Do not assume a programme purchase creates a therapeutic relationship.**
   - *Verification*: Purchasing an educational programme (Group C/E) grants access to educational content only. A therapeutic relationship (`ClientProfessionalRelationship`) is created exclusively through designated clinical engagement triggers.
4. **Restriction 4: Do not assume a booking request creates a confirmed session.**
   - *Verification*: Booking requests enter `pending_approval` status. A `SessionModel` is created ONLY after the booking reaches `confirmed` status (following professional acceptance and payment fulfillment).
5. **Restriction 5: Do not merge payment, booking and session states.**
   - *Verification*: Complete entity and state machine isolation: `Booking` (WS08), `FinancialObligation` (Group E), and `SessionModel` (WS09) maintain separate tables, lifecycles, and transition triggers.
6. **Restriction 6: Do not record without explicit required consent.**
   - *Verification*: 4-tier consent model enforced. Recording is disabled by default. Dual-party affirmative consent from both client and professional is mandatory. Enforced by PostgreSQL trigger `trg_check_recording_consent`.
7. **Restriction 7: Do not store recording binaries in PostgreSQL.**
   - *Verification*: Zero-binary database constraint. Video files are streamed directly to Cloudflare R2 private storage via presigned URLs. PostgreSQL stores only scalar metadata.
8. **Restriction 8: Do not invent retention, cancellation or no-show policies.**
   - *Verification*: Specifications define parameter-driven technical mechanisms and policy configuration hooks (`cancellation_cutoff_hours`, `no_show_window_minutes`), delegating commercial/policy constants to platform configuration.

---

## 8. Synthesis & Strategic Recommendations for Group D Engineering

1. **Zero-TODO Deliverables Package**:
   - The drafting workers (D01 through D06) must populate every section, schema, table, and sequence diagram in full detail across all 17 deliverables in `docs/specifications/wave1_group_d/`, eliminating placeholders (`TBD`, `TODO`).
2. **PostgreSQL GiST Concurrency Standard**:
   - Deliverable 02, Deliverable 07, Deliverable 12, and Deliverable 14 must explicitly reference the Phase 5 `ex_slot_reservations_no_overlap` constraint and document the exact error mapping for PostgreSQL error code `23P01`.
3. **Dual Consent & Trigger Alignment**:
   - Ensure Deliverable 03, Deliverable 09, Deliverable 10, and Deliverable 13 enforce the 4-tier consent model and reference the existing database trigger `trg_check_recording_consent`.
4. **Unresolved Trigger Strategy Pattern**:
   - Document the 4 relationship creation trigger alternatives comprehensively in Deliverable 16 (`16_Unresolved_Decision_Register.md`), maintaining code-level decoupling via `IRelationshipTriggerStrategy`.
5. **Independent QA Audit Readiness**:
   - Prepare the package for independent audit by Agent D07 against the 8 mandatory restrictions, Phase 5 database entity alignment, and deliverable completeness before submission to Agent 00.

---
*Report concluded by Explorer D-Survey-3. Stored at `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_survey_d3\analysis.md`.*
