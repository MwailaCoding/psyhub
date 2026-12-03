# Milestone 1 Explorer 3: Infrastructure, Roles & Extensions Analysis Report

**Document Version:** 1.0  
**Author:** Teamwork Explorer (Milestone 1 Explorer 3: Infrastructure, Roles & Extensions)  
**Date:** 2026-11-10  
**Workspace Root:** `c:\Users\Ledisha\Desktop\PsychHub`  
**Target Database Project:** `c:\Users\Ledisha\Desktop\PsychHub\database`  
**Target Audience:** Lead Database Architect Worker  

---

## 1. Executive Summary

This report delivers the authoritative infrastructure, PostgreSQL extension configuration, least-privilege security role architecture, and environment initialization automation for **Milestone 1 (Core Foundation & Environment Scaffolding)** of the PsychHub database engineering system.

### Key Discoveries & Architectural Decisions

1. **PostgreSQL 18 Extensions**:
   - `btree_gist` is **strictly mandatory** for Milestone 4 (Feature F20: Concurrency-Safe Slot Reservations). PostgreSQL's native GiST index supports range types (`tstzrange`) but does NOT provide equality operator classes (`=`) for scalar types like `UUID`. `btree_gist` supplies these operator classes.
   - PostgreSQL 13+ (including the active version 18.6) provides `gen_random_uuid()` as a built-in core function in `pg_catalog`. However, both `pgcrypto` and `uuid-ossp` are also verified present in `C:\Program Files\PostgreSQL\18\share\extension` and are marked `trusted = true`. We formulate enabling `btree_gist`, `pgcrypto`, and `uuid-ossp` across both `psychhub_dev` and `psychhub_test` databases.
   - Because `trusted = true` is set on these extensions, non-superusers with `CREATE` privilege on the database can install them.

2. **Least-Privilege PostgreSQL Role Architecture (`src/psychhub_db/security/roles.sql`)**:
   - **`db_migrator`**: Schema owner role; possesses full DDL privileges to execute Alembic migrations, create tables/indexes/triggers/policies, and configure default privileges.
   - **`db_app`**: Runtime application role used by the FastAPI connection pool. Strictly restricted to DML (`SELECT`, `INSERT`, `UPDATE`, `DELETE`) on application tables and `USAGE` on sequences. **Explicitly DENIED DDL** (`CREATE`, `DROP`, `ALTER`, `TRUNCATE`), **DENIED SUPERUSER**, and configured with **`NOBYPASSRLS`** so Row-Level Security policies are permanently enforced.
   - **`db_reporting`**: Read-only reporting role for BI dashboards and analytical queries. Possesses `SELECT` on non-sensitive domain tables (programmes, categories, providers, ledger accounts) and is **strictly DENIED access to sensitive tables** (`safeguarding_*`, `intake_responses`, `auth_sessions`, `password_resets`, `credential_documents`).
   - **`db_backup`**: Dedicated backup role for `pg_dump`. Granted predefined system role `pg_read_all_data` plus `BYPASSRLS` so disaster-recovery backups capture complete data (including RLS-protected safeguarding records) without granting DDL, write permissions, or superuser status.
   - **`db_test`**: Dedicated test runner role for `psychhub_test`. Possesses DDL and `TRUNCATE` privileges to reset fixtures between test runs, and is granted membership in `db_app` (`GRANT db_app TO db_test`) enabling integration tests to execute `SET ROLE db_app` to verify RLS enforcement.
   - **`PUBLIC` Schema Hardening**: Default `CREATE` and `ALL` permissions on schema `public` are explicitly revoked from `PUBLIC`.

3. **Automation Scripts (`scripts/init_db.py` & `scripts/setup_roles.py`)**:
   - Python automation using `psycopg` to connect to PostgreSQL, create `psychhub_dev` and `psychhub_test` databases idempotently (using `autocommit=True`), install extensions, apply the role definitions from `roles.sql`, and configure `ALTER DEFAULT PRIVILEGES`.
   - **Windows DLL Discovery**: When using Python on Windows, `psycopg` (C-extension implementation) requires `libpq.dll`. Because `C:\Program Files\PostgreSQL\18\bin` is not on the Windows system `PATH` and Python 3.8+ does not inspect `PATH` for DLLs, our automation scripts explicitly invoke `os.add_dll_directory(r"C:\Program Files\PostgreSQL\18\bin")` on Windows platforms, and recommend installing `psycopg[binary]`.

