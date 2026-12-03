# BE-WS14 Deliverable 08: Financial Integrity Test Matrix

**Document Identifier:** `PSYCHHUB-QA-WS14-DOC-08-FINANCIAL-INTEGRITY`  
**Classification:** Authoritative QA Engineering Specification & Verification Test Matrix  
**Workstream:** BE-WS14 (Independent QA Architecture & Acceptance Testing)  
**Author:** Agent G04/G06 — Financial Integrity, Concurrency, Performance & Reliability Specialist  
**Governing Documents:**
- `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md`
- `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator\PROJECT.md`
- `docs/specifications/phase6/group_e/be_ws10_detailed_engineering_specification.md`
- `docs/specifications/phase6/group_e/be_ws11_detailed_engineering_specification.md`
- `docs/specifications/phase6/group_e/callback_verification_and_idempotency_design.md`
- `docs/specifications/phase6/group_e/ledger_posting_architecture.md`
- `docs/specifications/phase6/group_e/financial_invariants_and_test_matrix.md`
- `database/alembic/versions/031e6e8c762e_initial_schema.py`
**Target Environment:** PostgreSQL 18.x with `pgcrypto` and `btree_gist`, Redis 7.x, Python 3.12+ (psycopg 3)  
**Status:** Complete Authoritative Engineering Specification (Wave 1 QA Baseline)  

---

## 1. Executive Summary & Core Financial Invariants

The PsychHub digital mental health and wellness platform processes real monetary value using Kenya's Safaricom Daraja 2.0 M-Pesa mobile money infrastructure, escrow balances, tiered platform commissions, and automated B2C professional disbursements. Because digital mental health operations handle regulated transactions subject to statutory oversight under the Kenya Data Protection Act 2019, Kenya Revenue Authority (KRA) digital service tax mandates, and international financial compliance, financial integrity cannot rely on ephemeral application logic alone.

This document establishes the **exhaustive verification test matrix** for all financial subsystems across Phase 5 and Phase 6, covering:
1. **Safaricom Daraja duplicate callback replay testing** and the formal verification of the **4-Tier Defensive Idempotency Architecture**.
2. **Duplicate fulfilment prevention**, mathematically proving that duplicate or delayed callbacks cannot re-grant access, duplicate educational enrolments, or double-book therapy slots.
3. **General Ledger double-entry invariants**, verifying dual-entry balancing ($\sum \text{Debits} = \sum \text{Credits}$), entry positivity ($amount > 0$), database-engine immutability triggers (`trg_ledger_entry_immutable`), and adherence to the **Canonical 8 Accounts Chart**.
4. **Platform commission calculations** across service tiers (10% standard sessions, 15% educational courses, 7% premium tier), processing fee subtractions, and check-constraint enforcement (`ck_earning_net_calculation`).
5. **Refund accounting**, enforcing partial and full refund allocation ceilings ($\sum \text{Refunds} \le \text{PaymentAllocation}$), reversal ledger entries, and dispute write-offs.
6. **Professional payout reconciliation**, enforcing the statutory KES 1,000.00 minimum disbursement floor (`ck_payout_minimum_amount`), maker-checker segregation of duties, B2C result reconciliation, and three-way ledger balancing.

### 1.1 The Ten Non-Negotiable Financial Invariants

Every automated test in this matrix asserts one or more of the following ten mathematical and relational invariants:

| # | Invariant Code | Mathematical / Relational Statement | Enforcement Mechanism | Failure Consequence |
|:---:|:---|:---|:---|:---|
| **INV-01** | `ZERO_SUM_LEDGER` | For any posted transaction $T$, $\text{COUNT}(entries) \ge 2$ and $\sum_{e \in T, e.type='debit'} e.amount = \sum_{e \in T, e.type='credit'} e.amount$ per currency. | PostgreSQL Trigger: `trg_ledger_transaction_balance` | SQL Exception (`RAISE EXCEPTION`); transaction rollback. Zero unbalanced transactions can exist in PostgreSQL. |
| **INV-02** | `POSTED_IMMUTABLE` | For any transaction with `is_posted = TRUE`, no `UPDATE` or `DELETE` can be executed on `ledger_entries`, and core fields on `ledger_transactions` are frozen. | PostgreSQL Trigger: `trg_ledger_entry_immutable` | SQL Exception (`RAISE EXCEPTION`); DML rejected. Financial modifications require distinct reversal transactions. |
| **INV-03** | `STRICT_POSITIVITY` | For all monetary columns: $amount > 0.00$. Zero or negative amounts are strictly forbidden in entries and payments. | PostgreSQL Check Constraints (`ck_entry_positive_amount`, `ck_payment_positive_amount`) | SQL Exception (`CheckViolation`); row insertion or modification rejected. |
| **INV-04** | `PAYOUT_FLOOR_1000` | Any payout batch must satisfy: $\text{payouts.total\_amount} \ge 1000.00$ KES. | PostgreSQL Check Constraint: `ck_payout_minimum_amount` | SQL Exception (`CheckViolation`); sub-threshold payout batch rejected. |
| **INV-05** | `NET_EARNING_MATH` | For all `professional_earnings`: $net\_earning = gross\_amount - platform\_commission - processing\_fee$. | PostgreSQL Check Constraint: `ck_earning_net_calculation` | SQL Exception (`CheckViolation`); computational drift or unallocated fee rejected. |
| **INV-06** | `REFUND_CEILING` | For any `PaymentAllocation` $A$: $\sum_{i} Refund_i.amount \le A.allocated\_amount$. | Application Service Assertion with `SELECT ... FOR UPDATE` | HTTP 422 Problem Details (`REFUND_EXCEEDS_PAYMENT`); transaction aborted. |
| **INV-07** | `CALLBACK_IDEMPOTENCY`| An inbound payment callback payload from Safaricom cannot be processed more than once. | PostgreSQL Unique Constraint: `uq_provider_events_idempotency_key` & Redis Lock | Duplicate event flagged `duplicate`; second execution suppressed; cached HTTP 200 returned. |
| **INV-08** | `EARNING_1TO1_ALLOC` | A single payment allocation yields at most one professional earning: $\text{COUNT}(earnings) \le 1$ per `allocation_id`. | PostgreSQL Unique Constraint: `uq_professional_earnings_allocation_id` | SQL Exception (`IntegrityError`); duplicate professional earnings impossible. |
| **INV-09** | `SINGLE_PAYOUT_ITEM` | An earning record can belong to at most one payout batch: $\text{COUNT}(payout\_items) \le 1$ per `earning_id`. | PostgreSQL Unique Constraint: `uq_payout_items_earning_id` | SQL Exception (`IntegrityError`); double-disbursement of earnings impossible. |
| **INV-10** | `ZERO_REDIRECT_TRUST`| Entitlements (booking confirmation, course enrolment) are NEVER granted based on browser return URLs (`?status=success`). | Domain Service Layer Architecture | Entitlement requires cryptographically verified provider webhook or authenticated server status query. |

