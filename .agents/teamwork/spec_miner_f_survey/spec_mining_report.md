# PsychHub Phase 6 Batch 2 — Wave 8 (Group F) Exhaustive Specification Mining Report
## Platform Administration, Safeguarding Operations, Multi-Channel Communications, Audit Integrity, Privacy & Platform Operations

**Document Identifier**: `PH-P6-B2-GROUP-F-SPEC-MINING-REPORT`  
**Author**: `spec_miner_f_survey` (Teamwork Specification Miner / External Domain Expert)  
**Parent Orchestrator**: `81e88189-6483-4ef1-aaea-a5c0d84c18d4`  
**Working Directory**: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_f_survey\`  
**Date / Timestamp**: 2026-11-11T15:30:00Z  
**Classification**: Independent Technical Audit & Exhaustive Specification Analysis  
**Governing Documents & Baselines**:
- `PH-P6-B2-MASTER-001_Approved.pdf` (Master Governing Blueprint)
- Batch 1 Closure & Acceptance Reports (`docs/closure/01_` through `08_`)
- Group D Consolidated Architecture & Handoff Report (`GROUP_D_FINAL_HANDOFF_REPORT.md`)
- Group F Authoritative Specification Package (`docs/specifications/wave1_group_f/`, Documents 01 through 17)
- Phase 5 Database Engineering Baseline (`psychhub_db`, Alembic Migration `031e6e8c762e_initial_schema.py`)
- PostgreSQL Hardening & Security Policies (`roles.sql`, `apply_rls.py`, `core/session.py`)
- Statutory Frameworks: Kenya Data Protection Act 2019, Kenya Children Act 2022, KMPDC Telemedicine Standards, KCPA Act No. 14 of 2014, Medical Practitioners and Dentists Act (Cap 253), Kenya Tax Procedures Act 2015, ISO/IEC 27001:2022.

---

## 1. Executive Summary & Specification Architecture

### 1.1 Executive Transmittal
This report delivers an exhaustive, forensic extraction and technical synthesis of all 17 specification documents comprising the **Wave 1 Group F Specification Package** in `docs/specifications/wave1_group_f/`. Group F governs **BE-WS12 (Platform Administration & Operations)** and the operational shared capabilities of **BE-WS13 (Communication, Security, Audit, Privacy & Operational Shared Services)** within the PsychHub mental health and e-learning platform.

PsychHub processes highly sensitive psychiatric intake evaluations, regulated mental health professional licensing, real-time client crisis escalations, financial transactions, and statutory child protection records. In this environment, legacy architectural anti-patterns—such as monolithic "superadmin" bypasses, unredacted audit trails, unencrypted clinical notifications, or casual data deletions—represent critical regulatory, ethical, and legal liabilities.

The Group F specification package formalizes a zero-trust, privacy-by-design, and least-privilege architecture. This report extracts every interface contract, state transition engine, database schema mapping, authorization matrix, audit hashing protocol, and governance gate restriction to serve as the unalterable benchmark for independent release verification (Group G).

### 1.2 Master Catalogue of Mined Specification Documents
The 17 mined authoritative documents are indexed below:

| Doc # | Canonical Filename | Primary Domain Coverage | Key Architectural Artifacts |
|:---:|---|---|---|
| **01** | `01_BE_WS12_Detailed_Engineering_Specification.md` | Platform Administration & Operations | 8 operational roles, staff lifecycle, brute-force unlock, typed settings, operational error catalog (RFC 7807). |
| **02** | `02_BE_WS13_Operational_Shared_Services_Specification.md` | Communication & Operational Shared Services | Multi-channel notification pipeline, Jinja2 sandbox, jittered backoff, DLQ, Kenya DPA preferences. |
| **03** | `03_Administration_Architecture_Diagram.md` | Operational System Topology & Boundaries | Edge WAF, ALB, transaction-local RLS lifecycle, blind escalation topology, Cloudflare R2 evidence buckets. |
| **04** | `04_Professional_and_Programme_Moderation_Workflows.md` | Professional Vetting & Curriculum Moderation | KMPDC/KPA/KCPA credential checking, decoupled practice suspension, non-destructive course takedowns. |
| **05** | `05_Support_and_Complaints_Lifecycle.md` | Customer Support & Formal Complaints | Priority SLAs (`urgent`..`low`), internal notes isolation (`is_internal_note`), disciplinary investigations, blind escalation. |
| **06** | `06_Safeguarding_Access_and_Escalation_Model.md` | Zero-Trust Safeguarding Isolation | Database RLS default-deny, officer delegation, private R2 evidence, blind handoff, statutory referral. |
| **07** | `07_Notification_Catalogue_and_Event_Mapping.md` | Notification Catalogue & Event Routing | 21 production events across 6 domains, variable schemas, recipient queries, DPA opt-out rules. |
| **08** | `08_Audit_Event_Architecture.md` | Unified Audit Logging & Hash Chaining | Standardized envelope, SHA-256 forward hash-chaining ($H_i$), clinical redaction filter, chain verification. |
| **09** | `09_Sensitive_Access_Logging_Specification.md` | Elevated Sensitive Access Logging | 4 sensitive domains (`safeguarding`, `intake`, `recording`, `credential_document`), mandatory justification, anomaly heuristics. |
| **10** | `10_Privacy_and_Data_Subject_Request_Lifecycle.md` | Privacy Notices & DSR State Machine | Versioned notice middleware gate, 30-day DSR countdown, step-up 2FA, lawful account pseudonymization. |
| **11** | `11_Retention_and_Legal_Hold_Specification.md` | Data Retention & Legal Hold Engine | Authoritative statutory retention schedule, 6 legal hold types, Absolute Erasure Invariant override. |
| **12** | `12_API_and_Event_Contract_Catalogue.md` | REST API & Domain Event Contracts | OpenAPI contracts, CloudEvents domain envelopes, SendGrid/Twilio HMAC webhooks. |
| **13** | `13_Database_Entity_Mapping_to_Phase_5.md` | Phase 5 Database Schema Traceability | Column-by-column mapping of 18 tables across `psychhub_db.models.administration` and `models.audit`. |
| **14** | `14_Authorization_Matrix.md` | RBAC & Database Permission Matrix | 8 operational roles mapped against capabilities, `roles.sql` grants, PostgreSQL RLS definitions. |
| **15** | `15_Security_and_Privacy_Risk_Register.md` | Threat Modeling & Adversarial Controls | $5 \times 5$ threat risk register (SEC-01..SEC-12), mitigations, incident response thresholds. |
| **16** | `16_Test_Scenarios_and_Acceptance_Criteria.md` | Verification Matrix & Test Suites | Concrete acceptance scenarios (TC-ADM, TC-MOD, TC-SUP, TC-SG, TC-COM, TC-GOV), commands. |
| **17** | `GROUP_F_CONSOLIDATED_SPECIFICATION_PACKAGE.md` | Master Transmittal & Executive Overview | Cross-group dependency contracts (A–E), mandatory boundaries, QA sign-off certifications. |

---

## 2. Requirement Section R1 (F01): Administrative RBAC, Staff Lifecycle & Privilege Separation

### 2.1 Deprecation of the Monolithic Superadmin Anti-Pattern
The Group F specification eliminates the legacy `super_admin` role across all application services, database connection roles, and Row-Level Security policies. Under the Phase 6 security model:
- The database connection role (`db_app_user`) lacks PostgreSQL `BYPASSRLS` and `SUPERUSER` attributes.
- No user token or API key grants blanket read/write across clinical, financial, administrative, and safeguarding boundaries.
- Privileges are partitioned into **eight bounded operational roles**, each constrained by server-side endpoint guards and transaction-local PostgreSQL RLS.

### 2.2 The Eight Discrete Operational Roles & Responsibilities

| Role Identifier | Role Title | Operational Mandate | Permitted Capabilities | Prohibited Capabilities (Strictly Enforced) |
|---|---|---|---|---|
| `platform_admin` | Platform Administrator | System health, staff account provisioning, configuration & system announcements. | Manage staff account status (`active`, `suspended`, `deactivated`); reset brute-force lockouts; assign non-safeguarding staff roles; manage `platform_settings`; publish `announcements`; view `administrative_actions`. | **CANNOT** access clinical intake notes, therapy summaries, or safeguarding cases/evidence. **CANNOT** verify professional credentials or modify financial ledgers. |
| `compliance_officer` | Regulatory Compliance Officer | Legal compliance, statutory audits, regulatory reporting, and legal hold administration. | Oversee formal complaints; view user status history; inspect operational and sensitive access logs; trigger statutory retention holds; manage DSR reviews; release legal holds with justification. | **CANNOT** access raw safeguarding clinical evidence. **CANNOT** mutate financial ledgers or unpublish marketplace programmes without moderation review. |
| `credential_verifier` | Credential Verification Specialist | Professional practitioner onboarding, identity validation, and statutory registry checks. | Access `professional_applications`; verify licenses against KPA/KMPDC/KCPA registries; issue and renew `professional_authorizations`; attach verification notes and recheck dates. | **CANNOT** access general client support tickets, complaints, or safeguarding cases. **CANNOT** mutate platform settings or user credentials. |
| `content_moderator` | Content Moderation Specialist | Educational resource review, course quality enforcement, and marketplace moderation. | Review flagged `programmes`, `lessons`, `resources`, and `profiles`; issue content warnings; execute course suspensions (`publication_status = 'suspended'`). | **CANNOT** view client personal details, therapy bookings, support tickets, or safeguarding data. **CANNOT** permanently delete curriculum structures. |
| `support_agent` | Customer Support Agent | User troubleshooting, general customer service, and technical problem resolution. | Triage, assign, and respond to `support_tickets`; author internal staff notes (`is_internal_note = True`); execute blind escalation to safeguarding; reset lockouts. | **CANNOT** access safeguarding cases once escalated. **CANNOT** view complaints against professionals. **CANNOT** modify platform settings or user roles. |
| `complaints_officer` | Complaints & Ethics Officer | Investigation of formal grievances, practitioner misconduct, and client disputes. | Manage `complaints` and `complaint_reviews`; interview parties; recommend practice suspensions; issue warning sanctions; execute blind escalation to safeguarding. | **CANNOT** access safeguarding cases. **CANNOT** directly alter financial ledgers (must issue refund recommendations to Group E). |
| `safeguarding_lead` | Designated Safeguarding Lead (DSL) | Executive oversight of life safety, crisis interventions, and mandatory child/adult safeguarding. | Global visibility over all `safeguarding_cases`, `evidence`, and `events`; assign safeguarding officers; notify Kenyan statutory authorities (Police, CPS); trigger legal holds. | **CANNOT** modify platform settings or user passwords. Operates under strict transaction-local RLS isolation. |
| `safeguarding_officer` | Designated Safeguarding Officer (DSO) | Case-level crisis intervention, clinical risk assessment, and protective action planning. | Access, document, and manage ONLY safeguarding cases actively assigned via `safeguarding_assignments`; upload evidence metadata to private R2 storage. | **CANNOT** view unassigned safeguarding cases. **CANNOT** access general support tickets, complaints, or platform settings. |

### 2.3 Comprehensive Operational Permissions Matrix
The 8 operational roles map to discrete granular permissions enforced by FastAPI route dependencies and PostgreSQL RLS policies:

```
Capability / Permission                 adm cmp ver mod sup com sgl fin
------------------------------------------------------------------------
admin:settings:read                      ✓   ✓   ✗   ✗   ✗   ✗   ✗   ✓
admin:settings:write                     ✓   ✗   ✗   ✗   ✗   ✗   ✗   ✗
admin:announcements:manage               ✓   ✗   ✗   ✗   ✗   ✗   ✗   ✗
admin:users:read_status                  ✓   ✓   ✓   ✗   ✓   ✓   ✗   ✓
admin:users:status_update                ✓   ✓   ✗   ✗   ✗   ✗   ✗   ✗
admin:users:lockout_reset                ✓   ✗   ✗   ✗   ✓   ✗   ✗   ✗
admin:users:assign_role                  ✓   ✗   ✗   ✗   ✗   ✗   ✗   ✗
admin:professionals:read_applications    ✗   ✓   ✓   ✗   ✗   ✓   ✗   ✗
admin:professionals:verify_license       ✗   ✓   ✓   ✗   ✗   ✗   ✗   ✗
admin:professionals:suspend_practice     ✗   ✓   ✓   ✗   ✗   ✓   ✗   ✗
admin:programmes:review                  ✗   ✗   ✗   ✓   ✗   ✗   ✗   ✗
admin:programmes:takedown                ✗   ✓   ✗   ✓   ✗   ✗   ✗   ✗
support:tickets:read                     ✗   ✗   ✗   ✗   ✓   ✓   ✗   ✗
support:tickets:update                   ✗   ✗   ✗   ✗   ✓   ✗   ✗   ✗
support:tickets:internal_notes           ✗   ✗   ✗   ✗   ✓   ✓   ✗   ✗
support:tickets:blind_escalate_sg        ✗   ✗   ✗   ✗   ✓   ✓   ✗   ✗
complaints:cases:read                    ✗   ✓   ✗   ✗   ✗   ✓   ✗   ✗
complaints:cases:investigate             ✗   ✗   ✗   ✗   ✗   ✓   ✗   ✗
complaints:cases:apply_sanction          ✗   ✓   ✗   ✗   ✗   ✓   ✗   ✗
safeguarding:cases:read_all              ✗   ✗   ✗   ✗   ✗   ✗   ✓   ✗
safeguarding:cases:read_assigned         ✗   ✗   ✗   ✗   ✗   ✗   ✓*  ✗  (*officer if assigned)
safeguarding:cases:assign_officer        ✗   ✗   ✗   ✗   ✗   ✗   ✓   ✗
safeguarding:cases:upload_evidence       ✗   ✗   ✗   ✗   ✗   ✗   R   ✗  (R = RLS restricted)
safeguarding:statutory_report            ✗   ✗   ✗   ✗   ✗   ✗   ✓   ✗
comm:templates:manage                    ✓   ✗   ✗   ✗   ✗   ✗   ✗   ✗
comm:notifications:inspect_status        ✓   ✓   ✗   ✗   ✓   ✗   ✗   ✗
privacy:dsr:process                      ✗   ✓   ✗   ✗   ✗   ✗   ✗   ✗
compliance:holds:apply                   ✗   ✓   ✗   ✗   ✗   ✗   ✓   ✓
compliance:holds:release                 ✗   ✓   ✗   ✗   ✗   ✗   ✗   ✗
audit:logs:query                         ✗   ✓   ✗   ✗   ✗   ✗   ✗   ✗
audit:sensitive_access:query             ✗   ✓   ✗   ✗   ✗   ✗   ✗   ✗
------------------------------------------------------------------------
Roles: adm=platform_admin, cmp=compliance_officer, ver=credential_verifier, 
       mod=content_moderator, sup=support_agent, com=complaints_officer, 
       sgl=safeguarding_lead, fin=finance_manager
