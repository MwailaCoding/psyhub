# Milestone 1 Handoff Report: Reviewer 2 (Security, Types & Concurrency Primitives)

**Agent:** `teamwork_reviewer` (Reviewer 2 / Adversarial Critic)  
**Parent / Recipient:** Orchestrator (`4d6e72f0-a50d-4a86-a498-7770bf2e5b96`)  
**Milestone:** M1 — Core Foundation & Environment Scaffolding  
**Date:** 2026-11-10  
**Artifact Path:** `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\reviewer_m1_2\handoff.md`  
**Detailed Review Path:** `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\reviewer_m1_2\review.md`  
**Gate Verdict:** **REQUEST_CHANGES**

---

## 1. Observation

1. **Unit Test Suite Execution**:
   - Executed:
     ```powershell
     & "c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\pytest.exe" "c:\Users\Ledisha\Desktop\PsychHub\database\tests\unit" -v
     ```
   - Result: Exit code 0, 32 passed in 0.82s.
   - Verbatim summary:
     ```text
     database\tests\unit\test_base_mixins.py (6 passed)
     database\tests\unit\test_core_connection.py (14 passed)
     database\tests\unit\test_custom_types.py (12 passed)
     ============================= 32 passed in 0.82s ==============================
     ```

2. **Integrity Check**:
   - Inspected: `src/psychhub_db/core/types.py`, `src/psychhub_db/core/session.py`, `src/psychhub_db/core/engine.py`, `src/psychhub_db/core/base.py`, `src/psychhub_db/core/config.py`, `src/psychhub_db/security/roles.sql`.
   - Verified that no hardcoded test answers, fake facade classes, or mock bypasses exist in implementation code.

3. **Adversarial Probe on `DateTimeRange` Boundary Bypass**:
   - Inspected `src/psychhub_db/core/types.py`, lines 155–160:
     ```python
     if isinstance(value, Range):
         # Verify bounds are half-open '[)'
         if value.bounds != "[)":
             return make_booking_range(value.lower, value.upper)
         return value
     ```
   - Executed probe:
     ```powershell
     & "c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\python.exe" -c "from datetime import datetime; from psycopg.types.range import Range; from psychhub_db.core.types import DateTimeRange; dtr = DateTimeRange(); bad_range = Range(datetime(2026, 11, 10, 15, 0), datetime(2026, 11, 10, 14, 0), bounds='[)'); processed = dtr.process_bind_param(bad_range, None); print('Result:', processed); print('Tzinfo:', processed.lower.tzinfo)"
     ```
   - Verbatim output:
     ```text
     Result: [2026-11-10 15:00:00, 2026-11-10 14:00:00)
     Tzinfo: None
     ```
   - Finding: A range with negative duration (`start > end`) and naive datetimes was accepted and returned without error.

4. **Missing Table Grants for `db_reporting`**:
   - Inspected `src/psychhub_db/security/roles.sql`, lines 97–137 and `database/scripts/setup_roles.py`, lines 78–95.
   - Verbatim lines 103–106 in `roles.sql`:
     ```sql
     -- db_app: runtime DML only (No DDL, No Truncate)
     GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO db_app;
     GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO db_app;
     GRANT EXECUTE ON ALL ROUTINES IN SCHEMA public TO db_app;
     ```
   - Observation: No `GRANT SELECT ON ALL TABLES IN SCHEMA public TO db_reporting;` exists anywhere in `roles.sql` or `setup_roles.py`. No default privileges are configured for `db_reporting`.

5. **Credential Default Inconsistency**:
   - Inspected `src/psychhub_db/core/config.py`, line 49:
     ```python
     password: str = field(default_factory=lambda: os.getenv("PSYCHHUB_DB_PASSWORD", "db_app_password"))
     ```
   - Inspected `src/psychhub_db/security/roles.sql`, line 28:
     ```sql
     PASSWORD 'app_dev_secret_2026'
     ```
   - Inspected `database/scripts/setup_roles.py`, line 39:
     ```python
     "db_app": os.getenv("PSYCHHUB_APP_PASSWORD", "app_dev_secret_2026")
     ```
   - Observation: Default password in `config.py` (`db_app_password`) differs from `roles.sql` (`app_dev_secret_2026`). Environment variable name in `config.py` (`PSYCHHUB_DB_PASSWORD`) differs from `setup_roles.py` (`PSYCHHUB_APP_PASSWORD`).

6. **NaN Handling in Financial Types**:
   - Executed probe:
     ```powershell
     & "c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\python.exe" -c "from decimal import Decimal; from psychhub_db.core.types import StrictNumeric, Money; print(StrictNumeric().process_bind_param(Decimal('NaN'), None)); print(Money(Decimal('NaN')))"
     ```
   - Output:
     ```text
     NaN
     Money(amount=Decimal('NaN'), currency='KES')
     ```
   - Finding: `Decimal('NaN')` is accepted and propagates through `StrictNumeric` and `Money`.

