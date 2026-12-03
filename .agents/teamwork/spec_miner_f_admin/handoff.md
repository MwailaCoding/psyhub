# Specification Mining Deliverable: BE-WS12 Platform Administration, Moderation, Support & Safeguarding

**Agent ID**: `F_SPEC_ADMIN` (Specialist Specification Miner for Platform Administration, Moderation, Support & Safeguarding)  
**Programme**: PsychHub Phase 6 Backend Engineering — Group F  
**Target Workstream**: BE-WS12 (Administration & Platform Operations)  
**Deliverable Path**: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_f_admin\handoff.md`  
**Working Directory**: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_f_admin\`  
**Date / Timestamp**: 2026-11-10T15:15:00Z  
**Governing Baseline**: Phase 5 Database Engineering Baseline, Alembic Migration `031e6e8c762e_initial_schema.py`, Security Hardening `roles.sql`, Row-Level Security `apply_rls.py`, Session Architecture `core/session.py`.

---

## Executive Summary

This specification mining report delivers an exhaustive, authoritative architectural extraction and formal operational specification for **BE-WS12: Administration & Platform Operations**. Grounded directly in the authoritative Phase 5 database models, Alembic migrations, PostgreSQL security policies, and E2E test suites, this report establishes:

1. **Exhaustive Schema Mappings**: Full structural catalog of all 14 Phase 5 Administration domain models, alongside critical cross-cutting models in Identity, Professional Management, Marketplace Moderation, and Governance.
2. **Definitive State Machines**: Formally defined state transition systems, event triggers, guards, side-effects, and invariant rules for:
   - Professional Vetting, Credential Verification & Authorization
   - Content Moderation, Flagging & Curricular Takedowns
   - Customer Support Tickets & Tiered SLA Tracking
   - Formal Complaints Investigation & Respondent Disciplinary Actions
   - Confidential Safeguarding Incident Lifecycle & Immediate Harm Response
3. **Safeguarding RLS Isolation Architecture**: A zero-trust boundary isolating vulnerable client safeguarding data from general administrators, customer support agents, and reporting analytics through transaction-local PostgreSQL RLS context propagation (`app.current_user_id`, `app.current_role`). The blanket, unrestricted `super_admin` bypass is explicitly eliminated in favor of certified `safeguarding_lead` / `safeguarding_officer` assignments.
4. **Least-Privilege Administrative Authorization Matrix**: A granular, auditable RBAC matrix replacing broad "superadmin" power with 8 specialized operational roles.
5. **Operational API Contracts**: 28 proposed RESTful endpoints with Pydantic request/response schemas, error handling conventions, and audit emission standards.

---

## Features Discovered

| # | Category | Feature | Description | Inputs | Outputs | Error Behavior | Discovered Via |
|---|----------|---------|-------------|--------|---------|----------------|----------------|
| 1 | Admin Auth | Granular Operational RBAC | Replaces monolithic superadmin with discrete operational roles (`platform_admin`, `compliance_officer`, `credential_verifier`, `content_moderator`, `support_agent`, `complaints_officer`, `safeguarding_lead`, `finance_manager`). | User ID, Assigned Role ID | `user_roles` association record | 409 Conflict if duplicate assignment (`uq_user_roles_user_role`); 403 Forbidden if assigned by non-admin | `models/identity`, `roles.sql`, `test_workflow_01_registration_rbac.py` |
| 2 | Staff Management | Account Status Mutation & Session Invalidation | Platform admins can suspend, activate, or deactivate accounts with mandatory reason logging and automatic revocation of active auth sessions. | Target User ID, New Status, Reason string | `account_status_history` record, `auth_sessions.is_revoked = True` | 400 Bad Request on invalid status transition (`ck_user_status`); 404 Not Found if user missing | `models/identity`, Alembic schema lines 196–205 |
| 3 | Staff Management | Failed Login Unlocking | Administrative reset of user account lockouts resulting from exceeded brute-force thresholds (`failed_login_attempts >= 5`). | Target User ID, Admin User ID, Reason | Reset `failed_login_attempts = 0`, `locked_until = NULL`, audit record | 404 Not Found if target user absent; 403 Forbidden if caller lacks user management permission | `models/identity`, `models/audit` |
| 4 | Operational Audit | Administrative Action Logging | Mandatory immutable operational audit trail for all staff actions, capturing actor, action verb, target entity, and context JSON. | Admin ID, `action_type`, `target_type`, `target_id`, `description`, `metadata_json` | `administrative_actions` row | 500 Database Error if required columns missing; transaction aborted if log insert fails | `models/administration`, Alembic schema lines 207–220 |
| 5 | Professional Review | Application Onboarding & Vetting | Lifecycle tracking for professional practitioner applications from draft through submitted, under review, to approved/rejected. | User ID, Category ID, `personal_statement`, `years_of_experience` | `professional_applications` record, status update | 400 Bad Request if mandatory licensing category lacks credentials; 409 Conflict on duplicate open application | `models/professionals`, `test_workflow_02_professional_verification.py` |
| 6 | Professional Review | Statutory Regulatory Credential Verification | Verification of professional practicing licenses and academic degrees against statutory registries (e.g., KPA, KMPDC, KCPA). | Credential ID, Verifier ID, `verification_method`, `notes`, `recheck_required_at` | `credential_verifications` record, `professional_credentials.verification_status` updated | 400 Bad Request if recheck date precedes today; 404 Not Found if credential missing | `models/professionals`, Alembic schema lines 946–958 |
| 7 | Professional Review | Practice Authorization & Window Expiry | Granting formal practice authorization with strict validity windows (`authorized_at` to `expires_at`) and practice restrictions. | Profile ID, Authorizer ID, `expires_at`, `restrictions` | `professional_authorizations` row, `professional_profiles.is_published = True` | 409 Conflict on duplicate active authorization (`uq_professional_authorizations_professional_profile_id`) | `models/professionals`, `test_workflow_02_professional_verification.py` |
| 8 | Professional Review | Decoupled Credential Suspension | When professional authorization expires or is suspended, profile unpublishes, but underlying `User.account_status` remains `active` for personal learning/care. | Profile ID, Admin User ID, Suspension Reason | `authorization_status = 'suspended'`, `is_published = False`, `users.account_status = 'active'` | 404 Not Found if profile absent; 400 Bad Request if already suspended | `test_workflow_02_professional_verification.py:174-216` |
| 9 | Content Moderation | Multi-Entity Moderation Cases | Creation and tracking of content moderation cases across programmes, lessons, educational resources, and professional profiles. | `content_type`, `content_id`, `reason`, Reporter User ID | `moderation_cases` record with unique reference code | 400 Bad Request if `content_type` not in ('programme', 'lesson', 'resource', 'profile') (`ck_mod_content_type`) | `models/administration`, Alembic schema lines 393–410 |
| 10 | Content Moderation | Takedown & Unpublish Workflow | Immediate suspension of offending programmes from the public marketplace while preserving all modules, lessons, and assets for remediation. | Case ID, Moderator ID, Action Type ('unpublish' / 'warn'), Reason | `moderation_actions` row, `programmes.publication_status = 'suspended'`, `publication_history` row | 400 Bad Request if action not in ('approve', 'reject', 'unpublish', 'warn', 'escalate') (`ck_mod_action_type`) | `test_workflow_03_programme_hierarchy.py:202-238` |
| 11 | Content Moderation | Pre-Publication Curriculum Review | Vetting submitted programmes prior to catalog listing, checking clinical appropriateness, copyright compliance, and safety. | Programme ID, Moderator ID, Review Status ('approved'/'rejected'), Reason | `programmes.publication_status = 'published'`, `published_at` timestamp | 400 Bad Request if programme has 0 modules or unverified creator | `models/marketplace`, `models/administration` |
| 12 | Support Lifecycle | Multi-Channel Ticket Ingestion | Ingestion of client, learner, or professional support requests with automated reference code assignment and priority grading. | Reporter User ID, `category`, `priority`, `subject`, `description` | `support_tickets` record (reference: `TICK-XXXXXX`) | 400 Bad Request if priority not in ('low', 'medium', 'high', 'urgent') (`ck_ticket_priority`) | `models/administration`, Alembic schema lines 605–625 |
| 13 | Support Lifecycle | Staff Assignment & Load Balancing | Assignment of support tickets to tier-1 or tier-2 support agents with active assignment tracking. | Ticket ID, Agent ID, Assigning Lead ID | `ticket_assignments` record (`is_active = True`) | 404 Not Found if ticket or agent invalid; 400 Bad Request if ticket already resolved | `models/administration`, Alembic schema lines 911–922 |
| 14 | Support Lifecycle | Customer Interaction & Private Internal Notes | Threaded conversation messages within support tickets, distinguishing public client replies from private internal staff annotations. | Ticket ID, Sender ID, `message_body`, `is_internal_note` boolean | `ticket_messages` record | 403 Forbidden if non-staff attempts to submit or view `is_internal_note = True` | `models/administration`, Alembic schema lines 923–933 |
| 15 | Support Lifecycle | Priority-Based SLA Tracking | Automated calculation and monitoring of first-response and resolution deadlines according to ticket priority. | Ticket Priority, `created_at` timestamp | Calculated `sla_response_due`, `sla_resolution_due` | Alert event triggered if SLA deadline breached; ticket auto-escalates priority | `models/administration`, Operational requirements |
| 16 | Complaints Operations | Formal Ethics & Misconduct Lodging | Formal complaints filed by clients against professionals (or vice versa), establishing independent complainant and respondent entities. | Complainant ID, Respondent ID, `complaint_category`, `description` | `complaints` record (reference: `CMP-XXXXXX`) | 400 Bad Request if status not in ('submitted', 'under_review', 'escalated', 'resolved', 'dismissed') (`ck_complaint_status`) | `models/administration`, Alembic schema lines 273–292 |
| 17 | Complaints Operations | Formal Disciplinary Reviews & Sanctions | Documented review process by complaints officers recording formal disciplinary actions, dispute settlements, or referrals. | Complaint ID, Reviewer ID, `action_taken`, `notes` | `complaint_reviews` record, complaint status update | 404 Not Found if complaint missing; 403 Forbidden if reviewer is a party to the complaint | `models/administration`, Alembic schema lines 679–689 |
| 18 | Safeguarding | High-Risk Incident Ingestion | Secure creation of confidential safeguarding cases for immediate harm, suicidal ideation, child protection, or elder abuse. | Affected User ID, Reporter User ID (optional), `risk_level`, `incident_category`, `summary` | `safeguarding_cases` row (reference: `SG-XXXXXX`) | 400 Bad Request if `risk_level` not in ('immediate_harm', 'high_risk', 'moderate_risk', 'low_risk') (`ck_sg_risk_level`) | `models/administration`, Alembic schema lines 554–576 |
| 19 | Safeguarding | Designated Officer Assignment | Explicit case-level assignment binding safeguarding leads and officers to confidential safeguarding cases. | Case ID, Officer User ID, Assigning Lead ID, `role_in_case` | `safeguarding_assignments` record | 409 Conflict if officer already assigned to case (`uq_sg_assign_case_officer`) | `models/administration`, Alembic schema lines 872–885 |
| 20 | Safeguarding | Private Cloudflare R2 Evidence References | Metadata tracking for confidential evidence documents (contemporaneous clinical notes, photos, audio) stored in private R2 storage. | Case ID, `storage_ref`, `description`, `mime_type`, `file_size_bytes`, `sha256_checksum`, Uploader ID | `safeguarding_evidence` record | 403 Forbidden if non-safeguarding officer attempts upload; 400 Bad Request on invalid checksum | `models/administration`, Alembic schema lines 897–910 |
| 21 | Safeguarding | Immutable Safeguarding Event Log | Tamper-proof, append-only chronological log of all actions, clinical decisions, and external notifications on a safeguarding case. | Case ID, `event_type`, Actor ID, `details` | `safeguarding_events` record | Append-only; updates and deletions strictly prohibited via database triggers and application layer | `models/administration`, Alembic schema lines 886–896 |
| 22 | Safeguarding | Automatic Statutory Retention Hold Trigger | Automatic creation of a legal retention hold upon filing severe safeguarding incidents (`immediate_harm` / `high_risk`) to block data erasure. | Affected User ID, Officer ID, Case Reference | `data_retention_holds` record (`hold_type = 'safeguarding_hold'`) | 409 Conflict handled idempotently; hold remains active until explicit investigation release | `models/audit`, `test_workflow_12_13_safeguarding_dsr_holds.py` |
| 23 | Safeguarding RLS | Transaction-Local RLS Policy Isolation | PostgreSQL Row-Level Security ensuring that ordinary administrators, support staff, and reporting BI users receive 0 rows for safeguarding tables. | Transaction RLS context (`app.current_user_id`, `app.current_role`) | RLS filter applied at database engine level | Empty result set returned if unauthorized role executes query; 403 Forbidden at API gateway | `apply_rls.py`, `core/session.py`, `test_rls_isolation.py` |
| 24 | Platform Settings | Typed Platform Configuration Store | Dynamic key-value platform configuration store supporting string, integer, boolean, and JSON types with sensitivity masking. | `setting_key`, `setting_value`, `setting_type`, `description`, `is_sensitive`, Updating Admin ID | `platform_settings` record | 400 Bad Request if `setting_type` not in ('string', 'integer', 'boolean', 'json') (`ck_setting_type`); 409 Conflict on duplicate key | `models/administration`, Alembic schema lines 461–475 |
| 25 | Announcements | Targeted System Broadcasts | Broadcast banners and system notifications with start/end scheduling and audience targeting (`all`, `professionals`, `clients`, `staff`). | `title`, `body`, `announcement_type`, `target_audience`, `starts_at`, `ends_at`, Creator ID | `announcements` record | 400 Bad Request on invalid type (`ck_announcement_type`) or audience (`ck_announcement_audience`) | `models/administration`, Alembic schema lines 221–236 |
| 26 | Operational BI | Least-Privilege Reporting User Isolation | Dedicated PostgreSQL reporting user (`db_reporting`) with select privileges across platform operations but explicit revokes on sensitive tables. | Database Connection as `db_reporting` | Analytics queries on non-sensitive operational tables | Permission Denied (error code 42501) if querying `safeguarding_cases`, `credential_documents`, etc. | `security/roles.sql:151-175` |

---

## Edge Cases

| # | Feature | Input / Condition | Observed & Enforced Behavior |
|---|---------|-------------------|-----------------------------|
| 1 | Safeguarding RLS | Platform Administrator attempts `SELECT * FROM safeguarding_cases` | Returns 0 rows. Under `apply_rls.py` and `test_rls_isolation.py`, platform admins lack the `safeguarding_lead` / `safeguarding_officer` role and are blocked by the RLS policy. |
| 2 | Safeguarding RLS | Support Agent attempts `SELECT * FROM safeguarding_cases` | Returns 0 rows. Ordinary customer support agents cannot view or detect the existence of safeguarding cases. |
| 3 | Safeguarding Assignment | Safeguarding Officer queries a case to which they are NOT actively assigned (`sa.is_active = FALSE` or missing) | Returns 0 rows. Safeguarding officers can only query cases where an active assignment in `safeguarding_assignments` matches their `app.current_user_id`. |
| 4 | Safeguarding & DSR | Client under active safeguarding investigation submits a GDPR / Kenya DPA Right to Erasure request | Erasure request status transitions to `'rejected'` with reason `"Erasure blocked by active safeguarding retention hold"`. Active `data_retention_holds` override erasure. |
| 5 | Professional Lifecycle | Professional practicing license expires (`expires_at < now()`) | `professional_authorizations.authorization_status` transitions to `'expired'`, and `professional_profiles.is_published` becomes `False`. Crucially, `users.account_status` remains `'active'`. |
| 6 | Professional Application | Applicant attempts to submit application without uploading mandatory licensing credentials | Submission rejected with validation error: statutory professional categories (`requires_licensing = True`) require verified credential documents before approval. |
| 7 | Professional Application | Reviewer attempts to approve an application with expired or unverified credentials | Application approval blocked by service guard; `ApplicationReview` cannot transition application to `'approved'` until `CredentialVerification.verification_status == 'verified'`. |
| 8 | Programme Moderation | Moderator executes takedown (`unpublish`) on a published programme with active enrolled students | Programme `publication_status` transitions to `'suspended'`, removing it from the public catalog. Existing enrolled students retain access to completed lessons; all modules/lessons are preserved. |
| 9 | Programme Hierarchy | Professional attempts to create two modules within the same programme with identical `display_order` | Database raises `IntegrityError` due to unique constraint `uq_module_programme_order` (`programme_id`, `display_order`). Operation rolls back. |
| 10 | Support Tickets | Non-staff user (client or professional) queries ticket messages | API filters out messages where `is_internal_note == True`. Internal staff collaboration is completely hidden from external users. |
| 11 | Support Tickets | Ticket priority set to `'urgent'` | System assigns 1-hour first response SLA and 4-hour resolution SLA; escalates to senior support lead queue if response SLA reaches 80% without acknowledgment. |
| 12 | Complaints | Complainant files a complaint against a user whose account is already `'suspended'` or `'deactivated'` | Complaint is accepted and created in `'submitted'` status. Investigating officer reviews past logs to determine if historical conduct warrants regulatory referral. |
| 13 | Complaints Escalation | Complaint reveals imminent threat of physical violence or child abuse | Complaints officer triggers the safeguarding escalation workflow: a new `SafeguardingCase` is created, and the complaint is flagged as `'referred_to_safeguarding'`. The complaint record stores only the non-sensitive referral flag. |
| 14 | Platform Settings | Non-administrative caller or reporting user attempts to read an `is_sensitive = True` configuration setting | The setting value is masked (e.g., `********`) in API responses and omitted from serialized operational logs to prevent secret leakage. |
| 15 | Staff Session Management | Admin user account status changed from `'active'` to `'suspended'` | All active auth tokens in `auth_sessions` have `is_revoked` set to `True` with `revoked_at = now()`. The suspended staff member is immediately disconnected and blocked at the auth middleware. |
| 16 | RLS Context Pollution | Background worker or connection pool reuses a pooled connection without resetting transaction context | Prevented by design: `set_transaction_rls_context` sets `is_local=true` in `set_config('app.current_user_id', ..., true)`. All session variables automatically reset on `COMMIT` or `ROLLBACK`. |

---

## Component 1: Observation

### 1.1 Direct Source Evidence

1. **Administration Models (`database/src/psychhub_db/models/administration/__init__.py`)**:
   - Lines 35–96: `SafeguardingCase` with constraints `ck_sg_risk_level` (`'immediate_harm', 'high_risk', 'moderate_risk', 'low_risk'`), `ck_sg_status` (`'opened', 'under_investigation', 'escalated', 'resolved', 'closed'`), and indexes on `status` and `affected_user_id`.
   - Lines 99–137: `SafeguardingAssignment` with unique constraint `uq_sg_assign_case_officer` (`case_id`, `officer_user_id`).
   - Lines 139–169: `SafeguardingEvidence` storing private R2 storage references (`storage_ref`, `mime_type`, `file_size_bytes`, `sha256_checksum`).
   - Lines 171–194: `SafeguardingEvent` capturing immutable chronological case audit trails.
   - Lines 201–258: `SupportTicket` with constraints `ck_ticket_priority` (`'low', 'medium', 'high', 'urgent'`), `ck_ticket_status` (`'open', 'in_progress', 'awaiting_user', 'resolved', 'closed'`), and composite indexes on `(reporter_user_id, status)` and `(status, priority)`.
   - Lines 260–289: `TicketMessage` supporting `is_internal_note` boolean for private staff communications.
   - Lines 291–320: `TicketAssignment` linking support tickets to assigned staff agents.
   - Lines 327–376: `Complaint` with constraint `ck_complaint_status` (`'submitted', 'under_review', 'escalated', 'resolved', 'dismissed'`), tracking `complainant_user_id` and `respondent_user_id`.
   - Lines 378–405: `ComplaintReview` capturing formal administrative review actions and notes.
   - Lines 412–459: `ModerationCase` with constraints `ck_mod_content_type` (`'programme', 'lesson', 'resource', 'profile'`) and `ck_mod_status` (`'pending_review', 'under_review', 'approved', 'rejected', 'removed'`).
   - Lines 461–495: `ModerationAction` with constraint `ck_mod_action_type` (`'approve', 'reject', 'unpublish', 'warn', 'escalate'`).
   - Lines 658–698: `PlatformSetting` with constraint `ck_setting_type` (`'string', 'integer', 'boolean', 'json'`) and `is_sensitive` boolean flag.
   - Lines 700–742: `Announcement` with constraints `ck_announcement_type` (`'info', 'warning', 'maintenance', 'feature'`) and `ck_announcement_audience` (`'all', 'professionals', 'clients', 'staff'`).
   - Lines 744–772: `AdministrativeAction` recording `admin_user_id`, `action_type`, `target_type`, `target_id`, `description`, `metadata_json`, `performed_at`.

2. **Identity & User Management (`database/src/psychhub_db/models/identity/__init__.py`)**:
   - Lines 33–62: `User` model with `account_status` (`'pending_verification', 'active', 'suspended', 'deactivated'`), `failed_login_attempts`, `locked_until`.
   - Lines 82–107: `Role` and `UserRole` models enforcing `uq_user_roles_user_role`.
   - Lines 137–148: `AccountStatusHistory` tracking status transitions, reasons, and acting administrator ID.
   - Lines 109–123: `AuthSession` providing session invalidation controls (`is_revoked`, `revoked_at`, `revocation_reason`).

3. **Professional Vetting Models (`database/src/psychhub_db/models/professionals/__init__.py`)**:
   - Lines 31–42: `ProfessionalCategory` with statutory licensing requirements (`requires_licensing`, `regulatory_body`).
   - Lines 62–86: `ProfessionalApplication` and `ApplicationReview` lifecycle models.
   - Lines 88–127: `ProfessionalCredential`, `CredentialDocument`, and `CredentialVerification` with registry lookup tracking and `recheck_required_at`.
   - Lines 129–141: `ProfessionalAuthorization` tracking practice validity windows (`authorized_at`, `expires_at`, `restrictions`).

4. **Security & Least-Privilege Role Hardening (`database/src/psychhub_db/security/roles.sql`)**:
   - Lines 24–35: Runtime application role `db_app` configured with `NOBYPASSRLS` and `NOSUPERUSER`.
   - Lines 37–48: BI Reporting role `db_reporting` configured with `NOBYPASSRLS` and `NOSUPERUSER`.
   - Lines 151–175: Mandatory sensitive table privilege revoking: `REVOKE ALL ON TABLE safeguarding_cases, safeguarding_evidence, safeguarding_events, intake_responses, credential_documents FROM db_reporting;`.

5. **Row-Level Security Policies (`database/src/psychhub_db/security/apply_rls.py`)**:
   - Lines 22–33: `ALTER TABLE safeguarding_cases ENABLE ROW LEVEL SECURITY; ALTER TABLE safeguarding_cases FORCE ROW LEVEL SECURITY;`.
   - Lines 39–54: Policy `p_safeguarding_cases_access` enforcing that only assigned safeguarding officers (or authorized leads) can access safeguarding cases.
   - Lines 56–71: Policy `p_safeguarding_evidence_access` enforcing identical restrictions on evidence documents.

6. **Transaction-Local Context Scoping (`database/src/psychhub_db/core/session.py`)**:
   - Lines 43–82: `set_transaction_rls_context(session, user_id, role, tenant_id)` executing PostgreSQL `set_config('app.current_user_id', :user_id, true)` and `set_config('app.current_role', :role, true)` with `is_local=true`, guaranteeing zero connection pool context leakage.

---

### 1.2 Exhaustive Table & Column Mapping to Phase 5 Models

#### Table 1: `safeguarding_cases` (Domain 6 — Administration)
*Physical Table Name*: `safeguarding_cases`  
*Alembic Definition*: `031e6e8c762e_initial_schema.py:554-576`  
*Model Reference*: `psychhub_db.models.administration.SafeguardingCase`

| Column Name | PostgreSQL Type | Nullable | Default | Constraints & Foreign Keys | Purpose / Security Classification |
|-------------|-----------------|----------|---------|----------------------------|-----------------------------------|
| `id` | `UUID` | No | `uuid.uuid4` | Primary Key (`pk_safeguarding_cases`) | Unique case identifier |
| `case_reference` | `VARCHAR(32)` | No | — | Unique (`uq_safeguarding_cases_case_reference`) | Publicly citeable tracking reference (e.g. `SG-20261110-XXXX`) |
| `affected_user_id` | `UUID` | No | — | FK -> `users.id` (`ix_sg_cases_affected_user`) | The vulnerable client/learner subject of the incident |
| `reporter_user_id` | `UUID` | Yes | — | FK -> `users.id` | User filing the report (NULL for anonymous/system) |
| `risk_level` | `VARCHAR(32)` | No | — | Check: `IN ('immediate_harm', 'high_risk', 'moderate_risk', 'low_risk')` | Clinical risk severity rating |
| `incident_category` | `VARCHAR(64)` | No | — | — | Category (e.g. `self_harm_risk`, `child_abuse`, `violence`) |
| `summary` | `TEXT` | No | — | — | Highly confidential incident factual summary |
| `status` | `VARCHAR(32)` | No | `'opened'` | Check: `IN ('opened', 'under_investigation', 'escalated', 'resolved', 'closed')` | Workflow state machine state |
| `resolution_notes` | `TEXT` | Yes | — | — | Formal closing rationale and safety plan outcome |
| `opened_at` | `TIMESTAMPTZ` | No | `now()` | — | Exact UTC timestamp incident was initiated |
| `closed_at` | `TIMESTAMPTZ` | Yes | — | — | Exact UTC timestamp case was resolved/closed |
| `created_at` | `TIMESTAMPTZ` | No | `now()` | — | Record creation audit timestamp |
| `updated_at` | `TIMESTAMPTZ` | No | `now()` | — | Record modification timestamp |

*Row-Level Security*: `FORCE ROW LEVEL SECURITY`. Restricted to `safeguarding_lead` or assigned `safeguarding_officer`.

---

#### Table 2: `safeguarding_assignments` (Domain 6 — Administration)
*Physical Table Name*: `safeguarding_assignments`  
*Alembic Definition*: `031e6e8c762e_initial_schema.py:872-885`  
*Model Reference*: `psychhub_db.models.administration.SafeguardingAssignment`

| Column Name | PostgreSQL Type | Nullable | Default | Constraints & Foreign Keys | Purpose / Security Classification |
|-------------|-----------------|----------|---------|----------------------------|-----------------------------------|
| `id` | `UUID` | No | `uuid.uuid4` | Primary Key (`pk_safeguarding_assignments`) | Assignment record ID |
| `case_id` | `UUID` | No | — | FK -> `safeguarding_cases.id` ON DELETE CASCADE | Associated safeguarding case |
| `officer_user_id` | `UUID` | No | — | FK -> `users.id` | Designated certified safeguarding officer |
| `assigned_by_user_id`| `UUID` | No | — | FK -> `users.id` | Safeguarding lead who delegated the case |
| `role_in_case` | `VARCHAR(32)` | No | `'lead_officer'` | — | Role: `lead_officer`, `supporting_officer`, `supervisor` |
| `is_active` | `BOOLEAN` | No | `True` | — | Active status flag governing RLS access eligibility |
| `assigned_at` | `TIMESTAMPTZ` | No | `now()` | — | Timestamp assignment took effect |

*Constraints*: Unique constraint `uq_sg_assign_case_officer` on `(case_id, officer_user_id)`.

---

#### Table 3: `safeguarding_evidence` (Domain 6 — Administration)
*Physical Table Name*: `safeguarding_evidence`  
*Alembic Definition*: `031e6e8c762e_initial_schema.py:897-910`  
*Model Reference*: `psychhub_db.models.administration.SafeguardingEvidence`

| Column Name | PostgreSQL Type | Nullable | Default | Constraints & Foreign Keys | Purpose / Security Classification |
|-------------|-----------------|----------|---------|----------------------------|-----------------------------------|
| `id` | `UUID` | No | `uuid.uuid4` | Primary Key (`pk_safeguarding_evidence`) | Evidence item ID |
| `case_id` | `UUID` | No | — | FK -> `safeguarding_cases.id` ON DELETE CASCADE | Parent case reference |
| `storage_ref` | `VARCHAR(512)` | No | — | — | Private Cloudflare R2 object URI (no binaries in DB) |
| `description` | `TEXT` | No | — | — | Factual description of the evidentiary asset |
| `mime_type` | `VARCHAR(100)` | No | — | — | Media MIME type (e.g. `application/pdf`, `audio/mp4`) |
| `file_size_bytes` | `INTEGER` | No | — | — | Document byte length for integrity verification |
| `sha256_checksum` | `VARCHAR(64)` | Yes | — | — | Cryptographic hash for chain-of-custody tamper evidence |
| `uploaded_by_user_id`| `UUID` | No | — | FK -> `users.id` | Officer or reporting practitioner who attached asset |
| `uploaded_at` | `TIMESTAMPTZ` | No | `now()` | — | UTC timestamp of artifact attachment |

*Row-Level Security*: `FORCE ROW LEVEL SECURITY`. Restricted to assigned safeguarding staff.

---

#### Table 4: `safeguarding_events` (Domain 6 — Administration)
*Physical Table Name*: `safeguarding_events`  
*Alembic Definition*: `031e6e8c762e_initial_schema.py:886-896`  
*Model Reference*: `psychhub_db.models.administration.SafeguardingEvent`

| Column Name | PostgreSQL Type | Nullable | Default | Constraints & Foreign Keys | Purpose / Security Classification |
|-------------|-----------------|----------|---------|----------------------------|-----------------------------------|
| `id` | `UUID` | No | `uuid.uuid4` | Primary Key (`pk_safeguarding_events`) | Event log entry ID |
| `case_id` | `UUID` | No | — | FK -> `safeguarding_cases.id` ON DELETE CASCADE | Target safeguarding case |
| `event_type` | `VARCHAR(64)` | No | — | — | Event classification verb |
| `actor_user_id` | `UUID` | No | — | FK -> `users.id` | Acting safeguarding officer or automated trigger |
| `details` | `TEXT` | No | — | — | Contemporaneous clinical notes / intervention action |
| `occurred_at` | `TIMESTAMPTZ` | No | `now()` | — | Exact UTC timestamp event occurred |

*Security Rule*: Append-only immutable table. No `UPDATE` or `DELETE` grants permitted.

---

#### Table 5: `support_tickets` (Domain 6 — Administration)
*Physical Table Name*: `support_tickets`  
*Alembic Definition*: `031e6e8c762e_initial_schema.py:605-625`  
*Model Reference*: `psychhub_db.models.administration.SupportTicket`

| Column Name | PostgreSQL Type | Nullable | Default | Constraints & Foreign Keys | Purpose / Security Classification |
|-------------|-----------------|----------|---------|----------------------------|-----------------------------------|
| `id` | `UUID` | No | `uuid.uuid4` | Primary Key (`pk_support_tickets`) | Support ticket ID |
| `ticket_reference` | `VARCHAR(32)` | No | — | Unique (`uq_support_tickets_ticket_reference`) | Human-readable tracking number (`TICK-XXXXXX`) |
| `reporter_user_id` | `UUID` | No | — | FK -> `users.id` | User raising the ticket (Client, Pro, Learner) |
| `category` | `VARCHAR(64)` | No | — | — | Ticket category (`technical`, `billing`, `account`, `booking`) |
| `priority` | `VARCHAR(16)` | No | `'medium'` | Check: `IN ('low', 'medium', 'high', 'urgent')` | Operational priority driving SLA timers |
| `subject` | `VARCHAR(256)` | No | — | — | Concise ticket summary line |
| `description` | `TEXT` | No | — | — | Full textual details submitted by reporter |
| `status` | `VARCHAR(32)` | No | `'open'` | Check: `IN ('open', 'in_progress', 'awaiting_user', 'resolved', 'closed')` | Ticket lifecycle status |
| `resolution_notes` | `TEXT` | Yes | — | — | Support agent closing summary notes |
| `created_at` | `TIMESTAMPTZ` | No | `now()` | — | Ticket creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | No | `now()` | — | Last modification timestamp |
| `resolved_at` | `TIMESTAMPTZ` | Yes | — | — | Timestamp ticket was marked resolved |

*Indexes*: `ix_tickets_reporter_status` on `(reporter_user_id, status)`, `ix_tickets_status_priority` on `(status, priority)`.

---

#### Table 6: `ticket_messages` (Domain 6 — Administration)
*Physical Table Name*: `ticket_messages`  
*Alembic Definition*: `031e6e8c762e_initial_schema.py:923-933`  
*Model Reference*: `psychhub_db.models.administration.TicketMessage`

| Column Name | PostgreSQL Type | Nullable | Default | Constraints & Foreign Keys | Purpose / Security Classification |
|-------------|-----------------|----------|---------|----------------------------|-----------------------------------|
| `id` | `UUID` | No | `uuid.uuid4` | Primary Key (`pk_ticket_messages`) | Message entry ID |
| `ticket_id` | `UUID` | No | — | FK -> `support_tickets.id` ON DELETE CASCADE | Associated support ticket |
| `sender_user_id` | `UUID` | No | — | FK -> `users.id` | Message author (Client or Support Staff) |
| `message_body` | `TEXT` | No | — | — | Body content of the response or note |
| `is_internal_note` | `BOOLEAN` | No | `False` | — | If True, visible ONLY to staff, hidden from client |
| `created_at` | `TIMESTAMPTZ` | No | `now()` | — | Message dispatch timestamp |

---

#### Table 7: `ticket_assignments` (Domain 6 — Administration)
*Physical Table Name*: `ticket_assignments`  
*Alembic Definition*: `031e6e8c762e_initial_schema.py:911-922`  
*Model Reference*: `psychhub_db.models.administration.TicketAssignment`

| Column Name | PostgreSQL Type | Nullable | Default | Constraints & Foreign Keys | Purpose / Security Classification |
|-------------|-----------------|----------|---------|----------------------------|-----------------------------------|
| `id` | `UUID` | No | `uuid.uuid4` | Primary Key (`pk_ticket_assignments`) | Assignment record ID |
| `ticket_id` | `UUID` | No | — | FK -> `support_tickets.id` ON DELETE CASCADE | Target ticket |
| `agent_user_id` | `UUID` | No | — | FK -> `users.id` | Assigned support staff member |
| `assigned_by_user_id`| `UUID` | No | — | FK -> `users.id` | Support supervisor or system auto-routing |
| `is_active` | `BOOLEAN` | No | `True` | — | Current active assignment flag |
| `assigned_at` | `TIMESTAMPTZ` | No | `now()` | — | Time assignment was established |

---

#### Table 8: `complaints` (Domain 6 — Administration)
*Physical Table Name*: `complaints`  
*Alembic Definition*: `031e6e8c762e_initial_schema.py:273-292`  
*Model Reference*: `psychhub_db.models.administration.Complaint`

| Column Name | PostgreSQL Type | Nullable | Default | Constraints & Foreign Keys | Purpose / Security Classification |
|-------------|-----------------|----------|---------|----------------------------|-----------------------------------|
| `id` | `UUID` | No | `uuid.uuid4` | Primary Key (`pk_complaints`) | Complaint ID |
| `complaint_reference`| `VARCHAR(32)` | No | — | Unique (`uq_complaints_complaint_reference`) | Formal reference tracking string (`CMP-XXXXXX`) |
| `complainant_user_id`| `UUID` | No | — | FK -> `users.id` | User lodging formal grievance |
| `respondent_user_id` | `UUID` | No | — | FK -> `users.id` (`ix_complaints_respondent`) | User/Professional accused of misconduct |
| `complaint_category` | `VARCHAR(64)` | No | — | — | Category (e.g. `ethics_violation`, `financial_dispute`) |
| `description` | `TEXT` | No | — | — | Formal complaint narrative |
| `status` | `VARCHAR(32)` | No | `'submitted'` | Check: `IN ('submitted', 'under_review', 'escalated', 'resolved', 'dismissed')` | Grievance workflow state |
| `resolution_notes` | `TEXT` | Yes | — | — | Formal findings and determination |
| `created_at` | `TIMESTAMPTZ` | No | `now()` | — | Lodging timestamp |
| `updated_at` | `TIMESTAMPTZ` | No | `now()` | — | Update timestamp |
| `resolved_at` | `TIMESTAMPTZ` | Yes | — | — | Formal resolution timestamp |

---

#### Table 9: `complaint_reviews` (Domain 6 — Administration)
*Physical Table Name*: `complaint_reviews`  
*Alembic Definition*: `031e6e8c762e_initial_schema.py:679-689`  
*Model Reference*: `psychhub_db.models.administration.ComplaintReview`

| Column Name | PostgreSQL Type | Nullable | Default | Constraints & Foreign Keys | Purpose / Security Classification |
|-------------|-----------------|----------|---------|----------------------------|-----------------------------------|
| `id` | `UUID` | No | `uuid.uuid4` | Primary Key (`pk_complaint_reviews`) | Review step ID |
| `complaint_id` | `UUID` | No | — | FK -> `complaints.id` ON DELETE CASCADE | Associated complaint |
| `reviewer_user_id` | `UUID` | No | — | FK -> `users.id` | Complaints officer conducting review |
| `action_taken` | `VARCHAR(64)` | No | — | — | Action verb (`warning_issued`, `refund_ordered`, `cleared`) |
| `notes` | `TEXT` | No | — | — | Investigative findings, respondent defense notes |
| `reviewed_at` | `TIMESTAMPTZ` | No | `now()` | — | Review submission timestamp |

---

#### Table 10: `moderation_cases` (Domain 6 — Administration)
*Physical Table Name*: `moderation_cases`  
*Alembic Definition*: `031e6e8c762e_initial_schema.py:393-410`  
*Model Reference*: `psychhub_db.models.administration.ModerationCase`

| Column Name | PostgreSQL Type | Nullable | Default | Constraints & Foreign Keys | Purpose / Security Classification |
|-------------|-----------------|----------|---------|----------------------------|-----------------------------------|
| `id` | `UUID` | No | `uuid.uuid4` | Primary Key (`pk_moderation_cases`) | Case ID |
| `case_reference` | `VARCHAR(32)` | No | — | Unique (`uq_moderation_cases_case_reference`) | Moderation tracking code (`MOD-XXXXXX`) |
| `content_type` | `VARCHAR(32)` | No | — | Check: `IN ('programme', 'lesson', 'resource', 'profile')` | Target domain entity type |
| `content_id` | `UUID` | No | — | — | Foreign UUID of the flagged entity |
| `reason` | `TEXT` | No | — | — | Factual grounds for flag/moderation |
| `reported_by_user_id`| `UUID` | Yes | — | FK -> `users.id` | User reporting content (NULL for AI/system) |
| `status` | `VARCHAR(32)` | No | `'pending_review'`| Check: `IN ('pending_review', 'under_review', 'approved', 'rejected', 'removed')` | Moderation case lifecycle state |
| `created_at` | `TIMESTAMPTZ` | No | `now()` | — | Case opening timestamp |
| `updated_at` | `TIMESTAMPTZ` | No | `now()` | — | Last update timestamp |

*Indexes*: `ix_mod_cases_content` on `(content_type, content_id)`, `ix_mod_cases_status` on `(status)`.

---

#### Table 11: `moderation_actions` (Domain 6 — Administration)
*Physical Table Name*: `moderation_actions`  
*Alembic Definition*: `031e6e8c762e_initial_schema.py:725-736`  
*Model Reference*: `psychhub_db.models.administration.ModerationAction`

| Column Name | PostgreSQL Type | Nullable | Default | Constraints & Foreign Keys | Purpose / Security Classification |
|-------------|-----------------|----------|---------|----------------------------|-----------------------------------|
| `id` | `UUID` | No | `uuid.uuid4` | Primary Key (`pk_moderation_actions`) | Action entry ID |
| `case_id` | `UUID` | No | — | FK -> `moderation_cases.id` ON DELETE CASCADE | Associated moderation case |
| `moderator_user_id` | `UUID` | No | — | FK -> `users.id` | Acting content moderator |
| `action_type` | `VARCHAR(32)` | No | — | Check: `IN ('approve', 'reject', 'unpublish', 'warn', 'escalate')` | Moderation decision verb |
| `reason` | `TEXT` | No | — | — | Justification for decision |
| `performed_at` | `TIMESTAMPTZ` | No | `now()` | — | UTC execution timestamp |

---

#### Table 12: `platform_settings` (Domain 6 — Administration)
*Physical Table Name*: `platform_settings`  
*Alembic Definition*: `031e6e8c762e_initial_schema.py:461-475`  
*Model Reference*: `psychhub_db.models.administration.PlatformSetting`

| Column Name | PostgreSQL Type | Nullable | Default | Constraints & Foreign Keys | Purpose / Security Classification |
|-------------|-----------------|----------|---------|----------------------------|-----------------------------------|
| `id` | `UUID` | No | `uuid.uuid4` | Primary Key (`pk_platform_settings`) | Setting ID |
| `setting_key` | `VARCHAR(128)` | No | — | Unique (`uq_platform_settings_setting_key`) | Unique setting identifier (e.g. `support.sla.urgent_hours`) |
| `setting_value` | `TEXT` | No | — | — | Serialized setting value |
| `setting_type` | `VARCHAR(16)` | No | `'string'` | Check: `IN ('string', 'integer', 'boolean', 'json')` | Type casting validator |
| `description` | `TEXT` | Yes | — | — | Documentation of configuration impact |
| `is_sensitive` | `BOOLEAN` | No | `False` | — | If True, masked in APIs and omitted from logs |
| `updated_by_user_id`| `UUID` | Yes | — | FK -> `users.id` | Last administrator who updated setting |
| `created_at` | `TIMESTAMPTZ` | No | `now()` | — | Record creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | No | `now()` | — | Record update timestamp |

---

#### Table 13: `announcements` (Domain 6 — Administration)
*Physical Table Name*: `announcements`  
*Alembic Definition*: `031e6e8c762e_initial_schema.py:221-236`  
*Model Reference*: `psychhub_db.models.administration.Announcement`

| Column Name | PostgreSQL Type | Nullable | Default | Constraints & Foreign Keys | Purpose / Security Classification |
|-------------|-----------------|----------|---------|----------------------------|-----------------------------------|
| `id` | `UUID` | No | `uuid.uuid4` | Primary Key (`pk_announcements`) | Announcement ID |
| `title` | `VARCHAR(256)` | No | — | — | Banner header title |
| `body` | `TEXT` | No | — | — | Formatted announcement text |
| `announcement_type` | `VARCHAR(32)` | No | `'info'` | Check: `IN ('info', 'warning', 'maintenance', 'feature')` | Display visual styling variant |
| `target_audience` | `VARCHAR(32)` | No | `'all'` | Check: `IN ('all', 'professionals', 'clients', 'staff')` | Target user cohort |
| `is_active` | `BOOLEAN` | No | `True` | — | Manual broadcast killswitch |
| `starts_at` | `TIMESTAMPTZ` | No | — | — | Scheduled activation time |
| `ends_at` | `TIMESTAMPTZ` | Yes | — | — | Scheduled expiration time (NULL for indefinite) |
| `created_by_user_id`| `UUID` | No | — | FK -> `users.id` | Administrator author |
| `created_at` | `TIMESTAMPTZ` | No | `now()` | — | Record creation timestamp |

---

#### Table 14: `administrative_actions` (Domain 6 — Administration)
*Physical Table Name*: `administrative_actions`  
*Alembic Definition*: `031e6e8c762e_initial_schema.py:207-220`  
*Model Reference*: `psychhub_db.models.administration.AdministrativeAction`

| Column Name | PostgreSQL Type | Nullable | Default | Constraints & Foreign Keys | Purpose / Security Classification |
|-------------|-----------------|----------|---------|----------------------------|-----------------------------------|
| `id` | `UUID` | No | `uuid.uuid4` | Primary Key (`pk_administrative_actions`) | Operational action log ID |
| `admin_user_id` | `UUID` | No | — | FK -> `users.id` (`ix_admin_actions_admin`) | Acting platform administrator or staff |
| `action_type` | `VARCHAR(64)` | No | — | — | Action verb (e.g. `suspend_user`, `takedown_course`) |
| `target_type` | `VARCHAR(64)` | No | — | (`ix_admin_actions_target` col 1) | Target entity category (`user`, `programme`, `setting`) |
| `target_id` | `VARCHAR(128)` | No | — | (`ix_admin_actions_target` col 2) | Target entity primary key |
| `description` | `TEXT` | No | — | — | Detailed narrative explanation of action |
| `metadata_json` | `TEXT` | Yes | — | — | Structured contextual payload (prior state, diff) |
| `performed_at` | `TIMESTAMPTZ` | No | `now()` | — | Exact UTC execution timestamp |

---

#### Table 15: Cross-Domain Integration Models (Domains 1, 2, 3, 7)
The following tables are authoritative Phase 5 models directly governing BE-WS12 workflows:

1. **`users` (`Domain 1 — Identity`)**: `id`, `email`, `account_status` (`'pending_verification', 'active', 'suspended', 'deactivated'`), `failed_login_attempts`, `locked_until`, `email_verified`, `phone_verified`.
2. **`account_status_history` (`Domain 1 — Identity`)**: `id`, `user_id`, `old_status`, `new_status`, `reason`, `changed_by_user_id`, `changed_at`.
3. **`roles` & `user_roles` (`Domain 1 — Identity`)**: `id`, `name`, `description`, `is_system_role`. Link table `user_roles` (`user_id`, `role_id`, `assigned_at`, `assigned_by_user_id`).
4. **`professional_categories` (`Domain 2 — Professionals`)**: `id`, `code`, `name`, `requires_licensing`, `regulatory_body`, `is_active`.
5. **`professional_profiles` (`Domain 2 — Professionals`)**: `id`, `user_id`, `professional_title`, `is_published`, `default_hourly_rate`, `currency`.
6. **`professional_applications` (`Domain 2 — Professionals`)**: `id`, `user_id`, `category_id`, `status` (`'draft', 'submitted', 'under_review', 'approved', 'rejected'`), `personal_statement`, `years_of_experience`, `submitted_at`.
7. **`application_reviews` (`Domain 2 — Professionals`)**: `id`, `application_id`, `reviewer_user_id`, `review_status`, `notes`, `decision_reason`, `reviewed_at`.
8. **`professional_credentials` (`Domain 2 — Professionals`)**: `id`, `professional_profile_id`, `credential_type`, `issuing_authority`, `credential_number`, `issue_date`, `expiry_date`, `verification_status` (`'unverified', 'pending', 'verified', 'rejected', 'expired'`).
9. **`credential_documents` (`Domain 2 — Professionals`)**: `id`, `credential_id`, `storage_ref`, `file_name`, `file_size_bytes`, `mime_type`, `sha256_checksum`. Protected by RLS (`p_credential_documents_access`).
10. **`credential_verifications` (`Domain 2 — Professionals`)**: `id`, `credential_id`, `verified_by_user_id`, `verification_method`, `verification_status`, `notes`, `recheck_required_at`.
11. **`professional_authorizations` (`Domain 2 — Professionals`)**: `id`, `professional_profile_id`, `authorization_status` (`'pending', 'authorized', 'suspended', 'expired', 'revoked'`), `authorized_by_user_id`, `authorized_at`, `expires_at`, `restrictions`.
12. **`programmes` (`Domain 3 — Marketplace`)**: `id`, `creator_profile_id`, `slug`, `title`, `publication_status` (`'draft', 'published', 'archived', 'suspended'`), `price`, `published_at`.
13. **`publication_history` (`Domain 3 — Marketplace`)**: `id`, `programme_id`, `old_status`, `new_status`, `reason`, `changed_by_user_id`, `changed_at`.
14. **`data_retention_holds` (`Domain 7 — Audit & Privacy`)**: `id`, `hold_reference`, `hold_type` (`'legal_hold', 'safeguarding_hold', 'regulatory_hold'`), `target_entity_type`, `target_entity_id`, `reason`, `placed_by_user_id`, `is_active`.
15. **`data_subject_requests` (`Domain 7 — Audit & Privacy`)**: `id`, `request_reference`, `user_id`, `request_type` (`'access', 'erasure', 'rectification', 'restriction', 'portability'`), `status` (`'received', 'verifying_identity', 'in_progress', 'completed', 'rejected'`).

---

## Component 2: Logic Chain

### 2.1 Architectural Inferences & Deductions

1. **Elimination of Superadmin & Granular Least Privilege**:
   - *Observation*: The Phase 5 seed baseline (`run_seeds.py:11`) defined `super_admin` as "Platform super administrator with unrestricted operational access". In `apply_rls.py`, the RLS policies contained `current_setting('app.current_role', true) = 'super_admin'`.
   - *Requirement Inference*: The Phase 6 Master Plan and Group F requirements explicitly demand: "Administrative authorization model defines granular, auditable role/permission boundaries without any single unrestricted 'superadmin' privilege" and "Mandatory Boundary: Do not create broad unrestricted administrator access."
   - *Deduction*: In Phase 6, the monolithic `super_admin` bypass must be eliminated from all operational and security boundaries. Platform administration is decomposed into 8 distinct roles. In particular, general platform administrators (`platform_admin`) must have NO access to safeguarding data, clinical intake records, or financial ledger modifications.

2. **Strict Safeguarding Isolation & Zero Trust RLS**:
   - *Observation*: `test_rls_isolation.py` explicitly tests that when `app.current_role` is `'platform_admin'` or `'support_agent'`, queries against `safeguarding_cases` return 0 rows. Only `safeguarding_lead` or an assigned `safeguarding_officer` gets access.
   - *Requirement Inference*: "Restricted safeguarding workflows: safeguarding information requires restricted access and special handling. Ordinary support staff must NEVER access safeguarding data."
   - *Deduction*: Safeguarding cases are governed by an isolated, transaction-local RLS boundary. Support tickets and complaints can be escalated *into* safeguarding via a blind handoff event, but once a safeguarding case is created, ordinary support staff cannot view its progress, notes, or evidence.

3. **Decoupled Professional Authorization vs. User Account Status**:
   - *Observation*: In `test_workflow_02_professional_verification.py:215`, when a practitioner's credentials expire, `authorization_status` is transitioned to `'expired'`, and `is_published` becomes `False`. The test explicitly asserts: `assert user.account_status == 'active', "User account must remain active for learning and client activities!"`.
   - *Deduction*: Professional suspension or licensing expiration must never terminate the underlying user account. The user account represents a human identity that may simultaneously be a learner in educational courses or a client receiving therapy. Authorization to practice as a professional is managed independently via `professional_authorizations` and `professional_profiles.is_published`.

4. **Curricular Preservation on Moderation Takedown**:
   - *Observation*: In `test_workflow_03_programme_hierarchy.py:237`, moderation suspension of a course sets `programmes.publication_status = 'suspended'`. The test asserts: `assert len(reloaded_prog.modules) == 1, "Curriculum modules must remain preserved during moderation suspension!"`.
   - *Deduction*: Moderation actions are non-destructive. Offending content is unpublished from the public marketplace, but all underlying curriculum entities (`modules`, `lessons`, `resources`) remain intact in the database to allow professional remediation, legal inspection, or re-review.

5. **Statutory Retention Holds Overriding Erasure Requests**:
   - *Observation*: In `test_workflow_12_13_safeguarding_dsr_holds.py:113-123`, an active safeguarding case triggers an active `DataRetentionHold` (`safeguarding_hold`). When the user files a GDPR / Kenya DPA erasure request, the system detects the hold and rejects the DSR with status `'rejected'`.
   - *Deduction*: Under Kenya Data Protection Act 2019 Section 40 and GDPR Article 17(3)(b)/(e), the right to erasure is subordinate to legal obligations and public interest safeguarding. Automated or manual DSR erasure workflows must query `data_retention_holds` as an immutable pre-condition check.

---

### 2.2 Formal State Machine Specifications

#### State Machine 1: Professional Vetting & Practice Authorization
*Entity*: `ProfessionalApplication` & `ProfessionalAuthorization`

```
  [ Draft ] 
      │  submit_application (Guard: Category valid, profile completed, documents attached)
      ▼
  [ Submitted ]
      │  commence_review (Trigger: Compliance officer claims application)
      ▼
  [ Under Review ] ────► [ Resubmission Requested ] (Missing docs, illegible license)
      │      │                         │
      │      │                         │ resubmit_documents
      │      │                         ▼
      │      └─────────────────► [ Under Review ]
      │
      ├───────────────────────► [ Rejected ] (Ineligible, fraudulent, board sanction)
      │
      ▼ approve_application (Guard: All credentials verified via registry lookup)
  [ Approved ]
      │  issue_authorization (Side-effect: Create ProfessionalAuthorization, publish profile)
      ▼
  [ Authorized ] ◄─────────────────────────────────────────────┐
      │                                                        │ reinstate_authorization
      ├──────────────────► [ Suspended ] (Misconduct complaint)─┘
      │
      ├──────────────────► [ Expired ] (License date passed `expires_at`)
      │
      ▼ revoke_authorization
  [ Revoked ] (Permanent regulatory strike-off)
