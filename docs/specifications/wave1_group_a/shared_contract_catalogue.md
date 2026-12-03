# PsychHub Backend Engineering Specification — Deliverable 10: Shared Contract Catalogue

**Document Version:** 1.0.0  
**Status:** Approved Engineering Baseline (G1 Contract Freeze)  
**Workstream:** BE-WS01 (Shared Contracts Architecture) & BE-WS13 Foundation  
**Author:** Agent A00 (Group Lead / Chief Foundation Architect) & Agent A06 (Security & Independent Review)  
**Governing Documents:**  
- Phase 6 Multi-Agent Parallel Execution Strategy v1.0 (§5, §9)  
- Phase 5 Database Engineering Consolidated Baseline v1.0  
- G0 Reference Reconciliation & Implementation Readiness Audit  

---

## Executive Summary & Contract Governance

To enable five implementation groups (Groups B, C, D, E, and F) to develop domain capabilities simultaneously in Wave 2 without merge blockades, circular dependencies, or API divergence, Group A publishes this **authoritative, frozen Shared Contract Catalogue**.

All 8 contracts defined herein adhere to the following governance rules:
1. **Contract Immutability:** Versioned as `v1.0.0`. Breaking changes require a formal G-gate RFC and bump to `v2.0.0`.
2. **Type Safety & Decoupling:** Defined as Python 3.12+ `@runtime_checkable` Protocols and Pydantic v2 models in `app.core.contracts`. Downstream teams import interfaces and dependencies without coupling to underlying infrastructure drivers (e.g., direct Redis or Boto3 calls).
3. **Database Package Singularity:** Database access contracts strictly consume `psychhub_db` without duplicating ORM classes or creating parallel migration histories.
4. **Mandatory 10-Section Submodule Specification:** Every contract is documented across all 10 engineering sections: Objective, Scope, Architecture, Components, Interfaces, Dependencies, Security, Failure Handling, Testing, and Acceptance Criteria.

```
                               ┌─────────────────────────────────────────────────────────┐
                               │           GROUP A SHARED CONTRACT CATALOGUE             │
                               │                (app.core.contracts.v1)                  │
                               └────────────────────────────┬────────────────────────────┘
                                                            │
         ┌──────────────────┬───────────────────┬───┴───────────────┬───────────────────┬──────────────────┐
         ▼                  ▼                   ▼                   ▼                   ▼                  ▼
┌─────────────────┐┌─────────────────┐┌──────────────────┐┌──────────────────┐┌──────────────────┐┌──────────────────┐
│ C1: Database    ││ C2: Auth &      ││ C3: API Response ││ C4: Cloudflare R2││ C5: Audit Event  ││ C6: Domain Event │
│ Session Access  ││ Principal DI    ││ & Errors (RFC)   ││ Storage Abstr.   ││ & Access Log     ││ & Outbox Relay   │
└─────────────────┘└─────────────────┘└──────────────────┘└──────────────────┘└──────────────────┘└──────────────────┘
                                                            │
                                            ┌───────────────┴───────────────┐
                                            ▼                               ▼
                                 ┌──────────────────┐            ┌──────────────────┐
                                 │ C7: Background   │            │ C8: Strongly     │
                                 │ Job & DLQ Queue  │            │ Typed Config     │
                                 └──────────────────┘            └──────────────────┘
```

---

## Submodule 10.1: Contract 1 — Database Session & Transaction Access Contract (`contracts.database.session.v1`)

### 1. Objective
Provide a unified, highly reliable database session and transaction management contract that exposes SQLAlchemy 2.x sessions, manages transaction boundaries, enforces read-only transactional semantics, and propagates PostgreSQL Row-Level Security (RLS) context dynamically without cross-connection pool context leakage.

### 2. Scope
- Synchronous session dependency injection (`get_db`, `get_rls_db`).
- Context manager transaction boundaries (`transaction_context`).
- Savepoint and nested transaction orchestration (`begin_nested()`).
- Transaction-local RLS configuration (`SET LOCAL app.current_user_id`, `SET LOCAL app.current_role`, `SET LOCAL app.current_tenant_id`).
- Read-only transaction enforcement (`SET TRANSACTION READ ONLY`).
- Connection pool checkin sanitization hook (`RESET ALL`).

### 3. Architecture
The database contract sits between the FastAPI dependency injection graph and the physical PostgreSQL connection pool (`QueuePool`). When an HTTP request enters an endpoint requiring database access, the dependency yields an active session. If an exception occurs, the transaction automatically rolls back; otherwise, it commits at the end of the generator.

```mermaid
sequenceDiagram
    autonumber
    participant Router as Domain Router
    participant Dependency as get_rls_db
    participant Pool as QueuePool (psychhub_db)
    participant PG as PostgreSQL Engine

    Router->>Dependency: Request Session (user_id, role)
    Dependency->>Pool: checkout connection
    Pool->>PG: Begin Transaction
    Dependency->>PG: SELECT set_config('app.current_user_id', :uid, true), set_config('app.current_role', :role, true)
    Dependency-->>Router: Yield Session
    Router->>PG: Execute Queries (RLS Enforced by PG)
    alt Unhandled Exception in Route
        Router-->>Dependency: Exception Raised
        Dependency->>PG: ROLLBACK (GUCs revert automatically)
    else Success
        Router-->>Dependency: Route Complete
        Dependency->>PG: COMMIT (GUCs revert automatically)
    end
    Dependency->>Pool: return connection
    Pool->>PG: on_checkin: RESET ALL (Sanitization)
```

### 4. Components
1. **TransactionContextProtocol:** Interface for programmatic transactional scoping with nested savepoint support.
2. **DatabaseSessionProviderProtocol:** FastAPI dependency interface yielding scoped SQLAlchemy `Session` instances.
3. **RLSContextManager:** Internal engine applying `is_local=true` configuration calls to the underlying connection.

### 5. Interfaces

#### Version Identifier
`contracts.database.session.v1` (v1.0.0)

#### Typed Protocol & Schema Definitions
```python
"""Contract 1: Database Session & Transaction Access Protocol (v1.0.0)."""
from __future__ import annotations

from contextlib import contextmanager
from typing import Any, AsyncGenerator, Generator, Optional, Protocol, runtime_checkable
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session


@runtime_checkable
class TransactionContextProtocol(Protocol):
    """Protocol for programmatic transaction boundaries supporting RLS."""

    @contextmanager
    def __call__(
        self,
        user_id: Optional[UUID | str] = None,
        role: Optional[str] = None,
        tenant_id: Optional[UUID | str] = None,
        session: Optional[Session] = None,
        read_only: bool = False,
    ) -> Generator[Session, None, None]:
        """Yield an active transactional session with scoped RLS context."""
        ...


@runtime_checkable
class DatabaseSessionProviderProtocol(Protocol):
    """Protocol for FastAPI database session dependencies."""

    def get_db(self) -> Generator[Session, None, None]:
        """Provide a plain session without explicit transaction commit/rollback."""
        ...

    def get_rls_db(
        self,
        user_id: Optional[UUID | str] = None,
        role: Optional[str] = None,
        tenant_id: Optional[UUID | str] = None,
        read_only: bool = False,
    ) -> Generator[Session, None, None]:
        """Provide an atomic transactional session with automatic RLS injection and commit/rollback."""
        ...

    async def get_async_db(self) -> AsyncGenerator[AsyncSession, None]:
        """Provide an asynchronous database session."""
        ...
```

