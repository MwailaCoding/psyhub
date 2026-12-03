# Workstream BE-WS03: Professional Onboarding, Credential Verification & Practice Authorization Specification

**Document Reference:** `docs/specifications/wave1/group_b/02_BE_WS03_Professional_Onboarding_Verification_Specification.md`  
**Workstream:** BE-WS03 (Professional Onboarding & Verification)  
**Programme:** PsychHub Phase 6 Backend Engineering — Group B  
**Authoring Roles:** Agent B03 (Professional Applications & Credentials) & Agent B04 (Verification Review & Professional Authorization)  
**Governing Architecture:** Phase 5 Database Baseline (`psychhub_db`), Alembic Migration `031e6e8c762e_initial_schema.py`, Group A Foundation Contracts (`contracts.database.session.v1`, `contracts.auth.principal.v1`, `contracts.storage.provider.v1`, `contracts.events.audit.v1`), Group F Governance Contracts (`04_Professional_and_Programme_Moderation_Workflows.md`, `08_Audit_Event_Architecture.md`, `09_Sensitive_Access_Logging_Specification.md`, `14_Authorization_Matrix.md`), E2E Integration Baseline (`test_workflow_02_professional_verification.py`).  
**Document Version:** 1.0.0 (Production-Ready Engineering Specification)  
**Status:** Approved for Implementation  
**Timestamp:** 2026-11-10T16:05:00Z  

---

## 1. Executive Summary & Core Architectural Invariants

### 1.1 Executive Summary
Workstream **BE-WS03** defines the complete backend engineering specification governing the vetting, credential authentication, evidence ingestion, administrative review, statutory verification, and practice authorization of mental health practitioners on the PsychHub platform.

Operating as a regulated digital mental health and clinical wellness platform subject to Kenyan statutory healthcare legislation (e.g., Medical Practitioners and Dentists Act Cap 253, Counsellors and Psychologists Act No. 14 of 2014, Kenya Data Protection Act 2019) and international standards, PsychHub implements a rigorous, zero-trust verification pipeline. Every clinical practitioner must pass primary-source regulatory verification before receiving authorization to publish services, display public directory profiles, or accept client appointments.

### 1.2 Core Architectural Invariants

1. **The Zero-Trust Credential Invariant (Account $\ne$ Authorization)**:
   The existence of an active registered user account in `users` (`account_status = 'active'`) confers strictly client and learner platform privileges. Professional practice privileges require an independent, approved `ProfessionalAuthorization` issued by an authorized compliance officer or credential verifier.
2. **Decoupled Identity and Authorization**:
   A practitioner's professional practice authorization status (`authorized`, `restricted`, `suspended`, `expired`, `revoked`) is strictly decoupled from their underlying human identity (`users.account_status`). Practice suspension, expiration, or revocation NEVER mutates `users.account_status` to suspended or deactivated; the practitioner retains full access to personal therapy, enrolled learning materials, billing history, and profile drafting.
3. **Strict Zero-Binary PostgreSQL Relational Storage**:
   The relational database (`psychhub_db`) stores zero binary assets (`BYTEA` is strictly prohibited). All credential evidence artifacts (degrees, licenses, malpractice insurance certificates, national ID documents) reside exclusively in a private Cloudflare R2 object storage bucket (`psychhub-production-media`). PostgreSQL persists only metadata (`storage_ref`, `sha256_checksum`, `file_size_bytes`, `mime_type`).
4. **Mandatory Sensitive Access Logging**:
   Every inspection or download of a private credential document triggers a synchronous entry in `sensitive_access_events` under `target_data_domain = 'credential_document'`. The accessor must provide a plain-text justification of at least 10 characters. All presigned URL authentication tokens (e.g., `X-Amz-Signature`) are strictly stripped before audit persistence.
5. **Anti-Scope Boundary — No Therapist-Client Relationship on Onboarding**:
   Neither application submission, credential review, nor public profile viewing establishes a `ClientProfessionalRelationship` or any clinical care duty. Clinical relationships are formed strictly upon formal client booking and mutual therapeutic consent via Group D workflows.
6. **No Invented Regulatory Approvals**:
   All statutory and professional accreditation bodies (KMPDC, KPA, KCPA, KNASW, ICF, GMC, BPS, APA) are explicitly flagged with `[NEEDS CONFIRMATION & APPROVAL]` pending formal client stakeholder confirmation and corporate legal sign-off.

---

## 2. Professional Application Lifecycle State Machine

The professional vetting process is governed by a finite state machine implemented across two tightly coordinated entities:
- **`ProfessionalApplication`**: Captures applicant vetting submissions, evidence attachments, and administrative review cycles.
- **`ProfessionalAuthorization`**: Captures the active legal license granting the professional permission to practice on PsychHub.

### 2.1 State Definitions

| State | Entity | Description | Edits Permitted by Applicant? |
|---|---|---|---|
| `draft` | `ProfessionalApplication` | Initial state. Applicant is assembling personal statement, category selection, and credential evidence. | **Yes** (All fields editable) |
| `submitted` | `ProfessionalApplication` | Application formally submitted by applicant. Queued for administrative review. | **No** (Locked against applicant edits) |
| `under_review` | `ProfessionalApplication` | Claimed by a `credential_verifier`. Credential validation and registry checks actively underway. | **No** (Locked against applicant edits) |
| `changes_requested` | `ProfessionalApplication` | Verifier has identified deficient, illegible, or expired evidence. Awaiting corrected applicant uploads. | **Conditional** (Only flagged credential uploads editable; core bio locked) |
| `approved` | `ProfessionalApplication` | All mandatory credentials verified. Application approved. Triggers issuance of `ProfessionalAuthorization`. | **No** (Terminal application state) |
| `rejected` | `ProfessionalApplication` | Application rejected due to failed verification, forged documents, or statutory ineligibility. | **No** (Terminal application state; cooldown applies) |
| `withdrawn` | `ProfessionalApplication` | Applicant voluntarily withdrew application prior to final decision. | **No** (Terminal application state) |
| `pending` | `ProfessionalAuthorization` | Authorization record initialized but awaiting verifier confirmation. | N/A (Internal administrative status) |
| `authorized` | `ProfessionalAuthorization` | Practitioner is legally authorized to offer clinical services and publish directory profiles. | N/A (Active practice status) |
| `restricted` | `ProfessionalAuthorization` | Practice privileges permitted subject to explicit scope conditions (e.g. "Adults Only", "Supervised Practice"). | N/A (Conditional practice status) |
| `suspended` | `ProfessionalAuthorization` | Practice privileges temporarily frozen due to ethics complaint or administrative investigation. | N/A (Temporarily locked practice status) |
| `expired` | `ProfessionalAuthorization` | Mandatory statutory practicing license has reached expiration without verified renewal. | N/A (Lapsed practice status; profile hidden) |
| `revoked` | `ProfessionalAuthorization` | Permanent regulatory deregistration following board strike-off or major malpractice. | N/A (Permanent terminal state) |

### 2.2 Comprehensive State Transition Matrix