```

- **States**:
  - `Draft`: Applicant assembling personal statement, years of experience, and credentials.
  - `Submitted`: Formally lodged for compliance review; locked against applicant edits.
  - `Under Review`: Assigned to a credential verifier; registry checks in progress.
  - `Resubmission Requested`: Deficient application returned to applicant for corrections.
  - `Rejected`: Application denied; formal decision reason recorded.
  - `Approved`: Vetting successfully completed.
  - `Authorized`: Valid `ProfessionalAuthorization` active; profile published in directory.
  - `Suspended`: Temporary practice freeze; profile unpublished; user account remains active.
  - `Expired`: Statutory license expired; practitioner must submit renewed license.
  - `Revoked`: Permanent revocation due to severe ethical breach or license cancellation.
- **Guards**:
  - `submit_application`: Practitioner profile must exist; if `category.requires_licensing == True`, at least one `credential_documents` record must be attached.
  - `approve_application`: Reviewer cannot be the applicant; all attached credentials must have `CredentialVerification.verification_status == 'verified'`.
  - `issue_authorization`: `expires_at` must not exceed the earliest attached credential expiration date.

---

#### State Machine 2: Programme Content Moderation
*Entity*: `ModerationCase` & `Programme`

```
  [ Flagged / Pending Review ]
      │  assign_moderator / claim_case
      ▼
  [ Under Review ]
      │
      ├────────────────► [ Approved / Dismissed ] 
      │                     (Action: 'approve' -> Flag dismissed, content remains published)
      │
      ├────────────────► [ Warning Issued ]
      │                     (Action: 'warn' -> Content remains published, author notified)
      │
      ├────────────────► [ Rejected ]
      │                     (Pre-publication review denied; content returned to draft)
      │
      └────────────────► [ Removed / Suspended ]
                            (Action: 'unpublish' -> programme.publication_status = 'suspended')
