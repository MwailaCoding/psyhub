# Specialist Agent A03 Specification & Architecture Mining Analysis
**Deliverable**: Comprehensive Architectural Analysis & Blueprint Extraction  
**Subject**: Database Integration, Session Lifecycle, Transaction Boundaries, Rollback Helpers, and RLS Coordination  
**Target Agent**: Specialist Agent A03 (Database Integration Specialist)  
**Governing Authority**: PsychHub Phase 6 Wave 1 Group A Architecture  
**Date**: 2026-11-10  

---

## 1. Executive Summary & Authoritative Authority

This analysis establishes the authoritative technical blueprint, shared contracts, interface definitions, and verification criteria for **Specialist Agent A03 (Database Integration)**. 

### Governing Baseline Specifications Mined
1. `docs/specifications/wave1_group_a/database_integration_architecture_diagram.md` (DEL-04)
2. `docs/specifications/wave1_group_a/be_ws01_detailed_engineering_specification.md` (DEL-01)
3. `docs/specifications/wave1_group_a/shared_contract_catalogue.md` (DEL-10)
4. `docs/specifications/wave1_group_a/security_foundation_specification.md` (DEL-08)
5. `docs/specifications/wave1_group_a/api_and_dependency_architecture.md` (DEL-06)
6. `docs/specifications/wave1_group_a/implementation_task_breakdown.md` (DEL-12)
7. `docs/specifications/wave1_group_a/be_ws01_acceptance_criteria.md` (DEL-14)
8. `docs/specifications/wave1_group_a/group_b_f_dependency_and_integration_guide.md` (DEL-11)
9. Authoritative Execution Prompt (`ORIGINAL_REQUEST.md` lines 411–450)
10. Existing canonical database codebase (`database/src/psychhub_db/`)

---

## 2. Exact Responsibilities of Specialist Agent A03

Agent A03 is responsible for integrating the pre-built, production-hardened `psychhub_db` package into the FastAPI backend platform, delivering:
1. **Database Package Interface Inspection & Validation**: Verify `psychhub_db` public interfaces (`core.engine`, `core.session`, `core.config`, `models`), Windows DLL loading hooks, and ensure zero schema modifications or competing abstractions.
2. **Backend Database Session Provider & Request-Scoped Lifecycle**: Construct the FastAPI dependency injection adapters (`get_db`, `get_rls_db`, `get_db_session`, `get_async_db`) guaranteeing safe deterministic session closure in `finally:` blocks.
3. **Transaction Boundaries & Rollback Helpers**: Deliver programmatic Unit of Work management (`transaction_context`), savepoint nesting (`begin_nested()`), read-only enforcement (`SET TRANSACTION READ ONLY;`), and the `@transactional` route/service decorator ensuring automatic rollback on unhandled exceptions.
4. **Row-Level Security (RLS) Coordination with Agent A05**: Wire the `AuthenticatedPrincipal` extracted by A05 into PostgreSQL transaction-local GUC parameters (`app.current_user_id`, `app.current_role`, `app.current_tenant_id`) using `set_config(..., is_local=true)`.
5. **Connection Pool Lifecycle & Sanitization Hooks**: Enforce connection pool checkout/checkin lifecycle event listeners (`on_connect`, `on_checkin`, `on_checkout`) that execute autocommit `RESET ALL` and GUC purges upon checkin, destroying poisoned connections on failure.
6. **Shared Contract Publishing**: Publish `contracts.database.session.v1` (`TransactionContextProtocol`, `DatabaseSessionProviderProtocol`) into `app.core.contracts.v1`.
7. **Domain Developer Integration Documentation**: Document how Groups B through F must consume database sessions, execute outbox operations, and handle PostgreSQL database engine constraint violations (`btree_gist` 23P01, ledger balancing triggers, unique keys).
8. **Automated Verification Suite**: Implement comprehensive pytest test suites validating session lifecycles, transaction boundaries, rollback behavior, read-only mode, pool sanitization, and RLS isolation.

