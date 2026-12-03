# BE-WS10: Payments & Transaction Processing Detailed Engineering Specification

**Document Identifier:** `PSYCHHUB-P6-WS10-ENG-SPEC-v1.0`  
**Author:** Worker E-M1 (Financial Architecture & Payment Engineering)  
**Governing Group:** Group E (Payments, Subscriptions, Ledger & Payouts)  
**Central Architectural Authority:** Agent 00 (Backend Lead / Chief Architect)  
**Parent Orchestrator:** `orchestrator_group_e` (`b44cc75b-e03e-4759-a1e4-86680d14d20b`)  
**Target Repository Path:** `docs/specifications/phase6/group_e/be_ws10_detailed_engineering_specification.md`  
**Timestamp:** 2026-11-10T15:30:00Z  
**Integrity Mode:** Development (Authoritative Engineering Specification)  
**Wave 1 Compliance:** Specification Only — No Application Code Implementation, No Database Schema/Migration Changes.

---

## 1. Executive Summary & Architectural Scope

### 1.1 Objective
This engineering specification defines the definitive technical design, state architecture, integration boundaries, security protocols, and operational workflows for **BE-WS10: Payments & Transaction Processing** within the PsychHub mental health and wellbeing platform. 

BE-WS10 serves as the primary financial settlement gateway of PsychHub. It is responsible for transforming commercial intents (such as therapy session bookings, educational programme enrolments, and professional subscription renewals) into secure, verified, and audited financial settlements.

### 1.2 Core Capabilities
1. **Pre-Payment Financial Liability Management**: Formal tracking of financial liabilities via `FinancialObligation` records, supporting single and recurring obligations, partial settlement tracking, and strict reservation time-to-live (TTL) expiration.
2. **Safe Payment Initiation**: Multi-channel payment initiation supporting Safaricom M-Pesa Express (STK Push) and Customer-to-Business (C2B) Paybill/Till modes, complete with input normalization, rate limiting, and fraud prevention.
3. **Safaricom Daraja API Provider Integration**: Robust API client architecture implementing OAuth 2.0 token lifecycle caching, Lipa Na M-Pesa Online (STK Push), C2B confirmation/validation, Business-to-Customer (B2C) disbursements, B2B transfers, Transaction Status Query, and Account Balance Query.
4. **Sub-3000ms Webhook Ingress & Verification**: High-performance callback ingress enforcing network-level CIDR IP whitelisting (`196.201.214.0/24`), HTTPS TLS 1.2+ transport security, cryptographic webhook signature verification, atomic ingestion meeting Safaricom's sub-3000ms acknowledgment SLA, and background worker handoff.
5. **Decoupled Payment State Machine**: Independent payment lifecycle (`initiated`, `pending`, `completed`, `failed`, `cancelled`, `refunded`) maintaining strict architectural separation from booking states (Group D) and enrolment states (Group C).
6. **Multi-Tier Defensive Idempotency**: Zero-trust duplicate protection combining unique database constraints (`provider_events.idempotency_key`, `payments.payment_reference`), pessimistic row-level locking (`SELECT ... FOR UPDATE`), and deterministic general ledger journal referencing.
7. **Payment Allocation & Fulfilment Engine**: Flexible allocation logic supporting 1:1, 1:N, and N:1 payment-to-obligation mappings, balance reconciliation, overpayment credit handling, and asynchronous domain event publication (`payment.fulfilled`).
8. **Anti-Fraud & Zero-Browser-Redirect Rule**: Absolute prohibition of entitlement or booking confirmation based on client-side redirects or return URLs. All entitlements require cryptographically verified provider settlement.
9. **Refunds, Reversals & Dispute Accounting**: Structured partial and full refund workflows enforcing strict ceiling constraints (`refunded_amount <= settled_amount`), provider reversal requests, and immutable audit logs.
10. **Reconciliation & Audit Logging**: Daily automated clearing against Safaricom statement APIs, variance detection, and structured audit event emission with mandatory sensitive data redaction.

---

## 2. Governing Standards, References & System Context

### 2.1 Governing Specifications
This specification is governed by and traces directly to:
- **Phase 1 Product Definition & Functional Requirements**: Commercial boundaries, patient safety, and regulatory compliance.
- **Phase 2 Functional Specification**: Marketplace transactions, session booking workflows, and subscription tiers.
- **Phase 3 Business Logic & Operational Workflows**: Commercial working proposal (tariffs, commissions, and payout schedules).
- **Phase 4 Technical Architecture Specification**: Modular monolith boundaries, async worker topology, and security standards.
- **Phase 5 Database Engineering Consolidated Baseline v1.0**: Standalone package `psychhub_db` (v0.1.0) and initial schema migration `031e6e8c762e_initial_schema.py`.
- **Phase 6 Backend Engineering Master Plan v1.0 & Execution Strategy**: Workstream definitions and Wave 1 constraints.

### 2.2 System Topology
BE-WS10 operates as a core module within the PsychHub FastAPI application, interfacing with shared infrastructure (Group A), domain consumers (Groups C and D), and external payment networks (Safaricom Daraja).