```

- **States**:
  - `Pending Review`: Incident flagged by user report or automated screening; queued in moderation dashboard.
  - `Under Review`: Claimed by a content moderator.
  - `Approved`: Flag evaluated and deemed unfounded; content cleared.
  - `Rejected`: Pre-publication curriculum submission rejected with feedback.
  - `Removed`: Live content suspended from public directory; recorded in `publication_history`.
- **Guards**:
  - `unpublish`: Moderator must provide a detailed statutory or policy justification in `moderation_actions.reason`.
  - Side-effects: Curriculum hierarchy (`modules`, `lessons`, `resources`) is preserved; existing enrolled learners retain access to existing progress unless content constitutes an active clinical hazard.

---

#### State Machine 3: Customer Support Ticket & SLA Tracking
*Entity*: `SupportTicket`

```
  [ Open ] ◄─────────────────────────────────────────────┐
      │                                                  │ customer_reopened
      │  assign_agent / first_response                   │
      ▼                                                  │
  [ In Progress ] ────────────────► [ Awaiting User ] ───┘
      │                                    │
      │  resolve_ticket                    │ no_response_72h
      ▼                                    ▼
  [ Resolved ] ──────────────────────────────────────────► [ Closed ]
```

- **States**:
  - `Open`: Newly raised ticket awaiting triage and agent assignment.
  - `In Progress`: Agent assigned; investigation or troubleshooting underway.
  - `Awaiting User`: Staff responded; waiting on client clarification or diagnostic info.
  - `Resolved`: Staff applied fix or answer; resolution notes logged.
  - `Closed`: Ticket finalized; no further messages allowed.
- **SLA Invariants**:
  - `urgent`: First response within 1 hour; resolution within 4 hours.
  - `high`: First response within 4 hours; resolution within 24 hours.
  - `medium`: First response within 12 hours; resolution within 48 hours.
  - `low`: First response within 24 hours; resolution within 96 hours.
- **Guards**:
  - `resolve_ticket`: Requires non-empty `resolution_notes`.
  - Escalation rule: If ticket reveals client abuse or harm, agent must invoke `escalate_to_safeguarding` (blind transfer).

---

#### State Machine 4: Formal Complaints & Disciplinary Investigation
*Entity*: `Complaint`

```
  [ Submitted ]
      │  triage_and_assign
      ▼
  [ Under Review ]
      │
      ├────────────────► [ Dismissed ] (Deemed unfounded, vexatious, or outside jurisdiction)
      │
      ├────────────────► [ Escalated ] (Referred to Ethics Panel or Regulatory Board KPA/KMPDC)
      │
      └────────────────► [ Resolved ]
                            │
                            ├─ Warning issued to practitioner
                            ├─ Financial refund ordered (coordinated with Group E)
                            ├─ Mandatory clinical supervision order
                            └─ Practice suspension (coordinated with Professional State Machine)
