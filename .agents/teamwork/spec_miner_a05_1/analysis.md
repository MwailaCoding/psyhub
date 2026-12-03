# A05 Specification Mining Analysis: Security Context, PostgreSQL RLS Integration, and Audit Hooks

**Document Version:** 1.0.0  
**Author:** spec_miner_a05_1 (Teamwork Specification Miner)  
**Target Milestone:** Wave 1 Group A (Foundation) — Milestone 1 (A05)  
**Governing Authority:** Agent A00 / Chief Architect / ORIGINAL_REQUEST.md  
**Scope Document:** `.agents/teamwork/orchestrator_a05_a06_1/SCOPE.md`  

---

## 1. Executive Summary & Authoritative Specification Sources

This document delivers the comprehensive, verified specification discovery report for **A05: Request-Scoped Security Context, PostgreSQL Row-Level Security (RLS) Integration, and Shared Audit Hooks**, alongside coordination contracts with **A00 (Foundation Group Lead), A02 (Database Architecture), A03 (Session Provider), and A06 (Storage & Background Worker)**.

### Authoritative Specification Sources Examined
1. `ORIGINAL_REQUEST.md`: Governing Blueprint mandates, multi-agent responsibilities, product/business invariants, and database non-duplication rules.
2. `docs/specifications/wave1_group_a/security_foundation_specification.md` (Deliverable 8):
   - Submodule 8.1: HTTP Security Middleware & Perimeter Defense Architecture.
   - Submodule 8.2: Sliding-Window Rate Limiting Interface (`IRateLimiter`).
   - Submodule 8.3: Default-Deny Authorization Design & Multi-Tenant RLS Alignment.
   - Submodule 8.4: Sensitive Data Redaction & Telemetry Sanitization Filter.
3. `docs/specifications/wave1_group_a/shared_contract_catalogue.md` (Deliverable 10, Frozen v1.0.0):
   - Submodule 10.1: Contract 1 — Database Session & Transaction Access Contract (`contracts.database.session.v1`).
   - Submodule 10.2: Contract 2 — Authenticated Principal & Authorization Dependency Interface (`contracts.auth.principal.v1`).
   - Submodule 10.5: Contract 5 — Audit Event Envelope Contract (`contracts.events.audit.v1`).
   - Submodule 10.6: Contract 6 — Domain Event Envelope Contract (`contracts.events.domain.v1`).
   - Submodule 10.7: Contract 7 — Background Job Interface Contract (`contracts.jobs.background.v1`).
   - Submodule 10.8: Contract 8 — Configuration Access Contract (`contracts.config.access.v1`).
4. `docs/specifications/wave1_group_a/be_ws01_detailed_engineering_specification.md` (Deliverable 1):
   - Submodules 1.0, 2.0, 5.0, 6.0, 7.0: Monolith layout, dependency injection graph, database lifecycle, shared audit services.
5. `docs/specifications/wave1_group_a/database_integration_architecture_diagram.md` (Deliverable 4):
   - Submodules 4.1 to 4.6: Package consumption, session lifecycle, connection pool sanitization listeners, RLS GUC injection, database invariants.
6. `docs/specifications/wave1_group_a/be_ws01_acceptance_criteria.md` (Deliverable 14):
   - Submodules 14.1 to 14.3: Acceptance criteria AC-R1-01 to AC-R3-08, AC-R4-01 to AC-R6-06.
7. `docs/specifications/wave1_group_a/group_b_f_dependency_and_integration_guide.md` (Deliverable 11):
   - Cross-group consumption patterns and contract usage recipes.
8. `docs/specifications/wave1_group_a/implementation_task_breakdown.md` (Deliverable 12):
   - Work Packages WP-03, WP-04, WP-08, WP-10, WP-11.
9. Existing Database Package Codebase (`database/`):
   - `src/psychhub_db/core/session.py`: Active `set_transaction_rls_context`, `transaction_context`, `get_db`, `get_rls_db`.
   - `src/psychhub_db/core/engine.py`: `on_connect`, `on_checkin` (`RESET ALL`), `QueuePool` creation.
   - `src/psychhub_db/security/apply_rls.py`: Active RLS policies for `safeguarding_cases`, `safeguarding_evidence`, `intake_responses`, `consent_records`, `credential_documents`.
   - `src/psychhub_db/models/audit/__init__.py`: Declarative ORM models `AuditEvent`, `SensitiveAccessEvent`, `DataRetentionHold`, etc.
   - `tests/security/test_rls_isolation.py`: Existing tests validating RLS behavior.
   - `tests/concurrency/challenge_pool.py`: Existing empirical test harness verifying zero pool leakage under concurrency.