### Non-Negotiable Negative Constraints (Anti-Scope)
- **Zero ORM Model Duplication**: The backend repository MUST NOT declare any `DeclarativeBase` subclasses or copy model definitions. All ORM models are imported directly from `psychhub_db.models.*`.
- **Zero Migration History in Backend**: The backend repository MUST NOT contain `alembic/`, `alembic.ini`, or migration revisions. Migration authority is owned strictly by `database/alembic/`.
- **Zero Runtime DDL**: The FastAPI application runtime user (`db_app`) possesses zero DDL privileges. Application startup (`lifespan`) MUST NEVER execute `Base.metadata.create_all()` or `alembic upgrade head`. Migrations execute strictly out-of-band via CI/CD under the `db_migrator` role.
- **Zero Schema Alterations**: Agent A03 must not modify existing database migrations or schema files.

---

## 3. Database Session Provider & Lifecycle Architecture

### 3.1 Primary Engine & Dialect Selection
- **Dialect**: `postgresql+psycopg://` using native psycopg 3 C-extensions.
- **Concurreny Paradigm**: Synchronous `Session` over thread-safe `QueuePool`.
- **FastAPI Thread Dispatch**: FastAPI path operations performing database operations are declared as synchronous `def` functions. FastAPI offloads them to AnyIO worker threads (`anyio.to_thread.run_sync`). This eliminates async greenlet context switching overhead, async lazy-loading hazards, and memory leaks.

### 3.2 Sessionmaker Configuration
```python
SessionLocal = sessionmaker(
    bind=get_engine(),
    autoflush=False,
    expire_on_commit=False,
    class_=Session,
)
```
- **`autoflush=False`**: Prevents premature flushing of incomplete object state during complex domain entity validations.
- **`expire_on_commit=False`**: Retains entity attributes in memory post-commit, enabling FastAPI response serialization without triggering `DetachedInstanceError` or additional SQL queries.

### 3.3 Connection Pool Sizing & Lifecycle Parameters
| Parameter | Value | Environment Variable | Architectural Rationale |
|---|---|---|---|
| `pool_class` | `QueuePool` | N/A | Thread-safe FIFO connection queue |
| `pool_size` | `10` (or `20` in high load) | `PSYCHHUB_DB_POOL_SIZE` | Persistent open TCP sockets to PostgreSQL |
| `max_overflow` | `20` (or `10`) | `PSYCHHUB_DB_MAX_OVERFLOW` | Maximum surge burst connections under load (Total max = 30) |
| `pool_timeout` | `30.0`s | `PSYCHHUB_DB_POOL_TIMEOUT` | Max wait time before raising `TimeoutError` (maps to HTTP 503) |
| `pool_recycle` | `1800`s (30 min) | `PSYCHHUB_DB_POOL_RECYCLE` | Periodically recycles connections to prevent firewall/LB drops |
| `pool_pre_ping`| `True` | `PSYCHHUB_DB_POOL_PRE_PING` | Executes lightweight `SELECT 1` on checkout to replace dead sockets |

### 3.4 Connection Pool Lifecycle Event Hooks (`engine.py`)
1. **`on_connect(dbapi_connection, connection_record)`**:
   - Executes `SET timezone = 'UTC';` and `SET client_encoding = 'UTF8';`.
2. **`on_checkin(dbapi_connection, connection_record)`**:
   - Clears dangling transactions: `dbapi_connection.rollback()`.
   - Sets `dbapi_connection.autocommit = True`.
   - Executes:
     ```sql
     RESET ALL;
     SELECT set_config('app.current_user_id', '', false),
            set_config('app.current_role', '', false),
            set_config('app.current_tenant_id', '', false);
     ```
   - Restores original `autocommit` state.
   - **Invalidation Fallback**: If an exception occurs during checkin sanitization, `connection_record.invalidate()` destroys the physical connection immediately, preventing connection pool poisoning.
3. **`on_checkout(dbapi_connection, connection_record, connection_proxy)`**:
   - Diagnostic hook logging checkout in debug mode.

---

## 4. Transaction Boundaries, Rollback Helpers & Context Managers