```
┌─────────────────────────────────────────────────────────────────────────────────────────┐
│                                   EXTERNAL CHANNELS                                     │
│  ┌───────────────────────────────┐               ┌───────────────────────────────────┐  │
│  │   Client Web / Mobile App     │               │      Safaricom Daraja Cloud       │  │
│  │   (Next.js / React Native)    │               │  (C2B, STK Push, B2C, Status API) │  │
│  └───────────────┬───────────────┘               └─────────────────▲─────────────────┘  │
└──────────────────┼─────────────────────────────────────────────────┼────────────────────┘
                   │ HTTPS API Requests                              │ HTTPS Webhooks / API
                   ▼                                                 ▼
┌─────────────────────────────────────────────────────────────────────────────────────────┐
│                           PSYCHHUB INGRESS & API GATEWAY                                │
│  - Reverse Proxy (Nginx / Cloudflare)                                                   │
│  - Safaricom CIDR IP Whitelist Filter (196.201.214.0/24, 196.201.213.114)              │
│  - Rate Limiting & TLS 1.2+ Termination                                                 │
└──────────────────┬─────────────────────────────────────────────────┬────────────────────┘
                   │                                                 │
                   ▼                                                 ▼
┌─────────────────────────────────────────────────────────────────────────────────────────┐
│                                  FASTAPI APPLICATION                                    │
│  ┌───────────────────────────────┐               ┌───────────────────────────────────┐  │
│  │     Payment API Routers       │               │      Webhook Ingress Router       │  │
│  │   - POST /v1/payments/initiate│               │   - POST /v1/payments/callback    │  │
│  │   - GET  /v1/payments/{id}    │               │   (Sub-3000ms ACK Ingestion)      │  │
│  │   - POST /v1/payments/refund  │               └─────────────────┬─────────────────┘  │
│  └───────────────┬───────────────┘                                 │                    │
│                  │                                                 ▼                    │
│                  │                               ┌───────────────────────────────────┐  │
│                  │                               │       Raw Event Persistence       │  │
│                  │                               │   `provider_events` (received)    │  │
│                  │                               └─────────────────┬─────────────────┘  │
│                  ▼                                                 ▼                    │
│  ┌───────────────────────────────────────────────────────────────────────────────────┐  │
│  │                                PAYMENT SERVICE ENGINE                             │  │
│  │   - Obligation Validator & TTL Manager                                            │  │
│  │   - Daraja Adapter (OAuth Cache, STK Dispatch, Status Query)                      │  │
│  │   - Allocation & Settlement Logic (Row-Level Locking `SELECT FOR UPDATE`)         │  │
│  │   - Domain Event Publisher (`payment.fulfilled`, `payment.failed`)                │  │
│  └───────────────────────────────────────┬───────────────────────────────────────────┘  │
└──────────────────────────────────────────┼──────────────────────────────────────────────┘
                                           │
                                           ▼
┌─────────────────────────────────────────────────────────────────────────────────────────┐
│                        POSTGRESQL RELATIONAL STORAGE (Domain 5)                         │
│  `financial_obligations`  |  `payments`  |  `payment_allocations`  |  `refunds`         │
│  `provider_events`        |  `payment_providers`  |  `ledger_transactions` (BE-WS11)    │
└─────────────────────────────────────────────────────────────────────────────────────────┘
```

---

## 3. Domain Entities, Data Model & Schema Mappings

BE-WS10 strictly consumes the authoritative database tables established in Phase 5 within package `psychhub_db.models.payments`. No tables, columns, or constraints may be added or altered during Wave 1.

### 3.1 Entity Catalogue & Column Specifications

#### 1. `payment_providers` (`PaymentProvider`)
Registry of authorized payment gateways and mobile money channels.
- `id` (`UUID`, PK): RFC 4122 UUID v4.
- `code` (`String(32)`, Unique, Not Null): Provider code (e.g., `'mpesa_c2b'`, `'mpesa_b2c'`).
- `name` (`String(128)`, Not Null): Human-readable title (e.g., `'Safaricom M-Pesa Express'`).
- `provider_type` (`String(32)`, Not Null, Default `'mobile_money'`): Classification bounded by CheckConstraint `ck_payment_providers_ck_provider_type`: `provider_type IN ('mobile_money', 'card_gateway', 'bank_transfer', 'wallet')`.
- `configuration_ref` (`String(256)`, Nullable): Path or key to external secret configuration (e.g., `'config/mpesa_c2b'`). Secrets are **never** stored here.
- `is_active` (`Boolean`, Not Null, Default `True`): Routing enablement flag.
- `created_at` (`DateTime(timezone=True)`, Not Null): UTC timestamp of provider creation.

#### 2. `financial_obligations` (`FinancialObligation`)
Represents an unpaid financial liability owed by a user to the platform before payment settlement.
- `id` (`UUID`, PK): Primary key identifier.
- `debtor_user_id` (`UUID`, FK `users.id`, Restrict, Not Null): Identity of the user legally liable for the payment.
- `obligation_type` (`String(32)`, Not Null): Purpose discriminator (e.g., `'programme_purchase'`, `'session_booking'`, `'subscription_renewal'`).
- `target_type` (`String(32)`, Not Null, Default `'programme'`): Polymorphic resource entity type (e.g., `'programme'`, `'slot_reservation'`, `'subscription_plan'`).
- `target_id` (`UUID`, Not Null): Primary key of the underlying resource being purchased or reserved.
- `amount_due` (`Numeric(12, 2)`, Not Null): Exact monetary amount required. CheckConstraint `ck_financial_obligations_ck_obligation_positive_amount`: `amount_due > 0`.
- `amount_paid` (`Numeric(12, 2)`, Not Null, Default `0.00`): Cumulative amount satisfied. CheckConstraint `ck_financial_obligations_ck_obligation_paid_non_negative`: `amount_paid >= 0`.
- `currency` (`String(3)`, Not Null, Default `'KES'`): ISO 4217 currency code.
- `status` (`String(32)`, Not Null, Default `'pending'`): Lifecycle state bounded by CheckConstraint `ck_financial_obligations_ck_obligation_status`: `status IN ('pending', 'partially_paid', 'paid', 'cancelled', 'waived')`.
- `due_date` (`DateTime(timezone=True)`, Not Null): Payment expiry deadline (e.g., 15 minutes for slot reservations).
- `created_at` (`DateTime(timezone=True)`, Not Null): Timestamp obligation created.
- `updated_at` (`DateTime(timezone=True)`, Not Null): Timestamp obligation last mutated.
- **Indexes**: `ix_obligations_debtor_status` on `(debtor_user_id, status)`.