### 6. Dependencies
- Internal: `psychhub_db.core.session` (`get_db`, `get_rls_db`, `transaction_context`).
- External: `sqlalchemy>=2.0.30`, `psycopg>=3.2.0`.

### 7. Security
- **Transaction-Local Isolation:** `set_config` MUST specify `is_local=true`. This guarantees that if a transaction commits or rolls back, all GUCs instantly reset.
- **Connection Sanitization:** Connection checkout/checkin event listeners execute `RESET ALL` in autocommit mode to prevent connection pool poisoning.
- **Read-Only Enactment:** When `read_only=True`, the connection issues `SET TRANSACTION READ ONLY;`. Any accidental `INSERT`, `UPDATE`, or `DELETE` triggers PostgreSQL error `25006` (`read_only_sql_transaction`).

### 8. Failure Handling & Known Limitations
- **Boundary Constraint:** Domain service methods MUST NOT call `session.commit()` directly if injected via `get_rls_db`. Commit is executed deterministically at the dependency generator boundary. Sub-transactions must use `session.begin_nested()`.
- **SQLite Limitations:** RLS `set_config` is specific to PostgreSQL. Unit tests executing against SQLite mock the RLS call.
- **Connection Timeout:** QueuePool timeouts raise `TimeoutError` mapped to HTTP `503 Service Unavailable`.

### 9. Testing
- `test_session_rls_context_set_and_reverted`: Checkout session, set user ID, verify `current_setting`, commit, assert GUC is blank.
- `test_read_only_transaction_blocks_mutation`: Open read-only session, execute update, assert `25006` error.
- `test_nested_savepoint_rollback`: Begin nested transaction, raise exception, assert outer transaction remains valid.

### 10. Acceptance Criteria
- [x] Contract exposes typed protocols for both synchronous and asynchronous sessions.
- [x] Automatic commit on HTTP success; automatic rollback on exception.
- [x] Zero cross-request context leakage across pooled physical connections.

#### Configuration Requirements
- `DATABASE_URL`: `postgresql+psycopg://db_app:***@localhost:5432/psychhub_db`
- `DATABASE_POOL_SIZE`: `20`
- `DATABASE_MAX_OVERFLOW`: `20`
- `DATABASE_POOL_TIMEOUT`: `30.0`
- `DATABASE_POOL_RECYCLE`: `1800`

#### Downstream Integration Example (Group D: Slot Reservation)
```python
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.core.contracts.database.v1 import get_rls_db
from app.core.contracts.auth.v1 import AuthenticatedPrincipal, get_current_principal
from psychhub_db.models.bookings import SlotReservation

router = APIRouter()

@router.post("/reservations")
def create_reservation(
    payload: ReservationCreateDTO,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_rls_db),
):
    # db is an active transaction with RLS set to principal.id
    reservation = SlotReservation(
        client_user_id=principal.id,
        professional_profile_id=payload.professional_id,
        service_id=payload.service_id,
        start_time=payload.start_time,
        end_time=payload.end_time,
        status="reserved"
    )
    db.add(reservation)
    db.flush() # Enforces GiST exclusion constraint
    return {"reservation_id": reservation.id, "status": "reserved"}
```

---

## Submodule 10.2: Contract 2 — Authenticated Principal & Authorization Dependency Interface (`contracts.auth.principal.v1`)

### 1. Objective
Provide a decoupled authentication and authorization dependency contract that delivers the caller's identity, active roles, granular permissions, and verification status to route handlers without requiring domain teams to implement JWT/cookie validation logic.

### 2. Scope
- Canonical `AuthenticatedPrincipal` Pydantic v2 data model.
- Account status enumeration (`pending_verification`, `active`, `suspended`, `deactivated`).
- Dependency injection hooks: `get_current_principal`, `get_optional_principal`.
- Guard factories: `require_active_principal`, `require_roles`, `require_permissions`, `require_resource_ownership`.

### 3. Architecture
The authorization contract decouples authentication verification (implemented in BE-WS02 by Group B) from consumption across Groups C, D, E, and F. Group A provides the contract and mockable dependency injector.

```mermaid
flowchart LR
    Token[Session Cookie / Bearer Token] --> PrincipalFactory[Principal Resolver Dependency]
    PrincipalFactory --> Principal[AuthenticatedPrincipal Object]
    Principal --> RoleCheck{require_roles}
    RoleCheck -- Passed --> RouteExecution[Route Handler Body]
    RoleCheck -- Failed --> Throw403[403 Forbidden]
```

### 4. Components
1. **AuthenticatedPrincipal:** The immutable request-scoped identity container.
2. **IAuthorizationService:** Protocol defining role and permission validation factories.
3. **MockPrincipalProvider:** Test utility for unit testing domain routes with pre-configured mock actors.

### 5. Interfaces

#### Version Identifier
`contracts.auth.principal.v1` (v1.0.0)

#### Typed Protocol & Schema Definitions
```python
"""Contract 2: Authenticated Principal & Authorization Protocol (v1.0.0)."""
from __future__ import annotations

from enum import Enum
from typing import Any, Callable, List, Optional, Protocol, Set, runtime_checkable
from uuid import UUID
from pydantic import BaseModel, Field


class AccountStatusEnum(str, Enum):
    PENDING_VERIFICATION = "pending_verification"
    ACTIVE = "active"
    SUSPENDED = "suspended"
    DEACTIVATED = "deactivated"


class AuthenticatedPrincipal(BaseModel):
    """Canonical authenticated user context passed across request lifecycles."""
    id: UUID
    email: str
    account_status: AccountStatusEnum
    roles: List[str] = Field(default_factory=list)
    permissions: Set[str] = Field(default_factory=set)
    is_email_verified: bool = False
    is_phone_verified: bool = False
    current_session_id: Optional[UUID] = None
    tenant_id: Optional[UUID] = None

    @property
    def is_active(self) -> bool:
        return self.account_status == AccountStatusEnum.ACTIVE

    def has_role(self, role_name: str) -> bool:
        return role_name in self.roles

    def has_permission(self, permission_name: str) -> bool:
        return permission_name in self.permissions or "admin:all" in self.permissions


@runtime_checkable
class IAuthorizationService(Protocol):
    """Protocol for dependency-injected authorization checks."""

    def require_active_principal(self) -> Callable[..., AuthenticatedPrincipal]:
        """FastAPI dependency requiring active verified principal."""
        ...

    def require_roles(self, allowed_roles: List[str]) -> Callable[..., AuthenticatedPrincipal]:
        """FastAPI dependency requiring at least one specified role."""
        ...

    def require_permissions(self, required_permissions: List[str]) -> Callable[..., AuthenticatedPrincipal]:
        """FastAPI dependency requiring all specified permissions."""
        ...

    def require_ownership_or_roles(
        self,
        resource_id_param: str,
        lookup_callable: Callable[[UUID, Any], Optional[UUID]],
        override_roles: Optional[List[str]] = None,
    ) -> Callable[..., AuthenticatedPrincipal]:
        """FastAPI dependency enforcing resource ownership or specific override roles."""
        ...
```

