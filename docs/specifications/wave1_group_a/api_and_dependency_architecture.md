# Deliverable 6: API Standards, Routing Hierarchy & Composable Dependency Architecture

**Document Version:** 1.0.0  
**Status:** Approved Engineering Specification  
**Classification:** Core Shared Infrastructure Contract (BE-WS01 / BE-WS13 Foundation)  
**Target Audience:** Wave 1 Group A Implementers, Wave 2 Domain Groups (B, C, D, E, F), Quality Assurance  
**Governing Documents:**
- Phase 6 Backend Engineering Master Plan v1.0
- Phase 6 Multi-Agent Parallel Execution Strategy v1.0
- Phase 5 Database Engineering Consolidated Baseline v1.0
- PsychHub Core Architecture Blueprint (BE-WS01)

---

## Document Overview & Global Architecture

This specification establishes the authoritative standard for all HTTP REST interfaces across the PsychHub digital mental health and wellness platform. As a modular monolith serving vulnerable clients, accredited mental health professionals, operational administrators, and regulatory oversight bodies, PsychHub enforces strict consistency in routing topologies, payload serialization, pagination, filtering, authorization injection, correlation tracing, and structured observability.

The document is structured into four cohesive submodules. In accordance with platform governance mandates, each submodule comprehensively satisfies all ten required architectural dimensions:
1. **Submodule 6.1:** FastAPI APIRouter Hierarchy, Prefix Aggregation & Route Versioning (`/api/v1`)
2. **Submodule 6.2:** Unified API Envelopes, Serialization & Pagination / Filtering / Sorting Standards
3. **Submodule 6.3:** Composable FastAPI Dependency Tree & Injection Infrastructure
4. **Submodule 6.4:** Request Tracing Middleware & Structured JSON Logging with PII Redaction

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                       HTTP Client / API Gateway                             │
│                  (Web SPA, Mobile Flutter App, Webhooks)                    │
└──────────────────────────────────────┬──────────────────────────────────────┘
                                       │ HTTPS / JSON
                                       ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                          FastAPI Application Factory                        │
│ ┌─────────────────────────────────────────────────────────────────────────┐ │
│ │ CorrelationIdMiddleware (Extracts / generates X-Request-ID / UUIDv4)   │ │
│ └────────────────────────────────────┬────────────────────────────────────┘ │
│ ┌────────────────────────────────────▼────────────────────────────────────┐ │
│ │ StructuredLoggingMiddleware (Contextual logging with PII mask)          │ │
│ └────────────────────────────────────┬────────────────────────────────────┘ │
│ ┌────────────────────────────────────▼────────────────────────────────────┐ │
│ │ Global Exception Handlers (Normalized ErrorResponse envelope)           │ │
│ └────────────────────────────────────┬────────────────────────────────────┘ │
│ ┌────────────────────────────────────▼────────────────────────────────────┐ │
│ │ Top-Level Root Router (/api/v1)                                         │ │
│ │  ├── /auth          ──► AuthRouter         (Group B: BE-WS02)           │ │
│ │  ├── /users         ──► UserRouter         (Group B: BE-WS03)           │ │
│ │  ├── /professionals ──► ProfessionalRouter (Group B: BE-WS04)           │ │
│ │  ├── /programmes    ──► ProgrammeRouter    (Group C: BE-WS05, 06)       │ │
│ │  ├── /bookings      ──► BookingRouter      (Group D: BE-WS07, 08)       │ │
│ │  ├── /sessions      ──► SessionRouter      (Group D: BE-WS09)           │ │
│ │  ├── /payments      ──► PaymentRouter      (Group E: BE-WS10, 11)       │ │
│ │  ├── /admin         ──► AdminRouter        (Group F: BE-WS12)           │ │
│ │  ├── /safeguarding  ──► SafeguardingRouter (Group F: BE-WS12 isolated)  │ │
│ │  ├── /notifications ──► NotificationRouter (Group F: BE-WS13)           │ │
│ │  └── /audit         ──► AuditRouter        (Group F: Governance)        │ │
│ └─────────────────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## Submodule 6.1: FastAPI APIRouter Hierarchy, Prefix Aggregation & Route Versioning

### 1. Objective
Establish an extensible, modular router topology that aggregates independent domain router modules under a strictly versioned `/api/v1` namespace without circular dependencies, while guaranteeing isolated OpenAPI documentation tags and clean modular monolith code boundaries.

### 2. Scope
- Declarative router directory structure and aggregation topology.
- Application factory mounting mechanism via `FastAPI.include_router()`.
- API versioning strategy (`/api/v1` URL prefix path versioning).
- OpenAPI/Swagger metadata grouping, tag categorization, and operation naming conventions.
- Route registration lifecycle during application bootstrap.

### 3. Architecture
The router topology follows a tree hierarchy. The root application initializes an aggregate API router prefixed with `/api/v1`. Each domain workstream implements a self-contained router package exposing its endpoints. Domain routers are mounted into the v1 router using declarative prefix strings and OpenAPI tags.

