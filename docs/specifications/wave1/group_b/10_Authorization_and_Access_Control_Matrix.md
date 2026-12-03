# PsychHub Backend Engineering Specification — Deliverable 10: Authorization & Access Control Matrix

**Document Version:** 1.0.0  
**Status:** Implementation-Ready Engineering Specification  
**Workstream:** BE-WS02 (Identity, Authentication & Authorization)  
**Agent Ownership:** Agent B01 (Registration, Authentication & Sessions) & Agent B02 (Roles, Permissions & Authorization)  
**Target File Path:** `docs/specifications/wave1/group_b/10_Authorization_and_Access_Control_Matrix.md`  
**Governing Documents:**  
- `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md`  
- `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator_group_b\PROJECT.md`  
- `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_b_identity\analysis.md`  
- Group A Shared Contract Catalogue (`contracts.auth.principal.v1`, `contracts.database.session.v1`)  
- Phase 5 Database Engineering Baseline (`psychhub_db.models.identity`, `roles.sql`, `apply_rls.py`)  

---

## 1. Executive Summary & Authorization Architecture

PsychHub enforces a **Dual-Layer Defense-in-Depth Authorization Architecture**:
1. **Layer 1: Application-Level Role-Based Access Control (RBAC)**
   - Enforced at the FastAPI route boundary via declarative dependency injection guards (`require_roles([...])`, `require_permissions([...])`).
   - Evaluates active caller capabilities against the canonical `AuthenticatedPrincipal` injected into route handlers.
   - Leverages a **code-defined RBAC-to-Permission mapping** that satisfies Group A Contract 2 without modifying Phase 5 database models.
2. **Layer 2: Database-Level Row-Level Security (RLS)**
   - Enforced inside the PostgreSQL storage engine via transaction-local PostgreSQL session GUCs (`SET LOCAL app.current_user_id` and `SET LOCAL app.current_role`).
   - Guarantees horizontal tenant and resource isolation even if an application route check were omitted or misconfigured.
   - Strictly isolates safeguarding cases, credential documents, and clinical intake notes from unauthorized roles—including platform administrators.

---

## 2. Master System Roles Taxonomy

In alignment with Phase 5 database seed scripts (`database/src/psychhub_db/security/roles.sql` and `database/scripts/setup_roles.py`), the platform defines the following authoritative system roles:

| Role Name | Scope & Authority | Primary Responsibilities | Administrative Tier |
|---|---|---|---|
| `client` | Standard Platform User | Accesses psychoeducational content, books clinical consultations, manages personal profile and intake records. | User Tier |
| `professional` | Verified Practitioner | Manages professional directory profile, publishes authorized services, hosts clinical consultations, maintains clinical case notes for assigned clients. | Professional Tier |
| `support_agent` | Customer Support Specialist | Handles user support tickets, views non-clinical account profiles, assists with billing queries. | Staff Tier |
| `moderator` | Community Safety Specialist | Moderates peer forum discussions, community questions, and public course reviews. | Staff Tier |
| `compliance_officer` | Credential Verification Specialist | Inspects submitted practitioner credentials, medical licenses, and degree certificates; conducts identity verification checks. | Governance Tier |
| `clinical_director` | Senior Clinical Governance Authority | Approves or revokes professional authorizations, investigates clinical practice complaints, audits practitioner standards. | Executive Governance Tier |
| `safeguarding_officer` | Child & Vulnerable Adult Investigator | Investigates assigned safeguarding reports, child safety alerts, and self-harm incidents. | High-Security Clinical Tier |
| `safeguarding_lead` | Chief Safeguarding Officer | Oversees all safeguarding workflows, assigns cases to officers, interfaces with statutory child protection authorities. | High-Security Clinical Tier |
| `financial_controller` | Accounting & Treasury Officer | Audits financial transactions, configures platform fee percentages, approves professional payout batches. | Finance Tier |
| `platform_admin` | Operational Platform Administrator | Manages user account statuses (suspensions/reactivations), configures global feature flags, monitors system telemetry. | Systems Tier |
| `super_admin` | Infrastructure Technical Root | System maintenance, schema migrations, secret rotation, low-level technical disaster recovery. | Root Systems Tier |

---

## 3. Granular Permission Catalog (Code-Defined)

To satisfy Group A Contract 2 (`AuthenticatedPrincipal.permissions: Set[str]`) without adding database tables in Wave 1, permissions are catalogued as structured string tokens conforming to `domain:action[:scope]`:

```
Domain: identity | profile | pro_app | credential | service | booking | clinical | safeguarding | finance | audit | admin
Action: read | write | create | update | delete | verify | approve | reject | assign | audit
Scope:  self | assigned | all
```

### Authoritative Permission Inventory

```python
# Code-Defined Permission Registry (Satisfying Group A Contract 2)
from types import MappingProxyType

ROLE_PERMISSIONS_MAP = MappingProxyType({
    "client": frozenset({
        "identity:read:self",
        "profile:read:self",
        "profile:write:self",
        "session:manage:self",
        "intake:submit:self",
        "intake:read:self",
        "booking:create:self",
        "booking:read:self",
        "programme:enrol:self",
        "programme:read:enrolled",
        "forum:read",
        "forum:post",
        "safeguarding:report:create",
    }),
    
    "professional": frozenset({
        "identity:read:self",
        "profile:read:self",
        "profile:write:self",
        "session:manage:self",
        "pro_profile:read:self",
        "pro_profile:write:self",
        "service:manage:self",
        "consultation:host:assigned",
        "clinical_note:read:assigned",
        "clinical_note:write:assigned",
        "intake:read:assigned",
        "earnings:read:self",
        "payout:request:self",
        "safeguarding:report:create",
    }),
    
    "support_agent": frozenset({
        "identity:read:non_sensitive",
        "profile:read:public",
        "support_ticket:manage",
        "booking:read:metadata",
    }),
    
    "moderator": frozenset({
        "forum:read",
        "forum:moderate",
        "review:moderate",
        "user_flag:review",
    }),
    
    "compliance_officer": frozenset({
        "pro_app:read:all",
        "pro_app:review",
        "credential:read:all",
        "credential:verify",
        "audit:sensitive_access:create",
    }),
    
    "clinical_director": frozenset({
        "pro_app:read:all",
        "pro_app:review",
        "credential:read:all",
        "pro_auth:grant",
        "pro_auth:revoke",
        "pro_auth:restrict",
        "clinical_audit:read",
        "audit:sensitive_access:create",
    }),
    
    "safeguarding_officer": frozenset({
        "safeguarding:read:assigned",
        "safeguarding:write:assigned",
        "safeguarding:note:create",
        "safeguarding:evidence:read:assigned",
    }),
    
    "safeguarding_lead": frozenset({
        "safeguarding:read:all",
        "safeguarding:write:all",
        "safeguarding:assign",
        "safeguarding:escalate",
        "safeguarding:evidence:read:all",
        "safeguarding:evidence:write:all",
    }),
    
    "financial_controller": frozenset({
        "finance:ledger:read",
        "finance:commission:configure",
        "payout:batch:approve",
        "finance:audit:read",
    }),
    
    "platform_admin": frozenset({
        "identity:read:all",
        "identity:status:write",
        "role:assign:staff",
        "system:feature_flags:manage",
        "audit:security_events:read",
        # NOTE: Explicitly EXCLUDES safeguarding and clinical note permissions!
    }),
    
    "super_admin": frozenset({
        "admin:all",  # Evaluated by principal.has_permission as universal wildcard
        # NOTE: Database PostgreSQL RLS strictly bars super_admin from safeguarding tables!
    }),
})
```

---

## 4. Comprehensive Tabular Authorization Matrix

The matrix below maps each role to explicit platform operations, detailing the **Application RBAC Enforcement Mechanism** and the corresponding **Database Row-Level Security (RLS) Policy**.

