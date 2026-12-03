# BE-WS14 Deliverable 09: Concurrency Test Matrix

**Document Identifier:** `PSYCHHUB-QA-WS14-DOC-09-CONCURRENCY`  
**Classification:** Authoritative QA Engineering Specification & Verification Test Matrix  
**Workstream:** BE-WS14 (Independent QA Architecture & Acceptance Testing)  
**Author:** Agent G04/G06 — Financial Integrity, Concurrency, Performance & Reliability Specialist  
**Governing Documents:**
- `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md`
- `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator\PROJECT.md`
- `database/alembic/versions/031e6e8c762e_initial_schema.py`
- `database/tests/concurrency/test_booking_slot_exclusion.py`
- `docs/specifications/phase6/group_e/callback_verification_and_idempotency_design.md`
- `docs/specifications/wave1_group_a/background_processing_recommendation.md`
**Target Environment:** PostgreSQL 18.x with `btree_gist` extension, Redis 7.x, Python 3.12+ (psycopg 3)  
**Status:** Complete Authoritative Engineering Specification (Wave 1 QA Baseline)  

---

## 1. Executive Summary & Concurrency Engineering Principles

In digital mental health platforms, race conditions are not merely performance bottlenecks—they represent critical clinical and legal liabilities. A double-booked therapy session forces a vulnerable client in psychological crisis to be turned away at appointment time; a race condition on wallet debits permits fraudulent overdraws; and duplicate outbox dispatches can blast duplicate appointment reminders or execute double-payments.

Application-level checks (e.g. `SELECT` followed by `INSERT` in Python) fail under concurrent load because the second transaction executes its query before the first transaction commits. Therefore, PsychHub enforces concurrency safety across five architectural layers:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        LAYER 1: POSTGRESQL ENGINE EXCLUSION CONSTRAINTS                │
│  btree_gist temporal non-overlap on slot_reservations(professional_id, tstzrange)      │
│  - Blocks double-booking at the physical storage engine layer (Error 23P01).          │
└───────────────────────────────────────────┬────────────────────────────────────────────┘
                                            │
                                            ▼
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                     LAYER 2: PESSIMISTIC ROW-LEVEL DATABASE LOCKING                    │
│  SELECT ... FOR UPDATE / SELECT ... FOR UPDATE SKIP LOCKED                             │
│  - Serializes wallet balance deductions and prevents outbox polling worker collisions. │
└───────────────────────────────────────────┬────────────────────────────────────────────┘
                                            │
                                            ▼
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                      LAYER 3: DISTRIBUTED INGRESS MUTEX LOCKS (REDIS)                  │
│  Atomic SETNX with TTL (300s) + Lua Scripted Release                                   │
│  - Co-ordinates distributed webhook ingestion nodes prior to hitting PostgreSQL.       │
└───────────────────────────────────────────┬────────────────────────────────────────────┘
                                            │
                                            ▼
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                   LAYER 4: TRANSACTION ISOLATION & DEADLOCK RECOVERY                   │
│  READ COMMITTED / REPEATABLE READ with automatic backoff retry on SQLSTATE 40P01.      │
└───────────────────────────────────────────┬────────────────────────────────────────────┘
                                            │
                                            ▼
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                    LAYER 5: ATOMIC TRANSACTIONAL OUTBOX DISPATCH                       │
│  FOR UPDATE SKIP LOCKED ensures multi-threaded workers dequeue disjoint partitions.   │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

This matrix establishes the comprehensive test harness, verification specifications, and executable code examples to guarantee zero concurrency anomalies across PsychHub.

---

## 2. Double-Booking Prevention & GiST Temporal Exclusion Constraint

### 2.1 Mathematical Formulation of Temporal Overlap

A therapy consultation slot is defined as a half-open timestamp range $[T_{\text{start}}, T_{\text{end}})$, where $T_{\text{end}} > T_{\text{start}}$.
Two slots $[S_1, E_1)$ and $[S_2, E_2)$ for the same practitioner collide if and only if their intersection is non-empty:
$$[S_1, E_1) \cap [S_2, E_2) \ne \emptyset \iff (S_1 < E_2) \land (S_2 < E_1)$$