---

## 2. Request-Scoped Security Context

### 2.1 Identity Representation
The authoritative security context representation is the canonical `AuthenticatedPrincipal` Pydantic v2 data model defined in Contract 2 (`contracts.auth.principal.v1`) and Deliverable 8 (§8.3):

```python
class AccountStatusEnum(str, Enum):
    PENDING_VERIFICATION = "pending_verification"
    ACTIVE = "active"
    SUSPENDED = "suspended"
    DEACTIVATED = "deactivated"

class AuthenticatedPrincipal(BaseModel):
    id: UUID
    email: str
    account_status: AccountStatusEnum
    roles: List[str] = Field(default_factory=list)
    permissions: Set[str] = Field(default_factory=set)
    is_email_verified: bool = False
    is_phone_verified: bool = False
    current_session_id: Optional[UUID] = None
    tenant_id: Optional[UUID] = None

    @property
    def is_active(self) -> bool:
        return self.account_status == AccountStatusEnum.ACTIVE

    def has_role(self, role_name: str) -> bool:
        return role_name in self.roles

    def has_permission(self, permission_name: str) -> bool:
        return permission_name in self.permissions or "admin:all" in self.permissions
```

### 2.2 Multi-Role Rules & Invariants
- **Multi-Role Support**: A single user identity may simultaneously possess multiple platform roles (`roles: List[str]`, e.g., `["client", "professional"]`).
- **Separation of Account Status & Professional Privileges**: Account registration or selection of a professional role does NOT automatically grant professional privileges. Professional privileges require separate primary-source verification and authorization lifecycle status.
- **Account Status Separation**: `account_status` (`pending_verification`, `active`, `suspended`, `deactivated`) is distinct from professional authorization status. If `account_status` is not `ACTIVE`, all protected operations are rejected with HTTP 403 `ACCOUNT_SUSPENDED`.
- **Zero Wildcard Superadmin Bypass**: There is NO generic `superuser` or `superadmin` role that bypasses safeguarding case isolation or clinical intake records. Specific operational roles exist (`safeguarding_lead`, `safeguarding_officer`, `compliance_officer`), and safeguarding cases require explicit officer assignment.

### 2.3 Dependency Injection Hierarchy
Authorization dependencies are structured as composable FastAPI callables:
- `get_current_principal`: Extracts Bearer token or session cookie, resolves principal, validates signature, checks revocation, and returns `AuthenticatedPrincipal`.
- `get_optional_principal`: Yields `AuthenticatedPrincipal` if token present and valid; otherwise `None`.
- `require_active_principal()`: Enforces `principal.is_active == True`.
- `require_roles(allowed_roles: List[str])`: Verifies caller holds at least one of the specified roles. Raises HTTP 403 `INSUFFICIENT_PERMISSIONS` on mismatch.
- `require_permissions(required_permissions: List[str])`: Verifies caller holds all required permissions. Raises HTTP 403 on failure.
- `require_resource_ownership(resource_id_param, lookup_callable, override_roles)` / `require_ownership_or_roles(...)`: Enforces that `principal.id` matches the resource owner, or caller possesses an approved override role.

---

## 3. PostgreSQL RLS Context Propagation via Transaction-Local Variables

### 3.1 Exact Mechanism & Transaction-Local Scoping
PostgreSQL Row-Level Security policies evaluate row visibility dynamically via Grand Unified Configuration (GUC) variables:
1. `app.current_user_id`: UUID of the authenticated actor.
2. `app.current_role`: Primary active role string (e.g. `client`, `safeguarding_officer`, `compliance_officer`, `super_admin`).
3. `app.current_tenant_id`: Corporate tenant UUID for multi-tenant wellness portals.

Context injection is executed via parameterized PostgreSQL `set_config`:
```sql
SELECT set_config('app.current_user_id', :user_id, true),
       set_config('app.current_role', :role, true),
       set_config('app.current_tenant_id', :tenant_id, true);
```

### 3.2 Key Technical Invariants
1. **`is_local = true`**: The third argument MUST be `true`. This instructs PostgreSQL to scope the parameter strictly to the current transaction. When the transaction commits or rolls back, PostgreSQL automatically reverts the variables to their prior state (or discards them).
2. **Parameterized Bindings**: All values MUST be bound via query parameters (`:user_id`, `:role`, `:tenant_id`). String interpolation (f-strings or `%` formatting) is strictly forbidden to eliminate SQL injection vulnerabilities.
3. **Empty String Handling**: If `user_id` or `tenant_id` is `None`, an empty string `""` is passed to `set_config`. 
4. **Safe Casting in Policies**: PostgreSQL RLS policies evaluate `NULLIF(current_setting('app.current_user_id', true), '')::UUID`.
   - The second argument `true` in `current_setting('...', true)` prevents PostgreSQL from throwing an error if the GUC is unset, returning `NULL` instead.
   - `NULLIF(..., '')` converts the empty string to `NULL`, preventing invalid UUID syntax exceptions.