| # | Current State | Event Trigger | Target State | Authorized Actor | Guard Conditions / Pre-Requisites | Side Effects & Actions | Emitted Audit Event |
|---|---|---|---|---|---|---|---|
| T01 | `[*] ` | `initialize_application` | `draft` | Applicant (`users.account_status = 'active'`) | Email verified; no existing active application (`status IN ('submitted', 'under_review', 'changes_requested')`). | Creates `ProfessionalApplication` row; initializes unpublished `ProfessionalProfile` if absent. | `professional.application.initialized` |
| T02 | `draft` | `submit_application` | `submitted` | Applicant | Category selected; personal statement $\ge$ 50 chars; if `category.requires_licensing == True`, at least 1 credential of type `license` attached with document and `expiry_date > today`. | Sets `submitted_at = clock_timestamp()`; locks applicant form fields; enqueues review task. | `professional.application.submitted` |
| T03 | `draft` | `withdraw_application` | `withdrawn` | Applicant | Application in `draft` state. | Sets `status = 'withdrawn'`; archives draft application. | `professional.application.withdrawn` |
| T04 | `submitted` | `claim_review` | `under_review` | Staff (`credential_verifier`, `compliance_officer`) | `reviewer_user_id != application.user_id` (Self-review strictly prohibited). | Assigns reviewer; sets `status = 'under_review'`; sets review lock timer. | `professional.application.claimed` |
| T05 | `submitted` | `withdraw_application` | `withdrawn` | Applicant | Application in `submitted` state. | Sets `status = 'withdrawn'`; removes application from review queue. | `professional.application.withdrawn` |
| T06 | `under_review` | `request_changes` | `changes_requested` | Staff (`credential_verifier`) | Verifier provides itemized deficiency notes ($\ge$ 10 chars); specifies deficient credential IDs. | Creates `ApplicationReview(review_status='resubmission_requested')`; unlocks credential upload slots; dispatches notification `APP_CHANGES_REQUESTED`. | `professional.application.changes_requested` |
| T07 | `changes_requested` | `resubmit_documents` | `under_review` | Applicant | Replacement `CredentialDocument` uploaded for each flagged credential. | Updates `updated_at`; re-locks upload slots; alerts assigned verifier; resets review SLA. | `professional.application.resubmitted` |
| T08 | `changes_requested` | `withdraw_application` | `withdrawn` | Applicant | Application in `changes_requested` state. | Sets `status = 'withdrawn'`; releases reviewer assignment. | `professional.application.withdrawn` |
| T09 | `changes_requested` | `expire_request` (Sweeper) | `withdrawn` / `rejected` | System Scheduler | `now() > updated_at + INTERVAL '30 days'` without applicant resubmission. | Automatically closes abandoned application; notifies applicant. | `professional.application.request_expired` |
| T10 | `under_review` | `reject_application` | `rejected` | Staff (`credential_verifier`, `compliance_officer`) | Verifier enters mandatory `decision_reason` citing statutory ineligibility or fraudulent evidence. | Creates `ApplicationReview(review_status='rejected')`; sets `status = 'rejected'`; dispatches notification; applies 90-day reapplication cooldown. | `professional.application.rejected` |
| T11 | `under_review` | `approve_application` | `approved` | Staff (`credential_verifier`, `clinical_director`) | Every mandatory credential has `verification_status == 'verified'`; verifier notes documented. | Creates `ApplicationReview(review_status='approved')`; sets `status = 'approved'`; triggers practice authorization pipeline. | `professional.application.approved` |
| T12 | `approved` | `issue_authorization` | `authorized` | System / Staff (`compliance_officer`) | `expires_at > now()`; `expires_at <= MIN(mandatory_license.expiry_date)`. | Inserts/Updates `ProfessionalAuthorization(authorization_status='authorized')`; grants `professional` role in `UserRole`; sets `professional_profiles.is_published = True`. | `professional.authorization.issued` |
| T13 | `authorized` | `impose_restrictions` | `restricted` | Staff (`clinical_director`, `compliance_officer`) | Clinical justification entered ($\ge$ 10 chars); restriction text populated. | Sets `authorization_status = 'restricted'`, updates `restrictions` column; flags profile directory badge. | `professional.authorization.restricted` |
| T14 | `restricted` | `lift_restrictions` | `authorized` | Staff (`clinical_director`) | Supervision completed or conditions satisfied. | Sets `authorization_status = 'authorized'`, clears `restrictions`. | `professional.authorization.reinstated` |
| T15 | `authorized` / `restricted` | `suspend_authorization` | `suspended` | Staff (`compliance_officer`) | Formal disciplinary complaint or ethics investigation; reason entered ($\ge$ 10 chars). | Sets `authorization_status = 'suspended'`; sets `professional_profiles.is_published = False`; cancels pending unconfirmed bookings; freezes calendar; **`users.account_status` remains `active`**. | `professional.authorization.suspended` |
| T16 | `suspended` | `reinstate_authorization` | `authorized` | Staff (`compliance_officer`) | Investigation cleared; attached licenses re-verified and unexpired (`now() < expires_at`). | Sets `authorization_status = 'authorized'`; sets `is_published = True`; unfreezes booking calendar. | `professional.authorization.reinstated` |
| T17 | `authorized` / `restricted` | `expire_authorization` | `expired` | System Sweeper | `now() >= expires_at` without approved renewal credential. | Sets `authorization_status = 'expired'`; sets `is_published = False`; calendar frozen; notifies practitioner; **`users.account_status` remains `active`**. | `professional.authorization.expired` |
| T18 | `expired` | `renew_authorization` | `authorized` | Staff (`credential_verifier`) | Replacement statutory license verified; new `expires_at` established. | Sets `authorization_status = 'authorized'`; updates `expires_at`; sets `is_published = True`. | `professional.authorization.renewed` |
| T19 | `authorized` / `restricted` / `suspended` | `revoke_authorization` | `revoked` | Staff (`compliance_officer`) | Regulatory board official strike-off order or severe criminal breach. | Sets `authorization_status = 'revoked'`; revokes `professional` role from `UserRole`; permanent directory delisting; **`users.account_status` remains `active`**. | `professional.authorization.revoked` |

---

## 3. Application Submission Mechanics & Eligibility Boundaries

### 3.1 Eligibility Prerequisites
Before an applicant can initialize or submit a `ProfessionalApplication`, the platform enforces strict identity prerequisites:
1. **Authenticated User Anchor**: The caller must present a valid session cookie `psychhub_session` resolving to an active `AuthenticatedPrincipal`.
2. **Account Status Verification**: `users.account_status == 'active'`. (Users with `pending_verification`, `suspended`, or `deactivated` status are rejected with HTTP `403 Forbidden`).
3. **Email Verification**: `users.email_verified == True`. (Unverified email addresses cannot apply; rejected with HTTP `403 Forbidden` and error code `EMAIL_VERIFICATION_REQUIRED`).
4. **Age Boundary Invariant**: Practitioners must be adults legally capable of clinical licensure ($\text{Age} \ge 18$). (Under-18 accounts are strictly barred from professional application; no guardian accounts or child practitioner registrations are permitted).
5. **No Concurrent Application**: An applicant may only have one active application at any given time. If an application with status `submitted`, `under_review`, or `changes_requested` exists for the user, attempts to initialize a new application are rejected with HTTP `409 Conflict`.

### 3.2 Pre-Submission Validation Rules
When an applicant transitions an application from `draft` to `submitted` via `POST /api/v1/professionals/applications/mine/submit`, the backend executes the following atomic validation checks:
1. **Category Selection**: `category_id` must reference an active `ProfessionalCategory` (`is_active == True`).
2. **Personal Statement**: `personal_statement` must be populated with meaningful text of length $50 \le \text{length} \le 5000$ characters.
3. **Experience Threshold**: `years_of_experience` must be a non-negative integer ($0 \le \text{years} \le 70$).
4. **Mandatory Licensing Check**:
   - If `category.requires_licensing == True`:
     - The applicant's `ProfessionalProfile` must have at least one `ProfessionalCredential` where `credential_type == 'license'`.
     - Each required license must have at least one linked `CredentialDocument` record.
     - The license `expiry_date` must be strictly in the future ($\text{expiry\_date} > \text{date.today()}$).
     - The license `issue_date` must precede or equal today ($\text{issue\_date} \le \text{date.today()}$).
