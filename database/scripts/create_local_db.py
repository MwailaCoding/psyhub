"""Initialize psychhub_db on localhost:5432 with extensions and verify connection."""

import os
import psycopg

POSTGRES_PWD = os.getenv("PGPASSWORD", "2030")
PG_HOST = os.getenv("PGHOST", "localhost")
PG_PORT = os.getenv("PGPORT", "5432")
PG_USER = os.getenv("PGUSER", "postgres")
DB_NAME = "psychhub_db"

admin_url = f"postgresql://{PG_USER}:{POSTGRES_PWD}@{PG_HOST}:{PG_PORT}/postgres"
db_url = f"postgresql://{PG_USER}:{POSTGRES_PWD}@{PG_HOST}:{PG_PORT}/{DB_NAME}"

print(f"Connecting to PostgreSQL on {PG_HOST}:{PG_PORT}...")
with psycopg.connect(admin_url, autocommit=True) as conn:
    with conn.cursor() as cur:
        cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (DB_NAME,))
        if not cur.fetchone():
            cur.execute(f'CREATE DATABASE "{DB_NAME}"')
            print(f"[OK] Database '{DB_NAME}' created successfully.")
        else:
            print(f"[OK] Database '{DB_NAME}' already exists.")

print(f"Connecting to '{DB_NAME}' to enable extensions...")
with psycopg.connect(db_url, autocommit=True) as conn:
    with conn.cursor() as cur:
        cur.execute("CREATE EXTENSION IF NOT EXISTS btree_gist;")
        cur.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto;")
        print("[OK] Extensions 'btree_gist' and 'pgcrypto' active.")
