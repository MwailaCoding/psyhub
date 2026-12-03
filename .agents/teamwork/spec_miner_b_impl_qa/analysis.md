# Group B Quality Assurance & Acceptance Requirements Specification (B07)

**Document Reference:** `PSYCHHUB-QA-GROUP-B-SPEC-ANALYSIS-v1.0`  
**Classification:** Independent QA Acceptance Specification (Workstream BE-WS14 / Group B B07)  
**Investigator Agent:** `spec_miner_b_impl_qa` (QA Specification Investigator)  
**Target Recipient:** Orchestrator & Backend Engineering Lead (Agent 00)  
**Working Directory:** `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_b_impl_qa\`  
**Governing Documents:**
- `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md` (Requirements R1–R8)
- `docs/qa/05_postgresql_verification_matrix.md` (PSYCHHUB-QA-DELIV-05-PG-MATRIX-v1.0)
- `docs/qa/07_security_and_privacy_test_matrix.md` (PSYCHHUB-QA-DELIV-07-SECURITY-PRIVACY-v1.0)
- `docs/qa/14_g5_backend_acceptance_report_template.md` (PSYCHHUB-QA-WS14-14-BACKEND-ACCEPTANCE-REPORT-TEMPLATE)
- `docs/qa/02_master_test_strategy.md` (PSYCHHUB-QA-WS14-02-MTS)
- `docs/qa/06_cross_module_workflow_test_catalogue.md` (PSYCHHUB-QA-DELIV-06-WORKFLOW-CATALOGUE-v1.0)
- `docs/qa/12_independent_acceptance_checklist.md` (PSYCHHUB-QA-WS14-12-INDEPENDENT-ACCEPTANCE-CHECKLIST)
- `docs/specifications/wave1/group_b/14_Test_Scenarios_and_Acceptance_Criteria.md`
- `docs/specifications/wave1/group_b/11_API_Endpoint_Catalogue.md`
- `database/tests/` (`conftest.py`, `test_workflow_01_registration_rbac.py`, `test_workflow_02_professional_verification.py`, `test_rls_isolation.py`)

---

## 1. Executive Summary & Specification Mining Purpose

This analysis establishes the authoritative Quality Assurance, Testing, and Independent Acceptance Verification requirements for **PsychHub Phase 6 Batch 1 Group B (Identity and Professional Management)**. 

Group B encompasses specialist workstreams **B01 through B07**:
- **B01**: Identity, Registration, Authentication, and Sessions (BE-WS02)
- **B02**: Roles, Permissions, and Authorization (BE-WS02)
- **B03**: Professional Applications and Credential Evidence (BE-WS03)
- **B04**: Professional Verification and Authorization (BE-WS03)
- **B05**: Professional Profiles and Discovery (BE-WS04)
- **B06**: Professional Services and Pricing Catalogue (BE-WS04)
- **B07**: Independent Quality Assurance and Handoff (BE-WS14)

Under statutory governance (**Kenya Data Protection Act 2019**, **KMPDC E-Health Guidelines 2020**, and **GDPR**), digital healthcare systems demand rigorous verification. Clinical identity credentials, regulatory licenses, and practitioner authorizations directly impact clinical safety, client trust, and legal liability.

This specification unifies the quality criteria across database persistence, cloud storage isolation, API contract enforcement, adversarial security vectors, a 4-tier test strategy, and formal acceptance reporting to guarantee production readiness.

---

## 2. PostgreSQL Verification Matrix & Persistence Invariants for Group B

Source: `docs/qa/05_postgresql_verification_matrix.md` (Sections 1, 2.3, 2.10, 3, 4, 5, 7, 8).

### 2.1 Declarative Entities in Scope (17 Total)

Group B persistence models span two core packages:
1. **Module 3: Identity & Access (`psychhub_db.models.identity`) — 8 Entities**
   - `User` (`users`): PK UUID v4; `email` (VARCHAR 255, lower-case unique index `ix_users_lower_email`), `password_hash` (VARCHAR 255), `account_status` (`pending_verification`, `active`, `suspended`, `deactivated`), `email_verified` (BOOL), `phone_number` (VARCHAR 32), `phone_verified` (BOOL), `failed_login_attempts` (INT, default 0), `locked_until` (TIMESTAMPTZ, nullable).
   - `UserProfile` (`user_profiles`): PK UUID v4; `user_id` (UUID, FK -> `users.id` CASCADE, unique `uq_user_profiles_user_id`), `first_name` (VARCHAR 100), `last_name` (VARCHAR 100), `display_name` (VARCHAR 100), `date_of_birth` (DATE), `age_bracket` (VARCHAR 16, check constraint: `'adult'`, `'minor'`, `'senior'`), `timezone` (VARCHAR 64), `locale` (VARCHAR 10), `bio` (TEXT).
   - `Role` (`roles`): PK UUID v4; `name` (VARCHAR 64, unique `uq_roles_name`), `description` (TEXT), `is_system_role` (BOOL).
   - `UserRole` (`user_roles`): PK UUID v4; `user_id` (UUID, FK -> `users.id` CASCADE), `role_id` (UUID, FK -> `roles.id` CASCADE), composite unique constraint `uq_user_roles_user_role(user_id, role_id)`.
   - `AuthSession` (`auth_sessions`): PK UUID v4; `user_id` (UUID, FK -> `users.id` CASCADE), `session_token_hash` (VARCHAR 255, unique `uq_auth_sessions_session_token_hash`), `ip_address` (VARCHAR 45), `user_agent` (TEXT), `expires_at` (TIMESTAMPTZ), `is_revoked` (BOOL), `revoked_at` (TIMESTAMPTZ), `revocation_reason` (VARCHAR 128). Index `ix_auth_sessions_user_active`.
   - `EmailVerification` (`email_verifications`): PK UUID v4; `user_id` (UUID, FK -> `users.id` CASCADE), `email` (VARCHAR 255), `token_hash` (VARCHAR 255, unique `uq_email_verifications_token_hash`), `expires_at` (TIMESTAMPTZ), `is_used` (BOOL), `used_at` (TIMESTAMPTZ).
   - `AccountStatusHistory` (`account_status_history`): PK UUID v4; `user_id` (UUID, FK -> `users.id` CASCADE), `old_status` (VARCHAR 32), `new_status` (VARCHAR 32), `reason` (TEXT), `changed_by_user_id` (UUID, nullable), `changed_at` (TIMESTAMPTZ). Append-only audit.
   - `SecurityEvent` (`security_events`): PK UUID v4; `user_id` (UUID, FK -> `users.id` SET NULL), `event_type` (VARCHAR 64), `ip_address` (VARCHAR 45), `user_agent` (TEXT), `details` (TEXT), `occurred_at` (TIMESTAMPTZ).

2. **Module 10: Professionals & Verification (`psychhub_db.models.professionals`) — 9 Entities**
   - `ProfessionalCategory` (`professional_categories`): PK UUID v4; `code` (VARCHAR 64, unique `uq_professional_categories_code`), `name` (VARCHAR 128), `description` (TEXT), `requires_licensing` (BOOL), `regulatory_body` (VARCHAR 255), `is_active` (BOOL).
   - `ProfessionalProfile` (`professional_profiles`): PK UUID v4; `user_id` (UUID, FK -> `users.id` CASCADE, unique `uq_professional_profiles_user_id`), `professional_title` (VARCHAR 128), `headline` (VARCHAR 255), `bio` (TEXT), `consultation_duration_minutes` (INT), `default_hourly_rate` (NUMERIC 12,2, check `ck_pro_profile_rate >= 0`), `currency` (VARCHAR 3, default 'KES'), `is_published` (BOOL, default FALSE).
   - `ProfessionalApplication` (`professional_applications`): PK UUID v4; `user_id` (UUID, FK -> `users.id` CASCADE), `category_id` (UUID, FK -> `professional_categories.id`), `status` (VARCHAR 32, check `ck_pro_app_status IN ('draft', 'submitted', 'under_review', 'resubmission_requested', 'approved', 'rejected', 'withdrawn')`), `personal_statement` (TEXT), `years_of_experience` (INT), `submitted_at` (TIMESTAMPTZ).
   - `ApplicationReview` (`application_reviews`): PK UUID v4; `application_id` (UUID, FK -> `professional_applications.id` CASCADE), `reviewer_user_id` (UUID, FK -> `users.id`), `review_status` (VARCHAR 32, check `ck_app_review_status IN ('pending', 'approved', 'rejected', 'more_info_required')`), `notes` (TEXT), `decision_reason` (TEXT), `reviewed_at` (TIMESTAMPTZ).
   - `ProfessionalCredential` (`professional_credentials`): PK UUID v4; `professional_profile_id` (UUID, FK -> `professional_profiles.id` CASCADE), `credential_type` (VARCHAR 64), `issuing_authority` (VARCHAR 255), `credential_number` (VARCHAR 128), `issue_date` (DATE), `expiry_date` (DATE), `verification_status` (VARCHAR 32, check `ck_credential_status IN ('unverified', 'pending', 'verified', 'rejected', 'expired')`).
   - `CredentialDocument` (`credential_documents`): PK UUID v4; `credential_id` (UUID, FK -> `professional_credentials.id` CASCADE), `storage_ref` (VARCHAR 512), `file_name` (VARCHAR 255), `file_size_bytes` (INT, check `ck_cred_doc_size > 0`), `mime_type` (VARCHAR 100), `sha256_checksum` (VARCHAR 64), `uploaded_at` (TIMESTAMPTZ). Under kernel RLS policy.
   - `CredentialVerification` (`credential_verifications`): PK UUID v4; `credential_id` (UUID, FK -> `professional_credentials.id` CASCADE), `verified_by_user_id` (UUID, FK -> `users.id`), `verification_method` (VARCHAR 64), `verification_status` (VARCHAR 32, check `ck_cred_verif_status IN ('verified', 'rejected', 'inconclusive')`), `notes` (TEXT), `verified_at` (TIMESTAMPTZ), `recheck_required_at` (DATE).
   - `ProfessionalAuthorization` (`professional_authorizations`): PK UUID v4; `professional_profile_id` (UUID, FK -> `professional_profiles.id` CASCADE, unique `uq_professional_authorizations_profile_id`), `authorization_status` (VARCHAR 32, check `ck_pro_auth_status IN ('active', 'suspended', 'revoked', 'expired')`), `authorized_by_user_id` (UUID, FK -> `users.id`), `authorized_at` (TIMESTAMPTZ), `expires_at` (TIMESTAMPTZ), `restrictions` (TEXT). Single active authorization per profile.
   - `ProfessionalService` (`professional_services`): PK UUID v4; `professional_profile_id` (UUID, FK -> `professional_profiles.id` CASCADE), `title` (VARCHAR 255), `description` (TEXT), `service_type` (VARCHAR 32), `duration_minutes` (INT, check `ck_pro_service_duration > 0`), `price` (NUMERIC 12,2, check `ck_pro_service_price >= 0`), `currency` (VARCHAR 3), `is_active` (BOOL).

### 2.2 PostgreSQL Row-Level Security (RLS) Policy for Group B

Table: `credential_documents`
- **Enforcement Directives:**
  ```sql
  ALTER TABLE credential_documents ENABLE ROW LEVEL SECURITY;
  ALTER TABLE credential_documents FORCE ROW LEVEL SECURITY;
  ```
- **Policy Definition (`p_credential_documents_access`):**
  ```sql
  CREATE POLICY p_credential_documents_access ON credential_documents
      AS RESTRICTIVE
      FOR ALL
      USING (
          current_setting('app.current_role', true) IN ('super_admin', 'compliance_officer')
          OR EXISTS (
              SELECT 1 FROM professional_credentials pc
              JOIN professional_profiles pp ON pp.id = pc.professional_profile_id
              WHERE pc.id = credential_documents.credential_id
                AND pp.user_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
          )
      );
  ```
- **Permitted Identities:**
  1. `super_admin` role.
  2. `compliance_officer` role (includes authorized credential verifiers).
  3. Owning practitioner matching `professional_profiles.user_id = current_setting('app.current_user_id', true)::UUID`.
- **Forbidden Identities:**
  - All clients, all other practitioners/therapists, customer support agents, `platform_admin`, and `db_reporting`.
- **Negative Verification Assertion:**
  - Practitioner A querying Practitioner B's diploma or license returns **0 rows**.
  - Omission of GUC context returns **0 rows** (fail-closed).
  - `db_reporting` user receives SQL `permission denied` (per `roles.sql` table revocations).

### 2.3 Transaction Boundaries & Transaction-Local User Context

- **Parameter Injection:**
  ```sql
  SELECT 
      set_config('app.current_user_id', :user_id, true),
      set_config('app.current_role', :role, true),
      set_config('app.current_tenant_id', :tenant_id, true);
  ```
- **Transaction-Local Invariant:** The 3rd parameter `true` (`is_local = true`) ensures parameters revert automatically on `COMMIT` or `ROLLBACK`.
- **Connection Pool Sanitization:**
  - In `psychhub_db.core.engine.register_pool_listeners`:
  - On connection checkin back to SQLAlchemy `QueuePool`:
    ```sql
    RESET ALL;
    SELECT set_config('app.current_user_id', '', false),
           set_config('app.current_role', '', false),
           set_config('app.current_tenant_id', '', false);
    ```
  - If sanitization fails, `connection_record.invalidate()` immediately closes the socket to prevent cross-request context leakage.

### 2.4 Database Role Segregation & Hardening

PsychHub enforces 5 segregated database roles (`roles.sql`):
- `db_migrator`: DDL migration runner, full DDL on schema public.
- `db_app`: Runtime application role, `NOBYPASSRLS`, DML only (SELECT, INSERT, UPDATE, DELETE). Cannot execute DDL.
- `db_reporting`: BI analytics, `NOBYPASSRLS`, SELECT on non-sensitive tables only.
  * Explicitly revoked from 11 sensitive tables including Group B tables: `auth_sessions`, `email_verifications`, `password_resets`, `security_events`, `credential_documents`.
- `db_backup`: Maintenance role, `BYPASSRLS`, pg_read_all_data for `pg_dump`.
- `db_test`: Test runner role, granted `db_app` for `SET ROLE db_app` testing.

### 2.5 Strict Live PostgreSQL Mandate & The "SQLite Rejection Rule"

- As specified in `docs/qa/05_postgresql_verification_matrix.md` §1.1 and `docs/qa/12_independent_acceptance_checklist.md` §3:
- SQLite test execution **CANNOT and WILL NOT** be accepted as proof of PostgreSQL RLS, transaction GUCs, role segregation, or constraint enforcement.
- Any test suite claiming verification of RLS or constraints using SQLite fallback or Python boolean mocks is classified as an **INTEGRITY DEFECT (Severity P1)** and immediately withheld.
- All RLS and persistent constraint tests must execute against a live PostgreSQL 15+ container (`testcontainers`).

---

## 3. Security & Privacy Test Matrix for Group B

Source: `docs/qa/07_security_and_privacy_test_matrix.md` (Sections 1.1, 2, 3, 4).

### 3.1 Credential Document Privacy & Private Cloudflare R2 Bucket Isolation

- **Storage Architecture:**
  - Zero binary files in PostgreSQL database. Database stores only `storage_ref`, `file_name`, `file_size_bytes`, `mime_type`, and `sha256_checksum`.
  - Credentials stored in private Cloudflare R2 bucket: `r2://psychhub-credentials/`.
  - No public URLs. No direct public bucket access.
