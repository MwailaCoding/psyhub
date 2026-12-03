# PsychHub Shared API Contracts, Conventions & Error Handling (v1.0.0)

**Document ID:** A02-API-CONV-001  
**Author:** Specialist Agent A02 (Shared Contracts & API Conventions)  
**Reporting Lead:** Agent A00 (Foundation Group Lead)  
**Status:** Approved Shared Baseline  
**Target Consumers:** All Domain Teams (Group B Identity, Group C Marketplace, Group D Clinical, Group E Payments, Group F Admin/Governance)

---

## 1. Architectural Overview & Imports

Specialist Agent A02 provides the centralized, frozen request/response envelopes, pagination models, error catalogue, and request context contracts. Domain groups must import these contracts directly rather than declaring parallel structures.

```python
# Primary Canonical Import (Recommended)
from backend.app.core.contracts.v1 import (
    # Response Envelopes
    StandardResponse,
    PaginatedResponse,
    CursorPaginatedResponse,
    EmptyResponse,
    ActionResponse,
    ResponseMeta,
    # Pagination & Sorting
    PaginationParams,
    PaginationMeta,
    CursorPaginationParams,
    CursorMeta,
    SortParams,
    # Error Handling & Catalogue
    ErrorResponse,
    ErrorDetail,
    ErrorCode,
    PsychHubAPIException,
    ResourceNotFoundException,
    ValidationException,
    ConflictException,
    BusinessRuleViolationException,
    AuthenticationException,
    AuthorizationException,
    RateLimitExceededException,
    ServiceUnavailableException,
    map_exception_to_error_response,
    # Request Context & Telemetry
    RequestContext,
    get_request_context,
    get_current_request_context,
    # Conventions & Versioning
    APIVersion,
    API_V1_PREFIX,
    SAFEGUARDING_PREFIX,
    calculate_pagination_metadata,
    create_deprecation_headers,
)

# Controller Helpers (FastAPI route response constructors)
from backend.app.api.responses import (
    success_response,
    paginated_response,
    cursor_paginated_response,
    empty_response,
    action_response,
    error_response,
)
```

---

## 2. API Versioning & URL Conventions

1. **Path Prefix**: All public domain endpoints must be routed under `/api/v1`.
2. **Air-Gapped Safeguarding**: Safeguarding workflows use the dedicated `/api/v1/safeguarding` mount point, isolated from administrative endpoints.
3. **Plural Nouns**: Resource paths use lowercase, plural kebab-case nouns (e.g. `/api/v1/programmes`, `/api/v1/therapist-profiles`).
4. **Deprecation & Sunset Headers**:
   When deprecating an endpoint, controllers must attach standard RFC 8594 headers using `create_deprecation_headers()`:
   ```python
   headers = create_deprecation_headers(
       sunset_date=datetime(2027, 1, 1, tzinfo=timezone.utc),
       deprecation_date=datetime(2026, 11, 10, tzinfo=timezone.utc),
       alternative_uri="/api/v2/programmes",
   )
   ```

---

## 3. Response Envelopes & Serialization Standards

All endpoints returning 200 or 201 must wrap their payloads in standard envelopes to ensure uniform client-side parsing and cross-tier telemetry.

### 3.1 Standard Single-Resource (`StandardResponse[T]`)
```json
{
  "meta": {
    "correlation_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
    "timestamp": "2026-11-10T22:30:00.000000Z",
    "status_code": 200,
    "request_id": "req-12345"
  },
  "data": {
    "id": "e4b2d358-1d0d-4076-a059-fa7e889a74ea",
    "title": "Mindfulness for Anxiety",
    "price_cents": 4500
  }
}
```

### 3.2 Paginated Collection (`PaginatedResponse[T]`)
```json
{
  "meta": {
    "correlation_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
    "timestamp": "2026-11-10T22:30:00.000000Z",
    "status_code": 200
  },
  "pagination": {
    "page": 2,
    "page_size": 20,
    "total_items": 55,
    "total_pages": 3,
    "has_next": true,
    "has_prev": true
  },
  "items": [
    { "id": "uuid-1", "name": "Module 1" },
    { "id": "uuid-2", "name": "Module 2" }
  ]
}
```

### 3.3 High-Scale Cursor Pagination (`CursorPaginatedResponse[T]`)
For append-only or continuous logs (such as Audit Logs or Double-Entry Ledger Transactions):
```json
{
  "meta": {
    "correlation_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
    "timestamp": "2026-11-10T22:30:00.000000Z",
    "status_code": 200
  },
  "cursor": {
    "next_cursor": "eyJpZCI6IDEwMH0=",
    "prev_cursor": null,
    "has_more": true,
    "total_items": null
  },
  "items": [...]
}
```

