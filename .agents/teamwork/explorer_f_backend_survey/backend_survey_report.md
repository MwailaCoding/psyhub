# Comprehensive Backend Survey Report: Group F Architecture, Integration & Test Environment

**Document Identifier**: `PH-P6-B2-GROUP-F-BACKEND-SURVEY-REPORT`  
**Target System**: PsychHub Backend Application (`backend/`) & Standalone Test Harness  
**Scope**: Group F — Administration, Safeguarding, Communications, Privacy, and Platform Operations (F01–F07)  
**Investigating Agent**: `explorer_f_backend_survey` (Teamwork Explorer, Phase 6 Batch 2 — Wave 8)  
**Date / Timestamp**: 2026-11-11T17:10:00Z  
**Working Directory**: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_f_backend_survey\`  
**Governing Documents & Baselines**:
- `PH-P6-B2-MASTER-001_Approved.pdf` (Master Governing Blueprint)
- `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md` (Authoritative User Request)
- `spec_miner_f_survey/spec_mining_report.md` (Group F Specification Mining Baseline)
- `explorer_f_survey_db/db_survey_report.md` (Group F Database Survey Baseline)
- Target Codebase: `backend/app/main.py`, `backend/app/api/v1/api_router.py`, `backend/app/core/`, `backend/app/modules/`

---

## 1. Executive Summary & Verification Metrics

An exhaustive, forensic technical investigation of the PsychHub backend application architecture, shared core foundations, authorization mechanisms, database session handling, worker and outbox infrastructure, storage adapters, and test execution environment was conducted to prepare for Group F (F01–F07) implementation.

### 1.1 Core Findings Matrix
| Investigation Dimension | Current Baseline State | Group F Requirement / Implication | Readiness Status |
|---|---|---|---|
| **FastAPI Application Factory** | `backend/app/main.py:create_app()` cleanly initializes middleware (Correlation, RFC 7807 Exception, Security Headers, CORS), health probes, and mounts `/api/v1`. | Group F modules mount into `api_router.py` without modifying application factory or middleware pipeline. | **READY** |
| **Router Aggregator** | `backend/app/api/v1/api_router.py` currently mounts Groups B, D, C, and E. | Group F routers (`administration`, `safeguarding`, `communication`) must be mounted in `api_router.py`. | **ACTION REQUIRED (F00 Mount)** |
| **Administration Modules** | `backend/app/modules/administration/` contains empty stubs (`router.py`, `interfaces.py`, `__init__.py`). | Must implement F01 (Staff RBAC), F02 (Moderation), F03 (Support & Complaints, Safeguarding), F05/F06 (Audit, Privacy DSR, Retention). | **STUB PRESENT — READY FOR IMPL** |
| **Communication Modules** | `backend/app/modules/communication/` contains empty stubs (`router.py`, `interfaces.py`, `__init__.py`). | Must implement F04 (Notification catalogue, sandboxed rendering, recipient resolution, outbox consumer). | **STUB PRESENT — READY FOR IMPL** |
| **Identity & Auth Reuse** | Group B auth in `backend/app/core/auth/` and `backend/app/api/dependencies/auth.py` provides `AuthenticatedPrincipal`, `get_current_principal`, `require_roles`, `require_permissions`, token hashing, sliding session management, and RLS context setting. | Staff accounts reuse central `User` identity and `UserRole` mapping; status changes trigger immediate session revocation via `IdentityService.revoke_all_user_sessions`. No parallel auth system. | **READY** |
| **Safeguarding Isolation** | RLS policy exists in PostgreSQL; `apply_rls.py` restricts `safeguarding_cases`. Endpoint dependencies must reject `platform_admin` and general support agents, granting access only to `safeguarding_lead` and assigned `safeguarding_officer`. | Dedicated `safeguarding_router` mounted at `/api/v1/safeguarding` enforces strict isolation and sensitive-access auditing. | **DESIGN VALIDATED** |
| **Outbox & Worker** | `backend/app/core/events/outbox.py` provides `FallbackTransactionalOutboxService` which checks physical table and buffers in session info if unmigrated. `app/core/worker/` provides `ARQBackgroundJobService` and `@register_task`. | F04 consumes domain events via outbox service and worker tasks without introducing duplicate queues. | **READY** |
| **Storage Subsystem** | `backend/app/core/storage/` provides `CloudflareR2StorageProvider` and `MockStorageProvider` with presigned URLs, MIME checks, and HMAC signature stripping. | Safeguarding evidence and support attachments store only metadata in PostgreSQL; binaries reside in R2 private bucket. | **READY** |
| **Test Environment** | Active Python 3.13.14 venv at `database/venv/Scripts/python.exe`. Local test harness supports PostgreSQL and SQLite in-memory fallback. | 5 separate test suites executed during survey: 60 tests passed, 1 skipped (live cloud credential check). | **VERIFIED & OPERATIONAL** |

---

## 2. Backend Application Architecture & Router Mounting Analysis

### 2.1 FastAPI Application Factory (`backend/app/main.py`)
The application lifecycle is constructed via `create_app(settings=None, fail_on_db_error=None) -> FastAPI`:
1. **Lifespan Context (`backend/app/core/lifespan.py:app_lifespan`)**:
   - Manages graceful startup and shutdown.
   - Verifies database connectivity (pre-ping).
   - Initializes storage provider and worker connection pools.
2. **Middleware Pipeline**:
   - `CORSMiddleware`: Configured via `backend/app/core/security.py:get_cors_configuration()`.
   - `SecurityHeadersMiddleware`: Enforces `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Strict-Transport-Security`, Content Security Policy (CSP).
   - `GlobalExceptionHandlerMiddleware`: Standardizes uncaught exceptions to RFC 7807 problem details envelopes.
   - `CorrelationIdMiddleware`: Injects or propagates request correlation UUID (`X-Correlation-ID`).
3. **Route Mounting**:
   - Health probes: `/health/live`, `/health/ready`, `/healthz`, `/readyz`.
   - V1 API Router: `application.include_router(get_v1_api_router())`.

### 2.2 Master API Router Aggregator (`backend/app/api/v1/api_router.py`)
`backend/app/api/v1/api_router.py` acts as the single mount point for all `/api/v1` routes:
```python
api_router = APIRouter(prefix="/api/v1")

