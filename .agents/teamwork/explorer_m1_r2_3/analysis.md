# Milestone 1 Round 2 Remediation Analysis: Security Roles, Configuration & Session Lifecycle

**Explorer:** `teamwork_explorer` (`explorer_m1_r2_3`)  
**Target Milestone:** Milestone 1 Architecture & Core Hardening  
**Target Files:**  
- `database/src/psychhub_db/security/roles.sql`  
- `database/scripts/setup_roles.py`  
- `database/src/psychhub_db/core/config.py`  
- `database/src/psychhub_db/core/engine.py`  
- `database/src/psychhub_db/core/session.py`  
- `database/tests/unit/test_core_connection.py`  
**Date:** 2026-11-10  

---

## 1. Executive Summary & Defect Inventory

Reviewer 1, Reviewer 2, and Challenger 2 (executing live empirical tests against PostgreSQL 18.6) revealed four interrelated functional and security defects in the Milestone 1 core database layer:

1. **Privilege & Syntax Gaps in Role Provisioning (`roles.sql` & `setup_roles.py`)**:
   - `db_reporting` was completely omitted from table-level `SELECT` grants and `ALTER DEFAULT PRIVILEGES`, rendering read-only BI analytics non-functional.
   - `roles.sql` line 77: `GRANT CONNECT ON DATABASE current_database()` raises PostgreSQL syntax error near `(` because DDL expects an identifier, not a function call.
   - `setup_roles.py` lines 56 & 62: `CREATE ROLE ... PASSWORD %s` and `ALTER ROLE ... PASSWORD %s` raise syntax error near `$1` because PostgreSQL DDL prohibits parameter placeholders.
   - `setup_roles.py` omitted the explicit revocations on highly sensitive safeguarding/clinical tables present in `roles.sql`.

2. **Configuration & Default Credential Drift (`config.py` vs `roles.sql` vs `setup_roles.py`)**:
   - `config.py` set default password to `"db_app_password"` while `roles.sql` and `setup_roles.py` provisioned `'app_dev_secret_2026'`, causing immediate authentication failure (`FATAL: password authentication failed for user "db_app"`).
   - `config.py` checked `PSYCHHUB_DB_PASSWORD` while `setup_roles.py` checked `PSYCHHUB_APP_PASSWORD`, breaking configuration synchronization when developers set environment variables.

3. **Pool Checkin Sanitization & Driver Status Incompatibility (`engine.py`)**:
   - `hasattr(dbapi_connection, "in_transaction")` is dead code under psycopg 3 (`psycopg.Connection` has no such attribute; status is in `connection.info.transaction_status`).
   - When connections were previously invalidated, `dbapi_connection` is `None` on checkin, causing `AttributeError: 'NoneType' object has no attribute 'cursor'`.
   - Executing `RESET ALL;` on psycopg 3 in non-autocommit mode starts an implicit transaction, leaving the connection in `TransactionStatus.INTRANS`. Subsequent checkouts crash with `can't change 'autocommit' now: connection in transaction status INTRANS`.

4. **Nested Read-Only Savepoint Destruction (`session.py`)**:
   - Inside `transaction_context(session=existing_session, read_only=True)`, calling `current_session.rollback()` destroyed the entire root transaction, wiping out all pending outer write mutations.
   - Calling `SET TRANSACTION READ ONLY;` inside a nested transaction or after statements have executed raises PostgreSQL errors (`ERROR: cannot set transaction characteristics within a subtransaction`).

---

## 2. Deep Dive & Root Cause Analysis

### 2.1 Role Provisioning (`roles.sql` & `setup_roles.py`)

#### A. The `db_reporting` Privilege Omission
In `roles.sql`:
- Lines 93–94 grant `USAGE ON SCHEMA public TO db_reporting;`.
- Lines 98–115 grant table and sequence privileges to `db_migrator`, `db_app`, `db_backup`, and `db_test`, but `db_reporting` was completely omitted.
- Lines 120–136 set default privileges for `db_migrator` and `db_app`, but NOT `db_reporting`.
- Lines 138–162 attempt to revoke table permissions on sensitive tables from `db_reporting`. However, because `db_reporting` was never granted table permissions, this block was a no-op, and `db_reporting` had 0 access to any table.
- In `setup_roles.py`, `db_reporting` was similarly omitted from table grants and default privileges, and Step 7 (sensitive table revocations) was completely absent.