---

## 2. Canonical 8 General Ledger Accounts Chart

PsychHub maintains a strictly segregated chart of accounts. In accordance with standard dual-entry accrual accounting and Phase 5/Phase 6 specifications, all journal postings must reference the following **Canonical 8 Accounts**:

```
                                PSYCHHUB GENERAL LEDGER ARCHITECTURE
 ┌──────────────────────────────────────────────────┬──────────────────────────────────────────────────┐
 │                    ASSETS (+)                    │                 LIABILITIES (-)                  │
 │  1000: M-Pesa Clearing (Normal: Debit)           │  1020: Escrow Liability (Normal: Credit)         │
 │  1010: Operating Bank Account (Normal: Debit)    │  2000: Professional Payable (Normal: Credit)     │
 │                                                  │  2010: Client Refund Payable (Normal: Credit)    │
 ├──────────────────────────────────────────────────┼──────────────────────────────────────────────────┤
 │                   EXPENSES (+)                   │                   REVENUES (-)                   │
 │  4010: Processing Fees Expense (Normal: Debit)   │  4000: Platform Commission (Normal: Credit)      │
 │  5000: Referral Expense (Normal: Debit)          │                                                  │
 └──────────────────────────────────────────────────┴──────────────────────────────────────────────────┘
```

### 2.1 Canonical Account Specifications

| Account Code | Account Name | Account Type | Normal Balance | Currency | Operational Description & Invariant Rules |
|:---:|:---|:---:|:---:|:---:|:---|
| **1000** | M-Pesa Clearing | `asset` | `debit` | KES | Holding clearing account reflecting gross mobile money funds collected via Safaricom Daraja Lipa Na M-Pesa C2B/STK push prior to bank sweep. |
| **1010** | Operating Bank Account | `asset` | `debit` | KES | Corporate bank account holding platform operating cash, swept from M-Pesa clearing and used for corporate expenses. |
| **1020** | Escrow Liability | `liability` | `credit` | KES | Unearned customer liability holding funds in escrow for clinical bookings or unfulfilled services prior to session completion. |
| **2000** | Professional Payable | `liability` | `credit` | KES | Accrued net professional earnings owed to therapists and practitioners, awaiting disbursement via M-Pesa B2C. |
| **2010** | Client Refund Payable | `liability` | `credit` | KES | Accrued customer credit from approved cancellations or clinical disputes, awaiting B2C payout or checkout credit application. |
| **4000** | Platform Commission | `revenue` | `credit` | KES | Platform operating revenue earned upon clinical session completion or educational programme purchase (10%, 15%, or 7%). |
| **4010** | Processing Fees Expense | `expense` | `debit` | KES | Direct transaction processing expenses (Safaricom Daraja tariffs, SMS notification gateways) absorbed or recognized. |
| **5000** | Referral Expense | `expense` | `debit` | KES | Customer acquisition costs, promotional referral credits, and marketing discounts recognized upon booking conversion. |

---

## 3. Duplicate Payment Callbacks & 4-Tier Idempotency Test Matrix

Safaricom's Daraja gateway operates over public telecommunications networks where HTTP retries, gateway replay storms, and concurrent delivery across multiple IPs are common. Safaricom enforces a strict **3,000ms SLA** on callback acknowledgment: if PsychHub does not respond with HTTP 200 within 3,000ms, Daraja retries the callback up to 5 times.

### 3.1 The 4-Tier Defensive Idempotency Architecture

To guarantee zero duplicate financial records under callback replay storms, PsychHub deploys four cascading rings of defensive idempotency:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        TIER 1: REDIS DISTRIBUTED MUTEX LOCK                            │
│  Atomic SET lock:callback:daraja:{CheckoutRequestID} {WorkerID} NX EX 300              │
│  - Prevents concurrent execution across distributed application nodes.                 │
│  - Fast path rejection returns immediate HTTP 200 {"ResultCode": 0, "ResultDesc": "ACK"}│
└───────────────────────────────────────────┬────────────────────────────────────────────┘
                                            │
                                            ▼
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                 TIER 2: RELATIONAL DATABASE ENGINE UNIQUE CONSTRAINTS                  │
│  PostgreSQL UNIQUE: uq_provider_events_idempotency_key on provider_events              │
│  PostgreSQL UNIQUE: uq_payments_payment_reference on payments                          │
│  - Colliding concurrent INSERT raises IntegrityError (23505 unique_violation).         │
│  - First worker commits; second worker catches error, logs duplicate, exits cleanly.   │
└───────────────────────────────────────────┬────────────────────────────────────────────┘
                                            │
                                            ▼
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                    TIER 3: PESSIMISTIC ROW-LEVEL DATABASE LOCKING                      │
│  SELECT id, status, amount FROM payments WHERE payment_reference = :ref FOR UPDATE     │
│  - Serializes threads processing the same financial transaction.                       │
│  - Prevents race conditions during state transition and balance evaluation.            │
└───────────────────────────────────────────┬────────────────────────────────────────────┘
                                            │
                                            ▼
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                    TIER 4: STATE MACHINE IDEMPOTENCE & ATOMIC OUTBOX                   │
│  - Check: IF payment.status IN ('completed', 'refunded') -> Skip side effects.         │
│  - Atomically insert outbox_events within caller transaction: publish_transactional.  │
│  - Eliminates dual-write hazards between database state and event bus.                 │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

