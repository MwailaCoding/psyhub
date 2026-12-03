# PsychHub Database Architecture Specification: Connection, Engine & Session Management

**Component:** `database/src/psychhub_db/core/` (`config.py`, `engine.py`, `session.py`)  
**Milestone:** M1: Core Foundation & Environment Scaffolding  
**Author:** Teamwork Database Explorer (Milestone 1 Explorer 2: Connection & Session Management)  
**Date:** 2026-11-10  
**Target Environment:** PostgreSQL 18.6 (localhost:5432), Python 3.13.14 (pgAdmin runtime), SQLAlchemy 2.1.1, psycopg 3.3.4  

---

## 1. Executive Summary

This document provides the definitive architectural design, complete reference code blueprints, and verification guidelines for the core connection and session tier of the PsychHub database engineering system (`database/src/psychhub_db/core/`).

The primary architectural challenges addressed in this design are:
1. **Zero Context Leakage Across Pooled Connections:** PsychHub enforces Row-Level Security (RLS) on clinical intake responses, safeguarding cases, consent records, and sensitive professional credentials using PostgreSQL session settings (`app.current_user_id`, `app.current_role`, `app.current_tenant_id`). When connections are recycled by SQLAlchemy's `QueuePool`, session-level variables could leak between different tenants or users if not strictly isolated. This design establishes an unbreakable **dual-layer defense**: transaction-local `set_config(..., true)` combined with an engine connection pool `checkin` listener executing `RESET ALL;`.
2. **PostgreSQL 18.6 & psycopg 3 Compatibility on Windows:** psycopg 3 requires `libpq.dll` on Windows. We resolved the dynamic link library lookup mechanism via `os.add_dll_directory` and configured SQLAlchemy 2.x's native `postgresql+psycopg://` driver.
3. **Ergonomic Transaction Lifecycle:** A unified `@contextmanager def transaction_context(...)` handles session creation, transaction scoping, RLS context injection, automatic rollback on error, atomic commit on success, and guaranteed connection cleanup.

---

## 2. Environment & Driver Analysis

### 2.1 Runtime & Dependencies
- **Interpreter:** Python 3.13.14 located at `C:\Program Files\PostgreSQL\18\pgAdmin 4\python\python.exe`.
- **SQLAlchemy:** Version 2.1.1 (declarative 2.0-style API).
- **Driver:** `psycopg` version 3.3.4 with compiled C-extensions (`psycopg-c`).
- **PostgreSQL Database Server:** PostgreSQL 18.6 (x64) on localhost:5432.

### 2.2 Critical Windows Dynamic Link Library Discovery
During empirical investigation, calling `import psycopg` in Python 3.13 failed with:
```
ImportError: no pq wrapper available.
- couldn't import psycopg 'c' implementation: DLL load failed while importing pq: The specified module could not be found.
```
**Root Cause:** In Python 3.8+ on Windows, Python no longer searches the system `PATH` environment variable to locate DLL dependencies of C-extension modules. Because `libpq.dll` resides in `C:\Program Files\PostgreSQL\18\bin`, `psycopg-c` cannot locate it unless explicitly registered.

**Architectural Solution:**
The core package must provide an automated DLL registration hook executed before importing or initializing the driver:
```python
import os
import sys

def ensure_windows_libpq() -> None:
    """Ensure Windows can locate libpq.dll for psycopg C-extension."""
    if sys.platform == "win32":
        candidates = [
            os.getenv("POSTGRES_BIN_PATH"),
            r"C:\Program Files\PostgreSQL\18\bin",
            r"C:\Program Files\PostgreSQL\17\bin",
            r"C:\Program Files\PostgreSQL\16\bin",
        ]
        for path in candidates:
            if path and os.path.isdir(path):
                try:
                    os.add_dll_directory(path)
                    break
                except OSError:
                    continue
```
This is incorporated into `engine.py` and `config.py`.

### 2.3 Driver Dialect Schemes in SQLAlchemy 2.x
- **Synchronous Engine (Primary):** `postgresql+psycopg://user:password@host:port/dbname`
  - Fully functional out of the box with `psycopg 3.3.4` and `SQLAlchemy 2.1.1`.
  - Powers Alembic migrations, database seeders, integration test suites, and standalone transactional scripts.
- **Asynchronous Engine (Optional / Future Backend):** `postgresql+psycopg_async://user:password@host:port/dbname`
  - Requires `greenlet` (version 3.5.6 pre-compiled wheel available on PyPI for Python 3.13).
  - Can be activated in `database/venv` via `pip install greenlet` or `pip install "sqlalchemy[asyncio]"`.

---

## 3. Database Configuration (`psychhub_db/core/config.py`)