#### 3. `payments` (`Payment`)
Records an individual payment transaction attempt, tracking funds received from external gateways.
- `id` (`UUID`, PK): Transaction identifier.
- `payment_reference` (`String(64)`, Unique, Not Null): Unique reference (e.g., Daraja `CheckoutRequestID` or internal reference `PAY-YYYYMMDD-XXXX`).
- `provider_id` (`UUID`, FK `payment_providers.id`, Restrict, Not Null): Foreign key to the payment provider.
- `payer_user_id` (`UUID`, FK `users.id`, Restrict, Not Null): User initiating the payment.
- `amount` (`Numeric(12, 2)`, Not Null): Transaction value. CheckConstraint `ck_payments_ck_payment_positive_amount`: `amount > 0`.
- `currency` (`String(3)`, Not Null, Default `'KES'`): ISO 4217 code.
- `payment_purpose` (`String(32)`, Not Null, Default `'programme_purchase'`): Intent classification bounded by CheckConstraint `ck_payments_ck_payment_purpose`: `payment_purpose IN ('programme_purchase', 'session_payment', 'subscription_payment', 'top_up')`.
- `status` (`String(32)`, Not Null, Default `'initiated'`): Lifecycle state bounded by CheckConstraint `ck_payments_ck_payment_status`: `status IN ('initiated', 'pending', 'completed', 'failed', 'cancelled', 'refunded')`.
- `failure_reason` (`Text`, Nullable): Diagnostic error message or provider failure description.
- `created_at` (`DateTime(timezone=True)`, Not Null): Creation timestamp.
- `updated_at` (`DateTime(timezone=True)`, Not Null): Modification timestamp.
- **Indexes**: `ix_payments_payer_status` on `(payer_user_id, status)`, `ix_payments_created_at` on `(created_at)`.

#### 4. `provider_events` (`ProviderEvent`)
Immutable ingress audit log and idempotency barrier for inbound gateway webhooks.
- `id` (`UUID`, PK): Unique event log record identifier.
- `provider_id` (`UUID`, FK `payment_providers.id`, Restrict, Not Null): Foreign key to gateway registry.
- `event_id` (`String(128)`, Not Null): Provider-assigned event identifier (e.g., `MerchantRequestID`).
- `idempotency_key` (`String(128)`, Unique, Not Null): Cryptographic or deterministic composite key preventing duplicate processing.
- `event_type` (`String(64)`, Not Null): Callback classification (e.g., `'stk_callback'`, `'c2b_validation'`, `'c2b_confirmation'`, `'b2c_result'`).
- `payload` (`Text`, Not Null): Raw verbatim JSON/XML payload received from provider.
- `processing_status` (`String(32)`, Not Null, Default `'received'`): Processing state bounded by CheckConstraint `ck_provider_events_ck_provider_event_status`: `processing_status IN ('received', 'processing', 'processed', 'failed', 'duplicate')`.
- `error_details` (`Text`, Nullable): Error traceback if ingestion/processing failed.
- `processed_at` (`DateTime(timezone=True)`, Nullable): UTC completion timestamp.
- `created_at` (`DateTime(timezone=True)`, Not Null): Ingress receipt timestamp.
- **Indexes**: `ix_provider_events_provider_type` on `(provider_id, event_type)`.

#### 5. `payment_allocations` (`PaymentAllocation`)
Bridge entity recording the distribution of settled payment funds against one or more financial obligations.
- `id` (`UUID`, PK): Allocation identifier.
- `payment_id` (`UUID`, FK `payments.id`, Restrict, Not Null): Settled payment reference.
- `obligation_id` (`UUID`, FK `financial_obligations.id`, Restrict, Not Null): Obligation satisfied.
- `allocated_amount` (`Numeric(12, 2)`, Not Null): Amount assigned. CheckConstraint `ck_payment_allocations_ck_alloc_positive_amount`: `allocated_amount > 0`.
- `currency` (`String(3)`, Not Null, Default `'KES'`): ISO 4217 code.
- `allocated_at` (`DateTime(timezone=True)`, Not Null): Timestamp allocation committed.
- **Indexes**: `ix_allocations_payment` on `(payment_id)`, `ix_allocations_obligation` on `(obligation_id)`.

#### 6. `refunds` (`Refund`)
Tracks refund requests, approvals, and payout reversals against specific allocations.
- `id` (`UUID`, PK): Refund record identifier.
- `refund_reference` (`String(64)`, Unique, Not Null): Business reference (e.g., `REF-YYYYMMDD-XXXX`).
- `payment_id` (`UUID`, FK `payments.id`, Restrict, Not Null): Original payment.
- `payment_allocation_id` (`UUID`, FK `payment_allocations.id`, Restrict, Not Null): Specific allocation reversed.
- `amount` (`Numeric(12, 2)`, Not Null): Refunded value. CheckConstraint `ck_refunds_ck_refund_positive_amount`: `amount > 0`.
- `currency` (`String(3)`, Not Null, Default `'KES'`): Currency.
- `refund_type` (`String(16)`, Not Null, Default `'full'`): CheckConstraint `ck_refunds_ck_refund_type`: `refund_type IN ('full', 'partial')`.
- `status` (`String(32)`, Not Null, Default `'approved'`): CheckConstraint `ck_refunds_ck_refund_status`: `status IN ('approved', 'processing', 'completed', 'failed', 'rejected')`.
- `reason` (`Text`, Not Null): Business or clinical justification for audit trail.
- `requested_by_user_id` (`UUID`, FK `users.id`, Restrict, Not Null): Client or staff initiator.
- `approved_by_user_id` (`UUID`, FK `users.id`, Restrict, Nullable): Finance manager approver.
- `provider_refund_reference` (`String(128)`, Nullable): Safaricom reversal transaction ID.
- `created_at` (`DateTime(timezone=True)`, Not Null): Timestamp initiated.
- `processed_at` (`DateTime(timezone=True)`, Nullable): Timestamp settled by provider.

---

## 4. Financial Obligation Management

### 4.1 Concept and Purpose
A `FinancialObligation` represents an explicit legal and financial liability owed by a debtor prior to service fulfilment. By decoupling the obligation from the payment attempt:
- Users can attempt multiple payment transactions (e.g., retrying a cancelled STK push) against the same underlying obligation without creating duplicate bookings or enrolments.
- Partial payments can be incrementally tracked until the full `amount_due` is satisfied.
- Reservations can enforce hard time-to-live (TTL) limits, automatically cancelling obligations and freeing reserved inventory if payment is abandoned.

### 4.2 Lifecycle & State Machine
The lifecycle of a `FinancialObligation` is governed by the check constraint:
`status IN ('pending', 'partially_paid', 'paid', 'cancelled', 'waived')`

