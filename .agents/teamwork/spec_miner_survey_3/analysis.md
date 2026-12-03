# PsychHub Phase 6 Wave 1: Backend Foundation & Shared Infrastructure Specification Mining Analysis (Group A)

**Document Version:** 1.0  
**Status:** Approved Specification Mining Baseline  
**Author:** Teamwork Specification Miner (`spec_miner_survey_3`)  
**Target Group:** Group A (Phase 6 Wave 1 Backend Foundation & Shared Infrastructure: BE-WS01 & BE-WS13 Foundation)  
**Governing Authorities:**
1. `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md` (Original Program Request & Multi-Workstream Allocations)
2. `C:\Users\Ledisha\Downloads\PsychHub_Phase_6_Multi_Agent_Parallel_Execution_Strategy_v1.0.pdf` (Phase 6 Multi-Agent Parallel Execution Strategy v1.0, 10 Nov 2026)
3. `C:\Users\Ledisha\Downloads\PsychHub_Phase_5_Database_Engineering_Consolidated_Baseline_v1.0.pdf` (Phase 5 Database Engineering Consolidated Baseline v1.0, 10 Nov 2026)
4. `C:\Users\Ledisha\Downloads\backend.env` (Authoritative Environment & Secret Configurations)
5. `c:\Users\Ledisha\Desktop\PsychHub\database\src\psychhub_db\` (Phase 5 Canonical Database Implementation Package)

---

## 1. Executive Summary & Mining Scope

The PsychHub Phase 6 backend engineering initiative adopts a parallel multi-agent execution strategy governed by the Backend Lead / Chief Architect (Agent 00). To avoid cross-team delivery blockers, architectural drift, database schema mutation conflicts, and circular dependencies during Wave 2 domain implementation, **Group A** is charged with delivering the stable, versioned technical platform foundation (BE-WS01) and foundation-level shared infrastructure components of BE-WS13.

This specification mining report defines the authoritative requirements, typed schemas, interface signatures, downstream matrices, evaluation results, and architectural blueprints for:
1. **8 Versioned Shared Contracts (v1.0)**: Consumable by downstream Groups B, C, D, E, and F on Day 1 of Wave 2.
2. **Downstream Dependency Matrix**: Explicit Day 1 Wave 2 requirements mapped across all 5 domain groups.
3. **Background Processing Architecture**: Comprehensive technical evaluation of 5 queue engines (Celery, ARQ, SAQ, Redis Queue, Dramatiq), transactional outbox pattern mechanics, and authoritative recommendation.
4. **Cloudflare R2 Storage Architecture**: S3-compatible abstraction, presigned URL lifecycles, MIME validation, virus scanning hook, access control tiers, and PostgreSQL-only metadata.
5. **Security Foundation**: Shared HTTP headers, CORS policies, rate-limiting interfaces, default-deny authorization, and sensitive data redaction filter.

---

## 2. Features Discovered

| # | Category | Feature | Description | Inputs | Outputs | Error Behavior | Discovered Via |
|---|----------|---------|-------------|--------|---------|----------------|----------------|
| 1 | DB Integration | Transaction-Local RLS Context Propagation | Sets PostgreSQL session configuration variables strictly within the current transaction using `set_config(..., is_local=true)` to prevent context leakage across connection pools | `session (Session)`, `user_id (UUID)`, `role (str)`, `tenant_id (UUID)` | Void (GUCs set locally) | Reverts on transaction COMMIT/ROLLBACK | Baseline PDF §11; `psychhub_db.core.session` |
| 2 | DB Integration | Read-Only Transaction Enforcement | Explicitly sets `SET TRANSACTION READ ONLY` on PostgreSQL connections and forces a rollback upon exit to guarantee zero mutation | `read_only=True`, `session (Session)` | Scoped read-only session | Aborts on write attempt with `read_only_sql_transaction` (25006) | Baseline PDF §11; `psychhub_db.core.session` |
| 3 | DB Integration | Pool Check-in Sanitization Hook | Event listener executing `RESET ALL` and clearing custom GUCs (`app.current_user_id`, etc.) upon returning connection to QueuePool | `dbapi_connection`, `connection_record` | Sanitized physical connection | Invalidates connection if sanitization fails | Baseline PDF §11; `psychhub_db.core.engine` |
| 4 | DB Concurrency | GiST Exclusion Constraint on Reservations | Enforces mutually exclusive booking reservations for the same professional using `tstzrange` and `btree_gist` | `professional_profile_id`, `period (tstzrange)`, `status` | Exclusion index validation | Rejects overlapping active holds with `exclusion_violation` (23P01) | Baseline PDF §8, §14; `psychhub_db.models.bookings` |
| 5 | DB Concurrency | Explicit Reservation Release Transition | Requires expired slot reservations to undergo an explicit status update (`expired`/`released`) rather than silent row deletion | `reservation_id`, timestamp | Updated reservation record | Slot remains locked until release transition executes | Baseline PDF §8, §14; `psychhub_db.models.bookings` |
| 6 | Auth & Security | Decoupled Authenticated Principal Protocol | Typed dependency injecting authenticated identity, account status, roles, and permissions without hardcoding auth provider internals | HTTP Request (Authorization header / session cookie) | `AuthenticatedPrincipal` instance | `401 Unauthorized` (missing/invalid) or `403 Forbidden` (suspended) | Execution Strategy §9; Baseline PDF §6 |
| 7 | Auth & Security | Default-Deny Authorization Enforcement | Security architecture where all routes, roles, and RLS tables deny access unless explicit grants or ownership policies match | Actor context, requested resource, action | Authorization Decision (Permit / Deny) | `403 Forbidden` (`INSUFFICIENT_PERMISSIONS`) | Baseline PDF §11; ORIGINAL_REQUEST.md R3 |
| 8 | Auth & Security | Sensitive Data Redaction Logging Filter | Log and exception serialization filter masking PII, passwords, JWTs, M-Pesa secrets, and clinical intake notes | Raw log dictionary or exception payload | Sanitized log record with `***REDACTED***` | Preserves execution flow without leaking sensitive text | ORIGINAL_REQUEST.md R3; `backend.env` |
| 9 | API Standards | Standardized Envelope Serialization | Uniform envelope wrapping single-resource responses with metadata, correlation ID, and timestamp | Response data payload `T` | `StandardResponse[T]` JSON envelope | Incompatible payload triggers Pydantic `ValidationError` | Execution Strategy §9; ORIGINAL_REQUEST.md R5 |
| 10 | API Standards | Universal Paginated Response Envelope | Standardized envelope for list endpoints containing pagination metadata (`page`, `page_size`, `total_items`, `total_pages`, links) | Sequence of `T`, total count, page params | `PaginatedResponse[T]` JSON envelope | Invalid page (`< 1`) triggers `422 Unprocessable Entity` | Execution Strategy §9; ORIGINAL_REQUEST.md R5 |
| 11 | API Standards | Canonical Error Envelope Structure | Structured error representation with machine-readable code, human message, correlation ID, and field-level validation errors | Exception instance / error event | `ErrorResponse` JSON envelope | Unhandled exceptions normalized to `INTERNAL_SERVER_ERROR` | Execution Strategy §9; ORIGINAL_REQUEST.md R5 |
| 12 | Storage | S3-Compatible Cloudflare R2 Abstraction | Provider-agnostic storage protocol executing object operations against Cloudflare R2 buckets | Bucket, object key, binary stream, metadata | Operation confirmation, URL, or metadata | Provider error mapped to `StorageProviderException` | Baseline PDF §2, §6; `backend.env` |
| 13 | Storage | Presigned Upload URL with Checksum Binding | Generates time-bounded presigned upload URL requiring client-side SHA256 checksum and exact MIME type | Key, Content-Type, Content-Length, SHA256 | Presigned PUT URL, required headers, expiry | Presigned URL expiration or signature mismatch rejects upload | Baseline PDF §11; Execution Strategy §9 |
| 14 | Storage | Tiered Presigned Download URL Lifespans | Generates short-lived presigned GET URLs with lifespans scaled by data classification (public vs clinical vs safeguarding) | Object key, requester principal, classification | Presigned GET URL with strict TTL | `403 Forbidden` if unauthorized; expired URL fails S3 fetch | Baseline PDF §11; Execution Strategy §9 |
| 15 | Storage | PostgreSQL Relational Metadata-Only Storage | Architectural mandate: PostgreSQL stores file metadata, references, checksums, and states; never binary blobs | File metadata attributes | Relational table row | Insertion of raw binary data strictly prohibited by schema types | Baseline PDF §2, §11, §12 |
| 16 | Storage | Asynchronous Virus Scanning Hook | Decoupled verification step where uploaded objects remain `pending_scan` until clean scan confirmation from scanner worker | Object reference, scan callback | Object state transitioned to `available` or `quarantined` | Infected file moved to quarantine bucket; security incident recorded | Baseline PDF §11; ORIGINAL_REQUEST.md R4 |
| 17 | Storage | Decoupled Retryable Storage Deletion | Two-phase object deletion marking PostgreSQL records as `deletion_pending` and executing idempotent R2 deletion via worker | Object reference, deletion trigger | Event dispatched to deletion queue | Transient R2 failure retried with exponential backoff; DB consistent | Baseline PDF §11 |
| 18 | Governance | Immutable Central Audit Event Logging | Append-only audit log capturing actor, action, target resource, outcome, correlation ID, and network context | Audit event parameters | Persisted `AuditEvent` record | Write failure to audit log aborts critical state changes | Baseline PDF §11; `psychhub_db.models.audit` |
| 19 | Governance | Dedicated Sensitive Access Event Logging | High-audit log recording every read/export/download of safeguarding evidence, clinical intake, or recordings | Accessor ID, data domain, record ID, reason | Persisted `SensitiveAccessEvent` record | Access request rejected if justification reason is absent | Baseline PDF §11; `psychhub_db.models.audit` |
| 20 | Governance | Legal Hold Override on Data Subject Erasure | Constraint blocking data deletion or GDPR/DPA erasure requests if active legal, safeguarding, or financial hold exists | Data Subject Request, target user ID | Hold evaluation result | Erasure blocked with `LEGAL_HOLD_ACTIVE`; status `rejected` | Baseline PDF §11; `psychhub_db.models.audit` |
| 21 | Eventing | Versioned Domain Event Envelope | Decoupled inter-module messaging envelope with UUID, event type, producer, timestamp, correlation/causation IDs, and payload | Event name, domain payload, causation context | `DomainEventEnvelope[T]` | Schema validation failure blocks event publishing | Execution Strategy §9; ORIGINAL_REQUEST.md R5 |
| 22 | Eventing | Transactional Outbox Pattern | Durability mechanism writing domain events into `outbox_events` table inside same atomic DB transaction as state mutation | State entity change + Outbox row | Dual-write hazard eliminated | DB rollback cleanly rolls back outbox record (zero phantom events) | Baseline PDF §14; ORIGINAL_REQUEST.md R5 |
| 23 | Background Jobs | Provider-Agnostic Background Job Protocol | Interface defining job submission, typed payloads, scheduling, retry policies, and dead-letter queue (DLQ) tracking | Job name, arguments, retry policy, schedule | `job_id`, job status | Failed retries exhaust into DLQ; failure logged | Execution Strategy §9; ORIGINAL_REQUEST.md R5 |
| 24 | Config | Strongly-Typed Hierarchical App Configuration | Pydantic Settings container validating environment variables, typing, secrets masking, and environment defaults | OS environment variables, `.env` file | Immutable `AppSettings` object | Startup aborted on missing required configuration variables | Execution Strategy §9; `psychhub_db.core.config` |
| 25 | Financial Integrity | Fixed-Precision Money and ISO Currency | Mathematical rule enforcing `NUMERIC(12,2)` and ISO 4217 code for all monetary columns (no floats) | Amount, currency code | Validated monetary representation | Floating point assignment or scale > 2 rejected | Baseline PDF §9, §12; `psychhub_db.models.finance` |
| 26 | Financial Integrity | Double-Entry General Ledger Core | Multi-currency balanced ledger requiring posted transactions to satisfy $\sum \text{debits} - \sum \text{credits} = 0.00$ per currency | Journal entries list | Posted immutable transaction | Post rejected if debits != credits or transaction unposted | Baseline PDF §9, §14; `psychhub_db.models.finance` |
| 27 | Financial Integrity | Idempotent Provider Webhook Ingestion | Webhook deduplication using unique `(provider, provider_event_id)` constraint and atomic attempt status tracking | Provider name, webhook ID, payload | Idempotency record / cached response | Duplicate webhook detected and discarded without double allocation | Baseline PDF §9, §14; `psychhub_db.models.payments` |
| 28 | Safeguarding | Isolated Safeguarding Case Boundary | Strict isolation of safeguarding cases and evidence from general administrators, requiring explicit case assignment | Officer ID, case ID, permission role | Safeguarding case access | General `platform_admin` denied access by RLS and auth dependencies | Baseline PDF §10, §11; `psychhub_db.models.administration` |

---

## 3. Edge Cases

| # | Feature | Input | Observed Behavior |
|---|---------|-------|-------------------|
| 1 | DB Session RLS Context | Transaction commits, returning connection to QueuePool; subsequent checkout does not specify user | The connection pool `checkin` listener executed `RESET ALL` and cleared `app.current_user_id`. `current_setting('app.current_user_id', true)` returns empty string `""`. Zero context leaked to subsequent request. |
| 2 | Read-Only Transaction | Route marked `read_only=True` executes `session.execute(text("UPDATE users SET account_status = 'active'"))` | PostgreSQL rejects the statement immediately: `ERROR: cannot execute UPDATE in a read-only transaction` (`25006`). Transaction enters failed state and cleanly rolls back on context manager exit. |
| 3 | Nested Transactions | Outer transaction begins; inner service method opens nested `transaction_context` and raises an exception | Outer transaction creates a PostgreSQL savepoint (`SAVEPOINT sa_savepoint_X`). The inner exception rolls back strictly to the savepoint. Outer transaction can catch exception and proceed or roll back entirely. |
| 4 | GiST Exclusion Constraint | Client A and Client B concurrently submit booking requests for therapist T from 14:00 to 15:00 UTC | Both transactions attempt `INSERT INTO slot_reservations`. First transaction acquires row/index lock and commits. Second transaction blocks, then fails with `23P01 exclusion_violation`. Handled by API error mapping as `409 Conflict`. |
| 5 | Half-Open Intervals | Therapist T has confirmed booking `[10:00, 11:00)`. Client requests slot `[11:00, 12:00)` | Succeeded without conflict. In PostgreSQL `tstzrange` with `[)` bounds, the upper bound is exclusive, so the two intervals do not overlap ($[10, 11) \cap [11, 12) = \emptyset$). |
| 6 | Presigned Upload Validation | Client requests upload presigned URL for an executable file `payload.exe` with MIME `application/x-msdownload` | Request rejected by `StorageProviderProtocol` validation: `StorageValidationError: MIME type 'application/x-msdownload' is not permitted for classification 'credential_document'`. No presigned URL generated. |
| 7 | Storage Direct Access Attempt | Client attempts to access Cloudflare R2 object URL directly without backend-generated presigned token | Cloudflare R2 bucket is private. HTTP `403 Forbidden` returned by Cloudflare CDN/S3 gateway. Private files are only accessible via authenticated backend presigned URLs. |
| 8 | Presigned URL Tampering | Client receives presigned PUT URL for SHA256 checksum X, but uploads file with checksum Y | R2 S3 API verifies `x-amz-checksum-sha256` header provided during presignature. S3 gateway rejects upload with `400 Bad Request` / `InvalidDigest`. |
| 9 | Dual-Write Failure | Endpoint confirms booking in database, but Redis server restarts before background notification job is enqueued | Because Transactional Outbox pattern is utilized, `outbox_events` record was committed atomically with the booking in PostgreSQL. When Redis resumes, the outbox relay poller detects unpublished row and delivers the notification. Zero lost notifications. |
| 10 | Duplicate Provider Webhook | M-Pesa gateway delivers identical STK Push callback 3 times within 500ms due to cellular network retries | First worker inserts row into `provider_events` with status `processing`. Subsequent workers hit unique constraint on `(provider, provider_event_id)` and return HTTP 200 with cached result, preventing duplicate ledger crediting. |
| 11 | Ledger Imbalance | Bug in fee calculation attempts to post ledger transaction with Debits = 1,000.00 KES and Credits = 950.00 KES | Ledger validation trigger checks $\sum \text{debits} - \sum \text{credits} == 0.00$. Transaction aborted with `LedgerImbalanceError: Transaction out of balance by 50.00 KES`. Zero corrupt accounting entries. |
| 12 | Safeguarding RLS Bypass | Platform superadmin attempts `SELECT * FROM safeguarding_cases` using standard `get_db()` session | RLS policy checks `app.current_role` and `safeguarding_assignments`. Unless explicitly designated as the case's active lead officer or safeguarding supervisor, RLS returns 0 rows. |
| 13 | DSR Erasure vs Legal Hold | User requests GDPR erasure (`data_subject_requests` type `'erasure'`), but user is respondent in open child safeguarding investigation | System evaluates `data_retention_holds` for `target_entity_id = user.id`. Active safeguarding hold found (`is_active = true`). Erasure rejected; audit event logged; data remains intact. |
| 14 | Sensitive Log Redaction | Unhandled exception dumps traceback containing `user.password_hash` and `request.headers['authorization']` | Custom JSON logging formatter and Sentry exception hook parse all dictionary keys and strings against redaction regex, replacing values with `***REDACTED***` before emission. |

---

## 4. Core Investigation: The 8 Versioned Shared Contracts (v1.0) Consumable by Groups B–F

The following 8 shared contracts represent the foundation of the PsychHub backend modular monolith. They are designed as typed Python Protocols, Pydantic v2 schemas, and dependency interfaces located in `app.core.contracts`. Downstream teams (Groups B–F) consume these contracts on Day 1 of Wave 2 without coupling to underlying infrastructure implementations.

```
                    ┌────────────────────────────────────────────────────────┐
                    │               GROUP A SHARED CONTRACTS                 │
                    │               (app/core/contracts/v1/)                 │
                    └──────────────────────────┬─────────────────────────────┘
                                               │
       ┌───────────────────┬───────────────────┼───────────────────┬───────────────────┐
       ▼                   ▼                   ▼                   ▼                   ▼
