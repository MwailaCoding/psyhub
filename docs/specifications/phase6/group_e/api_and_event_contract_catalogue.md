# Group E: API & Event Contract Catalogue

**Document Identifier:** `PSYCHHUB-P6-WS10-WS11-CONTRACTS-01`  
**Workstream:** BE-WS10 & BE-WS11 (Financial Domain Integration Contracts)  
**Governing Group:** Group E (Financial Architecture & Payment Engineering)  
**Target Repository Path:** `docs/specifications/phase6/group_e/api_and_event_contract_catalogue.md`  
**Standard Compliance:** RESTful OpenAPI 3.1, RFC 7807 Problem Details, CloudEvents v1.0  
**Wave 1 Compliance:** Stable Cross-Group Interface Contracts (Groups A, B, C, D, F)  

---

## 1. Architectural Scope & Integration Topology

This contract catalogue defines the stable, versioned HTTP APIs and asynchronous domain event contracts exposed and consumed by Group E.

```
                      CROSS-GROUP CONTRACT TOPOLOGY
             ┌──────────────────────────────────────────────┐
             │         Group A: Shared Infrastructure       │
             │   (DB Session, RFC 7807 Errors, Event Bus)   │
             └──────────────────────┬───────────────────────┘
                                    │
    ┌───────────────────────────────┼───────────────────────────────┐
    │                               │                               │
    ▼                               ▼                               ▼
┌───────────────────────┐ ┌───────────────────┐ ┌───────────────────────┐
│  Group B: Identity    │ │ Group E: Finance  │ │ Group C: Programmes   │
│  - User UUIDs         │ │ - Payments        │ │ - Programme Obligs    │
│  - MSISDN Normal      │ │ - Ledger & Payouts│ │ - Enrolment Fulfil    │
└───────────────────────┘ └─────────┬─────────┘ └───────────────────────┘
                                    │
    ┌───────────────────────────────┴───────────────────────────────┐
    │                                                               │
    ▼                                                               ▼
┌───────────────────────┐                               ┌───────────────────────┐
│  Group D: Bookings    │                               │ Group F: Admin/Notif  │
│  - Session Obligs     │                               │ - Receipts & Alerts   │
│  - Slot Confirmations │                               │ - Clinical Redaction  │
└───────────────────────┘                               └───────────────────────┘
```

---

## 2. Shared Infrastructure Contracts (Group A ↔ Group E)

### 2.1 RFC 7807 Unified Problem Details Error Envelope
All error responses from Group E APIs strictly adhere to RFC 7807:

```json
{
  "type": "https://api.psychhub.ke/errors/PAYMENT_FAILED",
  "title": "Payment Settlement Failed",
  "status": 402,
  "detail": "The payment provider rejected the transaction: Insufficient wallet balance.",
  "instance": "/api/v1/payments/pay_9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
  "code": "ERR_MPESA_INSUFFICIENT_FUNDS",
  "timestamp": "2026-11-10T18:40:00Z",
  "errors": [
    {
      "field": "amount",
      "message": "Subscriber balance insufficient to settle KES 3000.00"
    }
  ]
}
```

### 2.2 Standard Success Response Envelope
```json
{
  "data": {},
  "meta": {
    "timestamp": "2026-11-10T18:40:00Z",
    "request_id": "req_8f1a2b3c-4d5e-6f7a-8b9c-0d1e2f3a4b5c"
  }
}
```

---

## 3. REST API Contract Specifications

### 3.1 `POST /api/v1/payments/initiate`
Initiates a customer payment against an active financial obligation.