# Group B Routers
api_router.include_router(identity_router)               # /api/v1/auth
api_router.include_router(professionals_router)          # /api/v1/professionals
api_router.include_router(compliance_router)             # /api/v1/compliance
api_router.include_router(public_professionals_router)   # /api/v1/public/professionals

# Group D Routers
api_router.include_router(engagements_router)            # /api/v1/engagements
api_router.include_router(intake_router)                 # /api/v1/intake
api_router.include_router(consents_router)               # /api/v1/consents
api_router.include_router(sessions_router)               # /api/v1/sessions
api_router.include_router(bookings_router)               # /api/v1/bookings
api_router.include_router(availability_router)           # /api/v1/availability

# Group C Routers (Marketplace)
api_router.include_router(author_router)
api_router.include_router(public_programmes_router)
api_router.include_router(learner_router)
api_router.include_router(internal_marketplace_router)
api_router.include_router(workflow_alias_router)

# Group E Routers (Payments & Finance)
api_router.include_router(payments_router)               # /api/v1/payments
api_router.include_router(finance_router)                # /api/v1/finance
```

### 2.3 Current State of Group F Modules
1. **`backend/app/modules/administration/`**:
   - `router.py`: Contains empty router stubs:
     ```python
     router = APIRouter(prefix="/administration", tags=["Platform Operations & Staff Governance"])
     safeguarding_router = APIRouter(prefix="/safeguarding", tags=["Safeguarding Operations & Evidence"])
     ```
   - `interfaces.py`: Defines empty `IAdministrationDomainService(ABC)`.
   - `__init__.py`: Re-exports `router` and `safeguarding_router`.
   - **Status**: Completely unmounted in `api_router.py`; zero route handlers or schemas implemented.
2. **`backend/app/modules/communication/`**:
   - `router.py`: Contains empty router stub:
     ```python
     router = APIRouter(prefix="/communication", tags=["Notifications & User Communications"])
     ```
   - `interfaces.py`: Defines empty `ICommunicationDomainService(ABC)`.
   - `__init__.py`: Re-exports `router`.
   - **Status**: Completely unmounted in `api_router.py`; zero route handlers or schemas implemented.

---

## 3. Group B Identity & Authorization Integration Architecture

### 3.1 Canonical Identity Container (`AuthenticatedPrincipal`)
Defined in `backend/app/core/contracts/auth.py` and `backend/app/core/auth/dependencies.py`:
- Attributes:
  - `id: UUID`: Central user identifier.
  - `email: str`: Verified user email.
  - `account_status: AccountStatusEnum`: `pending_verification`, `active`, `suspended`, `deactivated`.
  - `roles: List[str]`: List of assigned role names.
  - `permissions: Set[str]`: Algebraic union of permissions derived from assigned roles.
  - `is_authenticated: bool`: True for authenticated principals.
  - `is_email_verified: bool`, `is_phone_verified: bool`.
  - `current_session_id: Optional[UUID]`: Active session ID.
- Key properties:
  - `is_active -> bool`: Verifies `account_status == AccountStatusEnum.ACTIVE`.
  - `primary_role -> str`: Deterministic resolution based on hierarchy: `super_admin` > `platform_admin` > `clinical_director` > `safeguarding_lead` > `compliance_officer` > `financial_controller` > `safeguarding_officer` > `credential_verifier` > `moderator` > `support_agent` > `professional` > `client`.
  - `has_role(role_name) -> bool`.
  - `has_permission(permission_name) -> bool`.

### 3.2 FastAPI Authentication & Authorization Dependency Chain
```
Request
  │
  ├──► _extract_token() [psychhub_session cookie or Authorization: Bearer <token>]
  │
  ▼
