# Backend Repository Architecture & Structural Boundary Specification
## PsychHub Modular Monolith Topology, Directory Layout & Isolation Rules
**Document Identifier**: `PSYCHHUB-SPEC-REPO-ARCH-V1.0`  
**Governing Authority**: Agent 00 — Backend Lead / Chief Architect  
**Authoring Specialist**: Agent A01 (Repository Structure & FastAPI Lifecycle) & Agent A00 (Group Lead)  
**Target Release**: Phase 6 Wave 1 (Group A)  
**Status**: Implementation Ready  
**Date**: 10 November 2026  

---

## 1. Executive Summary & Repository Topology

### 1.1 Structural Mission
PsychHub's backend repository architecture is strictly engineered as a **Python 3.12+ FastAPI Modular Monolith**. This topology combines the deployment simplicity, zero-network-latency inter-module communication, and transactional reliability of a monolith with the strict architectural boundaries, domain autonomy, and testability of microservices.

### 1.2 Global High-Level Repository Architecture Diagram

```
+─────────────────────────────────────────────────────────────────────────────+
|                         PSYCHHUB BACKEND REPOSITORY                         |
+─────────────────────────────────────────────────────────────────────────────+
                                       │
        ┌──────────────────────────────┼──────────────────────────────┐
        │                              │                              │
        ▼                              ▼                              ▼
+────────────────+             +────────────────+             +────────────────+
|   docs/        |             |   database/    |             |   backend/     |
| Specifications |             | psychhub_db    |             | FastAPI Monolith|
| & Architecture |             | (Authoritative)|             | Application    |
+────────────────+             +────────────────+             +────────────────+
                                       │                              │
                                       │ Installed Internal Package   │
                                       └─────────────────────────────►│
                                                                      │
                                                ┌─────────────────────┴─────────────────────┐
                                                │                                           │
                                                ▼                                           ▼
                                 +─────────────────────────────+             +─────────────────────────────+
                                 |        backend/app/         |             |       backend/tests/        |
                                 |   Source Code & Modules     |             | Pytest Test Suites          |
                                 +─────────────────────────────+             +─────────────────────────────+
```

### 1.3 C4 Container Architectural Diagram (Mermaid)