### 3.1 Requirements & Design Principles
1. **Hierarchical Configuration Resolution:**
   - Priority 1: Full connection string override via `PSYCHHUB_DB_URL`.
   - Priority 2: Individual environment variables:
     - `PSYCHHUB_DB_HOST` (default: `localhost`)
     - `PSYCHHUB_DB_PORT` (default: `5432`)
     - `PSYCHHUB_DB_USER` (default: `db_app`)
     - `PSYCHHUB_DB_PASSWORD` (default: `db_app_password`)
     - `PSYCHHUB_DB_NAME` (default: `psychhub_dev`)
     - `PSYCHHUB_DB_SCHEMA` (default: `public`)
     - `PSYCHHUB_DB_SSLMODE` (default: `prefer`)
   - Priority 3: Sensible local defaults targeting PostgreSQL 18.6 on `localhost:5432`.
2. **URL Construction Security & Robustness:**
   - Use `sqlalchemy.engine.URL.create(...)` rather than string formatting. This ensures credentials with special characters (such as `@`, `#`, `:`, `/`) are properly RFC 3986 percent-encoded without breaking the URL parser.
   - Scheme normalization: If `PSYCHHUB_DB_URL` contains generic `postgresql://` or `postgres://`, automatically normalize it to `postgresql+psycopg://` to guarantee psycopg 3 is used.
3. **Multi-Role & Multi-Environment URL Generation:**
   - Support generating URLs for different PostgreSQL roles defined in Milestone 1 (`db_migrator`, `db_app`, `db_reporting`, `db_test`).
   - Dedicated test database URL helper (`get_test_url()`) targeting `psychhub_test` or `PSYCHHUB_TEST_DB_URL`.
4. **Connection Pool Parameters:**
   - Expose pool configurations with robust defaults suitable for both local development and high-concurrency production deployments.

### 3.2 Complete Code Blueprint: `config.py`

