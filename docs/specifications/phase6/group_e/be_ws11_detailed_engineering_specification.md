# BE-WS11: Subscriptions, Commissions, General Ledger & Payouts Detailed Engineering Specification

**Document Identifier:** `PSYCHHUB-P6-WS11-ENG-SPEC-v1.0`  
**Author:** Group E Financial Architecture & Backend Engineering Team  
**Governing Group:** Group E (Payments, Subscriptions, Ledger & Payouts)  
**Central Architectural Authority:** Agent 00 (Backend Lead / Chief Architect)  
**Target Repository Path:** `docs/specifications/phase6/group_e/be_ws11_detailed_engineering_specification.md`  
**Timestamp:** 2026-11-10T18:40:00Z  
**Integrity Mode:** Development (Authoritative Engineering Specification)  
**Phase 5 Model Baseline:** `psychhub_db.models.payments` & `psychhub_db.models.finance`  
**Wave 1 Compliance:** Specification Only — Strict Schema Preservation, Balanced Double-Entry Accounting  

---

## 1. Executive Summary & Architectural Scope

### 1.1 Mission
This engineering specification defines the definitive architectural standards, mathematical formulations, operational workflows, and transactional controls for **BE-WS11: Subscriptions, Commissions, Ledger & Payouts** within the PsychHub digital mental health platform.

BE-WS11 manages the post-payment financial lifecycle of PsychHub. It is responsible for:
1. **Professional Membership Subscriptions**: Tiered subscription entitlement, automated recurring billing periods, dunning schedules, and grace period lifecycles.
2. **Invoice Synthesis**: Dynamic generation and distribution of billing invoices and tax receipts without adding unapproved tables or modifying the Phase 5 database schema.
3. **Platform Commission Calculation**: Deterministic calculation of platform service fees on completed consultations and educational programmes based on configurable tiered rules.
4. **Processing-Fee Treatment & Net Professional Earnings**: Mathematical apportionment of payment gateway fees and calculation of net earnings owed to mental health professionals.
5. **Double-Entry General Ledger Integration**: Immutable, balanced double-entry bookkeeping across 8 canonical accounts enforcing zero-sum invariants and transactional integrity.
6. **Professional Payouts & Disbursement Batches**: Automated aggregation of accrued professional earnings, enforcement of minimum payout thresholds, multi-tier approval controls, and Safaricom M-Pesa B2C batch execution.
7. **Reconciliation & Financial Auditing**: Continuous three-way matching between payment gateway statements, internal settlement records, and General Ledger journal balances.

---

## 2. Professional Subscription Management Engine

### 2.1 Tiered Subscription Plans
In accordance with the Phase 5 database seeds (`c:\Users\Ledisha\Desktop\PsychHub\database\src\psychhub_db\seeds\run_seeds.py`), PsychHub provides three professional membership tiers:

| Plan Code | Display Name | Billing Interval | Price (KES) | Seeded Capabilities & Platform Entitlements |
|:---|:---|:---:|:---:|:---|
| `basic_pro` | Professional Basic | Monthly | 2,500.00 | Professional directory listing, direct client booking management, publication of up to 2 educational programmes. Standard 10% session commission. |
| `standard_pro`| Professional Standard| Monthly | 5,000.00 | Directory listing, booking management, unlimited educational programmes, integrated telehealth video sessions, patient psychoeducation resource sharing. |
| `premium_pro` | Professional Premium | Monthly | 9,000.00 | All Standard features, priority placement in search results, dedicated practice manager dashboard, and discounted platform commission (7.00% on sessions). |

*Commercial Note:* The Phase 3 proposal contemplated a flat KES 1,000/month or KES 10,000/annual plan. This discrepancy is formalized in the Commercial Discrepancy Register (`DISC-01` and `DISC-02`) for Product Owner/Finance resolution.

### 2.2 Subscription Status Lifecycle
The `professional_subscriptions` entity tracks subscription state under PostgreSQL check constraint `ck_subscription_status`:

```mermaid
stateDiagram-v2
    [*] --> active: Initial Subscription Payment Settled
    
    active --> active: Monthly Renewal Settled (current_period_end += 1 month)
    active --> past_due: Renewal Payment Failed (Grace Period Begins - 7 Days)
    active --> cancelled: User Cancels Auto-Renewal (cancel_at_period_end = True)
    
    past_due --> active: Retry Payment Settled within Grace Period
    past_due --> expired: Grace Period Elapsed without Settlement (Entitlements Revoked)
    
    cancelled --> expired: Current Period End Reached
    expired --> active: Resubscription / Re-activation Payment
    
    expired --> [*]
```

