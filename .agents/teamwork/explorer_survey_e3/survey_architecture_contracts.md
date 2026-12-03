# System Architecture & Cross-Group Interface Contracts Survey
**PsychHub Phase 6 Backend Engineering — Group E (Payments, Billing & Financial Ledgers)**

- **Document Identifier**: `PSYCHHUB-P6-WS10-WS11-ARCH-SURVEY-01`
- **Agent Identity**: `explorer_survey_e3` (Architecture & Cross-Group Contracts Investigator)
- **Working Directory**: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_survey_e3`
- **Target Specification Package**: `docs/specifications/phase6/group_e/`
- **Date / Timestamp**: 2026-11-10T15:20:00Z
- **Integrity Mode**: Development (Read-Only Investigation & Architectural Specification)
- **Governing Baselines**:
  - Phase 1 Product Definition & Functional Requirements
  - Phase 2 Functional Specification
  - Phase 3 Business Logic & Operational Workflows (Commercial Working Proposal)
  - Phase 4 Technical Architecture Specification
  - Phase 5 Database Engineering Consolidated Baseline v1.0
  - Phase 6 Backend Engineering Master Plan v1.0
  - Phase 6 Multi-Agent Parallel Execution Strategy v1.0
  - G0 Reference Reconciliation & Implementation Readiness Audit

---

## 1. Executive Summary & Architectural Context

### 1.1 Programme Structure & Governance Authority
The PsychHub Phase 6 Backend Engineering Programme is executed under the central architectural authority of **Agent 00 (Backend Lead / Chief Architect)** on behalf of **PrimeTech Kenya / PrimeTech Nexus**. The programme decomposes backend platform delivery into six parallel execution groups (Groups A through F) supported by an independent integration and verification track (Group G / Agent G1-G3).

**Group E** is the authoritative domain owner for:
1. **BE-WS10: Payments & Transaction Processing Specification** (Financial obligations, customer payment initiation, Safaricom Daraja M-Pesa integration, callback verification, payment state lifecycle, allocation engine, fulfilment signals, refunds, and reconciliation).
2. **BE-WS11: Subscriptions, Commissions & Payouts Specification** (Professional subscription tiers, recurring billing periods, invoice generation, platform commission calculation, processing-fee allocation, double-entry general ledger integration, professional earnings accumulation, payout batches, disbursement status, and financial auditability).

### 1.2 Wave 1 Scope & Operational Constraints
In accordance with the **Phase 6 Multi-Agent Parallel Execution Strategy v1.0** and the **Phase 6 Master Plan**, Group E is operating within **Wave 1: Foundation Implementation plus Domain Specification**:
- **Read-Only Rigor**: No application runtime code is implemented; no live payment checkout is deployed; no database schemas or Alembic migrations are created or modified.
- **Consumption of Authoritative Baseline**: Group E directly consumes the existing `psychhub_db` standalone package baseline (v0.1.0) established in Phase 5 (`031e6e8c762e_initial_schema.py`). ORM models, tables, constraints, and migration histories must **never** be duplicated or modified.
- **Strict Separation of Concerns**: Payment transaction states (`payments`) must remain strictly isolated from domain consumption states (such as `bookings.status` and `enrolments.status`).
- **Prohibition of Browser-Redirect Fulfilment**: Under zero circumstances may entitlement or booking confirmation be granted based on a client-side redirect or browser return URL. Entitlement requires verified provider payment evidence.
- **Balanced Double-Entry Accounting**: All posted financial transactions must balance to zero per currency across debits and credits ($\sum \text{Debits} = \sum \text{Credits}$). Posted ledger entries are strictly immutable.
- **Policy Isolation**: Disputed commercial figures between Phase 3 working proposals and Phase 5 seeds are catalogued in an explicit Commercial Discrepancy Register and Unresolved Decision Register, preventing unapproved tariffs from being hard-coded as binding logic.

---

## 2. Group A Integration Boundaries & Shared Infrastructure Contracts

Group A delivers **BE-WS01 (Backend Foundation & Shared Infrastructure)** and the shared foundation components of **BE-WS13 (Background Jobs & Async Orchestration)**. Group E consumes Group A's infrastructure contracts as defined below.

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                       GROUP A: SHARED INFRASTRUCTURE                        │
├───────────────────┬───────────────────┬──────────────────┬──────────────────┤
│ Database Session  │ RLS Context       │ API Envelopes &  │ Background Jobs  │
│ & Transactions    │ Propagation       │ Error Handling   │ & Schedulers     │
└─────────┬─────────┴─────────┬─────────┴────────┬─────────┴────────┬─────────┘
          │                   │                  │                  │
          ▼                   ▼                  ▼                  ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                          GROUP E: FINANCIAL DOMAIN                          │
│   (BE-WS10: Payments & M-Pesa  |  BE-WS11: Subscriptions, Ledger & Payouts) │
└─────────────────────────────────────────────────────────────────────────────┘
```

### 2.1 Database Session Lifecycle & Transaction Architecture
- **Package Reference**: `database/src/psychhub_db/core/session.py`
- **Session Factory**: `SessionLocal = sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False, class_=Session)`
- **Session Acquisition Invariants**:
  1. `autoflush=False`: Mandated across all financial services to prevent premature flushes before multi-step financial validations (e.g., verifying allocation limits before updating obligation amounts).
  2. `expire_on_commit=False`: Preserves ORM instance attributes in memory following commits, enabling Pydantic API response serializers to access financial entity fields without triggering unnecessary secondary SQL round-trips.
- **Transaction Context Manager**:
  Group E consumes `psychhub_db.core.session.transaction_context`:
  ```python
  from psychhub_db.core.session import transaction_context

  with transaction_context(
      user_id=payer_user_id,
      role="client",
      tenant_id=None,
      read_only=False
  ) as session:
      # Atomic execution: Payment creation, obligation allocation, ledger entry
      ...
  ```
- **Nested Transactions & Savepoints**: When executing multi-step operations (e.g., handling a batch of payout items where individual item failures should not abort the entire batch), Group E utilizes `session.begin_nested()` to create SQL `SAVEPOINT`s. If an individual payout item validation fails, that specific savepoint is rolled back while allowing the parent transaction to proceed.
- **Rollback Semantics**: Any unhandled exception escaping a `transaction_context` block triggers an immediate, automatic SQL `ROLLBACK`, guaranteeing that orphaned payments, unallocated funds, or half-posted ledger entries are never committed to PostgreSQL.