```mermaid
stateDiagram-v2
    [*] --> pending: Obligation Created (Checkout Initiated)
    pending --> partially_paid: Partial Payment Allocated (0 < amount_paid < amount_due)
    partially_paid --> partially_paid: Additional Partial Payment Allocated
    partially_paid --> paid: Final Payment Allocated (amount_paid >= amount_due)
    pending --> paid: Full Payment Allocated (amount_paid >= amount_due)
    pending --> cancelled: TTL Expired (e.g. 15-min Booking Window) OR Client Abort
    partially_paid --> cancelled: Expired with Partial Payment (Triggers Refund / Credit)
    pending --> waived: Administrative / Courtesy Waiver
    paid --> [*]: Obligation Satisfied (Fulfilment Signal Emitted)
    cancelled --> [*]: Obligation Void
    waived --> [*]: Obligation Released
```

### 4.3 Obligation Creation Invariants
1. **Debtor Verification**: `debtor_user_id` must reference an active, non-suspended user in `users`.
2. **Strict Currency Uniformity**: Default currency is strictly `'KES'`. Cross-currency obligations are disallowed in Phase 6 Wave 1.
3. **Target Validation**:
   - When `obligation_type == 'session_booking'`: `target_type` must be `'slot_reservation'` or `'booking'`, and `due_date` is set to `created_at + 15 minutes`.
   - When `obligation_type == 'programme_purchase'`: `target_type` must be `'programme'`, and `due_date` is set to `created_at + 24 hours` (or unbounded).
   - When `obligation_type == 'subscription_renewal'`: `target_type` must be `'subscription_plan'`, with `due_date` matching the subscription cycle grace period end.

### 4.4 Reservation TTL & Expiry Daemon
For clinical bookings, inventory locks (slot reservations) prevent double-booking. 
1. When a client selects a slot, Group D reserves the slot for exactly 15 minutes (`SlotReservation.expires_at = now() + 15m`).
2. Group E creates a corresponding `FinancialObligation` with `due_date = SlotReservation.expires_at`.
3. An asynchronous sweep worker (`Job: obligations.expiry_sweep`) runs every 60 seconds:
   ```sql
   UPDATE financial_obligations
   SET status = 'cancelled', updated_at = NOW()
   WHERE status = 'pending' 
     AND due_date <= NOW();
   ```
4. If a payment callback subsequently arrives for an expired obligation:
   - The payment is settled (`payments.status = 'completed'`).
   - The payment **cannot** be allocated to the cancelled obligation.
   - The system marks the payment funds as an unallocated customer credit balance or automatically triggers an automated reversal via M-Pesa B2C.

---

## 5. Payment Initiation Workflows

PsychHub supports two primary customer payment initiation modes:
1. **M-Pesa Express (STK Push)**: Platform dispatches a network push prompt directly to the customer's mobile device, prompting for their M-Pesa PIN.
2. **C2B Paybill / BuyGoods**: Customer initiates a manual transfer from their M-Pesa SIM toolkit or Safaricom App using PsychHub's Paybill number (`7960790`) and obligation reference.

### 5.1 Phone Number Normalization Standard
Kenyan mobile phone numbers must be strictly normalized to the E.164-compliant MSISDN format expected by Safaricom Daraja before initiation:
- **Input Variants Supported**: `0712345678`, `0112345678`, `+254712345678`, `254712345678`.
- **Validation Regular Expression**: `^(?:254|\+254|0)?([71][0-9]{8})$`
- **Canonical Stored / Provider Format**: `2547XXXXXXXX` or `2541XXXXXXXX` (12 digits, numeric only, no leading `+`).
- Any number failing normalization is rejected at API ingress with HTTP `400 Bad Request` (`INVALID_PHONE_NUMBER`).

### 5.2 M-Pesa Express (STK Push) Initiation Flow
1. **Pre-Flight Validation**:
   - Validate client authentication and role (`client`, `professional`).
   - Validate existence and status of `FinancialObligation` (`status == 'pending'`).
   - Confirm `due_date > now()`.
   - Normalize target mobile phone number.
2. **Payment Intent Registration**:
   - Insert record into `payments`:
     - `payment_reference`: Generated UUID / temporal reference (e.g., `INIT-PAY-{uuid4()}`).
     - `provider_id`: Foreign key for `'mpesa_c2b'`.
     - `payer_user_id`: Authenticated user ID.
     - `amount`: `FinancialObligation.amount_due - FinancialObligation.amount_paid`.
     - `currency`: `'KES'`.
     - `payment_purpose`: Derived from obligation (`programme_purchase`, `session_payment`, etc.).
     - `status`: `'initiated'`.
3. **Daraja STK Dispatch**:
   - Call Safaricom Daraja `/mpesa/stkpush/v1/processrequest`.
   - Pass `Password`, `Timestamp`, `PartyA` (payer phone), `PartyB` (Paybill), `CallBackURL`, and `AccountReference` (obligation reference).
4. **Synchronous Acknowledgment Handling**:
   - If Daraja responds with `ResponseCode == "0"`:
     - Update `payments.status = 'pending'`.
     - Update `payments.payment_reference = CheckoutRequestID` (e.g., `ws_CO_101120261520363925`).
     - Return HTTP `200 OK` with `checkout_request_id` and instructions for the user to enter their PIN.
   - If Daraja returns an error (e.g., timeout, invalid shortcode):
     - Update `payments.status = 'failed'`, recording `failure_reason`.
     - Return HTTP `502 Bad Gateway` (`PROVIDER_COMMUNICATION_FAILURE`).

```mermaid
sequenceDiagram
    autonumber
    actor Client as User / Browser
    participant API as FastAPI Payment Router
    participant Service as Payment Service
    participant DB as PostgreSQL (payments)
    participant Daraja as Safaricom Daraja API

    Client->>API: POST /v1/payments/initiate {obligation_id, phone_number}
    API->>Service: Validate Obligation & Normalize MSISDN
    Service->>DB: INSERT INTO payments (status='initiated')
    Service->>Daraja: POST /mpesa/stkpush/v1/processrequest
    alt STK Push Dispatched Successfully
        Daraja-->>Service: 200 OK {ResponseCode: "0", CheckoutRequestID: "ws_CO_..."}
        Service->>DB: UPDATE payments SET status='pending', payment_reference=CheckoutRequestID
        Service-->>API: InitiationSuccess {checkout_request_id}
        API-->>Client: 200 OK {status: "pending", prompt: "Enter PIN on phone"}
    else Daraja Dispatch Failed / Network Error
        Daraja-->>Service: 500 / Error {ResponseCode: "1", ResponseDescription: "..."}
        Service->>DB: UPDATE payments SET status='failed', failure_reason=...
        Service-->>API: ErrorResponse
        API-->>Client: 502 Bad Gateway (Provider Error)
    end
```