- **Access Flow & Tiered TTL:**
  - Presigned GET download URLs generated strictly upon verified authorization.
  - Presigned GET URL TTL for credentials: **900 seconds (15 minutes)**.
  - Inspection request requires mandatory audit header: `X-Access-Reason` (minimum 10 characters).
  - Inspection synchronously logs `sensitive_access_events` with `target_data_domain = 'credential_document'`.
  - Audit logging redacts HMAC query parameters (`X-Amz-Signature`) from stored URLs.
- **Presigned Upload URL (PUT) Binding:**
  - Generates 15-minute presigned PUT URL.
  - Cryptographically binds `Content-Type` and `x-amz-checksum-sha256`. R2 rejects payloads if SHA-256 does not match signature.

### 3.2 BOLA / IDOR Defense (Broken Object-Level Authorization)

- **Dual-Layer Enforcement:**
  1. Route Layer: `require_ownership_or_roles(target_owner_id, allowed_override_roles=["super_admin", "compliance_officer"])`.
  2. Persistence Layer: PostgreSQL RLS policy `p_credential_documents_access` on `credential_documents`.
- **Penetration Test Vectors:**
  - Practitioner A querying Practitioner B's credential download URL (`GET /api/v1/compliance/credentials/{id}/document-view`) returns `403 Forbidden`.
  - Client querying practitioner's credentials returns `403 Forbidden`.
  - User querying another user's profile mutation endpoint returns `403 Forbidden`.
  - Pass/fail criterion: 100% of tested cross-tenant attempts return 403 or 404.