### 2.2 PostgreSQL `btree_gist` Exclusion Constraint Definition

The authoritative Alembic migration `031e6e8c762e_initial_schema.py` deploys the GiST temporal exclusion constraint:

```sql
CREATE EXTENSION IF NOT EXISTS btree_gist;

ALTER TABLE slot_reservations
ADD CONSTRAINT ex_slot_reservations_no_overlap
EXCLUDE USING gist (
    professional_profile_id WITH =,
    tstzrange(start_time, end_time) WITH &&
)
WHERE (status IN ('reserved', 'confirmed'));
```

### 2.3 Critical Properties of the Exclusion Constraint

1. **`professional_profile_id WITH =`**: Enabled by the `btree_gist` extension, this scopes the collision check per practitioner. Two *different* professionals can hold reservations for the identical time window simultaneously.
2. **`tstzrange(start_time, end_time) WITH &&`**: Native PostgreSQL range overlap operator.
3. **Half-Open Range Bounds `[)`**:
   - Slot A: `[10:00, 11:00)`
   - Slot B: `[11:00, 12:00)`
   - Because bounds are half-open, $11:00$ is excluded from Slot A and included in Slot B. The intersection is empty ($\emptyset$). Back-to-back consultations succeed without conflict.
4. **Partial Predicate `WHERE (status IN ('reserved', 'confirmed'))`**:
   - Reservations in status `'released'` or `'expired'` are excluded from the index.
   - When a 15-minute reservation hold expires, updating `status = 'expired'` immediately unblocks the time window for competing clients without deleting historical audit rows.
5. **Native Error Code**: A collision raises PostgreSQL error **`23P01` (`exclusion_violation`)**, which the application maps to HTTP 409 Conflict with code `SLOT_ALREADY_RESERVED`.

---

## 3. The 10-Worker Concurrent Slot Reservation Race Harness

To rigorously prove that application-level concurrency races cannot bypass the GiST exclusion constraint, PsychHub requires an automated 10-worker concurrent race condition test harness.

### 3.1 Race Harness Architecture & Execution Sequence

```mermaid
sequenceDiagram
    autonumber
    participant Harness as Async Test Runner (asyncio.gather)
    participant W1 as Worker 1
    participant W2 as Worker 2
    participant Wn as Workers 3..10
    participant DB as PostgreSQL 18 (ex_slot_reservations_no_overlap)

    Note over Harness: Setup: Professional ID = P1, Slot = [14:00, 15:00)
    Harness->>W1: Dispatch POST /bookings/reserve (P1, 14:00-15:00)
    Harness->>W2: Dispatch POST /bookings/reserve (P1, 14:00-15:00)
    Harness->>Wn: Dispatch POST /bookings/reserve (P1, 14:00-15:00)

    par Simultaneous Execution (Within 1 Millisecond)
        W1->>DB: INSERT INTO slot_reservations (P1, [14:00, 15:00), status='reserved')
        W2->>DB: INSERT INTO slot_reservations (P1, [14:00, 15:00), status='reserved')
        Wn->>DB: INSERT INTO slot_reservations (P1, [14:00, 15:00), status='reserved')
    end

    Note over DB: Physical GiST Index Locks Slot Window
    DB-->>W1: COMMIT SUCCESS (Row Inserted)
    DB-->>W2: EXCEPTION 23P01: exclusion_violation
    DB-->>Wn: EXCEPTION 23P01: exclusion_violation

    W1-->>Harness: HTTP 201 Created (reservation_id = R1)
    W2-->>Harness: HTTP 409 Conflict (SLOT_ALREADY_RESERVED)
    Wn-->>Harness: HTTP 409 Conflict (SLOT_ALREADY_RESERVED)

    Note over Harness: Invariant Assertions:
    Note over Harness: 1. Exactly 1 Success (HTTP 201)
    Note over Harness: 2. Exactly 9 Conflicts (HTTP 409)
    Note over Harness: 3. DB Count of active reservations == 1
```

### 3.2 Executable Pytest-Asyncio 10-Worker Race Condition Harness