#### Status Descriptions:
- `active`: The professional is in good financial standing. All directory features, booking slots, and telehealth tools are accessible.
- `past_due`: A scheduled recurring payment failed. The subscription enters a **7-day grace period**. The professional receives reminder notifications; platform access is maintained, but new programme creation is temporarily frozen.
- `cancelled`: The professional opted out of automatic renewal. The subscription remains functional until `current_period_end`, at which point it automatically transitions to `expired`.
- `expired`: Billing attempts failed through the end of the grace period or renewal was cancelled. The professional's public listing is de-indexed, and new patient bookings are blocked.

### 2.3 Recurring Billing & Dunning Workflow
1. **Renewal Obligation Generation**: 3 days prior to `current_period_end`, the subscription worker generates a `FinancialObligation` with `obligation_type='subscription_payment'`, `target_type='subscription'`, and `due_date = current_period_end`.
2. **Payment Dispatch**: On `current_period_end`, an M-Pesa STK Push is initiated to the professional's registered phone number.
3. **Dunning Schedule**:
   - Day 0: Initial payment initiation. If failed, status transitions to `past_due`. Email & SMS alert dispatched.
   - Day 2: Dunning Retry #1 (Automated STK push at 10:00 AM EAT).
   - Day 5: Dunning Retry #2 (Automated STK push at 02:00 PM EAT).
   - Day 7: Final warning notification. If unpaid at 23:59 EAT, subscription transitions to `expired`.

### 2.4 Invoice Synthesis Without Schema Alterations
*Mandatory Wave 1 Constraint:* The database contains no `invoices` table. Altering schemas or creating migrations is strictly prohibited.

To satisfy commercial and tax reporting requirements without violating Wave 1 restrictions, PsychHub implements an **On-Demand Invoice Synthesis Architecture**:
- An invoice is treated as a **deterministic view** generated dynamically by joining:
  1. `financial_obligations`: Billed party (`debtor_user_id`), service description, `amount_due`, `due_date`.
  2. `payments`: Payment gateway reference, date settled, method of payment.
  3. `payment_allocations`: Allocation breakdown across obligations.
- **Invoice Reference Algorithm**:
  $$\text{InvoiceNumber} = \text{"INV-" } + \text{obligation.created\_at.strftime("\%Y\%m") } + \text{"-" } + \text{obligation.id.hex[:8].upper()}$$
- **PDF Generation & Storage**: An asynchronous worker renders an official PDF document conforming to Kenya Revenue Authority (KRA) eTIMS formatting standards, writing the resulting file to private S3/R2 storage with a signed URL served via `GET /api/v1/subscriptions/{id}/invoices/{obligation_id}`.

---

## 3. Platform Commission Calculation Engine

### 3.1 Commission Architecture & Formulae
When a client consultation session or educational course is fulfilled, PsychHub earns a platform service commission. The calculation is governed by active records in `commission_rules`.

#### Canonical Seeded Rates:
- `standard_session_commission`: **10.00%** on client 1-on-1 therapy bookings (`target_type='session'`).
- `standard_programme_commission`: **15.00%** on educational programmes (`target_type='programme'`).
- `premium_session_commission`: **7.00%** discounted session rate for professionals holding an active `premium_pro` subscription.

#### Commission Formula:
$$\text{platform\_commission} = \text{Round}_{2}\left(\text{gross\_amount} \times \frac{\text{percentage\_rate}}{100}\right) + \text{fixed\_fee}$$

- Standard Session Example (KES 3,000 Consultation):
  $$\text{Commission} = 3000.00 \times 0.10 = \text{KES } 300.00$$
- Premium Tier Session Example (KES 3,000 Consultation with `premium_pro`):
  $$\text{Commission} = 3000.00 \times 0.07 = \text{KES } 210.00$$
- Programme Sale Example (KES 8,000 Course):
  $$\text{Commission} = 8000.00 \times 0.15 = \text{KES } 1,200.00$$

### 3.2 Processing-Fee Treatment & Net Earning Calculation
A critical financial policy decision is whether payment gateway fees (e.g. Safaricom M-Pesa transaction costs) are absorbed by the platform or deducted from the professional's payout.