```

### 2.4 Staff Account Lifecycle & Session Revocation
The staff account lifecycle is governed by the `account_status` column in `users` and recorded in `account_status_history`:

```
   [ pending_verification ]
              │
              ▼ email_or_phone_verified
         [ active ] ◄─────────────────────────┐
              │                               │
   ┌──────────┴──────────┐                    │ reactivate_account (platform_admin)
   ▼                     ▼                    │
[ suspended ]      [ deactivated ] ───────────┘
```

#### Status Transition Rules & Side Effects
1. **`pending_verification` -> `active`**: Triggered automatically upon verification of primary channel (email or SMS OTP).
2. **`active` -> `suspended`**: Triggered by a `platform_admin` (or automatically via security breach threshold).
   - *Immediate Side Effect*: All active auth sessions in `auth_sessions` are instantly revoked:
     ```sql
     UPDATE auth_sessions 
     SET is_revoked = TRUE, 
         revoked_at = NOW(), 
         revocation_reason = 'Administrative account suspension'
     WHERE user_id = :user_id AND is_revoked = FALSE;
     ```
   - *Decoupled Invariant*: If the user is a verified professional, their directory listing is unpublished, but their personal learning records and client therapy history remain intact.
3. **`active` / `suspended` -> `deactivated`**: Soft-deletion triggered at user request or contractual termination.
   - *Precondition Invariant*: The system verifies that **NO active retention hold** exists in `data_retention_holds` for this user (`WHERE user_id = :user_id AND is_active = TRUE`). If a hold exists, deactivation is blocked.
   - *Side Effect*: All sessions revoked; directory listings withdrawn; recurring subscriptions cancelled via Group E signal.
4. **`suspended` -> `active`**: Reactivation by `platform_admin` requiring explicit justification logged in `account_status_history` and `administrative_actions`.

### 2.5 Brute-Force Lockout Management & Operational Unlocking
1. **Threshold & Lockout Window**:
   - `users.failed_login_attempts` tracks consecutive failures.
   - At $\ge 5$ consecutive failures, `users.locked_until` is set to `NOW() + INTERVAL '30 minutes'`.
   - While `locked_until > NOW()`, all authentication requests are rejected with HTTP 423 Locked.
2. **Administrative Unlock Workflow**:
   - `POST /api/v1/admin/users/{user_id}/unlock` (or `/reset-lockout`).
   - Requires `platform_admin` or `support_agent`.
   - Atomically executes:
     ```sql
     UPDATE users
     SET failed_login_attempts = 0,
         locked_until = NULL,
         updated_at = NOW()
     WHERE id = :user_id;
     ```
   - Automatically writes an immutable audit record to `administrative_actions`:
     - `action_type = 'unlock_user_account'`
     - `target_type = 'user'`
     - `target_id = user_id`
     - `description = 'Administrative lockout reset following identity verification'`

### 2.6 Self-Assignment and Privilege Escalation Prevention
1. **No Self-Vetting**: A user holding `credential_verifier` cannot verify or approve their own `professional_application` (`applicant_user_id != current_user_id`).
2. **No Self-Role Elevation**: A `platform_admin` cannot assign operational roles to their own account. Role mutations require another authorized staff member.
3. **Safeguarding Role Exclusivity**: A `platform_admin` CANNOT assign themselves the `safeguarding_lead` or `safeguarding_officer` role without formal, external approval documented in `administrative_actions`.
4. **Transaction-Local Isolation**: All RLS context parameters (`app.current_user_id`, `app.current_role`) are set with `is_local = true` inside the database transaction, preventing connection pool leakage.

---

## 3. Requirement Section R2 (F02): Professional Vetting, Programme & Content Moderation

### 3.1 Professional Vetting & Regulatory Credential Verification
PsychHub operates as a regulated digital health platform under Kenyan statutory boards:
- **KMPDC**: Medical Practitioners and Dentists Act (Cap 253) governing psychiatrists.
- **KPA**: Kenya Psychological Association standard-setting for clinical psychologists.
- **KCPA**: Counsellors and Psychologists Act (No. 14 of 2014) governing counseling psychologists.

#### Professional Application & Authorization State Machine
The lifecycle spans `ProfessionalApplication` (intake) and `ProfessionalAuthorization` (ongoing practice license):

```
       [ Draft Application ]
                 │ submit_application
                 ▼
          [ Submitted ]
                 │ claim_review (credential_verifier)
                 ▼
       [ Under Review ] ◄─────────────────────────┐
                 │                                │ resubmit_documents
       ┌─────────┼──────────────────────┐         │
       ▼         ▼                      ▼         │
  [ Rejected ] [ Approved ]  [ Resubmission Req ] ┘
                 │
                 │ issue_authorization
                 ▼
          [ Authorized ] ◄────────────────────────┐
                 │                                │ reinstate_authorization
                 ├────────────────► [ Suspended ] ┘
                 │  suspend_practice (Ethics/Grievance)
                 │
                 ├────────────────► [ Expired ] (Annual license expiry)
                 │
                 ▼ revoke_authorization
            [ Revoked ] (Board strike-off)