```

- **States**:
  - `Submitted`: Formal grievance lodged; complainant and respondent identified.
  - `Under Review`: Assigned to a complaints officer; gathering written statements and session logs.
  - `Escalated`: High severity misconduct escalated to platform executive panel or statutory board.
  - `Resolved`: Determination rendered; sanction or settlement recorded.
  - `Dismissed`: Grievance dismissed as unsubstantiated.

---

#### State Machine 5: Restricted Safeguarding Incident Lifecycle
*Entity*: `SafeguardingCase`

```
  [ Opened ] (Side-effect: Auto-create DataRetentionHold on affected user)
      │
      │  assign_lead_officer (Designated Safeguarding Lead accepts case)
      ▼
  [ Under Investigation ]
      │
      │  reassess_risk / external_referral (Police, Child Protection, Crisis Response Team)
      ├────────────────► [ Escalated ]
      │                        │
      │                        │ crisis_stabilized
      │                        ▼
      └────────────────► [ Resolved ] (Safety plan implemented, clinical stabilization)
                               │
                               │ verify_hold_release_conditions
                               ▼
                         [ Closed ] (Hold released, case archived, audit trail preserved)
```

- **States**:
  - `Opened`: Case created with initial risk rating (`immediate_harm`, `high_risk`, etc.).
  - `Under Investigation`: Certified safeguarding officer assessing facts and risk context.
  - `Escalated`: Active engagement with statutory emergency services (Kenyan National Police Service, Child Protection Services, local crisis intervention teams).
  - `Resolved`: Imminent danger mitigated; documented safety plan confirmed with user.
  - `Closed`: Investigation concluded; formal closing notes documented; legal hold reviewed for release.
- **Mandatory Invariants**:
  - Automatic `DataRetentionHold` placed immediately upon creation for `immediate_harm` or `high_risk`.
  - All transitions and notes must emit an immutable `SafeguardingEvent` and write to `audit_events`.
  - RLS strictly active across all states.

---

### 2.3 Safeguarding Access Control & RLS Boundary Architecture

```
                  ┌────────────────────────────────────────────────────────┐
                  │                 FastAPI Application Factory             │
                  └───────────────────────────┬────────────────────────────┘
                                              │ Request Authentication
                                              ▼
                             ┌─────────────────────────────────┐
                             │    Security Context Resolver    │
                             │  (Extracts user_id, roles)      │
                             └────────────────┬────────────────┘
                                              │
              ┌───────────────────────────────┴───────────────────────────────┐
              │                                                               │
              ▼ [Role != safeguarding_lead / safeguarding_officer]             ▼ [Role == safeguarding_lead / safeguarding_officer]