### 2.2 PostgreSQL Row-Level Security (RLS) Context Propagation
- **Mechanism**: PostgreSQL transaction-local configuration via `set_config(name, value, is_local=true)`
- **Configuration Keys**:
  - `app.current_user_id`: UUID string of the authenticated user
  - `app.current_role`: Role identifier (`'client'`, `'professional'`, `'finance_manager'`, `'admin'`, `'super_admin'`)
  - `app.current_tenant_id`: Multi-tenant boundary identifier (reserved for organizational accounts)
- **Connection Pool Leakage Prevention**:
  Connection pooling in SQLAlchemy (using QueuePool) reuses underlying TCP sockets. To prevent cross-request context leakage:
  1. `is_local=true` ensures variables revert automatically at the end of the transaction (`COMMIT` or `ROLLBACK`).
  2. The pool listener in `psychhub_db.core.engine` executes `RESET ALL;` on connection checkin.
- **Execution Context for Group E Webhooks & Background Workers**:
  - **M-Pesa Webhook Ingress**: Provider callbacks from Safaricom originate outside user sessions. The callback handler initializes `transaction_context` with `user_id=None`, `role='system'`, bypassing client-specific RLS to insert `provider_events` and reconcile payments.
  - **Payout Disbursement Worker**: Background batch payout jobs run under `role='finance_manager'`, granting read access across all accrued `professional_earnings` and write access to `payouts` and `ledger_transactions`.

### 2.3 Unified API Error Envelopes
Group E adheres to Group A's canonical API response and error specification:

```json
{
  "error": {
    "code": "PAYMENT_OBLIGATION_EXPIRED",
    "message": "The reservation window for this session booking has expired.",
    "details": [
      {
        "field": "obligation_id",
        "issue": "Obligation status is cancelled due to reservation expiration at 2026-11-10T14:45:00Z."
      }
    ],
    "request_id": "req_8f1a2c3d4e5b6a7c",
    "timestamp": "2026-11-10T15:20:00Z"
  }
}
```

#### Financial HTTP Status Code Mapping:
| HTTP Status | Error Code Pattern | Application Scenario in Group E |
|---|---|---|
| **400 Bad Request** | `INVALID_PAYMENT_PAYLOAD` | Invalid phone number format, non-positive payment amount, unsupported currency. |
| **401 Unauthorized** | `AUTHENTICATION_REQUIRED` | Missing or invalid Bearer token / session cookie when initiating payment. |
| **403 Forbidden** | `FINANCIAL_ACCESS_DENIED` | Non-finance user attempting to trigger payout batches or view other users' ledger entries. |
| **404 Not Found** | `OBLIGATION_NOT_FOUND` | Specified `obligation_id` does not exist or does not belong to the debtor. |
| **409 Conflict** | `DUPLICATE_PAYMENT_REFERENCE` | Attempting to initiate payment with an existing `payment_reference` or duplicate idempotency key. |
| **422 Unprocessable** | `UNBALANCED_LEDGER_TRANSACTION` | General ledger transaction debits do not equal credits for a posted transaction. |
| **502 Bad Gateway** | `PROVIDER_COMMUNICATION_FAILURE` | Safaricom Daraja API returns 500 or network connection times out during STK push dispatch. |
| **504 Gateway Timeout** | `PROVIDER_TIMEOUT` | Safaricom OAuth or checkout dispatch exceeds platform connection timeout (10 seconds). |

### 2.4 Pagination, Filtering & Sorting Conventions
All Group E financial list endpoints (`GET /v1/payments`, `GET /v1/invoices`, `GET /v1/payouts`, `GET /v1/ledger/accounts`) follow Group A's query standards:

- **Query Parameters**:
  - `page`: 1-indexed integer (default: `1`)
  - `page_size`: Number of records per page (default: `20`, maximum: `100`)
  - `sort_by`: Target column name (e.g., `created_at`, `amount`, `status`)
  - `sort_order`: `'asc'` or `'desc'` (default: `'desc'`)
  - `from_date`: ISO 8601 UTC timestamp filter (`created_at >= from_date`)
  - `to_date`: ISO 8601 UTC timestamp filter (`created_at <= to_date`)
  - `status`: Multi-value enum filter (e.g., `?status=completed&status=pending`)
  - `currency`: ISO 4217 currency filter (`KES`, `USD`)
- **Pagination Response Envelope**:
  ```json
  {
    "items": [ ... ],
    "pagination": {
      "page": 1,
      "page_size": 20,
      "total_items": 142,
      "total_pages": 8,
      "has_next": true,
      "has_prev": false
    }
  }
  ```

### 2.5 Audit Event Envelopes
- **Model Reference**: `psychhub_db.models.audit.AuditEvent` (Table: `audit_events`)
- Group E publishes immutable audit records for all high-impact financial transitions:
  - `payment.initiated`
  - `payment.callback_verified`
  - `payment.failed`
  - `refund.approved`
  - `refund.processed`
  - `payout.batch_created`
  - `payout.dispatched`
  - `ledger.transaction_posted`
  - `ledger.transaction_voided`
- **Envelope Structure**:
  ```json
  {
    "event_type": "finance.payout.dispatched",
    "actor_user_id": "9b1a2c3d-4e5f-6a7b-8c9d-0e1f2a3b4c5d",
    "actor_role": "finance_manager",
    "action": "dispatch_payout_batch",
    "resource_type": "payout",
    "resource_id": "pout_7a8b9c0d1e2f3a4b",
    "outcome": "success",
    "correlation_id": "c7a8b9c0-d1e2-4f3a-8b9c-0d1e2f3a4b5c",
    "ip_address": "197.232.45.12",
    "user_agent": "Mozilla/5.0 ...",
    "metadata_json": {
      "payout_reference": "POUT-20261110-001",
      "total_amount": "45000.00",
      "currency": "KES",
      "item_count": 12,
      "provider": "mpesa_b2c"
    }
  }
  ```