5. **No Superuser / Table Owner Bypass (`FORCE ROW LEVEL SECURITY`)**: All sensitive tables declare `ALTER TABLE ... FORCE ROW LEVEL SECURITY`. Even table owners and application connection roles (`db_app`) cannot bypass RLS (`NOBYPASSRLS`).

### 3.3 Protected Entities & Authoritative Policy Matrix
The physical schema implements RESTRICTIVE RLS policies on 5 critical tables (`database/src/psychhub_db/security/apply_rls.py`):

| Table | Policy Name | Access Condition | Notes |
|---|---|---|---|
| `safeguarding_cases` | `p_safeguarding_cases_access` | `app.current_role = 'super_admin' OR (app.current_role = 'safeguarding_officer' AND EXISTS (SELECT 1 FROM safeguarding_assignments sa WHERE sa.case_id = id AND sa.officer_user_id = app.current_user_id::UUID AND sa.is_active = TRUE))` | Platform admin and general support are strictly blocked. |
| `safeguarding_evidence` | `p_safeguarding_evidence_access` | Same as `safeguarding_cases`, linked by `case_id`. | Strictly assigned officers only. |
| `intake_responses` | `p_intake_responses_access` | `app.current_role = 'super_admin' OR EXISTS (SELECT 1 FROM intake_submissions sub WHERE sub.id = submission_id AND (sub.client_user_id = app.current_user_id::UUID OR EXISTS (SELECT 1 FROM client_professional_relationships rel JOIN professional_profiles pp ON pp.id = rel.professional_profile_id WHERE rel.id = sub.relationship_id AND pp.user_id = app.current_user_id::UUID AND rel.status = 'active')))` | Client who submitted, or assigned active practitioner. Unrelated therapists receive 0 rows. |
| `consent_records` | `p_consent_records_access` | `app.current_role IN ('super_admin', 'compliance_officer') OR user_id = app.current_user_id::UUID` | The consenting user, compliance officer, or super_admin. |
| `credential_documents` | `p_credential_documents_access` | `app.current_role IN ('super_admin', 'compliance_officer') OR EXISTS (SELECT 1 FROM professional_credentials pc JOIN professional_profiles pp ON pp.id = pc.professional_profile_id WHERE pc.id = credential_id AND pp.user_id = app.current_user_id::UUID)` | Owning professional or compliance/verification officer. |

---

## 4. Connection Pool Reset Safety & Cross-Request Identity Leakage Prevention

### 4.1 Threat Model
In high-throughput FastAPI modular monoliths, physical database connections are held in a shared `QueuePool` (default `pool_size=10/20`, `max_overflow=20`, `pool_recycle=1800s`). If Request A sets `app.current_user_id = 'User-A'`, finishes, and returns the physical socket to the pool, Request B might checkout that same socket. If Request B is unauthenticated or forgets to set context, it would inherit Request A's identity and privileges—causing catastrophic data leakage.

### 4.2 Two-Layer Defense Architecture
The system employs an impenetrable two-layer defense-in-depth model:

1. **Layer 1: Transaction-Local Scoping (`is_local=true`)**:
   - `set_config('...', ..., true)` is bound to the transaction lifecycle.
   - When the transaction terminates (`COMMIT` or `ROLLBACK`), PostgreSQL automatically reverts all GUCs.

2. **Layer 2: Pool Checkin Sanitization Hook (`on_checkin`)**:
   - Registered on the SQLAlchemy connection pool (`database/src/psychhub_db/core/engine.py:48-89`).
   - Executes deterministically on every connection return before the connection becomes available to another thread:
     ```python
     @event.listens_for(target_engine.pool, "checkin")
     def on_checkin(dbapi_connection: Any, connection_record: Any) -> None:
         try:
             if dbapi_connection is None:
                 return
             # 1. Roll back any uncommitted/dangling transaction
             if hasattr(dbapi_connection, "rollback"):
                 dbapi_connection.rollback()
             # 2. Execute RESET ALL and clear custom GUCs in autocommit mode
             if hasattr(dbapi_connection, "autocommit"):
                 orig_autocommit = dbapi_connection.autocommit
                 dbapi_connection.autocommit = True
                 try:
                     with dbapi_connection.cursor() as cursor:
                         cursor.execute(
                             "RESET ALL; "
                             "SELECT set_config('app.current_user_id', '', false), "
                             "       set_config('app.current_role', '', false), "
                             "       set_config('app.current_tenant_id', '', false);"
                         )
                 finally:
                     dbapi_connection.autocommit = orig_autocommit
             else:
                 with dbapi_connection.cursor() as cursor:
                     cursor.execute("RESET ALL;")
                 if hasattr(dbapi_connection, "rollback"):
                     dbapi_connection.rollback()
         except Exception as exc:
             # Invalidate the connection to prevent pool poisoning
             connection_record.invalidate()
     ```
   - **Invalidation Guarantee**: If any failure occurs during sanitization, `connection_record.invalidate()` immediately closes and discards the physical socket.
