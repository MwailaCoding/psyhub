"""
Milestone 1 Empirical Challenge Test Harness: Pool Concurrency & RLS Isolation Stress Testing
File: database/tests/concurrency/challenge_pool.py

Tests:
1. High-concurrency session checkout/checkin lifecycle with QueuePool (20 concurrent threads).
2. RLS transaction-local context isolation and zero context leakage across connection reuse.
3. Nested transaction savepoints: partial rollback with clean outer commit, multi-level nesting, and outer abort.
4. Read-only transaction enforcement and transition back to read-write.
5. Pool exhaustion, timeout, and recovery under resource pressure.
"""

from __future__ import annotations

import os
import sys
import time
import uuid
import threading
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Tuple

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

import pytest
from sqlalchemy import create_engine, text, select, event, Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import QueuePool
from sqlalchemy.exc import TimeoutError as PoolTimeoutError, DBAPIError

from psychhub_db.core.config import DatabaseSettings
from psychhub_db.core.engine import create_db_engine, register_pool_listeners
from psychhub_db.core.session import transaction_context, set_transaction_rls_context, get_session_factory

# Configure logging
logging.basicConfig(level=logging.INFO, format="[%(asctime)s] [%(levelname)s] %(message)s")
logger = logging.getLogger("challenge_pool")

# Determine target database URL
TEST_DB_PORT = os.getenv("PSYCHHUB_TEST_PORT", "54331")
DEFAULT_POSTGRES_URL = f"postgresql+psycopg://postgres:@127.0.0.1:{TEST_DB_PORT}/psychhub_dev"
TARGET_URL = os.getenv("PSYCHHUB_CHALLENGE_DB_URL", DEFAULT_POSTGRES_URL)


def setup_test_engine(pool_size: int = 5, max_overflow: int = 5, pool_timeout: float = 15.0) -> Engine:
    """Creates an engine with specified QueuePool configuration."""
    return create_db_engine(
        url=TARGET_URL,
        pool_class=QueuePool,
        pool_size=pool_size,
        max_overflow=max_overflow,
        pool_timeout=pool_timeout,
        pool_recycle=1800,
        pool_pre_ping=True,
    )


def test_concurrent_pool_checkout_checkin_lifecycle():
    """
    Challenge 1: High concurrency checkout/checkin lifecycle under QueuePool.
    Executes 20 concurrent threads running 10 short transactions each (200 transactions total).
    Verifies zero connection leaks, 100% transaction integrity, and clean pool return.
    """
    logger.info("=== Challenge 1: Concurrent Session Checkout/Checkin Lifecycle ===")
    engine = setup_test_engine(pool_size=5, max_overflow=5, pool_timeout=20.0)
    factory = get_session_factory(engine)

    # Prepare concurrency tracking table
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS concurrency_stress_events;"))
        conn.execute(text("""
            CREATE TABLE concurrency_stress_events (
                id SERIAL PRIMARY KEY,
                thread_id INT NOT NULL,
                cycle_id INT NOT NULL,
                tx_token UUID NOT NULL,
                created_at TIMESTAMPTZ DEFAULT clock_timestamp()
            );
        """))

    num_threads = 20
    cycles_per_thread = 10
    total_expected_records = num_threads * cycles_per_thread
    errors: List[str] = []

    def worker_task(thread_id: int) -> int:
        successful_cycles = 0
        for cycle_id in range(cycles_per_thread):
            tx_token = uuid.uuid4()
            try:
                with transaction_context(factory=factory) as sess:
                    sess.execute(
                        text("""
                            INSERT INTO concurrency_stress_events (thread_id, cycle_id, tx_token)
                            VALUES (:tid, :cid, :token)
                        """),
                        {"tid": thread_id, "cid": cycle_id, "token": str(tx_token)},
                    )
                    # Simulated micro-contention
                    time.sleep(0.003)
                successful_cycles += 1
            except Exception as exc:
                errors.append(f"Thread {thread_id} Cycle {cycle_id} failed: {exc}")
        return successful_cycles

    start_time = time.time()
    with ThreadPoolExecutor(max_workers=num_threads) as executor:
        futures = [executor.submit(worker_task, tid) for tid in range(num_threads)]
        results = [f.result() for f in as_completed(futures)]

    duration = time.time() - start_time
    logger.info("Completed %d transactions across %d threads in %.3f seconds (%.1f tx/s)",
                sum(results), num_threads, duration, sum(results) / duration)

    assert len(errors) == 0, f"Encountered {len(errors)} concurrency errors: {errors[:5]}"
    assert sum(results) == total_expected_records, f"Expected {total_expected_records} successes, got {sum(results)}"

    # Verify rows in database
    with engine.connect() as conn:
        count = conn.execute(text("SELECT count(*) FROM concurrency_stress_events;")).scalar()
        assert count == total_expected_records, f"Database has {count} rows; expected {total_expected_records}"

    # Verify pool connections are checked in
    pool = engine.pool
    logger.info("QueuePool state: size=%d, checked_in=%d, checked_out=%d, overflow=%d",
                pool.size(), pool.checkedin(), pool.checkedout(), pool.overflow())
    assert pool.checkedout() == 0, f"Pool has lingering checked-out connections: {pool.checkedout()}"
    engine.dispose()
    logger.info("Challenge 1: PASSED")