```python
"""
Database Configuration Module.
Provides centralized, validated configuration for PostgreSQL connectivity,
connection pool parameters, and multi-role URL derivation.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from typing import Any, Mapping
from sqlalchemy.engine import URL, make_url


def ensure_windows_libpq() -> None:
    """Ensure Windows can locate libpq.dll for psycopg C-extension."""
    if sys.platform == "win32":
        candidates = [
            os.getenv("POSTGRES_BIN_PATH"),
            r"C:\Program Files\PostgreSQL\18\bin",
            r"C:\Program Files\PostgreSQL\17\bin",
            r"C:\Program Files\PostgreSQL\16\bin",
        ]
        for path in candidates:
            if path and os.path.isdir(path):
                try:
                    os.add_dll_directory(path)
                    break
                except OSError:
                    continue


# Run DLL registration early upon module import
ensure_windows_libpq()


@dataclass(frozen=True)
class DatabaseSettings:
    """
    Immutable database settings container.
    Reads from environment variables with fallback to PostgreSQL 18.6 local defaults.
    """

    # Connection parameters
    host: str = field(default_factory=lambda: os.getenv("PSYCHHUB_DB_HOST", "localhost"))
    port: int = field(default_factory=lambda: int(os.getenv("PSYCHHUB_DB_PORT", "5432")))
    user: str = field(default_factory=lambda: os.getenv("PSYCHHUB_DB_USER", "db_app"))
    password: str = field(default_factory=lambda: os.getenv("PSYCHHUB_DB_PASSWORD", "db_app_password"))
    name: str = field(default_factory=lambda: os.getenv("PSYCHHUB_DB_NAME", "psychhub_dev"))
    schema: str = field(default_factory=lambda: os.getenv("PSYCHHUB_DB_SCHEMA", "public"))
    sslmode: str = field(default_factory=lambda: os.getenv("PSYCHHUB_DB_SSLMODE", "prefer"))

    # Direct override URL (if provided)
    url_override: str | None = field(default_factory=lambda: os.getenv("PSYCHHUB_DB_URL"))

    # Test database override
    test_db_name: str = field(default_factory=lambda: os.getenv("PSYCHHUB_TEST_DB_NAME", "psychhub_test"))
    test_url_override: str | None = field(default_factory=lambda: os.getenv("PSYCHHUB_TEST_DB_URL"))

    # Connection pool parameters
    pool_size: int = field(default_factory=lambda: int(os.getenv("PSYCHHUB_DB_POOL_SIZE", "10")))
    max_overflow: int = field(default_factory=lambda: int(os.getenv("PSYCHHUB_DB_MAX_OVERFLOW", "20")))
    pool_timeout: float = field(default_factory=lambda: float(os.getenv("PSYCHHUB_DB_POOL_TIMEOUT", "30.0")))
    pool_recycle: int = field(default_factory=lambda: int(os.getenv("PSYCHHUB_DB_POOL_RECYCLE", "1800")))
    pool_pre_ping: bool = field(
        default_factory=lambda: os.getenv("PSYCHHUB_DB_POOL_PRE_PING", "true").lower() in ("true", "1", "yes")
    )
    echo: bool = field(
        default_factory=lambda: os.getenv("PSYCHHUB_DB_ECHO", "false").lower() in ("true", "1", "yes")
    )
    echo_pool: bool = field(
        default_factory=lambda: os.getenv("PSYCHHUB_DB_ECHO_POOL", "false").lower() in ("true", "1", "yes")
    )

    def _normalize_driver(self, raw_url: str, async_driver: bool = False) -> str:
        """Ensure driver scheme points to psycopg 3."""
        target_driver = "postgresql+psycopg_async" if async_driver else "postgresql+psycopg"
        url = make_url(raw_url)
        if url.drivername in ("postgresql", "postgres", "postgresql+psycopg2"):
            url = url.set(drivername=target_driver)
        elif async_driver and url.drivername == "postgresql+psycopg":
            url = url.set(drivername=target_driver)
        elif not async_driver and url.drivername == "postgresql+psycopg_async":
            url = url.set(drivername=target_driver)
        return url.render_as_string(hide_password=False)

    def get_sync_url(self) -> str:
        """Construct synchronous database URL using psycopg 3."""
        if self.url_override:
            return self._normalize_driver(self.url_override, async_driver=False)

        query_params: dict[str, str] = {}
        if self.sslmode:
            query_params["sslmode"] = self.sslmode
        if self.schema and self.schema != "public":
            query_params["options"] = f"-c search_path={self.schema}"

        url_obj = URL.create(
            drivername="postgresql+psycopg",
            username=self.user,
            password=self.password,
            host=self.host,
            port=self.port,
            database=self.name,
            query=query_params,
        )
        return url_obj.render_as_string(hide_password=False)

    def get_async_url(self) -> str:
        """Construct asynchronous database URL using psycopg_async."""
        if self.url_override:
            return self._normalize_driver(self.url_override, async_driver=True)

        query_params: dict[str, str] = {}
        if self.sslmode:
            query_params["sslmode"] = self.sslmode
        if self.schema and self.schema != "public":
            query_params["options"] = f"-c search_path={self.schema}"

        url_obj = URL.create(
            drivername="postgresql+psycopg_async",
            username=self.user,
            password=self.password,
            host=self.host,
            port=self.port,
            database=self.name,
            query=query_params,
        )
        return url_obj.render_as_string(hide_password=False)

    def get_test_url(self, async_driver: bool = False) -> str:
        """Construct URL targeting the isolated test database."""
        if self.test_url_override:
            return self._normalize_driver(self.test_url_override, async_driver=async_driver)

        driver = "postgresql+psycopg_async" if async_driver else "postgresql+psycopg"
        url_obj = URL.create(
            drivername=driver,
            username=os.getenv("PSYCHHUB_TEST_DB_USER", self.user),
            password=os.getenv("PSYCHHUB_TEST_DB_PASSWORD", self.password),
            host=self.host,
            port=self.port,
            database=self.test_db_name,
            query={"sslmode": self.sslmode} if self.sslmode else {},
        )
        return url_obj.render_as_string(hide_password=False)

    def get_url_for_role(self, role_user: str, role_password: str, async_driver: bool = False) -> str:
        """
        Derive a database connection URL for a specific PostgreSQL role
        (e.g., db_migrator, db_reporting, db_test).
        """
        driver = "postgresql+psycopg_async" if async_driver else "postgresql+psycopg"
        url_obj = URL.create(
            drivername=driver,
            username=role_user,
            password=role_password,
            host=self.host,
            port=self.port,
            database=self.name,
            query={"sslmode": self.sslmode} if self.sslmode else {},
        )
        return url_obj.render_as_string(hide_password=False)


# Module-level cached settings instance
_settings: DatabaseSettings | None = None


def get_settings(reload: bool = False) -> DatabaseSettings:
    """Retrieve or instantiate singleton DatabaseSettings."""
    global _settings
    if _settings is None or reload:
        _settings = DatabaseSettings()
    return _settings
```

---

## 4. Engine & Connection Pool Architecture (`psychhub_db/core/engine.py`)

### 4.1 Connection Pool Sizing & Mechanics
PostgreSQL is a process-based database where each backend connection consumes dedicated server memory (typically 5–15 MB per backend process for catalog caches, work_mem, and stack space). Uncontrolled connection creation can quickly exhaust system file descriptors and RAM.

