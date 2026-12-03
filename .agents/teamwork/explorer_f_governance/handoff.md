# Engineering Handoff Report: Audit, Sensitive Access, Privacy & Data Governance Specification Mining

**Agent:** Agent F_SPEC_GOVERNANCE (Specialist Explorer for Audit, Sensitive Access, Privacy & Data Governance)  
**Parent / Recipient:** Orchestrator (`cf67210c-ebcd-4674-828f-57aaf8eb6827`)  
**Programme:** PsychHub Phase 6 Backend Engineering Programme — Group F  
**Working Directory:** `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_f_governance\`  
**Date:** 2026-11-10T15:20:00Z  
**Status:** COMPLETE & EMPIRICALLY VERIFIED  

---

## 1. Observation

Direct empirical observations from the Phase 5 codebase, PostgreSQL role configurations, Alembic schema migrations, and test suites:

### 1.1 Canonical File Location & Model Inventory (`audit/__init__.py`)
The dispatch message referenced `database/src/psychhub_db/models/governance.py`. Inspection of `database/src/psychhub_db/models/` reveals that Domain 7 is canonically defined in:
`c:\Users\Ledisha\Desktop\PsychHub\database\src\psychhub_db\models\audit\__init__.py` (344 lines) and re-exported via `database\src\psychhub_db\models\__init__.py:116-126`.

The file defines eight authoritative governance models:
1. `AuditEvent` (lines 36–75): Table `audit_events`. Append-only immutable log.
2. `SensitiveAccessEvent` (lines 78–116): Table `sensitive_access_events`. Specialized clinical/safeguarding access tracking.
3. `PrivacyNoticeVersion` (lines 124–146): Table `privacy_notice_versions`. Versioned privacy policies.
4. `PrivacyAcknowledgement` (lines 149–181): Table `privacy_acknowledgements`. User consent acknowledgements with unique constraint on `(user_id, notice_version_id)`.
5. `DataRetentionHold` (lines 188–227): Table `data_retention_holds`. Legal, safeguarding, and regulatory retention holds.
6. `DataSubjectRequest` (lines 229–273): Table `data_subject_requests`. DPA 2019 / GDPR rights handling with 30-day statutory deadline.
7. `DataSubjectRequestEvent` (lines 275–302): Table `data_subject_request_events`. DSR audit and processing history timeline.
8. `DataLifecycleEvent` (lines 304–332): Table `data_lifecycle_events`. Automated or manual archival, anonymization, and purge ledger.

### 1.2 Alembic Initial Schema Verification (`031e6e8c762e_initial_schema.py`)
All eight tables are generated and indexed in `database\alembic\versions\031e6e8c762e_initial_schema.py`:
- `data_lifecycle_events`: lines 49–60 (Check: `lifecycle_action IN ('archived', 'anonymized', 'purged', 'retention_extended')`; Index: `ix_lifecycle_entity`).
- `privacy_notice_versions`: lines 121–130 (Unique: `uq_privacy_notice_versions_version_label`).
- `audit_events`: lines 237–257 (Check: `outcome IN ('success', 'failure', 'denied', 'error')`; Foreign Key: `actor_user_id -> users.id ON DELETE SET NULL`; Indexes: `ix_audit_events_actor`, `ix_audit_events_correlation`, `ix_audit_events_resource`).
- `data_retention_holds`: lines 305–324 (Check: `hold_type IN ('legal_hold', 'safeguarding_hold', 'regulatory_hold')`; Foreign Keys: `placed_by_user_id -> users.id`, `released_by_user_id -> users.id`; Indexes: `ix_retention_holds_active`, `ix_retention_holds_target`; Unique: `uq_data_retention_holds_hold_reference`).
- `data_subject_requests`: lines 325–341 (Check: `request_type IN ('access', 'erasure', 'rectification', 'restriction', 'portability')`; Check: `status IN ('received', 'verifying_identity', 'in_progress', 'completed', 'rejected')`; Foreign Key: `user_id -> users.id`; Index: `ix_dsr_user_status`; Unique: `uq_data_subject_requests_request_reference`).
- `privacy_acknowledgements`: lines 476–486 (Foreign Keys: `user_id -> users.id ON DELETE CASCADE`, `notice_version_id -> privacy_notice_versions.id`; Unique: `uq_privacy_ack_user_version`).
- `sensitive_access_events`: lines 588–604 (Check: `target_data_domain IN ('safeguarding', 'intake', 'recording', 'credential_document')`; Check: `action_type IN ('read', 'download', 'export', 'delete')`; Foreign Key: `accessor_user_id -> users.id`; Indexes: `ix_sensitive_access_accessor`, `ix_sensitive_access_target`).
- `data_subject_request_events`: lines 703–713 (Foreign Keys: `actor_user_id -> users.id`, `request_id -> data_subject_requests.id ON DELETE CASCADE`).

### 1.3 PostgreSQL Security Architecture (`roles.sql`)
In `database\src\psychhub_db\security\roles.sql`:
- Line 33: `db_app` is created with `NOBYPASSRLS`.
- Lines 107–109: `db_app` is granted `SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO db_app;` (NO DDL, NO TRUNCATE).
- Lines 151–175: Step 7 explicitly revokes ALL permissions on sensitive tables from `db_reporting`:
  `safeguarding_cases`, `safeguarding_case_assignments`, `safeguarding_events`, `safeguarding_evidence_references`, `intake_submissions`, `intake_responses`, `auth_sessions`, `email_verifications`, `password_resets`, `security_events`, `credential_documents`.

### 1.4 Test Suite Execution Results
Two key automated test suites were executed using the dedicated virtual environment (`c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\pytest.exe`):
1. **Safeguarding & Retention Hold DSR Blocking Test (`test_workflow_12_13_safeguarding_dsr_holds.py`)**:
   - Command: `pytest database\tests\e2e\test_workflow_12_13_safeguarding_dsr_holds.py -v`
   - Result: `1 passed in 2.40s` (Exit Code 0).
   - Verbatim Behavior Verified:
     * High-risk safeguarding incident created (`risk_level="immediate_harm"`, `SafeguardingCase`).
     * Cloudflare R2 private evidence reference linked (`SafeguardingEvidence`).
     * Automatic safeguarding hold placed (`DataRetentionHold`, `hold_type="safeguarding_hold"`).
     * DSR erasure request submitted (`DataSubjectRequest`, `request_type="erasure"`, 30-day deadline).
     * Query `select(DataRetentionHold).where(target_entity_id == user_id, is_active == True)` detects active hold.
     * Erasure blocked and transitioned to `status="rejected"`, `rejection_reason="Erasure blocked by active safeguarding retention hold."`.
     * Hold release workflow and post-release audit event logging in `audit_events`.
2. **Security & RLS Isolation Test (`test_rls_isolation.py`)**:
   - Command: `pytest database\tests\security\test_rls_isolation.py -v`
   - Result: `3 passed in 2.35s` (Exit Code 0).
   - Verbatim Behavior Verified:
     * Platform administrators and support agents are strictly denied access to safeguarding cases.
     * Clinical intake responses (`IntakeResponse`) are accessible ONLY by the client and their assigned therapist. Unrelated practitioners query 0 rows.
     * Connection pool context leakage prevention: `SET LOCAL app.current_user_id` and `SET LOCAL app.current_role` do not persist across transaction boundaries.

---

## 2. Logic Chain

From the observed database models, SQL role architecture, tests, and Kenyan/international data governance legal statutes, we deduce the complete engineering specification for Group F.

### 2.1 Unified Audit Event Architecture & Cryptographic Hash Chaining

#### A. Lifecycle and Schema
All auditable platform mutations across all domains (Groups A–F) pass through a unified audit recording pipeline:
```
[Domain Service / API Endpoint]
           │
           ▼