```python
"""Automated Pytest-Asyncio Race Condition Test Harness: 10 Concurrent Slot Reservations.

Tests PostgreSQL GiST exclusion constraint (ex_slot_reservations_no_overlap):
- 10 concurrent coroutines attempt to reserve the exact same professional time slot simultaneously.
- Asserts that exactly 1 request succeeds (HTTP 201 / DB commit).
- Asserts that exactly 9 requests fail with HTTP 409 Conflict / exclusion_violation (SQLSTATE 23P01).
- Asserts that zero database deadlocks occur.
"""

import asyncio
import uuid
from datetime import datetime, timezone, timedelta
from decimal import Decimal
import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

from psychhub_db.models.identity import User
from psychhub_db.models.professionals import ProfessionalProfile, ProfessionalService
from psychhub_db.models.bookings import SlotReservation


@pytest.mark.asyncio
class TestConcurrentSlotReservationRace:
    """Rigorous 10-worker concurrency race condition test harness."""

    async def test_ten_concurrent_reservations_yields_exactly_one_success(
        self, async_engine
    ):
        """TC-CONC-01: Proves GiST exclusion constraint prevents double-booking under load."""
        async_session_factory = sessionmaker(
            async_engine, class_=AsyncSession, expire_on_commit=False
        )

        # 1. Setup shared practitioner and service in database
        pro_user_id = uuid.uuid4()
        profile_id = uuid.uuid4()
        service_id = uuid.uuid4()

        start_time = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(days=2, hours=10)
        end_time = start_time + timedelta(minutes=60)

        async with async_session_factory() as setup_session:
            pro_user = User(
                id=pro_user_id,
                email=f"pro_race_{uuid.uuid4().hex[:6]}@example.com",
                password_hash="mock_hash",
                account_status="active",
            )
            profile = ProfessionalProfile(
                id=profile_id,
                user_id=pro_user_id,
                professional_title="Clinical Psychologist",
                bio="Bio",
                default_hourly_rate=Decimal("3500.00"),
                currency="KES",
                is_published=True,
            )
            service = ProfessionalService(
                id=service_id,
                professional_profile_id=profile_id,
                title="Individual Psychotherapy",
                description="Consultation",
                service_type="individual_therapy",
                duration_minutes=60,
                price=Decimal("3500.00"),
                is_active=True,
            )
            setup_session.add_all([pro_user, profile, service])
            await setup_session.commit()

        # 2. Worker task simulating an inbound API reservation request
        async def attempt_reservation_worker(worker_idx: int):
            # Each worker uses an independent database connection from the pool
            async with async_session_factory() as session:
                client_user = User(
                    id=uuid.uuid4(),
                    email=f"client_race_{worker_idx}_{uuid.uuid4().hex[:4]}@example.com",
                    password_hash="mock_hash",
                    account_status="active",
                )
                session.add(client_user)
                await session.flush()

                reservation = SlotReservation(
                    id=uuid.uuid4(),
                    professional_profile_id=profile_id,
                    client_user_id=client_user.id,
                    service_id=service_id,
                    start_time=start_time,
                    end_time=end_time,
                    status="reserved",
                    expires_at=datetime.now(timezone.utc) + timedelta(minutes=15),
                )
                session.add(reservation)

                try:
                    # Flush and commit to trigger GiST exclusion constraint in PostgreSQL
                    await session.commit()
                    return {"worker": worker_idx, "status": "success", "res_id": reservation.id}
                except Exception as exc:
                    await session.rollback()
                    err_msg = str(exc).lower()
                    is_exclusion = (
                        "23p01" in err_msg
                        or "exclusion" in err_msg
                        or "ex_slot_reservations_no_overlap" in err_msg
                    )
                    return {
                        "worker": worker_idx,
                        "status": "conflict" if is_exclusion else "error",
                        "error": str(exc),
                    }

        # 3. Fire all 10 worker coroutines simultaneously using asyncio.gather
        tasks = [attempt_reservation_worker(i) for i in range(10)]
        results = await asyncio.gather(*tasks)

        # 4. Statistical & Deterministic Assertions
        successes = [r for r in results if r["status"] == "success"]
        conflicts = [r for r in results if r["status"] == "conflict"]
        errors = [r for r in results if r["status"] == "error"]

        # Assert zero unhandled non-exclusion errors
        assert len(errors) == 0, f"Encountered unexpected non-exclusion errors: {errors}"

        # Assert EXACTLY 1 winner and EXACTLY 9 exclusion conflicts
        assert len(successes) == 1, f"Expected exactly 1 success, got {len(successes)}"
        assert len(conflicts) == 9, f"Expected exactly 9 conflicts, got {len(conflicts)}"

        # 5. Database State Verification: Assert exactly 1 row exists in PostgreSQL
        async with async_session_factory() as verify_session:
            stmt = select(SlotReservation).where(
                SlotReservation.professional_profile_id == profile_id,
                SlotReservation.start_time == start_time,
                SlotReservation.status == "reserved",
            )
            res = await verify_session.execute(stmt)
            saved_rows = res.scalars().all()
            assert len(saved_rows) == 1, f"Expected 1 saved row in DB, found {len(saved_rows)}"
            assert saved_rows[0].id == successes[0]["res_id"]
```