#### B. Dynamic Database Name Syntax in `roles.sql`
PostgreSQL grammar requires:
```sql
GRANT CONNECT ON DATABASE <identifier> TO <role>;
```
Calling `GRANT CONNECT ON DATABASE current_database() TO db_migrator;` results in:
```
ERROR: syntax error at or near "("
LINE 1: GRANT CONNECT ON DATABASE current_database() TO db_migrator;
```
To dynamically grant `CONNECT` on the active database without hardcoding the database name, a PL/pgSQL block using `format('%I', current_database())` must be used.

#### C. DDL Bind Placeholder Syntax in `setup_roles.py`
In PostgreSQL libpq protocol, prepared statements and parameterized queries (`$1`, `$2`, etc.) are only supported for DML (`SELECT`, `INSERT`, `UPDATE`, `DELETE`) and utility statements that allow parameters. `CREATE ROLE` and `ALTER ROLE` do NOT accept parameters. Passing `(password,)` to `cur.execute("CREATE ROLE ... PASSWORD %s", (password,))` causes psycopg to send a parameterized command, raising:
```
psycopg.errors.SyntaxError: syntax error at or near "$1"
```
The correct psycopg 3 pattern is to format safe SQL literals via `from psycopg import sql; sql.Literal(password)`.

---

### 2.2 Credential & Environment Variable Harmonization

#### A. Default Password Discrepancy
- `roles.sql`:
  ```sql
  CREATE ROLE db_app WITH PASSWORD 'app_dev_secret_2026';
  ```
- `setup_roles.py`:
  ```python
  "db_app": os.getenv("PSYCHHUB_APP_PASSWORD", "app_dev_secret_2026")
  ```
- `config.py` (Line 49):
  ```python
  password: str = field(default_factory=lambda: os.getenv("PSYCHHUB_DB_PASSWORD", "db_app_password"))
  ```
Out-of-the-box initialization via `roles.sql` followed by standard `get_settings()` connection immediately fails authentication due to the password mismatch (`"app_dev_secret_2026"` vs `"db_app_password"`).

#### B. Dual Environment Variable Support
Different tools and documentation reference either `PSYCHHUB_DB_PASSWORD` or `PSYCHHUB_APP_PASSWORD`. To ensure seamless developer experience and prevent runtime misconfiguration, both `config.py` and `setup_roles.py` must support both variables with consistent fallback:
```python
os.getenv("PSYCHHUB_DB_PASSWORD", os.getenv("PSYCHHUB_APP_PASSWORD", "app_dev_secret_2026"))
```
Similarly, for the test database user (`db_test`), `config.py` should check:
```python
os.getenv("PSYCHHUB_TEST_DB_PASSWORD", os.getenv("PSYCHHUB_TEST_PASSWORD", "test_dev_secret_2026"))
```

---

### 2.3 Connection Pool Checkin Sanitization (`engine.py`)

#### A. Dead Code on Psycopg 3
In `engine.py` line 54:
```python
if hasattr(dbapi_connection, "in_transaction") and dbapi_connection.in_transaction:
    dbapi_connection.rollback()
```
In `psycopg 3`, `psycopg.Connection` does NOT have an `in_transaction` attribute. It exposes `connection.info.transaction_status`, where:
- `0`: `TransactionStatus.IDLE`
- `1`: `TransactionStatus.ACTIVE`
- `2`: `TransactionStatus.INTRANS`
- `3`: `TransactionStatus.INERROR`
- `4`: `TransactionStatus.UNKNOWN`

Because `hasattr(dbapi_connection, "in_transaction")` is `False`, dangling or aborted transactions were never rolled back before `RESET ALL;`.

#### B. The Invalidation `NoneType` Crash
When a connection is invalidated by SQLAlchemy (e.g., after a connection timeout or dialect disconnect), SQLAlchemy's pool passes `dbapi_connection = None` to checkin listeners in certain edge cases. Calling `hasattr(dbapi_connection, ...)` or `dbapi_connection.cursor()` raises:
```
AttributeError: 'NoneType' object has no attribute 'cursor'
```
A top-level guard `if dbapi_connection is None: return` is mandatory.

