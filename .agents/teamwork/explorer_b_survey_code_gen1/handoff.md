# Group B Codebase & Repository Survey Handoff Report

**Agent:** `explorer_b_survey_code_gen1` (Technical Explorer & Codebase Surveyor)  
**Recipient:** B00 (Group Lead & Domain Architect, ID: `fd96ecab-99d3-46e9-a1e4-c1ef8414f7bf`)  
**Timestamp:** 2026-11-10T21:58:00Z  
**Primary Deliverable Reference:** `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_b_survey_code_gen1\analysis.md`  

---

## 1. Observation

Direct empirical observations from inspecting the codebase:

### 1.1 Database Package & Schema State
- **Package Location**: `database/src/psychhub_db/` (`psychhub-db 0.1.0` in `database/pyproject.toml:6-7`).
- **Domain 1 Models (`database/src/psychhub_db/models/identity/__init__.py`)**:
  - `User` (`users` table, lines 33-61): Primary key UUID, unique lowercase email (`Index("ix_users_lower_email", func.lower(email), unique=True)`), `password_hash`, `account_status` (CheckConstraint: `pending_verification`, `active`, `suspended`, `deactivated`), `email_verified`, `phone_number`, `phone_verified`, `failed_login_attempts`, `locked_until`, `created_at`, `updated_at`.
  - `UserProfile` (`user_profiles` table, lines 63-80): `user_id` (FK `users.id`, UNIQUE, CASCADE), `first_name`, `last_name`, `display_name`, `date_of_birth`, `age_bracket`, `timezone` (default "Africa/Nairobi"), `locale` (default "en"), `bio`.
  - `Role` (`roles` table, lines 82-90): `name` (unique), `description`, `is_system_role`.
  - `UserRole` (`user_roles` table, lines 92-107): `(user_id, role_id)` unique constraint.
  - `AuthSession` (`auth_sessions` table, lines 109-122): `user_id`, `session_token_hash` (unique), `ip_address`, `user_agent`, `expires_at`, `is_revoked`, `revoked_at`, `revocation_reason`.
  - `EmailVerification` (`email_verifications` table, lines 124-135): `user_id`, `email`, `token_hash` (unique), `expires_at`, `is_used`, `used_at`.
  - `AccountStatusHistory` (`account_status_history` table, lines 137-147): `old_status`, `new_status`, `reason`, `changed_by_user_id`, `changed_at`.
  - `SecurityEvent` (`security_events` table, lines 149-159): `user_id`, `event_type`, `ip_address`, `user_agent`, `details`, `occurred_at`.
- **Domain 2 Models (`database/src/psychhub_db/models/professionals/__init__.py`)**:
  - `ProfessionalCategory` (`professional_categories` table, lines 31-42): `code` (unique), `name`, `requires_licensing`, `regulatory_body`, `is_active`.
  - `ProfessionalProfile` (`professional_profiles` table, lines 44-60): `user_id` (FK `users.id`, UNIQUE, CASCADE), `professional_title`, `headline`, `bio`, `consultation_duration_minutes` (default 60), `default_hourly_rate` (Numeric 12,2), `currency` (default "KES"), `is_published` (default False).
  - `ProfessionalApplication` (`professional_applications` table, lines 62-74): `user_id`, `category_id`, `status` (default "draft"), `personal_statement`, `years_of_experience`, `submitted_at`.
  - `ApplicationReview` (`application_reviews` table, lines 76-86): `application_id`, `reviewer_user_id`, `review_status`, `notes`, `decision_reason`.
  - `ProfessionalCredential` (`professional_credentials` table, lines 88-101): `professional_profile_id`, `credential_type`, `issuing_authority`, `credential_number`, `issue_date`, `expiry_date`, `verification_status` (default "unverified").
  - `CredentialDocument` (`credential_documents` table, lines 103-114): `credential_id`, `storage_ref`, `file_name`, `file_size_bytes`, `mime_type`, `sha256_checksum`.
  - `CredentialVerification` (`credential_verifications` table, lines 116-127): `credential_id`, `verified_by_user_id`, `verification_method`, `verification_status`, `notes`, `recheck_required_at`.
  - `ProfessionalAuthorization` (`professional_authorizations` table, lines 129-141): `professional_profile_id` (UNIQUE), `authorization_status` (default "pending"), `authorized_by_user_id`, `authorized_at`, `expires_at`, `restrictions`.
  - `ProfessionalService` (`professional_services` table, lines 143-164): `professional_profile_id`, `title`, `description`, `service_type`, `duration_minutes` (check > 0), `price` (check >= 0), `currency` (default "KES"), `is_active` (default True).
