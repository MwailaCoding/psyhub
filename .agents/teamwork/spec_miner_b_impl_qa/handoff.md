# Handoff Report: Group B QA and Acceptance Verification Requirements (B07)

**Document Reference:** `PSYCHHUB-QA-GROUP-B-HANDOFF-v1.0`  
**Authoring Agent:** `spec_miner_b_impl_qa` (QA Specification Investigator)  
**Target Recipient:** Orchestrator & Backend Engineering Lead (Agent 00 / `2402929d-adf0-499f-b6c1-3b92f2ad7765`)  
**Working Directory:** `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_b_impl_qa\`  
**Date:** 2026-11-10T21:58:00Z  
**Type:** Hard Handoff (Investigation & Specification Mining Complete)

---

## 1. Observation

Direct observations extracted from authoritative documents in `docs/qa/`, `docs/specifications/wave1/group_b/`, and `database/tests/`:

1. **The Live PostgreSQL Mandate & The "SQLite Rejection Rule"**:
   - `docs/qa/05_postgresql_verification_matrix.md:23-26`:
     > "MANDATORY ACCEPTANCE RULE: All persistent database tests asserting Row-Level Security (RLS), Engine GiST Exclusion Constraints, Transaction-Local GUC Context, PL/pgSQL Procedural Triggers, Advisory Locks, and Database Role Segregation MUST EXECUTE AGAINST A LIVE POSTGRESQL 18 INSTANCE... SQLite test execution CANNOT and WILL NOT be accepted as proof of PostgreSQL behavior. Any test suite that passes against SQLite or utilizes Python-level mock simulations to bypass database engine evaluation is classified as an INTEGRITY DEFECT (Severity P1) and immediately fails BE-WS14 acceptance."
   - `docs/qa/12_independent_acceptance_checklist.md:73-82`:
     > "Any acceptance test report or workstream deliverable that cites SQLite test execution as evidence for: Row-Level Security (RLS) enforcement... Transaction-local GUC propagation... WILL BE REJECTED IMMEDIATELY AS LEGALLY VOID."

2. **Group B Persistence Entities & Constraints**:
   - `docs/qa/05_postgresql_verification_matrix.md:117-129` (Module 3: Identity & Access):
     8 entities (`User`, `UserProfile`, `Role`, `UserRole`, `AuthSession`, `EmailVerification`, `AccountStatusHistory`, `SecurityEvent`) with explicit constraints: `ix_users_lower_email` (case-insensitive unique index), `ck_user_status`, `uq_user_roles_user_role`, `uq_auth_sessions_session_token_hash`, `uq_email_verifications_token_hash`.
   - `docs/qa/05_postgresql_verification_matrix.md:207-220` (Module 10: Professionals & Verification):
     9 entities (`ProfessionalCategory`, `ProfessionalProfile`, `ProfessionalApplication`, `ApplicationReview`, `ProfessionalCredential`, `CredentialDocument`, `CredentialVerification`, `ProfessionalAuthorization`, `ProfessionalService`) with explicit constraints: `uq_professional_categories_code`, `uq_professional_profiles_user_id`, `ck_pro_profile_rate >= 0`, `ck_pro_app_status`, `ck_credential_status`, `ck_cred_doc_size > 0`, `uq_professional_authorizations_profile_id`, `ck_pro_auth_status`, `ck_pro_service_duration > 0`, `ck_pro_service_price >= 0`.

3. **Row-Level Security (RLS) on Credential Documents**:
   - `docs/qa/05_postgresql_verification_matrix.md:334`:
     Table `credential_documents`, Policy `p_credential_documents_access`. Permitted roles: `super_admin`, `compliance_officer`, and owning practitioner (`pp.user_id = current_user_id::UUID`). Forbidden roles: all clients, other practitioners, general support agents, `db_reporting`. Negative assertion: "Practitioner A querying Practitioner B's diplomas or licenses returns 0 rows."
   - `database/src/psychhub_db/security/apply_rls.py:26, 33, 117-128`:
     Enforces `ALTER TABLE credential_documents FORCE ROW LEVEL SECURITY;` and restrictive policy filtering via `current_setting('app.current_role', true)` and `current_setting('app.current_user_id', true)`.

4. **Private Storage, Tiered TTL & Audit Headers**:
   - `docs/qa/07_security_and_privacy_test_matrix.md:173-185`:
     "Files stored in Cloudflare R2 under private namespace `r2://psychhub-credentials/`... Presigned GET URLs generated only after authorization verification, with maximum TTL of 15 minutes (900 seconds)."
   - `docs/qa/07_security_and_privacy_test_matrix.md:220-224`:
     Tiered TTL contracts: Safeguarding Evidence (300s), Clinical Intake (600s), Professional Credentials & Recordings (900s), Public Educational Media (86,400s).
   - `docs/specifications/wave1/group_b/11_API_Endpoint_Catalogue.md:187-194`:
     Endpoint `GET /api/v1/compliance/credentials/{id}/document-view` requires mandatory header `X-Access-Reason: string (min 10 chars, mandatory)` and synchronously logs `sensitive_access_events`.

