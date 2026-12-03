import psycopg

def main():
    conn = psycopg.connect('postgresql://postgres:2030@localhost:5432/psychhub_db')
    cur = conn.cursor()

    cur.execute("SELECT column_name, data_type FROM information_schema.columns WHERE table_name = 'outbox_events' ORDER BY ordinal_position")
    cols = cur.fetchall()
    print("outbox_events columns in psychhub_db:")
    for c in cols:
        print(f"  {c[0]}: {c[1]}")

    cur.execute("SELECT indexname, indexdef FROM pg_indexes WHERE tablename = 'outbox_events'")
    print("outbox_events indexes:")
    for idx in cur.fetchall():
        print(f"  {idx[0]}: {idx[1]}")

    conn.close()

if __name__ == '__main__':
    main()
