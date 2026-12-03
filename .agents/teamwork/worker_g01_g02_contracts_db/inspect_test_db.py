import psycopg

def main():
    conn = psycopg.connect('postgresql://postgres:2030@localhost:5432/psychhub_test')
    cur = conn.cursor()

    cur.execute("SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public'")
    print(f"Total public tables in psychhub_test: {cur.fetchone()[0]}")

    try:
        cur.execute("SELECT version_num FROM alembic_version")
        print(f"Alembic version in psychhub_test: {cur.fetchone()[0]}")
    except Exception as e:
        print(f"Alembic version error in psychhub_test: {e}")

    conn.close()

if __name__ == '__main__':
    main()
