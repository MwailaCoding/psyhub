# Professional Application Lifecycle Diagram

**Document Reference:** `docs/specifications/wave1/group_b/06_Professional_Application_Lifecycle_Diagram.md`  
**Workstream:** BE-WS03 (Professional Onboarding & Verification)  
**Programme:** PsychHub Phase 6 Backend Engineering — Group B  
**Authoring Roles:** Agent B03 (Professional Applications & Credentials) & Agent B04 (Verification Review & Professional Authorization)  
**Governing Architecture:** Phase 5 Database Models (`psychhub_db.models.professionals`), Group F Governance (`04_Professional_and_Programme_Moderation_Workflows.md`), E2E Integration Suite (`test_workflow_02_professional_verification.py`).  
**Document Version:** 1.0.0 (Production-Ready Architecture Specification)  
**Status:** Approved for Implementation  
**Timestamp:** 2026-11-10T17:35:00Z  

---

## 1. Executive Architecture Summary

This document specifies the complete finite state machine (FSM) governing the lifecycle of a professional application and the resulting professional authorization on the PsychHub platform.

### Core Architectural Invariants
1. **Decoupled Identity Invariant**: An applicant's human user account status (`users.account_status`) remains distinct from their application status (`professional_applications.status`) and authorization status (`professional_authorizations.authorization_status`).
2. **Terminal State Cooldowns**: Application rejection or withdrawal locks the application record. Reapplication requires initializing a distinct application record following an administrative cooldown period.
3. **Multi-Role Integration**: Approval of an application triggers the atomic grant of the `professional` role in `user_roles` without revoking the default `client` role.

---

## 2. Professional Application State Machine Diagram

```mermaid
stateDiagram-v2
    [*] --> DRAFT: Initiate Application (POST /api/v1/professionals/applications)
    
    state DRAFT {
        [*] --> EditingProfile
        EditingProfile --> UploadingEvidence: Attach Degree / License
        UploadingEvidence --> EditingProfile: Modify Biographical Details
    }

    DRAFT --> SUBMITTED: Applicant Submits (POST .../submit)
    
    state SUBMITTED {
        [*] --> QueuedForTriage
        QueuedForTriage --> AutoValidation: Schema & Checksum Verification
    }

    SUBMITTED --> UNDER_REVIEW: Verifier Claims Application (POST .../claim)
    
    state UNDER_REVIEW {
        [*] --> PrimarySourceVerification
        PrimarySourceVerification --> RegistryCheck: Query Statutory Registry (KMPDC / KCPA)
        RegistryCheck --> CredentialDocumentAudit: Inspect Private Storage (Cloudflare R2)
    }

    UNDER_REVIEW --> CHANGES_REQUESTED: Verifier Identifies Deficiencies (POST .../request-changes)
    CHANGES_REQUESTED --> SUBMITTED: Applicant Re-uploads Evidence (POST .../resubmit)

    UNDER_REVIEW --> APPROVED: Verifier Approves All Mandatory Credentials (POST .../approve)
    UNDER_REVIEW --> REJECTED: Malpractice / Fraud / Unqualified (POST .../reject)

    DRAFT --> WITHDRAWN: Applicant Cancels (POST .../withdraw)
    SUBMITTED --> WITHDRAWN: Applicant Cancels (POST .../withdraw)
    UNDER_REVIEW --> WITHDRAWN: Applicant Cancels (POST .../withdraw)
    CHANGES_REQUESTED --> WITHDRAWN: Applicant Cancels (POST .../withdraw)

    state APPROVED {
        [*] --> IssueAuthorization: Generate ProfessionalAuthorization Record
        IssueAuthorization --> GrantRole: Assign 'professional' in user_roles
        GrantRole --> [*]
    }

    REJECTED --> [*]: 90-Day Reapplication Lockout
    WITHDRAWN --> [*]: Applicant Retains Standard Client Privileges
```

---

## 3. Professional Practice Authorization Lifecycle Diagram

Once an application transitions to `APPROVED`, an independent `ProfessionalAuthorization` record is issued. The authorization follows its own legal and clinical lifecycle:

```mermaid
stateDiagram-v2
    [*] --> PENDING: Initialized on Application Approval
    
    PENDING --> AUTHORIZED: Active License Issued (POST /api/v1/compliance/authorizations/activate)

    state AUTHORIZED {
        [*] --> DirectoryEligible
        DirectoryEligible --> PubliclyVisible: profile.is_published == True AND services >= 1
    }

    AUTHORIZED --> RESTRICTED: Practice Scope Curbed (POST .../restrict)
    note right of RESTRICTED
        Conditions applied:
        - Adults Only (No Minor Therapy)
        - Mandated Clinical Supervision
        - Telehealth Only (No In-Person)
    end note
    RESTRICTED --> AUTHORIZED: Conditions Satisfied (POST .../restore)

    AUTHORIZED --> SUSPENDED: Ethics Complaint / Investigation (POST .../suspend)
    RESTRICTED --> SUSPENDED: Ethics Complaint / Investigation (POST .../suspend)
    note right of SUSPENDED
        Practice frozen:
        - Directory profile immediately hidden
        - Bookings blocked
        - users.account_status REMAINS ACTIVE
    end note
    SUSPENDED --> AUTHORIZED: Cleared of Investigation (POST .../reinstate)

    AUTHORIZED --> EXPIRED: Statutory License Renewal Lapsed (Sweeper: expires_at < NOW())
    RESTRICTED --> EXPIRED: Statutory License Renewal Lapsed (Sweeper: expires_at < NOW())
    note right of EXPIRED
        Practicing license elapsed:
        - Directory profile hidden
        - 30-day renewal grace period
        - users.account_status REMAINS ACTIVE
    end note
    EXPIRED --> AUTHORIZED: Verified License Renewal (POST .../renew)

    SUSPENDED --> REVOKED: Permanent Statutory Deregistration / Strike-off
    EXPIRED --> REVOKED: Failure to Renew within Statutory Deadline
    RESTRICTED --> REVOKED: Severe Regulatory Violation
    
    state REVOKED {
        [*] --> PermanentPracticeBan
        PermanentPracticeBan --> RoleRevoked: Revoke 'professional' role in user_roles
        RoleRevoked --> ProfileDeactivated: is_published = False
    }

    REVOKED --> [*]: Permanent Terminal State
```

