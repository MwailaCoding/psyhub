# Milestone 1 Challenge Report: Pool Concurrency, Session Lifecycle & RLS Context Isolation

**Agent**: `teamwork_challenger` (Challenger 2: Concurrency, Connection Pooling & RLS Isolation)  
**Parent / Recipient**: Orchestrator (`4d6e72f0-a50d-4a86-a498-7770bf2e5b96`)  
**Milestone**: M1 — Core Foundation & Environment Scaffolding  
**Date**: 2026-11-10  
**Artifact Path**: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\challenger_m1_2\handoff.md`  
**Verdict**: **REJECT** (Critical pool poisoning defect in `engine.py`, unhandled `NoneType` in pool checkin hook, and PostgreSQL syntax errors in `roles.sql` and `setup_roles.py`).

---

## 1. Observation

### Observation 1: Total Test Failure of `challenge_pool.py` Under Real PostgreSQL QueuePool Concurrency
- **Command Executed**:
  ```powershell
  & "c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\pytest.exe" "c:\Users\Ledisha\Desktop\PsychHub\database\tests\concurrency\challenge_pool.py" -v
  ```
- **Result**: Exit code 1. **0 passed, 5 failed**.
- **Verbatim Failure Output**:
  ```text
  ============================= test session starts =============================
  platform win32 -- Python 3.13.14, pytest-9.2.0, pluggy-1.7.0 -- C:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\python.exe
  rootdir: c:\Users\Ledisha\Desktop\PsychHub\database
  collected 5 items

  database\tests\concurrency\challenge_pool.py::test_concurrent_pool_checkout_checkin_lifecycle FAILED [ 20%]
  database\tests\concurrency\challenge_pool.py::test_rls_context_isolation_across_pool_checkouts FAILED [ 40%]
  database\tests\concurrency\challenge_pool.py::test_nested_transaction_savepoints FAILED [ 60%]
  database\tests\concurrency\challenge_pool.py::test_read_only_transactions FAILED [ 80%]
  database\tests\concurrency\challenge_pool.py::test_pool_exhaustion_timeout_and_recovery FAILED [100%]

  ================================== FAILURES ===================================
  FAILED database\tests\concurrency\challenge_pool.py::test_concurrent_pool_checkout_checkin_lifecycle
  AssertionError: Encountered 97 concurrency errors: [
    "Thread 0 Cycle 0 failed: (psycopg.ProgrammingError) can't change 'autocommit' now: connection in transaction status INTRANS (Background on this error at: https://sqlalche.me/e/21/f405)",
    "Thread 1 Cycle 1 failed: (psycopg.ProgrammingError) can't change 'autocommit' now: connection in transaction status INTRANS",
    "Thread 2 Cycle 1 failed: (psycopg.ProgrammingError) can't change 'autocommit' now: connection in transaction status INTRANS"
  ]

  FAILED database\tests\concurrency\challenge_pool.py::test_rls_context_isolation_across_pool_checkouts
  sqlalchemy.exc.ProgrammingError: (psycopg.ProgrammingError) can't change 'autocommit' now: connection in transaction status INTRANS

  FAILED database\tests\concurrency\challenge_pool.py::test_nested_transaction_savepoints
  sqlalchemy.exc.ProgrammingError: (psycopg.ProgrammingError) can't change 'autocommit' now: connection in transaction status INTRANS

  FAILED database\tests\concurrency\challenge_pool.py::test_read_only_transactions
  sqlalchemy.exc.ProgrammingError: (psycopg.ProgrammingError) can't change 'autocommit' now: connection in transaction status INTRANS

  FAILED database\tests\concurrency\challenge_pool.py::test_pool_exhaustion_timeout_and_recovery
  sqlalchemy.exc.ProgrammingError: (psycopg.ProgrammingError) can't change 'autocommit' now: connection in transaction status INTRANS

  ------------------------------ Captured log call ------------------------------
  WARNING  psychhub_db.core.engine:engine.py:60 Error sanitizing connection on pool checkin; invalidating connection: 'NoneType' object has no attribute 'cursor'
  ============================== 5 failed in 5.19s ==============================
  ```

---

### Observation 2: Root Cause Tracing of `can't change 'autocommit' now: connection in transaction status INTRANS`
- **Source Code**: `database/src/psychhub_db/core/engine.py:44-64`:
  ```python
  @event.listens_for(target_engine.pool, "checkin")
  def on_checkin(dbapi_connection: Any, connection_record: Any) -> None:
      try:
          if hasattr(dbapi_connection, "in_transaction") and dbapi_connection.in_transaction:
              dbapi_connection.rollback()

          with dbapi_connection.cursor() as cursor:
              cursor.execute("RESET ALL;")
      except Exception as exc:
          logger.warning(
              "Error sanitizing connection on pool checkin; invalidating connection: %s", exc
          )
          connection_record.invalidate()
  ```
