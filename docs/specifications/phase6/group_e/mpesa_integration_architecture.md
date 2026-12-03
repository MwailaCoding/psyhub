# BE-WS10: Safaricom M-Pesa Integration Architecture

**Document Identifier:** `PSYCHHUB-P6-WS10-ARCH-MPESA-01`  
**Workstream:** BE-WS10 (Payments & Transaction Processing)  
**Governing Group:** Group E (Financial Architecture & Payment Engineering)  
**Target Repository Path:** `docs/specifications/phase6/group_e/mpesa_integration_architecture.md`  
**Phase 5 Model Reference:** `psychhub_db.models.payments.PaymentProvider` (`code='mpesa_c2b'`, `code='mpesa_b2c'`)  
**Wave 1 Compliance:** Specification Only — No Application Code Implementation, No Raw Secret Storage  

---

## 1. Architectural Scope & Objectives

Safaricom M-Pesa is the primary mobile money rail for PsychHub within Kenya. This document specifies the comprehensive integration architecture for Safaricom's **Daraja 2.0 REST API**, establishing protocols for:
1. Inbound customer payment collection via **Lipa Na M-Pesa Online (STK Push)**.
2. Inbound manual Paybill/Till collection via **Customer-to-Business (C2B)**.
3. Outbound automated provider disbursements via **Business-to-Customer (B2C)**.
4. Outbound provider-to-provider utility settlements via **Business-to-Business (B2B)**.
5. Inbound callback ingestion meeting Safaricom's sub-3000ms SLA.
6. Transaction status queries and periodic account balance reconciliation.

---

