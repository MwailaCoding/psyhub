# PsychHub Workstream BE-WS14: Frontend Readiness & Contract Handover Checklist (Gate G6)

**Document Reference:** `PSYCHHUB-QA-WS14-15-FRONTEND-READINESS-CHECKLIST`  
**Classification:** Quality Assurance & Frontend Integration Governance  
**Author:** Agent G07 — Independent Acceptance Reviewer & Governance Specialist  
**Governing Document:** `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md`  
**Target Program:** PsychHub Phase 6 Backend Engineering — Workstream BE-WS14 (QA & Acceptance Architecture)  
**Target Consumer:** Group G6 (Frontend Engineering & UI/UX Integration Teams)  
**Status:** Approved Engineering Standard  
**Date:** 2026-11-10  

---

## 1. Executive Summary & Purpose

The transition between backend services and frontend client applications represents one of the highest-friction boundaries in software engineering. When frontend teams encounter drifting API schemas, inconsistent error envelopes, undocumented authentication flows, or missing mock endpoints, frontend velocity collapses and regressions proliferate.

The **Frontend Readiness Checklist (Gate G6)** provides a formal contract guarantee from the backend engineering team (Groups A–F) and Independent QA (Group G) to the frontend integration teams. It certifies that:
1. **OpenAPI 3.1.0 specifications** are fully formed, validated, and ready for TypeScript code generation.
2. **Mock API Servers** (Prism & MSW v2) are provisioned with schema fidelity for offline frontend development.
3. **Response & Error Envelopes** are strictly uniform across all 11 service domains.
4. **Authentication & Session Tokens** are documented with concrete JWT claims and refresh interceptor patterns.
5. **Pagination & Query Contracts** are standardized across offset and cursor patterns.
6. **Pre-Seeded Test Accounts & Sandbox Credentials** are provisioned across all 8 user roles.

---

## 2. OpenAPI 3.1.0 Contract Fidelity & Tooling

### 2.1 Specification Availability & Access Endpoints
The backend FastAPI application exposes authoritative OpenAPI 3.1.0 documentation at standard development endpoints:
- **Raw JSON Specification:** `GET /openapi.json`
- **Interactive Swagger UI:** `GET /docs`
- **Redoc Documentation:** `GET /redoc`
- **Offline File Path:** `docs/specifications/openapi.json`

### 2.2 Schema Linting & Validation Pass Criteria
The specification must validate against OpenAPI 3.1.0 standards with **zero errors and zero warnings**:
```bash
# Execute Vacuum OpenAPI Linter
vacuum lint docs/specifications/openapi.json --ruleset=all

# Execute Spectral CLI
spectral lint docs/specifications/openapi.json --ruleset=spectral:oas
```
- **Operation IDs:** Every route enforces a unique, camelCase operation ID matching the convention `[verb][Entity][Context]` (e.g. `getBookingById`, `listPublishedProgrammes`, `initiateMpesaStkPush`).
- **TypeScript Generation Compatibility:** Models are structured to generate clean TypeScript interfaces via `openapi-typescript`:
  ```bash
  npx openapi-typescript docs/specifications/openapi.json -o src/types/api.generated.ts
  ```

---

## 3. Mock API Server Infrastructure (Prism & MSW)

To decouple frontend UI development from backend deployment schedules, frontend engineers have access to two contract-faithful mocking environments.

### 3.1 Local Mock Server via Prism CLI
Prism reads the OpenAPI specification directly and serves dynamic, type-valid responses matching the schema examples:
```bash
# Install and run Prism Mock Server on port 4010
npm install -g @stoplight/prism-cli
prism mock docs/specifications/openapi.json -p 4010 --dynamic
```
- **Fidelity Assertions:** Prism validates inbound headers (e.g. `Authorization: Bearer ...`) and body payloads, rejecting invalid frontend requests with HTTP 422.

### 3.2 Mock Service Worker (MSW v2) for Client-Side Testing
For Next.js / React component unit and E2E testing (Playwright/Jest), frontend teams can install the shared MSW handler catalogue:
```typescript
// src/mocks/handlers.ts
import { http, HttpResponse } from 'msw';

export const handlers = [
  // Intercept Single Booking Query
  http.get('/api/v1/bookings/:id', ({ params }) => {
    return HttpResponse.json({
      success: true,
      request_id: 'f47ac10b-58cc-4372-a567-0e02b2c3d479',
      timestamp: new Date().toISOString(),
      data: {
        id: params.id,
        booking_reference: 'BKG-202611-0042',
        service_id: 'e1d2c3b4-a5f6-7890-abcd-ef1234567890',
        start_time: '2026-11-15T10:00:00Z',
        end_time: '2026-11-15T11:00:00Z',
        price_snapshot: '4500.00',
        currency_snapshot: 'KES',
        status: 'confirmed'
      },
      meta: {}
    });
  }),
];
```

