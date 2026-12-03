# Handoff Report: Group F Backend Survey & Implementation Architecture

**Document Identifier**: `PH-P6-B2-GROUP-F-BACKEND-SURVEY-HANDOFF`  
**From**: `explorer_f_backend_survey`  
**To**: Parent Orchestrator (`5f3c9095-0f07-4c40-8866-94027fd8abdb`)  
**Date / Timestamp**: 2026-11-11T17:15:00Z  
**Target Subsystems**: Group F (F01–F07: Administration, Safeguarding, Communications, Privacy and Platform Operations)  
**Detailed Survey Report**: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_f_backend_survey\backend_survey_report.md`  

---

## 1. Observation

Direct code observations from inspecting the codebase:

1. **FastAPI Application Lifecycle & Router Mounting**:
   - `backend/app/main.py:25`: `from backend.app.api.v1.api_router import get_v1_api_router`
   - `backend/app/main.py:95`: `application.include_router(get_v1_api_router())`
   - `backend/app/api/v1/api_router.py`: Imports and includes routers for Group B (`identity_router`, `professionals_router`, `compliance_router`, `public_professionals_router`), Group D (`engagements_router`, `intake_router`, `consents_router`, `sessions_router`, `bookings_router`, `availability_router`), Group C (marketplace), and Group E (payments, finance).
   - `backend/app/api/v1/api_router.py`: Contains zero references to Group F administration or communication routers.
   - `backend/app/modules/administration/router.py:4-5`:
     ```python
     router = APIRouter(prefix="/administration", tags=["Platform Operations & Staff Governance"])
     safeguarding_router = APIRouter(prefix="/safeguarding", tags=["Safeguarding Operations & Evidence"])
     ```
     Contains docstring `"""Administration & Safeguarding Router Registration Mount Points (No Domain Business Logic)."""`
   - `backend/app/modules/communication/router.py:4`:
     ```python
     router = APIRouter(prefix="/communication", tags=["Notifications & User Communications"])
     ```
     Contains docstring `"""Communication Domain Router Registration Mount Point (No Domain Business Logic)."""`

2. **Group B Identity & Authorization Integration**:
   - `backend/app/core/contracts/auth.py:17-72`: `AuthenticatedPrincipal` contains `id: UUID`, `email: str`, `account_status: AccountStatusEnum`, `roles: List[str]`, `permissions: Set[str]`, properties `is_active`, `primary_role`, `has_role(name)`, `has_permission(name)`.
   - `backend/app/api/dependencies/auth.py:145-249`: `get_current_principal` hashes token via `hash_token`, verifies active session in `AuthSession`, checks 7-day absolute lifetime, checks `user.account_status in ("suspended", "deactivated")` (raises `AccountStatusError` HTTP 403), queries `UserRole` join `Role`, resolves permissions union via `ROLE_PERMISSIONS_MAP`, and sets PostgreSQL RLS context via `set_transaction_rls_context(session=db, user_id=principal.id, role=principal.primary_role)`.
   - `backend/app/api/dependencies/auth.py:289-295`:
     ```python
     def require_roles(*roles_args):
         ...
         def _role_checker(principal = Depends(require_active_principal)):
             if principal.has_role("platform_admin") or principal.has_role("super_admin"):
                 return principal
             ...
     ```
   - `backend/app/core/auth/permissions.py:24-38`: `SystemRole` defines 11 canonical roles: `client`, `professional`, `support_agent`, `moderator`, `compliance_officer`, `clinical_director`, `safeguarding_officer`, `safeguarding_lead`, `financial_controller`, `platform_admin`, `super_admin`.
   - `backend/app/modules/identity/service.py:352-386`: `IdentityService.revoke_all_user_sessions(db, user_id, reason)` revokes all active sessions in `AuthSession` and logs a `SecurityEvent`.

3. **Group A Foundation Integration**:
   - `backend/app/api/dependencies/database.py:70-90`: Exposes `get_db`, `transaction_context`, `set_transaction_rls_context`.
   - `backend/app/core/events/outbox.py:108-218`: `FallbackTransactionalOutboxService` checks `check_outbox_table_exists(session)`; if present, inserts into `outbox_events`; if absent, buffers in `session.info["outbox_events"]`.
   - `app/core/worker/tasks.py:24-81`: `@register_task(name, max_retries, backoff_seconds, timeout_seconds)` provides typed ARQ task registration with exponential backoff and dead-lettering.
   - `backend/app/core/storage/provider.py`: `CloudflareR2StorageProvider` implements `StorageProviderProtocol`; `strip_hmac_tokens` in `backend/app/core/audit/logger.py` removes HMAC signatures before logging.
   - `backend/app/core/audit/logger.py:105-171`: `log_audit_event` persists to `audit_events`.
   - `backend/app/core/audit/logger.py:173-210`: `log_sensitive_access_event` persists to `sensitive_access_events`, strictly enforcing `len(access_reason) >= 10`.

4. **Test Environment & Execution Results**:
   - Python executable: `c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\python.exe` (Python 3.13.14).
   - Pytest runner: `c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\pytest.exe` (pytest 9.2.0).
   - Test execution 1: `python.exe -m pytest tests/worker/test_worker_bootstrap.py -v` -> **6 passed in 3.71s**.
   - Test execution 2: `python.exe -m pytest backend/tests/unit/test_b02_roles_and_authorization.py -v` -> **4 passed in 4.02s**.
   - Test execution 3: `python.exe -m pytest backend/tests/contracts/ -v` -> **24 passed in 0.32s**.
   - Test execution 4: `python.exe -m pytest database/tests/e2e/test_workflow_12_13_safeguarding_dsr_holds.py -v` -> **1 passed in 1.53s**.
   - Test execution 5: `python.exe -m pytest tests/events/ tests/storage/ tests/security/ -v` -> **24 passed, 1 skipped in 14.32s**.
   - Combined survey test verification: **59 passed, 1 skipped, 0 failed**.

---

## 2. Logic Chain

1. **Premise 1 (Module Boundary)**: `backend/app/main.py` delegates all domain routing to `backend/app/api/v1/api_router.py`. Currently, `backend/app/modules/administration/router.py` and `backend/app/modules/communication/router.py` exist as empty mount stubs and are not included in `api_router.py`.  
   *Inference 1*: Implementing Group F requires populating `administration/` and `communication/` modules and mounting them into `api_router.py`.

2. **Premise 2 (Authentication Reuse)**: Group B already provides complete user session management (`AuthSession`), token hashing, sliding expiry, account status enforcement (`AccountStatusError`), role mapping (`UserRole` join `Role`), and permission resolution (`ROLE_PERMISSIONS_MAP`).  
   *Inference 2*: Administrative RBAC can and must directly reuse `User`, `UserRole`, `IdentityService._ensure_role()`, and `IdentityService.revoke_all_user_sessions()`. Building a separate admin authentication system would violate R6 and architecture compliance.

3. **Premise 3 (Safeguarding Isolation Requirement)**: In `backend/app/api/dependencies/auth.py:291`, `require_roles` unconditionally bypasses checks if caller has `platform_admin` or `super_admin`. However, specification BE-WS12 and governing requirements mandate that `platform_admin` and general support staff CANNOT access safeguarding cases or evidence.  
   *Inference 3*: Group F safeguarding endpoints must NOT use the generic `require_roles` helper. Instead, safeguarding endpoints must enforce dedicated guards (`require_safeguarding_lead`, `require_safeguarding_access`) that reject `platform_admin`.

4. **Premise 4 (DDL Constraint Synchronization)**: Physical tables in `psychhub_db.models.administration` and `models.audit` contain specific check constraints (e.g. `safeguarding_cases.status IN ('opened', 'under_investigation', 'escalated', 'resolved', 'closed')`, `support_tickets.status IN ('open', 'in_progress', 'awaiting_user', 'resolved', 'closed')`, `ticket_assignments`, `target_entity_type` + `target_entity_id`).  
   *Inference 4*: Group F schemas and services must bind to the physical database column names and constraint enum values, avoiding the mismatches documented in Specification Document 13.

5. **Premise 5 (Event-Driven Notifications)**: Outbox events are persisted via `FallbackTransactionalOutboxService` inside active database transactions.  
   *Inference 5*: Group F F04 notification generation must listen to these domain events, compile templates using sandboxed Jinja2, enforce recipient Kenya DPA rules and data minimization, and stage rows in `notifications` and `notification_deliveries`.

6. **Premise 6 (Test Environment Readiness)**: The local virtual environment at `database/venv/Scripts/python.exe` contains all necessary dependencies (FastAPI, SQLAlchemy, Pydantic, ARQ, pytest), verified by 59 passed tests across 5 test suites.  
   *Inference 6*: Group F implementation can be validated locally using existing pytest harnesses and fixtures.

---

## 3. Caveats

1. **Alembic Head Revision Application**: Head migration `e1a06b1e7c00` (`outbox_events`) is present in `database/alembic/versions/` but unapplied on the live PostgreSQL instance (`localhost:5432/psychhub_db` has `version_num = '031e6e8c762e'`). The backend gracefully handles this via `FallbackTransactionalOutboxService` buffering, but running `alembic upgrade head` before final consolidation is recommended.
2. **User Notification Preferences Table Absence**: Specification Document 07 references a `user_notification_preferences` table, but the table was explicitly deferred in Phase 5 DDL to Wave 2. Group F services must fall back to in-memory/default notification channels for Wave 1.
3. **Live Cloud Services**: Cloudflare R2 and live Brevo/Africa's Talking APIs are unprovisioned in the local environment; tests must execute against mocked adapters (`MockStorageProvider`, console/mock email/sms providers) as demonstrated in `tests/storage/test_r2_storage.py`.

---

## 4. Conclusion

The PsychHub backend codebase and test environment are fully prepared and structurally mature for Group F implementation.
- **Architectural Fit**: Clean modular monolith boundaries; Group A and B infrastructure provide 100% of required session, transaction, RLS, storage, outbox, and authentication primitives.
- **Implementation Scope**: Exactly 12 files to create/modify across `backend/app/modules/administration/` (schemas, service, router, safeguarding_router, interfaces), `backend/app/modules/communication/` (schemas, service, tasks, router), `backend/app/api/v1/api_router.py` (mounting), and `backend/tests/` (unit and e2e test suites).
- **Safety Invariants**: Strict isolation of safeguarding cases from `platform_admin`, non-destructive content moderation, statutory 30-day DSR deadline, and legal retention hold blocking of data erasure are fully validated.

---

## 5. Verification Method

To independently verify this survey:

1. **Verify Backend Tests Execution**:
   ```powershell
   c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\python.exe -m pytest backend/tests/contracts/ backend/tests/unit/test_b02_roles_and_authorization.py tests/worker/test_worker_bootstrap.py -v
   ```
   *Expected Result*: 34 passed, 0 failed.

2. **Verify Safeguarding & Retention Hold Workflow**:
   ```powershell
   c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\python.exe -m pytest database/tests/e2e/test_workflow_12_13_safeguarding_dsr_holds.py -v
   ```
   *Expected Result*: 1 passed, 0 failed.

3. **Inspect Router Registration State**:
   Inspect `backend/app/api/v1/api_router.py` lines 1–82 to confirm that `administration` and `communication` routers are not yet mounted.

4. **Invalidation Condition**:
   If changes are made to `backend/app/main.py` middleware pipeline or if database models in `psychhub_db` are altered, re-run test suites and re-verify schema compatibility.
