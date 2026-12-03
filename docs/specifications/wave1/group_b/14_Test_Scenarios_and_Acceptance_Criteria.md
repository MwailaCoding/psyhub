# Multi-Tier Test Scenarios & Acceptance Criteria Specification

**Document Reference:** `docs/specifications/wave1/group_b/14_Test_Scenarios_and_Acceptance_Criteria.md`  
**Workstream:** BE-WS02, BE-WS03, BE-WS04  
**Programme:** PsychHub Phase 6 Backend Engineering — Group B  
**Authoring Roles:** Agent B00 (Group Lead / Domain Architect) & Agent B07 (Independent Domain QA)  
**Governing Baseline:** Existing E2E Suites (`database/tests/e2e/test_workflow_01_registration_rbac.py`, `database/tests/e2e/test_workflow_02_professional_verification.py`, `database/tests/integration/test_rls_isolation.py`), Group A Shared Contracts.  
**Document Version:** 1.0.0 (Production-Ready Specification)  
**Status:** Approved for Implementation  
**Timestamp:** 2026-11-10T18:05:00Z  

---

## 1. Executive Summary & Quality Gates

This specification defines the multi-tier automated test suite, forensic verification procedures, and acceptance criteria required to validate all Group B backend engineering capabilities across BE-WS02, BE-WS03, and BE-WS04.

### Coverage & Verification Targets
- **Unit Test Coverage**: $\ge 95\%$ line coverage across cryptographic, hashing, permission mapping, and state transition modules.
- **Integration Test Coverage**: 100% of state machine transitions, session invalidation triggers, and database check constraints.
- **PostgreSQL RLS Verification**: 100% tenant/user isolation and safeguarding privacy barrier enforcement.
- **Regulatory & Boundary Audit**: Zero regressions on age-aware limits, zero duplicate Phase 5 models, and zero binary uploads.

---

## 2. Tier 1: Unit Test Specifications

| Test ID | Test Scenario | Input / Pre-conditions | Execution Steps | Expected Outcome |
|---|---|---|---|---|
| `UT-AUTH-01` | Argon2id Hashing Compliance | Cleartext password `"SecurePassword123!"` | Execute password hasher with OWASP parameters ($m=65536, t=3, p=4, \text{salt}=16\text{B}$). | Output matches regex `^\$argon2id\$v=19\$m=65536,t=3,p=4\$.+`; constant-time verification returns `True`. |
| `UT-AUTH-02` | Email Normalization & Case Insensitivity | `"  Jane.Doe@Example.COM  "` | Run email normalization validator. | Normalized to `"jane.doe@example.com"`. Matches `lower(email)` database index. |
| `UT-AUTH-03` | Under-13 Age Ineligibility | `date_of_birth = CURRENT_DATE - 12 years` | Pass date of birth to user profile validator. | Validator raises `IneligibleAgeException` (HTTP 422); rejects registration. |
| `UT-AUTH-04` | Adolescent Age Bracket Classification | `date_of_birth = CURRENT_DATE - 15 years` | Pass date of birth to user profile validator. | Sets `age_bracket = "13-17"`. Registration succeeds without error. |
| `UT-AUTH-05` | Dynamic In-Memory Permission Union | User assigned roles `["client", "professional"]` | Resolve permissions via `ROLE_PERMISSION_MAP`. | Principal possesses union set containing both `bookings:create` and `services:manage`. |
| `UT-AUTH-06` | Presigned URL HMAC Query Token Stripping | URL with query `X-Amz-Signature=abcd1234&X-Amz-Credential=xyz` | Pass URL through audit log sanitizer. | Sanitized string strips HMAC query parameters, preserving only storage path. |
| `UT-AUTH-07` | Inactivity Idle Timeout Math | `last_activity = now() - 24 hours 1 second` | Evaluate session validity against 24h idle limit. | Function returns `(False, "idle_timeout")`. |
| `UT-AUTH-08` | Absolute Ceiling Timeout Math | `created_at = now() - 7 days 1 second` | Evaluate session validity against 7d absolute limit. | Function returns `(False, "absolute_expiration")`. |

---

## 3. Tier 2: Integration Test Specifications

### 3.1 Registration, Biographical Profile & Email Verification (`IT-REG-01`)
- **Pre-conditions**: Clean test database tenant.
- **Execution**:
  1. `POST /api/v1/auth/register` with valid payload (`client` intent).
  2. Assert `users.account_status == 'pending_verification'` and `email_verified == False`.
  3. Assert `user_profiles` created with correct `age_bracket`.
  4. Assert single `user_roles` row with role `client`.
  5. Retrieve raw verification token from test mock.
  6. `POST /api/v1/auth/verify-email` with token.
  7. Assert `users.account_status == 'active'` and `email_verified == True`.
  8. Assert row created in `account_status_history`.

### 3.2 Brute-Force Defense & Exponential Lockout (`IT-AUTH-02`)
- **Pre-conditions**: Active registered user.
- **Execution**:
  1. Submit 4 consecutive invalid password attempts.
  2. Assert `failed_login_attempts == 4` and `locked_until IS NULL`.
  3. Submit 5th invalid password attempt.
  4. Assert `failed_login_attempts == 5` and `locked_until == now() + 15 minutes`.
  5. Assert audit event `auth.account.locked` emitted.
  6. Submit 6th attempt (even with valid password).
  7. Assert immediate rejection with HTTP 423 Locked and `Retry-After` header.

