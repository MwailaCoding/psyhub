# Workstream BE-WS03: Professional Onboarding, Credential Verification & Authorization Specification Survey

**Document Identifier:** `SPEC-BE-WS03-SURVEY-01`  
**Author:** `spec_miner_b_verification` (Agent B03/B04 Representative — Survey Phase)  
**Programme:** PsychHub Phase 6 Backend Engineering — Group B  
**Governing Architecture:** Phase 5 Database Baseline (`psychhub_db`), Alembic Migration `031e6e8c762e_initial_schema.py`, E2E Test Suite (`test_workflow_02_professional_verification.py`), Group F Vetting & Governance Specs (`04_Professional_and_Programme_Moderation_Workflows.md`, `08_Audit_Event_Architecture.md`, `09_Sensitive_Access_Logging_Specification.md`, `12_API_and_Event_Contract_Catalogue.md`, `14_Authorization_Matrix.md`), Group A Foundation Architecture (`storage_abstraction_architecture_diagram.md`, `group_b_f_dependency_and_integration_guide.md`).  
**Status:** Complete Engineering Analysis Baseline  
**Timestamp:** 2026-11-10T16:15:00Z  

---

## 1. Executive Summary & Scope Definition

Workstream **BE-WS03** (Professional Onboarding & Verification) governs the regulatory vetting, credential authentication, evidence ingestion, administrative decision-making, and practice authorization of mental health practitioners on the PsychHub platform.

Operating in a healthcare and clinical wellness domain subject to statutory medical and psychological practice acts (e.g., Kenya Medical Practitioners and Dentists Act Cap 253, Counsellors and Psychologists Act No. 14 of 2014, Kenya Data Protection Act 2019), PsychHub strictly enforces the **Zero-Trust Credential Invariant**:
1. **Account Existence Does NOT Grant Professional Privileges**: A registered user account in `users` (even with `account_status = 'active'`) confers strictly client or learner privileges. Professional practice requires an explicit, audited, and approved `ProfessionalAuthorization`.
2. **Decoupled Practice Lifecycle**: A practitioner's practice authorization status (`authorized`, `restricted`, `suspended`, `expired`, `revoked`) is completely decoupled from their underlying human identity (`users.account_status`). Suspension or expiration of practice privileges immediately hides public directory listings and locks booking calendars, while preserving client login, enrolled learning materials, personal therapy history, and tax/billing receipts.
3. **Zero-Binary PostgreSQL Object Storage**: Credential documents (degrees, licenses, insurance policies, national IDs) are stored in Cloudflare R2 private object storage (`psychhub-production-media`). PostgreSQL retains only metadata (`storage_ref`, `sha256_checksum`, `file_size_bytes`, `mime_type`).
4. **Mandatory Sensitive Access Logging**: Every inspection or download of a private credential document is recorded synchronously in `sensitive_access_events` under the `credential_document` domain with a mandatory plain-text clinical/administrative justification (minimum 10 characters).

---

## 2. Authoritative Specification Sources & Codebase Audit

### 2.1 Database Models (`database/src/psychhub_db/models/professionals/__init__.py`)
The authoritative Phase 5 data models defining Domain 2 (Professional Management) comprise:
- **`ProfessionalCategory`** (`professional_categories`): Categorical reference table defining clinical and non-clinical practice types (`code`, `name`, `description`, `requires_licensing`, `regulatory_body`, `is_active`).
- **`ProfessionalProfile`** (`professional_profiles`): Professional persona linked 1:1 to `users.id` (`professional_title`, `headline`, `bio`, `consultation_duration_minutes`, `default_hourly_rate`, `currency`, `is_published`).
- **`ProfessionalApplication`** (`professional_applications`): Vetting and onboarding application instance (`user_id`, `category_id`, `status`, `personal_statement`, `years_of_experience`, `submitted_at`).
- **`ApplicationReview`** (`application_reviews`): Administrative audit log of reviewer evaluations (`application_id`, `reviewer_user_id`, `review_status`, `notes`, `decision_reason`, `reviewed_at`).
- **`ProfessionalCredential`** (`professional_credentials`): Specific qualification or license record (`professional_profile_id`, `credential_type`, `issuing_authority`, `credential_number`, `issue_date`, `expiry_date`, `verification_status`).
- **`CredentialDocument`** (`credential_documents`): Binary asset metadata linked to a credential (`credential_id`, `storage_ref`, `file_name`, `file_size_bytes`, `mime_type`, `sha256_checksum`, `uploaded_at`).
- **`CredentialVerification`** (`credential_verifications`): Verifier's statutory lookup record (`credential_id`, `verified_by_user_id`, `verification_method`, `verification_status`, `notes`, `verified_at`, `recheck_required_at`).
- **`ProfessionalAuthorization`** (`professional_authorizations`): Platform legal license to practice (`professional_profile_id`, `authorization_status`, `authorized_by_user_id`, `authorized_at`, `expires_at`, `restrictions`).
- **`ProfessionalService`** (`professional_services`): Bookable clinical service catalog entries (`professional_profile_id`, `title`, `description`, `service_type`, `duration_minutes`, `price`, `currency`, `is_active`).

### 2.2 E2E Automated Test Baseline (`database/tests/e2e/test_workflow_02_professional_verification.py`)
The Phase 5 test suite establishes three critical integration baselines verified passing in `pytest`:
1. `test_nominal_professional_onboarding_and_authorization`: Validates the end-to-end nominal path: User registration -> Category selection -> Unpublished profile creation -> Application submission -> Credential addition -> R2 document upload -> Reviewer verification (`registry_lookup`) -> Application approval -> Practice authorization issuance -> Role grant (`professional`) -> Profile publication (`is_published = True`).
2. `test_expired_credential_restricts_authorization_without_deleting_account`: Validates that when an authorization expires (`expires_at < now()`), `authorization_status` becomes `'expired'` and `profile.is_published` becomes `False`, while `user.account_status` strictly remains `'active'`.
3. `test_bookable_service_configuration`: Validates practitioner configuration of active, bookable clinical services with price and duration check constraints.

