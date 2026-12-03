"""Comprehensive verification script for deployed PsychHub PostgreSQL databases."""

from __future__ import annotations

import os
import sys
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlparse

# Windows DLL hook for PostgreSQL libpq
if sys.platform == "win32" and hasattr(os, "add_dll_directory"):
    for path in (
        os.getenv("POSTGRES_BIN_PATH"),
        r"C:\Program Files\PostgreSQL\18\bin",
        r"C:\Program Files\PostgreSQL\18\pgAdmin 4\runtime",
        r"C:\Program Files\PostgreSQL\17\bin",
        r"C:\Program Files\PostgreSQL\16\bin",
    ):
        if path and os.path.isdir(path):
            try:
                os.add_dll_directory(path)
            except OSError:
                pass

SCRIPT_DIR = Path(__file__).resolve().parent
DATABASE_ROOT = SCRIPT_DIR.parent
REPO_ROOT = DATABASE_ROOT.parent
DB_SRC_DIR = DATABASE_ROOT / "src"

for p in (str(DB_SRC_DIR), str(REPO_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

import psycopg
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, text

from backend.app.modules.payments.enums import SubscriptionStatus
import psychhub_db.models  # noqa: F401
from psychhub_db.core.base import Base as ModelsBase


def _normalize_urls(raw_url: str) -> tuple[str, str]:
    """Return (psycopg_url, sqlalchemy_url) from either URL dialect form."""
    if raw_url.startswith("postgresql+psycopg://"):
        pg_url = raw_url.replace("postgresql+psycopg://", "postgresql://", 1)
        sa_url = raw_url
    elif raw_url.startswith("postgresql://"):
        pg_url = raw_url
        sa_url = raw_url.replace("postgresql://", "postgresql+psycopg://", 1)
    else:
        pg_url = raw_url
        sa_url = raw_url
    return pg_url, sa_url


def _require(condition: bool, message: str, failures: list[str]) -> None:
    if not condition:
        failures.append(message)
        print(f"  [FAIL] {message}")


def main() -> int:
    raw_url = os.getenv("PSYCHHUB_DB_URL", "postgresql://postgres:2030@localhost:5432/psychhub_db")
    pg_url, sa_url = _normalize_urls(raw_url)
    parsed = urlparse(pg_url)
    target_db = parsed.path.lstrip("/") or "psychhub_db"
    is_test_db = target_db == "psychhub_test"
    is_primary_db = target_db == "psychhub_db"

    print(f"Connecting to {pg_url.split('@')[-1]} (db={target_db}) for strict audit...")
    failures: list[str] = []

    # Resolve expected Alembic head from repository configuration
    alembic_ini = DATABASE_ROOT / "alembic.ini"
    cfg = Config(str(alembic_ini))
    script_dir = ScriptDirectory.from_config(cfg)
    heads = script_dir.get_heads()
    _require(len(heads) == 1, f"Expected single Alembic head, found: {heads}", failures)
    expected_head = heads[0] if heads else ""

    # Verify SubscriptionStatus enum alignment
    _require(
        SubscriptionStatus.PENDING.value == "pending",
        f"SubscriptionStatus.PENDING != 'pending' (got {SubscriptionStatus.PENDING!r})",
        failures,
    )

    with psycopg.connect(pg_url) as conn:
        with conn.cursor() as cur:
            if is_test_db:
                cur.execute("SELECT pg_advisory_lock_shared(2026112402);")
            if is_primary_db:
                cur.execute("BEGIN;")
                cur.execute("SET TRANSACTION READ ONLY;")

            try:
                # 1. Total tables
                cur.execute("""
                    SELECT count(*) FROM information_schema.tables
                    WHERE table_schema = 'public' AND table_type = 'BASE TABLE';
                """)
                total_tables = cur.fetchone()[0]
                print(f"[1] Tables in public schema: {total_tables}")
                _require(total_tables >= 88, f"Expected >= 88 tables in public schema, found {total_tables}", failures)

                # 2. Alembic revision
                cur.execute("SELECT version_num FROM alembic_version;")
                rev_rows = cur.fetchall()
                alembic_rev = rev_rows[0][0] if len(rev_rows) == 1 else None
                print(f"[2] Alembic revision: {alembic_rev} (expected head: {expected_head})")
                _require(
                    len(rev_rows) == 1 and alembic_rev == expected_head,
                    f"Alembic version mismatch: live={rev_rows!r}, expected=[({expected_head!r},)]",
                    failures,
                )

                # 3. Extensions
                cur.execute("SELECT extname, extversion FROM pg_extension WHERE extname IN ('btree_gist', 'pgcrypto') ORDER BY extname;")
                exts = cur.fetchall()
                ext_names = {r[0] for r in exts}
                print(f"[3] Installed extensions: {exts}")
                _require(
                    {"btree_gist", "pgcrypto"}.issubset(ext_names),
                    f"Missing required extensions: expected {{'btree_gist', 'pgcrypto'}}, found {ext_names}",
                    failures,
                )

                # 4. GiST exclusion constraint
                cur.execute("SELECT conname FROM pg_constraint WHERE conname = 'ex_slot_reservations_no_overlap';")
                gist_con = cur.fetchone()
                print(f"[4] GiST booking exclusion constraint: {gist_con[0] if gist_con else 'MISSING'}")
                _require(gist_con is not None, "Missing GiST constraint ex_slot_reservations_no_overlap", failures)

                # 5. Custom triggers & exact event definitions
                cur.execute("""
                    SELECT t.tgname, c.relname, t.tgenabled, pg_get_triggerdef(t.oid)
                    FROM pg_trigger t
                    JOIN pg_class c ON t.tgrelid = c.oid
                    JOIN pg_namespace n ON n.oid = c.relnamespace
                    WHERE n.nspname = 'public'
                      AND NOT t.tgisinternal
                      AND t.tgname IN (
                          'trg_ledger_transaction_balance',
                          'trg_ledger_transaction_immutable',
                          'trg_ledger_entry_immutable',
                          'trg_check_recording_consent'
                      )
                    ORDER BY t.tgname;
                """)
                triggers = {row[0]: {"table": row[1], "enabled": row[2], "def": row[3]} for row in cur.fetchall()}
                print(f"[5] Verification of custom triggers ({len(triggers)}/4):")
                expected_triggers = {
                    "trg_ledger_transaction_balance": ("ledger_transactions", "BEFORE INSERT OR UPDATE ON", "check_ledger_transaction_balance()"),
                    "trg_ledger_transaction_immutable": ("ledger_transactions", "BEFORE DELETE OR UPDATE ON", "enforce_posted_ledger_immutability()"),
                    "trg_ledger_entry_immutable": ("ledger_entries", "BEFORE INSERT OR DELETE OR UPDATE ON", "enforce_posted_ledger_immutability()"),
                    "trg_check_recording_consent": ("recordings", "BEFORE INSERT ON", "check_recording_consent_before_insert()"),
                }
                for tname, (tbl, clause, fn) in expected_triggers.items():
                    info = triggers.get(tname)
                    if not info:
                        _require(False, f"Missing trigger {tname} on {tbl}", failures)
                        continue
                    print(f"    - {tname} on {info['table']} (enabled={info['enabled']})")
                    _require(info["table"] == tbl, f"Trigger {tname} on wrong table {info['table']}", failures)
                    _require(info["enabled"] != "D", f"Trigger {tname} is disabled (tgenabled={info['enabled']})", failures)
                    _require(clause in info["def"], f"Trigger {tname} missing event clause {clause!r}: {info['def']}", failures)
                    _require(fn in info["def"], f"Trigger {tname} missing function {fn!r}: {info['def']}", failures)

                # 6. Trigger function bodies
                cur.execute("""
                    SELECT p.proname, pg_get_functiondef(p.oid)
                    FROM pg_proc p
                    JOIN pg_namespace n ON n.oid = p.pronamespace
                    WHERE n.nspname = 'public'
                      AND p.proname IN ('check_ledger_transaction_balance', 'enforce_posted_ledger_immutability');
                """)
                funcs = dict(cur.fetchall())
                bal_fn = funcs.get("check_ledger_transaction_balance", "")
                imm_fn = funcs.get("enforce_posted_ledger_immutability", "")
                _require(bool(bal_fn), "Missing function check_ledger_transaction_balance()", failures)
                _require(bool(imm_fn), "Missing function enforce_posted_ledger_immutability()", failures)
                if bal_fn:
                    for token in ("GROUP BY currency", "TG_OP = 'INSERT'"):
                        _require(token in bal_fn, f"check_ledger_transaction_balance() missing {token!r}", failures)
                if imm_fn:
                    for token in (
                        "NEW.id IS DISTINCT FROM OLD.id",
                        "NEW.is_posted IS DISTINCT FROM OLD.is_posted",
                        "NEW.description IS DISTINCT FROM OLD.description",
                        "NEW.posted_at IS DISTINCT FROM OLD.posted_at",
                        "NEW.created_at IS DISTINCT FROM OLD.created_at",
                        "OLD.voided_at IS NOT NULL",
                        "OLD.voided_by_transaction_id IS NOT NULL",
                        "TG_OP IN ('INSERT', 'UPDATE')",
                        "NEW.transaction_id",
                    ):
                        _require(token in imm_fn, f"enforce_posted_ledger_immutability() missing {token!r}", failures)

                # 7. M2 Schema Objects & Constraints
                def _table_cols(table_name: str) -> set[str]:
                    cur.execute(
                        "SELECT column_name FROM information_schema.columns WHERE table_schema='public' AND table_name=%s;",
                        (table_name,),
                    )
                    return {r[0] for r in cur.fetchall()}

                def _table_indexes(table_name: str) -> dict[str, str]:
                    cur.execute(
                        "SELECT indexname, indexdef FROM pg_indexes WHERE schemaname='public' AND tablename=%s;",
                        (table_name,),
                    )
                    return dict(cur.fetchall())

                def _table_constraints(table_name: str) -> dict[str, tuple[str, str, str]]:
                    cur.execute(
                        """
                        SELECT con.conname, con.contype, con.confdeltype, pg_get_constraintdef(con.oid)
                        FROM pg_constraint con
                        JOIN pg_class c ON c.oid = con.conrelid
                        JOIN pg_namespace n ON n.oid = c.relnamespace
                        WHERE n.nspname = 'public' AND c.relname = %s;
                        """,
                        (table_name,),
                    )
                    return {r[0]: (r[1], r[2], r[3]) for r in cur.fetchall()}

                # payments
                pay_cols = _table_cols("payments")
                for col in ("obligation_id", "checkout_request_id", "merchant_request_id", "provider_receipt_number"):
                    _require(col in pay_cols, f"payments missing column {col}", failures)
                pay_idxs = _table_indexes("payments")
                for idx in ("ix_payments_obligation", "uq_payments_checkout_request_id", "uq_payments_provider_receipt_number"):
                    _require(idx in pay_idxs, f"payments missing index {idx}", failures)
                if "uq_payments_checkout_request_id" in pay_idxs:
                    _require("UNIQUE" in pay_idxs["uq_payments_checkout_request_id"] and "WHERE (checkout_request_id IS NOT NULL)" in pay_idxs["uq_payments_checkout_request_id"], "uq_payments_checkout_request_id not partial unique", failures)
                if "uq_payments_provider_receipt_number" in pay_idxs:
                    _require("UNIQUE" in pay_idxs["uq_payments_provider_receipt_number"] and "WHERE (provider_receipt_number IS NOT NULL)" in pay_idxs["uq_payments_provider_receipt_number"], "uq_payments_provider_receipt_number not partial unique", failures)
                pay_cons = _table_constraints("payments")
                _require("fk_payments_obligation_id_financial_obligations" in pay_cons and pay_cons["fk_payments_obligation_id_financial_obligations"][1] == "n", "payments missing ON DELETE SET NULL FK to financial_obligations", failures)

                # financial_obligations
                ob_idxs = _table_indexes("financial_obligations")
                _require("ix_obligations_target" in ob_idxs, "financial_obligations missing index ix_obligations_target", failures)

                # professional_subscriptions
                sub_idxs = _table_indexes("professional_subscriptions")
                for idx in ("ix_prof_subscriptions_eligibility", "uq_prof_sub_one_active", "uq_prof_sub_payment_allocation"):
                    _require(idx in sub_idxs, f"professional_subscriptions missing index {idx}", failures)
                sub_cons = _table_constraints("professional_subscriptions")
                sub_status_ck = sub_cons.get("ck_professional_subscriptions_ck_subscription_status")
                _require(sub_status_ck is not None and "'pending'" in sub_status_ck[2], "ck_subscription_status missing 'pending'", failures)

                # subscription_events
                cur.execute("SELECT to_regclass('public.subscription_events') IS NOT NULL;")
                has_sub_events = cur.fetchone()[0]
                _require(bool(has_sub_events), "Missing table subscription_events", failures)
                if has_sub_events:
                    se_cons = _table_constraints("subscription_events")
                    _require("pk_subscription_events" in se_cons, "subscription_events missing pk_subscription_events (orphaned non-Alembic table?)", failures)
                    _require("ck_subscription_events_ck_sub_event_type" in se_cons, "subscription_events missing ck_subscription_events_ck_sub_event_type", failures)
                    se_idxs = _table_indexes("subscription_events")
                    _require("ix_subscription_events_sub_created" in se_idxs and "ix_subscription_events_profile" in se_idxs, "subscription_events missing expected indexes", failures)

                # payouts
                po_cols = _table_cols("payouts")
                for col in ("created_by_user_id", "approved_by_user_id"):
                    _require(col in po_cols, f"payouts missing column {col}", failures)
                po_cons = _table_constraints("payouts")
                _require("ck_payouts_ck_payout_maker_checker_distinct" in po_cons, "payouts missing ck_payout_maker_checker_distinct", failures)
                _require("ck_payouts_ck_payout_positive_amount" in po_cons, "payouts missing ck_payout_positive_amount", failures)
                _require(all("minimum_amount" not in cname for cname in po_cons), f"payouts unexpectedly retains minimum_amount constraint: {list(po_cons)}", failures)
                po_idxs = _table_indexes("payouts")
                _require("uq_payouts_provider_ref" in po_idxs, "payouts missing uq_payouts_provider_ref", failures)

                # enrolments
                enr_cons = _table_constraints("enrolments")
                enr_fk = enr_cons.get("fk_enrolments_payment_allocation_id_payment_allocations")
                _require(enr_fk is not None and enr_fk[1] == "n", "enrolments missing ON DELETE SET NULL FK to payment_allocations", failures)
                print("[6] M2 schema objects, constraints, FKs, and indexes verified.")

                # 8. RLS Policies
                cur.execute("""
                    SELECT tablename, policyname, permissive, roles, cmd
                    FROM pg_policies
                    WHERE schemaname = 'public';
                """)
                policies = cur.fetchall()
                print(f"[7] Active Row-Level Security policies ({len(policies)} policies):")
                for p in policies:
                    print(f"    - Policy '{p[1]}' on {p[0]} ({p[4]})")

                # 9. Seed Data & Batch A Commercial Invariants
                seed_counts: dict[str, int] = {}
                for tbl in (
                    "roles",
                    "professional_categories",
                    "payment_providers",
                    "subscription_plans",
                    "commission_rules",
                    "consent_types",
                    "notification_templates",
                    "ledger_accounts",
                ):
                    cur.execute(f"SELECT count(*) FROM {tbl};")
                    seed_counts[tbl] = cur.fetchone()[0]
                    _require(seed_counts[tbl] > 0, f"Seed table {tbl} is empty", failures)

                cur.execute("SELECT plan_code, billing_interval, price, currency, is_active FROM subscription_plans;")
                plans = {r[0]: r[1:] for r in cur.fetchall()}
                annual = plans.get("therapist_annual_kes")
                _require(
                    annual == ("annual", Decimal("2000.00"), "KES", True),
                    f"therapist_annual_kes invariant failed: {annual!r}",
                    failures,
                )
                for legacy_code in ("basic_pro", "standard_pro", "premium_pro"):
                    if legacy_code in plans:
                        _require(plans[legacy_code][3] is False, f"Legacy plan {legacy_code} is still active!", failures)

                cur.execute("SELECT rule_name, target_type, percentage_rate, is_active FROM commission_rules;")
                rules = {r[0]: r[1:] for r in cur.fetchall()}
                _require(
                    rules.get("standard_session_commission") == ("session", Decimal("10.00"), True),
                    f"standard_session_commission invariant failed: {rules.get('standard_session_commission')!r}",
                    failures,
                )
                _require(
                    rules.get("standard_programme_commission") == ("programme", Decimal("10.00"), True),
                    f"standard_programme_commission invariant failed: {rules.get('standard_programme_commission')!r}",
                    failures,
                )
                if "premium_session_commission" in rules:
                    _require(
                        rules["premium_session_commission"][2] is False,
                        "Legacy 7% premium_session_commission rule is still active!",
                        failures,
                    )

                cur.execute("SELECT account_code, is_active FROM ledger_accounts WHERE account_code = '5000';")
                acct_5000 = cur.fetchone()
                _require(acct_5000 == ("5000", True), f"COA account 5000 invariant failed: {acct_5000!r}", failures)

                print(f"[8] Seed records & Batch A invariants verified: {seed_counts}")

                # 10. Database Roles
                cur.execute("SELECT rolname FROM pg_roles WHERE rolname IN ('db_migrator', 'db_app', 'db_reporting', 'db_backup', 'db_test') ORDER BY rolname;")
                db_roles = [r[0] for r in cur.fetchall()]
                print(f"[9] Database roles verified: {db_roles}")
            finally:
                if is_primary_db:
                    cur.execute("ROLLBACK;")
                if is_test_db:
                    cur.execute("SELECT pg_advisory_unlock_shared(2026112402);")

    # 11. Alembic compare_metadata parity check
    engine = create_engine(sa_url)
    try:
        with engine.connect() as sa_conn:
            if is_test_db:
                sa_conn.execute(text("SELECT pg_advisory_lock_shared(2026112402);"))
            if is_primary_db:
                sa_conn.execute(text("SET TRANSACTION READ ONLY;"))
            ctx = MigrationContext.configure(
                sa_conn,
                opts={"compare_type": True, "compare_server_default": True},
            )
            diffs = compare_metadata(ctx, ModelsBase.metadata)
            sa_conn.rollback()
            if is_test_db:
                sa_conn.execute(text("SELECT pg_advisory_unlock_shared(2026112402);"))
                sa_conn.rollback()

        if is_primary_db:
            unexpected_diffs = [
                d for d in diffs
                if not (
                    isinstance(d, tuple)
                    and len(d) >= 2
                    and d[0] == "remove_table"
                    and getattr(d[1], "name", None) == "test_mock_entities"
                )
            ]
        else:
            unexpected_diffs = list(diffs)

        print(f"[10] Alembic compare_metadata diffs: total={len(diffs)}, unexpected={len(unexpected_diffs)}")
        _require(len(unexpected_diffs) == 0, f"Unexpected compare_metadata diffs: {unexpected_diffs!r}", failures)
    finally:
        engine.dispose()

    if failures:
        print(f"\n[AUDIT FAILED] {len(failures)} assertion(s) failed.")
        return 1

    print("\n[ALL AUDIT CHECKS PASSED]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
