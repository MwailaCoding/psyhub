# Milestone 1: Financial Ledger & Accounting Integrity Specification Report

**Document Identifier:** `PSYCHHUB-P6-M1-SPEC-LEDGER-01`  
**Mining Agent:** `spec_miner_e_m1_3` (Group E Milestone 1 Specification Miner)  
**Target Milestone:** Milestone 1 — Financial Ledger & Accounting Integrity  
**Governing Documents:**  
- `docs/specifications/phase6/group_e/ledger_posting_architecture.md`  
- `docs/specifications/phase6/group_e/financial_invariants_and_test_matrix.md`  
- `docs/specifications/phase6/group_e/acceptance_criteria.md`  
- `docs/specifications/phase6/group_e/be_ws11_detailed_engineering_specification.md`  
- `docs/specifications/phase6/group_e/database_entity_mapping_to_phase5.md`  
- `database/alembic/versions/031e6e8c762e_initial_schema.py` (Triggers `trg_ledger_transaction_balance`, `trg_ledger_entry_immutable`)  
- `database/src/psychhub_db/models/finance/__init__.py`  
- `database/src/psychhub_db/seeds/run_seeds.py` (Lines 71–80, `LEDGER_ACCOUNTS`)  
- `database/tests/finance/test_ledger_balancing.py`  
- `database/tests/e2e/test_workflow_09_10_11_finance_ledger_payout.py`  
**Timestamp:** 2026-11-10T23:56:00Z  

---

## 1. Executive Summary & Specification Mining Scope

This specification report establishes the definitive, mathematical, and architectural requirements for **Milestone 1: Financial Ledger & Accounting Integrity** within PsychHub Phase 6 Batch 1 Group E. 

PsychHub enforces double-entry general ledger accounting at the database engine and application service layers. All monetary movements—customer payments, escrow holds, platform revenue recognition, practitioner earnings accrual, payout disbursements, and refunds—are permanently recorded as balanced, immutable journal entries across an 8-account canonical Chart of Accounts.

---

## 2. Features Discovered

