# PsychHub Phase 6 Wave 1 Group A: Database Integration & Transaction Architecture Specification

**Document Identifier:** `SPEC-BE-WS01-DEL-04`  
**Document Version:** `1.0.0`  
**Classification:** Internal Technical Architecture Specification  
**Governing Workstreams:** BE-WS01 (Foundation Architecture), BE-WS13 (Foundation Infrastructure)  
**Authoring Agents:** Agent A02 (Database Integration & Transaction Architecture), Agent A00 (Foundation Architect)  
**Target Consumers:** Group A Core, Group B (Identity & Access), Group C (Marketplace & Learning), Group D (Engagements & Bookings), Group E (Finance & Payments), Group F (Administration, Operations & Governance)  
**Canonical Package:** `psychhub-db>=0.1.0` (`c:\Users\Ledisha\Desktop\PsychHub\database`)  
**Status:** Approved Engineering Specification  

---

## Executive Summary & System-Wide Topology

This specification establishes the authoritative database integration and transaction architecture for the PsychHub backend platform. The architecture is engineered around the principle of a **Single Database Authority**: the backend FastAPI modular monolith consumes the pre-built, production-hardened `psychhub_db` package without duplicating ORM model declarations or creating a secondary Alembic migration history.

Database access utilizes **SQLAlchemy 2.x** with synchronous `Session` management over a thread-safe `QueuePool` using native **psycopg 3 C-extensions**. FastAPI automatically offloads synchronous route execution to an AnyIO worker thread pool, preventing event-loop starvation while avoiding greenlet overhead and asynchronous eager-loading pitfalls. 

Security and isolation are enforced at the PostgreSQL engine level via:
1. **Transaction-Local Row-Level Security (RLS) Context**: Scoped GUC parameters (`app.current_user_id`, `app.current_role`, `app.current_tenant_id`) injected with `is_local = true` that auto-revert upon `COMMIT` or `ROLLBACK`.
2. **Deterministic Pool Sanitization**: Autocommit execution of `RESET ALL` upon connection checkin to guarantee zero cross-request context leakage or pool poisoning.
3. **Database-Level Invariants**: Hard concurrency guarantees via `btree_gist` exclusion constraints (`ex_slot_reservations_no_overlap`), double-entry balanced ledger triggers (`trg_ledger_transaction_balance`), and immutability triggers (`trg_ledger_entry_immutable`).

```mermaid
graph TB
    subgraph FastAPI_Application["FastAPI Monolith Runtime (backend/)"]
        Router["FastAPI Route Handler"]
        DepInjection["Dependency Injection System"]
        UoW["Unit of Work Context Manager<br/>(transaction_context)"]
        AnyIO["AnyIO Thread Pool Dispatch<br/>(anyio.to_thread.run_sync)"]
    end

    subgraph External_Database_Package["psychhub_db (database/src/psychhub_db/)"]
        SessionMaker["sessionmaker (SessionLocal)<br/>autoflush=False, expire_on_commit=False"]
        Engine["SQLAlchemy 2.x Engine<br/>postgresql+psycopg://"]
        QueuePool["QueuePool<br/>pool_size=10, max_overflow=20<br/>timeout=30s, recycle=1800s, pre_ping=True"]
        Listeners["Pool Lifecycle Event Listeners<br/>on_connect, on_checkout, on_checkin"]
        Models85["85 Authoritative ORM Models<br/>(Base, Mixins, Strict Types)"]
    end

    subgraph PostgreSQL_18_Engine["PostgreSQL 18.x Database Engine"]
        TxManager["Transaction Engine<br/>ACID Boundaries & Savepoints"]
        GUC["Transaction-Local GUCs<br/>app.current_user_id, app.current_role"]
        RLS["RESTRICTIVE RLS Policies<br/>(safeguarding, intake, consent, credentials)"]
        Triggers["Storage-Level Triggers & Constraints<br/>ex_slot_reservations_no_overlap (GiST)<br/>trg_ledger_transaction_balance<br/>trg_ledger_entry_immutable"]
    end

    Router --> DepInjection
    DepInjection --> UoW
    UoW --> AnyIO
    AnyIO --> SessionMaker
    SessionMaker --> Engine
    Engine --> QueuePool
    QueuePool --> Listeners
    Listeners --> TxManager
    TxManager --> GUC
    GUC --> RLS
    RLS --> Triggers
    Models85 -.-> Engine
```

---

## Submodule 4.1: External Package Consumption & Dependency Architecture

### 1. Objective
Establish an authoritative, decoupled consumption architecture wherein the backend monolith installs and consumes `psychhub-db>=0.1.0` as an external Python package, eliminating redundant code, preventing model duplication across repositories, and enforcing out-of-band schema migration governance.

### 2. Scope
- Packaging specification for `psychhub-db` (PEP 517/621).
- Installation workflows for local development, CI pipelines, and production container builds.
- Governance of the single Alembic migration authority (`database/alembic/`).
- Database multi-role security model and least-privilege role boundaries.

### 3. Architecture
The backend application consumes `psychhub-db` as a first-class external dependency. No database models, Alembic configuration, or migration scripts are committed inside `backend/`. The database package is built into a standard Python wheel during CI/Docker stages or installed as an editable package in development.

```mermaid
graph LR
    subgraph Source_Tree["Repository Structure"]
        DB_Pkg["database/<br/>- pyproject.toml<br/>- alembic/<br/>- src/psychhub_db/"]
        BE_App["backend/<br/>- pyproject.toml / requirements.txt<br/>- app/core/<br/>- app/modules/"]
    end

    subgraph Build_Pipeline["Build & Packaging Pipeline"]
        WheelBuild["python -m build --wheel database/<br/>Produces: psychhub_db-0.1.0-py3-none-any.whl"]
    end

    subgraph Runtime_Environments["Target Runtime Environments"]
        DevEnv["Local Development<br/>pip install -e ../database"]
        ProdEnv["Production Docker Container<br/>pip install /tmp/psychhub_db-0.1.0-*.whl"]
    end

    DB_Pkg --> WheelBuild
    WheelBuild --> ProdEnv
    DB_Pkg -. Editable Link .-> DevEnv
    BE_App --> DevEnv
    BE_App --> ProdEnv
```

### 4. Components
1. **`database/pyproject.toml`**: The canonical package descriptor defining package name `psychhub-db`, version `0.1.0`, Python `>=3.12` compatibility, build dependencies (`setuptools>=68.0`, `wheel`), and runtime dependencies.
2. **`psychhub_db` Top-Level Package**: Located at `database/src/psychhub_db/`, exposing `core` (engine, session, config, types, base) and `models` (85 models across 7 platform domains).
3. **Windows DLL Hook (`ensure_windows_libpq`)**: Registered in `psychhub_db.__init__` and `core.config`, resolving native `libpq.dll` from `C:\Program Files\PostgreSQL\18\bin` on Windows developer machines.
4. **Single Alembic Environment**: Located at `database/alembic/`, containing the authoritative migration baseline `031e6e8c762e_initial_schema.py`. Backend application startup (`lifespan`) NEVER executes migrations.