- **Security:** Bearer JWT (`client` or `professional` role).
- **Request Body:**
```json
{
  "obligation_id": "c8f2a1b9-1111-4a2e-9c76-5d7d965e3b52",
  "provider_code": "mpesa_c2b",
  "phone_number": "+254712345678",
  "amount": 2500.00,
  "currency": "KES"
}
```
- **Response (202 Accepted):**
```json
{
  "data": {
    "payment_id": "b3e0c0d8-2222-4a2e-9c76-5d7d965e3b53",
    "payment_reference": "PAY-20261110-8F92A1",
    "status": "pending",
    "provider_reference": "ws_CO_10112026184000123456",
    "checkout_instructions": "Please accept the M-Pesa prompt on your phone and enter your PIN.",
    "expires_at": "2026-11-10T18:42:00Z"
  }
}
```

---

### 3.2 `GET /api/v1/payments/{id}/status`
Polls the real-time settlement status of a payment.

- **Security:** Bearer JWT (Owner or Admin).
- **Response (200 OK):**
```json
{
  "data": {
    "payment_id": "b3e0c0d8-2222-4a2e-9c76-5d7d965e3b53",
    "status": "completed",
    "amount": 2500.00,
    "currency": "KES",
    "provider_code": "mpesa_c2b",
    "receipt_number": "SKL1029384",
    "settled_at": "2026-11-10T18:40:15Z"
  }
}
```

---

### 3.3 `POST /api/v1/payments/callbacks/mpesa/stk`
Ingress webhook for Safaricom Lipa Na M-Pesa Online callbacks.

- **Security:** Network IP Whitelist (`196.201.214.0/24`, `196.201.213.114`).
- **Response (200 OK — Sub-3000ms SLA):**
```json
{
  "ResultCode": 0,
  "ResultDesc": "Callback accepted successfully"
}
```

---

### 3.4 `POST /api/v1/payments/refund`
Executes an approved customer refund against a previous settlement.

- **Security:** Bearer JWT (`finance_manager` or `super_admin` role).
- **Request Body:**
```json
{
  "payment_id": "b3e0c0d8-2222-4a2e-9c76-5d7d965e3b53",
  "payment_allocation_id": "e4f2a1b9-3333-4a2e-9c76-5d7d965e3b54",
  "amount": 2500.00,
  "currency": "KES",
  "refund_type": "full",
  "reason": "Appointment cancelled by therapist due to emergency."
}
```
- **Response (200 OK):**
```json
{
  "data": {
    "refund_id": "f5a1b2c3-4444-4a2e-9c76-5d7d965e3b55",
    "refund_reference": "REF-20261110-0012",
    "status": "approved",
    "amount": 2500.00,
    "created_at": "2026-11-10T18:42:00Z"
  }
}
```

---

### 3.5 `POST /api/v1/payouts/batches/compile`
Aggregates accrued professional earnings into a scheduled payout batch.

- **Security:** Bearer JWT (`finance_analyst` or `finance_manager` role).
- **Request Body:**
```json
{
  "cutoff_date": "2026-11-10T00:00:00Z",
  "currency": "KES"
}
```
- **Response (201 Created):**
```json
{
  "data": {
    "payout_id": "d1c2b3a4-5555-4a2e-9c76-5d7d965e3b56",
    "payout_reference": "PO-20261110-01",
    "status": "scheduled",
    "professional_count": 34,
    "total_amount": 340000.00,
    "currency": "KES",
    "created_at": "2026-11-10T18:43:00Z"
  }
}
```

---

### 3.6 `POST /api/v1/payouts/batches/{id}/approve`
Authorizes disbursement of a scheduled payout batch (Maker-Checker enforcement).

- **Security:** Bearer JWT (`finance_controller` or `finance_manager` role; must be distinct from compiler user).
- **Response (200 OK):**
```json
{
  "data": {
    "payout_id": "d1c2b3a4-5555-4a2e-9c76-5d7d965e3b56",
    "status": "processing",
    "approved_by": "8f1a2b3c-9999-4a2e-9c76-5d7d965e3b99",
    "dispatched_at": "2026-11-10T18:45:00Z"
  }
}
```

---

## 4. Asynchronous Domain Event Contracts (CloudEvents v1.0)

All domain events are emitted using the CloudEvents v1.0 specification.

### 4.1 Event: `payment.fulfilled`
Emitted when a financial obligation is fully satisfied by a verified payment allocation.

