# Phase 6 Backend Engineering: Strategic Architecture & Governing Reference Survey
**Document Identifier**: `PH6-SURVEY-GRP-A-001`  
**Author**: `explorer_survey_1` (Specialist Teamwork Explorer for Group A)  
**Governance Authority**: Agent 00 — Backend Lead / Chief Architect  
**Client / Technology Partner**: PsychHub / PrimeTech Kenya & PrimeTech Nexus  
**Status**: Comprehensive Baseline Survey & Architecture Analysis  
**Date**: 10 November 2026  

---

## 1. Executive Summary & Document Control

This survey establishes the governing technical foundation, strategic architecture, program governance, and deliverable specifications for **Phase 6 Backend Engineering (Wave 1, Group A)** of the PsychHub Digital Mental Wellness Platform.

PsychHub is architected as a high-integrity, Python-based **modular monolith** running **FastAPI**, integrated directly with the independently engineered **PostgreSQL 16+** database layer via the existing `psychhub_db` package (SQLAlchemy 2.x declarative models and Alembic migrations). Binary files (credentials, session recordings, intake attachments, safeguarding evidence) are strictly offloaded to **Cloudflare R2** private object storage, with PostgreSQL retaining relational metadata and object references exclusively.

The mission of **Group A (Foundation & Shared Infrastructure)** is to prepare the complete, implementation-ready engineering specifications, architecture diagrams, and versioned shared contract catalogue for **BE-WS01** (Backend Foundation & Architecture) and the foundation-level infrastructure responsibilities partitioned from **BE-WS13** (Communication, Security & Shared Services). Group A does not implement application features or modify the database package during Wave 1; instead, it establishes the rock-solid platform bedrock and consumable interfaces that enable parallel execution by domain groups (Groups B, C, D, E, F) and independent verification by Group G.

---

## 2. Program Structure & Governance Topology

### 2.1 Governance Entities
* **Operating Entity**: PsychHub Digital Mental Wellness Platform.
* **Technology Partner**: PrimeTech Kenya / PrimeTech Nexus.
* **Central Authority**: **Agent 00 — Backend Lead / Chief Architect**. Agent 00 exercises sole ownership over canonical API conventions, shared dependency contracts, event envelope standards, cross-module architecture, branch/worktree sequencing, file ownership maps, and final integration gate sign-offs.

### 2.2 Multi-Agent Parallel Execution Strategy: Delivery Groups
Under the approved *Phase 6 Multi-Agent Parallel Execution Strategy v1.0*, the 14 approved Phase 6 backend workstreams (BE-WS01 through BE-WS14) are organized into **6 implementation groups** plus **1 independent quality assurance group**:

| Group | Title / Scope | Governing Workstreams | Key Responsibilities & Focus |
| :--- | :--- | :--- | :--- |
| **Group A** | **Foundation & Shared Infrastructure** | **BE-WS01** + Foundation of **BE-WS13** | FastAPI application lifecycle, modular monolith boundaries, `psychhub_db` session/transaction integration, configuration & Pydantic settings, REST API standards, Cloudflare R2 storage abstraction, structured logging & correlation IDs, background worker interface, 8 shared contracts. |
| **Group B** | **Identity & Professional Domain** | **BE-WS02**, **BE-WS03**, **BE-WS04** | Central user identity, Argon2id authentication, session management, RBAC/ABAC authorization, professional onboarding/verification, credentials review, professional profiles, public discovery, services catalogue. |
| **Group C** | **Marketplace & Learning** | **BE-WS05**, **BE-WS06** | Programme authoring, modules, lessons, resource attachments, publication history, post-publication moderation integration, free/paid enrolments, progress tracking, learning continuity. |
| **Group D** | **Engagement, Booking & Sessions** | **BE-WS07**, **BE-WS08**, **BE-WS09** | Client-professional relationships, versioned clinical intake forms & consent, availability rules, slot reservations (GiST exclusion), direct/request bookings, Jitsi Meet IFrame orchestration, Jibri recording pipelines, private R2 recording storage. |
| **Group E** | **Payments & Finance** | **BE-WS10**, **BE-WS11** | Financial obligations, M-Pesa Daraja integration, provider callbacks, idempotent allocation, refunds, subscription billing, double-entry financial ledger (zero-sum balanced per currency), professional earnings, payout batches, reconciliation. |
| **Group F** | **Administration & Operational Shared Services** | **BE-WS12** + Operational of **BE-WS13** | Admin user management, granular role authorization, professional/programme moderation, support tickets & complaints, isolated safeguarding escalation workflows, notification templates & multi-channel delivery, sensitive-access audit, privacy DSRs & legal holds. |
| **Group G** | **Independent QA, Integration & Acceptance** | **BE-WS14** | Independent assurance: contract tests, cross-module end-to-end workflows, financial balancing/idempotency tests, RLS context isolation tests, security/privacy audit, concurrency verification, release gates. (Agents: G1 QA Lead, G2 Security Reviewer, G3 Integration Reviewer). |

