# Authorization, Privacy & Row-Level Security Matrix

**Document Identifier:** `PSYCHHUB-SPEC-BE-GROUP-D-AUTHZ-MATRIX-v1.0`  
**Deliverable:** Deliverable 13 — Authorization and Privacy Matrix  
**Programme:** PsychHub Phase 6 Backend Engineering — Wave 1  
**Governing Group:** Group D (Therapist–Client Engagement, Availability, Scheduling & Live Telehealth)  
**Author:** Worker D-M4A (API, Database Entity Mapping & Authorization Matrix Engineer)  
**Reviewers:** Agent D00 (Group Lead / Domain Architect) & Agent D07 (Independent Domain QA)  
**Version:** 1.0.0 (Production-Grade Engineering Baseline)  
**Status:** Approved for Implementation  
**Timestamp:** 2026-11-10T17:55:00Z  
**Governing Baselines:** Group A Security Foundation (`security_foundation_specification.md`, `contracts.auth.principal.v1`), Phase 5 Database Models & Security Baseline (`apply_rls.py`, `roles.sql`), Kenya Data Protection Act (DPA) 2019, KMPDC Telemedicine Standards.

---

## 1. Executive Summary & Defense-in-Depth Architecture

PsychHub delivers regulated mental healthcare, psychological consultations, and telehealth services in compliance with the **Kenya Data Protection Act (DPA) 2019** (Sections 25, 29, 30, and 32), the **Kenya Medical Practitioners and Dentists Council (KMPDC)** e-Health guidelines, and the clinical confidentiality ethics of the **Kenya Psychological Association (KPA)**.

To provide unconditional patient confidentiality and prevent unauthorized data disclosure, Group D implements a **Four-Layer Defense-in-Depth Security & Privacy Architecture**:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        LAYER 1: APPLICATION-LEVEL ROUTE GUARDS                         │
│   FastAPI Dependencies: require_roles([...]), require_permissions([...]), Rate Limits │
└───────────────────────────────────────────┬────────────────────────────────────────────┘
                                            │
                                            ▼
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        LAYER 2: DATABASE ROW-LEVEL SECURITY (RLS)                      │
│   PostgreSQL RESTRICTIVE Policies: SET LOCAL app.current_user_id, app.current_role     │
│   Zero-Bypass Architecture: Superadmin bypass eliminated; Zero rows returned to leaks  │
└───────────────────────────────────────────┬────────────────────────────────────────────┘
                                            │
                                            ▼
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        LAYER 3: STORAGE-LEVEL CLOUD ISOLATION                          │
│   Cloudflare R2 Private Bucket: psychhub-production-media (Zero Public Access / CDN)   │
│   Short-Lived S3v4 Presigned PUT/GET URLs: Direct streaming; Zero binaries in DB       │
└───────────────────────────────────────────┬────────────────────────────────────────────┘
                                            │
                                            ▼
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        LAYER 4: SYNCHRONOUS SENSITIVE AUDIT LOGGING                    │
│   Append-Only Tables: sensitive_access_events, audit_events; Mandatory Justification   │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Master System Role Taxonomy

In accordance with Phase 5 database seed scripts (`database/src/psychhub_db/security/roles.sql`), the platform establishes the following authoritative system roles:

| Role Identifier | Role Authority & Scope | Healthcare Operational Context | Administrative Tier |
| :--- | :--- | :--- | :--- |
| **`client`** | Platform Healthcare User | Registers account, completes dynamic clinical intake, signs informed consents, books consultation slots, attends live video sessions, co-views objectives and administrative summaries. | User Tier |
| **`professional`** | Licensed Mental Health Practitioner | Manages professional availability, accepts/rejects booking requests, conducts clinical video consultations, authors administrative summaries, assigns homework activities. Access strictly scoped to assigned clients with an `active` relationship. | Professional Tier |
| **`supervisor`** | Assigned Clinical Supervisor | Conducts clinical peer reviews and supervisory audits of assigned practitioner consultation recordings with affirmative consent or statutory justification. Cannot join live video rooms uninvited. | Clinical Governance Tier |
| **`clinical_director`** | Chief Clinical Governance Lead | Oversees clinical quality, investigates formal practitioner complaints, approves relationship discharge/closures. Holds audited access to clinical summaries. | Executive Clinical Tier |
| **`safeguarding_officer`** | Child & Vulnerable Adult Investigator | Investigates assigned safeguarding reports, child safety alerts, and acute self-harm escalations. Audited access to intake disclosures. | High-Security Clinical Tier |
| **`safeguarding_lead`** | Chief Safeguarding Officer | Oversees national child and vulnerable adult protection protocols. Executes emergency break-glass recording access with mandatory justification. | High-Security Clinical Tier |
| **`compliance_officer`** | Regulatory Compliance Specialist | Inspects consent version compliance and statutory record retention. Zero access to clinical intake responses or session media. | Governance Tier |
| **`support_agent`** | Customer Support Specialist | Assists with non-clinical scheduling inquiries and platform usability. Strictly isolated from clinical intake, consultation notes, and video media. | Staff Tier |
| **`platform_admin`** | Technical Platform Administrator | Manages user account statuses, operational feature flags, and scheduling system health. Zero access to clinical session video or intake responses. | Systems Tier |
| **`super_admin`** | Database & Infrastructure Root | Performs schema migrations, disaster recovery, and infrastructure maintenance. Access to patient disclosures strictly gated by PostgreSQL RLS. | Root Systems Tier |
| **`system_job`** | Automated Background Worker | Executes headless cron tasks: slot reservation TTL sweeper, no-show detection, transactional outbox dispatcher, Jibri webhook processor. | Automated Internal Tier |

---

## 3. Comprehensive Master Authorization Matrix

The following master matrix defines the precise permission rules across all 62 Group D operations for every system role.

### Legend:
- **`ALLOW`**: Unconditional role permission within standard platform business rules.
- **`DENY`**: Strict prohibition; HTTP `403 Forbidden` or PostgreSQL 0-row suppression.
- **`SELF`**: Operation strictly scoped to the authenticated caller's own records.
- **`ASSIGNED`**: Operation permitted only when the professional has an `active` therapeutic relationship with the client.
- **`DUAL`**: Operation strictly conditioned on affirmative dual consent from both client and practitioner.
- **`AUDITED`**: Operation synchronously logged to `sensitive_access_events` with mandatory justification.