### 5.3 C2B Paybill Ingress Flow
For direct customer transfers via M-Pesa Paybill:
1. Customer enters Paybill `7960790` and inputs `AccountReference` (e.g., `OBL-12345678`).
2. Safaricom invokes PsychHub's C2B Validation endpoint (`POST /v1/payments/c2b/validation`).
   - PsychHub checks if the obligation exists and is pending.
   - Returns `{ "ResultCode": 0, "ResultDesc": "Accepted" }` or `{ "ResultCode": "C2B00011", "ResultDesc": "Rejected" }`.
3. Safaricom invokes PsychHub's C2B Confirmation endpoint (`POST /v1/payments/c2b/confirmation`).
   - Ingests event into `provider_events`.
   - Creates a completed `Payment` with `payment_reference = TransID` (e.g., `SK12AB34CD`).
   - Executes allocation against the matching obligation.

---

## 6. Safaricom Daraja M-Pesa Provider Integration Architecture

### 6.1 Daraja Client Architecture
All communication with Safaricom Daraja is encapsulated within an asynchronous, resilient HTTP client (`DarajaClient`).
- **Connection Pooling**: Utilizes `httpx.AsyncClient` with keep-alive connection pooling (max 20 concurrent connections, 5 keep-alive).
- **Timeouts**: Strict 10-second connect timeout and 15-second read timeout.
- **Circuit Breaker**: Protects application threads during telecom outages. Trips if consecutive HTTP 5xx errors or timeouts exceed 5 failures within 60 seconds; resets after a 30-second half-open cooling period.
- **Exponential Backoff & Jitter**: Automatic retry on transient network failures (maximum 3 retries, base delay 500ms with full jitter).

### 6.2 OAuth 2.0 Token Lifecycle & Cache
Safaricom Daraja requires an OAuth 2.0 Bearer Token generated via HTTP Basic Authentication.
- **Endpoint**: `/oauth/v1/generate?grant_type=client_credentials`
- **Credentials**: `MPESA_CONSUMER_KEY` and `MPESA_CONSUMER_SECRET`.
- **Token Invariants**:
  - Safaricom tokens are valid for 3,599 seconds (1 hour).
  - Calling `/oauth/v1/generate` on every request violates Daraja rate limits and adds 300–800ms of latency.
  - **Caching Strategy**: The token is cached in Redis (with in-memory fallback) with an aggressive safety margin:
    $$\text{Cache TTL} = \text{expires\_in} - 300\text{ seconds} = 3299\text{ seconds}$$
  - A thread-safe / asyncio lock ensures that only one worker thread refreshes the token when the cache expires, preventing token stampedes.

### 6.3 Comprehensive Endpoint Specifications

| Daraja API Service | Method | Route | Operational Function in PsychHub |
|---|---|---|---|
| **OAuth Token** | `GET` | `/oauth/v1/generate?grant_type=client_credentials` | Fetches session Bearer Token |
| **STK Push (ProcessRequest)**| `POST` | `/mpesa/stkpush/v1/processrequest` | Dispatches Lipa Na M-Pesa prompt to phone |
| **STK Push Query** | `POST` | `/mpesa/stkpushquery/v1/query` | Fallback active status check for dropped callbacks |
| **C2B Register URL** | `POST` | `/mpesa/c2b/v1/registerurl` | Registers Validation & Confirmation Webhook URLs |
| **B2C Payment Request** | `POST` | `/mpesa/b2c/v1/paymentrequest` | Disburses professional earnings to mobile wallet |
| **Transaction Status Query** | `POST` | `/mpesa/transactionstatus/v1/query` | Queries status of any M-Pesa transaction reference |
| **Account Balance Query** | `POST` | `/mpesa/accountbalance/v1/query` | Checks Paybill / B2C utility account float balance |
| **Reversal Request** | `POST` | `/mpesa/reversal/v1/request` | Reverses erroneous customer transaction |

### 6.4 STK Push Password Generation Formula
The `Password` parameter for STK push requests is generated dynamically using standard Base64 encoding:
$$\text{Timestamp} = \text{strftime}("\%Y\%m\%d\%H\%M\%S", \text{gmtime}())$$
$$\text{RawString} = \text{MPESA\_SHORTCODE} + \text{MPESA\_PASSKEY} + \text{Timestamp}$$
$$\text{Password} = \text{Base64Encode}(\text{RawString})$$

---

## 7. Ingress Webhook Security & Callback Verification

Because payment callbacks originate across the public internet, webhook ingress represents a critical security perimeter. Group E establishes a four-layer ingress defense.

### 7.1 Layer 1: Network IP Whitelisting
Safaricom Daraja delivers production webhooks exclusively from dedicated corporate IP CIDR subnets. Requests originating from any other IP address must be dropped immediately.
- **Enforced CIDR Subnets**:
  - `196.201.214.200/29`
  - `196.201.214.208/29`
  - `196.201.213.114/32`
  - `196.201.214.0/24`
- **Enforcement Point**: Managed at the reverse proxy (Cloudflare / Nginx) and verified inside FastAPI middleware (`X-Forwarded-For` inspection against trusted proxy headers). Non-matching requests receive `403 Forbidden` and are logged in `security_events`.

### 7.2 Layer 2: Transport Security (HTTPS TLS 1.2+)
Safaricom terminates webhooks only to valid, publicly accessible HTTPS endpoints backed by a trusted Certificate Authority (CA).
- Minimum TLS Version: TLS 1.2 (TLS 1.3 preferred).
- Cipher Suites: Modern AEAD ciphers only (`ECDHE-ECDSA-AES128-GCM-SHA256`, `ECDHE-RSA-AES128-GCM-SHA256`).
- Self-signed certificates are rejected by Safaricom's webhook dispatch infrastructure.

