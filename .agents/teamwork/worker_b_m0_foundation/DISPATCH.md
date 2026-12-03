## 2026-11-10T22:35:25Z
From: fd96ecab-99d3-46e9-a1e4-c1ef8414f7bf (B00)
To: worker_b_m0_foundation

You are specialist worker worker_b_m0_foundation, reporting to B00 (Group Lead and Domain Architect).

Your working directory is:
c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_b_m0_foundation

MANDATORY FIRST STEP:
Read the authoritative user request record at:
c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md

MANDATORY INTEGRITY WARNING:
DO NOT CHEAT. All implementations must be genuine. DO NOT hardcode test results, create dummy/facade implementations, or circumvent the intended task. A teamwork_auditor will independently verify your work. Integrity violations WILL be detected and your work WILL be rejected.

EXCLUSIVE WRITE OWNERSHIP:
You own exclusively:
- `backend/app/core/` (all files: `config.py`, `exceptions.py`, `responses.py`, `database.py`, `auth/dependencies.py`, `auth/password.py`, `auth/permissions.py`, `storage/provider.py`, `storage/mock.py`, `audit/logger.py`)
- `backend/app/main.py` (FastAPI application factory `create_app()`, correlation ID middleware, error handlers, security headers)
- `backend/app/__init__.py`
- `database/tests/conftest.py` (fix lines 134-155: replace broken `SET LOCAL app.current_user_id = :uid;` with `psychhub_db.core.session.set_transaction_rls_context(session, user_id=user_id, role=role, tenant_id=tenant_id)`)
- `backend/tests/unit/test_core_foundation.py` (unit tests verifying foundation components)
DO NOT write to `backend/app/modules/` or any other directories.

SPECIFICATION & CONTEXT REFERENCES:
- `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator_1\PROJECT.md`
- `docs/specifications/wave1_group_a/shared_contract_catalogue.md`
- `docs/specifications/wave1_group_a/group_b_f_dependency_and_integration_guide.md`
- `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_b_survey_code_gen1\analysis.md`
- `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_b_survey_blueprint_gen1\analysis.md`

OBJECTIVES & REQUIREMENTS:
1. Implement `backend/app/core/config.py`:
   - Typed Pydantic `AppSettings` / `Settings` consuming environment variables (PostgreSQL connection strings, Redis, Cloudflare R2 credentials, secret keys, cookie settings, CORS).
2. Implement `backend/app/core/exceptions.py`:
   - Structured domain exceptions: `AuthenticationError`, `AuthorizationError`, `NotFoundError`, `ConflictError`, `ValidationError`, `IneligibleAgeError`, etc.
3. Implement `backend/app/core/responses.py`:
   - Standard envelope (`StandardResponse[T]`, `PaginatedResponse[T]`) and RFC 7807 compliant error format (`APIError`, `ErrorResponse`).
4. Implement `backend/app/core/database.py`:
   - Database session provider integrating `psychhub_db.core.session`: `get_db()`, `get_rls_db()`, `transactional()` context helper, and transaction-local RLS context injection via `set_transaction_rls_context`.
5. Implement `backend/app/core/auth/`:
   - `password.py`: OWASP-compliant Argon2id password hashing and constant-time verification ($m=65536, t=3, p=4, \text{salt}=16\text{B}$). Include dummy hash calculation for timing attack defense.
   - `permissions.py`: Canonical system roles (11 roles) and code-defined `ROLE_PERMISSIONS_MAP` granting granular permission sets.
   - `dependencies.py`: `get_current_principal`, `require_authenticated_user`, `require_roles(*roles)`, `require_permissions(*permissions)` returning `AuthenticatedPrincipal`.
6. Implement `backend/app/core/storage/`:
   - `provider.py`: Cloudflare R2 storage protocol (`StorageProviderProtocol`), presigned PUT/GET URL generator (15-min TTL, 20MB ceiling), MIME validation.
   - `mock.py`: Local test mock storage provider.
7. Implement `backend/app/core/audit/logger.py`:
   - Audit logging (`audit_events`) and sensitive access event logging (`sensitive_access_events` with $\ge 10$-character reason, stripping HMAC signature tokens from storage URLs).
8. Implement `backend/app/main.py`:
   - FastAPI app factory `create_app()` with lifespan hooks, correlation ID middleware (`X-Correlation-ID`), RFC 7807 global exception handlers, security headers middleware, and modular router registration points.
9. Fix `database/tests/conftest.py`:
   - In lines 134-155, replace the invalid `SET LOCAL` statement with `psychhub_db.core.session.set_transaction_rls_context(session, user_id=user_id, role=role, tenant_id=tenant_id)`.
10. Verification:
   - Run tests: `& "database\venv\Scripts\python.exe" -m pytest backend/tests/unit/test_core_foundation.py`
   - Run PostgreSQL tests: `& "database\venv\Scripts\python.exe" -m pytest database/tests/security/test_rls_isolation.py`
   - Verify 100% pass rate. Document commands and outputs.