### 2.6 Domain Event Envelopes (Asynchronous Messaging)
Domain events emitted by Group E adhere to Group A's standardized message contract:
```json
{
  "event_id": "evt_5c6d7e8f-9a0b-1c2d-3e4f-5a6b7c8d9e0f",
  "event_type": "payment.allocation.settled",
  "producer": "backend.modules.payments",
  "timestamp": "2026-11-10T15:20:00.123456Z",
  "correlation_id": "corr_1a2b3c4d-5e6f-7a8b-9c0d-1e2f3a4b5c6d",
  "causation_id": "cbe_9f8e7d6c-5b4a-3f2e-1d0c-9b8a7f6e5d4c",
  "schema_version": "1.0",
  "payload": {
    "payment_allocation_id": "alloc_3a4b5c6d-7e8f-9a0b-1c2d-3e4f5a6b7c8d",
    "payment_id": "pay_1f2e3d4c-5b6a-7f8e-9d0c-1b2a3c4d5e6f",
    "obligation_id": "ob_9a8b7c6d-5e4f-3a2b-1c0d-9e8f7a6b5c4d",
    "target_type": "programme",
    "target_id": "prog_4f1c9d2e-3b5a-4e81-9c6d-1a2b3c4d5e6f",
    "debtor_user_id": "usr_8a3d5f6b-7c1e-4a92-b5e1-2a3b4c5d6e7f",
    "allocated_amount": "4500.00",
    "currency": "KES"
  }
}
```

### 2.7 Background Job Interfaces & Workers
Group E defines asynchronous job specifications executed by Group A's background worker runner:
1. `Job: payments.stk_status_polling`
   - Trigger: Runs every 30 seconds for initiated STK push payments where `created_at <= (now() - 60s)` and status is still `initiated` / `pending`.
   - Action: Calls Safaricom STK Push Query API to actively reconcile dropped callbacks.
2. `Job: subscriptions.billing_cycle_sweep`
   - Trigger: Scheduled daily at 00:05 UTC.
   - Action: Scans `professional_subscriptions` where `current_period_end <= now()`. Evaluates renewal, creates renewal `financial_obligations`, transitions non-renewed to `past_due` or `expired`.
3. `Job: payouts.batch_execution_sweep`
   - Trigger: Scheduled according to approved payout frequency (e.g., bi-monthly or monthly).
   - Action: Identifies professionals with accrued earnings exceeding the minimum payout threshold (`total_amount >= 1000.00 KES`), generates balanced draft `payouts`, and awaits Finance review/dispatch.
4. `Job: finance.daily_reconciliation_runner`
   - Trigger: Scheduled daily at 02:00 UTC for previous calendar day.
   - Action: Reconciles total recorded M-Pesa collections against Safaricom statement APIs and internal ledger postings, logging results in `reconciliation_records`.

### 2.8 Configuration Management & Secrets Handling
Group E reads configuration via Pydantic BaseSettings, backed by environment variables (e.g. `backend.env`):
- `MPESA_ENVIRONMENT`: `'sandbox'` | `'production'`
- `MPESA_CONSUMER_KEY`: Safaricom Daraja OAuth App Key (Secret)
- `MPESA_CONSUMER_SECRET`: Safaricom Daraja OAuth App Secret (Secret)
- `MPESA_PASSKEY`: Lipa Na M-Pesa Online Passkey (Secret)
- `MPESA_SHORTCODE`: Business Paybill or Till Number (e.g. `7960790`)
- `MPESA_CALLBACK_URL`: Public HTTPS webhook URL for STK push
- `MPESA_WEBHOOK_SECRET`: HMAC signature or secret query parameter token
- `MPESA_B2C_INITIATOR_NAME`: Safaricom B2C API operator username
- `MPESA_B2C_SECURITY_CREDENTIAL`: RSA-encrypted operator password
- **Strict Invariant**: Secrets are **never** logged, never returned in API envelopes, and never stored in the database. `payment_providers.configuration_ref` stores an external reference string (e.g., `'config/mpesa_c2b'`), never credentials.

---

## 3. Domain Stream Cross-Group Contracts (Groups B, C, D, F)

```
       ┌────────────────────────┐         ┌────────────────────────┐
       │        GROUP B         │         │        GROUP C         │
       │   Identity & Access    │         │  Marketplace/Learning  │
       └───────────┬────────────┘         └───────────┬────────────┘
                   │ Payer/Professional              │ Programme Purchase
                   │ Verification                     │ & Enrolment Fulfilment
                   ▼                                  ▼
       ┌───────────────────────────────────────────────────────────┐
       │                 GROUP E: FINANCIAL DOMAIN                 │
       │             Obligations, Payments & Ledger                │
       └───────────────────┬──────────────────┬────────────────────┘
                           │                  │
    Session Booking Oblig. │                  │ Payment/Payout Alerts
    & Confirmation Signal  │                  │ & Admin Reviews
                           ▼                  ▼
       ┌────────────────────────┐         ┌────────────────────────┐
       │        GROUP D         │         │        GROUP F         │
       │  Bookings & Sessions   │         │ Notifications & Admin  │
       └────────────────────────┘         └────────────────────────┘
```

### 3.1 Group B (Identity & Access) Contract
Group E depends on Group B for user authentication, principal identity resolution, and professional verification.

#### Payer Identity Contract:
- **Consumer**: Group E (`Payment`, `FinancialObligation`)
- **Producer**: Group B (`User`, `UserProfile`)
- **Data Attributes Required**:
  - `user_id`: UUID
  - `account_status`: Must be `'active'`. Users with `'suspended'` or `'deactivated'` accounts are blocked from initiating payments.
  - `email`: Normalized email for invoicing and receipts.
  - `phone_number`: Stored in MSISDN format.
- **Phone Number Normalization Standard**:
  Group E enforces E.164 / Kenyan MSISDN conversion for M-Pesa:
  - Local inputs: `07XXXXXXXX`, `01XXXXXXXX`, `+2547XXXXXXXX`, `2547XXXXXXXX`
  - Normalized storage/payload format: `2547XXXXXXXX` (12 digits, no leading `+`).
  - Validation Regex: `^(?:254|\+254|0)?([71][0-9]{8})$`

#### Professional Identity & Payout Destination Linkage:
- **Consumer**: Group E (`ProfessionalSubscription`, `ProfessionalEarning`, `Payout`)
- **Producer**: Group B (`ProfessionalProfile`, `ProfessionalAuthorization`)
- **Invariants**:
  1. Professional must have `professional_authorizations.authorization_status == 'authorized'` to earn fees and receive disbursements.
  2. If an authorization expires or is suspended (`authorization_status = 'suspended'`), earnings continue to accrue in `accrued` status, but payout dispatch is blocked (`ck_payout_status`) until re-authorization.
  3. Payout destination phone number must match verified professional KYC records.

---

### 3.2 Group C (Content & Learning / Marketplace) Contract
Group C governs educational programmes, modules, lessons, and learner progress. Group E governs checkout, payment, allocation, and refund accounting.