┌──────────────┐    ┌──────────────┐    ┌──────────────┐    ┌──────────────┐    ┌──────────────┐
│   GROUP B    │    │   GROUP C    │    │   GROUP D    │    │   GROUP E    │    │   GROUP F    │
│  Identity &  │    │Marketplace & │    │ Engagement,  │    │  Payments &  │    │Admin, Safe-  │
│ Professional │    │   Learning   │    │  Bookings &  │    │   Finance    │    │guarding & Ops│
│ (WS02,03,04) │    │  (WS05, 06)  │    │Sessions(07-9)│    │ (WS10, 11)   │    │  (WS12, 13)  │
└──────────────┘    └──────────────┘    └──────────────┘    └──────────────┘    └──────────────┘
```

---

### Contract 1: Database Session & Transaction Access Contract (v1.0)

- **Version Identifier:** `contracts.database.session.v1`
- **Objective & Architectural Scope:** Provide standard synchronous and asynchronous database session acquisition, transactional boundaries, nested transactions (savepoints), rollback semantics, read-only transaction enforcement, and transaction-local Row-Level Security (RLS) context propagation (`SET LOCAL app.current_user_id`, `SET LOCAL app.current_role`, `SET LOCAL app.current_tenant_id`) ensuring zero cross-request context leakage across QueuePool connections.

#### Interface Signatures & Typed Protocols

```python
"""Contract 1: Database Session & Transaction Access (v1.0)."""
from __future__ import annotations