#### C. Psycopg 3 Implicit Transaction on `RESET ALL;`
When `cursor.execute("RESET ALL;")` runs on a psycopg connection with `autocommit=False`:
1. PostgreSQL executes `RESET ALL`.
2. Psycopg 3 automatically transitions the connection status from `IDLE` to `INTRANS`.
3. When the connection is checked out for a new request, SQLAlchemy attempts to configure autocommit or start a new transaction.
4. Psycopg 3 rejects the operation:
   ```
   psycopg.ProgrammingError: can't change 'autocommit' now: connection in transaction status INTRANS
   ```
5. **The Solution**: An immediate `dbapi_connection.rollback()` must be executed after `cursor.execute("RESET ALL;")` to return the connection to `TransactionStatus.IDLE` before returning to the pool.

---

### 2.4 Nested Read-Only Savepoint Isolation (`session.py`)

#### A. Outer Write Mutation Destruction
In `session.py` lines 116–141:
```python
if current_session.in_transaction():
    trans_ctx = current_session.begin_nested() # SAVEPOINT
else:
    trans_ctx = current_session.begin()

with trans_ctx:
    ...
    yield current_session

    if read_only:
        current_session.rollback() # BUG: rolls back the entire root transaction!
```
When an existing write session with pending uncommitted changes is passed into `transaction_context(session=outer_sess, read_only=True)`, calling `current_session.rollback()` completely clears the root transaction. All pending outer changes are discarded, and the session's active transaction is terminated.

#### B. Targeted Savepoint Rollback
`trans_ctx = current_session.begin_nested()` returns a `NestedTransaction` (savepoint context). Calling `trans_ctx.rollback()` rolls back ONLY the savepoint (`ROLLBACK TO SAVEPOINT ...`), restoring the session state to the exact point prior to entering the nested context while keeping the outer transaction active (`outer_session.in_transaction() == True`).

When `trans_ctx = current_session.begin()` is used (root transaction), `trans_ctx.rollback()` rolls back the root transaction. Therefore, calling `trans_ctx.rollback()` handles both root and nested contexts correctly!

#### C. PostgreSQL `SET TRANSACTION READ ONLY;` Restriction
In PostgreSQL:
- `SET TRANSACTION` cannot be executed inside a subtransaction / savepoint (`ERROR: cannot set transaction characteristics within a subtransaction`).
- `SET TRANSACTION` cannot be executed after any query has already been executed in the transaction (`ERROR: SET TRANSACTION ISOLATION LEVEL must be called before any query`).
Therefore:
```python
if read_only and dialect_name == "postgresql" and not is_nested:
    current_session.execute(text("SET TRANSACTION READ ONLY;"))
```
For nested transactions, read-only guarantees are enforced by the mandatory `trans_ctx.rollback()` upon exiting the context.

---

## 3. Concrete Code Remediation Blueprints

### 3.1 `database/src/psychhub_db/security/roles.sql`

#### Replacement Chunk 1: Step 2 Database Connection Grants (Dynamic PL/pgSQL)
```sql
-- Step 2: Database Connection Grants (Dynamic SQL to support current_database())
DO $$
DECLARE
    dbname text := current_database();
BEGIN
    EXECUTE format('GRANT CONNECT ON DATABASE %I TO db_migrator;', dbname);
    EXECUTE format('GRANT CONNECT ON DATABASE %I TO db_app;', dbname);
    EXECUTE format('GRANT CONNECT ON DATABASE %I TO db_reporting;', dbname);
    EXECUTE format('GRANT CONNECT ON DATABASE %I TO db_backup;', dbname);
    EXECUTE format('GRANT CONNECT ON DATABASE %I TO db_test;', dbname);
END $$;
```

#### Replacement Chunk 2: Step 5 Table Grants for `db_reporting`
```sql
-- db_app: runtime DML only (No DDL, No Truncate)
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO db_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO db_app;
GRANT EXECUTE ON ALL ROUTINES IN SCHEMA public TO db_app;

-- db_reporting: read-only reporting and BI analytics (No write, no DDL)
GRANT SELECT ON ALL TABLES IN SCHEMA public TO db_reporting;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO db_reporting;

-- db_backup: system-level read-all privileges for pg_dump
GRANT pg_read_all_data TO db_backup;
```