SQLAlchemy’s `QueuePool` provides managed connection pooling:
- **`pool_size` (Default: 10):** The number of permanent connections held in the pool.
- **`max_overflow` (Default: 20):** The ceiling of additional burst connections allowed during traffic spikes. Total maximum concurrent connections = `10 + 20 = 30`.
- **`pool_timeout` (Default: 30.0s):** Seconds to wait for a connection before raising a `TimeoutError`.
- **`pool_recycle` (Default: 1800s / 30 min):** Connections older than 30 minutes are gracefully retired upon checkout. This prevents silent TCP timeout drops across stateful cloud firewalls or NAT gateways.
- **`pool_pre_ping` (Default: True):** Issues a lightweight ping (`SELECT 1`) on checkout to ensure the backend process is alive, transparently replacing disconnected sockets without bubbling errors to callers.

### 4.2 Pool Event Listeners: Preventing Cross-Session Context Contamination
This is the most critical security boundary in connection pool management:

#### The Context Leak Risk
When using pooled connections, the physical TCP connection is reused for multiple successive requests. If a request sets session-level state via `SET app.current_user_id = 'user-A'` (without `LOCAL`), that state remains on the connection. The next checkout of that connection—potentially on behalf of `user-B`—inherits `user-A`'s identity!

#### Multi-Layer Defense-in-Depth
1. **First Line of Defense (Application Layer):** All session context variables are set exclusively inside an active transaction block using PostgreSQL's `SELECT set_config('app.current_user_id', :val, true);` where `is_local=true`. This guarantees that upon `COMMIT` or `ROLLBACK`, PostgreSQL drops the parameters automatically.
2. **Second Line of Defense (Pool Checkin Event Listener):** Whenever a DBAPI connection is checked back into the pool (on session close or transaction completion), our engine listener executes `RESET ALL;` on the raw connection.
   - `RESET ALL;` wipes all runtime configuration variables back to default values.
   - If resetting fails (e.g., due to an aborted socket or backend termination), the connection record is explicitly marked **invalidated** (`connection_record.invalidate()`), causing `QueuePool` to discard the socket and spawn a fresh connection on subsequent checkout.
3. **Third Line of Defense (Pool Connect Event Listener):** Sets standard connection-level invariant settings upon physical creation, including `SET timezone = 'UTC';` and `SET client_encoding = 'UTF8';`.

### 4.3 Complete Code Blueprint: `engine.py`

```python
"""
Database Engine & Connection Pool Module.
Manages SQLAlchemy 2.x Engine creation, connection pooling, and lifecycle event
listeners to guarantee zero context leakage across pooled database connections.
"""

from __future__ import annotations

import logging
from typing import Any
from sqlalchemy import create_engine, event, Engine, text
from sqlalchemy.pool import Pool, QueuePool, NullPool

from psychhub_db.core.config import get_settings, DatabaseSettings, ensure_windows_libpq

logger = logging.getLogger(__name__)

# Ensure Windows libpq DLL is registered before engine creation
ensure_windows_libpq()

# Module-level engine caches
_sync_engine: Engine | None = None


def register_pool_listeners(target_engine: Engine) -> None:
    """
    Attach security and cleanup event listeners to the connection pool.
    Guarantees that session GUCs and transaction states are sanitized between checkouts.
    """

    @event.listens_for(target_engine.pool, "connect")
    def on_connect(dbapi_connection: Any, connection_record: Any) -> None:
        """
        Configure baseline parameters for each newly created physical connection.
        Enforces UTC time zone and UTF-8 encoding.
        """
        try:
            with dbapi_connection.cursor() as cursor:
                cursor.execute("SET timezone = 'UTC';")
                cursor.execute("SET client_encoding = 'UTF8';")
        except Exception as exc:
            logger.warning("Failed to initialize baseline connection settings: %s", exc)

    @event.listens_for(target_engine.pool, "checkin")
    def on_checkin(dbapi_connection: Any, connection_record: Any) -> None:
        """
        Sanitize connection state upon return to the pool.
        Executes RESET ALL to eliminate any lingering session variables (SET vs SET LOCAL),
        custom GUCs (app.current_user_id, app.current_role), or temporary settings.
        If an error occurs, the connection is invalidated to prevent pool poisoning.
        """
        try:
            # Ensure any dangling transaction state is cleared
            if hasattr(dbapi_connection, "in_transaction") and dbapi_connection.in_transaction:
                dbapi_connection.rollback()

            with dbapi_connection.cursor() as cursor:
                cursor.execute("RESET ALL;")
        except Exception as exc:
            logger.warning(
                "Error sanitizing connection on pool checkin; invalidating connection: %s", exc
            )
            connection_record.invalidate()

    @event.listens_for(target_engine.pool, "checkout")
    def on_checkout(dbapi_connection: Any, connection_record: Any, connection_proxy: Any) -> None:
        """
        Diagnostic hook on checkout.
        """
        if logger.isEnabledFor(logging.DEBUG):
            logger.debug("Database connection checked out from pool.")


def create_db_engine(
    url: str | None = None,
    settings: DatabaseSettings | None = None,
    pool_class: type[Pool] | None = None,
    **kwargs: Any,
) -> Engine:
    """
    Create a configured SQLAlchemy 2.x Engine with QueuePool and security listeners.

    Args:
        url: Explicit connection URL. Defaults to settings.get_sync_url().
        settings: DatabaseSettings instance. Defaults to get_settings().
        pool_class: Pool class override (e.g. NullPool for migrations/CLI).
        **kwargs: Additional parameters forwarded to create_engine.
    """
    cfg = settings or get_settings()
    db_url = url or cfg.get_sync_url()

    engine_kwargs: dict[str, Any] = {
        "echo": cfg.echo,
        "echo_pool": cfg.echo_pool,
        "pool_pre_ping": cfg.pool_pre_ping,
    }

    if pool_class is not None:
        engine_kwargs["poolclass"] = pool_class
    elif "sqlite" in db_url:
        # Fallback for lightweight testing
        from sqlalchemy.pool import StaticPool
        engine_kwargs["poolclass"] = StaticPool
    else:
        # PostgreSQL default: QueuePool with sizing
        engine_kwargs.update({
            "poolclass": QueuePool,
            "pool_size": cfg.pool_size,
            "max_overflow": cfg.max_overflow,
            "pool_timeout": cfg.pool_timeout,
            "pool_recycle": cfg.pool_recycle,
        })

    engine_kwargs.update(kwargs)
    engine = create_engine(db_url, **engine_kwargs)

    # Attach pool lifecycle listeners
    register_pool_listeners(engine)

    return engine


def get_engine(reload: bool = False, **kwargs: Any) -> Engine:
    """
    Retrieve or initialize the singleton synchronous Engine.
    """
    global _sync_engine
    if _sync_engine is None or reload:
        if _sync_engine is not None:
            _sync_engine.dispose()
        _sync_engine = create_db_engine(**kwargs)
    return _sync_engine


def dispose_engine() -> None:
    """Dispose singleton engine and all connections in the pool."""
    global _sync_engine
    if _sync_engine is not None:
        _sync_engine.dispose()
        _sync_engine = None
```

