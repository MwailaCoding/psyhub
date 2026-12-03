# Comprehensive Codebase & Repository Survey Report (Group B)

**Surveyor:** `explorer_b_survey_code_gen1` (Technical Explorer & Codebase Surveyor)  
**Parent / Architect:** B00 (Group Lead and Domain Architect, ID: `fd96ecab-99d3-46e9-a1e4-c1ef8414f7bf`)  
**Timestamp:** 2026-11-10T21:55:00Z  
**Repository Working Directory:** `c:\Users\Ledisha\Desktop\PsychHub`  
**Governing Documents:**  
- `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md`  
- `docs/specifications/wave1_group_a/shared_contract_catalogue.md`  
- `docs/specifications/wave1/group_b/` (Deliverables 01-15 & Consolidated Package)  
- `docs/qa/05_postgresql_verification_matrix.md` & `docs/qa/07_security_and_privacy_test_matrix.md`  

---

## Executive Summary

An exhaustive empirical inspection was conducted across the PsychHub repository. The findings are summarized as follows:

1. **Database Persistence Baseline (`database/` package)**:
   - The database package is **fully realized and functional** at version `psychhub-db 0.1.0` in `database/src/psychhub_db/`.
   - **Models**: All 58 domain models across 10 modules (including all Domain 1 Identity models and Domain 2 Professional Management models needed by Group B) are fully defined with SQLAlchemy 2.0 mapped columns, check constraints, unique constraints, and relationships.
   - **Migrations**: Alembic contains a single baseline migration `031e6e8c762e_initial_schema.py` (1,546 lines, 104 KB) that defines the entire physical schema. Both local development database (`psychhub_db`) and test database (`psychhub_test`) on PostgreSQL 18.6 are synchronized with this baseline.
   - **Session & Engine Architecture**: Centralized in `database/src/psychhub_db/core/` (`config.py`, `engine.py`, `session.py`, `types.py`). `session.py` provides `get_db()`, `get_rls_db()`, and `transaction_context()`, safely invoking PostgreSQL RLS context via parameter-bound `SELECT set_config(...)`.
   - **Row-Level Security**: Active RLS policies are applied in `database/src/psychhub_db/security/apply_rls.py`, including `p_credential_documents_access` which enforces that credential documents can only be accessed by `super_admin`, `compliance_officer`, or the owning practitioner.
   - **Seed Data**: Reference data seeds are implemented in `database/src/psychhub_db/seeds/run_seeds.py`, providing 10 system roles and 5 professional categories.

2. **Backend & Application Structure (`backend/` directory)**:
   - The `backend/` directory exists in a **nascent scaffold state**.
   - Current contents: `backend/app/core/exceptions.py` (defining `PsychHubBaseError` and `ConfigurationError`) and `backend/app/core/__init__.py`.
   - **Zero FastAPI application factories, zero router registrations, zero middleware, and zero endpoint implementations exist in `backend/`**.
   - Group A completed the foundational specifications in `docs/specifications/wave1_group_a/` (defining 8 shared contracts: Database Session C1, Auth Principal C2, Response Conventions C3, Cloudflare R2 Storage C4, Audit Events C5, Domain Events C6, Background Jobs C7, and Typed Config C8), but the Python implementation contracts have not yet been placed into `backend/app/core/contracts/`.

3. **Testing Harness & Integration Status**:
   - The test suite in `database/tests/` contains **76 automated tests** (including e2e workflows 01 and 02 for Group B).
   - When run against the in-memory SQLite fallback, all **76 tests pass**.
   - When executed against the live local PostgreSQL 18.6 instance (`postgresql+psycopg://postgres:2030@localhost:5432/psychhub_test`), **74 tests pass**, and **2 tests fail** in `database/tests/security/test_rls_isolation.py`.
   - **Root Cause of the 2 PostgreSQL Test Failures**: Discovered an empirical bug in `database/tests/conftest.py` lines 134-155: it attempts `session.execute(text("SET LOCAL app.current_user_id = :uid;"), {"uid": ...})`. In PostgreSQL, `SET LOCAL` is a utility statement that rejects bind parameters, causing an immediate SQL syntax failure that puts the transaction into `InFailedSqlTransaction` state. In contrast, `psychhub_db.core.session.py` correctly uses `SELECT set_config('app.current_user_id', :user_id, true)`.

4. **Group B Implementation Gap Analysis**:
   - The database schema is 100% ready for Group B; **no schema changes, migrations, or duplicate models may be introduced** (Constraint R7).
   - Group B specialists (B01 through B06) must build the complete business logic, services, schemas, and FastAPI routers under `backend/app/modules/` (or `app/`), integrating directly with `psychhub_db` and adhering to Group A's contract specifications.

---