### 5. Interfaces
Backend modules import database capabilities directly from the installed package:

```python
# Backend dependency consumption example
from psychhub_db.core import (
    Base,
    DatabaseSettings,
    SessionLocal,
    get_db,
    get_engine,
    get_rls_db,
    transaction_context,
)
from psychhub_db.models.identity import User, UserProfile
from psychhub_db.models.bookings import Booking, SlotReservation
from psychhub_db.models.finance import LedgerTransaction, LedgerEntry
from psychhub_db.models.administration import SafeguardingCase, SafeguardingEvidence
```

Production Containerfile multi-stage wheel installation:
```dockerfile
# Stage 1: Build wheel from database package
FROM python:3.12-slim-bookworm AS db-builder
WORKDIR /build
COPY database/ /build/database/
RUN pip install --no-cache-dir build && python -m build --wheel /build/database

# Stage 2: Install wheel into backend runtime
FROM python:3.12-slim-bookworm AS backend-runtime
WORKDIR /app
COPY backend/pyproject.toml /app/
COPY --from=db-builder /build/database/dist/*.whl /tmp/
RUN pip install --no-cache-dir /tmp/*.whl && pip install --no-cache-dir -e .
```

### 6. Dependencies
- `python>=3.12,<3.14`
- `sqlalchemy>=2.0.30,<3.0.0`
- `alembic>=1.13.0,<2.0.0`
- `psycopg[binary]>=3.2.0,<4.0.0`
- `pydantic>=2.0.0,<3.0.0`
- `argon2-cffi>=23.1.0`
- `python-dotenv>=1.0.0`
- `greenlet>=3.0.0`

### 7. Security
The database architecture implements a strict least-privilege multi-role security model defined in `database/src/psychhub_db/security/roles.sql`:

| Role Name | DDL Privileges | DML Privileges | RLS Status | Usage Context |
|---|---|---|---|---|
| `db_migrator` | Full DDL (`CREATE`, `ALTER`, `DROP`) | Full DML | Subject to RLS | CI/CD out-of-band migrations only |
| `db_app` | Zero DDL (No `CREATE`, `DROP`, `ALTER`) | `SELECT`, `INSERT`, `UPDATE`, `DELETE` (No `TRUNCATE`) | `NOBYPASSRLS` | FastAPI monolith runtime connection pool |
| `db_reporting` | Zero DDL | `SELECT` on non-sensitive tables; Explicitly `REVOKE ALL` on 11 sensitive tables | `NOBYPASSRLS` | Business intelligence and analytics queries |
| `db_backup` | Zero DDL | `SELECT` across all schemas (`pg_read_all_data`) | `BYPASSRLS` | Automated snapshot backups (`pg_dump`) |
| `db_test` | Full DDL/DML in test databases | Full DML | Configurable | Automated integration testing harness |

**Prohibition of Runtime DDL:** The runtime user `db_app` possesses zero DDL privileges. Application startup must NEVER call `Base.metadata.create_all()` or `alembic upgrade head`.

### 8. Failure Handling
- **Missing Package Import:** If `psychhub-db` is not installed, backend startup fails immediately with `ModuleNotFoundError: No module named 'psychhub_db'` during module import, preventing partially functional boot.
- **Windows DLL Resolution Error:** If `libpq.dll` is not found, `ensure_windows_libpq()` logs a descriptive warning specifying searched paths (`C:\Program Files\PostgreSQL\18\bin`), allowing developer intervention.
- **Schema Drift Detection:** CI deployment pipelines execute an Alembic check (`alembic check`) prior to application deployment to detect uncommitted schema drift or missing migrations.

### 9. Testing
- `test_package_import`: Verifies that `psychhub_db` and its submodules (`core`, `models`) import cleanly without syntax or missing dependency errors.
- `test_no_duplicate_models`: Automated test verifying that `backend/` contains zero subclasses of `DeclarativeBase`.
- `test_role_privilege_enforcement`: Asserts that `db_app` connection fails when attempting DDL execution (`CREATE TABLE`, `DROP TABLE`).

### 10. Acceptance Criteria
- [x] Backend monolith installs `psychhub-db>=0.1.0` as an external dependency without copy-pasting models or code.
- [x] Zero duplicate ORM models exist in `backend/`.
- [x] Backend contains no secondary Alembic migration environment (`alembic/` or `migrations/`).
- [x] Application runtime connects exclusively as `db_app`, which has zero DDL privileges.
- [x] Database migrations execute strictly out-of-band via CI/CD pipelines using `db_migrator`.

---

## Submodule 4.2: SQLAlchemy 2.x Session Lifecycle & Engine Architecture

### 1. Objective
Define the synchronous `Session` lifecycle and SQLAlchemy 2.x engine architecture, specifying how FastAPI executes synchronous database operations via AnyIO worker threads using native psycopg 3 C-extensions without blocking the event loop.

### 2. Scope
- Engine creation and dialect configuration (`postgresql+psycopg`).
- Evaluation and selection of synchronous `Session` vs. `AsyncSession`.
- AnyIO worker thread dispatch mechanics for FastAPI path operations.
- Session factory configuration parameters (`SessionLocal`).

### 3. Architecture
FastAPI path operations can be defined as synchronous (`def route(...)`) or asynchronous (`async def route(...)`). When an endpoint is declared as a standard synchronous function `def`, FastAPI offloads its execution to an AnyIO worker thread pool (`anyio.to_thread.run_sync`). 

Synchronous `Session` execution over psycopg 3 C-extensions provides superior stability, deterministic connection checkin cleanup, and eliminates the complex greenlet context switches and silent lazy-loading exceptions inherent in `AsyncSession`.