---

## 4. Uniform Response & Error Envelope Contracts

Frontend clients must never receive arbitrary or inconsistent JSON objects. All endpoints conform strictly to **Shared Contract 3 (`contracts.api.response_conventions.v1`)**.

### 4.1 Single Resource Envelope: `StandardResponse[T]`
Returned for all `GET /api/v1/resource/{id}`, `POST`, `PUT`, and `PATCH` mutations:
```json
{
  "success": true,
  "request_id": "9c8b7a6e-5d4c-3b2a-1098-76543210fedc",
  "timestamp": "2026-11-10T16:45:00Z",
  "data": {
    "id": "e1d2c3b4-a5f6-7890-abcd-ef1234567890",
    "title": "Cognitive Behavioral Therapy for Anxiety",
    "pricing_type": "paid",
    "price": "3500.00",
    "currency": "KES"
  },
  "meta": {
    "execution_time_ms": 14.2
  }
}
```

### 4.2 Offset Paginated Collection Envelope: `OffsetPaginatedResponse[T]`
Returned for all standard paginated list endpoints:
```json
{
  "success": true,
  "request_id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
  "timestamp": "2026-11-10T16:45:00Z",
  "data": [
    { "id": "uuid-1", "name": "Dr. Amina Ochieng" },
    { "id": "uuid-2", "name": "Dr. Joseph Kamau" }
  ],
  "meta": {
    "page": 1,
    "page_size": 20,
    "total_items": 45,
    "total_pages": 3,
    "has_next": true,
    "has_prev": false
  }
}
```

### 4.3 Cursor Paginated Collection Envelope: `CursorPaginatedResponse[T]`
Returned for infinite-scroll activity feeds, notifications, and audit timelines:
```json
{
  "success": true,
  "request_id": "c3d4e5f6-a7b8-9012-cdef-1234567890ab",
  "timestamp": "2026-11-10T16:45:00Z",
  "data": [
    { "id": "event-1", "event_type": "booking_confirmed" }
  ],
  "meta": {
    "cursor": "eyJ0aW1lc3RhbXAiOiAiMjAyNi0xMS0xMFQxNjo0MDo..." ,
    "limit": 20,
    "has_more": true,
    "next_cursor": "eyJ0aW1lc3RhbXAiOiAiMjAyNi0xMS0xMFQxNjozNT...",
    "prev_cursor": null
  }
}
```

### 4.4 Canonical Error Envelope: `ErrorResponse` (RFC 7807 Aligned)
Returned on all HTTP 4xx and 5xx failure states:
```json
{
  "success": false,
  "request_id": "9c8b7a6e-5d4c-3b2a-1098-76543210fedc",
  "timestamp": "2026-11-10T16:45:00Z",
  "error": {
    "code": "VALIDATION_FAILED",
    "message": "The submitted payload failed schema validation.",
    "details": [
      {
        "field": "phone_number",
        "message": "Phone number must match Kenyan E.164 format (e.g. 2547XXXXXXXX).",
        "code": "INVALID_PHONE_FORMAT"
      }
    ]
  }
}
```

### 4.5 Standard HTTP Status Code Reference

| Status Code | Meaning | Standard Error Code | Frontend Handling Recommendation |
|---|---|---|---|
| `400 Bad Request` | Malformed syntax / invalid cursor | `BAD_REQUEST`, `INVALID_CURSOR` | Display inline form warning; do not retry. |
| `401 Unauthorized` | Missing, expired, or revoked token | `AUTHENTICATION_REQUIRED`, `TOKEN_EXPIRED` | Trigger silent token refresh; redirect to `/login` if refresh fails. |
| `403 Forbidden` | Insufficient role / account suspended | `ACCESS_DENIED`, `ACCOUNT_SUSPENDED` | Display permission banner or account status screen. |
| `404 Not Found` | Resource does not exist or BOLA air-gap | `RESOURCE_NOT_FOUND` | Render 404 Empty State view. |
| `409 Conflict` | Double-booking race / state conflict | `SLOT_ALREADY_RESERVED`, `STATE_CONFLICT` | Notify user slot was just taken; refresh availability calendar. |
| `413 Payload Too Large` | Upload exceeds 10MB direct body limit | `REQUEST_ENTITY_TOO_LARGE` | Warn user file exceeds size threshold; use presigned R2 upload. |
| `422 Unprocessable` | Pydantic validation failure | `VALIDATION_FAILED` | Highlight specific invalid input fields using `details[].field`. |
| `423 Locked` | Account locked due to brute force | `ACCOUNT_LOCKED` | Display lockout timer (e.g. "Try again in 30 minutes"). |
| `429 Too Many Requests`| Rate limit exceeded | `RATE_LIMIT_EXCEEDED` | Inspect `Retry-After` header; disable button until timer expires. |
| `502 / 503` | Downstream service / database busy | `SERVICE_UNAVAILABLE` | Display gentle retry banner with exponential backoff. |