### 2.3 Phased Execution Waves
The program enforces strict separation between **specification readiness** and **implementation readiness**:
1. **Wave 0 (Coordination & G1 Preparation)**: Agent 00 establishes control registers, dependency trees, and contract indices. Groups A–F work concurrently on detailed specifications and contract proposals. Group G prepares the master test strategy.
2. **Wave 1 (Foundation Implementation + Domain Specification)**: Upon G1 approval of Group A's specifications, Group A implements BE-WS01 foundation and shared infrastructure in the codebase. Simultaneously, Groups B, C, D, E, and F prepare detailed domain specifications, database mappings, and test cases against Group A's published contracts.
3. **Wave 2 (Parallel Domain Implementation)**: Domain groups begin implementation as their upstream dependencies stabilize:
   * Group B proceeds once Group A contracts are accepted.
   * Groups C and D proceed once Group A, Group B, and Group E contracts are stable.
   * Group E proceeds with payment/ledger engine implementation (commercial tariffs remaining gated).
   * Group F proceeds with administrative, notification, and privacy workflows once event/identity contracts are stable.
4. **Wave 3 (Integrated Verification & Hardening)**: Agent 00 coordinates integration merges. Group G executes independent integration, concurrency, financial zero-sum, and negative authorization tests. Frontend handoff occurs under G5/G6.

---

## 3. Group A Workstream Scope

Group A consolidates **BE-WS01** and the foundational infrastructure components of **BE-WS13**:

### 3.1 BE-WS01: Backend Foundation & Architecture
* **Repository Architecture & Layout**: Clean modular monolith directory structure (`backend/app/...`), enforcing module boundaries, strict separation of concerns (routers, schemas, services, repositories), and clean separation between application code and database migration history.
* **FastAPI Lifespan & Lifecycle**: Application factory pattern (`create_app`), async lifespan management (`@asynccontextmanager`), graceful startup and shutdown, connection pool pre-warming, background worker lifecycle orchestration, and signal handling.
* **Database Integration & Transactions**: Seamless integration with the existing `psychhub_db` package; SQLAlchemy 2.x session lifecycle; synchronous vs. asynchronous execution policy; strict transaction boundaries (`transaction_context`); savepoint support (`begin_nested()`); PostgreSQL Row-Level Security (RLS) context propagation via `set_config`; connection checkout/checkin lifecycle listeners preventing pool poisoning and context leakage.
* **Configuration & Environment**: Multi-environment configuration management (Development, Testing, Staging, Production) driven by Pydantic Settings v2; `.env.example` baseline; strict environment variable validation; secrets redaction in logs; secure default configurations.
* **API Standards & Conventions**: Unified REST API standards (`/api/v1`); JSON response envelopes; RFC 7807 problem details error envelopes; standard pagination (`page`, `page_size`, `total`, `total_pages`), filtering, and sorting parameters; request correlation IDs (`X-Correlation-ID`, `X-Request-ID`); serialization guidelines.
* **Dependency Injection (DI)**: FastAPI dependency tree supplying database sessions (`get_db`, `get_rls_db`), authenticated principals, permissions checkers, storage clients, and configuration instances across all domain modules.
* **Shared Security Foundation**: Default-deny security architecture; CORS middleware; trusted hosts middleware; security headers (HSTS, CSP, X-Frame-Options, X-Content-Type-Options); rate limiting dependency interfaces; sensitive data redaction filter.

### 3.2 Foundation Responsibilities from BE-WS13
BE-WS13 is explicitly partitioned between Group A (infrastructure foundation) and Group F (operational domain capabilities):
* **Group A Foundation Ownership**:
  1. *Background Job Engine & Interface*: Generic async background job execution interface, task decorator, retry policy, idempotency key tracking, dead-letter recording, and queue technology evaluation.
  2. *Cloudflare R2 Storage Abstraction*: Provider-independent storage interface (`IStorageProvider`), S3-compatible R2 adapter, presigned upload/download URL generation, private bucket policies, MIME type validation, file size limits, ownership attribution.
  3. *Logging & Observability*: Structured JSON logging (`structlog` / standard library logging with JSON formatter), request tracing, correlation ID injection middleware, health check endpoints (`/health/live`, `/health/ready`), and Prometheus/OpenTelemetry metrics hooks.
  4. *Shared Event Envelopes*: Canonical schemas for Audit Event Envelope and Domain Event Envelope.
* **Group F Operational Domain Ownership**: Notification catalogue, email/SMS template management, recipient preferences, delivery tracking, Brevo/AfricasTalking adapter implementations, data subject request (DSR) workflows, and legal hold orchestration.