```mermaid
sequenceDiagram
    autonumber
    actor Client as HTTP Client
    participant FastAPI as FastAPI Router (Event Loop)
    participant AnyIO as AnyIO Worker Thread Pool
    participant Dep as get_rls_db Dependency
    participant Session as SQLAlchemy 2.x Session
    participant Engine as Engine / psycopg 3 Driver
    participant PG as PostgreSQL 18.x

    Client->>FastAPI: HTTP Request (GET/POST /api/v1/...)
    FastAPI->>AnyIO: Dispatch synchronous route handler to thread
    AnyIO->>Dep: Resolve Depends(get_rls_db)
    Dep->>Session: SessionLocal() checkout
    Dep->>Session: session.begin()
    Dep->>Engine: set_config('app.current_user_id', :uid, true)
    Engine->>PG: SELECT set_config(..., true)
    Dep-->>AnyIO: Yield active transactional Session
    AnyIO->>AnyIO: Execute Route Business Logic (ORM queries/updates)
    AnyIO->>PG: SQL Statements (SELECT/INSERT/UPDATE)
    PG-->>AnyIO: Query Results
    AnyIO->>Dep: Handler returns clean HTTP Response
    Dep->>Session: session.commit()
    Session->>PG: COMMIT
    Dep->>Session: session.close()
    Session->>Engine: Return connection to QueuePool (sanitized)
    AnyIO-->>FastAPI: Return response to event loop
    FastAPI-->>Client: HTTP 200 OK / 201 Created
```

### 4. Components
1. **Engine Factory (`create_db_engine`)**: Creates the global SQLAlchemy 2.x `Engine` bound to URL `postgresql+psycopg://user:password@host:port/dbname`.
2. **Sessionmaker (`SessionLocal`)**: Factory configured with `autoflush=False`, `expire_on_commit=False`, `class_=Session`.
   - `autoflush=False`: Prevents unexpected flushes during complex business logic validations.
   - `expire_on_commit=False`: Preserves ORM instance attributes in memory following commit, allowing FastAPI response models to serialize data without triggering post-commit queries.
3. **AnyIO Thread Pool**: The runtime concurrency layer ensuring synchronous database I/O does not block the asynchronous asyncio event loop.

### 5. Interfaces
Session provider dependency signatures and engine initialization:

```python
# Session factory definition (psychhub_db.core.session)
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

SessionLocal = sessionmaker(
    bind=get_engine(),
    autoflush=False,
    expire_on_commit=False,
    class_=Session,
)

def get_db() -> Generator[Session, None, None]:
    """
    FastAPI dependency yielding an unscoped, plain database session.
    Automatically closes session and returns connection to pool upon request termination.
    """
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
```

Synchronous route declaration in FastAPI:
```python
# Standard route implementation pattern
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session
from psychhub_db.core import get_rls_db
from psychhub_db.models.bookings import Booking

router = APIRouter()

# Declared as standard def to trigger AnyIO thread execution
@router.get("/bookings/{booking_id}", response_model=BookingResponseDTO)
def get_booking(booking_id: UUID, db: Session = Depends(get_rls_db)):
    booking = db.get(Booking, booking_id)
    if not booking:
        raise ResourceNotFoundException("Booking", booking_id)
    return booking
```

### 6. Dependencies
- `sqlalchemy.orm.Session`
- `sqlalchemy.orm.sessionmaker`
- `psycopg` (v3 with C-extension acceleration)
- `anyio.to_thread.run_sync`

### 7. Security
- Native parameter binding in psycopg 3 guarantees complete separation of SQL code and data parameters, preventing SQL injection.
- Passwords and connection strings are masked from log outputs via SQLAlchemy engine loggers.
- Explicit session closure in `finally` blocks prevents connection starvation.

### 8. Failure Handling
- **Event Loop Blocking Prevention**: All endpoints performing database I/O MUST be defined as `def` (synchronous) or explicitly delegate synchronous calls via `anyio.to_thread.run_sync`.
- **Session Closure Guarantee**: Dependency generators wrap sessions in `try ... finally` blocks. If an unhandled exception or client disconnect occurs, `session.close()` is guaranteed to execute.
- **Statement Timeout**: Default statement timeout configured at database level (`statement_timeout = 30000ms`) to terminate runaway queries.

### 9. Testing
- `test_session_closure_on_exception`: Verifies that raising an exception inside a route handler closes the session and returns the connection to the pool.
- `test_expire_on_commit_disabled`: Verifies that ORM entity attributes remain accessible after commit without triggering `DetachedInstanceError`.
- `test_anyio_threadpool_concurrency`: Concurrent request load test asserting that AnyIO thread dispatch executes parallel queries across multiple connections.

### 10. Acceptance Criteria
- [x] Primary backend session access uses synchronous `Session` via `QueuePool` and psycopg 3 C-extensions.
- [x] FastAPI route handlers performing database operations are declared as synchronous `def` or use AnyIO thread dispatch.
- [x] `SessionLocal` is configured with `autoflush=False` and `expire_on_commit=False`.
- [x] Unhandled exceptions guarantee session closure in `finally:` block.

---

## Submodule 4.3: Connection Pooling Configuration & Lifecycle Event Sanitization

### 1. Objective
Specify the connection pool sizing, timeout matrix, recycling parameters, and connection lifecycle event listeners that enforce absolute context sanitization and prevent connection pool poisoning across requests.

### 2. Scope
- Connection pool parameters (`pool_size`, `max_overflow`, `pool_timeout`, `pool_recycle`, `pool_pre_ping`).
- Connection lifecycle hooks (`on_connect`, `on_checkout`, `on_checkin`).
- Defense-in-depth sanitization via `RESET ALL` and GUC parameter clearing.
- Failed connection invalidation mechanics.

### 3. Architecture
The connection pool manages a set of persistent physical TCP connections to PostgreSQL, avoiding the latency of repeated handshakes and TLS negotiations. Because physical connections are reused across distinct user requests, the pool implements an **active sanitization pipeline** upon every checkin.

```mermaid
stateDiagram-v2
    [*] --> Disconnected
    Disconnected --> Connected: Physical TCP & TLS Connect
    
    state Connected {
        [*] --> BaselineConfig: on_connect Listener
        BaselineConfig --> InPoolAvailable: SET timezone='UTC'; client_encoding='UTF8'
        InPoolAvailable --> CheckedOut: on_checkout Listener (Acquired by Request)
        
        state CheckedOut {
            [*] --> InTransaction
            InTransaction --> TxCleanExit: 2xx Response
            InTransaction --> TxErrorExit: Exception / Error
            TxCleanExit --> ReadyToCheckin: session.commit()
            TxErrorExit --> ReadyToCheckin: session.rollback()
        }

        ReadyToCheckin --> Sanitizing: on_checkin Listener
        
        state Sanitizing {
            [*] --> RollbackDangling: dbapi_connection.rollback()
            RollbackDangling --> AutocommitReset: SET autocommit = True
            AutocommitReset --> ExecuteReset: RESET ALL;<br/>SELECT set_config('app.current_user_id', '', false),<br/>set_config('app.current_role', '', false),<br/>set_config('app.current_tenant_id', '', false);
            ExecuteReset --> RestoreAutocommit: Restore original autocommit mode
        }

        Sanitizing --> InPoolAvailable: Sanitization Succeeded
        Sanitizing --> Invalidated: Sanitization Failed (Exception)
    }

    Invalidated --> Disconnected: connection_record.invalidate()
    Disconnected --> [*]
```