5. **Authentication, Lockout & Instant Session Revocation**:
   - `docs/qa/07_security_and_privacy_test_matrix.md:233-246`:
     "Revoking an authenticated session (upon user logout, password reset, or account suspension) immediately invalidates the associated JWT token across all distributed application nodes within $\le 100\text{ms}$." Redis token blacklist + database revocation.
   - `docs/specifications/wave1/group_b/14_Test_Scenarios_and_Acceptance_Criteria.md:55-65`:
     Brute-force lockout (`IT-AUTH-02`): 5 consecutive invalid password attempts trigger `locked_until = now() + 15 minutes`; subsequent attempts return HTTP 423 Locked with `Retry-After`.

6. **Connection Pool Sanitization & Database Role Hardening**:
   - `docs/qa/05_postgresql_verification_matrix.md:448-460`:
     QueuePool `on_checkin` hook executes `RESET ALL;` and clears `app.current_user_id`, `app.current_role`, `app.current_tenant_id`. Invalidation on failure.
   - `database/src/psychhub_db/security/roles.sql:151-175`:
     Explicit `REVOKE ALL` on `credential_documents`, `auth_sessions`, `email_verifications`, `password_resets`, and `security_events` from `db_reporting`.

7. **Existing Test Suites & Flaw Identified in Legacy Code**:
   - `database/tests/e2e/test_workflow_01_registration_rbac.py:37-244`:
     Working tests for nominal registration, case-insensitive email rejection, single-use email verification, multi-role assignment, and duplicate role blocking.
   - `database/tests/e2e/test_workflow_02_professional_verification.py:34-254`:
     Working tests for professional onboarding, credential upload, primary-source verification, authorization grant, expired license restriction, and service pricing.
   - `database/tests/security/test_rls_isolation.py:76-85, 160-170`:
     Tests simulated RLS using Python boolean checks rather than executing native SQL under role `db_app`. Documented as Discrepancy DISC-05 in `docs/qa/07_security_and_privacy_test_matrix.md:383`.
   - `database/tests/conftest.py:74-80`:
     Test engine falls back to SQLite when PostgreSQL is unavailable, violating Gate G4 if used as proof of persistent invariants.

8. **Gate G5 Acceptance Report Template & Status Definitions**:
   - `docs/qa/14_g5_backend_acceptance_report_template.md:32-38, 107-118`:
     Mandatory sections: Executive Summary, Verification Methodology (must cite Live PostgreSQL 18 container), Test Execution Results (zero failed tests, $\ge 85\%$ statement coverage), Defect Status (strictly 0 open P1 and P2 defects), Technical Invariants Forensic Audit, Wave 1 Boundary Compliance, Formal Signatures.
   - Standard handoff statuses: BLOCKED, IN PROGRESS, READY FOR REVIEW, ACCEPTED.

---

## 2. Logic Chain

1. **From Invariant Requirements to Engine Mandate**:
   - Observations 1 and 3 establish that `credential_documents` is protected by PostgreSQL Row-Level Security (`p_credential_documents_access`) and transaction-local GUC settings (`app.current_user_id`, `app.current_role`).
   - SQLite fundamentally lacks RLS and GUC capabilities.
   - Therefore, any test harness that falls back to SQLite (Observation 7) or evaluates access in Python (Observation 7, DISC-05) fails Gate G4 and is invalid for acceptance. Live PostgreSQL 15+ container execution via `testcontainers` is strictly required.

2. **From Statutory Privacy to Storage & Route Contracts**:
   - Under Kenya DPA 2019 and medical ethics (Observation 4), professional credentials contain statutory licenses, medical board IDs, and identity documents that cannot be publicly exposed.
   - Database entities store zero binary data (Observation 2, `storage_ref` only).
   - Presigned URLs must enforce a strict 900-second TTL contract and require an audit reason (`X-Access-Reason`, Observation 4).
   - Therefore, test suites must verify both positive access (owner and compliance verifier) and negative access (clients, other therapists, unauthenticated users), confirming zero unauthorized access and proper audit logging in `sensitive_access_events`.

3. **From Account Lifecycle to Privilege Decoupling**:
   - The user request and domain specifications (Observation 2, 5, 7) mandate that selecting a `professional` role does not grant professional privileges without formal authorization, and that license expiration must not delete or suspend the underlying user account.
   - Therefore, the QA strategy must explicitly assert decoupling: when `professional_authorizations.authorization_status` transitions to `'expired'`, `professional_profiles.is_published` becomes `FALSE`, but `users.account_status` remains `'active'`.