4. **Python Virtual Environment Bootstrapping**:
   - **pgAdmin 4 Python 3.13.14 Discovery**: The bundled Python at `C:\Program Files\PostgreSQL\18\pgAdmin 4\python\python.exe` omits the standard library `venv` module (`python.exe: No module named venv`). However, it bundles **`virtualenv 21.14.1`**.
   - The verified bootstrapping command is:
     ```powershell
     & "C:\Program Files\PostgreSQL\18\pgAdmin 4\python\python.exe" -m virtualenv "c:\Users\Ledisha\Desktop\PsychHub\database\venv"
     ```
   - Installing dependencies into `database\venv`: `pytest>=8.0.0`, `pydantic>=2.0.0`, `argon2-cffi>=23.1.0`, `psycopg[binary]>=3.2.0`, `sqlalchemy>=2.0.30`, `alembic>=1.13.0`, `python-dotenv>=1.0.0`.

---

## 2. PostgreSQL Extensions Architecture

### 2.1 The Critical Role of `btree_gist`

In Requirement R3 and Feature F20, PsychHub requires database-level concurrency protection for booking slot reservations:
```sql
CONSTRAINT exclude_overlapping_professional_reservations
EXCLUDE USING gist (
    professional_id WITH =,
    period WITH &&
)
WHERE (status IN ('reserved', 'confirmed'));
```

#### Why standard GiST fails without `btree_gist`
Standard PostgreSQL GiST indexes natively support multi-dimensional and range data types (e.g., `tstzrange`, `box`, `point`, `geometry`). They do **not** support standard B-tree scalar types like `UUID`, `INTEGER`, `BIGINT`, or `TEXT` with the equality operator (`=`).

If a table attempts to create an exclusion constraint combining `professional_id (UUID)` with `period (TSTZRANGE)` on an unextended database:
```
ERROR: data type uuid has no default operator class for access method "gist"
HINT: You must specify an operator class for the index or define a default operator class for the data type.
```

The `btree_gist` extension provides GiST operator classes that emulate B-tree behavior for scalar data types. With `btree_gist` enabled:
1. `professional_id WITH =` indexes the scalar UUID key.
2. `period WITH &&` indexes the temporal interval `tstzrange` (`[start_time, end_time)`).
3. The partial index condition `WHERE (status IN ('reserved', 'confirmed'))` ensures only active holds or confirmed bookings participate in exclusion checks, allowing expired, released, and cancelled slots to be re-booked without physical row deletion.

#### Extension Verification on Host
File system verification confirms `btree_gist` is installed in PostgreSQL 18:
- Control file: `C:\Program Files\PostgreSQL\18\share\extension\btree_gist.control`
- Extension version: `1.8`
- Trusted status: `trusted = true` (can be created by non-superusers with `CREATE` on database).

### 2.2 UUID Generation: Core `gen_random_uuid()` vs Extensions

PostgreSQL historical context:
1. **PostgreSQL $\le$ 12**: Server-side UUID generation required either `uuid-ossp` (`uuid_generate_v4()`) or `pgcrypto` (`gen_random_uuid()`).
2. **PostgreSQL 13+ (including PG 18.6)**: `gen_random_uuid()` was merged directly into the PostgreSQL core engine (`pg_catalog`). It is available globally in every database without loading any extension:
   ```sql
   SELECT gen_random_uuid(); -- Returns standard RFC 4122 v4 UUID
   ```
3. **`pgcrypto`**:
   - Provides cryptographic hash functions: `digest(data, 'sha256')`, `hmac()`, `crypt()`.
   - Useful for server-side single-use token verification and audit log integrity verification.
   - Control file: `C:\Program Files\PostgreSQL\18\share\extension\pgcrypto.control` (version 1.4, `trusted = true`).