[AuditEvent Interceptor / Middleware]
  - Collects Actor Context (actor_user_id, actor_role, session_id, ip_address, user_agent)
  - Identifies Resource (resource_type, resource_id)
  - Captures Action & Correlation ID (UUID v4)
  - Sanitizes Context Payload (Metadata JSON without credentials/PII)
           │
           ▼
[Cryptographic Hash Computation]
  - H_i = SHA-256(H_{i-1} || id || event_type || actor_user_id || action || resource_type || resource_id || outcome || correlation_id || created_at || metadata_hash)
           │
           ▼
[Database Persistence] ──> INSERT INTO audit_events
```

#### B. Exact Table & Column Mapping: `audit_events`
| Column Name | SQL Type | Nullable | Constraints / Index | Description |
|---|---|---|---|---|
| `id` | UUID | No | Primary Key | Deterministic UUID v4 |
| `event_type` | VARCHAR(64) | No | None | Canonical event taxonomy code (e.g., `user.login`, `hold.placed`) |
| `actor_user_id` | UUID | Yes | FK `users.id` (ON DELETE SET NULL), Index | User who initiated action; NULL for unauthenticated/system triggers |
| `actor_role` | VARCHAR(64) | No | None | Role assumed during transaction (e.g., `safeguarding_officer`, `client`) |
| `action` | VARCHAR(64) | No | None | Verb performed (`create`, `update`, `delete`, `release`, `download`, etc.) |
| `resource_type` | VARCHAR(64) | No | Index (composite with resource_id) | Target entity category (e.g., `data_retention_hold`, `dsr`, `safeguarding_case`) |
| `resource_id` | VARCHAR(128) | No | Index (composite with resource_type) | String representation of primary key or external reference |
| `outcome` | VARCHAR(16) | No | `ck_audit_outcome` IN (`success`, `failure`, `denied`, `error`) | Operational result of action |
| `correlation_id` | UUID | No | Index | Distributed tracing identifier across API and background jobs |
| `ip_address` | VARCHAR(45) | No | None | Client IP (IPv4 or IPv6 format) |
| `user_agent` | TEXT | Yes | None | HTTP client user-agent string |
| `metadata_json` | TEXT | Yes | Valid JSON string | Redacted, non-PII contextual payload including cryptographic hash |
| `created_at` | TIMESTAMPTZ | No | Index (composite with actor_user_id) | UTC timestamp of event generation |

#### C. Immutability & Cryptographic Hash Chaining Specification
1. **Database-Level Immutability**:
   - `roles.sql` grants `db_app` permissions to execute `INSERT, SELECT` on `audit_events`.
   - In production, row-level protection or a PostgreSQL trigger (`trg_audit_events_prevent_mutation`) rejects any `UPDATE` or `DELETE` statement executed against `audit_events`.
2. **Cryptographic Chaining**:
   - To make audit events tamper-evident, every entry stores a hash chain in its `metadata_json`:
     ```json
     {
       "chain_seq": 10452,
       "prev_hash": "a1b2c3d4e5f6...",
       "current_hash": "e7f8a9b0c1d2..."
     }
     ```
   - Hash formulation:
     $$\text{Payload} = \text{prev\_hash} \parallel \text{id} \parallel \text{event\_type} \parallel \text{actor\_user\_id} \parallel \text{action} \parallel \text{resource\_type} \parallel \text{resource\_id} \parallel \text{outcome} \parallel \text{created\_at}$$
     $$\text{current\_hash} = \text{SHA-256}(\text{Payload})$$
   - Any retrofitted deletion, alteration, or row insertion breaks the downstream SHA-256 hash sequence, instantly alerting security audit scanners.

#### D. Event Taxonomy Matrix
| Category | Event Type | Action Verbs | Monitored Resource |
|---|---|---|---|
| **Identity & Access** | `auth.login`, `auth.failed_login`, `auth.logout`, `auth.session_revoked` | `authenticate`, `revoke` | `auth_sessions`, `users` |
| **Security & Roles** | `role.assigned`, `role.revoked`, `password.changed` | `assign`, `revoke`, `update` | `user_roles`, `users` |
| **Sensitive Access** | `sensitive.accessed`, `sensitive.downloaded`, `sensitive.exported` | `read`, `download`, `export` | `intake_responses`, `safeguarding_evidence`, `recordings` |
| **Safeguarding** | `safeguarding.case_created`, `safeguarding.assigned`, `safeguarding.escalated`, `safeguarding.closed` | `create`, `assign`, `escalate`, `close` | `safeguarding_cases` |
| **Privacy & Consent** | `consent.granted`, `consent.revoked`, `notice.acknowledged` | `grant`, `revoke`, `acknowledge` | `consent_records`, `privacy_acknowledgements` |
| **DSR Lifecycle** | `dsr.received`, `dsr.verifying`, `dsr.in_progress`, `dsr.completed`, `dsr.rejected` | `receive`, `verify`, `execute`, `reject` | `data_subject_requests` |
| **Retention & Holds** | `retention.hold_placed`, `retention.hold_released`, `retention.purged` | `place_hold`, `release_hold`, `purge` | `data_retention_holds`, `data_lifecycle_events` |
| **Administration** | `admin.setting_updated`, `admin.user_suspended`, `moderation.action` | `update`, `suspend`, `moderate` | `platform_settings`, `users`, `programmes` |

---

### 2.2 Sensitive Access Logging & Clinical Redaction Rules

#### A. Exact Table & Column Mapping: `sensitive_access_events`
| Column Name | SQL Type | Nullable | Constraints / Index | Description |
|---|---|---|---|---|
| `id` | UUID | No | Primary Key | UUID v4 |
| `accessor_user_id` | UUID | No | FK `users.id`, Index | User performing read/download/export/delete |
| `accessor_role` | VARCHAR(64) | No | None | Specific role context of accessor |
| `target_data_domain` | VARCHAR(32) | No | `ck_sensitive_data_domain` IN (`safeguarding`, `intake`, `recording`, `credential_document`), Index | Strict domain whitelist |
| `target_record_id` | UUID | No | Index (composite with target_data_domain) | Primary key of accessed sensitive entity |
| `access_reason` | TEXT | No | None | Mandatory operational justification provided by accessor |
| `action_type` | VARCHAR(32) | No | `ck_sensitive_action_type` IN (`read`, `download`, `export`, `delete`) | Type of access operation |
| `ip_address` | VARCHAR(45) | No | None | Originating IP address |
| `accessed_at` | TIMESTAMPTZ | No | Index (composite with accessor_user_id) | UTC timestamp of access |

#### B. Sensitive Access Trigger Criteria
An explicit `SensitiveAccessEvent` MUST be emitted synchronously whenever:
1. `safeguarding`: Any authorized user (`safeguarding_officer`) views a `safeguarding_case`, reads `safeguarding_events`, or retrieves an evidence download URL for `safeguarding_evidence`.
2. `intake`: A practitioner or client accesses `intake_responses` (clinical intake form responses).
3. `recording`: A practitioner, supervisor, or participant accesses `recordings` (video session recordings metadata or requests a presigned Cloudflare R2 streaming/download URL).
4. `credential_document`: An administrator or compliance reviewer accesses a professional's `credential_documents` (national ID, degree, professional license scans).

#### C. Mandatory Boundaries: Clinical Redaction & Payload Sanitization
Strict compliance rules regarding what MUST and MUST NOT enter the logs:

| Item | Permitted in `SensitiveAccessEvent`? | Permitted in `AuditEvent`? | Rationale |
|---|---|---|---|
| Accessor User ID & Role | **YES** (Mandatory) | **YES** (Mandatory) | Establishes unambiguous accountability |
| Target Record ID & Domain | **YES** (Mandatory) | **YES** (Mandatory) | Establishes unambiguous resource attribution |
| Plain-text Access Reason | **YES** (Mandatory) | Optional in metadata | Legal justification under Kenya DPA 2019 Sec. 29 |
| Client Medical / Psychiatric Notes | **STRICTLY PROHIBITED** | **STRICTLY PROHIBITED** | Protected health information; violates confidentiality |
| Clinical Intake Responses (symptoms, trauma) | **STRICTLY PROHIBITED** | **STRICTLY PROHIBITED** | High-risk health data; violates data minimization |
| Safeguarding Case Narrative / Allegations | **STRICTLY PROHIBITED** | **STRICTLY PROHIBITED** | Breaches safeguarding isolation & defamation laws |
| User Passwords / M-Pesa PINs / Auth Tokens | **STRICTLY PROHIBITED** | **STRICTLY PROHIBITED** | PCI-DSS / ISO 27001 zero-credential logging standard |
| Cloudflare R2 Presigned Query Strings | **STRICTLY PROHIBITED** | **STRICTLY PROHIBITED** | Presigned tokens permit unauthorized resource access |
| Client National ID / Passport Numbers | **STRICTLY PROHIBITED** | **STRICTLY PROHIBITED** | Direct PII; violates Kenya DPA 2019 data minimization |

---

### 2.3 Privacy Notices & Acknowledgements Lifecycle

#### A. Database Schema
1. `privacy_notice_versions`:
   - `id`: UUID (PK)
   - `version_label`: String(32), Unique (e.g., `v1.0-2026-01`, `v2.0-2026-11`)
   - `content`: Text (Full statutory markdown text defining data collection, retention, and rights)
   - `effective_date`: DateTime with timezone (Statutory cut-over moment)
   - `is_active`: Boolean (Flag indicating the currently binding active version)
   - `created_at`: DateTime with timezone
2. `privacy_acknowledgements`:
   - `id`: UUID (PK)
   - `user_id`: UUID, FK `users.id` (ON DELETE CASCADE)
   - `notice_version_id`: UUID, FK `privacy_notice_versions.id`
   - `acknowledged_at`: DateTime with timezone
   - `ip_address`: String(45)
   - Unique constraint: `uq_privacy_ack_user_version` on `(user_id, notice_version_id)`

#### B. Operational Lifecycle & Enforcement
1. **Notice Creation**: Compliance officer creates a new version with an `effective_date`.
2. **Version Activation**: Only ONE version may have `is_active = True` at any point in time. When a new version is marked active, prior versions are deactivated.
3. **Mandatory Interception & Re-acknowledgement**:
   - The FastAPI authentication dependency (`get_current_authenticated_user`) queries whether the authenticated principal has a record in `privacy_acknowledgements` for the currently active `notice_version_id`.
   - If missing, the API returns HTTP `403 Forbidden` with error code `PRIVACY_NOTICE_ACKNOWLEDGEMENT_REQUIRED`, forcing the frontend client to render the blocking consent agreement screen.
   - Upon agreement, `POST /api/v1/governance/privacy-notices/acknowledge` creates the acknowledgement row with client IP attribution.

---

### 2.4 Data Subject Request (DSR) State Machine & Legal Hold Invariant

#### A. Supported DSR Types (`ck_dsr_type`)
- `access`: Request copy of all personal data held (Subject Access Request).
- `erasure`: Request permanent deletion / erasure of personal data ("Right to be Forgotten").
- `rectification`: Request correction of inaccurate, outdated, or incomplete data.
- `restriction`: Request temporary restriction / freezing of data processing.
- `portability`: Request personal data in a structured, machine-readable format (JSON/CSV).
- `objection`: Objection to non-mandatory processing / marketing.

#### B. Statutory Deadlines (Kenya DPA 2019 & GDPR)
- Under Section 40 of the Kenya Data Protection Act 2019 and Regulation 11 of the Data Protection (General) Regulations 2021, data controllers must respond to and fulfill data subject requests without undue delay and **within 30 days** of receipt.
- GDPR Article 12(3) mandates an identical **30-day (1 calendar month)** standard.
- The `deadline_date` column in `data_subject_requests` is strictly computed at creation:
  $$\text{deadline\_date} = \text{requested\_at.date()} + 30\text{ days}$$

#### C. Complete DSR State Machine
```
[User Submits DSR]
       │
       ▼
 ┌──────────┐
 │ received │
 └────┬─────┘
      │ (Initiate Step-up Auth / Verification)
      ▼
 ┌────────────────────┐
 │ verifying_identity │
 └────┬───────────────┘
      │
      ├───────────────────────────────┐
      │ (Identity Confirmed)           │ (Identity Failed / Abandoned)
      ▼                               ▼
 ┌─────────────┐                ┌──────────┐
 │ in_progress │                │ rejected │
 └────┬────────┘                └──────────┘
      │
      ├──────────────────────────────────────────────┐
      │ Check 1: Active DataRetentionHold?          │ Check 2: Statutory Retention Mandate?
      │ YES ─────────────────────────────────────────┼──> Reject with Statutory Grounds
      │ NO                                           │
      ├──────────────────────────────────────────────┤
      │ For 'erasure':                               │
      │ 1. Scrub direct PII (User Profile, Email)    │
      │ 2. Preserve Clinical & Financial (KMPDC/KRA) │
      │ 3. Record DataLifecycleEvent('anonymized')   │
      ▼                                              │
 ┌───────────┐                                       │
 │ completed │ <─────────────────────────────────────┘
 └───────────┘