| Resource & Operation | Anonymous | Client | Professional | Support Agent | Moderator | Compliance Officer | Clinical Director | Safeguarding Officer | Safeguarding Lead | Platform Admin | Super Admin | Enforcement Layer | PostgreSQL RLS Policy |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **Account Registration** | **ALLOW** | DENY | DENY | DENY | DENY | DENY | DENY | DENY | DENY | DENY | DENY | Route Guard | Anonymous Endpoint |
| **Login & Session Issuance** | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | RateLimiter + AuthService | N/A (Pre-session) |
| **Verify Email Token** | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | Route Guard | Unauthenticated Token Match |
| **Read Own Biographical Profile** | DENY | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | `require_active_user` | `user_id = current_user_id` |
| **Update Own Biographical Profile** | DENY | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | `require_active_user` | `user_id = current_user_id` |
| **Read Other User Profile** | DENY | DENY | DENY | **ALLOW** (Non-sensitive) | DENY | DENY | DENY | DENY | DENY | **ALLOW** | **ALLOW** | `require_permissions` | `p_user_profiles_admin` |
| **Change User Account Status** | DENY | DENY | DENY | DENY | DENY | DENY | DENY | DENY | DENY | **ALLOW** | **ALLOW** | `require_roles(['platform_admin', 'super_admin'])` | Restricted to Admin Roles |
| **Assign User Roles** | DENY | DENY | DENY | DENY | DENY | DENY | DENY | DENY | DENY | **ALLOW** (Staff) | **ALLOW** | `require_roles(['platform_admin', 'super_admin'])` | Restricted to Admin Roles |
| **Submit Professional Application** | DENY | **ALLOW** | DENY | DENY | DENY | DENY | DENY | DENY | DENY | DENY | DENY | `require_roles(['client'])` | `user_id = current_user_id` |
| **Upload Credential Documents** | DENY | **ALLOW** (Applicant) | **ALLOW** | DENY | DENY | DENY | DENY | DENY | DENY | DENY | DENY | `require_permissions(['credential:upload'])` | `professional_id = current_user_id` |
| **View Credential Documents** | DENY | DENY | **OWN ONLY** | DENY | DENY | **ALLOW** | **ALLOW** | DENY | DENY | DENY | DENY | `require_permissions` + Group F Audit | `p_credential_documents_access` |
| **Grant / Revoke Pro Authorization** | DENY | DENY | DENY | DENY | DENY | DENY | **ALLOW** | DENY | DENY | DENY | DENY | `require_roles(['clinical_director'])` | Restricted to Clinical Director |
| **Manage Pro Directory Profile** | DENY | DENY | **OWN ONLY** | DENY | DENY | DENY | DENY | DENY | DENY | DENY | DENY | `require_roles(['professional'])` | `user_id = current_user_id` |
| **Publish Directory Profile** | DENY | DENY | **OWN ONLY** (Iff Auth) | DENY | DENY | DENY | DENY | DENY | DENY | DENY | DENY | 3-Factor Conjunction Check | Check `authorization_status == 'authorized'` |
| **Submit Clinical Intake Responses** | DENY | **OWN ONLY** | DENY | DENY | DENY | DENY | DENY | DENY | DENY | DENY | DENY | `require_roles(['client'])` | `client_id = current_user_id` |
| **View Clinical Intake Responses** | DENY | **OWN ONLY** | **ASSIGNED ONLY** | DENY | DENY | DENY | DENY | DENY | DENY | DENY | DENY | `require_permissions` | `p_intake_responses_access` |
| **Create Safeguarding Report** | DENY | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | **ALLOW** | `require_active_user` | INSERT Allowed for Authenticated |
| **Access Safeguarding Cases** | DENY | DENY | DENY | **BLOCKED** | **BLOCKED** | **BLOCKED** | **BLOCKED** | **ASSIGNED ONLY** | **ALLOW (ALL)** | **BLOCKED (RLS)** | **BLOCKED (RLS)** | PostgreSQL RLS RESTRICTIVE | `p_safeguarding_cases_access` |
| **Access Safeguarding Evidence** | DENY | DENY | DENY | **BLOCKED** | **BLOCKED** | **BLOCKED** | **BLOCKED** | **ASSIGNED ONLY** | **ALLOW (ALL)** | **BLOCKED (RLS)** | **BLOCKED (RLS)** | PostgreSQL RLS RESTRICTIVE | `p_safeguarding_evidence_access` |
| **Audit Log Read Access** | DENY | DENY | DENY | DENY | DENY | **ALLOW** (Credentials) | **ALLOW** (Clinical) | DENY | **ALLOW** (Safeguarding) | **ALLOW** (Security) | **ALLOW** (All) | `require_permissions` | Read-only views |

---

## 5. PostgreSQL Row-Level Security Policy Definitions

The following SQL policy specifications illustrate how the second layer of authorization is realized in PostgreSQL, demonstrating how transaction-local GUCs (`app.current_user_id`, `app.current_role`) are evaluated.

### 5.1 User Profile Isolation (`user_profiles`)
```sql
ALTER TABLE user_profiles ENABLE ROW LEVEL SECURITY;

-- 1. Users can view and update their own biographical profile
CREATE POLICY p_user_profiles_owner ON user_profiles
    FOR ALL
    TO psychhub_app
    USING (user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid)
    WITH CHECK (user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid);

-- 2. Support agents and platform administrators can read profiles
CREATE POLICY p_user_profiles_admin_read ON user_profiles
    FOR SELECT
    TO psychhub_app
    USING (
        current_setting('app.current_role', true) IN ('support_agent', 'platform_admin', 'super_admin')
    );
```

