# Milestone 1 Round 2 Handoff Report: Security Roles, Configuration & Session Remediation

**Agent:** `teamwork_explorer` (`explorer_m1_r2_3`)  
**Target Milestone:** Milestone 1 Core Architecture Remediation  
**Recipient:** `teamwork_parent` / `teamwork_worker`  
**Date:** 2026-11-10  

---

## 1. Observation

Direct code inspections, reproduction scripts, and empirical test reports revealed the following:

1. **`roles.sql` (lines 76–81)**:
   ```sql
   GRANT CONNECT ON DATABASE current_database() TO db_migrator;
   ```
   PostgreSQL 18.6 parser raises:
   `ERROR: syntax error at or near "("`
   because DDL commands do not accept function calls in place of identifiers.

2. **`roles.sql` (lines 97–137)**:
   `db_reporting` is granted `USAGE ON SCHEMA public`, but is completely omitted from table/sequence grants in Step 5 and default privileges in Step 6. Consequently, `db_reporting` has 0 table permissions across the schema.

3. **`setup_roles.py` (lines 54–65)**:
   ```python
   create_query = sql.SQL(
       "CREATE ROLE {} WITH LOGIN PASSWORD %s NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT {};"
   ).format(sql.Identifier(role_name), sql.SQL(bypass_flag))
   cur.execute(create_query, (password,))
   ```
   PostgreSQL raises `psycopg.errors.SyntaxError: syntax error at or near "$1"` because DDL statements do not support parameter placeholders (`$1`).

4. **`setup_roles.py` (lines 78–95)**:
   Omitted all table-level `SELECT` grants and `ALTER DEFAULT PRIVILEGES` for `db_reporting`, and omitted all revocations on sensitive tables (present in `roles.sql` Step 7).

5. **`config.py` (line 49) vs `roles.sql` (line 28) vs `setup_roles.py` (line 39)**:
   - `config.py`: `password: str = field(default_factory=lambda: os.getenv("PSYCHHUB_DB_PASSWORD", "db_app_password"))`
   - `roles.sql`: `PASSWORD 'app_dev_secret_2026'`
   - `setup_roles.py`: `"db_app": os.getenv("PSYCHHUB_APP_PASSWORD", "app_dev_secret_2026")`
   Running `DatabaseSettings()` against a database initialized with `roles.sql` fails with `FATAL: password authentication failed for user "db_app"`.

6. **`engine.py` (lines 53–58)**:
   ```python
   if hasattr(dbapi_connection, "in_transaction") and dbapi_connection.in_transaction:
       dbapi_connection.rollback()
   with dbapi_connection.cursor() as cursor:
       cursor.execute("RESET ALL;")
   ```
   Under `psycopg 3`, `psycopg.Connection` has no `in_transaction` attribute (it uses `connection.info.transaction_status`), so this check is dead code. Furthermore, executing `RESET ALL;` on psycopg 3 transitions the connection into `TransactionStatus.INTRANS`. Subsequent checkout operations fail with:
   `psycopg.ProgrammingError: can't change 'autocommit' now: connection in transaction status INTRANS`.
   Additionally, when connections are invalidated, `dbapi_connection` is `None`, causing `AttributeError: 'NoneType' object has no attribute 'cursor'`.

7. **`session.py` (lines 116–141)**:
   ```python
   if current_session.in_transaction():
       trans_ctx = current_session.begin_nested()
   else:
       trans_ctx = current_session.begin()

   with trans_ctx:
       ...
       yield current_session
       if read_only:
           current_session.rollback()
   ```
   Empirical reproduction confirmed that running `transaction_context(session=outer_sess, read_only=True)` inside an existing transaction rolls back the entire root transaction (`outer_session.in_transaction()` becomes `False`), destroying pending outer write mutations.
   Furthermore, executing `SET TRANSACTION READ ONLY;` inside a subtransaction / savepoint raises PostgreSQL error `ERROR: cannot set transaction characteristics within a subtransaction`.

---

## 2. Logic Chain

1. **Role Provisioning Integrity**:
   - `roles.sql` and `setup_roles.py` must produce identical, working least-privilege configurations.
   - Using dynamic PL/pgSQL `format('GRANT CONNECT ON DATABASE %I TO ...', current_database())` resolves the PostgreSQL DDL grammar limitation.
   - Using `from psycopg import sql; sql.Literal(password)` in `setup_roles.py` resolves the `$1` syntax error while protecting against SQL injection.
   - Adding `GRANT SELECT ON ALL TABLES IN SCHEMA public TO db_reporting;` and `ALTER DEFAULT PRIVILEGES ... GRANT SELECT ON TABLES TO db_reporting;` grants read-only analytics access to current and future tables.
   - Executing explicit `REVOKE ALL ON TABLE public.<sensitive_table> FROM db_reporting;` on safeguarding, intake, auth, and credential tables guarantees defense-in-depth isolation for highly sensitive clinical and governance data.

