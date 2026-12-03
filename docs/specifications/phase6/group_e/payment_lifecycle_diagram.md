# BE-WS10: Payment Lifecycle & State Architecture Specification

**Document Identifier:** `PSYCHHUB-P6-WS10-DIAG-01`  
**Workstream:** BE-WS10 (Payments & Transaction Processing)  
**Governing Group:** Group E (Financial Architecture & Payment Engineering)  
**Target Repository Path:** `docs/specifications/phase6/group_e/payment_lifecycle_diagram.md`  
**Phase 5 Model Reference:** `psychhub_db.models.payments.Payment` (`payments` table)  
**Constraint Reference:** `ck_payments_ck_payment_status` (`status IN ('initiated', 'pending', 'completed', 'failed', 'cancelled', 'refunded')`)  
**Wave 1 Compliance:** Specification Only — Decoupled State Architecture  

---

## 1. Architectural Principles & Boundary Decoupling

The PsychHub payment processing engine enforces strict architectural separation between **Payment Financial State** and **Domain Entitlement State** (such as `bookings.status` in Group D or `programme_enrolments.status` in Group C).

### Core Architectural Rules:
1. **Decoupled Lifecycle**: A `Payment` entity models the bilateral exchange of funds between a payer and PsychHub via a payment gateway (e.g., Safaricom M-Pesa). The payment record has no direct foreign key to booking slots or course modules; it interacts with business intents exclusively through `FinancialObligation` and `PaymentAllocation`.
2. **Zero-Trust Client Boundary**: Client-side browser redirects, return URLs, or mobile deep links **never** trigger state transitions to `completed`. A payment can only transition to `completed` upon cryptographically verified or network-authenticated provider evidence (e.g., Safaricom C2B/STK callback or verified polling query).
3. **Strict State Enums**: In accordance with the Phase 5 schema, payment states are constrained by PostgreSQL Check Constraint `ck_payments_ck_payment_status`:
   - `initiated`: The payment record is created in PsychHub; request dispatched to provider or awaiting client phone entry.
   - `pending`: The provider has acknowledged the initiation request (e.g., STK push prompt popped on user's handset; C2B bill reference issued); awaiting customer PIN entry and bank network settlement.
   - `completed`: Funds have been definitively debited from customer and credited to PsychHub's merchant clearing account. Verified provider receipt recorded.
   - `failed`: Provider reported a terminal failure (e.g., insufficient funds, wrong PIN, timeout, user cancellation on handset).
   - `cancelled`: Payment cancelled prior to provider execution (e.g., reservation window expired, user backed out before STK dispatch).
   - `refunded`: Full or partial funds returned to the payer via an approved refund transaction.

---

## 2. Payment State Machine Diagram

```mermaid
stateDiagram-v2
    [*] --> initiated: Payment Intent Created (POST /payments/initiate)
    
    initiated --> pending: Provider Dispatched & Acknowledged (MerchantRequestID / CheckoutRequestID)
    initiated --> failed: Provider Rejection / Network Error / Invalid MSISDN
    initiated --> cancelled: Client Aborts / Obligation Expired prior to Dispatch
    
    pending --> completed: Cryptographically Verified Callback (ResultCode == 0)
    pending --> failed: Provider Failure Callback (ResultCode != 0 / Wrong PIN / Insufficient Balance)
    pending --> failed: STK Push Timeout (No Callback after TTL / Status Query = 'Failed')
    pending --> cancelled: Explicit Client Cancellation on Handset (ResultCode == 1032)
    
    completed --> refunded: Approved Refund Executed (Refund Ceiling <= Settled Amount)
    
    failed --> [*]
    cancelled --> [*]
    refunded --> [*]
    completed --> [*]
```

---

## 3. Detailed State Transition Matrix

| Current State | Target State | Trigger / Event | Preconditions | Postconditions & Side Effects |
|:---|:---|:---|:---|:---|
| `[*] (None)` | `initiated` | Client checkout (`POST /v1/payments/initiate`) | Valid `payer_user_id`, active `FinancialObligation` with `amount_due > amount_paid`, positive amount | `Payment` row inserted with unique `payment_reference`. Obligation locked. |
| `initiated` | `pending` | Daraja HTTP 200 response with `ResponseCode == "0"` | Provider accepted STK Push request; valid `MerchantRequestID` and `CheckoutRequestID` | `payment_reference` indexed to provider request ID; polling/callback timeout clock starts. |
| `initiated` | `failed` | Daraja HTTP 4xx/5xx response or unreachable network | Provider API unreachable, invalid credentials, or malformed phone number | `failure_reason` recorded; obligation unlocked for re-attempt or TTL expiry. |
| `initiated` | `cancelled` | Obligation TTL expired prior to dispatch | Current time > `financial_obligations.due_date` | `failure_reason = 'TTL_EXPIRED'`; obligation marked `cancelled`. |
| `pending` | `completed` | Verified Provider Callback (`ResultCode == 0`) OR Verified Status Query | Valid payload, IP whitelisted, `provider_events.idempotency_key` unique, exact amount match | `payments.status = 'completed'`; `PaymentAllocation` executed; `payment.fulfilled` domain event published; Ledger transaction posted. |
| `pending` | `failed` | Provider Callback with `ResultCode != 0` (e.g. 1=Insufficient Funds, 2001=Wrong PIN) | Valid provider callback signature/whitelisting | `payments.status = 'failed'`; `failure_reason` updated; `payment.failed` event emitted; obligation remains pending or cancelled. |
| `pending` | `cancelled` | Handset rejection (`ResultCode == 1032` "Request cancelled by user") | Handset callback received | `payments.status = 'cancelled'`; `failure_reason = 'USER_CANCELLED_ON_HANDSET'`; obligation unlocked. |
| `pending` | `failed` | Polling reconciliation timeout (after 120s with no callback) | Status query confirms terminal timeout or no transaction record | `payments.status = 'failed'`; `failure_reason = 'STK_PUSH_TIMEOUT'`; client notified. |
| `completed` | `refunded` | Approved refund execution (`POST /v1/payments/refund`) | Finance approval; `refunds.amount <= payments.amount`; reversal ledger transaction created | `payments.status = 'refunded'`; `payment_allocations` reversed; `payment.refunded` event published; entitlement revoked. |

---

## 4. End-to-End Payment Sequence & Lifecycle Flows

### 4.1 Successful M-Pesa STK Push Flow (Golden Path)

```mermaid
sequenceDiagram
    autonumber
    actor Client as Payer (Client App)
    participant GW as API Gateway / Ingress
    participant PaySvc as Payment Service
    participant DB as PostgreSQL (payments domain)
    participant Mpesa as Safaricom Daraja Cloud
    participant Bus as Domain Event Bus
    participant GroupCD as Domain Consumer (Group C/D)

    Client->>GW: POST /v1/payments/initiate {obligation_id, msisdn, amount}
    GW->>PaySvc: Validate Obligation & User Authorization
    PaySvc->>DB: SELECT * FROM financial_obligations WHERE id = :id FOR UPDATE
    PaySvc->>DB: INSERT INTO payments (status='initiated', payment_reference)
    PaySvc->>Mpesa: POST /mpesa/stkpush/v1/processrequest (OAuth Bearer, Password, MSISDN)
    Mpesa-->>PaySvc: HTTP 200 {ResponseCode: "0", CheckoutRequestID: "ws_CO_12345"}
    PaySvc->>DB: UPDATE payments SET status='pending' WHERE id = :payment_id
    PaySvc-->>Client: HTTP 202 Accepted {payment_id, status: "pending", checkout_id}
    
    Note over Client,Mpesa: SIM Toolkit prompt appears on Payer's handset. User enters M-Pesa PIN.
    
    Mpesa->>GW: POST /v1/payments/callback (ResultCode: 0, MpesaReceiptNumber: "QGH789KL", Amount: 1500)
    GW->>PaySvc: Verify IP Whitelist (196.201.214.0/24) & Content
    PaySvc->>DB: INSERT INTO provider_events (idempotency_key, payload, status='received')
    PaySvc->>PaySvc: Match CheckoutRequestID to Payment
    PaySvc->>DB: UPDATE payments SET status='completed' WHERE id = :payment_id
    PaySvc->>DB: INSERT INTO payment_allocations (payment_id, obligation_id, allocated_amount)
    PaySvc->>DB: UPDATE financial_obligations SET amount_paid = amount_paid + 1500, status='paid'
    PaySvc->>DB: UPDATE provider_events SET processing_status='processed'
    PaySvc->>Bus: Publish Domain Event: payment.fulfilled
    GW-->>Mpesa: HTTP 200 {"ResultCode": 0, "ResultDesc": "Accepted"}
    
    Bus->>GroupCD: Consume payment.fulfilled (booking_id / enrolment_id)
    GroupCD->>GroupCD: Transition Booking -> 'CONFIRMED' / Enrolment -> 'ACTIVE'
```

### 4.2 Handset Failure / PIN Rejection Flow

```mermaid
sequenceDiagram
    autonumber
    actor Client as Payer (Client App)
    participant GW as API Gateway / Ingress
    participant PaySvc as Payment Service
    participant DB as PostgreSQL
    participant Mpesa as Safaricom Daraja Cloud
    participant Bus as Domain Event Bus

    Mpesa->>GW: POST /v1/payments/callback (ResultCode: 2001, ResultDesc: "The initiator information is invalid / Wrong PIN")
    GW->>PaySvc: Ingest Callback
    PaySvc->>DB: INSERT INTO provider_events (idempotency_key, processing_status='received')
    PaySvc->>DB: SELECT * FROM payments WHERE payment_reference = :ref FOR UPDATE
    PaySvc->>DB: UPDATE payments SET status='failed', failure_reason='Wrong PIN (ResultCode: 2001)'
    PaySvc->>DB: UPDATE provider_events SET processing_status='processed'
    PaySvc->>Bus: Publish Domain Event: payment.failed
    GW-->>Mpesa: HTTP 200 {"ResultCode": 0, "ResultDesc": "Callback Processed"}
    
    Client->>GW: GET /v1/payments/{payment_id}/status
    GW-->>Client: HTTP 200 {status: "failed", failure_reason: "Wrong PIN entered on handset. Please retry."}
```

### 4.3 Stalled Callback & Status Query Polling Flow

When Safaricom network delays prevent webhook delivery within the expected 60-second window, the background worker invokes the Daraja Transaction Status Query API to avoid leaving payments permanently in `pending`:

```mermaid
sequenceDiagram
    autonumber
    participant Worker as Background Reconciliation Worker
    participant DB as PostgreSQL
    participant Mpesa as Safaricom Daraja Cloud
    participant Bus as Domain Event Bus

    Worker->>DB: SELECT * FROM payments WHERE status = 'pending' AND created_at < NOW() - INTERVAL '90 seconds'
    loop For Each Pending Payment
        Worker->>Mpesa: POST /mpesa/stkpushquery/v1/query {CheckoutRequestID}
        alt Daraja Reports: Success (ResultCode: 0)
            Mpesa-->>Worker: HTTP 200 {ResultCode: 0, MpesaReceiptNumber: "QGH789KL"}
            Worker->>DB: UPDATE payments SET status='completed'
            Worker->>DB: INSERT INTO payment_allocations
            Worker->>Bus: Publish payment.fulfilled
        else Daraja Reports: Timeout or Failed (ResultCode: 1037 / 2001)
            Mpesa-->>Worker: HTTP 200 {ResultCode: 1037, ResultDesc: "DS timeout user cannot be reached"}
            Worker->>DB: UPDATE payments SET status='failed', failure_reason='Provider Timeout'
            Worker->>Bus: Publish payment.failed
        else Daraja Reports: In Progress
            Mpesa-->>Worker: HTTP 200 {ResultCode: 0, ResponseDescription: "The transaction is being processed"}
            Note over Worker: Leave as 'pending'; re-check on next interval (up to 5 min cap)
        end
    end
```

---

## 5. Failure, Expiry & Timeout Policies

### 5.1 Reservation Time-to-Live (TTL)
- Session bookings (Group D) and educational seat reservations (Group C) issue obligations with a strict **15-minute expiration window** (`due_date = created_at + INTERVAL '15 minutes'`).
- If an STK Push is not initiated or fails, the user may retry within the remaining TTL.
- Once `due_date` passes without a `completed` payment, the obligation status transitions to `cancelled`, and any subsequent payment callback arriving for that obligation triggers an immediate **unallocated payment exception** routed to the clearing variance queue for refund.

### 5.2 Handset Timeout SLA
- Safaricom STK Push prompts on the subscriber handset expire after **60 to 90 seconds** if no action is taken.
- Client applications poll `GET /v1/payments/{id}/status` using exponential backoff (initial interval 2s, maximum 5s, total timeout 120s).
- If no callback is received after 120 seconds, the client application displays a prompt allowing the user to either retry STK push or check transaction status.

---

## 6. Audit & Traceability Invariants

1. **State Immutability**: Once a payment enters `completed`, `failed`, or `cancelled`, its state is final, with the sole exception that a `completed` payment may transition to `refunded`.
2. **Audit Attribution**: Every state transition logs an event containing `actor_id` (`'system'` or `user_id`), `source_ip`, `transition_timestamp`, `previous_state`, `new_state`, and `provider_evidence_ref`.
3. **Redaction Compliance**: Logs must sanitize MSISDNs (`2547****1234`) and must never log M-Pesa PINs, API consumer secrets, or passkeys.
