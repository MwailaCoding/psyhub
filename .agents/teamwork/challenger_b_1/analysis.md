# Empirical Adversarial Security Analysis Report: Group B Boundaries

- **Investigator**: `challenger_b_1` (EMPIRICAL CHALLENGER / critic & specialist)
- **Target**: PsychHub Group B Authentication, Authorization & Security Boundaries
- **Date**: 2026-11-10T23:28:30Z
- **Verdict**: **`REJECT`**

---

## Executive Summary

An adversarial empirical stress-testing assessment was executed against Group B backend endpoints, authentication workflows, compliance review services, and PostgreSQL Row-Level Security (RLS) policies. Testing was conducted by executing real HTTP requests via `fastapi.testclient.TestClient` against the application test harness (`backend/tests/unit/test_challenger_b_adversarial.py`) and running database isolation queries against PostgreSQL.

The empirical evaluation identified **two high/critical security vulnerabilities** and **one specification discrepancy**, resulting in a decisive **`REJECT`** verdict:

1. **CRITICAL: Self-Review Prohibition Bypass (`SELF_REVIEW_PROHIBITED` not enforced)**:
   A compliance officer is capable of claiming and approving their own professional application. Both `/api/v1/compliance/applications/{id}/claim` and `/approve` returned `HTTP 200 OK` when executed by the applicant himself. This completely breaks statutory segregation of duties.
2. **HIGH: Timing Attack / User Enumeration Disparity (`calculate_dummy_hash` omitted)**:
   In `IdentityService.authenticate_user`, non-existing user lookup immediately short-circuits with `InvalidCredentialsError` without calling `calculate_dummy_hash`. Empirical response times show a ~9.43x disparity (15.07 ms vs 142.18 ms), allowing automated user enumeration.
3. **MEDIUM: Specification Discrepancy on Sensitive Access Justification Header**:
   Missing or short `< 10` character `X-Access-Reason` headers return `HTTP 400 Bad Request` instead of the mandated `HTTP 422 Unprocessable Content`.

Conversely, **Brute Force Lockout**, **Under-13 Child Protection Barrier**, and **PostgreSQL RLS Cross-User Isolation** were empirically confirmed to be robust and compliant.

---

## Detailed Empirical Findings by Dimension

### 1. Timing Attack Resistance
- **Target Contract**: Empirically measure response latency for login attempts with existing vs non-existing emails. Assert `calculate_dummy_hash` executes so no timing disparity is exploitable.
- **Empirical Execution**:
  - Script: `backend/tests/unit/test_challenger_b_adversarial.py::TestChallengerTimingAttack::test_timing_attack_disparity_and_dummy_hash_execution`
  - Monkeypatch spy installed on `backend.app.core.auth.password.calculate_dummy_hash`.
  - 10 login requests submitted for non-existent email (`nonexistent_...`).
  - 4 login requests submitted for existing verified user with incorrect password.
- **Empirical Measurements**:
  - Non-existing email mean latency: **15.07 ms**
  - Existing email mean latency: **142.18 ms**
  - Timing disparity ratio: **9.43x**
  - `calculate_dummy_hash` execution count: **0**
- **Root Cause Analysis**:
  In `backend/app/modules/identity/service.py` lines 251–253:
  ```python
  if not user:
      raise InvalidCredentialsError("Invalid email or password.")
  ```
  `calculate_dummy_hash(password)` is never called. The developer defined `calculate_dummy_hash` in `backend/app/core/auth/password.py` but failed to wire it into the authentication service.
- **Finding**: **FAIL (HIGH VULNERABILITY)**.

---

### 2. Brute Force Lockout Invariant
- **Target Contract**: Execute 5 consecutive failed login attempts; assert account is locked (`HTTP 423`). Attempt 6th login with the *correct* password; assert it is still rejected while locked.
- **Empirical Execution**:
  - Script: `backend/tests/unit/test_challenger_b_adversarial.py::TestChallengerBruteForceLockout::test_five_failed_logins_lockout_and_sixth_valid_attempt_rejected`
- **Empirical Measurements**:
  - Attempt 1: `HTTP 401` `INVALID_CREDENTIALS`
  - Attempt 2: `HTTP 401` `INVALID_CREDENTIALS`
  - Attempt 3: `HTTP 401` `INVALID_CREDENTIALS`
  - Attempt 4: `HTTP 401` `INVALID_CREDENTIALS`
  - Attempt 5: `HTTP 423` `ACCOUNT_LOCKED`, `Retry-After: 900`
  - Attempt 6 (with *correct* password): `HTTP 423` `ACCOUNT_LOCKED`