## 2. Integration Architecture & Network Security

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                              SAFARICOM DARAJA 2.0 CLOUD                                │
│   ┌───────────────────────────┐    ┌───────────────────────────┐    ┌────────────────┐ │
│   │ Lipa Na M-Pesa (STK Push) │    │  C2B Validation/Confirm   │    │ B2C Disburse   │ │
│   └─────────────┬─────────────┘    └─────────────┬─────────────┘    └────────┬───────┘ │
└─────────────────┼────────────────────────────────┼───────────────────────────┼─────────┘
                  │ HTTPS (TLS 1.2+)               │ HTTPS Callbacks           │
                  ▼                                ▼                           ▼
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                             PSYCHHUB INGRESS & EDGE GATEWAY                            │
│  - Cloudflare / Reverse Proxy Edge                                                     │
│  - Safaricom Ingress Whitelist (CIDR Filter: 196.201.214.0/24, 196.201.213.114)        │
│  - Edge TLS 1.2+ Termination & Strict Rate Limiting                                    │
│  - Path Routing: /api/v1/payments/callbacks/mpesa/*                                    │
└─────────────────┬────────────────────────────────┬───────────────────────────┬─────────┘
                  │                                │                           │
                  ▼                                ▼                           ▼
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                                FASTAPI BACKEND SERVICES                                │
│  ┌─────────────────────────────┐  ┌─────────────────────────────┐  ┌─────────────────┐ │
│  │   DarajaApiClient Adapter   │  │    Webhook Ingress Router   │  │ Async Task Q    │ │
│  │  - OAuth 2.0 Token Cache    │  │  - Sub-3000ms Fast ACK      │  │ (ARQ/Redis)     │ │
│  │  - Credential Vault Read    │  │  - Raw Event Ingestion      │  │ - Ledger Post   │ │
│  │  - Password & Hash Gen      │  │  - Idempotency Gatekeeper   │  │ - Payout Verify │ │
│  │  - Request Serialization    │  │    (provider_events table)  │  │ - Reconciliation│ │
│  └─────────────────────────────┘  └─────────────────────────────┘  └─────────────────┘ │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

### 2.1 Network Security & CIDR IP Whitelisting
Safaricom webhooks originate exclusively from verified gateway IP ranges. All inbound webhook endpoints (`/api/v1/payments/callbacks/mpesa/*`) must reject requests whose client IP is outside the approved IP ranges:
- **Primary Production Subnet:** `196.201.214.0/24` (Hosts `196.201.214.1` through `196.201.214.254`)
- **Secondary Production Subnet:** `196.201.213.0/24` (specifically `196.201.213.114`, `196.201.213.44`, `196.201.213.41`)
- **Sandbox Test IP:** `196.201.214.200`, `196.201.214.206`

*Implementation Standard:* IP filtering is enforced at the Nginx/Cloudflare reverse-proxy level, with redundant middleware verification in the FastAPI application.

### 2.2 Transport Security & Secrets Management
- All API communication with Safaricom endpoints uses **TLS 1.2 or TLS 1.3** with modern cipher suites.
- **Provider Secrets Separation**: No API keys, consumer secrets, passkeys, or B2C initiator passwords are stored in source code, configuration files, or database tables.
- Secrets are injected via environment variables or loaded from a dedicated secrets vault (e.g. AWS Secrets Manager, HashiCorp Vault). The database table `payment_providers` stores only an opaque identifier in `configuration_ref` (e.g., `'config/mpesa_c2b'`).

---

## 3. Core API Client Modules & Endpoints

### 3.1 OAuth 2.0 Client Credentials & Token Lifecycle Caching
Daraja requires an OAuth 2.0 Bearer Token generated via HTTP Basic Authentication using `ConsumerKey:ConsumerSecret`.

- **Auth Endpoint:** `GET /oauth/v1/generate?grant_type=client_credentials`
- **Token Validity:** Safaricom tokens expire in **3,599 seconds** (~1 hour).
- **Caching Architecture:**
  - Token is cached in Redis with key `cache:daraja:access_token`.
  - **TTL Buffer:** Cached with an aggressive safety margin of **3,000 seconds** (expires 10 minutes prior to provider expiry) to eliminate boundary token-expiration rejections.
  - Concurrent request deduplication using a Redis mutex lock (`lock:daraja:token_refresh`) ensures only one backend worker queries Safaricom for a fresh token when expired.

### 3.2 Lipa Na M-Pesa Online (STK Push)
Initiates an instantaneous pop-up prompt on the customer's mobile device requesting M-Pesa PIN authorization.

- **Endpoint:** `POST /mpesa/stkpush/v1/processrequest`
- **Request Parameters:**
  ```json
  {
    "BusinessShortCode": "174379",
    "Password": "<Base64EncodedPassword>",
    "Timestamp": "20261110183000",
    "TransactionType": "CustomerPayBillOnline",
    "Amount": "1500",
    "PartyA": "254712345678",
    "PartyB": "174379",
    "PhoneNumber": "254712345678",
    "CallBackURL": "https://api.psychhub.ke/api/v1/payments/callbacks/mpesa/stk",
    "AccountReference": "OBL-8F92A1B",
    "TransactionDesc": "PsychHub Consultation Booking"
  }
  ```
- **Password Generation Formula:**
  $$\text{Password} = \text{Base64Encode}(\text{BusinessShortCode} + \text{Passkey} + \text{Timestamp})$$
  - `Timestamp` format: `YYYYMMDDHHmmss` in East Africa Time (EAT, UTC+3).
- **Synchronous Response:**
  Daraja returns an immediate acknowledgment (`MerchantRequestID`, `CheckoutRequestID`, `ResponseCode: "0"`).
  - This confirms the prompt was queued to Safaricom's push gateway. It does **not** signify that money was moved. Payment status transitions from `initiated` to `pending`.

### 3.3 STK Push Callback Payload Structure
Delivered asynchronously by Safaricom to the registered `CallBackURL`.

```json
{
  "Body": {
    "stkCallback": {
      "MerchantRequestID": "29115-34620561-1",
      "CheckoutRequestID": "ws_CO_10112026183000123456",
      "ResultCode": 0,
      "ResultDesc": "The service request is processed successfully.",
      "CallbackMetadata": {
        "Item": [
          {"Name": "Amount", "Value": 1500.00},
          {"Name": "MpesaReceiptNumber", "Value": "SKL1029384"},
          {"Name": "Balance"},
          {"Name": "TransactionDate", "Value": 20261110183015},
          {"Name": "PhoneNumber", "Value": 254712345678}
        ]
      }
    }
  }
}
```

#### ResultCode Reference:
| ResultCode | Safaricom Description | PsychHub Handling Action |
|:---|:---|:---|
| `0` | Success | Transition payment to `completed`; execute obligation allocation; publish `payment.fulfilled`. |
| `1` | Insufficient funds in subscriber wallet | Transition payment to `failed` (`failure_reason = 'INSUFFICIENT_FUNDS'`); notify client. |
| `1032` | Request cancelled by user | Transition payment to `cancelled` (`failure_reason = 'USER_CANCELLED'`); unlock reservation. |
| `1037` | DS timeout / subscriber unreachable | Transition payment to `failed` (`failure_reason = 'HANDSET_TIMEOUT'`); prompt retry. |
| `2001` | The initiator information is invalid / Wrong PIN | Transition payment to `failed` (`failure_reason = 'WRONG_PIN'`); prompt retry. |

---

## 4. Customer-to-Business (C2B) Paybill Integration

For users who prefer opening their M-Pesa SIM menu and manually paying via Paybill or Till number.

### 4.1 URL Registration
Executed during system deployment or configuration updates:
- **Endpoint:** `POST /mpesa/c2b/v1/registerurl`
- **ValidationURL:** `https://api.psychhub.ke/api/v1/payments/callbacks/mpesa/c2b/validate`
- **ConfirmationURL:** `https://api.psychhub.ke/api/v1/payments/callbacks/mpesa/c2b/confirm`
- **ResponseType:** `Completed` (or `Cancelled`)

### 4.2 C2B Validation Webhook Lifecycle
When a user types the Paybill and enters their Account Number, Safaricom queries PsychHub before accepting the money.

1. **Account Number Validation**:
   - The user enters their `AccountReference` (e.g. `OBL-12345` or their registered mobile number).
   - PsychHub checks:
     - Is there an active `FinancialObligation` matching the reference?
     - Is the obligation status `pending` or `partially_paid`?
     - Does the transaction amount match or reasonably satisfy the amount due?
2. **Response SLA**:
   PsychHub must respond within **2,000 milliseconds**:
   - Accept: `{"ResultCode": 0, "ResultDesc": "Accepted"}`
   - Reject: `{"ResultCode": "C2B00011", "ResultDesc": "Invalid Account Number or Expired Booking"}`

### 4.3 C2B Confirmation Webhook Lifecycle
Delivered once Safaricom has debited the user and credited PsychHub's Paybill.
- PsychHub returns an immediate HTTP 200 acknowledgment: `{"ResultCode": 0, "ResultDesc": "Confirmation received successfully"}`.
- Asynchronously processes the receipt, stores `provider_events`, maps `MpesaReceiptNumber` to `payments.payment_reference`, allocates funds, and posts ledger entries.

---

## 5. Business-to-Customer (B2C) Professional Payouts

Used by the automated payout engine (BE-WS11) to disburse earnings to verified mental health professionals.

### 5.1 Endpoint & Authentication
- **Endpoint:** `POST /mpesa/b2c/v1/paymentrequest`
- **Security:** Requires an initiator username and an encrypted password generated with Safaricom's public X.509 certificate.
- **CommandID:**
  - `SalaryPayment`: For recurring contracted staff.
  - `BusinessPayment`: For marketplace therapist earnings disbursements (standard PsychHub mode).
  - `PromotionPayment`: For rewards or incentives.
- **Request Parameters:**
  - `InitiatorName`: Encrypted initiator string.
  - `SecurityCredential`: RSA-2048 PKCS#1 v1.5 encrypted initiator password using Safaricom's public key.
  - `Amount`: Total disbursement (enforced $\ge \text{KES } 1,000.00$ by database check constraint `ck_payout_minimum_amount`).
  - `PartyA`: PsychHub B2C Shortcode.
  - `PartyB`: Professional's verified Safaricom MSISDN.
  - `Remarks`: `"PsychHub Professional Payout"`.
  - `QueueTimeOutURL`: Callback URL if Safaricom request queues timeout.
  - `ResultURL`: Callback URL for disbursement completion.

### 5.2 B2C Result Processing & Reversal Protection
1. **Disbursement Acknowledgment**:
   - When Daraja dispatches `ResultURL` with `ResultCode: 0`, the payout status transitions to `completed`.
   - The corresponding `payout_items` and `professional_earnings` transition to `paid_out`.
   - General Ledger posts: Debit `2000 Accounts Payable - Professionals`, Credit `1000 Cash Clearing`.
2. **Disbursement Failure**:
   - If `ResultCode != 0` (e.g. subscriber inactive, daily limit reached), payout status transitions to `failed`.
   - Accrued earnings are reverted to `available` status so they can be included in the next payout batch.
   - Payout failure domain event emitted to alert finance operations.

---

## 6. MSISDN Normalization Standard

To eliminate payment routing errors across East African telecom networks, all phone numbers must pass through strict input normalization:

### Normalization Rules:
1. Strip all non-digit characters (spaces, hyphens, parentheses, plus signs).
2. Validate against Kenyan regex patterns:
   - Formats accepted: `+2547XXXXXXXX`, `2547XXXXXXXX`, `07XXXXXXXX`, `7XXXXXXXX`, `+2541XXXXXXXX`, `2541XXXXXXXX`, `01XXXXXXXX`, `1XXXXXXXX`.
3. Normalize output to Safaricom standard canonical E.164 without leading plus: **`2547XXXXXXXX`** or **`2541XXXXXXXX`** (exactly 12 digits).
4. Numbers that fail regex validation are rejected with HTTP 422 Problem Details (`INVALID_PHONE_NUMBER_FORMAT`) before any Daraja call.

---

## 7. Rate Limiting, Retries & Circuit Breaking

1. **Safaricom Gateway Rate Limits**:
   - STK Push API: Maximum 100 requests per second (RPS) per shortcode.
   - B2C API: Maximum 30 RPS per shortcode.
   - Status Query API: Maximum 20 RPS.
2. **Application Rate Limiter**:
   - Token bucket algorithm per IP: Maximum 5 payment initiations per minute per user to prevent denial-of-wallet spamming.
3. **Resilience & Circuit Breaking**:
   - Consecutive network timeouts exceeding 5 requests trip the circuit breaker for 30 seconds.
   - Status check fallback kicks in if webhook callbacks are delayed beyond 90 seconds.