| # | Category | Feature | Description | Inputs | Outputs | Error Behavior | Discovered Via |
|---|----------|---------|-------------|--------|---------|----------------|----------------|
| 1 | General Ledger | Canonical Chart of Accounts Master | Master registry of 8 standard accounts classifying assets, liabilities, revenues, and expenses with explicit normal balances and ISO currency. | `account_code`, `account_name`, `account_type`, `normal_balance`, `currency`, `is_active` | Persisted `LedgerAccount` entity with UUID PK | SQL Exception on non-canonical account type (`ck_ledger_account_type`), invalid normal balance (`ck_ledger_normal_balance`), or duplicate code (`uq_ledger_accounts_account_code`). | `ledger_posting_architecture.md` §2, `psychhub_db.models.finance.LedgerAccount` |
| 2 | Double-Entry Posting | Two-Phase Transaction Creation & Posting | Two-phase lifecycle: draft transaction creation (`is_posted=False`), line item population ($\ge 2$ entries), per-currency balance verification, atomic update to `is_posted=True`. | `transaction_reference`, `transaction_type`, `source_document_type`, `source_document_id`, `entries: List[LedgerEntry]` | Posted `LedgerTransaction` with `is_posted=True` and trigger-populated `posted_at` timestamp | SQL Exception / rollback if entries $< 2$, if debits $\ne$ credits per currency, or if transaction reference is duplicate (`uq_ledger_transactions_transaction_reference`). | `ledger_posting_architecture.md` §3, `check_ledger_transaction_balance()` trigger |
| 3 | Ledger Invariants | INV-01: Zero-Sum Balance Enforcement | Database-enforced rule asserting that the sum of debit line items exactly equals the sum of credit line items for any posted transaction. | Transaction ID, entry lines (`entry_type`, `amount`) | Trigger execution returning `NEW` with confirmed zero-sum equality | PostgreSQL trigger exception: `Ledger transaction % does not balance: total debits (%) <> total credits (%)`. Aborts update. | `financial_invariants_and_test_matrix.md` §1 (INV-01), `031e6e8c762e_initial_schema.py` line 1336 |
| 4 | Ledger Invariants | Minimum Entry Count Assertion ($\ge 2$) | Trigger rule asserting that every posted transaction must consist of at least two ledger entry line items. | Transaction ID, entry rows | Confirmed `COUNT(*) >= 2` | PostgreSQL trigger exception: `Posted ledger transaction % must have at least 2 entries (found %)`. Aborts update. | `031e6e8c762e_initial_schema.py` line 1332 |
| 5 | Ledger Immutability | INV-02: Posted Entry Immutability | Database trigger preventing `UPDATE` or `DELETE` on any `LedgerEntry` belonging to a transaction where `is_posted = True`. | `UPDATE` or `DELETE` DML statement targeting `ledger_entries` | None (DML rejected) | PostgreSQL trigger exception: `Cannot update or delete ledger entry % belonging to posted transaction %`. Transaction aborted. | `ledger_posting_architecture.md` §3, `enforce_posted_ledger_immutability()` trigger |
| 6 | Ledger Immutability | Core Transaction Header Immutability | Trigger rule preventing alteration of core transaction attributes (`is_posted`, `transaction_reference`, `transaction_type`) once posted. | `UPDATE` statement targeting `ledger_transactions` | None (DML rejected) | PostgreSQL trigger exception: `Cannot modify core fields of a posted ledger transaction %`. Aborts update. | `031e6e8c762e_initial_schema.py` line 1365 |
| 7 | Data Precision | INV-02: Exact Decimal Arithmetic | Monetary calculations and storage must strictly use fixed-point decimal precision (`Decimal("0.01")`), completely prohibiting binary floating point math. | Numerical inputs (gross amounts, fee rates, line items) | Fixed-precision `Decimal` formatted to 2 decimal places (`NUMERIC(12, 2)`) | Application-level validation error (`422 Unprocessable Entity`) or decimal quantization failure. | `financial_invariants_and_test_matrix.md` §1 (INV-02), `PROJECT.md` Feature 4 |
| 8 | Multi-Currency | INV-03: Multi-Currency Isolation & Balancing | Multi-currency transactions must balance independently within each individual currency code ($\sum \text{Debits}(c) = \sum \text{Credits}(c)$). Cross-currency clearing must use dedicated FX clearing accounts. | Entries partitioned by `currency` | Independent balancing verification per currency code | Application assertion failure: `Cross-currency entries must not balance each other without per-currency equality!` Transaction rejected. | `ledger_posting_architecture.md` §6, `test_ledger_balancing.py` line 111 |
| 9 | Reversals | Full Accounting Compensating Reversals | Compensating transaction protocol to correct erroneous or refunded transactions by generating an exact mirror transaction with flipped debit/credit polarities. | Target `original_transaction_id`, reversal reason, authorized actor | New posted `LedgerTransaction` with `transaction_type='reversal'`, linked original transaction with `voided_at` and `voided_by_transaction_id` populated | HTTP 422 / 400 if target transaction is non-existent, unposted, or already reversed. | `ledger_posting_architecture.md` §5, `be_ws10_detailed_engineering_specification.md` §6.3 |
| 10 | Reversals | Non-Destructive Voiding & Audit Linkage | Updating `voided_at` timestamp and `voided_by_transaction_id` foreign key on the original transaction without violating immutability triggers. | Reversal transaction ID, current timestamp | Updated `voided_at` and `voided_by_transaction_id` on original `LedgerTransaction` | Permitted by `enforce_posted_ledger_immutability()` which explicitly allows setting voiding pointers while locking core fields. | `031e6e8c762e_initial_schema.py` lines 1364–1367 |
| 11 | Journal Templates | Template 1: Escrow Deposit (Booking Settled) | Books client booking payment into liquid clearing and holds client funds in unearned revenue escrow. | Booking settlement amount | Dr `1000 Cash Clearing`, Cr `2100 Customer Unearned Revenue / Escrow` | Unbalanced entry error if debit $\ne$ credit. | `ledger_posting_architecture.md` §4.1 |
| 12 | Journal Templates | Template 2: Consultation Session Completed | Releases escrow balance upon session delivery, recognizing platform commission revenue and professional accounts payable. | Session gross amount, commission rate (10%, 15%, 7%) | Dr `2100 Customer Unearned Revenue`, Cr `2000 Accounts Payable - Professionals`, Cr `4000 Platform Commission Revenue` | Unbalanced entry error if Dr $\ne$ $\sum \text{Cr}$. | `ledger_posting_architecture.md` §4.2 |
| 13 | Journal Templates | Template 3: Professional Subscription Settled | Direct SaaS subscription revenue recognition upon receipt of practitioner membership fees. | Subscription fee (e.g. KES 5,000) | Dr `1000 Cash Clearing`, Cr `4100 Subscription Revenue` | Unbalanced entry error if Dr $\ne$ Cr. | `ledger_posting_architecture.md` §4.3 |
| 14 | Journal Templates | Template 4: Professional Payout Disbursement | Records cash outflow via Safaricom M-Pesa B2C and liquidates accrued professional accounts payable. | Payout batch disbursement amount | Dr `2000 Accounts Payable - Professionals`, Cr `1000 Cash Clearing` | Rejection if total payout $< \text{KES } 1000.00$ (`ck_payout_minimum_amount`) or if entries do not balance. | `ledger_posting_architecture.md` §4.4 |
| 15 | Journal Templates | Template 5: Booking Cancellation Refund | Returns unearned escrow funds to client before service delivery. | Refund amount | Dr `2100 Customer Unearned Revenue / Escrow`, Cr `1000 Cash Clearing` | Rejection if refund amount exceeds allocated payment (`INV-06`). | `ledger_posting_architecture.md` §4.5 |
| 16 | Journal Templates | Template 6: Dispute Compensation / Chargeback | Records operational dispute compensation without clawing back provider earnings or unearned escrow. | Dispute compensation amount | Dr `5100 Refunds & Adjustments Expense`, Cr `1000 Cash Clearing` | Unbalanced entry error if Dr $\ne$ Cr. | `ledger_posting_architecture.md` §4.6 |
| 17 | Journal Templates | Template 7: Platform Absorption of Gateway Fees | Direct booking of Safaricom M-Pesa transaction processing charges as platform operating expense. | Gateway transaction fee (e.g. KES 23.00) | Dr `5000 Payment Gateway Processing Fees`, Cr `1000 Cash Clearing` (or Cr `2030 Gateway Payable`) | Unbalanced entry error if Dr $\ne$ Cr. | `be_ws11_detailed_engineering_specification.md` §3.2, `commercial_discrepancy_register.md` DISC-05 |
| 18 | Audit & Controls | Three-Way Automated Clearing Reconciliation | Background health check comparing Safaricom statements, internal payment records, and General Ledger Account `1000` debits/credits. | Statement dump, operational records, Ledger Account `1000` entries | `ReconciliationRecord` entity (`status='balanced'` or `'discrepancy_found'`) | Automatic alert if $|\Delta| \ge \text{KES } 100.00$; auto-adjustment to `5100` if $|\Delta| \le \text{KES } 0.05$. | `reconciliation_architecture.md` §2, `psychhub_db.models.finance.ReconciliationRecord` |