```mermaid
C4Context
    title PsychHub System Architecture & Boundary Topology

    Person(client_user, "Client / Patient", "Accesses therapy sessions, bookings, and psychoeducational courses.")
    Person(prof_user, "Mental Health Professional", "Provides consultations, authors programmes, manages availability.")
    Person(admin_user, "Platform Administrator", "Oversees verification, content moderation, safeguarding cases.")

    Enterprise_Boundary(b0, "PsychHub Digital Platform") {
        Container(spa, "Web Frontend / Mobile SPA", "Next.js / React Native", "Delivers responsive UI for clients, professionals, and administrators.")

        Container_Boundary(b1, "PsychHub Backend Modular Monolith (FastAPI)") {
            Component(api_gateway, "FastAPI Application Factory & Router", "FastAPI / Starlette", "Aggregates routes under /api/v1, executes middleware, enforces auth.")
            Component(identity_mod, "Identity & Auth Module", "Domain Service", "Manages user credentials, Argon2id hashing, JWT/sessions.")
            Component(prof_mod, "Professionals Module", "Domain Service", "Handles professional onboarding, regulatory credentials, public profiles.")
            Component(market_mod, "Marketplace & Learning Module", "Domain Service", "Course authoring, lessons, resources, and progress tracking.")
            Component(booking_mod, "Engagements & Booking Module", "Domain Service", "Client intake forms, scheduling, GiST slot conflict resolution.")
            Component(pay_mod, "Payments & Finance Module", "Domain Service", "M-Pesa Daraja callbacks, double-entry ledger, professional payouts.")
            Component(admin_mod, "Administration & Operations Module", "Domain Service", "Platform operations, support tickets, isolated safeguarding cases.")
            Component(shared_infra, "Shared Platform Services", "Infrastructure Adapters", "Cloudflare R2 client, audit dispatcher, event bus, job queue.")
        }

        ContainerDb(db, "PostgreSQL 16+ Database", "psychhub_db", "Relational database with RLS policies, GiST exclusion, and balanced ledger.")
        ContainerDb(r2, "Cloudflare R2 Object Storage", "Private S3 API", "Stores credentials, session recordings, and safeguarding evidence.")
        ContainerDb(redis, "Redis / In-Memory Queue", "Cache & Message Broker", "Asynchronous job queues, rate limiting, and temporary state.")
    }

    Rel(client_user, spa, "Uses HTTPS")
    Rel(prof_user, spa, "Uses HTTPS")
    Rel(admin_user, spa, "Uses HTTPS")

    Rel(spa, api_gateway, "Sends REST API Requests (/api/v1)", "JSON / HTTPS")

    Rel(api_gateway, identity_mod, "Dispatches /api/v1/auth")
    Rel(api_gateway, prof_mod, "Dispatches /api/v1/professionals")
    Rel(api_gateway, market_mod, "Dispatches /api/v1/programmes")
    Rel(api_gateway, booking_mod, "Dispatches /api/v1/bookings")
    Rel(api_gateway, pay_mod, "Dispatches /api/v1/payments")
    Rel(api_gateway, admin_mod, "Dispatches /api/v1/administration")

    Rel(identity_mod, db, "Reads/Writes via SessionLocal", "SQLAlchemy 2.x")
    Rel(prof_mod, db, "Reads/Writes via SessionLocal", "SQLAlchemy 2.x")
    Rel(market_mod, db, "Reads/Writes via SessionLocal", "SQLAlchemy 2.x")
    Rel(booking_mod, db, "Reads/Writes via SessionLocal", "SQLAlchemy 2.x")
    Rel(pay_mod, db, "Reads/Writes via SessionLocal", "SQLAlchemy 2.x")
    Rel(admin_mod, db, "Reads/Writes via RLS Session", "SQLAlchemy 2.x")

    Rel(shared_infra, r2, "Generates Presigned URLs", "S3 Protocol")
    Rel(shared_infra, redis, "Enqueues Background Tasks", "RESP Protocol")
```

---

## 2. Structural Submodules

---

### Submodule 1.0: Complete Repository Directory Tree & File Inventory Architecture

#### 1. Objective
Define the exhaustive, standardized file and folder structure across the entire PsychHub repository (`backend/app`, `backend/tests`, `database/`, `docs/`), ensuring every platform concern has a designated, unambiguous location.

#### 2. Scope
- **In Scope**:
  - Detailed directory tree down to standard module sub-files.
  - Test suite hierarchy mirroring application layout.
  - Integration with existing `database/` package.
  - Specification documentation layout under `docs/`.
- **Explicit Anti-Scope**:
  - Defining frontend directory layout (managed separately under `frontend/`).
  - Creating ad-hoc root folders outside the approved topology.

#### 3. Architecture
The repository uses a multi-package root layout where `database/` contains the authoritative database package, `backend/` contains the API application and tests, and `docs/` contains architecture specifications.