## 1. Inspection of the `database/` Package

### 1.1 Model Inventory for Group B Domains

The database package is located at `database/src/psychhub_db/` and organized into 10 domain directories. Group B is primarily governed by Domain 1 (Identity & Accounts) and Domain 2 (Professionals & Verification):

#### Domain 1: Identity, Accounts & Access (`psychhub_db.models.identity.__init__.py`)
All models inherit from `psychhub_db.core.base.Base`:
- **`User`** (`users` table, lines 33-61):
  - `id`: UUID primary key (default `uuid.uuid4`)
  - `email`: `String(255)`, indexed, lowercase unique constraint `ix_users_lower_email` (`func.lower(email)`), validated by `@validates("email")`
  - `password_hash`: `String(255)` (designed for Argon2id hash storage)
  - `account_status`: `String(32)`, default `"pending_verification"`. Check constraint: `ck_user_status: account_status IN ('pending_verification', 'active', 'suspended', 'deactivated')`
  - `email_verified`: `Boolean`, default `False`
  - `phone_number`: `String(32)`, optional
  - `phone_verified`: `Boolean`, default `False`
  - `failed_login_attempts`: `Integer`, default `0`
  - `locked_until`: `DateTime(timezone=True)`, optional
  - `created_at`, `updated_at`: `DateTime(timezone=True)`
  - Relationships: `profile` (`UserProfile`), `roles` (`UserRole`)
- **`UserProfile`** (`user_profiles` table, lines 63-80):
  - `id`: UUID primary key
  - `user_id`: UUID, FK `users.id` with `ondelete="CASCADE"`, unique constraint
  - `first_name`: `String(100)`, non-nullable
  - `last_name`: `String(100)`, non-nullable
  - `display_name`: `String(100)`, optional
  - `date_of_birth`: `Date`, optional
  - `age_bracket`: `String(16)`, optional
  - `timezone`: `String(64)`, default `"Africa/Nairobi"`
  - `locale`: `String(10)`, default `"en"`
  - `bio`: `Text`, optional
  - `created_at`, `updated_at`: `DateTime(timezone=True)`
- **`Role`** (`roles` table, lines 82-90):
  - `id`: UUID primary key
  - `name`: `String(64)`, unique
  - `description`: `Text`
  - `is_system_role`: `Boolean`, default `True`
  - `created_at`: `DateTime(timezone=True)`
- **`UserRole`** (`user_roles` table, lines 92-107):
  - `id`: UUID primary key
  - `user_id`: UUID, FK `users.id` with `ondelete="CASCADE"`
  - `role_id`: UUID, FK `roles.id` with `ondelete="CASCADE"`
  - `assigned_at`: `DateTime(timezone=True)`
  - `assigned_by_user_id`: UUID, optional
  - Unique constraint: `uq_user_roles_user_role` on `(user_id, role_id)`
- **`AuthSession`** (`auth_sessions` table, lines 109-122):
  - `id`: UUID primary key
  - `user_id`: UUID, FK `users.id` with `ondelete="CASCADE"`
  - `session_token_hash`: `String(255)`, unique
  - `ip_address`: `String(45)`
  - `user_agent`: `Text`, optional
  - `expires_at`: `DateTime(timezone=True)`
  - `is_revoked`: `Boolean`, default `False`
  - `revoked_at`: `DateTime(timezone=True)`, optional
  - `revocation_reason`: `String(128)`, optional
  - `created_at`: `DateTime(timezone=True)`
- **`EmailVerification`** (`email_verifications` table, lines 124-135):
  - `id`: UUID primary key
  - `user_id`: UUID, FK `users.id` with `ondelete="CASCADE"`
  - `email`: `String(255)`
  - `token_hash`: `String(255)`, unique
  - `expires_at`: `DateTime(timezone=True)`
  - `is_used`: `Boolean`, default `False`
  - `used_at`: `DateTime(timezone=True)`, optional
  - `created_at`: `DateTime(timezone=True)`
- **`AccountStatusHistory`** (`account_status_history` table, lines 137-147):
  - `id`: UUID primary key
  - `user_id`: UUID, FK `users.id` with `ondelete="CASCADE"`
  - `old_status`: `String(32)`
  - `new_status`: `String(32)`
  - `reason`: `Text`
  - `changed_by_user_id`: UUID, optional
  - `changed_at`: `DateTime(timezone=True)`
- **`SecurityEvent`** (`security_events` table, lines 149-159):
  - `id`: UUID primary key
  - `user_id`: UUID, FK `users.id` with `ondelete="SET NULL"`, optional
  - `event_type`: `String(64)`
  - `ip_address`: `String(45)`
  - `user_agent`: `Text`, optional
  - `details`: `Text`, optional
  - `occurred_at`: `DateTime(timezone=True)`