### 2.3 Reference Seed Data (`database/src/psychhub_db/seeds/run_seeds.py`)
Canonical seed definitions establish the initial regulatory landscape:
- `psychologist`: Requires licensing; regulated by Kenya Psychological Association (KPA).
- `psychiatrist`: Requires licensing; regulated by Kenya Medical Practitioners and Dentists Council (KMPDC).
- `counsellor`: Requires licensing; regulated by Kenya Association of Professional Counsellors (KAPC) / KCPA.
- `peer_specialist`: Non-clinical; licensing not required (`requires_licensing = False`).
- `wellness_coach`: Non-clinical coaching; licensing not required (`requires_licensing = False`).

---

## 3. Features Discovered

| # | Category | Feature | Description | Inputs | Outputs | Error Behavior | Discovered Via |
|---|----------|---------|-------------|--------|---------|----------------|----------------|
| 1 | Onboarding | Application Drafting | Applicant initiates professional application in draft state | `user_id`, `category_id`, `personal_statement`, `years_of_experience` | `ProfessionalApplication` record (`status = 'draft'`) | HTTP 404 if category invalid; 409 if active application exists | `ProfessionalApplication` model & Workflow 02 |
| 2 | Onboarding | Application Submission | Applicant transitions draft application to submitted; locks applicant edits | `application_id`, confirmation flag | Updated `ProfessionalApplication` (`status = 'submitted'`, `submitted_at = now()`) | 422 if licensing docs missing for regulated category; 400 if already submitted | `04_Professional_and_Programme_Moderation_Workflows.md:79` |
| 3 | Evidence Ingestion | Presigned Upload Intent | Applicant requests secure time-limited Cloudflare R2 upload URL for credential evidence | `filename`, `content_type`, `file_size_bytes` | `upload_url` (15-min TTL), `storage_ref`, `expires_at` | 422 if MIME not in (`pdf`, `jpeg`, `png`) or size > 20MB | `storage_abstraction_architecture_diagram.md:411` |
| 4 | Evidence Ingestion | Credential & Document Binding | Applicant records credential metadata and confirms uploaded document | `credential_type`, `issuing_authority`, `credential_number`, `issue_date`, `expiry_date`, `sha256_checksum` | `ProfessionalCredential` (`verification_status = 'unverified'`), `CredentialDocument` row | 422 if expiry <= issue date; 409 if duplicate credential number | `04_Professional_and_Programme_Moderation_Workflows.md:101` |
| 5 | Review & Moderation | Claim Review Case | Credential verifier claims submitted application from pool | `application_id`, `reviewer_user_id` | `ProfessionalApplication` (`status = 'under_review'`) | 403 if reviewer lacks `admin:professionals:read_applications`; 400 if applicant == reviewer | `04_Professional_and_Programme_Moderation_Workflows.md:80` |
| 6 | Sensitive Access | Secure Document Inspection | Reviewer requests presigned R2 download URL to examine credential artifact | `document_id`, `access_reason` (min 10 chars) | Presigned download URL (15-min TTL), synchronous `SensitiveAccessEvent` row | 422 if access_reason missing/short; 403 if unauthorized role; presigned token stripped from logs | `09_Sensitive_Access_Logging_Specification.md:85` |
| 7 | Verification | Statutory Board Lookup | Verifier records board registry verification outcome (KMPDC, KPA, KCPA) | `credential_id`, `verification_method`, `verification_status`, `notes`, `recheck_required_at` | `CredentialVerification` row, `ProfessionalCredential.verification_status` updated | 400 if invalid method; 403 if reviewer lacks `admin:professionals:verify_license` | `04_Professional_and_Programme_Moderation_Workflows.md:133` |
| 8 | Review Decision | Resubmission Request | Verifier requests updated documents due to deficiency (illegible, expired, mismatch) | `application_id`, `notes` (min 10 chars), `deficiency_reasons` | `ApplicationReview` (`review_status = 'resubmission_requested'`), `application.status = 'resubmission_requested'` | 422 if notes empty; notification dispatched to applicant | `04_Professional_and_Programme_Moderation_Workflows.md:81` |
| 9 | Review Decision | Resubmission Ingestion | Applicant uploads replacement documents and resubmits application | `application_id`, new document uploads | `ProfessionalApplication` (`status = 'under_review'`), verifier notified | 400 if application not in `resubmission_requested` state | `04_Professional_and_Programme_Moderation_Workflows.md:82` |
| 10 | Review Decision | Application Approval | Verifier approves application following successful verification of all credentials | `application_id`, `decision_reason` | `ApplicationReview` (`review_status = 'approved'`), `application.status = 'approved'` | 400 if any attached mandatory credential remains `unverified` or `rejected` | `04_Professional_and_Programme_Moderation_Workflows.md:84` |
| 11 | Review Decision | Application Rejection | Verifier formally rejects application with documented compliance justification | `application_id`, `decision_reason`, `rejection_category` | `ApplicationReview` (`review_status = 'rejected'`), `application.status = 'rejected'` | 422 if statutory reason missing; profile remains unpublished | `04_Professional_and_Programme_Moderation_Workflows.md:83` |
| 12 | Onboarding | Application Withdrawal | Applicant voluntarily cancels application prior to final review decision | `application_id`, `withdrawal_reason` | `ProfessionalApplication` (`status = 'withdrawn'`) | 400 if application already in `approved` or `rejected` state | `04_Professional_and_Programme_Moderation_Workflows.md:28` |
| 13 | Authorization | Practice Authorization Issuance | System or verifier issues formal practice authorization window and grants role | `professional_profile_id`, `expires_at`, `restrictions` | `ProfessionalAuthorization` (`authorization_status = 'authorized'`), `UserRole` (`professional`), `profile.is_published = True` | 400 if `expires_at > MIN(credential.expiry_date)`; 400 if application not approved | `04_Professional_and_Programme_Moderation_Workflows.md:85` |
| 14 | Authorization | Practice Scope Restriction | Clinical director or compliance officer imposes conditional practice bounds | `professional_profile_id`, `restrictions` (e.g. "Adult only") | `ProfessionalAuthorization.restrictions` updated, audit event emitted | 403 if unauthorized role; 422 if restriction text empty | `04_Professional_and_Programme_Moderation_Workflows.md:263` |
| 15 | Authorization | Practice Suspension | Compliance officer suspends practice privileges due to complaint or investigation | `professional_profile_id`, `reason`, `disciplinary_reference` | `authorization_status = 'suspended'`, `profile.is_published = False`, bookings frozen, `user.account_status = 'active'` | 403 if unauthorized role; 400 if already suspended | `04_Professional_and_Programme_Moderation_Workflows.md:86` |
| 16 | Authorization | Practice Reinstatement | Compliance officer reinstates practice privileges upon disciplinary clearance | `professional_profile_id`, `reinstatement_justification` | `authorization_status = 'authorized'`, `profile.is_published = True`, calendar unlocked | 400 if credentials have expired during suspension period | `04_Professional_and_Programme_Moderation_Workflows.md:88` |
| 17 | Authorization | Practice Revocation | Compliance officer permanently revokes authorization upon statutory strike-off | `professional_profile_id`, `statutory_order_reference`, `reason` | `authorization_status = 'revoked'`, `user_roles` stripped, profile permanently unverified | 403 if caller not `compliance_officer`; irrecoverable state | `04_Professional_and_Programme_Moderation_Workflows.md:89` |
| 18 | Expiry Management | Automated Expiration Sweep | Scheduled background worker transitions expired authorizations | Scheduled timer / cron (`now >= expires_at`) | `authorization_status = 'expired'`, `profile.is_published = False`, calendar frozen, `user.account_status = 'active'` | Worker logs error and notifies on database failure | `test_workflow_02_professional_verification.py:207` |
| 19 | Expiry Management | Automated Renewal Triggers | Multi-stage notification triggers for impending license expiration | Scheduled sweep (T-60, T-30, T-7, T-0 days) | Dispatched notifications (`LIC_EXPIRY_WARNING`) to practitioner | Logs delivery status in `notifications` table | `04_Professional_and_Programme_Moderation_Workflows.md:106` |
| 20 | Governance | Immutable Audit Trail Logging | System emits cryptographically chained audit events for all verification mutations | Mutation payload, actor principal, correlation ID | `AuditEvent` row with SHA-256 hash chaining in `metadata_json._integrity` | Transaction rolls back if audit log insertion fails; zero tokens in metadata | `08_Audit_Event_Architecture.md:215` |

