# BE-WS10: Financial Obligation & Payment Allocation Model

**Document Identifier:** `PSYCHHUB-P6-WS10-OBLIG-ALLOC-01`  
**Workstream:** BE-WS10 (Payments & Transaction Processing)  
**Governing Group:** Group E (Financial Architecture & Payment Engineering)  
**Target Repository Path:** `docs/specifications/phase6/group_e/financial_obligation_and_allocation_model.md`  
**Phase 5 Model Reference:** `psychhub_db.models.payments.FinancialObligation`, `psychhub_db.models.payments.PaymentAllocation`  
**Constraint Reference:** `ck_financial_obligations_ck_obligation_positive_amount`, `ck_financial_obligations_ck_obligation_paid_non_negative`, `ck_payment_allocations_ck_alloc_positive_amount`  
**Wave 1 Compliance:** Specification Only — Data Integrity & Mathematical Balancing  

---

## 1. Domain Purpose & Conceptual Foundation

In PsychHub, an obligation represents a **verified financial liability** incurred by a debtor user for a platform service or product (such as a 50-minute clinical psychology consultation, a 6-week cognitive behavioral therapy programme, or an annual professional membership renewal).

The **Allocation Engine** serves as the mathematical and legal bridge between:
1. The **Payment Domain** (raw incoming money credited to PsychHub's merchant accounts).
2. The **Obligation Domain** (legally enforceable liabilities owed by clients or professionals).
3. The **Entitlement Domain** (unlocked appointment slots, course access, active subscription privileges).

---

## 2. Entity-Relationship & Relational Architecture

The Phase 5 database models decouple payments from obligations using an explicit bridge entity: `payment_allocations`.

```
┌─────────────────────────────────┐                 ┌──────────────────────────────────┐
│             PAYMENT             │                 │       FINANCIAL OBLIGATION       │
├─────────────────────────────────┤                 ├──────────────────────────────────┤
│ id: UUID (PK)                   │                 │ id: UUID (PK)                    │
│ payment_reference: String(64)   │                 │ debtor_user_id: UUID (FK)        │
│ payer_user_id: UUID (FK)        │                 │ obligation_type: String(32)      │
│ amount: Numeric(12, 2)          │                 │ target_type: String(32)          │
│ currency: String(3)             │                 │ target_id: UUID                  │
│ status: String(32)              │                 │ amount_due: Numeric(12, 2)       │
│ payment_purpose: String(32)     │                 │ amount_paid: Numeric(12, 2)      │
└────────────────┬────────────────┘                 │ status: String(32)               │
                 │ 1                                │ due_date: DateTime               │
                 │                                  └─────────────────┬────────────────┘
                 │ N                                                  │ 1
                 ▼                                                    │
┌──────────────────────────────────────────────────┐                  │
│                PAYMENT ALLOCATION                │                  │
├──────────────────────────────────────────────────┤                  │
│ id: UUID (PK)                                    │                  │
│ payment_id: UUID (FK -> payments.id)             │                  │
│ obligation_id: UUID (FK -> obligations.id)       │◄─────────────────┘ N
│ allocated_amount: Numeric(12, 2)                 │
│ currency: String(3)                              │
│ allocated_at: DateTime                           │
└──────────────────────────────────────────────────┘
```

### Relational Schema Invariants:
- `amount_due > 0`: An obligation cannot exist for zero or negative values.
- `amount_paid >= 0`: The cumulative paid balance can never be negative.
- `allocated_amount > 0`: An allocation must always transfer positive value.
- Mathematical Identity: For any obligation, $\text{amount\_paid} = \sum \text{allocated\_amount}$.
- Remaining Balance Formula: $\text{Balance Due} = \text{amount\_due} - \text{amount\_paid}$.

---

## 3. Financial Obligation Lifecycle

```mermaid
stateDiagram-v2
    [*] --> pending: Obligation Created (Booking / Enrolment Intent)
    
    pending --> partially_paid: Partial Payment Allocation (0 < amount_paid < amount_due)
    pending --> paid: Full Payment Allocation (amount_paid == amount_due)
    pending --> cancelled: Expired / Booking Cancelled / User Withdrew
    pending --> waived: Administrative / Scholarship Waiver
    
    partially_paid --> paid: Subsequent Payment Allocation (amount_paid == amount_due)
    partially_paid --> cancelled: Remaining Balance Forfeited / Refund Issued
    
    paid --> partially_paid: Approved Refund / Chargeback Reversal
    
    paid --> [*]
    cancelled --> [*]
    waived --> [*]
```

### 3.1 Status Descriptions (`ck_obligation_status`):
- `pending`: Obligation created; no money has been allocated.
- `partially_paid`: One or more payments have been allocated, but `amount_paid < amount_due`.
- `paid`: Total allocations equal or satisfy `amount_due`. Triggers the emission of the `payment.fulfilled` domain event.
- `cancelled`: Obligation expired prior to payment (e.g. reservation TTL exceeded 15 minutes) or cancelled by the user.
- `waived`: Formally waived by an authorized administrator (e.g., subsidized pro-bono healthcare or clinical hardship).

---

## 4. Allocation Topologies & Mathematical Handling

The architecture natively supports three core allocation topologies:

### 4.1 Topology 1: Standard 1:1 Mapping (Most Common)
A single payment cleanly satisfies a single obligation.
- *Example:* Client pays KES 3,000 for a single therapy booking session.
- **Payment Amount:** KES 3,000.00
- **Obligation Amount Due:** KES 3,000.00
- **Allocation Created:** KES 3,000.00
- **Result:** Obligation `status = 'paid'`, `amount_paid = 3000.00`. Fulfilment triggered.

### 4.2 Topology 2: 1:N Split Allocation (Basket / Multi-Obligation Checkout)
A single combined payment covers multiple distinct obligations.
- *Example:* Client pays KES 10,000 for a package containing a course enrolment (KES 6,000) and two follow-up consultation bookings (KES 2,000 each).
- **Payment Amount:** KES 10,000.00
- **Allocations Created:**
  1. Allocation A: KES 6,000.00 $\rightarrow$ Obligation 1 (`programme_enrolment`) $\rightarrow$ Marked `paid`.
  2. Allocation B: KES 2,000.00 $\rightarrow$ Obligation 2 (`booking_session_1`) $\rightarrow$ Marked `paid`.
  3. Allocation C: KES 2,000.00 $\rightarrow$ Obligation 3 (`booking_session_2`) $\rightarrow$ Marked `paid`.
- **Validation Constraint:** $\sum \text{allocated\_amount} \le \text{payment.amount}$.

### 4.3 Topology 3: N:1 Installment / Partial Payment Mapping
Multiple distinct payments accumulate to settle a single large obligation.
- *Example:* Client enrolls in an intensive 12-week clinical programme costing KES 12,000 with a two-part installment plan.
- **Obligation Amount Due:** KES 12,000.00
- **Payment 1:** KES 6,000.00
  - Allocation 1: KES 6,000.00 $\rightarrow$ Obligation `amount_paid = 6000.00`, `status = 'partially_paid'`.
- **Payment 2 (30 days later):** KES 6,000.00
  - Allocation 2: KES 6,000.00 $\rightarrow$ Obligation `amount_paid = 12000.00`, `status = 'paid'`.
- **Fulfilment:** Final entitlement unlock is evaluated per business rule (e.g. initial installment unlocks Weeks 1-6; final installment unlocks full completion certificate).

---

## 5. Edge Case Policies: Overpayments, Underpayments & TTL Expiry

### 5.1 Underpayments
- If a customer executes a manual Paybill transfer for an amount less than `amount_due` (e.g., transfers KES 1,800 for a KES 2,000 session):
  - Allocation is recorded for the exact amount received: KES 1,800.00.
  - Obligation transitions to `partially_paid`.
  - Notification dispatched to client: *"Partial payment received (KES 1,800 of KES 2,000). Remaining balance: KES 200.00."*
  - The booking slot remains reserved for a grace period (e.g. 30 minutes) before auto-release if balance is unpaid.

### 5.2 Overpayments
- If a customer sends an excess amount (e.g., transfers KES 3,500 for a KES 3,000 obligation):
  - Allocation 1: KES 3,000.00 allocated to satisfy the target obligation $\rightarrow$ Marked `paid`.
  - Excess Amount: KES 500.00 is **not** discarded or lost.
  - The remaining KES 500.00 is allocated to a newly synthesized `wallet_credit` obligation or held in `Customer Unearned Revenue / Escrow` (Account 2100) as unallocated client credit.
  - An administrative task alerts finance operations, and an SMS receipt informs the customer of their platform credit balance.

### 5.3 Stale / Expired Payment Arrival
- If a payment webhook arrives for an obligation that has already transitioned to `cancelled` due to TTL expiry:
  - The payment transitions to `completed` (because money was legitimately received from the mobile network).
  - Allocation cannot attach to a `cancelled` obligation.
  - The payment is flagged as `unallocated_payment`.
  - The allocation engine records a zero-sum clearing entry and prompts either:
    1. Automatic restoration of the booking (if slot is still vacant).
    2. Automatic refund generation via M-Pesa B2C.

---

## 6. Fulfilment Signaling Standard

When an allocation updates an obligation to `status = 'paid'`, the allocation service immediately publishes a CloudEvents-compliant domain event to the internal event bus.

### Event Schema: `payment.fulfilled`
```json
{
  "specversion": "1.0",
  "id": "evt_9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
  "source": "/psychhub/payments/allocation-engine",
  "type": "payment.fulfilled",
  "time": "2026-11-10T18:35:00Z",
  "datacontenttype": "application/json",
  "data": {
    "payment_id": "b3e0c0d8-1111-4a2e-9c76-5d7d965e3b52",
    "obligation_id": "c8f2a1b9-2222-4a2e-9c76-5d7d965e3b53",
    "payer_user_id": "a1b2c3d4-e5f6-7a8b-9c0d-1e2f3a4b5c6d",
    "debtor_user_id": "a1b2c3d4-e5f6-7a8b-9c0d-1e2f3a4b5c6d",
    "obligation_type": "programme_enrolment",
    "target_type": "programme",
    "target_id": "f47ac10b-58cc-4372-a567-0e02b2c3d479",
    "amount_settled": 5000.00,
    "currency": "KES",
    "settled_at": "2026-11-10T18:35:00Z"
  }
}
```

### Consumer Guarantees:
- **Group C (Programmes)**: Consumes `payment.fulfilled` with `target_type='programme'`. Activates enrolment record, sets `enrolment.status = 'ACTIVE'`, and grants access to learning modules.
- **Group D (Bookings)**: Consumes `payment.fulfilled` with `target_type='booking'`. Confirms appointment slot, sets `booking.status = 'CONFIRMED'`, and sends calendar invites.
- **Group F (Notifications)**: Consumes event to dispatch instant SMS and Email payment receipts.