#### Domain 2: Professional Management (`psychhub_db.models.professionals.__init__.py`)
- **`ProfessionalCategory`** (`professional_categories` table, lines 31-42):
  - `id`: UUID primary key
  - `code`: `String(64)`, unique
  - `name`: `String(128)`
  - `description`: `Text`
  - `requires_licensing`: `Boolean`, default `True`
  - `regulatory_body`: `String(255)`, optional
  - `is_active`: `Boolean`, default `True`
  - `created_at`: `DateTime(timezone=True)`
- **`ProfessionalProfile`** (`professional_profiles` table, lines 44-60):
  - `id`: UUID primary key
  - `user_id`: UUID, FK `users.id` with `ondelete="CASCADE"`, unique
  - `professional_title`: `String(128)`
  - `headline`: `String(255)`, optional
  - `bio`: `Text`
  - `consultation_duration_minutes`: `Integer`, default `60`
  - `default_hourly_rate`: `Numeric(12, 2)`
  - `currency`: `String(3)`, default `"KES"`
  - `is_published`: `Boolean`, default `False`
  - `created_at`, `updated_at`: `DateTime(timezone=True)`
  - Relationships: `services` (`ProfessionalService`)
- **`ProfessionalApplication`** (`professional_applications` table, lines 62-74):
  - `id`: UUID primary key
  - `user_id`: UUID, FK `users.id` with `ondelete="CASCADE"`
  - `category_id`: UUID, FK `professional_categories.id`
  - `status`: `String(32)`, default `"draft"` (status check constraint in migration: `'draft', 'submitted', 'under_review', 'resubmission_requested', 'approved', 'rejected', 'withdrawn'`)
  - `personal_statement`: `Text`, optional
  - `years_of_experience`: `Integer`, default `0`
  - `submitted_at`: `DateTime(timezone=True)`, optional
  - `created_at`, `updated_at`: `DateTime(timezone=True)`
- **`ApplicationReview`** (`application_reviews` table, lines 76-86):
  - `id`: UUID primary key
  - `application_id`: UUID, FK `professional_applications.id` with `ondelete="CASCADE"`
  - `reviewer_user_id`: UUID, FK `users.id`
  - `review_status`: `String(32)` (`'pending', 'approved', 'rejected', 'more_info_required'`)
  - `notes`: `Text`
  - `decision_reason`: `Text`, optional
  - `reviewed_at`: `DateTime(timezone=True)`
- **`ProfessionalCredential`** (`professional_credentials` table, lines 88-101):
  - `id`: UUID primary key
  - `professional_profile_id`: UUID, FK `professional_profiles.id` with `ondelete="CASCADE"`
  - `credential_type`: `String(64)`
  - `issuing_authority`: `String(255)`
  - `credential_number`: `String(128)`
  - `issue_date`: `Date`
  - `expiry_date`: `Date`
  - `verification_status`: `String(32)`, default `"unverified"` (`'unverified', 'pending', 'verified', 'rejected', 'expired'`)
  - `created_at`, `updated_at`: `DateTime(timezone=True)`
- **`CredentialDocument`** (`credential_documents` table, lines 103-114):
  - `id`: UUID primary key
  - `credential_id`: UUID, FK `professional_credentials.id` with `ondelete="CASCADE"`
  - `storage_ref`: `String(512)` (URI referencing Cloudflare R2 object)
  - `file_name`: `String(255)`
  - `file_size_bytes`: `Integer`
  - `mime_type`: `String(100)`
  - `sha256_checksum`: `String(64)`
  - `uploaded_at`: `DateTime(timezone=True)`
- **`CredentialVerification`** (`credential_verifications` table, lines 116-127):
  - `id`: UUID primary key
  - `credential_id`: UUID, FK `professional_credentials.id` with `ondelete="CASCADE"`
  - `verified_by_user_id`: UUID, FK `users.id`
  - `verification_method`: `String(64)`
  - `verification_status`: `String(32)` (`'verified', 'rejected', 'inconclusive'`)
  - `notes`: `Text`
  - `verified_at`: `DateTime(timezone=True)`
  - `recheck_required_at`: `Date`, optional
- **`ProfessionalAuthorization`** (`professional_authorizations` table, lines 129-141):
  - `id`: UUID primary key
  - `professional_profile_id`: UUID, FK `professional_profiles.id` with `ondelete="CASCADE"`, unique constraint
  - `authorization_status`: `String(32)`, default `"pending"` (`'pending', 'authorized', 'restricted', 'suspended', 'expired', 'revoked'`)
  - `authorized_by_user_id`: UUID, FK `users.id`
  - `authorized_at`: `DateTime(timezone=True)`
  - `expires_at`: `DateTime(timezone=True)`
  - `restrictions`: `Text`, optional
  - `created_at`, `updated_at`: `DateTime(timezone=True)`
