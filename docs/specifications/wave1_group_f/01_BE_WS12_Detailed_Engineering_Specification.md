# BE-WS12: Platform Administration & Operations Detailed Engineering Specification

**Document Reference**: `docs/specifications/wave1_group_f/01_BE_WS12_Detailed_Engineering_Specification.md`  
**Workstream**: BE-WS12 (Administration & Platform Operations)  
**Programme**: PsychHub Phase 6 Backend Engineering — Group F (Platform Administration, Moderation, Support & Safeguarding)  
**Author**: Specialist Engineering Drafter (Agent F_WORKER_M1)  
**Version**: 1.0.0 (Implementation-Ready Engineering Baseline)  
**Date / Timestamp**: 2026-11-10T15:30:00Z  
**Governing Baselines**: Phase 1 Product Definition, Phase 2 Functional Specification, Phase 3 Business Logic & Operational Workflows, Phase 4 Technical Architecture, Phase 5 Database Engineering Baseline (`psychhub_db`), Alembic Migration `031e6e8c762e_initial_schema.py`, PostgreSQL Security Hardening `roles.sql`, Row-Level Security Engine `apply_rls.py`, Transaction Session Scoping `core/session.py`.

---

## 1. Executive Summary & Workstream Objectives

### 1.1 Executive Summary
BE-WS12 defines the core architectural, operational, and security specifications for Platform Administration and Operations across the PsychHub digital mental wellness marketplace and learning management ecosystem. Operating within the Kenyan and East African regulatory landscape—governed by the Kenya Data Protection Act (DPA) 2019, the Kenya Medical Practitioners and Dentists Council (KMPDC), the Kenya Psychological Association (KPA), and the Kenya Counsellors and Psychologists Association (KCPA)—PsychHub processes highly sensitive personal data, regulated mental health practitioner licensing, client support communications, and life-critical safeguarding interventions.

This specification dismantles the anti-pattern of a monolithic, unrestricted "superadmin" privilege. In its place, BE-WS12 establishes a zero-trust, least-privilege administrative architecture comprising eight granular operational roles, transaction-local PostgreSQL Row-Level Security (RLS), tamper-evident operational logging, decoupled practitioner credential lifecycles, and strict zero-trust isolation of clinical safeguarding data from general platform administrators and support personnel.

### 1.2 Core Workstream Objectives
1. **Granular Administrative Least-Privilege RBAC**: Eliminate the monolithic `super_admin` bypass across all operational services and RLS policies. Decompose operational privileges into eight bounded roles with explicit, auditable capabilities.
2. **Staff Account Lifecycle & Session Revocation**: Enforce secure user and staff account status transitions (`pending_verification`, `active`, `suspended`, `deactivated`), brute-force lockout management (`failed_login_attempts >= 5`), and immediate session revocation (`auth_sessions.is_revoked = True`).
3. **Professional Regulatory Vetting & Decoupled Authorization**: Specify rigorous credential verification workflows against Kenyan statutory boards (KPA, KMPDC, KCPA). Guarantee that credential expiry or professional practice suspension unpublishes directory listings while strictly preserving underlying client/learner user accounts.
4. **Curriculum-Preserving Content Moderation**: Implement multi-entity moderation workflows (`programmes`, `lessons`, `resources`, `profiles`). Guarantee that marketplace takedowns and unpublishing preserve full curriculum hierarchies (`modules`, `lessons`, `resources`) for audit, legal defense, and learner continuity.
5. **Tiered Support Ticketing & SLA Escalation**: Deliver multi-channel ticket ingestion with automated reference code generation, internal staff note isolation (`is_internal_note = True`), and priority-based SLA countdowns with automated breach escalation.
6. **Formal Complaints & Disciplinary Investigation**: Provide an evidence-backed dispute resolution lifecycle distinguishing complainants and respondents, formal investigative reviews, and enforceable administrative sanctions.
7. **Zero-Trust Safeguarding Isolation**: Architect an air-gapped safeguarding operations model utilizing PostgreSQL transaction-local RLS (`app.current_user_id`, `app.current_role`) and Cloudflare R2 private evidence storage. General administrators, customer support agents, and reporting users receive zero rows. Implement a blind escalation handoff protocol from support and complaints into safeguarding.
8. **Dynamic Configuration & System Announcements**: Deliver a typed platform configuration store (`string`, `integer`, `boolean`, `json`) with automated secret masking, paired with targeted, schedule-driven system broadcast banners.