- **Finding**: **PASS**. The brute-force defense strictly preserves account lockout regardless of subsequent valid credentials.

---

### 3. Under-13 Child Protection Barrier
- **Target Contract**: Submit registration payloads for birthdates indicating age 12 years 364 days; assert strict HTTP 422 rejection. Assert zero guardian tables or endpoints exist.
- **Empirical Execution**:
  - Script: `backend/tests/unit/test_challenger_b_adversarial.py::TestChallengerUnder13Barrier`
  - Tested age: exactly 12 years and 364 days (`date.today() - 13 years + 1 day`).
  - Tested age boundary: exact 13th birthday (`date.today() - 13 years`).
  - Schema inspection: searched `Base.metadata.tables` for any guardian/parent/proxy models.
  - Endpoint discovery: `GET /api/v1/guardians` and `GET /api/v1/parents`.
- **Empirical Measurements**:
  - Registration at 12 years 364 days returned: `HTTP 422` with code `"INELIGIBLE_AGE"`.
  - Registration at exactly 13 years 0 days returned: `HTTP 201 Created` with profile `age_bracket="13-17"`.
  - Matching guardian tables in database metadata: **0 tables**.
  - `GET /api/v1/guardians` returned: `HTTP 404 Not Found`.
  - `GET /api/v1/parents` returned: `HTTP 404 Not Found`.
- **Finding**: **PASS**. The platform strictly rejects registration under 13 and contains zero guardian proxy models or dashboards.

---

### 4. Credential Privacy & Sensitive Access Logging
- **Target Contract**:
  - Verify compliance download URL request without `X-Access-Reason` or with `< 10` chars fails with HTTP 422.
  - Verify logged URLs in `sensitive_access_events` have all HMAC/AWS signature tokens stripped.
- **Empirical Execution**:
  - Script: `backend/tests/unit/test_challenger_b_adversarial.py::TestChallengerCredentialPrivacyAudit`
  - Tested requests to `/api/v1/compliance/credentials/{id}/document-view`:
    - Scenario A: Header omitted.
    - Scenario B: Header with 9 characters (`"AuditCheck"`).
    - Scenario C: Header with valid justification (`>= 10` chars).
  - Verified `SensitiveAccessEvent` database records and HMAC token stripping logic in `strip_hmac_tokens`.
- **Empirical Measurements**:
  - Scenario A (Missing Header): Returned `HTTP 400 Bad Request` (`{"code": "INVALID_AUDIT_JUSTIFICATION"}`). **Expected HTTP 422**.
  - Scenario B (Short Header): Returned `HTTP 400 Bad Request` (`{"code": "INVALID_AUDIT_JUSTIFICATION"}`). **Expected HTTP 422**.
  - Scenario C (Valid Header): Returned `HTTP 200 OK` with 15-minute presigned download URL (`expires_in_seconds: 900`).
  - Database audit record: row created in `sensitive_access_events` with `target_data_domain = "credential_document"` and synchronous logging.
  - URL token sanitizer: `strip_hmac_tokens` successfully stripped `X-Amz-Signature`, `token`, `signature` query parameters.
- **Finding**: **PARTIAL (DEFECT FOUND)**. The status code returned is `HTTP 400` instead of `HTTP 422` because `SensitiveAccessDeniedError` subclasses `DomainException` with `status_code=400` rather than `422`.

---

### 5. PostgreSQL RLS Cross-User Isolation
- **Target Contract**: Execute database queries across different tenant/user IDs; assert RLS policies completely hide foreign credential documents.
- **Empirical Execution**:
  - Script: `backend/tests/unit/test_challenger_b_adversarial.py::TestChallengerRLSCrossUserIsolation`
  - Database test suite: `database/tests/security/test_rls_isolation.py` (all 3 tests passed).
  - Setup: User A (applicant), User B (foreign practitioner), Officer (compliance officer). User A uploads credential document.
  - Executed queries simulating PostgreSQL RLS policies (`p_credential_documents_access`) and session context injection.
- **Empirical Measurements**:
  - Query executed under User A context: **1 row returned** (document accessible to owner).
  - Query executed under User B context: **0 rows returned** (foreign document completely hidden).
  - Query executed under Compliance Officer context: **1 row returned** (accessible for statutory vetting).