---

## 4. Edge Cases

| # | Feature | Input | Observed Behavior |
|---|---------|-------|-------------------|
| 1 | Credential Validation | License expiry date prior to issue date (`expiry_date <= issue_date`) | Rejected at validation layer with `422 Unprocessable Entity` ("Expiry date must be strictly after issue date"). |
| 2 | Practice Authorization | Verifier attempts to set `ProfessionalAuthorization.expires_at` beyond the earliest attached license expiry | Rejected with `400 Bad Request` ("Practice authorization validity cannot exceed earliest statutory credential expiration"). |
| 3 | Authorization Decoupling | Automated background worker suspends/expires authorization on expired license | `authorization_status` becomes `'expired'`, `is_published` toggles to `False`, public directory hides profile, but `users.account_status` remains strictly `'active'` (`test_workflow_02:215`). |
| 4 | Review Integrity | Reviewer attempts to review or approve their own professional application (`reviewer_user_id == application.user_id`) | Rejected with `403 Forbidden` ("Reviewers are strictly prohibited from evaluating their own applications"). |
| 5 | Document Ingestion | Applicant attempts to upload non-permitted MIME type (e.g. `.exe`, `.sh`, `.docx`) or file > 20 MB | Presigned upload endpoint rejects with `422 Unprocessable Entity` (`storage_abstraction:476`). |
| 6 | Sensitive Access Logging | Reviewer attempts to view/download credential document without an `access_reason` or with reason < 10 characters | API rejects request with `422 Unprocessable Entity` ("Explicit clinical or administrative justification of at least 10 characters is mandatory"). |
| 7 | Audit Log Integrity | Application attempts to update or delete an existing `audit_events` or `sensitive_access_events` row | PostgreSQL engine-level immutability trigger raises `28000` exception ("Table is append-only. UPDATE and DELETE statements are strictly prohibited"). |
| 8 | Secret Leakage | Presigned R2 download URL generated during credential inspection | Sanitization filter intercepts URL and strips `X-Amz-Signature` query parameters before writing to `audit_events` or `sensitive_access_events` (`08_Audit_Event:261`, `09_Sensitive_Access:141`). |
| 9 | Duplicate Credential | Applicant attempts to register credential number already active under another verified practitioner profile | Rejected with `409 Conflict` ("Credential number already registered in platform"). |
| 10 | Application Resubmission | Applicant attempts to modify personal statement or core fields while application is `submitted` or `under_review` | Rejected with `400 Bad Request` ("Application is locked under administrative review"). Applicant may only upload new documents when in `resubmission_requested` state. |