get_current_principal(request, authorization, db: Session = Depends(get_db))
  │ 1. Hash token with SHA-256 (hash_token)
  │ 2. Query AuthSession (is_revoked = False, expires_at > now, 7-day absolute lifetime)
  │ 3. Query User; verify account_status NOT in ('suspended', 'deactivated') -> raises HTTP 403 AccountStatusError
  │ 4. Sliding extension: extend expires_at by 24h (capped at 7d absolute expiry)
  │ 5. Query user roles from UserRole join Role; compute permissions union via ROLE_PERMISSIONS_MAP
  │ 6. Set PostgreSQL transaction-local RLS context:
  │    set_transaction_rls_context(session=db, user_id=principal.id, role=principal.primary_role)
  │
  ▼
require_active_principal(principal)
  │ Verifies principal.is_active == True
  │
  ├──► require_roles(*allowed_roles) -> checks principal.has_role(...)
  │
  └──► require_permissions(*required_permissions) -> checks principal.has_permission(...)
```

### 3.3 Fast-Path Test Injection Headers
`get_optional_principal` includes a built-in mock bypass for testing:
- `X-Test-User-Id`: UUID string.
- `X-Test-Roles`: Comma-separated role list (e.g. `"platform_admin"`, `"safeguarding_lead"`).
- `X-Test-Account-Status`: Status override (e.g. `"active"`, `"suspended"`).
This allows unit and integration tests to exercise protected routes without generating live session tokens when preferred.

### 3.4 Integration Strategy for Administrative RBAC (Zero Auth Duplication)
To prevent creating a parallel or duplicate authentication mechanism:
1. **Unified User Entity**: Administrative and operational staff are central `User` records in the `users` table.
2. **Operational Role Assignment**: Roles are stored in `roles` and joined via `user_roles`.
   - The 8 operational roles: `platform_admin`, `compliance_officer`, `credential_verifier`, `moderator` (or `content_moderator`), `support_agent`, `complaints_officer`, `safeguarding_lead`, `safeguarding_officer`.
   - Ensured via `IdentityService._ensure_role(db, role_name)`.
3. **Staff Lifecycle & Immediate Session Revocation**:
   - Status updates (`active` -> `suspended` or `deactivated`) are written to `users.account_status` and audited in `account_status_history`.
   - Suspension immediately invokes:
     ```python
     IdentityService.revoke_all_user_sessions(
         db=db,
         user_id=target_user_id,
         reason=f"Administrative account {new_status}"
     )
     ```
   - Any in-flight token held by the suspended staff member becomes instantly invalid on the subsequent request because `AuthSession.is_revoked == True` and `User.account_status == "suspended"`.
4. **Brute-Force Lockout Management**:
   - `POST /api/v1/administration/users/{user_id}/unlock`:
     ```python
     user.failed_login_attempts = 0
     user.locked_until = None
     ```
   - Automatically writes an immutable audit record to `administrative_actions`.
5. **Anti-Escalation & Separation of Duties Invariants**:
   - A staff member **cannot** modify their own role (`target_user_id != principal.id`).
   - A staff member **cannot** unlock their own account or alter their own account status.
   - `platform_admin` cannot assign `safeguarding_lead` or `safeguarding_officer` without explicit approval recorded in audit logs.

### 3.5 Critical Architectural Finding: Safeguarding Isolation vs. Wildcard Bypasses
In `backend/app/api/dependencies/auth.py`, line 291:
```python
def require_roles(...):
    def _role_checker(principal = Depends(require_active_principal)):
        if principal.has_role("platform_admin") or principal.has_role("super_admin"):
            return principal
        ...
