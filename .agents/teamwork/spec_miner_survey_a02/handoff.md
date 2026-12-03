# Specification Mining Report: Shared Typed Contracts & API Conventions (WS02 / Group A)

**Document Identifier:** `PSYCHHUB-SPEC-MINER-A02-HANDOFF-V1.0`  
**Mining Specialist:** `spec_miner_survey_a02` (`teamwork_spec_miner`)  
**Target Workstream:** BE-WS01 (Shared Platform Infrastructure) / Sub-Workstream WS02 (Shared Contracts & API Conventions)  
**Parent / Orchestrator Conversation ID:** `9846c3ce-76c5-4c32-b2ee-79bf2a62ea44`  
**Timestamp:** `2026-11-10T21:40:00Z`  
**Status:** Complete / Hard Handoff  

---

## Executive Summary

This specification mining report conducts an exhaustive, systematic extraction of all schemas, architectural requirements, typed contracts, API conventions, and design invariants governing the PsychHub backend platform foundation (Phase 6 Wave 1 Group A). 

The primary authoritative sources surveyed include:
1. `docs/specifications/wave1_group_a/shared_contract_catalogue.md` (Deliverable 10: 8 Versioned Shared Contracts)
2. `docs/specifications/wave1_group_a/be_ws01_detailed_engineering_specification.md` (Deliverable 1: Master Technical Specification)
3. `docs/specifications/wave1_group_a/api_and_dependency_architecture.md` (Deliverable 6: Routing, Envelopes & Dependency Tree)
4. `docs/specifications/wave1_group_a/group_b_f_dependency_and_integration_guide.md` (Deliverable 11: Downstream Integration Recipes)
5. `docs/specifications/wave1_group_a/implementation_task_breakdown.md` (Deliverable 12: Work Breakdown Structure WP-01 to WP-11)
6. `docs/specifications/wave1_group_a/be_ws01_acceptance_criteria.md` (Deliverable 14: Master Acceptance Criteria)
7. `docs/specifications/wave1_group_a/risk_and_decision_register.md` (Deliverable 13: Risk Catalog R-01..R-10 & ADR-01..ADR-08)
8. `docs/specifications/wave1_group_a/security_foundation_specification.md` (Deliverable 8: Security Middleware & Perimeter Defense)

This report delivers:
- Exact schema definitions, typing constraints, and invariants for all 8 frozen shared contracts in `app.core.contracts.v1`.
- Complete error handling architecture (RFC 7807 problem details, hierarchy of exceptions, status code mapping rules, and global handlers).
- Standardized pagination models (both offset-based and cursor-based), math formulas, query parameters, and boundary conditions.
- API versioning topology, route registration hierarchy (`/api/v1`), deprecation guidelines, and backward compatibility invariants.
- Full Request Context lifecycle: correlation ID extraction/generation, contextvars propagation, RLS GUC scoping (`is_local=true`), and outbound headers.
- Concrete downstream integration patterns for Groups B, C, D, E, and F.
- Exact ownership boundaries defining what agent A02 owns versus A00, A01, A03, A04, A05, A06, and domain groups.
- Comprehensive Features Discovered table (40 features cataloged) and Edge Cases table (20 edge cases analyzed).

---

## 1. Observation

### 1.1 Authoritative Specification Source Manifest

| Document Path | Deliverable ID | Primary Governing Scope for A02 |
|:---|:---|:---|
| `docs/specifications/wave1_group_a/shared_contract_catalogue.md` | Deliverable 10 | The 8 Frozen Shared Contracts (`v1.0.0`), Pydantic v2 models, `@runtime_checkable` protocols, downstream examples. |
| `docs/specifications/wave1_group_a/api_and_dependency_architecture.md` | Deliverable 6 | Router hierarchy (`/api/v1`), `StandardResponse`, `OffsetPaginatedResponse`, `CursorPaginatedResponse`, `ErrorResponse`, dependency tree, request tracing. |
| `docs/specifications/wave1_group_a/be_ws01_detailed_engineering_specification.md` | Deliverable 01 | Submodule 4.0 (Router aggregation), Submodule 5.0 (Composable DI), Submodule 7.0 (Shared services). |
| `docs/specifications/wave1_group_a/group_b_f_dependency_and_integration_guide.md` | Deliverable 11 | Integration recipes and code examples for Groups B, C, D, E, and F. |
| `docs/specifications/wave1_group_a/implementation_task_breakdown.md` | Deliverable 12 | Work Packages WP-05 (API Standards, Envelopes, Pagination) and WP-11 (Consumable Contracts Package Publication). |
| `docs/specifications/wave1_group_a/be_ws01_acceptance_criteria.md` | Deliverable 14 | Criteria AC-R1-05 (Versioning), AC-R1-06 (DI), AC-R1-07 (Error handler), AC-R5-06 (8 Contracts), AC-R5-07 (Contract freezing). |
| `docs/specifications/wave1_group_a/risk_and_decision_register.md` | Deliverable 13 | Risk R-01 (Contract instability), R-10 (Spec drift), ADR-01 (Modular monolith), ADR-06 (Default-deny), ADR-08 (8 Frozen contracts). |
| `docs/specifications/wave1_group_a/security_foundation_specification.md` | Deliverable 08 | Correlation ID tracing, security headers, rate limiting error formats, sensitive data redaction filter. |

---

### 1.2 Exact Extraction of the 8 Frozen Shared Contracts (`app.core.contracts.v1`)

As mandated by Deliverable 10 (`shared_contract_catalogue.md`, lines 18–23) and ADR-08 (`risk_and_decision_register.md`, lines 548–574), all 8 contracts are versioned as `v1.0.0`, defined as Python 3.12+ `@runtime_checkable` Protocols and Pydantic v2 models in `app.core.contracts.v1`, and frozen against breaking changes.

#### Contract 1: Database Session & Transaction Access Contract (`contracts.database.session.v1`)
- **Version Identifier:** `contracts.database.session.v1` (`v1.0.0`)
- **Location:** `docs/specifications/wave1_group_a/shared_contract_catalogue.md`, lines 47–211.
- **Protocols & Signatures:**
  ```python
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
      ) -> Generator[Session, None, None]: ...

  @runtime_checkable
  class DatabaseSessionProviderProtocol(Protocol):
      """Protocol for FastAPI database session dependencies."""
      def get_db(self) -> Generator[Session, None, None]: ...
      def get_rls_db(
          self,
          user_id: Optional[UUID | str] = None,
          role: Optional[str] = None,
          tenant_id: Optional[UUID | str] = None,
          read_only: bool = False,
      ) -> Generator[Session, None, None]: ...
      async def get_async_db(self) -> AsyncGenerator[AsyncSession, None]: ...
  ```
- **Invariants:**
  - `set_config` MUST specify `is_local=true` (transaction-local isolation).
  - Physical connections reset on pool checkin via `RESET ALL`.
  - When `read_only=True`, connection issues `SET TRANSACTION READ ONLY;`; any mutation raises PostgreSQL error `25006`.
  - Downstream domain code must never call `session.commit()` directly inside `get_rls_db`; commits are managed by the generator boundary. Nested units of work must use `session.begin_nested()`.