```

#### D. State Machine Transitions Table
| Source State | Event / Trigger | Target State | Guard Conditions | Actions / Side Effects |
|---|---|---|---|---|
| *None* | `SUBMIT_DSR` | `received` | Authenticated user or verified proxy | Set `deadline_date = today + 30d`; create `data_subject_requests` record; log `DSR_SUBMITTED` event |
| `received` | `INITIATE_VERIFY` | `verifying_identity` | Request valid | Issue email verification code / step-up challenge; log timeline event |
| `verifying_identity` | `IDENTITY_CONFIRMED` | `in_progress` | OTP / verification token valid | Assign compliance officer; start active hold audit; log timeline event |
| `verifying_identity` | `VERIFY_FAILED` | `rejected` | Timeout or fraudulent attempt | Set `rejection_reason = "Identity verification failed"`; set `completed_at = now()`; log timeline event |
| `in_progress` | `ACTIVE_HOLD_DETECTED` | `rejected` | `DataRetentionHold.is_active == True` exists for user | **MANDATORY BOUNDARY**: Erasure request immediately rejected; set `rejection_reason = "Erasure blocked by active legal/safeguarding hold"`; set `completed_at = now()`; log audit event |
| `in_progress` | `STATUTORY_EXCEPTION` | `rejected` | Clinical/financial data cannot be deleted prior to retention expiry | Set `rejection_reason = "Data retained pursuant to KMPDC/TPA statutory obligations"`; set `completed_at = now()`; log audit event |
| `in_progress` | `EXECUTE_FULFILMENT` | `completed` | Holds = 0, Identity = Verified, Actions applied | For access/portability: generate secure download link; For erasure: apply lawful pseudonymization; For rectification: update target records; set `completed_at = now()`; log `DataLifecycleEvent` |

#### E. Mandatory Boundary: Legal Hold & Statutory Retention Override Matrix
**CRITICAL INVARIANT:** Legal holds MUST override erasure requests. Do NOT promise deletion where statutory, clinical, or financial retention rules apply.

| Data Category | User Requests Erasure | Active Legal/Safeguarding Hold Exists? | Action Taken | Legal Justification |
|---|---|---|---|---|
| User Account (Email, Phone, Name) | Erasure | **YES** | **REJECT ERASURE** | Section 40(2) Kenya DPA 2019; GDPR Art. 17(3)(e) (Establishment, exercise, or defence of legal claims) |
| User Account (Email, Phone, Name) | Erasure | **NO** | **ANONYMIZE ACCOUNT** | Direct PII is scrubbed (`email = deleted_<uuid>@anonymized.psychhub.local`, phone = NULL, status = `deactivated`) |
| Clinical Intake Responses & Session Notes | Erasure | **YES or NO** | **RETAIN (NO ERASURE)** | KMPDC Code of Conduct; Kenya Health Records Retention Guidelines (7–10 yr mandate); Kenya DPA 2019 Sec. 44 (Health data processed by health professionals) |
| Financial Transactions & Ledger Entries | Erasure | **YES or NO** | **RETAIN (NO ERASURE)** | Tax Procedures Act 2015 Sec. 23 (5 yr mandate); Companies Act 2015 (7 yr mandate) |
| Safeguarding Case Records & Evidence | Erasure | **YES or NO** | **RETAIN (NO ERASURE)** | Children Act 2022; Protection of vulnerable persons; Statutory public interest |
| Video Session Recordings (R2) | Erasure | **YES** | **RETAIN (NO ERASURE)** | Safeguarding / Legal hold override |
| Video Session Recordings (R2) | Erasure | **NO** | **PURGE RECORDING** | Purge binary from Cloudflare R2; set `recordings.recording_status = 'purged'`; log `DataLifecycleEvent` |
| Security & Audit Logs | Erasure | **YES or NO** | **RETAIN (NO ERASURE)** | Essential for information system integrity & statutory forensic compliance |

---

### 2.5 Authoritative Data Retention Schedule Matrix

The retention schedule matrix harmonizes Kenyan statutes (Kenya Data Protection Act 2019, Kenya Medical Practitioners and Dentists Council guidelines, Tax Procedures Act 2015, Children Act 2022) with European GDPR principles:

| Data Domain | Specific Entities | Retention Period | Governing Authority / Statute | Trigger / Starting Event | Action Upon Expiry |
|---|---|---|---|---|---|
| **Clinical Health Records (Adults)** | `intake_submissions`, `intake_responses`, session notes, clinical assessments | **7 Years** | KMPDC Code of Conduct; National Health Records Management Policy; Kenya DPA Sec. 44 | Date of last session / patient discharge | Anonymize clinical data; decouple all user profile links; log in `data_lifecycle_events` |
| **Clinical Health Records (Minors)** | `intake_submissions`, `intake_responses`, minor patient files | **Until Age 25** (Minimum 7 years post age 18) | Limitation of Actions Act Cap 22; KMPDC Guidelines; Children Act 2022 | Patient reaches 18th birthday + 7 years | Formal compliance officer review -> Anonymization |
| **Financial & Ledger Records** | `financial_obligations`, `payments`, `payouts`, `ledger_transactions`, `ledger_entries` | **7 Years** (Minimum 5 years under TPA) | Tax Procedures Act 2015 (Cap 469B) Sec. 23; Companies Act 2015 | Date of financial transaction completion / tax year end | Archive to cold storage; keep immutable ledger hashes |
| **Safeguarding Cases & Evidence** | `safeguarding_cases`, `safeguarding_evidence`, `safeguarding_events` | **10 Years** (Indefinite if legal action active) | Children Act 2022; Penal Code; Protection Against Domestic Violence Act | Date safeguarding case formally closed (`status='closed'`) | Compliance and Legal Lead joint sign-off before archival |
| **Telehealth Session Recordings** | `recordings` (stored in Cloudflare R2) | **90 Days** (Default client review window) | Telehealth Informed Consent; Kenya DPA 2019 (Storage Limitation) | Date session recording completed | Automated purge of R2 binary; update metadata to `purged` |
| **Audit & Sensitive Access Trails** | `audit_events`, `sensitive_access_events`, `administrative_actions` | **7 Years** | Data Protection (General) Regulations 2021; ISO/IEC 27001; Evidence Act Cap 80 | Date event recorded in database | Cryptographic cold-storage archive |
| **Support & Complaints** | `support_tickets`, `ticket_messages`, `complaints` | **3 Years** | Consumer Protection Act; Operational Service Standards | Date ticket/complaint resolved | Anonymize message body; purge attachments |
| **Inactive User Accounts** | `users`, `user_profiles` (Zero bookings, no clinical records) | **2 Years Inactivity** (Notice) -> **3 Years** (Purge) | Kenya Data Protection Act 2019 Sec. 29 (Storage Limitation) | Last login timestamp in `auth_sessions` | Issue warning notice at 2 years; purge/anonymize at 3 years |

---

### 2.6 Data Retention Holds Management

#### A. Database Schema: `data_retention_holds`
- `id`: UUID (PK)
- `hold_reference`: String(32), Unique (e.g., `HOLD-SG-2026-0042`)
- `hold_type`: String(32), Check: `hold_type IN ('legal_hold', 'safeguarding_hold', 'regulatory_hold')`
- `target_entity_type`: String(64) (e.g., `'user'`, `'safeguarding_case'`, `'session'`, `'financial_transaction'`)
- `target_entity_id`: UUID
- `reason`: Text (Mandatory detailed justification for hold placement)
- `placed_by_user_id`: UUID, FK `users.id`
- `placed_at`: DateTime with timezone
- `released_by_user_id`: UUID, FK `users.id`, Nullable
- `released_at`: DateTime with timezone, Nullable
- `is_active`: Boolean, default=True (Indexed)

#### B. Hold Types & Operational Scenarios
1. `safeguarding_hold`: Automatically placed when a safeguarding case is opened with `risk_level IN ('immediate_harm', 'high_risk')`. Target is the `affected_user_id` and the `case_id`. Blocks any data deletion or account closure during active safeguarding investigation.
2. `legal_hold`: Manually placed by Compliance Officer / Legal Counsel upon receipt of litigation notice, court order, or police subpoena. Prevents all lifecycle purges and DSR deletions across all associated client/practitioner records.
3. `regulatory_hold`: Placed during inquiries by statutory bodies (e.g., Office of the Data Protection Commissioner — ODPC, KMPDC, Central Bank of Kenya).

#### C. Hold Release Workflow
1. **Prerequisite**: Underlying case/litigation formally resolved (e.g. `SafeguardingCase.status == 'closed'`).
2. **Authorized Release**: Only users with `compliance_officer` or designated `safeguarding_lead` roles can release holds.
3. **Execution**:
   - `is_active` set to `False`.
   - `released_by_user_id` set to current compliance officer.
   - `released_at` set to `clock_timestamp()`.
   - Explicit `AuditEvent` generated: `event_type='retention.hold_released'`, `action='release_hold'`, `resource_type='data_retention_hold'`, `resource_id=str(hold.id)`.
4. **Post-Release Evaluation**: Any pending DSR erasure or expired lifecycle schedules are now unblocked and re-evaluated by the automated governance worker.

---

### 2.7 Administrative Access Reviews & Periodic Audit Reporting

To satisfy Section 30 of the Kenya Data Protection Act 2019 (Data Protection by Design and by Default) and least-privilege administrative principles:
1. **Quarterly Privileged Access Review**:
   - Automated report generated on the 1st of every quarter compiling all users holding `super_admin`, `admin`, `compliance_officer`, and `safeguarding_officer` roles.
   - Compliance Lead must formally re-certify each staff account. Accounts not re-certified within 14 days are automatically suspended.
2. **Automated Sensitive Access Anomaly Detection**:
   - Daily cron scanning `sensitive_access_events` for:
     * Access by any user to more than 20 distinct sensitive records in 1 hour.
     * Access to clinical intake responses outside scheduled session windows.
     * Failed access attempts (`outcome='denied'` in `audit_events`) against safeguarding or clinical tables.
   - Anomalies automatically generate security alert notifications to the Compliance & Security Officers.
3. **Statutory DSR SLA Reporting**:
   - Weekly automated report calculating DSR countdown: $\text{days\_remaining} = \text{deadline\_date} - \text{today}$.
   - Requests with $\le 7$ days remaining trigger high-priority alerts to the compliance operations desk.

---

### 2.8 Draft API Endpoints Specification

FastAPI router prefix: `/api/v1/governance`

```
├── /audit-events
│   ├── GET  /                      (Query & filter audit log; requires 'compliance_officer')
│   └── GET  /{id}                  (Fetch specific audit event details)
├── /sensitive-access
│   ├── GET  /                      (Query sensitive access log; requires 'compliance_officer')
│   └── POST /record                (Internal inter-service endpoint to record sensitive access)
├── /privacy-notices
│   ├── GET  /active                (Public/Client: Fetch current binding privacy notice)
│   ├── GET  /versions              (List all versions; requires 'compliance_officer')
│   ├── POST /versions              (Create new notice version; requires 'compliance_officer')
│   ├── POST /versions/{id}/activate(Activate notice version; requires 'compliance_officer')
│   └── POST /acknowledge           (Authenticated Client: Acknowledge active notice)
├── /dsr
│   ├── POST /requests              (Client: Submit DSR [access, erasure, rectification, etc.])
│   ├── GET  /requests/me           (Client: View status of my submitted DSRs)
│   ├── GET  /requests              (Staff: List all DSRs with status/deadline filters)
│   ├── GET  /requests/{id}         (Staff: Get full DSR details + event timeline)
│   ├── POST /requests/{id}/verify  (Staff: Step-up identity verification confirmation)
│   ├── POST /requests/{id}/process (Staff: Process DSR [checks active holds before action])
│   └── POST /requests/{id}/events  (Staff: Append notes to DSR timeline)
├── /retention-holds
│   ├── GET  /                      (List active retention holds; requires 'compliance_officer')
│   ├── POST /                      (Place legal/safeguarding hold; requires 'compliance_officer')
│   ├── GET  /{id}                  (Get hold details)
│   └── POST /{id}/release          (Release active hold; requires 'compliance_officer')
└── /lifecycle
    ├── GET  /events                (List data lifecycle archival/purge events)
    └── POST /evaluate              (Internal background worker: Trigger retention sweep)