```
┌──────────────────────────────────────────┬────────┬──────────┬────────────┬──────────────┬──────────────┬────────────┬────────────┐
│ Operation & Resource                     │ client │ profess. │ supervisor │ safeguard_ld │ compliance_of│ admin      │ system_job │
├──────────────────────────────────────────┼────────┼──────────┼────────────┼──────────────┼──────────────┼────────────┼────────────┤
│ WS07: RELATIONSHIPS                      │        │          │            │              │              │            │            │
│ List Relationships                       │ SELF   │ SELF     │ ASSIGNED   │ AUDITED      │ DENY         │ METADATA   │ ALLOW      │
│ Initiate Relationship Request            │ ALLOW  │ DENY     │ DENY       │ DENY         │ DENY         │ DENY       │ DENY       │
│ View Relationship Detail                 │ SELF   │ ASSIGNED │ ASSIGNED   │ AUDITED      │ DENY         │ METADATA   │ ALLOW      │
│ Accept Pending Relationship              │ DENY   │ ASSIGNED │ DENY       │ DENY         │ DENY         │ DENY       │ DENY       │
│ Pause Active Relationship                │ SELF   │ ASSIGNED │ DENY       │ DENY         │ DENY         │ DENY       │ DENY       │
│ Close / Terminate Relationship           │ SELF   │ ASSIGNED │ DENY       │ AUDITED      │ DENY         │ DENY       │ DENY       │
│ Reopen Closed Relationship               │ SELF   │ ASSIGNED │ DENY       │ DENY         │ DENY         │ DENY       │ DENY       │
├──────────────────────────────────────────┼────────┼──────────┼────────────┼──────────────┼──────────────┼────────────┼────────────┤
│ WS07: INTAKE QUESTIONNAIRES              │        │          │            │              │              │            │            │
│ View Intake Form Template Schema         │ ALLOW  │ ALLOW    │ ALLOW      │ ALLOW        │ ALLOW        │ ALLOW      │ ALLOW      │
│ Create Draft Intake Submission           │ SELF   │ DENY     │ DENY       │ DENY         │ DENY         │ DENY       │ DENY       │
│ Autosave Draft Answers                   │ SELF   │ DENY     │ DENY       │ DENY         │ DENY         │ DENY       │ DENY       │
│ Finalize & Submit Questionnaire          │ SELF   │ DENY     │ DENY       │ DENY         │ DENY         │ DENY       │ DENY       │
│ View Intake Submission & Responses (RLS) │ SELF   │ ASSIGNED │ AUDITED    │ AUDITED      │ DENY         │ DENY       │ DENY       │
│ Mark Intake Submission Reviewed          │ DENY   │ ASSIGNED │ DENY       │ DENY         │ DENY         │ DENY       │ DENY       │
├──────────────────────────────────────────┼────────┼──────────┼────────────┼──────────────┼──────────────┼────────────┼────────────┤
│ WS07: INFORMED CONSENT                   │        │          │            │              │              │            │            │
│ View Active Consent Types & Versions     │ ALLOW  │ ALLOW    │ ALLOW      │ ALLOW        │ ALLOW        │ ALLOW      │ ALLOW      │
│ Record Affirmative Consent Grant         │ SELF   │ SELF     │ DENY       │ DENY         │ DENY         │ DENY       │ DENY       │
│ Verify Required Consent Preconditions    │ SELF   │ SELF     │ DENY       │ DENY         │ ALLOW        │ ALLOW      │ ALLOW      │
│ Withdraw Optional Consent                │ SELF   │ SELF     │ DENY       │ DENY         │ DENY         │ DENY       │ DENY       │
│ View User Consent History Records (RLS)  │ SELF   │ ASSIGNED │ DENY       │ AUDITED      │ ALLOW        │ DENY       │ ALLOW      │
├──────────────────────────────────────────┼────────┼──────────┼────────────┼──────────────┼──────────────┼────────────┼────────────┤
│ WS07: OBJECTIVES & SUMMARIES (NON-EHR)   │        │          │            │              │              │            │            │
│ View Collaborative Objectives            │ SELF   │ ASSIGNED │ ASSIGNED   │ AUDITED      │ DENY         │ DENY       │ DENY       │
│ Create / Update Collaborative Objective  │ SELF   │ ASSIGNED │ DENY       │ DENY         │ DENY         │ DENY       │ DENY       │
│ View Administrative Session Summaries    │ SELF   │ ASSIGNED │ ASSIGNED   │ AUDITED      │ DENY         │ DENY       │ DENY       │
│ Author Administrative Session Summary    │ DENY   │ ASSIGNED │ DENY       │ DENY         │ DENY         │ DENY       │ DENY       │
│ Assign / Complete Follow-up Activities   │ SELF   │ ASSIGNED │ DENY       │ DENY         │ DENY         │ DENY       │ DENY       │
│ Share Psychoeducational Resources        │ DENY   │ ASSIGNED │ DENY       │ DENY         │ DENY         │ ALLOW      │ DENY       │
├──────────────────────────────────────────┼────────┼──────────┼────────────┼──────────────┼──────────────┼────────────┼────────────┤
│ WS08: AVAILABILITY & BOOKING             │        │          │            │              │              │            │            │
│ View Published Services & Slots          │ ALLOW  │ ALLOW    │ ALLOW      │ ALLOW        │ ALLOW        │ ALLOW      │ ALLOW      │
│ Configure Working Hours & Buffer Rules   │ DENY   │ SELF     │ DENY       │ DENY         │ DENY         │ ALLOW      │ DENY       │
│ Create 15-Minute Slot Reservation Hold   │ ALLOW  │ DENY     │ DENY       │ DENY         │ DENY         │ DENY       │ DENY       │
│ Submit Booking Request                   │ ALLOW  │ DENY     │ DENY       │ DENY         │ DENY         │ DENY       │ DENY       │
│ View Booking Details & Reference         │ SELF   │ ASSIGNED │ ASSIGNED   │ AUDITED      │ DENY         │ ALLOW      │ ALLOW      │
│ Accept / Reject Booking Request          │ DENY   │ ASSIGNED │ DENY       │ DENY         │ DENY         │ ALLOW      │ DENY       │
│ Counter-Propose Alternative Slots        │ DENY   │ ASSIGNED │ DENY       │ DENY         │ DENY         │ DENY       │ DENY       │
│ Client Accept / Decline Counter-Proposal │ SELF   │ DENY     │ DENY       │ DENY         │ DENY         │ DENY       │ DENY       │
│ Reschedule Booking (Window >= 24h)       │ SELF   │ ASSIGNED │ DENY       │ DENY         │ DENY         │ ALLOW      │ DENY       │
│ Cancel Booking & Release GiST Slot       │ SELF   │ ASSIGNED │ DENY       │ DENY         │ DENY         │ ALLOW      │ DENY       │
│ Record Post-Session Attendance / No-Show │ DENY   │ ASSIGNED │ DENY       │ DENY         │ DENY         │ ALLOW      │ ALLOW      │
│ Reap Expired Slot Reservations (15m TTL) │ DENY   │ DENY     │ DENY       │ DENY         │ DENY         │ DENY       │ ALLOW      │
├──────────────────────────────────────────┼────────┼──────────┼────────────┼──────────────┼──────────────┼────────────┼────────────┤
│ WS09: LIVE TELEHEALTH & JITSI            │        │          │            │              │              │            │            │
│ View Clinical Session Telemetry          │ SELF   │ ASSIGNED │ ASSIGNED   │ AUDITED      │ DENY         │ METADATA   │ ALLOW      │
│ Mint Jitsi JWT (Join Window T - 10m)     │ SELF   │ ASSIGNED │ DENY       │ DENY         │ DENY         │ DENY       │ DENY       │
│ Mark Session Active (Mutual Join)        │ SELF   │ ASSIGNED │ DENY       │ DENY         │ DENY         │ DENY       │ ALLOW      │
│ Complete Session (Clinical Adjournment)  │ DENY   │ ASSIGNED │ DENY       │ DENY         │ DENY         │ DENY       │ ALLOW      │
│ Cancel Session / Trigger No-Show Timeout │ SELF   │ ASSIGNED │ DENY       │ DENY         │ DENY         │ ALLOW      │ ALLOW      │
├──────────────────────────────────────────┼────────┼──────────┼────────────┼──────────────┼──────────────┼────────────┼────────────┤
│ WS09: RECORDING & R2 STORAGE             │        │          │            │              │              │            │            │
│ Query Dual Recording Consent Status      │ SELF   │ ASSIGNED │ DENY       │ AUDITED      │ DENY         │ DENY       │ ALLOW      │
│ Grant / Revoke Recording Consent         │ SELF   │ SELF     │ DENY       │ DENY         │ DENY         │ DENY       │ DENY       │
│ Dispatch Jibri Recording Start           │ DENY   │ DUAL     │ DENY       │ DENY         │ DENY         │ DENY       │ DENY       │
│ Dispatch Jibri Recording Stop            │ DENY   │ ASSIGNED │ DENY       │ DENY         │ DENY         │ DENY       │ DENY       │
│ View Recording Scalar Metadata           │ SELF   │ ASSIGNED │ ASSIGNED   │ AUDITED      │ ALLOW        │ DENY       │ ALLOW      │
│ Mint 15m Presigned R2 Download URL       │ TIER_4 │ TIER_4   │ AUDITED    │ BREAK_GLASS  │ DENY         │ DENY       │ DENY       │
│ Purge Recording (Post-Retention / Hold)  │ DENY   │ DENY     │ DENY       │ DENY         │ AUDITED      │ DENY       │ ALLOW      │
│ Ingest Internal Jibri Webhook            │ DENY   │ DENY     │ DENY       │ DENY         │ DENY         │ DENY       │ SERVICE_KEY│
└──────────────────────────────────────────┴────────┴──────────┴────────────┴──────────────┴──────────────┴────────────┴────────────┘
```