---

## 5. Session Management & Transaction Context Manager (`psychhub_db/core/session.py`)

### 5.1 Requirements & Interface Contracts
Per `PROJECT.md` and the dispatch specification, session management must fulfill:
1. **`SessionLocal` Factory:** Configured with `sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)`.
   - `autoflush=False`: Prevents premature flushes from executing partial database writes before application business rules are validated.
   - `expire_on_commit=False`: Prevents SQLAlchemy from reloading model attributes from the database after a commit, allowing models to be used outside the transaction boundary (e.g. in API response serializers) without `DetachedInstanceError`.
2. **`transaction_context` Context Manager:**
   - Signature:
     ```python
     @contextmanager
     def transaction_context(
         user_id: UUID | str | None = None,
         role: str | None = None,
         tenant_id: UUID | str | None = None,
         session: Session | None = None,
         read_only: bool = False,
     ) -> Generator[Session, None, None]
     ```
   - Must set transaction-local RLS variables: `app.current_user_id`, `app.current_role`, `app.current_tenant_id`.
   - Must guarantee atomic commit on normal block exit, rollback on exception, and session cleanup in `finally`.
   - Must support session reuse / nested transactions (savepoints) when an existing session is passed in.
3. **FastAPI Dependency Injection Generator:** Provide `get_db()` and `get_rls_session(...)` helpers.

### 5.2 Deep Dive: PostgreSQL RLS Context Injection via `set_config`

#### Why `set_config(..., true)` instead of `SET LOCAL`?
In standard SQL, setting a parameter takes the form:
```sql
SET LOCAL app.current_user_id = 'c4b1e5a2-9843-4e89-b001-90a8870df201';
```
However, in PostgreSQL, `SET` is a utility statement. In SQLAlchemy and database drivers, utility statements do not accept standard bind parameters (`$1` or `:user_id`), forcing developers into dangerous dynamic string interpolation or custom SQL formatting.

PostgreSQL provides the built-in function `set_config`:
```sql
SELECT set_config(setting_name text, new_value text, is_local boolean);
```
- **`setting_name`:** Custom configuration parameter name (must contain a dot `.`, e.g. `'app.current_user_id'`).
- **`new_value`:** String representation of the parameter.
- **`is_local = true`:** Explicitly limits the setting to the **current active transaction**. When the transaction terminates (`COMMIT` or `ROLLBACK`), PostgreSQL automatically reverts the setting to its prior/default state.
- **Bind Parameters Supported:** Because `set_config` is a function, SQLAlchemy passes parameters safely:
  ```python
  session.execute(
      text("SELECT set_config('app.current_user_id', :uid, true)"),
      {"uid": str(user_id) if user_id else ""},
  )
  ```