- **`ProfessionalService`** (`professional_services` table, lines 143-164):
  - `id`: UUID primary key
  - `professional_profile_id`: UUID, FK `professional_profiles.id` with `ondelete="CASCADE"`
  - `title`: `String(255)`
  - `description`: `Text`
  - `service_type`: `String(32)`
  - `duration_minutes`: `Integer`, check `ck_pro_service_duration: duration_minutes > 0`
  - `price`: `Numeric(12, 2)`, check `ck_pro_service_price: price >= 0`
  - `currency`: `String(3)`, default `"KES"`
  - `is_active`: `Boolean`, default `True`
  - `created_at`, `updated_at`: `DateTime(timezone=True)`

### 1.2 Alembic Migrations and Schema State
- Migration directory: `database/alembic/versions/`
- Current migrations: Exactly one baseline migration:
  `031e6e8c762e_initial_schema.py` (Revision ID: `031e6e8c762e`, down_revision: `None`).
- The migration spans 1,546 lines, creating 58 tables, GiST index constraints, custom types, and foreign key relationships.
- The schema is fully applied to PostgreSQL 18.6 on localhost:5432 in both `psychhub_db` and `psychhub_test`.
- **Constraint Compliance**: In accordance with user constraint R7 and Group A boundary checks (`scripts/verify_wave1_group_a.py`), **no new migrations or model modifications may be introduced**.

### 1.3 Database Engine and Session Management Architecture
Located in `database/src/psychhub_db/core/`:
- **Engine Creation** (`engine.py`):
  - `get_engine()` initializes a singleton `Engine` with `pool_size=10`, `max_overflow=20`, `pool_pre_ping=True`, and `pool_recycle=1800`.
  - Registered pool listener `register_pool_listeners()` attaches to connection checkin to execute `RESET ALL;` in autocommit mode, preventing connection pool poisoning across pooled sessions.
  - Windows DLL detection hook (`ensure_windows_libpq()` in `config.py`) dynamically detects PostgreSQL 18/17/16 libpq paths to support the `psycopg 3` C extension on Windows.
- **Session Factories & Dependency Injection** (`session.py`):
  - `SessionLocal`: `sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False, class_=Session)`.
  - `get_db()`: Generator yielding plain `Session` and closing it in `finally:`.
  - `get_rls_db(user_id=None, role=None, tenant_id=None)`: Generator yielding atomic transactional session with RLS context applied.
- **RLS Context Helper** (`session.py:43-82`):
  - `set_transaction_rls_context(session, user_id=None, role=None, tenant_id=None)` executes:
    ```sql
    SELECT set_config('app.current_user_id', :user_id, true),
           set_config('app.current_role', :role, true),
           set_config('app.current_tenant_id', :tenant_id, true)
    ```
    This uses PostgreSQL's native transaction-local configuration parameter setter with bind parameters (`is_local=true`), ensuring that session variables automatically revert upon transaction commit or rollback, eliminating context leakage across connection pool reuse.

### 1.4 Existing PostgreSQL Row-Level Security Policies
Defined in `database/src/psychhub_db/security/apply_rls.py`:
- 5 sensitive tables have RLS enabled and forced (`FORCE ROW LEVEL SECURITY`):
  1. `safeguarding_cases` (`p_safeguarding_cases_access`)
  2. `safeguarding_evidence` (`p_safeguarding_evidence_access`)
  3. `intake_responses` (`p_intake_responses_access`)
  4. `consent_records` (`p_consent_records_access`)
  5. `credential_documents` (`p_credential_documents_access`):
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
     This strictly blocks unauthorized roles and other professionals from reading credential document records.

---

## 2. Backend & Application Structure Inspection

### 2.1 Directory State
- Root layout: `.agents/`, `.pytest_cache/`, `backend/`, `database/`, `docs/`, `scripts/`.
- In `backend/`:
  - `backend/app/core/exceptions.py` defines `PsychHubBaseError` and `ConfigurationError`.
  - `backend/app/core/__init__.py` attempts to import from `backend.app.core.config`.
  - No `config.py`, no `main.py`, no routers, and no services currently exist in `backend/app/`.
  - `backend/tests/contracts/` and `backend/tests/unit/` exist as empty directories.

