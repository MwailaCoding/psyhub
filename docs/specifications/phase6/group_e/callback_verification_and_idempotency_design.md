# BE-WS10: Callback Verification & Multi-Tier Idempotency Design

**Document Identifier:** `PSYCHHUB-P6-WS10-IDEMP-01`  
**Workstream:** BE-WS10 (Payments & Transaction Processing)  
**Governing Group:** Group E (Financial Architecture & Payment Engineering)  
**Target Repository Path:** `docs/specifications/phase6/group_e/callback_verification_and_idempotency_design.md`  
**Phase 5 Model Reference:** `psychhub_db.models.payments.ProviderEvent` (`provider_events` table)  
**Constraint Reference:** `uq_provider_events_idempotency_key`, `ck_provider_events_ck_provider_event_status`  
**Wave 1 Compliance:** Specification Only — Multi-Tier Defensive Architecture  

---

## 1. Executive Summary & Core Mandates

In payment processing systems, network retries, gateway replay storms, and concurrent webhook deliveries are routine operational events rather than exceptions. If not defensively designed, duplicate callbacks can lead to double-crediting of user accounts, multiple booking confirmations, or repeated disbursements.

This specification details the **Multi-Tier Idempotency and Callback Verification Architecture** for PsychHub, establishing:
1. **Sub-3000ms SLA Ingress**: Immediate persistent capture of raw webhook payloads meeting Safaricom's fast-acknowledgment deadline.
2. **Cryptographic & Network Verification**: Source IP validation against Safaricom CIDR blocks and payload authenticity checks.
3. **Database-Enforced Idempotency**: Zero-trust protection leveraging PostgreSQL unique constraints and pessimistic concurrency controls.
4. **State Machine Idempotence**: Deterministic handling of duplicate, late, or out-of-order callbacks.

---

## 2. Ingress Architecture & Sub-3000ms SLA Workflow

Safaricom requires webhooks to be acknowledged with an HTTP 200 JSON payload within **3,000 milliseconds**. Exceeding this window causes Safaricom to flag the endpoint as degraded, trigger automated retries, and potentially disable webhook delivery.

To decouple webhook acceptance from heavy database processing (such as ledger calculations, allocation logic, and notification dispatches), PsychHub employs a **Two-Stage Ingestion Pipeline**:

```mermaid
sequenceDiagram
    autonumber
    participant Daraja as Safaricom Daraja Gateway
    participant Ingress as FastAPI Callback Router
    participant DB as PostgreSQL (provider_events)
    participant Queue as Redis Job Queue (ARQ)
    participant Worker as Background Settlement Worker
    participant Ledger as General Ledger Engine

    Daraja->>Ingress: POST /api/v1/payments/callbacks/mpesa/stk (Payload)
    Note over Ingress: Stage 1: Fast Ingestion (< 50ms)
    Ingress->>Ingress: Verify Source IP in CIDR 196.201.214.0/24
    Ingress->>Ingress: Compute Idempotency Key = SHA256(MerchantRequestID + CheckoutRequestID + ResultCode)
    
    alt Idempotency Key Already Exists
        Ingress->>DB: INSERT INTO provider_events ... ON CONFLICT DO NOTHING
        Ingress-->>Daraja: HTTP 200 {"ResultCode": 0, "ResultDesc": "Callback already accepted"}
    else New Event
        Ingress->>DB: INSERT INTO provider_events (id, idempotency_key, processing_status='received', payload)
        Ingress->>Queue: Enqueue Job: process_provider_event(event_id)
        Ingress-->>Daraja: HTTP 200 {"ResultCode": 0, "ResultDesc": "Accepted"}
    end

    Note over Queue,Worker: Stage 2: Asynchronous Settlement Worker
    Queue->>Worker: Dequeue Job: process_provider_event(event_id)
    Worker->>DB: SELECT * FROM provider_events WHERE id = :id FOR UPDATE
    Worker->>DB: UPDATE provider_events SET processing_status = 'processing'
    Worker->>Worker: Match Payment by CheckoutRequestID
    Worker->>DB: SELECT * FROM payments WHERE payment_reference = :ref FOR UPDATE
    Worker->>DB: UPDATE payments SET status = 'completed'
    Worker->>Ledger: Generate & Post Double-Entry Journal
    Worker->>DB: UPDATE provider_events SET processing_status = 'processed'
```