- **Single Roundtrip Optimization:** We can set all three context variables in a single SQL statement:
  ```sql
  SELECT
      set_config('app.current_user_id', :user_id, true),
      set_config('app.current_role', :role, true),
      set_config('app.current_tenant_id', :tenant_id, true);
  ```

#### Safe Handling of `None` Values and PostgreSQL Type Casting
In PostgreSQL RLS policies (e.g. `constraints_report.md` §3.3):
```sql
client_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
```
- If `user_id` is `None`, we bind empty string `""`.
- `current_setting('app.current_user_id', true)` returns `""`.
- `NULLIF("", "")` transforms it to `NULL`.
- `NULL::UUID` evaluates safely to `NULL` without raising `invalid input syntax for type uuid: ""`.
- The RLS predicate `client_id = NULL` evaluates to `UNKNOWN` (falsy), securely withholding all restricted rows from unauthenticated callers.

### 5.3 Complete Code Blueprint: `session.py`

```python
"""
Session Management & Transaction Context Module.
Provides session factories, FastAPI dependencies, and transaction context managers
with transaction-local PostgreSQL Row-Level Security (RLS) context scoping.
"""

from __future__ import annotations

import logging
from contextlib import contextmanager
from typing import Generator
from uuid import UUID

from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker

from psychhub_db.core.engine import get_engine

logger = logging.getLogger(__name__)

# Primary sessionmaker factory
# autoflush=False: prevents premature flushes before domain validations
# expire_on_commit=False: retains object state after commit for API serializers
SessionLocal = sessionmaker(
    bind=get_engine(),
    autoflush=False,
    expire_on_commit=False,
    class_=Session,
)


def get_session_factory(engine: Engine | None = None) -> sessionmaker[Session]:
    """
    Get or configure a sessionmaker bound to the given or default engine.
    """
    target_engine = engine or get_engine()
    return sessionmaker(
        bind=target_engine,
        autoflush=False,
        expire_on_commit=False,
        class_=Session,
    )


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
    # Normalize UUIDs to string representation; use empty string for None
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
    Transactional session context manager with automatic RLS context injection.

    Features:
    - Automatically creates a new session if none is provided, ensuring it is closed on exit.
    - If an existing session is passed in, joins the transaction or creates a savepoint.
    - Sets transaction-local RLS variables ('app.current_user_id', 'app.current_role', etc.).
    - In read-only mode, enforces READ ONLY transaction and rolls back on exit.
    - In read-write mode, commits on clean exit and rolls back on unhandled exceptions.

    Yields:
        Session: The active SQLAlchemy session inside an open transaction.
    """
    created_new_session = False
    current_session = session

    if current_session is None:
        session_factory = factory or SessionLocal
        current_session = session_factory()
        created_new_session = True

    try:
        # If the session is already inside a transaction, use begin_nested() (SAVEPOINT)
        if current_session.in_transaction():
            trans_ctx = current_session.begin_nested()
        else:
            trans_ctx = current_session.begin()

        with trans_ctx:
            if read_only:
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
                # Force rollback in read-only mode to guarantee zero state mutation
                current_session.rollback()

    except Exception:
        logger.debug("Exception inside transaction_context; transaction rolled back.")
        raise
    finally:
        if created_new_session:
            current_session.close()


def get_db() -> Generator[Session, None, None]:
    """
    Standard FastAPI dependency providing a plain database session.
    Yields session and guarantees closure in finally block.
    """
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def get_rls_db(
    user_id: UUID | str | None = None,
    role: str | None = None,
    tenant_id: UUID | str | None = None,
) -> Generator[Session, None, None]:
    """
    FastAPI dependency yielding an RLS-scoped transaction session.
    Commits on successful completion, rolls back on exception.
    """
    with transaction_context(user_id=user_id, role=role, tenant_id=tenant_id) as session:
        yield session
```

---

## 6. Security Analysis: Row-Level Security & Context Leakage Prevention

### 6.1 The 4 Threat Vectors of Connection Pooling with RLS

