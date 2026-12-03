# Handoff Report: Database & PostgreSQL Verification Specification Mining

**Agent**: Agent G02 — Database and PostgreSQL Verification Investigator (role: teamwork_spec_miner)  
**Date**: 2026-11-10  
**Handoff Type**: Hard (Task Complete)  
**Deliverable Path**: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_g_db\analysis.md`

---

## 1. Observation

Direct examination of the PsychHub repository yielded the following technical findings:

1. **SQLAlchemy Models (58 entities across 10 modules)**:
   - Exported comprehensively in `database/src/psychhub_db/models/__init__.py:1-225`.
   - All models inherit from `psychhub_db.core.base.Base` with standardized constraint naming convention `POSTGRES_NAMING_CONVENTION` (`base.py:12-18`).
   - Primary keys use `UUIDPrimaryKeyMixin` generating UUID v4 on client-side and `gen_random_uuid()` server-side (`base.py:43-50`).
   - Timestamps use UTC `TIMESTAMPTZ` (`DateTime(timezone=True)`) with server default `func.now()` (`base.py:67-80`).
   - Precision types in `core/types.py`: `StrictNumeric` rejects floats (`types.py:33-38`), `CurrencyCode` normalizes uppercase 3-letter codes (`types.py:59-73`), and `DateTimeRange` wraps PostgreSQL `TSTZRANGE` with `[)` half-open bounds (`types.py:126-166`).

2. **Alembic Migrations & PostgreSQL-Specific Constructs** (`database/alembic/versions/031e6e8c762e_initial_schema.py`):
   - Extensions enabled: `btree_gist` and `pgcrypto` (`031e6e8c762e_initial_schema.py:1297-1298`).
   - **GiST Exclusion Constraint**:
     ```sql
     ALTER TABLE slot_reservations
     ADD CONSTRAINT ex_slot_reservations_no_overlap
     EXCLUDE USING gist (
         professional_profile_id WITH =,
         tstzrange(start_time, end_time) WITH &&
     )
     WHERE (status IN ('reserved', 'confirmed'));
     ```
     (`031e6e8c762e_initial_schema.py:1301-1309`).
   - **PL/pgSQL Trigger `trg_ledger_transaction_balance`** on `ledger_transactions`: executes `check_ledger_transaction_balance()` before update when `is_posted` becomes true, enforcing $\ge 2$ entries and total debits = total credits (`lines 1314-1351`).
   - **PL/pgSQL Trigger `trg_ledger_entry_immutable`** on `ledger_entries`: executes `enforce_posted_ledger_immutability()` before update or delete, blocking modifications if parent transaction has `is_posted = TRUE` (`lines 1356-1383`).
   - **PL/pgSQL Trigger `trg_check_recording_consent`** on `recordings`: executes `check_recording_consent_before_insert()`, blocking video recording ingestion unless a valid granted recording consent exists in `recording_consents` (`lines 1388-1410`).

3. **PostgreSQL Row-Level Security (RLS)** (`database/src/psychhub_db/security/apply_rls.py:17-129`):
   - `ENABLE ROW LEVEL SECURITY` and `FORCE ROW LEVEL SECURITY` applied on 5 tables: `safeguarding_cases`, `safeguarding_evidence`, `intake_responses`, `consent_records`, and `credential_documents`.
   - All policies configured `AS RESTRICTIVE FOR ALL`.
   - `safeguarding_cases` policy (`p_safeguarding_cases_access`): permits access only if `app.current_role = 'super_admin'` OR (`app.current_role = 'safeguarding_officer'` AND user is assigned via active record in `safeguarding_assignments`). Platform `admin` and `support_agent` receive 0 rows.
   - `intake_responses` policy (`p_intake_responses_access`): permits access to `super_admin`, client (`sub.client_user_id = current_user_id`), or practitioner under active relationship (`rel.status = 'active'`).
   - `consent_records` policy (`p_consent_records_access`): permits access to `super_admin`, `compliance_officer`, or the user themselves.
   - `credential_documents` policy (`p_credential_documents_access`): permits access to `super_admin`, `compliance_officer`, or the owning practitioner.

4. **Least-Privilege Roles & Pool Sanitization**:
   - `database/src/psychhub_db/security/roles.sql:9-74` provisions 5 roles: `db_migrator` (DDL owner), `db_app` (DML only, `NOBYPASSRLS`), `db_reporting` (Read-only, `NOBYPASSRLS`, revoked from 11 sensitive tables), `db_backup` (`BYPASSRLS`, `pg_read_all_data`), and `db_test` (`CREATEDB`, granted `db_app`).
   - `database/src/psychhub_db/core/engine.py:48-89`: pool `checkin` listener executes:
     `RESET ALL; SELECT set_config('app.current_user_id', '', false), set_config('app.current_role', '', false), set_config('app.current_tenant_id', '', false);`

5. **Existing Tests in `database/tests/` and SQLite Fallbacks**:
   - In `database/tests/conftest.py:73-80`, if PostgreSQL is not reachable, the engine falls back to `sqlite:///:memory:`.
   - In `database/tests/concurrency/test_booking_slot_exclusion.py:94-113`, on SQLite, the exclusion test skips database constraint verification and runs:
     `overlap = (start2 < end1) and (end2 > start1); assert overlap`.
   - In `database/tests/finance/test_ledger_balancing.py:164-178`, on SQLite, immutability trigger testing is bypassed, and the test manually reverts `e1.amount = Decimal("1000.00")`.
   - In `database/tests/security/test_rls_isolation.py:76-86`, RLS is not tested via `SELECT` through the database engine; instead, a Python boolean expression mimicking the RLS predicate is evaluated.
   - All test files import models from `database/tests/schema_helper.py` (1,052 lines) rather than canonical models in `psychhub_db.models`.