- **Topic:** `events.payments.fulfilled`
- **Schema:**
```json
{
  "specversion": "1.0",
  "id": "evt_4a1b2c3d-e5f6-7a8b-9c0d-1e2f3a4b5c6d",
  "source": "/psychhub/payments/allocation-engine",
  "type": "payment.fulfilled",
  "time": "2026-11-10T18:40:15Z",
  "datacontenttype": "application/json",
  "data": {
    "payment_id": "b3e0c0d8-2222-4a2e-9c76-5d7d965e3b53",
    "obligation_id": "c8f2a1b9-1111-4a2e-9c76-5d7d965e3b52",
    "payer_user_id": "a1b2c3d4-e5f6-7a8b-9c0d-1e2f3a4b5c6d",
    "obligation_type": "programme_enrolment",
    "target_type": "programme",
    "target_id": "f47ac10b-58cc-4372-a567-0e02b2c3d479",
    "amount_settled": 5000.00,
    "currency": "KES",
    "provider_receipt": "SKL1029384",
    "settled_at": "2026-11-10T18:40:15Z"
  }
}
```

### 4.2 Event: `payment.failed`
Emitted when a customer payment attempt permanently fails.

- **Topic:** `events.payments.failed`
- **Schema:**
```json
{
  "specversion": "1.0",
  "id": "evt_5b2c3d4e-f6a7-8b9c-0d1e-2f3a4b5c6d7e",
  "source": "/psychhub/payments/gateway-adapter",
  "type": "payment.failed",
  "time": "2026-11-10T18:41:00Z",
  "datacontenttype": "application/json",
  "data": {
    "payment_id": "b3e0c0d8-2222-4a2e-9c76-5d7d965e3b53",
    "payer_user_id": "a1b2c3d4-e5f6-7a8b-9c0d-1e2f3a4b5c6d",
    "amount": 2500.00,
    "currency": "KES",
    "failure_code": "WRONG_PIN",
    "failure_reason": "The initiator information is invalid (ResultCode 2001)"
  }
}
```

### 4.3 Event: `payout.disbursed`
Emitted when a therapist payout item settles successfully via M-Pesa B2C.

- **Topic:** `events.payouts.disbursed`
- **Schema:**
```json
{
  "specversion": "1.0",
  "id": "evt_6c3d4e5f-a7b8-9c0d-1e2f-3a4b5c6d7e8f",
  "source": "/psychhub/finance/payout-engine",
  "type": "payout.disbursed",
  "time": "2026-11-10T18:46:00Z",
  "datacontenttype": "application/json",
  "data": {
    "payout_id": "d1c2b3a4-5555-4a2e-9c76-5d7d965e3b56",
    "professional_profile_id": "e9f8a7b6-c5d4-3e2f-1a0b-9c8d7e6f5a4b",
    "total_amount": 15000.00,
    "currency": "KES",
    "provider_payout_reference": "B2C_QKL98234",
    "disbursed_at": "2026-11-10T18:46:00Z"
  }
}
```

---

## 5. Privacy & Clinical Redaction Rules (Group F Integration)

Payment transaction payloads and receipts dispatched to external consumers or notification services must comply with strict clinical privacy standards:

1. **Diagnosis & Clinical Isolation**: Under zero circumstances may a payment description, SMS notification, invoice title, or webhook payload contain clinical diagnosis codes (e.g. DSM-5 / ICD-11), session notes, psychometric assessment results, or specialized therapy categories (e.g. *"Substance Abuse Trauma Therapy"*).
2. **Standard Sanitized Descriptions**: All billing line items must be sanitized to benign terms:
   - Consultation Sessions: `"Psychological Consultation - 50 Min"`
   - Educational Courses: `"PsychHub Wellbeing Programme"`
   - Subscriptions: `"PsychHub Professional Membership"`
3. **Phone & PII Masking**: Logs and external notification events must redact phone numbers to the format `2547****1234`.