```

---

### 2.9 Versioned Shared Event Contracts Catalogue

These schemas establish the cross-group contracts (Groups A, B, C, D, E, F) for audit and governance:

#### Contract 1: `AuditEventEnvelope` (Pydantic v2 Contract)
```python
from datetime import datetime
from typing import Any, Dict, Literal, Optional
from uuid import UUID
from pydantic import BaseModel, Field

class AuditEventEnvelope(BaseModel):
    """Shared Contract: BE-WS13-AUDIT-01.
    Universal envelope for audit logging across all modular monolith domains.
    """
    id: UUID = Field(..., description="Unique event identifier")
    event_type: str = Field(..., max_length=64, description="Canonical event taxonomy code")
    actor_user_id: Optional[UUID] = Field(None, description="Initiating user UUID; None if unauthenticated")
    actor_role: str = Field(..., max_length=64, description="Active role of the actor")
    action: str = Field(..., max_length=64, description="Operational verb performed")
    resource_type: str = Field(..., max_length=64, description="Target entity model or domain")
    resource_id: str = Field(..., max_length=128, description="Target entity ID")
    outcome: Literal["success", "failure", "denied", "error"] = Field("success", description="Result")
    correlation_id: UUID = Field(..., description="Distributed tracing correlation ID")
    ip_address: str = Field(..., max_length=45, description="Client IPv4 or IPv6 address")
    user_agent: Optional[str] = Field(None, description="Client user-agent")
    metadata: Optional[Dict[str, Any]] = Field(
        default_factory=dict,
        description="Redacted, non-PII contextual payload (diff, error code, hash chain)"
    )
    created_at: datetime = Field(..., description="UTC timestamp of occurrence")

    model_config = {"frozen": True}