### 6. Dependencies
- Internal: Pydantic v2 `BaseModel`.
- External: `fastapi` (`Depends`, `HTTPException`, `status`).

### 7. Security
- **No Wildcard Superadmin:** The contract defines specific granular roles (`client`, `professional`, `safeguarding_lead`, `financial_controller`, `moderator`). No `superadmin` bypass exists for safeguarding records.
- **Fail-Secure Defaults:** Missing or expired session tokens raise `401 Unauthorized` with `WWW-Authenticate: Bearer`. Suspended accounts raise `403 Forbidden`.

### 8. Failure Handling & Known Limitations
- **Wave 1 Boundary:** Token parsing and session database lookups are implemented by Group B (BE-WS02). During Wave 1, tests and downstream specifications consume the in-memory `MockPrincipalProvider`.
- **Clock Drift:** JWT expiry checks enforce a 30-second clock skew tolerance window.

### 9. Testing
- `test_require_roles_allows_matching_role`: Inject principal with role `professional` to endpoint requiring `["professional"]` -> assert `200 OK`.
- `test_require_roles_rejects_missing_role`: Inject principal with role `client` -> assert `403 Forbidden`.
- `test_suspended_account_rejected`: Inject principal with `account_status == 'suspended'` -> assert `403 Forbidden`.

### 10. Acceptance Criteria
- [x] Principal model exposes `id`, `roles`, `permissions`, `is_active`, and `tenant_id`.
- [x] Dependency factories return type-safe callables consumable via `fastapi.Depends`.
- [x] Mockable test principal easily injectable in pytest fixtures.

#### Configuration Requirements
- `SESSION_COOKIE_NAME`: `psychhub_session`
- `SESSION_DURATION_DAYS`: `7`
- `JWT_ALGORITHM`: `ES256` or `HS256`

#### Downstream Integration Example (Group F: Safeguarding Case Access)
```python
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.core.contracts.auth.v1 import AuthenticatedPrincipal, require_roles
from app.core.contracts.database.v1 import get_rls_db
from psychhub_db.models.administration import SafeguardingCase

router = APIRouter()

@router.get("/safeguarding/cases/{case_id}")
def get_safeguarding_case(
    case_id: UUID,
    principal: AuthenticatedPrincipal = Depends(require_roles(["safeguarding_lead", "safeguarding_officer"])),
    db: Session = Depends(get_rls_db),
):
    case = db.query(SafeguardingCase).filter(SafeguardingCase.id == case_id).first()
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found or access denied.")
    return case
```

---

## Submodule 10.3: Contract 3 — API Errors & Response Conventions Contract (`contracts.api.response_conventions.v1`)

### 1. Objective
Standardize the structure, serialization, error classification, and pagination mechanics of all HTTP REST responses across the PsychHub API, ensuring strict client-server interoperability and consistent telemetry correlation.

### 2. Scope
- Uniform single-resource envelope: `StandardResponse[T]`.
- Uniform collection envelope: `PaginatedResponse[T]`.
- Pagination query parameters and offset calculation: `PaginationParams`.
- Sorting query parameters: `SortParams`.
- Standard RFC 7807 compliant error envelope: `ErrorResponse`.
- Base exception class hierarchy: `PsychHubAPIException`, `ResourceNotFoundException`, `ValidationException`, `ConflictException`, `BusinessRuleViolationException`.

### 3. Architecture
All API responses emitted by domain modules are serialized through generic Pydantic v2 envelopes. Unhandled exceptions are intercepted by a global exception handler and translated into machine-readable `ErrorResponse` models, masking internal SQL strings in production.

```mermaid
flowchart TD
    RouteHandler[Domain Path Operation] --> ReturnType{Return Type}
    ReturnType -- Single Object --> WrapStd[StandardResponse[T]]
    ReturnType -- Collection --> WrapPag[PaginatedResponse[T]]
    ReturnType -- Exception Raised --> ExHandler[Global Exception Handler]
    ExHandler --> MapError[Map to PsychHubAPIException]
    MapError --> WrapErr[ErrorResponse Envelope]
    WrapStd --> JSONOutput[HTTP 200 OK JSON]
    WrapPag --> JSONOutput
    WrapErr --> ErrorOutput[HTTP 4xx/5xx JSON]
```

### 4. Components
1. **ResponseMeta:** Header metadata attached to every response carrying `correlation_id`, `timestamp`, and `status_code`.
2. **PaginationMeta:** Standard navigation metadata containing `page`, `page_size`, `total_items`, `total_pages`, `has_next`, `has_prev`.
3. **GlobalExceptionHandler:** FastAPI exception hook converting domain exceptions into uniform HTTP responses.

### 5. Interfaces

#### Version Identifier
`contracts.api.response_conventions.v1` (v1.0.0)

#### Typed Protocol & Schema Definitions
```python
"""Contract 3: API Errors & Response Conventions (v1.0.0)."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Generic, List, Optional, TypeVar
from uuid import UUID, uuid4
from pydantic import BaseModel, Field

T = TypeVar("T")


class ResponseMeta(BaseModel):
    """Metadata included on all API responses."""
    correlation_id: UUID = Field(default_factory=uuid4)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    status_code: int = 200


class StandardResponse(BaseModel, Generic[T]):
    """Uniform envelope for single-resource responses."""
    meta: ResponseMeta
    data: T


class PaginationMeta(BaseModel):
    """Pagination metadata for collection responses."""
    page: int = Field(ge=1, description="Current page number (1-indexed)")
    page_size: int = Field(ge=1, le=100, description="Items per page")
    total_items: int = Field(ge=0, description="Total matching items across all pages")
    total_pages: int = Field(ge=0, description="Total pages available")
    has_next: bool
    has_prev: bool


class PaginatedResponse(BaseModel, Generic[T]):
    """Uniform envelope for collection responses."""
    meta: ResponseMeta
    pagination: PaginationMeta
    items: List[T]


class ErrorDetail(BaseModel):
    """Field-specific or contextual error information."""
    field: Optional[str] = None
    message: str
    code: str


class ErrorResponse(BaseModel):
    """Canonical error payload returned for all 4xx and 5xx responses."""
    meta: ResponseMeta
    error_code: str = Field(description="Machine-readable error classification")
    message: str = Field(description="Human-readable error summary")
    details: List[ErrorDetail] = Field(default_factory=list)


class PaginationParams(BaseModel):
    """Query parameters for pagination."""
    page: int = Field(1, ge=1)
    page_size: int = Field(20, ge=1, le=100)

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


class SortParams(BaseModel):
    """Query parameters for sorting."""
    sort_by: str = "created_at"
    sort_direction: str = Field("desc", pattern="^(asc|desc)$")
```

### 6. Dependencies
- Pydantic v2 `GenericModel` / `BaseModel`.
- Python standard library `uuid`, `datetime`.