---

## 4. Specialist Agent Roster & Responsibility Matrix

Group A operates as a coordinated multi-specialist team under the leadership of Agent A00:

```
                  +----------------------------------------------+
                  |  Agent 00: Chief Backend Architect (Lead)     |
                  +----------------------------------------------+
                                         |
                                         v
                  +----------------------------------------------+
                  |  Agent A00: Group Lead / Foundation Architect|
                  +----------------------------------------------+
                                         |
         +---------------+---------------+---------------+---------------+
         |               |               |               |               |
         v               v               v               v               v
    +---------+     +---------+     +---------+     +---------+     +---------+
    |Agent A01|     |Agent A02|     |Agent A03|     |Agent A04|     |Agent A05|
    +---------+     +---------+     +---------+     +---------+     +---------+
    Repo Layout     DB Session      API Std &       Cloudflare      Logging,  
    & FastAPI       & RLS Context   Config DI       R2 Storage      Obs & Jobs
         |                                                               |
         +-------------------------------+-------------------------------+
                                         |
                                         v
                  +----------------------------------------------+
                  |  Agent A06: Security & Independent Tech QA   |
                  +----------------------------------------------+
```

| Agent ID | Specialization Role | Core Focus & Specific Responsibilities | Primary Deliverables Owned |
| :--- | :--- | :--- | :--- |
| **Agent A00** | **Group Lead / Foundation Architect** | Overall technical coordination for Group A; modular monolith architectural integrity; definition of boundaries and interfaces; cross-group alignment with Agents B00–F00 and Agent 00; G1 consolidation and sign-off. | Overall Group A Package, Implementation Task Breakdown, Acceptance Criteria. |
| **Agent A01** | **Repository Structure & FastAPI Lifecycle** | Directory tree design, modular monolith layout, package initialization, FastAPI application factory, lifespan event managers, route mounting, API versioning (`/api/v1`), exception handler mounting. | Backend Repository Architecture Diagram, FastAPI Application Lifecycle Diagram, BE-WS01 Core Lifecycle Spec. |
| **Agent A02** | **Database Integration & Transaction Architecture** | Integration with `psychhub_db`, SQLAlchemy 2.x SessionLocal bindings, QueuePool configuration, transaction context managers (`transaction_context`), nested savepoints, PostgreSQL RLS GUC propagation (`app.current_user_id`, `app.current_role`), connection pool checkin sanitization listeners (`RESET ALL`). | Database Integration Architecture Diagram, Database Session & Transaction Access Contract. |
| **Agent A03** | **API Standards, Configuration & Dependency Injection** | Standardized REST response structures, pagination/filtering/sorting standards, RFC 7807 error envelopes, Pydantic Settings v2 architecture, `.env.example` definition, environment matrix, FastAPI dependency injection graph. | API & Dependency Architecture, Configuration & Environment Matrix, API Errors/Conventions Contract, Config Access Contract. |
| **Agent A04** | **Storage Architecture & Cloudflare R2** | Provider-independent storage interface, S3-compatible R2 adapter, presigned upload/download URL generation, private object access policies, metadata references in PostgreSQL, file size/MIME validation, retention/deletion hooks. | Storage Abstraction Architecture Diagram, Storage Provider Contract. |
| **Agent A05** | **Logging, Observability & Background Processing** | Structured JSON logging, correlation ID middleware, `/health/live` & `/health/ready` probes, background job abstraction, queue technology trade-off evaluation (ARQ / Celery / Redis Streams / PostgreSQL LISTEN-NOTIFY), retry/idempotency design. | Background Processing Recommendation, Audit Event Envelope Contract, Domain Event Envelope Contract, Background Job Interface Contract. |
| **Agent A06** | **Security Foundation & Independent Technical Review** | CORS, security headers, rate-limiting dependency interfaces, default-deny security posture, sensitive data redaction, authentication/authorization DI stubs, independent architectural review of all 14 deliverables against Phase 1–5 baselines. | Security Foundation Specification, Authenticated Principal & Authorization Dependency Contract, Risk & Decision Register, Independent Review Report. |

---

## 5. Architectural Boundaries, Invariants & Constraints

Group A is bound by rigid architectural invariants established across Phases 1–5 and reaffirmed in the Phase 6 Execution Strategy:

### 5.1 Architecture Paradigm: Strict Modular Monolith
* **No Microservices**: The entire backend is designed and deployed as a single, cohesive Python FastAPI service. Distributing domains into microservices, independent network services, or separate repositories is strictly forbidden.
* **Internal Module Isolation**: Inside `backend/app/modules/`, each domain (identity, professionals, marketplace, learning, engagements, bookings, payments, finance, administration, communication) maintains its own routers, schemas, services, and repositories. Cross-module communication occurs via in-process service interfaces or domain events, never direct cross-boundary database mutations.