| Vector # | Attack / Failure Scenario | Architectural Mitigation | Where Enforced |
|---|---|---|---|
| **V1: Session-Level Setting Leak** | A developer calls `SET app.current_user_id = '...'` (missing `LOCAL`). The variable survives transaction commit and attaches to the underlying TCP connection in `QueuePool`. | Dual Mitigation: 1) Application code exclusively calls `set_config(..., is_local=true)`. 2) Connection pool `checkin` listener executes `RESET ALL;` upon every return to pool. | `engine.py` (checkin listener) & `session.py` (`set_config`) |
| **V2: Unhandled Abort / Poisoned Connection** | A query fails with a PostgreSQL error (e.g. serialization failure, constraint violation) and the session is closed without clean commit/rollback. | SQLAlchemy's `session.close()` triggers DBAPI rollback. The pool checkin listener executes `RESET ALL;`. If `RESET ALL;` raises any exception, `connection_record.invalidate()` immediately destroys the physical socket. | `engine.py` (checkin error handler) |
| **V3: Unauthenticated / Anonymous Access** | A request does not provide credentials (`user_id=None`). An adversary hopes the connection retains a previously authenticated user's ID. | `transaction_context` explicitly sets `app.current_user_id = ""` and `RESET ALL` guarantees clean default state. RLS policy evaluates `NULLIF('', '')::UUID` $\rightarrow$ `NULL`, returning 0 rows. | `session.py` & PostgreSQL RLS policies |
| **V4: SQL Injection via Parameter Values** | An adversary passes malicious payloads in `user_id` (e.g., `' OR '1'='1`). | Parameterized query: `SELECT set_config('app.current_user_id', :user_id, true)` uses driver bind parameters. String is never concatenated into raw SQL. | `session.py` (`set_transaction_rls_context`) |

### 6.2 Formal RLS Evaluation Flow in PostgreSQL 18.6
When an intake query or safeguarding query is executed:
```sql
-- Client attempting to view intake responses
SELECT * FROM intake_responses;
```
1. Client enters `@contextmanager transaction_context(user_id=U_1, role='client')`.
2. Python executes:
   ```sql
   SELECT
       set_config('app.current_user_id', 'a1b2c3d4-...', true),
       set_config('app.current_role', 'client', true),
       set_config('app.current_tenant_id', '', true);
   ```
3. PostgreSQL evaluates the table RLS policy:
   ```sql
   CREATE POLICY intake_responses_isolation_policy ON intake_responses
   FOR ALL TO db_app
   USING (
       client_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
       OR
       EXISTS (
           SELECT 1 FROM client_professional_relationships cpr
           WHERE cpr.client_id = intake_responses.client_id
             AND cpr.professional_id = (
                 SELECT id FROM professional_profiles 
                 WHERE user_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
             )
             AND cpr.status = 'active'
       )
   );
   ```
4. Only rows matching `client_id = 'a1b2c3d4-...'` are returned.
5. Upon block exit, `COMMIT` occurs.
6. PostgreSQL automatically wipes `app.current_user_id`.
7. Session is closed $\rightarrow$ Connection returns to pool $\rightarrow$ Pool listener runs `RESET ALL;`.
8. Connection is completely pristine for the next caller.

---

## 7. Verification Guidelines & Test Plan

The Lead Database Architect and Database QA Engineer can independently verify this implementation using the following targeted test suite.

### 7.1 Test Matrix

| Test ID | Test Target | Verification Mechanism | Expected Outcome |
|---|---|---|---|
| **T-CORE-01** | `config.py` Defaults | Instantiate `DatabaseSettings()`. | Host is `localhost`, port is `5432`, user is `db_app`, dbname is `psychhub_dev`, driver is `postgresql+psycopg`. |
| **T-CORE-02** | `config.py` URL Percent-Encoding | Set password to `p@ss#word/123!` and call `get_sync_url()`. | Password in URL is properly percent-encoded (`p%40ss%23word%2F123%21`). |
| **T-CORE-03** | `config.py` Dialect Normalization | Set `PSYCHHUB_DB_URL=postgresql://user:pass@host:5432/db`. | `get_sync_url()` outputs `postgresql+psycopg://user:pass@host:5432/db`. |
| **T-CORE-04** | `engine.py` QueuePool Sizing | Inspect `engine.pool`. | `pool.size() == 10`, `pool._max_overflow == 20`, `pre_ping == True`. |
| **T-CORE-05** | `engine.py` Pool Event Listener | Check in a connection where `SET app.test = 'leak'` was executed. | Subsequent checkout of same connection sees `SHOW app.test` as empty/default after `RESET ALL;`. |
| **T-CORE-06** | `session.py` Commit Lifecycle | Insert record inside `transaction_context`. | Record is committed and visible in fresh session after context exit. |
| **T-CORE-07** | `session.py` Rollback Lifecycle | Raise `ValueError` inside `transaction_context`. | Exception propagates; record is rolled back and does not exist in database. |
| **T-CORE-08** | `session.py` RLS Context Scoping | Check `current_setting('app.current_user_id', true)` inside context. | Returns given UUID string during transaction; returns NULL/empty after transaction ends. |
| **T-CORE-09** | `session.py` Read-Only Mode | Attempt write in `transaction_context(read_only=True)`. | Write is rolled back upon exit; database is unmutated. |
| **T-CORE-10** | `session.py` Nested Transactions | Nest `transaction_context` inside an existing session. | Savepoints (`SAVEPOINT`) are used; inner rollback rolls back to savepoint without aborting outer transaction. |

### 7.2 Executable Test Suite Template (`tests/unit/test_core_connection.py`)