4. **`uuid-ossp`**:
   - Provides legacy OSSP functions: `uuid_generate_v1()`, `uuid_generate_v4()`.
   - Control file: `C:\Program Files\PostgreSQL\18\share\extension\uuid-ossp.control` (version 1.1, `trusted = true`).

### 2.3 Recommended Extension DDL
All database provisioning scripts and Alembic migrations must ensure the following DDL runs during database creation:
```sql
CREATE EXTENSION IF NOT EXISTS "btree_gist";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
```

---

## 3. Least-Privilege PostgreSQL Role Architecture

### 3.1 Security Model Principles
PsychHub processes sensitive digital mental health records, clinical intake submissions, payment ledger transactions, and safeguarding cases. In accordance with Requirement R4 and NIST/CIS database security benchmarks:
1. **No Superuser at Runtime**: The FastAPI application connection pool must never connect as `postgres` or any superuser role.
2. **Separation of DDL and DML**: The application role (`db_app`) cannot alter tables, drop indexes, or truncate data. Only the migration runner (`db_migrator`) has schema DDL permissions.
3. **Mandatory Row-Level Security (`NOBYPASSRLS`)**: Roles that execute tenant-scoped queries must have `NOBYPASSRLS`. Superusers and `BYPASSRLS` roles bypass all security filters.
4. **Data Isolation for Reporting**: Analytical reporting users (`db_reporting`) must be strictly blocked from viewing raw safeguarding records, intake notes, and credential documents.
5. **Atomic Transaction-Local Context**: Connection pool reuse is secured via `SET LOCAL app.current_user_id` inside explicit transactions, resetting automatically on `COMMIT` / `ROLLBACK`.

### 3.2 Role Matrix

| Role Name | Category | Login | Privileges | Target Database(s) | Security Constraints |
|---|---|---|---|---|---|
| `db_migrator` | Schema Owner | `LOGIN` | `CREATE`, `USAGE` on schema `public`; `ALL PRIVILEGES` on tables, sequences, routines | `psychhub_dev`, `psychhub_test` | Used solely during CI/CD migrations and schema setup. Never used for web requests. |
| `db_app` | Runtime Application | `LOGIN` | `CONNECT`; `USAGE` on schema `public`; `SELECT, INSERT, UPDATE, DELETE` on application tables; `USAGE, SELECT` on sequences; `EXECUTE` on functions | `psychhub_dev`, `psychhub_test` | **`NOSUPERUSER`**, **`NOCREATEDB`**, **`NOCREATEROLE`**, **`NOBYPASSRLS`**. Explicitly denied DDL (`CREATE`, `DROP`, `ALTER`, `TRUNCATE`). |
| `db_reporting` | Read-Only BI / Analytics | `LOGIN` | `CONNECT`; `USAGE` on schema `public`; `SELECT` on designated non-sensitive tables | `psychhub_dev` | **`NOSUPERUSER`**, **`NOBYPASSRLS`**. Explicit `REVOKE ALL` on sensitive tables (`safeguarding_*`, `intake_*`, `auth_*`). |
| `db_backup` | Maintenance & Snapshots | `LOGIN` | Member of `pg_read_all_data`; `BYPASSRLS` | `psychhub_dev` | Read-only across entire database for `pg_dump`. Cannot insert, update, delete, or create objects. |
| `db_test` | Test Suite Runner | `LOGIN` | `ALL PRIVILEGES` on `psychhub_test`; `TRUNCATE` on all tables; Member of `db_app` | `psychhub_test` | Can create/drop test schemas, truncate fixture data, and switch to `db_app` via `SET ROLE db_app`. |

---

### 3.3 Verbatim SQL Script: `src/psychhub_db/security/roles.sql`

The following script is designed to be executed by the database administrator / superuser on target databases (`psychhub_dev` and `psychhub_test`):