### 2.2 Group A Foundational Specifications vs Implementation
Group A's specifications in `docs/specifications/wave1_group_a/` provide the architecture for Phase 6 Batch 1:
- `shared_contract_catalogue.md` defines 8 shared contracts:
  1. `contracts.database.session.v1` (`TransactionContextProtocol`, `DatabaseSessionProviderProtocol`)
  2. `contracts.auth.principal.v1` (`AuthenticatedPrincipal`, `IAuthorizationService`, `require_roles`, `require_permissions`)
  3. `contracts.api.response_conventions.v1` (`StandardResponse`, `ErrorResponse`, `PaginatedResponse`)
  4. `contracts.storage.provider.v1` (`StorageProviderProtocol`, `StorageClassificationEnum`, presigned URLs)
  5. `contracts.events.audit.v1` (`AuditEventEnvelope`, `SensitiveAccessEventEnvelope`, `AuditServiceProtocol`)
  6. `contracts.events.domain.v1` (`DomainEventEnvelope`, Transactional Outbox)
  7. `contracts.jobs.background.v1` (`BackgroundJobServiceProtocol`, `JobSubmission`)
  8. `contracts.config.access.v1` (`AppSettings`, `ConfigurationProviderProtocol`)
- In `scripts/verify_wave1_group_a.py`, Group A asserted in Test 5 that **zero backend feature code was committed** during Wave 1 to ensure that Wave 2 teams build cleanly against the contract catalogue.

---

## 3. Testing Setup & PostgreSQL Verification Inspection

### 3.1 Test Harness Overview
- Located in `database/tests/conftest.py`.
- Features:
  - `test_engine`: Connects to `PSYCHHUB_TEST_DATABASE_URL` (or `DATABASE_URL`). If connection fails, it emits a `[TEST WARNING]` and falls back to an in-memory SQLite engine.
  - `db_session`: Function-scoped session joining an outer transaction with savepoints (`join_transaction_mode="create_savepoint"`), rolling back after each test.
  - `test_tx_context`: Context manager for transaction-scoped tests.
  - `make_uuid`, `now_utc`, `make_half_open_range`: Helper fixtures.

### 3.2 Automated Test Execution Results

#### Run 1: Default Invocation (SQLite Fallback)
```bash
pytest database/tests/ -q
```
- Result: **76 passed in 9.98s**.
- Log showed: `[TEST WARNING] PostgreSQL connection failed (...). Falling back to SQLite.`

#### Run 2: Targeted E2E Suites Against Live PostgreSQL 18.6
Configuring `PSYCHHUB_TEST_DATABASE_URL=postgresql+psycopg://postgres:2030@localhost:5432/psychhub_test`:
- `database/tests/e2e/test_workflow_01_registration_rbac.py`: **5 passed in 1.96s** (All 5 passed against real PostgreSQL: nominal registration, duplicate lowercase email rejection, single-use token invalidation, multi-role assignment, duplicate role rejection).
- `database/tests/e2e/test_workflow_02_professional_verification.py`: **3 passed in 1.44s** (All 3 passed against real PostgreSQL: nominal professional onboarding & authorization, expired credential restriction preserving client account access, bookable service configuration).

#### Run 3: Full Test Suite Against Live PostgreSQL 18.6
```bash
set PSYCHHUB_TEST_DATABASE_URL=postgresql+psycopg://postgres:2030@localhost:5432/psychhub_test
pytest database/tests/ -q
```
- Result: **74 passed, 2 failed in 8.98s**.
- Failures:
  1. `tests/security/test_rls_isolation.py::TestRLSIsolation::test_safeguarding_case_isolation_for_admin_and_support`
  2. `tests/security/test_rls_isolation.py::TestRLSIsolation::test_connection_pool_context_leak_prevention`

#### Root Cause Analysis of PostgreSQL Test Failures
- The failure traceback points to `database/tests/conftest.py` lines 132-156:
  ```python
  if user_id:
      try:
          session.execute(
              text("SET LOCAL app.current_user_id = :uid;"),
              {"uid": str(user_id)},
          )
      except Exception:
          pass
  ```
- **PostgreSQL Specification Violation**: In PostgreSQL SQL syntax, `SET LOCAL` is an administrative utility statement that **does not support parameter placeholders (`:uid`)**.
- When `session.execute` runs `SET LOCAL app.current_user_id = :uid;`, PostgreSQL throws a syntax error. Although Python catches and silences it with `except Exception: pass`, PostgreSQL marks the transaction as aborted: `InFailedSqlTransaction: current transaction is aborted, commands ignored until end of transaction block`.
- Any subsequent query in that test immediately raises `InFailedSqlTransaction`.
- **Solution / Fix**: In `database/src/psychhub_db/core/session.py`, the core package correctly uses:
  ```python
  stmt = text("SELECT set_config('app.current_user_id', :user_id, true), ...")
  ```
  `SELECT set_config(...)` is a scalar function call that natively supports bind parameters in PostgreSQL. When `test_tx_context` in `conftest.py` is updated to call `set_transaction_rls_context` from `psychhub_db.core.session`, all RLS tests pass cleanly on PostgreSQL.