3. **Layer 3: Checkout Ping (`pool_pre_ping=True`)**:
   - Verifies socket liveness (`SELECT 1`) on checkout; transparently drops stale or terminated connections.

---

## 5. Default-Deny Policy & Missing Context Invariants

### 5.1 Route-Level Default-Deny
- **Rule**: Every API endpoint under `/api/v1` requires authentication by default unless explicitly decorated with `@public_route`.
- **Architectural CI Linter**: Pytest test suite (`app/tests/security/test_default_deny.py` / Deliverable 8 §8.3) introspects all mounted routes via the FastAPI AST/route table:
  - If a route does NOT declare `Depends(get_current_principal)` (or a derivative guard) and is NOT annotated `@public_route`, the CI build is rejected with failure code `UNPROTECTED_ROUTE_DETECTED`.

### 5.2 API Error Responses for Missing/Invalid Context
- **Unauthenticated (Missing or Expired Token)**: Returns HTTP 401 Unauthorized with header `WWW-Authenticate: Bearer` and RFC 7807 `ErrorResponse`.
- **Account Suspended**: Returns HTTP 403 Forbidden with `error_code: "ACCOUNT_SUSPENDED"`.
- **Insufficient Role/Permission**: Returns HTTP 403 Forbidden with `error_code: "INSUFFICIENT_PERMISSIONS"`.
- **Safeguarding Case Denial**: If an unauthorized principal attempts to query `/safeguarding/cases/{id}`, the API returns HTTP 404 Not Found (rather than 403) to prevent information enumeration regarding whether a sensitive safeguarding case exists.

### 5.3 Database-Level Default-Deny
- If a database query executes without RLS context (e.g. unauthenticated session `get_db()`), `app.current_user_id` and `app.current_role` evaluate to `NULL` / `""`.
- The RLS policies evaluate `USING (...)`:
  - `current_setting('app.current_role', true) = 'super_admin'` -> `FALSE`
  - `EXISTS (...)` checking `app.current_user_id::UUID` -> `FALSE`
- Result: **0 rows returned** (empty result set). No data is leaked, and no database crash occurs.

---

## 6. Shared Audit Hooks for Sensitive Operations & Sanitization

### 6.1 Audit Data Models
Mapped directly to the database models in `database/src/psychhub_db/models/audit/__init__.py`:

1. **`AuditEvent` (`audit_events` table)**:
   - Captures administrative, authentication, and transactional state changes.
   - Fields:
     - `id: UUID` (primary key, default uuid4)
     - `event_type: str(64)` (hierarchical dot-notated, e.g. `auth.login.success`, `credential.verification.approved`, `payment.payout.initiated`)
     - `actor_user_id: Optional[UUID]` (foreign key to `users.id`, nullable for system actions)
     - `actor_role: str(64)`
     - `action: str(64)` (`CREATE`, `UPDATE`, `DELETE`, `EXECUTE`)
     - `resource_type: str(64)` (target model name)
     - `resource_id: str(128)`
     - `outcome: str(16)` (CHECK `outcome IN ('success', 'failure', 'denied', 'error')`)
     - `correlation_id: UUID` (propagated from HTTP `X-Correlation-ID`)
     - `ip_address: str(45)`
     - `user_agent: Optional[str]`
     - `metadata_json: Optional[str]` (JSON-serialized metadata dictionary)
     - `created_at: DateTime(timezone=True)` (default UTC)