#### Contract 2: Authenticated Principal & Authorization Dependency Interface (`contracts.auth.principal.v1`)
- **Version Identifier:** `contracts.auth.principal.v1` (`v1.0.0`)
- **Location:** `docs/specifications/wave1_group_a/shared_contract_catalogue.md`, lines 214–363.
- **Schemas & Protocols:**
  ```python
  class AccountStatusEnum(str, Enum):
      PENDING_VERIFICATION = "pending_verification"
      ACTIVE = "active"
      SUSPENDED = "suspended"
      DEACTIVATED = "deactivated"

  class AuthenticatedPrincipal(BaseModel):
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
      def require_active_principal(self) -> Callable[..., AuthenticatedPrincipal]: ...
      def require_roles(self, allowed_roles: List[str]) -> Callable[..., AuthenticatedPrincipal]: ...
      def require_permissions(self, required_permissions: List[str]) -> Callable[..., AuthenticatedPrincipal]: ...
      def require_ownership_or_roles(
          self,
          resource_id_param: str,
          lookup_callable: Callable[[UUID, Any], Optional[UUID]],
          override_roles: Optional[List[str]] = None,
      ) -> Callable[..., AuthenticatedPrincipal]: ...
  ```
- **Invariants:**
  - Granular roles: `client`, `professional`, `safeguarding_lead`, `safeguarding_officer`, `financial_controller`, `moderator`.
  - Zero wildcard `superadmin` bypass for safeguarding records (ADR-06).
  - Missing/expired tokens raise HTTP 401 with `WWW-Authenticate: Bearer`. Suspended accounts raise HTTP 403.
  - JWT verification tolerance has a 30-second clock skew window.

#### Contract 3: API Errors & Response Conventions Contract (`contracts.api.response_conventions.v1`)
- **Version Identifier:** `contracts.api.response_conventions.v1` (`v1.0.0`)
- **Location:** `docs/specifications/wave1_group_a/shared_contract_catalogue.md`, lines 365–537; complemented by `api_and_dependency_architecture.md`, lines 191–412.
- **Schemas & Models:**
  ```python
  T = TypeVar("T")

  class ResponseMeta(BaseModel):
      correlation_id: UUID = Field(default_factory=uuid4)
      timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
      status_code: int = 200

  class StandardResponse(BaseModel, Generic[T]):
      meta: ResponseMeta
      data: T

  class PaginationMeta(BaseModel):
      page: int = Field(ge=1, description="Current page number (1-indexed)")
      page_size: int = Field(ge=1, le=100, description="Items per page")
      total_items: int = Field(ge=0, description="Total matching items across all pages")
      total_pages: int = Field(ge=0, description="Total pages available")
      has_next: bool
      has_prev: bool

  class PaginatedResponse(BaseModel, Generic[T]):
      meta: ResponseMeta
      pagination: PaginationMeta
      items: List[T]

  class ErrorDetail(BaseModel):
      field: Optional[str] = None
      message: str
      code: str

  class ErrorResponse(BaseModel):
      meta: ResponseMeta
      error_code: str = Field(description="Machine-readable error classification")
      message: str = Field(description="Human-readable error summary")
      details: List[ErrorDetail] = Field(default_factory=list)

  class PaginationParams(BaseModel):
      page: int = Field(1, ge=1)
      page_size: int = Field(20, ge=1, le=100)

      @property
      def offset(self) -> int:
          return (self.page - 1) * self.page_size

  class SortParams(BaseModel):
      sort_by: str = "created_at"
      sort_direction: str = Field("desc", pattern="^(asc|desc)$")
  ```
- **Invariants:**
  - `page_size` is strictly capped at `100` (`ge=1, le=100`) to prevent memory exhaustion DoS.
  - Math formula: `total_pages = (total_items + page_size - 1) // page_size` if `total_items > 0` else `0`.
  - In non-development environments (`app_env != "development"`), internal tracebacks, SQL statements, and database table names are stripped from `message`.

#### Contract 4: Cloudflare R2 Storage Provider Contract (`contracts.storage.provider.v1`)
- **Version Identifier:** `contracts.storage.provider.v1` (`v1.0.0`)
- **Location:** `docs/specifications/wave1_group_a/shared_contract_catalogue.md`, lines 539–732.
- **Schemas & Protocols:**
  ```python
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
      async def generate_presigned_upload(self, request: PresignedUploadRequest) -> PresignedUploadResponse: ...
      async def generate_presigned_download(self, request: PresignedDownloadRequest) -> PresignedDownloadResponse: ...
      async def verify_object_exists(self, storage_ref: str) -> bool: ...
      async def get_object_metadata(self, storage_ref: str) -> Dict[str, Any]: ...
      async def delete_object(self, storage_ref: str) -> bool: ...
      async def copy_object(self, source_ref: str, destination_ref: str) -> bool: ...
  ```
- **Invariants:**
  - Zero binary blobs in PostgreSQL (ADR-03). PostgreSQL stores canonical URI (`r2://...`), size, and checksum.
  - Client uploads directly to R2 using presigned PUT with `x-amz-checksum-sha256`.
  - Tiered Presigned Download TTLs:
    - `public_resource`: 24 hours (86,400s)
    - `credential_document`: 15 minutes (900s)
    - `clinical_intake`: 10 minutes (600s)
    - `safeguarding_evidence`: **5 minutes (300s)** (strictly logged in `sensitive_access_events`)
    - `session_recording`: 15 minutes (900s)

#### Contract 5: Audit Event Envelope Contract (`contracts.events.audit.v1`)
- **Version Identifier:** `contracts.events.audit.v1` (`v1.0.0`)
- **Location:** `docs/specifications/wave1_group_a/shared_contract_catalogue.md`, lines 734–894.
- **Schemas & Protocols:**
  ```python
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
      async def log_audit_event(self, envelope: AuditEventEnvelope) -> None: ...
      async def log_sensitive_access(self, envelope: SensitiveAccessEventEnvelope) -> None: ...
  ```
- **Invariants:**
  - Direct 1:1 mapping with Phase 5 tables `audit_events` and `sensitive_access_events`.
  - Database triggers prohibit `UPDATE` and `DELETE` on audit records (immutability).
  - Raw clinical psychotherapy disclosures or client passwords MUST NEVER be passed in `metadata_json`.

#### Contract 6: Domain Event Envelope Contract (`contracts.events.domain.v1`)
- **Version Identifier:** `contracts.events.domain.v1` (`v1.0.0`)
- **Location:** `docs/specifications/wave1_group_a/shared_contract_catalogue.md`, lines 896–1036.
- **Schemas & Protocols:**
  ```python
  T = TypeVar("T")

  class DomainEventEnvelope(BaseModel, Generic[T]):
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
      async def publish(self, event: DomainEventEnvelope[Any]) -> None: ...
      def publish_transactional(self, session: Any, event: DomainEventEnvelope[Any]) -> None: ...

  @runtime_checkable
  class DomainEventSubscriberProtocol(Protocol):
      def subscribe(
          self,
          event_type: str,
          handler: Callable[[DomainEventEnvelope[Any]], Coroutine[Any, Any, None]],
      ) -> None: ...
  ```
- **Invariants:**
  - Cross-module event emission is written to `outbox_events` inside the active DB transaction via `publish_transactional` to eliminate dual-write hazards (ADR-04).
  - Subscribers must implement idempotent processing using `event_id` (at-least-once delivery guarantee).

#### Contract 7: Background Job Interface Contract (`contracts.jobs.background.v1`)
- **Version Identifier:** `contracts.jobs.background.v1` (`v1.0.0`)
- **Location:** `docs/specifications/wave1_group_a/shared_contract_catalogue.md`, lines 1038–1196.
- **Schemas & Protocols:**
  ```python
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
      async def enqueue(self, job: JobSubmission) -> str: ...
      async def get_status(self, job_id: str) -> Optional[JobExecutionStatus]: ...
      async def cancel(self, job_id: str) -> bool: ...
  ```