### 4.1 Request-Scoped Dependency Lifecycles
#### `get_db()`: Plain Unscoped Session Generator
```python
def get_db() -> Generator[Session, None, None]:
    """Provides a plain SQLAlchemy session, guaranteeing close on termination."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
```

#### `get_rls_db()`: Scoped Transactional Session Generator
```python
def get_rls_db(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> Generator[Session, None, None]:
    """Yields a transactional session with RLS claims injected and auto-commit/rollback."""
    user_id = principal.id if principal else None
    role = principal.roles[0] if principal and principal.roles else None
    tenant_id = principal.tenant_id if principal else None
    
    with transaction_context(
        user_id=user_id,
        role=role,
        tenant_id=tenant_id,
        session=db
    ) as session:
        yield session
```

### 4.2 Programmatic Unit of Work (`transaction_context`)
```python
@contextmanager
def transaction_context(
    user_id: UUID | str | None = None,
    role: str | None = None,
    tenant_id: UUID | str | None = None,
    session: Session | None = None,
    read_only: bool = False,
    factory: sessionmaker[Session] | None = None,
) -> Generator[Session, None, None]:
    """
    Transactional Unit of Work context manager.
    - If session is None: instantiates session from factory, commits on clean exit, closes in finally.
    - If session already in transaction: creates PostgreSQL SAVEPOINT via begin_nested().
    - Injects transaction-local RLS variables via set_config(..., is_local=true).
    - If read_only=True: executes 'SET TRANSACTION READ ONLY;' and rolls back on exit.
    - Catches unhandled exceptions, logs debug message, rolls back transaction/savepoint, and re-raises.
    """
```

### 4.3 Declarative `@transactional` Decorator
```python
def transactional(read_only: bool = False):
    """
    Decorator for route handlers or service methods enforcing transaction boundaries.
    Automatically commits on clean exit and rolls back on unhandled exceptions.
    """
    def decorator(fn: Callable):
        @wraps(fn)
        def sync_wrapper(*args, **kwargs):
            session = kwargs.get("db") or kwargs.get("session")
            if session is not None and isinstance(session, Session):
                with transaction_context(session=session, read_only=read_only) as tx_session:
                    kwargs["db" if "db" in kwargs else "session"] = tx_session
                    return fn(*args, **kwargs)
            return fn(*args, **kwargs)
        
        @wraps(fn)
        async def async_wrapper(*args, **kwargs):
            session = kwargs.get("db") or kwargs.get("session")
            if session is not None and isinstance(session, Session):
                with transaction_context(session=session, read_only=read_only) as tx_session:
                    kwargs["db" if "db" in kwargs else "session"] = tx_session
                    return await fn(*args, **kwargs)
            return await fn(*args, **kwargs)
            
        return async_wrapper if inspect.iscoroutinefunction(fn) else sync_wrapper
    return decorator
```

### 4.4 PostgreSQL Error Code to Domain Exception Taxonomy
| SQLSTATE | Postgres Exception | System Scenario | Domain Exception | HTTP Response |
|---|---|---|---|---|
| `23P01` | `exclusion_violation` | Overlapping booking slot reservation (`ex_slot_reservations_no_overlap`) | `SlotUnavailableConflictException` | `409 Conflict` |
| `23505` | `unique_violation` | Duplicate payment webhook (`uq_provider_events_provider_event_id`) | `IdempotentDuplicateException` / `ConflictException` | `409 Conflict` (or cached `200 OK`) |
| `P0001` | `raise_exception` | Unbalanced ledger debits != credits (`trg_ledger_transaction_balance`) | `LedgerImbalanceException` | `422 Unprocessable` |
| `P0001` | `raise_exception` | Update/delete on posted ledger entry (`trg_ledger_entry_immutable`) | `ImmutableEntityModificationException` | `403 Forbidden` |
| `P0001` | `raise_exception` | Insert recording without participant consent (`trg_check_recording_consent`) | `ConsentRequiredException` | `403 Forbidden` |
| `23503` | `foreign_key_violation` | Non-existent user, profile, or account reference | `ReferenceIntegrityException` | `404 Not Found` / `422` |
| `23514` | `check_violation` | Negative amount or invalid enum string | `DomainValidationException` | `422 Unprocessable` |
| `40001` | `serialization_failure` | High concurrency transaction conflict | `ConcurrentModificationException` | `409 Conflict` / `503` |
| N/A | `TimeoutError` | All 30 pool connections checked out for >30s | `DatabasePoolExhaustedException` | `503 Service Unavailable` |