### 4. Components
1. **`QueuePool`**: Thread-safe FIFO connection pool holding persistent connections.
2. **`DatabaseSettings`**: Immutable configuration dataclass reading pool parameters from environment variables with safe defaults.
3. **`on_connect` Listener**: Attaches to `target_engine.pool`, executing `SET timezone = 'UTC';` and `SET client_encoding = 'UTF8';` on newly opened connections.
4. **`on_checkin` Listener**: Attaches to `target_engine.pool`, executing `RESET ALL` and clearing session variables in autocommit mode, with invalidation fallback.
5. **`on_checkout` Listener**: Emits diagnostic debug logs for pool monitoring.

### 5. Interfaces
Authoritative Connection Pool Parameter Matrix (`psychhub_db.core.config.DatabaseSettings`):

| Parameter | Canonical Value | Environment Variable | Technical Justification |
|---|---|---|---|
| `pool_class` | `QueuePool` | N/A | High-performance thread-safe FIFO connection queue. |
| `pool_size` | `10` | `PSYCHHUB_DB_POOL_SIZE` | Base pool of persistent connections open to PostgreSQL. Sized for steady-state monolith load. |
| `max_overflow` | `20` | `PSYCHHUB_DB_MAX_OVERFLOW` | Maximum additional surge connections permitted during load spikes. Maximum total physical connections = 30. |
| `pool_timeout` | `30.0`s | `PSYCHHUB_DB_POOL_TIMEOUT` | Seconds to wait for a connection from the pool before raising `sqlalchemy.exc.TimeoutError`. Prevents permanent thread hangs during pool exhaustion. |
| `pool_recycle` | `1800`s (30m) | `PSYCHHUB_DB_POOL_RECYCLE` | Periodically recycles connections older than 30 minutes to prevent drops from firewall/load balancer TCP idle timeouts. |
| `pool_pre_ping` | `True` | `PSYCHHUB_DB_POOL_PRE_PING` | Executes a lightweight `SELECT 1` ping upon checkout. Transparently recycles dropped or terminated connections without throwing 500 errors to callers. |
| `echo` | `False` | `PSYCHHUB_DB_ECHO` | SQL statement logging (restricted to dev/debug). |
| `echo_pool` | `False` | `PSYCHHUB_DB_ECHO_POOL` | Connection pool checkout/checkin diagnostic logging. |

Implementation Code (`database/src/psychhub_db/core/engine.py`):
```python
@event.listens_for(target_engine.pool, "checkin")
def on_checkin(dbapi_connection: Any, connection_record: Any) -> None:
    """
    Sanitize connection state upon return to the pool.
    Executes RESET ALL to eliminate any lingering session variables (SET vs SET LOCAL),
    custom GUCs (app.current_user_id, app.current_role), or temporary settings.
    If an error occurs, the connection is invalidated to prevent pool poisoning.
    """
    try:
        if dbapi_connection is None:
            return

        # Clear any dangling transaction state
        if hasattr(dbapi_connection, "rollback"):
            dbapi_connection.rollback()

        # Execute RESET ALL and clear custom GUCs in autocommit mode so settings are persisted
        # and status is left in IDLE (0) without deallocating psycopg's client-cached prepared statements.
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
        connection_record.invalidate()
```

### 6. Dependencies
- `sqlalchemy.pool.QueuePool`
- `sqlalchemy.event.listens_for`
- `psycopg` connection objects

### 7. Security
**Elimination of Connection Pool Poisoning:** In pooled architectures, a major vulnerability arises when Request A sets a session variable (e.g., `SET app.current_user_id = 'user-1'`), and Request B subsequently checks out the same physical connection, inadvertently inheriting Request A's authorization.
The PsychHub architecture employs a **two-layer defense**:
- *Layer 1 (Transaction-local scope)*: Normal operations use `set_config(..., is_local=true)`, which PostgreSQL auto-reverts at `COMMIT`/`ROLLBACK`.
- *Layer 2 (Pool Checkin Sanitization)*: Regardless of transaction exit mode, `on_checkin` executes `RESET ALL` in autocommit mode. If sanitization fails, `connection_record.invalidate()` destroys the connection immediately.

### 8. Failure Handling
- **Pool Exhaustion (`TimeoutError`)**: If all 30 connections are checked out and 30.0 seconds elapse, `QueuePool` raises `sqlalchemy.exc.TimeoutError`. The backend error middleware catches this and maps it to HTTP `503 Service Unavailable` with a `Retry-After: 5` header.
- **Dead Connection Recovery (`pool_pre_ping=True`)**: If PostgreSQL restarts or a network glitch terminates an idle connection, `pool_pre_ping` detects the dead socket on checkout, drops it, and creates a fresh connection transparently.
- **Sanitization Failure**: If the `RESET ALL` query fails (e.g. database connection dropped during checkin), `connection_record.invalidate()` removes the socket from the pool.

### 9. Testing
- `test_pool_sanitization_challenge`: Concurrently checks out a single physical connection (`pool_size=1, max_overflow=0`), sets GUC values in transaction A, commits, checks out in transaction B, and asserts that `current_setting('app.current_user_id', true)` is empty.
- `test_pool_pre_ping_recovery`: Simulates backend-side connection reset and verifies that the subsequent query succeeds without error.
- `test_pool_timeout_handling`: Verifies that exceeding maximum connections raises `TimeoutError` after 30 seconds.

### 10. Acceptance Criteria
- [x] Connection pool configuration defaults to `pool_size=10`, `max_overflow=20`, `pool_timeout=30.0s`, `pool_recycle=1800s`, `pool_pre_ping=True`.
- [x] `on_connect` listener configures UTC timezone and UTF8 encoding.
- [x] `on_checkin` listener executes `RESET ALL` and clears custom GUCs in autocommit mode.
- [x] Sanitization errors immediately call `connection_record.invalidate()`.
- [x] Zero context leakage across sequential checkouts on the same physical connection.

---

## Submodule 4.4: Transaction Management & Unit of Work Lifecycle

### 1. Objective
Specify the transaction management architecture and Unit of Work lifecycle, establishing deterministic commit, rollback, nested savepoint (`begin_nested()`), and read-only transaction semantics across all backend request boundaries.

### 2. Scope
- Request-scoped Unit of Work lifecycle via FastAPI dependencies.
- Programmatic transaction boundaries using Python context managers (`transaction_context`).
- Nested savepoint mechanics for partial failure handling.
- Read-only transaction enforcement (`SET TRANSACTION READ ONLY`).