- **Invariants:**
  - `job_id` functions as a deterministic idempotency key for deduplication.
  - Payloads must contain JSON-serializable primitives only; SQLAlchemy models or open sessions in payloads are strictly forbidden.
  - Tasks that exhaust retries transition to `dead_lettered`.

#### Contract 8: Configuration Access Contract (`contracts.config.access.v1`)
- **Version Identifier:** `contracts.config.access.v1` (`v1.0.0`)
- **Location:** `docs/specifications/wave1_group_a/shared_contract_catalogue.md`, lines 1198–1355.
- **Schemas & Protocols:**
  ```python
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
      def get_settings(self) -> AppSettings: ...
      def get_database_config(self) -> DatabaseConfig: ...
      def get_security_config(self) -> SecurityConfig: ...
      def get_storage_config(self) -> StorageConfig: ...
      def get_worker_config(self) -> WorkerConfig: ...
  ```
- **Invariants:**
  - Secrets are typed as `SecretStr`; string casting or logging outputs `**********`.
  - Configuration is frozen (`frozen=True`) to prevent mutation during request processing.
  - Startup fails fast if required environment variables are missing.

---

### 1.3 Detailed Error Handling Architecture

The error handling architecture conforms to RFC 7807 Problem Details and is articulated across `shared_contract_catalogue.md` (lines 447–461), `api_and_dependency_architecture.md` (lines 331–354), and `implementation_task_breakdown.md` (lines 405–420).

#### Exception Hierarchy
```python
class PsychHubAPIException(Exception):
    """Base exception for all domain and API errors."""
    def __init__(
        self,
        status_code: int = 400,
        error_code: str = "BAD_REQUEST",
        message: str = "A request processing error occurred.",
        details: Optional[List[ErrorDetail]] = None,
    ) -> None:
        self.status_code = status_code
        self.error_code = error_code
        self.message = message
        self.details = details or []
        super().__init__(self.message)

class ResourceNotFoundException(PsychHubAPIException):
    def __init__(self, message: str = "Requested resource not found.", details: Optional[List[ErrorDetail]] = None):
        super().__init__(status_code=404, error_code="RESOURCE_NOT_FOUND", message=message, details=details)

class ValidationException(PsychHubAPIException):
    def __init__(self, message: str = "Request validation failed.", details: Optional[List[ErrorDetail]] = None):
        super().__init__(status_code=422, error_code="VALIDATION_ERROR", message=message, details=details)

class ConflictException(PsychHubAPIException):
    def __init__(self, message: str = "Resource state conflict occurred.", details: Optional[List[ErrorDetail]] = None):
        super().__init__(status_code=409, error_code="CONFLICT", message=message, details=details)

class BusinessRuleViolationException(PsychHubAPIException):
    def __init__(self, message: str = "Business rule constraint violated.", details: Optional[List[ErrorDetail]] = None):
        super().__init__(status_code=400, error_code="BUSINESS_RULE_VIOLATION", message=message, details=details)

class AuthenticationRequiredException(PsychHubAPIException):
    def __init__(self, message: str = "Authentication required.", details: Optional[List[ErrorDetail]] = None):
        super().__init__(status_code=401, error_code="AUTHENTICATION_REQUIRED", message=message, details=details)

class PermissionDeniedException(PsychHubAPIException):
    def __init__(self, message: str = "Access denied.", details: Optional[List[ErrorDetail]] = None):
        super().__init__(status_code=403, error_code="PERMISSION_DENIED", message=message, details=details)

class RateLimitExceededException(PsychHubAPIException):
    def __init__(self, message: str = "Rate limit quota exceeded.", retry_after_seconds: int = 60):
        super().__init__(status_code=429, error_code="RATE_LIMIT_EXCEEDED", message=message)
        self.retry_after_seconds = retry_after_seconds

class DatabaseUnavailableException(PsychHubAPIException):
    def __init__(self, message: str = "Database service temporarily unavailable."):
        super().__init__(status_code=503, error_code="DATABASE_UNAVAILABLE", message=message)
```

#### HTTP Status Code Mapping Matrix
| HTTP Status | Canonical Error Code | Common Trigger Scenarios |
|:---:|:---|:---|
| **400** | `BAD_REQUEST`, `BUSINESS_RULE_VIOLATION`, `INVALID_CURSOR` | Malformed parameters, domain rule failure, cursor decryption failure |
| **401** | `AUTHENTICATION_REQUIRED`, `CREDENTIALS_EXPIRED` | Missing session token, expired Bearer token, invalid signature |
| **403** | `PERMISSION_DENIED`, `ACCOUNT_SUSPENDED`, `SAFEGUARDING_RESTRICTED` | Insufficient roles/permissions, suspended account, unauthorized safeguarding access |
| **404** | `RESOURCE_NOT_FOUND`, `ROUTE_NOT_FOUND` | Missing entity UUID, unmapped route |
| **409** | `CONFLICT`, `SLOT_ALREADY_RESERVED`, `DUPLICATE_RESOURCE` | PostgreSQL GiST exclusion collision (`23P01`), unique constraint violation (`23505`) |
| **413** | `PAYLOAD_TOO_LARGE` | Request body exceeds `max_request_body_bytes` (10 MB standard) |
| **422** | `VALIDATION_ERROR` | Pydantic validation failure, `page < 1`, `page_size > 100`, invalid format |
| **429** | `RATE_LIMIT_EXCEEDED` | Redis token bucket quota exhausted (includes `Retry-After` header) |
| **500** | `INTERNAL_SERVER_ERROR` | Unhandled Python exceptions, ledger balancing trigger failure |
| **503** | `SERVICE_UNAVAILABLE`, `DATABASE_POOL_EXHAUSTED` | PostgreSQL connection pool timeout, Redis failure |

---

### 1.4 Detailed Pagination Architecture

PsychHub supports two distinct pagination paradigms, specified in `shared_contract_catalogue.md` (lines 430–476) and `api_and_dependency_architecture.md` (lines 287–384):

#### Paradigm 1: Standard Offset-Based Pagination (Page & Page Size)
- **Use Case:** Domain listings, catalogues, and administrative search tables (e.g. programmes, professionals, users).
- **Query Parameters:**
  - `page`: `int = Query(1, ge=1)` (1-indexed page number)
  - `page_size`: `int = Query(20, ge=1, le=100)` (items per page, maximum 100)
- **Computed Attributes:**
  - `offset = (page - 1) * page_size`
  - `limit = page_size`
  - `total_pages = (total_items + page_size - 1) // page_size` if `total_items > 0` else `0`
  - `has_next = page < total_pages`
  - `has_prev = page > 1 and total_pages > 0`
- **Envelope Structure:**
  - Envelope: `PaginatedResponse[T]` / `OffsetPaginatedResponse[T]`
  - Metadata container: `PaginationMeta` / `OffsetPaginationMeta` containing `page`, `page_size`, `total_items`, `total_pages`, `has_next`, `has_prev`.

#### Paradigm 2: Cursor-Based Pagination (Opaque Stream Tokens)
- **Use Case:** High-volume append-only streams (audit logs, ledger entries, real-time consultation feeds) where offset drift or deep-offset query degradation would occur.
- **Query Parameters:**
  - `cursor`: `Optional[str] = Query(None)` (opaque token encoding `timestamp` + `id`)
  - `limit`: `int = Query(20, ge=1, le=100)` (batch limit)
- **Metadata Container:**
  - `CursorPaginationMeta(cursor, limit, has_more, next_cursor, prev_cursor)`

---

### 1.5 API Versioning & Routing Architecture