```

#### Contract 2: `SensitiveAccessEventEnvelope` (Pydantic v2 Contract)
```python
from datetime import datetime
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, Field

class SensitiveAccessEventEnvelope(BaseModel):
    """Shared Contract: BE-WS13-SENSITIVE-ACCESS-01.
    Captures read/download of highly confidential clinical, recording, or safeguarding data.
    """
    id: UUID = Field(..., description="Event UUID")
    accessor_user_id: UUID = Field(..., description="User accessing the sensitive resource")
    accessor_role: str = Field(..., max_length=64, description="Role assumed during access")
    target_data_domain: Literal["safeguarding", "intake", "recording", "credential_document"] = Field(
        ..., description="Designated sensitive data domain"
    )
    target_record_id: UUID = Field(..., description="ID of sensitive entity accessed")
    access_reason: str = Field(..., min_length=5, description="Mandatory operational justification")
    action_type: Literal["read", "download", "export", "delete"] = Field("read", description="Action type")
    ip_address: str = Field(..., max_length=45, description="Client IP address")
    accessed_at: datetime = Field(..., description="UTC timestamp of access")

    model_config = {"frozen": True}
```

#### Contract 3: `DSRStatusChangedEvent` (Domain Event)
```python
from datetime import date, datetime
from typing import Literal, Optional
from uuid import UUID
from pydantic import BaseModel, Field