---

## 5. RLS Context Propagation Coordination with Specialist Agent A05

### 5.1 Division of Responsibilities
- **Agent A05 (Security Foundation & Principal DI)**:
  - Extracts Bearer token or session cookie from incoming request.
  - Validates token signature, expiration, and revocation status.
  - Resolves `AuthenticatedPrincipal` dataclass/Pydantic model containing:
    * `id: UUID`: User primary key.
    * `email: str`: User email address.
    * `account_status: AccountStatusEnum`: (`active`, `pending_verification`, `suspended`, `deactivated`).
    * `roles: List[str]`: User assigned platform roles.
    * `permissions: Set[str]`: Granular permission flags.
    * `tenant_id: Optional[UUID]`: Multi-tenant organization UUID.
  - Implements route-level RBAC guards: `require_active_principal`, `require_roles`, `require_permissions`.
- **Agent A03 (Database Integration Specialist)**:
  - Implements `get_rls_db`, which consumes `principal: AuthenticatedPrincipal = Depends(get_current_principal)`.
  - Injects RLS claims into the transaction via `set_transaction_rls_context(session, user_id, role, tenant_id)`.
  - Guarantees transaction-local scoping (`is_local=true`) and pool checkin sanitization (`RESET ALL`).

### 5.2 RLS Context Setter Implementation
```python
def set_transaction_rls_context(
    session: Session,
    user_id: UUID | str | None = None,
    role: str | None = None,
    tenant_id: UUID | str | None = None,
) -> None:
    """
    Executes transaction-local configuration setters for Row-Level Security.
    1. Parameterized bind parameters eliminate SQL injection.
    2. is_local=true enforces transaction-local scope (reverts on COMMIT/ROLLBACK).
    3. Handles non-PostgreSQL dialects (e.g. SQLite in unit tests) gracefully.
    """
    bind = session.get_bind()
    dialect_name = bind.dialect.name if bind else "postgresql"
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
    session.execute(stmt, {"user_id": uid_str, "role": role_str, "tenant_id": tenant_str})
```

### 5.3 Protected Tables & RLS Policies
The PostgreSQL schema enforces `FORCE ROW LEVEL SECURITY` across 5 sensitive clinical and governance tables:
1. `safeguarding_cases` & `safeguarding_evidence`: Restrictive policy allows access **strictly** to assigned safeguarding officers in `safeguarding_assignments` matching `app.current_user_id`, or `safeguarding_director`. **General administrators (`platform_admin`), support agents, and superusers without assignment are strictly denied (0 rows).**
2. `intake_responses`: Restrictive policy allows access strictly to the submitting client (`sub.client_user_id == app.current_user_id`), the assigned therapist in an active relationship, or super_admin.
3. `consent_records`: Restrictive policy allows access strictly to the user themselves or compliance_officer / super_admin.
4. `credential_documents`: Restrictive policy allows access strictly to the owning therapist, compliance/verification officers, or super_admin.

---

## 6. Shared Contract Definitions

Contract Identifier: `contracts.database.session.v1` (version `1.0.0`)  
Target Package Location: `app.core.contracts.v1` or `app.core.contracts.database.v1`