---

## 2. Architectural Boundaries & Modular Monolith Layout

### 2.1 Monolith Placement & Directory Structure
BE-WS12 executes as a modular domain package within the PsychHub FastAPI application monolith. It directly imports the authoritative Phase 5 `psychhub_db` package without creating redundant schemas, duplicating ORM models, or spinning up external microservices.

```
backend/
├── app/
│   ├── api/
│   │   ├── v1/
│   │   │   ├── admin/
│   │   │   │   ├── users.py              # User status, RBAC assignments, lockout reset
│   │   │   │   ├── professionals.py      # Application vetting & credential verification
│   │   │   │   ├── moderation.py         # Content moderation & curriculum takedowns
│   │   │   │   ├── complaints.py         # Formal complaints & disciplinary reviews
│   │   │   │   ├── settings.py           # Platform settings & announcements
│   │   │   │   └── audit_logs.py         # Administrative action log inspection
│   │   │   ├── support/
│   │   │   │   ├── tickets.py            # Support ticket CRUD, assignment & SLA triage
│   │   │   │   └── messages.py           # Public conversation replies & internal staff notes
│   │   │   └── safeguarding/
│   │   │       ├── cases.py              # Confidential case creation & triage (RLS isolated)
│   │   │       ├── assignments.py        # Case officer delegation
│   │   │       ├── events.py             # Append-only chronological case log
│   │   │       └── evidence.py           # Private R2 evidence registration (SHA-256)
│   ├── core/
│   │   ├── dependencies.py               # get_db, get_current_user, require_role
│   │   ├── errors.py                     # RFC 7807 operational problem details
│   │   └── permissions.py                # Least-privilege role verification guards
│   ├── services/
│   │   ├── admin_user_service.py         # Staff lifecycle, session killswitch, lockout logic
│   │   ├── professional_vetting_service.py # Credential verification & authorization engine
│   │   ├── moderation_service.py         # Multi-entity moderation & takedown engine
│   │   ├── support_service.py            # Support ticket SLA calculator & assignment
│   │   ├── complaints_service.py         # Formal dispute investigation & sanction engine
│   │   ├── safeguarding_service.py       # Zero-trust safeguarding workflow & hold triggers
│   │   └── platform_settings_service.py  # Typed config caching & secret redaction
│   └── schemas/
│       ├── admin_user_schemas.py
│       ├── professional_vetting_schemas.py
│       ├── moderation_schemas.py
│       ├── support_schemas.py
│       ├── complaints_schemas.py
│       ├── safeguarding_schemas.py
│       └── platform_settings_schemas.py
```

### 2.2 Database Integration & RLS Context Propagation
BE-WS12 operates over SQLAlchemy 2.x asynchronous database sessions. When executing queries within request lifecycles, database sessions acquire a transaction-local context via PostgreSQL `set_config` wrapped by `set_transaction_rls_context` (`core/session.py`):

```python
# Transaction-local RLS Context Setting (Zero Connection Pool Leakage)
await session.execute(
    text("SELECT set_config('app.current_user_id', :user_id, true)"),
    {"user_id": str(current_user.id)}
)
await session.execute(
    text("SELECT set_config('app.current_role', :role_name, true)"),
    {"role_name": current_user_role}
)
```
Setting `is_local = true` guarantees that the configuration parameters are strictly bounded to the active database transaction. When the connection is committed, rolled back, or returned to the SQLAlchemy pool, the session variables are automatically cleared, preventing cross-tenant or cross-role security context pollution.

---

## 3. Granular Administrative RBAC (8 Operational Roles)

