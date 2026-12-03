# BE-WS11: Double-Entry General Ledger Posting Architecture

**Document Identifier:** `PSYCHHUB-P6-WS11-ARCH-LEDGER-01`  
**Workstream:** BE-WS11 (Subscriptions, Commissions & Payouts)  
**Governing Group:** Group E (Financial Architecture & Payment Engineering)  
**Target Repository Path:** `docs/specifications/phase6/group_e/ledger_posting_architecture.md`  
**Phase 5 Model Reference:** `psychhub_db.models.finance.LedgerAccount`, `psychhub_db.models.finance.LedgerTransaction`, `psychhub_db.models.finance.LedgerEntry`  
**Trigger Reference:** `trg_ledger_transaction_balance`, `trg_ledger_entry_immutable`  
**Wave 1 Compliance:** Specification Only — Strict Double-Entry Balanced Accounting  

---

## 1. Executive Summary & Architectural Principles

Financial integrity within PsychHub is guaranteed through an integrated, database-enforced **Double-Entry General Ledger**. All movements of monetary value—including customer payments, escrow holdings, revenue recognition, professional earnings, and payout disbursements—must be booked as balanced accounting transactions.

### Core Architectural Laws:
1. **Duality of Bookkeeping**: Every transaction consists of at least one debit entry and at least one credit entry. Total debits must equal total credits exactly:
   $$\sum \text{Debits} = \sum \text{Credits}$$
2. **Database Engine Invariants**: Ledger balance is enforced by a PostgreSQL procedural trigger (`trg_ledger_transaction_balance`). A transaction cannot transition to `is_posted = True` unless balanced.
3. **Absolute Immutability**: Once posted, ledger entries can **never** be updated or deleted (`trg_ledger_entry_immutable`). Adjustments or corrections must be executed via distinct, compensating reversal transactions.
4. **No Direct Insertion of Posted Transactions**: Because PostgreSQL triggers validate balance on `BEFORE UPDATE`, ledger transactions must always be created as unposted drafts (`is_posted = False`), populated with line items, and posted in a single atomic database unit of work.

---

## 2. Canonical Chart of Accounts (COA)

PsychHub utilizes a standardized 8-account general ledger chart seeded in Phase 5:

```
                          PSYCHHUB GENERAL LEDGER
 ┌──────────────────────────────────────┬──────────────────────────────────────┐
 │             ASSETS (+)               │            LIABILITIES (-)           │
 │  1000: Cash & Payment Clearing       │  2000: Accounts Payable (Profs)      │
 │  1100: Accounts Receivable (Clients) │  2100: Customer Unearned / Escrow    │
 ├──────────────────────────────────────┼──────────────────────────────────────┤
 │            EXPENSES (+)              │             REVENUES (-)             │
 │  5000: Gateway Processing Fees       │  4000: Platform Commission Revenue   │
 │  5100: Refunds & Adjustments         │  4100: Subscription Revenue          │
 └──────────────────────────────────────┴──────────────────────────────────────┘
```

### Detailed Account Inventory:
| Code | Account Name | Type | Normal Balance | Description & Operational Use |
|:---:|:---|:---:|:---:|:---|
| **1000** | Cash & Payment Clearing | Asset | Debit | Clearing account reflecting liquid funds received from Safaricom M-Pesa or bank settlement accounts. |
| **1100** | Accounts Receivable - Clients | Asset | Debit | Accrued client liabilities for delivered services awaiting payment settlement. |
| **2000** | Accounts Payable - Professionals | Liability | Credit | Accrued net earnings owed to mental health professionals pending disbursement. |
| **2100** | Customer Unearned Revenue / Escrow | Liability | Credit | Advance customer payments held in escrow prior to clinical service completion. |
| **4000** | Platform Commission Revenue | Revenue | Credit | Earned platform transaction fees (10% sessions, 15% programmes, 7% premium). |
| **4100** | Subscription Revenue | Revenue | Credit | Earned recurring monthly and annual professional membership subscription fees. |
| **5000** | Payment Gateway Processing Fees | Expense | Debit | Third-party transaction processing fees absorbed by PsychHub. |
| **5100** | Refunds & Adjustments Expense | Expense | Debit | Clinical dispute refunds, fraud losses, and administrative write-offs. |

---

## 3. Transaction Posting Lifecycle & Database Trigger Mechanics

```mermaid
sequenceDiagram
    autonumber
    participant App as Application Service
    participant DB as PostgreSQL Transaction
    participant TrgBal as Trigger: trg_ledger_transaction_balance
    participant TrgImm as Trigger: trg_ledger_entry_immutable

    App->>DB: BEGIN TRANSACTION (isolation = READ COMMITTED)
    App->>DB: INSERT INTO ledger_transactions (is_posted=False, transaction_reference, ...)
    App->>DB: INSERT INTO ledger_entries (transaction_id, account_id, entry_type='debit', amount=3000)
    App->>DB: INSERT INTO ledger_entries (transaction_id, account_id, entry_type='credit', amount=3000)
    
    Note over App,DB: Atomic Posting Phase
    App->>DB: UPDATE ledger_transactions SET is_posted=True WHERE id=:txn_id
    DB->>TrgBal: Execute check_ledger_transaction_balance()
    TrgBal->>TrgBal: Verify COUNT(entries) >= 2
    TrgBal->>TrgBal: Verify SUM(debits) == SUM(credits)
    TrgBal-->>DB: Success (Balance Confirmed)
    
    App->>DB: COMMIT TRANSACTION
    
    Note over DB,TrgImm: Immutability Enforcement
    alt Attempted Alteration on Posted Row
        App->>DB: DELETE FROM ledger_entries WHERE id=:entry_id
        DB->>TrgImm: Execute enforce_posted_ledger_immutability()
        TrgImm-->>App: SQL EXCEPTION: Cannot update or delete ledger entry belonging to posted transaction
    end
```