```python
"""Contract 1: Database Session & Transaction Access Protocol (v1.0.0)."""
from __future__ import annotations

from contextlib import contextmanager
from typing import AsyncGenerator, Generator, Optional, Protocol, runtime_checkable
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session


@runtime_checkable
class TransactionContextProtocol(Protocol):
    """Protocol for programmatic transaction boundaries supporting RLS."""

    @contextmanager
    def __call__(
        self,
        user_id: Optional[UUID | str] = None,
        role: Optional[str] = None,
        tenant_id: Optional[UUID | str] = None,
        session: Optional[Session] = None,
        read_only: bool = False,
    ) -> Generator[Session, None, None]:
        """Yield an active transactional session with scoped RLS context."""
        ...


@runtime_checkable
class DatabaseSessionProviderProtocol(Protocol):
    """Protocol for FastAPI database session dependencies."""

    def get_db(self) -> Generator[Session, None, None]:
        """Provide a plain session without explicit transaction commit/rollback."""
        ...

    def get_rls_db(
        self,
        user_id: Optional[UUID | str] = None,
        role: Optional[str] = None,
        tenant_id: Optional[UUID | str] = None,
        read_only: bool = False,
    ) -> Generator[Session, None, None]:
        """Provide an atomic transactional session with automatic RLS injection and commit/rollback."""
        ...

    async def get_async_db(self) -> AsyncGenerator[AsyncSession, None]:
        """Provide an asynchronous database session."""
        ...
```

Canonical Public Exports for Group A shared contracts:
- `get_db`: plain session dependency
- `get_rls_db`: RLS transaction-scoped dependency
- `get_db_session`: alias for `get_rls_db` / `get_db` standard dependency
- `transaction_context`: programmatic context manager
- `transactional`: function / route decorator
- `set_transaction_rls_context`: RLS GUC injector function
- `TransactionContextProtocol`: runtime protocol
- `DatabaseSessionProviderProtocol`: runtime protocol

---

## 7. Documentation Requirements for Domain Modules Accessing Database Sessions

Downstream domain developers in Groups B, C, D, E, and F must adhere to the following mandatory standards:

1. **Importing Models**:
   - Always import SQLAlchemy declarative models from `psychhub_db.models.<domain>`.
   - Never declare duplicate models, secondary table definitions, or local Alembic migrations.
2. **Synchronous Endpoint Convention**:
   - Declare FastAPI route handlers accessing database sessions as standard synchronous `def` functions (`def handle_route(db: Session = Depends(get_rls_db)): ...`).
   - FastAPI automatically executes synchronous endpoints in an AnyIO worker thread, preventing event-loop blocking.
3. **Transaction Boundaries & No Manual Commit**:
   - When using `db: Session = Depends(get_rls_db)` or `@transactional()`, the transaction boundary is owned by the dependency or decorator generator.
   - **Do NOT call `db.commit()` inside domain service methods.** Let the generator commit cleanly upon 2xx return.
   - For sub-transactions that need isolated rollback (e.g. attempting a provisional reservation or processing batch items), use `db.begin_nested()` or `with transaction_context(session=db):`.
4. **Read-Only Mode for Queries**:
   - When a service or endpoint only performs data retrieval, use `read_only=True` to activate PostgreSQL `SET TRANSACTION READ ONLY;`, preventing accidental mutation and releasing locks cleanly.
5. **Transactional Outbox Coordination**:
   - When domain events must trigger asynchronous side-effects (e.g. notifications, video transcoding, search indexing), write events into the transactional outbox table in the **exact same transaction**:
     ```python
     await events.emit_in_transaction(db=db, event_name="...", aggregate_id=...)
     ```
6. **Handling Engine Concurrency & Triggers**:
   - Catch and translate expected database errors into standard API errors:
     * Catch `IntegrityError` with `ex_slot_reservations_no_overlap` and raise `APIError.conflict(...)`.
     * Catch `IntegrityError` with `trg_ledger_transaction_balance` and raise `APIError.unprocessable(...)`.
     * Catch `IntegrityError` with `uq_provider_events_provider_event_id` and return cached HTTP 200 OK for idempotency.

---

## 8. Acceptance Criteria & Pytest Verification Requirements

