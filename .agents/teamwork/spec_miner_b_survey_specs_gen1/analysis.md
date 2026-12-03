# Group B Survey Specification Mining & Contract Mapping Report

**Document Reference:** `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_b_survey_specs_gen1\analysis.md`  
**Authoring Specialist:** `spec_miner_b_survey_specs_gen1` (Specification Miner & Group B Domain Expert)  
**Reporting To:** Agent B00 (Group Lead and Domain Architect)  
**Programme:** PsychHub Phase 6 Backend Engineering Programme — Batch 1  
**Target Domain:** Group B (Identity, Authentication, Roles, Professional Onboarding, Verification, Profiles & Services)  
**Status:** Comprehensive Authoritative Specification Analysis & Implementation Architecture Mapping  
**Timestamp:** 2026-11-10T21:50:00Z  

---

## 1. Executive Summary & Programme Mandate

This report delivers the authoritative specification mining and cross-group contract synthesis for **Group B (Identity and Professional Management)** under Phase 6 Batch 1. Operating under the mandate set forth in `ORIGINAL_REQUEST.md` and the Phase 6 Wave 1 specification packages, this document establishes the definitive engineering baseline for coordinating and guiding specialist workers **B01 through B07**.

The analysis is grounded in an exhaustive line-by-line examination of:
1. `docs/specifications/wave1/group_b/`: All 15 specification files (`01` through `15`) and `GROUP_B_CONSOLIDATED_SPECIFICATION_PACKAGE.md`.
2. `docs/specifications/wave1_group_a/`: Shared contract specifications (`shared_contract_catalogue.md`, `group_b_f_dependency_and_integration_guide.md`, `security_foundation_specification.md`, `api_and_dependency_architecture.md`).
3. The existing independent database package: `database/src/psychhub_db/models/identity/__init__.py`, `database/src/psychhub_db/models/professionals/__init__.py`, and Alembic migration `031e6e8c762e_initial_schema.py`.

### 1.1 Core Architectural Invariants
Across all governing documents, Group B strictly enforces the following nine inviolable architectural principles:
1. **Single Central Identity Root with Multi-Role Possession:** A physical individual possesses exactly one record in `users` and one record in `user_profiles`. Distinct capabilities (`client`, `professional`, `compliance_officer`, `moderator`) are conferred exclusively via associations in `user_roles`. Multi-role users authenticate once and operate with the union of their assigned permissions.
2. **The Zero-Trust Credential Invariant (Account $\ne$ Authorization):** An active account (`users.account_status = 'active'`) confers baseline client/learner privileges only. Professional practice privileges require an independent, approved `ProfessionalAuthorization` issued by authorized compliance personnel and the assignment of the `professional` role.
3. **Decoupled Identity and Authorization Lifecycle:** Suspending, revoking, or expiring a professional's practice authorization NEVER mutates `users.account_status` to suspended or deactivated. The human practitioner maintains uninterrupted access to their personal therapy records, enrolled educational programmes, and past accounting receipts.
4. **Zero-Binary Relational Storage:** The PostgreSQL database stores zero binary assets (`BYTEA` is strictly prohibited). All practitioner credential artifacts (degrees, practicing licenses, malpractice policies) and profile avatar photos reside exclusively in private Cloudflare R2 object storage. PostgreSQL stores only metadata (`storage_ref`, `sha256_checksum`, `file_size_bytes`, `mime_type`).
5. **Mandatory Sensitive Access Logging:** Every inspection or download of a private credential document triggers a synchronous insert into `sensitive_access_events` with `target_data_domain = 'credential_document'`, a mandatory $\ge 10$-character reason, and complete cryptographic sanitization of presigned HMAC signature query tokens.
6. **The 3-Factor Directory Visibility Conjunction:** A practitioner profile appears in public search directories if and only if:
   $$\text{Visible} \iff (\text{authorization\_status} = \text{'authorized'}\ \land\ \text{expires\_at} > \text{now}()\ \land\ \text{is\_published} = \text{True}\ \land\ \text{active\_services} \ge 1)$$
7. **Strict Clinical Relationship Anti-Scope Boundary:** Browsing a directory profile, viewing services, or purchasing a marketplace course **NEVER** creates a `ClientProfessionalRelationship` or any clinical duty of care. Clinical relationships exist exclusively when initiated via formal Group D teleconsultation intake and booking workflows.
8. **Age-Aware Boundaries & Zero Guardian Module Invariant:** Individuals under 13 years of age ($< 13$) are strictly barred from registration. No guardian accounts, guardian dashboards, or guardian-management modules exist in PsychHub. Adolescents aged 13–17 are flagged for specialized safeguarding policies without altering central identity structure.
9. **Zero Database Schema Migrations in Wave 1:** All implementations must operate against the existing Phase 5 database models and schema without introducing new tables, alter-column migrations, or competing database abstractions.

---

## 2. Inventory of Source Specifications Examined

| Spec File | Size | Title & Focus Area | Key Entities & Interfaces Covered |
|---|---|---|---|
| `GROUP_B_CONSOLIDATED_SPECIFICATION_PACKAGE.md` | 10.6 KB | Master Consolidated Domain Specification Package | Executive architecture, 7 core invariants, deliverable navigation |
| `01_BE_WS02_Identity_Authentication_Authorization_Specification.md` | 22.4 KB | BE-WS02 Detailed Engineering Specification | Registration, Argon2id, Sessions, Dual-Expiry, Lockouts, RBAC, RLS |
| `02_BE_WS03_Professional_Onboarding_Verification_Specification.md` | 67.1 KB | BE-WS03 Detailed Engineering Specification | Onboarding FSM, R2 Uploads, Reviewer Claim, Primary-Source Verification, Decoupled Auth |
| `03_BE_WS04_Professional_Profiles_Services_Specification.md` | 31.3 KB | BE-WS04 Detailed Engineering Specification | Profile Store, 3-Factor Visibility, Search Engine, Services, Pricing, Vanity Slugs |
| `04_Identity_and_Role_Architecture_Diagram.md` | 22.1 KB | Identity & Role Architecture Diagram | Single Identity Anchor, ERD, Multi-Role Possession, RLS Context |
| `05_Authentication_and_Session_Lifecycle_Diagram.md` | 24.1 KB | Authentication & Session Lifecycle Diagram | Login sequence, Dual-Expiry FSM, Rate limiting, Revocation flows |
| `06_Professional_Application_Lifecycle_Diagram.md` | 10.7 KB | Professional Application Lifecycle Diagram | Vetting FSM, Reviewer States, Authorization States, Decoupled Lifecycle |
| `07_Credential_Verification_Workflow.md` | 11.4 KB | Credential Verification Workflow | Primary-Source Verification, Presigned URLs, Sensitive Access Logging |
| `08_Professional_Authorization_Matrix.md` | 10.8 KB | Professional Authorization Matrix | Category Credential Matrix, Statutory Boards, Practice Restrictions |
| `09_Profile_and_Service_Data_API_Contract.md` | 29.8 KB | Profile & Service Data/API Contract | Pydantic v2 DTOs, Price Guardrails, Slug Routing, Commission Sync |
| `10_Authorization_and_Access_Control_Matrix.md` | 18.9 KB | Authorization & Access Control Matrix | 11 System Roles, Granular Permissions, Route Guards, RLS Policies |
| `11_API_Endpoint_Catalogue.md` | 13.4 KB | Master API Endpoint Catalogue | OpenAPI 3.1 endpoints across BE-WS02, BE-WS03, and BE-WS04 |
| `12_Database_Entity_Mapping_to_Phase_5.md` | 15.3 KB | Database Entity Mapping to Phase 5 | Column-by-column mapping to Phase 5 models with zero schema drift |
| `13_Cross_Group_Dependency_Contracts.md` | 8.1 KB | Cross-Group Dependency Contracts | Binding interfaces with Groups A, D, E, and F |
| `14_Test_Scenarios_and_Acceptance_Criteria.md` | 9.6 KB | Multi-Tier Test Scenarios & Acceptance Criteria | Tier 1-5 test specifications (Unit, Integration, RLS, E2E, Adversarial) |
| `15_Unresolved_Decision_Register.md` | 5.8 KB | Unresolved Decision Register | Statutory approvals, insurance limits, adolescent consent register |
| `wave1_group_a/shared_contract_catalogue.md` | 59.5 KB | Group A Shared Contract Catalogue | Contracts C1 through C8 (Database, Auth, API, Storage, Audit, Events) |
| `wave1_group_a/group_b_f_dependency_and_integration_guide.md` | 32.8 KB | Downstream Dependency & Integration Guide | Recipes for consuming Group A shared infrastructure in Group B |
| `wave1_group_a/security_foundation_specification.md` | 42.3 KB | Security Foundation Specification | Perimeter middleware, rate limiting, header hardening, sanitization |

---

## 3. Domain State Machines & Lifecycle Engines

Group B implements four critical, interconnected finite state machines (FSMs):

```
┌───────────────────────────────────────────────────────────────────────────────────────────────────┐
│                                   GROUP B STATE MACHINE OVERVIEW                                  │
├───────────────────────────────┬───────────────────────────────────┬───────────────────────────────┤
│ 1. User Account Status FSM     │ 2. Auth Session Lifecycle FSM     │ 3. Professional App & Auth FSM│
│ pending_verification          │ Active (24h idle / 7d absolute)   │ Application: draft -> sub ->  │
│ active                        │ Revoked (user_logout)             │   under_review -> chg_req ->  │
│ suspended                     │ Revoked (password_reset)          │   approved / rejected         │
│ deactivated                   │ Revoked (idle_timeout)            │ Authorization: pending ->     │
│                               │ Revoked (compromise/admin)        │   authorized -> restricted /  │
│                               │                                   │   suspended / expired / rev   │
└───────────────────────────────┴───────────────────────────────────┴───────────────────────────────┘
```

### 3.1 State Machine 1: User Account Status Lifecycle (`users.account_status`)
Enforced via PostgreSQL `CheckConstraint("account_status IN ('pending_verification', 'active', 'suspended', 'deactivated')", name="ck_user_status")`:

1. **`pending_verification`**: Initial state upon registration. User can log in to view email verification prompts, resend verification emails, and edit draft profiles. Blocked from booking sessions, purchasing paid content, or submitting professional applications.
2. **`active`**: Email address verified via `POST /api/v1/auth/verify-email`. Standard user permissions unlocked.
3. **`suspended`**: Account locked due to severe fraud or administrative investigation. Authentication is completely blocked (HTTP 403 `ACCOUNT_SUSPENDED`).
4. **`deactivated`**: Account closed / right-to-erasure requested. Authentication blocked (HTTP 403 `ACCOUNT_DEACTIVATED`). All active sessions immediately revoked.

### 3.2 State Machine 2: Authentication & Lockout FSM
- **Normal State**: `failed_login_attempts = 0`, `locked_until = NULL`.
- **Failure Increment**: Invalid password increments `failed_login_attempts += 1`.
- **Lockout Trigger**: On the 5th consecutive failure (`failed_login_attempts >= 5`):
  - Sets `locked_until = now() + INTERVAL '15 minutes'`.
  - Emits `security_events` with `event_type = 'account_locked_out'`, `severity = 'critical'`.
  - Subsequent login attempts while `now() < locked_until` immediately return **HTTP 423 Locked** with `Retry-After: {seconds}` header.
- **Success Reset**: Successful credential verification resets `failed_login_attempts = 0` and clears `locked_until = NULL`.
- **Rate Limiting**: Sliding window token bucket evaluates `10 attempts / minute` per IP and normalized email. Exceeding triggers **HTTP 429 Too Many Requests**.

### 3.3 State Machine 3: Server-Managed Session Lifecycle (`auth_sessions`)
- **Dual Expiry Invariant**:
  - **Inactivity Idle Ceiling**: `now() >= last_activity + 24 hours` $\implies$ Session expired.
  - **Absolute Maximum Lifetime**: `now() >= created_at + 7 days` $\implies$ Session terminated unconditionally.
