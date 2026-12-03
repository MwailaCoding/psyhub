# BE-WS11: Professional Earnings & Payout Lifecycle Specification

**Document Identifier:** `PSYCHHUB-P6-WS11-LIFECYCLE-PAYOUT-01`  
**Workstream:** BE-WS11 (Subscriptions, Commissions & Payouts)  
**Governing Group:** Group E (Financial Architecture & Payment Engineering)  
**Target Repository Path:** `docs/specifications/phase6/group_e/professional_earnings_and_payout_lifecycle.md`  
**Phase 5 Model Reference:** `psychhub_db.models.finance.Payout`, `psychhub_db.models.finance.PayoutItem`, `psychhub_db.models.payments.ProfessionalEarning`  
**Constraint Reference:** `ck_payouts_ck_payout_minimum_amount`, `ck_payouts_ck_payout_status`, `uq_payout_items_earning_id`  
**Wave 1 Compliance:** Specification Only — Dual-Control Maker-Checker Architecture  

---

## 1. Domain Scope & Legal Fiduciary Responsibilities

PsychHub acts as a commercial collection agent for mental health practitioners operating on its platform. Fiduciary regulations mandate that:
1. Practitioner funds must be strictly segregated from platform operating capital.
2. Disbursements must execute on a dependable, predictable schedule.
3. Every outgoing shilling must trace to an immutable audit record and an underlying completed clinical service.
4. Disbursements are subject to dual authorization (Maker-Checker) to eliminate single-operator fraud.

---

## 2. Professional Earning Lifecycle State Machine

Professional earnings transition through a five-stage lifecycle:

```mermaid
stateDiagram-v2
    [*] --> accrued: Allocation Settled (Session / Programme Booked)
    
    accrued --> available: Service Delivered (Session Complete in Group D)
    accrued --> reversed: Client Cancellation / Pre-Delivery Refund
    
    available --> in_payout: Locked in Scheduled Payout Batch
    available --> reversed: Post-Delivery Clinical Dispute Resolution
    
    in_payout --> paid_out: M-Pesa B2C Disbursement Succeeded (ResultCode 0)
    in_payout --> available: Disbursement Failed (Provider Limit / Network Rejection)
    
    paid_out --> [*]
    reversed --> [*]
```

### State Definitions (`ck_earning_status`):
- `accrued`: Earning calculated and recorded upon customer checkout. Held in escrow; cannot be paid out.
- `available`: Group D or Group C confirms delivery. Funds unlocked for inclusion in the next payout batch.
- `in_payout`: Aggregated into a `payouts` batch record. Locked against inclusion in any other batch (`uq_payout_items_earning_id`).
- `paid_out`: Safaricom confirms funds deposited into professional's mobile money account. Final terminal state.
- `reversed`: Cancelled due to appointment cancellation or clinical dispute.

---

## 3. Payout Batch State Machine & Workflow

Disbursements are governed by the `payouts` entity under constraint `ck_payout_status`:

```mermaid
stateDiagram-v2
    [*] --> scheduled: Batch Generated (Total Amount >= KES 1,000.00)
    
    scheduled --> processing: Approved by Finance Controller & Dispatched to B2C
    scheduled --> cancelled: Cancelled / Rejected by Finance Controller
    
    processing --> completed: Provider B2C Webhook Confirms Success (ResultCode 0)
    processing --> failed: Provider B2C Terminal Error (Invalid MSISDN / System Rejection)
    
    failed --> scheduled: Re-queued after Correcting Phone Number
    
    completed --> [*]
    cancelled --> [*]
```

### Transition Specifications:
| Current State | Target State | Trigger | Preconditions & Database Invariants | Postconditions & Ledger Impacts |
|:---|:---|:---|:---|:---|
| `[*] (None)` | `scheduled` | Automated batch generation worker (Daily/Weekly) | Eligible professional has $\sum \text{available\_earnings} \ge 1000.00$ KES (`ck_payout_minimum_amount`) | `payouts` and `payout_items` inserted. Earnings marked `in_payout`. |
| `scheduled` | `processing` | Checker approval (`POST /payouts/{id}/approve`) | Authorized `finance_manager` token; maker cannot approve own batch | Dispatch payload sent to Safaricom B2C API; provider transaction ID stored. |
| `scheduled` | `cancelled` | Rejection by Checker | Discrepancy detected or suspected fraud | Earnings unlocked back to `available`; `payouts.status = 'cancelled'`. |
| `processing` | `completed` | Safaricom B2C Callback with `ResultCode: 0` | Valid signature & IP whitelist | `payouts.status = 'completed'`, `completed_at = NOW()`; earnings `paid_out`; Ledger Dr 2000, Cr 1000. |
| `processing` | `failed` | Safaricom B2C Callback with `ResultCode != 0` | Gateway error code (e.g. subscriber unregistered) | `payouts.status = 'failed'`, `failure_reason` recorded; alert sent to finance operations. |