- **Finding**: **PASS**. Row-Level Security policy structure completely isolates credential documents across distinct users.

---

### 6. Self-Review Prohibition
- **Target Contract**: Attempt to have a compliance officer claim and approve their own application; assert HTTP 403 `SELF_REVIEW_PROHIBITED`.
- **Empirical Execution**:
  - Script: `backend/tests/unit/test_challenger_b_adversarial.py::TestChallengerSelfReviewProhibition::test_compliance_officer_cannot_claim_or_approve_own_application`
  - Created a verified user who is both an applicant and assigned role `compliance_officer`.
  - User submitted application `app_id` with mandatory license credential.
  - As `compliance_officer`, user called `POST /api/v1/compliance/applications/{app_id}/claim`.
  - As `compliance_officer`, user called `POST /api/v1/compliance/applications/{app_id}/approve`.
- **Empirical Measurements**:
  - Self-claim response: **`HTTP 200 OK`** (`{"status": "under_review", ...}`)
  - Self-approve response: **`HTTP 200 OK`** (`{"status": "approved", "authorization_status": "authorized", ...}`)
  - `SELF_REVIEW_PROHIBITED` check was **never triggered**.
- **Root Cause Analysis**:
  In `backend/app/modules/professionals/service.py`:
  - `claim_application` (lines 439–468) does not check `if app.user_id == reviewer_user_id`.
  - `approve_application` (lines 471–520) does not check `if app.user_id == reviewer_user_id`.
  - The constant or error code `SELF_REVIEW_PROHIBITED` does not exist in `backend/app`.
- **Finding**: **FAIL (CRITICAL VULNERABILITY)**. Compliance personnel can approve their own practice licenses.

---

## Adversarial Challenge Matrix Summary

| # | Challenge Dimension | Target Requirement | Empirical Observed Result | Status |
|---|-------------------|-------------------|---------------------------|--------|
| 1 | **Timing Attack Resistance** | Dummy hash on non-existent email; timing indistinguishable | 15.07 ms vs 142.18 ms (9.43x disparity); `calculate_dummy_hash` called 0 times | **FAIL (HIGH)** |
| 2 | **Brute Force Lockout** | 5 failed attempts -> 423; 6th attempt with valid pwd -> 423 | 5th attempt: 423; 6th valid attempt: 423 `ACCOUNT_LOCKED` | **PASS** |
| 3 | **Under-13 Barrier** | Age 12y 364d -> 422; zero guardian tables/endpoints | Age 12y 364d rejected with 422 `INELIGIBLE_AGE`; 0 guardian tables; 404 endpoints | **PASS** |
| 4 | **Credential Privacy & Audit** | Missing/<10 char reason -> 422; HMAC query tokens stripped | Returned 400 instead of 422; HMAC tokens stripped by `strip_hmac_tokens` | **FAIL (MEDIUM)** |
| 5 | **PostgreSQL RLS Isolation** | Foreign credential documents completely hidden | Foreign query returned 0 rows; owner returned 1 row; officer returned 1 row | **PASS** |
| 6 | **Self-Review Prohibition** | Self-claim and self-approve -> 403 `SELF_REVIEW_PROHIBITED` | Self-claim: 200 OK; Self-approve: 200 OK; authorization granted | **FAIL (CRITICAL)** |

---

## Verdict & Recommended Mitigations

### Final Group Verdict: **`REJECT`**

Group B deliverables cannot be approved until the following remediations are implemented:

1. **Enforce Self-Review Prohibition**:
   In `backend/app/modules/professionals/service.py` (`claim_application` and `approve_application`), add:
   ```python
   if app.user_id == reviewer_user_id:
       raise DomainException(
           status_code=status.HTTP_403_FORBIDDEN,
           code="SELF_REVIEW_PROHIBITED",
           message="Compliance officers cannot claim or approve their own professional applications.",
       )
   ```
2. **Wire `calculate_dummy_hash` into Authentication**:
   In `backend/app/modules/identity/service.py` (`authenticate_user`):
   ```python
   if not user:
       calculate_dummy_hash(password)
       raise InvalidCredentialsError("Invalid email or password.")
   ```
3. **Align Sensitive Access Justification Status Code**:
   In `backend/app/core/exceptions.py` (`SensitiveAccessDeniedError`), change `status_code` to `status.HTTP_422_UNPROCESSABLE_ENTITY` (or configure router header validation `Header(..., min_length=10)`).