### 3.1 Deprecation of the Superadmin Monolith
The legacy `super_admin` role violates the principle of least privilege, GDPR/DPA data minimization, and clinical confidentiality. In Phase 6, `super_admin` is completely eliminated from the administrative authorization matrix. Platform capabilities are partitioned into eight distinct, mutually bounded operational roles.

### 3.2 Granular Operational Roles & Responsibilities

| Role Identifier | Display Name | Operational Mandate | Permitted Capabilities | Prohibited Capabilities (Strictly Enforced) |
|---|---|---|---|---|
| `platform_admin` | Platform Administrator | System health, staff account provisioning, configuration & system broadcasts. | Manage user status (`suspend`, `activate`); reset lockouts; assign non-safeguarding staff roles; manage `platform_settings`; publish `announcements`; view `administrative_actions`. | **CANNOT** view clinical records, patient intake data, or safeguarding cases/evidence. **CANNOT** verify professional credentials or modify financial ledgers. |
| `compliance_officer` | Regulatory Compliance Officer | Legal compliance, statutory audits, regulatory reporting, and legal hold administration. | Oversee formal complaints; view user status history; inspect operational and sensitive access logs; trigger statutory retention holds; manage DSR reviews. | **CANNOT** access raw safeguarding clinical evidence. **CANNOT** mutate financial ledgers or unpublish marketplace programmes without moderation review. |
| `credential_verifier` | Credential Verification Specialist | Professional practitioner onboarding, identity validation, and statutory registry checks. | Access `professional_applications`; verify licenses against KPA/KMPDC/KCPA registries; issue and renew `professional_authorizations`; attach verification notes. | **CANNOT** access general client support tickets, complaints, or safeguarding cases. **CANNOT** mutate platform settings or user credentials. |
| `content_moderator` | Content Moderation Specialist | Educational resource review, course quality enforcement, and marketplace moderation. | Review flagged `programmes`, `lessons`, `resources`, and `profiles`; issue content warnings; execute course suspensions (`publication_status = 'suspended'`). | **CANNOT** view client personal details, therapy bookings, support tickets, or safeguarding data. **CANNOT** permanently delete curriculum structures. |
| `support_agent` | Customer Support Agent | User troubleshooting, general customer service, and technical problem resolution. | Triage, assign, and respond to `support_tickets`; author internal staff notes (`is_internal_note = True`); execute blind escalation to safeguarding. | **CANNOT** access safeguarding cases once escalated. **CANNOT** view complaints against professionals. **CANNOT** modify platform settings or user roles. |
| `complaints_officer` | Complaints & Ethics Officer | Investigation of formal grievances, practitioner misconduct, and client disputes. | Manage `complaints` and `complaint_reviews`; interview parties; recommend practice suspensions; issue warning sanctions; execute blind escalation to safeguarding. | **CANNOT** access safeguarding cases. **CANNOT** directly alter financial ledgers (must issue refund recommendations to Group E). |
| `safeguarding_lead` | Designated Safeguarding Lead (DSL) | Executive oversight of life safety, crisis interventions, and mandatory child/adult safeguarding. | Global visibility over all `safeguarding_cases`, `evidence`, and `events`; assign safeguarding officers; notify Kenyan statutory authorities (Police, CPS); trigger legal holds. | **CANNOT** modify platform settings or user passwords. Operates under strict transaction-local RLS isolation. |
| `safeguarding_officer` | Designated Safeguarding Officer (DSO) | Case-level crisis intervention, clinical risk assessment, and protective action planning. | Access, document, and manage ONLY safeguarding cases actively assigned via `safeguarding_assignments`; upload evidence to private R2 storage. | **CANNOT** view unassigned safeguarding cases. **CANNOT** access general support tickets, complaints, or platform settings. |

---

## 4. Staff Account Lifecycle & Security Management

### 4.1 Account Status Mutations
The user account lifecycle is governed by the `account_status` column in the `users` table and recorded in the append-only `account_status_history` table.

```
       [ pending_verification ]
                  │
                  ▼ email_or_phone_verified
             [ active ] ◄─────────────────────────┐
                  │                               │
       ┌──────────┴──────────┐                    │ reactivate_account
       ▼                     ▼                    │
 [ suspended ]         [ deactivated ] ───────────┘
```