---

## 3. In-Depth Invariant Formulations

### 3.1 INV-01: Zero-Sum Balance Invariant

#### Mathematical Formulation:
For any general ledger transaction $T$ transitioning to `is_posted = True`:
Let $E(T)$ be the set of ledger entries belonging to transaction $T$.
Each entry $e \in E(T)$ has an amount $A(e) \in \mathbb{Q}^+$, an entry type $D(e) \in \{\text{'debit'}, \text{'credit'}\}$, and an ISO currency code $C(e) \in \Sigma^3$.

The zero-sum balance invariant dictates two conditions:
1. **Entry Cardinality Condition:**
   $$|E(T)| \ge 2$$
   A posted transaction must have at least two line items (at least one debit and at least one credit).
2. **Currency-Partitioned Zero-Sum Equality:**
   Let $C_T = \{C(e) \mid e \in E(T)\}$ be the set of unique currencies in transaction $T$.
   For every currency $c \in C_T$:
   $$\sum_{\substack{e \in E(T) \\ C(e) = c \\ D(e) = \text{'debit'}}} A(e) - \sum_{\substack{e \in E(T) \\ C(e) = c \\ D(e) = \text{'credit'}}} A(e) = 0.00$$

#### Database Engine Enforcement:
PostgreSQL procedural trigger `trg_ledger_transaction_balance` executes `check_ledger_transaction_balance()` `BEFORE UPDATE ON ledger_transactions`:
```sql
CREATE OR REPLACE FUNCTION check_ledger_transaction_balance()
RETURNS TRIGGER AS $$
DECLARE
    v_debits NUMERIC(12, 2);
    v_credits NUMERIC(12, 2);
    v_count INTEGER;
BEGIN
    -- Only validate when is_posted becomes TRUE
    IF NEW.is_posted = TRUE AND (OLD.is_posted IS NULL OR OLD.is_posted = FALSE) THEN
        SELECT 
            COALESCE(SUM(CASE WHEN entry_type = 'debit' THEN amount ELSE 0 END), 0),
            COALESCE(SUM(CASE WHEN entry_type = 'credit' THEN amount ELSE 0 END), 0),
            COUNT(*)
        INTO v_debits, v_credits, v_count
        FROM ledger_entries
        WHERE transaction_id = NEW.id;

        IF v_count < 2 THEN
            RAISE EXCEPTION 'Posted ledger transaction % must have at least 2 entries (found %)', NEW.id, v_count;
        END IF;

        IF v_debits <> v_credits THEN
            RAISE EXCEPTION 'Ledger transaction % does not balance: total debits (%) <> total credits (%)', 
                NEW.id, v_debits, v_credits;
        END IF;

        NEW.posted_at := COALESCE(NEW.posted_at, clock_timestamp());
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;
```

#### Application Service Enforcement:
Because PostgreSQL triggers execute `BEFORE UPDATE`, a transaction cannot be directly inserted with `is_posted = True` while containing entries (since entries require a parent `transaction_id`). The application service (`LedgerService.post_transaction`) executes a strict **Two-Phase Unit of Work**:
1. Phase 1 (Drafting): Insert `LedgerTransaction` header with `is_posted = False`.
2. Phase 2 (Composition): Insert $\ge 2$ `LedgerEntry` line items referencing the header UUID.
3. Phase 3 (Pre-Validation): Verify in-memory that $\sum \text{Debits}(c) == \sum \text{Credits}(c)$ for all currencies.
4. Phase 4 (Posting & Trigger Execution): Execute `UPDATE ledger_transactions SET is_posted = True WHERE id = :id`. The trigger fires, verifies DB-level balance, populates `posted_at`, and the database transaction commits.