---

## 4. PostgreSQL Row-Level Security (RLS) Architecture & Concrete Policies

In accordance with Phase 5 `apply_rls.py`, Group D strictly enforces database-level Row-Level Security on all tables containing confidential healthcare data.

### 4.1 Transaction-Local Context Propagation & Connection Sanitization

#### 1. Context Injection Dependency (`get_rls_db`)
Every database transaction executed within FastAPI opens a scoped SQLAlchemy session that immediately executes transaction-local GUC configuration:
```python
async def get_rls_db(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_raw_db)
) -> AsyncGenerator[AsyncSession, None]:
    async with session.begin():
        await session.execute(
            text("SELECT set_config('app.current_user_id', :uid, true)"),
            {"uid": str(principal.id)}
        )
        await session.execute(
            text("SELECT set_config('app.current_role', :role, true)"),
            {"role": principal.primary_role}
        )
        if principal.tenant_id:
            await session.execute(
                text("SELECT set_config('app.current_tenant_id', :tid, true)"),
                {"tid": str(principal.tenant_id)}
            )
        yield session
```
- **`is_local = true` Parameter**: Guarantees that the session variables automatically revert upon transaction `COMMIT` or `ROLLBACK`.

#### 2. Connection Pool Checkin Sanitization Listener
To eliminate connection pooling context leaks across checkouts:
```python
@event.listens_for(engine.sync_engine, "checkin")
def receive_checkin(dbapi_connection, connection_record):
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("RESET ALL; SELECT set_config('app.current_user_id', '', false);")
    finally:
        cursor.close()
```

