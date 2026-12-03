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
        # Resolve relative to database project root if needed
        base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        alt_path = os.path.join(base_dir, sql_path)
        if os.path.exists(alt_path):
            sql_path = alt_path
        else:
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