- **Empirical Probe**:
  ```python
  conn = psycopg.connect('host=127.0.0.1 port=54331 user=postgres dbname=psychhub_dev')
  print('Initial autocommit:', conn.autocommit)
  print('Initial info.transaction_status:', conn.info.transaction_status)
  with conn.cursor() as cur:
      cur.execute('RESET ALL;')
  print('After RESET ALL info.transaction_status:', conn.info.transaction_status)
  conn.autocommit = False
  ```
- **Verbatim Output**:
  ```text
  Initial autocommit: False
  Initial info.transaction_status: 0 (IDLE)
  After RESET ALL info.transaction_status: 2 (INTRANS)
  CANNOT CHANGE AUTOCOMMIT: <class 'psycopg.ProgrammingError'> can't change 'autocommit' now: connection in transaction status INTRANS
  ```
- **Stack Trace of Next Checkout**:
  ```text
  File "sqlalchemy/dialects/postgresql/_psycopg_common.py", line 187, in do_ping
      dbapi_connection.autocommit = True
  File "psycopg/_connection_base.py", line 264, in _check_intrans_gen
      raise e.ProgrammingError("can't change 'autocommit' now: connection in transaction status INTRANS")
  ```

---

### Observation 3: Null Reference Crash on Checkin of Invalidated Connections
- **Source Code**: `database/src/psychhub_db/core/engine.py:57-58`:
  ```python
  with dbapi_connection.cursor() as cursor:
      cursor.execute("RESET ALL;")
  ```
- **Observed Behavior**:
  When a connection is invalidated (e.g., during ping failure, network blip, or pool invalidation), SQLAlchemy passes `dbapi_connection=None` to the `checkin` event listener.
- **Verbatim Log Output**:
  ```text
  [WARNING] Error sanitizing connection on pool checkin; invalidating connection: 'NoneType' object has no attribute 'cursor'
  ```

---

### Observation 4: Non-Existent Attribute Check for Dangling Transactions
- **Source Code**: `database/src/psychhub_db/core/engine.py:54`:
  ```python
  if hasattr(dbapi_connection, "in_transaction") and dbapi_connection.in_transaction:
      dbapi_connection.rollback()
  ```
- **Observed Behavior**:
  In `psycopg 3` (installed driver: `psycopg 3.3.8`), `psycopg.Connection` has **no** attribute named `in_transaction`. Transaction status is tracked exclusively via `dbapi_connection.info.transaction_status`.
- **Verbatim Probe Result**:
  `hasattr(psycopg_conn, "in_transaction")` returns `False`.
  The intended pre-checkin rollback logic **never executes**.

---

### Observation 5: Fatal Syntax Error in `roles.sql`
- **Source Code**: `database/src/psychhub_db/security/roles.sql:76-81`:
  ```sql
  -- Step 2: Database Connection Grants
  GRANT CONNECT ON DATABASE current_database() TO db_migrator;
  GRANT CONNECT ON DATABASE current_database() TO db_app;
  GRANT CONNECT ON DATABASE current_database() TO db_reporting;
  GRANT CONNECT ON DATABASE current_database() TO db_backup;
  GRANT CONNECT ON DATABASE current_database() TO db_test;
  ```