#### Status Transition Rules
1. **`pending_verification` -> `active`**: Triggered automatically upon verification of primary communication channel (email or SMS token).
2. **`active` -> `suspended`**: Triggered by a `platform_admin` (or automatically via security breach threshold). Suspends platform access immediately.
   - *Side Effect*: All active auth sessions in `auth_sessions` are revoked immediately (`is_revoked = True, revoked_at = now(), revocation_reason = 'Administrative account suspension'`).
   - *Decoupled Invariant*: If the user is a verified professional, their directory profile is unpublished, but their personal learning and client records remain preserved.
3. **`active` / `suspended` -> `deactivated`**: Soft-deletion triggered at user request or platform termination.
   - *Precondition Check*: The system verifies that NO active legal or safeguarding retention hold exists in `data_retention_holds` for this user.
   - *Side Effect*: All sessions revoked; directory listings withdrawn; ongoing recurring subscriptions cancelled via Group E signal.
4. **`suspended` -> `active`**: Reactivation by `platform_admin` requiring explicit justification logged in `account_status_history` and `administrative_actions`.

### 4.2 Brute-Force Lockout & Account Unlocking
To defend against credential stuffing and brute-force attacks:
- The `users` model maintains `failed_login_attempts` (`INTEGER`) and `locked_until` (`TIMESTAMPTZ`).
- Upon 5 consecutive failed authentication attempts, the auth service sets `locked_until = now() + INTERVAL '30 minutes'` and increments `failed_login_attempts`.
- While `locked_until > now()`, all authentication requests are rejected with HTTP 423 Locked.
- **Administrative Unlock Workflow**:
  - A `platform_admin` can manually unlock an account via `POST /api/v1/admin/users/{user_id}/unlock`.
  - The service atomically executes:
    ```sql
    UPDATE users
    SET failed_login_attempts = 0,
        locked_until = NULL,
        updated_at = NOW()
    WHERE id = :user_id;
    ```
  - An entry is immediately recorded in `administrative_actions`:
    - `action_type = 'unlock_user_account'`
    - `target_type = 'user'`
    - `target_id = user_id`
    - `description = 'Administrative lockout reset following identity verification'`

### 4.3 Operational Action Logging (`administrative_actions`)
All administrative mutations across users, settings, and workflows must insert an immutable operational log in `administrative_actions`:
- `id`: Unique UUID.
- `admin_user_id`: UUID of acting staff member.
- `action_type`: Structured verb (`suspend_user`, `unlock_user`, `assign_role`, `update_setting`, `takedown_programme`).
- `target_type`: Target entity domain (`user`, `programme`, `setting`, `complaint`).
- `target_id`: Primary key of the target entity.
- `description`: Human-readable justification.
- `metadata_json`: JSON string capturing state diffs (e.g., `{"old_status": "active", "new_status": "suspended", "reason": "Terms breach"}`).
- `performed_at`: UTC timestamp.

---

## 5. Platform Settings & System Announcements Engine

### 5.1 Typed Platform Settings Store
The `platform_settings` table provides a dynamic configuration store for operational parameters (e.g., SLA timers, feature flags, maintenance modes, upload thresholds) without requiring application redeployments.

#### Schema & Constraints
- `setting_key`: `VARCHAR(128)`, Unique, indexed. Hierarchical dot-notation naming (e.g., `support.sla.urgent_response_hours`, `safeguarding.auto_hold.enabled`).
- `setting_value`: `TEXT`. Raw serialized value.
- `setting_type`: `VARCHAR(16)`, Check constraint `IN ('string', 'integer', 'boolean', 'json')`.
- `description`: `TEXT`. Documentation of configuration behavior.
- `is_sensitive`: `BOOLEAN`, Default `False`. Indicates credentials, webhook secrets, or private keys.
- `updated_by_user_id`: Foreign key to `users.id`.
- `updated_at`: UTC timestamp.