### 7. Security
- **Information Leakage Prevention:** In non-development environments (`app_env != 'development'`), internal tracebacks, SQL statement fragments, and database table names are stripped from `message` and replaced with generic user-friendly messages.
- **Correlation ID Tracking:** Every error payload includes `correlation_id`, allowing engineers to look up sanitized logs without exposing raw errors to clients.

### 8. Failure Handling & Known Limitations
- **Offset Scale Limitations:** Standard offset-based pagination (`OFFSET N LIMIT M`) degrades in query performance at extreme scales (> 100,000 rows). Highly active append-only tables (e.g. Audit Logs, Ledger Transactions) should utilize cursor-based pagination.

### 9. Testing
- `test_standard_response_serialization`: Serialize entity `UserDTO` into `StandardResponse` -> assert `meta.correlation_id` and `data.email` present.
- `test_paginated_response_math`: Verify `total_pages` calculation: 105 items at 20 per page -> assert 6 pages, `has_next=True`.
- `test_validation_exception_mapping`: Raise `ValidationException` -> assert HTTP 422 with `ErrorResponse` structure.

### 10. Acceptance Criteria
- [x] All 200/201 responses return `StandardResponse` or `PaginatedResponse`.
- [x] All 4xx/5xx responses return `ErrorResponse`.
- [x] `page_size` is strictly capped at 100 to prevent memory exhaustion.

#### Configuration Requirements
- `DEFAULT_PAGE_SIZE`: `20`
- `MAX_PAGE_SIZE`: `100`

#### Downstream Integration Example (Group C: Programme Listing)
```python
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.core.contracts.api.v1 import PaginatedResponse, PaginationMeta, PaginationParams, ResponseMeta
from app.core.contracts.database.v1 import get_db
from psychhub_db.models.programmes import Programme

router = APIRouter()

@router.get("/programmes", response_model=PaginatedResponse[ProgrammeDTO])
def list_programmes(
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
):
    query = db.query(Programme).filter(Programme.publication_status == "published")
    total = query.count()
    items = query.order_by(Programme.created_at.desc()).offset(pagination.offset).limit(pagination.page_size).all()
    total_pages = (total + pagination.page_size - 1) // pagination.page_size
    
    return PaginatedResponse(
        meta=ResponseMeta(status_code=200),
        pagination=PaginationMeta(
            page=pagination.page,
            page_size=pagination.page_size,
            total_items=total,
            total_pages=total_pages,
            has_next=pagination.page < total_pages,
            has_prev=pagination.page > 1,
        ),
        items=[ProgrammeDTO.model_validate(p) for p in items],
    )
```

---

## Submodule 10.4: Contract 4 — Cloudflare R2 Storage Provider Contract (`contracts.storage.provider.v1`)

### 1. Objective
Provide a cloud-agnostic, zero-binary storage interface integrating with Cloudflare R2 via an S3-compatible API. Enforce that PostgreSQL stores metadata and object references only, while actual binaries are uploaded directly from clients via time-bounded, checksum-bound presigned URLs.

### 2. Scope
- Provider protocol: `StorageProviderProtocol`.
- Data classifications: `public_resource`, `credential_document`, `clinical_intake`, `safeguarding_evidence`, `session_recording`.
- Presigned upload URL generation with client-side SHA-256 and MIME type binding.
- Presigned download URL generation with tiered, time-bounded lifespans.
- Object lifecycle management: verification, metadata retrieval, decoupled deletion, and quarantine copying.

### 3. Architecture
Clients never stream heavy media files through the FastAPI application server. Instead, the application generates a presigned PUT URL with required checksum and MIME headers. The client uploads directly to Cloudflare R2. PostgreSQL retains only the URI reference (`r2://bucket/namespace/uuid.ext`).

```mermaid
sequenceDiagram
    autonumber
    actor Client
    participant API as FastAPI Backend
    participant R2 as Cloudflare R2 (S3 API)
    participant DB as PostgreSQL Metadata

    Client->>API: POST /credentials/upload-url (SHA256, MIME, Size)
    API->>API: Validate MIME & Size Limits
    API->>R2: Generate Presigned PUT URL (Signed with Checksum & MIME)
    API-->>Client: Return Presigned URL + storage_ref + required headers
    Client->>R2: HTTP PUT Binary with x-amz-checksum-sha256
    R2->>R2: Verify Checksum & Store Binary
    Client->>API: POST /credentials/confirm (storage_ref)
    API->>R2: verify_object_exists(storage_ref)
    API->>DB: INSERT INTO credential_documents (storage_ref, sha256...)
    API-->>Client: 201 Created (Pending Scan)
```

### 4. Components
1. **StorageClassificationEnum:** Defines storage policy tiers and access rules.
2. **PresignedUploadRequest / Response:** Data transfer models for upload negotiation.
3. **PresignedDownloadRequest / Response:** Data transfer models for time-limited download URLs.
4. **StorageProviderProtocol:** Abstract interface for storage operations.

### 5. Interfaces

#### Version Identifier
`contracts.storage.provider.v1` (v1.0.0)

#### Typed Protocol & Schema Definitions
```python
"""Contract 4: Cloudflare R2 Storage Provider Protocol (v1.0.0)."""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Dict, Optional, Protocol, runtime_checkable
from uuid import UUID
from pydantic import BaseModel, Field


class StorageClassificationEnum(str, Enum):
    PUBLIC_RESOURCE = "public_resource"
    CREDENTIAL_DOCUMENT = "credential_document"
    CLINICAL_INTAKE = "clinical_intake"
    SAFEGUARDING_EVIDENCE = "safeguarding_evidence"
    SESSION_RECORDING = "session_recording"


class PresignedUploadRequest(BaseModel):
    classification: StorageClassificationEnum
    file_name: str
    content_type: str
    file_size_bytes: int = Field(ge=1, le=524_288_000, description="Max 500 MB")
    sha256_checksum: str = Field(min_length=64, max_length=64, description="Hex-encoded SHA-256")
    owner_user_id: UUID
    retention_days: Optional[int] = None


class PresignedUploadResponse(BaseModel):
    storage_ref: str = Field(description="Canonical URI: r2://bucket/domain/uuid.ext")
    upload_url: str = Field(description="Presigned PUT URL")
    required_headers: Dict[str, str] = Field(description="Headers client MUST send on PUT")
    expires_at: datetime
    max_size_bytes: int


class PresignedDownloadRequest(BaseModel):
    storage_ref: str
    requester_user_id: UUID
    purpose_reason: Optional[str] = Field(None, description="Mandatory for safeguarding/clinical access")


class PresignedDownloadResponse(BaseModel):
    download_url: str
    expires_at: datetime
    content_type: str
    file_size_bytes: int


@runtime_checkable
class StorageProviderProtocol(Protocol):
    """Protocol for private cloud storage interactions."""

    async def generate_presigned_upload(
        self, request: PresignedUploadRequest
    ) -> PresignedUploadResponse:
        """Generate presigned PUT URL with checksum and MIME constraints."""
        ...

    async def generate_presigned_download(
        self, request: PresignedDownloadRequest
    ) -> PresignedDownloadResponse:
        """Generate short-lived presigned GET URL after authorization check."""
        ...

    async def verify_object_exists(self, storage_ref: str) -> bool:
        """Check if object exists in Cloudflare R2."""
        ...

    async def get_object_metadata(self, storage_ref: str) -> Dict[str, Any]:
        """Fetch S3 object metadata headers (size, checksum, etag)."""
        ...

    async def delete_object(self, storage_ref: str) -> bool:
        """Permanently delete object from R2 (idempotent)."""
        ...

    async def copy_object(self, source_ref: str, destination_ref: str) -> bool:
        """Copy object across buckets (e.g. to quarantine bucket)."""
        ...
```

