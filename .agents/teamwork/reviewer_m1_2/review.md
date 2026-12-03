# Code Review & Adversarial Analysis: Milestone 1 (Security, Types & Concurrency Primitives)

**Reviewer:** `teamwork_reviewer` (Reviewer 2)  
**Target:** Milestone 1 Core Database Architecture (`database/`)  
**Worker Under Review:** `worker_m1`  
**Date:** 2026-11-10  
**Verdict:** **REQUEST_CHANGES**

---

## 1. Executive Summary

Milestone 1 delivers a well-structured standalone Python database package (`database/`) with clean SQLAlchemy 2.x patterns, Alembic configuration, deterministic naming conventions, and 32 passing unit tests. 

Importantly, **NO integrity violations were detected**:
- No hardcoded test results or fake implementations exist.
- Mixins, session lifecycle managers, and custom types implement real logic.
- The unit test suite was independently run and verified: 32 tests passed in 0.82s.

However, rigorous adversarial stress-testing revealed **two major functional/security defects** and **several secondary configuration/edge-case issues** that must be addressed before proceeding to Milestone 2:
1. **Critical Concurrency/Type Flaw**: `DateTimeRange.process_bind_param` completely bypasses UTC normalization, boundary ordering (`start < end`), and unbounded checks whenever it receives a pre-existing `psycopg.types.range.Range` object with bounds `[)`. Inverted, naive, or empty ranges pass through unvalidated.
2. **Security & Role Privilege Omission**: `roles.sql` (and `setup_roles.py`) omits `GRANT SELECT ON ALL TABLES` and `ALTER DEFAULT PRIVILEGES ... GRANT SELECT` for `db_reporting`. As written, the `db_reporting` role has zero read access to any table in the schema.
3. **Configuration & Default Drift**: Inconsistent default passwords and environment variable names between `config.py` (`db_app_password` / `PSYCHHUB_DB_PASSWORD`) and `roles.sql` / `setup_roles.py` (`app_dev_secret_2026` / `PSYCHHUB_APP_PASSWORD`) break default database connectivity.
4. **FastAPI Security Architecture**: `get_rls_db` exposes raw unvalidated parameters (`user_id`, `role`, `tenant_id`) which FastAPI binds to URL query parameters by default, enabling privilege escalation if consumed directly as `Depends(get_rls_db)`.

---

## 2. Gate Verdict

```
GATE VERDICT: REQUEST_CHANGES
```

The foundations are solid, but because `DateTimeRange` is the core primitive safeguarding PostgreSQL GiST booking concurrency against overlapping reservations, and `roles.sql` is the core security baseline, these defects must be rectified before downstream milestones build upon them.

---

## 3. Verified Claims

| Feature / Claim | Verification Method | Result | Notes |
|---|---|---|---|
| Zero-float financial arithmetic | Inspected `StrictNumeric` & `Money`; probed with `float`, `int`, `Decimal`, `str`, `bool` | **PASS** | `float` strictly raises `TypeError`. Quantizes with `ROUND_HALF_EVEN`. `bool` rejected. |
| `make_booking_range` direct enforcement | Probed with naive dt, reversed dt (`start > end`), equal dt (`start == end`) | **PASS** | Explicitly raises `ValueError` on `start >= end`. Localizes naive datetimes to UTC. Emits `[)`. |
| Connection pool isolation & GUC sanitation | Inspected `transaction_context` and `engine.py` pool event listeners | **PASS** | Uses `set_config(..., is_local=true)` for transaction scope; executes `RESET ALL;` on pool `checkin`; invalidates connection on failure. |
| `db_app` blocked from DDL and Superuser | Inspected `roles.sql` role definitions and grants | **PASS** | `NOSUPERUSER`, `NOBYPASSRLS`, `USAGE` only on `public` (no `CREATE` on schema), `SELECT, INSERT, UPDATE, DELETE` only on tables. |
| Unit Test Suite Execution | Ran `pytest database/tests/unit -v` via virtual environment | **PASS** | 32/32 tests passed in 0.82 seconds. |
| Standalone Package & Importability | Imported `psychhub_db.core` exports from `database/venv` | **PASS** | All symbols export cleanly without C-extension DLL lookup errors. |

---

## 4. Findings & Adversarial Vulnerabilities

### [CRITICAL] Finding 1: `DateTimeRange` Bypasses UTC Normalization and Duration Validation on `Range` Inputs

- **Location:** `database/src/psychhub_db/core/types.py`, lines 155–160:
  ```python
  if isinstance(value, Range):
      # Verify bounds are half-open '[)'
      if value.bounds != "[)":
          return make_booking_range(value.lower, value.upper)
      return value
  ```