┌───────────────────────────────────────────┐                   ┌───────────────────────────────────────────┐
│     Standard Operational Transaction      │                   │     Safeguarding-Scoped Transaction       │
│                                           │                   │                                           │
│  set_config('app.current_user_id', uid)   │                   │  set_config('app.current_user_id', uid)   │
│  set_config('app.current_role', 'admin')  │                   │  set_config('app.current_role', 'sg_lead')│
│  set_config(..., is_local=true)           │                   │  set_config(..., is_local=true)           │
└─────────────────────┬─────────────────────┘                   └─────────────────────┬─────────────────────┘
                      │                                                               │
                      ▼                                                               ▼
        ┌───────────────────────────┐                                   ┌───────────────────────────┐
        │   PostgreSQL RLS Engine   │                                   │   PostgreSQL RLS Engine   │
        │   Policy Evaluation:      │                                   │   Policy Evaluation:      │
        │   p_safeguarding_cases    │                                   │   p_safeguarding_cases    │
        └─────────────┬─────────────┘                                   └─────────────┬─────────────┘
                      │                                                               │
                      ▼                                                               ▼
        ┌───────────────────────────┐                                   ┌───────────────────────────┐
        │       DENIED / 0 ROWS     │                                   │      PERMITTED ACCESS     │
        │  (Strict Zero-Trust Block)│                                   │ (Only Assigned Case Rows) │
        └───────────────────────────┘                                   └───────────────────────────┘