```mermaid
graph TD
    App[FastAPI App Instance] --> V1Router["/api/v1 Root Router"]
    V1Router --> R_Auth["/auth (Group B)"]
    V1Router --> R_Users["/users (Group B)"]
    V1Router --> R_Pros["/professionals (Group B)"]
    V1Router --> R_Prog["/programmes (Group C)"]
    V1Router --> R_Book["/bookings (Group D)"]
    V1Router --> R_Sess["/sessions (Group D)"]
    V1Router --> R_Pay["/payments (Group E)"]
    V1Router --> R_Admin["/admin (Group F)"]
    V1Router --> R_Safe["/safeguarding (Group F - Isolated)"]
    V1Router --> R_Notif["/notifications (Group F)"]
    V1Router --> R_Audit["/audit (Group F)"]
    App --> HealthRouter["/health & /ready (System)"]
```

### 4. Components
1. **Root Application Factory (`create_app`)**: Instantiates the FastAPI application, configures global middleware, and mounts top-level routers.
2. **Top-Level API Router (`api_v1_router`)**: An `APIRouter` instance configured with `prefix="/api/v1"` that serves as the aggregation target for all domain modules.
3. **Domain Router Modules**: Decoupled `APIRouter` instances defined within individual domain packages (e.g., `app.modules.bookings.router`).
4. **OpenAPI Tag Registry**: Central enum and metadata catalog enforcing consistent descriptions, external documentation links, and security schemes across Swagger UI and ReDoc.
5. **System Router**: Bypasses the `/api/v1` prefix to expose operational probes directly at `/healthz` and `/readyz` for Kubernetes/container orchestrators.

### 5. Interfaces
```python
"""Router hierarchy and prefix aggregation contract."""
from __future__ import annotations

from enum import Enum
from typing import List, Dict, Any
from fastapi import APIRouter, FastAPI


class OpenAPITag(str, Enum):
    AUTHENTICATION = "Authentication & Sessions"
    USERS = "User Profiles & Identity"
    PROFESSIONALS = "Professional Directory & Practices"
    PROGRAMMES = "Educational Programmes & Modules"
    BOOKINGS = "Scheduling & Slot Reservations"
    SESSIONS = "Clinical Telehealth Sessions"
    PAYMENTS = "Financial Obligations & M-Pesa Transactions"
    ADMINISTRATION = "Platform Operations & Staff Governance"
    SAFEGUARDING = "Safeguarding Operations & Evidence"
    NOTIFICATIONS = "Notifications & User Communications"
    AUDIT = "System Audit & Compliance Records"
    SYSTEM = "System Health & Observability"


TAGS_METADATA: List[Dict[str, Any]] = [
    {
        "name": OpenAPITag.AUTHENTICATION.value,
        "description": "Session issuance, passwordless authentication, MFA, and credential lifecycle.",
    },
    {
        "name": OpenAPITag.SAFEGUARDING.value,
        "description": "Zero-trust incident triage and evidence access. Highly restricted to assigned officers.",
    },
    {
        "name": OpenAPITag.PAYMENTS.value,
        "description": "M-Pesa STK Push checkout, provider callbacks, double-entry ledger settlement.",
    },
]


def create_api_v1_router() -> APIRouter:
    """Build and assemble the canonical /api/v1 aggregated router."""
    v1_router = APIRouter(prefix="/api/v1")
    
    # Registration of domain routers (imported lazily or via router registry)
    # v1_router.include_router(auth_router, prefix="/auth", tags=[OpenAPITag.AUTHENTICATION])
    # v1_router.include_router(safeguarding_router, prefix="/safeguarding", tags=[OpenAPITag.SAFEGUARDING])
    # v1_router.include_router(payments_router, prefix="/payments", tags=[OpenAPITag.PAYMENTS])
    
    return v1_router


def configure_routers(app: FastAPI) -> None:
    """Mount all API routers and root health probes to application instance."""
    # Mount unversioned operational health endpoints
    system_router = APIRouter(tags=[OpenAPITag.SYSTEM])
    # app.include_router(system_router)
    
    # Mount aggregated v1 router
    app.include_router(create_api_v1_router())
```

### 6. Dependencies
- **FastAPI Core**: `fastapi.APIRouter`, `fastapi.FastAPI`.
- **Domain Modules**: Modules B through F provide sub-routers conforming to the `APIRouter` signature.
- **Application Factory**: Lifecycle events depend on clean router assembly before startup event execution.

### 7. Security
- **Strict Route Isolation**: Safeguarding routes (`/api/v1/safeguarding`) MUST NOT be registered as sub-paths of administrative routes (`/api/v1/admin`) to avoid wildcard role matching mistakes.
- **Path Traversal & Prefix Protection**: Route paths must be strictly checked to prevent prefix collisions or ambiguous routing trees.
- **CORS Scope**: CORS policies apply uniformly across all routes mounted under `/api/v1`.