### 3.3 Vertical Privilege Escalation Defense

- Default-deny route dependency policy.
- Standard users (`client`, `professional`) are barred from invoking administrative, compliance, and verification endpoints.
- Non-staff user attempting `POST /api/v1/compliance/applications/{id}/approve` or `POST /api/v1/admin/verifications/reviews` returns `403 Forbidden`.
- Unauthenticated requests return `401 Unauthorized` with `WWW-Authenticate: Bearer`.

### 3.4 Authentication & Session Security Invariants

- **Argon2id Hashing:** OWASP-compliant parameters ($m=65536, t=3, p=4$, salt=16B). Output prefix: `$argon2id$v=19$m=65536,t=3,p=4$`. Constant-time verification. Zero cleartext passwords stored or logged.
- **Exponential Lockout Policy:**
  - 5 consecutive failed login attempts trigger account lockout.
  - `locked_until = now() + 15 minutes`.
  - During lockout, login attempts return `423 Locked` with `Retry-After: 900` header.
  - Audit event `auth.account.locked` emitted.
- **Session Revocation & Rotation:**
  - `auth_sessions.is_revoked = TRUE`, `revoked_at = now()`.
  - Token identifier (`jti`) pushed to Redis blacklist (`SETEX blacklist:<jti> <remaining_exp> 1`).
  - Session revocation latency: $\le 100\text{ms}$.
  - Password reset terminates ALL active sessions for that user.
  - Explicit logout invalidates cookie (`Max-Age=0`) and marks session revoked.

### 3.5 Role Separation & Decoupled Account Status

- **Multiple Roles:** Users can hold multiple roles simultaneously (`client`, `professional`, `moderator`).
- **Authorization Decoupling:** Selecting `professional` intent or role does NOT grant clinical practice privileges.
- **Decoupled Expiry/Suspension:** When a practitioner's regulatory license expires or authorization is suspended, `professional_authorizations.authorization_status` transitions to `'expired'` or `'suspended'`, and `professional_profiles.is_published` flips to `FALSE`. However, `users.account_status` remains `'active'`, allowing continued client/learner activities.

### 3.6 Zero-PII Logging Redaction

- `PIIRedactionFilter` and `SensitiveDataRedactor` registered on Python `logging` and `structlog`.
- Redacts: passwords, session tokens, Kenyan National IDs (`\b\d{7,9}\b`), Kenyan phone numbers (`(?:\+254|0)?(7\d{8}|1\d{8})`), and JWTs.
- Zero plaintext PII in logs, console streams, or Sentry telemetry.

---

## 4. Test Suite Inspection & Existing Layout in `database/tests/`

Inspection of `database/tests/` reveals the following test assets and patterns:

### 4.1 Test Harness & Fixtures (`database/tests/conftest.py`)
- Provides `test_engine`, `session_factory`, `setup_test_schema`, `db_session` (with automatic savepoint/transaction rollback), `transaction_context` (with `SET LOCAL app.current_user_id` and `app.current_role`), and `test_tx_context`.
- **Identified Flaw / Warning:** `conftest.py` lines 74–80 contains a fallback to SQLite (`sqlite:///:memory:`) when PostgreSQL is unreachable. While useful for isolated unit logic, `docs/qa/05_postgresql_verification_matrix.md` and `docs/qa/12_independent_acceptance_checklist.md` strictly mandate that this fallback must **NOT** be used to assert RLS, constraints, or transaction GUCs.

### 4.2 Existing E2E Test Suite 01: Registration & RBAC (`database/tests/e2e/test_workflow_01_registration_rbac.py`)
- Covers:
  1. `test_nominal_registration_lifecycle`: User creation (`pending_verification`), `UserProfile`, single-use `EmailVerification` token, transition to `active`, role assignment (`client`), `SecurityEvent` emission.
  2. `test_duplicate_email_rejected_case_insensitively`: Validates duplicate email rejection via `ix_users_lower_email`.
  3. `test_single_use_verification_token_lifecycle`: Verifies used token cannot be re-queried or re-used.
  4. `test_multi_role_assignment`: Assigns both `client` and `moderator` to a user.
  5. `test_duplicate_role_assignment_blocked`: Rejection of duplicate `(user_id, role_id)` pairs via composite unique constraint.

### 4.3 Existing E2E Test Suite 02: Professional Verification (`database/tests/e2e/test_workflow_02_professional_verification.py`)
- Covers:
  1. `test_nominal_professional_onboarding_and_authorization`: Complete application pathway: `applicant` user, `ProfessionalCategory` (`requires_licensing=True`), `ProfessionalProfile` (`is_published=False`), `ProfessionalApplication` (`draft` -> `submitted`), `ProfessionalCredential` (`unverified`), `CredentialDocument` (with private R2 reference), `ApplicationReview` & `CredentialVerification`, `ProfessionalAuthorization` (`authorized`), `professional` role grant, and `profile.is_published = True`.
  2. `test_expired_credential_restricts_authorization_without_deleting_account`: Expired authorization flips `authorization_status = 'expired'` and `is_published = False`, while keeping `user.account_status = 'active'`.
  3. `test_bookable_service_configuration`: Configures `ProfessionalService` with duration (50m), pricing (3500 KES), and active status.