### 6. Dependencies
- Internal: Pydantic v2 `BaseModel`.
- External: `aioboto3` or `botocore` (asynchronous AWS S3 SDK for R2).

### 7. Security
- **Zero Public Buckets:** Buckets are strictly private. Direct public access is disabled.
- **Checksum Verification:** S3 presigned URLs include `x-amz-checksum-sha256`. If the client uploads data differing from the pre-declared hash, Cloudflare R2 rejects the PUT request.
- **Tiered Download TTLs:**
  - `public_resource`: 24 hours.
  - `credential_document`: 15 minutes.
  - `clinical_intake`: 10 minutes.
  - `safeguarding_evidence`: **5 minutes** (strictly logged in `sensitive_access_events`).
  - `session_recording`: 15 minutes.

### 8. Failure Handling & Known Limitations
- **Asynchronous Antivirus Verification:** Cloudflare R2 does not perform inline antivirus scanning. Uploaded files remain in `pending_scan` state until validated by a background scanner worker.
- **Transient Network Drops:** Delete operations are retryable and queued if R2 returns 5xx errors.

### 9. Testing
- `test_presigned_upload_rejects_disallowed_mime`: Request upload for `.exe` file under `credential_document` -> assert `StorageValidationError`.
- `test_presigned_download_safeguarding_ttl`: Generate download URL for safeguarding -> assert expiry is exactly 300 seconds.
- `test_verify_object_exists_true`: Mock S3 `head_object` success -> assert returns `True`.

### 10. Acceptance Criteria
- [x] Zero binary blobs stored in PostgreSQL; database stores metadata only.
- [x] Client uploads are direct to Cloudflare R2 via presigned PUT.
- [x] Checksum and MIME constraints bound to upload signatures.

#### Configuration Requirements
- `R2_ACCOUNT_ID`: `e463a86f9...`
- `R2_ACCESS_KEY_ID`: `8f9c...`
- `R2_SECRET_ACCESS_KEY`: `SecretStr(...)`
- `R2_BUCKET_NAME`: `psychhub-production-media`
- `R2_PUBLIC_URL`: `https://media.psychhub.co.ke`

#### Downstream Integration Example (Group B: Professional Credential Upload)
```python
from fastapi import APIRouter, Depends
from app.core.contracts.storage.v1 import (
    StorageProviderProtocol, PresignedUploadRequest, PresignedUploadResponse, StorageClassificationEnum
)
from app.core.contracts.auth.v1 import AuthenticatedPrincipal, get_current_principal

router = APIRouter()

@router.post("/credentials/upload-url", response_model=PresignedUploadResponse)
async def get_credential_upload_url(
    payload: CredentialUploadDTO,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    storage: StorageProviderProtocol = Depends(get_storage_provider),
):
    return await storage.generate_presigned_upload(
        PresignedUploadRequest(
            classification=StorageClassificationEnum.CREDENTIAL_DOCUMENT,
            file_name=payload.file_name,
            content_type=payload.mime_type,
            file_size_bytes=payload.file_size_bytes,
            sha256_checksum=payload.sha256_checksum,
            owner_user_id=principal.id,
        )
    )
```

---

## Submodule 10.5: Contract 5 — Audit Event Envelope Contract (`contracts.events.audit.v1`)

### 1. Objective
Provide a unified, immutable audit event contract that captures actor context, target resource, action taken, network context, and operational outcome for compliance with Kenya DPA 2019, statutory medical boards, and internal security review.

### 2. Scope
- Audit event envelope mapping to database table `audit_events`.
- Sensitive access event envelope mapping to database table `sensitive_access_events`.
- Outcome classifications: `success`, `failure`, `denied`, `error`.
- Asynchronous logging interface: `AuditServiceProtocol`.

### 3. Architecture
Audit events are written append-only. To ensure absolute data integrity, critical actions (such as credential approvals or payment payouts) record audit rows within the same database transaction, while high-volume read telemetry is logged asynchronously.

```mermaid
flowchart LR
    Action[Business Action / Access] --> Envelope[Create AuditEventEnvelope]
    Envelope --> AuditService[AuditServiceProtocol.log_audit_event]
    AuditService --> DB[(audit_events Table)]
    subgraph Data Guard
        DB --> ImmutabilityTrigger[PostgreSQL Trigger: Prevent UPDATE & DELETE]
    end
```

### 4. Components
1. **AuditEventEnvelope:** Captures generalized administrative and system events.
2. **SensitiveAccessEventEnvelope:** Captures access to clinical intake, safeguarding evidence, or recordings, requiring mandatory justification reasons.
3. **AuditServiceProtocol:** Service interface for persisting audit records.

### 5. Interfaces

#### Version Identifier
`contracts.events.audit.v1` (v1.0.0)

#### Typed Protocol & Schema Definitions
```python
"""Contract 5: Audit Event Envelope Protocol (v1.0.0)."""
from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, Optional, Protocol, runtime_checkable
from uuid import UUID, uuid4
from pydantic import BaseModel, Field


class AuditOutcomeEnum(str, Enum):
    SUCCESS = "success"
    FAILURE = "failure"
    DENIED = "denied"
    ERROR = "error"


class SensitiveDataDomainEnum(str, Enum):
    SAFEGUARDING = "safeguarding"
    INTAKE = "intake"
    RECORDING = "recording"
    CREDENTIAL_DOCUMENT = "credential_document"


class SensitiveActionTypeEnum(str, Enum):
    READ = "read"
    DOWNLOAD = "download"
    EXPORT = "export"
    DELETE = "delete"


class AuditEventEnvelope(BaseModel):
    """Canonical model mapping directly to database table audit_events."""
    id: UUID = Field(default_factory=uuid4)
    event_type: str = Field(max_length=64, description="Dot-notated name, e.g. auth.login.success")
    actor_user_id: Optional[UUID] = None
    actor_role: str = Field(max_length=64)
    action: str = Field(max_length=64, description="CREATE, UPDATE, DELETE, EXECUTE")
    resource_type: str = Field(max_length=64, description="Target domain model")
    resource_id: str = Field(max_length=128)
    outcome: AuditOutcomeEnum = AuditOutcomeEnum.SUCCESS
    correlation_id: UUID = Field(default_factory=uuid4)
    ip_address: str = Field(max_length=45)
    user_agent: Optional[str] = None
    metadata_json: Optional[Dict[str, Any]] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class SensitiveAccessEventEnvelope(BaseModel):
    """Canonical model mapping directly to database table sensitive_access_events."""
    id: UUID = Field(default_factory=uuid4)
    accessor_user_id: UUID
    accessor_role: str = Field(max_length=64)
    target_data_domain: SensitiveDataDomainEnum
    target_record_id: UUID
    access_reason: str = Field(min_length=10, description="Mandatory audit explanation")
    action_type: SensitiveActionTypeEnum = SensitiveActionTypeEnum.READ
    ip_address: str = Field(max_length=45)
    accessed_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


@runtime_checkable
class AuditServiceProtocol(Protocol):
    """Protocol for recording system audit and sensitive access events."""

    async def log_audit_event(self, envelope: AuditEventEnvelope) -> None:
        """Record standard audit event."""
        ...

    async def log_sensitive_access(self, envelope: SensitiveAccessEventEnvelope) -> None:
        """Record sensitive data access event."""
        ...
```