#### Type Casting & Validation Matrix
```python
def validate_and_cast_setting(key: str, raw_value: str, setting_type: str) -> Any:
    try:
        if setting_type == "string":
            return str(raw_value)
        elif setting_type == "integer":
            return int(raw_value)
        elif setting_type == "boolean":
            lower_val = raw_value.strip().lower()
            if lower_val in ("true", "1", "yes", "t"):
                return True
            elif lower_val in ("false", "0", "no", "f"):
                return False
            raise ValueError(f"Invalid boolean literal: {raw_value}")
        elif setting_type == "json":
            return json.loads(raw_value)
        else:
            raise ValueError(f"Unsupported setting type: {setting_type}")
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail=f"Value '{raw_value}' cannot be cast to type '{setting_type}': {str(exc)}"
        )
```

#### Secret Masking & Redaction Rules
When `platform_settings` are retrieved via `GET /api/v1/admin/settings`:
1. If `is_sensitive == True`, the `setting_value` field in the response is redacted to `"********"`.
2. When logging setting mutations in `administrative_actions`, sensitive values are omitted from `metadata_json` or recorded as `{"is_sensitive": true, "checksum": sha256(val)}`.

### 5.2 System Announcements Engine
The `announcements` table manages global and targeted banner alerts displayed across client web and mobile interfaces.

#### Scheduling & Audience Segmentation
- `announcement_type`: Check constraint `IN ('info', 'warning', 'maintenance', 'feature')`. Governs visual banner styling.
- `target_audience`: Check constraint `IN ('all', 'professionals', 'clients', 'staff')`. Enforces audience segmentation in client feeds.
- `is_active`: Boolean killswitch. If `False`, immediately suppressed from client retrieval.
- `starts_at` & `ends_at`: Time validity interval.
  - Active Query Predicate:
    ```sql
    WHERE is_active = TRUE
      AND starts_at <= NOW()
      AND (ends_at IS NULL OR ends_at > NOW())
      AND (target_audience = 'all' OR target_audience = :user_cohort)
    ORDER BY starts_at DESC;
    ```

---

## 6. Detailed Component Breakdown & Functional Capabilities

### 6.1 Component 1: Administrative User & Staff Management
- **Primary Function**: Staff identity administration, role binding, credential state transitions, session revocations.
- **Key Entities**: `users`, `roles`, `user_roles`, `account_status_history`, `auth_sessions`, `administrative_actions`.
- **Authorization Guard**: Requires `platform_admin`.

### 6.2 Component 2: Professional Vetting & Regulatory Credential Verification
- **Primary Function**: Practitioner intake validation, statutory regulatory board credential checks (KPA, KMPDC, KCPA), practice authorization issuance, and decoupled suspension.
- **Key Entities**: `professional_categories`, `professional_profiles`, `professional_applications`, `application_reviews`, `professional_credentials`, `credential_documents`, `credential_verifications`, `professional_authorizations`.
- **Authorization Guard**: Requires `credential_verifier` or `compliance_officer`.

### 6.3 Component 3: Programme & Curriculum Content Moderation
- **Primary Function**: Review of flagged community and marketplace content, pre-publication curriculum validation, non-destructive marketplace suspension preserving module/lesson hierarchies.
- **Key Entities**: `moderation_cases`, `moderation_actions`, `programmes`, `programme_modules`, `module_lessons`, `publication_history`.
- **Authorization Guard**: Requires `content_moderator`.

### 6.4 Component 4: Multi-Channel Support Ticket & SLA Tracking
- **Primary Function**: Ingestion of customer inquiries, ticket assignment, private staff notes (`is_internal_note = True`), SLA countdown calculation, priority-based automated escalation, and blind safeguarding transfer.
- **Key Entities**: `support_tickets`, `ticket_messages`, `ticket_assignments`.
- **Authorization Guard**: Requires `support_agent`.

### 6.5 Component 5: Formal Complaints & Disciplinary Investigation
- **Primary Function**: Investigation of client-practitioner grievances, dispute arbitration, interview documentation, sanction recording, and professional suspension referrals.
- **Key Entities**: `complaints`, `complaint_reviews`, `professional_authorizations`.
- **Authorization Guard**: Requires `complaints_officer` or `compliance_officer`.