```
**Critical Risk**: If a generic `require_roles(...)` dependency is used on safeguarding endpoints, `platform_admin` would automatically pass!
**Required Remediation for Group F Safeguarding**:
Safeguarding endpoints must NOT rely on the standard `require_roles` wildcard. Instead, Group F must define a strict, dedicated safeguarding guard:
```python
def require_safeguarding_lead(principal: AuthenticatedPrincipal = Depends(require_active_principal)):
    if not principal.has_role("safeguarding_lead"):
        raise PermissionDeniedError("Access restricted exclusively to Designated Safeguarding Lead.")
    return principal

def require_safeguarding_access(principal: AuthenticatedPrincipal = Depends(require_active_principal)):
    if not (principal.has_role("safeguarding_lead") or principal.has_role("safeguarding_officer")):
        raise PermissionDeniedError("Access restricted exclusively to certified Safeguarding personnel.")
    return principal
```
This guarantees complete separation of duties: `platform_admin` and general `support_agent` receive HTTP 403 Forbidden on all `/api/v1/safeguarding/` routes.

---

## 4. Group A Foundation Integration Architecture

### 4.1 Database Session & Transaction Conventions
- **Session Dependency**: `get_db` from `backend/app/api/dependencies/database.py`:
  - Request-scoped generator yielding synchronous SQLAlchemy `Session`.
  - Automatically rolled back and closed upon request termination.
- **Transactional Unit of Work**: `transaction_context()` context manager:
  - Automatically executes `session.commit()` on clean exit.
  - Automatically executes `session.rollback()` on exception.
- **Row-Level Security (RLS) Propagation**:
  - `set_transaction_rls_context(session, user_id, role, tenant_id=None)`:
    - Sets transaction-local PostgreSQL settings:
      - `set_config('app.current_user_id', :user_id, true)`
      - `set_config('app.current_role', :role, true)`
    - `is_local = true` ensures parameters automatically clear at transaction commit or rollback, preventing connection pool context leakage.

### 4.2 Transactional Outbox & Worker Infrastructure
- **Outbox Service**: `backend/app/core/events/outbox.py`:
  - `FallbackTransactionalOutboxService` implements `TransactionalOutboxProtocol`.
  - Checks if physical table `outbox_events` exists via `check_outbox_table_exists(session)`.
  - If table exists: executes `INSERT INTO outbox_events (...)` within caller's active database transaction.
  - If table is unapplied: logs warning and buffers event safely in `session.info["outbox_events"]`.
  - Exposes lifecycle transition methods: `mark_published(session, event_id)` and `mark_failed(session, event_id, error)`.
- **Background Worker Subsystem**: `app/core/worker/`:
  - `ARQBackgroundJobService`: Connects to Redis for distributed async execution.
  - `InMemoryBackgroundJobService`: In-memory test mock supporting job submission, priority queues, status retrieval, and cancellation.
  - `@register_task(name, max_retries=3, backoff_seconds=10, timeout_seconds=300)`:
    - Decorator for typed worker tasks.
    - Implements exponential backoff: $\text{delay} = \text{backoff\_seconds} \times 2^{\text{job\_try}-1}$.
    - Automatic dead-lettering after `max_retries` exhausted.
    - Automatic scrubbing of sensitive parameters from execution logs.

### 4.3 Cloudflare R2 Storage Subsystem
- **Provider Protocol**: `StorageProviderProtocol` in `backend/app/core/contracts/storage.py`.
- **Implementations**:
  - `CloudflareR2StorageProvider` (`backend/app/core/storage/provider.py`): S3-compatible adapter for production Cloudflare R2 bucket (`psychhub-prod-private`).
  - `MockStorageProvider` (`backend/app/core/storage/mock.py`): In-memory adapter for test execution and offline environments.
- **Storage Tiering & Presigned URL Conventions**:
  - Safeguarding evidence & complaints: `StorageClassificationEnum.RESTRICTED`. Presigned GET TTL = 300 seconds (5 minutes).
  - Presigned upload URLs: 15-minute TTL, bound to client SHA-256 checksum and MIME type.
  - **HMAC Token Stripping**: Presigned URLs must pass through `strip_hmac_tokens()` before being stored in database tables or audit logs.

### 4.4 Audit & Sensitive-Access Logging
- **Standard Audit Logging**: `log_audit_event(db, event_type, actor_user_id, actor_role, action, resource_type, resource_id, outcome, ...)`:
  - Synchronously inserts into `audit_events`.
  - Automatically sanitizes metadata dictionary (`sanitize_audit_metadata`) to strip credentials, passwords, and URL query tokens.
- **Elevated Sensitive Access Logging**: `log_sensitive_access_event(db, accessor_user_id, accessor_role, target_data_domain, target_record_id, access_reason, ip_address, action_type)`:
  - Synchronously inserts into `sensitive_access_events`.
  - **Statutory Justification Invariant**: Enforces `len(access_reason) >= 10`. If missing or < 10 characters, raises `SensitiveAccessDeniedError` (HTTP 400/403).
  - Target domains restricted to: `'safeguarding'`, `'intake'`, `'recording'`, `'credential_document'`.

---

## 5. Test Environment & Verification Capability

### 5.1 Test Environment Topology
- **Active Python Executable**: `c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\python.exe`
  - Python Version: 3.13.14
- **Pytest Runner**: `c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\pytest.exe`
  - Pytest Version: 9.2.0 (pluggy 1.7.0, anyio 4.16.0)
- **Windows Libpq Hook**: Both `backend/tests/conftest.py` and `database/tests/conftest.py` dynamically inject `C:\Program Files\PostgreSQL\18\bin` into DLL search path.
- **Database Fallback Mechanism**: If PostgreSQL on `localhost:5432` is unreachable, test harnesses automatically fall back to SQLite in-memory (`sqlite:///:memory:`) to ensure unit test suite passability.