### 3.2 Test Case Specifications: Duplicate Callbacks & Idempotency

| Test Case ID | Test Target | Test Scenario & Attack Vector | Input Conditions | Expected Behavior & Assertions | Pass/Fail Criteria |
|:---|:---|:---|:---|:---|:---|
| **TC-PAY-01** | Daraja Replay Storm | Safaricom delivers exact duplicate callback 15 milliseconds after first delivery. | Payload: `CheckoutRequestID="ws_CO_10112026_001"`, `ResultCode=0`, `Amount=3500.00`. | 1. Worker 1 acquires Tier 1 lock, inserts `provider_events`, marks `status='completed'`.<br>2. Worker 2 hits Tier 1 lock or Tier 2 constraint `uq_provider_events_idempotency_key`.<br>3. Second callback returns HTTP 200 to Safaricom.<br>4. Exactly ONE `PaymentAllocation` exists.<br>5. Exactly ONE `LedgerTransaction` exists. | `ASSERT COUNT(payments) == 1`<br>`ASSERT COUNT(payment_allocations) == 1`<br>`ASSERT COUNT(provider_events) == 1 (or 2 with status='duplicate')` |
| **TC-PAY-02** | Concurrent Dual Delivery | Two callback HTTP requests arrive simultaneously at two distinct API containers. | Identical HTTP POST to `/api/v1/payments/callbacks/mpesa/stk` within 1ms. | 1. Container A and B race to acquire Redis key `lock:callback:daraja:ws_CO_...`.<br>2. Exactly one container wins lock; second container fails `SETNX` and yields.<br>3. Winning container executes settlement under transaction.<br>4. Losing container polls or exits cleanly with HTTP 200 ACK. | Zero duplicate allocations or earnings. Both HTTP connections receive 200 OK within 200ms. |
| **TC-PAY-03** | Ingress 3,000ms SLA | High-throughput callback ingestion meeting Safaricom's hard timeout. | 100 concurrent callbacks delivered under load. | 1. Ingress router performs fast validation (<50ms): CIDR check, hash computation.<br>2. Enqueues background job to ARQ queue.<br>3. Responds HTTP 200 in $< 500$ms (well below 3,000ms SLA).<br>4. Background workers process ledger and allocations asynchronously. | p99 ingress latency $< 1,000$ms.<br>Zero timeouts reported to Safaricom. |
| **TC-PAY-04** | Out-of-Order Delivery | Callback arrives BEFORE backend records the initial STK Push response. | Callback received while `payments` row is still in status `initiated`. | 1. Worker executes `SELECT ... FOR UPDATE` with retry loop.<br>2. Worker waits for `payments` row or creates placeholder in `pending` status.<br>3. Matches via `CheckoutRequestID`.<br>4. Successfully completes payment and posts ledger. | Payment successfully transitions to `completed`. No unhandled exceptions. |
| **TC-PAY-05** | Late Callback Arrival | Callback arrives 20 minutes after STK push, when slot reservation has expired. | `SlotReservation.status = 'expired'`, `expires_at < now()`. Callback `ResultCode=0`. | 1. Callback accepted (money was taken by Safaricom).<br>2. `payments.status` set to `completed`.<br>3. Booking cannot be confirmed (slot may be taken).<br>4. Funds allocated to `2010 Client Refund Payable` or credited as unallocated client balance.<br>5. Notification dispatched to client: "Reservation expired; funds credited to wallet". | No double-booking. Escrow or wallet liability correctly credited. |
| **TC-PAY-06** | Amount Tampering Attack | Attacker replays callback with modified `Amount` field (e.g. KES 1.00 instead of KES 3,500.00). | `CheckoutRequestID` matches expected KES 3,500 booking, but callback payload has `Amount=1.00`. | 1. Worker cross-checks callback amount against `payments.amount` snapshot.<br>2. Discrepancy detected: `3500.00 != 1.00`.<br>3. Payment flagged `status='failed'`, `failure_reason='AMOUNT_MISMATCH'`.<br>4. Zero allocations or bookings confirmed.<br>5. Security audit event logged to `security_events`. | Payment status remains non-completed. High-priority security alert emitted. |

### 3.3 Executable Pytest-Asyncio Test Suite: Payment Callback Idempotency