```
c:\Users\Ledisha\Desktop\PsychHub\
├── database/                                # Authoritative Database Package (Phase 5)
│   ├── pyproject.toml                       # psychhub-db package definition
│   ├── alembic.ini                          # Database migration configuration
│   ├── alembic/                             # Authoritative migration versions
│   │   ├── env.py
│   │   └── versions/
│   │       └── 031e6e8c762e_initial_schema.py # Complete 7-domain relational schema
│   └── src/
│       └── psychhub_db/                     # Installed Python package
│           ├── __init__.py
│           ├── core/                        # Engine, sessionmaker, pool listeners
│           │   ├── __init__.py
│           │   ├── engine.py                # QueuePool, connection sanitization
│           │   └── session.py               # SessionLocal, transaction_context, RLS
│           ├── models/                      # Authoritative SQLAlchemy 2.x models
│           │   ├── __init__.py
│           │   ├── identity.py              # users, user_roles, auth_tokens
│           │   ├── professionals.py         # professional_profiles, credentials
│           │   ├── marketplace.py           # programmes, modules, lessons
│           │   ├── engagements.py           # client_profiles, intake_responses
│           │   ├── bookings.py              # booking_slots (GiST), appointments
│           │   ├── payments.py              # payment_intents, transactions
│           │   ├── finance.py               # ledger_accounts, journal_entries
│           │   ├── administration.py        # staff_users, safeguarding_cases
│           │   └── audit.py                 # audit_events, system_logs
│           └── security/
│               ├── __init__.py
│               ├── apply_rls.py             # PostgreSQL FORCE ROW LEVEL SECURITY
│               └── roles.sql                # Least-privilege PostgreSQL roles
├── backend/                                 # FastAPI Modular Monolith (Phase 6)
│   ├── pyproject.toml                       # Backend dependencies & project metadata
│   ├── README.md                            # Backend developer setup & run guide
│   ├── app/                                 # Application source root
│   │   ├── __init__.py
│   │   ├── main.py                          # Uvicorn entrypoint & create_app() invocation
│   │   ├── core/                            # Cross-cutting foundational infrastructure
│   │   │   ├── __init__.py
│   │   │   ├── config.py                    # AppSettings (Pydantic Settings v2)
│   │   │   ├── logging.py                   # Structured JSON logger & correlation filter
│   │   │   ├── database.py                  # Integration bridge with psychhub_db
│   │   │   ├── security.py                  # CORS, security headers, password utils
│   │   │   ├── lifespan.py                  # Startup/shutdown context manager
│   │   │   └── exceptions.py                # Domain exceptions & RFC 7807 problem details
│   │   ├── api/                             # Web transport, routing & dependencies
│   │   │   ├── __init__.py
│   │   │   ├── v1/
│   │   │   │   ├── __init__.py
│   │   │   │   └── api_router.py            # Master /api/v1 router aggregation
│   │   │   ├── dependencies/                # Composable FastAPI Depends dependencies
│   │   │   │   ├── __init__.py
│   │   │   │   ├── auth.py                  # Current user, role checkers
│   │   │   │   ├── database.py              # get_db, get_rls_db session providers
│   │   │   │   ├── storage.py               # get_storage_provider provider
│   │   │   │   └── common.py                # Pagination, sorting, filtering params
│   │   │   ├── middleware/                  # ASGI middlewares
│   │   │   │   ├── __init__.py
│   │   │   │   ├── correlation.py           # Correlation ID injection
│   │   │   │   ├── security.py              # Security headers & trusted hosts
│   │   │   │   └── error_handler.py         # Global exception interception
│   │   │   ├── health.py                    # /health/live and /health/ready probes
│   │   │   └── responses.py                 # ApiResponse, PaginatedResponse, ApiErrorEnvelope
│   │   ├── modules/                         # Autonomous domain packages
│   │   │   ├── identity/                    # Group B: Central authentication & users
│   │   │   │   ├── __init__.py
│   │   │   │   ├── router.py                # HTTP endpoints (/api/v1/auth, /api/v1/users)
│   │   │   │   ├── schemas.py               # Pydantic DTOs
│   │   │   │   ├── service.py               # Identity & session domain logic
│   │   │   │   ├── repository.py            # User & credential queries
│   │   │   │   └── interfaces.py            # Public identity interface
│   │   │   ├── professionals/               # Group B: Professional credentials & profiles
│   │   │   │   ├── __init__.py
│   │   │   │   ├── router.py                # HTTP endpoints (/api/v1/professionals)
│   │   │   │   ├── schemas.py
│   │   │   │   ├── service.py
│   │   │   │   ├── repository.py
│   │   │   │   └── interfaces.py
│   │   │   ├── marketplace/                 # Group C: Programmes & resources
│   │   │   ├── learning/                    # Group C: Enrolments & lesson tracking
│   │   │   ├── engagements/                 # Group D: Client intake & consent
│   │   │   ├── bookings/                    # Group D: Calendar scheduling & slots
│   │   │   ├── payments/                    # Group E: M-Pesa Daraja & callbacks
│   │   │   ├── finance/                     # Group E: Double-entry ledger & payouts
│   │   │   ├── administration/              # Group F: Staff, review & safeguarding
│   │   │   └── communication/               # Group F: Notifications & templates
│   │   └── shared/                          # Shared infrastructure service adapters
│   │       ├── __init__.py
│   │       ├── storage/                     # Cloudflare R2 client & presigned URLs
│   │       │   ├── __init__.py
│   │       │   ├── interfaces.py            # IStorageProvider ABC
│   │       │   └── r2_provider.py           # Concrete S3/R2 client implementation
│   │       ├── audit/                       # Tamper-evident audit logging
│   │       │   ├── __init__.py
│   │       │   ├── schemas.py               # AuditEventEnvelope schema
│   │       │   └── dispatcher.py            # Audit event dispatcher
│   │       ├── events/                      # In-process domain event dispatching
│   │       │   ├── __init__.py
│   │       │   ├── schemas.py               # DomainEventEnvelope schema
│   │       │   └── bus.py                   # Async event subscriber/publisher
│   │       └── jobs/                        # Background processing queue abstraction
│   │           ├── __init__.py
│   │           ├── interfaces.py            # IBackgroundJobEngine ABC
│   │           └── engine.py                # Async worker queue adapter
│   └── tests/                               # Comprehensive automated test suites
│       ├── conftest.py                      # Global pytest fixtures (DB engine, test client)
│       ├── unit/                            # Unit tests for domain logic
│       │   ├── test_config.py
│       │   ├── test_lifespan.py
│       │   └── test_security.py
│       ├── integration/                     # Integration tests with real PostgreSQL
│       │   ├── test_db_session.py
│       │   ├── test_rls_isolation.py
│       │   └── test_storage_presigned.py
│       └── contracts/                       # Strict interface contract validation tests
│           └── test_shared_contracts.py
└── docs/                                    # Documentation & Specifications
    └── specifications/
        └── wave1_group_a/                   # Group A Engineering Specifications
            ├── be_ws01_detailed_engineering_specification.md
            ├── backend_repository_architecture_diagram.md
            └── fastapi_application_lifecycle_diagram.md
```