7. **Psycopg 3 Transaction Status Check in Pool Listener**:
   - Inspected `src/psychhub_db/core/engine.py`, lines 54–55:
     ```python
     if hasattr(dbapi_connection, "in_transaction") and dbapi_connection.in_transaction:
         dbapi_connection.rollback()
     ```
   - Executed:
     ```powershell
     & "c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\python.exe" -c "import psycopg; print(hasattr(psycopg.Connection, 'in_transaction'))"
     ```
   - Verbatim output: `False`.
   - Finding: `psycopg.Connection` has no attribute `in_transaction`; the check is dead code under psycopg 3.

---

## 2. Logic Chain

1. **Zero-Float & Base Types**:
   - Observation 1 and 2 confirm the foundation is genuine and passes unit tests.
   - Observation 6 indicates `StrictNumeric` blocks binary `float`, but allows `Decimal('NaN')`. While not an immediate failure, `NaN` in monetary arithmetic risks silent corruption of financial balances in M5.

2. **Concurrency Integrity Risk in `DateTimeRange`**:
   - Observation 3 proves that `DateTimeRange.process_bind_param` contains a logic branch that bypasses `make_booking_range` when given a `Range` object with bounds `[)`.
   - Consequently, an inverted interval (`start > end`) or naive timestamps are passed directly to PostgreSQL.
   - In M4 (Slot Reservations & Booking), slot reservations rely on GiST exclusion constraints with `tstzrange`. Allowing un-normalized or inverted ranges into the database subverts the core concurrency guarantee required by R3.

3. **Security Architecture & Role Grants**:
   - Observation 4 shows that `db_reporting` was granted `USAGE ON SCHEMA public`, but was omitted from table-level `SELECT` grants and `ALTER DEFAULT PRIVILEGES`.
   - Therefore, `db_reporting` is completely unusable for read-only reporting or analytics out of the box.
   - Observation 5 shows that default credentials do not match between configuration and SQL scripts, leading to immediate authentication failure in fresh developer or CI environments.

4. **Verdict Deduction**:
   - Because `DateTimeRange` is the core type contract for booking concurrency (R3), and `roles.sql` is the core security baseline (R4), these flaws are blocking defects for downstream milestones.
   - Therefore, the gate verdict must be **REQUEST_CHANGES**.

---

## 3. Caveats

1. The defects identified are easily correctable within the existing files (`types.py`, `roles.sql`, `setup_roles.py`, `config.py`, `engine.py`).
2. No live PostgreSQL database server was modified during this review; all observations were verified via unit tests, AST inspection, and CPython interpreter probes.
3. Domain models for Identity and Professional (M2) have not yet been implemented and were not reviewed.

---

## 4. Conclusion

**Gate Verdict: REQUEST_CHANGES**

Milestone 1 work is technically competent, genuine, and close to approval, but requires targeted remediation of:
1. `DateTimeRange.process_bind_param` endpoint and duration validation bypass.
2. Missing `GRANT SELECT ON ALL TABLES` and `ALTER DEFAULT PRIVILEGES` for `db_reporting` in `roles.sql` and `setup_roles.py`.
3. Default password and environment variable name mismatch between `config.py` and `roles.sql`/`setup_roles.py`.
4. Rejection of `Decimal('NaN')` and `Decimal('Infinity')` in `StrictNumeric` and `Money`.
5. Updating connection pool rollback check to inspect `connection.info.transaction_status` for psycopg 3.

---

## 5. Verification Method

To verify whether the requested changes have been properly applied:

1. **Verify `DateTimeRange` Rejects Inverted Naive Ranges**:
   ```powershell
   & "c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\python.exe" -c "from datetime import datetime; from psycopg.types.range import Range; from psychhub_db.core.types import DateTimeRange; dtr = DateTimeRange(); bad = Range(datetime(2026, 11, 10, 15, 0), datetime(2026, 11, 10, 14, 0), bounds='[)'); dtr.process_bind_param(bad, None)"
   ```
   *Expected Outcome*: Must raise `ValueError`.

2. **Verify `DateTimeRange` Normalizes Range Datetimes to UTC**:
   ```powershell
   & "c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\python.exe" -c "from datetime import datetime; from psycopg.types.range import Range; from psychhub_db.core.types import DateTimeRange; dtr = DateTimeRange(); r = Range(datetime(2026, 11, 10, 10, 0), datetime(2026, 11, 10, 11, 0), bounds='[)'); res = dtr.process_bind_param(r, None); assert res.lower.tzinfo is not None; print('UTC OK')"
   ```
   *Expected Outcome*: Prints `UTC OK`.

3. **Verify `roles.sql` Grants to `db_reporting`**:
   Inspect `roles.sql` to confirm:
   - `GRANT SELECT ON ALL TABLES IN SCHEMA public TO db_reporting;`
   - `ALTER DEFAULT PRIVILEGES FOR ROLE db_migrator IN SCHEMA public GRANT SELECT ON TABLES TO db_reporting;`

4. **Verify Unit Test Suite**:
   ```powershell
   & "c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\pytest.exe" "c:\Users\Ledisha\Desktop\PsychHub\database\tests\unit" -v
   ```
   *Expected Outcome*: All unit tests pass.

### Invalidation Conditions:
- `DateTimeRange` accepting `Range(start, end, bounds="[)")` where `start >= end` or timezone is naive.
- `roles.sql` lacking `SELECT` privileges for `db_reporting`.
- Any unit test failure.