2. **`SensitiveAccessEvent` (`sensitive_access_events` table)**:
   - Captures read and download access to clinical notes, safeguarding evidence, and session recordings.
   - Fields:
     - `id: UUID` (primary key)
     - `accessor_user_id: UUID` (foreign key to `users.id`, non-nullable)
     - `accessor_role: str(64)`
     - `target_data_domain: str(32)` (CHECK `IN ('safeguarding', 'intake', 'recording', 'credential_document')`)
     - `target_record_id: UUID`
     - `access_reason: str` (mandatory explanation, minimum length 10 characters)
     - `action_type: str(32)` (CHECK `IN ('read', 'download', 'export', 'delete')`)
     - `ip_address: str(45)`
     - `accessed_at: DateTime(timezone=True)`

### 6.2 Audit Service Interface (`AuditServiceProtocol` / `IAuditLogger`)
Defined in Contract 5 (`contracts.events.audit.v1`):
```python
@runtime_checkable
class AuditServiceProtocol(Protocol):
    async def log_audit_event(self, envelope: AuditEventEnvelope) -> None:
        """Record standard audit event."""
        ...

    async def log_sensitive_access(self, envelope: SensitiveAccessEventEnvelope) -> None:
        """Record sensitive data access event."""
        ...
```

### 6.3 Audit Invariants
1. **Append-Only Immutability**: PostgreSQL triggers prohibit `UPDATE` and `DELETE` on `audit_events` and `sensitive_access_events`.
2. **Transactional Durability for Sensitive Mutations**: Critical operational events (credential approvals, payout authorizations, safeguarding status changes) must write their audit record within the same database transaction. If the audit write fails, the enclosing transaction MUST abort.
3. **Mandatory Access Reason**: Accessing safeguarding evidence or clinical intake without a valid `access_reason` (min 10 characters) is rejected with validation error.

### 6.4 Sanitization & Redaction Engine
Per Deliverable 8 (§8.4) and Deliverable 10 (§10.5), sensitive data must be scrubbed before hitting audit tables, structured JSON logs, Sentry, or observability collectors:
- **Sensitive Key Blocklist (24 keys)**: `password`, `password_hash`, `old_password`, `new_password`, `confirm_password`, `token`, `access_token`, `refresh_token`, `verification_token`, `reset_token`, `session_token`, `session_token_hash`, `secret`, `app_secret_key`, `api_key`, `authorization`, `cookie`, `set-cookie`, `mpesa_passkey`, `mpesa_consumer_secret`, `national_id`, `id_number`, `card_number`, `cvv`, `intake_response`, `clinical_notes`, `personal_statement`.
- **Compiled Regex Filters**:
  - Kenyan National IDs: `\b\d{7,9}\b`
  - Kenyan Mobile Numbers: `(?:\+254|0)?(7\d{8}|1\d{8})` -> `+254\1_REDACTED`
  - JWT Tokens: `ey[A-Za-z0-9-_=]+\.[A-Za-z0-9-_=]+\.?[A-Za-z0-9-_.+/=]*`
  - Bearer Headers: `Bearer\s+[A-Za-z0-9\-_\.=]+` -> `Bearer ***REDACTED***`
  - Credit Cards: `\b(?:\d{4}[ -]?){3}\d{4}\b` -> `***REDACTED***`
- **Clinical Privacy Invariant**: Clinical intake responses, personal statements, psychotherapy notes, and passwords MUST NEVER appear in `metadata_json` or log records.

---

## 7. Coordination Interfaces (A00, A02, A03, A06)

### 7.1 Coordination with A00 (Foundation Group Lead / Domain Architect)
- **Modular Monolith Layout**: Implementation strictly respects `backend/app/{core, api, modules, shared}/`.
- **Single Database Authority**: Consumes `psychhub_db` without duplicating ORM models or creating secondary Alembic migrations.
- **Contract Freezing**: All shared contracts are frozen at `v1.0.0` in `app.core.contracts.v1`.

### 7.2 Coordination with A02 (Database Architecture & Invariants)
- **Package Singularity**: Consumes `database/src/psychhub_db`.
- **Synchronous QueuePool Execution**: Synchronous SQLAlchemy 2.x `Session` with psycopg 3 C-extensions, dispatched via AnyIO threadpool in FastAPI `def` routes.
- **Hardware Invariants Preserved**:
  - GiST exclusion constraint `ex_slot_reservations_no_overlap` (`23P01` -> HTTP 409).
  - Double-entry ledger balancing trigger `trg_ledger_transaction_balance` (imbalance -> HTTP 422).
  - Immutability trigger `trg_ledger_entry_immutable` (edit -> HTTP 403).

### 7.3 Coordination with A03 (Database Session Provider & Transaction Boundary)
- **Session Lifecycle**: `get_db()` and `get_rls_db()`.
- **Transaction Context Manager**: `transaction_context(user_id, role, tenant_id, session, read_only)`.
  - When `session` is provided: automatically executes `begin_nested()` for savepoint isolation.
  - When `read_only=True`: executes `SET TRANSACTION READ ONLY;` and forces rollback on exit.
  - On unhandled exception: triggers automatic rollback.
  - On clean exit: triggers automatic commit.