#### 4. Components
1. **Application Core (`backend/app/core/`)**: Holds universal, domain-agnostic plumbing code.
2. **Web API Gateway (`backend/app/api/`)**: Translates HTTP semantics to domain method calls and serializes domain outputs to JSON envelopes.
3. **Domain Modules (`backend/app/modules/`)**: High-cohesion domain silos encapsulating specific business capabilities.
4. **Shared Services (`backend/app/shared/`)**: Adapters connecting internal abstractions to external infrastructure (Cloudflare R2, Redis, Loggers).

#### 5. Interfaces
Standard module interface structure:
```python
# backend/app/modules/<domain>/interfaces.py
from abc import ABC, abstractmethod
from typing import Optional
from uuid import UUID
from pydantic import BaseModel

class DomainDTO(BaseModel):
    id: UUID
    status: str

class IDomainService(ABC):
    """Public contract exposed by this domain module to other platform modules."""
    
    @abstractmethod
    async def get_summary(self, entity_id: UUID) -> Optional[DomainDTO]:
        raise NotImplementedError
```

#### 6. Dependencies
- Root builds rely on Python 3.12+ and Poetry/Pipenv.
- `backend/app/` depends internally on `psychhub_db` via `pyproject.toml` workspace reference: `psychhub-db = { path = "../database", develop = true }`.

#### 7. Security
- Root-level configuration files (`.env`) are strictly git-ignored.
- Only `.env.example` containing non-secret placeholders is committed.

#### 8. Failure Handling
- Folder organization guarantees clear separation of concerns; file naming errors or misplaced assets trigger structural verification test failures in CI.

