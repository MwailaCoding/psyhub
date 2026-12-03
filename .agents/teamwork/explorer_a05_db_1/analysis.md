# Technical Database Architecture & RLS Integration Analysis (A05)

**Agent:** `explorer_a05_db_1`  
**Milestone:** M1_A05_Security_RLS_Audit  
**Target Repository:** `c:\Users\Ledisha\Desktop\PsychHub\database`  
**Date:** 2026-11-10  

---

## 1. Executive Summary

This investigation analyzes the physical and logical database implementation in the PsychHub repository to support the A05 Row-Level Security (RLS) and security foundation integration. 

### Key Findings
1. **Single Database Authority**: The database is structured as an independent standalone package `psychhub-db>=0.1.0` in `database/` with 85 authoritative ORM models across 7 domain modules, configured with SQLAlchemy 2.x and native `psycopg 3` C-extensions.
2. **Transaction Management & `SET LOCAL` Injection**: Fully implemented in `database/src/psychhub_db/core/session.py`. Uses `set_config('app.current_user_id', :user_id, true)` which enforces transaction-local scope (`is_local=true`) that auto-reverts on `COMMIT` or `ROLLBACK`. Parameterized queries prevent SQL injection.
3. **Connection Pool Reset Safety**: Fully implemented in `database/src/psychhub_db/core/engine.py` via SQLAlchemy `QueuePool` event listeners (`@event.listens_for(..., "checkin")`). Executes `RESET ALL` and clears custom GUCs in autocommit mode on connection checkin. If sanitization fails, the connection is immediately destroyed (`connection_record.invalidate()`), eliminating pool poisoning.
4. **Existing RLS Implementation & Expected Variables**: Implemented in `database/src/psychhub_db/security/apply_rls.py`. Exactly 5 tables enforce `FORCE ROW LEVEL SECURITY` with `AS RESTRICTIVE` policies (`safeguarding_cases`, `safeguarding_evidence`, `intake_responses`, `consent_records`, `credential_documents`). The expected PostgreSQL session variables are `app.current_user_id`, `app.current_role`, and `app.current_tenant_id`. `request.jwt.claim.sub` is **not** used.
5. **Physical Transactional Outbox Absence (R3)**: There is **no physical `outbox_events` table** in Alembic migration `031e6e8c762e_initial_schema.py` or ORM models. While exhaustively specified in `background_processing_recommendation.md` Submodule 9.2, creating this table requires an authorized database migration under repository boundary rules.

---

## 2. Database Package Inspection & Architectural Structure

### 2.1 Package Overview
- **Package Path**: `database/` (`c:\Users\Ledisha\Desktop\PsychHub\database`)
- **Package Name**: `psychhub-db` (version `0.1.0`, defined in `database/pyproject.toml`)
- **Driver & Dependencies**:
  - `psycopg[binary]>=3.2.0` (psycopg 3 C-extension)
  - `SQLAlchemy>=2.0.30` (SQLAlchemy 2.x)
  - `alembic>=1.13.0`
  - `pydantic>=2.7.0`
- **Windows Platform Hook**: `ensure_windows_libpq()` in `database/src/psychhub_db/core/config.py` (lines 15–35) and `engine.py` (line 19) registers `C:\Program Files\PostgreSQL\18\bin` via `os.add_dll_directory` to support Windows environments natively.