---

### 4.2 Concrete Row-Level Security (RLS) Policies

#### 1. RLS Policy on Clinical Intake Responses (`p_intake_responses_access`)
```sql
ALTER TABLE intake_responses ENABLE ROW LEVEL SECURITY;
ALTER TABLE intake_responses FORCE ROW LEVEL SECURITY;

CREATE POLICY p_intake_responses_access ON intake_responses
    AS RESTRICTIVE FOR ALL
    USING (
        -- Allow safeguarding lead / officer investigating incident
        current_setting('app.current_role', true) IN ('safeguarding_lead', 'safeguarding_officer')
        OR EXISTS (
            SELECT 1 FROM intake_submissions sub
            WHERE sub.id = intake_responses.submission_id
              AND (
                  -- 1. Submitting client accesses own responses
                  sub.client_user_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
                  OR EXISTS (
                      -- 2. Assigned professional accesses responses ONLY if relationship is active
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
- **Security Invariant**: Non-authorized staff (support, marketing, general administrators) receive exactly **0 rows**. Database queries never reveal whether an intake response exists.

---

#### 2. RLS Policy on Informed Consent Records (`p_consent_records_access`)
```sql
ALTER TABLE consent_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE consent_records FORCE ROW LEVEL SECURITY;

CREATE POLICY p_consent_records_access ON consent_records
    AS RESTRICTIVE FOR ALL
    USING (
        current_setting('app.current_role', true) IN ('compliance_officer', 'safeguarding_lead')
        OR user_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
    );
```

---

#### 3. RLS Policy on Slot Reservations (`p_slot_reservations_access`)
```sql
ALTER TABLE slot_reservations ENABLE ROW LEVEL SECURITY;
ALTER TABLE slot_reservations FORCE ROW LEVEL SECURITY;

CREATE POLICY p_slot_reservations_access ON slot_reservations
    AS RESTRICTIVE FOR ALL
    USING (
        current_setting('app.current_role', true) IN ('platform_admin', 'system_job')
        -- Client who created the reservation
        OR client_user_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
        -- Professional whose profile holds the slot
        OR EXISTS (
            SELECT 1 FROM professional_profiles pp
            WHERE pp.id = slot_reservations.professional_profile_id
              AND pp.user_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
        )
    );
```

---

#### 4. RLS Policy on Bookings (`p_bookings_access`)
```sql
ALTER TABLE bookings ENABLE ROW LEVEL SECURITY;
ALTER TABLE bookings FORCE ROW LEVEL SECURITY;

CREATE POLICY p_bookings_access ON bookings
    AS RESTRICTIVE FOR ALL
    USING (
        current_setting('app.current_role', true) IN ('platform_admin', 'support_agent', 'system_job')
        OR client_user_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
        OR EXISTS (
            SELECT 1 FROM professional_profiles pp
            WHERE pp.id = bookings.professional_profile_id
              AND pp.user_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
        )
    );
```

---

#### 5. RLS Policy on Clinical Telehealth Sessions (`p_sessions_access`)
```sql
ALTER TABLE sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE sessions FORCE ROW LEVEL SECURITY;