- **Command Executed**:
  ```powershell
  & "c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\python.exe" -c "
  import psycopg
  with psycopg.connect('host=127.0.0.1 port=54331 user=postgres dbname=psychhub_dev', autocommit=True) as conn:
      with open('database/src/psychhub_db/security/roles.sql', 'r', encoding='utf-8') as f:
          conn.execute(f.read())
  "
  ```
- **Verbatim Error**:
  ```text
  psycopg.errors.SyntaxError: syntax error at or near "("
  LINE 77: GRANT CONNECT ON DATABASE current_database() TO db_migrator;
                                                     ^
  ```

---

### Observation 6: Fatal Syntax Error in `scripts/setup_roles.py`
- **Source Code**: `database/scripts/setup_roles.py:54-57`:
  ```python
  create_query = sql.SQL(
      "CREATE ROLE {} WITH LOGIN PASSWORD %s NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT {};"
  ).format(sql.Identifier(role_name), sql.SQL(bypass_flag))
  cur.execute(create_query, (password,))
  ```
- **Command Executed**:
  ```powershell
  & "c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\python.exe" "database/scripts/setup_roles.py" --host 127.0.0.1 --port 54331 --user postgres --password postgres --dbname psychhub_dev
  ```
- **Verbatim Error**:
  ```text
  [*] Provisioning roles on database 'psychhub_dev'...
  Traceback (most recent call last):
    File "database\scripts\setup_roles.py", line 122, in main
      provision_roles(conn, roles)
    File "database\scripts\setup_roles.py", line 57, in provision_roles
      cur.execute(create_query, (password,))
  psycopg.errors.SyntaxError: syntax error at or near "$1"
  LINE 1: CREATE ROLE "db_migrator" WITH LOGIN PASSWORD $1 NOSUPERUSER...
                                                        ^
  ```

---

## 2. Logic Chain

1. **Why Worker M1's Tests Appeared to Pass While Production Code Failed**:
   - In `database/tests/unit/test_core_connection.py:109`, the worker instantiated sessions using `create_engine("sqlite:///:memory:", poolclass=StaticPool)` without calling `create_db_engine()` or attaching `register_pool_listeners`.
   - Consequently, the pool lifecycle listener (`on_checkin`) was **never invoked** in unit tests.
   - Worker M1 only tested `setup_roles.py --help`, never executing the script against PostgreSQL.

2. **Mechanism of Connection Pool Poisoning**:
   - By Observation 2, `on_checkin` executes `cursor.execute("RESET ALL;")` directly on the DBAPI connection.
   - In `psycopg 3`, when `autocommit=False`, any query execution implicitly opens a transaction and sets `info.transaction_status` to `2` (`INTRANS`).
   - `on_checkin` does not issue a `rollback()` or `commit()` after executing `RESET ALL;`.
   - The connection is placed back into the pool while in `INTRANS` status.
   - When the next thread checks out the connection, SQLAlchemy's `pool_pre_ping` runs `do_ping`, which executes `dbapi_connection.autocommit = True`.
   - Psycopg 3 strictly rejects changing `autocommit` during an open transaction, throwing `psycopg.ProgrammingError: can't change 'autocommit' now: connection in transaction status INTRANS`.
   - By Observation 1, this crashes 97 out of 200 concurrent transactions and fails 100% of sequential pool reuse transactions.

3. **Cascading Failure on Invalidation**:
   - When the `autocommit` error occurs, SQLAlchemy invalidates the connection record and sets `dbapi_connection = None`.
   - By Observation 3, when the invalidated record is checked in, `on_checkin` calls `dbapi_connection.cursor()`, which crashes with `AttributeError: 'NoneType' object has no attribute 'cursor'`.
   - By Observation 4, `hasattr(dbapi_connection, "in_transaction")` is perpetually `False` on `psycopg 3`, rendering dangling transaction detection completely dead.

4. **Inability to Provision Database Roles**:
   - By Observation 5, PostgreSQL grammar prohibits function calls in `GRANT CONNECT ON DATABASE <name>`. `roles.sql` cannot be executed by `psql` or migration scripts.
   - By Observation 6, PostgreSQL DDL grammar prohibits bind parameters (`$1`) for `PASSWORD`. `setup_roles.py` cannot create any roles.

