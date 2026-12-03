# Dispatch: Worker M1 Implementation (Identity, Authentication, Roles & RBAC/RLS)

- **Role**: Software Engineer / Backend Developer
- **Agent Directory**: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_b_m1_impl\`
- **Original Request**: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md`
- **Master Project**: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator_group_b_impl\PROJECT.md`
- **Specification References**:
  - `docs/specifications/wave1/group_b/01_BE_WS02_Identity_Authentication_Authorization_Specification.md`
  - `docs/specifications/wave1/group_b/04_Identity_and_Role_Architecture_Diagram.md`
  - `docs/specifications/wave1/group_b/05_Authentication_and_Session_Lifecycle_Diagram.md`
  - `docs/specifications/wave1/group_b/10_Authorization_and_Access_Control_Matrix.md`
  - `docs/qa/05_postgresql_verification_matrix.md`
  - `docs/qa/07_security_and_privacy_test_matrix.md`
  - Survey reports in `.agents/teamwork/spec_miner_b_impl_specs/` and `.agents/teamwork/explorer_b_survey_code_gen1/`

## MANDATORY INTEGRITY WARNING
DO NOT CHEAT. All implementations must be genuine. DO NOT hardcode test results, create dummy/facade implementations, or circumvent the intended task. A teamwork_auditor will independently verify your work. Integrity violations WILL be detected and your work WILL be rejected.

## Owned Files
- `database/src/psychhub_db/services/identity_service.py`
- `database/src/psychhub_db/services/rbac_service.py`
- `database/src/psychhub_db/services/__init__.py`
- `database/tests/unit/test_identity_service.py`
- `database/tests/unit/test_rbac_service.py`

## Mission & Requirements (F01–F17)
1. **Identity & Authentication Service (`identity_service.py`)**:
   - `register_user(session, email, password, profile_data)`:
     - Under-13 block: Validate date of birth / age. If age < 13, raise `IneligibleAgeError` ("under_13_blocked", HTTP 422). Strictly zero guardian accounts/dashboards.
     - Email normalization: lower-case email before duplicate check (`ix_users_lower_email`).
     - Password hashing: Argon2id with OWASP parameters ($m=65536, t=3, p=4$, salt 16 bytes).
     - Create `User` and `UserProfile` records.
   - `authenticate_user(session, email, password, ip_address, user_agent)`:
     - Check `locked_until`: If set and in future, raise `AccountLockedError` with remaining freeze time (HTTP 423).
     - Verify Argon2id hash. If invalid, increment `failed_login_attempts`. On 5th failed attempt, set `locked_until = now() + 15 minutes` and log `SecurityEvent`.
     - On successful password verification: reset `failed_login_attempts = 0`, `locked_until = None`.
     - Create `AuthSession` with unique SHA-256 hash of token, sliding expiration (`last_activity + 24h`) and maximum ceiling (`created_at + 7d`). Return raw token and session object.
   - `validate_session(session, token)`:
     - Hash token (SHA-256), look up active `AuthSession` (`is_revoked = False`).
     - Verify expiration: `expires_at > now()`. Update sliding inactivity window (`expires_at = min(now() + 24h, created_at + 7d)`).
   - `rotate_session(session, old_token)`:
     - Revoke old session (`is_revoked = True, revocation_reason = 'session_rotation'`), issue new session token.
   - `logout_session(session, token)`:
     - Revoke session (`is_revoked = True, revoked_at = now(), revocation_reason = 'user_logout'`).
   - `revoke_all_user_sessions(session, user_id, reason='password_reset')`:
     - Global revocation on password reset or account suspension.
   - `create_email_verification(session, user_id, email)` and `verify_email(session, token)`:
     - Single-use verification token lifecycle.
2. **RBAC & Authorization Service (`rbac_service.py`)**:
   - Assign roles to users via `UserRole`. Support multiple roles per user.
   - In-memory `ROLE_PERMISSION_MAP` defining permissions for all 10 roles (`client`, `professional`, `compliance_officer`, `support_agent`, `super_admin`, etc.).
   - `evaluate_permissions(session, user_id)`: Return union of all permissions from user's active roles.
   - `has_permission(session, user_id, required_permission)`: Default-deny evaluation. Return False or raise `PermissionDeniedError` if not present.
   - Professional role zero-privilege invariant: possessing role 'professional' does NOT confer practice permissions until formal authorization is active.
   - RLS transaction context injection helper: `apply_rls_context(session, user_id, role)` using `set_transaction_rls_context`.
3. **Automated Verification**:
   - Write comprehensive unit tests in `database/tests/unit/test_identity_service.py` and `database/tests/unit/test_rbac_service.py`.
   - Run tests using `pytest`:
     - `pytest database/tests/unit/test_identity_service.py`
     - `pytest database/tests/unit/test_rbac_service.py`
     - `pytest database/tests/e2e/test_workflow_01_registration_rbac.py`
   - Document all test execution outputs and results in `handoff.md`.


## 2026-11-10T22:34:23Z
You are worker_b_m1_impl, a Senior Backend Engineer implementing Milestone 1 (Identity, Authentication, Roles & RBAC/RLS) for PsychHub Phase 6 Batch 1 Group B.
Working directory: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_b_m1_impl\
Original Request: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md
Master Project Plan: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator_group_b_impl\PROJECT.md
Dispatch Instructions: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_b_m1_impl\DISPATCH.md
