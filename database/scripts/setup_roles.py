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
if sys.platform == "win32" and hasattr(os, "add_dll_directory"):
    candidates = [
        os.getenv("POSTGRES_BIN_PATH"),
        r"C:\Program Files\PostgreSQL\18\bin",
        r"C:\Program Files\PostgreSQL\18\pgAdmin 4\runtime",
    ]
    for path in candidates:
        if path and os.path.isdir(path):
            try:
                os.add_dll_directory(path)
                break
            except OSError:
                continue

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
        "db_app": os.getenv("PSYCHHUB_APP_PASSWORD", os.getenv("PSYCHHUB_DB_PASSWORD", "app_dev_secret_2026")),
        "db_reporting": os.getenv("PSYCHHUB_REPORTING_PASSWORD", "reporting_dev_secret_2026"),
        "db_backup": os.getenv("PSYCHHUB_BACKUP_PASSWORD", "backup_dev_secret_2026"),
        "db_test": os.getenv("PSYCHHUB_TEST_PASSWORD", os.getenv("PSYCHHUB_TEST_DB_PASSWORD", "test_dev_secret_2026")),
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
                    "CREATE ROLE {} WITH LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT {};"
                ).format(sql.Identifier(role_name), sql.Literal(password), sql.SQL(bypass_flag))
                cur.execute(create_query)
                print(f"[OK] Created role '{role_name}'.")
            else:
                # Update password if role already exists
                cur.execute(
                    sql.SQL("ALTER ROLE {} WITH PASSWORD {};").format(
                        sql.Identifier(role_name), sql.Literal(password)
                    )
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

        # Grants for db_reporting (Read only)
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

        # Revoke permissions on sensitive tables from db_reporting if tables exist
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

        print("[OK] Least-privilege role permissions and default privileges successfully configured.")


def main() -> None:
    parser = argparse.ArgumentParser(description="PsychHub Role Provisioner")
    parser.add_argument("--dbname", default="psychhub_dev", help="Target database name (default: psychhub_dev)")
    parser.add_argument("--host", default=os.getenv("PGHOST", "localhost"))
    parser.add_argument("--port", default=int(os.getenv("PGPORT", "5432")))
    parser.add_argument("--user", default=os.getenv("PGUSER", "postgres"))
    parser.add_argument("--password", default=os.getenv("PGPASSWORD", ""))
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