#### 1. Programme Purchase Obligation Generation (Checkout Flow):
When an authenticated learner clicks "Enrol in Programme" for a paid programme:
- **Initiator**: Group C Checkout Router
- **Handler**: Group E Obligation Service
- **Request Contract**:
  ```json
  {
    "debtor_user_id": "8a3d5f6b-7c1e-4a92-b5e1-2a3b4c5d6e7f",
    "obligation_type": "programme_purchase",
    "target_type": "programme",
    "target_id": "4f1c9d2e-3b5a-4e81-9c6d-1a2b3c4d5e6f",
    "amount_due": "4500.00",
    "currency": "KES"
  }
  ```
- **Response**: Returns newly created `FinancialObligation` record (`status = 'pending'`).

#### 2. Enrolment Fulfilment Signal Contract:
When M-Pesa confirms payment settlement, Group E allocates funds:
- **Signal Mechanism**: Transactional Outbox Domain Event: `payment.programme_purchased`
- **Payload Schema**:
  ```json
  {
    "event_id": "evt_9a8b7c6d-5e4f-3a2b-1c0d-9e8f7a6b5c4d",
    "event_type": "payment.programme_purchased",
    "timestamp": "2026-11-10T15:21:00Z",
    "data": {
      "payment_allocation_id": "3c4d5e6f-7a8b-9c0d-1e2f-3a4b5c6d7e8f",
      "payment_id": "1a2b3c4d-5e6f-7a8b-9c0d-1e2f3a4b5c6d",
      "obligation_id": "2b3c4d5e-6f7a-8b9c-0d1e-2f3a4b5c6d7e",
      "programme_id": "4f1c9d2e-3b5a-4e81-9c6d-1a2b3c4d5e6f",
      "user_id": "8a3d5f6b-7c1e-4a92-b5e1-2a3b4c5d6e7f",
      "allocated_amount": "4500.00",
      "currency": "KES"
    }
  }
  ```
- **Group C Consumer Action**:
  - Inserts `enrolments` record with `payment_allocation_id = data.payment_allocation_id`, `enrolment_type = 'paid'`, `status = 'active'`.
  - Initializes `programme_progress` record (`progress_percentage = 0.00`, `is_completed = False`).
  - **Zero Browser Redirect Rule**: Enrolment is **never** granted via frontend navigation; only receipt of this verified allocation event triggers enrolment creation.

#### 3. Refund & Access Revocation Contract:
- If a learner requests a refund within policy terms, Group E records a `Refund` against the `payment_allocation_id`.
- Group E publishes `payment.programme_refunded` event.
- Group C updates `enrolments.status = 'revoked'`.
- Learner progress records (`programme_progress`, `lesson_progress`) are **frozen in place** for audit integrity; they are never deleted.
- **Therapist-Client Boundary**: In accordance with Phase 5 Baseline Section 7, programme purchase **never** creates a clinical therapist-client relationship.

---

### 3.3 Group D (Clinical & Consultations / Bookings) Contract
Group D governs availability, slot reservations, session bookings, and video meetings. Group E governs the payment obligations, pricing snapshots, cancellation fee splits, and refunds.

#### 1. Booking Slot Reservation & Obligation Contract:
When a client selects a professional service slot:
- **Step 1**: Group D creates a `SlotReservation` (`status = 'reserved'`, with `expires_at = now() + 15 minutes`).
- **Step 2**: Group D invokes Group E to generate a `FinancialObligation`:
  ```json
  {
    "debtor_user_id": "8a3d5f6b-7c1e-4a92-b5e1-2a3b4c5d6e7f",
    "obligation_type": "session_booking",
    "target_type": "slot_reservation",
    "target_id": "res_5b6c7d8e-9f0a-1b2c-3d4e-5f6a7b8c9d0e",
    "amount_due": "3500.00",
    "currency": "KES",
    "due_date": "2026-11-10T15:35:00Z"
  }
  ```

#### 2. Slot Expiry & Abandoned Checkout Invariants:
- The payment window is bounded by `SlotReservation.expires_at`.
- If M-Pesa payment is not completed before `expires_at`:
  - Group D worker releases the slot reservation (`status = 'expired'`).
  - Group E transitions the obligation to `status = 'cancelled'`.
  - If an STK push callback arrives after expiration, Group E marks the payment `completed`, but flags the allocation as `unallocated_credit` or triggers an automated reversal/refund, because the slot can no longer be reserved without conflict.

#### 3. Appointment Confirmation Contract:
When payment is verified within the reservation window:
- Group E allocates payment to obligation (`PaymentAllocation`).
- Group E emits `payment.booking_settled`.
- Group D confirms booking:
  - Updates `SlotReservation.status = 'confirmed'`.
  - Creates `Booking` (`status = 'confirmed'`, `price_snapshot = 3500.00`, `currency_snapshot = 'KES'`).
  - Creates `SessionModel` (`session_status = 'scheduled'`).
  - Provisions `VideoMeeting` (Jitsi room name generation).

#### 4. Session Cancellation, Rescheduling & Refund Rules:
- **Client Cancellation > 24 Hours Prior**:
  - Full refund or 100% platform credit.
  - Group D emits `booking.cancelled_by_client`.
  - Group E creates `Refund` record (`refund_type = 'full'`), posts balanced ledger reversals, and debits `4000` (Platform Commission) and `2000` (Accounts Payable - Professionals) to refund client cash.
- **Late Cancellation (< 24 Hours Prior) or Client No-Show**:
  - Subject to commercial policy sign-off: Professional receives partial or full payout; platform commission is retained; no refund issued to client.
- **Professional Cancellation**:
  - 100% immediate refund to client.
  - Zero earning for professional.

---

### 3.4 Group F (Notifications & Platform Operations) Contract
Group F governs operational communications (email, SMS, in-app push) and platform administration/moderation.

#### 1. Financial Notification Catalogue (Group E Emitter -> Group F Deliverer):
Group E emits notification trigger events consumed by Group F's delivery engine:

| Trigger Event | Template Code (`notification_templates`) | Default Channels | Recipient Role | Subject / Message Summary |
|---|---|---|---|---|
| `payment.stk_push_dispatched` | `payment_stk_prompt` | `in_app` | Client | "M-Pesa STK Prompt Sent: Check your phone to enter PIN." |
| `payment.completed` | `payment_receipt` | `in_app,email,sms` | Client | "Payment Receipt: KES {{amount}} received for {{purpose}} (Ref: {{mpesa_receipt}})." |
| `payment.failed` | `payment_failure_notice` | `in_app,email` | Client | "Payment Failed: Could not process payment (Reason: {{reason}})." |
| `payout.dispatched` | `payout_completed` | `in_app,email,sms` | Professional | "Payout Processed: KES {{amount}} sent to M-Pesa {{destination}}." |
| `subscription.renewed` | `subscription_renewed` | `in_app,email` | Professional | "Subscription Active: Plan {{plan_name}} renewed until {{period_end}}." |
| `subscription.past_due` | `subscription_past_due` | `in_app,email,sms` | Professional | "Action Required: Subscription past due. Please update payment method." |
| `refund.completed` | `refund_notification` | `in_app,email` | Client | "Refund Issued: KES {{amount}} has been refunded for {{purpose}}." |