```python
"""
Unit and Integration Tests for Core Connection and Session Management.
Can be executed with: pytest tests/unit/test_core_connection.py
"""

import os
import uuid
import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from psychhub_db.core.config import DatabaseSettings, get_settings
from psychhub_db.core.engine import create_db_engine, get_engine
from psychhub_db.core.session import transaction_context, get_session_factory, SessionLocal


class TestDatabaseConfig:
    """Tests for config.py URL construction and normalization."""

    def test_default_connection_parameters(self):
        settings = DatabaseSettings()
        assert settings.host == "localhost"
        assert settings.port == 5432
        assert settings.name == "psychhub_dev"
        assert "postgresql+psycopg://" in settings.get_sync_url()

    def test_url_special_character_escaping(self):
        settings = DatabaseSettings(
            user="user@domain",
            password="p@ss#word/123",
            name="psychhub_dev",
        )
        url = settings.get_sync_url()
        assert "user%40domain" in url
        assert "p%40ss%23word%2F123" in url

    def test_url_override_normalization(self, monkeypatch):
        monkeypatch.setenv("PSYCHHUB_DB_URL", "postgresql://alice:secret@localhost:5432/custom_db")
        settings = DatabaseSettings()
        url = settings.get_sync_url()
        assert url.startswith("postgresql+psycopg://alice:secret@localhost:5432/custom_db")

    def test_test_database_url_generation(self):
        settings = DatabaseSettings()
        test_url = settings.get_test_url()
        assert "psychhub_test" in test_url


class TestTransactionContext:
    """Tests for session.py and transaction_context lifecycle."""

    def test_transaction_commit(self):
        with transaction_context() as session:
            result = session.execute(text("SELECT 1 AS num")).scalar()
            assert result == 1

    def test_transaction_rollback_on_error(self):
        class CustomError(Exception):
            pass

        with pytest.raises(CustomError):
            with transaction_context() as session:
                session.execute(text("SELECT 1"))
                raise CustomError("Intentional failure")

    def test_rls_context_isolation_across_pooled_connections(self):
        """
        Verify that SET LOCAL / set_config does NOT leak across sequential
        checkouts on the same connection pool.
        """
        user_a = uuid.uuid4()
        user_b = uuid.uuid4()

        # Step 1: Execute transaction as User A
        with transaction_context(user_id=user_a, role="client") as session_a:
            val = session_a.execute(text("SELECT current_setting('app.current_user_id', true)")).scalar()
            role = session_a.execute(text("SELECT current_setting('app.current_role', true)")).scalar()
            assert val == str(user_a)
            assert role == "client"

        # Step 2: Execute transaction without specifying user (anonymous)
        # Guarantees that the pooled connection does NOT retain User A's identity
        with transaction_context() as session_b:
            val = session_b.execute(text("SELECT current_setting('app.current_user_id', true)")).scalar()
            role = session_b.execute(text("SELECT current_setting('app.current_role', true)")).scalar()
            # Must be empty or NULL; NEVER User A!
            assert val in ("", None)
            assert role in ("", None)

        # Step 3: Execute transaction as User B
        with transaction_context(user_id=user_b, role="professional") as session_c:
            val = session_c.execute(text("SELECT current_setting('app.current_user_id', true)")).scalar()
            role = session_c.execute(text("SELECT current_setting('app.current_role', true)")).scalar()
            assert val == str(user_b)
            assert role == "professional"
```

---

## 8. Recommendations for the Lead Database Architect Worker

1. **File Placement:**
   - Place `config.py` at `database/src/psychhub_db/core/config.py`.
   - Place `engine.py` at `database/src/psychhub_db/core/engine.py`.
   - Place `session.py` at `database/src/psychhub_db/core/session.py`.
   - Ensure `database/src/psychhub_db/core/__init__.py` re-exports key public interfaces:
     ```python
     from psychhub_db.core.config import get_settings, DatabaseSettings
     from psychhub_db.core.engine import get_engine, create_db_engine, dispose_engine
     from psychhub_db.core.session import (
         SessionLocal,
         get_session_factory,
         transaction_context,
         get_db,
         get_rls_db,
     )
     ```
2. **Alembic `env.py` Integration:**
   - In `database/alembic/env.py`, obtain the migration connection URL via:
     ```python
     from psychhub_db.core.config import get_settings
     # Use db_migrator role credentials if configured, or default sync url
     url = get_settings().get_sync_url()
     ```
   - Use `NullPool` in `env.py` for migration runs so that schema modifications don't hold persistent pooled connections.
3. **Windows Virtual Environment Bootstrap:**
   - Bootstrap `database/venv` using `C:\Program Files\PostgreSQL\18\pgAdmin 4\python\python.exe`.
   - Install testing packages: `pip install pytest pydantic argon2-cffi greenlet`.