---

## 4. End-to-End Coordination Sequence Diagram

```mermaid
sequenceDiagram
    autonumber
    actor Practitioner as Applicant Practitioner
    participant ClientAPI as PsychHub Application API
    participant DB as PostgreSQL (psychhub_db)
    participant Storage as Cloudflare R2 (psychhub-production-media)
    participant Audit as Audit & Sensitive Access Engine
    actor Verifier as Credential Verifier / Compliance Officer

    Practitioner->>ClientAPI: POST /api/v1/professionals/applications (draft)
    ClientAPI->>DB: INSERT INTO professional_applications (status='draft')
    DB-->>ClientAPI: application_id

    Practitioner->>ClientAPI: POST /api/v1/professionals/credentials/upload-url
    ClientAPI->>Audit: Validate MIME (PDF/PNG) & file_size <= 20MB
    ClientAPI-->>Practitioner: 15-min Presigned Cloudflare R2 PUT URL

    Practitioner->>Storage: Direct PUT file binary to R2
    Storage-->>Practitioner: HTTP 200 OK (ETag, Checksum)

    Practitioner->>ClientAPI: POST /api/v1/professionals/credentials (metadata & storage_ref)
    ClientAPI->>DB: INSERT INTO credential_documents (storage_ref, sha256_checksum)
    ClientAPI->>DB: INSERT INTO professional_credentials (status='pending')

    Practitioner->>ClientAPI: POST /api/v1/professionals/applications/{id}/submit
    ClientAPI->>DB: UPDATE professional_applications SET status='submitted'
    ClientAPI->>Audit: Emit audit_events ('professional.application.submitted')

    Verifier->>ClientAPI: POST /api/v1/compliance/applications/{id}/claim
    ClientAPI->>DB: UPDATE professional_applications SET status='under_review'

    Verifier->>ClientAPI: GET /api/v1/compliance/credentials/{id}/document-view
    Note over ClientAPI,Audit: Mandatory Sensitive Access Logging
    ClientAPI->>Audit: INSERT INTO sensitive_access_events (domain='credential_document', reason='Statutory License Audit')
    ClientAPI->>Storage: Generate 15-min Presigned GET URL
    ClientAPI-->>Verifier: Presigned URL (HMAC token stripped in audit log)

    Verifier->>ClientAPI: POST /api/v1/compliance/applications/{id}/approve
    ClientAPI->>DB: UPDATE professional_applications SET status='approved'
    ClientAPI->>DB: INSERT INTO professional_authorizations (status='authorized', expires_at=NOW()+1Y)
    ClientAPI->>DB: INSERT INTO user_roles (user_id, role='professional')
    ClientAPI->>Audit: Emit audit_events ('professional.authorization.issued')
    ClientAPI-->>Verifier: HTTP 200 OK (Approved & Authorized)
```

---

## 5. State Transition Guard and Validation Matrix

| From State | Target State | Triggering Actor | Required Pre-conditions / Guards | Automated Side Effects |
|---|---|---|---|---|
| `draft` | `submitted` | Applicant | Personal statement $\ge 100$ chars; years of experience specified; at least one mandatory credential and valid document attached. | Locks editing; emits `professional.application.submitted`. |
| `submitted` | `under_review` | `credential_verifier` | Verifier possesses `admin:professionals:read_applications` permission; application not currently claimed. | Assigns reviewer ID; updates `application_reviews`. |
| `under_review` | `changes_requested` | `credential_verifier` | Verifier specifies non-empty review notes describing deficiencies. | Sends notification `pro_application_changes_requested`; unlocks credential document re-upload. |
| `changes_requested` | `submitted` | Applicant | All flagged deficient credentials have replacement documents attached with valid checksums. | Re-locks editing; re-queues for verifier review. |
| `under_review` | `approved` | `compliance_officer` | Every mandatory credential has `verification_status = 'verified'`. Registry lookup confirmed. | Creates `ProfessionalAuthorization(status='authorized')`; assigns `professional` role in `user_roles`. |
| `under_review` | `rejected` | `compliance_officer` | Clear rejection justification provided ($\ge 20$ chars). | Sets application status `rejected`; records decision in `application_reviews`; sends notification. |
| `authorized` | `restricted` | `compliance_officer` | Documented supervisory or clinical scope limitation notes provided. | Updates authorization restrictions JSON; updates profile directory tags. |
| `authorized` | `suspended` | `compliance_officer` | Safeguarding incident or regulatory misconduct report linked. | Immediately hides profile (`is_published=False`); cancels prospective bookings. |
| `authorized` | `expired` | System Cron Sweeper | System time reaches `expires_at` without verified renewal. | Automatically unpublishes profile; sends renewal alerts; retains user account access. |
| `suspended` / `expired` | `revoked` | `compliance_officer` | Statutory body deregistration or permanent board strike-off confirmed. | Permanently removes `professional` role; permanently locks profile; records audit log. |