### 7.3 Layer 3: Payload Signature & Webhook Secret Validation
To prevent IP spoofing or internal network injection:
1. Webhooks URLs are provisioned with an unpredictable cryptographic query parameter secret:
   `https://api.psychhub.co.ke/v1/payments/mpesa/callback?secret=${MPESA_WEBHOOK_SECRET}`
2. Ingress middleware validates the secret using timing-attack-resistant comparison:
   ```python
   import hmac
   if not hmac.compare_digest(request.query_params.get("secret", ""), settings.MPESA_WEBHOOK_SECRET):
       raise HTTPException(status_code=401, detail="Invalid webhook signature token")
   ```

### 7.4 Layer 4: Strict Sub-3000ms Ingress SLA
Safaricom Daraja imposes a hard **5,000ms timeout** on webhook HTTP responses. If PsychHub fails to respond within 5 seconds, Safaricom assumes delivery failure and initiates rapid retries, resulting in concurrency race conditions and duplicate processing risks.
- **Architectural Solution**: Decouple receipt acknowledgment from financial settlement.
- **Fast Ingress Path (< 500ms execution)**:
  1. Receive HTTP POST callback payload.
  2. Parse `CheckoutRequestID` and `ResultCode`.
  3. Derive deterministic `idempotency_key = f"mpesa_stk_{CheckoutRequestID}_{ResultCode}"`.
  4. Perform atomic insert into `provider_events` with `processing_status = 'received'`.
  5. Commit transaction immediately.
  6. Return `HTTP 200 OK` `{ "ResultCode": 0, "ResultDesc": "Callback received successfully" }` to Safaricom.
  7. Enqueue background settlement worker job (`Job: payments.process_provider_event`).

---

## 8. Payment State Management & Strict Domain Decoupling

### 8.1 Decoupled State Machine Architecture
Payment states in BE-WS10 are completely decoupled from domain entity states (Group D booking states and Group C enrolment states). Under no circumstances may payment code directly update `bookings.status` or `enrolments.status`.

```mermaid
stateDiagram-v2
    [*] --> initiated: Payment Intent Created
    initiated --> pending: STK Push Dispatched / Prompt Sent
    initiated --> failed: Dispatch Failure / Invalid MSISDN
    pending --> completed: ResultCode 0 (Verified Callback / Polling)
    pending --> failed: ResultCode != 0 (e.g. 1 Insufficient Funds, 1037 Timeout)
    pending --> cancelled: ResultCode 1032 (User Abort / Cancelled)
    pending --> expired: Provider Query Confirmed Timeout
    completed --> refunded: Refund Processed & Settled
    failed --> [*]: Terminal Failure
    cancelled --> [*]: Terminal Cancellation
    expired --> [*]: Terminal Expiration
    refunded --> [*]: Terminal Settlement
```

### 8.2 State Transition Guard Matrix

| Source State | Event Trigger | Target State | Guard Conditions / Rules | Side Effects & Actions |
|---|---|---|---|---|
| `[*] ` | `POST /payments/initiate` | `initiated` | Obligation exists & is `pending` | Payment record created; reference assigned |
| `initiated` | Daraja ResponseCode `0` | `pending` | Valid `CheckoutRequestID` received | Update `payment_reference = CheckoutRequestID` |
| `initiated` | Daraja Network Error | `failed` | HTTP 5xx or connection timeout | Set `failure_reason`; notify caller |
| `pending` | Callback ResultCode `0` | `completed` | Amount matches; signature verified | Trigger allocation engine; publish domain event |
| `pending` | Callback ResultCode `1032`| `cancelled` | Payer explicitly cancelled prompt | Record cancellation; release reservation if last attempt |
| `pending` | Callback ResultCode `1037`| `failed` | Timeout / phone unreachable | Set `failure_reason = 'DS timeout'` |
| `pending` | Callback ResultCode `1` | `failed` | Insufficient wallet balance | Set `failure_reason = 'Insufficient funds'` |
| `completed` | Approved Refund Executed | `refunded` | `refund_amount <= payment.amount` | Create `refunds` row; post general ledger reversal |

### 8.3 Isolation from Downstream Domains
1. **One-Way Asynchronous Boundary**: Group E publishes domain events (`payment.fulfilled`, `payment.failed`, `payment.refunded`). Group C and Group D subscribe to these events and update their own domain models independently.
2. **Crash Resilience**: If downstream booking creation fails (e.g. database error in Group D), the payment remains `completed`. The funds are credited to the user's account or held for automatic refund. Money is never lost or orphaned due to downstream application bugs.

---

## 9. Idempotency & Duplicate Callback Protection

Because telecommunication networks experience packet retransmissions and Safaricom aggressively retries unacknowledged webhooks, duplicate callbacks are a normal operational reality. Group E implements a **4-tier defense-in-depth idempotency strategy**.

```
Inbound Webhook Callback from Safaricom
                 │
                 ▼
┌────────────────────────────────────────────────────────┐
│ TIER 1: INGRESS UNIQUE IDEMPOTENCY KEY                 │
│ Check `uq_provider_events_idempotency_key`             │
│ Key: "mpesa_stk_{CheckoutRequestID}_{ResultCode}"       │
└────────────────┬───────────────────────────────────────┘
                 │
      Duplicate? ├──► YES: Log duplicate, Rollback, Return HTTP 200 OK (Suppress Retry)
                 │
                 ▼ NO (New Event)
┌────────────────────────────────────────────────────────┐
│ Insert into `provider_events` (status='received')      │
│ Return HTTP 200 OK (< 3000ms)                          │
└────────────────┬───────────────────────────────────────┘
                 │
                 ▼ Asynchronous / Worker Handoff
┌────────────────────────────────────────────────────────┐
│ TIER 2: ROW-LEVEL PESSIMISTIC LOCKING                  │
│ SELECT * FROM payments WHERE payment_reference = ...   │
│ FOR UPDATE                                             │
└────────────────┬───────────────────────────────────────┘
                 │
Already Settled? ├──► YES: Event marked 'duplicate', Terminate processing
                 │
                 ▼ NO (Status is 'pending')
┌────────────────────────────────────────────────────────┐
│ TIER 3: ENTITY UNIQUE CONSTRAINTS                      │
│ - PaymentAllocation inserted                           │
│ - ProfessionalEarning (`uq_prof_earnings_alloc_id`)   │
└────────────────┬───────────────────────────────────────┘
                 │
                 ▼
┌────────────────────────────────────────────────────────┐
│ TIER 4: GENERAL LEDGER TRANSACTION UNIQUENESS          │
│ `uq_ledger_transactions_transaction_reference`        │
│ Reference: "TXN-PAY-{MpesaReceiptNumber}"             │
└────────────────────────────────────────────────────────┘
```