```

#### Regulatory Verification Protocol Checklist
1. **Registry Lookup**: Verifier queries online register of KMPDC, KPA, or KCPA to confirm active status in good standing.
2. **Document Forensic Check**: Uploaded credential in `credential_documents` checked for SHA-256 hash integrity against Cloudflare R2 storage reference.
3. **Validity Window Reconciliation**: `professional_authorizations.expires_at` is set to $\le \min(\text{credential.expiry\_date})$. Automated recheck scheduled 30 days prior in `credential_verifications.recheck_required_at`.
4. **Mandatory Audit Record**: Row inserted in `credential_verifications` recording verifier UUID, method (`registry_lookup`, `direct_board_inquiry`, `notarized_document`), status (`verified`, `rejected`), notes, and recheck date.

#### Decoupled Credential Suspension Invariant
$$\text{Suspension of Professional Practice} \neq \text{Termination of Human Identity}$$
When practice authorization is suspended or expired:
- `professional_authorizations.authorization_status = 'suspended'` or `'expired'`.
- `professional_profiles.is_published = False` (removed from therapist directory).
- Group D booking engine rejects new consultation appointments.
- **`users.account_status` remains strictly `'active'`**, ensuring uninterrupted access to enrolled courses (as a student) and personal therapy sessions (as a client).

### 3.2 Programme & Curriculum Content Moderation
Content moderation applies across four distinct entity types via `moderation_cases`: `programme`, `lesson`, `resource`, `profile`.

#### Content Moderation State Machine
```
            [ Pending Review ]
                    │ claim_case
                    ▼
             [ Under Review ]
                    │
   ┌────────────────┼────────────────┬────────────────┐
   ▼                ▼                ▼                ▼
[ Approved ]  [ Warn Issued ]   [ Rejected ]    [ Suspended ]
(Dismiss flag; (Content stays;  (Pre-pub course (Course removed;
 content live)  creator warned)  to draft)       hierarchy preserved)
```

#### Non-Destructive Curriculum Preservation Invariant
$$\text{Marketplace Suspension} == \text{Visibility Demotion (NOT Data Erasure)}$$
When a programme is suspended or unpublished via `ModerationAction(action_type='unpublish')`:
- `programmes.publication_status` transitions to `'suspended'`.
- Programme slug is hidden from search indexes, public listings, and new checkouts.
- **Curriculum Hierarchy Preserved**: All child `programme_modules`, `module_lessons`, and `lesson_resources` records remain intact with their exact `display_order`.
- **Learner Continuity**: Previously enrolled students maintain read access to completed lessons and certificates.
- Zero hard-deletions of educational content occur during moderation takedowns.

### 3.3 Non-Clinical and Non-Financial Boundary Rules
- Group F content moderators and compliance officers **cannot** alter clinical diagnoses, medical records, or treatment formulations.
- Group F administrators **cannot** directly create payment settlements, credit ledger accounts, or modify double-entry journal entries. When a dispute orders a financial settlement, Group F emits a `RefundRecommendedSignal` containing `complaint_id`, `client_id`, `amount`, and `currency`. Group E exclusively processes the ledger mutation and M-Pesa disbursement.

---

## 4. Requirement Section R3 (F03): Support, Complaints & Isolated Safeguarding Case Management

### 4.1 Support Ticket Lifecycle & Priority SLAs
Support tickets originate from authenticated web portals, mobile help centers, or inbound transactional emails.
- **Reference Code Format**: Unique, collision-resistant string: `TICK-YYYYMMDD-XXXX`.
- **Priority Tiers & Target SLAs**:
  * `urgent`: 1-hour first response, 4-hour resolution (e.g., booking disconnection, active security lockout). Escalates at 80% (48 min / 3.2 hrs).
  * `high`: 4-hour first response, 24-hour resolution (e.g., billing double-charge, session rescheduling failure). Escalates at 80% (3.2 hrs / 19.2 hrs).
  * `medium`: 12-hour first response, 48-hour resolution (e.g., general account questions).
  * `low`: 24-hour first response, 96-hour resolution (e.g., feature feedback).
- **Ticket State Transitions**:
  `open` -> `in_progress` -> `awaiting_user` -> `resolved` -> `closed` (auto-closed after 72 hours without dispute).

### 4.2 Internal Staff Notes Isolation (`is_internal_note = True`)
- In `support_ticket_messages` (or `ticket_messages`), messages have `is_internal_note BOOLEAN DEFAULT FALSE`.
- **Strict Boundary**: Internal notes are reserved exclusively for staff diagnostics, supervisor advice, and payment transaction verification.
- **Dual Enforcement**:
  1. PostgreSQL RLS / Query Filter: `WHERE is_internal_note = FALSE` for non-staff callers.
  2. Pydantic Serializer: Omits internal notes from responses returned to clients and professionals.
  3. Attempt by non-staff to post `is_internal_note = True` returns HTTP 403 Forbidden.

### 4.3 Formal Complaints & Disciplinary Investigation
- Filed between two platform participants: `complainant_user_id` vs. `respondent_user_id`.
- Categories: `ethics_violation`, `unprofessional_conduct`, `financial_dispute`, `harassment`.
- State Machine: `submitted` -> `under_review` -> `dismissed` / `escalated` / `resolved`.
- Remedies & Sanctions:
  * Warning letter.
  * Practice suspension referral (`POST /api/v1/admin/professionals/{id}/suspend`).
  * Financial refund recommendation emitted to Group E.
  * Mandatory clinical supervision order (e.g., 10 documented hours before reinstatement).

### 4.4 Confidential Safeguarding Case Management & Zero-Trust Isolation
Safeguarding represents a life-critical capability covering suicide risk, severe domestic violence, child sexual abuse, and vulnerable adult exploitation.

#### Database Row-Level Security (RLS) Isolation
Safeguarding tables (`safeguarding_cases`, `safeguarding_assignments`, `safeguarding_events`, `safeguarding_evidence`) are strictly isolated at the database engine level via `apply_rls.py`:
- `platform_admin`, `support_agent`, `content_moderator`, and reporting role `db_reporting` receive **0 rows**.
- Database role `db_app_user` has `NOBYPASSRLS`.
- Two-Tier Safeguarding Roles:
  * `safeguarding_lead`: Global visibility over all safeguarding cases (`current_setting('app.current_role') = 'safeguarding_lead'`).
  * `safeguarding_officer`: Strictly assigned cases only (`EXISTS (SELECT 1 FROM safeguarding_assignments sa WHERE sa.case_id = safeguarding_cases.id AND sa.officer_user_id = current_setting('app.current_user_id')::uuid AND sa.is_active = TRUE)`).

#### Private Evidence Storage Architecture
- Evidence binaries (photos, voice recordings, discharge summaries) reside in private Cloudflare R2 storage (`s3://psychhub-safeguarding-evidence-prod/`).
- Database stores only metadata: `id`, `case_id`, `storage_ref`, `mime_type`, `file_size_bytes`, `sha256_checksum`, `uploaded_by`.
- Presigned GET URLs are short-lived (60–300 seconds TTL), restricted to assigned officers.