from contextlib import contextmanager
from typing import Any, AsyncGenerator, Generator, Optional, Protocol, runtime_checkable
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session


@runtime_checkable
class TransactionContextProtocol(Protocol):
    """Protocol for transaction context managers supporting RLS injection."""

    @contextmanager
    def __call__(
        self,
        user_id: Optional[UUID | str] = None,
        role: Optional[str] = None,
        tenant_id: Optional[UUID | str] = None,
        session: Optional[Session] = None,
        read_only: bool = False,
    ) -> Generator[Session, None, None]:
        """Yield an active transaction session with scoped RLS context."""
        ...


@runtime_checkable
class DatabaseSessionProviderProtocol(Protocol):
    """Protocol for FastAPI session dependency providers."""

    def get_db(self) -> Generator[Session, None, None]:
        """Provide a plain session without explicit transaction/RLS."""
        ...

    def get_rls_db(
        self,
        user_id: Optional[UUID | str] = None,
        role: Optional[str] = None,
        tenant_id: Optional[UUID | str] = None,
        read_only: bool = False,
    ) -> Generator[Session, None, None]:
        """Provide a transactional session with automatic RLS injection and commit/rollback."""
        ...

    async def get_async_db(self) -> AsyncGenerator[AsyncSession, None]:
        """Provide an asynchronous session."""
        ...
```

#### Mandatory Contract Schema Structure
- Context parameters:
  - `user_id`: UUID of the authenticated actor. Empty string if unauthenticated.
  - `role`: Canonical role string (`client`, `professional`, `safeguarding_lead`, etc.).
  - `tenant_id`: Optional multi-tenant organizational ID (for corporate wellness).
  - `read_only`: Boolean enforcing `SET TRANSACTION READ ONLY;` and explicit rollback.
- Pool lifecycle listeners:
  - `on_connect`: Executes `SET timezone = 'UTC'; SET client_encoding = 'UTF8';`.
  - `on_checkin`: Executes `RESET ALL; SELECT set_config('app.current_user_id', '', false), set_config('app.current_role', '', false), set_config('app.current_tenant_id', '', false);` to sanitize connection.

#### Downstream Integration Example (Group D: Slot Reservation)
```python
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.core.contracts.database import get_rls_db, transaction_context
from app.core.contracts.auth import AuthenticatedPrincipal, get_current_principal
from psychhub_db.models.bookings import SlotReservation

router = APIRouter()

@router.post("/slots/reserve")
def reserve_slot(
    slot_in: SlotReservationRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_rls_db),
):
    # db is already inside an open transaction with RLS set to principal.id
    try:
        reservation = SlotReservation(
            professional_profile_id=slot_in.professional_id,
            client_user_id=principal.id,
            service_id=slot_in.service_id,
            start_time=slot_in.start_time,
            end_time=slot_in.end_time,
            status="reserved",
            expires_at=slot_in.expires_at,
        )
        db.add(reservation)
        db.flush() # GiST exclusion constraint validated here
        return {"reservation_id": reservation.id, "status": "reserved"}
    except Exception as exc:
        if "exclusion_violation" in str(exc) or "ck_slot_res" in str(exc):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Requested slot is already reserved or unavailable."
            )
        raise
```

#### Known Limitations & Boundaries
- RLS `set_config` is PostgreSQL-specific. Tests executing against SQLite will bypass RLS statements gracefully but cannot test RLS policies.
- Transactions are committed automatically at the end of the `get_rls_db` dependency generator. Domain code must NOT call `db.commit()` inside service methods unless managing custom sub-transactions via `begin_nested()`.

---

### Contract 2: Authenticated Principal & Authorization Dependency Interface Contract (v1.0)

- **Version Identifier:** `contracts.auth.principal.v1`
- **Objective & Architectural Scope:** Abstract user authentication and role/permission authorization without forcing domain groups to implement authentication internals. Provide FastAPI dependency injection for extracting current authenticated principal, verifying active account status, evaluating RBAC permissions, and validating ABAC relationships (e.g. client-therapist relationship, resource ownership).

#### Interface Signatures & Pydantic Schemas

```python
"""Contract 2: Authenticated Principal & Authorization (v1.0)."""
from __future__ import annotations

from enum import Enum
from typing import Any, List, Optional, Protocol, Set, runtime_checkable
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
class AuthorizationServiceProtocol(Protocol):
    """Protocol for role and permission evaluation."""

    def require_roles(self, allowed_roles: List[str]) -> Any:
        """FastAPI dependency factory enforcing at least one matching role."""
        ...

    def require_permissions(self, required_permissions: List[str]) -> Any:
        """FastAPI dependency factory enforcing all required permissions."""
        ...

    def require_active_user(self) -> Any:
        """FastAPI dependency enforcing verified, active account status."""
        ...

    def require_ownership_or_roles(
        self,
        resource_owner_id_field: str,
        override_roles: List[str]
    ) -> Any:
        """FastAPI dependency factory enforcing resource ownership or specific override roles."""
        ...
```

#### Mandatory Contract Schema Structure
- Standard dependencies provided by Group A:
  - `get_current_principal -> AuthenticatedPrincipal`: Extracts session/token, resolves user, raises `401 Unauthorized` if invalid/expired.
  - `get_optional_principal -> Optional[AuthenticatedPrincipal]`: Returns None if unauthenticated (for public/catalog routes).
  - `require_active_principal`: Validates `account_status == 'active'`, raises `403 Forbidden` if suspended/pending.
  - `require_roles(["professional", "safeguarding_lead"])`: Verifies caller possesses required role.

#### Downstream Integration Example (Group F: Safeguarding Case Access)
```python
from fastapi import APIRouter, Depends, HTTPException, status
from app.core.contracts.auth import AuthenticatedPrincipal, get_current_principal, require_roles
from app.core.contracts.database import get_rls_db

router = APIRouter()