### 3.4 Action Status Envelope (`ActionResponse` & `EmptyResponse`)
For commands that do not return a full resource (e.g., password reset request, publish action):
```json
{
  "meta": { "correlation_id": "...", "timestamp": "...", "status_code": 200 },
  "success": true,
  "message": "Programme published successfully",
  "resource_id": "e4b2d358-1d0d-4076-a059-fa7e889a74ea"
}
```

---

## 4. RFC 7807 Error Handling & Error Catalogue

All 4xx and 5xx responses emit a standardized `ErrorResponse` envelope.

### 4.1 RFC 7807 Schema
```json
{
  "meta": {
    "correlation_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
    "timestamp": "2026-11-10T22:30:00.000000Z",
    "status_code": 422
  },
  "error_code": "VALIDATION_ERROR",
  "message": "Request input validation failed.",
  "details": [
    {
      "field": "body -> price_cents",
      "message": "Input should be greater than 0",
      "code": "greater_than"
    }
  ],
  "code": "VALIDATION_ERROR"
}
```

### 4.2 Standard Exception Hierarchy
Domain agents should raise typed exceptions from `backend.app.core.contracts.v1`:

| Exception Class | HTTP Status | Canonical Code | Usage |
|---|---|---|---|
| `ResourceNotFoundException` | 404 | `RESOURCE_NOT_FOUND` | Missing entity by ID / slug |
| `ValidationException` | 422 | `VALIDATION_ERROR` | Schema / domain semantic validation |
| `ConflictException` | 409 | `CONFLICT` / `SLOT_ALREADY_RESERVED` | State transition, booking clash, unique violation |
| `BusinessRuleViolationException` | 422 | `DOMAIN_VALIDATION_ERROR` | Ineligible age (<13), unverified credential |
| `AuthenticationException` | 401 | `UNAUTHORIZED` / `INVALID_CREDENTIALS` | Missing or invalid auth token |
| `AuthorizationException` | 403 | `FORBIDDEN` | Missing permission, unapproved professional |
| `RateLimitExceededException` | 429 | `RATE_LIMITED` | Lockout, quota exhaustion |
| `ServiceUnavailableException` | 503 | `SERVICE_UNAVAILABLE` | Database pool exhausted, downstream timeout |

### 4.3 Production Information Masking
In non-development environments (`app_env != "development"`):
- Raw SQL query texts, database internal constraint identifiers, and Python tracebacks are automatically scrubbed by `map_exception_to_error_response`.
- Clients receive clean, localized summary messages.
- The `correlation_id` allows engineers to cross-reference full diagnostics in secure backend log aggregators.

---

## 5. Domain Agent Implementation Examples

### 5.1 Group C (Marketplace & Programmes) — Paginated Listing
```python
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.app.api.dependencies import get_db, get_pagination_params, PaginationParams
from backend.app.api.responses import paginated_response, PaginatedResponse
from backend.app.modules.marketplace.schemas import ProgrammeDTO

router = APIRouter(prefix="/programmes", tags=["Programmes"])

@router.get("", response_model=PaginatedResponse[ProgrammeDTO])
def list_programmes(
    pagination: PaginationParams = Depends(get_pagination_params),
    db: Session = Depends(get_db),
):
    query = db.query(Programme).filter(Programme.publication_status == "published")
    total = query.count()
    items = query.order_by(Programme.created_at.desc()).offset(pagination.offset).limit(pagination.page_size).all()
    dtos = [ProgrammeDTO.model_validate(p) for p in items]
    return paginated_response(items=dtos, total_items=total, page=pagination.page, page_size=pagination.page_size)
```

### 5.2 Group B (Identity) — Raising Typed Domain Exceptions
```python
from backend.app.core.contracts.v1 import (
    BusinessRuleViolationException,
    ErrorCode,
    ResourceNotFoundException,
)

def register_user(dto: UserRegistrationDTO):
    if dto.age < 13:
        raise BusinessRuleViolationException(
            message="Users under 13 are not eligible to register.",
            code=ErrorCode.INELIGIBLE_AGE,
        )

def get_profile(user_id: UUID, db: Session):
    profile = db.query(Profile).filter(Profile.user_id == user_id).first()
    if not profile:
        raise ResourceNotFoundException(
            message=f"Profile for user {user_id} was not found.",
            resource_type="Profile",
            resource_id=user_id,
        )
    return profile
```

### 5.3 Request Context Access in Any Domain Route
```python
from fastapi import APIRouter, Depends
from backend.app.api.dependencies import get_request_context, RequestContext

router = APIRouter()

@router.post("/action")
def perform_action(ctx: RequestContext = Depends(get_request_context)):
    logger.info("Executing action", extra={"props": {"user_id": str(ctx.user_id), "ip": ctx.client_ip}})
    return {"status": "ok", "correlation_id": ctx.correlation_id}
```