Specified in `be_ws01_detailed_engineering_specification.md` (Submodule 4.0, lines 446–530) and `api_and_dependency_architecture.md` (Submodule 6.1, lines 62–188):
1. **URL Prefix Versioning:** All domain API endpoints are aggregated strictly under `/api/v1/` prefix.
2. **Health Probes Unversioned:** System health probes reside directly at the root path:
   - `GET /health/live` (or `/healthz`)
   - `GET /health/ready` (or `/readyz`)
3. **Master Route Aggregation Tree:**
   ```
   FastAPI (create_app)
   ├── /health/live
   ├── /health/ready
   └── /api/v1
       ├── /auth              (Group B: BE-WS02)
       ├── /users             (Group B: BE-WS03)
       ├── /professionals     (Group B: BE-WS04)
       ├── /programmes        (Group C: BE-WS05)
       ├── /enrolments        (Group C: BE-WS06)
       ├── /engagements       (Group D: BE-WS07)
       ├── /bookings          (Group D: BE-WS08)
       ├── /sessions          (Group D: BE-WS09)
       ├── /payments          (Group E: BE-WS10)
       ├── /finance           (Group E: BE-WS11)
       ├── /admin             (Group F: BE-WS12)
       ├── /safeguarding      (Group F: BE-WS12 isolated)
       ├── /notifications     (Group F: BE-WS13)
       └── /audit             (Group F: Governance)
   ```
4. **Isolated Safeguarding Namespace:** `/api/v1/safeguarding` is intentionally mounted separately from `/api/v1/admin` to eliminate accidental wildcard role access.
5. **Contract Immutability:** Breaking contract modifications bump namespace to `/api/v2/`. Additive non-breaking changes are supported in `/api/v1/`.

---

### 1.6 Request Context Specification

Specified in `api_and_dependency_architecture.md` (Submodule 6.4, lines 641–854):
1. **Correlation ID Lifecycle:**
   - Middleware: `CorrelationIdMiddleware`.
   - Headers: Inspects inbound `X-Correlation-ID` or `X-Request-ID`. If invalid UUID or absent, generates new UUIDv4 via `uuid4()`.
   - Python Context: Stored in `contextvars.ContextVar[str]` (`REQUEST_ID_CTX`).
   - Outbound Header: Injected into HTTP response headers as `X-Request-ID` and `X-Correlation-ID`.
   - Response Payload: Injected into `meta.correlation_id` / `request_id`.
   - Database Session: Injected into transaction local state: `SET LOCAL app.current_request_id = :request_id`.
2. **Actor & RLS Context Lifecycle:**
   - Identity: `AuthenticatedPrincipal` extracted by `get_current_principal` dependency.
   - User ID Context: Stored in `contextvars.ContextVar[Optional[str]]` (`USER_ID_CTX`).
   - Database RLS GUCs: Within `get_rls_db`, sets:
     - `SET LOCAL app.current_user_id = :user_id`
     - `SET LOCAL app.current_role = :role`
     - `SET LOCAL app.current_tenant_id = :tenant_id`
   - Scoping: `is_local=true` guarantees parameters automatically revert on transaction completion.
3. **Telemetry & Client Metadata:**
   - Client IP: Extracted from `CF-Connecting-IP` or first trusted `X-Forwarded-For`.
   - Latency: Monitored via high-resolution `time.perf_counter()`.
   - Redaction: `PIIRedactionFilter` intercepts sensitive fields (`password`, `token`, `secret`, `national_id`, `intake_response`, `clinical_notes`, `mpesa_passkey`), replacing with `***REDACTED***`.

---

### 1.7 Downstream Consumer Integration Patterns (Groups B–F)

Extracted from Deliverable 11 (`group_b_f_dependency_and_integration_guide.md`):

1. **Group B (Identity, Auth & Profiles):**
   - Consumes: C1 (DB Session), C2 (Auth Principal), C3 (API Envelopes), C4 (Storage), C5 (Audit Events), C8 (Config).
   - Patterns: Professional credential upload intent (`POST /professionals/credentials/upload-intent`), generating presigned upload URL for `PROTECTED_RESOURCES` tier, saving reference to `core.credentials`, emitting `CREDENTIAL_UPLOAD_REQUESTED` audit event.

2. **Group C (Marketplace & Learning):**
   - Consumes: C1, C2, C3, C4, C5, C6 (Domain Events), C7 (Background Jobs), C8.
   - Patterns: Course publishing (`POST /programmes/{id}/publish`), updating `programmes.programmes`, emitting `programme.published` domain event within active DB transaction via `events.emit_in_transaction(db=db, ...)` (Transactional Outbox), enqueueing search index refresh via `jobs.enqueue(...)`.

3. **Group D (Bookings & Clinical):**
   - Consumes: C1, C2, C3, C4, C5, C6, C7, C8.
   - Patterns: Slot reservation (`POST /bookings/reserve-slot`), inserting into `engagements.slot_reservations`. Concurrency collisions on GiST exclusion constraint `ex_slot_reservations_no_overlap` catch `IntegrityError` and map to HTTP 409 `SLOT_ALREADY_RESERVED`. Clinical notes query scoped by `app.current_user_id` RLS.

4. **Group E (Finance, Invoices & Payments):**
   - Consumes: C1, C2, C3, C5, C6, C7, C8.
   - Patterns: M-Pesa Daraja callback (`POST /payments/mpesa/callback`), idempotency check on `receipt_number`, inserting transaction, inserting balanced double-entry ledger entries into `finance.ledger_entries` (DEBIT Cash, CREDIT Unearned Revenue). Database trigger `trg_ledger_transaction_balance` verifies $\sum = 0$. Emits `payment.confirmed` outbox event.

5. **Group F (Admin, Safety & Governance):**
   - Consumes: C1, C2, C3, C4, C5, C6, C7, C8.
   - Patterns: Safeguarding evidence access (`GET /cases/{case_id}/evidence/{evidence_id}/download-url`), requiring role `SAFEGUARDING_LEAD` or `CLINICAL_DIRECTOR`, generating presigned download URL for `CONFIDENTIAL_SAFEGUARDING` storage tier strictly capped at 300 seconds (5 minutes) TTL, logging critical audit entry.

---

### 1.8 Ownership Boundaries & Work Breakdown Structure

Extracted from Deliverable 12 (`implementation_task_breakdown.md`):

| Agent / Group | Scope & Owned Components | Specific Work Packages Owned |
|:---|:---|:---|
| **A00 (Foundation Lead)** | Architecture governance, cross-workstream coordination, review and consolidation. | Master Governance |
| **A01 (Lifecycle & Factory)** | Repository foundation, directory scaffolding, linting/mypy setup, FastAPI application factory `create_app()`, async lifespan, health probes (`/health/live`, `/health/ready`), master router aggregation (`/api/v1`). | WP-01, WP-02 |
| **A02 (Contracts & Conventions)** | **Shared Typed Contracts & API Conventions:** Standard & Paginated Response Envelopes, Pagination & Sorting Query dependencies, RFC 7807 Error Envelopes, Exception Hierarchy & Global Handlers, 8 Shared Contracts package assembly (`app.core.contracts.v1`), in-memory mock harness (`MockStorageProvider`, `MockAuditService`, `MockJobService`, `MockPrincipalProvider`), CI contract immutability validator. | **WP-05, WP-11** |
| **A03 (Database & RLS)** | `psychhub_db` package integration, engine pooling setup, `get_db` generator, transaction-local RLS context propagation (`is_local=true`), read-only transaction manager, connection pool sanitization hook (`RESET ALL`), `get_rls_db`. | WP-03, WP-04 |
| **A04 (Configuration)** | Strongly-typed hierarchical configuration (`AppSettings`), multi-environment separation, `SecretStr` masking, sanitized `.env.example`. | WP-06 |
| **A05 (Storage & Background)** | Cloudflare R2 storage provider implementation (`StorageProviderProtocol`), presigned PUT/GET URL generator, ARQ async Redis worker engine, PostgreSQL transactional outbox repository & poller relay. | WP-07, WP-09 |
| **A06 (Security & Review)** | Correlation ID middleware, JSON structured logging formatter, sensitive PII redaction filter, HTTP security headers middleware, strict CORS, Redis token bucket rate limiting, default-deny route security test suite, independent review. | WP-08, WP-10 |
| **Domain Groups (B–F)** | Domain business logic, domain routers, domain repositories, domain migrations (Wave 2). | Domain WS02–WS14 |
| **Group G (QA)** | Automated contract conformance test suites, integration test verification, release audits. | Independent QA Track |