```

#### Revised RLS Policy Architecture (Deprecating Superadmin Wildcard)
In Phase 6, the PostgreSQL RLS policy on `safeguarding_cases` and `safeguarding_evidence` must be hardened as follows:

```sql
-- Hardened RLS Policy for safeguarding_cases
DROP POLICY IF EXISTS p_safeguarding_cases_access ON safeguarding_cases;
CREATE POLICY p_safeguarding_cases_access ON safeguarding_cases
    AS RESTRICTIVE
    FOR ALL
    USING (
        -- Designated Safeguarding Lead has global access to all safeguarding cases
        current_setting('app.current_role', true) = 'safeguarding_lead'
        OR (
            -- Designated Safeguarding Officer has access ONLY if actively assigned to the case
            current_setting('app.current_role', true) = 'safeguarding_officer'
            AND EXISTS (
                SELECT 1 FROM safeguarding_assignments sa
                WHERE sa.case_id = safeguarding_cases.id
                  AND sa.officer_user_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
                  AND sa.is_active = TRUE
            )
        )
    );

-- Hardened RLS Policy for safeguarding_evidence
DROP POLICY IF EXISTS p_safeguarding_evidence_access ON safeguarding_evidence;
CREATE POLICY p_safeguarding_evidence_access ON safeguarding_evidence
    AS RESTRICTIVE
    FOR ALL
    USING (
        current_setting('app.current_role', true) = 'safeguarding_lead'
        OR (
            current_setting('app.current_role', true) = 'safeguarding_officer'
            AND EXISTS (
                SELECT 1 FROM safeguarding_assignments sa
                WHERE sa.case_id = safeguarding_evidence.case_id
                  AND sa.officer_user_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
                  AND sa.is_active = TRUE
            )
        )
    );