5. **Academic Degree Check**:
   - Clinical practitioner categories (Psychiatrist, Psychologist, Counsellor, MFT, Social Worker) must attach at least one `ProfessionalCredential` of type `degree` accompanied by a diploma or graduation transcript document.
6. **Malpractice Insurance Check**:
   - Categories requiring mandatory professional indemnity must supply a credential of type `malpractice_insurance` with active validity dates.

### 3.3 Draft Persistence and Idempotency
- Applicants may save partial progress in the `draft` state indefinitely.
- The submission endpoint is idempotent: duplicate submission requests while an application is already in `submitted` or `under_review` return HTTP `200 OK` with the existing application payload without re-triggering side effects.

---

## 4. Qualification & Credential Evidence Typology

Credentials attached to a professional profile are stored in `professional_credentials` and categorized into five distinct clinical evidence types.

```
                                  ┌──────────────────────────────────────────────┐
                                  │      Professional Credential Typology        │
                                  └──────────────────────┬───────────────────────┘
                                                         │
             ┌───────────────────────┬───────────────────┴───────────────────┬───────────────────────┐
             │                       │                                       │                       │
             ▼                       ▼                                       ▼                       ▼
┌─────────────────────────┐ ┌─────────────────────────┐ ┌─────────────────────────┐ ┌─────────────────────────┐
│       1. degree         │ │       2. license        │ │  3. board_cert        │ │ 4. malpractice_ins    │
├─────────────────────────┤ ├─────────────────────────┤ ├─────────────────────────┤ ├─────────────────────────┤
│ Academic graduation     │ │ Statutory practicing    │ │ Specialist fellowship   │ │ Professional liability  │
│ certificate, transcript,│ │ license issued by legal │ │ or board certification  │ │ indemnity policy        │
│ university accreditation│ │ board (KMPDC/KPA/KCPA)  │ │ (Royal College, BCBA)   │ │ covering clinical claims│
└─────────────────────────┘ └─────────────────────────┘ └─────────────────────────┘ └─────────────────────────┘
                                                         │
                                                         ▼
                                            ┌─────────────────────────┐
                                            │ 5. supervision_contract │
                                            ├─────────────────────────┤
                                            │ Clinical supervision    │
                                            │ contract for associates/│
                                            │ candidates & interns    │
                                            └─────────────────────────┘
```

### 4.1 Credential Type 1: Academic Degree (`degree`)
- **Purpose**: Verifies foundational academic qualification and clinical education.
- **Issuing Authority**: Accredited tertiary university or medical school (e.g. University of Nairobi, Moi University, Kenyatta University, accredited foreign institutions).
- **Required Fields**:
  - `credential_type`: `'degree'`
  - `issuing_authority`: Name of accredited institution
  - `credential_number`: Degree certificate serial number or student graduation roll number
  - `issue_date`: Date of graduation or degree conferral
  - `expiry_date`: Set to distant sentinel date (`9999-12-31`) as academic degrees do not expire
- **Evidence Asset**: Scanned copy of original graduation certificate or official sealed transcript (`CredentialDocument`).

### 4.2 Credential Type 2: Statutory Practicing License (`license`)
- **Purpose**: Verifies current legal entitlement to practice mental healthcare under national law.
- **Issuing Authority**: Statutory regulatory authority:
  - Psychiatrist: **Kenya Medical Practitioners and Dentists Council (KMPDC)** `[NEEDS CONFIRMATION & APPROVAL]`
  - Psychologist: **Kenya Psychological Association (KPA)** / Statutory Board `[NEEDS CONFIRMATION & APPROVAL]`
  - Counsellor: **Kenya Counsellors and Psychologists Association (KCPA)** `[NEEDS CONFIRMATION & APPROVAL]`
  - International: General Medical Council (GMC), Health and Care Professions Council (HCPC), American Psychological Association (APA) `[NEEDS CONFIRMATION & APPROVAL]`
- **Required Fields**:
  - `credential_type`: `'license'`
  - `issuing_authority`: Official name of statutory board
  - `credential_number`: Official practicing license / registration number
  - `issue_date`: Start date of current annual practicing license
  - `expiry_date`: Official license expiration date (typically December 31 of current calendar year or 12 months from issue)
- **Constraint**: `expiry_date > issue_date`.
- **Evidence Asset**: High-resolution scan of current annual practicing license certificate or retention certificate.

### 4.3 Credential Type 3: Board Certification (`board_certification`)
- **Purpose**: Verifies specialized clinical competencies, post-residency fellowships, or sub-specialty board credentials (e.g., Child & Adolescent Psychiatry, Neuropsychology, Addictions Therapy).
- **Issuing Authority**: Accredited professional college or specialty board (e.g., East African College of Psychiatrists, American Board of Professional Psychology).
- **Required Fields**:
  - `credential_type`: `'board_certification'`
  - `issuing_authority`: Certifying board name
  - `credential_number`: Certificate / Diplomate ID
  - `issue_date`: Certification award date
  - `expiry_date`: Recertification deadline date (or `9999-12-31` if lifetime)
- **Evidence Asset**: Board certification diploma or formal letter of standing.

### 4.4 Credential Type 4: Malpractice Insurance (`malpractice_insurance`)
- **Purpose**: Protects clients and platform by verifying adequate professional indemnity / medical negligence underwriting coverage.
- **Issuing Authority**: Licensed insurance underwriter (e.g., APA Insurance, Jubilee Insurance, CIC Group, statutory medical defense unions).
- **Required Fields**:
  - `credential_type`: `'malpractice_insurance'`
  - `issuing_authority`: Insurance underwriting firm
  - `credential_number`: Insurance policy number
  - `issue_date`: Policy inception date
  - `expiry_date`: Policy expiration / renewal date
- **Coverage Standards**:
  - Medical/Psychiatric: Minimum coverage KES 10,000,000 (or statutory equivalent).
  - Psychological/Counseling: Minimum coverage KES 5,000,000 (or statutory equivalent).
- **Evidence Asset**: Current Policy Schedule or Certificate of Professional Indemnity Insurance.

### 4.5 Credential Type 5: Clinical Supervision Contract (`supervision_contract`)
- **Purpose**: Mandatory for provisional practitioners, associate counselors, psychology interns, or practitioners under conditional practice restrictions.
- **Issuing Authority**: Licensed supervising clinician and their professional practice or accredited clinic.
- **Required Fields**:
  - `credential_type`: `'supervision_contract'`
  - `issuing_authority`: Supervising clinician's full name, license number, and clinical practice
  - `credential_number`: Supervision agreement reference ID
  - `issue_date`: Inception date of supervisory agreement
  - `expiry_date`: Supervision contract termination or annual review date
- **Evidence Asset**: Fully executed Clinical Supervision Contract and supervisor's verified practicing license.

---

## 5. Private Document Storage & Cloudflare R2 Abstraction

PsychHub strictly adheres to the **Zero-Binary Relational Storage Constraint**:
$$\text{Storage}(\text{PostgreSQL}) = \text{Metadata Only}; \quad \text{Storage}(\text{Binaries}) = \text{Cloudflare R2}$$

### 5.1 Storage Architecture & Group A Contract Ingestion
All credential document uploads and downloads consume the Group A Storage Abstraction (`contracts.storage.provider.v1` / `IStorageService`) using the protected storage tier (`StorageTier.PROTECTED_RESOURCES`).