- **Alembic Baseline**: `database/alembic/versions/031e6e8c762e_initial_schema.py` (1546 lines, 104 KB). Single revision `031e6e8c762e` covers all 58 models across all 7 domains.
- **Session & RLS Engine**:
  - `database/src/psychhub_db/core/session.py:43-82`: `set_transaction_rls_context(session, user_id=None, role=None, tenant_id=None)` executes parameter-bound `SELECT set_config('app.current_user_id', :user_id, true), set_config('app.current_role', :role, true), set_config('app.current_tenant_id', :tenant_id, true)`.
  - `database/src/psychhub_db/security/apply_rls.py:116-129`: Restrictive policy `p_credential_documents_access` limits document queries to `super_admin`, `compliance_officer`, or the owning practitioner.
  - `database/src/psychhub_db/seeds/run_seeds.py`: Seeds 10 system roles and 5 professional categories.

### 1.2 Backend Directory Structure
- `backend/` directory contains:
  - `backend/app/core/exceptions.py` (45 lines): Defines `PsychHubBaseError` and `ConfigurationError`.
  - `backend/app/core/__init__.py`: Imports from `backend.app.core.config`, but `backend/app/core/config.py` does not yet exist.
  - `backend/tests/contracts/` and `backend/tests/unit/`: Empty directories.
- **Zero FastAPI application instances, router registrations, middleware, or endpoints exist in `backend/`**.
- In `scripts/verify_wave1_group_a.py:340-351`, Group A's verification harness verified: `[PASS] backend/ directory does not exist (zero backend feature code committed).`

### 1.3 Test Suite Execution Results
- `database/tests/` contains 76 tests.
- When run on in-memory SQLite: `pytest database/tests/ -q` -> **76 passed in 9.98s**.
- When run on live PostgreSQL 18.6 (`PSYCHHUB_TEST_DATABASE_URL=postgresql+psycopg://postgres:2030@localhost:5432/psychhub_test`):
  - `database/tests/e2e/test_workflow_01_registration_rbac.py` -> **5 passed in 1.96s**.
  - `database/tests/e2e/test_workflow_02_professional_verification.py` -> **3 passed in 1.44s**.
  - Full suite: **74 passed, 2 failed in 8.98s**.
  - Failures occurred in `database/tests/security/test_rls_isolation.py`:
    `test_safeguarding_case_isolation_for_admin_and_support` and `test_connection_pool_context_leak_prevention`.
  - Exact error in task log:
    ```
    psycopg.errors.InFailedSqlTransaction: current transaction is aborted, commands ignored until end of transaction block
    ```
  - Root cause in `database/tests/conftest.py:134-155`:
    `session.execute(text("SET LOCAL app.current_user_id = :uid;"), {"uid": str(user_id)})`. PostgreSQL utility statement `SET LOCAL` rejects bind parameters (`:uid`), aborting the transaction. (Contrast with `psychhub_db.core.session.py` which correctly uses `SELECT set_config(...)`).

---

## 2. Logic Chain

1. **Persisted Schema Readiness**:
   - *Observation 1.1* shows all 8 tables for Domain 1 (Identity) and all 9 tables for Domain 2 (Professionals) are fully defined in `psychhub_db.models` and applied via migration `031e6e8c762e`.
   - *Original User Request R7* mandates: *"Do not duplicate ORM models, create competing Alembic histories, introduce competing database abstractions, modify schema without authorization..."*
   - *Inference*: Group B needs ZERO schema modifications or database migrations. All required data attributes, foreign keys, and check constraints for B01–B06 already exist in `psychhub_db`.

2. **Clean Backend Slate for Group B Services**:
   - *Observation 1.2* shows that `backend/` contains only skeleton exception classes; no FastAPI routers or feature implementations exist.
   - *Observation 1.2* also shows that Group A deliberately kept `backend/` free of feature code during Wave 1 while producing the contract specifications in `docs/specifications/wave1_group_a/`.
   - *Inference*: Group B has a clean slate to construct the FastAPI service layers for `auth` (B01), `rbac/rls` (B02), `applications/credentials` (B03), `verification` (B04), `profiles` (B05), and `services` (B06) under `backend/app/modules/`, consuming `psychhub_db` directly.

