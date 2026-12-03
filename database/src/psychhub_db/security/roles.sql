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
DO $$
BEGIN
    EXECUTE format('GRANT CONNECT ON DATABASE %I TO db_migrator;', current_database());
    EXECUTE format('GRANT CONNECT ON DATABASE %I TO db_app;', current_database());
    EXECUTE format('GRANT CONNECT ON DATABASE %I TO db_reporting;', current_database());
    EXECUTE format('GRANT CONNECT ON DATABASE %I TO db_backup;', current_database());
    EXECUTE format('GRANT CONNECT ON DATABASE %I TO db_test;', current_database());
END $$;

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

-- db_reporting: analytics and read-only reporting access
GRANT SELECT ON ALL TABLES IN SCHEMA public TO db_reporting;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO db_reporting;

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

ALTER DEFAULT PRIVILEGES FOR ROLE db_migrator IN SCHEMA public
    GRANT SELECT ON TABLES TO db_reporting;

ALTER DEFAULT PRIVILEGES FOR ROLE db_migrator IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO db_reporting;

-- Step 7: Sensitive Table Revocations for db_reporting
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
