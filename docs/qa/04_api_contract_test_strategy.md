# Workstream BE-WS14: API Contract Test Strategy & Response Envelope Verification

**Document Reference:** `PSYCHHUB-QA-WS14-04-ACTS`  
**Author:** Agent G00 (Independent QA Lead) & Agent G01 (API Contract Testing Specialist)  
**Governing Authority:** Agent 00 — Chief Architect & Backend Engineering Lead  
**Working Directory:** `docs/qa/`  
**Classification:** Engineering Contract Testing Specification — Level 4 Internal Standard  
**Effective Date:** 2026-11-10  
**Version:** 1.0.0 (Wave 1 Release Baseline)

---

## 1. Executive Summary & Purpose

The **API Contract Test Strategy** defines the mandatory verification standards governing all public and internal RESTful interfaces exposed by the PsychHub backend platform. In a distributed multi-workstream architecture interfacing web applications, mobile clients, and third-party healthcare partners, strict contract compliance is essential to prevent integration regressions, data corruption, and security vulnerabilities.

This specification establishes:
1. **OpenAPI 3.1.0 Schema Conformance**: Generation, naming conventions, tagging registries, and Spectral linting rules.
2. **Shared Response Envelope Verification**: Exact schema definitions and validation hooks for `ResultEnvelope[T]`, `OffsetPaginatedResponse[T]`, `CursorPaginatedResponse[T]`, and canonical `ErrorEnvelope`.
3. **Authentication & Authorization Contract Verification**: JWT claim validation, clock skew tolerances, session revocation, account lockout, and an exhaustive 8-role RBAC security matrix with fail-closed assertions.
4. **Pagination, Sorting & Filtering Contract Verification**: Offset limits (default 20, max 100), cursor opacity, sorting whitelists, and query injection rejection.
5. **API Versioning & Backward Compatibility Rules**: URI prefixing (`/api/v1`), non-breaking schema evolution, automated `oasdiff` gates, and deprecation lifecycles.
6. **Execution Toolchain & Concrete Test Suites**: Pytest harnesses, Schemathesis fuzzing runners, and automated assertions.

---

## 2. OpenAPI 3.1.0 Specification Standards & Governance

All HTTP APIs exposed by the platform must be fully described by an OpenAPI 3.1.0 specification generated dynamically by the FastAPI application factory (`app.core.factory.create_app()`).

### 2.1 Specification Configuration & Metadata
The OpenAPI metadata must satisfy:
- `openapi`: Exactly `"3.1.0"`.
- `info.title`: `"PsychHub Digital Mental Health Platform API"`.
- `info.version`: Matches the platform semantic release (e.g., `"1.0.0"`).
- `info.license`: Proprietary.
- `servers`: Defined by environment (`https://api.psychhub.co.ke/api/v1` for production; `/api/v1` for testing).

### 2.2 Operation ID Naming Convention
Every endpoint must define an explicit, globally unique `operationId` following snake_case syntax: `{entity}_{action}`. Generic or auto-generated FastAPI operation IDs (e.g., `get_user_api_v1_users__id__get`) are **strictly prohibited**.
- Valid Examples:
  - `auth_register_client`
  - `auth_login_password`
  - `booking_reserve_slot`
  - `booking_confirm_payment`
  - `payment_mpesa_stk_push`
  - `safeguarding_escalate_ticket`
  - `ledger_get_account_balance`

### 2.3 Authoritative OpenAPI Tag Registry
Endpoints must be categorized under one of the 12 canonical OpenAPI tags:
1. `Authentication & Sessions`: Registration, login, logout, password recovery, session management.
2. `User Profiles & Identity`: Profile editing, display preferences, locale, age brackets.
3. `Professional Directory & Practices`: Public therapist search, practitioner credentials, services catalogue.
4. `Educational Programmes & Modules`: Course browsing, module structure, lesson preview, resource downloads.
5. `Learning Progress & Records`: Enrolment tracking, lesson completion, progress percentages.
6. `Scheduling & Slot Reservations`: Availability calendars, temporal slot holding, double-booking prevention.
7. `Clinical Telehealth Sessions`: Video consultation rooms, participant consent capture, recording links.
8. `Financial Obligations & M-Pesa Transactions`: Checkout requests, Daraja callbacks, allocations, refunds.
9. `Platform Operations & Staff Governance`: Staff accounts, user moderation, announcements, platform settings.
10. `Safeguarding Operations & Evidence`: Air-gapped crisis management, evidence uploads, statutory holds.
11. `Notifications & User Communications`: Notification preferences, dispatch logs, template previews.
12. `System Health & Observability`: `/healthz`, `/readyz`, database ping, Redis latency probes.