- **Sliding Activity Window**: On authenticated requests, if `now() - last_activity > 5 minutes`, update `last_activity = now()`.
- **Revocation Triggers**:
  - `user_logout`: User calls `POST /api/v1/auth/logout`. Active session marked `is_revoked = True, revocation_reason = 'user_logout'`.
  - `password_reset`: Successful reset executes global invalidation:
    `UPDATE auth_sessions SET is_revoked = True, revoked_at = now(), revocation_reason = 'password_reset' WHERE user_id = :user_id AND is_revoked = False`.
  - `idle_timeout`: Sweeper or validator detects inactivity > 24 hours.
  - `revoke_all`: User calls `POST /api/v1/auth/sessions/revoke-all` to terminate all other active devices.

### 3.4 State Machine 4: Professional Application & Practice Authorization Lifecycles

```mermaid
stateDiagram-v2
    [*] --> DRAFT : initialize_application()
    DRAFT --> SUBMITTED : submit_application() [Mandatory credentials & docs present]
    DRAFT --> WITHDRAWN : withdraw_application()
    
    SUBMITTED --> UNDER_REVIEW : claim_review() [Reviewer != Applicant]
    SUBMITTED --> WITHDRAWN : withdraw_application()
    
    UNDER_REVIEW --> CHANGES_REQUESTED : request_changes() [Deficiency notes >= 10 chars]
    CHANGES_REQUESTED --> UNDER_REVIEW : resubmit_documents() [Replacement docs uploaded]
    CHANGES_REQUESTED --> WITHDRAWN : expire_request() [30 days inactivity]
    CHANGES_REQUESTED --> WITHDRAWN : withdraw_application()
    
    UNDER_REVIEW --> REJECTED : reject_application() [90-day cooldown; account preserved]
    UNDER_REVIEW --> APPROVED : approve_application() [All mandatory credentials verified]
    
    state "Professional Authorization" as PAuth {
        [*] --> AUTHORIZED : issue_authorization() [expires_at <= MIN(license.expiry)]
        AUTHORIZED --> RESTRICTED : impose_restrictions() [Clinical scope limits]
        RESTRICTED --> AUTHORIZED : lift_restrictions()
        AUTHORIZED --> SUSPENDED : suspend_authorization() [Ethics inquiry; account preserved]
        RESTRICTED --> SUSPENDED : suspend_authorization()
        SUSPENDED --> AUTHORIZED : reinstate_authorization()
        AUTHORIZED --> EXPIRED : expire_authorization() [now() >= expires_at]
        RESTRICTED --> EXPIRED : expire_authorization()
        EXPIRED --> AUTHORIZED : renew_authorization() [New license verified]
        AUTHORIZED --> REVOKED : revoke_authorization() [Statutory strike-off]
        RESTRICTED --> REVOKED : revoke_authorization()
        SUSPENDED --> REVOKED : revoke_authorization()
    }
    
    APPROVED --> PAuth : Triggers Authorization Pipeline
```

#### Transition Specification Table
| Transition | Event | Source State | Target State | Authorized Actor | Guard Conditions | Side Effects & Invariants | Emitted Audit Event |
|---|---|---|---|---|---|---|---|
| **T01** | `initialize_application` | `[*]` | `draft` | Applicant | `account_status == 'active'`, `email_verified == True`, no active application | Creates `ProfessionalApplication`; creates unpublished `ProfessionalProfile` if missing | `professional.application.initialized` |
| **T02** | `submit_application` | `draft` | `submitted` | Applicant | Statement $\ge 50$ chars; category valid; mandatory licenses attached with future `expiry_date` | Locks application form; records `submitted_at = now()` | `professional.application.submitted` |
| **T03** | `withdraw_application` | `draft`, `submitted`, `changes_requested` | `withdrawn` | Applicant | Application not terminal | Unassigns reviewer; non-punitive | `professional.application.withdrawn` |
| **T04** | `claim_review` | `submitted` | `under_review` | Reviewer | `reviewer_user_id != applicant_user_id` | Assigns reviewer; locks case | `professional.application.claimed` |
| **T05** | `request_changes` | `under_review` | `changes_requested` | Reviewer | Itemized deficiency notes $\ge 10$ chars; flags deficient credential IDs | Creates `ApplicationReview(resubmission_requested)`; unlocks upload slots for flagged credentials | `professional.application.changes_requested` |
| **T06** | `resubmit_documents` | `changes_requested` | `under_review` | Applicant | New documents confirmed for all flagged credentials | Updates `updated_at`; re-locks slots; resets review timer | `professional.application.resubmitted` |
| **T07** | `expire_request` | `changes_requested` | `withdrawn` | System Sweeper | `now() > updated_at + 30 days` | Closes abandoned application | `professional.application.request_expired` |
| **T08** | `reject_application` | `under_review` | `rejected` | Reviewer | Documented statutory ineligibility reason | Creates `ApplicationReview(rejected)`; 90-day cooldown; **`users.account_status` remains `active`** | `professional.application.rejected` |
| **T09** | `approve_application` | `under_review` | `approved` | Reviewer | All mandatory credentials verified | Creates `ApplicationReview(approved)`; issues `ProfessionalAuthorization`; grants `professional` role in `user_roles` | `professional.application.approved` |
| **T10** | `issue_authorization` | `approved` | `authorized` | System / Reviewer | `expires_at > now()`, `expires_at <= MIN(license.expiry)` | Inserts `ProfessionalAuthorization`; profile eligible for publish | `professional.authorization.issued` |
| **T11** | `impose_restrictions` | `authorized` | `restricted` | Clinical Director | Documented justification $\ge 10$ chars; restriction JSONB | Updates `restrictions`; profile directory badge displayed | `professional.authorization.restricted` |
| **T12** | `lift_restrictions` | `restricted` | `authorized` | Clinical Director | Conditions satisfied | Clears `restrictions` | `professional.authorization.reinstated` |
| **T13** | `suspend_authorization`| `authorized`, `restricted` | `suspended` | Compliance Officer | Disciplinary complaint / ethics inquiry $\ge 10$ chars | Sets `is_published = False`; freezes bookings; **`users.account_status` remains `active`** | `professional.authorization.suspended` |
| **T14** | `reinstate_authorization`| `suspended` | `authorized` | Compliance Officer | Cleared investigation; license unexpired | Restores `is_published = True`; unfreezes calendar | `professional.authorization.reinstated` |
| **T15** | `expire_authorization` | `authorized`, `restricted` | `expired` | System Sweeper | `now() >= expires_at` | Sets `is_published = False`; calendar frozen; **`users.account_status` remains `active`** | `professional.authorization.expired` |
| **T16** | `renew_authorization` | `expired` | `authorized` | Reviewer | Replacement license verified; new `expires_at` | Sets `is_published = True`; calendar restored | `professional.authorization.renewed` |
| **T17** | `revoke_authorization` | Any Active/Susp | `revoked` | Compliance Officer | Statutory council strike-off order | Strips `professional` role; permanently delists; **`users.account_status` remains `active`** | `professional.authorization.revoked` |

---

## 4. The 3-Factor Visibility Conjunction Specification

The public discovery directory, search filters, and vanity URL routing are strictly governed by the **3-Factor Visibility Conjunction**:

$$\text{PubliclyVisible}(P) \iff \mathcal{F}_1(P) \land \mathcal{F}_2(P) \land \mathcal{F}_3(P)$$

### 4.1 Factor Definitions
1. **Factor 1 ($\mathcal{F}_1$) — Active Statutory Authorization:**
   $$\mathcal{F}_1(P) \equiv (\exists A \in \text{professional\_authorizations} : A.\text{professional\_profile\_id} = P.\text{id} \land A.\text{authorization\_status} \in \{\text{'authorized'}, \text{'restricted'}\} \land A.\text{expires\_at} > \text{NOW}())$$
2. **Factor 2 ($\mathcal{F}_2$) — Explicit Directory Publication:**
   $$\mathcal{F}_2(P) \equiv (P.\text{is\_published} = \text{True})$$
3. **Factor 3 ($\mathcal{F}_3$) — Active Service Catalogue Offering:**
   $$\mathcal{F}_3(P) \equiv (\exists S \in \text{professional\_services} : S.\text{professional\_profile\_id} = P.\text{id} \land S.\text{is\_active} = \text{True})$$

### 4.2 Behavior on Factor Failure
- If any single factor evaluates to `False`:
  - The practitioner is **excluded from public directory search queries** (`GET /api/v1/public/professionals`).
  - Direct lookups via ID or slug (`GET /api/v1/public/professionals/{identifier}`) return **HTTP 404 Not Found**.
  - No client can book an appointment with the practitioner.
- **Automated Unpublishing Synchronization**:
  - Background sweeper transitions `authorization_status = 'expired'` when `now() >= expires_at` $\implies$ automatically executes `UPDATE professional_profiles SET is_published = False WHERE id = :profile_id`.
  - Disciplinary suspension or revocation $\implies$ automatically executes `UPDATE professional_profiles SET is_published = False`.
  - Practitioner deactivates their last active service $\implies$ application logic resets `is_published = False`.

---

## 5. Security, Password Hashing & Session Architecture

### 5.1 Password Hashing Parameters
- **Algorithm**: Argon2id (OWASP recommended password hash function).
- **Exact Parameters**:
  - Memory cost: $m = 65536\text{ KiB}$ (64 MiB).
  - Time cost (iterations): $t = 3$.
  - Parallelism: $p = 4$ threads.
  - Salt length: $16\text{ bytes}$ (CSPRNG).
  - Hash output length: $32\text{ bytes}$.
- **Stored Format**: Standard Modular Crypt Format:
  `$argon2id$v=19$m=65536,t=3,p=4$<salt>$<hash>`
- **Timing Attack Mitigation**: When login fails due to non-existent email, the backend executes a dummy Argon2id computation using identical parameters before returning generic HTTP 401 Unauthorized (`INVALID_CREDENTIALS`).
- **Complexity Validation Rules**:
  - Minimum length: 12 characters.
  - Maximum length: 128 characters (DoS prevention against password hashing abuse).
  - Character diversity: At least one uppercase letter, one lowercase letter, one numeric digit, and one special symbol (`[!@#$%^&*(),.?":{}|<>]`).
  - Breached dictionary check: Rejection of OWASP Top 100,000 common passwords.

### 5.2 Server-Managed Session Cookie Architecture
- **Cookie Name**: `psychhub_session`
- **Cookie Attributes**:
  - `Value`: 32-byte cryptographically secure URL-safe string (`secrets.token_urlsafe(32)` providing 256 bits of entropy).
  - `HttpOnly`: `True` (strictly prevents client JavaScript `document.cookie` access, mitigating XSS token theft).
  - `Secure`: `True` (enforces browser transmission exclusively over encrypted HTTPS/TLS).
  - `SameSite`: `Lax` (protects against CSRF on state-changing requests while permitting top-level site navigation).
  - `Path`: `/` (accessible across platform API surface).
- **Database Hash Storage**: PostgreSQL stores only the SHA-256 hex digest of the raw token (`session_token_hash` in `auth_sessions`). Raw tokens are never persisted.
- **Bearer Token Fallback**: If `psychhub_session` cookie is absent, the backend falls back to inspecting `Authorization: Bearer <token>` for non-browser programmatic clients.

---

## 6. Roles, Permissions & Authorization Framework

### 6.1 Canonical System Roles Taxonomy
In alignment with Phase 5 database models and Group A Contract 2, the system defines 11 canonical roles:

1. `client`: Default role assigned upon registration. Can manage personal profile, submit intake forms, browse directory, book consultations, and purchase courses.
2. `professional`: Verified practitioner authorized in BE-WS03. Can publish services, manage calendar availability, conduct consultations, and write clinical notes for assigned clients.
3. `supervisor`: Senior clinical supervisor. Approves supervision logs, reviews trainee formulations, handles clinical escalations.
4. `credential_verifier`: Compliance verifier. Claims onboarding applications, reviews credential documents via R2 presigned URLs, logs sensitive access reasons, issues resubmission requests.
5. `compliance_officer`: Senior compliance officer. Approves applications, issues legal authorizations, imposes suspensions and revocations.
6. `clinical_director`: Executive clinical governance lead. Evaluates foreign medical degrees, defines practice restrictions (`restricted`), reviews severe clinical complaints.
7. `safeguarding_officer`: Designated child and vulnerable adult safety officer. Investigates assigned safeguarding incidents.
8. `safeguarding_lead`: Chief Safeguarding Officer. Oversees all crisis and safeguarding workflows; assigns cases; interfaces with statutory authorities.
9. `financial_controller`: Treasury and billing officer. Audits fee configurations, approves payout batches, inspects double-entry ledgers.
10. `platform_admin`: Operational administrator. Manages user account statuses (suspension/reactivation), configures system feature flags. **Strictly barred by RLS from accessing clinical notes and safeguarding cases.**
11. `super_admin`: Infrastructure root administrator. Used exclusively for schema migrations, secret rotation, and disaster recovery.

### 6.2 Code-Defined Dynamic Permission Map
To satisfy Group A Contract 2 (`AuthenticatedPrincipal.permissions: Set[str]`) without mutating Phase 5 database schemas, permissions are resolved dynamically in-memory from assigned roles:

```python
ROLE_PERMISSIONS_MAP = {
    "client": {
        "identity:read:self", "profile:read:self", "profile:write:self",
        "session:manage:self", "intake:submit:self", "intake:read:self",
        "booking:create:self", "booking:read:self", "programme:enrol:self",
        "programme:read:enrolled", "forum:read", "forum:post",
        "safeguarding:report:create",
    },
    "professional": {
        "identity:read:self", "profile:read:self", "profile:write:self",
        "session:manage:self", "pro_profile:read:self", "pro_profile:write:self",
        "service:manage:self", "consultation:host:assigned",
        "clinical_note:read:assigned", "clinical_note:write:assigned",
        "intake:read:assigned", "earnings:read:self", "payout:request:self",
        "safeguarding:report:create",
    },
    "credential_verifier": {
        "pro_app:read:all", "pro_app:review", "credential:read:all",
        "credential:verify", "audit:sensitive_access:create",
    },
    "compliance_officer": {
        "pro_app:read:all", "pro_app:review", "credential:read:all",
        "credential:verify", "pro_auth:grant", "pro_auth:suspend",
        "pro_auth:revoke", "audit:sensitive_access:create",
    },
    "clinical_director": {
        "pro_app:read:all", "pro_app:review", "credential:read:all",
        "pro_auth:grant", "pro_auth:restrict", "pro_auth:revoke",
        "clinical_audit:read", "audit:sensitive_access:create",
    },
    "safeguarding_officer": {
        "safeguarding:read:assigned", "safeguarding:write:assigned",
        "safeguarding:note:create", "safeguarding:evidence:read:assigned",
    },
    "safeguarding_lead": {
        "safeguarding:read:all", "safeguarding:write:all",
        "safeguarding:assign", "safeguarding:escalate",
        "safeguarding:evidence:read:all", "safeguarding:evidence:write:all",
    },
    "financial_controller": {
        "finance:ledger:read", "finance:commission:configure",
        "payout:batch:approve", "finance:audit:read",
    },
    "platform_admin": {
        "identity:read:all", "identity:status:write", "role:assign:staff",
        "system:feature_flags:manage", "audit:security_events:read",
        # Explicitly excludes clinical and safeguarding permissions!
    },
    "super_admin": {
        "admin:all",
    },
}
```

---

## 7. Database RLS Context Requirements & Multi-Tenant Isolation

To prevent horizontal and vertical privilege escalation, Group B integrates with Group A's database session provider (`contracts.database.session.v1`):

### 7.1 Transaction-Local Session Configuration
On every authenticated request checkout, the database connection executes:
```sql
SELECT set_config('app.current_user_id', :user_id, true);
SELECT set_config('app.current_role', :primary_role, true);
SELECT set_config('app.current_tenant_id', :tenant_id, true);
```
- **Strict Invariant**: The boolean parameter `is_local = true` binds these variables exclusively to the current transaction (`SET LOCAL`). Upon `COMMIT` or `ROLLBACK`, PostgreSQL automatically purges the configuration values.
- **Connection Return Sanitization**: On connection check-in back to the pool, the pool listener executes `RESET ALL` in autocommit mode, ensuring zero context leakage across connection reuses.

### 7.2 Database RLS Restrictive Policies
- **User Profiles**:
  ```sql
  CREATE POLICY user_profile_owner_policy ON user_profiles
  FOR ALL TO psychhub_app
  USING (user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid);
  ```
- **Safeguarding Cases Barrier (RESTRICTIVE)**:
  ```sql
  CREATE POLICY safeguarding_lead_isolation_policy ON safeguarding_cases
  AS RESTRICTIVE FOR ALL TO psychhub_app
  USING (
      current_setting('app.current_role', true) IN ('safeguarding_lead', 'safeguarding_officer')
  );
  ```
  Platform administrators (`app.current_role = 'platform_admin'`) querying `safeguarding_cases` receive exactly `0 rows`.
- **Credential Documents**:
  ```sql
  CREATE POLICY credential_documents_policy ON credential_documents
  FOR ALL TO psychhub_app
  USING (
      -- Owning applicant/practitioner
      credential_id IN (
          SELECT id FROM professional_credentials pc
          JOIN professional_profiles pp ON pp.id = pc.professional_profile_id
          WHERE pp.user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
      )
      OR
      -- Compliance review personnel
      current_setting('app.current_role', true) IN ('credential_verifier', 'compliance_officer', 'clinical_director')
  );
  ```

---

## 8. Private Document Storage & Cloudflare R2 Abstraction

### 8.1 Zero-Binary Storage Protocol
All binary files (PDFs, images) are uploaded directly to private Cloudflare R2 object storage. PostgreSQL stores only metadata records in `credential_documents`:
- `storage_ref`: Canonical reference URI: `r2://psychhub-production-media/credentials/{user_id}/{cred_id}/{sha256_prefix}_{filename}`.
- `file_name`: Sanitized original filename.
- `file_size_bytes`: Integer bytes ($\le 20\text{ MB} = 20,971,520\text{ bytes}$).
- `mime_type`: Permitted types: `application/pdf`, `image/png`, `image/jpeg`.
- `sha256_checksum`: Hex-encoded 64-character SHA-256 hash.

### 8.2 Presigned Upload & Download Protocol
1. **Presigned Upload PUT Negotiation**:
   - Applicant calls `POST /api/v1/professionals/credentials/upload-url` (or `/credentials/{id}/upload-intent`).
   - Server validates MIME type and file size ($\le 20\text{ MB}$).
   - Calls `StorageProviderProtocol.generate_presigned_upload()` targeting Cloudflare R2.
   - Presigned upload URL TTL is fixed at **900 seconds (15 minutes)**.
   - Client executes direct HTTP PUT with header `x-amz-checksum-sha256`.
   - Client calls `POST .../credentials`. Server confirms object existence in R2 via `head_object` and creates `CredentialDocument` record.
2. **Presigned Download GET Protocol**:
   - Verifier calls `POST /api/v1/admin/professionals/credentials/{id}/documents/{doc_id}/download-url` with mandatory header or body `access_reason` ($\ge 10$ characters).
   - Server verifies caller role (`credential_verifier`, `compliance_officer`, `clinical_director`).
   - Synchronously writes audit entry to `sensitive_access_events`.
   - Generates presigned GET URL with **900-second (15-minute)** expiration.
   - **Signature Redaction Invariant**: Any presigned URL logged to `sensitive_access_events` or `audit_events` MUST have all HMAC and secret query parameters (e.g. `X-Amz-Signature`) stripped.

---

## 9. Group A Shared Contracts Integration