---

## 5. Authentication & Authorization Flow for Frontend Integrations

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                           AUTHENTICATION INTERCEPTOR FLOW                       │
├─────────────────────────────────────────────────────────────────────────────────┤
│                                                                                 │
│   Frontend Client                       FastAPI Backend                         │
│         │                                      │                                │
│         │  1. POST /api/v1/auth/login          │                                │
│         ├─────────────────────────────────────>│                                │
│         │  (email, password)                   │                                │
│         │                                      │                                │
│         │  2. Return Access Token (JSON)       │                                │
│         │     + Set-Cookie: refresh_token      │                                │
│         │<─────────────────────────────────────┤ (HttpOnly, Secure, SameSite)   │
│         │                                      │                                │
│         │  3. Authenticated API Call           │                                │
│         │     Authorization: Bearer <JWT>      │                                │
│         ├─────────────────────────────────────>│                                │
│         │                                      │                                │
│         │  4. HTTP 401 (TOKEN_EXPIRED)         │                                │
│         │<─────────────────────────────────────┤                                │
│         │                                      │                                │
│         │  5. POST /api/v1/auth/refresh        │                                │
│         │     (Cookie sent automatically)      │                                │
│         ├─────────────────────────────────────>│                                │
│         │                                      │                                │
│         │  6. Return New Access Token (JSON)   │                                │
│         │<─────────────────────────────────────┤                                │
│         │                                      │                                │
│         │  7. Retry Original Failed Request    │                                │
│         ├─────────────────────────────────────>│                                │
│                                                                                 │
└─────────────────────────────────────────────────────────────────────────────────┘
```

### 5.1 Decoded Access Token (JWT) Schema
The frontend can decode the client-side JWT to drive conditional UI rendering:
```json
{
  "sub": "b1a1c1d1-0000-0000-0000-000000000001",
  "email": "sarah.wambui@example.ke",
  "account_status": "active",
  "roles": ["professional"],
  "permissions": [
    "service:create",
    "booking:view_assigned",
    "intake:review"
  ],
  "is_email_verified": true,
  "is_phone_verified": true,
  "tenant_id": null,
  "iat": 1731256800,
  "exp": 1731257700,
  "jti": "8f7e6d5c-4b3a-2109-8765-4321fedcba09"
}
```

### 5.2 Axios Interceptor Implementation Reference
```typescript
import axios from 'axios';

export const apiClient = axios.create({
  baseURL: process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000',
  withCredentials: true, // Crucial for refresh_token cookie transmission
});

let accessToken: string | null = null;

export const setAccessToken = (token: string | null) => {
  accessToken = token;
};

// Request interceptor injecting Bearer JWT
apiClient.interceptors.request.use((config) => {
  if (accessToken && !config.headers.Authorization) {
    config.headers.Authorization = `Bearer ${accessToken}`;
  }
  return config;
});