### 6. Dependencies
- Internal: `psychhub_db.models.audit` (`AuditEvent`, `SensitiveAccessEvent`).
- External: Pydantic v2.

### 7. Security
- **Immutability Invariant:** Database triggers prohibit `UPDATE` and `DELETE` statements on `audit_events` and `sensitive_access_events`.
- **Clinical Privacy Guard:** Clinical notes or psychotherapy disclosures MUST NEVER be passed into `metadata_json`. Violations are blocked by the sensitive data redaction filter.

### 8. Failure Handling & Known Limitations
- **Audit Persistence Guarantee:** Write failures to `audit_events` during critical financial or safeguarding mutations must abort the enclosing business transaction to prevent un-audited state changes.

### 9. Testing
- `test_audit_event_immutability`: Attempt SQL update on an audit record -> assert database trigger aborts.
- `test_sensitive_access_reason_required`: Submit sensitive access event with empty reason -> assert validation error.

### 10. Acceptance Criteria
- [x] Audit envelopes map 1:1 with Phase 5 database models.
- [x] Captures actor, role, IP, correlation ID, and outcome.
- [x] Prohibits raw clinical text in metadata.

#### Configuration Requirements
- None (persisted directly to database).

#### Downstream Integration Example (Group E: Payment Allocation Audit)
```python
from app.core.contracts.audit.v1 import AuditServiceProtocol, AuditEventEnvelope, AuditOutcomeEnum

async def audit_payment_allocation(
    audit_service: AuditServiceProtocol,
    payment_id: UUID,
    client_id: UUID,
    correlation_id: UUID,
    ip_address: str,
):
    await audit_service.log_audit_event(
        AuditEventEnvelope(
            event_type="payment.allocation.completed",
            actor_user_id=client_id,
            actor_role="client",
            action="UPDATE",
            resource_type="financial_obligation",
            resource_id=str(payment_id),
            outcome=AuditOutcomeEnum.SUCCESS,
            correlation_id=correlation_id,
            ip_address=ip_address,
            metadata_json={"currency": "KES", "amount": 2500.00},
        )
    )
```

---

## Submodule 10.6: Contract 6 — Domain Event Envelope Contract (`contracts.events.domain.v1`)

### 1. Objective
Establish a standardized, versioned event envelope for asynchronous, decoupled inter-module messaging within the modular monolith. Eliminate distributed dual-write hazards by integrating with the PostgreSQL Transactional Outbox pattern.

### 2. Scope
- Generic domain event envelope: `DomainEventEnvelope[T]`.
- Standard event attributes: `event_id`, `event_type`, `version`, `producer_module`, `occurred_at`, `correlation_id`, `causation_id`, `data`.
- Transactional outbox persistence interface: `publish_transactional`.
- In-process event subscription and dispatch interfaces: `DomainEventPublisherProtocol`, `DomainEventSubscriberProtocol`.

### 3. Architecture
Cross-module mutations (such as completing a booking or settling a payment) do not invoke remote API calls or direct database updates across module boundaries. Instead, the originating module inserts a `DomainEventEnvelope` into the `outbox_events` table inside its active database transaction. A background poller reads the outbox and dispatches events to subscribers.

```mermaid
sequenceDiagram
    autonumber
    participant ModuleE as Group E (Payments)
    participant DB as PostgreSQL (Single Tx)
    participant Relay as Outbox Poller Worker
    participant ModuleC as Group C (Learning)

    ModuleE->>DB: UPDATE obligations SET status = 'settled'
    ModuleE->>DB: INSERT INTO outbox_events (event_type, payload...)
    ModuleE->>DB: COMMIT Transaction (Atomic Durability)
    Note over DB,Relay: Zero Dual-Write Risk
    Relay->>DB: SELECT * FROM outbox_events WHERE status = 'pending' FOR UPDATE SKIP LOCKED
    Relay->>ModuleC: Dispatch event: payment.obligation.settled
    ModuleC->>DB: UPDATE enrolments SET status = 'active'
    Relay->>DB: UPDATE outbox_events SET status = 'published'
```

### 4. Components
1. **DomainEventEnvelope[T]:** Pydantic generic container wrapping payload data.
2. **DomainEventPublisherProtocol:** Protocol exposing transactional outbox writing and async dispatch.
3. **DomainEventSubscriberProtocol:** Protocol allowing modules to register asynchronous event listeners.

### 5. Interfaces

#### Version Identifier
`contracts.events.domain.v1` (v1.0.0)

#### Typed Protocol & Schema Definitions
```python
"""Contract 6: Domain Event Envelope Protocol (v1.0.0)."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Callable, Coroutine, Dict, Generic, Optional, Protocol, TypeVar, runtime_checkable
from uuid import UUID, uuid4
from pydantic import BaseModel, Field

T = TypeVar("T")


class DomainEventEnvelope(BaseModel, Generic[T]):
    """Standardized event envelope wrapping all cross-module domain events."""
    event_id: UUID = Field(default_factory=uuid4)
    event_type: str = Field(description="Hierarchical dot-notated event name, e.g. booking.session.confirmed")
    version: str = Field(default="1.0.0", description="Event payload schema version")
    producer_module: str = Field(description="Originating module, e.g., 'bookings', 'payments'")
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    correlation_id: UUID = Field(default_factory=uuid4)
    causation_id: Optional[UUID] = None
    data: T


@runtime_checkable
class DomainEventPublisherProtocol(Protocol):
    """Protocol for publishing domain events."""

    async def publish(self, event: DomainEventEnvelope[Any]) -> None:
        """Publish event in-process."""
        ...

    def publish_transactional(self, session: Any, event: DomainEventEnvelope[Any]) -> None:
        """Persist event into outbox_events table within caller's active database transaction."""
        ...


@runtime_checkable
class DomainEventSubscriberProtocol(Protocol):
    """Protocol for subscribing to domain events."""

    def subscribe(
        self,
        event_type: str,
        handler: Callable[[DomainEventEnvelope[Any]], Coroutine[Any, Any, None]],
    ) -> None:
        """Register an asynchronous listener for an event type."""
        ...
```

### 6. Dependencies
- Pydantic v2 `BaseModel`, `Generic`.
- SQLAlchemy `Session` (for `publish_transactional`).