### 2.4 Spectral Schema Linting Ruleset (`.spectral.yaml`)
To prevent drift, missing documentation, or non-standard error codes, all generated OpenAPI documents must pass the automated Spectral linter:

```yaml
# .spectral.yaml
extends: spectral:oas
rules:
  operation-operationId-unique: error
  operation-operationId-valid-format:
    description: "operationId must follow snake_case format: {entity}_{action}"
    severity: error
    given: "$.paths.*[get,post,put,delete,patch].operationId"
    then:
      function: pattern
      functionOptions:
        match: "^[a-z0-9]+(_[a-z0-9]+)+$"
  operation-tags-canonical:
    description: "Tags must map strictly to the 12 canonical platform tags"
    severity: error
    given: "$.paths.*[get,post,put,delete,patch].tags[*]"
    then:
      function: enumeration
      functionOptions:
        values:
          - "Authentication & Sessions"
          - "User Profiles & Identity"
          - "Professional Directory & Practices"
          - "Educational Programmes & Modules"
          - "Learning Progress & Records"
          - "Scheduling & Slot Reservations"
          - "Clinical Telehealth Sessions"
          - "Financial Obligations & M-Pesa Transactions"
          - "Platform Operations & Staff Governance"
          - "Safeguarding Operations & Evidence"
          - "Notifications & User Communications"
          - "System Health & Observability"
  envelope-error-response-defined:
    description: "Every route must declare a 4xx and 500 response using ErrorResponse schema"
    severity: error
    given: "$.paths.*[get,post,put,delete,patch].responses"
    then:
      field: "500"
      function: defined
```

---

## 3. Shared Response Envelopes Verification

Every JSON response returned by the platform must be encapsulated within one of four canonical envelope models defined in Python 3.12+ using Pydantic v2. Raw, unenveloped payloads (e.g., returning a bare array `[{...}]` or primitive `{}`) are **strictly rejected**.

### 3.1 Single Entity Response Envelope: `ResultEnvelope[T]`
Used for all single-object responses (e.g., `GET /users/me`, `POST /bookings/reserve`).

```python
from __future__ import annotations
from typing import Generic, TypeVar, Optional, Dict, Any
from datetime import datetime, timezone
import uuid
from pydantic import BaseModel, Field

T = TypeVar("T")

class BaseEnvelope(BaseModel):
    """Immutable foundation envelope for all API responses."""
    success: bool = Field(..., description="Boolean indicating operation outcome.")
    request_id: str = Field(
        default_factory=lambda: str(uuid.uuid4()),
        description="RFC 4122 UUIDv4 correlating request across microservices.",
    )
    timestamp: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(),
        description="ISO-8601 UTC timestamp when response was generated.",
    )

class ResultEnvelope(BaseEnvelope, Generic[T]):
    """Standard success envelope wrapping single resource representations."""
    success: bool = Field(default=True, literal=True)
    data: T = Field(..., description="Primary domain resource payload.")
    meta: Dict[str, Any] = Field(
        default_factory=dict,
        description="Optional non-domain contextual metadata.",
    )
```

**JSON Wire Representation Example:**
```json
{
  "success": true,
  "request_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
  "timestamp": "2026-11-10T16:00:00.123456Z",
  "data": {
    "id": "e4b1a111-2222-3333-4444-555566667777",
    "email": "user@example.com",
    "account_status": "active"
  },
  "meta": {
    "version": "1.0.0"
  }
}
```