### 5.2 Clinical Intake Isolation (`intake_responses`)
```sql
ALTER TABLE intake_responses ENABLE ROW LEVEL SECURITY;

CREATE POLICY p_intake_responses_access ON intake_responses
    FOR SELECT
    TO psychhub_app
    USING (
        -- Client viewing their own intake responses
        client_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
        OR
        -- Assigned professional with active clinical relationship
        (
            current_setting('app.current_role', true) = 'professional'
            AND professional_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
            AND EXISTS (
                SELECT 1 FROM client_professional_relationships r
                WHERE r.client_id = intake_responses.client_id
                  AND r.professional_id = intake_responses.professional_id
                  AND r.status = 'active'
            )
        )
    );
```

### 5.3 Safeguarding Isolation (`safeguarding_cases` & `safeguarding_evidence`)
```sql
-- Enforce RLS strictly with FORCE to prevent any role bypass
ALTER TABLE safeguarding_cases ENABLE ROW LEVEL SECURITY;
ALTER TABLE safeguarding_cases FORCE ROW LEVEL SECURITY;

CREATE POLICY p_safeguarding_cases_access ON safeguarding_cases
    AS RESTRICTIVE
    FOR ALL
    TO psychhub_app
    USING (
        -- Only designated safeguarding officers or safeguarding leads have access
        (
            current_setting('app.current_role', true) = 'safeguarding_officer'
            AND assigned_officer_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
        )
        OR
        (
            current_setting('app.current_role', true) = 'safeguarding_lead'
        )
    );
```

### 5.4 Credential Documents Isolation (`credential_documents`)
```sql
ALTER TABLE credential_documents ENABLE ROW LEVEL SECURITY;

CREATE POLICY p_credential_documents_access ON credential_documents
    FOR ALL
    TO psychhub_app
    USING (
        -- Owning practitioner can manage their own uploaded credential documents
        professional_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
        OR
        -- Compliance officers and clinical directors can inspect credential documents for verification
        current_setting('app.current_role', true) IN ('compliance_officer', 'clinical_director')
    );
```

---

## 6. Privilege Escalation Defenses

### 6.1 Horizontal Privilege Escalation (IDOR) Mitigation
- **Mechanism:** Any request attempting to access or modify resources belonging to another user (e.g. changing `user_id` in URL parameters to query another client's records) is intercepted at both layers:
  1. Route handler verifies that the URL target matches `principal.id` (unless the principal possesses an administrative read permission).
  2. The underlying database query runs with `app.current_user_id = principal.id`. Even if the application developer wrote `SELECT * FROM user_profiles WHERE user_id = :url_id`, PostgreSQL RLS filters the result set down to 0 rows if `url_id != current_user_id`.

### 6.2 Vertical Privilege Escalation Mitigation
- **Mechanism:** Privileged administrative actions (such as role assignment or account status alteration) are strictly gated:
  1. **Role Grant Guard:** Only users with `role:assign:staff` can assign roles. The endpoint strictly blocks assigning `super_admin` or `platform_admin` through self-service APIs.
  2. **Audit Verification:** Every assignment to `user_roles` records `assigned_by_user_id` and publishes an immutable `user.role.assigned` event to the cryptographic audit trail (`audit_events`).
  3. **Zero Dynamic Privilege Elevation:** Clients cannot elevate their own role. Registering with `intent="professional"` writes no row to `user_roles`; the `professional` role is inserted exclusively by the system upon completion of the verification workflow (BE-WS03).

---

## 7. Mandatory Boundaries & Safeguarding Invariants

1. **Strict Prohibition of Guardian Accounts & Dashboards:**
   - The matrix contains **no guardian roles, no parent dashboards, and no proxy access permissions**.
   - Attempting to query another user's clinical or account data claiming parental or guardian authority will evaluate to **0 rows returned** via RLS.
2. **Under-13 Registration Prohibition:**
   - Individuals under 13 years old are denied registration at the input validation perimeter with HTTP 422 `INELIGIBLE_AGE`.
3. **Adolescent Consent Policy Separation:**
   - Users aged 13–17 hold standard `client` role permissions for psychoeducational content, but are blocked from initiating clinical teleconsultations pending statutory policy confirmation (tracked in the Unresolved Decision Register).
4. **Clinical Relationship Anti-Scope Boundary:**
   - Browsing a professional's public directory profile, viewing services, or purchasing asynchronous courses **never creates a `client_professional_relationship`**.
   - Professionals have zero access to client intake data until an explicit, paid teleconsultation booking is confirmed and intake consent is executed.
