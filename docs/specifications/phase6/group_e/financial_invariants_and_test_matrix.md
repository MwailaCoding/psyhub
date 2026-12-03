# Group E: Financial Invariants & QA Verification Test Matrix

**Document Identifier:** `PSYCHHUB-P6-WS10-WS11-TEST-MATRIX-01`  
**Workstream:** BE-WS10 & BE-WS11 (Financial Domain Invariants & Verification)  
**Governing Group:** Group E (Financial Architecture & Payment Engineering)  
**Target Repository Path:** `docs/specifications/phase6/group_e/financial_invariants_and_test_matrix.md`  
**Phase 5 Model Baseline:** `psychhub_db.models.payments` & `psychhub_db.models.finance`  
**Wave 1 Compliance:** Specification Only — Formal Invariants & Test Case Specifications  

---

## 1. Ten Mandatory Financial Invariants

PsychHub establishes ten non-negotiable financial laws enforced at the database engine and application service layers:

| # | Invariant Code | Invariant Statement | Enforcement Mechanism | Failure Consequence |
|:---:|:---|:---|:---|:---|
| **INV-01** | `ZERO_SUM_LEDGER` | For any posted transaction, total debits must equal total credits: $\sum \text{Debits} - \sum \text{Credits} = 0.00$, with at least 2 entries. | PostgreSQL Trigger: `trg_ledger_transaction_balance` | SQL Exception; transaction aborts; zero unbalanced postings allowed. |
| **INV-02** | `POSTED_IMMUTABLE` | Once a transaction is posted (`is_posted = True`), no line item or core field can be modified or deleted. | PostgreSQL Trigger: `trg_ledger_entry_immutable` | SQL Exception; DML rejected. Reversals must use new offsetting transactions. |
| **INV-03** | `NON_NEGATIVE_MONEY`| Monetary columns (`amount`, `gross_amount`, `price`, `allocated_amount`, `amount_due`) must be strictly positive or non-negative. | PostgreSQL Check Constraints (`ck_*_positive_*`) | SQL Exception; negative amounts rejected at the row level. |
| **INV-04** | `PAYOUT_MINIMUM_FLOOR` | The total disbursed in any payout batch must equal or exceed KES 1,000.00: $\text{payouts.total\_amount} \ge 1000.00$. | PostgreSQL Check Constraint: `ck_payouts_ck_payout_minimum_amount` | SQL Exception; batch cannot be generated or scheduled. |
| **INV-05** | `NET_EARNING_MATH` | Net earning must exactly equal gross minus commission minus fee: $\text{net\_earning} = \text{gross} - \text{commission} - \text{fee}$. | PostgreSQL Check Constraint: `ck_earning_net_calculation` | SQL Exception; mathematical drift or unallocated fee rejected. |
| **INV-06** | `REFUND_CEILING` | The cumulative amount refunded against any payment allocation cannot exceed the settled amount: $\sum \text{Refunds} \le \text{Allocated}$. | Application Service Assertion & Row-Level Lock | Transaction aborted with HTTP 422 Problem Details (`REFUND_EXCEEDS_PAYMENT`). |
| **INV-07** | `CALLBACK_IDEMPOTENCY` | An incoming provider webhook payload cannot be processed more than once. | PostgreSQL Unique Constraint: `uq_provider_events_idempotency_key` | Duplicate event flagged; second execution suppressed; cached ACK returned. |
| **INV-08** | `EARNING_ALLOCATION_1TO1` | A single payment allocation can produce at most one professional earning record. | PostgreSQL Unique Constraint: `uq_professional_earnings_allocation_id` | SQL Exception; impossible to double-credit professional earnings. |
| **INV-09** | `SINGLE_PAYOUT_INCLUSION` | An individual earning can belong to at most one payout batch. | PostgreSQL Unique Constraint: `uq_payout_items_earning_id` | SQL Exception; impossible to include the same earning in multiple disbursements. |
| **INV-10** | `ZERO_REDIRECT_FULFIL` | Entitlements (booking confirmation, course enrolment) are never granted based solely on browser redirects. | Service Boundary Contract | Entitlement requires cryptographically verified provider webhook or status query. |

---

## 2. Invariant Verification & Test Case Matrix

### 2.1 General Ledger Invariant Test Suite (INV-01 & INV-02)

#### Test Case GL-01: Zero-Sum Balancing Assertion
- **Objective:** Verify that an unbalanced transaction cannot be posted.
- **Setup:** Create draft `LedgerTransaction`. Insert Debit of KES 3,000 on Account 1000; insert Credit of KES 2,500 on Account 2100 ($\Delta = 500.00$).
- **Action:** Execute `UPDATE ledger_transactions SET is_posted = True WHERE id = :id`.
- **Expected Outcome:** PostgreSQL trigger `trg_ledger_transaction_balance` raises exception: `Ledger transaction does not balance: total debits (3000.00) <> total credits (2500.00)`. Transaction rolls back.

#### Test Case GL-02: Minimum Entry Count Enforcement
- **Objective:** Verify that a single-entry transaction cannot be posted.
- **Setup:** Create draft transaction with only 1 entry (Debit KES 1,000).
- **Action:** Update `is_posted = True`.
- **Expected Outcome:** Trigger raises exception: `Posted ledger transaction must have at least 2 entries (found 1)`.