### 6.6 Component 6: Isolated Safeguarding Operations
- **Primary Function**: Confidential intake of imminent self-harm, child protection, or vulnerability incidents; DSO assignment; private R2 evidence tracking; immutable timeline logging; automatic legal hold triggering.
- **Key Entities**: `safeguarding_cases`, `safeguarding_assignments`, `safeguarding_evidence`, `safeguarding_events`, `data_retention_holds`.
- **Authorization Guard**: Strictly restricted via PostgreSQL RLS to `safeguarding_lead` or assigned `safeguarding_officer`.

### 6.7 Component 7: Platform Settings & Announcements Engine
- **Primary Function**: Dynamic typed configuration key-value storage with secret redaction, and audience-targeted broadcast banner scheduling.
- **Key Entities**: `platform_settings`, `announcements`.
- **Authorization Guard**: Requires `platform_admin`.

### 6.8 Component 8: Operational Audit Logging
- **Primary Function**: Mandatory, immutable operational recording of all staff mutations and administrative events.
- **Key Entities**: `administrative_actions`.
- **Authorization Guard**: System-wide automatic insertion; read-only access for `platform_admin` and `compliance_officer`.

---

## 7. Exhaustive Database Entity Mapping to Phase 5 Baseline

All 14 Domain 6 models are implemented in `database/src/psychhub_db/models/administration/__init__.py` and migrated in Alembic revision `031e6e8c762e_initial_schema.py`. No schema alterations or migrations are required for Wave 1.

| Model Class | Physical Table Name | Primary Key | Critical Foreign Keys | Key Constraints & Indexes | RLS Policy Status |
|---|---|---|---|---|---|
| `SafeguardingCase` | `safeguarding_cases` | `id` (UUID) | `affected_user_id` -> `users.id`, `reporter_user_id` -> `users.id` | Unique `case_reference`; Checks: `risk_level`, `status`; Indexes: `status`, `affected_user_id` | **FORCED RLS** (`p_safeguarding_cases_access`) |
| `SafeguardingAssignment` | `safeguarding_assignments` | `id` (UUID) | `case_id` -> `safeguarding_cases.id`, `officer_user_id` -> `users.id`, `assigned_by_user_id` -> `users.id` | Unique `uq_sg_assign_case_officer` on `(case_id, officer_user_id)` | Bound to parent case RLS |
| `SafeguardingEvidence` | `safeguarding_evidence` | `id` (UUID) | `case_id` -> `safeguarding_cases.id`, `uploaded_by_user_id` -> `users.id` | Check: `file_size_bytes > 0`; `sha256_checksum` (64 chars) | **FORCED RLS** (`p_safeguarding_evidence_access`) |
| `SafeguardingEvent` | `safeguarding_events` | `id` (UUID) | `case_id` -> `safeguarding_cases.id`, `actor_user_id` -> `users.id` | Append-only; index on `(case_id, occurred_at)` | Bound to parent case RLS |
| `SupportTicket` | `support_tickets` | `id` (UUID) | `reporter_user_id` -> `users.id` | Unique `ticket_reference`; Checks: `priority`, `status`; Indexes: `(reporter, status)`, `(status, priority)` | Application Layer + RBAC Filter |
| `TicketMessage` | `ticket_messages` | `id` (UUID) | `ticket_id` -> `support_tickets.id`, `sender_user_id` -> `users.id` | Filter on `is_internal_note = False` for non-staff | Application Layer Staff Isolation |
| `TicketAssignment` | `ticket_assignments` | `id` (UUID) | `ticket_id` -> `support_tickets.id`, `agent_user_id` -> `users.id` | Index on `(ticket_id, is_active)` | Application Layer RBAC Filter |
| `Complaint` | `complaints` | `id` (UUID) | `complainant_user_id` -> `users.id`, `respondent_user_id` -> `users.id` | Unique `complaint_reference`; Check: `status`; Index: `respondent_user_id` | Application Layer Complaints Guard |
| `ComplaintReview` | `complaint_reviews` | `id` (UUID) | `complaint_id` -> `complaints.id`, `reviewer_user_id` -> `users.id` | Index on `(complaint_id, reviewed_at)` | Application Layer Complaints Guard |
| `ModerationCase` | `moderation_cases` | `id` (UUID) | `reported_by_user_id` -> `users.id` | Unique `case_reference`; Checks: `content_type`, `status`; Index: `(content_type, content_id)` | Application Layer Moderator Guard |
| `ModerationAction` | `moderation_actions` | `id` (UUID) | `case_id` -> `moderation_cases.id`, `moderator_user_id` -> `users.id` | Check: `action_type` IN (`approve`, `reject`, `unpublish`, `warn`, `escalate`) | Application Layer Moderator Guard |
| `PlatformSetting` | `platform_settings` | `id` (UUID) | `updated_by_user_id` -> `users.id` | Unique `setting_key`; Check: `setting_type` IN (`string`, `integer`, `boolean`, `json`) | Admin Only + Redaction Guard |
| `Announcement` | `announcements` | `id` (UUID) | `created_by_user_id` -> `users.id` | Checks: `announcement_type`, `target_audience`; Index: `(is_active, starts_at, ends_at)` | Public Feeds + Audience Filter |
| `AdministrativeAction` | `administrative_actions` | `id` (UUID) | `admin_user_id` -> `users.id` | Indexes: `admin_user_id`, `(target_type, target_id)`; Append-only audit | Read-only Admin / Compliance |