- **Vulnerability Mechanism:**
  If a caller passes a `psycopg.types.range.Range` instance that already has `bounds="[)"`, `DateTimeRange.process_bind_param` takes the bypass branch and returns `value` as-is. It **fails to call** `make_booking_range(value.lower, value.upper)`.
- **Stress-Test Reproduction:**
  ```python
  from datetime import datetime
  from psycopg.types.range import Range
  from psychhub_db.core.types import DateTimeRange

  dtr = DateTimeRange()
  # Inverted duration and naive datetimes:
  bad_range = Range(datetime(2026, 11, 10, 15, 0), datetime(2026, 11, 10, 14, 0), bounds="[)")
  processed = dtr.process_bind_param(bad_range, None)
  
  # Result: [2026-11-10 15:00:00, 2026-11-10 14:00:00)
  # processed.lower.tzinfo is None (Naive!)
  # processed.lower > processed.upper (Inverted/Negative duration!)
  ```
- **Impact:**
  Downstream booking models and API layers creating `Range(start, end, bounds="[)")` can bypass timezone localization and duration checks, persisting naive timestamps and invalid or empty ranges that subvert PostgreSQL GiST exclusion constraints (`btree_gist`).
- **Required Fix:**
  Always validate endpoints and enforce bounded, positive, UTC intervals, regardless of whether `value.bounds == "[)"`:
  ```python
  if isinstance(value, Range):
      if value.lower is None or value.upper is None:
          raise ValueError("Booking ranges must be bounded on both ends")
      return make_booking_range(value.lower, value.upper)
  ```

---

### [MAJOR] Finding 2: `roles.sql` and `setup_roles.py` Completely Omit Table `SELECT` Grants for `db_reporting`

- **Location:** `database/src/psychhub_db/security/roles.sql` (lines 97–137) and `database/scripts/setup_roles.py` (lines 78–95).
- **Vulnerability Mechanism:**
  In `roles.sql`, `db_reporting` is granted `USAGE` on schema `public`, but **never** receives `GRANT SELECT ON ALL TABLES IN SCHEMA public TO db_reporting;` in Step 5, nor is `db_reporting` included in `ALTER DEFAULT PRIVILEGES` in Step 6.
  In Step 7, the script attempts to revoke permissions on sensitive tables from `db_reporting`, but `db_reporting` has no table permissions in the first place.
- **Impact:**
  The `db_reporting` role cannot read any table in the database. Any read-only BI analytics or reporting connection using `db_reporting` fails immediately with permission denied.
- **Required Fix:**
  Add the missing grants in `roles.sql` and `setup_roles.py`:
  ```sql
  -- Step 5: Table and Sequence Grants for db_reporting
  GRANT SELECT ON ALL TABLES IN SCHEMA public TO db_reporting;
  GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO db_reporting;

  -- Step 6: Default Privileges for db_reporting
  ALTER DEFAULT PRIVILEGES FOR ROLE db_migrator IN SCHEMA public
      GRANT SELECT ON TABLES TO db_reporting;
  ALTER DEFAULT PRIVILEGES FOR ROLE db_migrator IN SCHEMA public
      GRANT USAGE, SELECT ON SEQUENCES TO db_reporting;
  ```

---

### [MAJOR] Finding 3: `get_rls_db` Parameter Injection Risk in FastAPI

- **Location:** `database/src/psychhub_db/core/session.py`, lines 162–173.
  ```python
  def get_rls_db(
      user_id: UUID | str | None = None,
      role: str | None = None,
      tenant_id: UUID | str | None = None,
  ) -> Generator[Session, None, None]:
      """FastAPI dependency yielding an RLS-scoped transaction session."""
      with transaction_context(user_id=user_id, role=role, tenant_id=tenant_id) as session:
          yield session
  ```
- **Vulnerability Mechanism:**
  In FastAPI, any parameter on a dependency function without a `Depends(...)` or `Security(...)` marker is treated as an HTTP query parameter by default. If an endpoint uses `db: Session = Depends(get_rls_db)`, FastAPI will parse `?user_id=...&role=...` from the query string.
- **Impact:**
  An unauthenticated client could supply `?role=safeguarding_lead` or `?role=admin` in the HTTP query string to set `app.current_role` to an elevated role within the database transaction.
- **Required Fix:**
  Clarify in docstrings and documentation that `get_rls_db` cannot be used as a top-level unparameterized FastAPI route dependency, or rewrite `get_rls_db` to take a security context provider or request state, e.g.:
  ```python
  # Ensure role/user_id cannot be bound as query parameters
  ```

---