### 3. Architecture
Database transactions are tightly bound to the HTTP request lifecycle. A transaction begins when the dependency `get_rls_db` is resolved, encompasses all domain operations within the route handler, and terminates upon response generation:
- If the handler completes with a successful response (`2xx`), the transaction is **explicitly committed**.
- If an exception occurs (`4xx`, `5xx`, or Python exception), the transaction is **automatically rolled back**.

When a service method requires partial isolation within an ongoing transaction (e.g., executing a tentative hold or processing items in a batch where one failure should not abort the batch), it enters `transaction_context(session=active_session)`. Because the session is already in a transaction, it automatically creates a PostgreSQL **savepoint** via `session.begin_nested()`.

```mermaid
sequenceDiagram
    autonumber
    actor Client as HTTP Client
    participant API as FastAPI Router
    participant Dep as Depends(get_rls_db)
    participant UoW as transaction_context
    participant Session as SQLAlchemy Session
    participant PG as PostgreSQL 18 Engine

    Client->>API: POST /api/v1/batch-operations
    API->>Dep: Request dependency resolution
    Dep->>UoW: with transaction_context(user_id, role)
    UoW->>Session: session.begin()
    Session->>PG: BEGIN TRANSACTION
    UoW->>PG: set_config(..., true)
    UoW-->>API: yield session
    
    rect rgb(240, 248, 255)
        Note over API,PG: Nested Operation 1 (Item A - Success)
        API->>UoW: with transaction_context(session=session)
        UoW->>Session: session.begin_nested()
        Session->>PG: SAVEPOINT sa_savepoint_1
        API->>PG: INSERT INTO item_records (id='A')
        API->>UoW: Clean exit from nested context
        UoW->>Session: Release / retain savepoint
    end

    rect rgb(255, 240, 245)
        Note over API,PG: Nested Operation 2 (Item B - Collision Error)
        API->>UoW: with transaction_context(session=session)
        UoW->>Session: session.begin_nested()
        Session->>PG: SAVEPOINT sa_savepoint_2
        API->>PG: INSERT INTO item_records (id='B') -> FAILS (Conflict)
        PG-->>API: Error: unique_violation
        API->>UoW: Exception raised in nested context
        UoW->>Session: trans_ctx.rollback()
        Session->>PG: ROLLBACK TO SAVEPOINT sa_savepoint_2
        Note over API: Outer transaction continues undisturbed
    end

    API->>Dep: Route handler returns HTTP 200 OK
    Dep->>UoW: Clean exit from root context
    UoW->>Session: session.commit()
    Session->>PG: COMMIT
    Dep->>Session: session.close()
    Session->>PG: Connection returned to pool (RESET ALL)
    API-->>Client: HTTP 200 OK (Item A processed, Item B skipped)
```

### 4. Components
1. **`transaction_context`**: Context manager (`psychhub_db.core.session`) controlling root transactions, nested savepoints, read-only mode, and RLS context injection.
2. **`get_rls_db`**: FastAPI dependency generator wrapping `transaction_context`.
3. **`begin_nested()`**: SQLAlchemy ORM method establishing PostgreSQL savepoints.
4. **`SET TRANSACTION READ ONLY`**: Engine-level SQL directive preventing write operations.

### 5. Interfaces
`TransactionContextProtocol` and context manager signature:

```python
# Context manager implementation (psychhub_db.core.session)
from contextlib import contextmanager
from typing import Generator, Optional
from uuid import UUID
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

@contextmanager
def transaction_context(
    user_id: Optional[UUID | str] = None,
    role: Optional[str] = None,
    tenant_id: Optional[UUID | str] = None,
    session: Optional[Session] = None,
    read_only: bool = False,
    factory: Optional[sessionmaker[Session]] = None,
) -> Generator[Session, None, None]:
    """
    Transactional session context manager with automatic RLS context injection.

    Guarantees:
    - If session is None: Instantiates a new Session, commits on clean exit, closes on termination.
    - If session is provided and already in a transaction: Creates a nested SAVEPOINT via begin_nested().
    - If read_only=True: Enforces 'SET TRANSACTION READ ONLY' and forces a rollback on exit.
    - If an exception occurs: Rolls back the transaction or nested savepoint.
    """
    created_new_session = False
    current_session = session

    if current_session is None:
        session_factory = factory or SessionLocal
        current_session = session_factory()
        created_new_session = True

    try:
        is_nested = current_session.in_transaction()
        if is_nested:
            trans_ctx = current_session.begin_nested()
        else:
            trans_ctx = current_session.begin()

        with trans_ctx:
            bind = current_session.get_bind()
            dialect_name = bind.dialect.name if bind else "postgresql"

            if read_only and dialect_name == "postgresql" and not is_nested:
                current_session.execute(text("SET TRANSACTION READ ONLY;"))

            # Inject transaction-local RLS context
            set_transaction_rls_context(
                session=current_session,
                user_id=user_id,
                role=role,
                tenant_id=tenant_id,
            )

            yield current_session

            if read_only:
                # Force rollback in read-only mode to guarantee zero state mutation.
                trans_ctx.rollback()

    except Exception:
        logger.debug("Exception inside transaction_context; transaction rolled back.")
        raise
    finally:
        if created_new_session:
            current_session.close()
```

### 6. Dependencies
- `sqlalchemy.orm.Session`
- `sqlalchemy.orm.sessionmaker`
- `psychhub_db.core.session.set_transaction_rls_context`

### 7. Security
- **Atomicity Enforcement**: Prevents partial database writes. In multi-step operations (e.g. creating a booking and generating an invoice), any intermediate failure triggers complete transaction abort.
- **Read-Only Invariant Enforcement**: In read-only mode, executing an `INSERT`, `UPDATE`, or `DELETE` statement triggers PostgreSQL error `25006` (`read_only_sql_transaction`). Furthermore, the context manager issues an unconditional rollback upon exit.

### 8. Failure Handling
- **Root Rollback on Unhandled Exception**: Any exception bubbling past the route handler triggers root transaction rollback, ensuring corrupt or incomplete entities are never committed.
- **Savepoint Isolation on Partial Failure**: Exceptions caught within a nested `transaction_context` block only roll back to the savepoint. The root transaction remains healthy and can continue processing subsequent operations.
- **Serialization Failure (`40001`)**: Concurrent transaction deadlocks or serialization failures are trapped by backend middleware and mapped to retryable errors with exponential backoff.

### 9. Testing
- `test_transaction_commit_on_success`: Asserts that rows added in a clean block are committed to PostgreSQL.
- `test_transaction_rollback_on_exception`: Asserts that an exception rolls back all insertions made within the block.
- `test_nested_savepoint_rollback`: Asserts that rolling back a nested context manager undoes the inner write while preserving outer writes.
- `test_read_only_transaction_blocks_write`: Asserts that write operations inside `read_only=True` raise `DBAPIError` with SQLSTATE `25006`.