---

## 8. Operational Error Handling, Fault Tolerance & Logging

### 8.1 RFC 7807 Problem Details Standard
All BE-WS12 administrative endpoints return errors conforming to the RFC 7807 Problem Details specification:

```json
{
  "type": "https://api.psychhub.ke/v1/errors/ERR_RBAC_FORBIDDEN",
  "title": "Administrative Action Denied",
  "status": 403,
  "detail": "Role 'platform_admin' is strictly prohibited from accessing confidential safeguarding cases.",
  "instance": "/api/v1/safeguarding/cases/9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
  "code": "ERR_SAFEGUARDING_ISOLATION_VIOLATION",
  "timestamp": "2026-11-10T15:30:00Z"
}
```

### 8.2 Operational Error Code Catalog

| Error Code | HTTP Status | Trigger Condition | Remediation Guidance |
|---|---|---|---|
| `ERR_RBAC_FORBIDDEN` | 403 Forbidden | User role lacks required capability. | Verify role assignment in `user_roles`. |
| `ERR_SAFEGUARDING_ACCESS_DENIED` | 403 Forbidden | Non-safeguarding staff attempts to query safeguarding endpoints. | Action blocked by zero-trust isolation policy. |
| `ERR_ACCOUNT_LOCKED` | 423 Locked | Exceeded maximum failed login attempts (`failed_login_attempts >= 5`). | Wait for cooldown or request admin unlock. |
| `ERR_INVALID_STATUS_TRANSITION` | 400 Bad Request | Requested account, ticket, or case status mutation violates state machine. | Inspect permissible transition pathways in state machine documentation. |
| `ERR_UNVERIFIED_CREDENTIALS` | 400 Bad Request | Attempting to issue practice authorization without verified credentials. | Verify all statutory licenses via registry lookup prior to authorization. |
| `ERR_ACTIVE_HOLD_BLOCKS_ERASURE` | 409 Conflict | DSR erasure requested while user is subject to active `safeguarding_hold`. | Erasure legally blocked under Kenya DPA Section 40 & Children Act. |
| `ERR_DUPLICATE_ASSIGNMENT` | 409 Conflict | Officer already assigned to safeguarding case (`uq_sg_assign_case_officer`). | Verify existing assignments before issuing duplicate assignment. |
| `ERR_SETTING_TYPE_MISMATCH` | 400 Bad Request | Provided setting value does not cast to declared `setting_type`. | Correct syntax or type definition. |

