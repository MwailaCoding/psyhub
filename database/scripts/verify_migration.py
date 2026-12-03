import psycopg

conn = psycopg.connect("postgresql://postgres:@localhost:54331/psychhub_dev")
with conn.cursor() as cur:
    cur.execute("SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public'")
    print(f"Total public tables in psychhub_dev: {cur.fetchone()[0]}")

    cur.execute("SELECT conname FROM pg_constraint WHERE conname = 'ex_slot_reservations_no_overlap'")
    print(f"GiST exclusion constraint: {cur.fetchone() is not None}")

    cur.execute("""
        SELECT tgname FROM pg_trigger 
        WHERE tgname IN ('trg_ledger_transaction_balance', 'trg_ledger_entry_immutable', 'trg_check_recording_consent')
    """)
    triggers = [row[0] for row in cur.fetchall()]
    print(f"Custom triggers: {triggers}")

conn.close()