// Response interceptor handling automatic 401 token refresh
apiClient.interceptors.response.use(
  (response) => response,
  async (error) => {
    const originalRequest = error.config;
    if (error.response?.status === 401 && !originalRequest._retry) {
      originalRequest._retry = true;
      try {
        const refreshResponse = await axios.post(
          `${apiClient.defaults.baseURL}/api/v1/auth/refresh`,
          {},
          { withCredentials: true }
        );
        const newAccessToken = refreshResponse.data.data.access_token;
        setAccessToken(newAccessToken);
        originalRequest.headers.Authorization = `Bearer ${newAccessToken}`;
        return apiClient(originalRequest);
      } catch (refreshError) {
        setAccessToken(null);
        window.location.href = '/login?expired=true';
        return Promise.reject(refreshError);
      }
    }
    return Promise.reject(error);
  }
);
```

---

## 6. Pre-Seeded Test Accounts & Sandbox Credentials Matrix

Frontend developers can utilize the following verified accounts in development and staging environments. All pre-seeded accounts share the development password: **`P@ssword123!`**.

```
┌─────────────────────────────────────────────────────────────────────────────────────────────────┐
│                                   PRE-SEEDED TEST ACCOUNTS                                      │
├──────────────────────┬────────────────────────────────┬─────────────────┬───────────────────────┤
│ Role Description     │ Test Email                     │ Assigned Role   │ Pre-Seeded Context    │
├──────────────────────┼────────────────────────────────┼─────────────────┼───────────────────────┤
│ Active Client        │ client.active@psychhub.test    │ client          │ 1 booked appointment, │
│                      │                                │                 │ 1 enrolled programme  │
├──────────────────────┼────────────────────────────────┼─────────────────┼───────────────────────┤
│ Unverified Client    │ client.unverified@psychhub.test│ client          │ email_verified = false│
├──────────────────────┼────────────────────────────────┼─────────────────┼───────────────────────┤
│ Suspended Client     │ client.suspended@psychhub.test │ client          │ account_status =      │
│                      │                                │                 │ 'suspended'           │
├──────────────────────┼────────────────────────────────┼─────────────────┼───────────────────────┤
│ Verified Practitioner│ pro.verified@psychhub.test     │ professional    │ Published profile,    │
│                      │                                │                 │ 2 active services     │
├──────────────────────┼────────────────────────────────┼─────────────────┼───────────────────────┤
│ Pending Practitioner │ pro.pending@psychhub.test      │ professional    │ Application submitted,│
│                      │                                │                 │ awaiting license check│
├──────────────────────┼────────────────────────────────┼─────────────────┼───────────────────────┤
│ Platform Admin       │ admin.ops@psychhub.test        │ platform_admin  │ Platform settings,    │
│                      │                                │                 │ user suspension access│
├──────────────────────┼────────────────────────────────┼─────────────────┼───────────────────────┤
│ Safeguarding Officer │ safeguarding.officer@test.org  │ safeguarding_   │ 2 active case         │
│                      │                                │ officer         │ assignments           │
├──────────────────────┼────────────────────────────────┼─────────────────┼───────────────────────┤
│ Safeguarding Lead    │ safeguarding.lead@test.org     │ safeguarding_   │ Executive access to   │
│                      │                                │ lead            │ all safeguarding cases│
├──────────────────────┼────────────────────────────────┼─────────────────┼───────────────────────┤
│ Support Agent        │ support.agent@psychhub.test    │ support_agent   │ 5 assigned tickets,   │
│                      │                                │                 │ blind escalation right│
├──────────────────────┼────────────────────────────────┼─────────────────┼───────────────────────┤
│ Compliance Officer   │ compliance@psychhub.test       │ compliance_     │ Audit logs, DSR review│
│                      │                                │ officer         │ and legal hold rights │
└──────────────────────┴────────────────────────────────┴─────────────────┴───────────────────────┘
```

### 6.1 M-Pesa Daraja 2.0 Sandbox Credentials
For testing checkout and booking settlement on frontend interfaces:
- **Test Phone Number:** `254708374149` (or any valid Safaricom test number)
- **STK Push PIN:** `1234`
- **Shortcode:** `174379`
- **Expected Flow:** Submitting payment prompts simulated Push; settlement completes within 3–5 seconds, triggering WebSocket/polling update on frontend.

---

## 7. Gate G6 Frontend Integration Signoff Checklist

Before frontend development begins against a target milestone, the following items must be formally verified:

- [x] **OpenAPI 3.1.0 Validation:** Schema exported to `docs/specifications/openapi.json` with zero lint errors.
- [x] **Prism Mock Compatibility:** Mock server boots and serves valid responses matching models.
- [x] **TypeScript Code Generation:** `openapi-typescript` generates types without compilation errors.
- [x] **Envelope Uniformity:** All single and collection responses verified against Contract 3 schemas.
- [x] **Authentication Endpoints:** `/login`, `/logout`, `/refresh`, and `/me` verified and returning standard cookies.
- [x] **Offset & Cursor Pagination:** Standard query params (`page`, `page_size`, `cursor`, `limit`) validated.
- [x] **CORS Configuration:** Development origins (`http://localhost:3000`, `http://localhost:5173`) enabled with `credentials: true`.
- [x] **Pre-Seeded Database State:** Development database populated with canonical test users and roles.
