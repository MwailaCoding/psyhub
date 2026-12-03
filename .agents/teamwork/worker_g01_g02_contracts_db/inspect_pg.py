import psycopg

def main():
    conn = psycopg.connect('postgresql://postgres:2030@localhost:5432/psychhub_db')
    cur = conn.cursor()
    
    cur.execute("SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public'")
    print(f"Total public tables in psychhub_db: {cur.fetchone()[0]}")

    cur.execute("SELECT conname FROM pg_constraint WHERE conname = 'ex_slot_reservations_no_overlap'")
    print(f"GiST exclusion constraint: {cur.fetchone() is not None}")

    cur.execute("""
        SELECT tgname FROM pg_trigger 
        WHERE tgname IN ('trg_ledger_transaction_balance', 'trg_ledger_entry_immutable', 'trg_check_recording_consent')
    """)
    triggers = [row[0] for row in cur.fetchall()]
    print(f"Custom triggers: {triggers}")

    try:
        cur.execute("SELECT version_num FROM alembic_version")
        print(f"Alembic version in psychhub_db: {cur.fetchone()[0]}")
    except Exception as e:
        print(f"Alembic version error: {e}")

    cur.execute("""
        SELECT tablename, rowsecurity FROM pg_tables 
        WHERE schemaname = 'public' AND tablename IN ('safeguarding_cases', 'safeguarding_evidence', 'intake_responses', 'consent_records', 'credential_documents')
        ORDER BY tablename
    """)
    print("RLS tables (tablename, rowsecurity):")
    for r in cur.fetchall():
        print(f"  {r[0]}: rowsecurity={r[1]}")

    cur.execute("""
        SELECT polname, polrelid::regclass::text, polpermissive, polcmd 
        FROM pg_policy
        ORDER BY polname
    """)
    print("RLS policies:")
    for r in cur.fetchall():
        print(f"  Policy '{r[0]}' on {r[1]} (permissive={r[2]}, cmd={r[3]})")

    cur.execute("""
        SELECT rolname FROM pg_roles 
        WHERE rolname IN ('db_migrator', 'db_app', 'db_reporting', 'db_backup', 'db_test')
        ORDER BY rolname
    """)
    print(f"Segregated roles in PostgreSQL: {[r[0] for r in cur.fetchall()]}")

    # Check outbox_events table
    cur.execute("SELECT to_regclass('public.outbox_events')")
    outbox_table = cur.fetchone()[0]
    print(f"outbox_events table in psychhub_db: {outbox_table}")

    conn.close()

if __name__ == '__main__':
    main()
