import os
import psycopg

url = os.getenv("DATABASE_URL", "postgresql://postgres:2030@localhost:5432/psychhub_db")
with psycopg.connect(url) as conn:
    with conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public' AND table_type = 'BASE TABLE';")
        print("Tables:", cur.fetchone()[0])
        cur.execute("SELECT version_num FROM alembic_version;")
        print("Alembic rev:", cur.fetchone()[0])
        cur.execute("SELECT count(*) FROM pg_constraint WHERE contype = 'f';")
        print("Foreign keys count:", cur.fetchone()[0])
        cur.execute("SELECT count(*) FROM pg_constraint WHERE contype = 'c';")
        print("Check constraints count:", cur.fetchone()[0])
        cur.execute("SELECT count(*) FROM pg_constraint WHERE contype = 'u';")
        print("Unique constraints count:", cur.fetchone()[0])
        cur.execute("SELECT count(*) FROM pg_indexes WHERE schemaname = 'public';")
        print("Indexes count:", cur.fetchone()[0])