### 2.2 Core Module Breakdown
| Module | File Path | Responsibilities & Public Interfaces |
|---|---|---|
| `base.py` | `database/src/psychhub_db/core/base.py` | `Base(DeclarativeBase)` with deterministic constraint naming (`POSTGRES_NAMING_CONVENTION`), `UUIDPrimaryKeyMixin` (client/server RFC 4122 v4 UUIDs), `TimestampMixin` (TIMESTAMPTZ `created_at`, `updated_at`). |
| `config.py` | `database/src/psychhub_db/core/config.py` | `DatabaseSettings` frozen dataclass reading `PSYCHHUB_DB_*` environment variables; URL generators: `get_sync_url()`, `get_async_url()`, `get_test_url()`, `get_url_for_role()`; singleton getter `get_settings()`. |
| `engine.py` | `database/src/psychhub_db/core/engine.py` | `create_db_engine()`, `get_engine()`, `dispose_engine()`, `register_pool_listeners()` attaching `connect`, `checkin`, and `checkout` pool lifecycle event listeners. |
| `session.py` | `database/src/psychhub_db/core/session.py` | `SessionLocal` factory (`autoflush=False`, `expire_on_commit=False`), `set_transaction_rls_context()`, `transaction_context()`, FastAPI dependencies `get_db()`, `get_rls_db()`. |
| `types.py` | `database/src/psychhub_db/core/types.py` | `StrictNumeric` (rejects binary float, banker's rounding), `CurrencyCode`, `Money` composite, `DateTimeRange` / `make_booking_range` (TSTZRANGE `[)`), `UTCDateTime`. |

### 2.3 Least-Privilege Role Model (`database/src/psychhub_db/security/roles.sql`)
1. **`db_migrator`**: Schema owner, full DDL/DML, owns schema `public`.
2. **`db_app`**: Runtime application role for FastAPI connection pool. Configured with:
   - Permissions: `SELECT, INSERT, UPDATE, DELETE` on all tables; `USAGE, SELECT` on sequences; `EXECUTE` on routines.
   - Security: `NOBYPASSRLS` explicitly enforced (line 33). Cannot bypass Row-Level Security.
3. **`db_reporting`**: Read-only reporting and BI user. `NOBYPASSRLS`. All permissions on 11 sensitive tables (`safeguarding_*`, `intake_*`, `auth_sessions`, `credential_documents`, etc.) explicitly revoked (lines 152–175).
4. **`db_backup`**: Maintenance role for `pg_dump` snapshots with `BYPASSRLS` and `pg_read_all_data`.
5. **`db_test`**: Integration test runner with `CREATEDB` and `GRANT db_app TO db_test`.
6. **Schema Hardening**: `REVOKE CREATE ON SCHEMA public FROM PUBLIC; REVOKE ALL ON SCHEMA public FROM PUBLIC;` (lines 87–88). Default privileges configured for `db_migrator` to grant runtime DML to `db_app`.

---

## 3. Transaction Management & Transaction-Local Variable (`SET LOCAL`) Injection

### 3.1 Transaction Lifecycle & Session Factory
The session factory `SessionLocal` in `database/src/psychhub_db/core/session.py` is instantiated as:
```python
SessionLocal = sessionmaker(
    bind=get_engine(),
    autoflush=False,
    expire_on_commit=False,
    class_=Session,
)
```
- **`autoflush=False`**: Prevents premature flushes prior to domain invariant validation.
- **`expire_on_commit=False`**: Preserves ORM instance attributes in Python memory post-commit, enabling FastAPI response serialization without triggering secondary `DetachedInstanceError` or lazy queries.

### 3.2 Context Scoping & Safe Injection Mechanism
Transaction creation and variable injection are governed by `set_transaction_rls_context` and `transaction_context`:

```python
# database/src/psychhub_db/core/session.py:43-82
def set_transaction_rls_context(
    session: Session,
    user_id: UUID | str | None = None,
    role: str | None = None,
    tenant_id: UUID | str | None = None,
) -> None:
    bind = session.get_bind()
    dialect_name = bind.dialect.name if bind else "postgresql"

    # Only execute set_config on PostgreSQL (or dialects supporting it)
    if dialect_name != "postgresql":
        return

    uid_str = str(user_id) if user_id is not None else ""
    role_str = str(role) if role is not None else ""
    tenant_str = str(tenant_id) if tenant_id is not None else ""

    stmt = text(
        "SELECT "
        "set_config('app.current_user_id', :user_id, true), "
        "set_config('app.current_role', :role, true), "
        "set_config('app.current_tenant_id', :tenant_id, true)"
    )

    session.execute(
        stmt,
        {
            "user_id": uid_str,
            "role": role_str,
            "tenant_id": tenant_str,
        },
    )
```

### 3.3 Security Invariants of the Injection Implementation
1. **Parameterized Bind Parameters**: Bind parameters `:user_id`, `:role`, `:tenant_id` are passed through psycopg's native binary protocol, completely eliminating SQL injection risks associated with string concatenation (e.g. `f"SET LOCAL app.current_user_id = '{user_id}'"`).
2. **Transaction-Local Scope (`is_local = true`)**: The third parameter `true` in `set_config` guarantees that variables exist strictly within the boundaries of the current transaction. When the transaction concludes via `COMMIT` or `ROLLBACK`, PostgreSQL automatically purges the variable values.
3. **Nested Transaction (Savepoint) Support**: Lines 115–120 in `session.py` inspect `current_session.in_transaction()`. If a transaction is already active, `current_session.begin_nested()` creates an internal PostgreSQL `SAVEPOINT`, enabling modular rollback without terminating the outer transaction.
4. **Read-Only Mode Enforcement**: Lines 125–127 execute `SET TRANSACTION READ ONLY;` if `read_only=True`, and line 142 forces a rollback on exit to guarantee zero database mutations.
5. **Automatic Cleanup & Rollback**: Any unhandled exception raised within the `with transaction_context(...)` block triggers automatic rollback via Python context manager exception semantics.

---

## 4. Connection Pool Reset Hooks & Context Leakage Prevention

### 4.1 Connection Pool Architecture
Defined in `database/src/psychhub_db/core/engine.py` (lines 115–142):
- **Pool Class**: `SQLAlchemy QueuePool`
- **Baseline Configuration**:
  - `pool_size`: 10 (configurable via `PSYCHHUB_DB_POOL_SIZE`)
  - `max_overflow`: 20 (max surge connections: 30)
  - `pool_timeout`: 30.0s
  - `pool_recycle`: 1800s (30 minutes)
  - `pool_pre_ping`: `True` (executes test ping to recycle stale or severed TCP sockets)

### 4.2 Pool Lifecycle Event Listeners (`register_pool_listeners`)
In pooled architectures, reusing TCP sockets risks "Connection Pool Poisoning" where Request B inherits session GUCs set by Request A. The engine implements a comprehensive 2-layer defense:

#### Layer 1: Transaction-Local Scoping
`set_config(..., true)` reverts GUCs upon transaction boundary exit.

#### Layer 2: Pool Checkin Sanitization (`@event.listens_for(target_engine.pool, "checkin")`)
Implemented in `database/src/psychhub_db/core/engine.py` (lines 48–89):

```python
@event.listens_for(target_engine.pool, "checkin")
def on_checkin(dbapi_connection: Any, connection_record: Any) -> None:
    try:
        if dbapi_connection is None:
            return

        # 1. Clear any dangling transaction state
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
        logger.warning(
            "Error sanitizing connection on pool checkin; invalidating connection: %s", exc
        )
        # 3. Invalidate connection immediately on error to prevent pool poisoning
        connection_record.invalidate()
```

### 4.3 Invalidation Guarantee
If any failure occurs during `RESET ALL` (e.g. database network disconnect, backend glitch), `connection_record.invalidate()` destroys the physical connection, preventing a polluted socket from ever being re-checked out.

---

## 5. Row-Level Security (RLS) Policies & Expected Session Variables

### 5.1 Tables with Active RLS Policies
RLS DDL is defined in `database/src/psychhub_db/security/apply_rls.py`. Exactly 5 tables are protected with `FORCE ROW LEVEL SECURITY` and `AS RESTRICTIVE` policies:

```sql
ALTER TABLE safeguarding_cases ENABLE ROW LEVEL SECURITY;
ALTER TABLE safeguarding_evidence ENABLE ROW LEVEL SECURITY;
ALTER TABLE intake_responses ENABLE ROW LEVEL SECURITY;
ALTER TABLE consent_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE credential_documents ENABLE ROW LEVEL SECURITY;

ALTER TABLE safeguarding_cases FORCE ROW LEVEL SECURITY;
ALTER TABLE safeguarding_evidence FORCE ROW LEVEL SECURITY;
ALTER TABLE intake_responses FORCE ROW LEVEL SECURITY;
ALTER TABLE consent_records FORCE ROW LEVEL SECURITY;
ALTER TABLE credential_documents FORCE ROW LEVEL SECURITY;
```

### 5.2 Policy Breakdown & Expected Session Variables

| Table Name | Policy Name | Access Condition (Predicate) | Expected Variables |
|---|---|---|---|
| `safeguarding_cases` | `p_safeguarding_cases_access` | - `app.current_role = 'super_admin'`<br/>OR (`app.current_role = 'safeguarding_officer'` AND EXISTS active assignment in `safeguarding_assignments` for `officer_user_id = app.current_user_id::UUID`) | `app.current_role`<br/>`app.current_user_id` |
| `safeguarding_evidence` | `p_safeguarding_evidence_access` | - `app.current_role = 'super_admin'`<br/>OR (`app.current_role = 'safeguarding_officer'` AND EXISTS active assignment on parent case for `officer_user_id = app.current_user_id::UUID`) | `app.current_role`<br/>`app.current_user_id` |
| `intake_responses` | `p_intake_responses_access` | - `app.current_role = 'super_admin'`<br/>OR submitting client (`sub.client_user_id = app.current_user_id::UUID`)<br/>OR active assigned therapist (`pp.user_id = app.current_user_id::UUID` via relationship) | `app.current_role`<br/>`app.current_user_id` |
| `consent_records` | `p_consent_records_access` | - `app.current_role IN ('super_admin', 'compliance_officer')`<br/>OR record owner (`consent_records.user_id = app.current_user_id::UUID`) | `app.current_role`<br/>`app.current_user_id` |
| `credential_documents` | `p_credential_documents_access` | - `app.current_role IN ('super_admin', 'compliance_officer')`<br/>OR document owner (`pp.user_id = app.current_user_id::UUID` via credential profile) | `app.current_role`<br/>`app.current_user_id` |

### 5.3 Expected GUC Variable Taxonomy
1. **`app.current_user_id`**:
   - Represents the authenticated user's RFC 4122 UUID as a string.
   - Evaluated as: `NULLIF(current_setting('app.current_user_id', true), '')::UUID`.
   - If empty string `''` or unauthenticated, evaluates to `NULL` rather than failing UUID syntax parsing.
2. **`app.current_role`**:
   - Represents the active role slug string (e.g. `'super_admin'`, `'safeguarding_officer'`, `'compliance_officer'`, `'client'`, `'professional'`).
   - Evaluated as: `current_setting('app.current_role', true)`.
3. **`app.current_tenant_id`**:
   - Cleared and set alongside user/role, prepared for multi-tenant extensions.
4. **Non-Standard Variables**:
   - **`request.jwt.claim.sub` is NOT present** in the database layer. All PostgreSQL RLS policies strictly evaluate `app.current_user_id`.

### 5.4 Identified Gaps & Missing Policies
1. **Alembic Migration Decoupling**:
   - `apply_rls.py` is an out-of-band Python script. Alembic migration `database/alembic/versions/031e6e8c762e_initial_schema.py` does **not** include RLS DDL or policies. If migrations are run via `alembic upgrade head` without executing `apply_rls.py` (or `manage_db.ps1 setup`), RLS is completely disabled on the target database.
2. **Multi-Role Handling Gap**:
   - Business rule: "One identity may have multiple roles" (`ORIGINAL_REQUEST.md` line 61).
   - Limitation: `apply_rls.py` evaluates single scalar equality: `current_setting('app.current_role', true) = '...'`. If an authenticated user holds multiple roles (e.g. `safeguarding_officer` + `professional`), the backend caller must select and pass the specific active role for the transaction into `set_transaction_rls_context(role=...)`.
3. **Safeguarding Lead Role Discrepancy**:
   - Group F documentation (`docs/specifications/wave1_group_f/06_Safeguarding_Access_and_Escalation_Model.md` lines 145–165, `14_Authorization_Matrix.md` line 120) specifies that `safeguarding_lead` can view all safeguarding cases without requiring an individual assignment.
   - However, in `apply_rls.py` (lines 44–53), only `super_admin` has unassigned access; `safeguarding_officer` requires an explicit row in `safeguarding_assignments`. The role `safeguarding_lead` is omitted from the policy predicate.
4. **Unprotected Sensitive Tables**:
   - `recordings` & `recording_consents`: Contain telehealth audio/video recordings and consent decisions. Currently guarded by `trg_check_recording_consent` for inserts, but have no RLS policy for row reads.
   - `intake_submissions`: Read isolation is enforced on `intake_responses`, but `intake_submissions` itself does not have RLS enabled.
   - `support_tickets` & `ticket_messages`: Have no database-level RLS policies; access isolation relies entirely on application routers.

---

## 6. Physical Transactional Outbox Table Inspection (R3)

### 6.1 Physical Database Schema Verification
An exhaustive inspection was conducted across:
1. `database/alembic/versions/031e6e8c762e_initial_schema.py` (1546 lines, 85 tables)
2. `database/src/psychhub_db/models/` (all 11 domain modules and `__init__.py`)
3. `database/scripts/setup_roles.py` and `database/scripts/init_db.py`

### 6.2 Empirical Finding
**A physical transactional outbox table (`outbox_events`) DOES NOT EXIST in the database schema or Alembic migration history.**

### 6.3 Architectural Specification vs Physical Reality
| Dimension | Architectural Specification (`background_processing_recommendation.md` §9.2) | Physical Implementation in `database/` | Status |
|---|---|---|---|
| Table Name | `outbox_events` | Not present in `031e6e8c762e_initial_schema.py` or ORM models | **GAP** |
| Columns | `id UUID PK`, `event_type VARCHAR(64)`, `routing_queue VARCHAR(32)`, `idempotency_key VARCHAR(128)`, `payload JSONB`, `status VARCHAR(32)`, `retry_count INT`, `max_retries INT`, `last_error TEXT`, `created_at TIMESTAMPTZ`, `scheduled_for TIMESTAMPTZ`, `published_at TIMESTAMPTZ` | N/A | **GAP** |
| Indexes | `ix_outbox_events_pending` on `(scheduled_for, created_at) WHERE status = 'pending'`; `uq_outbox_idempotency_key` on `idempotency_key` | N/A | **GAP** |
| ORM Model | Specified in `shared_contract_catalogue.md` Contract 6 (`publish_transactional`) | No model declared in `psychhub_db.models` | **GAP** |

### 6.4 Governing Constraint & Escalation
Under governing project rules:
- *"The independent database package owns its models and migration history. DO NOT: Duplicate ORM models. Create another Alembic history. Modify schema without authorization. Overwrite Group A shared infrastructure."* (`ORIGINAL_REQUEST.md` lines 205–214).
- *"Transactional outbox verification against physical schema without unapproved table creation. Outbox schema check: inspect physical DB tables for outbox presence, raise or report gap if missing."* (`SCOPE.md` lines 9, 21, 39).

**Architectural Decision**: Downstream agents (A06 background worker, Group B–F domain implementers) **must not attempt unapproved DDL execution or create an ad-hoc outbox table**. The absence of `outbox_events` is documented herein as a formal schema gap. Background event publishing must operate in direct/in-process dispatch mode until an authorized migration adding `outbox_events` is approved for the database package.

---

## 7. Recommended Integration Instructions for A05 / Backend Foundation

1. **FastAPI Route Access Pattern**:
   Routes performing database operations must declare standard synchronous `def` functions to enable AnyIO thread pool dispatch, injecting `db: Session = Depends(get_rls_db)`.
   ```python
   from fastapi import APIRouter, Depends
   from sqlalchemy.orm import Session
   from psychhub_db.core.session import get_rls_db
   from app.core.contracts.auth.v1 import AuthenticatedPrincipal, get_current_principal

   router = APIRouter()

   @router.get("/sensitive-resource/{id}")
   def get_resource(
       id: UUID,
       principal: AuthenticatedPrincipal = Depends(get_current_principal),
       db: Session = Depends(get_rls_db),
   ):
       # Session transaction has SET LOCAL app.current_user_id and app.current_role active
       ...
   ```
2. **Security Context Propagation Adapter**:
   Construct an adapter in the security foundation that extracts `user_id` and active `role` from `AuthenticatedPrincipal` and injects them into `get_rls_db` or `transaction_context`. If a user possesses multiple roles, resolve the single active role matching the route context (e.g. `'safeguarding_officer'`).
3. **Ensure `apply_rls.py` is Run on Target Databases**:
   Ensure test harnesses and CI deployment scripts run `apply_rls(conn_str)` following Alembic migrations, since Alembic does not execute `apply_rls.py`.