```
Applicant Browser                     FastAPI Monolith                    Cloudflare R2 Bucket
      │                                      │                                      │
      │ 1. POST /credentials/upload-intent    │                                      │
      │    (filename, mime_type, file_size)  │                                      │
      ├─────────────────────────────────────►│                                      │
      │                                      │ Validate MIME & Size                 │
      │                                      │ Generate Storage Key                 │
      │                                      │ Call IStorageService.presigned_put   │
      │ 2. Return 201 Created                ├─────────────────────────────────────►│
      │    (upload_url, storage_ref, 900s)   │                                      │
      │◄─────────────────────────────────────┤                                      │
      │                                                                             │
      │ 3. HTTP PUT binary payload (with x-amz-checksum-sha256)                     │
      ├────────────────────────────────────────────────────────────────────────────►│
      │                                                                             │
      │ 4. POST /credentials/confirm-upload                                         │
      │    (storage_ref, sha256_checksum)    │                                      │
      ├─────────────────────────────────────►│                                      │
      │                                      │ Verify object exists in R2           │
      │                                      │ Verify checksum match                │
      │                                      │ INSERT INTO credential_documents     │
      │                                      │ Enqueue ARQ ClamAV scan              │
      │ 5. Return 201 Created (document_id)  │                                      │
      │◄─────────────────────────────────────┤                                      │
```

### 5.2 Upload Constraints & Verification Parameters
1. **Permitted MIME Types**:
   - `application/pdf`
   - `image/jpeg`
   - `image/png`
   *(All executable formats `.exe`, `.sh`, `.bat`, `.cmd`, script archives `.zip`, `.tar`, and office documents `.docx`, `.xlsx` are strictly rejected with HTTP `422 Unprocessable Entity`)*.
2. **File Size Limit**:
   - Maximum upload size: **20 MB** ($20,971,520 \text{ bytes}$). Files exceeding 20 MB are rejected before presigned URL generation.
   - Minimum file size: **1 KB** ($1,024 \text{ bytes}$). Zero-byte files are rejected.
3. **Presigned URL Expiration**:
   - Presigned upload URL TTL: **15 minutes** (900 seconds).
   - Presigned download URL TTL: **15 minutes** (900 seconds).
4. **Canonical Object Key Naming Taxonomy**:
   Storage references follow the deterministic structure:
   `r2://psychhub-production-media/credentials/{applicant_user_id}/{credential_id}/{sha256_prefix8}_{sanitized_filename}`

### 5.3 Asynchronous Antivirus & Malware Scanning Pipeline
Following upload confirmation (`POST /confirm-upload`), the backend enqueues an asynchronous scanning job via the Redis ARQ queue (`psychhub_jobs`):
1. **Scan Execution**: ClamAV daemon container fetches the streaming binary from Cloudflare R2 using internal endpoint.
2. **Clean File**:
   - `credential_documents` remains in good standing.
   - Verifier is permitted to generate download URLs.
3. **Infected / Corrupted File**:
   - Object is immediately copied to quarantine bucket (`psychhub-quarantine-isolated`) and deleted from `psychhub-production-media`.
   - `credential_documents` record is flagged as quarantined.
   - Security incident event `security.malware.detected` emitted to `audit_events`.
   - Practitioner notified to re-upload clean evidence.

---

## 6. Sensitive Access Logging Protocol (Group F Integration)

Because credential artifacts contain sensitive personal data (Kenyan National ID cards, passports, personal academic transcripts, home addresses), all document accesses are strictly audited under Group F's Sensitive Access Logging Specification (`09_Sensitive_Access_Logging_Specification.md`).

### 6.1 Database Schema Integration: `sensitive_access_events`
Every document view or download request to `GET /api/v1/admin/professionals/credentials/{id}/documents/{doc_id}/download-url` writes synchronously to `sensitive_access_events`:

```sql
INSERT INTO sensitive_access_events (
    id,
    accessor_user_id,
    accessor_role,
    target_data_domain,
    target_record_id,
    access_reason,
    action_type,
    ip_address,
    accessed_at
) VALUES (
    gen_random_uuid(),
    :current_user_id,
    :active_role,
    'credential_document',
    :document_id,
    :access_reason,
    'download',
    :client_ip,
    clock_timestamp()
);
```

### 6.2 Mandatory Justification Rules
1. **Minimum Length Guard**: The caller must provide an `access_reason` query or body parameter of at least **10 characters** (maximum 1,000 characters).
2. **Rejection of Trivial Placeholders**: Justifications consisting of trivial text (e.g. "viewing", "checking", "test123456", "asdfasdfas") fail validation with HTTP `422 Unprocessable Entity` (`ACCESS_REASON_INVALID`).
3. **Valid Justification Examples**:
   - `"Verification of KMPDC medical practicing license against online board register"`
   - `"Reviewing university graduation transcript for clinical psychology master's degree"`
   - `"Auditing professional indemnity coverage limit for telepsychiatry compliance"`

### 6.3 Presigned URL Token Redaction Invariant
**Strict Security Invariant**: Under NO circumstances may presigned URLs containing cryptographic authentication tokens, secret signatures, or HMAC keys be persisted in database audit logs.
- When generating presigned Cloudflare R2 download URLs:
  `https://r2.psychhub.internal/credentials/user_123/license.pdf?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Signature=abcd1234...`
- The logging interceptor MUST sanitize the reference by stripping all query parameters before persisting to `sensitive_access_events` or `audit_events`:
  ```python
  def strip_presigned_signatures(url: str) -> str:
      """Strip query string parameters containing HMAC signatures before audit logging."""
      return url.split("?")[0] if "?" in url else url
  ```

### 6.4 Engine-Level Audit Immutability
The `sensitive_access_events` table is protected by a PostgreSQL engine trigger (`trg_sensitive_access_events_immutability`) that rejects all `UPDATE` and `DELETE` operations with SQLState `28000` (invalid authorization specification), guaranteeing an append-only audit trail.

---

## 7. Reviewer Moderation, Roles & Operational Decisions

Vetting operations integrate directly with Group F administrative roles and workflows (`04_Professional_and_Programme_Moderation_Workflows.md`, `14_Authorization_Matrix.md`).

### 7.1 Administrative Roles in Professional Verification

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                           Administrative Roles                              │
└──────────────────────────────────────┬──────────────────────────────────────┘
                                       │
         ┌─────────────────────────────┼─────────────────────────────┐
         │                             │                             │
         ▼                             ▼                             ▼