---

## 4. End-to-End Maker-Checker Payout Flow

To satisfy internal financial controls, payout execution is strictly decoupled between **Batch Compilation (Maker)** and **Batch Authorization (Checker)**:

```mermaid
sequenceDiagram
    autonumber
    actor Maker as Finance Analyst (Maker)
    participant Worker as Payout Batch Engine
    participant DB as PostgreSQL
    actor Checker as Finance Controller (Checker)
    participant B2C as Safaricom Daraja B2C
    participant Ledger as General Ledger Engine
    participant Notif as Notifications Engine (Group F)

    Maker->>Worker: POST /api/v1/payouts/batches/compile {cutoff_date}
    Worker->>DB: SELECT professional_profile_id, SUM(net_earning) FROM professional_earnings WHERE status='available' GROUP BY professional_profile_id HAVING SUM(net_earning) >= 1000.00
    Worker->>DB: INSERT INTO payouts (payout_reference, professional_profile_id, total_amount, status='scheduled')
    Worker->>DB: INSERT INTO payout_items (payout_id, earning_id, amount)
    Worker->>DB: UPDATE professional_earnings SET status='in_payout'
    Worker-->>Maker: Batch PO-202611-001 Compiled (45 Therapists, Total KES 450,000)

    Note over Maker,Checker: Maker-Checker Segregation (Different User Required)
    Checker->>Worker: POST /api/v1/payouts/batches/PO-202611-001/approve (MFA Auth)
    Worker->>Worker: Assert checker_id != maker_id
    Worker->>DB: UPDATE payouts SET status='processing'
    
    Worker->>B2C: POST /mpesa/b2c/v1/paymentrequest (Batch Items)
    B2C-->>Worker: HTTP 200 {ConversationID: "AG_20261110_001", ResponseCode: "0"}
    
    Note over B2C,Worker: Asynchronous Settlement Callback
    B2C->>Worker: POST /callbacks/mpesa/b2c/result {ResultCode: 0, TransactionID: "QKL98234"}
    Worker->>DB: UPDATE payouts SET status='completed', completed_at=NOW()
    Worker->>DB: UPDATE professional_earnings SET status='paid_out'
    Worker->>Ledger: Post Journal: Dr 2000 (AP Professionals), Cr 1000 (Cash Clearing)
    Worker->>Notif: Dispatch SMS to Professional: "KES 15,000 deposited to M-Pesa"
```

---

## 5. Thresholds & Anti-Fraud Boundary Safeguards

1. **Hard KES 1,000 Minimum Floor**:
   PostgreSQL enforces `CheckConstraint("total_amount >= 1000.00", name="ck_payout_minimum_amount")`. If a professional's accumulated balance is KES 999.99, no payout batch can be generated. The balance rolls over to the subsequent cycle.
2. **Maximum Single Disbursement Cap**:
   Per Safaricom regulatory limits, single B2C mobile money transactions are capped at **KES 250,000.00** per transaction and **KES 500,000.00** per day. Payouts exceeding KES 250,000 must be split into multiple items or routed to direct bank EFT.
3. **Cooling-Off Period for New Bank/Phone Changes**:
   If a professional updates their payout phone number or bank details, automated payouts are frozen for **48 hours** (`payout_hold = True`), requiring manual security verification by Group B/F to defeat SIM-swap account takeover fraud.

---

## 6. Negative Balances & Debt Recovery Protocol

In rare scenarios where a post-payout clinical dispute results in a patient refund:
1. The professional's earning cannot be reversed from `paid_out` (cash is already disbursed).
2. A **Compensating Debt Obligation** is created against the professional's profile: `FinancialObligation(debtor_user_id=prof_user_id, obligation_type='refund_clawback', amount_due=refund_amount)`.
3. The next payout generation script automatically intercepts subsequent earnings and offsets them against the outstanding debt obligation before scheduling net disbursements.