### 10. Acceptance Criteria
- [x] Request transactions are managed via Unit of Work pattern using `Depends(get_rls_db)`.
- [x] Clean route completion triggers explicit `commit()`; exceptions trigger `rollback()`.
- [x] Nested transactions utilize `session.begin_nested()` to create PostgreSQL `SAVEPOINT`s.
- [x] `read_only=True` transactions enforce `SET TRANSACTION READ ONLY;` and execute rollback on exit.

---

## Submodule 4.5: PostgreSQL Row-Level Security (RLS) Context Propagation

### 1. Objective
Specify the transaction-local Grand Unified Configuration (GUC) parameter injection mechanics and Row-Level Security (RLS) policy enforcement architecture, ensuring strict data isolation across clinical, safeguarding, and credential domains without cross-request context leakage.

### 2. Scope
- Mechanics of `set_config('app.current_user_id', :uid, true)`.
- Transaction-local lifespan of GUC parameters.
- Restrictive RLS policies across protected tables.
- Defense-in-depth against connection reuse leakage.

### 3. Architecture
PostgreSQL Row-Level Security policies evaluate row visibility dynamically using custom settings. Instead of insecure global settings or string formatting, `psychhub_db` uses parameterized `set_config(name, value, is_local=true)` calls:
- Parameter 1: Name of the GUC variable (`app.current_user_id`, `app.current_role`, `app.current_tenant_id`).
- Parameter 2: User or role identifier passed via parameterized bind (SQL injection immune).
- Parameter 3: `is_local = true`: Guarantees that the setting applies **only to the current transaction**. When the transaction commits or rolls back, PostgreSQL automatically purges the variable.

```mermaid
sequenceDiagram
    autonumber
    actor Client as Authenticated Client
    participant API as FastAPI Router
    participant Dep as Depends(get_rls_db)
    participant PG as PostgreSQL Engine (db_app role)
    participant Table as safeguarding_cases (RLS Enabled)

    Client->>API: GET /api/v1/safeguarding/cases/{id} (JWT: Officer User X)
    API->>Dep: Resolve get_rls_db(user_id=X, role='safeguarding_officer')
    Dep->>PG: BEGIN TRANSACTION
    Dep->>PG: SELECT set_config('app.current_user_id', 'X', true),<br/>set_config('app.current_role', 'safeguarding_officer', true)
    Note over PG: GUCs active strictly for current transaction
    API->>PG: SELECT * FROM safeguarding_cases WHERE id = :id
    PG->>Table: Evaluate RESTRICTIVE RLS Policy
    Note over Table: current_setting('app.current_role', true) = 'safeguarding_officer'<br/>AND EXISTS (safeguarding_assignments for Officer X)
    alt Authorized (Assigned Officer)
        Table-->>PG: Return 1 row
        PG-->>API: Row Data
        API-->>Client: HTTP 200 OK (Case Details)
    else Unauthorized (Unassigned Officer or Other Role)
        Table-->>PG: Return 0 rows (Default Deny)
        PG-->>API: Empty result set
        API-->>Client: HTTP 404 Not Found / 403 Forbidden
    end
    API->>Dep: Handler complete
    Dep->>PG: COMMIT / ROLLBACK
    Note over PG: PostgreSQL automatically discards app.* GUCs
```

### 4. Components
1. **`set_transaction_rls_context`**: Function in `psychhub_db.core.session` executing parameterized `set_config`.
2. **PostgreSQL GUC Engine**: PostgreSQL configuration subsystem tracking session and transaction variables.
3. **RESTRICTIVE RLS Policies**: Security policies declared in `database/src/psychhub_db/security/apply_rls.py` enforcing `FORCE ROW LEVEL SECURITY`.

### 5. Interfaces
GUC context setter implementation (`psychhub_db.core.session`):

```python
def set_transaction_rls_context(
    session: Session,
    user_id: UUID | str | None = None,
    role: str | None = None,
    tenant_id: UUID | str | None = None,
) -> None:
    """
    Execute transaction-local configuration setters for Row-Level Security (RLS).
    Uses PostgreSQL's set_config(name, value, is_local=true) which:
    1. Supports secure bind parameters (no SQL injection).
    2. Enforces transaction-local scope (reverts automatically on COMMIT/ROLLBACK).
    3. Prevents context leakage across pooled database connections.
    """
    bind = session.get_bind()
    dialect_name = bind.dialect.name if bind else "postgresql"

    # Only execute set_config on PostgreSQL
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

Protected Tables & Restrictive Policy Definitions:
```sql
-- 1. Safeguarding Cases (Highly Isolated)
ALTER TABLE safeguarding_cases ENABLE ROW LEVEL SECURITY;
ALTER TABLE safeguarding_cases FORCE ROW LEVEL SECURITY;

CREATE POLICY rls_safeguarding_cases_isolation ON safeguarding_cases
AS RESTRICTIVE
USING (
    current_setting('app.current_role', true) = 'super_admin'
    OR (
        current_setting('app.current_role', true) = 'safeguarding_officer'
        AND EXISTS (
            SELECT 1 FROM safeguarding_assignments sa
            WHERE sa.case_id = safeguarding_cases.id
              AND sa.officer_user_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
              AND sa.is_active = TRUE
        )
    )
);

-- 2. Client Intake Responses (Confidential Clinical Data)
ALTER TABLE intake_responses ENABLE ROW LEVEL SECURITY;
ALTER TABLE intake_responses FORCE ROW LEVEL SECURITY;

CREATE POLICY rls_intake_responses_isolation ON intake_responses
AS RESTRICTIVE
USING (
    current_setting('app.current_role', true) = 'super_admin'
    OR EXISTS (
        SELECT 1 FROM intake_submissions sub
        WHERE sub.id = intake_responses.submission_id
          AND (
              sub.client_user_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
              OR EXISTS (
                  SELECT 1 FROM client_professional_relationships rel
                  JOIN professional_profiles pp ON pp.id = rel.professional_profile_id
                  WHERE rel.id = sub.relationship_id
                    AND pp.user_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
                    AND rel.status = 'active'
              )
          )
    )
);

-- 3. Professional Credential Documents
ALTER TABLE credential_documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE credential_documents FORCE ROW LEVEL SECURITY;

CREATE POLICY rls_credential_documents_isolation ON credential_documents
AS RESTRICTIVE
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

### 6. Dependencies
- PostgreSQL 18.x RLS Engine
- `database/src/psychhub_db/security/apply_rls.py`