### [MEDIUM] Finding 4: Inconsistent Default Passwords and Environment Variable Names

- **Location:** `database/src/psychhub_db/core/config.py` (line 49) vs `database/src/psychhub_db/security/roles.sql` (line 28) and `database/scripts/setup_roles.py` (line 39).
- **Discrepancy:**
  - `config.py`: `os.getenv("PSYCHHUB_DB_PASSWORD", "db_app_password")`
  - `roles.sql`: `PASSWORD 'app_dev_secret_2026'`
  - `setup_roles.py`: `os.getenv("PSYCHHUB_APP_PASSWORD", "app_dev_secret_2026")`
- **Impact:**
  Running `DatabaseSettings()` out of the box against a database provisioned by `init_db.py` or `roles.sql` fails with `FATAL: password authentication failed for user "db_app"` because the default passwords do not match, and `config.py` checks `PSYCHHUB_DB_PASSWORD` while `setup_roles.py` checks `PSYCHHUB_APP_PASSWORD`.
- **Required Fix:**
  Standardize the fallback default password to `app_dev_secret_2026` across `config.py`, or have `config.py` check `os.getenv("PSYCHHUB_DB_PASSWORD", os.getenv("PSYCHHUB_APP_PASSWORD", "app_dev_secret_2026"))`.

---

### [MEDIUM] Finding 5: `Decimal('NaN')` Ingestion in `StrictNumeric` and `Money`

- **Location:** `database/src/psychhub_db/core/types.py`, lines 30–55 and lines 77–97.
- **Stress-Test Reproduction:**
  ```python
  from decimal import Decimal
  from psychhub_db.core.types import StrictNumeric, Money

  s = StrictNumeric()
  nan_val = s.process_bind_param(Decimal('NaN'), None)
  # Returns Decimal('NaN')

  m = Money(Decimal('NaN'))
  # Creates Money(amount=Decimal('NaN'), currency='KES')
  ```
- **Impact:**
  `Decimal('NaN')` is not rejected by `isinstance(value, float)` or `.quantize(...)`. Propagating `NaN` into financial operations or double-entry balancing triggers can cause silent calculation errors or unexpected SQL type conversion behavior.
- **Required Fix:**
  Add explicit checks for `value.is_nan()` or `value.is_infinite()` in `StrictNumeric.process_bind_param` and `Money.__post_init__`.

---

### [MINOR] Finding 6: Pool Checkin Transaction Detection Dead Code under `psycopg 3`

- **Location:** `database/src/psychhub_db/core/engine.py`, lines 54–55:
  ```python
  if hasattr(dbapi_connection, "in_transaction") and dbapi_connection.in_transaction:
      dbapi_connection.rollback()
  ```
- **Observation:**
  Under `psycopg 3`, `psycopg.Connection` has no `in_transaction` attribute (it exposes `connection.info.transaction_status`). Therefore `hasattr(dbapi_connection, "in_transaction")` always returns `False`.
- **Mitigation:**
  While `RESET ALL;` executes and connection invalidation protects against corrupted connections, update the condition to also check `hasattr(dbapi_connection, "info") and dbapi_connection.info.transaction_status != TransactionStatus.IDLE`.

---

### [MINOR] Finding 7: `SUPPORTED_CURRENCIES` Defined but Unused

- **Location:** `database/src/psychhub_db/core/types.py`, line 17.
- **Observation:**
  `SUPPORTED_CURRENCIES` is defined, but neither `CurrencyCode` nor `Money` validates against it. They only validate 3-character alphabetic format.
- **Recommendation:**
  Either document that `SUPPORTED_CURRENCIES` is reserved for domain-level validator services or provide a validation toggle on `CurrencyCode`.

---

## 5. Required Actions for Worker

1. **Fix `DateTimeRange.process_bind_param`**: Ensure that passing an existing `Range` object ALWAYS normalizes endpoints to UTC, enforces `start < end`, and verifies both bounds are non-null. Add corresponding unit tests in `test_custom_types.py`.
2. **Fix `roles.sql` and `setup_roles.py`**: Add `GRANT SELECT` on tables and sequences to `db_reporting` and configure corresponding `ALTER DEFAULT PRIVILEGES`.
3. **Synchronize Default Credentials**: Harmonize `DatabaseSettings` default password and environment variable names in `config.py` with `roles.sql` (`app_dev_secret_2026`).
4. **Reject `NaN` and `Infinity`**: Add checks in `StrictNumeric` and `Money` rejecting `value.is_nan()` or `value.is_infinite()`.
5. **Update Pool Checkin Listener**: Check `dbapi_connection.info.transaction_status` for `psycopg 3`.