#### Database-Enforced Mathematical Invariant:
The Phase 5 database enforces row-level mathematical consistency via PostgreSQL check constraint `ck_earning_net_calculation`:
$$\text{net\_earning} = \text{gross\_amount} - \text{platform\_commission} - \text{processing\_fee}$$

Where:
- `gross_amount > 0` (`ck_earning_positive_gross`)
- `platform_commission >= 0` (`ck_earning_commission_non_negative`)
- `processing_fee >= 0` (`ck_earning_fee_non_negative`)

#### Dual Commercial Policy Options (Parameterizable for PO/Finance Sign-off):
1. **Option A (Platform Absorbs Processing Fees - Recommended)**:
   - To keep pricing transparent for mental health practitioners, PsychHub absorbs payment gateway fees.
   - For an earning record: `processing_fee` is recorded as `0.00` in `professional_earnings`.
   - The platform books actual gateway fees directly to General Ledger Account `5000 Payment Gateway Processing Fees`.
   - Net Earning Calculation: $\text{net\_earning} = \text{gross\_amount} - \text{platform\_commission}$.
2. **Option B (Professional Incurs Processing Fees)**:
   - Actual M-Pesa tariff (e.g., KES 23.00 on a KES 1,500 transaction) is populated into `processing_fee`.
   - Net earning is reduced accordingly: $\text{net\_earning} = 1500.00 - 150.00 - 23.00 = \text{KES } 1,327.00$.

*Formalization:* This decision is registered as `DEC-COMM-03` in the Unresolved Decision Register. The calculation service abstracts this via an operational configuration flag: `FINANCE_ABSORB_GATEWAY_FEES: bool = True`.

---

## 4. Double-Entry General Ledger Integration

PsychHub implements strict double-entry accrual accounting to ensure mathematical traceability across all financial operations. Every movement of value is recorded as a balanced `LedgerTransaction` containing two or more `LedgerEntry` line items.

### 4.1 Canonical Chart of Accounts (COA)
In accordance with `run_seeds.py`, PsychHub maintains 8 fundamental accounts:

| Code | Account Name | Type | Normal Balance | Purpose |
|:---:|:---|:---:|:---:|:---|
| **1000** | Cash & Payment Clearing (M-Pesa/Bank) | Asset | Debit | Liquid funds deposited by payment gateways or holding clearing balances. |
| **1100** | Accounts Receivable - Clients | Asset | Debit | Outstanding client financial obligations pending settlement. |
| **2000** | Accounts Payable - Professionals | Liability | Credit | Accrued net earnings owed to mental health professionals pending disbursement. |
| **2100** | Customer Unearned Revenue / Escrow | Liability | Credit | Advance customer payments held in escrow prior to clinical service delivery. |
| **4000** | Platform Commission Revenue | Revenue | Credit | Earned platform transaction commissions (10%, 15%, 7%). |
| **4100** | Subscription Revenue | Revenue | Credit | Earned monthly and annual professional membership subscription revenue. |
| **5000** | Payment Gateway Processing Fees | Expense | Debit | Third-party transaction charges levied by Safaricom or bank gateways. |
| **5100** | Refunds & Adjustments Expense | Expense | Debit | Operational chargebacks, clinical dispute compensations, and write-offs. |

### 4.2 Database Triggers & Invariant Enforcement
1. **Zero-Sum Transaction Balance Trigger (`trg_ledger_transaction_balance`)**:
   - Executes `BEFORE UPDATE ON ledger_transactions`.
   - When a transaction transitions to `is_posted = True`, the trigger executes `check_ledger_transaction_balance()`.
   - Invariants Enforced:
     - Minimum entry count: $\text{COUNT(entries)} \ge 2$.
     - Balance check: $\sum \text{Debits} = \sum \text{Credits}$ ($|\sum \text{Debits} - \sum \text{Credits}| < 0.001$).
     - Sets `posted_at = clock_timestamp()` automatically.
2. **Posted Entry Immutability Trigger (`trg_ledger_entry_immutable`)**:
   - Executes `BEFORE UPDATE OR DELETE ON ledger_entries`.
   - If parent transaction has `is_posted = True`, any attempt to alter or delete the line item raises an immediate SQL exception: `Cannot update or delete ledger entry belonging to posted transaction`.