### 3.3 Global Session Revocation on Password Reset (`IT-SESS-03`)
- **Pre-conditions**: Active user logged in simultaneously across 3 distinct browser sessions.
- **Execution**:
  1. Assert 3 rows in `auth_sessions` with `is_revoked == False`.
  2. Request password reset via `POST /api/v1/auth/forgot-password`.
  3. Execute reset via `POST /api/v1/auth/reset-password` with valid token.
  4. Assert all 3 `auth_sessions` rows have `is_revoked == True` and `revocation_reason == 'password_reset'`.
  5. Subsequent requests using old session cookies receive HTTP 401 Unauthorized.

---

## 4. Tier 3: PostgreSQL Row-Level Security (RLS) Test Specifications

| Test ID | Scenario | Execution Steps | Expected Outcome |
|---|---|---|---|
| `RLS-ISO-01` | User Profile Cross-Tenant Isolation | Authenticate as User A (`set_config('app.current_user_id', 'user_a_uuid')`). Attempt `SELECT * FROM user_profiles WHERE user_id = 'user_b_uuid'`. | Query returns exactly `0 rows`. User A cannot read User B's profile. |
| `RLS-ISO-02` | Safeguarding Incident Barrier | Authenticate as Platform Admin (`set_config('app.current_role', 'platform_admin')`). Attempt `SELECT * FROM safeguarding_cases`. | Query returns exactly `0 rows`. Platform administrators are blocked from accessing clinical safeguarding records. |
| `RLS-ISO-03` | Safeguarding Lead Permitted Access | Authenticate as Safeguarding Lead (`set_config('app.current_role', 'safeguarding_lead')`). Attempt `SELECT * FROM safeguarding_cases`. | Query succeeds; returns authorized clinical case records. |
| `RLS-ISO-04` | Connection Pool Cleanup Sanitization | Check out connection, execute RLS query, return connection to pool. Check out connection for unauthenticated request without setting GUCs. | `current_setting('app.current_user_id', true)` evaluates to empty string `""`. Zero context bleed across pooled connections. |

---

## 5. Tier 4: End-to-End Professional Verification Workflow (`E2E-VER-01`)

- **Step 1 (Application Ingestion)**: User registers and submits professional application with category `clinical_psychologist`, attaches degree scroll and annual practicing license via presigned R2 upload.
- **Step 2 (Evidence Inspection & Audit)**: Verifier claims application (`status = 'under_review'`), requests document view with header `X-Access-Reason: "Annual regulatory license primary-source recheck"`.
  - Assert row created in `sensitive_access_events` with `target_data_domain = 'credential_document'`.
  - Assert HMAC signature token stripped from audit record.
- **Step 3 (Primary-Source Verification)**: Verifier records `verification_method = 'registry_lookup'`, notes KMPDC/KCPA confirmation ID, updates credential to `verified`.
- **Step 4 (Authorization Issuance)**: Compliance officer approves application.
  - Assert `professional_authorizations` row created with `authorization_status = 'authorized'` and `expires_at = now() + 1 year`.
  - Assert `user_roles` updated with `professional` role.
  - Assert `users.account_status` remains `active`.
- **Step 5 (Profile Publication)**: Practitioner adds active service and toggles `is_published = True`.
  - Assert profile appears in public directory query (`GET /api/v1/public/professionals`).
- **Step 6 (Decoupled License Expiration)**: Simulate annual license expiration (`expires_at < now()`).
  - Run verification background sweeper.
  - Assert `authorization.authorization_status == 'expired'`.
  - Assert `profile.is_published == False`.
  - **Critical Invariant**: Assert `user.account_status == 'active'` (practitioner retains full client/learner privileges).

---

## 6. Tier 5: Negative & Adversarial Security Test Specifications

| Test ID | Attack / Edge Scenario | Test Execution | Expected System Defense |
|---|---|---|---|
| `SEC-ADV-01` | Verification Token Replay | Re-submitting a previously consumed email verification token. | HTTP 400 Bad Request (`TOKEN_ALREADY_USED`). Status remains unchanged. |
| `SEC-ADV-02` | Presigned URL Tampering | Modifying query parameters on an expired or altered Cloudflare R2 presigned URL. | Cloudflare R2 rejects with HTTP 403 SignatureDoesNotMatch. |
| `SEC-ADV-03` | Unauthorized Profile Publication Bypass | Calling `POST .../profile/publish` when authorization is `pending` or `suspended`. | HTTP 403 Forbidden (`AUTHORIZATION_REQUIRED`). Profile remains unpublished. |
| `SEC-ADV-04` | Credential Access Reason Bypass | Calling `GET .../document-view` without `X-Access-Reason` or with reason $< 10$ characters. | HTTP 422 Unprocessable Entity (`ACCESS_REASON_REQUIRED`). Zero presigned URL generated. |
| `SEC-ADV-05` | Guardian Account Creation Attempt | Inbound payload attempting to set `role = 'guardian'` or create parent-child link. | HTTP 400 Bad Request. Guardian module explicitly rejected. |