---

## 4. Simultaneous Wallet & Account Debits (Preventing Negative Balances)

When multiple concurrent requests attempt to deduct funds from a user's wallet, account balance, or unallocated credit, standard `SELECT` then `UPDATE` operations suffer from the **Lost Update Anomaly**.

### 4.1 The Concurrency Anomaly & Dual-Tier Defense

Suppose a client has an unallocated balance of **KES 3,000.00**. Two automated services (e.g. subscription renewal and consultation booking) simultaneously attempt to deduct **KES 2,000.00**.
- **Naive Implementation**: Both read `balance = 3000.00`. Both compute $3000 - 2000 = 1000$. Both write `balance = 1000.00`. The user spends KES 4,000.00 while only KES 2,000.00 is deducted (lost update).
- **Negative Balance Failure**: Alternatively, if both writes subtract sequentially without locking, balance becomes $3000 - 2000 - 2000 = -1000.00$, leaving the platform with an uncollectable deficit.

### 4.2 Dual-Tier Defense Strategy

1. **Tier 1: Atomic SQL Conditional Mutation**:
   ```sql
   UPDATE user_wallets 
   SET balance = balance - :deduction_amount,
       updated_at = clock_timestamp()
   WHERE user_id = :user_id 
     AND balance >= :deduction_amount;
   ```
   If the balance is insufficient, the `UPDATE` affects **0 rows**. The service inspects `rowcount`: if 0, it aborts immediately with HTTP 422 `INSUFFICIENT_FUNDS`.

2. **Tier 2: Relational Check Constraint**:
   ```sql
   ALTER TABLE user_wallets
   ADD CONSTRAINT ck_wallet_non_negative_balance
   CHECK (balance >= 0.00);
   ```
   Even if an application developer writes an errant query, PostgreSQL aborts the transaction with SQLSTATE `23514` (`check_violation`).

### 4.3 Concurrency Test Specification: 10 Concurrent Wallet Deductions