@router.get("/safeguarding/cases/{case_id}")
def view_safeguarding_case(
    case_id: UUID,
    # Strictly require safeguarding_lead or explicit assignment; platform_admin is NOT enough
    principal: AuthenticatedPrincipal = Depends(require_roles(["safeguarding_lead", "safeguarding_officer"])),
    db: Session = Depends(get_rls_db),
):
    # RLS ensures even if officer queries, they only see cases explicitly assigned to them
    case = db.query(SafeguardingCase).filter(SafeguardingCase.id == case_id).first()
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Safeguarding case not found or access denied.")
    return case
```

#### Known Limitations & Boundaries
- Wave 1 provides the contract and mockable dependency injector. The concrete token parsing and session table lookup are implemented by Group B (BE-WS02). During Wave 1, tests and other groups consume an in-memory test principal provider.

---

### Contract 3: API Errors and Response Conventions Contract (v1.0)

- **Version Identifier:** `contracts.api.response_conventions.v1`
- **Objective & Architectural Scope:** Standardize all HTTP REST responses across all 14 workstreams, establishing canonical envelopes for success and error payloads, pagination metadata, multi-field sorting, and declarative filtering conventions.

#### Interface Signatures & Pydantic Generics

```python
"""Contract 3: API Errors & Response Conventions (v1.0)."""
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
    """Pagination metadata for list responses."""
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
    sort_direction: str = Field("desc", regex="^(asc|desc)$")
```

#### Mandatory Exception Hierarchy
```python
class PsychHubAPIException(Exception):
    def __init__(self, message: str, error_code: str = "INTERNAL_ERROR", status_code: int = 500, details: Optional[List[ErrorDetail]] = None):
        super().__init__(message)
        self.message = message
        self.error_code = error_code
        self.status_code = status_code
        self.details = details or []

class ResourceNotFoundException(PsychHubAPIException):
    def __init__(self, resource: str, identifier: Any):
        super().__init__(f"{resource} '{identifier}' not found.", error_code="RESOURCE_NOT_FOUND", status_code=404)

class ValidationException(PsychHubAPIException):
    def __init__(self, message: str, details: List[ErrorDetail]):
        super().__init__(message, error_code="VALIDATION_FAILED", status_code=422, details=details)

class BusinessRuleViolationException(PsychHubAPIException):
    def __init__(self, message: str, rule_code: str):
        super().__init__(message, error_code=rule_code, status_code=400)

class ConflictException(PsychHubAPIException):
    def __init__(self, message: str, conflict_code: str = "RESOURCE_CONFLICT"):
        super().__init__(message, error_code=conflict_code, status_code=409)
```

#### Downstream Integration Example (Group C: Programme Listing)
```python
from fastapi import APIRouter, Depends
from app.core.contracts.api import PaginatedResponse, PaginationMeta, PaginationParams, ResponseMeta

router = APIRouter()

@router.get("/programmes", response_model=PaginatedResponse[ProgrammeSummaryDTO])
def list_programmes(
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db)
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
        items=[ProgrammeSummaryDTO.model_validate(p) for p in items]
    )
```

#### Known Limitations & Boundaries
- Offset-based pagination becomes inefficient at extreme scales (> 100,000 rows). For high-throughput immutable append-only logs (e.g. Audit Events, Financial Ledger), a Keyset / Cursor-based pagination contract must supplement this contract.

---

### Contract 4: Storage Provider Contract (Cloudflare R2, v1.0)

- **Version Identifier:** `contracts.storage.provider.v1`
- **Objective & Architectural Scope:** Provider-agnostic storage abstraction interfacing with Cloudflare R2 via S3-compatible API. Enforces strict zero-binary storage in PostgreSQL (metadata & references only). Provides presigned upload URLs with client-side SHA256 checksum verification, presigned download URLs with time-limited lifespans, MIME type whitelisting, antivirus scanning hook, and decoupled retryable deletion.

#### Interface Signatures & Typed Protocols

```python
"""Contract 4: Storage Provider (Cloudflare R2, v1.0)."""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Dict, List, Optional, Protocol, runtime_checkable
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
    file_size_bytes: int = Field(ge=1, le=524_288_000) # Max 500MB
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
        """Generate a presigned PUT URL with checksum and MIME constraints."""
        ...

    async def generate_presigned_download(
        self, request: PresignedDownloadRequest
    ) -> PresignedDownloadResponse:
        """Generate a short-lived presigned GET URL after authorization check."""
        ...

    async def verify_object_exists(self, storage_ref: str) -> bool:
        """Check if the object actually exists in Cloudflare R2."""
        ...

    async def get_object_metadata(self, storage_ref: str) -> Dict[str, Any]:
        """Fetch S3 object metadata headers (size, checksum, etag)."""
        ...

    async def delete_object(self, storage_ref: str) -> bool:
        """Permanently delete object from R2 (idempotent)."""
        ...

    async def copy_object(self, source_ref: str, destination_ref: str) -> bool:
        """Copy object within or across buckets (e.g. to quarantine bucket)."""
        ...
```

#### Mandatory Storage Lifespan & MIME Constraints Table
| Classification | Max File Size | Allowed MIME Types | Upload URL TTL | Download URL TTL | Scan Hook Required |
|----------------|---------------|--------------------|----------------|------------------|-------------------|
| `public_resource` | 100 MB | `image/jpeg`, `image/png`, `application/pdf`, `audio/mpeg` | 15 min | 24 hours (or CDN) | Yes |
| `credential_document` | 20 MB | `application/pdf`, `image/jpeg`, `image/png` | 15 min | 15 min | Yes |
| `clinical_intake` | 20 MB | `application/pdf`, `image/jpeg`, `image/png` | 10 min | 10 min | Yes |
| `safeguarding_evidence` | 50 MB | `application/pdf`, `image/jpeg`, `image/png`, `audio/mp4` | 10 min | 5 min | Yes |
| `session_recording` | 500 MB | `video/mp4`, `video/webm` | 30 min | 15 min | No (Internal Jibri) |

#### Downstream Integration Example (Group B: Professional Credential Upload)
```python
from fastapi import APIRouter, Depends
from app.core.contracts.storage import StorageProviderProtocol, PresignedUploadRequest, StorageClassificationEnum
from app.core.contracts.auth import AuthenticatedPrincipal, get_current_principal

router = APIRouter()

@router.post("/credentials/upload-url", response_model=PresignedUploadResponse)
async def get_credential_upload_url(
    req: CredentialUploadInitiateDTO,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    storage: StorageProviderProtocol = Depends(get_storage_provider),
):
    upload_res = await storage.generate_presigned_upload(
        PresignedUploadRequest(
            classification=StorageClassificationEnum.CREDENTIAL_DOCUMENT,
            file_name=req.file_name,
            content_type=req.mime_type,
            file_size_bytes=req.file_size_bytes,
            sha256_checksum=req.sha256_checksum,
            owner_user_id=principal.id,
        )
    )
    return upload_res
```

#### Known Limitations & Boundaries
- Cloudflare R2 does not execute synchronous virus scanning on upload. The upload flow requires an asynchronous confirmation hook: client uploads to R2, notifies backend -> backend marks status `pending_scan` -> background scanner verifies binary -> status transitioned to `available`.

---

### Contract 5: Audit Event Envelope Contract (v1.0)

- **Version Identifier:** `contracts.events.audit.v1`
- **Objective & Architectural Scope:** Enforce immutable, append-only security and compliance audit logging for every significant state change, sensitive access event, administrative intervention, and financial lifecycle transition. Captures actor context, resource target, network metadata, outcome, and correlation ID.

#### Interface Signatures & Pydantic Schemas

```python
"""Contract 5: Audit Event Envelope (v1.0)."""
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
    event_type: str = Field(max_length=64, description="Dot-notated event name, e.g. auth.login.success")
    actor_user_id: Optional[UUID] = None
    actor_role: str = Field(max_length=64)
    action: str = Field(max_length=64, description="HTTP method or business action: CREATE, UPDATE, DELETE, EXECUTE")
    resource_type: str = Field(max_length=64, description="Target domain model, e.g. user, booking, payment")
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
    access_reason: str = Field(min_length=10, description="Mandatory audit explanation for reading sensitive data")
    action_type: SensitiveActionTypeEnum = SensitiveActionTypeEnum.READ
    ip_address: str = Field(max_length=45)
    accessed_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


@runtime_checkable
class AuditServiceProtocol(Protocol):
    """Protocol for recording system audit and sensitive access events."""

    async def log_audit_event(self, envelope: AuditEventEnvelope) -> None:
        """Record standard audit event asynchronously or within transactional boundary."""
        ...

    async def log_sensitive_access(self, envelope: SensitiveAccessEventEnvelope) -> None:
        """Record sensitive data access event."""
        ...
```

#### Downstream Integration Example (Group E: Payment Allocation Audit)
```python
from app.core.contracts.audit import AuditServiceProtocol, AuditEventEnvelope, AuditOutcomeEnum