### 7. Security
- **No Superadmin Bypass of Clinical Data**: Ordinary administrators (`platform_admin`, `support_agent`) possess zero visibility into `safeguarding_cases` and `intake_responses`.
- **Default-Deny Semantics**: If `app.current_user_id` or `app.current_role` is empty, RLS policies evaluate to false, returning zero rows by default.
- **`FORCE ROW LEVEL SECURITY`**: Prevents table owners or elevated application roles from inadvertently bypassing policy checks.

### 8. Failure Handling
- **Missing Context**: If an endpoint fails to inject RLS claims, `app.current_user_id` defaults to empty string `""`. All queries against RLS-protected tables return empty result sets without throwing database errors.
- **Invalid UUID Casting**: The policy uses `NULLIF(current_setting('app.current_user_id', true), '')::UUID`. If the variable is empty, it evaluates to `NULL` rather than failing UUID syntax validation.

### 9. Testing
- `test_safeguarding_officer_isolation`: Asserts that an officer assigned to Case 1 can read Case 1, but querying Case 2 returns 0 rows.
- `test_unauthenticated_rls_denial`: Asserts that queries executed without setting RLS context return 0 rows for protected tables.
- `test_guc_auto_revert_on_commit`: Asserts that `current_setting('app.current_user_id', true)` is empty immediately after transaction commit.

### 10. Acceptance Criteria
- [x] RLS context propagation uses parameterized `set_config(..., is_local=true)`.
- [x] Context variables auto-revert upon `COMMIT` or `ROLLBACK`.
- [x] Restrictive RLS policies protect `safeguarding_cases`, `safeguarding_evidence`, `intake_responses`, `consent_records`, and `credential_documents`.
- [x] Zero context leakage across physical connections confirmed under concurrency.

---

## Submodule 4.6: Database Invariants, Concurrency Constraints & Trigger Architecture

### 1. Objective
Specify the database engine-level invariants, concurrency exclusion constraints, and triggers that guarantee data integrity, double-booking prevention, double-entry financial balancing, and payment callback deduplication.

### 2. Scope
- Concurrency exclusion constraints using PostgreSQL `btree_gist` (`ex_slot_reservations_no_overlap`).
- Double-entry general ledger balancing trigger (`trg_ledger_transaction_balance`).
- Posted ledger immutability trigger (`trg_ledger_entry_immutable`).
- Video recording consent validation trigger (`trg_check_recording_consent`).
- Payment provider callback deduplication and idempotency keys.
- Exception taxonomy mapping PostgreSQL SQLSTATE codes to domain HTTP errors.

### 3. Architecture
While business logic validation exists in Python, critical system invariants are enforced at the PostgreSQL storage engine level via constraints and PL/pgSQL triggers. This guarantees that race conditions, concurrent requests, or application bugs can never corrupt financial ledgers or cause double-booked therapy appointments.

```mermaid
graph TD
    subgraph Client_Requests["Concurrent Client Actions"]
        Req1["Client 1: Book Slot 14:00-15:00"]
        Req2["Client 2: Book Slot 14:00-15:00"]
        LedgerPost["Finance Service: Post Ledger Transaction"]
        WebhookReq["M-Pesa Webhook: STK Callback (Attempt 1 & 2)"]
    end

    subgraph Database_Engine_Invariants["PostgreSQL Hardware / Storage Invariants"]
        GiST["btree_gist Exclusion Constraint<br/>ex_slot_reservations_no_overlap<br/>tstzrange(start, end) WITH &&"]
        LedgerTrig["Double-Entry Balancing Trigger<br/>trg_ledger_transaction_balance<br/>SUM(debits) == SUM(credits)"]
        LedgerImmut["Immutability Trigger<br/>trg_ledger_entry_immutable<br/>Blocks UPDATE/DELETE on posted entries"]
        IdempIndex["Idempotency Unique Constraint<br/>uq_provider_events_provider_event_id"]
    end

    subgraph Error_Translation_Layer["Domain Exception Translation Layer"]
        ConflictEx["ConflictException (409 Conflict)<br/>Slot already booked or duplicate webhook"]
        LedgerEx["LedgerImbalanceException (422 Unprocessable)<br/>Debits != Credits"]
        SuccessCached["Idempotent Cached 200 OK<br/>Duplicate webhook acknowledged safely"]
    end

    Req1 -->|Winner: Commits| GiST
    Req2 -->|Loser: Aborts with 23P01| GiST
    GiST --> ConflictEx

    LedgerPost --> LedgerTrig
    LedgerTrig -->|Imbalance detected| LedgerEx
    LedgerTrig -->|Balanced| LedgerImmut

    WebhookReq --> IdempIndex
    IdempIndex -->|Attempt 1: Processed| LedgerPost
    IdempIndex -->|Attempt 2: 23505 Collision| SuccessCached
```

### 4. Components
1. **`btree_gist` PostgreSQL Extension**: Enables indexing scalar columns (`UUID`) alongside range types (`tstzrange`) in GiST exclusion constraints.
2. **`ex_slot_reservations_no_overlap`**: Exclusion constraint on `slot_reservations` preventing overlapping active reservations for the same therapist.
3. **`check_ledger_transaction_balance()`**: PL/pgSQL function triggered before update on `ledger_transactions`, verifying zero-sum balance per currency.
4. **`enforce_posted_ledger_immutability()`**: PL/pgSQL function triggered before update/delete on `ledger_entries`, rejecting modifications to posted journals.
5. **`check_recording_consent_before_insert()`**: PL/pgSQL function triggered before insert on `recordings`, verifying participant consent.
6. **Unique Constraint on `provider_events`**: Unique index on `(provider_name, provider_event_id)` enforcing webhook callback idempotency.

### 5. Interfaces
Database Constraint & Trigger Definitions (`031e6e8c762e_initial_schema.py`):