### 5.2 Read-Only Specification Mandate (Wave 1 Gate)
* **Zero Feature Implementation in Wave 1**: Group A is chartered exclusively for specification, interface definition, contract publishing, and readiness analysis.
* **No Workspace Code Modification**: No application code, test execution against application targets, or repository schema modifications may be performed during this survey and specification phase.

### 5.3 Database Foundation Integrity
* **Authoritative Package**: The existing `psychhub_db` package located in `database/` is the single source of truth for SQLAlchemy 2.x declarative models and Alembic migrations.
* **No Model Duplication**: Backend engineers must never re-declare ORM models inside `backend/app/` or create a second Alembic migration timeline. The backend installs and consumes `psychhub_db` as an internal dependency (`from psychhub_db.models...`, `from psychhub_db.core...`).
* **Protected Alembic History**: Schema alterations require an explicit, separately approved Phase 5 database engineering release process. Backend Wave 1 has zero authority to alter database tables, constraints, or migrations.

### 5.4 Binary Storage Offloading vs. Relational Metadata
* **PostgreSQL Stores Metadata Only**: PostgreSQL strictly holds relational records, object UUIDs, R2 object keys, MIME types, byte sizes, ownership attributions, and checksums.
* **No Binaries in PostgreSQL**: Neither file binaries nor video streams may be stored in database BYTEA columns.
* **Cloudflare R2 Bucket Privacy**: All buckets (credentials, session recordings, intake forms, safeguarding evidence) are strictly private. Direct public access is prohibited. Access is mediated exclusively through short-lived presigned URLs generated after backend authorization.

### 5.5 Environment & Secrets Hygiene
* **Zero Secret Leakage**: No API keys, credentials, database passwords, or JWT secrets may be hard-coded in specifications, architecture diagrams, or code prompts.
* **Sanitized Configurations**: `.env.example` must contain placeholder values only. Production credentials are supplied at runtime via environment variables managed by secrets management infrastructure.

---

## 6. Deep Technical Inspection of Existing Assets

### 6.1 Phase 5 Database Engineering Package (`psychhub_db`)
Direct filesystem inspection of `database/` reveals an exceptionally robust, production-ready database engineering package:
* **Package Identity**: `psychhub-db` v0.1.0 (Python >= 3.12, SQLAlchemy 2.0.30+, Alembic 1.13.0+, Psycopg 3.2.0+, Pydantic 2.0+).
* **Core Engine (`psychhub_db.core.engine`)**:
  * Implements `create_db_engine()` utilizing SQLAlchemy 2.x `QueuePool` with configurable `pool_size`, `max_overflow`, `pool_timeout`, and `pool_recycle`.
  * **Connection Sanitization Listeners**: `register_pool_listeners()` attaches hooks to pool `connect` (enforcing `SET timezone = 'UTC'; SET client_encoding = 'UTF8';`) and pool `checkin` (executing `RESET ALL; SELECT set_config('app.current_user_id', '', false), set_config('app.current_role', '', false), set_config('app.current_tenant_id', '', false);` in autocommit mode). If sanitization fails, the connection record is immediately invalidated to prevent connection pool poisoning.
* **Core Session & Transactions (`psychhub_db.core.session`)**:
  * `SessionLocal`: `sessionmaker` configured with `autoflush=False` and `expire_on_commit=False` (preserving entity attributes post-commit for API serialization).
  * `set_transaction_rls_context(session, user_id, role, tenant_id)`: Uses parameterized `set_config('app.current_user_id', :user_id, true)` with `is_local=true`, ensuring transaction-local scoping that automatically rolls back upon transaction end.
  * `transaction_context(user_id, role, tenant_id, session, read_only)`: Context manager supporting atomic transactions, nested savepoints (`begin_nested()`), read-only enforcement (`SET TRANSACTION READ ONLY;`), and automatic rollback on unhandled exceptions.
  * FastAPI Dependency Hooks: Ready-to-consume `get_db()` and `get_rls_db(user_id, role, tenant_id)` generator dependencies.
* **Row-Level Security Policies (`psychhub_db.security.apply_rls.py`)**:
  * Enforces RLS with `FORCE ROW LEVEL SECURITY` on sensitive clinical and governance tables:
    1. `safeguarding_cases` & `safeguarding_evidence`: Restrictive policy permitting access only to active assigned safeguarding officers or `super_admin`. Regular platform admins are strictly blocked.
    2. `intake_responses`: Accessible only to the submitting client, assigned active professional, or `super_admin`.
    3. `consent_records`: Accessible only to the owning user, compliance officer, or `super_admin`.
    4. `credential_documents`: Accessible only to the owning professional, verification officer, or `super_admin`.
  * All policies depend directly on session settings `current_setting('app.current_user_id', true)` and `current_setting('app.current_role', true)`.