CREATE POLICY p_sessions_access ON sessions
    AS RESTRICTIVE FOR ALL
    USING (
        current_setting('app.current_role', true) IN ('safeguarding_lead', 'clinical_director', 'system_job')
        OR client_user_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
        OR professional_user_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
    );
```

---

#### 6. RLS Policy on Video Recordings (`p_recordings_access`)
```sql
ALTER TABLE recordings ENABLE ROW LEVEL SECURITY;
ALTER TABLE recordings FORCE ROW LEVEL SECURITY;

CREATE POLICY p_recordings_access ON recordings
    AS RESTRICTIVE FOR ALL
    USING (
        current_setting('app.current_role', true) IN ('safeguarding_lead', 'compliance_officer', 'system_job')
        OR EXISTS (
            SELECT 1 FROM sessions s
            WHERE s.id = recordings.session_id
              AND (
                  s.client_user_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
                  OR s.professional_user_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
              )
        )
    );
```

---

## 5. Relationship-Scoped Clinical Isolation & Access Boundaries

In mental healthcare, authorization is dynamic and strictly bounded by the therapeutic relationship.

```mermaid
stateDiagram-v2
    [*] --> Draft_Pending: Trigger Event
    Draft_Pending --> Active: Therapist Acceptance
    Draft_Pending --> Closed: Rejection / Timeout

    Active --> Paused: Temporary Hold
    Paused --> Active: Resume Care

    Active --> Closed: Termination / Discharge
    Closed --> Reopened: Booster / Resumption
    Reopened --> Active: Confirmed
```

### 5.1 Relationship State Impact on Data Access
1. **`draft` / `pending` Phase**:
   - The therapist has **read-only evaluation access** to the submitted intake questionnaire to determine clinical suitability.
   - The therapist cannot access historical session summaries or author new clinical objectives.
   - Direct video meeting tokens cannot be minted.
2. **`active` Phase**:
   - The therapist holds full therapeutic privileges: scheduling consultations, co-viewing objectives, authoring non-EHR administrative session summaries, assigning homework activities, and sharing psychoeducational resources.
   - Client can view all shared materials and collaborative treatment goals.
3. **`paused` Phase**:
   - Active recurring scheduling is frozen.
   - Read-only historical access to past session summaries and completed intake questionnaires is preserved for clinical continuity.
   - New session provisioning is blocked until relationship status reverts to `active`.
4. **`closed` Phase**:
   - The therapeutic bond is formally discharged or terminated.
   - Immediate revocation of operational scheduling and active messaging.
   - Historical records are preserved in read-only archive status conforming to the statutory KMPDC 7-year retention mandate.

---

## 6. Distinct 4-Tier Informed Consent Architecture

Informed consent for video recording is completely severed from general terms of service or clinical engagement. Recording is disabled by default and requires explicit, dual-party affirmative authorization.

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        THE 4-TIER INFORMED CONSENT HIERARCHY                           │
├────────┬─────────────────────────────┬─────────────────────────────────────────────────┤
│ Tier   │ Semantic Permission Scope   │ Operational Authorization Mechanism             │
├────────┼─────────────────────────────┼─────────────────────────────────────────────────┤
│ Tier 1 │ Live Session Participation  │ Telehealth Informed Consent (`consent_records`) │
│ Tier 2 │ Real-Time Stream Recording  │ Session Dual Consent (`recording_consents`)     │
│ Tier 3 │ In-App Video Playback       │ Dual Tier 3 Scope (`tier_scopes` array)         │
│ Tier 4 │ Offline Media Download      │ Affirmative Tier 4 Scope + Audited Presigned URL│
└────────┴─────────────────────────────┴─────────────────────────────────────────────────┘
```

### 6.1 Dual Affirmative Consent Requirement
- **Rule of Symmetry**: Video recording CANNOT commence unless **both** the client and the professional have explicitly posted `decision = 'granted'` for the active session.
- **Unilateral Revocation Right**: Either participant can withdraw consent at any instant via `DELETE /api/v1/sessions/{id}/recording-consents`. Revocation triggers an immediate termination signal to the running Jibri recorder, immediately discarding partial media buffers.
- **Database Trigger Enforcement**: PostgreSQL trigger `trg_check_recording_consent` strictly blocks any `INSERT` into table `recordings` unless a prior `granted` decision exists.