┌─────────────────────────┐   ┌─────────────────────────┐   ┌─────────────────────────┐
│   credential_verifier   │   │   compliance_officer    │   │    clinical_director    │
├─────────────────────────┤   ├─────────────────────────┤   ├─────────────────────────┤
│ - First-line review     │   │ - Disciplinary lead     │   │ - Clinical exceptions   │
│ - Board registry check  │   │ - Practice suspension   │   │ - Scope restrictions    │
│ - Resubmission requests │   │ - Practice reinstatement│   │ - Supervision contracts │
│ - Application approval  │   │ - Practice revocation   │   │ - Foreign degrees       │
└─────────────────────────┘   └─────────────────────────┘   └─────────────────────────┘
```

1. **`credential_verifier`**:
   - Claims submitted applications from the unassigned queue.
   - Inspects credential documents and checks board registries.
   - Issues `changes_requested` for deficient evidence.
   - Issues `approved` or `rejected` review decisions.
2. **`compliance_officer`**:
   - Oversees vetting disputes and regulatory inquiries.
   - Executes practice suspensions (`suspended`) upon formal client grievance or board notification.
   - Executes practice reinstatements (`authorized`) following disciplinary clearance.
   - Executes permanent practice revocations (`revoked`) following board deregistration.
3. **`clinical_director`**:
   - Evaluates foreign medical and psychological qualifications.
   - Evaluates non-standard degree programs or supervised internship hours.
   - Approves and defines conditional practice bounds (`restricted`), such as `"Supervised Practice Only"` or `"Adults 18+ Only"`.

### 7.2 Review Claiming and Self-Review Prohibition
1. **Queue Claiming**:
   - Submitted applications appear in the verifier pool sorted by `submitted_at ASC` (FIFO).
   - Verifier calls `POST /api/v1/admin/professionals/applications/{id}/claim`.
   - Application status transitions to `under_review`.
2. **Self-Review Prohibition Guard**:
   - **Strict Rule**: A reviewer is strictly prohibited from reviewing, approving, or verifying their own professional application.
   - **Enforcement**: If `principal.user_id == application.user_id`, the API immediately raises HTTP `403 Forbidden` (`SELF_REVIEW_PROHIBITED`).

### 7.3 Multi-Stage Review Gates
A complete professional verification evaluation executes across four sequential review gates:
1. **Gate 1: Document Integrity & Legibility**:
   - Document opens cleanly, checksum verified, virus scan clean.
   - Name on document matches `users` identity and official identity card.
2. **Gate 2: Primary Source Registry Verification**:
   - Verifier accesses statutory board register (KMPDC, KPA, KCPA).
   - Confirms license number, practitioner category, and "Active / In Good Standing" status.
   - Documents verification in `credential_verifications` (`verification_method = 'registry_lookup'`).
3. **Gate 3: Insurance & Liability Verification**:
   - Confirms active malpractice policy number, validity dates, and minimum indemnity limits.
4. **Gate 4: Final Decision Formulation**:
   - Verifier records overall decision in `application_reviews` (`review_status = 'approved'` | `'rejected'` | `'resubmission_requested'`).

---

## 8. Information Requests and Re-Submission Loops

When uploaded evidence is deficient (e.g. illegible photograph, expired license certificate, missing degree transcript, mismatched legal name), the verifier initiates an information request loop.

```
       [ Under Review ]
              │
              │ request_changes (Verifier specifies deficient credentials & notes)
              ▼
    [ Changes Requested ]
              │
              ├──────────────────────────────────┐
              │ resubmit_documents               │ expire_request (30-day inactivity)
              │ (Applicant uploads replacements) │
              ▼                                  ▼
       [ Under Review ]                    [ Withdrawn ]
```

### 8.1 Change Request Execution
1. Verifier calls `POST /api/v1/admin/professionals/applications/{id}/request-changes` with:
   - `deficiency_notes`: Itemized explanation of deficiency (minimum 10 characters).
   - `flagged_credential_ids`: List of specific UUIDs requiring replacement.
2. Application state transitions to `changes_requested`.
3. An `ApplicationReview` entry is recorded with `review_status = 'resubmission_requested'`.
4. Automated notification (`APP_CHANGES_REQUESTED`) dispatched to applicant containing verifier notes.
5. In the database, the flagged `professional_credentials` records have their `verification_status` updated to `'rejected'`.

### 8.2 Applicant Correction Workflow
1. When applicant views their application dashboard:
   - Application status displays as "Action Required: Information Requested".
   - Verifier deficiency notes are prominently presented.
   - Core biographical fields (headline, bio, rates) remain locked to prevent unreviewed alterations.
   - Upload slots are enabled exclusively for the flagged credentials.
2. Applicant uploads replacement evidence via the standard presigned R2 upload flow.
3. Applicant calls `POST /api/v1/professionals/applications/mine/resubmit`.
4. Backend verifies that every flagged credential has a new confirmed `CredentialDocument`.
5. Application transitions back to `under_review`.
6. Assigned verifier receives priority notification `APP_RESUBMITTED` and review SLA timer resets.

### 8.3 Expiration of Abandoned Requests
- If an applicant fails to submit replacement evidence within **30 calendar days** of `changes_requested`:
- The automated background sweeper executes:
  - Transitions application status to `withdrawn` (or `rejected` per platform policy).
  - Emits audit event `professional.application.request_expired`.
  - Releases verifier queue claim.
  - Sends final closure notice to applicant.

---

## 9. Approval, Rejection, and Withdrawal Mechanics

### 9.1 Approval Mechanics & Practice Activation
When all attached mandatory credentials have achieved `verification_status == 'verified'`:
1. Verifier calls `POST /api/v1/admin/professionals/applications/{id}/approve`.
2. **Atomic Transaction Execution**:
   - `ApplicationReview` recorded with `review_status = 'approved'`.
   - `professional_applications.status` updated to `'approved'`.
   - `ProfessionalAuthorization` created or updated:
     - `authorization_status = 'authorized'`
     - `authorized_by_user_id = principal.user_id`
     - `authorized_at = clock_timestamp()`
     - `expires_at = MIN(mandatory_credential.expiry_date)` across all verified licenses
     - `restrictions = NULL` (unless conditional restrictions applied)
   - Grant role: If user lacks `professional` role in `user_roles`, role record is inserted.
   - Profile activation: `professional_profiles.is_published` set to `True`.
   - Outbox event `professional.application.approved` and `professional.authorization.issued` emitted.
   - Congratulatory onboarding notification dispatched to applicant.

### 9.2 Rejection Mechanics & Cooldown Safeguards
If an applicant fails verification (e.g., fraudulent credentials, disciplinary strike-off by regulatory council, failure to meet statutory education thresholds):
1. Verifier calls `POST /api/v1/admin/professionals/applications/{id}/reject`.
2. Verifier must supply a documented `decision_reason` citing statutory ineligibility.
3. **Atomic Execution**:
   - `ApplicationReview` recorded with `review_status = 'rejected'` and `decision_reason`.
   - `professional_applications.status` updated to `'rejected'`.
   - Professional role is NOT granted.
   - Profile remains unpublished (`is_published = False`).
   - Underlying `users.account_status` remains strictly `'active'`.
4. **Reapplication Cooldown Period**:
   - The applicant is barred from submitting a new application for a cooldown duration of **90 calendar days**.
   - Attempting to call `POST /applications` before cooldown expiry returns HTTP `429 Too Many Requests` (`APPLICATION_COOLDOWN_ACTIVE`).

### 9.3 Voluntary Withdrawal Safeguards
1. An applicant may voluntarily withdraw their application while in `draft`, `submitted`, or `changes_requested` state by calling `POST /api/v1/professionals/applications/mine/withdraw`.
2. Application transitions to `withdrawn`.
3. If a verifier has claimed the case, the claim is released.
4. Withdrawal is non-punitive: no cooldown period applies; the user may start a fresh application at any time.

---

## 10. Decoupled Professional Authorization Architecture

A foundational architectural requirement of PsychHub is the **absolute operational decoupling** between a user's human identity and their professional practice authorization.

$$\text{User.account\_status} \perp \text{ProfessionalAuthorization.authorization\_status}$$

### 10.1 Multi-Tier Operational Matrix

| User Account Status (`users.account_status`) | Authorization Status (`authorization_status`) | Profile Published (`is_published`) | Public Search Directory | Can Accept Client Bookings? | Can Log In & Access Learning? | Operational Scenario |
|---|---|---|---|---|---|---|
| `active` | `pending` | `False` | Hidden | No | **Yes** | Applicant undergoing vetting; full access to client/learner tools. |
| `active` | `authorized` | `True` | **Visible** | **Yes** | **Yes** | Active, verified mental health practitioner in good standing. |
| `active` | `restricted` | `True` (Badge) | **Visible (Flagged)** | **Conditional** | **Yes** | Practice subject to scope bounds (e.g. "Adults Only", "Supervised"). |
| `active` | `suspended` | `False` | Hidden | No | **Yes** | Practice frozen during disciplinary inquiry; personal client account intact. |
| `active` | `expired` | `False` | Hidden | No | **Yes** | Annual license expired; can log in to upload renewal documents. |
| `active` | `revoked` | `False` | Hidden | No | **Yes** | Permanent board strike-off; clinical role stripped; personal account intact. |
| `suspended` | `authorized` / `any` | `False` | Hidden | No | **No** | Account-level fraud / credential compromise; all logins blocked. |
| `deactivated` | `any` | `False` | Hidden | No | **No** | Account deleted / GDPR right to erasure executed. |

### 10.2 Practice Scope Restrictions (`restricted`)
- When a practitioner is authorized under supervision or restricted to specific populations, `clinical_director` sets `authorization_status = 'restricted'` and documents conditions in `restrictions`.
- Directory listings display the restriction badge (e.g. `"Supervised Clinical Practice"`).
- Booking engine enforces programmatic constraints (e.g. rejecting bookings for minors if restriction specifies `"Adults 18+ Only"`).

### 10.3 Disciplinary Practice Suspension (`suspended`)
- Triggered by `compliance_officer` upon receipt of statutory grievance or ethical complaint.
- **Immediate Side Effects**:
  - `professional_authorizations.authorization_status = 'suspended'`.
  - `professional_profiles.is_published = False`.
  - Public directory immediately hides practitioner profile.
  - Group D booking engine freezes availability calendar and cancels pending unconfirmed session requests.
  - **Preservation Invariant**: `users.account_status` remains strictly `'active'`. The practitioner can continue accessing their personal therapy records, enrolled educational programmes, and past accounting receipts.

### 10.4 Practice Reinstatement (`authorized`)
- Upon conclusion of disciplinary investigation with favorable clearance:
- `compliance_officer` calls `POST /api/v1/admin/professionals/authorizations/{profile_id}/reinstate`.
- Verifies that underlying licenses have not expired during the suspension period.
- `authorization_status` transitions back to `'authorized'`.
- `professional_profiles.is_published` toggles to `True`; booking calendar reopens.

### 10.5 Permanent Practice Revocation (`revoked`)
- Triggered upon official gazetted deregistration or strike-off order from statutory licensing council (KMPDC, KCPA, KPA).
- `authorization_status` transitions to `'revoked'`.
- Role `professional` permanently stripped from `user_roles`.
- Future professional applications permanently barred for that national identity number.
- `users.account_status` remains `'active'` for personal client usage unless independent fraud grounds warrant account deactivation.

---

## 11. Credential Expiry Sweepers, Renewal Triggers & Grace Periods

### 11.1 The Expiration Ceiling Invariant
A practitioner's practice authorization validity is bounded by their earliest statutory credential expiration:
$$\text{ProfessionalAuthorization.expires\_at} \le \min_{c \in \text{MandatoryLicenses}}(\text{c.expiry\_date})$$

### 11.2 Automated Expiration Background Sweeper
An automated background task runs periodically (hourly cron) via the ARQ job runner:
```python
async def sweep_expired_professional_authorizations(db: AsyncSession):
    """Hourly background sweep transitioning lapsed practitioner authorizations."""
    now_utc = datetime.now(timezone.utc)
    
    # 1. Query authorizations that have expired
    stmt = (
        update(ProfessionalAuthorization)
        .where(
            ProfessionalAuthorization.authorization_status == "authorized",
            ProfessionalAuthorization.expires_at <= now_utc,
        )
        .values(
            authorization_status="expired",
            updated_at=now_utc,
        )
        .returning(ProfessionalAuthorization.professional_profile_id)
    )
    result = await db.execute(stmt)
    expired_profile_ids = result.scalars().all()
    
    # 2. Unpublish profiles
    if expired_profile_ids:
        await db.execute(
            update(ProfessionalProfile)
            .where(ProfessionalProfile.id.in_(expired_profile_ids))
            .values(is_published=False, updated_at=now_utc)
        )
        
        # 3. Emit domain events to notify Group D (Bookings) and Group F (Notifications)
        for profile_id in expired_profile_ids:
            await emit_domain_event(
                "professional.authorization.expired",
                {"professional_profile_id": str(profile_id), "expired_at": now_utc.isoformat()},
            )
            
    await db.commit()