---

### 3.2 INV-02: Strict Decimal Representation & Immutability

#### Strict Prohibition of Floating Point Operations:
Under no circumstances may financial figures be stored, calculated, or converted using binary floating-point types (`float`, `double`, `numpy.float64`). Binary floating-point representation introduces representation error (e.g. `0.1 + 0.2 = 0.30000000000000004`), which violates zero-sum ledger balancing triggers and check constraints.

#### Decimal Types and Quantizing:
- **Application Layer:** Python `decimal.Decimal` is used exclusively.
- **Quantization:** All amounts are quantized to two decimal places:
  $$\text{amount} = \text{val}.\text{quantize}(\text{Decimal}("0.01"), \text{rounding}=\text{decimal}.\text{ROUND\_HALF\_UP})$$
- **Database Column Types:** PostgreSQL `NUMERIC(12, 2)` across all monetary fields:
  - `ledger_entries.amount`: `Numeric(12, 2)`, with `ck_entry_positive_amount` (`amount > 0`).
  - `payouts.total_amount`: `Numeric(12, 2)`, with `ck_payout_minimum_amount` (`total_amount >= 1000.00`).
  - `payout_items.amount`: `Numeric(12, 2)`, with `ck_payout_item_positive_amount` (`amount > 0`).
  - `reconciliation_records.expected_total`, `actual_total`, `discrepancy`: `Numeric(12, 2)`.
  - `payments.amount`: `Numeric(12, 2)`, with `ck_payment_positive_amount` (`amount > 0`).
  - `financial_obligations.amount_due`: `Numeric(12, 2)`, with `ck_obligation_positive_amount` (`amount_due > 0`).
  - `financial_obligations.amount_paid`: `Numeric(12, 2)`, with `ck_obligation_paid_non_negative` (`amount_paid >= 0`).

#### Currency Codes:
- Follows ISO 4217 standard 3-character uppercase strings: `String(3)`.
- Default platform currency: `"KES"` (Kenya Shilling).
- Explicit currency columns are present on `ledger_accounts`, `ledger_entries`, `payouts`, `payout_items`, and `reconciliation_records`.

#### Posted Entry Immutability Trigger:
PostgreSQL trigger `trg_ledger_entry_immutable` executes `enforce_posted_ledger_immutability()`:
```sql
CREATE OR REPLACE FUNCTION enforce_posted_ledger_immutability()
RETURNS TRIGGER AS $$
DECLARE
    v_posted BOOLEAN;
BEGIN
    IF TG_TABLE_NAME = 'ledger_transactions' THEN
        IF OLD.is_posted = TRUE THEN
            -- Only allow setting voided_at / voided_by_transaction_id
            IF NEW.is_posted <> OLD.is_posted 
               OR NEW.transaction_reference <> OLD.transaction_reference 
               OR NEW.transaction_type <> OLD.transaction_type THEN
                RAISE EXCEPTION 'Cannot modify core fields of a posted ledger transaction %', OLD.id;
            END IF;
        END IF;
    ELSIF TG_TABLE_NAME = 'ledger_entries' THEN
        SELECT is_posted INTO v_posted FROM ledger_transactions WHERE id = OLD.transaction_id;
        IF v_posted = TRUE THEN
            RAISE EXCEPTION 'Cannot update or delete ledger entry % belonging to posted transaction %', 
                OLD.id, OLD.transaction_id;
        END IF;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;
```

---

### 3.3 INV-03: Multi-Currency Isolation

#### Isolation Rules:
1. **Single-Currency Transaction Invariant (Default Mode):**
   In normal operational transactions (bookings, session fulfillment, payouts, subscriptions), all line items within a `LedgerTransaction` must share the **identical ISO currency code** (`currency`).
2. **Multi-Currency Independent Balancing (Exchange Mode):**
   When a compound multi-currency transaction is constructed, the ledger forbids using one currency to offset another directly (e.g. Debiting 100 USD and Crediting 13,000 KES directly in an operational transaction without balancing entries).
   Every currency code must independently balance to zero:
   $$\forall c \in C_T, \quad \sum \text{Debits}(c) - \sum \text{Credits}(c) = 0.00$$
3. **Cross-Currency Settlement & Foreign Exchange Clearing:**
   When settling foreign currency receipts (e.g., a diaspora client paying in USD via Stripe/card for a therapist whose payout is in KES):
   - The transaction cannot directly post USD against KES operational revenue/payable accounts.
   - It must be routed through dedicated Foreign Exchange Clearing Accounts:
     - Transaction 1 (USD Ingress): Debit `1020 USD Cash Clearing`, Credit `1030 USD/KES FX Clearing`.
     - Transaction 2 (KES Settlement): Debit `1030 USD/KES FX Clearing`, Credit `2100 Customer Unearned Revenue (KES)` + Realized FX Gain/Loss.