#### 2. Clinical Privacy in Financial Communications:
In strict compliance with medical ethics and the Kenya Data Protection Act (DPA) 2019:
- Payment receipts and SMS alerts must **never** state confidential clinical diagnoses, therapy focus areas (e.g. "Trauma counselling", "Depression treatment"), or practitioner case notes.
- Notification body templates use neutral professional service labels: *"Payment confirmed for session with {{practitioner_name}}"* or *"PsychHub Mental Wellness Consultation"*.

#### 3. Administrative Review Workflows for Financial Irregularities:
Group E routes high-risk events to Group F's administrative queues:
- **Reconciliation Discrepancy**: When automated daily reconciliation discovers an internal vs provider mismatch $> \text{KES } 0.00$, Group E creates a high-priority ticket in Group F (`category = 'financial_reconciliation'`).
- **AML / Velocity Anomaly**: Multiple failed attempts (>3 within 10 minutes from same IP/phone) triggers a security event and places the payer account under temporary checkout review.
- **Large Payout Review**: Any single payout exceeding KES 50,000.00 requires explicit two-person authorization (`payouts.status = 'scheduled' -> 'under_review'`) before dispatch.

---

## 4. Safaricom Daraja M-Pesa Integration Architecture

Safaricom Daraja is the primary and initial payment gateway for PsychHub. Group E establishes the architecture for inbound collections (C2B / STK Push) and outbound disbursements (B2C).

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                           SAFARICOM DARAJA CLOUD                            │
└───────────────▲─────────────────────────────────────────────┬───────────────┘
                │                                             │
      STK Push  │ 1. ProcessRequest                           │ 3. Asynchronous
      Initiate  │    (OAuth Bearer Token)                     │    Webhook Callback
                │                                             ▼
┌───────────────┴─────────────────────────────────────────────────────────────┐
│                      PSYCHHUB INGRESS API GATEWAY                           │
│  - IP Whitelisting (Safaricom CIDRs)                                        │
│  - HTTPS TLS 1.2+ Enforced                                                  │
│  - Webhook Secret Validation                                                │
└──────────────────────────────────────┬──────────────────────────────────────┘
                                       │
                                       │ 4. Fast Atomic Ingestion (< 3000ms)
                                       ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                       PAYMENTS & IDEMPOTENCY ENGINE                         │
│  1. Check Unique Idempotency Key (mpesa_stk_{CheckoutRequestID}_{ResultCode})│
│  2. Insert into `provider_events` (`processing_status = 'received'`)        │
│  3. Return HTTP 200 {"ResultCode": 0, "ResultDesc": "Success"} to Safaricom │
│  4. Asynchronous / In-Transaction Settlement & Allocation                   │
└─────────────────────────────────────────────────────────────────────────────┘
```

### 4.1 Provider Request & Response Lifecycles

#### 1. OAuth 2.0 Client Credentials Authentication
- **Endpoint**: `https://api.safaricom.co.ke/oauth/v1/generate?grant_type=client_credentials` (Production) / `https://sandbox.safaricom.co.ke/oauth/v1/generate?grant_type=client_credentials` (Sandbox)
- **Authorization**: HTTP Basic Auth (`Base64(MPESA_CONSUMER_KEY + ":" + MPESA_CONSUMER_SECRET)`)
- **Response**: `{ "access_token": "...", "expires_in": "3599" }`
- **Token Cache**: Tokens are cached in memory/Redis with an expiry buffer of 300 seconds (`expires_at = now() + 3299s`) to prevent rate-limit exhaustion.

#### 2. Lipa Na M-Pesa Online (STK Push / Express)
- **Endpoint**: `/mpesa/stkpush/v1/processrequest`
- **Payload Generation**:
  - `Password`: $\text{Base64}(\text{Shortcode} + \text{PassKey} + \text{Timestamp})$ where Timestamp is UTC format `YYYYMMDDHHmmss`.
  - `PartyA`: Payer MSISDN (`2547XXXXXXXX`).
  - `PartyB`: Paybill / Shortcode (e.g., `7960790`).
  - `PhoneNumber`: Payer MSISDN (`2547XXXXXXXX`).
  - `CallBackURL`: Secure public webhook endpoint (`https://api.psychhub.co.ke/api/v1/payments/mpesa/callback`).
  - `AccountReference`: 12-character identifier (e.g., `OBL-12345678`).
  - `TransactionDesc`: Up to 13-character string (e.g., `PsychHubPay`).
- **Synchronous Dispatch Response**:
  ```json
  {
    "MerchantRequestID": "29115-34620561-1",
    "CheckoutRequestID": "ws_CO_101120261520363925",
    "ResponseCode": "0",
    "ResponseDescription": "Success. Request accepted for processing",
    "CustomerMessage": "Success. Request accepted for processing"
  }
  ```
- **State Transition**: `payments.status` transitions from `initiated` to `pending`. `payments.payment_reference` stores `CheckoutRequestID`.

#### 3. STK Push Asynchronous Callback Lifecycle
When the client enters their M-Pesa PIN on their mobile device (or cancels/times out), Safaricom posts an asynchronous HTTP POST payload to `CallBackURL`:
- **Successful Callback Schema**:
  ```json
  {
    "Body": {
      "stkCallback": {
        "MerchantRequestID": "29115-34620561-1",
        "CheckoutRequestID": "ws_CO_101120261520363925",
        "ResultCode": 0,
        "ResultDesc": "The service request is processed successfully.",
        "CallbackMetadata": {
          "Item": [
            { "Name": "Amount", "Value": 4500.00 },
            { "Name": "MpesaReceiptNumber", "Value": "SK12AB34CD" },
            { "Name": "Balance" },
            { "Name": "TransactionDate", "Value": 20261110152105 },
            { "Name": "PhoneNumber", "Value": 254712345678 }
          ]
        }
      }
    }
  }
  ```