### 4.4 Existing Security RLS Suite (`database/tests/security/test_rls_isolation.py`)
- Tests safeguarding and clinical intake isolation.
- **Identified Flaw in Legacy Suite (DISC-05):** Lines 76–85 and lines 160–170 use Python boolean logic / SQLAlchemy query filters to simulate RLS rather than executing direct SQL against live PostgreSQL under role `db_app`.
- **Authoritative Resolution:** Group G mandated `tests/security/test_native_postgresql_rls.py` executing native SQL queries under PostgreSQL role `db_app` (NOBYPASSRLS) with GUC context to verify genuine kernel-level filtering.

### 4.5 Test Coverage Gap Analysis for Group B
To achieve full production readiness, the following test coverage additions are mandated:
1. **Unit Tests (Pydantic, pure logic):**
   - Argon2id hasher parameter verification ($m=65536, t=3, p=4$).
   - Kenyan E.164 phone normalization and validation.
   - Age calculation: Under-13 rejection, adolescent (13-17) tagging, adult (18+) tagging.
   - Permission union resolution across multiple roles.
   - Presigned URL HMAC query parameter stripping sanitizer.
   - Session idle timeout (24h) and absolute timeout (7d) mathematics.
2. **Mocked Integration Tests (HTTP Controller & Service Layer):**
   - OpenAPI 3.1 request/response envelope conformity.
   - Exponential lockout after 5 failed password attempts (HTTP 423 Locked with `Retry-After`).
   - Global session revocation on password reset across all sessions.
   - 3-Factor Conjunction validation for profile publication (`authorized` + `expires_at > now()` + `active_services >= 1`).
   - Cloudflare R2 presigned PUT/GET URL generation and TTL enforcement.
   - Sensitive access reason header validation (`X-Access-Reason`).
3. **Live PostgreSQL Integration Tests:**
   - Native PostgreSQL execution of `p_credential_documents_access` under role `db_app`:
     * Owning practitioner gets 1 row.
     * Compliance officer gets 1 row.
     * Another practitioner gets 0 rows.
     * Context omission gets 0 rows (fail-closed).
   - Connection pool sanitization test verifying GUC clearing across pooled checkouts.
   - Role privilege test verifying `db_reporting` has `permission denied` on `credential_documents`, `auth_sessions`, `email_verifications`, and `security_events`.

---

## 5. Group B 4-Tier Test Strategy