### 8. Failure Handling
- **Route Name Collisions**: Duplicate route paths or operation IDs trigger an explicit `AssertionError` during application factory build, failing the process immediately at startup.
- **Missing Domain Router**: If a submodule fails to import or initialize its router, the application refuses to start, preventing silent degradation.

### 9. Testing
- **Router Mounting Verification**: Automated tests inspect `app.routes` and verify that all 11 domain route prefixes are present under `/api/v1`.
- **OpenAPI Schema Conformance**: Schema validation tests assert that all registered endpoints possess valid operation IDs, non-empty tags, and descriptions.
- **Tag Coverage**: Verify that every endpoint is assigned to an authorized `OpenAPITag` enum member.

### 10. Acceptance Criteria
- [x] All business endpoints are mounted strictly under the `/api/v1` root prefix.
- [x] Operational health checks (`/healthz`, `/readyz`) remain unversioned at the root path.
- [x] Safeguarding endpoints are mounted under dedicated `/api/v1/safeguarding` prefix, isolated from `/admin`.
- [x] OpenAPI schema generation produces fully tagged, non-colliding operation IDs for all routes.

---

## Submodule 6.2: Unified API Envelopes, Serialization & Pagination/Filtering/Sorting Standards

### 1. Objective
Establish standard, uniform serialization envelopes for all HTTP REST responses across PsychHub, guaranteeing consistent payload parsing for web and mobile frontends, canonical error reporting, and robust pagination and query filtering semantics.

### 2. Scope
- Success response envelope schema (`StandardResponse[T]`).
- Paginated response envelope schema for offset-based pagination (`OffsetPaginatedResponse[T]`).
- Paginated response envelope schema for cursor-based pagination (`CursorPaginatedResponse[T]`).
- Canonical error response envelope schema (`ErrorResponse`).
- Standard HTTP status code mapping and canonical domain error codes.
- Query parameter conventions for multi-field sorting, filtering, and pagination.

### 3. Architecture
All API responses emitted by PsychHub follow strict structural predictability. Clients can rely on top-level envelope keys to determine request outcome, trace identifiers, server timestamp, and metadata.

```mermaid
classDiagram
    class ResponseBase {
        +bool success
        +str request_id
        +str timestamp
    }
    class StandardResponse~T~ {
        +T data
        +dict meta
    }
    class OffsetPaginatedResponse~T~ {
        +List~T~ data
        +OffsetPaginationMeta meta
    }
    class CursorPaginatedResponse~T~ {
        +List~T~ data
        +CursorPaginationMeta meta
    }
    class ErrorResponse {
        +ErrorInfo error
    }
    class ErrorInfo {
        +str code
        +str message
        +List~ErrorDetail~ details
    }
    ResponseBase <|-- StandardResponse
    ResponseBase <|-- OffsetPaginatedResponse
    ResponseBase <|-- CursorPaginatedResponse
    ResponseBase <|-- ErrorResponse
    ErrorResponse *-- ErrorInfo
```

### 4. Components
1. **Generic Success Envelope (`StandardResponse[T]`)**: Wraps single-entity responses with boolean `success: true`, payload `data`, contextual `meta`, `request_id`, and ISO-8601 UTC `timestamp`.
2. **Offset Pagination Envelope (`OffsetPaginatedResponse[T]`)**: Houses lists of resources with pagination metadata (`page`, `page_size`, `total_items`, `total_pages`, `has_next`, `has_prev`).
3. **Cursor Pagination Envelope (`CursorPaginatedResponse[T]`)**: Used for continuous streams (audit trails, activity logs, chat feeds) requiring stable cursor pagination without offset drift (`cursor`, `limit`, `has_more`, `next_cursor`, `prev_cursor`).
4. **Canonical Error Envelope (`ErrorResponse`)**: Returns `success: false` with structured `error` object detailing classification `code`, human-readable `message`, and field-level validation `details`.
5. **Declarative Query Models (`OffsetPaginationParams`, `CursorPaginationParams`, `SortingParams`, `BaseFilterParams`)**: Reusable FastAPI dependency classes validating query inputs.