```

### 11.3 Multi-Stage Renewal Notification Schedule
To ensure continuity of care, the platform executes scheduled renewal reminder triggers prior to credential expiration:
- **T - 60 Days**: Informational Renewal Notice (`LIC_EXPIRY_INFO`) advising practitioner to begin board renewal application.
- **T - 30 Days**: Action-Required Notice (`LIC_EXPIRY_WARNING`) providing a one-click renewal evidence upload link.
- **T - 7 Days**: Urgent Expiration Warning (`LIC_EXPIRY_URGENT`) alerting practitioner that profile unpublishing and calendar freeze will occur in 7 days.
- **T - 0 Days**: Expiration Alert (`LIC_EXPIRED`) confirming practice authorization expiration and profile unpublishing.

### 11.4 Statutory Grace Period Policy
- PsychHub supports a configurable **14-day administrative grace period** `[NEEDS CONFIRMATION & APPROVAL]`.
- During the grace period ($T \le \text{now} \le T + 14 \text{ days}$):
  - If a renewal receipt or temporary practicing letter has been submitted, profile displays a `"Renewal in Progress"` badge.
  - Active existing client bookings proceed uninterrupted.
  - New client bookings are frozen.
- If verified annual license is not approved by Day 14, authorization transitions to `expired` and profile is fully unpublished.

---

## 12. Comprehensive REST API Endpoint Specification

All endpoints reside under `/api/v1` and require authenticated session cookies (`psychhub_session`).

### 12.1 Applicant Onboarding Endpoints

#### 12.1.1 Initialize / Create Draft Application
- **Method / Path**: `POST /api/v1/professionals/applications`
- **Auth**: `AuthenticatedPrincipal` (`account_status = 'active'`, `email_verified = True`)
- **Request Body**:
  ```json
  {
    "category_code": "counsellor",
    "personal_statement": "Dedicated to community cognitive behavioral therapy and grief counseling.",
    "years_of_experience": 8
  }
  ```
- **Responses**:
  - `201 Created`: Application created in `draft` state.
  - `400 Bad Request`: Validation failure (statement too short, negative experience).
  - `403 Forbidden`: Email not verified or age under 18.
  - `404 Not Found`: Category code does not exist.
  - `409 Conflict`: Active application already exists.
  - `429 Too Many Requests`: Cooldown period active following previous rejection.

#### 12.1.2 Get My Application
- **Method / Path**: `GET /api/v1/professionals/applications/mine`
- **Auth**: `AuthenticatedPrincipal`
- **Response**: `200 OK` with full application detail, attached credentials, documents, and review history.

#### 12.1.3 Add Credential Record
- **Method / Path**: `POST /api/v1/professionals/credentials`
- **Auth**: `AuthenticatedPrincipal`
- **Request Body**:
  ```json
  {
    "credential_type": "license",
    "issuing_authority": "Kenya Counsellors and Psychologists Association (KCPA) [NEEDS CONFIRMATION & APPROVAL]",
    "credential_number": "KCPA-LIC-2026-9921",
    "issue_date": "2026-01-01",
    "expiry_date": "2026-12-31"
  }
  ```
- **Responses**:
  - `201 Created`: Credential added with `verification_status = 'unverified'`.
  - `422 Unprocessable Entity`: `expiry_date <= issue_date` or invalid `credential_type`.
  - `409 Conflict`: Credential number already registered to another practitioner.

#### 12.1.4 Request Document Upload Intent (Cloudflare R2 Presigned PUT)
- **Method / Path**: `POST /api/v1/professionals/credentials/{id}/upload-intent`
- **Auth**: `AuthenticatedPrincipal` (Owner of credential)
- **Request Body**:
  ```json
  {
    "file_name": "kcpa_license_certificate_2026.pdf",
    "mime_type": "application/pdf",
    "file_size_bytes": 1458920
  }
  ```
- **Responses**:
  - `201 Created`:
    ```json
    {
      "upload_url": "https://r2.psychhub.internal/psychhub-production-media/credentials/user_123/cred_456/cert.pdf?X-Amz-Signature=...",
      "storage_ref": "r2://psychhub-production-media/credentials/user_123/cred_456/cert.pdf",
      "expires_in_seconds": 900
    }
    ```
  - `422 Unprocessable Entity`: Prohibited MIME type (e.g. `.exe`) or size > 20 MB.

#### 12.1.5 Confirm Upload and Bind Document
- **Method / Path**: `POST /api/v1/professionals/credentials/{id}/confirm-upload`
- **Auth**: `AuthenticatedPrincipal` (Owner of credential)
- **Request Body**:
  ```json
  {
    "storage_ref": "r2://psychhub-production-media/credentials/user_123/cred_456/cert.pdf",
    "file_name": "kcpa_license_certificate_2026.pdf",
    "file_size_bytes": 1458920,
    "mime_type": "application/pdf",
    "sha256_checksum": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  }
  ```
- **Responses**:
  - `201 Created`: `CredentialDocument` persisted; scan job enqueued.
  - `400 Bad Request`: Object does not exist in R2 or checksum mismatch.

#### 12.1.6 Submit Application
- **Method / Path**: `POST /api/v1/professionals/applications/mine/submit`
- **Auth**: `AuthenticatedPrincipal`
- **Responses**:
  - `200 OK`: Status transitioned to `submitted`.
  - `422 Unprocessable Entity`: Missing mandatory licenses, documents, or personal statement too short.
  - `400 Bad Request`: Application not in `draft` state.

#### 12.1.7 Resubmit Documents After Changes Requested
- **Method / Path**: `POST /api/v1/professionals/applications/mine/resubmit`
- **Auth**: `AuthenticatedPrincipal`
- **Responses**:
  - `200 OK`: Status transitioned from `changes_requested` to `under_review`.
  - `400 Bad Request`: Flagged credentials have not received updated documents.

#### 12.1.8 Withdraw Application
- **Method / Path**: `POST /api/v1/professionals/applications/mine/withdraw`
- **Auth**: `AuthenticatedPrincipal`
- **Responses**:
  - `200 OK`: Status transitioned to `withdrawn`.
  - `400 Bad Request`: Application already `approved` or `rejected`.

---

### 12.2 Administrative Moderation Endpoints (Group F Integration)

#### 12.2.1 Get Application Review Queue
- **Method / Path**: `GET /api/v1/admin/professionals/applications`
- **Auth**: `credential_verifier`, `compliance_officer`, `clinical_director`
- **Query Params**: `status`, `category`, `limit`, `offset`
- **Response**: `200 OK` with paginated application list.

#### 12.2.2 Claim Application Review
- **Method / Path**: `POST /api/v1/admin/professionals/applications/{id}/claim`
- **Auth**: `credential_verifier`, `compliance_officer`
- **Responses**:
  - `200 OK`: Assigned to reviewer; status set to `under_review`.
  - `403 Forbidden`: Reviewer is the applicant (`SELF_REVIEW_PROHIBITED`).
  - `409 Conflict`: Application already claimed by another verifier.

#### 12.2.3 Secure Document Inspection (Presigned GET with Sensitive Access Logging)
- **Method / Path**: `POST /api/v1/admin/professionals/credentials/{id}/documents/{doc_id}/download-url`
- **Auth**: `credential_verifier`, `compliance_officer`
- **Request Body**:
  ```json
  {
    "access_reason": "Verifying KMPDC practicing license against national register database."
  }
  ```
- **Responses**:
  - `200 OK`:
    ```json
    {
      "download_url": "https://r2.psychhub.internal/psychhub-production-media/credentials/user_123/cred_456/cert.pdf?X-Amz-Signature=...",
      "expires_in_seconds": 900
    }
    ```
  - `422 Unprocessable Entity`: `access_reason` missing or shorter than 10 characters.
  - Side effect: Synchronously writes to `sensitive_access_events` (stripping presigned query parameters).

#### 12.2.4 Record Credential Verification Outcome
- **Method / Path**: `POST /api/v1/admin/professionals/credentials/{id}/verify`
- **Auth**: `credential_verifier`
- **Request Body**:
  ```json
  {
    "verification_method": "registry_lookup",
    "verification_status": "verified",
    "notes": "Verified active registration under KCPA roll number KCPA-LIC-2026-9921. Good standing.",
    "recheck_required_at": "2026-12-31"
  }
  ```
- **Responses**:
  - `200 OK`: Creates `CredentialVerification` row; updates `professional_credentials.verification_status`.

#### 12.2.5 Request Changes / Resubmission
- **Method / Path**: `POST /api/v1/admin/professionals/applications/{id}/request-changes`
- **Auth**: `credential_verifier`
- **Request Body**:
  ```json
  {
    "deficiency_notes": "The uploaded KCPA practicing certificate is illegible and appears partially cropped. Please upload a clear, high-resolution color scan showing the full certificate border and seal.",
    "flagged_credential_ids": ["c4b8b6a2-9e2b-4d5c-9c3f-1b2a3c4d5e6f"]
  }
  ```
- **Responses**:
  - `200 OK`: Transitions status to `changes_requested`; notifies applicant.

#### 12.2.6 Approve Application and Issue Practice Authorization
- **Method / Path**: `POST /api/v1/admin/professionals/applications/{id}/approve`
- **Auth**: `credential_verifier`, `compliance_officer`
- **Request Body**:
  ```json
  {
    "notes": "All credentials and degrees verified against primary source boards. Candidate fully approved.",
    "decision_reason": "Full compliance with Kenyan counseling practice requirements."
  }
  ```
- **Responses**:
  - `200 OK`: Application `approved`; `ProfessionalAuthorization` created with `authorization_status = 'authorized'`; profile published; role granted.
  - `400 Bad Request`: Attached mandatory credentials remain unverified.

#### 12.2.7 Reject Application
- **Method / Path**: `POST /api/v1/admin/professionals/applications/{id}/reject`
- **Auth**: `credential_verifier`, `compliance_officer`
- **Request Body**:
  ```json
  {
    "decision_reason": "Submitted degree institution is not recognized by statutory council; applicant ineligible for professional licensing."
  }
  ```
- **Responses**:
  - `200 OK`: Application `rejected`; cooldown enforced; account preserved.

#### 12.2.8 Suspend Practice Authorization
- **Method / Path**: `POST /api/v1/admin/professionals/authorizations/{profile_id}/suspend`
- **Auth**: `compliance_officer`
- **Request Body**:
  ```json
  {
    "reason": "Temporary suspension pending formal investigation into clinical boundary violation complaint #CMP-2026-081.",
    "disciplinary_reference": "CMP-2026-081"
  }
  ```
- **Responses**:
  - `200 OK`: `authorization_status = 'suspended'`; profile unpublished; bookings frozen; `users.account_status` remains `active`.

#### 12.2.9 Reinstate Practice Authorization
- **Method / Path**: `POST /api/v1/admin/professionals/authorizations/{profile_id}/reinstate`
- **Auth**: `compliance_officer`
- **Request Body**:
  ```json
  {
    "reinstatement_justification": "Ethics committee investigation concluded; no disciplinary violation found. Practitioner cleared for full practice."
  }
  ```
- **Responses**:
  - `200 OK`: `authorization_status = 'authorized'`; profile re-published.

#### 12.2.10 Revoke Practice Authorization
- **Method / Path**: `POST /api/v1/admin/professionals/authorizations/{profile_id}/revoke`
- **Auth**: `compliance_officer`
- **Request Body**:
  ```json
  {
    "statutory_order_reference": "KMPDC-DISC-ORDER-2026-04",
    "reason": "Practitioner struck off national medical register by Kenya Medical Practitioners and Dentists Council [NEEDS CONFIRMATION & APPROVAL]."
  }
  ```
- **Responses**:
  - `200 OK`: `authorization_status = 'revoked'`; professional role revoked; user account preserved.

---

## 13. Physical Database Entity Mapping & Schema Constraints

All models in `database/src/psychhub_db/models/professionals/__init__.py` map 1:1 with Phase 5 physical tables.

### 13.1 Entity Mapping Summary Table

| SQLAlchemy Model | Physical PostgreSQL Table | Primary Key | Critical Foreign Keys & Cascade Rules | Check Constraints & Unique Keys |
|---|---|---|---|---|
| `ProfessionalCategory` | `professional_categories` | `id` (UUID) | None | `uq_professional_categories_code` (`code`) |
| `ProfessionalProfile` | `professional_profiles` | `id` (UUID) | `user_id` -> `users.id` (`ON DELETE CASCADE`) | `uq_professional_profiles_user_id` (`user_id` UNIQUE) |
| `ProfessionalApplication` | `professional_applications` | `id` (UUID) | `user_id` -> `users.id` (`ON DELETE CASCADE`), `category_id` -> `professional_categories.id` | None |
| `ApplicationReview` | `application_reviews` | `id` (UUID) | `application_id` -> `professional_applications.id` (`ON DELETE CASCADE`), `reviewer_user_id` -> `users.id` | None |
| `ProfessionalCredential` | `professional_credentials` | `id` (UUID) | `professional_profile_id` -> `professional_profiles.id` (`ON DELETE CASCADE`) | `ck_pro_cred_dates` (`expiry_date > issue_date`) |
| `CredentialDocument` | `credential_documents` | `id` (UUID) | `credential_id` -> `professional_credentials.id` (`ON DELETE CASCADE`) | `ck_doc_file_size` (`file_size_bytes > 0 AND file_size_bytes <= 20971520`) |
| `CredentialVerification` | `credential_verifications` | `id` (UUID) | `credential_id` -> `professional_credentials.id` (`ON DELETE CASCADE`), `verified_by_user_id` -> `users.id` | None |
| `ProfessionalAuthorization` | `professional_authorizations` | `id` (UUID) | `professional_profile_id` -> `professional_profiles.id` (`ON DELETE CASCADE`), `authorized_by_user_id` -> `users.id` | `uq_professional_authorizations_profile` (`professional_profile_id` UNIQUE) |
| `ProfessionalService` | `professional_services` | `id` (UUID) | `professional_profile_id` -> `professional_profiles.id` (`ON DELETE CASCADE`) | `ck_pro_service_duration` (`duration_minutes > 0`), `ck_pro_service_price` (`price >= 0`) |

---

## 14. Audit Event Taxonomy & Compliance Traceability

All application and authorization actions emit structured audit events conforming to Group A `contracts.events.audit.v1` and Group F `08_Audit_Event_Architecture.md`.

### 14.1 Audit Event Taxonomy

| Event Type | Action Trigger | Actor | Target Resource | Key Metadata |
|---|---|---|---|---|
| `professional.application.initialized` | `POST /applications` | Applicant | `ProfessionalApplication.id` | `category_code` |
| `professional.application.submitted` | `POST /applications/mine/submit` | Applicant | `ProfessionalApplication.id` | `years_of_experience`, `credentials_count` |
| `professional.credential.uploaded` | `POST /credentials/{id}/confirm-upload` | Applicant | `CredentialDocument.id` | `file_name`, `sha256_checksum`, `file_size_bytes` |
| `professional.application.claimed` | `POST /admin/applications/{id}/claim` | Verifier | `ProfessionalApplication.id` | `reviewer_user_id` |
| `professional.credential.verified` | `POST /admin/credentials/{id}/verify` | Verifier | `ProfessionalCredential.id` | `verification_method`, `verification_status` |
| `professional.application.changes_requested` | `POST /admin/applications/{id}/request-changes` | Verifier | `ProfessionalApplication.id` | `flagged_credentials_count`, `notes_snippet` |
| `professional.application.approved` | `POST /admin/applications/{id}/approve` | Verifier | `ProfessionalApplication.id` | `decision_reason` |
| `professional.application.rejected` | `POST /admin/applications/{id}/reject` | Verifier | `ProfessionalApplication.id` | `decision_reason`, `cooldown_days` |
| `professional.application.withdrawn` | `POST /applications/mine/withdraw` | Applicant | `ProfessionalApplication.id` | `withdrawal_reason` |
| `professional.authorization.issued` | `POST /admin/applications/{id}/approve` | Verifier | `ProfessionalAuthorization.id` | `expires_at`, `authorized_by` |
| `professional.authorization.restricted` | `POST /admin/authorizations/{id}/restrict` | Clinical Director | `ProfessionalAuthorization.id` | `restrictions` |
| `professional.authorization.suspended` | `POST /admin/authorizations/{id}/suspend` | Compliance Officer | `ProfessionalAuthorization.id` | `reason`, `disciplinary_reference` |
| `professional.authorization.reinstated` | `POST /admin/authorizations/{id}/reinstate` | Compliance Officer | `ProfessionalAuthorization.id` | `reinstatement_justification` |
| `professional.authorization.expired` | Background Sweeper | System | `ProfessionalAuthorization.id` | `expired_at` |
| `professional.authorization.revoked` | `POST /admin/authorizations/{id}/revoke` | Compliance Officer | `ProfessionalAuthorization.id` | `statutory_order_reference`, `reason` |

### 14.2 Cryptographic Hash Chaining Invariant
Every row in `audit_events` participates in a SHA-256 linear hash chain:
$$H_i = \text{SHA-256}\left(H_{i-1} \parallel \text{timestamp} \parallel \text{event\_type} \parallel \text{actor\_id} \parallel \text{payload\_json}\right)$$
The resulting hash is persisted in `audit_events.metadata_json._integrity.chain_hash`, providing mathematical proof of chronological ordering and immediate detection of database tampering or row deletion.

---

## 15. Security, Safeguarding & Regulatory Boundaries

### 15.1 Mandatory Boundaries Checklist
- [x] **Zero Professional Privileges by Account Default**: No user gains practitioner privileges simply by signing up.
- [x] **Decoupled Identity Invariant**: Disciplinary suspension, expiration, or revocation NEVER terminates `users.account_status`.
- [x] **Zero-Binary PostgreSQL**: No binary data stored in PostgreSQL; all evidence files reside in private Cloudflare R2 bucket.
- [x] **Sensitive Access Justification**: Viewing or downloading documents requires synchronous logging with minimum 10-character reason. Presigned URL query tokens are strictly redacted from logs.
- [x] **No Invented Regulatory Approvals**: All statutory bodies (KMPDC, KPA, KCPA, KNASW, ICF, GMC, BPS, APA) marked explicitly with `[NEEDS CONFIRMATION & APPROVAL]`.
- [x] **No Minor Practitioners / No Guardian Dashboards**: Practitioners must be $\ge 18$. No under-13 accounts or guardian dashboards exist in this workstream.
- [x] **No Therapeutic Relationship on Onboarding**: Application submission and profile viewing establish zero clinical relationships.
- [x] **No Phase 5 Code or Schema Modification**: Specifications operate strictly over existing Phase 5 database models and Alembic migrations without requiring new tables or altered columns.