### 9.1 Tier 1: Ingress Unique Constraint
- Table: `provider_events` (`idempotency_key` VARCHAR(128) UNIQUE).
- Derivation Formulas:
  - STK Push: `mpesa_stk_{CheckoutRequestID}_{ResultCode}`
  - C2B Confirmation: `mpesa_c2b_{TransID}_{TransAmount}`
  - B2C Result: `mpesa_b2c_{TransactionID}_{ReceiverPartyPublicName}`
- When an identical webhook arrives, the unique constraint causes PostgreSQL to raise an `IntegrityError`. The transaction rolls back, logs a warning, and immediately returns `HTTP 200 {"ResultCode": 0, "ResultDesc": "Duplicate callback suppressed"}` to instruct Safaricom to cease retrying.

### 9.2 Tier 2: Row-Level Locking (`SELECT FOR UPDATE`)
When the settlement worker processes an event:
```sql
SELECT * FROM payments 
WHERE payment_reference = :checkout_request_id 
FOR UPDATE;
```
If two workers execute concurrently on identical references, one worker acquires the row lock while the second waits. When the second worker gains access, it evaluates:
```python
if payment.status in ("completed", "refunded"):
    logger.info("Payment %s already finalized. Skipping duplicate execution.", payment.id)
    return
```

### 9.3 Tier 3: Domain Entity Unique Constraints
- `uq_professional_earnings_allocation_id` on `professional_earnings.allocation_id`: Guarantees that a payment allocation can generate at most one earning record, preventing double-crediting of therapists.
- `uq_payout_items_earning_id` on `payout_items.earning_id`: Guarantees an earning item cannot be paid out twice.

### 9.4 Tier 4: General Ledger Reference Uniqueness
- `uq_ledger_transactions_transaction_reference` on `ledger_transactions.transaction_reference`.
- Deterministic journal references (`TXN-PAY-{MpesaReceiptNumber}`) guarantee that even in catastrophic application failure, the double-entry accounting ledger will reject duplicate journal postings.

---

## 10. Payment Allocation & Fulfilment Engine

### 10.1 Allocation Mechanics
The allocation engine bridges completed `payments` to `financial_obligations` via `payment_allocations`.

1. **Amount Verification**:
   - Compare `Payment.amount` with `FinancialObligation.amount_due - FinancialObligation.amount_paid`.
   - Ensure currencies match identically (`'KES'`).
2. **Partial vs Full Allocation**:
   - **Full Payment (`payment.amount >= balance_due`)**:
     - Insert `PaymentAllocation(allocated_amount = balance_due)`.
     - Update `FinancialObligation.amount_paid += balance_due`.
     - Update `FinancialObligation.status = 'paid'`.
     - If `payment.amount > balance_due` (overpayment), record the excess as an unallocated customer credit balance or credit to `2100` (Customer Unearned Revenue).
     - Emit `payment.fulfilled` domain event.
   - **Partial Payment (`payment.amount < balance_due`)**:
     - Insert `PaymentAllocation(allocated_amount = payment.amount)`.
     - Update `FinancialObligation.amount_paid += payment.amount`.
     - Update `FinancialObligation.status = 'partially_paid'`.
     - **No fulfilment domain event is emitted**. Entitlement remains withheld until the full balance is satisfied.

### 10.2 Absolute Prohibition of Browser-Redirect Fulfilment
- **Vulnerability**: In standard web checkouts, clients return to a return URL (e.g. `GET /booking/success?status=success`). Relying on this client-side signal allows malicious users to forge parameters and gain free appointments or courses.
- **PsychHub Enforcement**:
  - The return URL displayed to the user serves **only** as a visual polling screen ("Waiting for payment confirmation from Safaricom...").
  - The frontend polls an authenticated endpoint `GET /v1/payments/{payment_id}/status`.
  - Entitlement (confirming booking, activating enrolment) is executed **exclusively** on the backend upon cryptographically validated provider callback or confirmed status query.

### 10.3 Domain Event Publication (`payment.fulfilled`)
Upon successful full allocation, the service publishes an immutable CloudEvents-compliant domain event via the transactional outbox:
```json
{
  "event_id": "evt_7f8a9b0c-1d2e-3f4a-5b6c-7d8e9f0a1b2c",
  "event_type": "payment.fulfilled",
  "timestamp": "2026-11-10T15:30:00Z",
  "producer": "psychhub.backend.payments",
  "data": {
    "payment_id": "f47ac10b-58cc-4372-a567-0e02b2c3d479",
    "payment_reference": "ws_CO_101120261520363925",
    "mpesa_receipt": "SK12AB34CD",
    "obligation_id": "c9a646d3-9c61-4cc9-bc55-c22f6479e001",
    "obligation_type": "session_booking",
    "target_type": "slot_reservation",
    "target_id": "d8e2f3a4-b5c6-4d7e-8f9a-0b1c2d3e4f5a",
    "payer_user_id": "a1b2c3d4-e5f6-7a8b-9c0d-1e2f3a4b5c6d",
    "amount_settled": "3500.00",
    "currency": "KES"
  }
}
```

---

## 11. Refunds, Reversals & Dispute Management

### 11.1 Refund Rules & Invariants
- **Hard Refund Ceiling**: The database and application strictly enforce that total refunds against a payment cannot exceed the settled amount:
  $$\sum \text{Refund.amount} \le \text{Payment.amount}$$
- **Allocation Traceability**: Every refund must reference both `payment_id` and the specific `payment_allocation_id` being reversed.
- **Audit Justification**: `reason` and `requested_by_user_id` are mandatory. Refunds exceeding KES 10,000.00 require dual authorization (`approved_by_user_id` must reference a finance manager).