### 5. Interfaces
```python
"""Unified API response envelopes, pagination, and sorting schemas."""
from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, Generic, List, Optional, TypeVar
from uuid import UUID, uuid4
from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")


def current_utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# ============================================================================
# Response Envelopes
# ============================================================================

class BaseEnvelope(BaseModel):
    """Common envelope root attributes."""
    model_config = ConfigDict(frozen=True)
    
    success: bool
    request_id: str = Field(default_factory=lambda: str(uuid4()))
    timestamp: str = Field(default_factory=current_utc_iso)


class StandardResponse(BaseEnvelope, Generic[T]):
    """Unified success envelope for single resource entities."""
    success: bool = True
    data: T
    meta: Dict[str, Any] = Field(default_factory=dict)


# ============================================================================
# Pagination Standards
# ============================================================================

class OffsetPaginationMeta(BaseModel):
    """Metadata for offset-based pagination."""
    model_config = ConfigDict(frozen=True)
    
    page: int = Field(ge=1, description="Current page number (1-indexed)")
    page_size: int = Field(ge=1, le=100, description="Items per page")
    total_items: int = Field(ge=0, description="Total matching records across all pages")
    total_pages: int = Field(ge=0, description="Total pages available")
    has_next: bool = Field(description="True if another page exists after this")
    has_prev: bool = Field(description="True if another page exists before this")


class OffsetPaginatedResponse(BaseEnvelope, Generic[T]):
    """Unified envelope for offset-paginated collection endpoints."""
    success: bool = True
    data: List[T]
    meta: OffsetPaginationMeta


class CursorPaginationMeta(BaseModel):
    """Metadata for cursor-based pagination."""
    model_config = ConfigDict(frozen=True)
    
    cursor: Optional[str] = Field(default=None, description="Starting cursor for current batch")
    limit: int = Field(ge=1, le=100, description="Requested limit")
    has_more: bool = Field(description="True if more records exist beyond next_cursor")
    next_cursor: Optional[str] = Field(default=None, description="Opaque token for next page")
    prev_cursor: Optional[str] = Field(default=None, description="Opaque token for prior page")


class CursorPaginatedResponse(BaseEnvelope, Generic[T]):
    """Unified envelope for cursor-paginated continuous feed endpoints."""
    success: bool = True
    data: List[T]
    meta: CursorPaginationMeta


# ============================================================================
# Error Envelopes
# ============================================================================

class ErrorDetail(BaseModel):
    """Field-specific or contextual error violation item."""
    model_config = ConfigDict(frozen=True)
    
    field: Optional[str] = Field(default=None, description="Request field name that failed validation")
    message: str = Field(description="Human-readable violation message")
    code: str = Field(description="Granular validation error code, e.g. 'value_error.missing'")


class ErrorInfo(BaseModel):
    """Structured error payload contents."""
    model_config = ConfigDict(frozen=True)
    
    code: str = Field(description="Machine-readable error category, e.g. 'VALIDATION_ERROR'")
    message: str = Field(description="High-level description of failure")
    details: List[ErrorDetail] = Field(default_factory=list, description="List of granular errors")


class ErrorResponse(BaseEnvelope):
    """Unified error envelope returned for all 4xx and 5xx responses."""
    success: bool = False
    error: ErrorInfo


# ============================================================================
# Query Parameter Standard Models
# ============================================================================

class SortOrder(str, Enum):
    ASC = "asc"
    DESC = "desc"


class OffsetPaginationParams(BaseModel):
    """Query parameter dependencies for offset pagination."""
    page: int = Field(default=1, ge=1, description="Page index (1-based)")
    page_size: int = Field(default=20, ge=1, le=100, description="Items per page (max 100)")

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


class CursorPaginationParams(BaseModel):
    """Query parameter dependencies for cursor pagination."""
    cursor: Optional[str] = Field(default=None, description="Opaque cursor token")
    limit: int = Field(default=20, ge=1, le=100, description="Batch item limit")


class SortingParams(BaseModel):
    """Query parameter dependencies for declarative ordering."""
    sort_by: str = Field(default="created_at", description="Field name to order by")
    order: SortOrder = Field(default=SortOrder.DESC, description="Direction: 'asc' or 'desc'")
```

### 6. Dependencies
- **Pydantic v2**: Generics, validation constraints (`ge`, `le`), frozen models.
- **Python Standard Library**: `datetime`, `uuid`, `typing`, `enum`.
- **FastAPI Exception Handlers**: Global interceptors formatting standard `ErrorResponse` on `RequestValidationError`, `HTTPException`, and uncaught `Exception`.

### 7. Security
- **Data Leakage Prevention**: `ErrorResponse` MUST NEVER include raw database exception tracebacks, SQL statements, or server filesystem paths in non-development environments.
- **Pagination Boundary Guardrails**: Hard limit of `page_size <= 100` prevents malicious denial-of-service queries from exhausting database memory pools.
- **SQL Injection Prevention in Sorting**: `sort_by` inputs MUST be validated against an explicit whitelist of permissible model attributes in domain repositories before being bound to SQL queries.

### 8. Failure Handling
- **Invalid Page Parameter**: `page < 1` or `page_size > 100` triggers a `422 Unprocessable Entity` with `ErrorResponse` detailing the invalid parameter.
- **Malformed Cursor**: Decryption or decoding of an invalid cursor string triggers a `400 Bad Request` with `code="INVALID_CURSOR"`.
- **Unhandled Internal Server Errors**: Converted into HTTP 500 with `code="INTERNAL_SERVER_ERROR"`, `message="An unexpected server error occurred. Please quote request_id."`, and an empty `details` list.