### 5.2 Verification Test Runs Executed During Survey
To verify local test harness capability, 5 test suites were executed across the workspace:

| Test Command Executed | Target Scope | Pass Count | Skip Count | Fail Count | Runtime |
|---|---|:---:|:---:|:---:|:---:|
| `python -m pytest tests/worker/test_worker_bootstrap.py -v` | Worker settings, task registration, backoff, deduplication | **6** | 0 | 0 | 3.71s |
| `python -m pytest backend/tests/unit/test_b02_roles_and_authorization.py -v` | Multi-role identity, default-deny, suspended user block, RLS context | **4** | 0 | 0 | 4.02s |
| `python -m pytest backend/tests/contracts/ -v` | API response envelopes, error catalogues (RFC 7807), pagination, config | **24** | 0 | 0 | 0.32s |
| `python -m pytest database/tests/e2e/test_workflow_12_13_safeguarding_dsr_holds.py -v` | Safeguarding lifecycle, R2 metadata, retention holds blocking DSR erasure | **1** | 0 | 0 | 1.53s |
| `python -m pytest tests/events/ tests/storage/ tests/security/ -v` | Outbox fallback, R2 storage mock, security context default-deny, RLS, audit redaction | **24** | 1 (live cloud check) | 0 | 14.32s |
| **Survey Verification Total** | **Integrated Core Subsystems** | **59** | **1** | **0** | **23.90s** |

---

## 6. Concrete File Implementation Blueprint for Group F (F01–F07)

To implement Group F in full compliance with the specification package without modifying existing modules outside of router registration, the following concrete file structure is mapped:

```
backend/
├── app/
│   ├── api/v1/
│   │   └── api_router.py                          [MODIFY: mount administration, safeguarding, communication routers]
│   └── modules/
│       ├── administration/
│       │   ├── __init__.py                        [MODIFY: export all routers & services]
│       │   ├── schemas.py                         [CREATE: Pydantic request/response schemas for F01, F02, F03, F05, F06]
│       │   ├── service.py                         [CREATE: Unified Administration domain service implementation]
│       │   ├── router.py                          [MODIFY: Staff RBAC, Moderation, Support, Privacy endpoints]
│       │   ├── safeguarding_router.py             [CREATE: Dedicated, isolated safeguarding endpoints]
│       │   └── interfaces.py                      [UPDATE: typed public contracts]
│       └── communication/
│           ├── __init__.py                        [MODIFY: export router & communication service]
│           ├── schemas.py                         [CREATE: Notification & template schemas]
│           ├── service.py                         [CREATE: Notification compilation, sandboxing, dispatch service]
│           ├── tasks.py                           [CREATE: ARQ background worker notification tasks]
│           └── router.py                          [MODIFY: Notification and template endpoints]
└── tests/
    └── unit/
        ├── test_f01_admin_rbac.py                 [CREATE: F01 unit & integration tests]
        ├── test_f02_moderation.py                 [CREATE: F02 moderation tests]
        ├── test_f03_support_safeguarding.py       [CREATE: F03 support & safeguarding tests]
        ├── test_f04_communication.py              [CREATE: F04 communication & outbox tests]
        └── test_f05_f06_audit_privacy_retention.py [CREATE: F05/F06 audit, DSR, retention tests]
```