#### Replacement Chunk 3: Step 6 Default Privileges for `db_reporting`
```sql
ALTER DEFAULT PRIVILEGES FOR ROLE db_migrator IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO db_app;

ALTER DEFAULT PRIVILEGES FOR ROLE db_migrator IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO db_app;

ALTER DEFAULT PRIVILEGES FOR ROLE db_migrator IN SCHEMA public
    GRANT EXECUTE ON ROUTINES TO db_app;

ALTER DEFAULT PRIVILEGES FOR ROLE db_migrator IN SCHEMA public
    GRANT SELECT ON TABLES TO db_reporting;

ALTER DEFAULT PRIVILEGES FOR ROLE db_migrator IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO db_reporting;
```

---

### 3.2 `database/scripts/setup_roles.py`

#### Changes:
1. Use `sql.Literal(password)` instead of `%s` bind parameter in `CREATE ROLE` and `ALTER ROLE`.
2. Harmonize environment variable resolution for `db_app` and `db_test`.
3. Add `GRANT SELECT` on tables and sequences for `db_reporting`.
4. Add `ALTER DEFAULT PRIVILEGES` for `db_reporting`.
5. Add sensitive table revocations for `db_reporting`.
6. Add database connection grants using `SELECT current_database()`.

```python
def get_role_credentials() -> dict:
    """Reads role passwords from environment variables with secure development defaults."""
    return {
        "db_migrator": os.getenv("PSYCHHUB_MIGRATOR_PASSWORD", "migrator_dev_secret_2026"),
        "db_app": os.getenv(
            "PSYCHHUB_APP_PASSWORD",
            os.getenv("PSYCHHUB_DB_PASSWORD", "app_dev_secret_2026"),
        ),
        "db_reporting": os.getenv("PSYCHHUB_REPORTING_PASSWORD", "reporting_dev_secret_2026"),
        "db_backup": os.getenv("PSYCHHUB_BACKUP_PASSWORD", "backup_dev_secret_2026"),
        "db_test": os.getenv(
            "PSYCHHUB_TEST_PASSWORD",
            os.getenv("PSYCHHUB_TEST_DB_PASSWORD", "test_dev_secret_2026"),
        ),
    }


def provision_roles(conn: psycopg.Connection, roles: dict) -> None:
    """Provisions roles and assigns least-privilege permissions."""
    with conn.cursor() as cur:
        # Create roles idempotently using sql.Literal to avoid DDL bind parameter errors
        for role_name, password in roles.items():
            cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s;", (role_name,))
            if not cur.fetchone():
                bypass_flag = "BYPASSRLS" if role_name == "db_backup" else "NOBYPASSRLS"
                create_query = sql.SQL(
                    "CREATE ROLE {role} WITH LOGIN PASSWORD {pw} NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT {bypass};"
                ).format(
                    role=sql.Identifier(role_name),
                    pw=sql.Literal(password),
                    bypass=sql.SQL(bypass_flag),
                )
                cur.execute(create_query)
                print(f"[✓] Created role '{role_name}'.")
            else:
                # Update password if role already exists
                cur.execute(
                    sql.SQL("ALTER ROLE {role} WITH PASSWORD {pw};").format(
                        role=sql.Identifier(role_name),
                        pw=sql.Literal(password),
                    )
                )
                print(f"[i] Role '{role_name}' already exists. Password synchronized.")

        # Database connection grants
        cur.execute("SELECT current_database();")
        dbname = cur.fetchone()[0]
        for role_name in roles.keys():
            cur.execute(
                sql.SQL("GRANT CONNECT ON DATABASE {} TO {};").format(
                    sql.Identifier(dbname), sql.Identifier(role_name)
                )
            )

        # Hardening: Revoke default permissions from PUBLIC on public schema
        cur.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC;")
        cur.execute("REVOKE ALL ON SCHEMA public FROM PUBLIC;")

        # Basic schema usage
        cur.execute("GRANT USAGE, CREATE ON SCHEMA public TO db_migrator;")
        cur.execute("GRANT USAGE, CREATE ON SCHEMA public TO db_test;")
        cur.execute("GRANT USAGE ON SCHEMA public TO db_app;")
        cur.execute("GRANT USAGE ON SCHEMA public TO db_reporting;")
        cur.execute("GRANT USAGE ON SCHEMA public TO db_backup;")

        # Grants for db_app (DML only)
        cur.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO db_app;")
        cur.execute("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO db_app;")
        cur.execute("GRANT EXECUTE ON ALL ROUTINES IN SCHEMA public TO db_app;")

        # Grants for db_reporting (Read-only SELECT)
        cur.execute("GRANT SELECT ON ALL TABLES IN SCHEMA public TO db_reporting;")
        cur.execute("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO db_reporting;")

        # Grants for db_backup (Read all)
        cur.execute("GRANT pg_read_all_data TO db_backup;")

        # Default privileges for future tables created by db_migrator
        cur.execute("""
            ALTER DEFAULT PRIVILEGES FOR ROLE db_migrator IN SCHEMA public
                GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO db_app;
            ALTER DEFAULT PRIVILEGES FOR ROLE db_migrator IN SCHEMA public
                GRANT USAGE, SELECT ON SEQUENCES TO db_app;
            ALTER DEFAULT PRIVILEGES FOR ROLE db_migrator IN SCHEMA public
                GRANT EXECUTE ON ROUTINES TO db_app;
            ALTER DEFAULT PRIVILEGES FOR ROLE db_migrator IN SCHEMA public
                GRANT SELECT ON TABLES TO db_reporting;
            ALTER DEFAULT PRIVILEGES FOR ROLE db_migrator IN SCHEMA public
                GRANT USAGE, SELECT ON SEQUENCES TO db_reporting;
        """)

        # Step 7: Explicit sensitive table revocations for db_reporting
        sensitive_tables = [
            "safeguarding_cases",
            "safeguarding_case_assignments",
            "safeguarding_events",
            "safeguarding_evidence_references",
            "intake_submissions",
            "intake_responses",
            "auth_sessions",
            "email_verifications",
            "password_resets",
            "security_events",
            "credential_documents",
        ]
        for tbl in sensitive_tables:
            cur.execute(
                "SELECT 1 FROM pg_tables WHERE schemaname = 'public' AND tablename = %s;",
                (tbl,),
            )
            if cur.fetchone():
                cur.execute(
                    sql.SQL("REVOKE ALL ON TABLE public.{} FROM db_reporting;").format(
                        sql.Identifier(tbl)
                    )
                )

        # Grant db_app membership to db_test for role assumption
        cur.execute("GRANT db_app TO db_test;")

        print("[✓] Least-privilege role permissions and default privileges successfully configured.")
```