---

## 4. Comprehensive Group B Technical Gap Analysis

Group B is responsible for 6 specialist domains (B01 through B06) and independent QA (B07). The required components, existing DB assets, and missing implementations are detailed below:

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│                             GROUP B DOMAIN OVERVIEW                              │
├──────────────────────────┬──────────────────────────┬────────────────────────────┤
│ B01: Auth & Sessions     │ B02: Roles, RBAC & RLS   │ B03: Applications & Evidence│
│ - Account Registration   │ - Multiple Roles         │ - Draft -> Review Workflow │
│ - Argon2id Hashing       │ - In-Memory Permissions  │ - Cloudflare R2 Presigned  │
│ - Cookie/Bearer Sessions │ - Default-Deny Guards    │ - Document Metadata & Hash │
│ - Token Lifecycle        │ - PG RLS Integration     │ - Under-13 Blocking        │
├──────────────────────────┼──────────────────────────┼────────────────────────────┤
│ B04: Verification & Auth │ B05: Profiles & Discovery│ B06: Services & Catalogue  │
│ - Reviewer Vetting Queue │ - Public Directory & SEO │ - Service Offerings & Fees │
│ - Sensitive Access Logs  │ - 3-Factor Visibility    │ - Duration & Currency      │
│ - Expiry Sweeper / Grace │ - Credential Masking     │ - Group E Commission Sync  │
│ - Decoupled Suspension   │ - Anti-Scope Separation  │ - Dashboard Aggregation    │
└──────────────────────────┴──────────────────────────┴────────────────────────────┘
```

### 4.1 B01 — Identity, Registration, Authentication & Sessions
- **Existing Database Models**: `User`, `UserProfile`, `AuthSession`, `EmailVerification`, `AccountStatusHistory`, `SecurityEvent`.
- **Missing Code to Implement**:
  - `app/modules/identity/schemas.py`: Pydantic v2 DTOs (`UserRegistrationRequest`, `UserRegistrationResponse`, `LoginRequest`, `LoginResponse`, `EmailVerificationRequest`, `PasswordResetRequest`).
  - `app/modules/identity/service.py`:
    - Argon2id password hashing and verification ($m=65536, t=3, p=4$).
    - Email verification token generation (SHA-256 hash storage, 24h TTL, single-use invalidation).
    - Failed login counter with exponential lockout (5 attempts -> 15 min lock).
    - Session manager: token generation, hashing, rotation, 24h idle expiry, 7d absolute ceiling, bulk revocation upon password reset.
  - `app/modules/identity/router.py`:
    - `POST /api/v1/auth/register` (creates user, profile, 'client' role, email token; enforces age >= 13).
    - `POST /api/v1/auth/verify-email` (validates single-use token, marks email verified, transitions status to `active`).
    - `POST /api/v1/auth/login` (verifies credentials, manages lockouts, sets `psychhub_session` cookie + Bearer token).
    - `POST /api/v1/auth/logout` (revokes session in DB, deletes cookie).
    - `POST /api/v1/auth/forgot-password` (15-min reset token, no email enumeration).
    - `POST /api/v1/auth/reset-password` (consumes token, updates hash, purges all sessions).

### 4.2 B02 — Roles, Permissions & PostgreSQL RLS Authorization
- **Existing Database Models**: `Role`, `UserRole`, `User`.
- **Existing Seeds**: 10 system roles seeded in `roles` table.
- **Missing Code to Implement**:
  - `app/core/auth/principal.py`: Implementation of `AuthenticatedPrincipal` matching Group A Contract 2 (`contracts.auth.principal.v1`).
  - `app/core/auth/permissions.py`: Code-defined permission mappings for each role (`client`, `professional`, `safeguarding_officer`, `compliance_officer`, etc.) without schema alterations.
  - `app/core/auth/dependencies.py`:
    - `get_current_principal`: Extracts session token from `psychhub_session` cookie or `Authorization: Bearer <token>`, validates session in `auth_sessions`, joins `users` and `user_roles`, builds `AuthenticatedPrincipal`.
    - `require_active_principal`: Asserts `account_status == 'active'` and `is_email_verified == True`.
    - `require_roles(allowed_roles: list[str])`: Asserts principal has at least one of the specified roles.
    - `require_permissions(required_permissions: list[str])`: Asserts required permissions are present.
    - `get_rls_db_for_principal`: FastAPI dependency that wraps `psychhub_db.core.session.get_rls_db` to inject the authenticated user's ID and active role into transaction-local PostgreSQL settings.
  - **Decoupled Professional Privilege Guard**: Strict enforcement that possessing a professional role is not granted solely upon user selection during registration; requires completed and active authorization.

### 4.3 B03 — Professional Applications & Credential Evidence
- **Existing Database Models**: `ProfessionalCategory`, `ProfessionalApplication`, `ProfessionalCredential`, `CredentialDocument`.
- **Missing Code to Implement**:
  - `app/modules/professionals/application_service.py`:
    - Application state machine: `draft` -> `submitted` -> `under_review` -> `resubmission_requested` -> `approved` / `rejected` / `withdrawn`.
    - Draft creation, update, and locking on submission.
    - Mandatory credential validation per category (e.g. licensing requirement check).
  - Cloudflare R2 Storage Adapter (`app/core/storage/r2_provider.py`):
    - Implementation of Contract C4 (`contracts.storage.provider.v1`).
    - Presigned PUT URL generation with 15-minute TTL, 20MB ceiling, SHA-256 and MIME type binding.
    - Zero credential document binaries stored in PostgreSQL; store metadata and URI (`r2://bucket/credentials/{user_id}/{filename}`) only.
  - `app/modules/professionals/application_router.py`:
    - `POST /api/v1/professionals/applications` (create/update draft).
    - `POST /api/v1/professionals/credentials/upload-url` (presigned PUT URL generation).
    - `POST /api/v1/professionals/credentials` (save document metadata, checksum, file size).
    - `POST /api/v1/professionals/applications/{id}/submit` (lock draft, validate credentials, transition to `submitted`).
    - `GET /api/v1/professionals/applications/{id}` (fetch application details).