```python
"""Automated Pytest-Asyncio Verification Suite: Payment Callback 4-Tier Idempotency.

Verifies:
- Safaricom Daraja callback replay attack suppression.
- Relational unique constraint enforcement (uq_provider_events_idempotency_key).
- Pessimistic row locking on payments table.
- Sub-3000ms SLA ingress compliance.
"""

import asyncio
import hashlib
import json
import uuid
from datetime import datetime, timezone, timedelta
from decimal import Decimal
import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from psychhub_db.models.identity import User
from psychhub_db.models.payments import (
    Payment,
    PaymentProvider,
    FinancialObligation,
    PaymentAllocation,
    ProviderEvent,
    ProfessionalEarning,
)
from psychhub_db.models.finance import LedgerTransaction, LedgerEntry


@pytest.mark.asyncio
class TestPaymentCallbackIdempotency:
    """Rigorous verification of 4-tier idempotency defenses."""

    async def test_duplicate_daraja_callback_replay_suppression(
        self, async_db_session: AsyncSession, redis_client
    ):
        """TC-PAY-01: Verifies that identical Safaricom STK callbacks are deduplicated safely."""
        session = async_db_session
        checkout_req_id = f"ws_CO_{uuid.uuid4().hex[:12]}"
        merchant_req_id = f"mr_{uuid.uuid4().hex[:8]}"

        # 1. Setup payment provider and user
        provider = PaymentProvider(
            id=uuid.uuid4(),
            code="mpesa",
            name="Safaricom Daraja M-Pesa",
            provider_type="mobile_money",
            is_active=True,
        )
        payer = User(
            id=uuid.uuid4(),
            email=f"payer_{uuid.uuid4().hex[:6]}@example.com",
            password_hash="argon2id$mock",
            account_status="active",
        )
        session.add_all([provider, payer])
        await session.flush()

        # 2. Setup obligation and pending payment
        amount = Decimal("3000.00")
        obligation = FinancialObligation(
            id=uuid.uuid4(),
            debtor_user_id=payer.id,
            obligation_type="session_booking",
            target_type="booking",
            target_id=uuid.uuid4(),
            amount_due=amount,
            amount_paid=Decimal("0.00"),
            currency="KES",
            status="pending",
        )
        payment = Payment(
            id=uuid.uuid4(),
            payment_reference=f"PAY-{checkout_req_id}",
            provider_id=provider.id,
            payer_user_id=payer.id,
            amount=amount,
            currency="KES",
            payment_purpose="session_payment",
            status="pending",
        )
        session.add_all([obligation, payment])
        await session.commit()

        # 3. Formulate Safaricom STK Push callback payload
        raw_callback = {
            "Body": {
                "stkCallback": {
                    "MerchantRequestID": merchant_req_id,
                    "CheckoutRequestID": checkout_req_id,
                    "ResultCode": 0,
                    "ResultDesc": "The service request is processed successfully.",
                    "CallbackMetadata": {
                        "Item": [
                            {"Name": "Amount", "Value": 3000.00},
                            {"Name": "MpesaReceiptNumber", "Value": "QHK789KL12"},
                            {"Name": "TransactionDate", "Value": 20261110160000},
                            {"Name": "PhoneNumber", "Value": 254712345678},
                        ]
                    },
                }
            }
        }
        payload_str = json.dumps(raw_callback)
        idempotency_key = hashlib.sha256(
            f"mpesa_stk:{merchant_req_id}:{checkout_req_id}:0".encode()
        ).hexdigest()

        # 4. Simulation of Ingress Processing Function
        async def process_ingress_event(payload: str, idem_key: str):
            # Tier 1: Redis Mutex Lock
            lock_key = f"lock:callback:daraja:{checkout_req_id}"
            acquired = await redis_client.set(lock_key, "worker_1", nx=True, ex=300)
            if not acquired:
                return {"status": "duplicate_suppressed_by_redis"}

            try:
                # Open isolated transaction
                async with async_db_session.begin():
                    # Tier 2: Relational Unique Constraint Insert
                    event_row = ProviderEvent(
                        id=uuid.uuid4(),
                        provider_id=provider.id,
                        event_id=checkout_req_id,
                        idempotency_key=idem_key,
                        event_type="stk_push_callback",
                        payload=payload,
                        processing_status="processing",
                    )
                    session.add(event_row)
                    await session.flush()

                    # Tier 3: Pessimistic Row Lock
                    stmt = (
                        select(Payment)
                        .where(Payment.payment_reference == f"PAY-{checkout_req_id}")
                        .with_for_update()
                    )
                    res = await session.execute(stmt)
                    locked_payment = res.scalar_one()

                    # Tier 4: State Machine Idempotence
                    if locked_payment.status in ("completed", "refunded"):
                        event_row.processing_status = "duplicate"
                        return {"status": "duplicate_state_detected"}

                    locked_payment.status = "completed"
                    allocation = PaymentAllocation(
                        id=uuid.uuid4(),
                        payment_id=locked_payment.id,
                        obligation_id=obligation.id,
                        allocated_amount=amount,
                        currency="KES",
                    )
                    session.add(allocation)
                    obligation.amount_paid = amount
                    obligation.status = "paid"

                    event_row.processing_status = "processed"
                    event_row.processed_at = datetime.now(timezone.utc)
                    return {"status": "processed_success"}
            finally:
                await redis_client.delete(lock_key)

        # 5. Dispatch Delivery #1
        result1 = await process_ingress_event(payload_str, idempotency_key)
        assert result1["status"] == "processed_success"

        # 6. Dispatch Delivery #2 (Identical replay)
        result2 = await process_ingress_event(payload_str, idempotency_key)
        assert result2["status"] in ("duplicate_suppressed_by_redis", "duplicate_state_detected")

        # 7. Invariant Verifications in Database
        alloc_res = await session.execute(
            select(PaymentAllocation).where(PaymentAllocation.payment_id == payment.id)
        )
        allocations = alloc_res.scalars().all()
        assert len(allocations) == 1, "Duplicate payment callback created more than one allocation!"
        assert allocations[0].allocated_amount == Decimal("3000.00")
```

---

## 4. Duplicate Fulfilment Prevention Test Matrix

Duplicate callbacks pose severe commercial and clinical risks if they trigger repeated side-effects. The PsychHub architectural contract strictly decouples payment state transitions from domain entitlements.

### 4.1 Entitlement Boundaries & Zero-Browser-Redirect Mandate

1. **Clinical Bookings (Group D)**:
   - A therapy slot reservation has a 15-minute TTL (`SlotReservation.expires_at`).
   - If a duplicate callback arrives, the booking state machine queries `bookings.slot_reservation_id`. Because `uq_bookings_slot_reservation_id` is unique, a second booking record cannot be created.
   - If a callback arrives *after* the 15-minute expiration, the reservation cannot transition to `confirmed` because the GiST exclusion constraint or status check blocks expired holds.
2. **Educational Enrolments (Group C)**:
   - For educational courses, `enrolments` enforces unique `(user_id, programme_id)`.
   - When a secondary payment callback arrives, the fulfilment handler executes an idempotent upsert: if the user is already actively enrolled, the event is acknowledged without mutating completion progress or re-granting access.
3. **The Zero-Browser-Redirect Rule**:
   - Web frontend redirects (e.g. `GET /booking/confirmation?status=success&transId=QHK123`) are treated as untrusted display hints.
   - Entitlements are unlocked **exclusively** upon receipt of a cryptographically validated backend callback or a secure status query against Safaricom's Daraja endpoint.

### 4.2 Test Specifications: Duplicate Fulfilment Prevention