### PostgreSQL Trigger Definitions (from Migration Baseline):
```sql
-- Balance Verification Trigger on UPDATE
CREATE TRIGGER trg_ledger_transaction_balance
BEFORE UPDATE ON ledger_transactions
FOR EACH ROW
EXECUTE FUNCTION check_ledger_transaction_balance();

-- Immutability Enforcement on UPDATE / DELETE
CREATE TRIGGER trg_ledger_entry_immutable
BEFORE UPDATE OR DELETE ON ledger_entries
FOR EACH ROW
EXECUTE FUNCTION enforce_posted_ledger_immutability();
```

---

## 4. Canonical Journal Entry Templates

### 4.1 Template 1: Consultation Booking Settled (Escrow Deposit)
**Trigger:** Client settles payment for a therapy booking scheduled in the future.
- **Business Meaning:** Money is received by PsychHub, but the service has not been delivered yet. It is held in liability escrow.
- **Entries:**
  | Account Code | Account Name | Entry Type | Amount (KES) |
  |:---:|:---|:---:|:---:|
  | `1000` | Cash & Payment Clearing | **Debit** | 3,000.00 |
  | `2100` | Customer Unearned Revenue / Escrow | **Credit** | 3,000.00 |

### 4.2 Template 2: Consultation Session Completed (Revenue & Liability Recognition)
**Trigger:** Group D confirms the 50-minute clinical session has taken place.
- **Business Meaning:** Escrow liability is released. PsychHub earns its 10% commission (KES 300), and creates an obligation to pay the therapist (KES 2,700).
- **Entries:**
  | Account Code | Account Name | Entry Type | Amount (KES) |
  |:---:|:---|:---:|:---:|
  | `2100` | Customer Unearned Revenue / Escrow | **Debit** | 3,000.00 |
  | `2000` | Accounts Payable - Professionals | **Credit** | 2,700.00 |
  | `4000` | Platform Commission Revenue | **Credit** | 300.00 |

### 4.3 Template 3: Professional Subscription Payment Settled
**Trigger:** Therapist settles monthly `standard_pro` subscription (KES 5,000).
- **Business Meaning:** Direct SaaS subscription revenue earned by the platform.
- **Entries:**
  | Account Code | Account Name | Entry Type | Amount (KES) |
  |:---:|:---|:---:|:---:|
  | `1000` | Cash & Payment Clearing | **Debit** | 5,000.00 |
  | `4100` | Subscription Revenue | **Credit** | 5,000.00 |

### 4.4 Template 4: Professional Payout Disbursement via M-Pesa B2C
**Trigger:** Payout batch PO-202611-01 disburses KES 25,000 to a therapist.
- **Business Meaning:** Liquidation of accrued professional payable via cash transfer.
- **Entries:**
  | Account Code | Account Name | Entry Type | Amount (KES) |
  |:---:|:---|:---:|:---:|
  | `2000` | Accounts Payable - Professionals | **Debit** | 25,000.00 |
  | `1000` | Cash & Payment Clearing | **Credit** | 25,000.00 |

### 4.5 Template 5: Booking Cancellation with Full Customer Refund
**Trigger:** Client cancels appointment >24 hours prior to scheduled start.
- **Business Meaning:** Unearned escrow balance is returned to the client's wallet.
- **Entries:**
  | Account Code | Account Name | Entry Type | Amount (KES) |
  |:---:|:---|:---:|:---:|
  | `2100` | Customer Unearned Revenue / Escrow | **Debit** | 3,000.00 |
  | `1000` | Cash & Payment Clearing | **Credit** | 3,000.00 |

### 4.6 Template 6: Post-Delivery Clinical Dispute Compensation
**Trigger:** Clinical audit approves patient dispute for a completed session.
- **Business Meaning:** Platform reimburses the client as an operational dispute expense without clawing back provider earnings, or recording a loss.
- **Entries:**
  | Account Code | Account Name | Entry Type | Amount (KES) |
  |:---:|:---|:---:|:---:|
  | `5100` | Refunds & Adjustments Expense | **Debit** | 3,000.00 |
  | `1000` | Cash & Payment Clearing | **Credit** | 3,000.00 |

---

## 5. Reversals & Voiding Protocol

Because posted entries cannot be deleted, erroneous or voided transactions are handled using **Full Accounting Reversals**:

1. A new `LedgerTransaction` is created with:
   - `transaction_type = 'reversal'`
   - `description = "Reversal of Transaction REF-10293"`
2. Reversal entries are generated by flipping the polarities of the original entries:
   - Original Debits become Credits.
   - Original Credits become Debits.
3. The new transaction is posted (`is_posted = True`).
4. The original transaction is updated with:
   - `voided_at = clock_timestamp()`
   - `voided_by_transaction_id = reversal_transaction.id`

---

## 6. Multi-Currency Ledger Invariants

While the primary operating currency is **KES**, the ledger schema supports multi-currency operations:
1. **Single-Currency Transaction Invariant**: All entries within a single `LedgerTransaction` must share the **exact same ISO currency code** (`currency`). Cross-currency transactions within a single journal entry are prohibited.
2. **Currency Clearing**: Multi-currency conversions (e.g. USD card payment settled to KES bank) must be routed through dedicated currency exchange clearing accounts with explicit foreign exchange gain/loss booking.