- **ResultCode Taxonomy & Handling**:
  | ResultCode | Meaning | Group E Action |
  |---|---|---|
  | `0` | Payment Successful | Extract `MpesaReceiptNumber`, verify amount, update `payments.status = 'completed'`, allocate to obligation, post balanced ledger entry, emit fulfilment event. |
  | `1032` | Request Cancelled by User | Update `payments.status = 'cancelled'`, `failure_reason = 'User cancelled M-Pesa prompt'`. Obligation remains pending for retry. |
  | `1037` | User Unreachable / Timeout | Update `payments.status = 'failed'`, `failure_reason = 'DS timeout / SIM unreachable'`. |
  | `1` | Insufficient Balance | Update `payments.status = 'failed'`, `failure_reason = 'Insufficient funds in M-Pesa wallet'`. |
  | `2001` | Invalid Initiator / PIN | Update `payments.status = 'failed'`, `failure_reason = 'Invalid credentials or PIN entered'`. |

#### 4. STK Push Query (Active Polling Fallback)
- **Endpoint**: `/mpesa/stkpushquery/v1/query`
- If no callback is received within 90 seconds (due to network partition or Safaricom webhook queue delay), the background worker queries Safaricom using `CheckoutRequestID`. If the query returns `ResultCode == 0`, the transaction is settled identically to callback processing.

#### 5. B2C Payouts (Business to Customer Disbursements)
- **Endpoint**: `/mpesa/b2c/v1/paymentrequest`
- **Security Requirement**: `SecurityCredential` generated by encrypting the M-Pesa portal password with Safaricom’s public X.509 certificate using RSA PKCS#1 v1.5 padding.
- **Parameters**:
  - `InitiatorName`: Approved operator username.
  - `CommandID`: `'BusinessPayment'` (commission/earnings disbursements) or `'SalaryPayment'`.
  - `Amount`: Integer/Decimal (KES, minimum KES 1000.00 per constraint `ck_payout_minimum_amount`).
  - `PartyA`: B2C Shortcode.
  - `PartyB`: Professional's verified phone number (`2547XXXXXXXX`).
  - `Remarks`: Payout batch reference (e.g. `POUT-20261110`).
  - `QueueTimeOutURL`: Callback endpoint if request remains queued.
  - `ResultURL`: Webhook callback for final disbursement receipt.
- **Result Callback**: Extracts `TransactionID` (M-Pesa reference), updates `payouts.status = 'completed'`, links `payouts.completed_at = now()`, and updates `professional_earnings.status = 'paid_out'`.

#### 6. Account Balance Query
- **Endpoint**: `/mpesa/accountbalance/v1/query`
- Checks available balance in Utility Account (`Working Account`) prior to launching B2C payout batches to avoid disbursement failures caused by insufficient float.

---

### 4.2 Callback Verification & Ingress Security

```
      Inbound Webhook Request from Safaricom
                       │
                       ▼
            [IP Whitelist Check]
             CIDRs: 196.201.214.200/29, 196.201.213.114, 196.201.214.0/24
                       │
          Match? ──────┼──────► No: 403 Forbidden (Drop & Audit)
                       │ Yes
                       ▼
            [Transport Check: HTTPS TLS 1.2+]
                       │
          Valid? ──────┼──────► No: Reject (SSL Termination)
                       │ Yes
                       ▼
            [Webhook Secret Token Check]
             Query Param ?secret=... or Header
                       │
          Match? ──────┼──────► No: 401 Unauthorized (Drop & Audit)
                       │ Yes
                       ▼
            [Fast Webhook Ingress Engine]
             1. Parse CheckoutRequestID & ResultCode
             2. Construct Idempotency Key
             3. Save to `provider_events`
             4. Respond HTTP 200 within < 3000ms
```

1. **Strict IP Whitelisting**:
   Safaricom Daraja delivers callbacks from known, static IP subnets. The PsychHub reverse proxy / API gateway enforces strict IP whitelisting on the `/api/v1/payments/mpesa/callback` route:
   - `196.201.214.200` through `196.201.214.215` (`196.201.214.200/29` & `196.201.214.208/29`)
   - `196.201.213.114`
   - `196.201.214.0/24`
   - Requests arriving from any other IP address are dropped immediately with `403 Forbidden` and logged in `security_events`.
2. **HTTPS TLS 1.2+ Requirement**:
   Safaricom requires valid, trusted SSL/TLS certificates (Let’s Encrypt, DigiCert, Cloudflare). Self-signed certificates are rejected by Safaricom's webhook dispatchers. TLS 1.2 or TLS 1.3 is strictly enforced.
3. **Webhook Secret Token Verification**:
   The callback URL registered with Safaricom includes a cryptographic signature token:
   `https://api.psychhub.co.ke/api/v1/payments/mpesa/callback?token=${MPESA_WEBHOOK_SECRET}`. The webhook router verifies this token in constant time (`hmac.compare_digest`) before deserializing the JSON payload.
4. **Provider Response Timeout Governance**:
   - Safaricom times out if a callback response is not received within **5000 milliseconds**.
   - If PsychHub takes longer than 5 seconds, Safaricom considers the callback failed and queues aggressive retry deliveries, causing duplicate processing hazards.
   - **Ingress Strategy**: The callback controller executes an atomic, sub-second ingestion:
     1. Serializes raw JSON into `provider_events`.
     2. Sets `processing_status = 'received'`.
     3. Commits the transaction immediately.
     4. Responds `HTTP 200 OK {"ResultCode": 0, "ResultDesc": "Callback received successfully"}`.
     5. Dispatches background processing worker (or executes subsequent allocation in an isolated transaction).

---

### 4.3 Payment State Management vs Domain State Separation

A foundational requirement of Phase 6 Backend Engineering is the **absolute architectural decoupling** of financial payment state from domain entity states.

```
┌─────────────────────────────────┐       ┌─────────────────────────────────┐
│     PAYMENT STATE LIFECYCLE     │       │     BOOKING DOMAIN LIFECYCLE    │
│            (Group E)            │       │            (Group D)            │
├─────────────────────────────────┤       ├─────────────────────────────────┤
│ initiated                       │       │ reserved (SlotReservation)      │
│   │                             │       │   │                             │
│   ▼                             │       │   ▼                             │
│ pending                         │       │ confirmed (Booking confirmed)   │
│   │                             │       │   │                             │
│   ├─► failed                    │       │   ├─► cancelled                 │
│   ├─► cancelled                 │       │   ├─► completed                 │
│   ▼                             │       │   └─► expired                   │
│ completed                       │       └─────────────────────────────────┘
│   │                             │
│   ▼                             │       ┌─────────────────────────────────┐
│ refunded                        │       │    ENROLMENT DOMAIN LIFECYCLE   │
└─────────────────────────────────┘       │            (Group C)            │
                                          ├─────────────────────────────────┤
                                          │ pending_payment                 │
                                          │   │                             │
                                          │   ▼                             │
                                          │ active                          │
                                          │   │                             │
                                          │   ├─► completed                 │
                                          │   └─► revoked (refund/chargeback│
                                          └─────────────────────────────────┘
```