#### Blind Escalation Protocol
When frontline support agents or complaints officers identify acute safeguarding risk:
1. Agent invokes `POST /api/v1/support/tickets/{id}/escalate-to-safeguarding` with `{ "risk_level": "immediate_harm", "incident_category": "self_harm", "summary": "..." }`.
2. Inside an atomic transaction:
   - New `safeguarding_cases` row created (`SG-YYYYMMDD-XXXX`).
   - Automated legal hold inserted into `data_retention_holds` (`hold_type = 'safeguarding_hold'`).
   - Support ticket narrative is redacted: `"[REDACTED BY SAFEGUARDING COMPLIANCE - CASE REFERENCE ENCRYPTED]"`.
   - Support ticket status transitions to `'escalated_to_safeguarding'` (or `'resolved'`).
3. **Air-Gap Invariant**: The API response to the support agent returns ONLY `{ "status": "escalated", "message": "Successfully transferred" }`. **The newly created safeguarding case ID or reference code is NEVER returned to the agent.** The agent is immediately locked out from the case by PostgreSQL RLS.

#### Immutable Event Ledger & Statutory Referral
- `safeguarding_events` is protected by database trigger `fn_prevent_safeguarding_events_mutation()`, which raises SQL error `23505` on any `UPDATE` or `DELETE`.
- Statutory Reporting: Kenya Children Act 2022 (Section 21) mandates report to Childline Kenya 116 or National Police Service within 24 hours. Dispatch recorded in `safeguarding_events` and audited in `sensitive_access_events`.

---

## 5. Requirement Section R4 (F04): Multi-Channel Event Notifications & Data Minimization

### 5.1 End-to-End Processing Pipeline
The operational communication subsystem operates across four decoupled phases:
1. **Ingestion & Resolution**: Resolves template by code, retrieves recipient profile (email, E.164 phone, timezone, locale), evaluates Kenya DPA preferences and quiet hours, sanitizes context data.
2. **Compilation & DB Staging**: HARDENED Jinja2 sandbox compiles subject and body. Atomic transaction inserts `Notification` and `NotificationDelivery` rows (status `'pending'`).
3. **Asynchronous Fan-Out**: Synchronous delivery for `in_app` (`delivered_at = now()`); enqueues background task for external channels (`email`, `sms`, `push`) to Redis queues (`critical`, `default`, `bulk`).
4. **Worker Dispatch & Telemetry**: Pop task, transmit via provider protocol (`CommunicationProviderClient`), handle responses, update database status (`sent`, `delivered`, `failed`, `bounced`), schedule retries.

### 5.2 Complete Catalogue of 21 Production Notification Events

| # | Event Code | Domain | Priority | Target Latency | Default Channels | Fallback Channel | DPA 2019 Opt-Out Rule |
|---|---|---|---|---|---|---|---|
| **01** | `auth_password_reset` | Security | `CRITICAL` | $< 5\text{s}$ | `email,sms` | `email` | **MANDATORY** (Non-opt-outable) |
| **02** | `auth_mfa_code` | Security | `CRITICAL` | $< 3\text{s}$ | `sms` | `email` | **MANDATORY** (Non-opt-outable) |
| **03** | `auth_new_login_alert` | Security | `HIGH` | $< 15\text{s}$ | `email,in_app` | `in_app` | **MANDATORY** (Non-opt-outable) |
| **04** | `account_locked_alert` | Security | `CRITICAL` | $< 5\text{s}$ | `email,sms` | `email` | **MANDATORY** (Non-opt-outable) |
| **05** | `booking_confirmed` | Clinical | `HIGH` | $< 10\text{s}$ | `in_app,email` | `in_app` | **MANDATORY** (Service fulfillment) |
| **06** | `session_reminder_24h` | Clinical | `HIGH` | $< 30\text{s}$ | `in_app,email,sms` | `in_app` | Channel Toggles Permitted |
| **07** | `session_reminder_1h` | Clinical | `HIGH` | $< 10\text{s}$ | `sms,push,in_app` | `in_app` | Channel Toggles; Bypasses Quiet Hours |
| **08** | `safeguarding_alert` | Clinical | `CRITICAL` | $< 3\text{s}$ | `in_app,email,sms` | `in_app` | **MANDATORY** (Life-safety; Bypasses All) |
| **09** | `intake_submitted_alert` | Clinical | `MEDIUM` | $< 60\text{s}$ | `in_app,email` | `in_app` | Channel Toggles Permitted |
| **10** | `payment_receipt` | Financial | `HIGH` | $< 10\text{s}$ | `in_app,email,sms` | `email` | **MANDATORY** (Statutory tax receipt) |
| **11** | `payout_completed` | Financial | `HIGH` | $< 30\text{s}$ | `in_app,email,sms` | `in_app` | **MANDATORY** (Non-opt-outable) |
| **12** | `payout_failed` | Financial | `HIGH` | $< 10\text{s}$ | `in_app,email` | `in_app` | **MANDATORY** (Non-opt-outable) |
| **13** | `subscription_renewed` | Financial | `MEDIUM` | $< 60\text{s}$ | `in_app,email` | `in_app` | Channel Toggles Permitted |
| **14** | `pro_application_approved` | Admin | `HIGH` | $< 30\text{s}$ | `in_app,email` | `in_app` | **MANDATORY** (Non-opt-outable) |
| **15** | `pro_application_rejected` | Admin | `HIGH` | $< 30\text{s}$ | `in_app,email` | `email` | **MANDATORY** (Non-opt-outable) |
| **16** | `moderation_warning` | Admin | `HIGH` | $< 15\text{s}$ | `in_app,email` | `in_app` | **MANDATORY** (Non-opt-outable) |
| **17** | `support_ticket_reply` | Admin | `MEDIUM` | $< 60\text{s}$ | `in_app,email` | `in_app` | Channel Toggles Permitted |
| **18** | `platform_maintenance_alert` | Operational | `MEDIUM` | Broadcast | `in_app,email` | `in_app` | Channel Toggles Permitted |
| **19** | `dsr_request_completed` | Operational | `HIGH` | $< 30\text{s}$ | `in_app,email` | `email` | **MANDATORY** (Kenya DPA Sec. 40) |
| **20** | `programme_recommendation` | Marketing | `LOW` | $< 15\text{m}$ | `email,push` | None | **OPT-IN ONLY** (Default: FALSE) |
| **21** | `monthly_wellness_newsletter` | Marketing | `LOW` | Bulk queue | `email` | None | **OPT-IN ONLY** (Default: FALSE) |