def test_rls_context_isolation_across_pool_checkouts():
    """
    Challenge 2: RLS Context Isolation and Prevention of Pool Poisoning.
    Verifies that when a session sets transaction-local context (app.current_user_id),
    upon COMMIT or ROLLBACK, the connection returns to the pool clean and subsequent
    checkouts see clean state. Also verifies RESET ALL sanitization on checkin.
    """
    logger.info("=== Challenge 2: RLS Context Isolation & Pool Poisoning Prevention ===")
    # pool_size=1, max_overflow=0 to guarantee immediate reuse of the EXACT SAME physical connection!
    engine = setup_test_engine(pool_size=1, max_overflow=0, pool_timeout=10.0)
    factory = get_session_factory(engine)

    user_a = uuid.uuid4()
    tenant_a = uuid.uuid4()
    role_a = "clinical_psychologist"

    # 1. Transaction A commits with RLS context
    with transaction_context(user_id=user_a, role=role_a, tenant_id=tenant_a, factory=factory) as sess:
        u_val = sess.execute(text("SELECT current_setting('app.current_user_id', true);")).scalar()
        r_val = sess.execute(text("SELECT current_setting('app.current_role', true);")).scalar()
        t_val = sess.execute(text("SELECT current_setting('app.current_tenant_id', true);")).scalar()
        assert u_val == str(user_a), f"Expected user {user_a}, got {u_val}"
        assert r_val == role_a, f"Expected role {role_a}, got {r_val}"
        assert t_val == str(tenant_a), f"Expected tenant {tenant_a}, got {t_val}"

    # 2. Immediate checkout on the SAME physical connection without RLS context
    with transaction_context(factory=factory) as sess:
        u_val = sess.execute(text("SELECT current_setting('app.current_user_id', true);")).scalar()
        r_val = sess.execute(text("SELECT current_setting('app.current_role', true);")).scalar()
        t_val = sess.execute(text("SELECT current_setting('app.current_tenant_id', true);")).scalar()
        assert u_val in ("", None), f"LEAK DETECTED! app.current_user_id leaked: {u_val}"
        assert r_val in ("", None), f"LEAK DETECTED! app.current_role leaked: {r_val}"
        assert t_val in ("", None), f"LEAK DETECTED! app.current_tenant_id leaked: {t_val}"

    # 3. Transaction B rolls back after setting context
    user_b = uuid.uuid4()
    try:
        with transaction_context(user_id=user_b, role="safeguarding_lead", factory=factory) as sess:
            u_val = sess.execute(text("SELECT current_setting('app.current_user_id', true);")).scalar()
            assert u_val == str(user_b)
            raise RuntimeError("Forced abort to test rollback sanitization")
    except RuntimeError:
        pass

    # 4. Immediate checkout after rollback must see clean state
    with transaction_context(factory=factory) as sess:
        u_val = sess.execute(text("SELECT current_setting('app.current_user_id', true);")).scalar()
        assert u_val in ("", None), f"LEAK DETECTED AFTER ROLLBACK! app.current_user_id leaked: {u_val}"

    # 5. Stress test: Adversarial session-level GUC injection (SET vs SET LOCAL)
    # If a developer accidentally executes session-level SET, the checkin listener RESET ALL must clean it!
    with factory() as sess:
        sess.execute(text("SET app.current_user_id = 'adversarial_leaked_admin';"))
        sess.commit()

    # Next checkout must be clean because on_checkin executes RESET ALL
    with factory() as sess:
        u_val = sess.execute(text("SELECT current_setting('app.current_user_id', true);")).scalar()
        assert u_val in ("", None), f"LEAK DETECTED! RESET ALL failed to clear session-level GUC: {u_val}"

    engine.dispose()
    logger.info("Challenge 2: PASSED")