The specialized 4-tier test strategy for Group B organizes verification from isolated feature units to full real-world multi-actor business journeys:

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                          GROUP B 4-TIER TEST STRATEGY                       │
├────────┬─────────────────────────────┬──────────────────────────────────────┤
│ Tier 1 │ Feature Coverage            │ Isolated happy paths per feature     │
├────────┼─────────────────────────────┼──────────────────────────────────────┤
│ Tier 2 │ Boundary & Corner Cases     │ Limits, edge cases, error conditions │
├────────┼─────────────────────────────┼──────────────────────────────────────┤
│ Tier 3 │ Cross-Feature Combinations  │ Multi-role, Auth+RLS, App->Verif->Pro│
├────────┼─────────────────────────────┼──────────────────────────────────────┤
│ Tier 4 │ Real-World Workflows        │ Multi-actor E2E journeys             │
└────────┴─────────────────────────────┴──────────────────────────────────────┘
```

### 5.1 Tier 1: Feature Coverage (Isolated Happy Paths)
- **Scope**: Algorithmic correctness, schema validation, and isolated component execution.
- **Key Scenarios**:
  - `T1-B01-01`: Nominal account registration with valid email, strong password, and DOB $\ge 18$.
  - `T1-B01-02`: Argon2id password hashing produces valid OWASP-compliant hash.
  - `T1-B01-03`: Email verification token generation, dispatch, and single-use redemption transitioning account to `active`.
  - `T1-B01-04`: Successful user login issuing `psychhub_session` cookie and Bearer session token.
  - `T1-B01-05`: Explicit user logout revoking session in DB and clearing cookie.
  - `T1-B02-01`: Default role assignment (`client`) on registration.
  - `T1-B02-02`: Permission evaluation granting role-specific capabilities.
  - `T1-B03-01`: Professional application creation in `draft` status for valid category.
  - `T1-B03-02`: Presigned PUT URL generation for credential upload with 900s TTL.
  - `T1-B03-03`: Credential metadata registration linked to private R2 storage reference.
  - `T1-B03-04`: Application submission transitioning status from `draft` to `submitted`.
  - `T1-B04-01`: Compliance verifier claims application (`under_review`).
  - `T1-B04-02`: Credential verification record creation (`verified`) and application approval.
  - `T1-B04-03`: Professional authorization issuance with 1-year practice validity.
  - `T1-B05-01`: Professional profile creation and editing (bio, headline, hourly rate).
  - `T1-B05-02`: Profile publication when authorized with active services.
  - `T1-B05-03`: Public directory search returning published profiles.
  - `T1-B06-01`: Professional service creation with valid duration and price.
  - `T1-B06-02`: Professional service activation and deactivation.

### 5.2 Tier 2: Boundary & Corner Cases (Limits, Errors & Invalid Transitions)
- **Scope**: Error conditions, validation boundaries, statutory limits, and invalid state machine transitions.
- **Key Scenarios**:
  - `T2-B01-01`: Under-13 DOB rejection (HTTP 422 `INELIGIBLE_AGE`).
  - `T2-B01-02`: Adolescent DOB (13–17) classification into `minor` age bracket without guardian modules.
  - `T2-B01-03`: Duplicate email registration with case variations (e.g. `User@Example.com` vs `user@example.com`) rejected with HTTP 409 Conflict.
  - `T2-B01-04`: Weak password rejection (missing uppercase, number, or special character; length $< 12$).
  - `T2-B01-05`: Expired verification token rejection (HTTP 410 Gone / 400 Bad Request).
  - `T2-B01-06`: Re-use of consumed verification token rejected (HTTP 400 `TOKEN_ALREADY_USED`).
  - `T2-B01-07`: Account lockout triggered on 5th consecutive invalid password attempt (HTTP 423 Locked, `Retry-After: 900`).
  - `T2-B01-08`: Session idle timeout after 24 hours of inactivity.
  - `T2-B01-09`: Session absolute timeout after 7 days from creation.
  - `T2-B02-01`: Default-deny check: Unauthenticated or unauthorized user calling protected endpoints receives HTTP 401 or 403.
  - `T2-B02-02`: Client user attempting to invoke administrative verification endpoints receives HTTP 403 Forbidden.
  - `T2-B02-03`: Selecting `professional` account intent at registration does NOT grant professional privileges.
  - `T2-B03-01`: Submitting application without mandatory credentials for licensed category raises HTTP 422.
  - `T2-B03-02`: Uploading credential with invalid MIME type (e.g. `.exe`) or file size $> 20\text{MB}$ rejected with HTTP 422.
  - `T2-B03-03`: Resubmission flow: Reviewer requests more info (`resubmission_requested`); application reverts to editable draft without creating duplicate rows.
  - `T2-B04-01`: Primary-source manual verification with missing registry confirmation notes rejected.
  - `T2-B04-02`: Inspection of credential document without mandatory `X-Access-Reason` (or $< 10$ chars) rejected with HTTP 422 (`ACCESS_REASON_REQUIRED`).
  - `T2-B05-01`: Attempting to publish profile with 0 active services raises HTTP 422 (`NO_ACTIVE_SERVICES`).
  - `T2-B05-02`: Attempting to publish profile with pending, revoked, or expired authorization raises HTTP 403 (`AUTHORIZATION_REQUIRED`).
  - `T2-B05-03`: Public profile detail lookup for unpublished practitioner returns HTTP 404 Not Found.
  - `T2-B06-01`: Service creation with negative price or zero/negative duration rejected by database check constraints (`ck_pro_service_duration`, `ck_pro_service_price`).
  - `T2-B06-02`: Pagination boundary checks: `page_size=0`, `page_size=101`, `page=-1` handled gracefully (HTTP 422).

### 5.3 Tier 3: Cross-Feature Combinations
- **Scope**: Interaction between multiple subsystems (Auth + RLS + Sessions + Roles + Outbox).
- **Key Scenarios**:
  - `T3-COMB-01`: **Multi-Role Union & Default-Deny**: User with both `client` and `professional` roles successfully accesses client endpoints (bookings, learning) and professional endpoints (profile, services), but is denied administrative endpoints.
  - `T3-COMB-02`: **Global Session Revocation on Password Reset**: Active user logged into 3 separate sessions; password reset immediately invalidates all 3 sessions via DB and Redis blacklist within $\le 100\text{ms}$.
  - `T3-COMB-03`: **PostgreSQL RLS Context Isolation under Live Engine**:
    * Practitioner A queries `credential_documents` -> sees only their own documents.
    * Practitioner A attempts to query Practitioner B's documents -> receives 0 rows.
    * Omission of `set_config` GUC context -> receives 0 rows (fail-closed).
  - `T3-COMB-04`: **Connection Pool Sanitization**: Check out connection, set `app.current_user_id`, commit/rollback, return to pool. Check out next connection -> assert `current_setting('app.current_user_id', true)` is empty string `""`.
  - `T3-COMB-05`: **Decoupled License Expiration Lifecycle**:
    * When `expires_at` passes, background sweeper marks authorization `expired`.
    * Profile `is_published` flips to `FALSE`.
    * User account `account_status` remains `active`.
    * Client/learner access remains fully operational.
  - `T3-COMB-06`: **Database Role Hardening**: `db_reporting` user attempting to query `credential_documents`, `auth_sessions`, or `security_events` receives SQL `permission denied`.
  - `T3-COMB-07`: **Audit Hash Chaining on Sensitive Mutations**: Credential review approval and authorization grant record immutable entries in `audit_events` with SHA-256 integrity hash.

### 5.4 Tier 4: Real-World Workflows (End-to-End Multi-Actor Journeys)
- **Scope**: Complete end-to-end business workflows crossing actor roles and external integration contracts.
- **Key Scenarios**:
  - `T4-WF01-REG-RBAC`: **Workflow 01 (Registration & RBAC Lifecycle)**:
    1. Client registers via `POST /api/v1/auth/register`.
    2. Verification token delivered via Outbox.
    3. Client verifies email via `POST /api/v1/auth/verify-email`.
    4. Account status transitions to `active`.
    5. Client logs in via `POST /api/v1/auth/login`, receives session cookie.
    6. Verifies authenticated access to `/api/v1/users/me`.
  - `T4-WF02-PRO-ONBOARD`: **Workflow 02 (Professional Onboarding, Verification & Authorization)**:
    1. Registered user initializes application for `clinical_psychologist`.
    2. Requests presigned PUT URL for license document.
    3. Confirms document upload with SHA-256 checksum in private R2 storage.
    4. Submits application for review.
    5. Compliance verifier logs in, claims application, requests document inspection with `X-Access-Reason`.
    6. Verifies primary-source credentials and approves application.
    7. Professional authorization issued with 1-year expiry.
    8. User granted `professional` role in `user_roles`.
  - `T4-WF03-PRO-PUBLISH`: **Workflow 03 (Profile Setup, Service Catalogue & Public Discovery)**:
    1. Authorized professional configures profile bio and hourly rate.
    2. Adds 60-minute consultation service with valid pricing.
    3. Publishes profile (`POST /api/v1/professionals/me/profile/publish`).
    4. Public user searches directory (`GET /api/v1/public/professionals`), discovers published profile.
    5. Public user views practitioner detail (`GET /api/v1/public/professionals/{id}`).
    6. Assert private credentials, verification notes, and internal documents are completely omitted from public response.
    7. Prepare booking slot reservation contracts satisfying Group D/E integration requirements.

---

## 6. Formal Acceptance Criteria & B07 Independent QA Handoff Report Specification

Source: `docs/qa/14_g5_backend_acceptance_report_template.md` & `docs/qa/12_independent_acceptance_checklist.md`.

### 6.1 Gate G0 through G5 Acceptance Gates for Group B

1. **Gate G0: Specification & Contract Freezing**
   - OpenAPI 3.1.0 schemas generated for all Group B routes with zero validation errors.
   - All endpoints mounted under `/api/v1` with standard domain tags (`auth`, `professionals`, `compliance`, `public`).
   - Phase 5 models reused from `psychhub_db.models.identity` and `psychhub_db.models.professionals` with zero duplicate ORM definitions.
   - Architectural constraints strictly enforced: No under-13 access, no guardian models, no fabricated regulator integrations.
2. **Gate G1: Code Quality, Typing & Schema Integrity**
   - Codebase passes `mypy --strict` with zero type errors.
   - Passes `ruff check` and `ruff format` with zero linter errors or unapproved overrides.
   - Alembic schema migrations are bidirectional and reversible.
   - Database secrets encapsulated in `SecretStr`.
3. **Gate G2: Multi-Tier Test Pyramid Execution & Coverage**
   - Minimum **85% statement coverage** across Group B backend logic; $\ge 95\%$ on cryptographic and authorization modules.
   - 100% of API endpoints adhere to standard response envelopes (`ResultEnvelope`, `OffsetPaginatedResponse`, `ErrorEnvelope`).
   - Zero flaky tests across 3 consecutive test executions.
4. **Gate G3: Adversarial Boundary, Race Condition & Edge Case Verification**
   - Brute-force lockout verified after 5 invalid attempts.
   - Cross-tenant BOLA/IDOR penetration tests return 100% 403 or 404.
   - Storage presigned URL TTL enforced (900s for credentials); expired URLs rejected.
   - Zero-PII logging verified: captured logs contain zero cleartext credentials, National IDs, or phone numbers.
5. **Gate G4: Native PostgreSQL Security & RLS Invariants**
   - 100% of persistent security tests execute against live PostgreSQL 15+ container (`testcontainers`). Zero SQLite passes accepted.
   - RLS policy `p_credential_documents_access` verified under role `db_app`: unauthorized queries return exactly 0 rows.
   - Pool sanitization hook verified: connections execute `RESET ALL` and clear GUC variables upon checkin.
   - Role privileges verified: `db_reporting` has `permission denied` on sensitive tables.
6. **Gate G5: Final Acceptance Signoff & Milestone Handoff**
   - **Zero (0) open P1 (Blocker) defects.**
   - **Zero (0) open P2 (Critical) defects.**
   - All P3 defects have approved, documented workarounds.
   - Consolidated Group B handoff report completed, attested, and signed.

### 6.2 Consolidated Group B Handoff Report Sections

The B07 Handoff Report submitted to the Orchestrator (Agent 00) must follow the exact structure defined in `14_g5_backend_acceptance_report_template.md`:
1. **Document Header**: Report reference, target milestone, timestamp, submitting authority (B07 / Independent QA), recipient (Agent 00).
2. **Section 1: Executive Summary & Acceptance Recommendation**
   - Formal verdict selection:
     * `UNCONDITIONALLY APPROVED` (All gates passed, 0 P1/P2 defects, 100% live PG verified).
     * `CONDITIONALLY APPROVED` (0 P1/P2 defects, minor P3 defects with approved workarounds).
     * `REJECTED (GATE WITHHELD)` (Failed gates or open P1/P2 defects).
   - Executive narrative summarizing test campaign and system stability.
3. **Section 2: Verification Methodology & Execution Environment**
   - Target Git SHA, Alembic migration head revision (`031e6e8c762e`), Python version, driver (`psycopg 3.1.x`).
   - Infrastructure topology table: Live PostgreSQL 18 container, Redis 7.2 container, Cloudflare R2 staging bucket.
   - Verification Level Attestation: Must certify **Level 3: Live Component Containers**.
4. **Section 3: Test Execution Results & Statement Coverage**
   - Aggregated metrics table: Total executed, passed, failed (strictly 0), skipped, statement coverage %, execution duration.
   - Granular test suite breakdown table across Unit, Contract, DB Integration, RLS Security, and E2E Workflows.
5. **Section 4: Defect Status & Resolution Audit**
   - Defect severity summary table (P1, P2, P3, P4).
   - Defect resolution register linking defect IDs, severity, description, fix commit SHA, and verification evidence.
6. **Section 5: Technical Invariants Forensic Audit**
   - Invariant 1: Native PostgreSQL RLS Air-Gap (`credential_documents`).
   - Invariant 2: Cloudflare R2 Storage Lifespan (900s TTL) & Zero-Binary In DB.
   - Invariant 3: Session Revocation & Instant Redis Blacklisting ($\le 100\text{ms}$).
   - Invariant 4: Exponential Account Lockout (5 attempts -> 15 min lock).
   - Invariant 5: Decoupled Account Status vs Professional Authorization.
   - Invariant 6: Cryptographic Audit Completeness (SHA-256 hash chaining).
   - Invariant 7: Zero-PII Log Scrubbing.
7. **Section 6: Wave 1 Boundary & Governance Compliance Statement**
   - Attestation of zero Phase 5 model duplication, under-13 blocking, no guardian accounts, no relationship creation without booking, no fabricated regulator APIs.
8. **Section 7: Formal Acceptance Signoff & Authority Signatures**
   - Formal signature block and cryptographic SHA-256 report attestation hash.

### 6.3 Handoff Status Definitions

- **BLOCKED**: One or more critical acceptance gates (G0–G4) cannot proceed due to upstream dependency failure, database migration incompatibility, or environment unavailability.
- **IN PROGRESS**: Active test execution, boundary fuzzing, or defect remediation is underway. Handoff gates have not yet been evaluated.
- **READY FOR REVIEW**: All test suites have executed; preliminary results show zero open P1/P2 defects; handoff report draft is populated and undergoing peer forensic review.
- **ACCEPTED**: Fully audited and certified by Independent QA. All 6 gates passed, zero open P1/P2 defects, 100% live PostgreSQL verification confirmed, signed handoff delivered to Agent 00.

---

## 7. Features Discovered

| # | Category | Feature | Description | Inputs | Outputs | Error Behavior | Discovered Via |
|---|----------|---------|-------------|--------|---------|----------------|----------------|
| 1 | Identity (B01) | User Registration | Creates user in `pending_verification` status, stores Argon2id password hash, assigns default `client` role | Email, password, name, DOB, phone | User registration response (`user_id`, `account_status`) | `409 Conflict` (duplicate email), `422` (age < 13 or weak password) | `06_cross_module_workflow_test_catalogue.md` WF-01, `11_API_Endpoint_Catalogue.md` §2.1 |
| 2 | Identity (B01) | Case-Insensitive Email Uniqueness | Enforces case-insensitive email uniqueness via PostgreSQL functional index `ix_users_lower_email` | Registration email with mixed casing | Normalized email persisted | `IntegrityError` / `409 Conflict` on duplicate | `05_postgresql_verification_matrix.md` §2.3, `test_workflow_01_registration_rbac.py` |
| 3 | Identity (B01) | Email Verification Token | Generates single-use verification token with 24h expiry, transitions user to `active` upon redemption | Raw token string | `200 OK` (`status: "active"`, `email_verified: true`) | `400 Bad Request` (token used), `410 Gone` (expired) | `06_cross_module_workflow_test_catalogue.md` WF-01, `11_API_Endpoint_Catalogue.md` §2.2 |
| 4 | Identity (B01) | Argon2id Authentication | Authenticates user credentials via Argon2id hash verification ($m=65536, t=3, p=4$) | Email, cleartext password | `200 OK`, `psychhub_session` cookie, Bearer token | `401 Unauthorized` (bad password/email), `423 Locked` (locked out) | `01_BE_WS02...Specification.md`, `11_API_Endpoint_Catalogue.md` §2.3 |
| 5 | Identity (B01) | Brute-Force Exponential Lockout | Tracks consecutive failed login attempts; locks account for 15 minutes upon 5th failure | 5 consecutive invalid passwords | Account locked until $T+15\text{m}$ | `423 Locked` with `Retry-After: 900` header | `14_Test_Scenarios_and_Acceptance_Criteria.md` §3.2, `11_API_Endpoint_Catalogue.md` §2.3 |
| 6 | Identity (B01) | Session Invalidation on Logout | Terminates server-side session in `auth_sessions` and clears client cookie | Active session cookie / Bearer | `200 OK`, expired cookie header | `401 Unauthorized` if already invalid | `07_security_and_privacy_test_matrix.md` Invariant 8, `11_API_Endpoint_Catalogue.md` §2.4 |
| 7 | Identity (B01) | Password Reset & Global Session Revocation | Consumes 15m reset token, updates password hash, and instantly terminates ALL active user sessions | Reset token, new password | `200 OK` (password updated) | `400 Bad Request` (invalid/expired token) | `14_Test_Scenarios_and_Acceptance_Criteria.md` §3.3, `07_security_and_privacy_test_matrix.md` Invariant 8 |
| 8 | Identity (B01) | Session Inactivity & Absolute Expiry | Evaluates session against 24-hour idle timeout and 7-day absolute lifetime ceiling | Session timestamp metrics | Valid session or rejection | `401 Unauthorized` (`SESSION_EXPIRED`) | `14_Test_Scenarios_and_Acceptance_Criteria.md` §2 (UT-AUTH-07, UT-AUTH-08) |
| 9 | Identity (B01) | Age Verification & Under-13 Blocking | Blocks registration for applicants under 13 years old; classifies 13–17 as minor without guardian modules | Date of birth | Profile with `age_bracket` | `422 Unprocessable Entity` (`INELIGIBLE_AGE`) | `ORIGINAL_REQUEST.md` R7, `11_API_Endpoint_Catalogue.md` §2.1 |
| 10 | Roles (B02) | Multiple Roles per Identity | Allows single identity to hold multiple distinct roles (`client`, `professional`, `moderator`) | User ID, Role IDs | Active entries in `user_roles` | `IntegrityError` on duplicate assignment | `test_workflow_01_registration_rbac.py`, `05_postgresql_verification_matrix.md` §2.3 |
| 11 | Roles (B02) | Permission Union Resolution | Computes combined permission set dynamically across all held roles | List of assigned roles | Aggregated permission set | Default-deny on unassigned capabilities | `14_Test_Scenarios_and_Acceptance_Criteria.md` §2 (UT-AUTH-05) |
| 12 | Roles (B02) | Decoupled Professional Role Privilege | Prevents clinical privileges from being granted solely upon selecting `professional` role/intent | User role selection | Standard client access only | `403 Forbidden` on professional operations | `ORIGINAL_REQUEST.md` R2, `14_g5_backend_acceptance_report_template.md` §6 |
| 13 | Onboarding (B03) | Professional Application Submission | Multi-stage application lifecycle: `draft` -> `submitted` -> `under_review` -> `approved`/`rejected` | Category, statement, experience | Application record with status | `409 Conflict` (existing active application) | `06_cross_module_workflow_test_catalogue.md` WF-02, `11_API_Endpoint_Catalogue.md` §3.1 |
| 14 | Onboarding (B03) | Private R2 Presigned Upload URL | Generates presigned Cloudflare R2 PUT URL with 900s TTL and SHA-256 checksum binding | File metadata (name, size, MIME, hash) | Presigned upload URL, canonical `storage_ref` | `422 Unprocessable Entity` (size > 20MB or bad MIME) | `07_security_and_privacy_test_matrix.md` Invariant 7, `11_API_Endpoint_Catalogue.md` §3.2 |
| 15 | Onboarding (B03) | Credential Metadata Registration | Records uploaded credential metadata (type, authority, number, dates, R2 storage ref) | Application ID, credential fields | Credential record (`verification_status: "unverified"`) | `422 Unprocessable Entity` (storage ref missing) | `test_workflow_02_professional_verification.py`, `11_API_Endpoint_Catalogue.md` §3.3 |
| 16 | Onboarding (B03) | Application Resubmission Workflow | Allows verifier to request additional info (`resubmission_requested`), returning application to draft | Review decision notes | Updated application in draft state | `403 Forbidden` (non-verifier attempt) | `06_cross_module_workflow_test_catalogue.md` WF-02 |
| 17 | Verification (B04) | Verifier Application Claiming | Moves submitted application into `under_review` locked to specific compliance officer | Application ID | Application status `under_review` | `403 Forbidden` (non-verifier), `409 Conflict` (claimed) | `11_API_Endpoint_Catalogue.md` §3.5 |
| 18 | Verification (B04) | Audited Credential Document Inspection | Generates 900s presigned GET URL; requires `X-Access-Reason`; logs `sensitive_access_events` | Credential ID, `X-Access-Reason` header | Presigned download URL (valid 900s) | `422 Unprocessable Entity` (reason missing/<10 chars), `403` | `07_security_and_privacy_test_matrix.md` Invariant 5, `11_API_Endpoint_Catalogue.md` §3.6 |
| 19 | Verification (B04) | Primary-Source Credential Verification | Records primary-source statutory registry check (`verified`, `rejected`, `inconclusive`) | Credential ID, verification method, notes | Credential verification audit record | `403 Forbidden` (non-verifier) | `test_workflow_02_professional_verification.py`, `11_API_Endpoint_Catalogue.md` §3.7 |
| 20 | Verification (B04) | Professional Practice Authorization | Issues formal practice authorization with statutory expiry date and unique profile constraint | Application ID, reviewer ID, expiry date | `ProfessionalAuthorization` row (`authorized`) | `IntegrityError` on duplicate active auth | `05_postgresql_verification_matrix.md` §2.10, `test_workflow_02_professional_verification.py` |
| 21 | Verification (B04) | Decoupled License Expiration | Expiration of authorization suspends professional publishing while preserving active user account | License expiry date < `now()` | `authorization_status: "expired"`, profile unpublished | Account remains `active` (no user deletion) | `test_workflow_02_professional_verification.py`, `14_Test_Scenarios_and_Acceptance_Criteria.md` §5 |
| 22 | Profiles (B05) | Professional Profile Management | Manages practitioner bio, headline, default hourly rate, and consultation duration | Profile update payload | Updated `ProfessionalProfile` record | `ck_pro_profile_rate` violation if rate < 0 | `05_postgresql_verification_matrix.md` §2.10, `11_API_Endpoint_Catalogue.md` §4.2 |
| 23 | Profiles (B05) | 3-Factor Conjunction Profile Publication | Enforces publication preconditions: (1) `authorized`, (2) `expires_at > now()`, (3) $\ge 1$ active service | Profile publish request | `is_published = TRUE` | `403 Forbidden` (unauthorized), `422` (no active services) | `06_cross_module_workflow_test_catalogue.md` WF-03, `11_API_Endpoint_Catalogue.md` §4.3 |
| 24 | Profiles (B05) | Public Directory Discovery & Search | Searches and filters published practitioner profiles by category, price, and free-text | Query parameters (query, category, min/max price) | Paginated list of matching published profiles | `422 Unprocessable Entity` (invalid pagination/sort) | `11_API_Endpoint_Catalogue.md` §4.4 |
| 25 | Profiles (B05) | Public Profile Detail Lookup | Retrieves public practitioner profile details and service offerings; excludes internal credentials | Practitioner slug or UUID | Public profile and active services JSON | `404 Not Found` (unpublished or unauthorized) | `11_API_Endpoint_Catalogue.md` §4.5 |
| 26 | Services (B06) | Professional Service Catalogue | Creates, updates, and activates practitioner service offerings (title, type, duration, price) | Service payload (duration > 0, price >= 0) | `ProfessionalService` record | `ck_pro_service_duration` / `price` check violations | `05_postgresql_verification_matrix.md` §2.10, `11_API_Endpoint_Catalogue.md` §4.6 |
| 27 | Security (B07) | PostgreSQL Row-Level Security (RLS) | Restricts `credential_documents` access to owner, compliance officer, or super_admin | GUC context (`app.current_user_id`, `app.current_role`) | Filtered table rows (0 rows to unauthorized) | Evaluates to 0 rows (fail-closed) when context omitted | `05_postgresql_verification_matrix.md` §4.1, `apply_rls.py` |
| 28 | Security (B07) | Connection Pool Sanitization | Executes `RESET ALL` and clears custom GUCs upon physical connection checkin to pool | Pooled connection checkin | Sanitized physical database connection | Socket invalidated if cleanup fails | `05_postgresql_verification_matrix.md` §5.2, `test_pool_sanitization.py` |
| 29 | Security (B07) | Reporting Role Table Revocations | Revokes all privileges for `db_reporting` on sensitive tables (credentials, sessions, auth history) | Database user `db_reporting` | Read-only access to non-sensitive tables | SQLSTATE `42501` (permission denied) on sensitive tables | `05_postgresql_verification_matrix.md` §7.1, `roles.sql` |
| 30 | Security (B07) | Zero-PII Log Scrubbing | Redacts cleartext passwords, session tokens, Kenyan National IDs, and phone numbers from logs | Application log streams | Redacted log stream (`***REDACTED***`) | Unredacted PII is an instant P1 defect | `07_security_and_privacy_test_matrix.md` Invariant 10 |

---

## 8. Edge Cases

| # | Feature | Input / Scenario | Observed / Required Behavior |
|---|---------|------------------|------------------------------|
| 1 | Registration | Email with leading/trailing whitespace and mixed casing: `"  Jane.Doe@EXAMPLE.COM  "` | Normalized to `"jane.doe@example.com"`; whitespace trimmed; correctly matches `lower(email)` functional unique index. |
| 2 | Registration | Date of birth calculating to exactly 12 years and 364 days old | Rejected with HTTP 422 `INELIGIBLE_AGE`. Under-13 registration is strictly blocked with zero exceptions. |
| 3 | Registration | Date of birth calculating to 15 years old | Accepted with `age_bracket = "minor"`. No guardian account or parent-child dashboard logic is invoked. |
| 4 | Email Verification | Verification token submitted at $T = 24\text{ hours} + 1\text{ second}$ | Rejected with HTTP 410 Gone / 400 Bad Request (`VERIFICATION_TOKEN_EXPIRED`). Account status remains `pending_verification`. |
| 5 | Email Verification | Re-submitting an already used verification token | Rejected with HTTP 400 Bad Request (`TOKEN_ALREADY_USED`). Re-verification attempt does not modify state. |
| 6 | Login Lockout | 4 consecutive failed password attempts followed by 1 valid attempt | Valid password on 5th attempt resets `failed_login_attempts` to 0; user logs in successfully without lockout. |
| 7 | Login Lockout | 5 consecutive failed password attempts followed immediately by valid password | Account locked for 15 minutes. Valid password attempt during lockout is rejected with HTTP 423 Locked and `Retry-After: 900`. |
| 8 | Session Lifecycle | User attempts API request after 24 hours of inactivity | Session rejected with HTTP 401 Unauthorized (`SESSION_IDLE_TIMEOUT`). Session marked revoked in DB. |
| 9 | Session Lifecycle | User continuously active for 7 days + 1 minute without logging out | Session rejected with HTTP 401 Unauthorized (`SESSION_ABSOLUTE_TIMEOUT`). User must re-authenticate. |
| 10 | Password Reset | User with 5 active mobile and desktop sessions resets password | All 5 sessions immediately revoked in `auth_sessions`; JWT identifiers pushed to Redis blacklist; subsequent calls return 401. |
| 11 | Role Assignment | Assigning role `client` to user who already has role `client` | Database raises `IntegrityError` due to unique constraint `uq_user_roles_user_role`. Translated to HTTP 409 Conflict. |
| 12 | Role Assignment | User selects `professional` account intent at registration | `account_intent` recorded, but user is granted ONLY `client` role. Zero professional privileges granted prior to authorization. |
| 13 | Credential Upload | Uploading credential with `.pdf` extension containing executable ELF/PE binary header | MIME validation inspects magic bytes; rejects upload with HTTP 422 `INVALID_MIME_TYPE`. |
| 14 | Credential Upload | Uploading credential file of size $20\text{MB} + 1\text{ byte}$ | Presigned upload URL generation rejected with HTTP 422 `FILE_TOO_LARGE` (maximum 20MB limit). |
| 15 | Document Inspection | Compliance verifier requests credential view with `X-Access-Reason: "Recheck"` (7 characters) | Rejected with HTTP 422 Unprocessable Entity (`ACCESS_REASON_TOO_SHORT`). Minimum 10 characters required. |
| 16 | Document Inspection | Presigned GET URL for credential document requested at $T + 901\text{ seconds}$ | Cloudflare R2 rejects request with HTTP 403 `RequestHasExpired`. Presigned URL strictly limited to 900s TTL. |
| 17 | Document Inspection | Audit logger intercepts presigned download URL | Audit logging filter strips query parameters (`X-Amz-Signature`, `X-Amz-Credential`), storing only canonical R2 path. |
| 18 | Application Lifecycle | Verifier requests resubmission (`resubmission_requested`) | Application status reverts to `draft`; practitioner re-uploads corrected license without creating duplicate application rows. |
| 19 | Practice Authorization | Regulatory license expires (`expires_at < now()`) | Background sweeper transitions authorization to `expired`; profile `is_published` flipped to `FALSE`; user `account_status` remains `active`. |
| 20 | Practice Authorization | Regulatory board revokes license due to malpractice disciplinary order | Authorization transitions to `revoked`; profile unpublished; practitioner cannot re-publish or accept bookings. |
| 21 | Profile Publication | Practitioner attempts to publish profile with 0 active services | Rejected with HTTP 422 Unprocessable Entity (`NO_ACTIVE_SERVICES`). Profile remains `is_published = FALSE`. |
| 22 | Profile Publication | Practitioner attempts to publish profile while authorization is `suspended` | Rejected with HTTP 403 Forbidden (`AUTHORIZATION_REQUIRED`). Profile remains `is_published = FALSE`. |
| 23 | Public Directory | Querying directory with `page_size = 0` or `page_size = 101` | Rejected with HTTP 422 Unprocessable Entity via boundary validation. Valid range is $[1, 100]$. |
| 24 | Public Directory | Public user queries detail endpoint for unpublished practitioner profile | Returns HTTP 404 Not Found. Prevents enumeration or information leakage of unpublished practitioners. |
| 25 | Public Directory | Inspecting public profile response for sensitive credential documents or verification notes | Zero internal credentials, license file paths, or verification review notes are present in public JSON projection. |
| 26 | Service Catalogue | Creating service with `duration_minutes = 0` or `duration_minutes = -30` | Rejected with HTTP 422; database check constraint `ck_pro_service_duration` strictly enforces `duration_minutes > 0`. |
| 27 | Service Catalogue | Creating service with `price = -100.00` | Rejected with HTTP 422; database check constraint `ck_pro_service_price` strictly enforces `price >= 0`. |
| 28 | RLS Context | Querying `credential_documents` without setting transaction-local GUC variables | Query returns exactly 0 rows. Fail-closed RLS policy prevents accidental exposure under context omission. |
| 29 | Cross-Tenant BOLA | Practitioner A attempts to fetch Practitioner B's credential document via direct ID | Returns HTTP 403 Forbidden or 404 Not Found. Kernel-level RLS policy returns 0 rows. |
| 30 | Reporting Isolation | BI user `db_reporting` executes `SELECT * FROM auth_sessions` or `credential_documents` | Database aborts query with SQLSTATE `42501` (`permission denied for table ...`). Table permissions explicitly revoked. |

---

## 9. Conclusion & Actionable Next Steps

This specification mining analysis establishes the complete, authoritative QA baseline for Group B (B07). The discovery verifies:
1. Exact mapping of all 17 declarative database entities and constraints across Identity and Professionals.
2. PostgreSQL RLS policy requirements, GUC context injection, connection pool sanitization, and role segregation.
3. Private Cloudflare R2 storage isolation (900s TTL, zero binary in DB, audited access with reason header).
4. The 4-tier test strategy covering happy paths, boundary limits, cross-feature integrations, and real-world workflows.
5. Strict adherence to the Live PostgreSQL Mandate, rejecting SQLite passes as proof of persistence invariants.
6. The exact structure, criteria, and status definitions for the B07 Independent QA Handoff Report.

The structured handoff report is documented in `handoff.md`.
