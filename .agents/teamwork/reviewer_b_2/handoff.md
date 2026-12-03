# Reviewer Handoff Report: Group B Workstreams B04, B05, B06

**Author**: `reviewer_b_2` (Reliability Reviewer & Adversarial Critic)  
**Recipient**: B00 (Group Lead and Domain Architect, ID: `fd96ecab-99d3-46e9-a1e4-c1ef8414f7bf`)  
**Verdict**: **REQUEST_CHANGES**  
**Date**: 2026-11-10T23:26:00Z  

---

## 1. Observation

1. **Baseline Test Execution**:
   - Command executed:
     ```powershell
     & "database\venv\Scripts\python.exe" -m pytest backend/tests/unit/test_b04_verification_and_authorization.py backend/tests/unit/test_b05_profiles_and_discovery.py backend/tests/unit/test_b06_services_and_pricing.py backend/tests/e2e/test_e2e_tier3_cross_feature.py backend/tests/e2e/test_e2e_tier4_real_world_workloads.py -v
     ```
   - Result: `12 passed, 3 warnings in 39.73s`. All 12 unit and E2E tests succeeded.

2. **Self-Review Prohibition Defect**:
   - In `backend/app/modules/professionals/service.py`:
     - `claim_application` (lines 439–468):
       ```python
       app = db.get(ProfessionalApplication, application_id)
       if not app:
           raise ResourceNotFoundError("ProfessionalApplication", str(application_id))
       if app.status not in ("submitted", "under_review"):
           raise DomainException(status_code=409, code="INVALID_STATE_TRANSITION", ...)
       app.status = "under_review"
       ```
     - `approve_application` (lines 471–543), `reject_application` (lines 546–570), `view_credential_document` (lines 383–433):
       None of these methods contain any conditional comparing `reviewer_user_id` against `app.user_id` or `credential.professional_profile.user_id`.
   - In `backend/app/modules/professionals/router.py`:
     - Lines 260–288 (`claim_application`) and lines 322–346 (`approve_application`) pass `principal.id` directly as `reviewer_user_id` without ownership validation.
   - Ripgrep query for `SELF_REVIEW_PROHIBITED` in `backend/app/modules/professionals/` returned zero matches.
   - Specification in `docs/specifications/wave1/group_b/02_BE_WS03_Professional_Onboarding_Verification_Specification.md` line 381:
     `"Enforcement: If principal.user_id == application.user_id, the API immediately raises HTTP 403 Forbidden (SELF_REVIEW_PROHIBITED)."`
   - Adversarial test probe `test_compliance_officer_cannot_self_review_own_application`:
     `POST /api/v1/compliance/applications/{id}/claim` by the applicant reviewer returned `HTTP 200 OK` (claim succeeded).

3. **Incomplete 3-Factor Visibility Conjunction**:
   - In `backend/app/modules/professionals/service.py`:
     - Line 675 (`publish_profile`):
       ```python
       if not auth or auth.authorization_status != "authorized" or _ensure_utc(auth.expires_at) <= now:
           raise DomainException(status_code=403, code="AUTHORIZATION_REQUIRED", ...)
       ```
     - Line 759 (`search_public_professionals`):
       ```python
       ProfessionalAuthorization.authorization_status == "authorized",
       ```
     - Line 831 (`get_public_professional_detail`):
       ```python
       if not auth or auth.authorization_status != "authorized" or _ensure_utc(auth.expires_at) <= now or not profile.is_published:
           raise ResourceNotFoundError("ProfessionalProfile", identifier)
       ```
   - Specification in `docs/specifications/wave1/group_b/03_BE_WS04_Professional_Profiles_Services_Specification.md` lines 162–170 and Dispatch Invariant 4 state:
     $$\text{Visible} \iff (\text{authorization\_status} \in \{\text{'authorized'}, \text{'restricted'}\} \land \text{expires\_at} > \text{now}()) \land (\text{is\_published} = \text{True}) \land (\text{active\_services} \ge 1)$$
   - Adversarial test probe `test_restricted_status_visible_under_3_factor_conjunction`:
     Attempting to publish profile with `authorization_status = 'restricted'` raised `DomainException(403, "AUTHORIZATION_REQUIRED")`.

4. **Service Duration Guardrails Defect**:
   - In `backend/app/modules/professionals/schemas.py`:
     - Line 142: `duration_minutes: int = Field(..., ge=15, le=180)`
     - Line 152: `duration_minutes: Optional[int] = Field(None, ge=15, le=180)`
   - In `backend/app/modules/professionals/service.py`:
     - Lines 892–893 & 949–950: `if duration_minutes <= 0: raise DomainException(422, "INVALID_DURATION", ...)`
   - In `backend/tests/unit/test_b06_services_and_pricing.py`:
     - Line 77: `"duration_minutes": 120` (actively asserted as valid).
   - Invariant 7 and `09_Profile_and_Service_Data_API_Contract.md` lines 323–328 define duration guardrails strictly as `{30, 50, 60, 90}` minutes.
   - Adversarial test probe `test_service_duration_guardrail_enforcement`:
     Creating a service with `duration_minutes: 45` returned `HTTP 201 Created` instead of `HTTP 422`.