---

## 5. Detailed Capability Mapping (BE-WS03)

### 5.1 Professional Application Lifecycle & State Machine
The practitioner lifecycle spans two coupled domain entities:
- **`ProfessionalApplication`**: The initial vetting, document submission, and review workflow.
- **`ProfessionalAuthorization`**: The ongoing legal license to practice, take bookings, and publish clinical services.

```mermaid
stateDiagram-v2
    [*] --> DRAFT : Practitioner initializes application
    DRAFT --> SUBMITTED : submit_application (Guard: Category chosen, docs attached)
    SUBMITTED --> UNDER_REVIEW : claim_review (Credential Verifier claims case)
    
    state UNDER_REVIEW {
        [*] --> EvaluatingCredentials
        EvaluatingCredentials --> VerifyingRegistry : Direct board lookup
        VerifyingRegistry --> EvaluatingCredentials : Verification documented
    }
    
    UNDER_REVIEW --> CHANGES_REQUESTED : request_resubmission (Deficiency notes provided)
    CHANGES_REQUESTED --> UNDER_REVIEW : resubmit_documents (Applicant uploads new docs)
    
    UNDER_REVIEW --> REJECTED : reject_application (Statutory grounds documented)
    UNDER_REVIEW --> APPROVED : approve_application (All credentials verified)
    
    DRAFT --> WITHDRAWN : withdraw_application (Practitioner cancels)
    SUBMITTED --> WITHDRAWN : withdraw_application
    CHANGES_REQUESTED --> WITHDRAWN : withdraw_application
    
    APPROVED --> AUTHORIZED : issue_authorization (Set expires_at <= MIN(cred.expiry))
    
    state AUTHORIZED {
        [*] --> ActivePractice
        ActivePractice --> RestrictedPractice : impose_restrictions (Practice conditions)
        RestrictedPractice --> ActivePractice : lift_restrictions
    }
    
    AUTHORIZED --> SUSPENDED : suspend_authorization (Ethics inquiry, complaint)
    SUSPENDED --> AUTHORIZED : reinstate_authorization (Clearance confirmed)
    
    AUTHORIZED --> EXPIRED : annual_license_expiry (now >= expires_at)
    EXPIRED --> AUTHORIZED : renew_credentials (New license verified)
    
    AUTHORIZED --> REVOKED : revoke_authorization (Statutory strike-off by Board)
    SUSPENDED --> REVOKED : revoke_authorization
    
    REJECTED --> [*]
    WITHDRAWN --> [*]
    REVOKED --> [*]
```

### 5.2 Application Submission Workflow & Validation Guards
1. **Prerequisites**:
   - Authenticated user principal (`AuthenticatedPrincipal`).
   - `users.account_status == 'active'`.
   - `users.email_verified == True`.
   - No currently pending application (`status IN ('submitted', 'under_review', 'resubmission_requested')`).
2. **Drafting Stage**:
   - Applicant selects `ProfessionalCategory` (e.g. `psychologist`, `counsellor`).
   - Applicant populates `ProfessionalProfile` (headline, bio, consultation duration, hourly rate in KES, default `is_published = False`).
   - Applicant creates `ProfessionalApplication` with personal statement and years of experience.
3. **Submission Invariants & Guards**:
   - If `category.requires_licensing == True`:
     - At least one `ProfessionalCredential` of type `license` MUST be attached.
     - Attached license MUST have an associated `CredentialDocument`.
     - `credential.expiry_date > date.today()`.
   - Personal statement must meet minimum character length (minimum 50 characters).
   - Years of experience must be non-negative integer.
4. **State Transition Execution**:
   - Status transitions from `draft` to `submitted`.
   - `submitted_at` set to `clock_timestamp()`.
   - Application record locked against further applicant modification.
   - Event `professional.application.submitted` emitted to transactional outbox.

### 5.3 Qualification & Credential Evidence Typology
Credentials in `professional_credentials` are categorized across five distinct clinical evidence types:
1. **`degree`**: Academic graduation credential (e.g., Bachelor of Medicine & Surgery [MBChB], Master of Science in Clinical Psychology, Master of Arts in Counseling Psychology, PhD, PsyD). Issuing authority is the accredited university. Verification confirms institutional accreditation and graduation records.
2. **`license`**: Mandatory annual statutory practicing license issued by the governing regulatory board (KMPDC, KCPA, KPA). Tracks license number, date of issue, and mandatory annual expiration date.
3. **`board_certification`**: Advanced specialist recognition or fellowship (e.g. Fellow of East African College of Psychiatry, Board Certified Behavior Analyst).
4. **`malpractice_insurance`**: Professional indemnity / medical malpractice insurance certificate. Verifies active policy number, recognized underwriting insurer, and validity coverage dates.
5. **`supervisory_credentials`**: Formal accreditation as an approved clinical supervisor, or declared supervisor credentials for associate/candidate practitioners in supervised practice programs.

### 5.4 Private Document Storage & Cloudflare R2 Abstraction
PsychHub enforces a **Strict Zero-Binary PostgreSQL Constraint**:
- PostgreSQL tables (`credential_documents`) store **zero binary blobs** (`BYTEA` is strictly prohibited).
- Binary objects reside exclusively in Cloudflare R2 private bucket (`psychhub-production-media`).
- All uploads and downloads execute via time-bounded presigned URLs.