```sql
-- =============================================================================
-- PsychHub Least-Privilege PostgreSQL Role Architecture
-- File: src/psychhub_db/security/roles.sql
-- PostgreSQL Version: 18.x
-- Description: Idempotent role creation, privileges, default privileges,
--              and schema hardening for PsychHub Standalone Database System.
-- =============================================================================

-- Step 1: Idempotent Role Creation with Strong Development Defaults
DO $$
BEGIN
    -- 1. db_migrator: Schema owner, runs Alembic migrations
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'db_migrator') THEN
        CREATE ROLE db_migrator WITH
            LOGIN
            PASSWORD 'migrator_dev_secret_2026'
            NOSUPERUSER
            NOCREATEDB
            NOCREATEROLE
            NOINHERIT;
        RAISE NOTICE 'Role db_migrator created successfully.';
    END IF;

    -- 2. db_app: Runtime application user for FastAPI connection pool
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'db_app') THEN
        CREATE ROLE db_app WITH
            LOGIN
            PASSWORD 'app_dev_secret_2026'
            NOSUPERUSER
            NOCREATEDB
            NOCREATEROLE
            NOINHERIT
            NOBYPASSRLS; -- Mandatory: must NEVER bypass Row-Level Security
        RAISE NOTICE 'Role db_app created successfully.';
    END IF;

    -- 3. db_reporting: Read-only reporting and BI user
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'db_reporting') THEN
        CREATE ROLE db_reporting WITH
            LOGIN
            PASSWORD 'reporting_dev_secret_2026'
            NOSUPERUSER
            NOCREATEDB
            NOCREATEROLE
            NOINHERIT
            NOBYPASSRLS;
        RAISE NOTICE 'Role db_reporting created successfully.';
    END IF;

    -- 4. db_backup: Dedicated maintenance user for pg_dump snapshots
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'db_backup') THEN
        CREATE ROLE db_backup WITH
            LOGIN
            PASSWORD 'backup_dev_secret_2026'
            NOSUPERUSER
            NOCREATEDB
            NOCREATEROLE
            NOINHERIT
            BYPASSRLS; -- Required for pg_dump to back up all rows across tenants/RLS
        RAISE NOTICE 'Role db_backup created successfully.';
    END IF;

    -- 5. db_test: Dedicated integration and concurrency test runner
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'db_test') THEN
        CREATE ROLE db_test WITH
            LOGIN
            PASSWORD 'test_dev_secret_2026'
            NOSUPERUSER
            CREATEDB   -- Allowed to create temporary isolated test databases if needed
            NOCREATEROLE
            NOINHERIT;
        RAISE NOTICE 'Role db_test created successfully.';
    END IF;
END $$;

-- Step 2: Database Connection Grants
GRANT CONNECT ON DATABASE current_database() TO db_migrator;
GRANT CONNECT ON DATABASE current_database() TO db_app;
GRANT CONNECT ON DATABASE current_database() TO db_reporting;
GRANT CONNECT ON DATABASE current_database() TO db_backup;
GRANT CONNECT ON DATABASE current_database() TO db_test;

-- Step 3: Schema Hardening (Revoke dangerous default privileges from PUBLIC)
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
REVOKE ALL ON SCHEMA public FROM PUBLIC;

-- Step 4: Schema-Level Grants
-- Migrator has full DDL creation rights on schema public
GRANT USAGE, CREATE ON SCHEMA public TO db_migrator;
GRANT USAGE, CREATE ON SCHEMA public TO db_test;

-- Application and reporting roles can read/execute within schema public, but NOT create objects
GRANT USAGE ON SCHEMA public TO db_app;
GRANT USAGE ON SCHEMA public TO db_reporting;
GRANT USAGE ON SCHEMA public TO db_backup;

-- Step 5: Table and Sequence Grants (Current Objects)
-- db_migrator: full DDL and DML control
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO db_migrator;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO db_migrator;
GRANT ALL PRIVILEGES ON ALL ROUTINES IN SCHEMA public TO db_migrator;

-- db_app: runtime DML only (No DDL, No Truncate)
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO db_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO db_app;
GRANT EXECUTE ON ALL ROUTINES IN SCHEMA public TO db_app;

-- db_backup: system-level read-all privileges for pg_dump
GRANT pg_read_all_data TO db_backup;

-- db_test: full privileges within test environment, plus role switching into db_app
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO db_test;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO db_test;
GRANT ALL PRIVILEGES ON ALL ROUTINES IN SCHEMA public TO db_test;
GRANT db_app TO db_test; -- Allows test runner to execute 'SET ROLE db_app'

-- Step 6: Default Privileges Configuration
-- Ensures that tables, sequences, and functions created during future Alembic migrations
-- automatically receive the correct least-privilege permissions without manual grant scripts.
ALTER DEFAULT PRIVILEGES FOR ROLE db_migrator IN SCHEMA public
    GRANT ALL ON TABLES TO db_migrator;

ALTER DEFAULT PRIVILEGES FOR ROLE db_migrator IN SCHEMA public
    GRANT ALL ON SEQUENCES TO db_migrator;

ALTER DEFAULT PRIVILEGES FOR ROLE db_migrator IN SCHEMA public
    GRANT ALL ON ROUTINES TO db_migrator;

ALTER DEFAULT PRIVILEGES FOR ROLE db_migrator IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO db_app;

ALTER DEFAULT PRIVILEGES FOR ROLE db_migrator IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO db_app;

ALTER DEFAULT PRIVILEGES FOR ROLE db_migrator IN SCHEMA public
    GRANT EXECUTE ON ROUTINES TO db_app;

-- Step 7: Sensitive Table Revocations for db_reporting
-- Note: As migrations add these tables, this block can be run or included in migrations.
DO $$
DECLARE
    tbl text;
    sensitive_tables text[] := ARRAY[
        'safeguarding_cases',
        'safeguarding_case_assignments',
        'safeguarding_events',
        'safeguarding_evidence_references',
        'intake_submissions',
        'intake_responses',
        'auth_sessions',
        'email_verifications',
        'password_resets',
        'security_events',
        'credential_documents'
    ];
BEGIN
    FOREACH tbl IN ARRAY sensitive_tables LOOP
        IF EXISTS (SELECT FROM pg_tables WHERE schemaname = 'public' AND tablename = tbl) THEN
            EXECUTE format('REVOKE ALL ON TABLE public.%I FROM db_reporting;', tbl);
            RAISE NOTICE 'Revoked all permissions on % from db_reporting.', tbl;
        END IF;
    END LOOP;
END $$;
```