* **Alembic Migration Baseline**:
  * Migration `031e6e8c762e_initial_schema.py` (104 KB) represents the complete, fully consolidated Phase 5 relational schema across all 7 operational domains (Identity, Professionals, Marketplace, Engagements, Bookings, Finance, Administration, Audit).

### 6.2 Inspection of `backend.env`
Inspection of `C:\Users\Ledisha\Downloads\backend.env` provides crucial operational parameters and highlights required normalization:
* **Database URL**: `postgresql+psycopg://...` configured for Psycopg 3 binary driver.
* **Legacy Artifacts Identified**:
  * `APP_NAME=Butter Me Nau API` (legacy template artifact; must be normalized to `PsychHub API` in Group A specifications).
  * Notification domains and senders contain legacy placeholder `buttermenau.com` and `alerts@buttermenau.co.ke`.
  * `STORAGE_PROVIDER=cloudinary` with Cloudinary credentials present alongside Cloudflare R2 credentials (`R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET_NAME`, `R2_PUBLIC_URL`).
* **Key Architecture Implication**:
  * Group A's `configuration_and_environment_matrix.md` must formalize the canonical environment schema for PsychHub, purging legacy template variables and elevating Cloudflare R2 as the sole approved binary object storage provider, while providing a clean, sanitized `.env.example`.

---

## 7. Comprehensive Deliverable Matrix for Group A

All 14 required deliverable files must be authored within `docs/specifications/wave1_group_a/`:

| # | Deliverable File Name | Primary Author | Scope & Contents Description |
| :---: | :--- | :--- | :--- |
| **1** | `be_ws01_detailed_engineering_specification.md` | Agent A01 / A00 | Master engineering specification for BE-WS01: repository structure, modular monolith layout, FastAPI lifecycle, database integration, configuration, API standards, storage interface, and shared application services. |
| **2** | `backend_repository_architecture_diagram.md` | Agent A01 | Comprehensive Mermaid and ASCII structural diagrams of backend codebase: directory layout, package hierarchy, module boundaries, layer interactions, and import directionality rules. |
| **3** | `fastapi_application_lifecycle_diagram.md` | Agent A01 | Sequence and state diagrams detailing FastAPI application factory, lifespan startup, engine warming, background scheduler init, request lifecycle, middleware pipeline, exception handling, and graceful shutdown. |
| **4** | `database_integration_architecture_diagram.md` | Agent A02 | Architectural diagrams detailing interaction with `psychhub_db`: QueuePool connection lifecycle, connection checkout/checkin listeners, session acquisition, `transaction_context`, savepoints, and RLS GUC propagation. |
| **5** | `storage_abstraction_architecture_diagram.md` | Agent A04 | Architectural diagrams of Cloudflare R2 abstraction: `IStorageProvider` contract, S3 client adapter, presigned upload/download sequence, client authorization checks, private bucket isolation, and PostgreSQL metadata linkage. |
| **6** | `api_and_dependency_architecture.md` | Agent A03 | Comprehensive specification of FastAPI Dependency Injection (DI) hierarchy, OpenAPI documentation standards, route registration conventions (`/api/v1`), response envelopes, pagination, sorting, filtering, and error handling. |
| **7** | `configuration_and_environment_matrix.md` | Agent A03 | Exhaustive environment matrix across Development, Testing, Staging, and Production; Pydantic Settings schema; validation rules; secrets management policy; and sanitized `.env.example`. |
| **8** | `security_foundation_specification.md` | Agent A06 | Shared platform security baseline: CORS origin policies, trusted hosts, security HTTP headers, rate-limiting dependency interfaces, default-deny access design, and sensitive data logging redaction filter. |
| **9** | `background_processing_recommendation.md` | Agent A05 | Technical evaluation of queue/worker technologies (FastAPI BackgroundTasks vs. ARQ vs. Celery vs. Redis Streams vs. PostgreSQL LISTEN-NOTIFY), documented trade-offs, architecture recommendation, retry policies, and dead-letter handling. |
| **10** | `shared_contract_catalogue.md` | Agent A00 / All | Central contract catalogue defining all 8 versioned contracts consumable by Groups B–F, complete with Pydantic schemas, TypeScript interfaces, dependency signatures, and usage guidelines. |
| **11** | `group_b_f_dependency_and_integration_guide.md` | Agent A00 | Integration handbook for domain teams (Groups B, C, D, E, F): step-by-step instructions for consuming database sessions, auth context, storage URLs, logging, error handling, and event dispatch. |
| **12** | `implementation_task_breakdown.md` | Agent A00 | Granular, phased work breakdown structure (WBS) for implementing BE-WS01 in Wave 1: task definitions, file ownership, estimated effort, dependencies, and PR sequencing. |
| **13** | `risk_and_decision_register.md` | Agent A06 / A00 | Comprehensive register of technical risks, mitigations, open product/business decisions, and explicit guardrails preventing premature assumptions in code. |
| **14** | `be_ws01_acceptance_criteria.md` | Agent A00 / A06 | Formal acceptance criteria checklist, verification procedures, automated inspection commands, and definition of done for BE-WS01 foundation sign-off. |