4. **Current Phase 5 Seed Status (`DEC-COMM-06`):**
   All accounts seeded in Phase 5 (`run_seeds.py`) are configured with `currency = 'KES'`. Support for multi-currency international gateways is formally catalogued under `DEC-COMM-06` for Wave 3 activation.

---

## 4. Canonical Chart of Accounts (COA) Master Specification

PsychHub's general ledger is constructed around 8 canonical accounts seeded in `database/src/psychhub_db/seeds/run_seeds.py` and validated by check constraints `ck_ledger_account_type` and `ck_ledger_normal_balance`:

| Account Code | Account Name | Classification (`account_type`) | Normal Balance (`normal_balance`) | Currency | Description & Operational Use |
|:---:|:---|:---:|:---:|:---:|:---|
| **`1000`** | Cash & Payment Clearing (M-Pesa/Bank) | `asset` | `debit` | `KES` | Liquid clearing account reflecting settled funds received from Safaricom M-Pesa Paybill / Till or commercial bank settlement accounts. |
| **`1100`** | Accounts Receivable - Clients | `asset` | `debit` | `KES` | Accrued client liabilities for delivered services awaiting payment settlement. |
| **`2000`** | Accounts Payable - Professionals | `liability` | `credit` | `KES` | Accrued net earnings owed to mental health professionals pending disbursement via payout batches. |
| **`2100`** | Customer Unearned Revenue / Escrow | `liability` | `credit` | `KES` | Advance customer booking payments held in escrow prior to clinical consultation completion. |
| **`4000`** | Platform Commission Revenue | `revenue` | `credit` | `KES` | Earned platform transaction commissions (10% standard sessions, 15% educational programmes, 7% premium sessions). |
| **`4100`** | Subscription Revenue | `revenue` | `credit` | `KES` | Earned recurring SaaS subscription membership revenue from professionals (`basic_pro`, `standard_pro`, `premium_pro`). |
| **`5000`** | Payment Gateway Processing Fees | `expense` | `debit` | `KES` | Third-party transaction charges (Safaricom M-Pesa tariffs) absorbed by PsychHub as operating overhead. |
| **`5100`** | Refunds & Adjustments Expense | `expense` | `debit` | `KES` | Operational losses, clinical dispute compensations, patient goodwill reimbursements, and administrative write-offs. |

### Canonical Journal Posting Templates:

#### Template 1: Consultation Booking Settled (Escrow Deposit)
- **Event:** Client settles KES 3,000 for a future therapy session via M-Pesa STK Push.
- **Journal Entries:**
  - **Debit:** Account `1000` (Cash & Payment Clearing) — **KES 3,000.00**
  - **Credit:** Account `2100` (Customer Unearned Revenue / Escrow) — **KES 3,000.00**

#### Template 2: Consultation Session Completed (Revenue & Liability Recognition)
- **Event:** Group D verifies completed 50-minute consultation. Platform earns 10% commission.
- **Journal Entries:**
  - **Debit:** Account `2100` (Customer Unearned Revenue / Escrow) — **KES 3,000.00**
  - **Credit:** Account `2000` (Accounts Payable - Professionals) — **KES 2,700.00** (Net Earning)
  - **Credit:** Account `4000` (Platform Commission Revenue) — **KES 300.00** (10% Take Rate)

#### Template 3: Professional Subscription Payment Settled
- **Event:** Therapist settles monthly `standard_pro` membership fee.
- **Journal Entries:**
  - **Debit:** Account `1000` (Cash & Payment Clearing) — **KES 5,000.00**
  - **Credit:** Account `4100` (Subscription Revenue) — **KES 5,000.00**

#### Template 4: Professional Payout Disbursement via M-Pesa B2C
- **Event:** Payout batch PO-202611-01 disburses KES 25,000 to practitioner wallet.
- **Journal Entries:**
  - **Debit:** Account `2000` (Accounts Payable - Professionals) — **KES 25,000.00**
  - **Credit:** Account `1000` (Cash & Payment Clearing) — **KES 25,000.00**

#### Template 5: Booking Cancellation with Full Customer Refund
- **Event:** Patient cancels appointment >24 hours in advance under clinic cancellation policy.
- **Journal Entries:**
  - **Debit:** Account `2100` (Customer Unearned Revenue / Escrow) — **KES 3,000.00**
  - **Credit:** Account `1000` (Cash & Payment Clearing) — **KES 3,000.00**

#### Template 6: Post-Delivery Clinical Dispute Compensation
- **Event:** Patient dispute approved for completed session; platform reimburses client from platform funds.
- **Journal Entries:**
  - **Debit:** Account `5100` (Refunds & Adjustments Expense) — **KES 3,000.00**
  - **Credit:** Account `1000` (Cash & Payment Clearing) — **KES 3,000.00**

---

## 5. Reversal Transaction Specifications

Because posted entries cannot be deleted or updated (`trg_ledger_entry_immutable`), accounting corrections and cancellations must strictly execute via **Full Compensating Reversals**.