### 8.1 Core Acceptance Invariants (Requirements R2)
- [ ] **AC-R2-01 (Zero Model Duplication)**: Automated AST scan confirms zero `DeclarativeBase` subclasses inside `backend/app/`.
- [ ] **AC-R2-02 (Single Migration History)**: Zero Alembic configuration files or migration revisions inside `backend/app/`.
- [ ] **AC-R2-03 (Out-of-Band Migrations)**: Application lifespan startup contains zero calls to `alembic upgrade` or `create_all()`.
- [ ] **AC-R2-04 (Session Lifecycle Cleanup)**: 100% of checked-out sessions are closed in `finally:` blocks under both clean exit and exceptions.
- [ ] **AC-R2-05 (Transaction Context & Savepoints)**: Unhandled exceptions trigger `session.rollback()`. Nested context calls create PostgreSQL savepoints (`begin_nested()`).
- [ ] **AC-R2-06 (Read-Only Enforcement)**: `read_only=True` executes `SET TRANSACTION READ ONLY;` and forces rollback on exit. Mutations raise error `25006`.
- [ ] **AC-R2-07 (RLS Context Scoping)**: RLS parameters (`app.current_user_id`, `app.current_role`, `app.current_tenant_id`) use `set_config(..., true)` with `is_local=true`. GUCs revert automatically post-transaction.
- [ ] **AC-R2-08 (Pool Sanitization)**: QueuePool `checkin` listener executes autocommit `RESET ALL` and clears custom GUCs. Invalidation occurs on error. Zero context leakage across sequential checkouts.
- [ ] **AC-R2-09 (GiST Exclusion Constraint)**: Overlapping booking attempts trigger PostgreSQL `23P01`, mapped to HTTP 409.
- [ ] **AC-R2-10 (Double-Entry Balancing)**: Ledger postings trigger `trg_ledger_transaction_balance`, aborting unbalanced transactions.
- [ ] **AC-R2-11 (Ledger Immutability)**: Posted entries cannot be updated or deleted due to `trg_ledger_entry_immutable`.

### 8.2 Pytest Verification Suite Execution
- **Existing Suite Verification**:
  ```powershell
  & "c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\python.exe" -m pytest database/tests/unit/test_core_connection.py
  ```
  *Observed Result: 17 passed in 4.24s (100% success).*
- **New Unit & Integration Test Targets for A03**:
  1. `test_backend_database_session_lifecycle`: Verifies `get_db` yields session and closes it cleanly.
  2. `test_backend_database_rls_session_commit_and_rollback`: Verifies `get_rls_db` commits on success and rolls back on exception.
  3. `test_backend_transaction_context_savepoints`: Verifies nested `transaction_context` rolls back to savepoint without aborting outer transaction.
  4. `test_backend_read_only_transaction`: Verifies write operations inside read-only context raise `25006`.
  5. `test_backend_pool_sanitization_challenge`: Concurrently checks out connection, verifies GUCs are cleared upon checkin.
  6. `test_backend_zero_model_duplication`: AST scanner asserting 0 ORM models declared in backend.

---

## 9. Features Discovered & Edge Cases Tables