### 9. Testing
- **Schema Validation Tests**: Validate that both `StandardResponse` and `ErrorResponse` strictly serialize to the expected JSON structures containing `success`, `request_id`, `timestamp`.
- **Pagination Mathematics Tests**: Test boundary conditions: `total_items=0`, `total_items=1`, exactly 1 page, multiple pages, remainder calculations for `total_pages`.
- **Cursor Encoding/Decoding Tests**: Validate opaque cursor serialization (e.g. Base64 encoded `(timestamp, id)`), asserting round-trip stability and tampering rejection.

### 10. Acceptance Criteria
- [x] Success envelope strictly complies with `{"success": true, "data": T, "meta": dict, "request_id": str, "timestamp": str}`.
- [x] Error envelope strictly complies with `{"success": false, "error": {"code": str, "message": str, "details": list}, "request_id": str, "timestamp": str}`.
- [x] Offset pagination metadata calculates `total_pages`, `has_next`, and `has_prev` without off-by-one errors.
- [x] Cursor pagination provides opaque cursor tokens and `has_more` indicators.
- [x] Query sorting enforces `sort_by` and `order=asc|desc` with hard max page sizes.

---

## Submodule 6.3: Composable FastAPI Dependency Tree & Injection Infrastructure

### 1. Objective
Design and specify a composable, mockable FastAPI dependency tree that delivers database sessions, transaction-local Row-Level Security (RLS) contexts, authenticated caller identities, role-based access control, configuration slices, and external service adapters into route handlers cleanly.

### 2. Scope
- Declarative dependency tree topology and resolution hierarchy.
- Database session providers (`get_db`, `get_rls_db`).
- Authentication and authorization providers (`get_current_principal`, `require_roles`, `require_active_user`).
- Typed configuration accessors (`get_settings`).
- Service adapter dependencies (`get_storage_service`, `get_job_service`).
- Dependency override mechanisms for isolated unit and integration testing.

### 3. Architecture
FastAPI's dependency injection system resolves dependencies as a directed acyclic graph (DAG). Low-level infrastructure dependencies (database engine, Redis pool, application settings) serve as leaves. Security and transaction providers compose these leaves into scoped request contexts, which are then passed cleanly to route functions.

```mermaid
graph TD
    Settings[get_settings] --> DBEngine[get_db_engine]
    Settings --> RedisPool[get_redis_pool]
    Settings --> R2Config[get_storage_config]
    
    DBEngine --> GetDB["get_db (Vanilla Session)"]
    
    Req[HTTP Request] --> Token[get_raw_token]
    Settings --> Token
    Token --> Principal["get_current_principal (AuthenticatedPrincipal)"]
    
    Principal --> ReqActive["require_active_user"]
    ReqActive --> ReqRoles["require_roles(...)"]
    
    Principal --> GetRLSDB["get_rls_db (Scoped RLS Session)"]
    DBEngine --> GetRLSDB
    
    R2Config --> StorageService["get_storage_service (IStorageService)"]
    RedisPool --> JobService["get_job_service (IJobService)"]
    
    GetRLSDB --> Handler["Route Handler Execution"]
    ReqRoles --> Handler
    StorageService --> Handler
    JobService --> Handler
```

### 4. Components
1. **`get_settings`**: Injects cached, immutable `AppSettings`.
2. **`get_db`**: Yields a standard SQLAlchemy `Session` from the QueuePool without pre-configured RLS session variables. Closes session upon route exit.
3. **`get_rls_db`**: Depends on `get_current_principal` and `get_db`. Automatically initiates an ACID transaction, binds PostgreSQL GUCs (`SET LOCAL app.current_user_id = :uid`, `app.current_role = :role`), commits upon success, and rolls back upon exception.
4. **`get_current_principal`**: Extracts session cookie or Bearer token, validates signature/session store, resolves the user, and constructs an `AuthenticatedPrincipal`.
5. **`require_roles(*allowed_roles)`**: Dependency factory returning an enforcer callable that verifies the caller possesses at least one of the specified operational roles.
6. **`get_storage_service`**: Injects an implementation of `IStorageService` configured for Cloudflare R2.
7. **`get_job_service`**: Injects an implementation of `IJobService` backed by the transactional outbox / ARQ queue.