```

#### Blind Safeguarding Escalation from Support & Complaints
When an ordinary support agent or complaints officer encounters an incident requiring safeguarding intervention:
1. The agent calls `POST /api/v1/support/tickets/{id}/escalate-safeguarding` or `POST /api/v1/admin/complaints/{id}/escalate-safeguarding`.
2. The service executes within an administrative service context to insert the new `safeguarding_cases` row and its initial `safeguarding_events` row.
3. The originating support ticket or complaint is updated with `status = 'resolved'` or `status = 'escalated'`, recording a generic flag: `resolution_notes = "Transferred to specialized clinical operations"`.
4. The API response returns only a confirmation that the transfer was completed. **The newly created `case_reference` or `case_id` is NOT returned to the support agent**, ensuring no metadata leakage.
5. From this point forward, the support agent cannot query or view the safeguarding case.

---

### 2.4 Administrative Least-Privilege Authorization Matrix

| Operational Role | User Status Management | Staff RBAC Assignment | Pro Credential Verification | Pro Authorization / Suspension | Content Moderation & Takedown | Support Tickets & Internal Notes | Complaints Investigation | Safeguarding Cases & Evidence | Platform Settings Update | View Sensitive Access Logs |
|---|---|---|---|---|---|---|---|---|---|---|
| `platform_admin` | ✅ Full | ✅ Full | ❌ None | ⚠️ Suspension Only | ⚠️ Escalations Only | 👁️ Read Only | 👁️ Read Only | ❌ **DENIED** | ✅ Full | 👁️ Read Only |
| `compliance_officer` | 👁️ Read Only | ❌ None | 👁️ Read Only | 👁️ Read Only | ❌ None | ❌ None | ✅ Full | ❌ **DENIED** | 👁️ Read Only | ✅ Full |
| `credential_verifier` | ❌ None | ❌ None | ✅ Full | ✅ Issue / Verify | ❌ None | ❌ None | ❌ None | ❌ **DENIED** | ❌ None | ❌ None |
| `content_moderator` | ❌ None | ❌ None | ❌ None | ❌ None | ✅ Full | ❌ None | ❌ None | ❌ **DENIED** | ❌ None | ❌ None |
| `support_agent` | ❌ None | ❌ None | ❌ None | ❌ None | ❌ None | ✅ Full | ❌ None | ❌ **DENIED** | ❌ None | ❌ None |
| `complaints_officer` | ❌ None | ❌ None | 👁️ Read Only | ⚠️ Recommend Suspension | ❌ None | 👁️ Read Only | ✅ Full | ❌ **DENIED** | ❌ None | ❌ None |
| `safeguarding_lead` | ❌ None | ❌ None | ❌ None | ❌ None | ❌ None | ❌ None | ❌ None | ✅ Full (All Cases) | ❌ None | 👁️ Safeguarding Logs Only |
| `safeguarding_officer`| ❌ None | ❌ None | ❌ None | ❌ None | ❌ None | ❌ None | ❌ None | ⚠️ Assigned Cases Only | ❌ None | ❌ None |
| `finance_manager` | ❌ None | ❌ None | ❌ None | ❌ None | ❌ None | 👁️ Billing Tickets Only | 👁️ Billing Complaints Only | ❌ **DENIED** | ❌ None | ❌ None |

*Rule*: All permissions follow a strict **default-deny** architecture. Having `platform_admin` grants NO clinical or safeguarding data visibility.

---

### 2.5 Proposed API Endpoints, Pydantic Schemas & Operational Contracts

#### 1. Administrative Staff & User Operations
- `GET /api/v1/admin/users`: Search and filter platform user accounts (`email`, `role`, `status`, pagination).
- `GET /api/v1/admin/users/{user_id}`: Detailed user account inspection with profile, roles, and status history.
- `PATCH /api/v1/admin/users/{user_id}/status`: Mutate user account status (suspend, deactivate, reactivate).
- `POST /api/v1/admin/users/{user_id}/unlock`: Clear failed login attempts and unlock account.
- `POST /api/v1/admin/users/{user_id}/roles`: Assign granular operational role to staff member.
- `DELETE /api/v1/admin/users/{user_id}/roles/{role_id}`: Revoke operational role from staff member.
- `GET /api/v1/admin/operational-logs`: Filter and export `administrative_actions`.

#### 2. Professional Review & Credential Verification
- `GET /api/v1/admin/professionals/applications`: List applications filtered by `category`, `status`, `submission_date`.
- `GET /api/v1/admin/professionals/applications/{app_id}`: Complete application packet with attached credentials.
- `POST /api/v1/admin/professionals/applications/{app_id}/reviews`: Record vetting decision (`approved`, `rejected`, `resubmission_requested`).
- `POST /api/v1/admin/professionals/credentials/{cred_id}/verify`: Record formal verification against statutory registry.
- `POST /api/v1/admin/professionals/{profile_id}/authorization`: Issue practice authorization window.
- `POST /api/v1/admin/professionals/{profile_id}/suspend`: Suspend practitioner authorization and unpublish directory listing.
- `POST /api/v1/admin/professionals/{profile_id}/reinstate`: Reinstate suspended practitioner after remediation.

#### 3. Programme & Content Moderation
- `GET /api/v1/admin/moderation/cases`: Queued content moderation cases filtered by `content_type`, `status`.
- `GET /api/v1/admin/moderation/cases/{case_id}`: Complete case inspection with target content snapshot.
- `POST /api/v1/admin/moderation/cases/{case_id}/actions`: Execute moderation decision (`approve`, `reject`, `unpublish`, `warn`, `escalate`).
- `POST /api/v1/admin/moderation/programmes/{programme_id}/takedown`: Direct administrative marketplace takedown.

#### 4. Support Tickets & SLA Management
- `GET /api/v1/support/tickets`: Support ticket queue filtered by `status`, `priority`, `category`, `assigned_agent`.
- `GET /api/v1/support/tickets/{ticket_id}`: Detailed ticket view with conversation thread and SLA tracking.
- `POST /api/v1/support/tickets/{ticket_id}/assign`: Assign ticket to support staff member.
- `POST /api/v1/support/tickets/{ticket_id}/messages`: Post customer response or private internal staff note.
- `PATCH /api/v1/support/tickets/{ticket_id}/status`: Transition ticket status (`in_progress`, `awaiting_user`, `resolved`, `closed`).
- `POST /api/v1/support/tickets/{ticket_id}/escalate-safeguarding`: Blind transfer of support ticket to safeguarding queue.

#### 5. Formal Complaints Lifecycle
- `GET /api/v1/admin/complaints`: Formal complaints directory filtered by `status`, `category`.
- `GET /api/v1/admin/complaints/{complaint_id}`: Comprehensive complaint case dossier with review history.
- `POST /api/v1/admin/complaints/{complaint_id}/reviews`: Record formal investigative review and sanction findings.
- `PATCH /api/v1/admin/complaints/{complaint_id}/status`: Transition complaint status (`under_review`, `escalated`, `resolved`, `dismissed`).

#### 6. Restricted Safeguarding Operations (Strictly Isolated via RLS)
- `POST /api/v1/safeguarding/cases`: Secure ingestion of confidential safeguarding report.
- `GET /api/v1/safeguarding/cases`: Safeguarding queue (returns ONLY cases accessible to caller under RLS).
- `GET /api/v1/safeguarding/cases/{case_id}`: Detailed safeguarding dossier (strictly protected by RLS).
- `POST /api/v1/safeguarding/cases/{case_id}/assign`: Assign certified safeguarding officer to case.
- `POST /api/v1/safeguarding/cases/{case_id}/events`: Append immutable action entry to case timeline.
- `POST /api/v1/safeguarding/cases/{case_id}/evidence`: Register private Cloudflare R2 evidence artifact.
- `PATCH /api/v1/safeguarding/cases/{case_id}/status`: Transition safeguarding case state (`under_investigation`, `escalated`, `resolved`, `closed`).

#### 7. Platform Settings & System Broadcasts
- `GET /api/v1/admin/settings`: View platform configuration settings (sensitive values automatically masked).
- `PUT /api/v1/admin/settings/{key}`: Update typed configuration setting value.
- `GET /api/v1/admin/announcements`: List scheduled and active system announcements.
- `POST /api/v1/admin/announcements`: Create system broadcast with audience targeting and scheduling.
- `DELETE /api/v1/admin/announcements/{id}`: Deactivate or delete announcement.

---

### 2.6 Core Pydantic Schemas (Draft Contract Catalogue)

```python
"""BE-WS12 Pydantic Operational Schemas and Contracts."""