```mermaid
sequenceDiagram
    autonumber
    actor Practitioner as Applicant
    participant API as FastAPI Monolith
    participant Storage as IStorageService (R2)
    participant DB as PostgreSQL (psychhub_db)
    participant Audit as Sensitive Access / Audit
    participant R2 as Cloudflare R2 Private Bucket

    Practitioner->>API: 1. POST /professionals/credentials/upload-intent (filename, MIME, size)
    API->>API: Validate MIME (pdf/jpeg/png) & Size (<=20MB)
    API->>Storage: presigned_put_url(key, mime, 900s)
    Storage-->>API: presigned_put_url + storage_ref
    API-->>Practitioner: 201 Created (upload_url, storage_ref, expires_in=900s)
    
    Practitioner->>R2: 2. Direct PUT binary (with x-amz-checksum-sha256)
    R2-->>Practitioner: 200 OK
    
    Practitioner->>API: 3. POST /professionals/credentials/confirm-upload (storage_ref, sha256, size)
    API->>Storage: verify_object_exists(storage_ref)
    Storage-->>API: True
    API->>DB: INSERT INTO credential_documents (credential_id, storage_ref, sha256_checksum, ...)
    API->>Audit: log(AuditEvent: credential.document.uploaded)
    API-->>Practitioner: 201 Created (document_id, confirmed=True)
```

**Storage Constraints & Parameters**:
- Permitted MIME types: `application/pdf`, `image/jpeg`, `image/png`.
- Permitted file extensions: `.pdf`, `.jpg`, `.jpeg`, `.png`.
- Maximum upload size: 20 MB (20,971,520 bytes).
- Presigned PUT URL TTL: 15 minutes (900 seconds).
- Presigned GET URL TTL: 15 minutes (900 seconds).
- Canonical URI format: `r2://psychhub-production-media/credentials/{user_id}/{filename}`.

### 5.5 Sensitive Access Logging on Credential Document Access
Because credential documents contain sensitive personal data (Kenyan National ID cards, passports, personal graduation transcripts), any read or download operation triggers granular access tracking:
- **Table**: `sensitive_access_events`.
- **Target Data Domain**: `'credential_document'` (enforced by CheckConstraint `ck_sensitive_data_domain`).
- **Enforcement Rule**: API endpoint `GET /professionals/credentials/{id}/documents/{doc_id}/download-url` requires query/body parameter `access_reason` (string, min 10 chars, max 1000 chars).
- **Presigned URL Redaction Invariant**: Presigned query parameters (including AWS S3 signature headers `X-Amz-Signature`, `X-Amz-Credential`) are strictly stripped before writing to audit tables. Only the bare object key or document UUID is persisted.

### 5.6 Reviewer Assignment, Operational Roles & Decisions
PsychHub adheres to the **Zero-Superadmin RBAC Model** (`14_Authorization_Matrix.md`):
- Operational roles participating in professional verification:
  1. **`credential_verifier`**: First-line vetting officer. Inspects documents, queries board registries, records `CredentialVerification`, issues resubmission requests, recommends/issues practice authorization.
  2. **`compliance_officer`**: Regulatory lead. Oversees vetting disputes, manages statutory legal correspondence, executes practice suspensions, reinstatements, and permanent revocations.
  3. **`clinical_director`**: Clinical moderation specialist. Evaluates non-standard or foreign clinical qualifications, determines supervised practice conditions, and approves clinical scope restrictions.
- **Review Assignment Mechanics**:
  - Unassigned submitted applications appear in verifier queue.
  - Verifier claims application: `application.status = 'under_review'`.
  - Self-review prevention: PostgreSQL / FastAPI guard verifies `reviewer_user_id != application.user_id`.

### 5.7 Information Requests and Resubmission Loops
1. When a verifier discovers deficient evidence (e.g., blurred photograph, expired certificate, mismatched national identity name):
   - Verifier submits review decision: `review_status = 'resubmission_requested'`.
   - Mandatory itemized notes detailing deficiency reasons.
2. The application transitions to `resubmission_requested`:
   - Applicant receives automated notification (`APP_RESUBMISSION_REQUIRED`) with verifier notes.
   - Applicant interface displays flagged credentials and opens upload slots for replacement evidence.
   - Core application form fields remain locked against arbitrary edits; only credential replacement is permitted.
3. Upon applicant uploading corrected documents:
   - Applicant triggers `resubmit_documents`.
   - Application transitions back to `under_review`.
   - Verifier review SLA timer resets and verifier receives reassignment alert.

### 5.8 Decision Mechanics: Approval, Rejection, and Withdrawal
- **Approval Mechanics**:
  - Pre-condition: Application is `under_review`. Every mandatory credential record attached has `verification_status == 'verified'` in `professional_credentials`.
  - Reviewer records `ApplicationReview(review_status='approved')`.
  - System or verifier issues `ProfessionalAuthorization`:
    - `authorization_status = 'authorized'`.
    - `expires_at = MIN(credential.expiry_date)` across all mandatory practicing licenses.
    - `authorized_by_user_id = reviewer.id`.
  - Role grant: User assigned system role `professional` in `user_roles`.
  - Directory publication: `professional_profiles.is_published = True`.
- **Rejection Mechanics**:
  - Reviewer records `ApplicationReview(review_status='rejected')` with mandatory `decision_reason` citing statutory ineligibility, forged documentation, or board disciplinary strike-off.
  - `application.status = 'rejected'`.
  - Professional role is NOT granted; profile remains unpublished (`is_published = False`).
  - Underlying `users.account_status` strictly preserved as `'active'`.