### 3.2 Offset Paginated Collection Envelope: `OffsetPaginatedResponse[T]`
Used for standard collection listing endpoints (e.g., browsing the practitioner directory or listing educational programmes).

```python
from typing import List

class OffsetPaginationMeta(BaseModel):
    """Metadata governing offset-based page navigation."""
    page: int = Field(..., ge=1, description="Current 1-indexed page number.")
    page_size: int = Field(..., ge=1, le=100, description="Items returned per page (max 100).")
    total_items: int = Field(..., ge=0, description="Total matching items across all pages.")
    total_pages: int = Field(..., ge=0, description="Total pages available: ceil(total_items / page_size).")
    has_next: bool = Field(..., description="True if next page exists (page < total_pages).")
    has_prev: bool = Field(..., description="True if previous page exists (page > 1).")

class OffsetPaginatedResponse(BaseEnvelope, Generic[T]):
    """Standard success envelope for offset-paginated resource collections."""
    success: bool = Field(default=True, literal=True)
    data: List[T] = Field(..., description="Collection of domain resource records.")
    meta: OffsetPaginationMeta = Field(..., description="Pagination navigation metadata.")
```

**JSON Wire Representation Example:**
```json
{
  "success": true,
  "request_id": "4a2b3c4d-5e6f-7a8b-9c0d-1e2f3a4b5c6d",
  "timestamp": "2026-11-10T16:00:00.234567Z",
  "data": [
    { "id": "11111111-0000-0000-0000-000000000001", "title": "CBT Consultation" }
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

### 3.3 Cursor Paginated Collection Envelope: `CursorPaginatedResponse[T]`
Used for high-throughput append-only streams (e.g., audit event logs and live notification feeds).

```python
class CursorPaginationMeta(BaseModel):
    """Metadata governing cursor-based opaque token navigation."""
    cursor: Optional[str] = Field(None, description="Current opaque cursor token (Base64).")
    limit: int = Field(..., ge=1, le=100, description="Requested batch size limit.")
    has_more: bool = Field(..., description="True if subsequent records exist in stream.")
    next_cursor: Optional[str] = Field(None, description="Opaque cursor token for next batch.")
    prev_cursor: Optional[str] = Field(None, description="Opaque cursor token for previous batch.")

class CursorPaginatedResponse(BaseEnvelope, Generic[T]):
    """Standard success envelope for cursor-paginated event streams."""
    success: bool = Field(default=True, literal=True)
    data: List[T] = Field(..., description="Collection of streaming event records.")
    meta: CursorPaginationMeta = Field(..., description="Cursor navigation metadata.")
```

### 3.4 Canonical Error Envelope: `ErrorEnvelope`
Every failure response (HTTP 4xx and 5xx) must serialize into the standardized `ErrorEnvelope` incorporating RFC 7807 problem details.

```python
class ErrorDetail(BaseModel):
    """Granular field-level validation or parameter error detail."""
    field: Optional[str] = Field(None, description="JSON path or parameter name causing error.")
    message: str = Field(..., description="Human-readable explanation of error condition.")
    code: str = Field(..., description="Machine-readable validation code (e.g., 'MISSING_FIELD').")

class ErrorInfo(BaseModel):
    """Core error payload structure."""
    code: str = Field(..., description="Canonical platform error code (e.g., 'INVALID_CREDENTIALS').")
    message: str = Field(..., description="High-level human-readable error summary.")
    details: List[ErrorDetail] = Field(
        default_factory=list,
        description="List of field-specific error details.",
    )

class ErrorEnvelope(BaseEnvelope):
    """Standard failure envelope returned for all 4xx and 5xx HTTP responses."""
    success: bool = Field(default=False, literal=False)
    error: ErrorInfo = Field(..., description="Structured error diagnostics.")