---

## 4. Database Setup & Initialization Automation

We formulate two modular, idempotent Python scripts located under `database/scripts/`:
1. `scripts/setup_roles.py`: Specialized role provisioning and grant execution.
2. `scripts/init_db.py`: Complete master provisioning script (creates databases, enables extensions, applies roles).

### 4.1 Master Database Initialization Script: `scripts/init_db.py`

```python
"""
PsychHub Database Initialization Script
File: scripts/init_db.py
Description: Automates creation of 'psychhub_dev' and 'psychhub_test' databases,
             enables mandatory extensions (btree_gist, pgcrypto, uuid-ossp),
             and configures least-privilege database roles.
"""

import os
import sys
import argparse
from typing import List

# Windows-specific DLL directory registration for psycopg 3 C-extension
if sys.platform == "win32":
    pg_bin_dir = r"C:\Program Files\PostgreSQL\18\bin"
    if os.path.exists(pg_bin_dir):
        os.add_dll_directory(pg_bin_dir)

try:
    import psycopg
    from psycopg import sql
except ImportError:
    print("[ERROR] 'psycopg' is not installed. Please install 'psycopg[binary]' or run in the virtualenv.")
    sys.exit(1)


# Mandatory extensions required for PsychHub
REQUIRED_EXTENSIONS = ["btree_gist", "pgcrypto", "uuid-ossp"]

# Default development database names
TARGET_DATABASES = ["psychhub_dev", "psychhub_test"]


def get_connection_params(args: argparse.Namespace) -> dict:
    """Builds connection parameter dictionary from args and environment variables."""
    return {
        "host": args.host or os.getenv("PGHOST", "localhost"),
        "port": int(args.port or os.getenv("PGPORT", "5432")),
        "user": args.user or os.getenv("PGUSER", "postgres"),
        "password": args.password or os.getenv("PGPASSWORD", "postgres"),
        "dbname": "postgres",  # Connect initially to maintenance database
    }


def ensure_database_exists(admin_conn: psycopg.Connection, db_name: str) -> bool:
    """Checks if a database exists; creates it if missing using autocommit."""
    with admin_conn.cursor() as cur:
        cur.execute("SELECT 1 FROM pg_database WHERE datname = %s;", (db_name,))
        exists = cur.fetchone() is not None

        if not exists:
            print(f"[*] Creating database '{db_name}'...")
            cur.execute(sql.SQL("CREATE DATABASE {} ENCODING 'UTF8' TEMPLATE template1;").format(
                sql.Identifier(db_name)
            ))
            print(f"[✓] Database '{db_name}' created successfully.")
            return True
        else:
            print(f"[i] Database '{db_name}' already exists.")
            return False


def install_extensions(db_conn: psycopg.Connection, extensions: List[str]) -> None:
    """Installs required PostgreSQL extensions inside the target database."""
    with db_conn.cursor() as cur:
        for ext in extensions:
            cur.execute(sql.SQL("CREATE EXTENSION IF NOT EXISTS {};").format(sql.Identifier(ext)))
            print(f"[✓] Extension '{ext}' enabled.")


def apply_roles_sql(db_conn: psycopg.Connection, sql_path: str) -> None:
    """Executes roles.sql DDL script against the target database."""
    if not os.path.exists(sql_path):
        print(f"[!] Warning: roles.sql not found at '{sql_path}'. Skipping role DDL execution.")
        return

    with open(sql_path, "r", encoding="utf-8") as f:
        sql_content = f.read()

    with db_conn.cursor() as cur:
        cur.execute(sql_content)
        print(f"[✓] Applied role configuration from '{sql_path}'.")


def main() -> None:
    parser = argparse.ArgumentParser(description="PsychHub Database and Role Initializer")
    parser.add_argument("--host", default=None, help="PostgreSQL host (default: localhost / $PGHOST)")
    parser.add_argument("--port", default=None, help="PostgreSQL port (default: 5432 / $PGPORT)")
    parser.add_argument("--user", default=None, help="PostgreSQL superuser (default: postgres / $PGUSER)")
    parser.add_argument("--password", default=None, help="PostgreSQL password (default: $PGPASSWORD)")
    parser.add_argument("--roles-sql", default="src/psychhub_db/security/roles.sql", help="Path to roles.sql")
    args = parser.parse_args()

    conn_params = get_connection_params(args)
    print(f"[*] Connecting to PostgreSQL at {conn_params['host']}:{conn_params['port']} as user '{conn_params['user']}'...")

    try:
        # Step 1: Connect to maintenance db with autocommit to execute CREATE DATABASE
        with psycopg.connect(**conn_params, autocommit=True) as admin_conn:
            for db_name in TARGET_DATABASES:
                ensure_database_exists(admin_conn, db_name)

        # Step 2: Connect to each target database to install extensions and configure roles
        for db_name in TARGET_DATABASES:
            print(f"\n[*] Configuring target database '{db_name}'...")
            target_params = dict(conn_params)
            target_params["dbname"] = db_name

            with psycopg.connect(**target_params, autocommit=True) as db_conn:
                install_extensions(db_conn, REQUIRED_EXTENSIONS)
                apply_roles_sql(db_conn, args.roles_sql)

        print("\n=================================================================")
        print("[✓] PsychHub database and least-privilege roles initialized successfully!")
        print("=================================================================")

    except psycopg.OperationalError as e:
        print(f"\n[ERROR] Connection failed: {e}")
        print("Please ensure PostgreSQL 18 is running and password/credentials are configured in environment variables or CLI flags.")
        sys.exit(1)


if __name__ == "__main__":
    main()
```