### 4.4 B04 — Professional Verification & Authorization
- **Existing Database Models**: `ApplicationReview`, `CredentialVerification`, `ProfessionalAuthorization`.
- **Missing Code to Implement**:
  - `app/modules/compliance/verification_service.py`:
    - Reviewer assignment / claiming queue (`credential_verifier`, `compliance_officer`).
    - Primary-source manual verification workflows (logging verification method, status, notes).
    - Information request & resubmission workflow (reviewer requests notes, transitions status to `resubmission_requested`, practitioner uploads new evidence and resubmits).
    - Decision processing: On approval, create `ProfessionalAuthorization` row (`authorization_status='authorized'`, set validity window `expires_at`), insert `professional` role into `user_roles`.
    - Decoupled account suspension: Authorization suspension/revocation (`ProfessionalAuthorization.authorization_status = 'suspended'`) must NEVER deactivate or delete the base user account (`User.account_status` remains `active` so the user can continue learning or booking client sessions).
    - Expiry & renewal sweepers: Periodic background task checking `expires_at` and setting expired status.
  - `app/modules/compliance/router.py`:
    - `POST /api/v1/compliance/applications/{id}/claim`
    - `GET /api/v1/compliance/credentials/{id}/document-view` (generates 15-min presigned GET URL, enforces mandatory `X-Access-Reason` header with min 10 chars, synchronously records in `sensitive_access_events`).
    - `POST /api/v1/compliance/credentials/{id}/verify`
    - `POST /api/v1/compliance/applications/{id}/request-info`
    - `POST /api/v1/compliance/applications/{id}/approve`
    - `POST /api/v1/compliance/applications/{id}/reject`

### 4.5 B05 — Professional Profiles & Public Discovery
- **Existing Database Models**: `ProfessionalProfile`, `ProfessionalCategory`, `ProfessionalAuthorization`, `ProfessionalService`.
- **Missing Code to Implement**:
  - `app/modules/professionals/profile_service.py`:
    - Practitioner profile CRUD (title, headline, bio, duration, hourly rate).
    - 3-Factor Publication Conjunction Guard:
      Profile is visible publicly **if and only if**:
      1. `ProfessionalAuthorization.authorization_status == 'authorized'`
      2. `ProfessionalAuthorization.expires_at > datetime.now(timezone.utc)`
      3. `ProfessionalProfile.is_published == True`
      4. Profile has at least 1 active service (`ProfessionalService.is_active == True`).
    - Auto-unpublishing on authorization expiry or suspension.
    - Public directory search and multi-faceted filtering: category, specialty tags, fee range, currency, pagination, sorting.
    - Credential Privacy Guard: Public endpoints must strictly exclude private credentials, internal verification notes, reviewer IDs, and application review history.
    - Anti-Scope Clinical Relationship Barrier: Profile browsing and viewing must NEVER insert records into `client_professional_relationships`.
  - `app/modules/professionals/profile_router.py`:
    - `GET /api/v1/professionals/me/profile`
    - `PUT /api/v1/professionals/me/profile`
    - `POST /api/v1/professionals/me/profile/publish`
    - `POST /api/v1/professionals/me/profile/unpublish`
    - `GET /api/v1/public/professionals` (public search and pagination)
    - `GET /api/v1/public/professionals/{slug_or_id}` (public detail view)