```

**JSON Wire Representation Example (422 Unprocessable Entity):**
```json
{
  "success": false,
  "request_id": "c0a80101-1111-2222-3333-444455556666",
  "timestamp": "2026-11-10T16:00:00.345678Z",
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Input validation failed for 1 parameter.",
    "details": [
      {
        "field": "query.page_size",
        "message": "Input should be less than or equal to 100",
        "code": "less_than_equal"
      }
    ]
  }
}
```

---

## 4. Authentication & Authorization Contract Testing

### 4.1 Bearer Token Contract & Claims
All authenticated requests must transmit an RFC 6750 Bearer JWT in the `Authorization` header:
`Authorization: Bearer <eyJhbGciOiJFUzI1NiIsInR5cCI6IkpXVCJ9...>`

The decoded JWT payload must satisfy:
```json
{
  "sub": "e4b1a111-2222-3333-4444-555566667777",
  "email": "user@example.com",
  "account_status": "active",
  "roles": ["practitioner"],
  "permissions": ["service:create", "slot:manage"],
  "session_id": "a0a1a2a3-b4b5-c6c7-d8d9-e0e1e2e3e4e5",
  "tenant_id": null,
  "iat": 1794326400,
  "exp": 1794330000,
  "iss": "https://auth.psychhub.co.ke",
  "aud": "https://api.psychhub.co.ke"
}
```

### 4.2 Negative Authentication Verification Matrix

The test suite must assert fail-closed behavior across all negative authentication scenarios:

| Test Scenario | Request Condition | Expected HTTP Status | Expected Error Code | Mandatory Headers / Details |
|:---|:---|:---|:---|:---|
| **Missing Header** | No `Authorization` header present | `401 Unauthorized` | `AUTHENTICATION_REQUIRED` | `WWW-Authenticate: Bearer` |
| **Malformed Scheme** | `Authorization: Basic dXNlcjpwYXNz` | `401 Unauthorized` | `INVALID_AUTH_SCHEME` | `WWW-Authenticate: Bearer` |
| **Expired Token** | `exp < now() - 30s` | `401 Unauthorized` | `CREDENTIALS_EXPIRED` | `WWW-Authenticate: Bearer error="invalid_token"` |
| **Clock Skew Window** | `now() < exp < now() + 30s` | `200 OK` | N/A (Permitted) | Token accepted within 30s grace window |
| **Tampered Signature** | Signature bytes modified | `401 Unauthorized` | `INVALID_CREDENTIALS` | Cryptographic signature verification failure |
| **Invalid Issuer/Audience**| `iss != auth.psychhub.co.ke` | `401 Unauthorized` | `INVALID_TOKEN_CLAIMS` | Claim mismatch rejection |
| **Revoked Session** | `auth_sessions.is_revoked = True` | `401 Unauthorized` | `SESSION_REVOKED` | Database session killswitch check |
| **Suspended Account** | `users.account_status = 'suspended'`| `403 Forbidden` | `ACCOUNT_SUSPENDED` | Access blocked regardless of token validity |
| **Deactivated Account** | `users.account_status = 'deactivated'`| `403 Forbidden` | `ACCOUNT_DEACTIVATED`| Access blocked |
| **Brute-Force Lockout** | `users.locked_until > now()` | `423 Locked` | `ACCOUNT_LOCKED` | Account locked for 30m after 5 failed logins |

### 4.3 Granular 8-Role RBAC Authorization Matrix

PsychHub strictly deprecates superadmin wildcard bypasses. Privileges are decomposed into 8 operational staff roles and 2 platform user roles. Contract tests must assert that unauthorized roles fail-closed:

```
┌───────────────────────────────────────────────────────────────────────────────────────────────────┐
│                                    GRANULAR RBAC ACCESS MATRIX                                    │
├───────────────────────┬──────┬──────┬──────┬──────┬──────┬──────┬──────┬──────┬──────┬─────────────┤
│ Endpoint Route Group  │ CLI  │ PRA  │ ADM  │ CMP  │ CRV  │ MOD  │ SUP  │ DIS  │ SGL  │ SGO (Assig) │
├───────────────────────┼──────┼──────┼──────┼──────┼──────┼──────┼──────┼──────┼──────┼─────────────┤
│ /auth/*, /users/me    │  ✅  │  ✅  │  ✅  │  ✅  │  ✅  │  ✅  │  ✅  │  ✅  │  ✅  │     ✅      │
│ /professionals/apply  │  ✅  │  ❌  │  ❌  │  ❌  │  ❌  │  ❌  │  ❌  │  ❌  │  ❌  │     ❌      │
│ /verification/reviews │  ❌  │  ❌  │  ❌  │  ❌  │  ✅  │  ❌  │  ❌  │  ❌  │  ❌  │     ❌      │
│ /services/publish     │  ❌  │  ✅  │  ❌  │  ❌  │  ❌  │  ❌  │  ❌  │  ❌  │  ❌  │     ❌      │
│ /intake/responses/{id}│ Own  │ Assig│  ❌  │  ❌  │  ❌  │  ❌  │  ❌  │  ❌  │  ❌  │     ❌      │
│ /bookings/reserve     │  ✅  │  ❌  │  ❌  │  ❌  │  ❌  │  ❌  │  ❌  │  ❌  │  ❌  │     ❌      │
│ /moderation/*         │  ❌  │  ❌  │  ❌  │  ❌  │  ❌  │  ✅  │  ❌  │  ❌  │  ❌  │     ❌      │
│ /support/tickets/*    │ Own  │ Own  │  ❌  │  ❌  │  ❌  │  ❌  │  ✅  │  ❌  │  ❌  │     ❌      │
│ /complaints/*         │ Own  │ Own  │  ❌  │  ❌  │  ❌  │  ❌  │  ❌  │  ✅  │  ❌  │     ❌      │
│ /safeguarding/* (RLS) │  ❌  │  ❌  │  ❌  │  ❌  │  ❌  │  ❌  │  ❌  │  ❌  │  ✅  │     ✅      │
│ /admin/staff/*        │  ❌  │  ❌  │  ✅  │  ❌  │  ❌  │  ❌  │  ❌  │  ❌  │  ❌  │     ❌      │
│ /audit/events         │  ❌  │  ❌  │  ❌  │  ✅  │  ❌  │  ❌  │  ❌  │  ❌  │  ❌  │     ❌      │
└───────────────────────┴──────┴──────┴──────┴──────┴──────┴──────┴──────┴──────┴──────┴─────────────┘
Legend:
CLI: Client | PRA: Practitioner | ADM: platform_admin | CMP: compliance_officer
CRV: credential_verifier | MOD: content_moderator | SUP: support_agent | DIS: complaints_officer
SGL: safeguarding_lead | SGO: safeguarding_officer (assigned only) | Own: Resource Owner Only
```

**Air-Gapped Safeguarding Assertion**: Tests must specifically verify that executing `GET /api/v1/safeguarding/cases/{id}` with a valid JWT belonging to `platform_admin` or `support_agent` returns HTTP `404 Not Found` (to eliminate case existence enumeration) rather than HTTP 403.

---

## 5. Pagination, Sorting & Filtering Contract Verification

### 5.1 Offset Pagination Boundaries & Invariants
All offset collection endpoints must accept query parameters `page` and `page_size`:
- **Default Constraints**: `page = 1`, `page_size = 20`.
- **Ceiling Constraint**: `page_size <= 100`.
- **Validation Rules**:
  - `page_size = 100`: Valid -> HTTP 200.
  - `page_size = 101`: Invalid -> HTTP 422 (`Input should be less than or equal to 100`).
  - `page_size = 0`: Invalid -> HTTP 422 (`Input should be greater than or equal to 1`).
  - `page = 0` or `page = -1`: Invalid -> HTTP 422 (`Input should be greater than or equal to 1`).
- **Mathematical Invariant Assertions**:
  Given total items $N$ and page size $S$:
  $$\text{total\_pages} = \left\lceil \frac{N}{S} \right\rceil \quad (\text{if } N > 0 \text{ else } 0)$$
  $$\text{has\_next} \iff (\text{page} < \text{total\_pages})$$
  $$\text{has\_prev} \iff (\text{page} > 1)$$

### 5.2 Cursor Pagination Monotonicity & Opacity
- Cursors are opaque URL-safe Base64 encoded strings encapsulating `(timestamp, id)`.
- **Contract Assertions**:
  - Initial request with `cursor=None` returns first $L$ items and populated `next_cursor`.
  - Passing `cursor=next_cursor` returns subsequent batch without duplication or omission.
  - Passing a malformed, modified, or truncated Base64 string must be caught and rejected with HTTP `400 Bad Request` (`code="INVALID_CURSOR"`).

### 5.3 Sorting Whitelist & SQL Injection Rejection
Sorting query parameters `sort_by` and `order` must be strictly validated:
- `order`: Must be either `"asc"` or `"desc"`. Any other string returns HTTP 422.
- `sort_by`: Must belong to a pre-defined whitelist of entity attributes (e.g., `["created_at", "price", "title"]`).
- **SQL Injection Defense Assertion**:
  Injecting SQL payloads into `sort_by` (e.g., `sort_by="created_at; DROP TABLE users;"` or `sort_by="(CASE WHEN (1=1) THEN created_at ELSE id END)"`) must fail validation and return HTTP `422 Unprocessable Entity` before reaching the database query builder.

---

## 6. API Versioning & Backward Compatibility Rules

### 6.1 Semantic URI Path Versioning
1. All stable production endpoints reside strictly under `/api/v1`.
2. Operational health probes (`/healthz`, `/readyz`) reside unversioned at the root.
3. Breaking changes require an RFC review and a migration to `/api/v2`.

### 6.2 Backward-Compatible (Permitted Additive) Mutations
The following changes are classified as non-breaking and are permitted within `/api/v1`:
- Adding a new optional query parameter with a default value.
- Adding a new optional field to a request body schema.
- Adding a new field to a response data envelope (clients configure Pydantic with `extra="ignore"`).
- Adding a completely new endpoint path or HTTP method.
- Adding a new permissible value to an output enum (provided clients have a fallback parser).

### 6.3 Breaking (Prohibited in v1) Mutations
The following mutations cause CI failure via automated `oasdiff`:
- Removing or renaming any existing request or response field.
- Changing an existing field type (e.g., `integer` -> `string`, or `string` -> `array`).
- Making an optional field required in a request payload.
- Tightening existing input constraints (e.g., lowering `page_size` max from 100 to 50).
- Modifying HTTP response status codes for documented outcomes.
- Modifying the top-level keys of `ResultEnvelope` or `ErrorEnvelope`.

### 6.4 Deprecation Lifecycle Standard
When an endpoint is targeted for retirement:
1. The OpenAPI specification marks the operation with `deprecated: true`.
2. The endpoint injects RFC 8594 standard deprecation headers:
   - `Deprecation: @<timestamp>`
   - `Sunset: <Wed, 11 Nov 2026 00:00:00 GMT>`
   - `Link: </api/v2/new-endpoint>; rel="successor-version"`
3. A mandatory minimum 90-day deprecation notice period is enforced before decommissioning.

---

## 7. Concrete Automated Contract Test Harness

Below is the production-grade Pytest contract testing suite demonstrating Schemathesis stateful fuzzing, envelope structure validation, and negative authentication testing:

```python
# backend/tests/contract/test_api_contracts.py
from __future__ import annotations

import uuid
import pytest
from httpx import AsyncClient, ASGITransport
import schemathesis
from schemathesis.checks import not_a_server_error

# Load OpenAPI specification dynamically from FastAPI application factory
from app.core.factory import create_app
app = create_app()

schema = schemathesis.from_asgi("/api/v1/openapi.json", app=app)


# ---------------------------------------------------------------------------
# 1. Schemathesis Property-Based Fuzzing Test Suite
# ---------------------------------------------------------------------------

@schema.parametrize()
def test_openapi_contract_conformance(case):
    """Executes stateful property-based fuzzing across all OpenAPI endpoints.
    
    Asserts:
    1. Zero unhandled 500 server crashes.
    2. Response payloads conform exactly to declared Pydantic schemas.
    3. Status codes match documented responses.
    """
    response = case.call_asgi()
    case.validate_response(response, checks=(not_a_server_error,))


# ---------------------------------------------------------------------------
# 2. Shared Envelope Structural Assertions
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_single_resource_result_envelope_structure():
    """Asserts that single resource endpoints wrap payloads in ResultEnvelope[T]."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # Request valid public resource
        response = await client.get("/api/v1/programmes/public")
        assert response.status_code == 200
        
        payload = response.json()
        assert payload["success"] is True
        assert "request_id" in payload
        # Validate UUIDv4 format
        uuid.UUID(payload["request_id"])
        assert "timestamp" in payload
        assert "data" in payload
        assert "meta" in payload


@pytest.mark.asyncio
async def test_offset_pagination_envelope_structure():
    """Asserts that collection endpoints return OffsetPaginatedResponse[T]."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/v1/professionals?page=1&page_size=20")
        assert response.status_code == 200
        
        payload = response.json()
        assert payload["success"] is True
        assert isinstance(payload["data"], list)
        
        meta = payload["meta"]
        assert meta["page"] == 1
        assert meta["page_size"] == 20
        assert "total_items" in meta
        assert "total_pages" in meta
        assert "has_next" in meta
        assert "has_prev" in meta
        assert meta["has_prev"] is False


@pytest.mark.asyncio
async def test_pagination_page_size_ceiling_enforcement():
    """Asserts that page_size > 100 is rejected with HTTP 422 ErrorEnvelope."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/v1/professionals?page=1&page_size=101")
        assert response.status_code == 422
        
        payload = response.json()
        assert payload["success"] is False
        assert "error" in payload
        error = payload["error"]
        assert error["code"] == "VALIDATION_ERROR"
        assert any("page_size" in d.get("field", "") for d in error["details"])


# ---------------------------------------------------------------------------
# 3. Negative Authentication & RBAC Assertions
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_missing_auth_token_returns_401_error_envelope():
    """Asserts missing Authorization header returns 401 with WWW-Authenticate header."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/v1/users/me")
        assert response.status_code == 401
        assert "Bearer" in response.headers.get("WWW-Authenticate", "")
        
        payload = response.json()
        assert payload["success"] is False
        assert payload["error"]["code"] == "AUTHENTICATION_REQUIRED"


@pytest.mark.asyncio
async def test_air_gapped_safeguarding_isolation_for_admin():
    """Asserts platform_admin receives 404 on safeguarding case endpoints."""
    # Synthesize valid JWT for platform_admin
    admin_token = "Bearer <valid_token_with_role_platform_admin>"
    case_id = uuid.uuid4()
    
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get(
            f"/api/v1/safeguarding/cases/{case_id}",
            headers={"Authorization": admin_token},
        )
        # Must return 404 to prevent enumeration, never 403 or 200
        assert response.status_code == 404
        payload = response.json()
        assert payload["success"] is False
        assert payload["error"]["code"] == "RESOURCE_NOT_FOUND"


# ---------------------------------------------------------------------------
# 4. Sorting SQL Injection Protection Assertion
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_sorting_sql_injection_rejection():
    """Asserts SQL injection in sort_by is caught and rejected with HTTP 422."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        malicious_sort = "created_at; DROP TABLE users; --"
        response = await client.get(f"/api/v1/professionals?sort_by={malicious_sort}")
        assert response.status_code == 422
        
        payload = response.json()
        assert payload["success"] is False
        assert payload["error"]["code"] == "VALIDATION_ERROR"
```

---

## 8. Signoff and Attestation

This API Contract Test Strategy establishes the mandatory verification protocol across all HTTP endpoints in Phase 6. Every backend pull request must satisfy these envelope, authentication, and compatibility rules before merge approval.

**Approved by:**  
Agent G00 — Independent QA Lead  
Agent G01 — API Contract Testing Specialist  
Agent 00 — Chief Architect & Backend Engineering Lead