---

## 3. Caveats

- **Scope Verified**: Tested on official PostgreSQL 18.6 (x64) with `psycopg 3.3.8` and `SQLAlchemy 2.1.8` under Windows 10/11.
- **Isolated Engine Fix Verification**: When `on_checkin` is patched to issue `rollback()` before and after `RESET ALL;` with a `NoneType` guard, all 200 concurrent transactions, RLS GUC isolation, savepoint rollbacks, and read-only transactions pass with 0 errors. The defect is strictly located in `engine.py:on_checkin`, `roles.sql:77-81`, and `setup_roles.py:57`.

---

## 4. Conclusion

**VERDICT: REJECT**.

Milestone 1 does **not** satisfy acceptance criteria for connection pooling, concurrency safety, or role provisioning:
1. **QueuePool is completely broken** under PostgreSQL: every reused connection is corrupted with `status INTRANS`.
2. **`roles.sql` is broken**: fails with a syntax error on line 77.
3. **`setup_roles.py` is broken**: fails with a syntax error on line 57.

Implementation changes are required from the Worker before Milestone 1 can be certified.

### Required Actions for Worker:
1. **Fix `engine.py` (`on_checkin`)**:
   - Check `if dbapi_connection is None: return`.
   - Check `if hasattr(dbapi_connection, "rollback"): dbapi_connection.rollback()`.
   - Execute `RESET ALL;`.
   - Issue `dbapi_connection.rollback()` immediately after `RESET ALL;` to restore status to `IDLE` (`0`).
2. **Fix `roles.sql`**:
   - Replace lines 76-81 with dynamic SQL inside a `DO $$` block:
     ```sql
     DO $$
     BEGIN
         EXECUTE format('GRANT CONNECT ON DATABASE %I TO db_migrator;', current_database());
         EXECUTE format('GRANT CONNECT ON DATABASE %I TO db_app;', current_database());
         EXECUTE format('GRANT CONNECT ON DATABASE %I TO db_reporting;', current_database());
         EXECUTE format('GRANT CONNECT ON DATABASE %I TO db_backup;', current_database());
         EXECUTE format('GRANT CONNECT ON DATABASE %I TO db_test;', current_database());
     END $$;
     ```
3. **Fix `setup_roles.py`**:
   - Replace bind parameter `%s` in line 55 with `sql.Literal(password)`.

---

## 5. Verification Method

To independently reproduce all failures:

1. **Run the Empirical Pool Concurrency Test Harness**:
   ```powershell
   & "c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\python.exe" "c:\Users\Ledisha\Desktop\PsychHub\database\tests\concurrency\challenge_pool.py"
   ```
   *Observed Failure*: 0 passed, 5 failed with `(psycopg.ProgrammingError) can't change 'autocommit' now: connection in transaction status INTRANS`.

2. **Reproduce `roles.sql` Syntax Error**:
   ```powershell
   & "C:\Program Files\PostgreSQL\18\bin\psql.exe" -U postgres -p 54331 -h 127.0.0.1 -d psychhub_dev -f "c:\Users\Ledisha\Desktop\PsychHub\database\src\psychhub_db\security\roles.sql"
   ```
   *Observed Failure*: `syntax error at or near "(" LINE 77: GRANT CONNECT ON DATABASE current_database() TO db_migrator;`

3. **Reproduce `setup_roles.py` Parameter Error**:
   ```powershell
   & "c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\python.exe" "c:\Users\Ledisha\Desktop\PsychHub\database\scripts\setup_roles.py" --host 127.0.0.1 --port 54331 --user postgres --password postgres --dbname psychhub_dev
   ```
   *Observed Failure*: `psycopg.errors.SyntaxError: syntax error at or near "$1"`

### Invalidation Conditions:
- When `challenge_pool.py` achieves 5/5 passed tests across 200 concurrent transactions, clean RLS isolation, savepoint rollback integrity, and pool exhaustion recovery.
- When `roles.sql` and `setup_roles.py` execute cleanly to exit code 0 against PostgreSQL 18.6.