#### State Invariants:
1. **No Shared Enums**: `Payment.status` (`'initiated'`, `'pending'`, `'completed'`, `'failed'`, `'cancelled'`, `'refunded'`) is physically and logically distinct from `Booking.status` (`'confirmed'`, `'cancelled'`) and `Enrolment.status` (`'active'`, `'completed'`).
2. **One-Way Entitlement Dependency**: Domain entities may only transition to active/confirmed states upon verified financial allocation:
   $$\text{PaymentAllocation} \left( \text{allocated\_amount} = \text{Obligation.amount\_due} \right) \implies \text{Domain Entitlement Granted}$$
3. **Resilience to Downstream Failures**: If downstream booking creation or video meeting provisioning crashes after payment is settled:
   - The payment record remains `'completed'`. It is **never** rolled back to `'failed'`.
   - The unallocated funds are captured as a credit balance on the client account, or queued for automated refund. Money is never silently lost or double-charged.

---

### 4.4 Idempotency & Duplicate Callback Protection

Because telecom network fluctuations frequently cause Safaricom to resend identical callbacks, Group E implements a **three-tier defensive idempotency architecture**.

#### Tier 1: Ingress Unique Idempotency Key
- **Table**: `provider_events` (`idempotency_key` VARCHAR(128) UNIQUE)
- **Key Derivation Formula**:
  $$\text{idempotency\_key} = \text{"mpesa\_stk\_"} + \text{CheckoutRequestID} + \text{"\_"} + \text{ResultCode}$$
- **Ingress Logic**:
  ```python
  # Attempt atomic insert of provider_event
  try:
      event = ProviderEvent(
          provider_id=mpesa_provider_id,
          event_id=MerchantRequestID,
          idempotency_key=f"mpesa_stk_{CheckoutRequestID}_{ResultCode}",
          event_type="stk_callback",
          payload=raw_json_str,
          processing_status="processing"
      )
      session.add(event)
      session.flush()
  except IntegrityError:
      # Duplicate callback detected!
      session.rollback()
      logger.warning("Duplicate M-Pesa callback suppressed for %s", CheckoutRequestID)
      # Return 200 OK to satisfy Safaricom retry suppression
      return {"ResultCode": 0, "ResultDesc": "Duplicate callback suppressed"}
  ```

#### Tier 2: Database Constraints & Locking
- **Row-Level Locking**: When processing a callback, the worker acquires a row-level lock on the target payment:
  ```sql
  SELECT * FROM payments WHERE payment_reference = :checkout_request_id FOR UPDATE;
  ```
- **State Check**: If `payments.status == 'completed'`, the callback is recognized as already fulfilled; processing terminates immediately without mutating allocations or ledger lines.
- **Allocation Uniqueness**: `professional_earnings.allocation_id` has a database `UNIQUE` constraint, preventing double-crediting of professional earnings on duplicated signals.

#### Tier 3: Ledger Idempotency
- `ledger_transactions.transaction_reference` is strictly unique (`uq_ledger_transactions_transaction_reference`).
- For payment settlement transactions, the reference is deterministically structured: `TXN-PAY-{MpesaReceiptNumber}` (e.g. `TXN-PAY-SK12AB34CD`). Any attempt to post a second ledger entry for the same receipt number is rejected by PostgreSQL.

---

### 4.5 Fulfilment Security & Anti-Fraud Architecture

#### 1. Absolute Prohibition of Browser-Redirect Fulfilment
- **Vulnerability**: Many poorly designed applications trust frontend redirect URLs (e.g., `GET /checkout/success?payment_id=...&status=success`) to activate subscriptions or confirm appointments. An attacker can forge query parameters and obtain services for free without paying.
- **PsychHub Security Rule**: Client browser redirects serve **only** to route the user's view to a "Waiting for confirmation..." loading screen.
- **Entitlement Authority**: Access is granted **only** after the backend receives and cryptographically validates the provider callback, or confirms settlement via Safaricom STK Query.

#### 2. Amount and Currency Sanity Verification
Prior to executing `PaymentAllocation`, the verification engine asserts:
1. `callback.Amount == FinancialObligation.amount_due`
2. `callback.Currency == FinancialObligation.currency`
3. If a user paid less than `amount_due` (e.g. via direct Paybill underpayment), the payment status is marked `'completed'`, the obligation is marked `'partially_paid'`, and **no entitlement is granted** until the balance is fully satisfied. Overpayments result in an unearned revenue credit.

---

## 5. Financial Invariants, Ledger Architecture & Commercial Reconciliation

### 5.1 Double-Entry General Ledger Architecture
- **Model Reference**: `psychhub_db.models.finance` (`LedgerAccount`, `LedgerTransaction`, `LedgerEntry`)
- **Governing Law of Double-Entry**: For every posted transaction, the sum of debits must identically equal the sum of credits per currency:
  $$\sum \text{Debits}_{\text{currency}} - \sum \text{Credits}_{\text{currency}} = 0.00$$
- **Account Types & Normal Balances** (`ck_ledger_account_type`, `ck_ledger_normal_balance`):
  | Account Code | Account Name | Account Type | Normal Balance | Purpose |
  |---|---|---|---|---|
  | `1000` | Cash & Payment Clearing (M-Pesa/Bank) | Asset | Debit | Physical cash held in M-Pesa Paybill / Bank account |
  | `1100` | Accounts Receivable - Clients | Asset | Debit | Amounts owed by clients prior to settlement |
  | `2000` | Accounts Payable - Professionals | Liability | Credit | Accrued earnings owed to practitioners |
  | `2100` | Customer Unearned Revenue / Escrow | Liability | Credit | Advance payments for uncompleted sessions |
  | `4000` | Platform Commission Revenue | Revenue | Credit | PsychHub platform commission earnings |
  | `4100` | Subscription Revenue | Revenue | Credit | Professional monthly/annual subscription fees |
  | `5000` | Payment Gateway Processing Fees | Expense | Debit | Safaricom Daraja transaction processing charges |
  | `5100` | Refunds & Adjustments Expense | Expense | Debit | Platform losses from customer dispute write-offs |