### 7.4 Coordination with A06 (Storage, Background Worker & Transactional Outbox)
- **Cloudflare R2 Storage**:
  - `StorageProviderProtocol` / `IStorageProvider`: Presigned PUT/GET URLs. Zero binary blobs stored in PostgreSQL.
  - Presigned URL TTLs: Safeguarding = 300s (5 min), Clinical = 600s (10 min), Credentials/Recordings = 900s (15 min), Public = 24h.
- **Background Worker**:
  - `BackgroundJobServiceProtocol`: ARQ async Redis queue, deterministic `job_id` deduplication, exponential retry backoff, dead-letter queue.
- **Transactional Outbox Schema Inspection Finding**:
  - *Authoritative Finding*: An exhaustive inspection of `database/src/psychhub_db/models/` and `database/alembic/versions/` confirms that **NO `outbox_events` table physically exists** in the current database schema.
  - *Governance Rule*: Group A is strictly prohibited from modifying database migrations or schema files without explicit approval.
  - *Action*: Report this schema gap to A00 and Orchestrator. Outbox publishing must provide an abstraction or mock/in-memory relay that can safely fall back or report the gap without creating unauthorized physical tables.

---

## 8. Features Discovered Table

| # | Category | Feature | Description | Inputs | Outputs | Error Behavior | Discovered Via |
|---|----------|---------|-------------|--------|---------|----------------|----------------|
| 1 | Security Context | `AuthenticatedPrincipal` | Canonical Pydantic v2 user context container | Token claims: `id`, `email`, `status`, `roles`, `permissions`, `session_id`, `tenant_id` | Validated `AuthenticatedPrincipal` instance | Validation error if required fields invalid | Contract 2 / Deliverable 8 §8.3 |
| 2 | Authorization | `require_roles` | FastAPI dependency enforcing caller role membership | `allowed_roles: List[str]` | Callable yielding `AuthenticatedPrincipal` | HTTP 403 `INSUFFICIENT_PERMISSIONS` on mismatch | Contract 2 / Deliverable 1 §5.0 |
| 3 | Authorization | `require_permissions` | FastAPI dependency enforcing all required permissions | `required_permissions: List[str]` | Callable yielding `AuthenticatedPrincipal` | HTTP 403 `INSUFFICIENT_PERMISSIONS` if missing | Contract 2 / Deliverable 8 §8.3 |
| 4 | Authorization | `require_active_principal` | FastAPI dependency verifying account is ACTIVE | `AuthenticatedPrincipal` | `AuthenticatedPrincipal` | HTTP 403 `ACCOUNT_SUSPENDED` if suspended/deactivated | Contract 2 / Deliverable 8 §8.3 |
| 5 | Authorization | `require_resource_ownership` | Enforces principal owns target entity or holds override role | `resource_id_param`, `lookup_callable`, `override_roles` | `AuthenticatedPrincipal` | HTTP 403 Forbidden on ownership failure | Contract 2 / Deliverable 8 §8.3 |
| 6 | Database RLS | `set_transaction_rls_context` | Injects transaction-local GUCs (`is_local=true`) | `session`, `user_id`, `role`, `tenant_id` | None (executes `set_config`) | None (ignored on non-PostgreSQL) | Deliverable 4 §4.5 / `psychhub_db.core.session` |
| 7 | Database RLS | Restrictive Safeguarding RLS | PostgreSQL RLS policy restricting safeguarding case access | SQL query evaluated in PostgreSQL | Filtered rows | Returns 0 rows if unauthorized | Deliverable 8 §8.3 / `apply_rls.py` |
| 8 | Database RLS | Clinical Intake RLS | Policy restricting intake responses to client & assigned therapist | SQL query evaluated in PostgreSQL | Scoped rows | Returns 0 rows for unrelated practitioners | Deliverable 4 §4.5 / `apply_rls.py` |
| 9 | Database RLS | Credential Documents RLS | Policy restricting documents to owner & verification officers | SQL query evaluated in PostgreSQL | Scoped rows | Returns 0 rows for unauthorized users | Deliverable 4 §4.5 / `apply_rls.py` |
| 10 | Pool Safety | Pool Checkin Sanitization (`on_checkin`) | Event listener executing `RESET ALL` and clearing GUCs in autocommit mode | `dbapi_connection`, `connection_record` | Clean connection in pool | Calls `connection_record.invalidate()` on error | Deliverable 4 §4.3 / `psychhub_db.core.engine` |
| 11 | Pool Safety | Baseline Connect Listener (`on_connect`) | Sets UTC timezone and UTF-8 client encoding | `dbapi_connection`, `connection_record` | Configured connection | Logs warning; rolls back | Deliverable 4 §4.3 / `psychhub_db.core.engine` |
| 12 | Pool Safety | Pool Pre-Ping | Verifies physical connection liveness on checkout | Ping query (`SELECT 1`) | Active connection | Drops dead socket and reconnects | Deliverable 4 §4.3 / `DatabaseSettings` |
| 13 | Session Lifecycle | `get_rls_db` | Dependency yielding atomic transactional RLS session | `user_id`, `role`, `tenant_id` | Active `Session` inside open transaction | Commits on clean exit; rolls back on exception | Contract 1 / Deliverable 1 §6.0 |
| 14 | Session Lifecycle | `transaction_context` | Context manager managing root transactions, savepoints, read-only | `user_id`, `role`, `tenant_id`, `session`, `read_only` | Active `Session` | Rollback on exception; savepoint rollback on nested exception | Deliverable 4 §4.4 / `psychhub_db.core.session` |
| 15 | Session Lifecycle | Read-Only Transaction | Enforces `SET TRANSACTION READ ONLY;` and forces rollback | `read_only=True` | Active read-only `Session` | Write attempt raises PostgreSQL error `25006` | Deliverable 4 §4.4 / Contract 1 |
| 16 | Audit Hooks | `AuditEventEnvelope` | Standard tamper-evident audit record mapping to `audit_events` | `event_type`, `actor_id`, `role`, `action`, `resource`, `outcome`, `metadata` | Validated `AuditEventEnvelope` | Validation error if required attributes missing | Contract 5 / Deliverable 1 §7.0 |
| 17 | Audit Hooks | `SensitiveAccessEventEnvelope` | Access log for clinical/safeguarding records | `accessor_id`, `role`, `domain`, `record_id`, `reason`, `action_type` | Validated envelope | Rejects empty reason or reason < 10 chars | Contract 5 / `psychhub_db.models.audit` |
| 18 | Audit Hooks | `AuditServiceProtocol` | Interface for logging audit and sensitive access events | `AuditEventEnvelope` or `SensitiveAccessEventEnvelope` | None (`async def`) | Aborts transaction on critical mutation audit write failure | Contract 5 / Deliverable 10 §10.5 |
| 19 | Data Hygiene | `SensitiveDataRedactor` | Recursive data sanitizer masking 24 blocklist keys and PII regex | Dict, list, or string | Sanitized copy with `***REDACTED***` | Gracefully catches un-serializable objects | Deliverable 8 §8.4 / Deliverable 12 (WP-08) |
| 20 | Telemetry | Correlation ID Middleware | Injects and propagates `X-Correlation-ID` header | Incoming HTTP headers | `X-Correlation-ID` attached to context & response | Generates new UUID v4 if missing | Deliverable 1 §4.0 / Deliverable 12 (WP-08) |
| 21 | Perimeter | Security Headers Middleware | Injects HSTS, CSP, X-Frame-Options: DENY, nosniff, Referrer-Policy | HTTP response | Response with 7 security headers | Logs error if header mutation fails | Deliverable 8 §8.1 / Deliverable 12 (WP-10) |
| 22 | Perimeter | Sliding Window Rate Limiter | Redis sorted-set token bucket rate limiting across 4 tiers | Client IP / Principal ID / Route key | RateLimitResult (allowed, remaining, reset, retry_after) | HTTP 429 Too Many Requests with `Retry-After` | Deliverable 8 §8.2 / Deliverable 12 (WP-10) |
| 23 | Governance | Route Security Linter (Default-Deny) | Automated AST scanner auditing all routes for auth dependencies | FastAPI application route table | Audit report | Rejects CI build if unprotected route found | Deliverable 8 §8.3 / Deliverable 12 (WP-10) |
| 24 | Storage (A06) | `StorageProviderProtocol` | Cloudflare R2 private S3-compatible storage abstraction | Presigned upload/download requests | Presigned URLs and metadata | Rejects invalid MIME types or excessive size | Contract 4 / Deliverable 10 §10.4 |
| 25 | Worker (A06) | `BackgroundJobServiceProtocol` | ARQ async Redis background task dispatcher | `JobSubmission` with `job_id` idempotency key | Task ID | Exhausted retries move to dead-letter queue | Contract 7 / Deliverable 10 §10.7 |