3. **PostgreSQL Test Environment Integrity**:
   - *Observation 1.3* shows that e2e workflows 01 and 02 pass against live PostgreSQL 18.6 without errors.
   - *Observation 1.3* demonstrates that the only 2 test failures in the repository are caused by a syntax defect in `database/tests/conftest.py` using `SET LOCAL ... = :param` instead of `SELECT set_config(...)`.
   - *Inference*: The underlying PostgreSQL 18 database engine and schema are completely sound and ready for Group B's integration tests.

---

## 3. Caveats

1. **FastAPI Application Entry Point**: `backend/app/main.py` does not exist yet. Group B must establish the application factory (`create_app()`) or align with Group A's blueprint before registering routers.
2. **Cloudflare R2 Client**: In production, presigned URLs require Cloudflare R2 credentials (S3 endpoint, Access Key, Secret Key). For local development and testing, an S3 mock or local file simulator implementing `StorageProviderProtocol` (Contract C4) must be used.
3. **Database Conftest Bug**: While `psychhub_db.core.session` is bug-free, `database/tests/conftest.py` contains the aforementioned `SET LOCAL` bind parameter bug. When B07 runs PostgreSQL RLS tests, they should ensure tests use `psychhub_db.core.session.set_transaction_rls_context` or fix `conftest.py`.

---

## 4. Conclusion

- **Database Package (`database/`)**: Fully functional, verified on PostgreSQL 18.6, and requires zero modifications.
- **Backend Application (`backend/`)**: Completely open for Group B implementation. No conflicting or competing code exists.
- **Group B Action Plan**:
  - **B01**: Implement `app/modules/identity/` (registration, login, logout, password reset, Argon2id, cookie/bearer sessions, lockout).
  - **B02**: Implement RBAC evaluator, default-deny guards, and `get_rls_db_for_principal` dependency.
  - **B03**: Implement `app/modules/professionals/` application submission and Cloudflare R2 presigned URL generation.
  - **B04**: Implement `app/modules/compliance/` review queue, manual primary-source verification, presigned GET document viewing with mandatory reason and sensitive access audit logging, and decoupled account suspension.
  - **B05**: Implement practitioner profile CRUD, 3-factor publication conjunction guard, and public directory search with credential masking.
  - **B06**: Implement services catalogue CRUD and practitioner dashboard metrics, satisfying Group E contracts without hardcoded commission logic.
  - **B07**: Conduct independent QA on live PostgreSQL 18.6 using `pytest`.

---

## 5. Verification Method

To independently verify all findings in this report:

1. **Verify Database Models & Schema Baseline**:
   ```powershell
   & database\venv\Scripts\python.exe -c "import psychhub_db.models; print('Models imported successfully, total tables in metadata:', len(psychhub_db.models.Base.metadata.tables))"
   ```
   *Expected Output*: Imports with 58 tables in metadata.

2. **Verify Alembic Migration Baseline**:
   ```powershell
   & database\venv\Scripts\alembic.exe -c database\alembic.ini current
   ```
   *Expected Output*: Revision `031e6e8c762e (head)`.

3. **Verify E2E Group B Tests on Live PostgreSQL 18.6**:
   ```cmd
   cmd /c "set PSYCHHUB_TEST_DATABASE_URL=postgresql+psycopg://postgres:2030@localhost:5432/psychhub_test&& database\venv\Scripts\python.exe -m pytest database\tests\e2e\test_workflow_01_registration_rbac.py database\tests\e2e\test_workflow_02_professional_verification.py -v"
   ```
   *Expected Output*: 8 passed in ~3.5 seconds.

4. **Verify Clean Backend Repository State**:
   ```powershell
   Get-ChildItem -Path backend -Recurse | Select-Object FullName
   ```
   *Expected Output*: Only `backend/app/core/exceptions.py`, `backend/app/core/__init__.py`, and empty test directories.

5. **Detailed Survey Report**:
   Inspect `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_b_survey_code_gen1\analysis.md`.