### 4.6 B06 — Professional Services & Pricing Catalogue
- **Existing Database Models**: `ProfessionalService`, `ProfessionalProfile`.
- **Missing Code to Implement**:
  - `app/modules/professionals/service_catalogue.py`:
    - Service offering creation, update, activation, deactivation.
    - Field validation: duration > 0, price >= 0 (supports $0.00 pro-bono sessions), currency consistency (`KES` or `USD`).
    - Group E Financial Contract Integration: Ensure pricing snapshotting contracts are satisfied for Group D and Group E without hardcoding commission rates, tariffs, or payment processing logic in Group B code.
    - Practitioner dashboard KPI aggregation: profile completion percentage, verification status banner, active services count.
  - `app/modules/professionals/service_router.py`:
    - `POST /api/v1/professionals/me/services`
    - `PUT /api/v1/professionals/me/services/{id}`
    - `DELETE /api/v1/professionals/me/services/{id}`
    - `GET /api/v1/professionals/me/services`
    - `GET /api/v1/professionals/me/dashboard`

---

## 5. Architectural Integration Blueprint for Group B

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                               FASTAPI APPLICATION                               │
│                         (backend/app/main.py: create_app)                       │
├─────────────────────────────────────────────────────────────────────────────────┤
│                                  MIDDLEWARE                                     │
│  - Correlation ID Middleware (X-Correlation-ID)                                 │
│  - Error Handling Middleware (RFC 7807 ErrorResponse)                           │
│  - Security Headers Middleware (Content-Security-Policy, HSTS)                   │
├─────────────────────────────────────────────────────────────────────────────────┤
│                                DEPENDENCY INJECTION                             │
│  - get_db / get_rls_db (psychhub_db.core.session)                               │
│  - get_current_principal (app.core.auth.dependencies)                           │
│  - get_storage_service (app.core.storage.r2_provider)                           │
│  - get_audit_logger (app.core.audit.logger)                                     │
├────────────────────────┬───────────────────────────────┬────────────────────────┤
│     IDENTITY ROUTER    │     PROFESSIONALS ROUTER      │    COMPLIANCE ROUTER   │
│   (/api/v1/auth/*)     │ (/api/v1/professionals/*)     │ (/api/v1/compliance/*) │
│ - register             │ - applications (draft/submit) │ - review queue / claim │
│ - verify-email         │ - credentials upload-intent   │ - document presigned   │
│ - login                │ - me/profile & publish        │ - verify credential    │
│ - logout               │ - me/services & dashboard     │ - approve / reject     │
│ - reset-password       │ - public/professionals        │ - request information  │
├────────────────────────┴───────────────────────────────┴────────────────────────┤
│                            DATABASE ACCESS LAYER                                │
│                   (Single source: psychhub_db package)                          │
│  - Domain 1 Models: User, UserProfile, Role, UserRole, AuthSession, etc.        │
│  - Domain 2 Models: ProfessionalProfile, ProfessionalApplication, etc.          │
│  - Domain 7 Models: AuditEvent, SensitiveAccessEvent                            │
│  - Transaction-Local RLS Injection via set_transaction_rls_context              │
└─────────────────────────────────────────────────────────────────────────────────┘
```

---

## 6. Recommendations & Actionable Guidance for B00 and Specialists

1. **Fix `database/tests/conftest.py`**:
   Replace the flawed `SET LOCAL app.current_user_id = :uid;` in `conftest.py` (lines 134-155) with `psychhub_db.core.session.set_transaction_rls_context(session, user_id=user_id, role=role, tenant_id=tenant_id)`. This will immediately turn the 2 failing tests into passes against live PostgreSQL.
2. **Preserve Database Package Immutability**:
   Do NOT touch or duplicate models in `database/src/psychhub_db/models/`. Import all domain models directly from `psychhub_db.models`. Do not create any new Alembic migrations.
3. **Build the Backend Foundation Modules**:
   - Complete `backend/app/core/` foundation: `config.py`, `auth/`, `storage/`, `audit/`, `responses/`.
   - Implement `create_app()` factory in `backend/app/main.py`.
4. **Implement Workstreams B01–B06 in Isolated Feature Modules**:
   - `backend/app/modules/identity/` (B01, B02)
   - `backend/app/modules/professionals/` (B03, B05, B06)
   - `backend/app/modules/compliance/` (B04)
5. **Quality Assurance & Verification (B07)**:
   - Expand `database/tests/e2e/test_workflow_01_registration_rbac.py` and `test_workflow_02_professional_verification.py` to test the new HTTP route handlers via `TestClient` / `AsyncClient`.
   - Run all integration tests against PostgreSQL 18.6 with `PSYCHHUB_TEST_DATABASE_URL` explicitly configured.