---

## 2. Features Discovered

| # | Category | Feature | Description | Inputs | Outputs | Error Behavior | Discovered Via |
|---|----------|---------|-------------|--------|---------|----------------|----------------|
| 1 | Response Envelopes | `StandardResponse[T]` | Universal generic envelope wrapping single-resource API outputs | `meta: ResponseMeta`, `data: T` | JSON object with `meta` and `data` | None (pure serializer) | `shared_contract_catalogue.md` §10.3 |
| 2 | Response Envelopes | `PaginatedResponse[T]` | Universal generic envelope wrapping collection responses with offset metadata | `meta: ResponseMeta`, `pagination: PaginationMeta`, `items: List[T]` | JSON collection object with `pagination` | None (pure serializer) | `shared_contract_catalogue.md` §10.3 |
| 3 | Response Envelopes | `ResponseMeta` | Metadata container attached to standard responses carrying correlation and timing | `correlation_id: UUID`, `timestamp: datetime`, `status_code: int` | Pydantic model with UTC timestamp | ValidationError if invalid UUID/timestamp | `shared_contract_catalogue.md` §10.3 |
| 4 | Pagination | `PaginationParams` | FastAPI query dependency extracting and validating `page` and `page_size` | Query params: `page` (default 1, ge=1), `page_size` (default 20, ge=1, le=100) | Validated `PaginationParams` object with `.offset` property | HTTP 422 if `page < 1` or `page_size > 100` | `shared_contract_catalogue.md` §10.3 |
| 5 | Pagination | `PaginationMeta` | Pagination navigation metadata model calculating page bounds | `page: int`, `page_size: int`, `total_items: int`, `total_pages: int`, `has_next: bool`, `has_prev: bool` | Validated `PaginationMeta` instance | ValidationError if counts negative | `shared_contract_catalogue.md` §10.3 |
| 6 | Pagination | `CursorPaginationParams` | FastAPI query dependency for streaming continuous logs/feeds | Query params: `cursor: Optional[str]`, `limit: int = 20 (ge=1, le=100)` | Validated `CursorPaginationParams` | HTTP 422 if `limit > 100` | `api_and_dependency_architecture.md` §6.2 |
| 7 | Pagination | `CursorPaginationMeta` | Metadata model for opaque cursor pagination | `cursor: Optional[str]`, `limit: int`, `has_more: bool`, `next_cursor: Optional[str]`, `prev_cursor: Optional[str]` | Validated `CursorPaginationMeta` | ValidationError on invalid limit | `api_and_dependency_architecture.md` §6.2 |
| 8 | Pagination | `CursorPaginatedResponse[T]` | Stream response envelope wrapping list of items with cursor meta | `data: List[T]`, `meta: CursorPaginationMeta`, `success: bool`, `request_id: str` | JSON stream object | None | `api_and_dependency_architecture.md` §6.2 |
| 9 | Sorting | `SortParams` / `SortingParams` | Query dependency for declarative sorting | Query params: `sort_by: str = "created_at"`, `sort_direction / order: str = "desc" ("asc"|"desc")` | Validated sort parameters | HTTP 422 if direction not asc/desc | `shared_contract_catalogue.md` §10.3 |
| 10 | Error Handling | `ErrorDetail` | Field-specific or contextual error violation item | `field: Optional[str]`, `message: str`, `code: str` | Serialized error detail | None | `shared_contract_catalogue.md` §10.3 |
| 11 | Error Handling | `ErrorResponse` | RFC 7807 compliant error payload returned for all 4xx/5xx responses | `meta: ResponseMeta`, `error_code: str`, `message: str`, `details: List[ErrorDetail]` | Uniform JSON error payload | None | `shared_contract_catalogue.md` §10.3 |
| 12 | Error Handling | `PsychHubAPIException` | Root domain exception class for application exceptions | `status_code: int`, `error_code: str`, `message: str`, `details: List[ErrorDetail]` | Python exception object | Caught by global handler -> HTTP status | `implementation_task_breakdown.md` §12.5 |
| 13 | Error Handling | `ResourceNotFoundException` | Exception indicating requested entity does not exist | `message: str = "Requested resource not found"`, optional details | HTTP 404 with code `RESOURCE_NOT_FOUND` | Mapped to `ErrorResponse` | `implementation_task_breakdown.md` §12.5 |
| 14 | Error Handling | `ValidationException` | Exception indicating entity payload fails domain rules | `message: str = "Request validation failed"`, optional details | HTTP 422 with code `VALIDATION_ERROR` | Mapped to `ErrorResponse` | `implementation_task_breakdown.md` §12.5 |
| 15 | Error Handling | `ConflictException` | Exception indicating entity state or concurrency collision | `message: str = "Resource state conflict occurred"`, optional details | HTTP 409 with code `CONFLICT` | Mapped to `ErrorResponse` | `implementation_task_breakdown.md` §12.5 |
| 16 | Error Handling | `BusinessRuleViolationException` | Exception indicating domain invariant failure | `message: str = "Business rule constraint violated"`, optional details | HTTP 400 with code `BUSINESS_RULE_VIOLATION` | Mapped to `ErrorResponse` | `implementation_task_breakdown.md` §12.5 |
| 17 | Error Handling | Global Exception Handlers | FastAPI interceptors formatting uncaught exceptions | `PsychHubAPIException`, `RequestValidationError`, `StarletteHTTPException`, `Exception` | JSON response adhering to `ErrorResponse` | Production masks tracebacks & SQL | `api_and_dependency_architecture.md` §6.2 |
| 18 | Auth Contracts | `AccountStatusEnum` | Enumeration of caller account lifecycle statuses | `"pending_verification"`, `"active"`, `"suspended"`, `"deactivated"` | String enum value | ValueError if unrecognized string | `shared_contract_catalogue.md` §10.2 |
| 19 | Auth Contracts | `AuthenticatedPrincipal` | Canonical authenticated identity container passed to routes | `id: UUID`, `email: str`, `account_status: AccountStatusEnum`, `roles: List[str]`, `permissions: Set[str]`, etc. | Verified principal object with `.is_active`, `.has_role()`, `.has_permission()` | ValidationError if UUID/email invalid | `shared_contract_catalogue.md` §10.2 |
| 20 | Auth Contracts | `IAuthorizationService` | Protocol defining dependency-injected authorization factories | Protocol definition | Type-safe callable dependencies | HTTP 401 if unauthenticated, 403 if unauthorized | `shared_contract_catalogue.md` §10.2 |
| 21 | Auth Contracts | `require_roles(allowed_roles)` | Dependency factory verifying caller possesses at least one specified role | `allowed_roles: List[str]`, caller principal | Injected `AuthenticatedPrincipal` | HTTP 403 Forbidden if no role matches | `api_and_dependency_architecture.md` §6.3 |
| 22 | Auth Contracts | `require_active_principal` / `require_active_user` | Dependency verifying principal is not suspended or pending | Caller principal | Injected `AuthenticatedPrincipal` | HTTP 403 Forbidden if not active | `api_and_dependency_architecture.md` §6.3 |
| 23 | Database Contracts | `TransactionContextProtocol` | Protocol for programmatic transaction scoping with RLS support | `user_id`, `role`, `tenant_id`, `session`, `read_only: bool` | Active transactional `Session` generator | Automatic rollback on exception; error 25006 if mutating in read-only | `shared_contract_catalogue.md` §10.1 |
| 24 | Database Contracts | `DatabaseSessionProviderProtocol` | Protocol defining session dependencies (`get_db`, `get_rls_db`, `get_async_db`) | Dependency invocation | Scoped SQLAlchemy session generator | HTTP 503 if pool exhausted | `shared_contract_catalogue.md` §10.1 |
| 25 | Storage Contracts | `StorageClassificationEnum` | Enumeration of storage tiers governing policy and TTL | `"public_resource"`, `"credential_document"`, `"clinical_intake"`, `"safeguarding_evidence"`, `"session_recording"` | String enum | ValueError if invalid | `shared_contract_catalogue.md` §10.4 |
| 26 | Storage Contracts | `PresignedUploadRequest` & `Response` | DTO models for presigned PUT upload negotiation | File metadata, MIME, size (1..500MB), SHA-256 (64 hex chars), user UUID | `upload_url`, `storage_ref`, `required_headers`, `expires_at` | ValidationError if checksum or size out of bounds | `shared_contract_catalogue.md` §10.4 |
| 27 | Storage Contracts | `PresignedDownloadRequest` & `Response` | DTO models for short-lived presigned GET download negotiation | `storage_ref`, `requester_user_id`, `purpose_reason` (mandatory for safeguarding) | `download_url`, `expires_at`, `content_type`, `file_size_bytes` | ValidationError if reason omitted for sensitive domain | `shared_contract_catalogue.md` §10.4 |
| 28 | Storage Contracts | `StorageProviderProtocol` | Protocol for cloud-agnostic private object storage | S3-compatible storage operations | Presigned URLs, object metadata, boolean statuses | StorageProviderException on S3 5xx | `shared_contract_catalogue.md` §10.4 |
| 29 | Audit Contracts | `AuditEventEnvelope` | Canonical envelope mapping 1:1 to database table `audit_events` | `event_type`, `actor_user_id`, `actor_role`, `action`, `resource_type`, `resource_id`, `outcome`, `ip_address`, `metadata_json` | Immutable audit event model | Fails if clinical text present | `shared_contract_catalogue.md` §10.5 |
| 30 | Audit Contracts | `SensitiveAccessEventEnvelope` | Canonical envelope mapping 1:1 to `sensitive_access_events` | `accessor_user_id`, `accessor_role`, `target_data_domain`, `target_record_id`, `access_reason` (min 10 chars), `ip_address` | Sensitive access audit model | ValidationError if reason < 10 chars | `shared_contract_catalogue.md` §10.5 |
| 31 | Audit Contracts | `AuditServiceProtocol` | Protocol for logging audit and sensitive access events | `AuditEventEnvelope` or `SensitiveAccessEventEnvelope` | None (coroutine completes) | Persistence failure aborts enclosing business transaction | `shared_contract_catalogue.md` §10.5 |
| 32 | Domain Event Contracts | `DomainEventEnvelope[T]` | Canonical generic envelope wrapping inter-module domain events | `event_type`, `producer_module`, `data: T`, optional `causation_id`, auto `event_id`, `correlation_id` | Versioned event container | ValidationError on missing fields | `shared_contract_catalogue.md` §10.6 |
| 33 | Domain Event Contracts | `DomainEventPublisherProtocol` | Protocol for in-process and transactional outbox event publishing | `DomainEventEnvelope[T]`, active DB session | None | Outbox row rolls back if transaction aborts | `shared_contract_catalogue.md` §10.6 |
| 34 | Domain Event Contracts | `DomainEventSubscriberProtocol` | Protocol for registering asynchronous domain event listeners | `event_type: str`, async callable handler | Listener registration | None | `shared_contract_catalogue.md` §10.6 |
| 35 | Background Job Contracts | `JobRetryPolicy` | Model defining backoff parameters for background tasks | `max_retries: int (0..10)`, `backoff_base_seconds: int`, `exponential_backoff: bool`, `max_backoff_seconds: int` | Configured retry policy | ValidationError if retries > 10 | `shared_contract_catalogue.md` §10.7 |
| 36 | Background Job Contracts | `JobSubmission` | Model defining job enqueue request with idempotency key | `job_name`, `job_id` (idempotency key), `payload`, `priority`, `retry_policy`, `delay`, `timeout_seconds` | Validated job submission | ValidationError if timeout < 5s or > 3600s | `shared_contract_catalogue.md` §10.7 |
| 37 | Background Job Contracts | `BackgroundJobServiceProtocol` | Protocol for submitting and inspecting async background jobs | `JobSubmission` | `job_id: str` or `JobExecutionStatus` | Job duplicate rejected via idempotency key | `shared_contract_catalogue.md` §10.7 |
| 38 | Config Contracts | `AppSettings` & Config Slices | Hierarchical, frozen Pydantic Settings container with `SecretStr` | Environment variables, `.env` | Immutable settings object with masked secrets | ValidationError during startup if required setting missing | `shared_contract_catalogue.md` §10.8 |
| 39 | Config Contracts | `ConfigurationProviderProtocol` | Protocol exposing access to settings and modular slices | Method invocation | Config slice instances | None | `shared_contract_catalogue.md` §10.8 |
| 40 | Contract Testing | In-Memory Mock Harness | Mock implementations of all 8 contracts for testing without infrastructure | Mock instantiations | Protocols satisfied (`isinstance(mock, Protocol) == True`) | None | `implementation_task_breakdown.md` §12.11 |