### Features Discovered
| # | Category | Feature | Description | Inputs | Outputs | Error Behavior | Discovered Via |
|---|----------|---------|-------------|--------|---------|----------------|----------------|
| 1 | Session Provider | `get_db` Dependency | FastAPI generator dependency yielding an unscoped SQLAlchemy `Session` | None | `Generator[Session, None, None]` | Closes session in `finally:` block | `database_integration_architecture_diagram.md` §4.2, `shared_contract_catalogue.md` C1 |
| 2 | Session Provider | `get_rls_db` Dependency | FastAPI generator dependency yielding an RLS-scoped transactional `Session` | `principal: AuthenticatedPrincipal`, `db: Session` | `Generator[Session, None, None]` | Auto-commits on clean return; auto-rolls back on exception | `database_integration_architecture_diagram.md` §4.4, `security_foundation_specification.md` §8.3 |
| 3 | Session Provider | `get_async_db` Dependency | Asynchronous database session generator | None | `AsyncGenerator[AsyncSession, None]` | Closes async session on exit | `shared_contract_catalogue.md` C1 |
| 4 | Transaction Helper | `transaction_context` | Context manager managing Unit of Work, savepoints, read-only mode, and RLS | `user_id, role, tenant_id, session, read_only, factory` | `Generator[Session, None, None]` | Rolls back on exception, releases/rolls back savepoints | `psychhub_db/core/session.py`, `database_integration_architecture_diagram.md` §4.4 |
| 5 | Transaction Helper | `@transactional` Decorator | Declarative function/route decorator managing transaction boundary | `read_only: bool = False` | Wrapped sync or async function | Auto-rolls back on exception | `group_b_f_dependency_and_integration_guide.md` §2, §3, §4 |
| 6 | RLS Coordination | `set_transaction_rls_context` | Executes parameterized `set_config(..., is_local=true)` for RLS | `session, user_id, role, tenant_id` | `None` | Safe parameter binding; ignores non-Postgres | `psychhub_db/core/session.py`, `database_integration_architecture_diagram.md` §4.5 |
| 7 | Pool Sanitization | `on_checkin` Listener | Sanitizes connection state via autocommit `RESET ALL` and GUC reset | `dbapi_connection, connection_record` | `None` | Calls `connection_record.invalidate()` on failure | `psychhub_db/core/engine.py`, `database_integration_architecture_diagram.md` §4.3 |
| 8 | Pool Baseline | `on_connect` Listener | Enforces baseline connection configuration | `dbapi_connection, connection_record` | `None` | Rolls back on failure, logs warning | `psychhub_db/core/engine.py`, `database_integration_architecture_diagram.md` §4.3 |
| 9 | Engine Lifecycle | `create_db_engine` | Creates configured SQLAlchemy Engine with QueuePool and listeners | `url, settings, pool_class, **kwargs` | `Engine` | Throws `OperationalError` / `TimeoutError` | `psychhub_db/core/engine.py` |
| 10| Engine Lifecycle | `dispose_engine` | Closes and drains all connections in singleton engine | None | `None` | Safe idempotent disposal | `psychhub_db/core/engine.py` |
| 11| Config Provider | `DatabaseSettings` | Validated immutable dataclass parsing pool and connection parameters | Environment variables | `DatabaseSettings` | Falls back to defaults | `psychhub_db/core/config.py` |
| 12| OS Compatibility | `ensure_windows_libpq` | Resolves Windows DLL directory for native PostgreSQL `libpq.dll` | Candidate paths | `None` | Catches `OSError` silently | `psychhub_db/__init__.py`, `psychhub_db/core/config.py` |
| 13| Concurrency Guard | `ex_slot_reservations_no_overlap` | GiST exclusion constraint preventing overlapping active bookings | Reservation timestamps | Storage-level constraint | Raises `23P01` exclusion violation -> HTTP 409 | `database_integration_architecture_diagram.md` §4.6 |
| 14| Financial Guard | `trg_ledger_transaction_balance` | Trigger verifying $\sum \text{debits} == \sum \text{credits}$ on post | Journal entry amounts | Storage-level trigger | Raises `P0001` uncatchable exception -> HTTP 422 | `database_integration_architecture_diagram.md` §4.6 |
| 15| Immutability Guard| `trg_ledger_entry_immutable` | Trigger blocking updates/deletions on posted ledger entries | Mutation attempts | Storage-level trigger | Raises `P0001` uncatchable exception -> HTTP 403 | `database_integration_architecture_diagram.md` §4.6 |
| 16| Consent Guard | `trg_check_recording_consent` | Trigger blocking session recording insertion without consent | Recording metadata | Storage-level trigger | Raises `P0001` uncatchable exception -> HTTP 403 | `database_integration_architecture_diagram.md` §4.6 |
| 17| Idempotency Guard | Unique Webhook Index | Unique constraint on `(provider_id, provider_event_id)` | Provider callback payload | Storage-level unique index | Raises `23505` unique violation -> HTTP 200 cached | `database_integration_architecture_diagram.md` §4.6 |
| 18| Shared Contract | `TransactionContextProtocol` | Protocol defining transaction context manager interface | Protocol definition | Typed protocol | Type check enforcement | `shared_contract_catalogue.md` C1 |
| 19| Shared Contract | `DatabaseSessionProviderProtocol`| Protocol defining FastAPI dependency provider interface | Protocol definition | Typed protocol | Type check enforcement | `shared_contract_catalogue.md` C1 |