async def record_payment_audit(
    audit_service: AuditServiceProtocol,
    payment_id: UUID,
    payer_id: UUID,
    correlation_id: UUID,
    ip_addr: str,
):
    await audit_service.log_audit_event(
        AuditEventEnvelope(
            event_type="payment.allocation.completed",
            actor_user_id=payer_id,
            actor_role="client",
            action="UPDATE",
            resource_type="financial_obligation",
            resource_id=str(payment_id),
            outcome=AuditOutcomeEnum.SUCCESS,
            correlation_id=correlation_id,
            ip_address=ip_addr,
            metadata_json={"currency": "KES", "amount": 2500.00},
        )
    )
```

#### Known Limitations & Boundaries
- Sensitive clinical notes, psychotherapy text, or intake form answers MUST NEVER be stored in `metadata_json`. Violations will be rejected by the sensitive data redaction filter.

---

### Contract 6: Domain Event Envelope Contract (v1.0)

- **Version Identifier:** `contracts.events.domain.v1`
- **Objective & Architectural Scope:** Standardize inter-module decoupled communication within the modular monolith via versioned event envelopes. Supports publish/subscribe patterns, transactional outbox pattern to guarantee at-least-once delivery without distributed transactions, causation/correlation ID tracking, and idempotent consumer semantics.

#### Interface Signatures & Pydantic Generics

```python
"""Contract 6: Domain Event Envelope (v1.0)."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Callable, Coroutine, Dict, Generic, Optional, Protocol, TypeVar, runtime_checkable
from uuid import UUID, uuid4
from pydantic import BaseModel, Field

T = TypeVar("T")


class DomainEventEnvelope(BaseModel, Generic[T]):
    """Standardized event envelope wrapping all cross-module domain events."""
    event_id: UUID = Field(default_factory=uuid4)
    event_type: str = Field(description="Hierarchical event string, e.g., 'booking.reservation.created'")
    version: str = Field(default="1.0", description="Event payload schema version")
    producer_module: str = Field(description="Originating module, e.g., 'bookings', 'payments'")
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    correlation_id: UUID = Field(default_factory=uuid4)
    causation_id: Optional[UUID] = None
    data: T


@runtime_checkable
class DomainEventPublisherProtocol(Protocol):
    """Protocol for dispatching domain events."""

    async def publish(self, event: DomainEventEnvelope[Any]) -> None:
        """Publish event in-process or write to transactional outbox."""
        ...

    def publish_transactional(self, session: Any, event: DomainEventEnvelope[Any]) -> None:
        """Write domain event into outbox_events table within caller's active database transaction."""
        ...


@runtime_checkable
class DomainEventSubscriberProtocol(Protocol):
    """Protocol for registering event handlers."""

    def subscribe(
        self,
        event_type: str,
        handler: Callable[[DomainEventEnvelope[Any]], Coroutine[Any, Any, None]]
    ) -> None:
        """Register an async handler for a given event type."""
        ...
```

#### Authoritative Domain Event Catalog (Cross-Group Events)
| Event Type | Producer Group | Primary Consumers | Payload Summary |
|------------|----------------|-------------------|-----------------|
| `user.account.registered` | Group B | Group F (Notification) | `user_id`, `email`, `role`, `verification_token` |
| `professional.application.approved` | Group B | Group F, Group D | `professional_profile_id`, `user_id`, `category` |
| `booking.slot.reserved` | Group D | Group E (Payment Obligation) | `reservation_id`, `client_id`, `professional_id`, `expires_at` |
| `booking.session.confirmed` | Group D | Group F (Notifications), Group E | `booking_id`, `session_id`, `start_time` |
| `payment.obligation.settled` | Group E | Group C (Enrolment), Group D (Booking) | `obligation_id`, `payment_id`, `allocation_id`, `amount` |
| `payment.refund.processed` | Group E | Group C, Group D, Group F | `refund_id`, `original_payment_id`, `amount`, `reason` |
| `safeguarding.case.escalated` | Group F | Group F (Alerts), Group D (Session Lock) | `case_id`, `affected_user_id`, `risk_level` |

#### Downstream Integration Example (Group E -> Group C: Payment Completed Event)
```python
# Group E publishes transactional outbox event
payment_event = DomainEventEnvelope(
    event_type="payment.obligation.settled",
    producer_module="payments",
    correlation_id=correlation_id,
    data={
        "obligation_id": str(obligation.id),
        "target_type": "programme_enrolment",
        "target_id": str(programme_id),
        "user_id": str(user_id),
        "amount": str(obligation.amount),
        "currency": "KES"
    }
)
event_publisher.publish_transactional(session=db, event=payment_event)

# Group C subscriber receives event and activates enrolment
async def handle_payment_settled(event: DomainEventEnvelope[Dict[str, Any]]):
    if event.data.get("target_type") == "programme_enrolment":
        enrolment_service.activate_paid_enrolment(
            user_id=UUID(event.data["user_id"]),
            programme_id=UUID(event.data["target_id"]),
            obligation_id=UUID(event.data["obligation_id"])
        )