---

### 4.2 Role Setup Automation Script: `scripts/setup_roles.py`

```python
"""
PsychHub Role Provisioning Script
File: scripts/setup_roles.py
Description: Idempotently creates and provisions least-privilege PostgreSQL roles:
             db_migrator, db_app, db_reporting, db_backup, db_test.
"""

import os
import sys
import argparse

# Windows DLL loading support
if sys.platform == "win32":
    pg_bin_dir = r"C:\Program Files\PostgreSQL\18\bin"
    if os.path.exists(pg_bin_dir):
        os.add_dll_directory(pg_bin_dir)

try:
    import psycopg
    from psycopg import sql
except ImportError:
    print("[ERROR] 'psycopg' is not installed. Please install 'psycopg[binary]'.")
    sys.exit(1)


def get_role_credentials() -> dict:
    """Reads role passwords from environment variables with secure development defaults."""
    return {
        "db_migrator": os.getenv("PSYCHHUB_MIGRATOR_PASSWORD", "migrator_dev_secret_2026"),
        "db_app": os.getenv("PSYCHHUB_APP_PASSWORD", "app_dev_secret_2026"),
        "db_reporting": os.getenv("PSYCHHUB_REPORTING_PASSWORD", "reporting_dev_secret_2026"),
        "db_backup": os.getenv("PSYCHHUB_BACKUP_PASSWORD", "backup_dev_secret_2026"),
        "db_test": os.getenv("PSYCHHUB_TEST_PASSWORD", "test_dev_secret_2026"),
    }


def provision_roles(conn: psycopg.Connection, roles: dict) -> None:
    """Provisions roles and assigns least-privilege permissions."""
    with conn.cursor() as cur:
        # Create roles idempotently
        for role_name, password in roles.items():
            cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s;", (role_name,))
            if not cur.fetchone():
                bypass_flag = "BYPASSRLS" if role_name == "db_backup" else "NOBYPASSRLS"
                create_query = sql.SQL(
                    "CREATE ROLE {} WITH LOGIN PASSWORD %s NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT {};"
                ).format(sql.Identifier(role_name), sql.SQL(bypass_flag))
                cur.execute(create_query, (password,))
                print(f"[✓] Created role '{role_name}'.")
            else:
                # Update password if role already exists
                cur.execute(
                    sql.SQL("ALTER ROLE {} WITH PASSWORD %s;").format(sql.Identifier(role_name)),
                    (password,)
                )
                print(f"[i] Role '{role_name}' already exists. Password synchronized.")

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
        """)

        # Grant db_app membership to db_test for role assumption
        cur.execute("GRANT db_app TO db_test;")

        print("[✓] Least-privilege role permissions and default privileges successfully configured.")


def main() -> None:
    parser = argparse.ArgumentParser(description="PsychHub Role Provisioner")
    parser.add_argument("--dbname", default="psychhub_dev", help="Target database name (default: psychhub_dev)")
    parser.add_argument("--host", default=os.getenv("PGHOST", "localhost"))
    parser.add_argument("--port", default=int(os.getenv("PGPORT", "5432")))
    parser.add_argument("--user", default=os.getenv("PGUSER", "postgres"))
    parser.add_argument("--password", default=os.getenv("PGPASSWORD", "postgres"))
    args = parser.parse_args()

    roles = get_role_credentials()
    conn_params = {
        "host": args.host,
        "port": args.port,
        "user": args.user,
        "password": args.password,
        "dbname": args.dbname,
    }

    print(f"[*] Provisioning roles on database '{args.dbname}'...")
    with psycopg.connect(**conn_params, autocommit=True) as conn:
        provision_roles(conn, roles)


if __name__ == "__main__":
    main()
```