from __future__ import annotations
from datetime import datetime, date
from uuid import UUID
from typing import Optional, List, Literal
from pydantic import BaseModel, Field, EmailStr

# --------------------------------------------------------------------------
# Administrative User & Staff Schemas
# --------------------------------------------------------------------------

class UserAccountStatusUpdateRequest(BaseModel):
    new_status: Literal["active", "suspended", "deactivated"]
    reason: str = Field(..., min_length=10, max_length=1000)

class UserRoleAssignmentRequest(BaseModel):
    role_id: UUID
    reason: Optional[str] = Field(None, max_length=500)

class AdministrativeActionLogResponse(BaseModel):
    id: UUID
    admin_user_id: UUID
    action_type: str
    target_type: str
    target_id: str
    description: str
    metadata_json: Optional[str]
    performed_at: datetime

# --------------------------------------------------------------------------
# Professional Vetting Schemas
# --------------------------------------------------------------------------

class CredentialVerificationRequest(BaseModel):
    verification_method: Literal["registry_lookup", "direct_board_inquiry", "notarized_document"]
    verification_status: Literal["verified", "rejected"]
    notes: str = Field(..., min_length=10)
    recheck_required_at: Optional[date] = None

class ProfessionalAuthorizationRequest(BaseModel):
    expires_at: datetime
    restrictions: Optional[str] = None
    reason: str = Field(..., min_length=10)

class ProfessionalSuspensionRequest(BaseModel):
    reason: str = Field(..., min_length=10, max_length=2000)
    notify_practitioner: bool = True

# --------------------------------------------------------------------------
# Content Moderation Schemas
# --------------------------------------------------------------------------

class ModerationActionRequest(BaseModel):
    action_type: Literal["approve", "reject", "unpublish", "warn", "escalate"]
    reason: str = Field(..., min_length=10)

class ModerationCaseResponse(BaseModel):
    id: UUID
    case_reference: str
    content_type: Literal["programme", "lesson", "resource", "profile"]
    content_id: UUID
    reason: str
    status: Literal["pending_review", "under_review", "approved", "rejected", "removed"]
    created_at: datetime
    updated_at: datetime

# --------------------------------------------------------------------------
# Support Ticket Schemas
# --------------------------------------------------------------------------

class SupportTicketMessageCreate(BaseModel):
    message_body: str = Field(..., min_length=1, max_length=10000)
    is_internal_note: bool = False

class SupportTicketStatusUpdate(BaseModel):
    status: Literal["open", "in_progress", "awaiting_user", "resolved", "closed"]
    resolution_notes: Optional[str] = None

class SupportToSafeguardingEscalationRequest(BaseModel):
    risk_level: Literal["immediate_harm", "high_risk", "moderate_risk"]
    incident_category: str = Field(..., min_length=3, max_length=64)
    summary: str = Field(..., min_length=20)

# --------------------------------------------------------------------------
# Safeguarding Schemas (Confidential)
# --------------------------------------------------------------------------

class SafeguardingCaseCreate(BaseModel):
    affected_user_id: UUID
    risk_level: Literal["immediate_harm", "high_risk", "moderate_risk", "low_risk"]
    incident_category: str = Field(..., min_length=3, max_length=64)
    summary: str = Field(..., min_length=20)

class SafeguardingAssignmentCreate(BaseModel):
    officer_user_id: UUID
    role_in_case: Literal["lead_officer", "supporting_officer", "clinical_supervisor"] = "lead_officer"

class SafeguardingEventCreate(BaseModel):
    event_type: str = Field(..., min_length=3, max_length=64)
    details: str = Field(..., min_length=10)

class SafeguardingEvidenceCreate(BaseModel):
    storage_ref: str = Field(..., max_length=512)
    description: str = Field(..., min_length=5)
    mime_type: str = Field(..., max_length=100)
    file_size_bytes: int = Field(..., gt=0)
    sha256_checksum: str = Field(..., min_length=64, max_length=64)

class SafeguardingCaseDetailResponse(BaseModel):
    id: UUID
    case_reference: str
    affected_user_id: UUID
    risk_level: str
    incident_category: str
    summary: str
    status: str
    resolution_notes: Optional[str]
    opened_at: datetime
    closed_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime
```

---

## Component 3: Caveats

1. **Storage Binaries & Presigned URLs**:
   - The database stores metadata and storage references only (`storage_ref`, `mime_type`, `file_size_bytes`, `sha256_checksum`). No binary files are stored in PostgreSQL.
   - All physical file uploads (professional licenses, safeguarding evidence, educational PDFs) rely on the shared Cloudflare R2 storage abstraction specified by Group A (Agent A04). Presigned URL generation, upload authorization, and private object access must be consumed from Group A's storage contract.
2. **Background Jobs & Event Envelopes**:
   - Asynchronous tasks (e.g., ticket SLA breach monitoring, automated notification dispatch, periodic license recheck scanning) require background job execution interfaces defined by Group A (Agent A05).
   - Domain events (e.g., `SafeguardingCaseOpenedEvent`, `ProfessionalSuspendedEvent`) must conform to the unified Group A Domain Event Envelope.
3. **Financial Coordination (Group E Boundaries)**:
   - Moderation takedowns, professional suspensions, and complaint dispute resolutions may require financial remedies (e.g., issuing refunds to enrolled learners or cancelling pending payouts).
   - BE-WS12 emits formal operational intent signals (e.g., `RefundRecommendedSignal`), but the actual financial transaction posting, double-entry ledger balancing, and M-Pesa reversal execution are strictly owned by Group E (BE-WS10 / BE-WS11).
4. **Data Subject Requests & Legal Holds (Group F Governance Boundaries)**:
   - BE-WS12 creates and releases `DataRetentionHold` records during safeguarding incidents.
   - The formal processing of DSRs (Right to Erasure, Right of Access, Rectification) and administrative compliance audit reporting are specified by peer agent `F_SPEC_GOVERNANCE` (BE-WS13/Audit & Privacy).
5. **No Repository Code Modifications During Wave 1**:
   - In strict compliance with Wave 1 constraints, this specification mined and documented existing models and tests without altering any database schema files, Alembic migrations, or application code in the repository.

---

## Component 4: Conclusion

The specification mining of BE-WS12 confirms that the Phase 5 consolidated database baseline provides a comprehensive, structurally sound foundation for platform administration, moderation, support, and safeguarding operations:

1. **Schema Completeness**: All 14 Domain 6 entities (`safeguarding_cases`, `safeguarding_assignments`, `safeguarding_evidence`, `safeguarding_events`, `support_tickets`, `ticket_messages`, `ticket_assignments`, `complaints`, `complaint_reviews`, `moderation_cases`, `moderation_actions`, `platform_settings`, `announcements`, `administrative_actions`) are fully implemented in SQLAlchemy models and generated in Alembic migration `031e6e8c762e_initial_schema.py`.
2. **Strict RLS Isolation Enforced**: PostgreSQL Row-Level Security (`apply_rls.py`) and transaction-local session scoping (`core/session.py`) provide robust data segregation. Platform admins and support agents are strictly prohibited from viewing safeguarding data.
3. **Deprecation of Superadmin Privilege**: The Phase 6 requirement to eliminate monolithic "superadmin" power is completely feasible by decoupling administrative tasks into 8 specialized operational roles with auditable, least-privilege boundaries.
4. **Decoupled Account Architecture**: Professional credential suspension and curriculum takedowns operate non-destructively, preserving client identities and learning history.
5. **Readiness for Phase 6 FastAPI Implementation**: The discovered state machines, table mappings, security policies, and proposed API endpoints provide an unambiguous, implementation-ready contract package for the subsequent engineering waves.

---

## Component 5: Verification Method

The architectural and operational findings in this report can be independently verified using the following automated commands, test suites, and schema inspection queries:

### 1. Automated Test Suite Execution
Execute the targeted Phase 5 test suites from the project root using the dedicated virtual environment Python:

```powershell
# Run RLS isolation, professional vetting, and safeguarding retention hold tests
& "database/venv/Scripts/pytest.exe" database/tests/security/test_rls_isolation.py database/tests/e2e/test_workflow_02_professional_verification.py database/tests/e2e/test_workflow_12_13_safeguarding_dsr_holds.py -v

# Run registration RBAC and programme moderation tests
& "database/venv/Scripts/pytest.exe" database/tests/e2e/test_workflow_01_registration_rbac.py database/tests/e2e/test_workflow_03_programme_hierarchy.py -v
```

*Expected Result*: All 15 automated test cases collect and pass with 0 failures (`15 passed in ~5s`).

### 2. Physical File & Line Number Inspection
Verify the exact definitions in the codebase:
- `database/src/psychhub_db/models/administration/__init__.py`: Lines 35–194 (Safeguarding), 201–320 (Support), 327–405 (Complaints), 412–495 (Moderation), 658–772 (Platform & Admin Actions).
- `database/src/psychhub_db/security/roles.sql`: Lines 24–48 (`db_app`, `db_reporting` with `NOBYPASSRLS`), Lines 151–175 (Explicit table revokes on sensitive tables for `db_reporting`).
- `database/src/psychhub_db/security/apply_rls.py`: Lines 22–71 (RLS enablement, `FORCE ROW LEVEL SECURITY`, and policy predicates).
- `database/alembic/versions/031e6e8c762e_initial_schema.py`: Lines 207–220 (`administrative_actions`), 273–292 (`complaints`), 393–410 (`moderation_cases`), 461–475 (`platform_settings`), 554–576 (`safeguarding_cases`), 605–625 (`support_tickets`), 872–910 (`safeguarding_assignments`, `events`, `evidence`).

### 3. Invalidation Conditions
This specification report is invalidated if:
1. An administrative role other than `safeguarding_lead` or assigned `safeguarding_officer` is granted permission to query `safeguarding_cases` or `safeguarding_evidence`.
2. A monolithic "superadmin" wildcard is reintroduced into the application middleware or RLS security policies.
3. The underlying user account (`users.account_status`) is automatically terminated or deleted when a professional practicing license expires or is suspended.
4. Curricular structures (`modules`, `lessons`) are hard-deleted upon content moderation takedown rather than suspended.
5. GDPR / DPA erasure requests are permitted to delete user data subject to an active `safeguarding_hold` in `data_retention_holds`.