---

## 9. Edge Cases

| # | Feature | Input | Observed / Specified Behavior |
|---|---------|-------|-------------------------------|
| 1 | Database RLS Context | `user_id = None`, `role = None` passed to `set_transaction_rls_context` | String conversion produces empty strings `""`. Parameterized query passes `""` to `set_config`. RLS evaluates `NULLIF('', '')::UUID` -> `NULL`. Zero rows returned by default. |
| 2 | Pool Connection Reuse | Transaction A sets user `U1` with `is_local=true` and commits; Transaction B checks out the same physical socket without setting user | PostgreSQL auto-reverts GUC on commit. `on_checkin` executes `RESET ALL` and clears `app.*`. Subsequent `SELECT current_setting('app.current_user_id', true)` returns empty string `""` or `NULL`. Zero context leakage. |
| 3 | Read-Only Transaction | Inside `transaction_context(read_only=True)`, route executes `db.execute(text("INSERT INTO ..."))` | PostgreSQL rejects statement with error `25006: transaction is read-only`. Context manager catches exception, rolls back transaction, and re-raises. Zero data mutation. |
| 4 | Nested Savepoint Failure | Root transaction inserts Row A; inner `transaction_context(session=root_session)` attempts invalid write and raises exception | Inner block invokes `session.begin_nested()`. On exception, savepoint rolls back Row B. Root transaction catches exception, continues, and commits Row A cleanly. |
| 5 | Safeguarding Access by General Admin | Principal with role `platform_admin` queries `/safeguarding/cases/{id}` | Route-level guard checks role `safeguarding_officer` / committee membership; if bypassed to database, RLS policy evaluates to `FALSE` (admin not in assigned officers). Query returns 0 rows; API responds with 404 Not Found to prevent case existence enumeration. |
| 6 | Sensitive Data in Audit Payload | Domain caller passes `metadata_json={"password": "secret", "national_id": "12345678", "phone": "+254712345678"}` to audit logger | `SensitiveDataRedactor` intercepts dictionary, matches keys against `SENSITIVE_KEYS` and compiled regex, replacing sensitive values with `***REDACTED***` and `+254712345678_REDACTED` before database insert or log emission. |
| 7 | Audit Logger Write Failure | Database connection glitch occurs while inserting into `audit_events` during payment settlement | Audit write failure raises exception bubbling into the enclosing `transaction_context`. The transaction rolls back atomically, ensuring no un-audited state mutation persists. |
| 8 | Transactional Outbox Table Missing | Outbox poller or consumer queries `outbox_events` table in physical schema | Physical database inspection confirms `outbox_events` table does NOT exist in schema. Outbox service must detect missing table and log clear architectural gap report rather than crashing startup or executing unauthorized DDL. |
| 9 | Pool Checkin Sanitization Failure | Database connection terminates or drops TCP socket during `on_checkin` execution of `RESET ALL` | `try ... except` in `on_checkin` catches `Exception` and executes `connection_record.invalidate()`, destroying the corrupted socket and preventing pool poisoning. |
| 10 | Suspended Account Calling Protected Route | User with `account_status == "suspended"` supplies valid JWT signature | `require_active_principal` checks `principal.is_active` (`account_status == ACTIVE`). Evaluates to `False`, immediately raising HTTP 403 Forbidden with error code `ACCOUNT_SUSPENDED`. |