---

### 3.3 `database/src/psychhub_db/core/config.py`

#### Changes:
1. Update `password` default to `"app_dev_secret_2026"`.
2. Check `PSYCHHUB_DB_PASSWORD` and `PSYCHHUB_APP_PASSWORD` harmoniously.
3. Update `get_test_url` password lookup to check `PSYCHHUB_TEST_DB_PASSWORD` and `PSYCHHUB_TEST_PASSWORD`.

```python
    # Connection parameters
    host: str = field(default_factory=lambda: os.getenv("PSYCHHUB_DB_HOST", "localhost"))
    port: int = field(default_factory=lambda: int(os.getenv("PSYCHHUB_DB_PORT", "5432")))
    user: str = field(default_factory=lambda: os.getenv("PSYCHHUB_DB_USER", "db_app"))
    password: str = field(
        default_factory=lambda: os.getenv(
            "PSYCHHUB_DB_PASSWORD",
            os.getenv("PSYCHHUB_APP_PASSWORD", "app_dev_secret_2026"),
        )
    )
    name: str = field(default_factory=lambda: os.getenv("PSYCHHUB_DB_NAME", "psychhub_dev"))
    schema: str = field(default_factory=lambda: os.getenv("PSYCHHUB_DB_SCHEMA", "public"))
    sslmode: str = field(default_factory=lambda: os.getenv("PSYCHHUB_DB_SSLMODE", "prefer"))
```