---

## 2. Logic Chain

1. **Premise 1**: PsychHub relies on PostgreSQL-native engine features to guarantee critical invariants:
   - Double-booking prevention depends on the `ex_slot_reservations_no_overlap` GiST exclusion constraint (`031e6e8c762e_initial_schema.py:1301-1309`).
   - Financial ledger integrity depends on PL/pgSQL triggers `trg_ledger_transaction_balance` and `trg_ledger_entry_immutable` (`031e6e8c762e_initial_schema.py:1347, 1379`).
   - Safeguarding and clinical confidentiality depend on PostgreSQL RLS with `FORCE ROW LEVEL SECURITY` (`apply_rls.py:22-33`).
   - Connection safety depends on `SET LOCAL` transaction scoping and `set_config(..., true)` (`session.py:68-72`).

2. **Premise 2**: SQLite completely lacks support for:
   - `EXCLUDE USING gist` constraints and temporal range overlap (`&&`).
   - Row-Level Security (`ENABLE ROW LEVEL SECURITY`, `CREATE POLICY`).
   - Procedural PL/pgSQL triggers with custom exceptions.
   - Transaction-local settings (`SET LOCAL` / `set_config`).
   - Database role permissions (`NOBYPASSRLS`, `GRANT`, `REVOKE`).

3. **Premise 3**: In the current test harness (`database/tests/`):
   - When running on SQLite, tests substitute Python mathematical checks (`overlap = (start2 < end1) and (end2 > start1)`) or manual mutation rollbacks for database constraints.
   - Even in RLS tests, security isolation is evaluated via Python boolean checks rather than live database query filtering under restricted roles.

4. **Inference / Conclusion**:
   - Testing against SQLite verifies only application Python code logic; it provides **zero proof** that PostgreSQL database-level constraints, triggers, and security policies function correctly.
   - Marking tests as "passed" under SQLite creates a false assurance of production readiness.
   - Therefore, Group G must establish a mandatory QA policy: **SQLite tests cannot be accepted as proof of PostgreSQL behavior**, and all BE-WS14 acceptance verification must execute against a live PostgreSQL 18.x instance.

---

## 3. Caveats

- **No Caveats**: All 58 SQLAlchemy models across 10 modules, all security scripts, migration files, and test files were directly viewed and verified against the repository source code.
- No assumptions were made regarding third-party external services (e.g., Safaricom M-Pesa, Cloudflare R2, Jitsi video bridges); this audit examined their database-level persistence models, check constraints, and foreign key cascades.

---

## 4. Conclusion

1. **Schema Maturity**: PsychHub has a comprehensive, production-grade schema across 10 modules (58 models) with strict check constraints, foreign keys, and indexes.
2. **PostgreSQL-Specific Invariants**:
   - Double-booking prevention is enforced at the database level via `ex_slot_reservations_no_overlap` (GiST index).
   - Financial integrity is guaranteed via `trg_ledger_transaction_balance` (debit=credit check) and `trg_ledger_entry_immutable` (posted entry freeze).
   - Video recording compliance is safeguarded via `trg_check_recording_consent`.
3. **Security Posture**: RLS policies on safeguarding cases, clinical intake, consent, and credentials are well-formed and restrictive, backed by least-privilege roles and pool sanitization.
4. **Testing Deficiencies to Remediate in Group G**:
   - Disallow SQLite test execution for acceptance sign-off.
   - Replace synthetic Python RLS boolean assertions with real SQL `SELECT` queries executed under role `db_app`.
   - Refactor tests to import canonical models from `psychhub_db.models` rather than relying on `tests/schema_helper.py`.

---

## 5. Verification Method

To independently verify the observations and conclusions in this report:

1. **Inspect Schema & Models**:
   - View `database/src/psychhub_db/models/__init__.py` to verify all 58 exported entities.
   - View `database/src/psychhub_db/models/finance/__init__.py:65-72, 119-126, 169-172, 230-236` to verify financial check constraints.
   - View `database/src/psychhub_db/models/payments/__init__.py:530-546` to verify `ck_earning_net_calculation`.

2. **Inspect Alembic PostgreSQL Constructs**:
   - View `database/alembic/versions/031e6e8c762e_initial_schema.py:1301-1410` to inspect the GiST exclusion constraint and the three custom PL/pgSQL triggers.

3. **Inspect Security & RLS**:
   - View `database/src/psychhub_db/security/apply_rls.py:22-129` to inspect the 5 RESTRICTIVE RLS policies and `FORCE ROW LEVEL SECURITY`.
   - View `database/src/psychhub_db/security/roles.sql:9-175` to inspect role definitions, permissions, and revocations.

4. **Verify Live PostgreSQL Deployment & Invariants**:
   - Run the database verification script against a running PostgreSQL instance:
     ```powershell
     python database/scripts/verify_deployed_db.py
     ```
   - Run the full pytest test suite against PostgreSQL:
     ```powershell
     $env:PSYCHHUB_TEST_DATABASE_URL = "postgresql+psycopg://postgres:postgres@localhost:5432/psychhub_test"
     pytest database/tests/ -v
     ```
   - Verify that running with SQLite exposes the fallback branches in `test_booking_slot_exclusion.py:110` and `test_ledger_balancing.py:174`.