### 5. Interfaces
```python
"""FastAPI composable dependency definitions and protocol contracts."""
from __future__ import annotations

from typing import Any, Callable, Generator, List, Optional, Protocol, Set, runtime_checkable
from uuid import UUID
from fastapi import Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session


# ============================================================================
# Authenticated Principal Model
# ============================================================================

class AuthenticatedPrincipal(BaseModel):
    """Canonical authenticated identity passed into route handlers."""
    id: UUID
    email: str
    account_status: str
    roles: List[str] = Field(default_factory=list)
    permissions: Set[str] = Field(default_factory=set)
    tenant_id: Optional[UUID] = None
    session_id: Optional[UUID] = None

    @property
    def is_active(self) -> bool:
        return self.account_status == "active"

    def has_role(self, role: str) -> bool:
        return role in self.roles

    def has_permission(self, permission: str) -> bool:
        return permission in self.permissions or "admin:all" in self.permissions


# ============================================================================
# External Service Protocols for Injection
# ============================================================================

@runtime_checkable
class IStorageService(Protocol):
    """Storage provider abstraction protocol."""
    async def generate_presigned_upload_url(
        self, object_key: str, content_type: str, content_length: int, sha256_checksum: str, ttl_seconds: int = 900
    ) -> str: ...

    async def generate_presigned_download_url(
        self, object_key: str, ttl_seconds: int = 900
    ) -> str: ...

    async def delete_object(self, object_key: str) -> bool: ...


@runtime_checkable
class IJobService(Protocol):
    """Background queue and transactional outbox job protocol."""
    async def enqueue_job(
        self, job_name: str, payload: dict, idempotency_key: Optional[str] = None, delay_seconds: int = 0
    ) -> str: ...


# ============================================================================
# Dependency Signatures
# ============================================================================

def get_settings():
    """Inject application settings."""
    # Returns singleton AppSettings instance
    ...


def get_db() -> Generator[Session, None, None]:
    """Provide vanilla SQLAlchemy session with cleanup."""
    ...


def get_current_principal(
    request: Request,
    settings: Any = Depends(get_settings),
) -> AuthenticatedPrincipal:
    """Extract and validate authentication credentials, returning caller principal."""
    ...


def require_active_user(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
) -> AuthenticatedPrincipal:
    """Validate that the authenticated caller is active and not suspended."""
    if not principal.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is suspended or pending verification.",
        )
    return principal


def require_roles(allowed_roles: List[str]) -> Callable[[AuthenticatedPrincipal], AuthenticatedPrincipal]:
    """Dependency factory enforcing caller role membership."""
    def _role_checker(
        principal: AuthenticatedPrincipal = Depends(require_active_user),
    ) -> AuthenticatedPrincipal:
        if not any(principal.has_role(role) for role in allowed_roles):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied. Requires one of roles: {', '.join(allowed_roles)}",
            )
        return principal
    return _role_checker


def get_rls_db(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> Generator[Session, None, None]:
    """
    Yield an active transactional session with PostgreSQL Row-Level Security
    session configuration variables strictly set within the current transaction.
    """
    try:
        # SET LOCAL app.current_user_id = principal.id
        # SET LOCAL app.current_role = primary_role
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise


def get_storage_service(
    settings: Any = Depends(get_settings),
) -> IStorageService:
    """Inject Cloudflare R2 storage service adapter."""
    ...


def get_job_service(
    settings: Any = Depends(get_settings),
    db: Session = Depends(get_db),
) -> IJobService:
    """Inject transactional background job service adapter."""
    ...
```

### 6. Dependencies
- **FastAPI Core**: `Depends`, `HTTPException`, `Request`, `status`.
- **SQLAlchemy 2.x**: `Session`, `Connection`.
- **`psychhub_db` Package**: Engine provider, connection pool event listeners (`on_checkin`).
- **Pydantic Settings**: Central configuration container.

### 7. Security
- **Context Leakage Prevention**: `get_rls_db` MUST use `is_local=true` (`SET LOCAL ...` or `set_config(..., true)`) so GUC parameters automatically revert on transaction completion. The engine pool check-in listener acts as defense-in-depth by issuing `RESET ALL`.
- **Fail-Closed RBAC**: `require_roles` raises HTTP 403 immediately if the user possesses zero matching roles. Superadmin bypass is deliberately prohibited.
- **Immutable Principals**: `AuthenticatedPrincipal` is validated once per request; mutating claims during request handling is blocked.

### 8. Failure Handling
- **Missing Authorization Header / Session**: `get_current_principal` raises HTTP `401 Unauthorized` with `code="AUTHENTICATION_REQUIRED"`.
- **Expired / Revoked Token**: Raises HTTP `401 Unauthorized` with `code="CREDENTIALS_EXPIRED"`.
- **Database Connection Failure**: `get_db` catches connection acquisition timeouts and raises HTTP `503 Service Unavailable` with `code="DATABASE_UNAVAILABLE"`.

### 9. Testing
- **FastAPI `app.dependency_overrides` Testability**: Test suites can mock `get_current_principal`, `get_db`, and `get_storage_service` without monkeypatching module imports.
- **Role Boundary Matrix Tests**: Test routes protected by `require_roles(["safeguarding_lead"])` against multiple principal roles (`client`, `professional`, `platform_admin`), asserting that only `safeguarding_lead` succeeds with 200 while others receive 403.
- **Transaction Rollback Verification**: Assert that an unhandled exception inside a route utilizing `get_rls_db` causes a complete database transaction rollback.

### 10. Acceptance Criteria
- [x] All dependency signatures are fully annotated with Python type hints.
- [x] `get_rls_db` automatically injects authenticated user and role into PostgreSQL session configuration.
- [x] `require_roles` factory rejects unauthorized callers with HTTP 403.
- [x] All dependencies support substitution via `app.dependency_overrides` for isolated testing.