```python
"""Automated Pytest-Asyncio Verification: Concurrent Wallet Deduction Prevention.

Verifies:
- 10 concurrent requests attempting to deduct KES 500 against a KES 2,000 balance.
- Exactly 4 requests succeed (4 x 500 = 2,000).
- Exactly 6 requests are rejected with insufficient funds.
- Final wallet balance is exactly KES 0.00 (never negative).
"""

import asyncio
import uuid
from decimal import Decimal
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker


@pytest.mark.asyncio
async def test_concurrent_wallet_debits_prevent_negative_balance(async_engine):
    """TC-CONC-02: Proves concurrent debits cannot overdraw balance below 0.00."""
    session_factory = async_sessionmaker(async_engine, expire_on_commit=False)
    user_id = uuid.uuid4()
    initial_balance = Decimal("2000.00")
    deduction_amount = Decimal("500.00")

    # 1. Setup mock wallet table and initial balance
    async with session_factory() as session:
        await session.execute(
            text(
                """
                CREATE TEMP TABLE temp_wallets (
                    user_id UUID PRIMARY KEY,
                    balance NUMERIC(12, 2) NOT NULL CHECK (balance >= 0.00)
                ) ON COMMIT PRESERVE ROWS;
                """
            )
        )
        await session.execute(
            text("INSERT INTO temp_wallets (user_id, balance) VALUES (:uid, :bal)"),
            {"uid": user_id, "bal": initial_balance},
        )
        await session.commit()

    # 2. Worker performing atomic deduction
    async def debit_worker(worker_idx: int):
        async with session_factory() as session:
            # Atomic conditional update
            res = await session.execute(
                text(
                    """
                    UPDATE temp_wallets
                    SET balance = balance - :amount
                    WHERE user_id = :uid AND balance >= :amount
                    """
                ),
                {"uid": user_id, "amount": deduction_amount},
            )
            await session.commit()
            if res.rowcount == 1:
                return {"worker": worker_idx, "status": "debited"}
            else:
                return {"worker": worker_idx, "status": "insufficient_funds"}

    # 3. Fire 10 concurrent deduction tasks
    tasks = [debit_worker(i) for i in range(10)]
    results = await asyncio.gather(*tasks)

    # 4. Assertions
    debited = [r for r in results if r["status"] == "debited"]
    failed = [r for r in results if r["status"] == "insufficient_funds"]

    assert len(debited) == 4, f"Expected exactly 4 debits, got {len(debited)}"
    assert len(failed) == 6, f"Expected exactly 6 rejections, got {len(failed)}"

    # 5. Final balance check
    async with session_factory() as session:
        bal = await session.execute(
            text("SELECT balance FROM temp_wallets WHERE user_id = :uid"),
            {"uid": user_id},
        )
        final_balance = bal.scalar_one()
        assert final_balance == Decimal("0.00"), f"Expected 0.00, got {final_balance}"
```

---

## 5. Database Row-Level Locking, Isolation Levels & Deadlock Handling

### 5.1 Row-Level Locking Semantics in PsychHub

PsychHub leverages PostgreSQL 18's fine-grained row-level locks within the `db_app` role:

| Lock Clause | Strength | Blocks | Use Case in PsychHub |
|:---|:---|:---|:---|
| `SELECT ... FOR UPDATE` | Highest | Concurrent `UPDATE`, `DELETE`, `SELECT FOR UPDATE`, `SELECT FOR SHARE` | Payment settlement, wallet balance deductions, payout batch assembly. |
| `SELECT ... FOR NO KEY UPDATE` | High | Concurrent `UPDATE`, `DELETE`, `SELECT FOR UPDATE` (permits `SELECT FOR KEY SHARE`) | Updating non-primary-key status flags without blocking foreign key validation queries. |
| `SELECT ... FOR SHARE` | Medium | Concurrent `UPDATE`, `DELETE`, `SELECT FOR UPDATE` | Reading exchange rates or platform commission rules that must not mutate during calculation. |
| `SELECT ... FOR UPDATE SKIP LOCKED` | Highest | None (skips locked rows) | Asynchronous queue polling (outbox event dispatcher, background job workers). |

### 5.2 Transaction Isolation Levels

1. **`READ COMMITTED` (Default)**:
   - Each statement sees rows committed before the statement began.
   - Used for 95% of standard CRUD, booking reservations, and authentication queries.
   - Highly performant, minimal serialization failures.
2. **`REPEATABLE READ`**:
   - Transaction sees rows committed before the *first query* in the transaction.
   - Prevents non-repeatable reads and phantom reads.
   - Used for **three-way financial reconciliation** and **general ledger balance audits**.
   - If a concurrent transaction mutates a row read by this transaction, PostgreSQL raises SQLSTATE `40001` (`serialization_failure`).
   - Strategy: The application decorator `@retry_on_serialization_failure(max_retries=3, backoff_base=0.05)` automatically retries the transaction.

### 5.3 Deadlock Detection, Prevention & Recovery

A database deadlock occurs when two transactions hold locks on separate resources and each attempts to acquire the lock held by the other:
- **Transaction 1**: Holds lock on `Payment A`, requests lock on `Payment B`.
- **Transaction 2**: Holds lock on `Payment B`, requests lock on `Payment A`.