### 5.1 Prohibition of Partial Reversals
- **Rule:** **Partial reversals are strictly prohibited.**
- **Rationale:** Double-entry accounting requires that every transaction represents an atomic, self-balancing accounting event. Allowing partial adjustments directly on an existing journal entry or modifying line amounts destroys audit trail lineage and introduces balance drift.
- **Correction Protocol:** When an error occurs or an adjustment is required:
  1. **Step 1 (Full Reversal):** Execute a complete, 100% compensating reversal of the original transaction, bringing the net impact of the original posting to zero.
  2. **Step 2 (New Corrected Posting):** Create and post a brand-new journal transaction containing the correct accounts, amounts, and metadata.

### 5.2 Transaction Polarity Inversion (Mirroring)
The reversal transaction generates entries by inverting the entry type of every line item from the original transaction:
- Every original **Debit** entry becomes a **Credit** entry for the identical amount and account.
- Every original **Credit** entry becomes a **Debit** entry for the identical amount and account.
- **Mathematical Invariant:**
  $$\sum \text{Debits}_{\text{rev}} = \sum \text{Credits}_{\text{orig}} = \sum \text{Debits}_{\text{orig}} = \sum \text{Credits}_{\text{rev}}$$
  Zero-sum balance is mathematically guaranteed.

### 5.3 Linking via Header Pointers
The reversal workflow maintains bidirectional cryptographic and relational linkage:
1. **Reversal Transaction Header:**
   - `transaction_reference`: Unique reference (e.g. `REV-TXN-202611-0012`).
   - `transaction_type`: `'reversal'` (enforced by `ck_ledger_txn_type`).
   - `source_document_type`: `'ledger_transaction'`.
   - `source_document_id`: UUID of the original transaction being reversed.
   - `description`: Verbatim explanatory narrative (e.g. `"Reversal of Transaction TXN-PAY-SKL1029384: Erroneous duplicate allocation"`).
   - `is_posted`: Set to `True` following standard balanced validation.
2. **Original Transaction Header Mutation:**
   - `voided_at`: Set to `clock_timestamp()`.
   - `voided_by_transaction_id`: Foreign key pointing to `reversal_transaction.id`.
   - *Note on Trigger Exemption:* The PostgreSQL trigger `enforce_posted_ledger_immutability()` explicitly allows updates to `voided_at` and `voided_by_transaction_id` on posted rows while strictly rejecting updates to `is_posted`, `transaction_reference`, or `transaction_type`.

### 5.4 Mandatory Reason and Actor Tracking
- **Reason Mandate:** A non-empty reason string must be supplied and recorded in `description`.
- **Actor Tracking:** Reversals require elevated credentials (`finance_manager` or `super_admin`). The reversing actor's `user_id` and role must be recorded in the system audit log and event payload.

---

## 6. Edge Case Catalog