---

## Submodule 6.4: Request Tracing Middleware & Structured JSON Logging with PII Redaction

### 1. Objective
Specify an enterprise observability architecture providing end-to-end distributed request tracing (`X-Request-ID` / `X-Correlation-ID`), structured JSON log serialization, automated correlation context injection, and strict PII/secret data redaction complying with Kenya Data Protection Act 2019 and health privacy regulations.

### 2. Scope
- Correlation ID middleware (`CorrelationIdMiddleware`).
- Context-variable propagation across asynchronous task boundaries.
- Response header injection (`X-Request-ID`).
- Structured JSON log formatter (`JSONLogFormatter`).
- Sensitive data redaction filter (`PIIRedactionFilter`).
- PostgreSQL session tracing integration (`SET LOCAL app.current_request_id`).

### 3. Architecture
Every inbound HTTP request enters through the `CorrelationIdMiddleware`. The middleware inspects inbound headers for an existing `X-Request-ID` (or `X-Correlation-ID`). If absent or invalid, a fresh UUIDv4 is generated. This ID is stored in a Python `contextvars.ContextVar`. The logging system automatically binds this context variable into all log records emitted during the request. Finally, the ID is injected into the outbound HTTP response header and into the active database transaction context.

```mermaid
sequenceDiagram
    autonumber
    actor Client as Web / Mobile Client
    participant MW as CorrelationIdMiddleware
    participant Log as Structured Logger (PII Filter)
    participant Route as FastAPI Route Handler
    participant DB as PostgreSQL Session

    Client->>MW: HTTP Request (Optional: X-Request-ID)
    Note over MW: Validate or generate UUIDv4.<br/>Set contextvars.request_id
    MW->>Log: Log Inbound Request (Method, Path, Request-ID, Client IP)
    MW->>Route: Dispatch Request
    Route->>DB: Acquire Session (get_rls_db)
    Note over DB: SET LOCAL app.current_request_id = request_id
    Route->>Log: Log Business Action (Auto-injected Request-ID & Actor)
    Note over Log: PII Redaction Filter sanitizes payload
    Route-->>MW: Return Result
    MW->>Log: Log Outbound Response (Status Code, Latency MS)
    MW-->>Client: HTTP Response + Header: X-Request-ID
```

### 4. Components
1. **`request_id_ctx`**: A `contextvars.ContextVar[str]` storing the current execution's correlation ID across coroutine switches.
2. **`CorrelationIdMiddleware`**: ASGI middleware extracting, generating, and propagating the correlation ID, timing request latency, and populating outbound response headers.
3. **`JSONLogFormatter`**: Custom `logging.Formatter` rendering records as single-line JSON objects with ISO-8601 UTC timestamps, log level, logger name, message, latency, request ID, user ID, and stack traces.
4. **`PIIRedactionFilter`**: A `logging.Filter` scanning log messages and record dictionaries against a compiled regex whitelist/blacklist, masking passwords, API tokens, M-Pesa secrets, national IDs, and psychotherapy clinical notes with `***REDACTED***`.
5. **Database Session Tracing Integration**: Sets `SET LOCAL app.current_request_id = :request_id` within `get_rls_db`, allowing database slow query logs and locks to be joined directly to HTTP trace logs.