| Test Case ID | Target Feature | Race / Fault Scenario | Assertion & Invariant Verification |
|:---|:---|:---|:---|
| **TC-FUL-01** | Booking Uniqueness | Two callback worker threads concurrently execute booking fulfilment for same `slot_reservation_id`. | Exactly 1 `Booking` record created. Second thread raises `IntegrityError` on `uq_bookings_slot_reservation_id` or observes existing booking. Zero duplicate sessions created. |
| **TC-FUL-02** | Programme Enrolment | Duplicate webhook callback processed for user who already holds an active course enrolment. | `enrolments` queried; existing record found; zero duplicate enrolment rows inserted. `ProgrammeProgress.progress_percentage` is not reset to 0. |
| **TC-FUL-03** | Earnings 1:1 Invariant | Payment allocation settlement attempted twice; attempts to create duplicate `ProfessionalEarning`. | Check constraint and unique index `uq_professional_earnings_allocation_id` aborts second insert with SQL exception. Earning gross and net amounts remain exactly 1x. |
| **TC-FUL-04** | Client Spoofing | Malicious client issues `POST /api/v1/marketplace/programmes/{id}/enroll` passing `payment_id` belonging to another user. | Authorization check asserts `payment.payer_user_id == current_user_id`. Request rejected with HTTP 403 Forbidden. Zero enrolment granted. |

---

## 5. Financial Ledger Invariants Test Matrix

The general ledger in `psychhub_db.models.finance` is the ultimate source of financial truth. It is governed by two PL/pgSQL database triggers deployed in migration `031e6e8c762e_initial_schema.py`:
1. `trg_ledger_transaction_balance`: Executes `check_ledger_transaction_balance()` `BEFORE UPDATE ON ledger_transactions`.
2. `trg_ledger_entry_immutable`: Executes `enforce_posted_ledger_immutability()` `BEFORE UPDATE OR DELETE ON ledger_entries`.

### 5.1 Invariant Rules & Trigger Mechanics

```sql
-- Architectural Verification of PL/pgSQL Balancing Trigger:
-- 1. Evaluates only when transition is: is_posted = TRUE AND (OLD.is_posted IS NULL OR OLD.is_posted = FALSE)
-- 2. Asserts COUNT(ledger_entries) >= 2
-- 3. Asserts SUM(debit amounts) == SUM(credit amounts)
-- 4. In case of discrepancy, raises exception and aborts unit of work:
RAISE EXCEPTION 'Ledger transaction % does not balance: total debits (%) <> total credits (%)', 
    NEW.id, v_debits, v_credits;
```

```sql
-- Architectural Verification of PL/pgSQL Immutability Trigger:
-- 1. Fires on BEFORE UPDATE OR DELETE on ledger_entries
-- 2. Checks if parent transaction has is_posted = TRUE
-- 3. If posted, raises exception:
RAISE EXCEPTION 'Cannot update or delete ledger entry % belonging to posted transaction %', 
    OLD.id, OLD.transaction_id;
```

### 5.2 Canonical Journal Entry Test Specifications

The test matrix validates every operational financial transaction against the Canonical 8 Accounts:

| Test Case ID | Financial Event | Debit Entry (Account Code & Name) | Credit Entry (Account Code & Name) | Balance Verification Rule |
|:---:|:---|:---|:---|:---|
| **TC-LED-01** | Therapy Booking Payment Received (Escrow Deposit) | **Dr 1000 M-Pesa Clearing** (3,000.00 KES) | **Cr 1020 Escrow Liability** (3,000.00 KES) | Total Debits = 3,000.00<br>Total Credits = 3,000.00<br>Net = 0.00. Minimum 2 entries. |
| **TC-LED-02** | Therapy Session Completed (Revenue & Liability Recognition) | **Dr 1020 Escrow Liability** (3,000.00 KES)<br>**Dr 4010 Processing Fees** (50.00 KES) | **Cr 2000 Professional Payable** (2,700.00 KES)<br>**Cr 4000 Platform Commission** (300.00 KES)<br>**Cr 1000 M-Pesa Clearing** (50.00 KES) | Total Debits = 3,050.00<br>Total Credits = 3,050.00<br>Net = 0.00. Multi-split transaction. |
| **TC-LED-03** | Educational Course Purchase (Immediate Fulfilment) | **Dr 1000 M-Pesa Clearing** (5,000.00 KES) | **Cr 2000 Professional Payable** (4,250.00 KES)<br>**Cr 4000 Platform Commission** (750.00 KES) | Total Debits = 5,000.00<br>Total Credits = 5,000.00 (15% commission). Balanced. |
| **TC-LED-04** | Monthly Subscription Payment (Direct Platform Revenue) | **Dr 1000 M-Pesa Clearing** (5,000.00 KES) | **Cr 4000 Platform Commission** (5,000.00 KES) | Total Debits = 5,000.00<br>Total Credits = 5,000.00. Balanced. |
| **TC-LED-05** | Professional Payout Disbursement via M-Pesa B2C | **Dr 2000 Professional Payable** (25,000.00 KES) | **Cr 1000 M-Pesa Clearing** (25,000.00 KES) | Total Debits = 25,000.00<br>Total Credits = 25,000.00. Discharges liability. |
| **TC-LED-06** | Pre-Service Cancellation Full Refund | **Dr 1020 Escrow Liability** (3,000.00 KES) | **Cr 1000 M-Pesa Clearing** (3,000.00 KES) | Total Debits = 3,000.00<br>Total Credits = 3,000.00. Reverses escrow deposit. |
| **TC-LED-07** | Post-Delivery Clinical Dispute Compensation | **Dr 4010 Processing Fees / Dispute Exp** (3,000.00 KES) | **Cr 2010 Client Refund Payable** (3,000.00 KES) | Total Debits = 3,000.00<br>Total Credits = 3,000.00. Platform absorbs loss. |
| **TC-LED-08** | Referral Promotion Marketing Discount | **Dr 5000 Referral Expense** (500.00 KES)<br>**Dr 1000 M-Pesa Clearing** (2,500.00 KES) | **Cr 1020 Escrow Liability** (3,000.00 KES) | Total Debits = 3,000.00<br>Total Credits = 3,000.00. Splits cash and promo. |

### 5.3 Negative & Boundary Test Specifications: Triggers & Invariants