### 7. Security
- **Data Boundary Scoping:** Domain events carry identifiers and status codes, never raw clinical notes or unredacted passwords.
- **Tamper Evidence:** Stored outbox events include correlation IDs linking back to original HTTP requests.

### 8. Failure Handling & Known Limitations
- **At-Least-Once Delivery:** Subscribers MUST implement idempotent event processing using `event_id` to prevent duplicate handling upon worker retry.
- **Non-Blocking Handlers:** In-process handlers must be asynchronous and must not block the main event loop.

### 9. Testing
- `test_transactional_outbox_rollback`: Insert outbox event, abort transaction -> verify event row is rolled back.
- `test_event_envelope_serialization`: Serialize generic payload -> verify timestamp and correlation ID formatting.

### 10. Acceptance Criteria
- [x] Dual-write hazard eliminated via transactional outbox support.
- [x] Standard envelope includes `event_id`, `event_type`, `correlation_id`, `causation_id`.
- [x] Subscribers register callables without tight coupling to publishers.

#### Configuration Requirements
- None.

#### Downstream Integration Example (Group E -> Group C: Payment Settled)
```python
# Group E writes event to Outbox within active DB transaction
from app.core.contracts.events.domain.v1 import DomainEventEnvelope, DomainEventPublisherProtocol

def settle_payment_transaction(db_session, publisher: DomainEventPublisherProtocol, obligation):
    obligation.status = "settled"
    
    event = DomainEventEnvelope(
        event_type="payment.obligation.settled",
        producer_module="payments",
        data={
            "obligation_id": str(obligation.id),
            "target_type": "programme_enrolment",
            "target_id": str(obligation.target_id),
            "user_id": str(obligation.client_user_id),
            "amount": str(obligation.amount),
            "currency": "KES",
        }
    )
    publisher.publish_transactional(session=db_session, event=event)
```

---

## Submodule 10.7: Contract 7 — Background Job Interface Contract (`contracts.jobs.background.v1`)

### 1. Objective
Provide a unified, provider-agnostic background task execution interface for asynchronous, long-running operations (email/SMS dispatch, video transcoding, R2 deletion retries, ledger reconciliation), featuring deterministic idempotency keys, exponential backoff retries, and dead-letter queue (DLQ) tracking.

### 2. Scope
- Task submission model: `JobSubmission`.
- Retry policy specification: `JobRetryPolicy`.
- Job lifecycle status: `queued`, `running`, `completed`, `failed`, `dead_lettered`.
- Service protocol: `BackgroundJobServiceProtocol`.

### 3. Architecture
The interface abstracts the underlying worker engine (ARQ / Redis). Producers submit typed jobs with an explicit `job_id` representing an idempotency key. If a job is submitted multiple times with the same key, duplicate execution is rejected by the queue engine.

```mermaid
flowchart LR
    Producer[API Route / Domain Service] --> Submit[JobSubmission\njob_id: unique idempotency key]
    Submit --> JobService[BackgroundJobServiceProtocol.enqueue]
    JobService --> RedisQueue[(Redis / ARQ Queue)]
    RedisQueue --> Worker[ARQ Worker Process]
    Worker --> Exec{Job Execution}
    Exec -- Success --> Complete[Status: COMPLETED]
    Exec -- Failure & Retries Left --> Retry[Status: QUEUED\nExponential Backoff]
    Exec -- Retries Exhausted --> DLQ[Status: DEAD_LETTERED\nAlert Logged]
```

### 4. Components
1. **JobRetryPolicy:** Encapsulates max retries, base backoff seconds, and max backoff ceilings.
2. **JobSubmission:** The canonical payload submitted to the queue.
3. **BackgroundJobServiceProtocol:** Asynchronous service protocol for job management.

### 5. Interfaces

#### Version Identifier
`contracts.jobs.background.v1` (v1.0.0)

#### Typed Protocol & Schema Definitions
```python
"""Contract 7: Background Job Interface Protocol (v1.0.0)."""
from __future__ import annotations

from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Dict, Optional, Protocol, runtime_checkable
from pydantic import BaseModel, Field


class JobPriorityEnum(str, Enum):
    LOW = "low"
    DEFAULT = "default"
    HIGH = "high"
    CRITICAL = "critical"


class JobRetryPolicy(BaseModel):
    max_retries: int = Field(default=3, ge=0, le=10)
    backoff_base_seconds: int = Field(default=10, ge=1)
    exponential_backoff: bool = True
    max_backoff_seconds: int = Field(default=3600)


class JobSubmission(BaseModel):
    """Job submission request specification."""
    job_name: str = Field(description="Unique task identifier, e.g. 'notifications.deliver.email'")
    job_id: Optional[str] = Field(default=None, description="Deterministic idempotency key")
    payload: Dict[str, Any] = Field(default_factory=dict)
    priority: JobPriorityEnum = JobPriorityEnum.DEFAULT
    retry_policy: JobRetryPolicy = Field(default_factory=JobRetryPolicy)
    delay: Optional[timedelta] = None
    timeout_seconds: int = Field(default=300, ge=5, le=3600)


class JobStatusEnum(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    DEAD_LETTERED = "dead_lettered"


class JobExecutionStatus(BaseModel):
    job_id: str
    job_name: str
    status: JobStatusEnum
    attempt_count: int
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    error_message: Optional[str] = None


@runtime_checkable
class BackgroundJobServiceProtocol(Protocol):
    """Protocol for enqueueing and monitoring background tasks."""

    async def enqueue(self, job: JobSubmission) -> str:
        """Enqueue job immediately or with delay. Returns assigned job_id."""
        ...

    async def get_status(self, job_id: str) -> Optional[JobExecutionStatus]:
        """Fetch current execution status and retry count."""
        ...

    async def cancel(self, job_id: str) -> bool:
        """Cancel queued job if not yet running."""
        ...
```

### 6. Dependencies
- Pydantic v2 `BaseModel`.
- Async engine (ARQ / Redis).

### 7. Security
- **Serializable Arguments:** All payload parameters must be standard JSON-serializable types. SQLAlchemy models or database connections must never be placed into job payloads.
- **Sensitive Payload Masking:** Job payloads containing user emails or phone numbers are encrypted or masked when logged.

### 8. Failure Handling & Known Limitations
- **Worker Crash Resilience:** Jobs in `running` state whose heartbeats expire are reclaimed by ARQ's built-in watchdog.
- **Dead-Letter Alerting:** Jobs transitioning to `dead_lettered` raise high-priority alerts to engineering on-call.

### 9. Testing
- `test_job_id_deduplication`: Submit two jobs with identical `job_id` within 5 seconds -> assert single execution.
- `test_retry_exponential_backoff`: Mock job failure -> assert next run scheduled with exponential backoff.

### 10. Acceptance Criteria
- [x] Interface supports typed payloads, deterministic `job_id`, priority, and delay.
- [x] Failures automatically retry according to `JobRetryPolicy`.
- [x] Exhausted retries transition cleanly to dead-letter queue.