### 5.3 Jinja2 Sandboxing, Versioning & Historical Immutability
1. **Hardened Sandbox**: `jinja2.sandbox.SandboxedEnvironment` prevents access to private attributes (`_`), `__class__`, `__import__`, `eval`, or `exec`.
2. **Strict Undefined**: `jinja2.StrictUndefined` raises `TemplateVariableMissingError` if any schema-required variable is missing in the payload, preventing malformed notifications with blank values.
3. **Template Versioning**: Updating template body or subject increments `version_number` and creates an immutable snapshot in `notification_template_versions`.
4. **Historical Non-Repudiation**: Rendered subject and body are permanently frozen in `notifications.title` and `notifications.body`. Subsequent template updates never alter historical messages.

### 5.4 Delivery State Machine & Mathematical Retry Policy
The delivery state machine is strictly mapped to `ck_delivery_status` (`pending`, `sent`, `delivered`, `failed`, `bounced`):

```
[INIT] ──> PENDING ──┬──(Opt-Out/Inactive)─────────► SUPPRESSED (DB: 'failed')
                     ├──(Channel == 'in_app')──────► DELIVERED (DB: 'delivered')
                     └──(External Channel)─────────► QUEUED (Redis Queue)
                                                       │
                                                       ▼
                                                    SENDING (DB: 'sent')
                                                       │
                     ┌─────────────────────────────────┼──────────────────────────────┐
                     ▼                                 ▼                              ▼
                 DELIVERED                          RETRIED                         FAILED
           (Provider Ack / Webhook)          (Transient 429/5xx)             (Terminal / Max Retries)
                                             Schedule Backoff                Route to Redis DLQ
                                             (DB: 'pending')                 (DB: 'failed')
```

#### Truncated Exponential Backoff with Decorrelated Jitter
$$\text{Delay}(a) = \min\left(T_{\text{max}}, T_{\text{base}} \times 2^{a} + \text{Uniform}(0, 5.0)\right)$$
- `CRITICAL` Tier: $T_{\text{base}} = 15\text{s}$, Max Retries = 5, $T_{\text{max}} = 1800\text{s}$ (30 min).
- `HIGH` Tier: $T_{\text{base}} = 30\text{s}$, Max Retries = 3, $T_{\text{max}} = 1800\text{s}$.
- `MEDIUM` Tier: $T_{\text{base}} = 60\text{s}$, Max Retries = 3, $T_{\text{max}} = 1800\text{s}$.
- `LOW` Tier: $T_{\text{base}} = 120\text{s}$, Max Retries = 1, $T_{\text{max}} = 600\text{s}$.
- **Dead-Letter Queue (DLQ)**: Terminal failures route to Redis list `psychhub:queue:notifications:dlq` and trigger an alert to `audit_events`.

### 5.5 Strict Data Minimization & Privacy Rules
- **No Diagnostic Labels**: External SMS, push, or email subject lines must NEVER contain psychiatric diagnoses (e.g. "Depression", "Bipolar", "Schizophrenia").
- **Neutral Language**:
  * *Prohibited*: `"Your intake assessment for Major Depressive Disorder has been received."`
  * *Compliant*: `"You have a new clinical update from Dr. Ochieng. Please log in to your secure portal."`
- **Zero Safeguarding Narrative in Payloads**: Safeguarding alerts to staff contain ONLY the case reference (`SG-YYYYMMDD-XXXX`) and risk tier (`immediate_harm`); clinical facts are strictly gated behind portal RLS.
- **Credential Scrubbing**: Passwords, OTP codes, and reset tokens are masked as `[REDACTED]` in operational logs.

---

## 6. Requirement Section R5 (F05 & F06): Audit Architecture, Sensitive Access, Privacy & Retention Governance

### 6.1 Universal Audit Event Ingestion & SHA-256 Hash Chaining
Physical table: `audit_events` (created in Alembic migration `031e6e8c762e_initial_schema.py:237-257`).
- Captures: `id`, `event_type`, `actor_user_id`, `actor_role`, `action`, `resource_type`, `resource_id`, `outcome`, `correlation_id`, `ip_address`, `user_agent`, `metadata_json`, `created_at`.
- Outcome Check: `outcome IN ('success', 'failure', 'denied', 'error')`.

#### Cryptographic SHA-256 Hash Chaining Protocol
To guarantee tamper-evidence without database schema alterations, Group F encapsulates forward hash-chaining within `metadata_json._integrity`:
```json
{
  "_integrity": {
    "version": "1.0",
    "chain_seq": 10452,
    "prev_hash": "b4c8a2e5f10967399a0e668bc56e792da0e28f3c7b39f6c770c6a512df8e4720",
    "hash": "8f9a2e347510b1d03c004a52efc150bb6d3f253722a2789c6767cbdf95574c85"
  },
  "context": { "reason": "Administrative suspension" }
}
```
- Genesis Block: $H_0 = \text{"0000000000000000000000000000000000000000000000000000000000000000"}$, Sequence $S_0 = 0$.
- Canonical Hash Input:
  $$\text{Input}_i = H_{i-1} \parallel \text{chain\_seq} \parallel \text{id} \parallel \text{event\_type} \parallel \text{actor\_user\_id} \parallel \text{actor\_role} \parallel \text{action} \parallel \text{resource\_type} \parallel \text{resource\_id} \parallel \text{outcome} \parallel \text{correlation\_id} \parallel \text{created\_at\_iso} \parallel \text{context\_hash}$$
- Database Immutability: Database trigger `trg_fn_prevent_audit_tampering()` prevents `UPDATE` or `DELETE` statements on `audit_events`.

### 6.2 Elevated Sensitive Access Logging (`sensitive_access_events`)
Physical table: `sensitive_access_events` (Alembic migration lines 588–604).
- Restricted to 4 domains: `safeguarding`, `intake`, `recording`, `credential_document` (`ck_sensitive_data_domain`).
- Action Types: `read`, `download`, `export`, `delete`.
- **"No Unlogged Read" Invariant**: Logging to `sensitive_access_events` is executed **synchronously** within the database transaction prior to returning sensitive clinical data. If logging fails, the transaction aborts and no clinical data is disclosed.
- **Mandatory Justification**: Requires non-empty `access_reason` ($\ge 10$ characters).
- **Presigned URL Token Stripping**: Presigned query parameters are stripped before logging; only bare canonical object keys are stored.
- **Anomaly Detection Heuristics**:
  * Bulk Velocity: $> 20$ accesses within 60 minutes triggers alert and rate-limiting.
  * Off-Hours Access: Access between 22:00 and 05:00 EAT without an active live session.
  * Unassigned Case Probing: Multiple denied attempts on unassigned safeguarding cases.

### 6.3 Privacy Notices & 30-Day Data Subject Request (DSR) Lifecycle
1. **Privacy Notice Versioning**: Managed via `privacy_notice_versions` and `privacy_acknowledgements`. When a new notice is activated, middleware intercepts authenticated traffic with HTTP 403 `PRIVACY_NOTICE_ACKNOWLEDGEMENT_REQUIRED` until re-acknowledged.
2. **DSR State Machine**:
   - 5 Request Types: `access`, `erasure`, `rectification`, `restriction`, `portability`.
   - States: `received` -> `verifying_identity` -> `in_progress` -> `completed` / `rejected`.
   - 30-Day Statutory Countdown: $\text{deadline\_date} = \text{requested\_at.date()} + 30\text{ days}$ (Kenya DPA Sec. 40, GDPR Art. 12(3)).
   - Two-Factor Step-Up Verification: Required before transitioning to `in_progress`.
   - Right to Access / Portability: Generates AES-256 encrypted machine-readable JSON bundle.
   - Lawful Account Pseudonymization for Erasure:
     * Sets `email = 'deleted_<uuid>@anonymized.psychhub.local'`, `phone = NULL`, `password_hash = 'PURGED_BY_DSR_<uuid>'`.
     * Scrubs name, avatar, bio, address in `user_profiles`.
     * Revokes all active sessions in `auth_sessions`.
     * Purges temporary video recordings in Cloudflare R2.
     * Preserves financial transactions and clinical records for statutory compliance without broken foreign keys.