### 8.3 Transaction Rollback & State Atomicity Guarantees
1. **Multi-Table Mutation Transactions**: Workflows mutating multiple entities (e.g., suspending a professional profile, unpublishing their courses, and logging the administrative action) execute within a single atomic SQLAlchemy transaction block. If any step fails, the entire transaction rolls back cleanly.
2. **Idempotency Headers**: Administrative write requests (e.g., status mutations, role assignments, payouts) support the `Idempotency-Key: <UUID>` header, cached in Redis for 120 seconds to prevent double-submission on network retries.

---

## 9. Cross-Group Dependencies & Architectural Contracts

### 9.1 Upstream Dependencies (Group A Foundation)
- **FastAPI Lifecycle & Dependency Injection**: Consumes `get_db` session factory, `get_current_user`, and authentication principal contracts.
- **PostgreSQL RLS Context Propagation**: Utilizes Group A's `set_transaction_rls_context` session manager to set `app.current_user_id` and `app.current_role`.
- **Cloudflare R2 Storage Abstraction**: Uses Group A's storage interface to generate presigned upload URLs for credential documents and safeguarding evidence. PostgreSQL stores only `storage_ref`, `mime_type`, `file_size_bytes`, and `sha256_checksum`.
- **Unified Domain Event Envelope**: Emits domain events (`SafeguardingCaseOpenedEvent`, `ProfessionalSuspendedEvent`, `ProgrammeModerationTakedownEvent`) following Group A's standard envelope format.

### 9.2 Downstream & Lateral Dependencies

#### Group B: Identity, Access & Professionals
- **Staff Provisioning**: Group F provides role management (`user_roles`) and status controls (`account_status_history`) for Group B identity accounts.
- **Professional Verification**: Group F reviews `professional_applications` and verifies `professional_credentials`, setting `professional_authorizations` which enables Group B to mark `professional_profiles.is_published = True`.

#### Group C: Marketplace & Educational Programmes
- **Content Moderation**: Group F monitors and reviews programmes published via Group C. On takedown, Group F mutates `programmes.publication_status = 'suspended'` and logs `publication_history`, while leaving Group C's curriculum hierarchy intact.

#### Group D: Client Engagement, Bookings & Clinical Boundaries
- **Practice Suspension Enforcement**: When Group F suspends a practitioner's authorization, Group D's booking engine blocks new client appointment bookings.
- **Clinical Intake Isolation**: Group F administrators are barred from viewing clinical intake notes owned by Group D.

#### Group E: Financial Processing & Ledgers
- **Commercial Dispute Resolution**: When a complaint investigation orders a financial remedy, Group F emits a `RefundRecommendedSignal` containing `complaint_id`, `client_id`, `amount`, and `currency`. Group E executes the double-entry ledger adjustment and M-Pesa refund.
- **Payout Withholding**: When a professional is suspended for ethics breaches, Group F signals Group E to hold pending balance disbursements.

---

## 10. Verification Criteria & Acceptance Testing Matrix

| Test Suite / Target | Verification Command | Expected Passing Invariant |
|---|---|---|
| RLS Safeguarding Isolation | `pytest database/tests/security/test_rls_isolation.py` | Query as `platform_admin` or `support_agent` returns 0 rows. Query as assigned `safeguarding_officer` returns exactly matching cases. |
| Professional Vetting & Decoupled Account | `pytest database/tests/e2e/test_workflow_02_professional_verification.py` | Nominal onboarding succeeds. License expiry unpublishes profile while `users.account_status` remains strictly `'active'`. |
| Safeguarding Legal Hold & DSR Erasure Block | `pytest database/tests/e2e/test_workflow_12_13_safeguarding_dsr_holds.py` | Opening high-risk safeguarding incident triggers active `safeguarding_hold`. Subsequent DSR erasure request is rejected. |
| Staff Multi-Role Assignment & RBAC | `pytest database/tests/e2e/test_workflow_01_registration_rbac.py` | Multi-role assignment functions; duplicate role assignment triggers 409 Conflict. |
| Curriculum Hierarchy Preservation on Moderation | `pytest database/tests/e2e/test_workflow_03_programme_hierarchy.py` | Course suspension sets `publication_status = 'suspended'`. Underlying modules and lessons remain fully intact. |