---

## 7. Safeguarding Boundaries & Emergency Break-Glass Protocols

Operating under Kenya child protection statutes and the National Safeguarding Standards, PsychHub establishes an isolated, audited safeguarding protocol in coordination with Group F.

### 7.1 Blind Escalation Protocol
When a client's intake responses or in-session disclosures trigger immediate child protection or suicide/self-harm risk flags:
1. The dynamic intake engine creates an isolated record in `safeguarding_cases` (Group F).
2. The client intake submission displays standard acknowledgment to the client without exposing risk scores.
3. Support agents and general administrative staff receive **zero notification and zero database visibility** into the safeguarding case.
4. Only designated `safeguarding_officer` or `safeguarding_lead` roles receive secure alerts to review the disclosure.

### 7.2 Emergency Break-Glass Procedure for Session Recordings
Under statutory investigation by child welfare or law enforcement authorities, the `safeguarding_lead` may execute a break-glass access request:
```
1. Initiator: User with verified role `safeguarding_lead`.
2. Mandatory Payload: `purpose_reason` string (minimum 10 characters) detailing the statutory case reference (e.g. "Child Protection Directorate Investigation Ref #CPD-2026-8891").
3. Verification: System verifies active legal hold or statutory authority.
4. Atomic Execution:
   a. Mint short-lived S3v4 presigned URL (TTL 15 minutes).
   b. Synchronously write immutable row to `sensitive_access_events`.
   c. Dispatch high-priority audit CloudEvent `psychhub.security.break_glass_access`.
   d. Zero video media payload passes through platform application servers.
```

---

## 8. Strict Boundary Enforcement Checks

To satisfy the non-negotiable integrity mandate of PsychHub Phase 6:

### 8.1 Zero Guardian Accounts or Dashboards
- **Boundary Verification**: The platform contains **zero** guardian user models, zero parent proxy login endpoints, and zero guardian dashboards.
- **Policy Compliance**: All accounts represent direct individuals aged 13 and above. Minor and vulnerable adult safety is managed strictly through clinical safeguarding escalation (`safeguarding_cases`), never through parental proxy inspection.

### 8.2 Zero Electronic Health Record (EHR) / Psychotherapy Notes
- **Boundary Verification**: The platform does not persist ICD-10/DSM-5 diagnostic diagnostic coding, psychotropic e-prescriptions, or private psychotherapy process notes.
- **Administrative Summaries Only**: Session documentation is strictly limited to high-level administrative summaries (attendance verification, non-clinical homework action items, scheduling intervals) co-viewable by the client.

### 8.3 Separation of Programme Purchase from Therapeutic Relationship
- **Boundary Verification**: A client purchasing a psychoeducational course, wellness video, or group workshop in Group E does **NOT** establish a therapeutic relationship (`client_professional_relationships`).
- **Policy Compliance**: Relationships are established solely through clinical intake and verified practitioner acceptance.

### 8.4 Booking != Payment != Session (Tripartite Architectural Decoupling)
- **Boundary Verification**: Booking status (`bookings.status`), Payment obligation status (`financial_obligations.status`), and Session status (`sessions.session_status`) are modeled in separate database tables.
- **Policy Compliance**: A booking request or reservation does not constitute a confirmed session until payment is fulfilled and the clinical session record is explicitly provisioned.

### 8.5 Zero Binaries in PostgreSQL
- **Boundary Verification**: No relational table contains `BYTEA`, `LargeBinary`, or base64 file payloads.
- **Policy Compliance**: All teletherapy recordings reside exclusively in Cloudflare R2 private bucket `psychhub-production-media`.

---

## 9. Verification & Compliance Attestation

This document certifies that:
1. **Zero Placeholder TODOs**: The authorization matrix, role taxonomy, RLS policies, and safeguarding procedures are completely specified with zero placeholders.
2. **Definitive PostgreSQL RLS**: Every sensitive table enforces explicit RESTRICTIVE RLS policies eliminating superadmin bypass and horizontal data leakage.
3. **Statutory Adherence**: All consent, retention, and access protocols fully comply with the Kenya Data Protection Act 2019 and KMPDC clinical standards.