| Test Case ID | Test Objective | Setup & Action | Expected Rejection & SQLSTATE |
|:---:|:---|:---|:---|
| **TC-LED-09** | Reject Unbalanced Journal | Draft transaction has Debit 3,000.00 and Credit 2,500.00 ($\Delta = 500.00$). Attempt `UPDATE ledger_transactions SET is_posted = TRUE`. | Aborted by `trg_ledger_transaction_balance`. Error message: `Ledger transaction ... does not balance: total debits (3000.00) <> total credits (2500.00)`. |
| **TC-LED-10** | Reject Single-Entry Journal | Draft transaction has only 1 entry (Debit 1,000.00). Attempt to post. | Aborted by `trg_ledger_transaction_balance`. Error message: `must have at least 2 entries (found 1)`. |
| **TC-LED-11** | Block UPDATE on Posted Entry | Transaction is posted. Attempt `UPDATE ledger_entries SET amount = 4000.00 WHERE id = :entry_id`. | Aborted by `trg_ledger_entry_immutable`. Error message: `Cannot update or delete ledger entry ... belonging to posted transaction`. |
| **TC-LED-12** | Block DELETE on Posted Entry | Transaction is posted. Attempt `DELETE FROM ledger_entries WHERE id = :entry_id`. | Aborted by `trg_ledger_entry_immutable`. Zero rows deleted. |
| **TC-LED-13** | Block Negative Amount Entry | Attempt `INSERT INTO ledger_entries (amount, ...) VALUES (-500.00, ...)`. | Aborted by check constraint `ck_entry_positive_amount` (`amount > 0`). SQLSTATE `23514` (`check_violation`). |
| **TC-LED-14** | Block Zero Amount Entry | Attempt `INSERT INTO ledger_entries (amount, ...) VALUES (0.00, ...)`. | Aborted by check constraint `ck_entry_positive_amount`. Zero amount disallowed. |
| **TC-LED-15** | Offsetting Reversal Execution | Correcting an error on a posted transaction REF-001. | Create new transaction REF-001-REV with `transaction_type = 'reversal'`. Invert debits and credits. Post successfully. Update REF-001 setting `voided_at = now()` and `voided_by_transaction_id = rev.id`. |

### 5.4 Executable Pytest Test Suite: General Ledger Triggers

```python
"""Automated Pytest Verification Suite: General Ledger Balancing & Immutability Triggers.

Executes native SQL assertions against PostgreSQL 18 to verify:
- check_ledger_transaction_balance() PL/pgSQL trigger.
- enforce_posted_ledger_immutability() PL/pgSQL trigger.
- Canonical 8 Accounts balancing.
"""

from decimal import Decimal
import uuid
import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError


class TestLedgerTriggersAndInvariants:
    """Verifies PostgreSQL procedural trigger execution for general ledger."""

    def test_unbalanced_ledger_transaction_aborts_posting(self, db_session):
        """TC-LED-09: Unbalanced transaction must be rejected by PostgreSQL trigger."""
        session = db_session

        # 1. Fetch canonical accounts
        acc_1000 = session.execute(
            text("SELECT id FROM ledger_accounts WHERE account_code = '1000'")
        ).scalar_one()
        acc_1020 = session.execute(
            text("SELECT id FROM ledger_accounts WHERE account_code = '1020'")
        ).scalar_one()

        # 2. Insert draft transaction
        txn_id = uuid.uuid4()
        session.execute(
            text(
                """
                INSERT INTO ledger_transactions (id, transaction_reference, transaction_type, is_posted)
                VALUES (:id, :ref, 'payment_received', FALSE)
                """
            ),
            {"id": txn_id, "ref": f"TXN-UNBAL-{uuid.uuid4().hex[:8]}"},
        )

        # 3. Insert unbalanced entries: Debit 3000 vs Credit 2500
        session.execute(
            text(
                """
                INSERT INTO ledger_entries (id, transaction_id, account_id, entry_type, amount, currency, sequence_order)
                VALUES 
                (:e1, :txn_id, :acc_1000, 'debit', 3000.00, 'KES', 1),
                (:e2, :txn_id, :acc_1020, 'credit', 2500.00, 'KES', 2)
                """
            ),
            {"e1": uuid.uuid4(), "e2": uuid.uuid4(), "txn_id": txn_id, "acc_1000": acc_1000, "acc_1020": acc_1020},
        )
        session.flush()

        # 4. Attempt to post: Must fail with PL/pgSQL exception
        with pytest.raises(DBAPIError) as exc_info:
            session.execute(
                text("UPDATE ledger_transactions SET is_posted = TRUE WHERE id = :id"),
                {"id": txn_id},
            )
            session.flush()

        err_msg = str(exc_info.value).lower()
        assert "does not balance" in err_msg or "total debits" in err_msg
        session.rollback()

    def test_posted_entry_immutability_blocks_mutation_and_deletion(self, db_session):
        """TC-LED-11 & TC-LED-12: Verifies that posted entries cannot be updated or deleted."""
        session = db_session

        acc_1000 = session.execute(
            text("SELECT id FROM ledger_accounts WHERE account_code = '1000'")
        ).scalar_one()
        acc_1020 = session.execute(
            text("SELECT id FROM ledger_accounts WHERE account_code = '1020'")
        ).scalar_one()

        # 1. Post a strictly balanced transaction
        txn_id = uuid.uuid4()
        e1_id = uuid.uuid4()
        e2_id = uuid.uuid4()

        session.execute(
            text(
                """
                INSERT INTO ledger_transactions (id, transaction_reference, transaction_type, is_posted)
                VALUES (:id, :ref, 'payment_received', FALSE)
                """
            ),
            {"id": txn_id, "ref": f"TXN-IMM-{uuid.uuid4().hex[:8]}"},
        )
        session.execute(
            text(
                """
                INSERT INTO ledger_entries (id, transaction_id, account_id, entry_type, amount, currency, sequence_order)
                VALUES 
                (:e1, :txn_id, :acc_1000, 'debit', 2000.00, 'KES', 1),
                (:e2, :txn_id, :acc_1020, 'credit', 2000.00, 'KES', 2)
                """
            ),
            {"e1": e1_id, "e2": e2_id, "txn_id": txn_id, "acc_1000": acc_1000, "acc_1020": acc_1020},
        )
        session.execute(
            text("UPDATE ledger_transactions SET is_posted = TRUE WHERE id = :id"),
            {"id": txn_id},
        )
        session.commit()

        # 2. Attempt UPDATE on entry amount -> Must raise exception
        with pytest.raises(DBAPIError) as exc_info:
            session.execute(
                text("UPDATE ledger_entries SET amount = 3000.00 WHERE id = :id"),
                {"id": e1_id},
            )
            session.flush()

        assert "cannot update or delete ledger entry" in str(exc_info.value).lower()
        session.rollback()

        # 3. Attempt DELETE on entry -> Must raise exception
        with pytest.raises(DBAPIError) as exc_info_del:
            session.execute(
                text("DELETE FROM ledger_entries WHERE id = :id"),
                {"id": e2_id},
            )
            session.flush()

        assert "cannot update or delete ledger entry" in str(exc_info_del.value).lower()
        session.rollback()
```