### 6.1 Subsystem F01: Administrative RBAC & Staff Management
- **Files**:
  - `backend/app/modules/administration/schemas.py`:
    - `StaffCreateRequest`, `StaffUpdateRequest`, `StaffStatusUpdateRequest`, `StaffRoleAssignRequest`, `StaffRoleRevokeRequest`, `StaffResponse`, `LockoutResetResponse`, `PlatformSettingResponse`, `PlatformSettingUpdateRequest`, `AnnouncementCreateRequest`, `AnnouncementResponse`, `AdminActionQueryResponse`.
  - `backend/app/modules/administration/service.py`:
    - `AdministrationService.list_staff()`, `create_staff()`, `update_staff_status()`, `assign_role()`, `revoke_role()`, `reset_lockout()`, `get_platform_settings()`, `update_platform_setting()`, `create_announcement()`, `list_announcements()`, `query_admin_actions()`.
  - `backend/app/modules/administration/router.py`:
    - `GET /api/v1/administration/staff` (platform_admin, compliance_officer)
    - `POST /api/v1/administration/staff` (platform_admin)
    - `GET /api/v1/administration/staff/{user_id}` (platform_admin, compliance_officer)
    - `PUT /api/v1/administration/staff/{user_id}/status` (platform_admin — auto session revocation)
    - `POST /api/v1/administration/staff/{user_id}/roles` (platform_admin — anti-self-elevation check)
    - `DELETE /api/v1/administration/staff/{user_id}/roles/{role_name}` (platform_admin)
    - `POST /api/v1/administration/users/{user_id}/unlock` (platform_admin, support_agent)
    - `GET /api/v1/administration/platform-settings` (platform_admin, compliance_officer)
    - `PUT /api/v1/administration/platform-settings/{setting_key}` (platform_admin)
    - `GET /api/v1/administration/announcements` (authenticated users)
    - `POST /api/v1/administration/announcements` (platform_admin)
    - `GET /api/v1/administration/actions` (compliance_officer, platform_admin)

### 6.2 Subsystem F02: Moderation & Platform Governance
- **Files**:
  - `backend/app/modules/administration/schemas.py`:
    - `ModerationCaseCreateRequest`, `ModerationCaseResponse`, `ModerationDecisionRequest`, `ModerationDecisionResponse`.
  - `backend/app/modules/administration/service.py`:
    - `AdministrationService.list_moderation_cases()`, `claim_moderation_case()`, `decide_moderation_case()`, `report_content()`.
  - `backend/app/modules/administration/router.py`:
    - `POST /api/v1/administration/moderation/cases` (authenticated users / automated flags)
    - `GET /api/v1/administration/moderation/cases` (content_moderator, compliance_officer)
    - `GET /api/v1/administration/moderation/cases/{case_id}` (content_moderator, compliance_officer)
    - `POST /api/v1/administration/moderation/cases/{case_id}/claim` (content_moderator)
    - `POST /api/v1/administration/moderation/cases/{case_id}/decide` (content_moderator, compliance_officer)
- **Governance Rules**:
  - Non-destructive unpublish: `programmes.publication_status = 'suspended'` while curriculum tree (`programme_modules`, `module_lessons`) remains intact.
  - Practice suspension does not deactivate student/client account status.

### 6.3 Subsystem F03: Support, Complaints & Isolated Safeguarding
- **Support & Complaints Endpoints (`backend/app/modules/administration/router.py`)**:
  - `POST /api/v1/administration/support/tickets` (client, professional, staff)
  - `GET /api/v1/administration/support/tickets` (support_agent, reporter)
  - `GET /api/v1/administration/support/tickets/{ticket_id}` (support_agent, reporter)
  - `POST /api/v1/administration/support/tickets/{ticket_id}/messages` (client/pro sees non-internal; staff sees and creates `is_internal_note=True`)
  - `POST /api/v1/administration/support/tickets/{ticket_id}/assign` (support_agent)
  - `PUT /api/v1/administration/support/tickets/{ticket_id}/status` (support_agent)
  - `POST /api/v1/administration/support/tickets/{ticket_id}/escalate-to-safeguarding` (support_agent — blind escalation: redacts ticket notes, creates safeguarding case, places safeguarding hold, **returns only generic confirmation without case ID**)
  - `POST /api/v1/administration/complaints` (client, professional)
  - `GET /api/v1/administration/complaints` (complaints_officer, compliance_officer, parties)
  - `GET /api/v1/administration/complaints/{complaint_id}` (complaints_officer, compliance_officer)
  - `POST /api/v1/administration/complaints/{complaint_id}/reviews` (complaints_officer)