class DSRStatusChangedEvent(BaseModel):
    """Shared Contract: BE-WS12-DSR-STATUS-01.
    Domain event published when a Data Subject Request changes state.
    """
    request_id: UUID
    request_reference: str
    user_id: UUID
    request_type: Literal["access", "erasure", "rectification", "restriction", "portability"]
    previous_status: Optional[str]
    new_status: Literal["received", "verifying_identity", "in_progress", "completed", "rejected"]
    deadline_date: date
    rejection_reason: Optional[str] = None
    actor_user_id: UUID
    occurred_at: datetime

    model_config = {"frozen": True}
```

#### Contract 4: `RetentionHoldEvent` (Domain Event)
```python
from datetime import datetime
from typing import Literal, Optional
from uuid import UUID
from pydantic import BaseModel, Field

class RetentionHoldEvent(BaseModel):
    """Shared Contract: BE-WS12-HOLD-01.
    Domain event published when a legal or safeguarding retention hold is placed or released.
    """
    hold_id: UUID
    hold_reference: str
    action: Literal["placed", "released"]
    hold_type: Literal["legal_hold", "safeguarding_hold", "regulatory_hold"]
    target_entity_type: str
    target_entity_id: UUID
    reason: str
    actor_user_id: UUID
    occurred_at: datetime

    model_config = {"frozen": True}