Group B consumes the authoritative contracts defined in `docs/specifications/wave1_group_a/shared_contract_catalogue.md`:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                              GROUP A CONTRACTS CONSUMPTION                             │
├───────────────────────────────┬────────────────────────────────────────────────────────┤
│ Contract 1: Database Session  │ contracts.database.session.v1 (get_rls_db, get_db)    │
│ Contract 2: Auth Principal    │ contracts.auth.principal.v1 (AuthenticatedPrincipal)   │
│ Contract 3: API Envelopes     │ contracts.api.response_conventions.v1 (Standard/Pag)   │
│ Contract 4: Cloudflare R2     │ contracts.storage.provider.v1 (StorageProviderProtocol)│
│ Contract 5: Audit Events      │ contracts.events.audit.v1 (AuditEventEnvelope)         │
│ Contract 6: Domain Events     │ contracts.events.domain.v1 (DomainEventEnvelope/Outbox)│
└───────────────────────────────┴────────────────────────────────────────────────────────┘
```

1. **`contracts.database.session.v1`**:
   - `get_rls_db()` yields scoped `Session` with automatic `set_config('app.current_user_id', ...)` injection, commit on HTTP success, and rollback on error.
2. **`contracts.auth.principal.v1`**:
   - Delivers canonical `AuthenticatedPrincipal` dataclass: `id`, `email`, `account_status`, `roles`, `permissions`, `is_email_verified`, `current_session_id`, `tenant_id`.
   - Exposes guard dependencies: `require_active_principal`, `require_roles([...])`, `require_permissions([...])`.
3. **`contracts.api.response_conventions.v1`**:
   - Single resources: `StandardResponse[T]` with `ResponseMeta(correlation_id, timestamp, status_code)`.
   - Collections: `PaginatedResponse[T]` with `PaginationMeta(page, page_size, total_items, total_pages, has_next, has_prev)`.
   - Errors: RFC 7807 compliant `ErrorResponse` with machine-readable `error_code`, `message`, and contextual `details`.
4. **`contracts.storage.provider.v1`**:
   - `StorageProviderProtocol` managing presigned upload/download URLs across `StorageClassificationEnum.CREDENTIAL_DOCUMENT` (protected 15-min) and `StorageClassificationEnum.PUBLIC_RESOURCE` (avatar photos).
5. **`contracts.events.audit.v1`**:
   - `AuditEventEnvelope` mapping to `audit_events`.
   - `SensitiveAccessEventEnvelope` mapping to `sensitive_access_events`.
6. **`contracts.events.domain.v1`**:
   - Transactional outbox integration emitting domain events: `professional.application.approved`, `professional.authorization.issued`, `professional.authorization.expired`.

---

## 10. Master API Endpoint Catalogue Across Group B

| Workstream | Method | Endpoint Path | Auth / Role Required | Request Body / Query | Success Response | Error Codes |
|---|---|---|---|---|---|---|
| **BE-WS02** | `POST` | `/api/v1/auth/register` | Anonymous | `email`, `password`, `first_name`, `last_name`, `phone_number`, `account_intent`, `date_of_birth` | `201 Created` (`user_id`, `pending_verification`) | `EMAIL_ALREADY_EXISTS` (409), `INELIGIBLE_AGE` (422) |
| **BE-WS02** | `POST` | `/api/v1/auth/verify-email` | Anonymous | `{"token": "raw_token"}` | `200 OK` (`active`, `email_verified=True`) | `TOKEN_ALREADY_USED` (400), `TOKEN_EXPIRED` (410), `INVALID_TOKEN` (400) |
| **BE-WS02** | `POST` | `/api/v1/auth/login` | Anonymous | `{"email": "...", "password": "..."}` | `200 OK` + Set-Cookie `psychhub_session` | `INVALID_CREDENTIALS` (401), `ACCOUNT_LOCKED` (423), `ACCOUNT_SUSPENDED` (403) |
| **BE-WS02** | `POST` | `/api/v1/auth/logout` | Authenticated | None | `200 OK` + Clear-Cookie | `SESSION_REVOKED` (401) |
| **BE-WS02** | `POST` | `/api/v1/auth/forgot-password` | Anonymous | `{"email": "..."}` | `200 OK` (Zero enumeration message) | None (Always 200) |
| **BE-WS02** | `POST` | `/api/v1/auth/reset-password` | Anonymous | `{"token": "...", "new_password": "..."}` | `200 OK` (All sessions revoked) | `INVALID_OR_EXPIRED_RESET_TOKEN` (400) |
| **BE-WS02** | `POST` | `/api/v1/auth/sessions/revoke-all` | Authenticated | None | `200 OK` | `UNAUTHORIZED` (401) |
| **BE-WS03** | `POST` | `/api/v1/professionals/applications` | `client` (`active`) | `category_code` or `category_id`, `personal_statement`, `years_of_experience` | `201 Created` (`draft`) | `ACTIVE_APPLICATION_EXISTS` (409), `APPLICATION_COOLDOWN_ACTIVE` (429) |
| **BE-WS03** | `GET` | `/api/v1/professionals/applications/mine` | `client` | None | `200 OK` (Application + review history) | `NOT_FOUND` (404) |
| **BE-WS03** | `POST` | `/api/v1/professionals/credentials/upload-url` | `client` | `file_name`, `mime_type`, `file_size_bytes`, `sha256_checksum` | `201 Created` (`upload_url`, `storage_ref`, 900s) | `INVALID_MIME_OR_SIZE` (422) |
| **BE-WS03** | `POST` | `/api/v1/professionals/credentials` | `client` | `credential_type`, `issuing_authority`, `credential_number`, `issue_date`, `expiry_date`, `storage_ref` | `201 Created` (`verification_status='unverified'`) | `INVALID_CREDENTIAL_DATA` (422), `DUPLICATE_CREDENTIAL` (409) |
| **BE-WS03** | `POST` | `/api/v1/professionals/applications/mine/submit` | `client` | None | `200 OK` (`status='submitted'`) | `MISSING_MANDATORY_CREDENTIALS` (422), `NOT_IN_DRAFT` (400) |
| **BE-WS03** | `POST` | `/api/v1/professionals/applications/mine/resubmit`| `client` | None | `200 OK` (`status='under_review'`) | `FLAGGED_CREDENTIALS_INCOMPLETE` (400) |
| **BE-WS03** | `POST` | `/api/v1/professionals/applications/mine/withdraw`| `client` | None | `200 OK` (`status='withdrawn'`) | `APPLICATION_LOCKED` (400) |
| **BE-WS03** | `GET` | `/api/v1/admin/professionals/applications` | `credential_verifier`, `compliance_officer` | `status`, `category`, `page`, `page_size` | `200 OK` (`PaginatedResponse`) | `FORBIDDEN` (403) |
| **BE-WS03** | `POST` | `/api/v1/admin/professionals/applications/{id}/claim` | `credential_verifier`, `compliance_officer` | None | `200 OK` (`status='under_review'`) | `SELF_REVIEW_PROHIBITED` (403), `ALREADY_CLAIMED` (409) |
| **BE-WS03** | `POST` | `/api/v1/admin/professionals/credentials/{id}/documents/{doc_id}/download-url` | `credential_verifier`, `compliance_officer` | `{"access_reason": "min 10 chars"}` | `200 OK` (`download_url`, 900s) | `ACCESS_REASON_INVALID` (422), `NOT_FOUND` (404) |
| **BE-WS03** | `POST` | `/api/v1/admin/professionals/credentials/{id}/verify` | `credential_verifier` | `verification_method`, `verification_status`, `notes`, `recheck_required_at` | `200 OK` (`verified`) | `VALIDATION_ERROR` (422) |
| **BE-WS03** | `POST` | `/api/v1/admin/professionals/applications/{id}/request-changes` | `credential_verifier` | `deficiency_notes` ($\ge 10$), `flagged_credential_ids` | `200 OK` (`changes_requested`) | `NOTES_TOO_SHORT` (422) |
| **BE-WS03** | `POST` | `/api/v1/admin/professionals/applications/{id}/approve` | `compliance_officer` | `notes`, `decision_reason` | `200 OK` (`approved`, `authorization_status='authorized'`) | `UNVERIFIED_CREDENTIALS_REMAIN` (400) |
| **BE-WS03** | `POST` | `/api/v1/admin/professionals/applications/{id}/reject` | `compliance_officer` | `decision_reason` | `200 OK` (`rejected`, 90d cooldown) | `REASON_REQUIRED` (422) |
| **BE-WS03** | `POST` | `/api/v1/admin/professionals/authorizations/{profile_id}/suspend` | `compliance_officer` | `reason`, `disciplinary_reference` | `200 OK` (`suspended`, unpublishes profile) | `FORBIDDEN` (403) |
| **BE-WS03** | `POST` | `/api/v1/admin/professionals/authorizations/{profile_id}/reinstate` | `compliance_officer` | `reinstatement_justification` | `200 OK` (`authorized`, re-publishes) | `LICENSE_EXPIRED` (400) |
| **BE-WS03** | `POST` | `/api/v1/admin/professionals/authorizations/{profile_id}/revoke` | `compliance_officer` | `statutory_order_reference`, `reason` | `200 OK` (`revoked`, strips role) | `FORBIDDEN` (403) |
| **BE-WS04** | `GET` | `/api/v1/professionals/me/profile` | Authenticated | None | `200 OK` (Private profile + visibility status) | `NOT_FOUND` (404) |
| **BE-WS04** | `PUT` | `/api/v1/professionals/me/profile` | Profile Owner | `professional_title`, `headline`, `bio`, `languages`, `consultation_duration_minutes`, `default_hourly_rate` | `200 OK` (Updated profile) | `VALIDATION_ERROR` (422) |
| **BE-WS04** | `POST` | `/api/v1/professionals/me/profile/publish` | `professional` | None | `200 OK` (`is_published=True`, `slug`) | `AUTHORIZATION_REQUIRED` (403), `NO_ACTIVE_SERVICES` (422) |
| **BE-WS04** | `POST` | `/api/v1/professionals/me/profile/unpublish` | Profile Owner | None | `200 OK` (`is_published=False`) | None |
| **BE-WS04** | `POST` | `/api/v1/professionals/me/profile/avatar/presigned-upload` | Profile Owner | `file_name`, `mime_type`, `file_size_bytes` ($\le 5\text{MB}$), `sha256_checksum` | `201 Created` (`upload_url`, 900s) | `INVALID_MIME_OR_SIZE` (422) |
| **BE-WS04** | `POST` | `/api/v1/professionals/me/profile/avatar/confirm` | Profile Owner | `storage_ref`, `sha256_checksum` | `200 OK` (`avatar_url`) | `OBJECT_NOT_FOUND` (400) |
| **BE-WS04** | `GET` | `/api/v1/public/professionals` | Public / Anonymous | `category`, `specialty`, `language`, `min_price`, `max_price`, `session_type`, `query`, `sort_by`, `page`, `page_size` | `200 OK` (`PaginatedResponse` enforcing 3-factor conjunction) | `INVALID_PARAM` (422) |
| **BE-WS04** | `GET` | `/api/v1/public/professionals/{slug_or_id}` | Public / Anonymous | `slug_or_id` (trailing 8-char UUID match) | `200 OK` (Public profile + active services) | `NOT_FOUND` (404 if not visible) |
| **BE-WS04** | `POST` | `/api/v1/professionals/me/services` | `professional` | `title`, `description`, `service_type`, `duration_minutes` (30/50/60/90), `price` (0 or 500-50000), `currency` | `201 Created` (`ProfessionalServiceDTO`) | `INVALID_DURATION` (422), `INVALID_PRICE` (422) |
| **BE-WS04** | `PUT` | `/api/v1/professionals/me/services/{id}` | Profile Owner | `title`, `description`, `service_type`, `duration_minutes`, `price`, `is_active` | `200 OK` | `NOT_FOUND` (404) |
| **BE-WS04** | `GET` | `/api/v1/professionals/me/services` | Profile Owner | None | `200 OK` (`List[ProfessionalServiceDTO]`) | None |
| **BE-WS04** | `DELETE`| `/api/v1/professionals/me/services/{id}` | Profile Owner | None | `200 OK` (Soft deactivate or delete) | `NOT_FOUND` (404) |
| **BE-WS04** | `GET` | `/api/v1/professionals/me/dashboard` | Profile Owner | None | `200 OK` (Verification banner, checklist, completion score) | None |

---

## 11. Specialist Responsibilities Mapping (B01 through B07)

```
┌──────────────────────────────────────────────────────────────────────────────────────────────────┐
│                               SPECIALIST RESPONSIBILITY ASSIGNMENTS                              │
├────────┬─────────────────────────────────────────────────┬───────────────────────────────────────┤
│ Worker │ Domain Focus & Workstreams                      │ Key Modules & Boundaries              │
├────────┼─────────────────────────────────────────────────┼───────────────────────────────────────┤
│ **B01**│ Identity, Registration, Authentication, Sessions│ `app.modules.identity`                │
│ **B02**│ Roles, Permissions, In-Memory RBAC, RLS         │ `app.modules.auth` / `app.core.auth`  │
│ **B03**│ Professional Applications, Credential Evidence  │ `app.modules.professionals.onboarding`│
│ **B04**│ Verification Review, Practice Authorization FSM │ `app.modules.professionals.compliance`│
│ **B05**│ Professional Profiles, 3-Factor Discovery, Slugs│ `app.modules.professionals.profiles`  │
│ **B06**│ Services Catalogue, Pricing Guardrails, Group D/E│ `app.modules.professionals.services`  │
│ **B07**│ Independent Domain QA, Test Automation Suites   │ `tests.group_b` (Unit, RLS, E2E)      │
└────────┴─────────────────────────────────────────────────┴───────────────────────────────────────┘
```

### Detailed Worker Breakdown

#### B01 — Registration, Authentication and Sessions
- **Workstream**: BE-WS02 (Identity & Authentication)
- **Governing Specs**: `01_BE_WS02...` (§2, §3, §4, §7), `05_Authentication...`, `11_API_Catalogue` (§2), `12_Database_Mapping` (§2).
- **Core Deliverables**:
  1. `app.modules.identity.router`: Endpoints `/register`, `/verify-email`, `/login`, `/logout`, `/forgot-password`, `/reset-password`, `/sessions/revoke-all`.
  2. `app.modules.identity.service`: User registration logic, Argon2id hasher integration ($m=65536, t=3, p=4, \text{salt}=16\text{B}$), constant-time dummy verification.
  3. `app.modules.identity.sessions`: Stateful session manager (`auth_sessions`), CSPRNG 32-byte token issuance, SHA-256 storage (`session_token_hash`), cookie management (`psychhub_session`), dual-expiry checks (24h idle, 7d absolute), global revocation.
  4. Lockout management: 5-attempt tracking, 15-minute lockouts, HTTP 423 responses with `Retry-After`.
  5. Age guards: Under-13 rejection (HTTP 422 `INELIGIBLE_AGE`), adolescent flag (`13-17`), adult (`18+`).

#### B02 — Roles, Permissions and Authorization
- **Workstream**: BE-WS02 (Authorization & RBAC)
- **Governing Specs**: `01_BE_WS02...` (§5, §6), `04_Identity_and_Role...`, `10_Authorization_Matrix`, Group A Contract 2 (`contracts.auth.principal.v1`).
- **Core Deliverables**:
  1. `app.core.auth.permissions`: Code-defined `ROLE_PERMISSIONS_MAP` resolving 11 canonical roles into fine-grained permissions.
  2. `app.core.auth.dependencies`: FastAPI route dependencies (`get_current_principal`, `require_active_principal`, `require_roles`, `require_permissions`, `require_ownership_or_roles`).
  3. Context propagation: Coordinate with Group A's database session provider to ensure transaction-local GUCs (`SET LOCAL app.current_user_id`, `SET LOCAL app.current_role`) are set on every request.
  4. Privilege escalation guards: Self-service role grant prohibition, default-deny fallbacks, and safeguarding table RLS isolation.

#### B03 — Professional Applications and Credential Evidence
- **Workstream**: BE-WS03 (Application Onboarding & Storage)
- **Governing Specs**: `02_BE_WS03...` (§1-5, §8, §9, §12.1), `06_Lifecycle...`, `08_Authorization_Matrix`, Group A Contract 4 (`contracts.storage.provider.v1`).
- **Core Deliverables**:
  1. `app.modules.professionals.onboarding.router`: Endpoints `POST /applications`, `GET /applications/mine`, `POST /credentials/upload-url`, `POST /credentials`, `POST /applications/mine/submit`, `POST /applications/mine/resubmit`, `POST /applications/mine/withdraw`.
  2. `app.modules.professionals.onboarding.service`: Application assembly state machine (`draft` -> `submitted` -> `changes_requested` -> `under_review` -> `withdrawn`).
  3. R2 Presigned Upload integration: Negotiating 15-minute presigned PUT URLs, file size limit (20 MB), MIME whitelist (`application/pdf`, `image/png`, `image/jpeg`), SHA-256 integrity binding.
  4. Upload confirmation & PostgreSQL metadata registration (`CredentialDocument`).
  5. Resubmission loop: Presenting deficiency notes, unlocking flagged upload slots, re-locking on resubmission.

#### B04 — Professional Verification and Authorization
- **Workstream**: BE-WS03 (Compliance Review & Authorization FSM)
- **Governing Specs**: `02_BE_WS03...` (§6-11, §12.2), `07_Verification_Workflow`, `08_Authorization_Matrix`, Group F Integration (`sensitive_access_events`).
- **Core Deliverables**:
  1. `app.modules.professionals.compliance.router`: Administrative endpoints `GET /admin/applications`, `POST .../claim`, `POST .../download-url`, `POST .../verify`, `POST .../request-changes`, `POST .../approve`, `POST .../reject`, `POST .../suspend`, `POST .../reinstate`, `POST .../revoke`.
  2. Self-review prohibition guard: HTTP 403 `SELF_REVIEW_PROHIBITED` when `reviewer_user_id == applicant_user_id`.
  3. Sensitive access logging: Synchronous insert to `sensitive_access_events` with mandatory justification ($\ge 10$ chars) and presigned HMAC signature query redaction.
  4. Primary-source verification recording (`CredentialVerification`).
  5. Decoupled authorization lifecycle (`ProfessionalAuthorization`): `authorized`, `restricted`, `suspended`, `expired`, `revoked`.
  6. Authorization expiration background sweeper: Hourly sweep transitioning lapsed licenses to `expired`, unpublishing profiles, while preserving `users.account_status = 'active'`.

#### B05 — Professional Profiles and Discovery
- **Workstream**: BE-WS04 (Profiles & Search Discovery)
- **Governing Specs**: `03_BE_WS04...` (§1-6, §9-12), `09_Profile_Contract`, `11_API_Catalogue` (§4).
- **Core Deliverables**:
  1. `app.modules.professionals.profiles.router`: Endpoints `GET/PUT /me/profile`, `POST /me/profile/publish`, `POST /me/profile/unpublish`, `POST /me/profile/avatar/presigned-upload`, `POST /me/profile/avatar/confirm`, `GET /public/professionals`, `GET /public/professionals/{slug_or_id}`.
  2. Avatar upload integration: 15-minute presigned PUT for public avatars ($\le 5\text{ MB}$, JPEG/PNG/WebP), CDN URL generation.
  3. **3-Factor Visibility Conjunction Enforcement**: Direct SQL filter checking `authorization_status in ('authorized', 'restricted')`, `expires_at > now()`, `is_published == True`, and `COUNT(active_services) >= 1`.
  4. Multi-facet search engine: Category filter, clinical specialties filter (`SpecialtyEnum`), language, price bounds, sorting, pagination (max 100).
  5. Composite vanity URL routing: `/p/{slug}-{short_uuid}` parsing trailing 8-character hex UUID prefix with canonical 301 redirects.
  6. Dashboard metrics: Verification status banner, checklist, completion score ($0-100\%$, min 70% to publish).

#### B06 — Professional Services and Pricing Catalogue
- **Workstream**: BE-WS04 (Services Catalogue & Pricing)
- **Governing Specs**: `03_BE_WS04...` (§7, §8), `09_Profile_Contract` (§3.2), `13_Cross_Group_Dependency_Contracts` (§4, §5).
- **Core Deliverables**:
  1. `app.modules.professionals.services.router`: Endpoints `POST /me/services`, `PUT /me/services/{id}`, `GET /me/services`, `DELETE /me/services/{id}`.
  2. Duration validation: Standard increments restricted to `{30, 50, 60, 90}` minutes (`ck_pro_service_duration: duration_minutes > 0`).
  3. Pricing guardrails: Floor KES 500.00, Ceiling KES 50,000.00 (`ck_pro_service_price: price >= 0`).
  4. Pro-bono sessions: KES 0.00 allowed only for `consultation` or `individual_therapy`, rate-limited to 1 per client-practitioner pair.
  5. Group D Integration: Exposing service price and currency for immutable `Booking.price_snapshot` freezing.
  6. Group E Integration: Adhering to commission contracts (10% standard, 7% premium, 0% pro-bono) while strictly omitting payment processing or fee calculations inside Group B.

#### B07 — Independent Group B Quality Assurance
- **Workstream**: Independent Quality Assurance & Validation
- **Governing Specs**: `14_Test_Scenarios_and_Acceptance_Criteria.md`, `GROUP_B_CONSOLIDATED...` (§4).
- **Core Deliverables**:
  1. Unit test suite: Argon2id hashing parameters, email normalization, age eligibility (<13 rejected, 13-17 bracketed), dynamic permission union, URL HMAC signature redaction, idle/absolute timeout math.
  2. Integration test suite: Registration to email verification flow, 5-failure brute-force lockout, global session revocation on password reset.
  3. PostgreSQL RLS isolation suite: Cross-tenant profile read denial (0 rows returned), safeguarding case isolation (platform admin denied), connection pool checkin cleanup.
  4. E2E verification workflow: Full onboarding to statutory authorization lifecycle, 3-factor public directory discovery, decoupled authorization expiration (preserving `users.account_status = 'active'`).
  5. Negative & adversarial security suite: Email verification token replay, presigned URL tampering, unauthorized profile publishing bypass, credential document access without reason, guardian account rejection.

---

## 12. Forensic Gap Analysis, Schema Discrepancies & Recommended Adaptations

A forensic comparison between the Wave 1 specification text, the Phase 5 database models (`psychhub_db`), and the Phase 6 prompt requirements revealed several critical gaps and discrepancies:

### 12.1 Discrepancy 1: `AuthSession` Column Naming & Missing `last_activity`
- **Observation**:
  - In `01_BE_WS02...` (§4.2) and `12_Database_Mapping...` (§2.4), the session token hash column is named `token_hash: VARCHAR(64)` and includes a `last_activity: TIMESTAMPTZ` column to evaluate the 24-hour idle timeout.
  - In the physical Phase 5 SQLAlchemy model (`psychhub_db.models.identity.AuthSession`), the column is explicitly defined as:
    ```python
    session_token_hash: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    ```
    Furthermore, **`last_activity` does NOT physically exist** on the `auth_sessions` table (only `created_at`, `expires_at`, `is_revoked`, `revoked_at`, `revocation_reason`, `ip_address`, `user_agent`).
- **Impact**: Code attempting to execute `session.token_hash` or update `session.last_activity` will fail with an `AttributeError` / SQL `UndefinedColumn` error.
- **Recommended Adaptation**:
  1. B01 must use `session_token_hash` when querying and inserting into `auth_sessions`.
  2. Under the Wave 1 zero-migration rule, no schema migration can be added. To enforce the 24-hour idle timeout, B01 should store a lightweight Redis key `auth:session:last_activity:{session_id}` with TTL. If Redis is unavailable or unconfigured, the system must evaluate session validity using `expires_at` (absolute expiration) and document the gap for future schema revision.

### 12.2 Discrepancy 2: `SecurityEvent` Timestamp Column
- **Observation**:
  - `12_Database_Mapping...` (§2) lists `created_at` for `security_events`.
  - The physical model (`psychhub_db.models.identity.SecurityEvent`) defines:
    ```python
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    ```
- **Impact**: Inserting `created_at` will fail.
- **Recommended Adaptation**: B01 must use `occurred_at` for all security telemetry records.

### 12.3 Discrepancy 3: `ProfessionalAuthorization.authorized_by_user_id` Nullability
- **Observation**:
  - `12_Database_Mapping...` (§3.5) notes `authorized_by_user_id` as `Nullable: Yes` with `SET NULL`.
  - The physical model (`psychhub_db.models.professionals.ProfessionalAuthorization`) defines:
    ```python
    authorized_by_user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    ```
- **Impact**: Any attempt to insert a `ProfessionalAuthorization` without a valid `authorized_by_user_id` will fail with a `NotNullViolation`.
- **Recommended Adaptation**: B04 must always pass an authenticated compliance officer's `user_id` when creating authorizations. For system-generated authorizations in automated tests, a designated system admin user ID must be supplied.

### 12.4 Discrepancy 4: `ProfessionalCredential.verification_status` Initial Default
- **Observation**:
  - `02_BE_WS03...` (§12.1.3) and `11_API_Catalogue` (§3.3) refer to initial credential verification status as `'pending'`.
  - The physical model (`psychhub_db.models.professionals.ProfessionalCredential`) explicitly defines:
    ```python
    verification_status: Mapped[str] = mapped_column(String(32), default="unverified", nullable=False)
    ```
- **Impact**: Code expecting `'pending'` will fail check constraints or state comparisons.
- **Recommended Adaptation**: B03 must initialize newly uploaded credentials with `verification_status = 'unverified'`. The status transitions to `'verified'` or `'rejected'` upon review in B04.

### 12.5 Discrepancy 5: Endpoint Path Inconsistencies for Credential Uploads
- **Observation**:
  - Spec 02 (§12.1.4) defines `POST /api/v1/professionals/credentials/{id}/upload-intent`.
  - Spec 11 (§3.2) defines `POST /api/v1/professionals/credentials/upload-url`.
  - Group A integration guide (§2) defines `POST /api/v1/professionals/credentials/upload-url`.
- **Impact**: Downstream clients or tests expecting one route may receive HTTP 404 if the other is implemented.
- **Recommended Adaptation**: B03 should implement `POST /api/v1/professionals/credentials/upload-url` as the primary canonical endpoint (in alignment with Group A integration guide and Spec 11), and provide an alias/redirect for `POST /credentials/{id}/upload-intent` to ensure 100% test compatibility.

### 12.6 Discrepancy 6: Commission Calculation & Payment Execution Boundaries
- **Observation**:
  - Spec 03 (§8.3) and Spec 13 (§5.1) describe platform commission percentages (10% standard, 7% premium) and net earning formulas.
  - `ORIGINAL_REQUEST.md` (§4, B06) explicitly commands:
    > "Do not implement payment collection or commission calculations. Do not hardcode proposed commission percentages, tariffs, subscription prices or payout rules."
- **Impact**: Implementing commission calculation engines or payment gateways in Group B violates the governing mandate.
- **Recommended Adaptation**: B06 must restrict implementation strictly to service catalogue management (creation, editing, standard duration validation, price sanity validation, active toggle, and price snapshotting for bookings). All financial ledger posting, commission deductions, and payment gateway interactions are reserved exclusively for Group E.

---

## 13. Quality Assurance & Forensic Verification Matrix (B07)

B07 must validate all implementation deliverables against this multi-tier test matrix:

```
┌──────────────────────────────────────────────────────────────────────────────────────────────────┐
│                                   MULTI-TIER QA TEST MATRIX                                      │
├────────┬─────────────────────────────┬───────────────────────────────────────────────────────────┤
│ Tier 1 │ Unit Tests                  │ Argon2id parameters, email normalization, age eligibility │
│ Tier 2 │ Integration Tests           │ Auth flow, lockout at 5 fails, global session revocation  │
│ Tier 3 │ PostgreSQL RLS Isolation    │ User profile isolation, safeguarding barrier, reset hook  │
│ Tier 4 │ End-to-End Verification     │ Onboarding FSM, R2 upload, review, 3-factor visibility    │
│ Tier 5 │ Adversarial Security Tests  │ Token replay, R2 tampering, unauth publish, guardian block│
└────────┴─────────────────────────────┴───────────────────────────────────────────────────────────┘
```

| Test ID | Test Category | Target Component | Input / Action | Expected Result |
|---|---|---|---|---|
| `UT-AUTH-01` | Unit | Argon2id Hasher | Hash password `"SecurePassword123!"` | Output matches `$argon2id$v=19$m=65536,t=3,p=4$...`; verification returns `True`. |
| `UT-AUTH-02` | Unit | Email Normalizer | Inbound `"  User.Test@Domain.COM "` | Returns `"user.test@domain.com"`; matches lower index. |
| `UT-AUTH-03` | Unit | Age Guard | Inbound DOB where `age < 13` | Raises `IneligibleAgeException` (HTTP 422 `INELIGIBLE_AGE`). |
| `UT-AUTH-04` | Unit | Adolescent Bracket | Inbound DOB where `13 <= age <= 17` | Sets `age_bracket = "13-17"`; registration allowed. |
| `UT-AUTH-05` | Unit | Permission Union | User with roles `client` + `professional` | Principal contains union of both role permission sets. |
| `UT-AUTH-06` | Unit | Audit HMAC Stripping | URL with `X-Amz-Signature=abcd1234` | Strips all query tokens; persists clean storage path. |
| `IT-REG-01` | Integration | Registration Flow | Register -> Verify Email Token | User transitions `pending_verification` -> `active`; `account_status_history` logged. |
| `IT-AUTH-02` | Integration | Brute-Force Lockout | 5 consecutive invalid passwords | 5th failure sets `locked_until = now() + 15m`; 6th attempt returns HTTP 423 with `Retry-After`. |
| `IT-SESS-03` | Integration | Session Revocation | Password reset with 3 active sessions | All 3 sessions marked `is_revoked = True`; old cookies return HTTP 401. |
| `RLS-ISO-01` | RLS | User Isolation | User A queries User B's `user_profiles` | PostgreSQL RLS returns exactly `0 rows`. |
| `RLS-ISO-02` | RLS | Safeguarding Barrier | `platform_admin` queries `safeguarding_cases`| PostgreSQL RLS returns exactly `0 rows`. Access denied. |
| `RLS-ISO-03` | RLS | Connection Sanitization | Checkout -> set GUCs -> checkin -> checkout | `current_setting('app.current_user_id', true)` evaluates to `""`. Zero leak. |
| `E2E-VER-01` | E2E | Vetting Lifecycle | Application -> Upload -> Review -> Issue | Authorization issued; profile discoverable; license lapse unpublishes but keeps user active. |
| `E2E-VIS-02` | E2E | 3-Factor Conjunction | Authorize pro; set `is_published=True`; 0 services | Profile returns HTTP 404 in public search. Unlocked when 1 service added. |
| `SEC-ADV-01` | Security | Token Replay | Re-submitting consumed verification token | HTTP 400 Bad Request (`TOKEN_ALREADY_USED`). |
| `SEC-ADV-02` | Security | Guardian Rejection | Register attempting `role = 'guardian'` | HTTP 400 Bad Request. Guardian concepts strictly rejected. |

---

## 14. Features Discovered

The following comprehensive inventory documents all features discovered across the Wave 1 Group B and Group A specification sets:

## Features Discovered
| # | Category | Feature | Description | Inputs | Outputs | Error Behavior | Discovered Via |
|---|----------|---------|-------------|--------|---------|----------------|----------------|
| 1 | Identity | User Registration | Creates user anchor with pending verification, profile, and default client role | Registration JSON (email, password, DOB, name, intent) | HTTP 201 Created with user ID & pending_verification | HTTP 409 if email taken, HTTP 422 if age < 13 or weak password | Spec 01 §2.1, Spec 11 §2.1 |
| 2 | Identity | Case-Insensitive Email Normalization | Trims whitespace, lowercases email, and checks unique index | Raw email string | Canonical lowercase email string | HTTP 409 EMAIL_ALREADY_EXISTS on collision | Spec 01 §2.1, DB models identity.User |
| 3 | Identity | Age Verification & Ineligibility Guard | Evaluates age from DOB; blocks under-13; brackets 13-17 | Date of birth (YYYY-MM-DD) | UserProfile.age_bracket ("13-17" or "18+") | HTTP 422 INELIGIBLE_AGE for age < 13 | Spec 01 §2.1, ORIGINAL_REQUEST.md R7 |
| 4 | Identity | Email Verification Token Issuance | Generates 32-byte secure token, hashes with SHA-256, sets 24h expiry | User registration event | Stored EmailVerification record & emailed link | N/A (Internal generation) | Spec 01 §2.2, DB models identity.EmailVerification |
| 5 | Identity | Email Verification Confirmation | Consumes verification token, marks email verified, activates account | Raw token string | HTTP 200 OK, account_status="active" | HTTP 400 TOKEN_ALREADY_USED, HTTP 410 TOKEN_EXPIRED | Spec 01 §2.2, Spec 11 §2.2 |
| 6 | Identity | Account Status Audit Logging | Records all status changes in account_status_history | User status change event | AccountStatusHistory record | Transaction rolled back on insert failure | Spec 01 §2.2, DB models identity.AccountStatusHistory |
| 7 | Auth | Argon2id Password Hashing | OWASP parameters (m=64MB, t=3, p=4, salt=16B) | Cleartext password | Modular crypt format Argon2id hash | ValueError on invalid password format | Spec 01 §1.2, §3.1 |
| 8 | Auth | Password Verification & Constant-Time Dummy Hash | Authenticates credentials; runs dummy hash on missing user to prevent timing attack | Email and cleartext password | Authenticated user record or failure | HTTP 401 INVALID_CREDENTIALS | Spec 01 §3.1 |
| 9 | Auth | Brute-Force Rate Limiting | Sliding window token bucket enforcing max 10 attempts per minute per IP/email | IP address, normalized email | Request allowance | HTTP 429 Too Many Requests | Spec 01 §3.1, Security Foundation Spec |
| 10 | Auth | Account Lockout FSM | Locks account for 15 minutes after 5 consecutive failed login attempts | Failed login event | locked_until timestamp set; HTTP 423 | HTTP 423 Locked with Retry-After header | Spec 01 §3.1, DB models identity.User |
| 11 | Auth | Account Status Auth Guard | Blocks authentication if account is suspended or deactivated | Inbound credentials | Allowed if active or pending_verification | HTTP 403 ACCOUNT_SUSPENDED or ACCOUNT_DEACTIVATED | Spec 01 §3.1 |
| 12 | Auth | Ephemeral Password Reset Request | Zero-enumeration reset token generation; 15-minute TTL in cache | Email address | HTTP 200 OK generic message | Always 200 OK to prevent user enumeration | Spec 01 §3.2, Spec 11 §2.5 |
| 13 | Auth | Password Reset Execution & Global Revocation | Resets password with valid token and revokes all active sessions | Reset token, new password | HTTP 200 OK; all user sessions revoked | HTTP 400 INVALID_OR_EXPIRED_RESET_TOKEN | Spec 01 §3.2, Spec 11 §2.6 |
| 14 | Sessions | Stateful Session Creation | Issues 32-byte CSPRNG token, stores SHA-256 hash in auth_sessions | User ID, IP address, user-agent | Session record + psychhub_session cookie | HTTP 500 on session generation failure | Spec 01 §4.1, DB models identity.AuthSession |
| 15 | Sessions | Secure Cookie Injection | Sets HttpOnly, Secure, SameSite=Lax, Path=/ cookie | Raw session token | Set-Cookie response header | Browser rejects if insecure transport | Spec 01 §4.1, Group A Security Spec |
| 16 | Sessions | Bearer Token Fallback Compatibility | Accepts Authorization: Bearer <token> for non-browser API clients | Authorization header | Resolved session context | HTTP 401 Unauthorized if token invalid | Spec 01 §4.3, ORIGINAL_REQUEST.md R1 |
| 17 | Sessions | Dual-Expiry Session Enforcement | Validates 24-hour inactivity idle timeout AND 7-day absolute ceiling | Active session record, current time | Validated session or revocation | HTTP 401 SESSION_IDLE_TIMEOUT or SESSION_EXPIRED | Spec 01 §4.3, Spec 05 §2 |
| 18 | Sessions | Sliding Activity Window | Updates session last_activity if idle time > 5 minutes | Authenticated request | Updated last_activity timestamp | Ignored if session is already revoked | Spec 01 §4.3 |
| 19 | Sessions | User Logout | Marks current session revoked and clears browser cookie | Logout request + active cookie | HTTP 200 OK + Max-Age=0 cookie | HTTP 401 if session already revoked | Spec 01 §4.4, Spec 11 §2.4 |
| 20 | Sessions | Global Session Revocation | Revokes all active sessions for current user | Authenticated user request | HTTP 200 OK; all sessions marked revoked | HTTP 401 if caller unauthenticated | Spec 01 §4.4, Spec 11 §2.7 |
| 21 | RBAC | System Roles Taxonomy | Implements 11 canonical roles (client, professional, verifier, etc.) | Role seeding / user role assignments | Role capability sets | HTTP 403 on role unauthorized operations | Spec 01 §5.1, Spec 10 §2 |
| 22 | RBAC | Dynamic In-Memory Permission Union | Computes union of permissions across multiple assigned roles | UserRole list | AuthenticatedPrincipal.permissions set | Default-deny if permission missing | Spec 01 §5.2, Spec 10 §3 |
| 23 | RBAC | Multi-Role Possession | Allows single user anchor to hold multiple concurrent roles | UserRole assignments | Combined capabilities (e.g. client + pro) | Prohibited self-grant of elevated roles | Spec 01 §1.2, Spec 04 §2 |
| 24 | RBAC | Zero Inherent Professional Privilege | Selecting pro role during onboarding does not grant pro permissions | Registration account_intent | Role remains client until authorization | Unauthorized access to pro endpoints blocked | Spec 01 §1.2, ORIGINAL_REQUEST.md R2 |
| 25 | RLS | Transaction-Local RLS Context Injection | Executes SET LOCAL app.current_user_id and app.current_role | AuthenticatedPrincipal | Transaction-bound PostgreSQL GUCs | Rollback cleanses GUCs automatically | Spec 01 §6, Group A Contract 1 |
| 26 | RLS | Connection Pool Checkin Sanitization | Executes RESET ALL on connection return to pool | Pooled database connection | Cleansed physical connection | Prevents cross-session context poisoning | Spec 01 §6.2, Group A Contract 1 §7 |
| 27 | RLS | User Profile Owner Policy | PostgreSQL RLS policy restricting profile access to owner or admin | User profile query | Filtered rowset (0 rows if unauthorized) | SQL query returns 0 rows (invisible) | Spec 10 §5.1, test_rls_isolation.py |
| 28 | RLS | Safeguarding Lead Isolation Policy | Restrictive RLS policy barring platform admins from safeguarding cases | Safeguarding case query | Filtered rowset (0 rows for platform_admin) | SQL query returns 0 rows | Spec 10 §5.3, ORIGINAL_REQUEST.md R2 |
| 29 | Onboarding | Professional Application Initialization | Initializes application in draft state; creates draft profile | Category ID/code, personal statement | HTTP 201 Created (ProfessionalApplication) | HTTP 409 ACTIVE_APPLICATION_EXISTS | Spec 02 §2.1, Spec 11 §3.1 |
| 30 | Onboarding | Reapplication Cooldown Guard | Blocks new application creation within 90 days of rejection | User ID, application history | Allowed if cooldown passed | HTTP 429 APPLICATION_COOLDOWN_ACTIVE | Spec 02 §2.2, Spec 15 UDR-B-07 |
| 31 | Storage | Presigned Credential Upload Negotiation | Generates 15-min presigned PUT URL for Cloudflare R2 | File name, MIME, size (<=20MB), SHA-256 | Presigned PUT URL + storage_ref | HTTP 422 INVALID_MIME_OR_SIZE | Spec 02 §5, Group A Contract 4 |
| 32 | Storage | Credential Document Confirmation | Confirms R2 object exists via head_object and persists metadata | storage_ref, sha256_checksum, credential_id | HTTP 201 Created (CredentialDocument) | HTTP 400 OBJECT_NOT_FOUND if absent in R2 | Spec 02 §5.2, Spec 11 §3.3 |
| 33 | Storage | Zero-Binary PostgreSQL Guarantee | Prohibits BYTEA storage; persists only storage_ref and checksums | Upload confirmation | Relational metadata row | Binary column usage rejected | Spec 02 §1.2, Group A Contract 4 |
| 34 | Onboarding | Application Submission Guard | Validates statement >= 50 chars and mandatory licenses with future expiry | Submission request | HTTP 200 OK, status="submitted" | HTTP 422 MISSING_MANDATORY_CREDENTIALS | Spec 02 §3.2, Spec 11 §3.4 |
| 35 | Onboarding | Application Withdrawal | Allows applicant to withdraw application non-punitively before decision | Withdrawal request | HTTP 200 OK, status="withdrawn" | HTTP 400 APPLICATION_LOCKED if terminal | Spec 02 §2.2, Spec 11 §3.6 |
| 36 | Verification | Reviewer Application Claim | Verifier claims application; locks reviewer_user_id | Application ID, Verifier Principal | HTTP 200 OK, status="under_review" | HTTP 403 SELF_REVIEW_PROHIBITED, HTTP 409 | Spec 02 §6.1, Spec 11 §3.8 |
| 37 | Verification | Self-Review Prohibition | Strictly bars applicant from claiming or reviewing own application | Application ID, Reviewer ID | Denied if reviewer == applicant | HTTP 403 SELF_REVIEW_PROHIBITED | Spec 02 §6.1, Spec 14 IT-AUTH-02 |
| 38 | Verification | Presigned Credential Download Negotiation | Verifier requests 15-min presigned GET URL with mandatory reason | Document ID, access_reason (>=10 chars) | Presigned GET URL (900s) | HTTP 422 ACCESS_REASON_INVALID (<10 chars) | Spec 02 §5.3, Spec 11 §3.9 |
| 39 | Verification | Sensitive Access Audit Logging | Synchronously logs credential inspection with HMAC query stripped | Document access event, reason, user ID | SensitiveAccessEvent record | Access aborted if audit log write fails | Spec 02 §5.3, Group A Contract 5 |
| 40 | Verification | Presigned URL HMAC Query Token Stripping | Sanitizes presigned URLs before persisting to audit tables | Full presigned URL string | Sanitized storage path string | Regex cleansing strips X-Amz-Signature | Spec 02 §5.3, Spec 14 UT-AUTH-06 |
| 41 | Verification | Primary-Source Verification Recording | Records regulatory license lookup details and verification method | Credential ID, status, notes, recheck_date | CredentialVerification record | HTTP 422 on invalid status | Spec 02 §7, DB models CredentialVerification |
| 42 | Verification | Request Changes Lifecycle | Verifier requests changes with deficiency notes; unlocks upload slots | Application ID, deficiency notes, flagged IDs | HTTP 200 OK, status="changes_requested" | HTTP 422 NOTES_TOO_SHORT (<10 chars) | Spec 02 §8.1, Spec 11 §3.11 |
| 43 | Verification | Resubmission of Deficient Credentials | Applicant uploads replacement documents for flagged credentials | Resubmission request | HTTP 200 OK, status="under_review" | HTTP 400 FLAGGED_CREDENTIALS_INCOMPLETE | Spec 02 §8.2, Spec 11 §3.5 |
| 44 | Verification | Abandoned Application Expiration Sweeper | Closes applications in changes_requested with no activity for >30 days | Scheduled hourly sweeper | Status transitioned to "withdrawn" | None (Background sweeper) | Spec 02 §2.2, Spec 14 E2E-VER-01 |
| 45 | Verification | Application Approval & Authorization Pipeline | Approves application, creates ProfessionalAuthorization, grants pro role | Application ID, approval decision notes | HTTP 200 OK, pro role granted | HTTP 400 UNVERIFIED_CREDENTIALS_REMAIN | Spec 02 §9.1, Spec 11 §3.12 |
| 46 | Verification | Application Rejection | Rejects application for statutory ineligibility; triggers 90-day cooldown | Application ID, decision reason | HTTP 200 OK, status="rejected" | HTTP 422 REASON_REQUIRED | Spec 02 §9.2, Spec 11 §3.13 |
| 47 | Authorization | Decoupled Identity and Practice Authorization | Authorization lifecycle mutations leave users.account_status active | Suspension/revocation event | Authorization status mutated; user active | Never set users.account_status=suspended | Spec 02 §1.2, ORIGINAL_REQUEST.md R4 |
| 48 | Authorization | Impose Practice Restrictions | Sets scope conditions on practitioner (e.g. "Adults Only") | Profile ID, restrictions text/json | HTTP 200 OK, status="restricted" | HTTP 403 if caller not clinical director | Spec 02 §10.1, Spec 11 §3.14 |
| 49 | Authorization | Authorization Disciplinary Suspension | Freezes practice privileges, unpublishes profile, preserves user account | Profile ID, disciplinary reference | HTTP 200 OK, status="suspended" | HTTP 403 if caller lacks compliance role | Spec 02 §10.2, Spec 11 §3.15 |
| 50 | Authorization | Authorization License Reinstatement | Reinstates practice privileges if unexpired license exists | Profile ID, reinstatement justification | HTTP 200 OK, status="authorized" | HTTP 400 LICENSE_EXPIRED | Spec 02 §10.3, Spec 11 §3.16 |
| 51 | Authorization | Automated License Expiration Sweeper | Hourly background sweep sets status="expired" and unpublishes profile | Scheduled cron sweep | authorization_status="expired", is_published=False | None (Background sweeper) | Spec 02 §10.4, Spec 14 E2E-VER-01 |
| 52 | Authorization | Regulatory Deregistration Revocation | Permanently strips professional role and unpublishes profile | Profile ID, statutory order reference | HTTP 200 OK, status="revoked" | HTTP 403 if unauthorized caller | Spec 02 §10.5, Spec 11 §3.17 |
| 53 | Profiles | Private Profile Management | Practitioner reads and updates professional title, bio, headline, rates | Profile update DTO | HTTP 200 OK with updated profile DTO | HTTP 422 on invalid bio length or rate | Spec 03 §3.1, Spec 11 §4.2 |
| 54 | Profiles | Presigned Avatar Photo Upload | Generates 15-min presigned PUT URL for public avatar (<=5MB) | File name, MIME (JPEG/PNG/WebP), size | Presigned upload URL + storage_ref | HTTP 422 INVALID_MIME_OR_SIZE | Spec 03 §3.2, Spec 11 §4.5 |
| 55 | Profiles | Avatar Photo Confirmation | Confirms avatar upload and generates public CDN URL | storage_ref, sha256_checksum | HTTP 200 OK with CDN avatar URL | HTTP 400 OBJECT_NOT_FOUND | Spec 03 §3.2, Spec 11 §4.6 |
| 56 | Profiles | Explicit Directory Profile Publishing | Sets is_published=True iff statutory authorization active and services >= 1 | Publish request | HTTP 200 OK, is_published=True | HTTP 403 AUTHORIZATION_REQUIRED, 422 NO_SERVICES | Spec 03 §4, Spec 11 §4.3 |
| 57 | Profiles | Explicit Directory Profile Unpublishing | Allows practitioner to temporarily unpublish profile (vacation mode) | Unpublish request | HTTP 200 OK, is_published=False | None | Spec 03 §9, Spec 11 §4.4 |
| 58 | Discovery | 3-Factor Public Directory Visibility Enforcement | Filters directory search to profiles satisfying all 3 factors | Search query parameters | Paginated list of visible practitioner DTOs | Unmatched profiles omitted from results | Spec 03 §4.1, ORIGINAL_REQUEST.md R5 |
| 59 | Discovery | Public Profile Single Lookup Guard | Single profile lookup returns 404 unless all 3 factors satisfied | Profile ID or vanity slug | HTTP 200 OK with public profile DTO | HTTP 404 NOT_FOUND if any factor fails | Spec 03 §4.1, Spec 11 §4.8 |
| 60 | Discovery | Multi-Facet Search & Filtering | Filters directory by category, specialty, language, price, session type | Query parameters (category, specialty, etc.) | PaginatedResponse[DirectoryItemDTO] | HTTP 422 on invalid filter params | Spec 03 §6.1, Spec 11 §4.7 |
| 61 | Discovery | Application-Tier Specialties Taxonomy | Maps clinical specialties using SpecialtyEnum without DB migration | Specialty query array | Filtered matching practitioners | HTTP 422 on invalid specialty code | Spec 03 §5.2, Spec 09 §2.2 |
| 62 | Discovery | Composite Vanity URL Routing | Routes /p/{slug}-{short_uuid} via trailing 8-hex UUID prefix with 301 redirect | URL path slug | Profile DTO or HTTP 301 canonical redirect | HTTP 404 if profile not found or invisible | Spec 03 §10.1, Spec 09 §4.1 |
| 63 | Discovery | SEO Structured Data Generation | Emits OpenGraph and Schema.org MedicalBusiness JSON-LD metadata | Public profile query | Rich HTML head meta and JSON-LD script | Omitted for unpublished profiles | Spec 03 §10.2, Spec 09 §4.2 |
| 64 | Services | Service Package Creation | Creates consultation service with validated type, duration, and price | Service creation DTO | HTTP 201 Created (ProfessionalServiceDTO) | HTTP 422 INVALID_DURATION or INVALID_PRICE | Spec 03 §7, Spec 11 §4.9 |
| 65 | Services | Standard Duration Increments Guard | Enforces duration_minutes in {30, 50, 60, 90} | Duration integer | Validated duration integer | HTTP 422 INVALID_DURATION | Spec 03 §7.1, DB ck_pro_service_duration |
| 66 | Services | Pricing Guardrails Enforcement | Enforces price == 0.00 OR 500.00 <= price <= 50,000.00 KES | Price Decimal | Validated price Decimal | HTTP 422 INVALID_PRICE | Spec 03 §8.1, DB ck_pro_service_price |
| 67 | Services | Pro-Bono Session Anti-Abuse Control | Allows KES 0.00 for consultation/individual therapy; max 1 per client | Client ID, Practitioner ID, Price=0 | Allowed if first consultation | HTTP 422 PRO_BONO_LIMIT_EXCEEDED | Spec 03 §8.2 |
| 68 | Services | Immutable Booking Price Snapshotting | Freezes service price and currency into Booking.price_snapshot | Booking creation event | Immutable snapshot fields in Booking | Price updates never alter past bookings | Spec 03 §8.4, Spec 13 §4 |
| 69 | Services | Service Deactivation & Auto-Unpublish Hook | Soft-deactivates service; unpublishes profile if 0 active services remain | Service ID, is_active=False | HTTP 200 OK; profile unpublished if count=0 | None | Spec 03 §4.2, Spec 11 §4.10 |
| 70 | Shared | Group A Response Envelope Wrapping | Envelopes all responses in StandardResponse[T] or PaginatedResponse[T] | Response payload | Formatted response envelope with meta | ErrorResponse envelope on exceptions | Group A Contract 3 |
| 71 | Shared | Group A Audit Event Publishing | Publishes audit event envelopes to audit_events table | Domain audit event | Persisted immutable audit record | Write failure aborts critical mutations | Group A Contract 5 |
| 72 | Shared | Transactional Outbox Domain Event Emission | Inserts domain event into outbox table within same DB transaction | Approved/authorized domain event | Outbox table record for async relay | Enclosing transaction aborts on failure | Group A Contract 6 |

---

## 15. Edge Cases

The following matrix documents observable system behavior across critical edge cases:

## Edge Cases
| # | Feature | Input | Observed Behavior |
|---|---------|-------|-------------------|
| 1 | Registration | Email with leading/trailing whitespace and mixed case: `"  Jane.Doe@Example.COM  "` | System trims and converts to `"jane.doe@example.com"`, matching `ix_users_lower_email` index without collision. |
| 2 | Registration | Age calculation where `age = 12 years 364 days` | Evaluated as $< 13$; immediately rejected with HTTP 422 Unprocessable Entity (`INELIGIBLE_AGE`). |
| 3 | Registration | Age calculation where `age = 13 years 0 days` | Registration succeeds; `user_profiles.age_bracket` is set to `"13-17"`. |
| 4 | Registration | Age calculation where `age = 17 years 364 days` | Registration succeeds; `user_profiles.age_bracket` remains `"13-17"`. |
| 5 | Registration | Age calculation where `age = 18 years 0 days` | Registration succeeds; `user_profiles.age_bracket` is set to `"18+"`. |
| 6 | Registration | Registration attempt with `role = "guardian"` or guardian dashboard request | System rejects request with HTTP 400 Bad Request; guardian account modules strictly barred. |
| 7 | Authentication | Login attempt for non-existent email address | System executes dummy Argon2id computation with identical parameters before returning HTTP 401 (`INVALID_CREDENTIALS`), preventing timing attacks. |
| 8 | Authentication | Exactly 4 consecutive invalid password submissions | `failed_login_attempts` increments to 4; `locked_until` remains `NULL`; returns HTTP 401. |
| 9 | Authentication | 5th consecutive invalid password submission | `failed_login_attempts` reaches 5; `locked_until` is set to `now() + 15 minutes`; emits `auth.account.locked`; returns HTTP 423. |
| 10 | Authentication | 6th login attempt submitted 2 minutes after lockout with correct password | Rejected immediately without verifying password; returns HTTP 423 Locked with `Retry-After: 780`. |
| 11 | Authentication | Login attempt 16 minutes after lockout with correct password | Lockout window elapsed; password verified; `failed_login_attempts` reset to 0; `locked_until` cleared; returns HTTP 200. |
| 12 | Authentication | Inbound login with `users.account_status = 'pending_verification'` | Authentication succeeds; session cookie issued; client restricted to email verification and draft profile routes. |
| 13 | Authentication | Inbound login with `users.account_status = 'suspended'` | Authentication blocked immediately; returns HTTP 403 Forbidden (`ACCOUNT_SUSPENDED`). |
| 14 | Authentication | Inbound login with `users.account_status = 'deactivated'` | Authentication blocked immediately; returns HTTP 403 Forbidden (`ACCOUNT_DEACTIVATED`). |
| 15 | Sessions | Session accessed 24 hours and 1 second after last activity | Session fails idle check; marked `is_revoked = True, revocation_reason = 'idle_timeout'`; returns HTTP 401 (`SESSION_IDLE_TIMEOUT`). |
| 16 | Sessions | Session accessed continuously for 7 days and 1 second | Session fails absolute lifetime check; marked `is_revoked = True`; returns HTTP 401 (`SESSION_EXPIRED`). |
| 17 | Sessions | Password reset executed for user with 3 active browser sessions | All 3 sessions updated to `is_revoked = True, revocation_reason = 'password_reset'`; old cookies return HTTP 401 on next request. |
| 18 | Sessions | Authenticated request without `psychhub_session` cookie but with valid `Authorization: Bearer <token>` | Backend extracts bearer token, hashes with SHA-256, validates against `auth_sessions`, and injects principal successfully. |
| 19 | RBAC | User possessing both `client` and `professional` roles | `AuthenticatedPrincipal` resolves the union set of permissions; user can both book therapy and manage clinical services. |
| 20 | RBAC | Client selecting professional intent during registration | Role assigned is strictly `client`; zero professional practice permissions conferred until BE-WS03 authorization approved. |
| 21 | RLS | User A querying `user_profiles` for User B's `user_id` | PostgreSQL RLS policy `p_user_profiles_owner` filters query; returns exactly 0 rows. |
| 22 | RLS | Platform administrator querying `safeguarding_cases` table | Restrictive RLS policy blocks query; returns exactly 0 rows, completely isolating clinical safeguarding disclosures. |
| 23 | RLS | Connection returned to pool and checked out for unauthenticated request | Pool listener executes `RESET ALL`; `current_setting('app.current_user_id', true)` evaluates to `""`; zero context bleed. |
| 24 | Storage | Credential upload requested with file size of 20,971,521 bytes (20 MB + 1 byte) | Server rejects request with HTTP 422 Unprocessable Entity (`FILE_SIZE_EXCEEDS_LIMIT`). |
| 25 | Storage | Credential upload requested with MIME `application/x-msdownload` (.exe) | Server rejects request with HTTP 422 Unprocessable Entity (`INVALID_MIME_TYPE`). |
| 26 | Storage | Presigned upload URL generated; client uploads binary with mismatched SHA-256 | Cloudflare R2 rejects PUT with HTTP 400 Bad Digest / ChecksumMismatch. |
| 27 | Storage | Presigned credential download requested without `access_reason` or with reason of 8 characters | Server rejects request with HTTP 422 Unprocessable Entity (`ACCESS_REASON_TOO_SHORT`); zero download URL generated. |
| 28 | Storage | Credential download URL generated and logged to audit table | Audit logger strips `X-Amz-Signature` and HMAC parameters; logs only sanitized canonical path. |
| 29 | Onboarding | Verifier attempts to claim review on their own professional application | Guard checks `reviewer_user_id == applicant_user_id`; returns HTTP 403 Forbidden (`SELF_REVIEW_PROHIBITED`). |
| 30 | Onboarding | Application submitted with category `clinical_psychologist` but no credential of type `license` | Validation fails; returns HTTP 422 Unprocessable Entity (`MISSING_MANDATORY_CREDENTIALS`). |
| 31 | Onboarding | Application submitted with mandatory license whose `expiry_date` is in the past | Validation fails; returns HTTP 422 Unprocessable Entity (`LICENSE_EXPIRED`). |
| 32 | Onboarding | Application in `changes_requested` receives no applicant upload for 31 days | Background sweeper detects `now() > updated_at + 30 days`; transitions application to `withdrawn`. |
| 33 | Authorization | Professional authorization suspended due to clinical ethics complaint | `ProfessionalAuthorization.authorization_status` set to `suspended`; `is_published` set to `False`; `users.account_status` remains `active`. |
| 34 | Authorization | Professional authorization license reaches `expires_at` without renewal | Hourly sweeper sets status to `expired`; `is_published` set to `False`; bookings frozen; `users.account_status` remains `active`. |
| 35 | Visibility | Practitioner has active authorization, `is_published = True`, but 0 active services | 3-factor conjunction evaluates to False ($\mathcal{F}_3$ fails); profile excluded from public search; direct GET returns HTTP 404. |
| 36 | Visibility | Practitioner adds 1 active service to profile from Edge Case 35 | 3-factor conjunction evaluates to True; profile instantly discoverable in search and accessible via vanity URL. |
| 37 | Services | Practitioner attempts to create service with duration of 45 minutes | Validator checks allowed increments `{30, 50, 60, 90}`; rejects with HTTP 422 Unprocessable Entity (`INVALID_DURATION`). |
| 38 | Services | Practitioner attempts to create service with price of KES 250.00 | Validator checks floor price ($0.00$ or $\ge 500.00$); rejects with HTTP 422 Unprocessable Entity (`PRICE_BELOW_FLOOR`). |
| 39 | Services | Practitioner attempts to create service with price of KES 75,000.00 | Validator checks ceiling price ($\le 50,000.00$); rejects with HTTP 422 Unprocessable Entity (`PRICE_EXCEEDS_CEILING`). |
| 40 | Services | Client attempts to book second pro-bono (KES 0.00) session with same practitioner | Anti-abuse guard detects prior pro-bono booking; rejects with HTTP 422 Unprocessable Entity (`PRO_BONO_LIMIT_EXCEEDED`). |
| 41 | Services | Practitioner increases price of active service from KES 3,000 to KES 5,000 | Existing booking retains immutable `Booking.price_snapshot = 3000.00`; new bookings reflect KES 5,000. |
| 42 | Vanity Routing | User requests `/p/dr-jane-doe-clinical-psychologist-e4b2a1c0` where slug text was modified to `/p/dr-jane-e4b2a1c0` | Router parses trailing 8 hex chars `e4b2a1c0`, finds profile, matches 3-factor visibility, and issues HTTP 301 redirect to canonical URL. |
| 43 | Email Verification | User re-submits previously consumed email verification token | Query fails condition `is_used = False`; detects matched token; returns HTTP 400 Bad Request (`TOKEN_ALREADY_USED`). |
| 44 | Email Verification | User submits email verification token 25 hours after issuance | Query fails condition `expires_at > now()`; detects expired token; returns HTTP 410 Gone (`TOKEN_EXPIRED`). |
| 45 | Password Reset | User attempts to reset password using OWASP Top 100 common password `"password123456"` | Password complexity validator rejects breached dictionary password; returns HTTP 422 Unprocessable Entity. |

---

## 16. Unresolved Decision Register & Boundary Invariants Summary

In strict compliance with Wave 1 Mandatory Boundaries, the following open policy items are documented with working assumptions pending formal governance sign-off:

| Decision ID | Workstream | Item / Question | Wave 1 Working Baseline Assumption | Required Authority |
|---|---|---|---|---|
| `UDR-B-01` | BE-WS03 | Kenyan Regulatory Board Recognition & Legal Standing | KMPDC Cap 253, KCPA Act No. 14 of 2014, NCK, KNASW form the baseline (`[NEEDS CONFIRMATION & APPROVAL]`). Manual registry verification used where API unavailable. | PsychHub Legal Counsel & Chief Medical Officer |
| `UDR-B-02` | BE-WS03 | Professional Indemnity / Malpractice Insurance Thresholds | Mandatory for clinical categories (KES 10M Psychiatrists, KES 5M Psychologists, KES 2M Counselors). `[NEEDS CONFIRMATION & APPROVAL]`. | Risk & Compliance Committee |
| `UDR-B-03` | BE-WS02 | Adolescent (13–17) Teleconsultation Safeguarding & Consent | Age $\ge 13$ permitted to register with `age_bracket='13-17'`; NO guardian accounts or dashboards exist. Gated clinical consent workflow. | Clinical Governance Board & DPO |
| `UDR-B-04` | BE-WS02 | Production Session Lifetimes & Idle Limits | 24-hour inactivity idle timeout (`last_activity + 24h`) and 7-day absolute ceiling (`created_at + 7d`) stored in `auth_sessions`. | Platform Security Lead (Agent A00) |
| `UDR-B-05` | BE-WS02 | Ephemeral Password Reset & Email Verification Token Storage | Single-use email tokens in PostgreSQL `email_verifications`; ephemeral password reset tokens in Redis cache with 15-minute TTL. | Shared Architecture Group (Group A) |
| `UDR-B-06` | BE-WS04 | Multi-Currency Settlement & Real-Time Forex Handling | Default currency `'KES'`. Prices stored as fixed `NUMERIC(12,2)`. Diaspora currency conversion executed in Group E payment gateway. | Group E Finance Lead & Product Lead |
| `UDR-B-07` | BE-WS03 | Verification Rejection Cooldown & Appeals Process | Rejected applicants undergo mandatory 90-day cooldown before submitting new application. Support ticket appeals. | Head of Clinical Onboarding (Group F) |

---

## 17. Conclusion & Implementation Readiness

1. **Specification Completeness**: The Wave 1 Group B and Group A specification suite provides an exhaustive, forensically audited baseline covering every state machine, entity model, API endpoint, validation rule, error behavior, and security invariant required for Group B execution.
2. **Implementation Readiness**: The division of labor across B01 through B07 is clearly delineated, with zero overlapping file ownership or unassigned responsibilities.
3. **Execution Caution**: Workers must strictly observe the Phase 5 physical database column names (`session_token_hash`, `occurred_at`, `verification_status = 'unverified'`), enforce the 3-factor visibility conjunction, respect the decoupled identity lifecycle, and avoid implementing payment or commission calculation logic in Group B.

Group B is fully prepared to commence Phase 6 Batch 1 implementation.