---

## 3. Edge Cases

| # | Feature | Input | Observed / Specified Behavior |
|---|---------|-------|-------------------------------|
| 1 | `PaginationParams` | `page=0`, `page_size=20` | Pydantic validation fails (`ge=1`), raising `RequestValidationError` mapped to HTTP 422 Unprocessable Entity. |
| 2 | `PaginationParams` | `page=1`, `page_size=250` | Pydantic validation fails (`le=100`), preventing memory exhaustion DoS attacks and returning HTTP 422. |
| 3 | `PaginationMeta` | `total_items=0`, `page=1`, `page_size=20` | `total_pages=0`, `has_next=False`, `has_prev=False`, `items=[]`. Handled gracefully without division-by-zero errors. |
| 4 | `PaginationMeta` | `total_items=105`, `page=6`, `page_size=20` | `total_pages=6`, `has_next=False`, `has_prev=True`. Remainder calculation correctly computes 6 pages for 105 items. |
| 5 | `SortParams` | `sort_direction="ascending"` | Pydantic regex pattern `^(asc\|desc)$` fails, raising HTTP 422. Only exact strings `"asc"` or `"desc"` are permitted. |
| 6 | `ErrorResponse` in Production | Unhandled `ZeroDivisionError` or raw SQL `psycopg.errors.UniqueViolation` | Error handler masks internal traceback, database table names, and SQL statements. Returns HTTP 500 with `error_code="INTERNAL_SERVER_ERROR"`, generic user-friendly message, and echoes `correlation_id` for log lookup. |
| 7 | `CorrelationIdMiddleware` | Incoming `X-Correlation-ID: not-a-valid-uuid` | Silently discards malformed string to prevent HTTP header splitting attacks, generates a fresh random UUIDv4, binds to `contextvars`, and echoes the new valid UUID in response headers. |
| 8 | `CorrelationIdMiddleware` | Incoming `X-Request-ID: f47ac10b-58cc-4372-a567-0e02b2c3d479` (valid UUID) | Reuses the exact UUID, sets `contextvars`, attaches to log extra dictionary, and returns it in outbound headers. |
| 9 | `AuthenticatedPrincipal` | Caller with `account_status == "suspended"` attempting authorized route | `require_active_principal` / `require_active_user` raises HTTP 403 Forbidden with `code="ACCOUNT_SUSPENDED"` regardless of assigned roles. |
| 10 | `require_roles` | Caller with `roles=["client"]` requesting route requiring `["professional"]` | Enforcer raises HTTP 403 Forbidden. Generic superadmin bypass is prohibited. |
| 11 | `require_roles` | Safeguarding route access by user with `roles=["super_admin"]` | Access rejected with HTTP 403 Forbidden. ADR-06 and Phase 5 baseline mandate zero superadmin bypass for safeguarding records; requires explicit `safeguarding_officer` role and active case assignment. |
| 12 | `PresignedUploadRequest` | `file_size_bytes=600_000_000` (600 MB) | Pydantic validation fails (`le=524_288_000` / 500 MB limit), returning HTTP 422 without issuing R2 API presign calls. |
| 13 | `PresignedUploadRequest` | `sha256_checksum="abc123"` (invalid hex length) | Pydantic validation fails (`min_length=64, max_length=64`), rejecting malformed checksums before touching cloud storage. |
| 14 | `PresignedDownloadRequest` | Download request for `classification="safeguarding_evidence"` with `purpose_reason=None` | Validation fails. Access reason is strictly mandatory for clinical intake and safeguarding evidence downloads, enforcing statutory audit logging. |
| 15 | `SensitiveAccessEventEnvelope` | `access_reason="too short"` (< 10 characters) | Pydantic validation fails (`min_length=10`), forcing audit callers to provide meaningful justification text. |
| 16 | `JobSubmission` | Submitting two jobs with identical `job_id` within deduplication window | Background job engine deduplicates task; second submission returns existing `job_id` without scheduling duplicate execution. |
| 17 | `JobSubmission` | `timeout_seconds=4` (< 5s minimum) or `timeout_seconds=7200` (> 3600s maximum) | Pydantic validation rejects boundary violation with HTTP 422. |
| 18 | `AppSettings` | Application startup with `app_env="production"` and `app_debug=True` | Startup validation check in `AppSettings` model validator raises `ValueError`, aborting container boot immediately. |
| 19 | `AppSettings` | Application startup with `app_env="production"` and `cors_origins=["*"]` | Startup validation raises `ValueError`, preventing deployment with insecure wildcard cross-origin resource sharing. |
| 20 | Database Transaction | Exception raised inside route using `get_rls_db` | Generator catch block intercepts exception, executes `session.rollback()`, and re-raises exception to global exception handler. Connection pool checkin listener subsequently issues `RESET ALL`, ensuring zero context leakage. |