---

## 8. Mandatory 10-Section Submodule Specification Standard

To enforce structural consistency and auditability across all specifications, **every specification submodule** must strictly adhere to the standardized **10-Section Template**:

```markdown
### Submodule [X.Y]: [Submodule Title]

1. **Objective**: Crisp statement of the technical capability, platform service, or contract established by this submodule.
2. **Scope**: Precise boundaries of what is included and explicitly excluded (anti-scope) within this component.
3. **Architecture**: High-level design, structural patterns (e.g. factory, adapter, decorator), and integration within the modular monolith.
4. **Components**: Detailed inventory of classes, functions, modules, data models, or configuration schemas comprising the submodule.
5. **Interfaces**: Exact programmatic interfaces, method signatures, parameter types, return types, and exceptions raised.
6. **Dependencies**: Upstream and downstream module dependencies, external libraries, and required runtime capabilities.
7. **Security**: Threat model, authentication/authorization requirements, input sanitization, data protection, and least-privilege enforcement.
8. **Failure Handling**: Error detection, exception translation, retry semantics, fallback strategies, and circuit-breaking mechanisms.
9. **Testing**: Unit, integration, and mock testing strategies; test fixture requirements; edge cases; and negative test scenarios.
10. **Acceptance Criteria**: Verifiable, checklist-formatted acceptance conditions required for technical sign-off.
```

---

## 9. Shared Contract Catalogue: The 8 Versioned Contracts

The `shared_contract_catalogue.md` establishes 8 immutable, versioned contracts (`v1.0`) consumed by domain Groups B–F:

```
+----------------------------------------------------------------------------+
|                       SHARED CONTRACT CATALOGUE (v1.0)                     |
+----------------------------------------------------------------------------+
| 1. Database Session & Transaction Contract (`IDatabaseContext`)            |
| 2. Authenticated Principal & Authorization Contract (`IAuthContext`)       |
| 3. API Errors & Response Conventions Contract (`IApiResponseEnvelope`)     |
| 4. Cloudflare R2 Storage Provider Contract (`IStorageProvider`)            |
| 5. Audit Event Envelope Contract (`IAuditEventEnvelope`)                   |
| 6. Domain Event Envelope Contract (`IDomainEventEnvelope`)                 |
| 7. Background Job Interface Contract (`IBackgroundJobEngine`)              |
| 8. Configuration Access Contract (`IAppConfiguration`)                     |
+----------------------------------------------------------------------------+
```

### Contract 1: Database Session & Transaction Access Contract (`v1.0`)
* **Interface Signature**:
  ```python
  def get_db() -> Generator[Session, None, None]: ...
  def get_rls_db(principal: AuthenticatedPrincipal = Depends(...)) -> Generator[Session, None, None]: ...
  @contextmanager
  def transaction_context(
      user_id: UUID | None = None,
      role: str | None = None,
      tenant_id: UUID | None = None,
      session: Session | None = None,
      read_only: bool = False
  ) -> Generator[Session, None, None]: ...
  ```
* **Guarantees**: Automatic session closure, transaction rollback on uncaught exceptions, savepoint isolation (`begin_nested()`) for nested blocks, and zero connection pool context leakage via connection checkin sanitizers.

### Contract 2: Authenticated Principal & Authorization Contract (`v1.0`)
* **Data Schema**:
  ```python
  class AuthenticatedPrincipal(BaseModel):
      user_id: UUID
      email: str
      status: AccountStatus  # active, pending_verification, suspended, deactivated
      roles: list[str]       # client, professional, safeguarding_officer, admin, super_admin
      is_verified_professional: bool
      session_id: UUID
      correlation_id: str
  ```
* **Dependency Hooks**: `get_current_user`, `require_authenticated_user`, `require_role(role_name)`, `require_permission(permission_node)`, `require_verified_professional`.

### Contract 3: API Errors & Response Conventions Contract (`v1.0`)
* **Success Envelope**:
  ```python
  class ApiResponse(BaseModel, Generic[T]):
      success: bool = True
      data: T
      meta: dict[str, Any] | None = None
      correlation_id: str
  ```
* **Pagination Envelope**:
  ```python
  class PaginatedResponse(ApiResponse[list[T]]):
      pagination: PaginationMetadata  # page, page_size, total_items, total_pages, has_next, has_prev
  ```