def test_nested_transaction_savepoints():
    """
    Challenge 3: Nested Transaction Savepoints.
    Tests:
    1. Outer transaction, nested savepoint rollback, outer transaction commits cleanly.
    2. Multi-level nested savepoints (depth 3) with selective rollbacks.
    3. Outer transaction rollback superseding all inner nested commits.
    """
    logger.info("=== Challenge 3: Nested Transaction Savepoints ===")
    engine = setup_test_engine(pool_size=2, max_overflow=0)
    factory = get_session_factory(engine)

    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS savepoint_test;"))
        conn.execute(text("""
            CREATE TABLE savepoint_test (
                id SERIAL PRIMARY KEY,
                tag TEXT NOT NULL
            );
        """))

    # Test 3.1: Savepoint rollback allows outer commit
    with transaction_context(factory=factory) as outer_sess:
        outer_sess.execute(text("INSERT INTO savepoint_test (tag) VALUES ('outer_1');"))

        # Inner savepoint
        try:
            with transaction_context(session=outer_sess) as nested_sess:
                nested_sess.execute(text("INSERT INTO savepoint_test (tag) VALUES ('nested_fail');"))
                raise ValueError("Simulated failure inside savepoint")
        except ValueError:
            pass  # Handled: savepoint rolled back

        # Outer transaction resumes and adds outer_2
        outer_sess.execute(text("INSERT INTO savepoint_test (tag) VALUES ('outer_2');"))

    # Verify state
    with engine.connect() as conn:
        rows = [r[0] for r in conn.execute(text("SELECT tag FROM savepoint_test ORDER BY id;")).fetchall()]
        assert rows == ["outer_1", "outer_2"], f"Unexpected savepoint state: {rows}"

    # Test 3.2: Multi-level nesting (depth 3)
    with transaction_context(factory=factory) as sess1:
        sess1.execute(text("INSERT INTO savepoint_test (tag) VALUES ('level_1');"))

        with transaction_context(session=sess1) as sess2:
            sess2.execute(text("INSERT INTO savepoint_test (tag) VALUES ('level_2_ok');"))

            try:
                with transaction_context(session=sess2) as sess3:
                    sess3.execute(text("INSERT INTO savepoint_test (tag) VALUES ('level_3_fail');"))
                    raise RuntimeError("Level 3 failure")
            except RuntimeError:
                pass

            sess2.execute(text("INSERT INTO savepoint_test (tag) VALUES ('level_2_after');"))

    # Verify state
    with engine.connect() as conn:
        rows = [r[0] for r in conn.execute(text("SELECT tag FROM savepoint_test WHERE tag LIKE 'level%' ORDER BY id;")).fetchall()]
        assert rows == ["level_1", "level_2_ok", "level_2_after"], f"Multi-level savepoint state invalid: {rows}"

    # Test 3.3: Outer rollback supersedes inner commits
    try:
        with transaction_context(factory=factory) as outer_sess:
            outer_sess.execute(text("INSERT INTO savepoint_test (tag) VALUES ('outer_abort_1');"))
            with transaction_context(session=outer_sess) as nested_sess:
                nested_sess.execute(text("INSERT INTO savepoint_test (tag) VALUES ('nested_in_aborted_outer');"))
            # Outer aborts
            raise RuntimeError("Forced outer abort")
    except RuntimeError:
        pass

    with engine.connect() as conn:
        aborted_rows = conn.execute(text("SELECT count(*) FROM savepoint_test WHERE tag LIKE '%abort%';")).scalar()
        assert aborted_rows == 0, f"Aborted rows persisted: {aborted_rows}"

    engine.dispose()
    logger.info("Challenge 3: PASSED")


def test_read_only_transactions():
    """
    Challenge 4: Read-Only Transactions.
    Verifies that:
    1. Read-only transactions allow SELECT queries and automatically roll back on exit.
    2. Read-only transactions reject DML/DDL write attempts on PostgreSQL.
    3. Read-only transactions do not poison subsequent read-write checkouts.
    """
    logger.info("=== Challenge 4: Read-Only Transactions ===")
    engine = setup_test_engine(pool_size=2, max_overflow=0)
    factory = get_session_factory(engine)

    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS ro_test;"))
        conn.execute(text("CREATE TABLE ro_test (id INT, val TEXT);"))
        conn.execute(text("INSERT INTO ro_test VALUES (1, 'initial');"))

    # 4.1: Clean SELECT in read-only mode
    with transaction_context(read_only=True, factory=factory) as sess:
        val = sess.execute(text("SELECT val FROM ro_test WHERE id = 1;")).scalar()
        assert val == "initial"

    # 4.2: Writing inside read-only transaction must fail
    write_failed = False
    try:
        with transaction_context(read_only=True, factory=factory) as sess:
            sess.execute(text("INSERT INTO ro_test VALUES (2, 'unauthorized');"))
    except Exception as exc:
        write_failed = True
        logger.info("Read-only write successfully rejected: %s (%s)", type(exc).__name__, exc)

    assert write_failed, "CRITICAL: Write operation succeeded inside read_only=True transaction!"

    # Verify table row count remains 1
    with engine.connect() as conn:
        count = conn.execute(text("SELECT count(*) FROM ro_test;")).scalar()
        assert count == 1, f"Table was modified! Count={count}"

    # 4.3: Subsequent read-write checkout on the same connection works cleanly
    with transaction_context(read_only=False, factory=factory) as sess:
        sess.execute(text("INSERT INTO ro_test VALUES (3, 'legitimate_write');"))

    with engine.connect() as conn:
        count = conn.execute(text("SELECT count(*) FROM ro_test;")).scalar()
        assert count == 2, f"Read-write transaction failed to persist! Count={count}"

    engine.dispose()
    logger.info("Challenge 4: PASSED")