- **Withdrawal Mechanics**:
  - Applicant may execute `withdraw_application` while in `draft`, `submitted`, or `resubmission_requested` state.
  - `application.status = 'withdrawn'`.
  - Application permanently closed; reviewer claim released.

### 5.9 Professional Authorization vs Account Status: Architectural Decoupling
The core architectural invariant governing PsychHub identity is the **absolute separation** between human identity and clinical practice authorization:
```
Suspension of Professional Practice != Termination of Human Identity
Account Status != Professional Authorization Status
```

| User Account Status (`users.account_status`) | Professional Authorization (`authorization_status`) | Profile Published (`is_published`) | Public Directory Visibility | Can Receive Client Bookings? | Can Log In & Access Learning / Personal Therapy? | Operational Context / Scenario |
|---|---|---|---|---|---|---|
| `active` | `pending` | `False` | Hidden | No | Yes | Applicant undergoing vetting; can use platform as client/learner. |
| `active` | `authorized` | `True` | **Visible** | **Yes** | Yes | Verified, active mental health practitioner in good standing. |
| `active` | `restricted` | `True` | **Visible (Flagged)** | **Conditional** | Yes | Conditional practice (e.g. "Supervised Practice Only", "Adults Only"). |
| `active` | `suspended` | `False` | Hidden | No | Yes | Disciplinary suspension or ethics inquiry; personal account access preserved. |
| `active` | `expired` | `False` | Hidden | No | Yes | Annual license expired; practitioner can log in to upload renewal documents. |
| `active` | `revoked` | `False` | Hidden | No | Yes | Permanent board strike-off; practitioner privileges stripped, human account preserved. |
| `suspended` | `authorized` / `any` | `False` | Hidden | No | **No** | Account-level suspension (e.g., account takeover, fraud); all logins blocked. |
| `deactivated` | `any` | `False` | Hidden | No | **No** | User account closed / GDPR right to erasure fulfilled. |

### 5.10 Credential Expiry Tracking, Renewal Triggers & Grace Periods
- **Validity Invariant**: A practitioner's practice authorization cannot exceed the validity of their underlying statutory credentials:
  $$\text{ProfessionalAuthorization.expires\_at} \le \min_{c \in \text{MandatoryCredentials}}(\text{c.expiry\_date})$$
- **Recheck Scheduling**:
  `credential_verifications.recheck_required_at` is deterministically scheduled **30 days prior** to credential expiry.
- **Automated Notification Schedule**:
  - **T - 60 Days**: Informational license renewal reminder.
  - **T - 30 Days**: Action-required renewal alert; direct upload intent link generated.
  - **T - 7 Days**: Urgent renewal warning; alert indicating impending calendar suspension.
  - **T - 0 Days**: Expiration notification dispatched.
- **Statutory Grace Period Policy**:
  - A configurable grace period (default 14 days, subject to formal board confirmation) allows practitioners to complete renewal processing without losing directory ranking.
  - During grace period: Profile displays renewal warning badge.
  - At grace period expiration ($T + 14$ days): If renewed license is not approved, automated background worker transitions authorization.
- **Automated Expiry Background Sweep**:
  - Scheduled worker executes hourly/nightly:
    ```sql
    UPDATE professional_authorizations
    SET authorization_status = 'expired', updated_at = now()
    WHERE authorization_status = 'authorized' AND expires_at < now();
    
    UPDATE professional_profiles
    SET is_published = FALSE, updated_at = now()
    WHERE id IN (
        SELECT professional_profile_id FROM professional_authorizations WHERE authorization_status = 'expired'
    );
    ```
  - Emits domain event `professional.authorization.expired` to freeze booking availability in Group D.
  - Underlying `users.account_status` remains strictly `'active'`!

### 5.11 Verification History, Review Logs, and Cryptographically Chained Audit Trails
All verification actions generate an immutable, tamper-evident forensic audit trail:
1. **Relational Review Logs**:
   - `application_reviews`: Chronological record of every evaluation, reviewer user ID, feedback notes, decision reasons, and timestamps.
   - `credential_verifications`: Specific statutory lookup details, lookup method (`registry_lookup`, `direct_board_inquiry`, `notarized_document`), verification notes, and recheck dates.
2. **Platform Security Audit Events (`audit_events`)**:
   - Every mutation generates an `AuditEvent` with standardized taxonomy:
     - `professional.application.submitted`
     - `professional.application.reviewed`
     - `professional.credential.verified`
     - `professional.authorization.issued`
     - `professional.authorization.suspended`
     - `professional.authorization.expired`
     - `professional.authorization.revoked`
   - **SHA-256 Hash Chaining**: Each audit row calculates $H_i = \text{SHA-256}(H_{i-1} \parallel \dots)$ stored in `metadata_json._integrity`, providing mathematical proof of sequence and instant detection of tampering or silent row deletion.
   - **Database-Level Immutability**: PostgreSQL trigger `trg_audit_events_immutability` rejects any `UPDATE` or `DELETE` statements at the engine level.

---

## 6. Proposed Category-Based Credential Matrix across Professional Types

The following matrix defines the credentialing requirements across six standard mental health practitioner categories. Pursuant to the **Mandatory Boundary: Do NOT invent regulatory approvals**, all statutory and professional accreditation bodies are explicitly flagged with `[NEEDS CONFIRMATION & APPROVAL]`.