* **Error Envelope (RFC 7807 Compliant)**:
  ```python
  class ApiErrorEnvelope(BaseModel):
      success: bool = False
      error: ErrorDetails  # code, message, details, validation_errors
      correlation_id: str
      timestamp: datetime
  ```

### Contract 4: Cloudflare R2 Storage Provider Contract (`v1.0`)
* **Interface Signature**:
  ```python
  class IStorageProvider(ABC):
      @abstractmethod
      async def generate_presigned_upload_url(
          self, bucket_category: BucketCategory, object_key: str, content_type: str, max_bytes: int, expires_in_seconds: int = 900
      ) -> PresignedUploadResponse: ...

      @abstractmethod
      async def generate_presigned_download_url(
          self, bucket_category: BucketCategory, object_key: str, expires_in_seconds: int = 300
      ) -> str: ...

      @abstractmethod
      async def get_object_metadata(self, bucket_category: BucketCategory, object_key: str) -> ObjectMetadata: ...

      @abstractmethod
      async def delete_object(self, bucket_category: BucketCategory, object_key: str) -> bool: ...
  ```
* **Storage Rules**: PostgreSQL retains `storage_key`, `bucket`, `content_type`, `file_size_bytes`, `sha256_checksum`, and `created_at`. No direct public access URLs.

### Contract 5: Audit Event Envelope Contract (`v1.0`)
* **Payload Schema**:
  ```python
  class AuditEventEnvelope(BaseModel):
      event_id: UUID = Field(default_factory=uuid4)
      timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
      actor_id: UUID | None
      actor_role: str | None
      action: str  # e.g., "auth.login", "clinical.intake.view", "safeguarding.case.access"
      resource_type: str
      resource_id: str
      status: str  # SUCCESS, FAILURE, DENIED
      ip_address: str | None
      user_agent: str | None
      correlation_id: str
      metadata: dict[str, Any] = Field(default_factory=dict)
      sensitive_data_accessed: bool = False
  ```

### Contract 6: Domain Event Envelope Contract (`v1.0`)
* **Payload Schema**:
  ```python
  class DomainEventEnvelope(BaseModel, Generic[T]):
      event_id: UUID = Field(default_factory=uuid4)
      event_type: str  # e.g., "payment.completed", "booking.confirmed", "programme.published"
      version: str = "1.0"
      producer: str    # e.g., "payments-service", "booking-engine"
      occurred_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
      correlation_id: str
      causation_id: str | None
      data: T
  ```

### Contract 7: Background Job Interface Contract (`v1.0`)
* **Interface Signature**:
  ```python
  class IBackgroundJobEngine(ABC):
      @abstractmethod
      async def enqueue(
          self, job_name: str, payload: dict[str, Any], queue_name: str = "default",
          delay_seconds: int = 0, idempotency_key: str | None = None, max_retries: int = 3
      ) -> str: ...
  ```
* **Guarantees**: Idempotency key deduplication, exponential backoff retry scheduling, dead-letter recording on exhaustion, and structured execution logs.

### Contract 8: Configuration Access Contract (`v1.0`)
* **Interface Signature**:
  ```python
  def get_settings() -> AppSettings: ...
  ```
* **Guarantees**: Immutable, validated configuration cached as a singleton, with environment-variable precedence and secrets masking (`repr=False`).

---

## 10. Cross-Group Dependency & Integration Topology

Group A's deliverables form the foundational layer supporting all subsequent domain workstreams:

```
                                +-------------------+
                                |   GROUP A SPECS   |
                                +-------------------+
                                          |
          +---------------+---------------+---------------+---------------+
          |               |               |               |               |
          v               v               v               v               v
    +-----------+   +-----------+   +-----------+   +-----------+   +-----------+
    |  GROUP B  |   |  GROUP C  |   |  GROUP D  |   |  GROUP E  |   |  GROUP F  |
    |  Identity |   |Marketplace|   |Engagement |   | Payments  |   |Admin & Ops|
    +-----------+   +-----------+   +-----------+   +-----------+   +-----------+
    Consumed:       Consumed:       Consumed:       Consumed:       Consumed:
    - DB Session    - Storage R2    - DB Session    - DB Session    - Audit Env
    - Auth Principal- API Envelope  - Storage R2    - Transactions  - Events
    - Config        - DB Session    - API Envelope  - API Envelope  - Logging
    - Security      - Auth DI       - Auth DI       - Idempotency   - Background
```

1. **Group B (Identity & Professional Domain)**:
   * Consumes: Database session dependencies, configuration settings (password hashing parameters, session cookie configs), security middlewares (CORS, rate limiting), storage provider (professional credential upload), and API error envelopes.
2. **Group C (Marketplace & Learning)**:
   * Consumes: Storage provider (programme resources and PDF attachments upload/download), API response/pagination envelopes, database session dependency, and authenticated principal dependency.