---

### Edge Cases
| # | Feature | Input | Observed Behavior |
|---|---------|-------|-------------------|
| 1 | `transaction_context` Nested Call | Active session already inside an open transaction passed to `transaction_context` | Recognizes `session.in_transaction() == True`, invokes `session.begin_nested()` to establish a PostgreSQL `SAVEPOINT`. Exception inside savepoint rolls back only the savepoint, leaving root transaction intact. |
| 2 | Read-Only Transaction Mutation | `transaction_context(read_only=True)` with an `INSERT` or `UPDATE` SQL statement | PostgreSQL engine aborts statement with SQLSTATE `25006` (`read_only_sql_transaction`). Upon context exit, unconditionally executes `trans_ctx.rollback()`. |
| 3 | Unauthenticated RLS Query | `set_transaction_rls_context` with `user_id=None` and `role=None` | Sets `app.current_user_id` and `app.current_role` to empty string `""`. In RLS policies using `NULLIF(current_setting(...), '')::UUID`, evaluates to `NULL` rather than failing UUID syntax validation. Default-deny returns 0 rows. |
| 4 | Safeguarding RLS Superadmin Access | `platform_admin` or general support role attempting to query `safeguarding_cases` | Access is strictly blocked. RLS policy requires officer assignment in `safeguarding_assignments` or specific `safeguarding_director` role. Zero superadmin bypass exists; query returns 0 rows. |
| 5 | Connection Pool Checkin Failure | DB connection drops or server terminates while `on_checkin` executes `RESET ALL` | Exception is trapped by `on_checkin` listener; `connection_record.invalidate()` is immediately called, purging the dead or corrupted socket from QueuePool. |
| 6 | QueuePool Exhaustion | 30 concurrent requests checkout all connections, and 31st request waits >30.0s | QueuePool raises `sqlalchemy.exc.TimeoutError`. Backend error handler converts this into HTTP 503 Service Unavailable with `Retry-After: 5`. |
| 7 | Stale/Severed Connection on Checkout | PostgreSQL restarted while connection was idle in pool | `pool_pre_ping=True` detects dropped socket during checkout ping, discards it transparently, and establishes a fresh physical connection without failing caller request. |
| 8 | Double-Booking Slot Collision | Two concurrent requests attempt to reserve overlapping slots for the same therapist | Hardware-level `btree_gist` constraint `ex_slot_reservations_no_overlap` serializes requests: winner commits, loser receives `IntegrityError` (`23P01`), translated to HTTP 409 Conflict (`SLOT_ALREADY_RESERVED`). |
| 9 | Unbalanced Financial Posting | Finance service posts ledger transaction with debits = 1000 KES and credits = 900 KES | Trigger `trg_ledger_transaction_balance` aborts before update, raising exception `P0001` with message `unbalanced`. Rolls back transaction and emits HTTP 422. |
| 10| Double Webhook Receipt | Payment provider re-delivers the same M-Pesa STK callback twice | Unique constraint `(provider_id, provider_event_id)` catches second insert with `23505`. Route handler intercepts collision, queries previous payment outcome, and returns cached HTTP 200 OK. |
| 11| SQLite Dialect in Unit Tests | Running unit tests against in-memory SQLite (`sqlite:///:memory:`) | `set_transaction_rls_context` inspects `bind.dialect.name`, detects `sqlite`, and safely skips `set_config` without raising syntax errors. |
| 12| Non-Ascii DB Password / User | DB credentials containing special characters (`@`, `#`, `/`, `!`) | `DatabaseSettings.get_sync_url()` uses `sqlalchemy.engine.URL.create()`, which URL-encodes special characters (e.g. `%40`, `%23`) safely, preventing connection parse errors. |