### 6.4 Data Retention & Legal Hold Engine
- **Harmonized Statutory Retention Schedule**:
  * Adult Clinical Records: 10 Years from last consultation (KMPDC / KHRIMB).
  * Paediatric Clinical Records: Until age 25 or 10 years, whichever is longer (Kenya Children Act 2022).
  * Safeguarding Records & Evidence: Indefinite / Minimum 25 Years (Children Act 2022 Sec. 21, 145).
  * Financial & Ledger Records: 7 Years (Kenya Tax Procedures Act 2015 Sec. 23).
  * User Identity & Credentials: Duration of relationship + 2 Years (Kenya DPA Sec. 39).
  * Telehealth Video Recordings: 90 Days default temporary window.
  * Audit Logs: 7 Years (Kenya DPA Sec. 44, ISO 27001).
  * Support & Complaints: 3 Years post-resolution.
- **Legal Hold Architecture (`data_retention_holds`)**:
  * 6 Hold Types: `safeguarding_hold`, `legal_dispute`, `regulatory_audit`, `tax_investigation`, `clinical_complaint`, `law_enforcement_subpoena`.
  * Applied programmatically upon severe incident creation or administratively by `compliance_officer`.
  * **The Absolute Erasure Invariant**: An active legal or safeguarding hold strictly overrides any DSR erasure request. If an active hold exists, erasure is immediately rejected with statutory citation under Kenya DPA 2019 Section 40(3).
  * Scheduled Retention Purge: Automated nightly sweep at 02:00 UTC running under Group A Celery Beat deletes expired 90-day recordings only where `NOT EXISTS (active hold)`.

---

## 7. Requirement Section R6 (F07 & F00): Governance Approval Gates & Verification Scenarios

### 7.1 Status and Enforcement of Approval Gates (APP-01 through APP-05)

| Gate Code | Governance Domain | Required Authority | Current Status | Implemented Technical Restrictions & Boundaries |
|:---:|---|---|:---:|---|
| **APP-01** | Clinical Relationship Creation Trigger | Clinical Governance Committee | **BLOCKED** | **Safely Disabled.** Booking payment, session scheduling, and attendance are strictly decoupled from relationship creation. Payment success NEVER automatically triggers `ClientProfessionalRelationship` establishment (`IRelationshipTriggerStrategy` default-denies via `BlockedTriggerStrategy`). Direct creation attempts return HTTP 403 `RELATIONSHIP_CREATION_BLOCKED_APP01`. |
| **APP-02** | Commercial Tariffs, Commissions, and Payout Policies | Chief Commercial / Financial Officer | **INACTIVE / BASELINE DEFAULTS** | **Configuration Isolation.** Standard platform commission baseline (10% sessions, 15% programmes) and KES 1,000 payout floor exist as baseline defaults. Dynamic or unapproved tariff adjustments remain inactive pending formal commercial approval. Group F cannot modify financial ledgers. |
| **APP-03** | Adolescent Consent & Minor Safeguarding | Chief Medical Officer / Legal & Compliance | **RESTRICTED** | **Safely Enforced.** Under-13 user registration and independent booking remain blocked platform-wide. Adolescent workflows require dual-custody legal consent when enabled. Paediatric clinical records retain statutory 25-year hold under Kenya Children Act 2022. |
| **APP-04** | Telehealth Video Recording, Storage & Clinical Retention | Data Protection Officer (DPO) | **RESTRICTED / DISABLED BY DEFAULT** | **Opt-Out Default.** Telehealth video recording is strictly disabled by default. Participant recording consent is mandatory per-session. Automated retention sweeps enforce 90-day deletion unless flagged by an active legal/clinical dispute hold. |
| **APP-05** | Architecture & Repository Ratification | Lead Solution Architect & Steering Committee | **RATIFIED & VERIFIED** | **Authoritative.** Modular monolith FastAPI architecture, independent `database/` package, linear Alembic migration tree, Cloudflare R2 object storage abstraction, and Group A foundation worker queues are verified and ratified. |

### 7.2 Test Scenarios & Acceptance Criteria Summary (from Document 16)

| Scenario ID | Test Name | Target Invariant & Assertion | Expected Verification Result |
|---|---|---|---|
| `TC-ADM-01` | Elimination of Superadmin Privilege | Multi-domain queries across 8 operational roles | `platform_admin` querying safeguarding returns 403 Forbidden / 0 rows. Non-authorized mutations blocked. |
| `TC-ADM-02` | Brute-Force Lockout & Reset | Account locks after 5 failures; admin unlock | User locked with HTTP 423; admin unlock clears counter and sets `locked_until = NULL`; logs action. |
| `TC-MOD-01` | Decoupled Practice Suspension | Suspension unpublishes profile but preserves user | `professional_profiles.is_published = False`; `users.account_status == 'active'` preserved. |
| `TC-MOD-02` | Curriculum Hierarchy Preservation | Course takedown leaves modules/lessons intact | `programmes.publication_status = 'suspended'`; modules, lessons, and resources remain untouched. |
| `TC-SUP-01` | Support Ticket Reference & SLA | Collision-resistant format `TICK-YYYYMMDD-XXXX` | 100 concurrent tickets generate unique references with exact priority resolution deadlines. |
| `TC-SUP-02` | Internal Notes Isolation | Messages with `is_internal_note = True` hidden | Staff queries return 2 messages; client queries return exactly 1 message (public only). |
| `TC-SG-01` | Zero-Trust Safeguarding RLS | Non-safeguarding staff receive 0 rows | Queries by `platform_admin` or `support_agent` return 0 rows; `safeguarding_lead` receives full count. |
| `TC-SG-02` | Blind Safeguarding Escalation | Ticket escalated; ID withheld; hold placed | Ticket closed/redacted; agent receives generic success with zero case ID; legal hold applied. |
| `TC-COM-01` | Mandatory Security Non-Opt-Out | DPA Section 43 mandatory notifications locked | Attempt to disable security email returns HTTP 400 `MANDATORY_ALERT_OPT_OUT_PROHIBITED`. |
| `TC-COM-02` | Jittered Exponential Backoff & DLQ | Retry progression across 3 failures to DLQ | Delays follow $30 \times 2^a + \text{jitter}$; terminal exhaustion routes payload to Redis DLQ. |
| `TC-GOV-01` | Legal Hold Override of Erasure | Active hold blocks DSR erasure request | Erasure request status transitions to `rejected` with `LEGAL_HOLD_ACTIVE`; 0 rows deleted. |
| `TC-GOV-02` | SHA-256 Audit Hash Chaining | Tamper-evidence of append-only audit log | Hash chain verifies: $H_i = \text{SHA-256}(H_{i-1} \parallel \dots)$; manual SQL update fails via trigger. |

---

## 8. Features Discovered