3. **Group D (Engagement, Booking & Sessions)**:
   * Consumes: Database transaction context (critical for GiST slot reservation concurrency), storage provider (intake attachments, Jibri session recordings), API error standards, and audit event dispatch.
4. **Group E (Payments & Finance)**:
   * Consumes: Strict database transaction context (`transaction_context` with nested savepoints for double-entry ledger balancing), API response conventions, background job enqueueing (payout processing, receipt generation), and correlation ID propagation.
5. **Group F (Administration & Operational Shared Services)**:
   * Consumes: Audit event envelope, domain event envelope, background worker engine, structured logging, health check endpoints, and database RLS context propagation (mandatory for isolated safeguarding access).

---

## 11. Review & Verification Gates

The specification package is subject to two formal quality gates before implementation is unlocked:

### 11.1 Agent A06 Independent Technical & Security Review
Agent A06 (Security Foundation & Independent Technical Reviewer) serves as an internal, autonomous verification barrier within Group A:
* **Independence**: Agent A06 does not author the primary repository or lifecycle specifications, ensuring an unbiased technical assessment.
* **Verification Checklist**:
  1. *Baseline Compliance*: Verifies 100% adherence to Phase 1–5 approved specifications and Phase 6 Master Plan.
  2. *Security Architecture*: Validates default-deny authorization, zero trust credential policies, RLS GUC propagation safety, and sensitive data logging redaction.
  3. *Structural Completeness*: Verifies all 14 deliverable files exist, contain zero placeholder/TODO stubs, and every submodule implements the mandatory 10 sections.
  4. *Contract Consistency*: Validates that all 8 versioned contracts define strict Pydantic schemas, explicit dependencies, and failure handling.
* **Output**: Issues a formal `Agent A06 Independent Architectural Review Report` included in the submission package.

### 11.2 Agent 00 G1 Consolidation Review
Agent 00 (Backend Lead / Chief Architect) conducts the final program-level gate review:
* **Scope**: Evaluates Group A's completed specification package alongside preliminary specifications from Groups B–F.
* **Consolidation Criteria**: Confirms cross-group contract harmony, validates that no group duplicated database models or Alembic scripts, and ensures all open commercial/clinical decisions are properly isolated behind configuration flags.
* **Exit Gate (G1 -> Wave 1 Implementation Authorization)**: Agent 00 formally signs off on G1, granting permission for Group A to commence implementation of BE-WS01 code in the repository.

---

## 12. Risk, Decision & Guardrails Register

To prevent premature assumptions and architectural drift, Group A maintains an active register of critical guardrails:

| Risk / Decision ID | Category | Description | Severity | Strategic Mitigation / Architectural Guardrail |
| :---: | :--- | :--- | :---: | :--- |
| **R-01** | Architecture | Microservices drift or premature service splitting. | High | Enforce strict Python FastAPI modular monolith boundaries within a single deployable repository. |
| **R-02** | Database | Duplication of SQLAlchemy models or Alembic migration history in backend app. | Critical | Enforce read-only consumption of `psychhub_db`. Ban backend model definitions and secondary migration folders. |
| **R-03** | Security | PostgreSQL connection pool poisoning or RLS context leakage across pooled requests. | Critical | Enforce `psychhub_db` pool checkin listeners (`RESET ALL; SELECT set_config(...)`) and transaction-local scoping (`is_local=true`). |
| **R-04** | Security | Binary exposure or storage of clinical/safeguarding evidence in public storage. | Critical | Mandate private Cloudflare R2 buckets exclusively. Storage URLs must be short-lived presigned URLs generated post-authorization. |
| **R-05** | Configuration | Secret exposure in repository code, diagrams, or logs. | High | Enforce Pydantic Settings secret masking (`repr=False`), sanitized `.env.example`, and structured logging redaction filters. |
| **R-06** | Policy | Embedding disputed commercial tariffs or age boundaries as hard-coded logic. | High | Isolate unapproved commercial policies (KES 1,000 monthly, 10% commission) and age limits behind runtime configuration and decision gates. |
| **R-07** | Integration | Contract drift breaking downstream domain teams (Groups B–F). | High | Freeze all 8 shared contracts at `v1.0`. Any schema modification requires explicit Agent 00 architectural review and version bump. |

---

## 13. Next Steps & Execution Sequence

1. **Deliver Handoff Report**: Deliver `handoff.md` summarizing survey findings, evidence chains, and verification methods to the caller.
2. **Notify Orchestrator**: Dispatch notification to `d42371bd-fe28-4675-bf9e-29e8409ed7f7` confirming survey completion.
3. **Specification Drafting**: Transition Group A specialist agents (A00–A06) into authoring the 14 deliverable files in `docs/specifications/wave1_group_a/` adhering strictly to the surveyed architecture and 10-section submodule standard.