And in `get_test_url()`:
```python
        test_user = os.getenv("PSYCHHUB_TEST_DB_USER", os.getenv("PSYCHHUB_TEST_USER", "db_test"))
        test_pw = os.getenv(
            "PSYCHHUB_TEST_DB_PASSWORD",
            os.getenv("PSYCHHUB_TEST_PASSWORD", "test_dev_secret_2026"),
        )
        url_obj = URL.create(
            drivername=driver,
            username=test_user,
            password=test_pw,
            host=self.host,
            port=self.port,
            database=self.test_db_name,
            query={"sslmode": self.sslmode} if self.sslmode else {},
        )
```

---

### 3.4 `database/src/psychhub_db/core/engine.py`

#### Changes:
In `on_checkin`:
1. Check `if dbapi_connection is None: return`.
2. Check `info.transaction_status`:
   - If not `IDLE` (0) or if in error / in transaction, execute `rollback()`.
   - Fall back to `hasattr(dbapi_connection, "in_transaction")` / `hasattr(dbapi_connection, "rollback")`.
3. Execute `RESET ALL;`.
4. In psycopg 3, executing `RESET ALL;` puts the connection into `INTRANS`. Immediately execute `rollback()` to restore the connection to `TransactionStatus.IDLE` before checkin completes.
5. Invalidate connection on error.

```python
    @event.listens_for(target_engine.pool, "checkin")
    def on_checkin(dbapi_connection: Any, connection_record: Any) -> None:
        """
        Sanitize connection state upon return to the pool.
        Executes RESET ALL to eliminate any lingering session variables (SET vs SET LOCAL),
        custom GUCs (app.current_user_id, app.current_role), or temporary settings.
        If an error occurs, the connection is invalidated to prevent pool poisoning.
        """
        if dbapi_connection is None:
            return

        try:
            # Check transaction status using psycopg 3 info if available
            info = getattr(dbapi_connection, "info", None)
            tx_status = getattr(info, "transaction_status", None)

            if tx_status is not None:
                # In psycopg 3: IDLE = 0, ACTIVE = 1, INTRANS = 2, INERROR = 3, UNKNOWN = 4
                if tx_status != 0:  # Not IDLE: roll back active or failed transaction
                    dbapi_connection.rollback()
            elif hasattr(dbapi_connection, "in_transaction") and dbapi_connection.in_transaction:
                dbapi_connection.rollback()
            elif hasattr(dbapi_connection, "rollback"):
                dbapi_connection.rollback()

            # Execute RESET ALL to eliminate any session-level GUCs or temporary settings
            with dbapi_connection.cursor() as cursor:
                cursor.execute("RESET ALL;")

            # Under psycopg 3 in non-autocommit mode, executing RESET ALL begins an implicit
            # transaction (INTRANS). Roll back immediately to return connection to IDLE status.
            if hasattr(dbapi_connection, "rollback"):
                dbapi_connection.rollback()

        except Exception as exc:
            logger.warning(
                "Error sanitizing connection on pool checkin; invalidating connection: %s", exc
            )
            connection_record.invalidate()
```

---

### 3.5 `database/src/psychhub_db/core/session.py`

#### Changes:
1. Track `is_nested = current_session.in_transaction()`.
2. Guard `SET TRANSACTION READ ONLY;` with `and not is_nested`.
3. In `read_only` mode, call `trans_ctx.rollback()` instead of `current_session.rollback()`.
   - When nested, `trans_ctx.rollback()` rolls back only the savepoint, preserving outer uncommitted write transactions.
   - When root, `trans_ctx.rollback()` rolls back the root transaction.
4. Add clear warning docstrings on `get_rls_db` regarding parameter injection in FastAPI routes.

```python
    is_nested = current_session.in_transaction()
    if is_nested:
        trans_ctx = current_session.begin_nested()
    else:
        trans_ctx = current_session.begin()

    try:
        with trans_ctx:
            bind = current_session.get_bind()
            dialect_name = bind.dialect.name if bind else "postgresql"

            # SET TRANSACTION READ ONLY can only be executed before queries in root transactions.
            # PostgreSQL prohibits SET TRANSACTION within subtransactions / savepoints.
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
                # Roll back only the current transaction/savepoint context.
                # Calling trans_ctx.rollback() preserves outer write transactions when nested.
                trans_ctx.rollback()

    except Exception:
        logger.debug("Exception inside transaction_context; transaction rolled back.")
        raise
    finally:
        if created_new_session:
            current_session.close()
```

---

## 4. Test Verification Blueprint