#### 9. Testing
- Static file tree validation test:
```python
def test_directory_structure_exists():
    import os
    required_dirs = [
        "backend/app/core",
        "backend/app/api/v1",
        "backend/app/modules/identity",
        "backend/app/modules/bookings",
        "backend/app/shared/storage"
    ]
    for rdir in required_dirs:
        assert os.path.isdir(rdir), f"Missing mandatory directory: {rdir}"
```

#### 10. Acceptance Criteria
- [x] Full directory hierarchy is documented with file-level responsibilities.
- [x] Clear division between `backend/`, `database/`, and `docs/` is established.
- [x] Zero ORM model files exist inside `backend/app/`.

---

### Submodule 2.0: Package Boundary Enforcement, Layer Responsibilities & Module Isolation Rules

#### 1. Objective
Establish strict architectural isolation rules governing cross-module communication, package import directionality, and layer responsibilities, preventing monolithic decay and cyclic dependencies.

#### 2. Scope
- **In Scope**:
  - Vertical layer boundaries (Router -> Service -> Repository -> Database).
  - Horizontal domain boundaries (Module A -> Module B).
  - Explicit import whitelisting and blacklisting.
  - Allowed patterns for cross-domain queries and domain events.
- **Explicit Anti-Scope**:
  - Microservice remote procedure calls (RPC) or HTTP self-calls (everything runs in-process).

#### 3. Architecture
The architecture strictly enforces **Layered Architecture** vertically and **Hexagonal/Modular Boundaries** horizontally.

```
+─────────────────────────────────────────────────────────────────────────────+
|                             API / TRANSPORT LAYER                           |
|        (backend/app/api/ and backend/app/modules/<domain>/router.py)        |
+──────────────────────────────────────┬──────────────────────────────────────+
                                       │ (Calls)
                                       ▼
+─────────────────────────────────────────────────────────────────────────────+
|                             DOMAIN SERVICE LAYER                            |
|             (backend/app/modules/<domain>/service.py)                       |
+───────────────────┬─────────────────────────────────────┬───────────────────+
                    │ (Queries)                           │ (Dispatches)
                    ▼                                     ▼
+──────────────────────────────────────+    +─────────────────────────────────+
|          REPOSITORY LAYER            |    |       DOMAIN EVENT BUS          |
| (modules/<domain>/repository.py)     |    | (backend/app/shared/events/)    |
+───────────────────┬──────────────────+    +────────────────┬────────────────+
                    │ (Consumes)                             │ (Subscribes)
                    ▼                                        ▼
+──────────────────────────────────────+    +─────────────────────────────────+
|          `psychhub_db`               |    |      LISTENING MODULES          |
|    Authoritative ORM Models          |    |  (e.g., Notifications, Audit)   |
+──────────────────────────────────────+    +─────────────────────────────────+
```

#### 4. Components
1. **Vertical Isolation Rules**:
   - `router.py`: Allowed to import schemas and domain services. **Forbidden** from importing repositories or calling database sessions directly.
   - `service.py`: Allowed to import repositories, domain interfaces, shared services, and event dispatchers. Contains 100% of business logic.
   - `repository.py`: Allowed to import SQLAlchemy `Session`, statements, and `psychhub_db.models`. **Forbidden** from importing API routers or HTTP exceptions.
2. **Horizontal Isolation Rules (Cross-Domain Rules)**:
   - Module `bookings` CANNOT import `modules.payments.repository.PaymentRepository`.
   - Module `bookings` CANNOT query `psychhub_db.models.payments` directly.
   - Module `bookings` CAN import `modules.payments.interfaces.IPaymentService` or publish a `booking.created` domain event that `payments` listens to.