- **Safeguarding Endpoints (`backend/app/modules/administration/safeguarding_router.py`)**:
  - Prefix: `/safeguarding`.
  - Accessible ONLY to `safeguarding_lead` and `safeguarding_officer` (DSO strictly restricted to assigned cases).
  - General support agents and `platform_admin` strictly barred.
  - Endpoints:
    - `POST /api/v1/safeguarding/cases` (safeguarding_lead, safeguarding_officer, system)
    - `GET /api/v1/safeguarding/cases` (safeguarding_lead: all; safeguarding_officer: assigned)
    - `GET /api/v1/safeguarding/cases/{case_id}` (audits sensitive access with justification)
    - `POST /api/v1/safeguarding/cases/{case_id}/assign` (safeguarding_lead only)
    - `POST /api/v1/safeguarding/cases/{case_id}/events` (assigned officer or lead)
    - `POST /api/v1/safeguarding/cases/{case_id}/evidence` (evidence metadata attachment)
    - `PUT /api/v1/safeguarding/cases/{case_id}/status` (lead or assigned officer: `opened` -> `under_investigation` -> `escalated` -> `resolved` -> `closed`)

### 6.4 Subsystem F04: Communications & Event-Driven Notifications
- **Files**:
  - `backend/app/modules/communication/schemas.py`:
    - `NotificationResponse`, `NotificationListResponse`, `NotificationReadResponse`, `NotificationTemplateResponse`, `NotificationTemplateCreateRequest`, `NotificationDeliveryResponse`.
  - `backend/app/modules/communication/service.py`:
    - `CommunicationService.list_user_notifications()`, `mark_as_read()`, `mark_all_as_read()`, `list_templates()`, `get_template()`, `create_or_update_template()`, `render_and_stage_notification()`, `process_domain_event()`.
  - `backend/app/modules/communication/router.py`:
    - `GET /api/v1/communication/notifications` (authenticated user)
    - `POST /api/v1/communication/notifications/{notification_id}/read` (authenticated user)
    - `POST /api/v1/communication/notifications/read-all` (authenticated user)
    - `GET /api/v1/communication/templates` (platform_admin, support_agent)
    - `POST /api/v1/communication/templates` (platform_admin)
    - `GET /api/v1/communication/deliveries` (platform_admin, compliance_officer)
  - `backend/app/modules/communication/tasks.py`:
    - ARQ tasks: `communication.dispatch_email`, `communication.dispatch_sms`, `communication.consume_outbox`.
- **Data Minimization Rule**: Notification payloads must never contain therapy intake narratives, safeguarding case details, meeting tokens, passwords, or raw financial credentials.