The Worker must add test cases to `database/tests/unit/test_core_connection.py` covering:

1. **Default Credential Alignment**:
   ```python
   def test_default_password_matches_roles_sql(self):
       settings = DatabaseSettings()
       assert settings.password == "app_dev_secret_2026"
   ```

2. **Dual Environment Variable Support**:
   ```python
   def test_password_env_variable_precedence(self, monkeypatch):
       monkeypatch.delenv("PSYCHHUB_DB_PASSWORD", raising=False)
       monkeypatch.setenv("PSYCHHUB_APP_PASSWORD", "custom_app_secret")
       settings = DatabaseSettings()
       assert settings.password == "custom_app_secret"

       monkeypatch.setenv("PSYCHHUB_DB_PASSWORD", "custom_db_secret")
       settings = DatabaseSettings()
       assert settings.password == "custom_db_secret"
   ```

3. **Nested Read-Only Savepoint Isolation**:
   ```python
   def test_nested_transaction_read_only_savepoint(self, test_session_factory):
       """Verifies read_only=True in a nested transaction rolls back only the savepoint, preserving outer transaction."""
       with test_session_factory() as outer_session:
           with outer_session.begin():
               outer_session.execute(text("INSERT INTO items (id, value) VALUES ('10', 'OuterData');"))

               # Read-only nested transaction
               with transaction_context(session=outer_session, read_only=True) as nested_session:
                   nested_session.execute(text("INSERT INTO items (id, value) VALUES ('11', 'InnerMutation');"))

               # Outer session remains active
               assert outer_session.in_transaction()

           # Verify outer committed, inner rolled back
           row_outer = outer_session.execute(text("SELECT value FROM items WHERE id = '10';")).fetchone()
           row_inner = outer_session.execute(text("SELECT value FROM items WHERE id = '11';")).fetchone()
           assert row_outer is not None
           assert row_outer[0] == "OuterData"
           assert row_inner is None
   ```

4. **Pool Checkin Sanitization Logic**:
   ```python
   def test_pool_checkin_none_connection_guard(self):
       """Verifies pool checkin listener safely handles None dbapi_connection."""
       from psychhub_db.core.engine import get_engine
       # Call listener directly with None
       engine = get_engine()
       # Should not raise AttributeError
       engine.pool.dispatch.checkin(None, None)
   ```

---

## 5. Summary Matrix of Findings & Actions

| Area | Current State | Failure Mechanism | Required Fix |
|---|---|---|---|
| `roles.sql` Step 2 | `GRANT CONNECT ON DATABASE current_database()` | Syntax error near `(` | Wrap in `DO $$ ... EXECUTE format(...) $$;` |
| `roles.sql` Step 5 & 6 | `db_reporting` omitted from table & seq grants | Reporting user has 0 table read permissions | Add `GRANT SELECT` on tables/sequences and `ALTER DEFAULT PRIVILEGES` |
| `setup_roles.py` DDL | `CREATE ROLE ... PASSWORD %s` | Syntax error near `$1` (DDL rejects bind params) | Use `sql.Literal(password)` via `psycopg.sql` |
| `setup_roles.py` Grants | Omitted `db_reporting` and sensitive table revocations | Inconsistent with `roles.sql` | Mirror `roles.sql` grants and sensitive table revocations |
| `config.py` vs `roles.sql` | Default password `"db_app_password"` vs `"app_dev_secret_2026"` | Authentication failure on out-of-the-box run | Standardize default password to `"app_dev_secret_2026"` |
| `config.py` Env Vars | Checks only `PSYCHHUB_DB_PASSWORD` | Inconsistent with `setup_roles.py` | Support both `PSYCHHUB_DB_PASSWORD` and `PSYCHHUB_APP_PASSWORD` |
| `engine.py` Pool Checkin | `hasattr(conn, 'in_transaction')` | Dead code on psycopg 3; leaves connection in `INTRANS` after `RESET ALL;` | Check `conn.info.transaction_status`, add `None` guard, roll back after `RESET ALL;` |
| `session.py` Nested Read-Only | Calls `current_session.rollback()` | Rolls back outer root transaction, losing pending writes | Call `trans_ctx.rollback()`, guard `SET TRANSACTION READ ONLY` with `not is_nested` |