#### Test Case GL-03: Posted Entry Immutability Enforcement
- **Objective:** Verify that entries belonging to a posted transaction cannot be altered or deleted.
- **Setup:** Successfully post a balanced transaction with 2 entries.
- **Action 1:** Execute `UPDATE ledger_entries SET amount = 5000 WHERE id = :entry_id`.
- **Expected Outcome 1:** Trigger `trg_ledger_entry_immutable` raises exception: `Cannot update or delete ledger entry belonging to posted transaction`.
- **Action 2:** Execute `DELETE FROM ledger_entries WHERE id = :entry_id`.
- **Expected Outcome 2:** Trigger raises exception and deletes zero rows.

---

### 2.2 Payment & Idempotency Test Suite (INV-07 & INV-10)

#### Test Case PAY-01: Concurrent Webhook Ingress (Race Condition)
- **Objective:** Verify that two identical callbacks delivered concurrently within 1 millisecond do not result in duplicate ledger postings or duplicate fulfilment events.
- **Setup:** Initialize payment in `pending` state with obligation of KES 2,500.
- **Action:** Fire 2 asynchronous worker tasks simultaneously with identical payload and idempotency key.
- **Expected Outcome:** One worker succeeds in inserting `provider_events` and locks the payment row; the second worker hits `uq_provider_events_idempotency_key` unique constraint or observes `completed` state; exactly 1 `PaymentAllocation` created; exactly 1 `payment.fulfilled` event emitted.

#### Test Case PAY-02: Browser Redirect Rejection (Anti-Fraud)
- **Objective:** Verify that client-side calls to `/api/v1/payments/{id}/confirm` without provider evidence cannot set payment to `completed`.
- **Setup:** Client initiates payment, receives `pending` status, and attempts to invoke confirmation endpoint with spoofed payload.
- **Action:** Dispatch HTTP POST with query param `?status=success`.
- **Expected Outcome:** Endpoint returns HTTP 403 Forbidden / 422 Unprocessable Entity. Payment status remains `pending`.

---

### 2.3 Earnings & Payout Test Suite (INV-04, INV-05, INV-08, INV-09)

#### Test Case EARN-01: Net Earning Mathematical Consistency
- **Objective:** Verify that an earning record with mathematical drift is rejected by PostgreSQL.
- **Action:** Execute:
  ```sql
  INSERT INTO professional_earnings 
  (id, professional_profile_id, source_type, source_id, allocation_id, 
   gross_amount, platform_commission, processing_fee, net_earning, currency)
  VALUES 
  (gen_random_uuid(), :prof_id, 'session', gen_random_uuid(), :alloc_id, 
   3000.00, 300.00, 0.00, 2600.00, 'KES'); -- Drift: 3000 - 300 - 0 = 2700 != 2600
  ```
- **Expected Outcome:** PostgreSQL aborts insertion with check constraint violation `ck_professional_earnings_ck_earning_net_calculation`.

#### Test Case PAYOUT-01: Sub-Threshold Payout Batch Rejection
- **Objective:** Verify that a payout batch totaling less than KES 1,000.00 cannot be scheduled.
- **Action:** Attempt to insert a `Payout` row with `total_amount = 999.50`.
- **Expected Outcome:** PostgreSQL check constraint `ck_payouts_ck_payout_minimum_amount` raises exception: `Check violation: total_amount >= 1000.00`.

#### Test Case PAYOUT-02: Double-Disbursement Prevention
- **Objective:** Verify that an earning already included in Batch A cannot be added to Batch B.
- **Setup:** Insert `payout_items` linking `earning_id = :earn_1` to `payout_id = :batch_a`.
- **Action:** Attempt to insert a second `payout_items` linking the same `:earn_1` to `:batch_b`.
- **Expected Outcome:** Unique constraint violation `uq_payout_items_earning_id`. Transaction rolls back.

---

### 2.4 Refund Ceiling Test Suite (INV-06)

#### Test Case REF-01: Over-Refund Rejection
- **Objective:** Verify that cumulative refunds cannot exceed original allocated payment.
- **Setup:** Payment allocation exists for KES 2,500.00. Refund 1 executed for KES 1,500.00.
- **Action:** Attempt to execute Refund 2 for KES 1,500.00 (Total attempted = 3,000.00).
- **Expected Outcome:** Service layer evaluates $\sum \text{refunds} + 1500 > 2500$; rejects request with HTTP 422 Problem Details (`REFUND_EXCEEDS_CEILING`). Zero database changes.

---

## 3. Automated Test Execution Commands (Pytest Baseline)

When Phase 6 application services are developed in Wave 2, the following automated pytest test suites will validate these specifications against the Phase 5 PostgreSQL baseline:

```bash
# Execute General Ledger Balancing & Immutability Test Suite
pytest tests/finance/test_ledger_invariants.py -v -k "test_zero_sum or test_immutability"

# Execute Payment Idempotency & Webhook Race Condition Test Suite
pytest tests/payments/test_payment_idempotency.py -v

# Execute Earnings Calculation & Payout Constraint Suite
pytest tests/finance/test_payout_constraints.py -v

# Execute End-to-End Three-Way Reconciliation Suite
pytest tests/finance/test_reconciliation_matching.py -v
```