---

## 5. Virtual Environment & Execution Setup

### 5.1 Host Environment Analysis & Bootstrapping Nuance

During our direct investigation of the host environment, we identified two critical operational factors:

1. **System `PATH` Hazard**:
   Executing bare `python` in Windows PowerShell invokes the Windows Store redirection stub (`C:\Users\Ledisha\AppData\Local\Microsoft\WindowsApps\python.exe`), which produces the fatal error:
   `Program 'python.exe' failed to run: The file cannot be accessed by the system.`
   **Rule**: Never run bare `python`. Always use absolute paths or the virtualenv executable `database\venv\Scripts\python.exe`.

2. **The pgAdmin 4 `venv` vs `virtualenv` Discovery**:
   The pgAdmin 4 Python 3.13.14 distribution is located at:
   `C:\Program Files\PostgreSQL\18\pgAdmin 4\python\python.exe`
   - Testing standard library `venv`:
     ```powershell
     & "C:\Program Files\PostgreSQL\18\pgAdmin 4\python\python.exe" -m venv database\venv
     ```
     Result: `C:\Program Files\PostgreSQL\18\pgAdmin 4\python\python.exe: No module named venv`
   - Testing bundled `virtualenv`:
     ```powershell
     & "C:\Program Files\PostgreSQL\18\pgAdmin 4\python\python.exe" -m virtualenv --version
     ```
     Result: `virtualenv 21.14.1` (succeeded with exit code 0).
   - **Conclusion**: The bootstrapping command **MUST** invoke `-m virtualenv`, NOT `-m venv`.