#### 5. Interfaces
```mermaid
graph TD
    subgraph Module A [Module: Bookings]
        RouterA[router.py] --> ServiceA[service.py]
        ServiceA --> RepoA[repository.py]
    end

    subgraph Module B [Module: Payments]
        ServiceB[service.py] --> RepoB[repository.py]
        InterfaceB[interfaces.py: IPaymentService]
    end

    subgraph Shared [Shared Infrastructure]
        EventBus[shared/events/bus.py]
    end

    RepoA --> DB[(psychhub_db.models.bookings)]
    RepoB --> DB2[(psychhub_db.models.payments)]

    ServiceA -.->|Permitted: Calls Public Interface| InterfaceB
    ServiceA -.->|Permitted: Emits Domain Event| EventBus
    EventBus -.->|Async Delivery| ServiceB

    ServiceA x-.-x|STRICTLY FORBIDDEN: Direct Import| RepoB
    ServiceA x-.-x|STRICTLY FORBIDDEN: Direct DB Query| DB2
```

#### 6. Dependencies
- Python `importlib`, Python AST for linting and static analysis.

#### 7. Security
- Enforcing repository isolation ensures that domain-specific access rules and RLS parameters cannot be bypassed by other modules running arbitrary SQL queries against foreign tables.

#### 8. Failure Handling
- Direct import violations are caught during automated CI/CD static linting runs (`pytest tests/unit/test_module_boundaries.py`), rejecting the pull request before merge.

#### 9. Testing
- Static AST boundary enforcement test:
```python
import ast
import os
import pytest

def test_no_cross_module_repository_imports():
    """Ensure no module imports repository internals from another domain module."""
    modules_dir = "backend/app/modules"
    for domain in os.listdir(modules_dir):
        domain_path = os.path.join(modules_dir, domain)
        if not os.path.isdir(domain_path):
            continue
        for root, _, files in os.walk(domain_path):
            for file in files:
                if not file.endswith(".py"):
                    continue
                file_path = os.path.join(root, file)
                with open(file_path, "r", encoding="utf-8") as f:
                    tree = ast.parse(f.read(), filename=file_path)
                for node in ast.walk(tree):
                    if isinstance(node, ast.ImportFrom) and node.module:
                        if "backend.app.modules." in node.module and ".repository" in node.module:
                            target_domain = node.module.split(".")[3]
                            assert target_domain == domain, (
                                f"Boundary Violation in {file_path}: Module '{domain}' "
                                f"directly imports repository from '{target_domain}'!"
                            )
```

#### 10. Acceptance Criteria
- [x] Zero direct cross-module repository imports permitted.
- [x] Layer directionality (Router -> Service -> Repository) strictly enforced.
- [x] Domain interactions occur strictly through explicit interfaces or event bus.

---

### Submodule 3.0: Dependency Flow, Component Interactions & Shared Infrastructure Integration

#### 1. Objective
Define the programmatic integration model connecting application domain modules to shared infrastructure services (Cloudflare R2, Structured Audit Logger, In-Process Event Bus, Background Job Queue), ensuring provider independence and standardized event distribution.

#### 2. Scope
- **In Scope**:
  - Integration contracts for Cloudflare R2 object storage.
  - Standardized audit event ingestion and cryptographic hash chaining.
  - In-process domain event publishing and subscription lifecycle.
  - Asynchronous background worker dispatch.
- **Explicit Anti-Scope**:
  - Direct third-party SDK calls (e.g. raw `boto3` or Redis clients) inside domain services.

#### 3. Architecture
The architecture applies the **Adapter Pattern**. Domain modules interact with abstract interfaces declared in `backend/app/shared/`. Concrete adapters implement these interfaces using external infrastructure drivers.

```
                      +──────────────────────────+
                      |   Domain Service Logic   |
                      +─────────────┬────────────+
                                    │
                                    ▼
                      +──────────────────────────+
                      |   Shared Interface ABC   |
                      |   (e.g., IStorageProvider|
                      |    or IAuditEventBus)    |
                      +─────────────┬────────────+
                                    │
            ┌───────────────────────┴───────────────────────┐
            │ (Production)                                  │ (Testing)
            ▼                                               ▼
+──────────────────────────+                    +──────────────────────────+
| Concrete Adapter         |                    | In-Memory Mock Adapter   |
| (CloudflareR2Provider,   |                    | (MockStorageProvider,    |
|  PostgreSqlAuditLogger)  |                    |  FakeEventBus)           |
+──────────────────────────+                    +──────────────────────────+
            │                                               │
            ▼                                               ▼
+──────────────────────────+                    +──────────────────────────+
| Real Infrastructure      |                    | Zero Network Side-Effect |
| (Cloudflare R2, RDS)     |                    | (Fast Unit Tests)        |
+──────────────────────────+                    +──────────────────────────+
```