| # | Professional Category Code | Professional Category Title | Minimum Academic Degree | Mandatory Primary License / Registration | Statutory Regulatory Body *(Status: Flagged for Formal Approval)* | Malpractice / Indemnity Insurance Required? | Supervised Practice / Candidate Status | Prescriptive Privileges (Pharmacotherapy) | Continuing Professional Development (CPD) |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `psychiatrist` | Medical Doctor Specializing in Psychiatry | MBChB or MD + Master of Medicine (MMed) in Psychiatry or equivalent specialist qualification | Specialist Practice License in Psychiatry | **Kenya Medical Practitioners and Dentists Council (KMPDC)** `[NEEDS CONFIRMATION & APPROVAL]` *(Cross-border diaspora: GMC, State Medical Boards)* | **Mandatory** (Minimum KES 10M coverage or statutory equivalent) | Not applicable (Independent specialist practice) | **YES** (Authorized to prescribe psychiatric medications) | Annual CPD certificate required for license renewal (KMPDC CPD points) |
| 2 | `psychologist` | Licensed Clinical & Counselling Psychologist | Master's or Doctoral Degree (MSc, MA, PhD, PsyD) in Clinical or Counselling Psychology | Statutory Psychologist Practicing License / Registration | **Kenya Psychological Association (KPA)** / Proposed Statutory Psychology Board `[NEEDS CONFIRMATION & APPROVAL]` *(Cross-border: BPS, HCPC, APA)* | **Mandatory** (Professional indemnity insurance required) | Associate psychologists require designated registered supervisor on file | **NO** (Strictly non-pharmacological psychotherapy) | Annual CPD points required by professional association |
| 3 | `counsellor` | Licensed Professional Counselor (LPC) | Accredited Diploma, Higher Diploma, or Bachelor's in Counseling / Psychotherapy | Counselor Practicing License under Counsellors & Psychologists Act 2014 | **Kenya Counsellors and Psychologists Association (KCPA)** / KAPC `[NEEDS CONFIRMATION & APPROVAL]` *(Cross-border: BACP, ACA, NBCC)* | **Mandatory** (Professional liability insurance required) | Intern / provisional counselors require documented clinical supervision hours | **NO** (Strictly psychological counseling) | Annual renewal requires proof of ongoing clinical supervision & CPD |
| 4 | `mft` | Marriage & Family Therapist | Master's Degree in Marriage & Family Therapy, Clinical Psychology, or Family Studies | Licensed Marriage & Family Therapist Credential | **KCPA / KPA Family Therapy Division** `[NEEDS CONFIRMATION & APPROVAL]` *(Cross-border: AAMFT, State MFT Boards)* | **Mandatory** (Professional indemnity insurance required) | Provisional MFTs require clinical supervisor declaration | **NO** (Systems & relational therapy only) | Annual renewal requires verified supervision logs |
| 5 | `social_worker` | Clinical Social Worker | Bachelor of Social Work (BSW) or Master of Social Work (MSW) with clinical mental health specialization | Certified / Licensed Clinical Social Worker | **Kenya National Association of Social Workers (KNASW)** `[NEEDS CONFIRMATION & APPROVAL]` *(Cross-border: CSW, ASWB, SWE)* | **Mandatory** (Professional indemnity insurance required) | Supervised clinical practice logs required for candidates | **NO** (Psychosocial support, case management, counseling) | Annual membership & professional practice verification |
| 6 | `wellness_coach` | Certified Wellness & Life Coach | Accredited Coach Certification (ICF, EMCC, or equivalent recognized 100+ hour coach training) | Credentialed Coach Certificate (`requires_licensing = False`) | **International Coaching Federation (ICF)** / Local Coach Alliance `[NEEDS CONFIRMATION & APPROVAL]` | Recommended / Optional for non-clinical coaching | Peer coaching supervision recommended | **STRICTLY PROHIBITED** (No medical diagnosis or prescription) | Ongoing credential renewal per coaching federation standards |

### 6.7 Regulatory Confirmation & Approval Register
Pursuant to the Phase 6 Governance standards, the following statutory bodies and regulatory authorities require formal corporate legal review and client stakeholder sign-off prior to production deployment:

1. **Kenya Medical Practitioners and Dentists Council (KMPDC)**:
   - Authority: Medical Practitioners and Dentists Act (Cap 253, Laws of Kenya).
   - Scope: Telepsychiatry consultations, medical prescription delivery via digital platforms, international medical diaspora practice rules.
   - Action Required: Formal confirmation of digital register lookup API / verification format.
2. **Kenya Counsellors and Psychologists Association (KCPA)**:
   - Authority: Counsellors and Psychologists Act (No. 14 of 2014, Laws of Kenya).
   - Scope: Statutory licensing of counselors and clinical psychologists, minimum educational thresholds for private practice.
   - Action Required: Confirmation of gazetted counselor register integration procedures.
3. **Kenya Psychological Association (KPA)**:
   - Scope: Standard-setting body for academic degree verification and clinical psychology credentials.
   - Action Required: Formal verification agreement for manual or automated registry queries.
4. **Cross-Border Statutory Regulators (UK / US / International)**:
   - Authorities: General Medical Council (GMC - UK), Health and Care Professions Council (HCPC - UK), British Association for Counselling and Psychotherapy (BACP - UK), American Psychological Association / State Licensing Boards (US).
   - Scope: Remote tele-consultation across national jurisdictions, cross-border professional indemnity validity.
   - Action Required: Platform legal counsel to confirm cross-border tele-mental health jurisdictional policy.

---

## 7. Cross-Workstream & Cross-Group Integration Contracts