| # | Category | Feature | Description | Inputs | Outputs | Error Behavior | Discovered Via |
|---|---|---|---|---|---|---|---|
| 1 | RBAC & Admin | 8 Operational Admin Roles | Granular decomposition of superadmin into 8 bounded roles | JWT bearer token with role claims | Role capabilities granted per authorization matrix | HTTP 403 Forbidden on role mismatch | Doc 01, 14 |
| 2 | RBAC & Admin | Staff Session Revocation | Immediate invalidation of all auth sessions upon staff suspension | User UUID, revocation reason | `auth_sessions.is_revoked = True` | Session lookup fails; HTTP 401 Unauthorized | Doc 01 |
| 3 | RBAC & Admin | Brute-Force Lockout Recovery | Reset failed attempt counter and unlock staff/client accounts | User UUID, verification reference | `failed_login_attempts = 0`, `locked_until = NULL` | HTTP 404 if user not found; HTTP 403 if caller lacks role | Doc 01, 16 |
| 4 | RBAC & Admin | Typed Platform Settings Store | Dynamic key-value config with type casting and secret masking | Setting key, value, type (`string`, `integer`, `boolean`, `json`) | Validated setting row; masked value (`********`) in GET | HTTP 400 Bad Request on type mismatch | Doc 01, 13 |
| 5 | RBAC & Admin | Scheduled System Announcements | Audience-targeted broadcast banners with active interval filters | Announcement type, target audience (`all`, `clients`, `professionals`, `staff`), start/end time | Scheduled banner feed | Inactive or expired banners suppressed from feed | Doc 01, 13 |
| 6 | Moderation | Statutory Credential Vetting | Vetting mental health practitioners against KMPDC, KPA, and KCPA registries | License number, board code, credential documents | Verification record in `credential_verifications` | HTTP 400 if license expired or unverified | Doc 04, 12 |
| 7 | Moderation | Decoupled Practice Authorization | Practice authorization window tied to earliest credential expiry | Expiry timestamp, practice restrictions | Active `professional_authorizations` row | Fails if `expires_at` exceeds credential expiry | Doc 04 |
| 8 | Moderation | Decoupled Account Suspension | Suspending practice unpublishes profile while preserving user identity | Professional UUID, disciplinary reference, reason | Profile unpublished (`is_published = False`), `users.account_status = 'active'` | Directory search excludes profile; bookings frozen | Doc 04, 16 |
| 9 | Moderation | Curriculum-Preserving Takedown | Moderation unpublishing hides marketplace listing while keeping modules/lessons intact | Programme UUID, reason, remediation flag | `programmes.publication_status = 'suspended'` | Underlying modules/lessons remain 100% accessible to enrolled students | Doc 04, 16 |
| 10 | Support | Collision-Resistant Reference Codes | Deterministic reference generation (`TICK-YYYYMMDD-XXXX`, `CMP-YYYYMMDD-XXXX`, `SG-YYYYMMDD-XXXX`) | Current UTC date, crypto random string | Unique string satisfying table unique constraint | Database retry loop on collision | Doc 05, 06 |
| 11 | Support | Tiered Priority SLA Tracking | First-response and resolution countdowns based on ticket priority | Ticket priority (`urgent`, `high`, `medium`, `low`) | Target timestamps; automated breach alerts at 80% SLA | Overdue flag in dashboard; supervisor escalation | Doc 05 |
| 12 | Support | Internal Staff Notes Privacy | Private staff annotations isolated from clients at DB and API layers | Message body, `is_internal_note = True` | Filtered message thread | Non-staff receive 0 internal notes; HTTP 403 if client sets flag | Doc 05, 14 |
| 13 | Complaints | Formal Grievance Investigation | Dispute investigation distinguishing complainant and respondent | Complainant UUID, respondent UUID, category, narrative | `complaints` and `complaint_reviews` dossier | Caller cannot review if personally linked to case | Doc 05 |
| 14 | Complaints | Disciplinary Sanction Issuance | Warning, supervisory order, suspension, or refund recommendation | Complaint UUID, action taken, findings narrative | Sanction logged; refund signal emitted to Group E | Financial ledger mutations delegated to Group E | Doc 05 |
| 15 | Safeguarding | Zero-Trust Database RLS Isolation | PostgreSQL transaction-local RLS air-gapping safeguarding records | `app.current_user_id`, `app.current_role` (local=true) | Rows visible only to `safeguarding_lead` or assigned `safeguarding_officer` | Non-safeguarding staff receive exactly 0 rows | Doc 03, 06, 14 |
| 16 | Safeguarding | Private Evidence Storage in R2 | Presigned upload/download for crisis evidence with SHA-256 digests | File binary, metadata, SHA-256 hash | R2 object storage reference, DB metadata record | File size $\le 0$ or checksum mismatch rejected | Doc 03, 06 |
| 17 | Safeguarding | Blind Escalation Handoff Protocol | Frontline ticket escalation that redacts support narrative and withholds case ID | Ticket UUID, risk level (`immediate_harm`), summary | Original ticket closed/redacted; SG case created | Agent receives generic acknowledgment; zero case ID leaked | Doc 05, 06, 16 |
| 18 | Safeguarding | Immutable Event Ledger | Append-only chronological audit of all safeguarding actions | Case UUID, event type, actor UUID, details JSON | New `safeguarding_events` row | Trigger `fn_prevent_safeguarding_events_mutation()` blocks UPDATE/DELETE | Doc 06 |
| 19 | Safeguarding | Statutory Emergency Referral | External dispatch recording to Childline Kenya 116 / National Police | Case UUID, agency name, statutory citation | Referral event logged; sensitive access recorded | Mandatory within 24 hours under Children Act 2022 | Doc 06 |
| 20 | Communications | Multi-Channel 21-Event Catalogue | Standardized inventory of 21 platform events across 6 domains | Domain event payload, recipient UUID | Multi-channel dispatch (`in_app`, `email`, `sms`, `push`) | Fallback channel invoked on primary failure | Doc 02, 07 |
| 21 | Communications | Hardened Jinja2 Sandboxing | Secure template rendering with variable schema validation | Template code, variable payload | Rendered subject and body frozen in `notifications` | `TemplateVariableMissingError` on missing schema variables | Doc 02, 07 |
| 22 | Communications | Template Version Snapshotting | Incremental versioning preserving historical notification integrity | Template UUID, new subject/body | New row in `notification_template_versions` | Historical notifications never altered | Doc 02, 07 |
| 23 | Communications | Jittered Exponential Backoff | Truncated backoff with random uniform jitter preventing thundering herds | Attempt index $a$, base constant, jitter bound | Scheduled retry timestamp | Delay bounded by $[T_{\text{base}} \times 2^a, T_{\text{base}} \times 2^a + 5.0]$; capped at 1800s | Doc 02, 07 |
| 24 | Communications | Dead-Letter Queue (DLQ) Isolation | Terminal routing of exhausted or fatal notifications to Redis DLQ | Exhausted task payload, failure diagnostic | DLQ stream entry; Prometheus counter incremented | Administrative redrive endpoint available | Doc 02 |
| 25 | Communications | Kenya DPA 2019 Preference Engine | Mandatory non-opt-outable alerts vs. opt-in marketing rules | User preference payload, event category | Channel delivery permission or suppression | Attempt to opt out of security alerts returns HTTP 422 | Doc 02, 07 |
| 26 | Communications | Quiet Hours Suppression & Deferral | Deferring non-critical alerts during user quiet hours (22:00–07:00 EAT) | User timezone, quiet hours window, priority tier | Deferral calculation; scheduled execution at window end | Critical and High priority bypass quiet hours | Doc 02 |
| 27 | Communications | Provider Webhook Ingestion Pipeline | Ingestion of email/SMS delivery receipts with HMAC verification | Webhook POST body, HMAC signature header, timestamp | Updated `notification_deliveries` status (`delivered`, `bounced`) | HTTP 401 on invalid HMAC; HTTP 400 on replay ($> 300\text{s}$) | Doc 02, 12 |
| 28 | Audit & Integrity | Unified Audit Event Ingestion | Universal envelope capturing actor, resource, action, outcome | Audit payload, correlation ID, client IP/UA | Immutable `audit_events` row | Non-zero DB rollback if synchronous audit fails | Doc 08, 12 |
| 29 | Audit & Integrity | SHA-256 Cryptographic Hash Chaining | Blockchain-style forward hash-chaining stored in metadata | Previous row hash, sequence number, canonical event string | Forward hash $H_i$ stored in `_integrity` JSON block | Tamper detection algorithm flags broken hash or sequence gap | Doc 08, 16 |
| 30 | Audit & Integrity | Application-Layer Secret Scrubbing | Recursive sanitization denylist stripping credentials and PII | Metadata dictionary | Sanitized dictionary with `[REDACTED]` tokens | Presigned URLs stripped of query signature tokens | Doc 08 |
| 31 | Sensitive Access | Granular Clinical Access Auditing | Synchronous tracking of access to safeguarding, intake, recordings, certs | Target domain, record UUID, access reason, action type | Synchronous row in `sensitive_access_events` | HTTP 422 if `access_reason` missing or $< 10$ chars | Doc 09 |
| 32 | Sensitive Access | Behavioral Anomaly Detection | Scheduled heuristics detecting bulk scraping, off-hours access, probing | Hourly scan of `sensitive_access_events` | Anomaly alert in `administrative_actions`; rate-limit | Flagged in compliance review digest | Doc 09 |
| 33 | Privacy & DSR | Statutory Privacy Notice Gate | Middleware gate requiring user re-acknowledgement on notice update | Notice version UUID, markdown text | Active notice flag; middleware authorization gate | HTTP 403 `PRIVACY_NOTICE_ACKNOWLEDGEMENT_REQUIRED` | Doc 10 |
| 34 | Privacy & DSR | 30-Day DSR Statutory Countdown | Automated tracking of data subject request resolution deadline | DSR submission timestamp | `deadline_date = requested_at + 30 days` | Daily background task escalates at Day 25, alerts on breach | Doc 10 |
| 35 | Privacy & DSR | Two-Factor Step-Up DSR Verification | Identity challenge required prior to processing access or erasure | DSR UUID, OTP token | `status = 'in_progress'` | Timeout after 72 hours transitions to `rejected` | Doc 10 |
| 36 | Privacy & DSR | Lawful Account Pseudonymization | Erasure workflow scrubbing PII while preserving required ledger/clinical keys | User UUID | Anonymized email, phone NULL, scrubbed profile | Financial obligations and clinical records preserved under law | Doc 10 |
| 37 | Retention & Holds | Legal Retention Hold Subsystem | Freezing automated purges and blocking DSR erasures across 6 hold types | Target user UUID, hold type, justification | Active `data_retention_holds` row (`is_active = True`) | Dual-authorization or compliance officer required to release | Doc 11 |
| 38 | Retention & Holds | Absolute Erasure Invariant Override | Automated pre-check blocking erasure whenever an active hold exists | DSR erasure execution request | Active hold check predicate | Erasure rejected with HTTP 409 and Kenya DPA Sec. 40(3) citation | Doc 11, 16 |
| 39 | Retention & Holds | Harmonized Statutory Schedule | Authoritative matrix establishing retention windows across 8 data domains | Record category, creation timestamp | Scheduled retention expiration date | Cannot be shortened by user request or platform preference | Doc 11 |
| 40 | Retention & Holds | Scheduled Day-90 Video Purge | Nightly background sweep deleting expired telehealth video recordings | Candidate recordings older than 90 days with no active holds | Cloudflare R2 object deletion, metadata tombstoned | Purge bypassed if active clinical complaint or hold attached | Doc 11 |