4. **From System Architecture to 4-Tier Test Structure**:
   - To provide thorough, non-duplicative test coverage across all Group B workstreams:
     * Tier 1 must validate isolated pure logic (Argon2id hashing, age math, permission unions).
     * Tier 2 must enforce boundary limits, lockouts (5 failed logins -> 15 min lock), and invalid state machine transitions.
     * Tier 3 must test cross-feature combinations (Multi-role union, session revocation on password reset, RLS isolation, pool sanitization).
     * Tier 4 must exercise end-to-end multi-actor business journeys (Registration WF-01, Professional Onboarding WF-02, Profile Publication WF-03).

5. **From Gate Criteria to Formal Handoff**:
   - Observation 8 specifies that acceptance requires zero open P1/P2 defects, live PostgreSQL verification attestation, and a structured report conforming to `14_g5_backend_acceptance_report_template.md`.
   - The handoff status can only be set to `ACCEPTED` once all 6 gates (G0–G5) are independently verified.

---

## 3. Caveats

1. **Live External Regulator APIs**:
   - Integration with external statutory regulators (e.g. KMPDC online portal) is manual primary-source lookup for Wave 1. No automated external regulator APIs or simulated responses are to be fabricated.
2. **Payment Collection & Financial Tariffs (Group E Boundary)**:
   - Group B specifies service duration and base pricing (`ProfessionalService.price`), but payment collection, M-Pesa billing, commission calculations, and payout execution belong strictly to Group E. Group B test suites verify pricing field contracts only.
3. **Local Developer Environment vs CI**:
   - If a local workstation lacks Docker or a running PostgreSQL 18 instance, unit tests may execute against SQLite, but this run cannot be used for formal B07 acceptance signoff. Acceptance signoff mandates Level 3 (live container) execution.

---

## 4. Conclusion

1. **Comprehensive Specification Extraction Complete**:
   The authoritative QA and acceptance baseline for Group B (B07) has been fully mined and documented in `analysis.md`.
2. **Clear Architecture & Invariant Mapping**:
   All 17 database entities, database constraints, RLS policy `p_credential_documents_access`, Cloudflare R2 private bucket isolation (900s TTL), authentication lockout, session revocation ($\le 100\text{ms}$), and pool sanitization are rigorously detailed.
3. **Actionable 4-Tier Test Strategy**:
   The 4-tier strategy (Feature Coverage, Boundary & Corner Cases, Cross-Feature Combinations, Real-World Workflows) bridges existing legacy tests (`test_workflow_01_registration_rbac.py`, `test_workflow_02_professional_verification.py`) and resolves historical test simulation flaws (DISC-05).
4. **Unambiguous Acceptance & Handoff Standard**:
   The exact criteria for Gates G0–G5, the consolidated report structure, and status definitions (BLOCKED, IN PROGRESS, READY FOR REVIEW, ACCEPTED) are ready for immediate use by the implementation and QA verification agents.

---

## 5. Verification Method

To independently verify these findings:

1. **Inspect Mined Specifications and Matrices**:
   - View `analysis.md` in `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_b_impl_qa\analysis.md`.
   - Cross-check citations in `docs/qa/05_postgresql_verification_matrix.md` (§2.3, §2.10, §4.1, §5.2, §7.1).
   - Cross-check citations in `docs/qa/07_security_and_privacy_test_matrix.md` (Invariants 1, 2, 5, 7, 8, 10).
   - Cross-check citations in `docs/qa/14_g5_backend_acceptance_report_template.md` and `docs/qa/12_independent_acceptance_checklist.md`.

2. **Execute Existing Database Test Suites**:
   - Execute Workflow 01 (Registration & RBAC):
     ```powershell
     cd c:\Users\Ledisha\Desktop\PsychHub\database
     pytest tests/e2e/test_workflow_01_registration_rbac.py -v
     ```
   - Execute Workflow 02 (Professional Verification):
     ```powershell
     cd c:\Users\Ledisha\Desktop\PsychHub\database
     pytest tests/e2e/test_workflow_02_professional_verification.py -v
     ```
   - Execute RLS Isolation Suite:
     ```powershell
     cd c:\Users\Ledisha\Desktop\PsychHub\database
     pytest tests/security/test_rls_isolation.py -v
     ```

3. **Invalidation Conditions**:
   - Any relaxation of the Live PostgreSQL Mandate permitting SQLite as proof of RLS or constraints invalidates Gate G4.
   - Any exposure of credential documents through public URLs or without verified access reasons invalidates Gate G3/G4.
   - Any coupling where license expiration suspends or deletes a user's client account invalidates the domain model invariant.