#### Standard Journal Entries:
1. **Programme Purchase Settlement (e.g., KES 4,500 Programme, 15% Commission, KES 50 Processing Fee)**:
   - Debit `1000` (Cash - M-Pesa Clearing): **KES 4,500.00**
   - Credit `4000` (Platform Commission Revenue): **KES 675.00** (15%)
   - Credit `2000` (Accounts Payable - Professionals): **KES 3,775.00** (Net Earning)
   - Credit `5000` (Processing Fee Offset) or Debit `5000`: (Subject to fee allocation policy)
   - *Total Debits = KES 4,500.00 | Total Credits = KES 4,500.00 (Zero-Sum Balanced)*

2. **Professional Payout Disbursement (e.g., KES 10,000 Disbursement via M-Pesa B2C)**:
   - Debit `2000` (Accounts Payable - Professionals): **KES 10,000.00**
   - Credit `1000` (Cash - M-Pesa Working Account): **KES 10,000.00**
   - *Total Debits = KES 10,000.00 | Total Credits = KES 10,000.00 (Zero-Sum Balanced)*

3. **Immutability Invariant**:
   Posted ledger transactions (`is_posted = True`) can **never** be edited or deleted (`UPDATE` and `DELETE` queries are prohibited). Financial corrections must be posted as new reversal or adjustment transactions referencing `voided_by_transaction_id`.

---

### 5.2 Commercial Policy Discrepancy Summary

A critical finding from forensic survey across Phase 3 proposals and Phase 5 seeds is the existence of major commercial policy divergences:

| Commercial Parameter | Phase 3 Working Proposal | Phase 5 Seed Data (`run_seeds.py`) | Technical & Architectural Impact |
|---|---|---|---|
| **Professional Subscriptions** | Flat KES 1,000.00 / month; Flat KES 10,000.00 / year | 3 Tiers: Basic KES 2,500.00, Standard KES 5,000.00, Premium KES 9,000.00 (Monthly only) | Seeds introduce 2.5x to 9x higher pricing; annual plans absent in seeds. Multi-tier feature gating required. |
| **Programme Commission** | 10.00% across all programmes | 15.00% (`standard_programme_commission`) | 5% difference changes professional net earning calculation. |
| **Session Commission** | 10.00% across all sessions | 10.00% (`standard`), 7.00% (`premium_session_commission`) | Seeds reward premium subscribers with 3% commission discount. |
| **Minimum Payout** | KES 1,000.00 | KES 1,000.00 (`ck_payout_minimum_amount`) | **100% Verified Match**. Hard database constraint. |
| **Payout Schedule** | Monthly batch | Decoupled; supports monthly, weekly, or bi-monthly via worker configuration | Schema is flexible; managed at worker scheduling layer. |
| **Processing Fee Treatment** | Transparently deducted before net earnings | Net earning formula deducts fee; Chart of Accounts seeds Account 5000 as Platform Expense | Contradiction: If professional pays fee, platform should not book it as direct expense. Requires Finance review. |

---

## 6. Synthesis of Interface Requirements for Group E Deliverables

The 17 required deliverables for Group E in `docs/specifications/phase6/group_e` are structurally informed by these architectural findings:

1. **BE-WS10 Detailed Engineering Specification**: Incorporates the M-Pesa Daraja request/response lifecycle, STK push dispatch, callback ingestion, and decoupled state management.
2. **BE-WS11 Detailed Engineering Specification**: Incorporates double-entry ledger rules, subscription billing periods, commission math, and payout batch state machines.
3. **Payment Lifecycle Diagram**: Formal state chart illustrating `initiated` -> `pending` -> `completed` / `failed` / `cancelled` / `refunded`.
4. **M-Pesa Integration Architecture**: Component diagram detailing OAuth caching, STK push, C2B Paybill, B2C disbursements, and account balance queries.
5. **Callback Verification and Idempotency Design**: Multi-tier defense with IP whitelisting, HTTPS, signature verification, and unique constraints.
6. **Financial Obligation and Allocation Model**: Relational ERD and business logic connecting obligations, payments, and allocations.
7. **Subscription Lifecycle Diagram**: Finite state machine detailing `active`, `past_due`, `cancelled`, and `expired`.
8. **Commission Calculation Specification**: Mathematical formulas for standard and tier-discounted commissions.
9. **Ledger Posting Architecture**: Double-entry journal entry templates ensuring zero-sum balancing across all transaction types.
10. **Professional Earnings and Payout Lifecycle**: Workflow from service completion to payout batching, B2C dispatch, and disbursement audit.
11. **Reconciliation Architecture**: Automated daily comparison of internal ledger entries vs Safaricom statement extracts.
12. **API and Event Contract Catalogue**: Comprehensive OpenAPI / JSON schemas for cross-group endpoints and asynchronous events.
13. **Database Entity Mapping to Phase 5**: Traceability matrix confirming 100% adherence to Phase 5 tables, columns, and constraints.
14. **Financial Invariants and Test Matrix**: Test scenarios verifying ledger balancing, idempotency, refund ceilings, and RLS isolation.
15. **Commercial Discrepancy Register**: Formal tabular breakdown of Phase 3 vs Phase 5 variations.
16. **Unresolved Decision Register**: Formal catalog of decisions requiring Product Owner and Finance sign-off.
17. **Acceptance Criteria**: Strict verification checklist for Independent Financial Domain QA sign-off (Agent E07).

---

## 7. Verification & Independent Auditability

To verify the findings of this architecture and contracts survey:
1. **Session & RLS Architecture**: Inspect `database/src/psychhub_db/core/session.py` (Lines 43–150) and `database/src/psychhub_db/security/apply_rls.py`.
2. **Payment & Finance Models**: Inspect `database/src/psychhub_db/models/payments/__init__.py` and `database/src/psychhub_db/models/finance/__init__.py`.
3. **Seed Data & Discrepancies**: Compare `database/src/psychhub_db/seeds/run_seeds.py` (Lines 33–80) against Phase 3 commercial proposals.
4. **Idempotency & Balancing Tests**: Run independent pytest execution:
   ```powershell
   pytest database/tests/finance/test_payment_idempotency.py database/tests/finance/test_ledger_balancing.py -v
   ```
5. **Cross-Group Interface Verification**: Review Group C's published contracts in `.agents/teamwork/survey_architecture_explorer_3/architecture_survey_report.md` and Group F's contracts in `.agents/teamwork/spec_miner_f_comm/handoff.md`.