### 4.3 Standard Transaction Templates

#### Template 1: Customer Consultation Payment Settled (Escrow Deposit)
When a client pays KES 3,000 for a future therapy session:
- **Debit:** `1000 Cash & Payment Clearing` — **KES 3,000.00**
- **Credit:** `2100 Customer Unearned Revenue / Escrow` — **KES 3,000.00**
- *Narrative:* Advance booking payment held in escrow pending session completion.

#### Template 2: Consultation Session Completed (Revenue & Liability Recognition)
When the session is conducted and marked complete by Group D:
- **Debit:** `2100 Customer Unearned Revenue / Escrow` — **KES 3,000.00**
- **Credit:** `2000 Accounts Payable - Professionals` (Net Earning) — **KES 2,700.00**
- **Credit:** `4000 Platform Commission Revenue` (10% Commission) — **KES 300.00**
- *Narrative:* Release of escrow funds; recognition of professional liability and platform revenue.

#### Template 3: Professional Subscription Payment Settled
When a professional pays their monthly KES 5,000 `standard_pro` subscription fee:
- **Debit:** `1000 Cash & Payment Clearing` — **KES 5,000.00**
- **Credit:** `4100 Subscription Revenue` — **KES 5,000.00**
- *Narrative:* Monthly subscription fee settlement.

#### Template 4: Professional Payout Disbursed via M-Pesa B2C
When a payout batch disburses KES 15,000 in accumulated earnings to a therapist:
- **Debit:** `2000 Accounts Payable - Professionals` — **KES 15,000.00**
- **Credit:** `1000 Cash & Payment Clearing` — **KES 15,000.00**
- *Narrative:* Liquidation of professional payable balance via Safaricom B2C disbursement.

#### Template 5: Full Session Refund Prior to Delivery
When a booking is cancelled with full refund under clinic policy:
- **Debit:** `2100 Customer Unearned Revenue / Escrow` — **KES 3,000.00**
- **Credit:** `1000 Cash & Payment Clearing` — **KES 3,000.00**
- *Narrative:* Reversal of unearned escrow funds back to client wallet.

---

## 5. Professional Earnings & Payout Batches

### 5.1 Professional Earnings Lifecycle
Earnings are recorded in `professional_earnings` and linked strictly 1:1 to a settled `PaymentAllocation` (`uq_professional_earnings_allocation_id`):

```mermaid
stateDiagram-v2
    [*] --> accrued: Allocation Settled / Session Scheduled
    accrued --> available: Session Completed & Verified by Group D
    available --> in_payout: Included in Generated Payout Batch
    in_payout --> paid_out: M-Pesa B2C Disbursement Succeeded
    in_payout --> available: Disbursement Failed (Returned to Pool)
    accrued --> reversed: Session Cancelled / Client Refunded
    available --> reversed: Post-Completion Dispute Approved
    
    paid_out --> [*]
    reversed --> [*]
```

#### Status Enums (`ck_earning_status`):
- `accrued`: Earning calculated upon payment allocation, but held in escrow until clinical delivery.
- `available`: Service delivered; earning unlocked for inclusion in the next payout batch.
- `in_payout`: Locked in an active, scheduled payout batch.
- `paid_out`: Transferred to professional's mobile money wallet via B2C; marked final.
- `reversed`: Cancelled or clawed back due to refund or administrative adjustment.

### 5.2 Payout Thresholds & Validation Constraints
1. **Minimum Payout Constraint (`ck_payout_minimum_amount`)**:
   PostgreSQL enforces that every payout batch must meet or exceed KES 1,000.00:
   $$\text{payouts.total\_amount} \ge 1000.00$$
   Any batch compiled with `total_amount < 1000.00` is rejected by the database engine.
2. **Single Payout Inclusion Invariant (`uq_payout_items_earning_id`)**:
   A unique constraint on `payout_items.earning_id` guarantees that an earning item can belong to at most one payout batch, eliminating duplicate disbursement risks.

### 5.3 Maker-Checker Payout Approval Workflow
To prevent unauthorized or fraudulent capital outflows, disbursements exceeding operational thresholds mandate a **Maker-Checker Protocol**:

```mermaid
sequenceDiagram
    autonumber
    actor Maker as Finance Analyst (Maker)
    participant Engine as Payout Batch Engine
    participant DB as PostgreSQL (payouts domain)
    actor Checker as Finance Controller (Checker)
    participant B2C as Safaricom B2C Gateway
    participant GL as General Ledger Engine

    Maker->>Engine: POST /api/v1/payouts/batches/generate (Cutoff Date)
    Engine->>DB: Query available earnings (status='available', sum >= 1000)
    Engine->>DB: INSERT INTO payouts (status='scheduled', total_amount)
    Engine->>DB: INSERT INTO payout_items (payout_id, earning_id, amount)
    Engine->>DB: UPDATE professional_earnings SET status='in_payout'
    Engine-->>Maker: Batch Created (Ref: PO-202611-001, KES 250,000)
    
    Note over Maker,Checker: Maker-Checker Segregation of Duties
    Maker->>Checker: Request Approval for Batch PO-202611-001
    Checker->>Engine: POST /api/v1/payouts/batches/{id}/approve (Biometric / MFA Auth)
    
    Engine->>DB: UPDATE payouts SET status='processing'
    Engine->>B2C: Dispatch Batch to Safaricom B2C API
    B2C-->>Engine: HTTP 200 Acknowledgment (ConversationID)
    
    Note over B2C,Engine: Asynchronous Disbursement Callbacks
    B2C->>Engine: POST /api/v1/payments/callbacks/mpesa/b2c/result (ResultCode: 0)
    Engine->>DB: UPDATE payouts SET status='completed', completed_at=NOW()
    Engine->>DB: UPDATE professional_earnings SET status='paid_out'
    Engine->>GL: Post Journal Entry: Dr 2000 AP Professionals, Cr 1000 Cash Clearing
```

---

## 6. Daily & Monthly Reconciliation Architecture

### 6.1 Three-Way Automated Matching Standard
Reconciliation operates continuously to detect discrepancies between external mobile money accounts and internal ledger balances.

```
┌─────────────────────────────────┐        ┌──────────────────────────────────┐
│      SAFARICOM STATEMENT        │        │   PSYCHHUB TRANSACTION STORE     │
│   (M-Pesa API Statement / SFTP) │        │  (`payments` & `payouts` tables) │
└────────────────┬────────────────┘        └─────────────────┬────────────────┘
                 │                                           │
                 │ Record-by-Record Match (Receipt Number)   │
                 ▼                                           ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                          THREE-WAY MATCHING ENGINE                          │
│   - Validates External M-Pesa Receipt == Internal payment_reference         │
│   - Validates Provider TransAmount == Internal payments.amount              │
│   - Validates Sum(Payments) == Sum(Ledger Account 1000 Debits)              │
└──────────────────────────────────────┬──────────────────────────────────────┘
                                       │
                                       ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                       GENERAL LEDGER CLEARING ACCOUNT                       │
│                   (Account 1000 Cash & Payment Clearing)                    │
│   - Must Balance to Actual Bank / Paybill Settlement Float Balance          │
└─────────────────────────────────────────────────────────────────────────────┘
```

### 6.2 Variance Classification & Resolution Protocols
Every reconciliation run records its findings in `reconciliation_records` (`ck_recon_status`):
- `balanced`: Discrepancy is zero ($|\text{expected\_total} - \text{actual\_total}| = 0$).
- `pending_review`: Run completed; minor variances detected awaiting staff audit.
- `discrepancy_found`: Variance exceeds automated threshold ($\ge \text{KES } 100.00$) or unmapped transactions identified.
- `resolved`: Investigated by finance staff, corrective journal entries posted, and variance signed off.

---

## 7. Operational Auditability & Sensitive Data Controls

1. **Redaction Compliance**: Financial logs and invoices must redact clinical diagnoses, psychotherapy notes, and sensitive therapy categorizations. All payment descriptions must use generalized terms: `"Psychological Consultation"`, `"Wellbeing Assessment"`, or `"Educational Programme"`.
2. **Immutable Audit Logs**: All state transitions on earnings, payouts, subscriptions, and ledger entries emit immutable audit events to the centralized system audit log.
3. **Double-Entry Balance Verification Script**: A daily background health probe asserts:
   $$\sum_{e \in \text{ledger\_entries}} \text{debits} - \sum_{e \in \text{ledger\_entries}} \text{credits} = 0.00$$
   Any nonzero variance triggers an immediate P1 alert to Chief Architect and Finance Lead.
