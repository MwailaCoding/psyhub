# A05 Security Context, PostgreSQL RLS Propagation & Audit Hooks

**Specialist Owner:** Agent A05  
**Reporting Lead:** Agent A00 (Foundation Group Lead)  
**Coordinated Interfaces:** A00 (`contracts.auth.principal.v1`, `contracts.events.audit.v1`), A02/A03 (`psychhub_db` Engine, Pool & Session Lifecycle)

---

## 1. Architecture Overview

The PsychHub backend enforces a **Zero-Trust, Default-Deny** security model across both the FastAPI application gateway and the PostgreSQL database layer:

1. **Request-Scoped Security Context (`app/core/security/context.py`)**:
   - Uses Python `contextvars.ContextVar` (`_security_context`) to store the immutable `AuthenticatedPrincipal` for the lifetime of an HTTP request or background task.
   - Guarantees zero global mutable state and zero cross-request identity leakage across concurrent asyncio tasks.
   - Managed automatically via `SecurityContextMiddleware` and `scoped_security_context()`, which reset the context variable in a `finally` block even upon unhandled exceptions.

2. **Route-Level Authorization Guards (`app/core/security/auth.py`)**:
   - `require_active_principal`: Rejects unauthenticated requests (`401 Unauthorized`) and non-active (`suspended`, `deactivated`, `pending_verification`) accounts (`403 Forbidden`).
   - `require_roles(allowed_roles)`: Enforces role-level access control.
   - `require_permissions(required_permissions)`: Enforces granular permission checks.
   - `require_resource_ownership(...)`: Enforces entity-level ownership with optional role overrides.

3. **Transaction-Local PostgreSQL RLS Propagation (`app/core/database/rls.py` & `dependencies.py`)**:
   - Verified against the authoritative `psychhub_db` package (`database/src/psychhub_db/security/apply_rls.py` and `database/src/psychhub_db/core/session.py`).
   - Uses parameterized `SELECT set_config(name, value, true)` (`is_local=true`), scoping identity strictly to the active database transaction:
     - `app.current_user_id`: Caller's UUID string (or `''` when unauthenticated).
     - `app.current_role`: Caller's active role string (or `''` when unauthenticated).
     - `app.current_tenant_id`: Caller's tenant UUID string (or `''` when unauthenticated).
   - Because `is_local=true` is used, PostgreSQL automatically reverts these settings when the transaction ends (`COMMIT` or `ROLLBACK`).

4. **Connection Pool Sanitization (`psychhub_db/core/engine.py`)**:
   - As defense-in-depth, the SQLAlchemy connection pool `checkin` listener executes `rollback()`, `RESET ALL;`, and explicitly clears `app.current_user_id`, `app.current_role`, and `app.current_tenant_id` in autocommit mode before any connection returns to the pool.
   - If sanitization fails for any reason, the physical connection is invalidated (`connection_record.invalidate()`).

5. **Shared Audit Hooks & Redaction (`app/core/audit/service.py` & `hooks.py`)**:
   - Implements `AuditServiceProtocol` (`contracts.events.audit.v1`) persisting directly to `AuditEvent` (`audit_events`) and `SensitiveAccessEvent` (`sensitive_access_events`).
   - Automatically scrubs sensitive keys (`password`, `token`, `secret`, `pin`, `national_id`, `msisdn`, `cvv`, etc.) via `sanitize_audit_metadata()` before serialization.

---

## 2. Verified Database RLS Policy Matrix & Gap Documentation

Per Task 5 and Task 10 (*"Verify the actual RLS context variables defined by the database package before using them"* and *"Document missing or unsupported database policies rather than inventing them"*), below is the verified inventory from `database/src/psychhub_db/security/apply_rls.py`:

### 2.1 Active PostgreSQL RLS Policies in `psychhub_db`

| Table Name | RLS Enabled & Forced | Policy Name | Governing GUC Expression |
|:---|:---:|:---|:---|
| `safeguarding_cases` | Yes (`FORCE`) | `p_safeguarding_cases_access` | `app.current_role = 'super_admin'` OR (`app.current_role = 'safeguarding_officer'` AND active assignment in `safeguarding_assignments` for `app.current_user_id`) |
| `safeguarding_evidence` | Yes (`FORCE`) | `p_safeguarding_evidence_access` | `app.current_role = 'super_admin'` OR (`app.current_role = 'safeguarding_officer'` AND active assignment in `safeguarding_assignments` for `app.current_user_id`) |
| `intake_responses` | Yes (`FORCE`) | `p_intake_responses_access` | `app.current_role = 'super_admin'` OR client owner (`sub.client_user_id = app.current_user_id`) OR active assigned professional |
| `consent_records` | Yes (`FORCE`) | `p_consent_records_access` | `app.current_role IN ('super_admin', 'compliance_officer')` OR `user_id = app.current_user_id` |
| `credential_documents` | Yes (`FORCE`) | `p_credential_documents_access` | `app.current_role IN ('super_admin', 'compliance_officer')` OR owning professional via `professional_credentials` -> `professional_profiles` |

### 2.2 Documented Policy Gaps & Non-RLS Tables

1. **Multi-Tenant GUC (`app.current_tenant_id`)**:
   - `set_transaction_rls_context` and `set_session_rls_context` propagate `app.current_tenant_id` for forward compatibility, but **no physical RLS policies in `apply_rls.py` currently filter on `app.current_tenant_id`**. Multi-tenant corporate portal isolation must not be assumed at the database layer until a formal schema migration is approved.
2. **Domain Tables Outside the 5 RLS-Protected Tables**:
   - Tables in `identity` (`users`, `user_sessions`), `marketplace` (`programmes`, `programme_modules`, `programme_lessons`), `learning` (`programme_enrolments`), `payments`, and `finance` do **not** have PostgreSQL RLS policies enabled in `apply_rls.py`.
   - Access control for these tables relies on application-layer dependencies (`require_active_principal`, `require_roles`, `require_permissions`, `require_resource_ownership`) and explicit query filtering.
3. **`super_admin` Role Naming in `apply_rls.py`**:
   - Note that `apply_rls.py` includes `current_setting('app.current_role', true) = 'super_admin'` in its SQL policies, whereas application governance forbids assigning wildcard `super_admin` roles to regular platform administrators so safeguarding cases remain strictly isolated to `safeguarding_officer`. The application layer never issues `app.current_role = 'super_admin'` for standard admin requests.