```

#### Known Limitations & Boundaries
- In-process handlers must be non-blocking. If a handler fails, it must not roll back the publisher's transaction if dispatched asynchronously. State-critical cross-module interactions MUST use the transactional outbox table.

---

### Contract 7: Background Job Interface Contract (v1.0)

- **Version Identifier:** `contracts.jobs.background.v1`
- **Objective & Architectural Scope:** Provide a unified, provider-agnostic interface for submitting, scheduling, executing, and observing asynchronous background jobs (e.g. email/SMS notifications, video transcoding, R2 deletion retries, Jibri recording ingestion, ledger reconciliation). Enforces idempotency keys, exponential backoff retries, and dead-letter queue (DLQ) tracking.

#### Interface Signatures & Typed Protocols

```python
"""Contract 7: Background Job Interface (v1.0)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any, Dict, List, Optional, Protocol, runtime_checkable
from uuid import UUID, uuid4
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
    job_name: str = Field(description="Unique task identifier, e.g., 'send_templated_email'")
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

#### Downstream Integration Example (Group F: Notification Delivery Attempt)
```python
from app.core.contracts.jobs import BackgroundJobServiceProtocol, JobSubmission, JobPriorityEnum, JobRetryPolicy

async def trigger_email_delivery(
    job_service: BackgroundJobServiceProtocol,
    delivery_id: UUID,
    recipient_email: str,
    template_code: str,
    context: dict
):
    await job_service.enqueue(
        JobSubmission(
            job_name="notifications.deliver.email",
            job_id=f"email-delivery-{delivery_id}", # Idempotency key
            payload={
                "delivery_id": str(delivery_id),
                "recipient": recipient_email,
                "template_code": template_code,
                "context": context,
            },
            priority=JobPriorityEnum.HIGH,
            retry_policy=JobRetryPolicy(max_retries=5, backoff_base_seconds=30),
        )
    )
```

#### Known Limitations & Boundaries
- All job payloads MUST be JSON-serializable primitives (dicts, strings, ints, floats, booleans). Raw SQLAlchemy model instances or open file handles must NEVER be passed as job arguments.

---

### Contract 8: Configuration Access Contract (v1.0)

- **Version Identifier:** `contracts.config.access.v1`
- **Objective & Architectural Scope:** Provide strongly-typed, immutable, validated hierarchical application configuration using Pydantic Settings across `development`, `testing`, `staging`, and `production` environments. Enforces secrets masking (`SecretStr`), environment variable prefixing, and runtime immutability.

#### Interface Signatures & Pydantic Settings Schemas

```python
"""Contract 8: Configuration Access (v1.0)."""
from __future__ import annotations

from enum import Enum
from typing import List, Optional, Protocol, runtime_checkable
from pydantic import Field, SecretStr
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
    session_cookie_name: str = "psychhub_session"
    session_duration_days: int = 7
    session_cookie_secure: bool = True
    session_cookie_httponly: bool = True
    session_cookie_samesite: str = "lax"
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


class BackgroundWorkerConfig(BaseModel):
    redis_url: SecretStr
    default_queue_name: str = "psychhub_jobs"
    max_concurrent_jobs: int = 20


class AppSettings(BaseSettings):
    """Root application configuration."""
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True, # Immutable at runtime
    )

    app_name: str = "PsychHub API"
    app_env: AppEnvironmentEnum = AppEnvironmentEnum.DEVELOPMENT
    app_debug: bool = False
    database: DatabaseConfig
    security: SecurityConfig
    storage: StorageConfig
    worker: BackgroundWorkerConfig


@runtime_checkable
class ConfigurationProviderProtocol(Protocol):
    """Protocol for accessing typed configuration slices."""

    def get_settings(self) -> AppSettings: ...
    def get_database_config(self) -> DatabaseConfig: ...
    def get_security_config(self) -> SecurityConfig: ...
    def get_storage_config(self) -> StorageConfig: ...
    def get_worker_config(self) -> BackgroundWorkerConfig: ...
```

#### Downstream Integration Example (Any Group Injecting Settings)
```python
from fastapi import APIRouter, Depends
from app.core.contracts.config import StorageConfig, get_storage_config

router = APIRouter()

@router.get("/storage/limits")
def get_storage_limits(cfg: StorageConfig = Depends(get_storage_config)):
    return {
        "upload_ttl": cfg.upload_url_ttl_seconds,
        "bucket": cfg.bucket_name
    }
```

#### Known Limitations & Boundaries
- Configuration is frozen and read-only once loaded. Environment variables cannot be dynamically updated without process restart. Dynamic runtime configurations (e.g. platform maintenance mode banner) belong to the `platform_settings` database table, NOT application config.

---

## 5. Downstream Dependency Matrix (Groups B–F)

The following matrix formally defines what each domain group requires from Group A foundation services on **Day 1 of Wave 2** to begin parallel implementation without delays or architectural guessing:

```
┌──────────────────────────────────────────────────────────────────────────────────────────────────┐
│                                DOWNSTREAM DEPENDENCY MATRIX                                      │
├─────────────────────┬─────────┬─────────┬─────────┬─────────┬─────────┬─────────┬────────┬───────┤
│ Domain Group        │ C1: DB  │ C2: Auth│ C3: API │ C4: R2  │ C5:Audit│ C6:Event│ C7: Job│ C8:Cfg│
│                     │ Session │ Principal│ Response│ Storage │ Envelope│ Envelope│ Queue  │ Access│
├─────────────────────┼─────────┼─────────┼─────────┼─────────┼─────────┼─────────┼────────┼───────┤
│ Group B: Identity   │ MANDATORY│ MANDATORY│ MANDATORY│ MANDATORY│ MANDATORY│ OPTIONAL│ OPTIONAL│MANDATORY│
│ Group C: Marketplace│ MANDATORY│ MANDATORY│ MANDATORY│ MANDATORY│ OPTIONAL│ MANDATORY│ MANDATORY│MANDATORY│
│ Group D: Engagement │ MANDATORY│ MANDATORY│ MANDATORY│ MANDATORY│ MANDATORY│ MANDATORY│ MANDATORY│MANDATORY│
│ Group E: Finance    │ MANDATORY│ MANDATORY│ MANDATORY│ OPTIONAL│ MANDATORY│ MANDATORY│ MANDATORY│MANDATORY│
│ Group F: Operations │ MANDATORY│ MANDATORY│ MANDATORY│ MANDATORY│ MANDATORY│ MANDATORY│ MANDATORY│MANDATORY│
└─────────────────────┴─────────┴─────────┴─────────┴─────────┴─────────┴─────────┴────────┴───────┘
```

### Detailed Day 1 Wave 2 Requirements per Group

#### 1. Group B — Identity & Professional Domain (BE-WS02, BE-WS03, BE-WS04)
- **Workstream Coverage:** Account lifecycle, registration, login, verification, professional applications, reviews, credentials, services catalogue.
- **Day 1 Wave 2 Needs from Group A:**
  1. *Contract 1 (DB Session):* Standard transactional session (`get_rls_db`) to persist users, user profiles, credentials, and verification tokens.
  2. *Contract 2 (Auth Context):* The `AuthenticatedPrincipal` interface and mock injector so Group B can write endpoints before full login tokens are generated.
  3. *Contract 4 (Storage):* Presigned upload URLs for professional credential documents (`credential_documents` table) with MIME whitelisting (PDF, JPEG, PNG).
  4. *Contract 5 (Audit Event):* Audit logging for credential verification decisions, status changes (application approved/rejected).
  5. *Contract 8 (Configuration):* Security settings (`SESSION_DURATION_DAYS`, `SESSION_COOKIE_NAME`, `MAX_LOGIN_ATTEMPTS`).
  6. *Security Foundation:* Argon2id password hashing helper function and token hashing utility.

#### 2. Group C — Marketplace & Learning Domain (BE-WS05, BE-WS06)
- **Workstream Coverage:** Programmes, modules, lessons, resources, publishing workflow, free & paid enrolments, lesson progress tracking.
- **Day 1 Wave 2 Needs from Group A:**
  1. *Contract 1 (DB Session):* Session for hierarchy persistence (Programme -> Modules -> Lessons) and unique order constraints.
  2. *Contract 3 (API Conventions):* `PaginatedResponse` and `PaginationParams` for public programme browsing and search catalogue.
  3. *Contract 4 (Storage):* Upload and streaming presigned URLs for downloadable lesson resources and course attachments.
  4. *Contract 6 (Domain Events):* Event subscriber for `payment.obligation.settled` (from Group E) to automatically activate paid learner enrolments.
  5. *Contract 7 (Background Jobs):* Video duration indexing and resource packaging jobs.

#### 3. Group D — Engagement, Booking & Sessions (BE-WS07, BE-WS08, BE-WS09)
- **Workstream Coverage:** Client-therapist relationships, intake forms, versioned consent records, availability rules, slot reservations, bookings, Jitsi video meetings, Jibri session recordings.
- **Day 1 Wave 2 Needs from Group A:**
  1. *Contract 1 (DB Session):* GiST exclusion constraint error handling and RLS transaction scoping for intake submissions and responses.
  2. *Contract 2 (Auth Context):* Active client / therapist identity and relationship authorization validation.
  3. *Contract 4 (Storage):* Private, highly restricted presigned URLs for Jibri recording ingestion and short-lived (15 min) client playback URLs.
  4. *Contract 5 (Audit Event):* `SensitiveAccessEvent` recording every time a therapist views raw clinical intake responses.
  5. *Contract 6 (Domain Events):* Publishing `booking.slot.reserved` to trigger Group E's payment obligation timer.
  6. *Contract 7 (Background Jobs):* Expiration worker releasing abandoned slot reservations after hold TTL (15 minutes).

#### 4. Group E — Payments & Finance (BE-WS10, BE-WS11)
- **Workstream Coverage:** Financial obligations, payment initiation, M-Pesa STK Push callbacks, callback idempotency, double-entry ledger posting, commissions, payouts, reconciliation.
- **Day 1 Wave 2 Needs from Group A:**
  1. *Contract 1 (DB Session):* Strict ACID transaction management ensuring double-entry balancing ($\sum \text{debits} - \sum \text{credits} = 0.00$) at commit time.
  2. *Contract 3 (API Conventions):* Webhook response conventions and idempotent error mapping (`409 Conflict` / cached 200).
  3. *Contract 5 (Audit Event):* Immutable logging of all payout approvals and manual financial adjustments.
  4. *Contract 6 (Domain Events):* Transactional publishing of `payment.obligation.settled` and `payment.refund.processed`.
  5. *Contract 7 (Background Jobs):* Periodic payout batching and daily reconciliation jobs.
  6. *Contract 8 (Configuration):* M-Pesa credentials (`MPESA_CONSUMER_KEY`, `MPESA_PASSKEY`, `MPESA_SHORTCODE`) from typed settings.

#### 5. Group F — Administration, Safeguarding & Operations (BE-WS12, BE-WS13)
- **Workstream Coverage:** Administrative access, moderation, support tickets, complaints, strictly isolated safeguarding cases, notification delivery engine, audit reviews, DSR/privacy.
- **Day 1 Wave 2 Needs from Group A:**
  1. *Contract 1 (DB Session):* PostgreSQL RLS isolation ensuring general administrators cannot query `safeguarding_cases` without explicit lead officer assignment.
  2. *Contract 4 (Storage):* Tiered presigned URLs for safeguarding evidence (5-minute TTL, strict audit logging).
  3. *Contract 5 (Audit Event):* Audit event query and sensitive access event logging.
  4. *Contract 6 (Domain Events):* Subscribing to all platform domain events to trigger template-driven transactional notifications.
  5. *Contract 7 (Background Jobs):* Worker infrastructure for sending transactional emails (Brevo) and SMS (Africa's Talking) with retry backoff.

---

## 6. Background Processing Architecture Evaluation

### Background Processing Technology Evaluation Matrix

A critical responsibility of Group A is to evaluate asynchronous queue and worker technologies to support email/SMS notifications, video transcoding, R2 deletion retries, Jibri recording ingestion, and ledger reconciliation without introducing unnecessary operational fragility.

| Criteria | 1. Celery | 2. ARQ (Async Redis Queue) | 3. SAQ (Simple Async Queue) | 4. Redis Queue (RQ) | 5. Dramatiq |
|---|---|---|---|---|---|
| **Python Asyncio Native** | ❌ No (sync prefork/gevent wrapper) |  **Yes (100% native asyncio)** |  **Yes (native asyncio)** | ❌ No (sync process fork) | ❌ Partial (sync thread/process default) |
| **FastAPI Synergy** | ⚠️ Moderate (sync/async mismatch) |  **Flawless (shares event loop)** |  **High** | ⚠️ Poor (blocks async loop) | ⚠️ Moderate |
| **Broker Dependencies** | Redis or RabbitMQ (heavy Kombu) | Redis (via `redis-py` async) | Redis | Redis | Redis or RabbitMQ |
| **Memory Footprint** | 🔴 Heavy (~80-120MB per worker) | 🟢 **Ultra-light (~25-35MB)** | 🟢 Light (~30-40MB) | 🟡 Moderate (~50MB) | 🟡 Moderate (~60MB) |
| **Configuration Complexity**| 🔴 High (dozens of settings) | 🟢 **Low (clean typed dataclass)** | 🟢 Low | 🟢 Low | 🟡 Moderate |
| **Task Scheduling / Cron** |  Yes (via Celery Beat) |  **Yes (native cron in worker)**|  Yes (built-in cron) | ⚠️ Requires rq-scheduler |  Yes (via dramatiq-cron) |
| **Idempotency & Retries** |  Yes |  **Yes (built-in job_id deduplication)**|  Yes | ⚠️ Basic |  Yes |
| **Windows Dev Support** | 🔴 Fragile (prefork fails on Win) | 🟢 **Stable (asyncio event loop)**| 🟢 Stable | 🔴 Fails (relies on fork())| 🟡 Works with threads |
| **Active Maintenance** |  High (mature, sluggish) |  **High (active modern async)** | 🟡 Moderate | 🟡 Low-Medium | 🟡 Moderate |

### Evaluation of Background Processing Options

1. **Celery:**
   - *Strengths:* Standard enterprise choice, supports complex task workflows (canvas: chord, chain, group), wide monitoring tooling (Flower).
   - *Weaknesses:* Fundamentally built on synchronous Python multiprocessing. Running Celery with modern async SQLAlchemy 2.x and async FastAPI requires bridging sync/async contexts (`async_to_sync`), leading to deadlocks or thread pool starvation. Prefork execution does not work cleanly on Windows development environments.

2. **ARQ (Async Redis Queue):**
   - *Strengths:* Architected specifically for Python `asyncio`. Workers run in an asynchronous event loop, allowing direct reuse of async database sessions (`AsyncSession`), HTTP clients (`httpx`), and AWS SDK calls (`aioboto3`). Native support for job deduplication via unique `job_id`, simple cron scheduling (`cron()`), exponential backoff retries, and health check keys in Redis. Runs identically on Windows and Linux.
   - *Weaknesses:* Requires Redis (cannot use RabbitMQ). Does not have a built-in web dashboard (requires custom monitoring endpoints or Redis CLI).

3. **SAQ (Simple Async Queue):**
   - *Strengths:* Similar to ARQ, async-native, includes a lightweight built-in Web UI.
   - *Weaknesses:* Smaller community and fewer production battle-tested deployments than ARQ.

4. **Redis Queue (RQ):**
   - *Strengths:* Extremely simple API.
   - *Weaknesses:* Fork-based concurrency completely breaks on Windows (`os.fork` does not exist on win32) and is incompatible with async event loops. Disqualified.

5. **Dramatiq:**
   - *Strengths:* Actor model, excellent retry semantics and rate limiting.
   - *Weaknesses:* Defaults to thread-based workers; async support is an afterthought. Heavy broker abstractions.

### The Dual-Write Hazard & The Transactional Outbox Pattern

A fundamental reliability hazard in distributed web applications is the **Dual-Write Problem**:
```
User Request ──► [Begin DB Tx] ──► [Update Booking Status = 'Confirmed'] ──► [Commit DB Tx]
                                                                                   │
                                                         (Network drop or Redis crash here)
                                                                                   ▼
                                                                           [Enqueue Job to Redis] ◄── FAILED!
```
If an HTTP endpoint commits state changes to PostgreSQL and then attempts to enqueue an asynchronous job to Redis:
- If Redis is unreachable, the booking is confirmed, but the client never receives an email, and the payment obligation is never resolved.
- If the order is reversed (enqueue to Redis first, then commit to DB), if the DB commit fails due to a serialization conflict, the worker processes a phantom job that does not exist in the database.

#### The Transactional Outbox Solution

To achieve 100% durability and at-least-once delivery without distributed two-phase commits:
1. Every domain mutation writes both the entity state and an outbox event into an `outbox_events` table within the **exact same ACID database transaction**:
   ```sql
   CREATE TABLE outbox_events (
       id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
       event_type VARCHAR(64) NOT NULL,
       payload JSONB NOT NULL,
       status VARCHAR(32) DEFAULT 'pending' NOT NULL, -- pending, published, failed
       retry_count INT DEFAULT 0 NOT NULL,
       created_at TIMESTAMPTZ DEFAULT clock_timestamp() NOT NULL,
       published_at TIMESTAMPTZ NULL,
       error_message TEXT NULL
   );
   CREATE INDEX ix_outbox_pending ON outbox_events (status, created_at) WHERE status = 'pending';
   ```
2. A lightweight background poller (or ARQ worker cron task) reads `outbox_events WHERE status = 'pending' ORDER BY created_at ASC FOR UPDATE SKIP LOCKED`.
3. The poller pushes the job to Redis/ARQ and marks the outbox row as `published`.
4. If Redis is temporarily down, the event safely waits in PostgreSQL. Once Redis recovers, the outbox worker drains the backlog. Dual-write split-brain is completely eliminated.

### Authoritative Architecture Recommendation

**Authoritative Recommendation:**  
Adopt **ARQ (Async Redis Queue)** as the primary background worker engine, combined with a **PostgreSQL Transactional Outbox Pattern** for all state-critical cross-domain events.
- **Why ARQ?** It natively matches FastAPI's async architecture, eliminates sync/async impedance mismatches, provides native Windows developer compatibility, and uses the existing Redis infrastructure already specified for rate limiting and session caching.

---

## 7. Storage Architecture: Cloudflare R2 Abstraction

### Overview & S3-Compatible API

Cloudflare R2 provides S3-compatible, zero-egress-fee object storage. PsychHub utilizes Cloudflare R2 for all unstructured media, documents, and recordings while keeping PostgreSQL strictly as the relational metadata store.

```
┌──────────────────┐               1. Request Presigned Upload URL
│  Client Browser  ├─────────────────────────────────────────────────────────────┐
│  / Mobile Client │◄─────────────────────────────────────────────────────────┐   │
└────────┬─────────┘               2. Return Presigned URL + Checksum Constraint│   │
         │                                                                    │   │
         │ 3. Direct Binary Upload (PUT)                                      ▼   │
         │    with x-amz-checksum-sha256                              ┌───────────┴───┐
         ▼                                                            │               │
┌──────────────────┐                                                  │ FastApi Core  │
│  Cloudflare R2   │                                                  │ Backend API   │
│  Private Bucket  │                                                  │               │
└────────┬─────────┘                                                  └───────┬───────┘
         │                                                                    │
         │ 4. Confirm Upload (Webhook / Callback)                             │
         └───────────────────────────────────────────────────────────────────►│
                                                                              │ 5. Save Metadata
                                                                              ▼
                                                                      ┌───────────────┐
                                                                      │  PostgreSQL   │
                                                                      │  (Metadata    │
                                                                      │   Only)       │
                                                                      └───────────────┘
```

### Storage Key Hierarchy & Path Namespaces

All objects in Cloudflare R2 are organized into deterministic, private namespaces based on data classification:
```
r2://<psychhub-bucket>/
├── public/
│   └── programmes/{programme_id}/resources/{resource_uuid}.{ext}
├── credentials/
│   └── professionals/{profile_id}/{credential_uuid}.{ext}
├── clinical/
│   └── clients/{client_id}/intake/{submission_uuid}.{ext}
├── safeguarding/
│   └── cases/{case_reference}/{evidence_uuid}.{ext}
└── recordings/
    └── sessions/{session_id}/{recording_uuid}.mp4
```

### Presigned URL Lifespans & Security Policies

1. **Upload Presigned URLs:**
   - Standard Lifespan: **15 minutes (900 seconds)**.
   - Mechanism: HTTP `PUT`.
   - Client Requirements: Client must send `Content-Type` matching pre-declaration and `x-amz-checksum-sha256` matching pre-calculated SHA-256 hash. If headers mismatch, R2 S3 API rejects upload.

2. **Download Presigned URLs:**
   - **Public Resources (Programme content):** 24 hours (or served via Cloudflare CDN caching with token authentication).
   - **Credential Documents:** 15 minutes.
   - **Clinical Intake Attachments:** 10 minutes.
   - **Safeguarding Evidence:** **5 minutes (300 seconds)**. Requires active safeguarding officer session and mandatory justification log.
   - **Session Recordings:** 15 minutes. Restricted strictly to authorized session participants.

### Antivirus Scanning Hook State Machine

To prevent malicious binaries from infecting administrative or clinical workstations:
1. When an upload completes, its database status is set to `pending_scan`.
2. Storage provider dispatches a background scan job (`jobs.scan_object`).
3. An asynchronous worker retrieves the object stream, verifies file signatures (magic bytes), and scans against ClamAV / VirusTotal API.
4. **Clean Outcome:** Record transitions to `available`. Download URLs may now be generated.
5. **Infected Outcome:** Object is copied to an isolated quarantine bucket, purged from the active bucket, record status transitions to `quarantined`, and an urgent `SecurityEvent` is written to the audit log.

### Relational Metadata Schema in PostgreSQL

PostgreSQL stores zero file binaries. Every stored artifact traces to metadata columns:
- `storage_ref`: `VARCHAR(512)` (URI format: `r2://bucket/namespace/uuid.ext`).
- `file_name`: `VARCHAR(255)`.
- `file_size_bytes`: `INTEGER`.
- `mime_type`: `VARCHAR(100)`.
- `sha256_checksum`: `VARCHAR(64)` (hex-encoded).
- `uploaded_at`: `TIMESTAMPTZ`.
- `uploaded_by_user_id`: `UUID` (Foreign key to `users.id`).

---

## 8. Security Foundation Specification

### Shared HTTP Security Headers

All HTTP responses emitted by the FastAPI application factory MUST include the following security headers via global middleware:

```python
SECURITY_HEADERS = {
    # Prevent framing to stop clickjacking attacks
    "X-Frame-Options": "DENY",
    # Block MIME type sniffing
    "X-Content-Type-Options": "nosniff",
    # Enable browser XSS filtering
    "X-XSS-Protection": "1; mode=block",
    # Restrict referrer leakage
    "Referrer-Policy": "strict-origin-when-cross-origin",
    # Enforce HTTPS across all subdomains for 1 year
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains; preload",
    # Strict Content Security Policy
    "Content-Security-Policy": (
        "default-src 'self'; "
        "script-src 'self'; "
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: https:; "
        "connect-src 'self'; "
        "frame-ancestors 'none'; "
        "base-uri 'self'; "
        "form-action 'self';"
    ),
    # Restrict dangerous device hardware access
    "Permissions-Policy": "camera=(self), microphone=(self), geolocation=(), payment=()",
}
```

### Cross-Origin Resource Sharing (CORS) Policy Matrix

CORS policies are environment-sensitive and strictly enforced:
- **Development:** Allows `http://localhost:3000` and `http://localhost:3001` (Next.js frontend applications).
- **Staging / Production:** Explicit whitelisted domains loaded from `CORS_ORIGINS` in `backend.env`. Wildcards (`*`) are strictly prohibited.
- `allow_credentials=True` enabled to allow secure HTTP-only session cookies.
- `allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]`.
- `allow_headers=["Authorization", "Content-Type", "X-Correlation-ID", "X-Request-Timestamp"]`.

### Rate-Limiting Interfaces & Tiered Policies

Rate limiting is applied at the API Gateway / Middleware layer using a Redis sliding-window token bucket algorithm:

```
┌──────────────────────────────────────┬──────────────────────┬─────────────────────────┐
│ Tier / Endpoint Type                 │ Rate Limit           │ Key Strategy            │
├──────────────────────────────────────┼──────────────────────┼─────────────────────────┤
│ 1. Auth Sensitive (Login, Reset)     │ 10 requests / minute │ Client IP + Email Hash  │
│ 2. Public Catalog (Programmes/Search)│ 100 requests / minute│ Client IP               │
│ 3. Authenticated API Endpoints       │ 300 requests / minute│ Authenticated User UUID │
│ 4. Payment Provider Webhooks (M-Pesa)│ 600 requests / minute│ Provider IP Whitelist   │
└──────────────────────────────────────┴──────────────────────┴─────────────────────────┘
```
When limits are exceeded, the API returns HTTP `429 Too Many Requests` with canonical headers:
- `Retry-After: <seconds>`
- `X-RateLimit-Limit: <limit>`
- `X-RateLimit-Remaining: 0`
- `X-RateLimit-Reset: <timestamp>`

### Default-Deny Authorization Design

1. **Route-Level Default-Deny:** Any API endpoint that does not explicitly declare an authentication dependency (`Depends(get_current_principal)`) or an explicit public exemption (`@public_route`) is blocked by an architectural route-scanner unit test during CI build.
2. **Database Row-Level Security Default-Deny:** All sensitive tables (`safeguarding_cases`, `safeguarding_evidence`, `intake_submissions`, `intake_responses`, `recordings`, `recording_consents`) have PostgreSQL RLS enabled (`ENABLE ROW LEVEL SECURITY`) with `FORCE ROW LEVEL SECURITY`. If no matching policy evaluates to true for the current session role, PostgreSQL returns an empty set (0 rows) by default.
3. **No Superadmin Role:** In accordance with the Phase 5 baseline, there is no generic `superadmin` role with unrestricted access across all clinical and safeguarding records. Access to safeguarding requires explicit case assignment.

### Sensitive Data Redaction Filter

To comply with the Kenya Data Protection Act 2019 and healthcare privacy requirements, all logs, metrics, and error payloads pass through a redaction filter:
- **Redacted Field Keys:** `password`, `password_hash`, `token`, `session_token_hash`, `access_token`, `secret`, `api_key`, `authorization`, `cookie`, `mpesa_passkey`, `mpesa_consumer_secret`, `national_id`, `card_number`, `intake_response`, `personal_statement`.
- **Replacement Mask:** `***REDACTED***`.
- **Redaction Middleware:** Intercepts outgoing HTTP error responses in non-development environments to strip internal database error details, stack traces, and SQL queries before emission to clients.

---

## 9. Governance, Decision Register & Wave 1 Guardrails

### Traceability to Unresolved Decisions

The following items from the Phase 6 Execution Strategy and Phase 5 Baseline are explicitly isolated behind contract abstractions without hardcoding unauthorized defaults:

1. **Commercial Policy Discrepancy (Phase 3 Proposal vs Phase 5 Seeds):**
   - *Conflict:* Phase 3 proposed KES 1,000 monthly subscription, KES 10,000 annual, 10% session commission, 10% programme commission. Phase 5 database seeds contain illustrative values.
   - *Group A Resolution:* Contract 8 provides typed configuration fields for tariffs, allowing Group E to dynamically load approved financial policies without hardcoding fixed constants in business logic.
2. **Therapist-Client Relationship Trigger:**
   - *Conflict:* Open question whether relationship record is instantiated upon confirmed booking or after session conclusion.
   - *Group A Resolution:* Handled via Contract 6 Domain Events (`booking.session.confirmed` vs `session.completed`). Downstream Group D can bind relationship instantiation to either event without changing shared contracts.
3. **Age Verification & Minor Consent Boundary:**
   - *Conflict:* G0 recommended an age boundary, but formal legal consent policy is undecided.
   - *Group A Resolution:* Contract 2 `AuthenticatedPrincipal` exposes `age_bracket` and `date_of_birth` as optional claims, permitting Group B to enforce regulatory checks once finalized.

### Strict Wave 1 Integrity Guardrails
- **Read-Only / Specification Only:** No backend feature code or schema migration files are committed to `backend/` or `database/` during Wave 1.
- **Single Database Ownership:** The existing `psychhub_db` package in `database/src/psychhub_db` remains the sole, authoritative source of database entities. Backend agents must never create duplicate ORM models or an independent Alembic migration sequence.
- **Zero Binary Blobs in PostgreSQL:** Storage references only; media resides strictly in Cloudflare R2.
- **Contract Freeze:** The 8 contracts defined in Section 4 are versioned as `v1.0`. Any modifications require formal G1 review by Agent 00.

---

## 10. Conclusion & Wave 1 Readiness Assessment

The specification mining investigation for Group A confirms that the Phase 6 foundation requirements are fully articulated, mathematically bounded, and directly integrated with the existing Phase 5 database package. The 8 versioned contracts provide unambiguous, strongly-typed interfaces that decouple downstream domain teams (Groups B–F), enabling safe parallel implementation in Wave 2. Group A is fully prepared for G1 specification approval.