---

## 9. Edge Cases & Boundary Behaviors

| # | Feature / Boundary | Input / Operational Condition | Observed & Enforced Behavior |
|---|---|---|---|
| 1 | Staff RBAC | `platform_admin` queries `/api/v1/safeguarding/cases` | Blocked at both API layer (HTTP 403 Forbidden) and PostgreSQL RLS engine (evaluates to FALSE; returns 0 rows). |
| 2 | Staff RBAC | Staff member attempts to assign operational roles to themselves | Request rejected with HTTP 403 Forbidden; role mutation requires separate authorized administrator (anti-privilege escalation). |
| 3 | Staff Lockout | User incurs 5 failed logins within 30 minutes, then enters correct password on 6th attempt | System checks `locked_until > NOW()`; authentication rejected with HTTP 423 Locked; correct password is not evaluated. |
| 4 | Staff Lifecycle | Verified professional practice suspended due to expired license; user attempts course login | User logs in successfully; course materials accessible (`account_status == 'active'`); therapist directory profile returns 404. |
| 5 | Credential Vetting | Verifier attempts to issue practice authorization with `expires_at` exceeding practicing license expiry | Validation error raised; authorization rejected with HTTP 400 Bad Request; authorization window cannot exceed earliest license expiry. |
| 6 | Moderation | Course taken down for unsubstantiated clinical claims; enrolled student queries lesson video | Programme marked `'moderation_suspended'`; student receives HTTP 200 OK and streams lesson; public checkout returns 404. |
| 7 | Support Ticketing | Concurrent creation of 100 tickets on same millisecond | Reference generator combines UTC date and cryptographically secure alphanumeric random characters (`TICK-YYYYMMDD-XXXX`); zero collisions. |
| 8 | Support Notes | End-user client invokes `GET /api/v1/support/tickets/{id}/messages` on ticket containing internal notes | Database query applies `WHERE is_internal_note = FALSE`; client receives public messages only; internal note completely hidden. |
| 9 | Support Blind Escalation | Support agent escalates ticket to safeguarding; agent queries case API with ticket ID | Support ticket narrative replaced with `[REDACTED]`; response omits case ID; agent querying safeguarding API receives 403 / 0 rows. |
| 10 | Safeguarding Isolation | Reporting analytics replica (`db_reporting`) queries `safeguarding_cases` table | Database engine aborts immediately with SQLState `42501 (insufficient_privilege)`; explicit `REVOKE ALL` in `roles.sql`. |
| 11 | Safeguarding Events | Compromised database user attempts `UPDATE safeguarding_events SET details = ...` | Database trigger `fn_prevent_safeguarding_events_mutation()` raises exception with ERRCODE `23505`; transaction rolls back. |
| 12 | Safeguarding Evidence | Evidence upload where computed SHA-256 does not match client-declared digest | Ingestion service rejects file registration with HTTP 422 Unprocessable Entity; R2 object unlinked and marked for cleanup. |
| 13 | Notifications | User attempts `PUT /api/v1/notifications/preferences` setting `security.email_enabled = False` | Preference engine rejects request with HTTP 422 Unprocessable Entity (`MANDATORY_ALERT_OPT_OUT_PROHIBITED`); preference remains enabled. |
| 14 | Notifications | Jinja2 template rendering invoked with payload missing schema-required variable | Jinja2 sandbox with `StrictUndefined` raises `TemplateVariableMissingError`; message dispatch aborts; no partial notification sent. |
| 15 | Notifications | SMS dispatch encounters continuous HTTP 504 Gateway Timeout across 5 retries | Worker executes truncated exponential backoff ($15\text{s}, 30\text{s}, 60\text{s}, 120\text{s}, 240\text{s}$); payload routed to DLQ; DB marked `'failed'`. |
| 16 | Notifications | Provider delivery webhook replayed with identical payload 10 minutes later | Webhook deduplication interceptor detects existing key in Redis (`SETNX` returns 0); acknowledges with HTTP 200 OK without mutating DB. |
| 17 | Notifications | Non-critical wellness recommendation triggered at 23:30 EAT for user with quiet hours | Worker evaluates quiet hours (22:00–07:00); calculates delay until 07:00 EAT; reschedules task execution without dropping message. |
| 18 | Audit Logging | Database connection fails during synchronous insertion of administrative audit log | Application transaction rolls back domain mutation (e.g., user suspension); entire operation fails; zero unlogged mutations persist. |
| 19 | Audit Logging | Attacker executes direct SQL `UPDATE` modifying `action` column on row 5 of `audit_events` | Database trigger blocks statement; if bypassed via superuser, subsequent verification routine flags: `Tamper detected at seq 5`. |
| 20 | Sensitive Access | Clinician requests clinical intake response without providing `access_reason` header/field | API dependency rejects request with HTTP 422 Unprocessable Entity; no intake data returned. |
| 21 | Sensitive Access | Presigned R2 download URL requested for credential document | Application extracts storage reference; strips query signature tokens (`?X-Amz-...`); logs bare path in `sensitive_access_events`. |
| 22 | Sensitive Access | Single staff user accesses 25 clinical records within 15 minutes | Velocity anomaly heuristic triggers; compliance alert dispatched; user's temporary download token throttled. |
| 23 | Privacy Notices | New privacy policy version `v2.0` activated while client has active web session | Next authenticated API call intercepted by middleware gate; returns HTTP 403 `PRIVACY_NOTICE_ACKNOWLEDGEMENT_REQUIRED`. |
| 24 | DSR Lifecycle | Data subject submits Right to Erasure request, but active `safeguarding_hold` exists on account | Privacy worker queries `data_retention_holds`; detects active hold; rejects request with HTTP 409 Conflict and citation of Kenya DPA Sec. 40(3). |
| 25 | DSR Lifecycle | Erasure request submitted for user with 0 holds, but active therapy sessions exist within 10 years | Full physical deletion rejected; lawful account pseudonymization executed; clinical records retained in cold storage for statutory period. |
| 26 | Legal Holds | Compliance officer attempts to release retention hold without providing release reason | Check constraint `ck_hold_release_consistency` rejects update; transaction aborts (`is_active = FALSE` requires `released_by` and `released_at`). |
| 27 | Retention Sweep | Nightly purge job identifies 95-day-old session recording associated with active `clinical_complaint` hold | Purge job checks `data_retention_holds`; detects active hold; skips R2 deletion; logs `HOLD_BYPASS_PREVENTED`. |
| 28 | Cross-Domain | Complaint investigation orders full client refund for unrendered clinical session | Complaints officer cannot mutate ledger; emits `RefundRecommendedSignal`; Group E validates balance and executes refund. |

---

## 10. Conclusion and Handoff Readiness
All 17 Group F specification documents have been thoroughly mined, analyzed, and cross-referenced against governing baselines, database models, and Batch 1 closure registers. The requirements R1 through R6, along with all 40 discovered features and 28 edge cases, provide the complete, unalterable baseline required for Group G independent verification and release certification.