#### Prevention Rules in PsychHub:
1. **Canonical Locking Order**: Whenever multiple resources of the same type must be locked, transactions MUST sort primary keys deterministically:
   ```python
   # Deterministic primary key sorting prevents cross-dependency deadlocks
   sorted_ids = sorted([payment_id_1, payment_id_2])
   for pid in sorted_ids:
       await session.execute(select(Payment).where(Payment.id == pid).with_for_update())
   ```
2. **PostgreSQL Deadlock Detector (`deadlock_timeout`)**:
   - Default configured to `1000ms` (1.0 second).
   - If deadlock cycles persist beyond 1000ms, PostgreSQL terminates one transaction with **SQLSTATE `40P01` (`deadlock_detected`)**.
3. **Application Recovery Decorator**:
   All financial settlement and batch worker methods wrap their database units of work with jittered exponential retry logic:
   ```python
   # Jittered retry formula for SQLSTATE 40P01
   delay = min(max_delay, base_delay * (2 ** attempt)) + random.uniform(0, 0.05)
   ```

---

## 6. Distributed Locks with Redis (SETNX with TTL & Redlock)

Where concurrency coordination spans distributed application instances, microservice workers, or external webhooks *before* hitting PostgreSQL, PsychHub utilizes Redis distributed locks.

### 6.1 Atomic SETNX Algorithm Specification

```
Key Pattern: lock:{resource_type}:{resource_id}
Value: Unique UUID Worker Token (e.g. "worker-node-3:7f9a8b1c")
TTL: 300 seconds (5 minutes)
Command: SET lock:callback:daraja:ws_CO_123 worker-node-3:7f9a8b1c NX EX 300
```

### 6.2 Safe Lock Release via Lua Script

A major bug in distributed locking occurs when Worker A acquires a lock with a 30s TTL, stalls for 31s, the lock expires, Worker B acquires the lock, and Worker A wakes up and executes `DEL lock:...`, inadvertently releasing Worker B's lock!

PsychHub mandates **atomic Lua-scripted release**:

```lua
-- Atomic Lock Release Script
-- KEYS[1]: lock key
-- ARGV[1]: expected worker token
if redis.call("get", KEYS[1]) == ARGV[1] then
    return redis.call("del", KEYS[1])
else
    return 0
end
```

### 6.3 Test Specifications: Distributed Locking

| Test Case ID | Test Target | Fault Condition | Expected Behavior |
|:---|:---|:---|:---|
| **TC-LOCK-01** | Mutual Exclusion | 5 workers attempt to acquire lock on the same resource ID simultaneously. | Exactly 1 worker receives `True` (lock acquired); 4 workers receive `False` / `None`. |
| **TC-LOCK-02** | TTL Expiration Safety | Worker acquires lock with 2-second TTL and crashes without releasing. | After 2.05 seconds, second worker successfully acquires the lock. No permanent deadlock. |
| **TC-LOCK-03** | Lua Token Guard | Worker A acquires lock with token `tok_A`. TTL expires. Worker B acquires with token `tok_B`. Worker A attempts to release. | Lua script evaluates `ARGV[1] == tok_A != tok_B`; returns 0; Worker B's lock remains intact. |

---

## 7. Outbox Message Publishing Races (`FOR UPDATE SKIP LOCKED`)

### 7.1 The Distributed Dual-Write Hazard

PsychHub utilizes the **Transactional Outbox Pattern** (`psychhub_db.models.audit` / `outbox_events`) to publish domain events (e.g. `payment.fulfilled`, `booking.confirmed`, `safeguarding.escalated`) to Redis and ARQ message brokers. Writing to PostgreSQL and publishing to Redis in an uncoordinated manner creates dual-write failures (e.g. database commits, but network to Redis drops; or event published, but database rolls back).

### 7.2 The `FOR UPDATE SKIP LOCKED` Polling Engine

When multiple outbox poller daemons execute concurrently across application containers, standard `SELECT ... FOR UPDATE` causes workers to wait on each other (lock contention).

PsychHub mandates **`FOR UPDATE SKIP LOCKED`**:

```sql
SELECT id, event_type, payload, routing_queue
FROM outbox_events
WHERE status = 'pending' 
  AND scheduled_for <= clock_timestamp()
ORDER BY created_at ASC
LIMIT 50
FOR UPDATE SKIP LOCKED;
```

- **Zero Lock Contention**: Worker 1 locks events 1–50. Worker 2 immediately selects events 51–100 without waiting for Worker 1 to commit.
- **Zero Duplicate Dispatches**: No two workers can ever dequeue the same outbox event.

### 7.3 Concurrency Test Specification: Concurrent Outbox Dispatchers

```python
"""Automated Pytest-Asyncio Verification: Outbox FOR UPDATE SKIP LOCKED Concurrency.

Verifies:
- 5 concurrent outbox dispatcher workers processing a backlog of 100 pending events.
- Zero events processed more than once.
- Zero worker blocking or lock wait timeouts.
- All 100 events transition to 'published'.
"""

import asyncio
import uuid
from datetime import datetime, timezone
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker


@pytest.mark.asyncio
async def test_concurrent_outbox_dispatchers_skip_locked(async_engine):
    """TC-CONC-03: Proves SKIP LOCKED guarantees disjoint event processing without duplicates."""
    session_factory = async_sessionmaker(async_engine, expire_on_commit=False)
    batch_size = 100

    # 1. Setup temporary outbox table and seed 100 pending events
    async with session_factory() as session:
        await session.execute(
            text(
                """
                CREATE TEMP TABLE temp_outbox (
                    id UUID PRIMARY KEY,
                    event_type VARCHAR(64) NOT NULL,
                    status VARCHAR(32) NOT NULL,
                    created_at TIMESTAMPTZ NOT NULL,
                    processed_by_worker INT
                ) ON COMMIT PRESERVE ROWS;
                """
            )
        )
        for i in range(batch_size):
            await session.execute(
                text(
                    """
                    INSERT INTO temp_outbox (id, event_type, status, created_at)
                    VALUES (:id, 'payment.fulfilled', 'pending', clock_timestamp())
                    """
                ),
                {"id": uuid.uuid4()},
            )
        await session.commit()

    # 2. Worker coroutine polling with SKIP LOCKED
    async def outbox_dispatcher_worker(worker_id: int):
        processed_ids = []
        async with session_factory() as session:
            # Poll 20 events using FOR UPDATE SKIP LOCKED
            res = await session.execute(
                text(
                    """
                    SELECT id FROM temp_outbox
                    WHERE status = 'pending'
                    ORDER BY created_at ASC
                    LIMIT 20
                    FOR UPDATE SKIP LOCKED;
                    """
                )
            )
            rows = res.scalars().all()
            for eid in rows:
                await session.execute(
                    text(
                        """
                        UPDATE temp_outbox
                        SET status = 'published', processed_by_worker = :wid
                        WHERE id = :id
                        """
                    ),
                    {"wid": worker_id, "id": eid},
                )
                processed_ids.append(eid)
            await session.commit()
        return {"worker": worker_id, "processed_count": len(processed_ids), "ids": processed_ids}

    # 3. Fire 5 concurrent workers (5 x 20 = 100)
    tasks = [outbox_dispatcher_worker(i) for i in range(5)]
    results = await asyncio.gather(*tasks)

    # 4. Assertions: Check disjoint sets
    all_processed_ids = []
    for r in results:
        all_processed_ids.extend(r["ids"])

    # Total processed must equal batch size
    assert len(all_processed_ids) == batch_size
    # Every ID must be strictly unique (zero duplicate dequeues)
    assert len(set(all_processed_ids)) == batch_size

    # 5. Database check: Verify all 100 rows have status 'published'
    async with session_factory() as session:
        count_res = await session.execute(
            text("SELECT COUNT(*) FROM temp_outbox WHERE status = 'published'")
        )
        assert count_res.scalar_one() == batch_size
```

---

## 8. Master Concurrency Test Inventory (15 Core Scenarios)