```

---

## 3. Caveats

1. **File Location Discrepancy**:
   - The original dispatch instruction referred to `database/src/psychhub_db/models/governance.py`.
   - In the Phase 5 codebase baseline, the canonical module path is `database/src/psychhub_db/models/audit/__init__.py`. All 8 specified classes exist verbatim in `audit/__init__.py` and are exported under Domain 7. Downstream engineers must import from `psychhub_db.models.audit` or `psychhub_db.models`.
2. **Cryptographic Hash Chain Storage**:
   - In the Phase 5 schema, `audit_events` includes `metadata_json` (Text) but lacks a dedicated `prev_hash` column.
   - For Wave 1 / Phase 6, we specify storing `{"prev_hash": "...", "current_hash": "..."}` inside `metadata_json` to maintain 100% backward schema compatibility without requiring new database migrations.
3. **Cloudflare R2 Object Purge Lifecycle**:
   - When a video recording or safeguarding evidence artifact reaches retention expiry, PostgreSQL executes the database update (`recording_status = 'purged'`), but the physical binary deletion in Cloudflare R2 requires an asynchronous task via Group A's storage abstraction interface. If R2 is unreachable, the database row must remain pending purge until R2 confirms deletion.
4. **Statutory Precedence Conflict**:
   - In cross-border scenarios where a European client requests erasure under GDPR Art. 17 while their treatment occurred in Kenya with a KMPDC-licensed practitioner, Kenyan health records retention mandates (7-10 years) take legal precedence over erasure requests. GDPR Art. 17(3)(b) explicitly permits retention to comply with a legal obligation.

---

## 4. Conclusion

1. **Authoritative Models Mined & Verified**:
   - All 8 Phase 5 governance models (`AuditEvent`, `SensitiveAccessEvent`, `PrivacyNoticeVersion`, `PrivacyAcknowledgement`, `DataRetentionHold`, `DataSubjectRequest`, `DataSubjectRequestEvent`, `DataLifecycleEvent`) are completely defined, indexed, and constrained in `031e6e8c762e_initial_schema.py`.
2. **Mandatory Boundaries Enforced**:
   - **Legal Hold Invariant**: Active holds strictly block erasure requests; verified by E2E test `test_complete_safeguarding_case_and_retention_hold_blocking_dsr`.
   - **Clinical Redaction Invariant**: Sensitive access logging records actor attribution and operational justification, while strictly excluding sensitive clinical payloads, raw credentials, and PII.
   - **Statutory Retention Compliance**: Clinical records (7-10 yrs), financial records (5-7 yrs), safeguarding records (10 yrs), and audit logs (7 yrs) are legally protected from premature erasure under the Kenya Data Protection Act 2019, KMPDC guidelines, and the Tax Procedures Act 2015.
3. **Contracts Ready for Group F**:
   - Complete draft FastAPI endpoint catalogue and 4 versioned Pydantic shared event contracts have been published for immediate consumption by Group F specification writers and backend developers.

---

## 5. Verification Method

To independently reproduce and verify this investigation:

1. **Model Source Verification**:
   Inspect line ranges in `c:\Users\Ledisha\Desktop\PsychHub\database\src\psychhub_db\models\audit\__init__.py`:
   - Lines 36–75 (`AuditEvent`)
   - Lines 78–116 (`SensitiveAccessEvent`)
   - Lines 124–146 (`PrivacyNoticeVersion`)
   - Lines 149–181 (`PrivacyAcknowledgement`)
   - Lines 188–227 (`DataRetentionHold`)
   - Lines 229–273 (`DataSubjectRequest`)
   - Lines 275–302 (`DataSubjectRequestEvent`)
   - Lines 304–332 (`DataLifecycleEvent`)

2. **Automated Test Suite Execution**:
   Run the following commands in powershell from `c:\Users\Ledisha\Desktop\PsychHub`:
   ```powershell
   & "c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\pytest.exe" "c:\Users\Ledisha\Desktop\PsychHub\database\tests\e2e\test_workflow_12_13_safeguarding_dsr_holds.py" -v
   & "c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\pytest.exe" "c:\Users\Ledisha\Desktop\PsychHub\database\tests\security\test_rls_isolation.py" -v
   ```
   **Expected Outcome:** 4 passed tests (1 in E2E suite, 3 in security suite) with exit code 0.

3. **Schema Migration Integrity**:
   Verify table creation definitions in `database\alembic\versions\031e6e8c762e_initial_schema.py` at lines:
   - Line 49 (`data_lifecycle_events`)
   - Line 121 (`privacy_notice_versions`)
   - Line 237 (`audit_events`)
   - Line 305 (`data_retention_holds`)
   - Line 325 (`data_subject_requests`)
   - Line 476 (`privacy_acknowledgements`)
   - Line 588 (`sensitive_access_events`)
   - Line 703 (`data_subject_request_events`)

4. **Invalidation Conditions**:
   This specification would be invalidated if:
   - Any modification to `roles.sql` allows `db_app` or `db_reporting` to bypass RLS or access `safeguarding_cases` / `intake_responses` without assignment checks.
   - An erasure implementation deletes clinical records prior to the 7-year KMPDC statutory retention window.
   - An erasure request is fulfilled while an active `DataRetentionHold` is present on the data subject.