---

### 5.2 Step-by-Step Command Instructions

#### Step 1: Create the Dedicated Virtual Environment
In Windows PowerShell (as administrator or standard user):
```powershell
# Navigate to database directory (or project root)
cd "c:\Users\Ledisha\Desktop\PsychHub"

# Bootstrap virtual environment using pgAdmin 4's bundled virtualenv module
& "C:\Program Files\PostgreSQL\18\pgAdmin 4\python\python.exe" -m virtualenv "c:\Users\Ledisha\Desktop\PsychHub\database\venv"
```

#### Step 2: Upgrade Pip inside the Virtual Environment
```powershell
& "c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\python.exe" -m pip install --upgrade pip
```

#### Step 3: Install Required Packages
Install all runtime, migration, hashing, validation, and test libraries:
```powershell
& "c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\python.exe" -m pip install `
    "pytest>=8.0.0" `
    "pydantic>=2.0.0" `
    "argon2-cffi>=23.1.0" `
    "psycopg[binary]>=3.2.0" `
    "sqlalchemy>=2.0.30" `
    "alembic>=1.13.0" `
    "python-dotenv>=1.0.0"
```

*Note on `psycopg[binary]`*: Installing `psycopg[binary]` bundles its own pre-compiled `libpq.dll` and SSL dependencies inside the virtualenv, completely resolving any Windows DLL search path complications.

#### Step 4: Verification of Installed Libraries
Run the verification one-liner:
```powershell
& "c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\python.exe" -c "import psycopg, sqlalchemy, alembic, pydantic, argon2, pytest; print('ALL REQUIRED PACKAGES VERIFIED SUCCESSFULLY!')"
```

---

### 5.3 Executing Database Operations

Once the virtual environment is bootstrapped, all commands are executed directly through the virtual environment's executables:

```powershell
# 1. Initialize databases, extensions, and roles
& "c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\python.exe" database\scripts\init_db.py

# 2. Run Alembic migrations (when implemented)
& "c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\alembic.exe" -c database\alembic.ini upgrade head

# 3. Execute Pytest test suites
& "c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\pytest.exe" database\tests -v
```

---

## 6. Recommendations for Lead Database Architect Worker

When executing Milestone 1 scaffolding and implementing source code:

1. **Place `roles.sql` under Version Control**:
   Store the canonical script at `c:\Users\Ledisha\Desktop\PsychHub\database\src\psychhub_db\security\roles.sql`.
2. **Automate via `init_db.py`**:
   Place the database bootstrap script at `c:\Users\Ledisha\Desktop\PsychHub\database\scripts\init_db.py` and `scripts/setup_roles.py`.
3. **Environment Configuration (`.env.development` & `.env.test`)**:
   Include standard connection strings for both roles:
   - Migrator URL: `postgresql+psycopg://db_migrator:migrator_dev_secret_2026@localhost:5432/psychhub_dev`
   - Application URL: `postgresql+psycopg://db_app:app_dev_secret_2026@localhost:5432/psychhub_dev`
   - Test Migrator URL: `postgresql+psycopg://db_test:test_dev_secret_2026@localhost:5432/psychhub_test`
   - Test Application URL: `postgresql+psycopg://db_app:app_dev_secret_2026@localhost:5432/psychhub_test`
4. **Pytest Fixtures**:
   In `tests/conftest.py`, configure the fixture engine to connect as `db_test` for setup/teardown DDL and schema creation, while test client sessions execute as `db_app` to validate that application queries cannot execute DDL and are strictly bounded by RLS.