```sql
-- 1. GiST Exclusion Constraint on Slot Reservations
CREATE EXTENSION IF NOT EXISTS btree_gist;

ALTER TABLE slot_reservations
ADD CONSTRAINT ex_slot_reservations_no_overlap
EXCLUDE USING gist (
    professional_profile_id WITH =,
    tstzrange(start_time, end_time) WITH &&
)
WHERE (status IN ('reserved', 'confirmed'));

-- 2. Double-Entry General Ledger Balancing Trigger
CREATE OR REPLACE FUNCTION check_ledger_transaction_balance()
RETURNS TRIGGER AS $$
DECLARE
    v_total_debits NUMERIC(12, 2);
    v_total_credits NUMERIC(12, 2);
    v_entry_count INTEGER;
BEGIN
    -- Only evaluate when transitioning to posted = TRUE
    IF NEW.is_posted = TRUE AND (OLD.is_posted = FALSE OR OLD.is_posted IS NULL) THEN
        SELECT 
            COALESCE(SUM(debit_amount), 0),
            COALESCE(SUM(credit_amount), 0),
            COUNT(*)
        INTO v_total_debits, v_total_credits, v_entry_count
        FROM ledger_entries
        WHERE transaction_id = NEW.id;

        IF v_entry_count < 2 THEN
            RAISE EXCEPTION 'Ledger transaction % must contain at least 2 entries', NEW.id;
        END IF;

        IF v_total_debits <> v_total_credits THEN
            RAISE EXCEPTION 'Ledger transaction % is unbalanced: debits (%) <> credits (%)',
                NEW.id, v_total_debits, v_total_credits;
        END IF;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_ledger_transaction_balance
BEFORE UPDATE ON ledger_transactions
FOR EACH ROW EXECUTE FUNCTION check_ledger_transaction_balance();

-- 3. Posted Ledger Immutability Trigger
CREATE OR REPLACE FUNCTION enforce_posted_ledger_immutability()
RETURNS TRIGGER AS $$
DECLARE
    v_is_posted BOOLEAN;
BEGIN
    SELECT is_posted INTO v_is_posted
    FROM ledger_transactions
    WHERE id = OLD.transaction_id;

    IF v_is_posted = TRUE THEN
        RAISE EXCEPTION 'Cannot update or delete ledger entry %: parent transaction % is posted and immutable',
            OLD.id, OLD.transaction_id;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_ledger_entry_immutable
BEFORE UPDATE OR DELETE ON ledger_entries
FOR EACH ROW EXECUTE FUNCTION enforce_posted_ledger_immutability();

-- 4. Pre-Recording Consent Check Trigger
CREATE OR REPLACE FUNCTION check_recording_consent_before_insert()
RETURNS TRIGGER AS $$
DECLARE
    v_consent_decision VARCHAR(32);
BEGIN
    SELECT decision INTO v_consent_decision
    FROM recording_consents
    WHERE id = NEW.recording_consent_id;

    IF v_consent_decision IS NULL OR v_consent_decision <> 'granted' THEN
        RAISE EXCEPTION 'Cannot store recording %: participant recording consent was not granted (status: %)',
            NEW.id, COALESCE(v_consent_decision, 'missing');
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_check_recording_consent
BEFORE INSERT ON recordings
FOR EACH ROW EXECUTE FUNCTION check_recording_consent_before_insert();

-- 5. Webhook Idempotency Unique Constraint
ALTER TABLE provider_events
ADD CONSTRAINT uq_provider_events_provider_event_id
UNIQUE (provider_id, provider_event_id);
```

PostgreSQL Error Code to Domain Exception Taxonomy:

| SQLSTATE | Database Exception | Domain Trigger Scenario | Backend Domain Exception | HTTP Response |
|---|---|---|---|---|
| `23P01` | `exclusion_violation` | Concurrent booking collision on therapist slot (`ex_slot_reservations_no_overlap`) | `SlotUnavailableConflictException` | `409 Conflict` |
| `23505` | `unique_violation` | Duplicate webhook receipt (`uq_provider_events_provider_event_id`) or duplicate email | `IdempotentDuplicateException` / `ConflictException` | `409 Conflict` (or cached `200 OK`) |
| `P0001` | `raise_exception` | Unbalanced ledger debits != credits (`trg_ledger_transaction_balance`) | `LedgerImbalanceException` | `422 Unprocessable Entity` |
| `P0001` | `raise_exception` | Modifying posted ledger entry (`trg_ledger_entry_immutable`) | `ImmutableEntityModificationException` | `403 Forbidden` |
| `P0001` | `raise_exception` | Inserting recording without consent (`trg_check_recording_consent`) | `ConsentRequiredException` | `403 Forbidden` |
| `23503` | `foreign_key_violation` | Referenced client, professional, or transaction does not exist | `ReferenceIntegrityException` | `404 Not Found` / `422 Unprocessable` |
| `23514` | `check_violation` | Negative monetary amount or invalid enum string | `DomainValidationException` | `422 Unprocessable Entity` |
| `40001` | `serialization_failure` | High concurrency transaction conflict | `ConcurrentModificationException` | `409 Conflict` / `503` with `Retry-After` |

### 6. Dependencies
- PostgreSQL `btree_gist` extension
- `psychhub_db.models.bookings.SlotReservation`
- `psychhub_db.models.finance.LedgerTransaction`
- `psychhub_db.models.finance.LedgerEntry`
- `psychhub_db.models.payments.ProviderEvent`

### 7. Security
- Eliminates financial fraud and phantom ledger posting by enforcing zero-sum balancing at the hardware storage layer.
- Guarantees medical legal compliance by mathematically rejecting unconsented video recording metadata.
- Precludes double-booking attacks and scheduling race conditions under high traffic.

### 8. Failure Handling
- **Exclusion Conflict Handling**: When `23P01` is trapped, the transaction is rolled back and the API emits an `ErrorResponse` envelope detailing the colliding interval.
- **Webhook Deduplication**: When `23505` is caught on `provider_events`, the worker queries the original event's processing outcome and returns HTTP 200 with the cached result, achieving transparent idempotency.
- **Deadlock Recovery (`40P01`)**: Serialized transactions encountering deadlocks are automatically retried up to 3 times before returning an error.

### 9. Testing
- `test_slot_reservation_exclusion_concurrency`: Launches 10 parallel threads attempting to reserve overlapping slots for the same therapist; asserts that exactly 1 succeeds and 9 fail with `23P01`.
- `test_ledger_balancing_trigger_rejection`: Attempts to post a ledger transaction where Debits = 1,000 KES and Credits = 950 KES; asserts that PostgreSQL aborts with `unbalanced`.
- `test_posted_ledger_immutability`: Attempts to execute an `UPDATE` on a posted `ledger_entry`; asserts that PostgreSQL raises an immutability exception.
- `test_webhook_idempotency_deduplication`: Submits duplicate provider callbacks; asserts that the second callback hits the unique constraint and returns cached status.

### 10. Acceptance Criteria
- [x] Concurrency double-booking is prohibited via `btree_gist` exclusion constraint `ex_slot_reservations_no_overlap`.
- [x] Balanced double-entry accounting is enforced on posting via `trg_ledger_transaction_balance`.
- [x] Posted ledger entries are immutable via `trg_ledger_entry_immutable`.
- [x] Session recording insertion requires verified consent via `trg_check_recording_consent`.
- [x] Payment callbacks enforce idempotency via `(provider_id, provider_event_id)` unique constraint.
- [x] Database exceptions map deterministically to standard HTTP status codes.