### 7.1 Group A Foundation Contracts Consumed
- **Database Sessions (`contracts.database.session.v1`)**: All application and review transactions consume `get_db_session` and `@transactional()`.
- **Authenticated Principal (`contracts.auth.principal.v1`)**: Endpoints consume `AuthenticatedPrincipal` and enforce `require_roles(["credential_verifier", "compliance_officer"])`.
- **Storage Service (`contracts.storage.provider.v1`)**: Document uploads and downloads consume `IStorageService` (`StorageTier.PROTECTED_RESOURCES`) generating 15-minute presigned URLs.
- **Audit Logger (`contracts.events.audit.v1`)**: Verification milestones consume `IAuditLogger.log(AuditEvent)`.
- **Domain Event Emitter (`contracts.events.domain.v1`)**: Status changes write CloudEvents to transactional `outbox_events`.

### 7.2 Group F Administrative Moderation Contracts
- **Administrative Decision Interface (`POST /api/v1/admin/professionals/applications/{application_id}/decision`)**: Group F administrative dashboard routes verifier decisions into Group B domain models (`ApplicationReview`, `ProfessionalAuthorization`).
- **Sensitive Access Logging Contract (`09_Sensitive_Access_Logging_Specification.md`)**: Direct integration with `sensitive_access_events` under `target_data_domain = 'credential_document'`.
- **Complaints & Sanctions Workflow (`05_Support_and_Complaints_Lifecycle.md`)**: Disciplinary sanctions from Group F trigger practice suspension (`authorization_status = 'suspended'`) in Group B.

### 7.3 Group D Booking & Scheduling Dependencies
- **Directory Listing Filter**: Group D therapist catalog queries only profiles where `professional_profiles.is_published == True` AND `professional_authorizations.authorization_status == 'authorized'`.
- **Booking Engine Invariant**: If a professional authorization transitions to `suspended`, `expired`, or `revoked`, Group D's booking engine rejects new appointment requests and freezes existing bookable slots.

---

## 8. Phase 5 Database Baseline Alignment & Unresolved Schema Decisions Register

### 8.1 Model Mapping Verification
The Phase 5 database models in `psychhub_db.models.professionals` map 1:1 with the required BE-WS03 capabilities:
- `ProfessionalCategory` -> `professional_categories`
- `ProfessionalProfile` -> `professional_profiles`
- `ProfessionalApplication` -> `professional_applications`
- `ApplicationReview` -> `application_reviews`
- `ProfessionalCredential` -> `professional_credentials`
- `CredentialDocument` -> `credential_documents`
- `CredentialVerification` -> `credential_verifications`
- `ProfessionalAuthorization` -> `professional_authorizations`
- `ProfessionalService` -> `professional_services`

### 8.2 Architectural Mapping of "Qualification" and "AuthorizationHistory"
1. **Qualification Representation**:
   - In the dispatch prompt, "Qualification" was mentioned as a potential entity.
   - **Baseline Fact**: In Phase 5 physical schema, qualifications (degrees, diplomas, certifications) are unified directly within `professional_credentials` under `credential_type IN ('degree', 'board_certification', 'qualification')`.
   - **Architectural Decision**: To respect the mandatory boundary **"Do not modify the repository during Wave 1"** and **"Do not duplicate Phase 5 database models"**, academic qualifications are modeled as `ProfessionalCredential(credential_type='degree')` with associated `CredentialDocument`.
2. **Authorization History Representation**:
   - In the dispatch prompt, "AuthorizationHistory" was mentioned.
   - **Baseline Fact**: Phase 5 schema contains `AccountStatusHistory` for users (`users.id`), but `professional_authorizations` has a 1:1 unique constraint on `professional_profile_id` without a separate `authorization_history` physical table.
   - **Architectural Decision**: Full chronological tracking of authorization mutations (issuance, suspension, expiration, reinstatement, revocation) is provided through two immutable Phase 5 mechanisms:
     1. Unified `audit_events` rows with taxonomy `professional.authorization.*`.
     2. Group F's `administrative_actions` table, which captures administrative staff justifications and timestamps for every practice status change.
   - This satisfies 100% of historical audit requirements without requiring schema alterations.

---

## 9. Mandatory Security, Clinical Safety & Architectural Invariants

1. **Zero Professional Privileges by Account Default**:
   No user gains clinical privileges, profile publishing capability, or therapist directory visibility merely by creating an account. Explicit vetting approval and valid `ProfessionalAuthorization` are mandatory prerequisites.
2. **Decoupled Identity and Authorization**:
   Practice suspension, expiration, or revocation MUST NEVER mutate `users.account_status` to deactivated. Human user identity and client/student access remain preserved.
3. **Zero-Binary Relational Storage**:
   PostgreSQL stores metadata only (`storage_ref`, `sha256_checksum`, `mime_type`, `file_size_bytes`). Cloudflare R2 private bucket stores all document binaries.
4. **Mandatory Sensitive Access Justification**:
   Viewing or downloading credential documents requires an explicit `access_reason` (minimum 10 characters) and synchronously records a `sensitive_access_events` entry (`target_data_domain = 'credential_document'`).
5. **Presigned URL Redaction in Logs**:
   Presigned query parameters (`X-Amz-Signature`, etc.) are strictly stripped before audit serialization.
6. **No Invented Regulatory Approvals**:
   All statutory boards (KMPDC, KPA, KCPA, etc.) are formally marked as requiring client confirmation and legal sign-off.
7. **Append-Only Immutability**:
   Audit logs and sensitive access logs are protected by database-level engine triggers preventing `UPDATE` and `DELETE` operations.

---

## 10. Conclusion & Handoff Readiness
This survey provides a comprehensive, implementation-ready specification baseline for Workstream BE-WS03. It completely aligns database models, E2E test behaviors, upstream Group F administrative workflows, and Group A storage/security contracts without violating any Wave 1 freeze constraints.