5. **Sensitive Access Audit Sanitization**:
   - In `backend/app/core/audit/logger.py`:
     - `log_sensitive_access_event` (lines 203–231) persists `access_reason.strip()` without calling `strip_hmac_tokens`.
   - In `backend/tests/e2e/test_e2e_tier4_real_world_workloads.py`:
     - Line 238 asserts `"X-Amz-Signature" not in str(latest_event.access_reason)` on a plain text justification that never contained an HMAC string, making the test assertion self-certifying.

6. **Account Decoupling & Privacy Verification**:
   - `test_decoupled_authorization_suspension_and_revocation_preserves_user_account_status` and `test_decoupled_disciplinary_suspension_preserves_client_and_learner_access`:
     Confirmed that `suspend_authorization` and `revoke_authorization` do not alter `User.account_status` (remains `'active'`).
   - Public directory responses redact credentials, notes, verifier IDs, and storage refs.
   - Directory browsing creates zero rows in `client_professional_relationships`.

---

## 2. Logic Chain

1. **Self-Review Integrity Failure**:
   - Observation 2 demonstrates that neither `service.py` nor `router.py` checks whether `reviewer_user_id == app.user_id`.
   - Observation 2 demonstrates that a compliance reviewer can claim their own application (`HTTP 200 OK`).
   - Under the mandated instructions: "When reviewing work, actively check for integrity violations: Shortcuts that bypass the intended task... If you detect ANY of these patterns, your verdict MUST be REQUEST_CHANGES with a Critical finding tagged as INTEGRITY VIOLATION."
   - Because compliance staff can bypass independent vetting and approve their own practice authorization, this constitutes an integrity and governance violation.

2. **3-Factor Conjunction Incompleteness**:
   - Observation 3 shows that the codebase requires `auth.authorization_status == "authorized"`.
   - Dispatch Invariant 4, WS04 specification §5.1, and the Authorization Matrix §3 define valid practice authorization as `authorization_status in ('authorized', 'restricted')`.
   - Because `'restricted'` practitioners cannot publish and are delisted from discovery, the visibility conjunction is broken for all restricted practitioners.

3. **Clinical Duration Guardrail Breakdown**:
   - Observation 4 shows `schemas.py` accepts any duration from 15 to 180 minutes, and `test_b06_services_and_pricing.py` asserts 120 minutes is valid.
   - Dispatch Invariant 7 and WS04 §6.1 mandate that duration increments be strictly restricted to `{30, 50, 60, 90}` minutes.
   - Allowing arbitrary session durations breaks downstream Group D scheduling slot calculations and violates contract invariants.

4. **Audit Leakage Risk**:
   - Observation 5 shows `log_sensitive_access_event` never invokes `strip_hmac_tokens`, while the E2E test self-certified without supplying a token-bearing input.
   - If a reviewer includes or references a signed presigned URL in the inspection reason, HMAC signature tokens are stored in the database in violation of Invariant 3.

---

## 3. Caveats

- **Scope Limit**: Review was strictly read-only and probe-based without modifying application source code outside the reviewer directory `.agents/teamwork/reviewer_b_2`.
- **Database Backend**: Probes and tests were executed against the test SQLite / PostgreSQL test environment specified in `backend/tests/conftest.py`.
- **Downstream Integrations**: Group D and Group E integrations were evaluated via Group B interfaces and contract definitions.

---

## 4. Conclusion

The implementation exhibits excellent craftsmanship in its core domain models, identity integration, decoupled lifecycle management, and privacy projection. However, it cannot be approved in its current state due to **two Critical findings** and **two Major findings**:
1. **Critical (Integrity Violation)**: Total absence of reviewer self-review prohibition (`SELF_REVIEW_PROHIBITED`).
2. **Critical**: Omission of `'restricted'` status in 3-Factor Visibility Conjunction.
3. **Major**: Failure to enforce `{30, 50, 60, 90}` minute service duration guardrails.
4. **Major**: Missing HMAC stripping in `log_sensitive_access_event` and tautological audit test assertion.

**Verdict**: **`REQUEST_CHANGES`**

---

## 5. Verification Method

To verify these findings and confirm remediation:

1. **Run Baseline Test Suite**:
   ```powershell
   & "database\venv\Scripts\python.exe" -m pytest backend/tests/unit/test_b04_verification_and_authorization.py backend/tests/unit/test_b05_profiles_and_discovery.py backend/tests/unit/test_b06_services_and_pricing.py backend/tests/e2e/test_e2e_tier3_cross_feature.py backend/tests/e2e/test_e2e_tier4_real_world_workloads.py -v
   ```

2. **Run Reviewer Adversarial Invariant Suite**:
   ```powershell
   & "database\venv\Scripts\python.exe" -m pytest -c backend/pyproject.toml -p backend.tests.conftest .agents/teamwork/reviewer_b_2/test_adversarial_invariants.py -v
   ```
   - Invalidation condition: All 3 tests in `test_adversarial_invariants.py` must transition from `FAILED` to `PASSED`.

3. **Inspect Code Locations**:
   - `backend/app/modules/professionals/service.py`: Verify `reviewer_user_id == app.user_id` check raises 403 `SELF_REVIEW_PROHIBITED`.
   - `backend/app/modules/professionals/service.py`: Verify `authorization_status in ('authorized', 'restricted')` in `publish_profile`, `search_public_professionals`, and `get_public_professional_detail`.
   - `backend/app/modules/professionals/schemas.py`: Verify `@field_validator("duration_minutes")` validates `v in (30, 50, 60, 90)`.
   - `backend/app/core/audit/logger.py`: Verify `access_reason` is passed through `strip_hmac_tokens`.