---

## 3. Four-Tier Idempotency Defense Architecture

PsychHub implements four layered rings of defense against duplicate processing:

```
┌────────────────────────────────────────────────────────────────────────┐
│                        TIER 1: INGRESS DEDUPLICATION                   │
│   Redis Atomic SETNX Key Lock (TTL = 300s) on Event Identifier         │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
                                    ▼
┌────────────────────────────────────────────────────────────────────────┐
│                   TIER 2: RELATIONAL UNIQUE CONSTRAINTS                │
│   PostgreSQL Engine: uq_provider_events_idempotency_key                │
│   PostgreSQL Engine: uq_payments_payment_reference                     │
│   PostgreSQL Engine: uq_professional_earnings_allocation_id            │
│   PostgreSQL Engine: uq_payout_items_earning_id                        │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
                                    ▼
┌────────────────────────────────────────────────────────────────────────┐
│                     TIER 3: PESSIMISTIC ROW-LEVEL LOCKS                │
│   SELECT ... FOR UPDATE on Target Payment & Financial Obligation Rows  │
│   Serializes concurrent threads attempting to process same transaction │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
                                    ▼
┌────────────────────────────────────────────────────────────────────────┐
│                      TIER 4: STATE MACHINE IDEMPOTENCE                 │
│   Deterministic check: if status == 'completed', skip processing       │
│   Return cached success; mark event 'duplicate' in audit trail         │
└────────────────────────────────────────────────────────────────────────┘
```

### 3.1 Tier 1: Ingress Edge Key Generation
For every inbound callback, an idempotency key is deterministically generated before any business logic executes:

$$\text{IdempotencyKey} = \text{SHA256}(\text{ProviderCode} + \text{":"} + \text{EventID} + \text{":"} + \text{TransactionID})$$

- For **STK Push**: $\text{SHA256}(\text{"mpesa_c2b:"} + \text{MerchantRequestID} + \text{":"} + \text{CheckoutRequestID})$
- For **C2B Confirmation**: $\text{SHA256}(\text{"mpesa_c2b:"} + \text{TransID} + \text{":"} + \text{BillRefNumber})$
- For **B2C Disbursement Result**: $\text{SHA256}(\text{"mpesa_b2c:"} + \text{ConversationID} + \text{":"} + \text{OriginatorConversationID})$

### 3.2 Tier 2: Relational Schema Guarantees (Phase 5)
Database-level constraints guarantee that even under massive concurrent race conditions, two worker threads can never create duplicate financial records:
1. `uq_provider_events_idempotency_key` on `provider_events(idempotency_key)`: Prevents inserting the same webhook event twice.
2. `uq_payments_payment_reference` on `payments(payment_reference)`: Prevents creating duplicate payment records.
3. `uq_professional_earnings_allocation_id` on `professional_earnings(allocation_id)`: Enforces a strict 1:1 invariant ensuring a payment allocation can generate at most one earning record.
4. `uq_payout_items_earning_id` on `payout_items(earning_id)`: Enforces that an earning can never be included in more than one payout batch.
5. `uq_ledger_transactions_transaction_reference` on `ledger_transactions(transaction_reference)`: Prevents duplicate journal entries.

### 3.3 Tier 3: Pessimistic Row-Level Locking
When an asynchronous worker begins processing an ingested callback, it acquires pessimistic database locks:

```sql
-- Lock payment row against concurrent status changes
SELECT id, status, amount, currency 
FROM payments 
WHERE payment_reference = :payment_ref 
FOR UPDATE;

-- Lock financial obligation row against concurrent payments/cancellations
SELECT id, status, amount_due, amount_paid 
FROM financial_obligations 
WHERE id = :obligation_id 
FOR UPDATE;
```

This guarantees that if two workers process duplicate callbacks simultaneously, the second worker is queued behind the first. Once the lock is released, the second worker observes the updated status and exits cleanly.

### 3.4 Tier 4: State Machine Idempotence
The business settlement logic implements explicit status checks:

```python
# Pseudo-code specification for idempotent settlement logic
async def settle_payment(payment_id: UUID, callback_data: MpesaCallback) -> None:
    async with db.transaction():
        payment = await db.query(Payment).filter_by(id=payment_id).with_for_update().one()
        
        # Idempotency Check: Has this payment already reached a terminal state?
        if payment.status in (PaymentStatus.COMPLETED, PaymentStatus.REFUNDED):
            logger.info("Payment %s already completed/refunded. Suppressing duplicate callback.", payment_id)
            return

        if payment.status in (PaymentStatus.FAILED, PaymentStatus.CANCELLED):
            logger.warning("Payment %s is in terminal failed/cancelled state. Routing to audit review.", payment_id)
            return

        # Proceed with first-time settlement
        payment.status = PaymentStatus.COMPLETED
        await allocate_funds(payment, callback_data)
        await post_ledger_transaction(payment)
        await publish_domain_event("payment.fulfilled", payment)
```

---

## 4. `provider_events` Audit Trail & Processing States

The `provider_events` table serves as the permanent, immutable audit ledger of all external communications from payment networks.

### Allowed Status Transitions (`ck_provider_event_status`):
- `received`: The raw payload has been persisted upon arrival at the webhook endpoint.
- `processing`: An asynchronous worker has acquired a lock on the event and is actively executing settlement.
- `processed`: The event has been successfully parsed, the payment status transitioned, ledger entries posted, and fulfilment events emitted.
- `failed`: Processing encountered a non-recoverable error (e.g. malformed data, database deadlock). The error stack trace is captured in `error_details`.
- `duplicate`: A secondary callback was received with the same idempotency key; marked as duplicate for audit records without executing side-effects.

```mermaid
stateDiagram-v2
    [*] --> received: Webhook Arrived & Inserted
    received --> processing: Dequeued by Worker (FOR UPDATE)
    processing --> processed: Settlement, Allocation & Ledger Successful
    processing --> failed: Unhandled Exception / Parsing Failure
    received --> duplicate: Conflict on uq_provider_events_idempotency_key
    failed --> [*]
    processed --> [*]
    duplicate --> [*]
```

---

## 5. Security & Attack Surface Mitigations

| Threat Vector | Mechanism of Attack | PsychHub Defense Specification |
|:---|:---|:---|
| **Replay Attack** | Malicious actor captures valid Safaricom callback and resends it repeatedly | Blocked at Tier 1 & Tier 2: `idempotency_key` collision causes immediate suppression and HTTP 200 echo. |
| **IP Spoofing** | Attacker sends fake `ResultCode: 0` payloads from unauthorized IP | Blocked at Ingress: Reverse proxy drops traffic not matching `196.201.214.0/24` or `196.201.213.114`. |
| **Race Conditions** | Provider fires two callbacks concurrently within 10 milliseconds | Blocked at Tier 3: `SELECT ... FOR UPDATE` serializes the transaction; second thread detects `completed` state. |
| **Payload Tampering** | Attacker modifies `Amount` or `PhoneNumber` in callback | Verification: PsychHub cross-checks callback `Amount` against the `amount` recorded in the `Payment` row. Any discrepancy aborts settlement and flags fraud. |
| **Browser Injection** | User manipulates return URL query parameters (`?status=success`) | Mandatory Rule: Client redirects **never** confirm payment or create allocations. Only verified callbacks grant entitlements. |