---

## 4. Logic Chain

1. **Premise 1 (Governing Architecture & Non-Negotiable Invariants):**
   - The PsychHub Phase 6 Backend Engineering Master Plan and BE-WS01 Detailed Engineering Specification (ADR-01) mandate a **Strict Modular Monolith Architecture** with zero microservice splitting.
   - The Phase 5 database package `psychhub_db` is the sole source of truth for SQLAlchemy 2.x declarative models and Alembic migrations (ADR-02). Application code in `backend/app/` must not duplicate models or maintain a secondary migration track.
   - All shared capabilities must be accessed via strictly typed, versioned contracts published in `app.core.contracts.v1` (ADR-08).

2. **Premise 2 (Decoupled Multi-Agent Parallel Execution):**
   - In Wave 2, five independent domain groups (Groups B, C, D, E, F) implement domain modules concurrently.
   - To eliminate circular dependencies, merge blockades, and contract divergence, Group A must provide the frozen shared contracts, typed response/error envelopes, pagination models, and an in-memory mock harness during Wave 1.
   - Task breakdown (Deliverable 12) assigns Work Package 5 (API Standards, Envelopes, Pagination, Error Handlers) and Work Package 11 (Consumable Contracts Package Assembly, Mock Test Harness, CI Immutability Validator) to **Workstream WS02 / Specialist Agent A02**.

3. **Premise 3 (Synthesis of Contracts & API Conventions):**
   - In `shared_contract_catalogue.md` (Contract 3), response models are structured as `StandardResponse[T](meta, data)` and `PaginatedResponse[T](meta, pagination, items)`.
   - In `api_and_dependency_architecture.md` (Submodule 6.2), envelope schemas are structured as `BaseEnvelope(success, request_id, timestamp)`, `StandardResponse[T](data, meta)`, `OffsetPaginatedResponse[T](data, meta)`, and `CursorPaginatedResponse[T](data, meta)`.
   - In `group_b_f_dependency_and_integration_guide.md`, downstream recipes import `APIResponse` and `APIError`.
   - *Logical Deduction:* Specialist Agent A02 must unify these complementary specifications into a cohesive, backwards-compatible contract package (`app.core.contracts.v1`) where:
     - Root response envelopes provide standard fields (`success`, `data`, `meta`, `request_id`, `timestamp`) satisfying both front-end convenience and backend telemetry requirements.
     - `PaginatedResponse` provides both `pagination` (or `meta`) and `items` (or `data`) aliases.
     - Both offset-based pagination (`PaginationParams`) and cursor-based pagination (`CursorPaginationParams`) are provided as reusable FastAPI dependencies.
     - Global exception handlers normalize all domain exceptions into canonical `ErrorResponse` payloads with HTTP correlation IDs and sensitive data masking in production.

4. **Premise 4 (Clear Ownership Boundaries):**
   - Agent A02 owns the shared schema models, protocols, exception hierarchy, error handlers, pagination/sorting helpers, the `app.core.contracts.v1` package, and contract mock fixtures.
   - Agent A01 owns the repository scaffold, `create_app()`, async lifespan, health probes, and master router aggregation (`/api/v1`).
   - Agent A03 owns database session lifecycle, connection pool configuration, and transaction-local RLS hooks.
   - Agent A04 owns Pydantic Settings and environment validation.
   - Agent A05 owns Cloudflare R2 storage provider and ARQ background job engine.
   - Agent A06 owns perimeter security middleware (headers, CORS, rate limiting), correlation middleware, structured logging, and PII redaction filters.
   - Downstream Groups (B–F) own domain-specific business logic, entities, services, and local sub-routers.

---

## 5. Caveats & Variances

1. **Envelope Property Naming Variance:**
   - *Observation:* `shared_contract_catalogue.md` specifies `StandardResponse` with `meta: ResponseMeta` and `data: T`, where `correlation_id` is inside `meta`. In contrast, `api_and_dependency_architecture.md` specifies `BaseEnvelope` with `success: bool`, `request_id: str`, and `timestamp: str` as root attributes.
   - *Resolution for A02:* A02 should implement a unified model where `success`, `request_id`, and `timestamp` are present at the root, while retaining `meta` for additional metadata, or ensure `model_config` / properties provide cross-compatibility so front-end clients and downstream test harnesses can access either convention without breaking.