| ID | Test Scenario | Concurrency Mechanism Under Test | Expected Result & Tolerance | Verification Target |
|:---:|:---|:---|:---|:---|
| **CONC-01** | 10-Worker Simultaneous Slot Hold | PostgreSQL GiST Exclusion (`btree_gist`) | Exactly 1 success (201), 9 conflicts (409). 0 deadlocks. | `SlotReservation`, `23P01` |
| **CONC-02** | Simultaneous Wallet Overdraw | Atomic Conditional Mutation + Check Constraint | Exactly N debits up to balance limit. Balance never $< 0.00$. | `user_wallets`, `ck_*_balance` |
| **CONC-03** | Concurrent Outbox Dequeue | `SELECT ... FOR UPDATE SKIP LOCKED` | Disjoint partitions; zero duplicate events dispatched. | `outbox_events` |
| **CONC-04** | Adjacent Slot Reservation Race | Half-Open Temporal Intervals $[)$ | Back-to-back $[10, 11)$ and $[11, 12)$ both commit cleanly. | `SlotReservation` |
| **CONC-05** | Multi-Practitioner Identical Slot | GiST Composite Key `(profile_id WITH =, range WITH &&)` | Both bookings commit cleanly for different professionals. | `SlotReservation` |
| **CONC-06** | Expired Slot Re-reservation Race | Partial Index Predicate `WHERE status IN ('reserved', 'confirmed')` | Expired slot frees instantly; competing client claims slot. | `SlotReservation.status` |
| **CONC-07** | Concurrent Daraja STK Push Callbacks | Redis Distributed Lock (`SETNX`) + PostgreSQL Unique | One callback processed; duplicate echoes cached 200 OK. | `provider_events`, `payments` |
| **CONC-08** | Concurrent Payout Batch Assembly | Pessimistic Lock on `professional_earnings` | Earning claimed by Batch A; Batch B skips or fails on unique. | `payout_items`, `uq_*_earning` |
| **CONC-09** | Two-Phase Deadlock Recovery | Deterministic ID Sorting + Retry Decorator | `deadlock_timeout` (1000ms) detects; auto-retry succeeds. | SQLSTATE `40P01` |
| **CONC-10** | Concurrent Subscription Dunning Retry | Row Lock `SELECT ... FOR UPDATE` on `subscriptions` | Only 1 renewal STK push initiated per dunning interval. | `professional_subscriptions` |
| **CONC-11** | Repeat Course Checkout Race | Unique Constraint `uq_enrolments_user_programme` | Exactly 1 enrolment created; client balance billed 1x. | `enrolments` |
| **CONC-12** | Redis Lock TTL Expiration Recovery | Deadlock-free automatic lock release after 300s | Crashed worker's lock safely reclaimed by successor. | Redis `SETNX EX` |
| **CONC-13** | Lua Token Guarded Lock Release | Token check before `DEL` | Slow worker cannot release newly acquired successor lock. | Redis Lua script |
| **CONC-14** | Concurrent Intake Submission Review | Pessimistic Lock on `intake_submissions` | Review timestamp and reviewer user ID updated once. | `intake_submissions` |
| **CONC-15** | Connection Pool Saturation Under Race | SQLAlchemy `QueuePool` with 10 persistent, 20 overflow | Max 30 connections held; excess requests queue cleanly. | `QueuePool` timeout = 30s |

---

## 9. QA Verification Commands & Execution Instructions

All concurrency test suites must execute against a dedicated live PostgreSQL 18.x instance with the `btree_gist` extension enabled. Running these suites against SQLite is strictly prohibited and fails G-gate acceptance.

```bash
# 1. Execute Double-Booking Exclusion & 10-Worker Race Suite
pytest database/tests/concurrency/test_booking_slot_exclusion.py -v --tb=short

# 2. Execute Wallet Debit & Negative Balance Concurrency Suite
pytest database/tests/concurrency/test_wallet_concurrency.py -v --tb=short

# 3. Execute Transactional Outbox SKIP LOCKED Dispatcher Suite
pytest database/tests/concurrency/test_outbox_concurrency.py -v --tb=short

# 4. Execute Distributed Redis Lock Verification Suite
pytest database/tests/concurrency/test_redis_distributed_locks.py -v --tb=short
```