### 11.2 Reversal Execution Workflows
1. **Administrative Approval**: Finance manager reviews and approves refund (`refunds.status = 'approved'`).
2. **Provider Dispatch**:
   - For recent transactions: Dispatch Safaricom Reversal API (`/mpesa/reversal/v1/request`).
   - For older transactions or policy credits: Dispatch via M-Pesa B2C payout or credit to client wallet.
3. **Ledger Reversal**: Group E posts an offsetting balanced general ledger transaction (debiting `5100 Refunds Expense` and crediting `1000 Cash Clearing`).
4. **Access Revocation**: Group E emits `payment.refunded`. Group C revokes programme enrolment; Group D cancels associated booking.

---

## 12. Failure Modes, Timeouts & Exception Handling

### 12.1 M-Pesa ResultCode Taxonomy & System Actions

| ResultCode | Safaricom Description | PsychHub Interpretation | System Action |
|---|---|---|---|
| `0` | Success | Completed payment | Settle payment, allocate obligation, post ledger, emit `payment.fulfilled`. |
| `1` | Insufficient Funds | Payer wallet has inadequate float | Transition payment to `failed`; failure_reason recorded; obligation remains `pending`. |
| `1032` | Request Cancelled by User | User pressed "Cancel" on phone prompt | Transition payment to `cancelled`; obligation remains `pending` for retry. |
| `1037` | DS Timeout / Unreachable | Phone turned off or out of coverage | Transition payment to `failed`; prompt user to verify phone network. |
| `2001` | Invalid Initiator / PIN | Wrong M-Pesa PIN entered | Transition payment to `failed`; prompt retry. |
| `OTHER` | Miscellaneous telecom error | Gateway technical error | Transition payment to `failed`; log diagnostic details for support review. |

### 12.2 Active Polling Fallback (STK Query)
Telecom dropped packets occasionally prevent Safaricom webhooks from reaching PsychHub.
- A background worker (`Job: payments.stk_status_polling`) sweeps all payments in `pending` status where `created_at <= (now() - 90 seconds)`.
- Dispatches `/mpesa/stkpushquery/v1/query`.
- If the query confirms `ResultCode == 0`, the transaction is settled identically to webhook receipt.
- If the query confirms `ResultCode == "1037"` or timeout, the transaction transitions to `expired` / `failed`.

---

## 13. Reconciliation, Clearing & Audit Trails

### 13.1 Daily Three-Way Matching
Every 24 hours at 02:00 UTC, the automated reconciliation engine executes a three-way clearing audit:
1. **Provider Data**: Safaricom M-Pesa Paybill / B2C statement extract (via Statement API).
2. **Platform Records**: PsychHub `payments` and `payouts` records.
3. **General Ledger**: Postings in Account `1000` (Cash & Payment Clearing).

$$\text{Discrepancy} = \text{Actual Gateway Total} - \text{Expected Ledger Total}$$
- If $\text{Discrepancy} = 0.00$: Create `ReconciliationRecord` with `status = 'balanced'`.
- If $\text{Discrepancy} \ne 0.00$: Create `ReconciliationRecord` with `status = 'discrepancy_found'`, trigger high-priority alert to Group F (Admin Support), and lock affected settlement batch from automated payout.

### 13.2 Sensitive Data Redaction & PII Standards
In compliance with the Kenya Data Protection Act (DPA) 2019 and PCI-DSS:
- PII (phone numbers, full names) in application logs must be masked: `2547****1234`.
- Payment descriptions in M-Pesa SMS and ledger narratives must **never** disclose therapy specializations or clinical diagnoses (e.g., use "PsychHub Wellness Consultation", never "Trauma/Addiction Session").
- Gateway secrets and encryption keys are strictly excluded from logs, error responses, and database rows.

---

## 14. Cross-Group Integration Contracts

### 14.1 Summary of Cross-Group Interfaces

| Group | Stream | Inbound Contract to Group E | Outbound Contract from Group E |
|---|---|---|---|
| **Group A** | Shared Foundation | DB Session (`AsyncSession`), RLS context injection, background job runners | Standard RFC 7807 error envelopes, CloudEvents v1.0 domain messages |
| **Group B** | Identity & Access | Payer User ID, verified practitioner profile, phone normalization standard | Payment transaction history, billing profiles |
| **Group C** | Marketplace | Programme purchase obligation requests | `payment.programme_purchased`, `payment.programme_refunded` |
| **Group D** | Bookings | Slot reservation obligation requests (15-min TTL) | `payment.booking_settled`, `payment.booking_refunded` |
| **Group F** | Operations/Admin | Notification delivery triggers, admin escalation tickets | Notification payloads (receipts, failures), reconciliation alerts |

---

## 15. Non-Functional Requirements, SLAs & Compliance

1. **Webhook Ingress Latency**: $\le 300\text{ms}$ median, $\le 3,000\text{ms}$ 99th percentile (Safaricom timeout is 5,000ms).
2. **Availability**: 99.95% uptime for payment ingress endpoints.
3. **Precision**: Fixed-point `Numeric(12, 2)` throughout; zero floating-point arithmetic.
4. **Regulatory Adherence**: Central Bank of Kenya (CBK) National Payment System Act guidelines; Kenya DPA 2019 clinical confidentiality standards.

---

## 16. Testing Strategy & Verification Matrix

### 16.1 Test Suite Organization
1. **Unit Tests (`database/tests/payments/test_obligations.py`)**:
   - Obligation creation, positive amount checks, status transitions.
   - MSISDN normalization across all Kenyan carrier prefixes.
2. **Integration Tests (`database/tests/payments/test_mpesa_integration.py`)**:
   - Mock Daraja HTTP server simulating STK Push responses, query responses, and network timeouts.
   - OAuth token caching and thread-safe rotation.
3. **Idempotency Tests (`database/tests/finance/test_payment_idempotency.py`)**:
   - Concurrent delivery of duplicate webhooks; assertion of single `payment_allocations` insertion and single ledger posting.
4. **Allocation Tests (`database/tests/payments/test_allocations.py`)**:
   - 1:1, 1:N split, partial payment with withholding of fulfilment signals.
   - Rejection of browser-redirect entitlement.

---

## 17. Conclusion & Traceability
This engineering specification provides the authoritative technical baseline for BE-WS10. It establishes a robust, telecom-aware, idempotent financial processing architecture while respecting all Wave 1 implementation restrictions.