2. **Paginated Response Collection Key Variance:**
   - *Observation:* `shared_contract_catalogue.md` uses `items: List[T]` and `pagination: PaginationMeta`, whereas `api_and_dependency_architecture.md` uses `data: List[T]` and `meta: OffsetPaginationMeta`.
   - *Resolution for A02:* Pydantic v2 model properties or field aliases should be used to support both `items` and `data` (e.g. `items: List[T] = Field(..., alias="data")` with `populate_by_name=True`), ensuring downstream domain code from either document runs cleanly.
3. **Dual Pagination Mechanics (Offset vs Cursor):**
   - *Observation:* Offset pagination (`PaginationParams`) is standard for web catalogues and search results, but cursor pagination (`CursorPaginationParams`) is required for high-volume audit logs and consultation feeds.
   - *Resolution for A02:* Both models must be implemented and exported in `app.core.contracts.v1` and `app.core.api.pagination`.
4. **Wave 1 Read-Only Implementation Mandate:**
   - *Observation:* In accordance with the Phase 6 governance rules (Deliverable 14, AC-R6-04), zero application code may be committed to `backend/app/` during the survey and specification phase. Code implementation takes place strictly during the authorized execution phase.

---

## 6. Conclusion & Actionable Implementation Blueprint for A02

Specialist Agent A02 is responsible for delivering the core contracts, envelopes, pagination tools, exception hierarchy, error handlers, and mock test harness for Group A. 

### Concrete Implementation Checklist for A02:
1. **Module `backend/app/core/api/envelopes.py` (WP-05, TSK-WP05-01):**
   - `ResponseMeta`: `correlation_id: UUID`, `timestamp: datetime`, `status_code: int`.
   - `BaseEnvelope`: `success: bool`, `request_id: str`, `timestamp: str`.
   - `StandardResponse[T]`: Generic single-resource envelope.
   - `PaginationMeta` / `OffsetPaginationMeta`: `page`, `page_size`, `total_items`, `total_pages`, `has_next`, `has_prev`.
   - `PaginatedResponse[T]` / `OffsetPaginatedResponse[T]`: Generic collection envelope.
   - `CursorPaginationMeta` & `CursorPaginatedResponse[T]`: Generic stream envelope.
   - `ErrorDetail`: `field: Optional[str]`, `message: str`, `code: str`.
   - `ErrorResponse`: RFC 7807 compliant error payload with correlation ID.

2. **Module `backend/app/core/api/pagination.py` (WP-05, TSK-WP05-02):**
   - `PaginationParams`: `page: int = 1`, `page_size: int = 20` (`1 <= page_size <= 100`), property `offset`.
   - `CursorPaginationParams`: `cursor: Optional[str] = None`, `limit: int = 20` (`1 <= limit <= 100`).
   - `SortParams` / `SortingParams`: `sort_by: str = "created_at"`, `order / sort_direction: str = "desc"`.

3. **Module `backend/app/core/api/exceptions.py` (WP-05, TSK-WP05-03):**
   - `PsychHubAPIException` (base)
   - `ResourceNotFoundException` (404, `RESOURCE_NOT_FOUND`)
   - `ValidationException` (422, `VALIDATION_ERROR`)
   - `ConflictException` (409, `CONFLICT`)
   - `BusinessRuleViolationException` (400, `BUSINESS_RULE_VIOLATION`)
   - `AuthenticationRequiredException` (401, `AUTHENTICATION_REQUIRED`)
   - `PermissionDeniedException` (403, `PERMISSION_DENIED`)
   - `RateLimitExceededException` (429, `RATE_LIMIT_EXCEEDED`)
   - `DatabaseUnavailableException` (503, `DATABASE_UNAVAILABLE`)

4. **Module `backend/app/core/api/handlers.py` (WP-05, TSK-WP05-04):**
   - `register_exception_handlers(app: FastAPI)` mounting handlers for:
     - `PsychHubAPIException`
     - `RequestValidationError`
     - `StarletteHTTPException`
     - `Exception` (catch-all with production traceback and SQL masking)

5. **Package `backend/app/core/contracts/v1/__init__.py` (WP-11, TSK-WP11-01):**
   - Re-exporting all 8 frozen contracts with `__all__` declarations:
     - C1: `TransactionContextProtocol`, `DatabaseSessionProviderProtocol`
     - C2: `AccountStatusEnum`, `AuthenticatedPrincipal`, `IAuthorizationService`
     - C3: `StandardResponse`, `PaginatedResponse`, `ErrorResponse`, `PaginationParams`, `SortParams`
     - C4: `StorageClassificationEnum`, `PresignedUploadRequest`, `PresignedUploadResponse`, `PresignedDownloadRequest`, `PresignedDownloadResponse`, `StorageProviderProtocol`
     - C5: `AuditOutcomeEnum`, `SensitiveDataDomainEnum`, `SensitiveActionTypeEnum`, `AuditEventEnvelope`, `SensitiveAccessEventEnvelope`, `AuditServiceProtocol`
     - C6: `DomainEventEnvelope`, `DomainEventPublisherProtocol`, `DomainEventSubscriberProtocol`
     - C7: `JobPriorityEnum`, `JobRetryPolicy`, `JobSubmission`, `JobStatusEnum`, `JobExecutionStatus`, `BackgroundJobServiceProtocol`
     - C8: `AppEnvironmentEnum`, `DatabaseConfig`, `SecurityConfig`, `StorageConfig`, `WorkerConfig`, `AppSettings`, `ConfigurationProviderProtocol`

6. **Test Harness `backend/tests/mocks/contracts.py` (WP-11, TSK-WP11-02):**
   - In-memory mock implementations: `MockDatabaseSessionProvider`, `MockAuthorizationService`, `MockStorageProvider`, `MockAuditService`, `MockDomainEventPublisher`, `MockBackgroundJobService`, `MockConfigurationProvider`.
   - All mocks must satisfy `@runtime_checkable` protocols without live infrastructure.

7. **Contract Immutability Test `backend/tests/contracts/test_contract_immutability.py` (WP-11, TSK-WP11-03):**
   - Automated test computing Pydantic model schema hashes and asserting exact conformance with the `v1.0.0` frozen baseline.

---

## 7. Verification Method

Once A02 implementation code is in place, independent verification can be executed via the following commands:

1. **Contract Export & Protocol Conformance Test:**
   ```powershell
   poetry run pytest tests/contracts/test_public_exports.py -v
   poetry run pytest tests/contracts/test_protocol_conformance.py -v
   ```
   *Expected Result:* 100% pass; all mock providers satisfy `isinstance(mock, Protocol)`.

2. **Response Envelope & Pagination Math Test:**
   ```powershell
   poetry run pytest tests/core/test_response_envelopes.py -v
   poetry run pytest tests/core/test_pagination_boundaries.py -v
   ```
   *Expected Result:* Verified calculation of `total_pages`, `offset`, and boundary rejection for `page_size > 100` and `page < 1`.

3. **Exception Handling & Global Serialization Test:**
   ```powershell
   poetry run pytest tests/core/test_exception_handlers.py -v
   ```
   *Expected Result:* All domain exceptions format cleanly as `ErrorResponse` with HTTP correlation ID; production mode masks internal SQL queries.

4. **Strict Type-Checking with Mypy:**
   ```powershell
   poetry run mypy backend/app/core/contracts/ backend/app/core/api/ --strict
   ```
   *Expected Result:* 0 errors in strict mode (`disallow_untyped_defs = true`).

5. **Linting and Formatting with Ruff:**
   ```powershell
   poetry run ruff check backend/app/core/contracts/ backend/app/core/api/
   ```
   *Expected Result:* 0 warnings or rule violations.