2. **Credential Synchronization**:
   - Aligning `DatabaseSettings.password` default to `"app_dev_secret_2026"` matches `roles.sql` and `setup_roles.py`.
   - Checking `os.getenv("PSYCHHUB_DB_PASSWORD", os.getenv("PSYCHHUB_APP_PASSWORD", "app_dev_secret_2026"))` in both `config.py` and `setup_roles.py` eliminates naming divergence and ensures out-of-the-box local development succeeds.

3. **Pool Checkin Sanitization**:
   - Adding `if dbapi_connection is None: return` prevents `AttributeError` when SQLAlchemy passes `None` for invalidated connections.
   - Inspecting `getattr(getattr(dbapi_connection, "info", None), "transaction_status", None)` allows detecting `TransactionStatus.ACTIVE`, `INTRANS`, or `INERROR` under psycopg 3, executing `rollback()` prior to sanitization.
   - After executing `RESET ALL;`, issuing an immediate `dbapi_connection.rollback()` returns the psycopg 3 connection to `TransactionStatus.IDLE`, allowing subsequent checkouts to safely toggle autocommit and transaction modes without crashing.

4. **Nested Savepoint Isolation**:
   - In SQLAlchemy, calling `trans_ctx.rollback()` on a `NestedTransaction` (returned by `begin_nested()`) rolls back only the savepoint, leaving the outer root transaction intact (`outer_session.in_transaction() == True`).
   - Guarding `if read_only and dialect_name == "postgresql" and not is_nested:` ensures `SET TRANSACTION READ ONLY;` is only issued on the root transaction before queries execute, preventing PostgreSQL subtransaction errors.

---

## 3. Caveats

- In PostgreSQL, `ALTER DEFAULT PRIVILEGES` applies to tables created by the targeted role (`db_migrator`). If tables are created by another role (e.g., superuser `postgres`), default privileges will not apply to those tables unless also configured for that role.
- Dynamic table revocation on sensitive tables (Step 7) checks `IF EXISTS` against `pg_tables`. As new sensitive domain tables are introduced in Milestones 2–7, their table names must be added to the sensitive table list or handled via Alembic migration post-hooks.
- No source code files were directly modified during this explorer phase.

---

## 4. Conclusion

The root causes of all four defect categories have been identified and empirically proven with exact code blueprints prepared for implementation:
1. `roles.sql`: Add dynamic PL/pgSQL block for `current_database()`, add table/sequence `SELECT` grants and default privileges for `db_reporting`.
2. `setup_roles.py`: Use `sql.Literal(password)` for DDL, mirror all `db_reporting` grants, default privileges, and sensitive table revocations.
3. `config.py`: Align default password to `"app_dev_secret_2026"`, support both `PSYCHHUB_DB_PASSWORD` and `PSYCHHUB_APP_PASSWORD` harmoniously.
4. `engine.py`: Add `None` guard, inspect psycopg 3 `info.transaction_status`, execute `RESET ALL;`, and roll back immediately to return connection to `IDLE`.
5. `session.py`: Call `trans_ctx.rollback()` instead of `current_session.rollback()`, and guard `SET TRANSACTION READ ONLY;` with `not is_nested`.

The Worker can execute these changes directly using the drop-in snippets provided in `analysis.md`.

---

## 5. Verification Method

To independently verify these fixes once applied by the Worker:

1. **Unit Test Suite**:
   ```bash
   & "c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\pytest.exe" "c:\Users\Ledisha\Desktop\PsychHub\database\tests\unit" -v
   ```
   All tests must pass (including the new test cases for nested read-only savepoints, password precedence, and pool checkin None-guard).

2. **Nested Savepoint Isolation Test**:
   Execute the reproduction script in Section 4 of `analysis.md`. Verify that `outer_session.in_transaction() == True` and outer uncommitted data persists while nested data is rolled back.

3. **PostgreSQL Role & Syntax Execution**:
   ```bash
   & "c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\python.exe" "c:\Users\Ledisha\Desktop\PsychHub\database\scripts\setup_roles.py"
   ```
   Must execute cleanly with code 0 without syntax errors near `$1` or `(`.

4. **Invalidation Conditions**:
   - If `outer_session.in_transaction()` evaluates to `False` after exiting `transaction_context(read_only=True)`.
   - If `DatabaseSettings().password != "app_dev_secret_2026"`.
   - If `db_reporting` cannot `SELECT` from non-sensitive tables or can read from `safeguarding_cases`.