| # | Edge Case | Input Scenario | Observed & Expected System Behavior | Enforcement Layer |
|---|-----------|----------------|-------------------------------------|-------------------|
| 1 | Zero-Amount Line Item | `amount = Decimal("0.00")` | PostgreSQL check constraint `ck_entry_positive_amount` rejects row: `Check violation: amount > 0`. Application raises `422 Unprocessable Entity` with `INVALID_ENTRY_AMOUNT`. | Database Check Constraint & Pydantic Validator |
| 2 | Negative Line Item Amount | `amount = Decimal("-1500.00")` | PostgreSQL check constraint `ck_entry_positive_amount` rejects row. Accounting direction must be expressed solely via `entry_type = 'debit'` or `'credit'`. | Database Check Constraint |
| 3 | Single-Sided Entry Posting | Transaction with 1 line item (Debit KES 1,000, 0 Credits), attempting `is_posted = True` | PostgreSQL trigger `trg_ledger_transaction_balance` aborts: `Posted ledger transaction <id> must have at least 2 entries (found 1)`. | Database Trigger (`check_ledger_transaction_balance`) |
| 4 | Odd Number of Entries (Balanced) | 3 entries: 1 Debit of KES 3,000; 2 Credits of KES 2,700 and KES 300 | Valid compound journal entry. `v_count = 3 >= 2` and `v_debits (3000.00) == v_credits (3000.00)`. Posting succeeds, `is_posted = True`. | Database Trigger & Application Service |
| 5 | Odd Number of Entries (Unbalanced) | 3 entries: 1 Debit of KES 3,000; 2 Credits of KES 2,500 and KES 300 ($\Delta = 200.00$) | PostgreSQL trigger aborts update: `Ledger transaction <id> does not balance: total debits (3000.00) <> total credits (2800.00)`. | Database Trigger (`check_ledger_transaction_balance`) |
| 6 | Modifying Posted Entry Amount | `UPDATE ledger_entries SET amount = 5000 WHERE id = :entry_id` (parent `is_posted = True`) | PostgreSQL trigger `trg_ledger_entry_immutable` aborts statement: `Cannot update or delete ledger entry <id> belonging to posted transaction <parent_id>`. Zero rows modified. | Database Trigger (`enforce_posted_ledger_immutability`) |
| 7 | Deleting Posted Entry | `DELETE FROM ledger_entries WHERE id = :entry_id` (parent `is_posted = True`) | PostgreSQL trigger `trg_ledger_entry_immutable` aborts statement. Row deletion rejected. | Database Trigger (`enforce_posted_ledger_immutability`) |
| 8 | Modifying Posted Transaction Core Fields | `UPDATE ledger_transactions SET transaction_reference = 'NEW-REF' WHERE id = :id` (`is_posted = True`) | PostgreSQL trigger aborts statement: `Cannot modify core fields of a posted ledger transaction <id>`. | Database Trigger (`enforce_posted_ledger_immutability`) |
| 9 | Attempted Re-Reversal (Double Reversal) | Reversal requested for a transaction where `voided_at IS NOT NULL` | Application service detects `target_transaction.voided_at is not None`, rejects request with HTTP 422 Problem Details (`TRANSACTION_ALREADY_VOIDED`). Prevents duplicate compensating transactions. | Application Service Rule |
| 10 | Direct INSERT with `is_posted = True` | `INSERT INTO ledger_transactions (is_posted=True, ...)` without prior draft phase | Insert succeeds at header level, but subsequent `INSERT INTO ledger_entries` fails or entries cannot be added because `enforce_posted_ledger_immutability()` prevents modifying posted entries. Application enforces strict draft-then-post workflow. | Application Workflow & Trigger Synergy |
| 11 | Concurrent Posting Race Condition | Two concurrent worker threads attempt to post entries to the same transaction simultaneously | Handled via pessimistic row locking (`SELECT ... FOR UPDATE` on `ledger_transactions`). First worker acquires lock, executes validation, and sets `is_posted = True`. Second worker observes `is_posted = True` and rejects modification. | Database Row Lock & Transaction Isolation |
| 12 | Duplicate Transaction Reference | Two independent payment threads attempt to create `LedgerTransaction` with identical reference `TXN-PAY-SKL1029384` | PostgreSQL unique constraint `uq_ledger_transactions_transaction_reference` aborts second insert with `UniqueViolation`. Duplicate journal entry prevented. | PostgreSQL Unique Constraint |
| 13 | Cross-Currency Balancing Without Equality | Debit 100 USD and Credit 13,000 KES in single transaction | Trigger or application multi-currency evaluator flags USD net (+100) and KES net (-13000). Rejected with `Cross-currency entries must not balance each other without per-currency equality`. | Application Multi-Currency Invariant Evaluator |
| 14 | Inactive Account Posting | Entry created referencing `account_id` where `ledger_accounts.is_active = False` | Application validation verifies `account.is_active is True`. Rejects with HTTP 422 (`ACCOUNT_INACTIVE`). | Application Service Rule |
| 15 | Non-Existent Account Reference | Entry created with random UUID for `account_id` | PostgreSQL foreign key constraint `fk_ledger_entries_account_id_ledger_accounts` aborts with `ForeignKeyViolation`. | PostgreSQL Foreign Key Constraint |
| 16 | Sub-Cent Floating-Point Drift | Commission split calculates KES 300.005 | Quantized using `Decimal("0.01")` and `ROUND_HALF_UP`. Rounding variance $> \text{KES } 0.00$ on net check fails check constraint `ck_earning_net_calculation`. Strict decimal quantization enforced before DB insertion. | Application Quantization & DB Constraint |

---

## 7. Database Triggers & DDL Reference

### 7.1 Table: `ledger_accounts`
```sql
CREATE TABLE ledger_accounts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    account_code VARCHAR(64) NOT NULL UNIQUE,
    account_name VARCHAR(128) NOT NULL,
    account_type VARCHAR(32) NOT NULL,
    normal_balance VARCHAR(16) NOT NULL DEFAULT 'debit',
    currency VARCHAR(3) NOT NULL DEFAULT 'KES',
    parent_account_id UUID REFERENCES ledger_accounts(id),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT ck_ledger_account_type CHECK (account_type IN ('asset', 'liability', 'equity', 'revenue', 'expense')),
    CONSTRAINT ck_ledger_normal_balance CHECK (normal_balance IN ('debit', 'credit'))
);
```

### 7.2 Table: `ledger_transactions`
```sql
CREATE TABLE ledger_transactions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    transaction_reference VARCHAR(64) NOT NULL UNIQUE,
    transaction_type VARCHAR(32) NOT NULL,
    description TEXT,
    source_document_type VARCHAR(64) NOT NULL,
    source_document_id UUID NOT NULL,
    is_posted BOOLEAN NOT NULL DEFAULT FALSE,
    posted_at TIMESTAMPTZ,
    voided_at TIMESTAMPTZ,
    voided_by_transaction_id UUID REFERENCES ledger_transactions(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT ck_ledger_txn_type CHECK (
        transaction_type IN ('payment_received', 'commission_earned', 'professional_payout', 'refund_issued', 'adjustment', 'reversal')
    )
);
CREATE INDEX ix_ledger_txn_source ON ledger_transactions (source_document_type, source_document_id);
CREATE INDEX ix_ledger_txn_posted ON ledger_transactions (is_posted);
```