def test_pool_exhaustion_timeout_and_recovery():
    """
    Challenge 5: Pool Exhaustion, Timeout, and Recovery.
    Verifies that when QueuePool is exhausted (pool_size + max_overflow reached),
    subsequent checkout requests block and raise TimeoutError after pool_timeout.
    Verifies that releasing held connections allows the pool to recover immediately.
    """
    logger.info("=== Challenge 5: Pool Exhaustion & Recovery ===")
    # Strict small pool: size=2, overflow=0, timeout=1.0s
    engine = setup_test_engine(pool_size=2, max_overflow=0, pool_timeout=1.0)
    factory = get_session_factory(engine)

    held_sessions = []
    try:
        # Checkout connection 1
        s1 = factory()
        s1.execute(text("SELECT 1;"))
        held_sessions.append(s1)

        # Checkout connection 2 (pool now 100% full)
        s2 = factory()
        s2.execute(text("SELECT 1;"))
        held_sessions.append(s2)

        assert engine.pool.checkedout() == 2, f"Expected 2 checked out, got {engine.pool.checkedout()}"

        # Attempt checkout connection 3 (should timeout after 1.0s)
        timeout_occurred = False
        start_t = time.time()
        try:
            s3 = factory()
            s3.execute(text("SELECT 1;"))
            held_sessions.append(s3)
        except PoolTimeoutError as te:
            timeout_occurred = True
            elapsed = time.time() - start_t
            logger.info("Pool checkout correctly timed out after %.2f seconds (%s)", elapsed, te)
        except DBAPIError as dbe:
            if "timeout" in str(dbe).lower() or "queue" in str(dbe).lower():
                timeout_occurred = True

        assert timeout_occurred, "CRITICAL: Pool failed to enforce timeout under exhaustion!"

    finally:
        # Release all held sessions
        for s in held_sessions:
            s.close()

    # Verify recovery: fresh checkout succeeds immediately
    with factory() as recovery_sess:
        res = recovery_sess.execute(text("SELECT 42;")).scalar()
        assert res == 42, f"Recovery query failed: {res}"

    assert engine.pool.checkedout() == 0, f"Pool still has checked out connections: {engine.pool.checkedout()}"
    engine.dispose()
    logger.info("Challenge 5: PASSED")


def run_all_challenges():
    """Main execution entrypoint for empirical test suite."""
    print("=" * 75)
    print("PSYCHHUB EMPIRICAL CHALLENGER: POOL CONCURRENCY & RLS ISOLATION")
    print(f"Target Database: {TARGET_URL}")
    print("=" * 75)

    suite_start = time.time()
    tests = [
        ("Challenge 1: Concurrent Checkout/Checkin Lifecycle", test_concurrent_pool_checkout_checkin_lifecycle),
        ("Challenge 2: RLS Context Isolation & Pool Poisoning Prevention", test_rls_context_isolation_across_pool_checkouts),
        ("Challenge 3: Nested Transaction Savepoints", test_nested_transaction_savepoints),
        ("Challenge 4: Read-Only Transactions", test_read_only_transactions),
        ("Challenge 5: Pool Exhaustion & Recovery", test_pool_exhaustion_timeout_and_recovery),
    ]

    passed = 0
    failed = 0
    failures = []

    for name, test_fn in tests:
        print(f"\n--- Running: {name} ---")
        try:
            test_fn()
            passed += 1
            print(f"[PASS] {name}: SUCCESS")
        except Exception as exc:
            failed += 1
            failures.append((name, exc))
            print(f"[FAIL] {name}: FAILED: {exc}")
            import traceback
            traceback.print_exc()

    total_duration = time.time() - suite_start
    print("\n" + "=" * 75)
    print(f"RESULTS: {passed} PASSED, {failed} FAILED out of {len(tests)} tests in {total_duration:.2f}s")
    print("=" * 75)

    if failed > 0:
        sys.exit(1)
    else:
        sys.exit(0)


if __name__ == "__main__":
    run_all_challenges()