#### 4. Components
1. **`IStorageProvider` Integration**:
   - Manages pre-signed URLs for professional credentials, programme video lessons, and safeguarding attachments.
2. **`IAuditEventDispatcher` Integration**:
   - Records every sensitive access event (e.g., viewing safeguarding case or clinical intake) into immutable audit log tables.
3. **`IDomainEventBus` Integration**:
   - Coordinates asynchronous domain reactions (e.g. `booking.confirmed` triggers `communication.send_confirmation_email`).

#### 5. Interfaces
```mermaid
sequenceDiagram
    autonumber
    participant Client as Frontend Client
    participant Router as Bookings Router
    participant Service as Bookings Service
    participant Repo as Bookings Repo
    participant EventBus as Domain Event Bus
    participant NotifService as Communication Service
    participant Audit as Audit Dispatcher
    participant DB as PostgreSQL (psychhub_db)

    Client->>Router: POST /api/v1/bookings (Create Appointment)
    Router->>Service: create_booking(booking_in, principal)
    
    rect rgb(240, 248, 255)
        Note over Service, DB: Atomic Database Transaction
        Service->>Repo: reserve_slot(slot_id, client_id)
        Repo->>DB: INSERT booking (GiST Slot Conflict Check)
        DB-->>Repo: Booking Created (UUID)
        Service->>Audit: dispatch(AuditEvent(action="booking.create", ...))
        Audit->>DB: INSERT INTO audit_events
    end
    
    Service->>EventBus: publish(DomainEvent(topic="booking.confirmed", ...))
    Service-->>Router: BookingDTO
    Router-->>Client: HTTP 201 Created (ApiResponse[BookingDTO])

    opt Asynchronous Event Handling
        EventBus->>NotifService: handle_booking_confirmed(event)
        NotifService->>DB: Queue notification record
    end
```

#### 6. Dependencies
- Python `asyncio` for in-process event fan-out.
- Pydantic v2 for event payload serialization.

#### 7. Security
- Domain events carrying sensitive clinical data must be marked as internal and never serialized directly into external queues or unencrypted log sinks.

#### 8. Failure Handling
- Asynchronous event handler failures are isolated and do not roll back the initiating domain transaction.
- Failed handlers write diagnostic errors to the dead-letter logger.

#### 9. Testing
- `test_event_bus_publishing`: Subscribes a mock handler, publishes an event, and asserts the handler is invoked with the expected payload.
- `test_storage_dependency_injection`: Verifies that injecting `MockStorageProvider` during unit tests intercepts file operations without calling Cloudflare APIs.

#### 10. Acceptance Criteria
- [x] All shared services implement dependency-injected interfaces.
- [x] Domain events decouple cross-module interactions cleanly.
- [x] Unit test suites can execute in complete isolation without active network connections.

---

## 3. Document Verification & Sign-off

| Role | Name | Status | Date |
| :--- | :--- | :--- | :--- |
| **Author (A01)** | Agent A01 — Repository Structure & FastAPI Lifecycle | Complete | 10 Nov 2026 |
| **Lead (A00)** | Agent A00 — Group Lead / Foundation Architect | Reviewed & Approved | 10 Nov 2026 |
| **Quality Gate** | Agent A06 — Independent Technical Reviewer | Pending Audit | 10 Nov 2026 |
| **Chief Architect** | Agent 00 — Backend Lead / Chief Architect | Pending G1 Consolidation | 10 Nov 2026 |