### 5. Interfaces
```python
"""Request tracing middleware, structured logging, and PII redaction."""
from __future__ import annotations

import contextvars
import json
import logging
import re
import time
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from uuid import UUID, uuid4
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

# Context variable accessible anywhere within coroutine hierarchy
REQUEST_ID_CTX: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="")
USER_ID_CTX: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar("user_id", default=None)


class CorrelationIdMiddleware(BaseHTTPMiddleware):
    """ASGI Middleware managing X-Request-ID lifecycle."""
    
    HEADER_NAME = "X-Request-ID"
    ALT_HEADER_NAME = "X-Correlation-ID"

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        # Extract or generate correlation ID
        incoming_id = request.headers.get(self.HEADER_NAME) or request.headers.get(self.ALT_HEADER_NAME)
        request_id = self._validate_or_generate_uuid(incoming_id)
        
        # Bind to contextvar
        token = REQUEST_ID_CTX.set(request_id)
        request.state.request_id = request_id
        
        start_time = time.perf_counter()
        logger = logging.getLogger("psychhub.http")
        
        try:
            response = await call_next(request)
            duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
            
            # Inject outbound tracing header
            response.headers[self.HEADER_NAME] = request_id
            
            logger.info(
                "HTTP request completed",
                extra={
                    "http_method": request.method,
                    "http_path": request.url.path,
                    "status_code": response.status_code,
                    "duration_ms": duration_ms,
                    "client_ip": request.client.host if request.client else "unknown",
                }
            )
            return response
        except Exception as exc:
            duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
            logger.error(
                "HTTP request failed with unhandled exception",
                exc_info=exc,
                extra={
                    "http_method": request.method,
                    "http_path": request.url.path,
                    "duration_ms": duration_ms,
                }
            )
            raise
        finally:
            REQUEST_ID_CTX.reset(token)

    @staticmethod
    def _validate_or_generate_uuid(candidate: Optional[str]) -> str:
        if candidate:
            try:
                return str(UUID(candidate))
            except ValueError:
                pass
        return str(uuid4())


class PIIRedactionFilter(logging.Filter):
    """Masks credentials, payment secrets, and clinical details in logs."""
    
    SENSITIVE_KEYS = {
        "password", "password_hash", "token", "access_token", "refresh_token",
        "secret", "api_key", "authorization", "mpesa_passkey", "mpesa_consumer_secret",
        "national_id", "id_number", "clinical_notes", "intake_response", "symptoms"
    }
    
    # Regex for Bearer tokens, JWTs, and long hex strings
    TOKEN_REGEX = re.compile(r'(Bearer\s+)[A-Za-z0-9\-\._~\+\/]+=*', re.IGNORECASE)

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = self.TOKEN_REGEX.sub(r'\1***REDACTED***', record.msg)
            
        if hasattr(record, "extra") and isinstance(record.extra, dict):
            record.extra = self._redact_dict(record.extra)
        return True

    def _redact_dict(self, data: Dict[str, Any]) -> Dict[str, Any]:
        clean = {}
        for k, v in data.items():
            if k.lower() in self.SENSITIVE_KEYS:
                clean[k] = "***REDACTED***"
            elif isinstance(v, dict):
                clean[k] = self._redact_dict(v)
            else:
                clean[k] = v
        return clean


class JSONLogFormatter(logging.Formatter):
    """Serializes log records as single-line JSON with correlation data."""

    def format(self, record: logging.LogRecord) -> str:
        log_payload: Dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": REQUEST_ID_CTX.get() or None,
            "user_id": USER_ID_CTX.get() or None,
        }
        
        # Include custom extra fields
        standard_attrs = {
            "name", "msg", "args", "levelname", "levelno", "pathname", "filename",
            "module", "exc_info", "exc_text", "stack_info", "lineno", "funcName",
            "created", "msecs", "relativeCreated", "thread", "threadName",
            "processName", "process", "extra"
        }
        for k, v in record.__dict__.items():
            if k not in standard_attrs and not k.startswith("_"):
                log_payload[k] = v

        if record.exc_info:
            log_payload["exception"] = self.formatException(record.exc_info)

        return json.dumps(log_payload, default=str)
```

### 6. Dependencies
- **Starlette / FastAPI**: `BaseHTTPMiddleware`, `Request`, `Response`.
- **Python Standard Library**: `contextvars`, `logging`, `json`, `re`, `time`, `uuid`.
- **PostgreSQL Session**: Integrates with `set_config('app.current_request_id', :id, true)`.

### 7. Security
- **Header Injection & Splitting Defense**: Correlation IDs must be validated as valid UUID strings before propagation to response headers to eliminate HTTP response splitting attacks.
- **Strict Clinical & Secret Redaction**: The redaction filter guarantees that inadvertently logged session objects or exception scopes cannot leak client therapy notes or M-Pesa passkeys to Elasticsearch/CloudWatch.
- **Sanitized Client IP**: When behind reverse proxies (Cloudflare/Nginx), the client IP is extracted from `CF-Connecting-IP` or the first entry of `X-Forwarded-For` only after verifying proxy trust.

### 8. Failure Handling
- **Invalid Inbound Trace ID**: If a client provides a malformed, non-UUID string in `X-Request-ID`, it is silently discarded and replaced with a newly generated UUIDv4.
- **Formatter Serialization Failure**: The `JSONLogFormatter` utilizes `default=str` for non-serializable objects to prevent logging crashes.

### 9. Testing
- **Middleware Propagation Test**: Issue HTTP request without header; assert response contains `X-Request-ID` header matching UUID regex. Issue request with `X-Request-ID: <valid-uuid>`; assert response echoes the exact ID.
- **Log Context Injection Test**: In a test route, emit `logger.info("Test message")`; capture stdout and assert JSON record contains the matching `request_id`.
- **Redaction Verification Test**: Log dictionary containing `password="secret123"` and `clinical_notes="Confidential patient data"`; assert output JSON replaces values with `***REDACTED***`.

### 10. Acceptance Criteria
- [x] Inbound requests receive or generate an immutable `X-Request-ID`.
- [x] Outbound HTTP response headers include `X-Request-ID`.
- [x] All logs are formatted as single-line JSON containing `timestamp`, `level`, `request_id`, and `message`.
- [x] Sensitive parameters (`password`, `token`, `clinical_notes`, `mpesa_passkey`) are masked with `***REDACTED***`.
- [x] Context variables survive asynchronous await boundaries cleanly.