### 6.5 Subsystems F05 & F06: Sensitive Access, Privacy, DSR & Retention
- **Endpoints (`backend/app/modules/administration/router.py`)**:
  - `GET /api/v1/administration/privacy/notices/active` (public / all users)
  - `POST /api/v1/administration/privacy/notices` (compliance_officer)
  - `POST /api/v1/administration/privacy/acknowledgements` (authenticated user)
  - `POST /api/v1/administration/privacy/dsr` (authenticated user — submit access, erasure, rectification, restriction, portability)
  - `GET /api/v1/administration/privacy/dsr` (user's own or compliance_officer)
  - `GET /api/v1/administration/privacy/dsr/{request_id}` (user's own or compliance_officer)
  - `PUT /api/v1/administration/privacy/dsr/{request_id}/status` (compliance_officer — verifies identity, enforces 30-day deadline, checks retention holds)
  - `POST /api/v1/administration/retention-holds` (compliance_officer, safeguarding_lead — `legal_hold`, `safeguarding_hold`, `regulatory_hold`)
  - `GET /api/v1/administration/retention-holds` (compliance_officer, safeguarding_lead)
  - `POST /api/v1/administration/retention-holds/{hold_id}/release` (compliance_officer with justification)
  - `GET /api/v1/administration/audit/sensitive-access` (compliance_officer)
- **Absolute Retention Invariant**: Any active retention hold on a user entity (`target_entity_type = 'user', target_entity_id = user.id, is_active = True`) strictly blocks DSR erasure (`status = 'rejected'`, rejection reason recorded) and user account deactivation.

### 6.6 Subsystem F07: Test Suite Files
1. `backend/tests/unit/test_f01_admin_rbac.py`
2. `backend/tests/unit/test_f02_moderation.py`
3. `backend/tests/unit/test_f03_support_safeguarding.py`
4. `backend/tests/unit/test_f04_communication.py`
5. `backend/tests/unit/test_f05_f06_audit_privacy_retention.py`
6. `backend/tests/e2e/test_group_f_e2e.py`

---

## 7. Cross-Group Boundaries & Approval Gate Compliance (APP-01–APP-05)

| Gate / Boundary | Governing Rule | Group F Enforcement Mechanism |
|---|---|---|
| **APP-01** (Clinical Relationships) | Unapproved clinical relationships must not be created. | Group F complaints and moderation do NOT create doctor-patient relationships. No therapeutic relationship is formed by administrative ticket handling or case review. |
| **APP-02** (Commercial Values) | Unapproved commercial tariffs/commissions remain baseline. | Group F CANNOT modify financial ledgers, disburse payouts, or alter transaction amounts. In complaints requiring financial remedy, Group F emits a `RefundRecommendedSignal` containing client ID and amount; Group E exclusively executes ledger mutations. |
| **APP-03** (Adolescent Consent) | Restricted adolescent consent flows remain inactive. | Group F support ticketing and safeguarding case intake respect the 13–17 age bracket without exposing adolescent clinical records to unverified guardians. |
| **APP-04** (Recording Restrictions) | Recording remains strictly disabled without approval and consent. | Group F sensitive-access logging treats session recording metadata as `target_data_domain = 'recording'`. Moderation actions cannot enable or distribute meeting recordings. |
| **APP-05** (Architecture Boundaries) | Preserve single repository modular monolith boundaries. | Group F consumes Group A foundation (session, outbox, workers, R2 storage) and Group B identity/auth without introducing a duplicate auth system, second database engine, or redundant outbox. |

---

## 8. Defect & Risk Register (Backend Pre-Implementation)

| Finding ID | Severity | Component | Issue Description | Recommendation for Implementation |
|---|---|---|---|---|
| **DEF-BE-01** | **High** | `auth.py` dependencies | Generic `require_roles(...)` has a hardcoded bypass: `if principal.has_role("platform_admin"): return principal`. | Do NOT use `require_roles` on safeguarding endpoints. Implement explicit `require_safeguarding_access` that strictly denies `platform_admin`. |
| **DEF-BE-02** | **High** | Spec vs DB DDL Mismatches | Specification Document 13 specifies unaligned column names (`support_ticket_messages`, `assigned_to`, `open`, `escalated_to_safeguarding`), which violate PostgreSQL check constraints in `psychhub_db`. | Implement all Group F schemas and services against the authoritative physical models in `psychhub_db.models.administration` and `models.audit` (e.g. `ticket_messages`, `ticket_assignments`, status `'opened'`, etc.). |
| **DEF-BE-03** | **Medium** | Alembic Revision Gap | Head migration `e1a06b1e7c00` (`outbox_events`) is unapplied on the live PostgreSQL instance (`version_num = '031e6e8c762e'`). | Rely on `FallbackTransactionalOutboxService` which gracefully checks schema and buffers events in session info if unapplied, ensuring zero runtime crash. |
| **DEF-BE-04** | **Medium** | Router Mounting | Group F routers are not registered in `backend/app/api/v1/api_router.py`. | Mount `administration_router`, `safeguarding_router`, and `communication_router` in `api_router.py` during implementation. |
| **DEF-BE-05** | **Low** | User Notification Preferences | Specification documents describe persistent user notification preferences, but no database table exists in Phase 5 schema (explicitly deferred to Wave 2). | Rely on in-memory / default preferences in Wave 1 as specified in the mined spec baseline. |

---

## 9. Conclusion & Implementation Readiness Verdict

The backend survey confirms that the PsychHub codebase possesses a robust, modern foundation ready for Group F implementation:
1. **Foundation Maturity**: Group A database session management, transactional RLS context setting, outbox persistence, R2 storage abstraction, and background worker infrastructure are operational and verified by 59 passing tests.
2. **Authorization Coherence**: Group B `AuthenticatedPrincipal`, sliding session management, token hashing, and permission union provide an ideal anchor for administrative RBAC and staff governance without duplicating authentication.
3. **Execution Plan**: All concrete file paths, schemas, services, endpoints, and test targets (F01–F07) are fully mapped against the physical database schema and governing specifications.

**Verdict: READY FOR WAVE 8 (GROUP F) BLUEPRINTING & IMPLEMENTATION.**