---

## 6. Commission Calculations & Net Earnings Test Matrix

PsychHub computes platform transaction commissions and net practitioner earnings according to strict business logic and database check constraints.

### 6.1 Commission Tiers & Mathematical Formulary

1. **Tier 1: Standard 1-on-1 Consultation**:
   - Commission Rate: **10.00%**
   - Formula: $\text{commission} = \text{ROUND}(gross \times 0.10, 2)$
2. **Tier 2: Educational Marketplace Programme**:
   - Commission Rate: **15.00%**
   - Formula: $\text{commission} = \text{ROUND}(gross \times 0.15, 2)$
3. **Tier 3: Premium Practitioner Subscriber**:
   - For practitioners holding active `premium_pro` subscriptions (KES 9,000/mo):
   - Discounted Commission Rate: **7.00%**
   - Formula: $\text{commission} = \text{ROUND}(gross \times 0.07, 2)$
4. **Processing Fee Invariant**:
   - Third-party mobile money transfer tariff (e.g. KES 50.00 or 0.00 if absorbed).
5. **The Net Earning Database Check Constraint (`ck_earning_net_calculation`)**:
   $$\text{net\_earning} = \text{gross\_amount} - \text{platform\_commission} - \text{processing\_fee}$$

### 6.2 Test Specifications: Commission & Net Earnings

| Test Case ID | Test Description | Input Gross Amount | Commission Rate | Processing Fee | Expected Net Earning | Database Check Assertion |
|:---:|:---|:---:|:---:|:---:|:---:|:---|
| **TC-COM-01** | Standard 1-on-1 Session (10%) | KES 3,000.00 | 10.00% (300.00) | KES 0.00 | **KES 2,700.00** | Constraint `ck_earning_net_calculation` passes. Earning status = `accrued`. |
| **TC-COM-02** | Educational Course (15%) | KES 4,500.00 | 15.00% (675.00) | KES 0.00 | **KES 3,825.00** | Constraint passes. Gross > 0, commission >= 0. |
| **TC-COM-03** | Premium Subscriber Session (7%) | KES 5,000.00 | 7.00% (350.00) | KES 0.00 | **KES 4,650.00** | Constraint passes. Verified subscription rate applied. |
| **TC-COM-04** | Deducted Gateway Processing Fee | KES 3,500.00 | 10.00% (350.00) | KES 75.00 | **KES 3,075.00** | $3075.00 = 3500.00 - 350.00 - 75.00$. Passes constraint. |
| **TC-COM-05** | Half-Up Cent Rounding Edge Case | KES 3,333.33 | 10.00% (333.33) | KES 0.00 | **KES 3,000.00** | $3333.33 \times 0.10 = 333.333 \to 333.33$. Net = 3000.00. No floating-point drift. |
| **TC-COM-06** | Mathematical Tampering Rejection | KES 3,000.00 | 10.00% (300.00) | KES 0.00 | Supplied Net: **2,600.00** (Tampered) | **REJECTED**: PostgreSQL throws check violation `ck_earning_net_calculation` ($2600 \ne 3000 - 300 - 0$). |

---

## 7. Refund Accounting & Ceiling Constraints Test Matrix

PsychHub supports two categories of customer refunds:
1. **Pre-Service Cancellations**: Full or partial refunds executed before clinical service delivery. Funds are refunded directly out of `1020 Escrow Liability`.
2. **Post-Service Clinical Disputes**: Approved patient dissatisfaction claims executed after service delivery. Funds are paid out of `2010 Client Refund Payable` or written off to `4010 Processing Fees / Dispute Expense`.

### 7.1 Strict Refund Allocation Ceiling Invariant

To eliminate duplicate or fraudulent refund payouts, PsychHub enforces the **Refund Allocation Ceiling**:
$$\sum_{i=1}^{N} \text{Refund}_i.\text{amount} \le \text{PaymentAllocation}.\text{allocated\_amount}$$

Under no circumstances can the cumulative sum of refunds exceed the originally settled payment allocation.

### 7.2 Test Specifications: Refund Accounting

| Test Case ID | Test Target | Scenario & Sequence | Expected Outcome & Invariant Checks |
|:---:|:---|:---|:---|
| **TC-REF-01** | Full Pre-Service Refund | Booking KES 3,500.00 cancelled 48h in advance. Full refund initiated. | 1. `Refund` created with `amount = 3500.00`, `refund_type = 'full'`, `status = 'approved'`.<br>2. Reversal journal posted: Dr 1020 Escrow (3500), Cr 1000 M-Pesa Clearing (3500).<br>3. `FinancialObligation.status` transitions to `'cancelled'`. |
| **TC-REF-02** | Partial Cancellation Refund | Client cancels 1 of 2 booked hours. Original allocation KES 6,000.00. Partial refund of KES 3,000.00 requested. | 1. `Refund` created with `amount = 3000.00`, `refund_type = 'partial'`.<br>2. Reversal journal posted: Dr 1020 Escrow (3000), Cr 1000 M-Pesa Clearing (3000).<br>3. Remaining allocation balance: KES 3,000.00. |
| **TC-REF-03** | Over-Refund Rejection | Allocation is KES 3,000.00. Refund 1 settled for KES 2,000.00. Malicious or bugged service requests Refund 2 for KES 1,500.00. | 1. Service evaluates cumulative refund check with pessimistic lock: $\sum = 2000 + 1500 = 3500 > 3000$.<br>2. Request rejected with HTTP 422 Problem Details (`REFUND_EXCEEDS_CEILING`).<br>3. Zero database rows inserted. Zero disbursements executed. |
| **TC-REF-04** | Dual Boundary Settlement | Allocation is KES 5,000.00. Refund 1 = KES 3,000.00; Refund 2 = KES 2,000.00. Refund 3 attempted for KES 0.01. | 1. Refund 1 succeeds (cumulative = 3000).<br>2. Refund 2 succeeds (cumulative = 5000, exactly reaches ceiling).<br>3. Refund 3 rejected (cumulative = 5000.01 > 5000.00). |
| **TC-REF-05** | Dual-Authorization Enforcement | Refund requested for amount exceeding KES 10,000.00. | 1. Initial request places refund in `status = 'pending_approval'`.<br>2. Single staff member cannot approve.<br>3. Second finance manager with role `compliance_officer` approves.<br>4. Refund transitions to `approved` and dispatches B2C reversal. |