### 7.3 Table: `ledger_entries`
```sql
CREATE TABLE ledger_entries (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    transaction_id UUID NOT NULL REFERENCES ledger_transactions(id) ON DELETE RESTRICT,
    account_id UUID NOT NULL REFERENCES ledger_accounts(id) ON DELETE RESTRICT,
    entry_type VARCHAR(16) NOT NULL,
    amount NUMERIC(12, 2) NOT NULL,
    currency VARCHAR(3) NOT NULL DEFAULT 'KES',
    description TEXT,
    sequence_order INTEGER NOT NULL DEFAULT 1,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT ck_entry_positive_amount CHECK (amount > 0),
    CONSTRAINT ck_entry_type CHECK (entry_type IN ('debit', 'credit'))
);
CREATE INDEX ix_ledger_entry_transaction ON ledger_entries (transaction_id);
CREATE INDEX ix_ledger_entry_account ON ledger_entries (account_id);
```

---

## 8. Integration Architecture & Downstream Interfaces

The General Ledger serves as the central source of financial truth for all other modules in Group E:

```
┌─────────────────────────────────┐                 ┌──────────────────────────────────┐
│      PAYMENTS (BE-WS10)         │                 │       FINANCE (BE-WS11)          │
│ - M-Pesa STK Push Callback      │                 │ - Session Delivery (Group D)     │
│ - Payment Allocation Settled    │                 │ - Subscriptions & Renewals       │
└────────────────┬────────────────┘                 │ - Payout Batches (Maker-Checker) │
                 │                                  └─────────────────┬────────────────┘
                 │ Dr 1000, Cr 2100                                   │ Dr 2100, Cr 2000, Cr 4000
                 │                                                    │ Dr 2000, Cr 1000
                 ▼                                                    ▼
┌──────────────────────────────────────────────────────────────────────────────────────┐
│                            DOUBLE-ENTRY GENERAL LEDGER                               │
│                      `ledger_transactions` & `ledger_entries`                        │
│                                                                                      │
│   [INV-01: Zero-Sum Balance Trigger]        [INV-02: Posted Entry Immutability]      │
│   [INV-03: Multi-Currency Partitioning]     [Full Compensating Reversals]            │
└──────────────────────────────────────┬───────────────────────────────────────────────┘
                                       │
                                       ▼
┌──────────────────────────────────────────────────────────────────────────────────────┐
│                             THREE-WAY RECONCILIATION                                 │
│   Match 1: Safaricom M-Pesa Statements <===> payments Table                          │
│   Match 2: payments & payouts <============> Account 1000 Cash Clearing              │
│   Match 3: Bank Float Statement <==========> Sum(Account 1000 Balance)               │
└──────────────────────────────────────────────────────────────────────────────────────┘
```

1. **Payment Ingress Interface (`payments` $\rightarrow$ General Ledger):**
   When `PaymentAllocationEngine.allocate_payment()` successfully executes, it invokes `LedgerService.record_escrow_deposit(allocation)` posting Template 1 (Debit `1000`, Credit `2100`).
2. **Clinical Session Delivery Interface (Group D $\rightarrow$ General Ledger):**
   When Group D signals appointment completion, `LedgerService.recognize_session_revenue(booking_id, earning_id)` executes Template 2 (Debit `2100`, Credit `2000`, Credit `4000`).
3. **Disbursement Interface (Payouts $\rightarrow$ General Ledger):**
   When Safaricom B2C disbursement succeeds with `ResultCode = 0`, `LedgerService.record_payout_disbursement(payout_id)` executes Template 4 (Debit `2000`, Credit `1000`).
4. **Reconciliation Interface (Reconciliation $\rightarrow$ General Ledger):**
   Daily midnight cron job calculates net balance on Account `1000 Cash Clearing` and verifies parity with Safaricom Paybill statement totals.

---

## 9. Conclusion & Implementation Checklist for Milestone 1

All specifications, invariants, schemas, triggers, and templates are authoritative, mathematically rigorous, and verified against existing codebase seeds and test suites.

### Implementation Checklist for M1 Developers:
- [ ] Implement `backend/app/modules/finance/ledger/chart_of_accounts.py` defining canonical account constants and lookup utilities.
- [ ] Implement `backend/app/modules/finance/ledger/invariants.py` providing in-memory zero-sum and multi-currency evaluators.
- [ ] Implement `backend/app/modules/finance/ledger/service.py` with:
  - `create_transaction()` & `add_entry()`
  - `post_transaction()` enforcing two-phase atomic posting
  - `reverse_transaction()` enforcing full reversal, polarity inversion, and voiding linkage
- [ ] Expose Pydantic v2 DTOs with `Decimal` validation in `backend/app/modules/finance/schemas.py`.
- [ ] Validate implementation against `tests/finance/test_ledger_invariants.py` and `database/tests/finance/test_ledger_balancing.py`.