---

## 10. Verification Command Matrix

Independent verification commands for reproducing and confirming these findings:

```powershell
# 1. Verify existence of RLS policies and apply_rls implementation
Select-String -Path "database\src\psychhub_db\security\apply_rls.py" -Pattern "CREATE POLICY"

# 2. Verify pool checkin sanitization listener in engine.py
Select-String -Path "database\src\psychhub_db\core\engine.py" -Pattern "RESET ALL"

# 3. Verify RLS context setter in session.py
Select-String -Path "database\src\psychhub_db\core\session.py" -Pattern "set_config"

# 4. Verify absence of outbox table in models
Get-ChildItem -Path "database\src\psychhub_db\models" -Recurse -Filter "*.py" | Select-String -Pattern "outbox_events"

# 5. Run existing RLS isolation unit test suite
pytest database\tests\security\test_rls_isolation.py -v

# 6. Verify Deliverable 8 Security Foundation Specification submodules
Select-String -Path "docs\specifications\wave1_group_a\security_foundation_specification.md" -Pattern "## Submodule"

# 7. Verify Deliverable 10 Shared Contract Catalogue contracts
Select-String -Path "docs\specifications\wave1_group_a\shared_contract_catalogue.md" -Pattern "## Submodule 10."
```

---
*End of Analysis Report.*