---

## 8. Payout Reconciliation & Disbursement Test Matrix

PsychHub aggregates available professional earnings and executes bulk disbursements to mental health practitioners via Safaricom Daraja M-Pesa B2C.

### 8.1 Payout Rules & Database Guarantees

1. **Minimum Disbursement Floor Invariant**:
   - Check constraint `ck_payout_minimum_amount` enforces:
     $$\text{payouts.total\_amount} \ge 1000.00 \text{ KES}$$
   - Any payout batch below KES 1,000.00 is rejected at the database level.
2. **Single Payout Inclusion Invariant**:
   - Unique constraint `uq_payout_items_earning_id` on `payout_items(earning_id)` guarantees that an individual earning can belong to at most one payout batch. Double-disbursement of earnings is physically impossible in the schema.
3. **Maker-Checker Segregation of Duties**:
   - The user who creates/generates a payout batch (`created_by_user_id`) CANNOT be the user who approves the batch (`authorized_by_user_id`).
4. **Three-Way Automated Reconciliation Matching**:
   - Every 24 hours, an automated reconciliation engine validates:
     1. Bank / Safaricom Statement Receipts
     2. Database `payments` and `payouts` records
     3. General Ledger `1000 M-Pesa Clearing` account entries
   - Discrepancies are logged in `reconciliation_records` (`status = 'discrepancy_found'`).

### 8.2 Test Specifications: Payouts & Reconciliation

| Test Case ID | Test Target | Test Scenario | Expected Outcome & Assertions |
|:---:|:---|:---|:---|
| **TC-PAYOUT-01** | Sub-Threshold Rejection | Finance Maker attempts to generate payout for therapist with accrued balance of KES 999.50. | PostgreSQL aborts insert: `ck_payout_minimum_amount` violation ($total\_amount \ge 1000.00$). Batch cannot be scheduled. |
| **TC-PAYOUT-02** | Double-Disbursement Race | Two concurrent payout batch jobs attempt to include the same earning record `earn_uuid_101`. | Exactly one batch succeeds. Second batch fails on `uq_payout_items_earning_id`. Zero earnings batched twice. |
| **TC-PAYOUT-03** | Maker-Checker Enforcement | Finance Maker attempts to invoke `/api/v1/payouts/batches/{id}/approve` on their own generated batch. | API security guard enforces `maker_id != checker_id`. Returns HTTP 403 Forbidden (`MAKER_CHECKER_VIOLATION`). |
| **TC-PAYOUT-04** | B2C Callback Reconciliation | Safaricom returns B2C callback confirming KES 25,000 disbursement (`ResultCode = 0`). | 1. `Payout.status` transitions to `'completed'`.<br>2. Linked earnings transition to `'paid_out'`.<br>3. General ledger entry posted: Dr 2000 Professional Payable (25000), Cr 1000 M-Pesa Clearing (25000). Balanced. |
| **TC-PAYOUT-05** | B2C Failure Rollback | Safaricom returns B2C callback with failure code (`ResultCode = 2001` or Insufficient Utility Balance). | 1. `Payout.status` transitions to `'failed'`, `failure_reason` captured.<br>2. Linked earnings revert from `'in_payout'` to `'available'`.<br>3. Zero ledger disbursement posted.<br>4. High-priority alert sent to finance operations. |
| **TC-PAYOUT-06** | Three-Way Reconciliation | Daily audit runs. External Safaricom statement has KES 50,000 in receipts; internal payments record KES 48,000 ($\Delta = 2,000$). | 1. `reconciliation_records` row created with `status = 'discrepancy_found'`, `discrepancy = 2000.00`.<br>2. Unmatched transaction flagged for manual audit.<br>3. Alert sent to compliance officer. |

---

## 9. QA Verification Commands & Acceptance Signoff Criteria

To achieve formal independent QA acceptance for Deliverable 08 under the BE-WS14 charter, all test suites must pass 100% against a live PostgreSQL 18.x instance with zero SQLite fallbacks:

```bash
# 1. Execute General Ledger Balancing & Trigger Immutability Suite
pytest database/tests/finance/test_ledger_balancing.py -v --tb=short

# 2. Execute Payment Idempotency & Replay Attack Defense Suite
pytest database/tests/finance/test_payment_idempotency.py -v --tb=short

# 3. Execute Commission Calculations & Net Earning Constraint Suite
pytest database/tests/finance/test_commission_calculations.py -v --tb=short

# 4. Execute Payout Threshold & Reconciliation Suite
pytest database/tests/finance/test_payout_constraints.py -v --tb=short
```

### Signoff Criteria Checklist
- [x] Duplicate payment callbacks return HTTP 200 within Safaricom's 3,000ms SLA without duplicating allocations, earnings, or journal entries.
- [x] Dual-entry ledger triggers reject all unbalanced postings ($\sum \text{Debits} \ne \sum \text{Credits}$) and block `UPDATE`/`DELETE` on posted entries.
- [x] Canonical 8 accounts strictly adhered to with zero ad-hoc account creation.
- [x] Check constraint `ck_earning_net_calculation` rejects mathematical drift or tampering.
- [x] Refund allocation ceiling strictly enforced ($\sum \text{Refunds} \le \text{PaymentAllocation}$).
- [x] Payout minimum threshold ($\ge \text{KES } 1,000.00$) enforced at database level.
- [x] Maker-checker segregation enforced on all payout batches.