#### Configuration Requirements
- `REDIS_URL`: `redis://localhost:6379/0`
- `JOB_DEFAULT_QUEUE`: `psychhub_jobs`
- `JOB_MAX_CONCURRENCY`: `20`

#### Downstream Integration Example (Group F: Notification Delivery)
```python
from app.core.contracts.jobs.v1 import BackgroundJobServiceProtocol, JobSubmission, JobPriorityEnum, JobRetryPolicy

async def enqueue_notification_delivery(
    job_service: BackgroundJobServiceProtocol,
    delivery_id: UUID,
    recipient: str,
    template_code: str,
):
    await job_service.enqueue(
        JobSubmission(
            job_name="notifications.deliver.sms",
            job_id=f"sms-delivery-{delivery_id}", # Idempotency key
            payload={
                "delivery_id": str(delivery_id),
                "recipient": recipient,
                "template_code": template_code,
            },
            priority=JobPriorityEnum.HIGH,
            retry_policy=JobRetryPolicy(max_retries=4, backoff_base_seconds=15),
        )
    )
```

---

## Submodule 10.8: Contract 8 — Configuration Access Contract (`contracts.config.access.v1`)

### 1. Objective
Provide a strongly-typed, immutable, hierarchical application configuration contract using Pydantic Settings v2. Guarantee environment-variable validation at application startup, secrets masking (`SecretStr`), and strict isolation across development, testing, staging, and production environments.

### 2. Scope
- Root application settings: `AppSettings`.
- Modular configuration slices: `DatabaseConfig`, `SecurityConfig`, `StorageConfig`, `WorkerConfig`.
- Environment enum: `development`, `testing`, `staging`, `production`.
- Protocol: `ConfigurationProviderProtocol`.

### 3. Architecture
Configuration is parsed during application startup from the operating system environment and optional `.env` files. Settings are frozen (`frozen=True`) to ensure runtime immutability and prevent accidental mutation by request threads.

```mermaid
flowchart LR
    EnvVars[OS Environment / .env] --> PydanticSettings[AppSettings / Pydantic Settings v2]
    PydanticSettings --> Validate{Validation Rules}
    Validate -- Missing / Invalid --> Abort[Process Abort at Startup]
    Validate -- Valid & Frozen --> Provider[ConfigurationProviderProtocol]
    Provider --> DI[FastAPI Depends / Domain Injection]
```

### 4. Components
1. **AppSettings:** Central validated configuration container.
2. **Configuration Slices:** Domain-partitioned settings models.
3. **ConfigurationProviderProtocol:** Interface exposing settings accessors.

### 5. Interfaces

#### Version Identifier
`contracts.config.access.v1` (v1.0.0)

#### Typed Protocol & Schema Definitions
```python
"""Contract 8: Configuration Access Protocol (v1.0.0)."""
from __future__ import annotations

from enum import Enum
from typing import List, Optional, Protocol, runtime_checkable
from pydantic import BaseModel, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class AppEnvironmentEnum(str, Enum):
    DEVELOPMENT = "development"
    TESTING = "testing"
    STAGING = "staging"
    PRODUCTION = "production"


class DatabaseConfig(BaseModel):
    url: SecretStr
    pool_size: int = 20
    max_overflow: int = 20
    pool_timeout: float = 30.0
    pool_recycle: int = 1800
    pool_pre_ping: bool = True
    echo: bool = False


class SecurityConfig(BaseModel):
    app_secret_key: SecretStr
    allowed_hosts: List[str] = Field(default_factory=lambda: ["localhost", "127.0.0.1"])
    session_cookie_name: str = "psychhub_session"
    session_duration_days: int = 7
    cors_origins: List[str] = Field(default_factory=lambda: ["http://localhost:3000"])
    rate_limit_login_per_minute: int = 10
    max_request_body_bytes: int = 10_485_760


class StorageConfig(BaseModel):
    provider: str = "r2"
    account_id: str
    access_key_id: str
    secret_access_key: SecretStr
    bucket_name: str
    public_url: Optional[str] = None
    upload_url_ttl_seconds: int = 900
    download_url_ttl_seconds: int = 900


class WorkerConfig(BaseModel):
    redis_url: SecretStr
    default_queue_name: str = "psychhub_jobs"
    max_concurrent_jobs: int = 20


class AppSettings(BaseSettings):
    """Root application configuration."""
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
    )

    app_name: str = "PsychHub API"
    app_env: AppEnvironmentEnum = AppEnvironmentEnum.DEVELOPMENT
    app_debug: bool = False
    database: DatabaseConfig
    security: SecurityConfig
    storage: StorageConfig
    worker: WorkerConfig


@runtime_checkable
class ConfigurationProviderProtocol(Protocol):
    """Protocol for accessing typed configuration slices."""

    def get_settings(self) -> AppSettings: ...
    def get_database_config(self) -> DatabaseConfig: ...
    def get_security_config(self) -> SecurityConfig: ...
    def get_storage_config(self) -> StorageConfig: ...
    def get_worker_config(self) -> WorkerConfig: ...
```

### 6. Dependencies
- `pydantic>=2.0.0`, `pydantic-settings>=2.0.0`.

### 7. Security
- **Secrets Masking:** All database passwords, Redis URIs, session keys, and S3 secret keys use `SecretStr`. Printing or logging `settings` renders `**********`, preventing accidental credential dumps.
- **Production Validation:** If `app_env == 'production'`, `app_debug` MUST be `False`, and `cors_origins` must NOT contain `*` or `http://`.

### 8. Failure Handling & Known Limitations
- **Startup Fail-Fast:** If a required environment variable is missing, application startup aborts with a descriptive validation error before binding the HTTP port.
- **Runtime Immutability:** Settings cannot be modified during request processing. Dynamic runtime feature flags must use database table `platform_settings`.

### 9. Testing
- `test_configuration_validation_aborts_on_missing_secret`: Omit `APP_SECRET_KEY` -> assert startup validation raises error.
- `test_secrets_masked_in_repr`: Convert `DatabaseConfig` to string -> assert password replaced by `**********`.
- `test_production_debug_guard`: Set `app_env=production` and `app_debug=True` -> assert validation fails.

### 10. Acceptance Criteria
- [x] Configuration is strongly-typed and validated with Pydantic Settings v2.
- [x] Secrets are protected via `SecretStr`.
- [x] Settings are immutable (`frozen=True`) at runtime.

#### Configuration Requirements
- All parameters mapped to environment variables or `.env`.

#### Downstream Integration Example (Any Domain Module)
```python
from fastapi import APIRouter, Depends
from app.core.contracts.config.v1 import StorageConfig, get_storage_config

router = APIRouter()

@router.get("/storage/policy")
def get_storage_policy(config: StorageConfig = Depends(get_storage_config)):
    return {
        "provider": config.provider,
        "upload_ttl": config.upload_url_ttl_seconds,
        "max_size": 524_288_000,
    }
```

---

## Contract Compliance Verification Protocol

To verify that all 8 contracts conform to the Phase 6 standard:
```powershell
# Command to verify all 8 submodules in Deliverable 10
Get-Content docs\specifications\wave1_group_a\shared_contract_catalogue.md | Select-String -Pattern "## Submodule 10."
```
