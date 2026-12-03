# FastAPI Application Lifecycle, State & Request Pipeline Specification
## Complete Startup, Per-Request Processing & Graceful Shutdown Orchestration
**Document Identifier**: `PSYCHHUB-SPEC-LIFECYCLE-V1.0`  
**Governing Authority**: Agent 00 — Backend Lead / Chief Architect  
**Authoring Specialist**: Agent A01 (Repository Structure & FastAPI Lifecycle) & Agent A00 (Group Lead)  
**Target Release**: Phase 6 Wave 1 (Group A)  
**Status**: Implementation Ready  
**Date**: 10 November 2026  

---

## 1. Executive Summary & Global Lifecycle State Machine

### 1.1 Purpose
This specification formalizes the temporal and execution lifecycle of the PsychHub FastAPI application across its three foundational phases:
1. **Application Startup Phase**: Environment validation, database engine initialization, connection pool pre-ping, storage client binding, and readiness signal assertion.
2. **Per-Request Lifecycle Phase**: ASGI middleware pipeline traversal, correlation ID tracking, route dispatch, dependency injection resolution, transactional context execution, and response envelope serialization.
3. **Application Shutdown Phase**: Operating system signal handling (`SIGTERM`/`SIGINT`), traffic draining, worker cancellation, database connection pool disposal (`engine.dispose()`), and buffer flushing.

### 1.2 Global Lifecycle State Diagram (Mermaid)

```mermaid
stateDiagram-v2
    [*] --> Uninitialized: Container Launch (uvicorn)

    state Startup_Phase {
        Uninitialized --> Loading_Environment: Read .env & Env Vars
        Loading_Environment --> Validating_Config: Pydantic Settings Validation
        Validating_Config --> Engine_Initialization: create_db_engine()
        Engine_Initialization --> Database_PrePing: Execute SELECT 1
        Database_PrePing --> Pool_Listeners_Registered: Attach on_connect & on_checkin
        Pool_Listeners_Registered --> Services_Warming: Init R2 Client & Event Bus
        Services_Warming --> Lifespan_Entered: yield to Request Pipeline
    }

    state Serving_Traffic {
        Lifespan_Entered --> Idle: Set app.state.is_ready = True
        Idle --> Processing_Request: Incoming HTTP Request
        
        state Processing_Request {
            state "Middleware Pipeline" as MW
            state "Dependency Injection" as DI
            state "Handler & Transaction" as TX
            state "Response Serialization" as RS
            
            MW --> DI: Correlate & Authenticate
            DI --> TX: Acquire Session & RLS Context
            TX --> RS: Commit / Rollback
            RS --> MW: Build ApiResponse / RFC 7807
        }
        
        Processing_Request --> Idle: Return HTTP Response
    }

    state Shutdown_Phase {
        Serving_Traffic --> Signal_Received: Intercept SIGTERM / SIGINT
        Signal_Received --> Draining_Traffic: Set app.state.is_ready = False (503 Readiness)
        Draining_Traffic --> Awaiting_InFlight: Drain Active Requests (15s Timeout)
        Awaiting_InFlight --> Closing_Background_Workers: Stop Event Bus & Job Queues
        Closing_BackgroundWorkers --> Disposing_Database_Pool: engine.dispose()
        Disposing_Database_Pool --> Flushing_Logs: Flush Buffered JSON Telemetry
        Flushing_Logs --> Terminated: Process Exit 0
    }

    Terminated --> [*]
```

---

## 2. Lifecycle Submodules

---

### Submodule 1.0: Application Startup & Initialization Lifecycle Phase

#### 1. Objective
Establish a deterministic, fail-fast asynchronous startup sequence ensuring that the application only begins accepting HTTP traffic once all critical infrastructure dependencies (PostgreSQL connection pool, configuration invariants, Cloudflare R2 storage credentials) are verified.

#### 2. Scope
- **In Scope**:
  - Environment variable parsing and Pydantic Settings v2 instantiation.
  - Database engine creation using `psychhub_db.core.engine.create_db_engine`.
  - Database pre-ping connectivity verification (`SELECT 1`).
  - Connection pool listener registration for connection sanitization (`RESET ALL`).
  - Marking `app.state.is_ready = True`.
- **Explicit Anti-Scope**:
  - Automatically running database migrations on startup (Alembic migrations must be executed independently via deployment pipeline).
  - Pre-loading large static assets into application memory.

#### 3. Architecture
The startup lifecycle executes inside the FastAPI `@asynccontextmanager` lifespan handler prior to the `yield` statement. Any unhandled exception during this phase immediately aborts the process with a non-zero exit code, alerting the container orchestrator (e.g., Kubernetes/Docker) to prevent traffic routing to an unhealthy replica.

#### 4. Components
1. **`AppSettings` Instantiation**: Validates required configuration keys.
2. **Engine Bootstrap & Pre-ping**: Initializes SQLAlchemy `QueuePool` and verifies network roundtrip to PostgreSQL.
3. **Check-in Listener Attachment**: Enforces `RESET ALL` on connection return.
4. **Readiness Probe**: Exposes `GET /health/ready`.

#### 5. Interfaces
```mermaid
sequenceDiagram
    autonumber
    participant Orch as Container Orchestrator
    participant Uvicorn as Uvicorn Process
    participant Factory as create_app()
    participant Lifespan as app_lifespan()
    participant Config as AppSettings (Pydantic)
    participant Engine as psychhub_db Engine
    participant DB as PostgreSQL Database

    Orch->>Uvicorn: Start Process (main:app)
    Uvicorn->>Factory: Invoke create_app()
    Factory->>Config: Load and Validate Settings
    Config-->>Factory: Validated Settings Singleton
    Factory->>Lifespan: Enter Lifespan Context Manager
    
    activate Lifespan
    Lifespan->>Engine: create_db_engine(DATABASE_URL, pool_size=20)
    Engine-->>Lifespan: SQLAlchemy Engine Instance
    
    Lifespan->>Engine: connect() & execute("SELECT 1")
    Engine->>DB: Handshake & Ping Query
    DB-->>Engine: Result: 1 (OK)
    Engine-->>Lifespan: Connection Verified
    
    Lifespan->>Engine: register_pool_listeners(engine)
    Note over Engine: Attached connect (SET UTC) & checkin (RESET ALL)
    
    Lifespan->>Lifespan: app.state.is_ready = True
    Lifespan-->>Uvicorn: Lifespan yield (Startup Complete)
    deactivate Lifespan
    
    Orch->>Uvicorn: GET /health/ready
    Uvicorn-->>Orch: HTTP 200 {"status": "ready"}
```

#### 6. Dependencies
- `psychhub_db.core.engine`
- `fastapi`
- `sqlalchemy`

#### 7. Security
- Startup logs redact all database credentials, passwords, and secret keys.
- Connection pre-ping uses a minimal `SELECT 1` without executing user queries or exposing table structures.

#### 8. Failure Handling
- If PostgreSQL is unreachable or credentials are invalid, the pre-ping raises `sqlalchemy.exc.OperationalError`. Lifespan catches this, logs a structured critical error, and allows the exception to bubble up, terminating the process immediately.

#### 9. Testing
- `test_startup_with_valid_db`: Mocks successful `SELECT 1` and asserts `app.state.is_ready == True`.
- `test_startup_fails_on_db_down`: Injects connection failure and asserts startup crashes with `OperationalError`.

#### 10. Acceptance Criteria
- [x] Application validates configuration and DB connectivity before accepting traffic.
- [x] Connection pool sanitization listeners are registered before any request executes.
- [x] Readiness endpoint returns 200 only after startup completes successfully.

---

### Submodule 2.0: Per-Request Execution Lifecycle & Middleware Pipeline Phase

#### 1. Objective
Define the comprehensive execution pipeline for every incoming HTTP request, ensuring guaranteed correlation tracking, security header enforcement, dependency resolution, database transaction boundary management, and standard response serialization.

#### 2. Scope
- **In Scope**:
  - Complete ASGI middleware stack ordering.
  - Correlation ID extraction and response header injection (`X-Correlation-ID`).
  - Security headers (HSTS, CSP, X-Frame-Options, X-Content-Type-Options).
  - FastAPI dependency injection tree resolution (`Depends`).
  - Database session acquisition, transaction commit/rollback, and connection return.
  - Unified JSON response wrapping (`ApiResponse[T]`) and RFC 7807 error formatting.
- **Explicit Anti-Scope**:
  - Bypassing the middleware pipeline for specific endpoints.

#### 3. Architecture
Requests traverse a concentric onion-style ASGI middleware stack before reaching the FastAPI routing and dependency injection engine. Once the endpoint handler finishes, the response flows back out through the middleware stack.

```
                      [ Client HTTP Request ]
                                 │
                                 ▼
+─────────────────────────────────────────────────────────────────+
| 1. Correlation Middleware                                       |
|    - Reads X-Correlation-ID or generates UUIDv4                 |
|    - Binds correlation_id to logging contextvars                |
+────────────────────────────────┬────────────────────────────────+
                                 │
                                 ▼
+─────────────────────────────────────────────────────────────────+
| 2. Security Headers & CORS Middleware                           |
|    - Evaluates Origin against ALLOWED_CORS_ORIGINS              |
|    - Attaches HSTS, CSP, X-Content-Type-Options, X-Frame-Options|
+────────────────────────────────┬────────────────────────────────+
                                 │
                                 ▼
+─────────────────────────────────────────────────────────────────+
| 3. Global Exception Interceptor Middleware                      |
|    - Catches unhandled exceptions -> maps to RFC 7807 JSON      |
+────────────────────────────────┬────────────────────────────────+
                                 │
                                 ▼
+─────────────────────────────────────────────────────────────────+
| 4. FastAPI Routing & Dependency Resolution (`Depends`)          |
|    - Resolves AuthenticatedPrincipal (JWT verification)         |
|    - Resolves Session via get_db() or get_rls_db()             |
|    - Sets transaction-local RLS GUCs (SET LOCAL app.current_...) |
+────────────────────────────────┬────────────────────────────────+
                                 │
                                 ▼
+─────────────────────────────────────────────────────────────────+
| 5. Endpoint Handler & Domain Service Execution                  |
|    - Pure domain logic, repository queries, ledger mutations    |
+────────────────────────────────┬────────────────────────────────+
                                 │
              ┌──────────────────┴──────────────────┐
              │                                     │
        [ Success ]                            [ Exception ]
              │                                     │
              ▼                                     ▼
     session.commit()                      session.rollback()
              │                                     │
              └──────────────────┬──────────────────┘
                                 │
                                 ▼
+─────────────────────────────────────────────────────────────────+
| 6. Session Teardown (Finally Block)                             |
|    - session.close() returns connection to QueuePool            |
|    - QueuePool checkin listener executes RESET ALL              |
+────────────────────────────────┬────────────────────────────────+
                                 │
                                 ▼
                      [ Client HTTP Response ]
```

#### 4. Components
1. **Correlation Middleware (`backend/app/api/middleware/correlation.py`)**: Guarantees traceability across log entries.
2. **Security Headers Middleware (`backend/app/api/middleware/security.py`)**: Hardens HTTP transport.
3. **FastAPI Dependency Graph**: Injects database session, caller identity, and validation parameters.
4. **Transaction Boundary Handler**: Enforces atomic commit or clean rollback.

#### 5. Interfaces
```mermaid
sequenceDiagram
    autonumber
    participant Client as Frontend Client
    participant MW as Middleware Stack
    participant Router as APIRouter (/api/v1/...)
    participant DI as Dependency Graph (Depends)
    participant Service as Domain Service
    participant Session as SQLAlchemy SessionLocal
    participant DB as PostgreSQL 16+

    Client->>MW: HTTP POST /api/v1/bookings
    MW->>MW: Inject X-Correlation-ID: 7a8b-9c0d...
    MW->>MW: Validate CORS & Security Headers
    
    MW->>Router: Dispatch Request
    Router->>DI: Resolve Dependencies
    
    DI->>DI: get_current_user() -> AuthenticatedPrincipal
    DI->>Session: get_rls_db() -> Acquire DB Connection from Pool
    DI->>DB: SET LOCAL app.current_user_id = '...' (RLS Scoping)
    DI-->>Router: Injected (Principal, Session)
    
    Router->>Service: execute_booking(session, principal, payload)
    activate Service
    Service->>DB: INSERT INTO bookings ...
    
    alt Happy Path
        Service-->>Router: BookingEntity
        Router-->>DI: Request Finished
        DI->>Session: commit()
        Session->>DB: COMMIT TRANSACTION
        Router-->>MW: Return ApiResponse(data=BookingEntity)
    else Unhandled Exception
        Service--xRouter: DomainException / SQL Error
        Router-->>DI: Exception Raised
        DI->>Session: rollback()
        Session->>DB: ROLLBACK TRANSACTION
        Router-->>MW: Raise HTTP Error
        MW->>MW: Map to ApiErrorEnvelope (RFC 7807)
    end
    deactivate Service
    
    DI->>Session: close()
    Note over Session, DB: Connection returned to pool; Pool checkin executes RESET ALL
    
    MW-->>Client: HTTP Response with X-Correlation-ID Header
```

#### 6. Dependencies
- `starlette.middleware.base.BaseHTTPMiddleware`
- `fastapi`
- `psychhub_db.core.session`

#### 7. Security
- Connection sanitization on pool return ensures no residual transaction context or RLS settings carry over to subsequent requests.
- All errors are formatted as RFC 7807 problem details, redacting database internals and stack traces in production.

#### 8. Failure Handling
- Any exception occurring inside the dependency scope automatically triggers `session.rollback()`.
- HTTP 422 validation errors generated by Pydantic are reformatted into standard `ApiErrorEnvelope` with detailed field error structures.

#### 9. Testing
- `test_request_lifecycle_correlation_header`: Verifies incoming request without correlation header receives a newly generated `X-Correlation-ID`.
- `test_transaction_rollback_on_route_error`: Asserts database record is not persisted when route handler raises an exception.

#### 10. Acceptance Criteria
- [x] Every request executes inside a monitored correlation context.
- [x] Database transactions commit on success and cleanly roll back on failure.
- [x] Connections returning to the pool are completely sanitized.

---

### Submodule 3.0: Application Shutdown, Signal Handling & Resource Disposal Phase

#### 1. Objective
Implement a robust, graceful shutdown procedure that traps termination signals (`SIGTERM`, `SIGINT`), immediately signals unreadiness to load balancers, drains active in-flight HTTP requests within a bounded timeout, gracefully terminates background workers, and safely disposes of the database connection pool.

#### 2. Scope
- **In Scope**:
  - Trapping `SIGTERM` and `SIGINT` signals.
  - Setting `app.state.is_ready = False` to return HTTP 503 on readiness probes.
  - Draining active in-flight requests (configurable timeout: 15 seconds).
  - Terminating background event dispatchers and task runners.
  - Complete disposal of database connection pools (`app.state.db_engine.dispose()`).
  - Structured shutdown telemetry logging.
- **Explicit Anti-Scope**:
  - Abruptly terminating running transactions without waiting for completion or timeout.

#### 3. Architecture
The shutdown sequence is orchestrated by the exit portion of the `@asynccontextmanager` lifespan handler, executed automatically when Uvicorn catches termination signals.

```
                    [ Operating System (K8s/Docker) ]
                                   │
                                   ▼
                       Sends SIGTERM / SIGINT
                                   │
                                   ▼
                 [ FastAPI Lifespan Resumes Post-Yield ]
                                   │
                                   ▼
+──────────────────────────────────────────────────────────────────+
| 1. Assert Unreadiness                                            |
|    - app.state.is_ready = False                                  |
|    - /health/ready immediately returns HTTP 503                  |
|    - Load balancer removes container from traffic routing        |
+──────────────────────────────────┬───────────────────────────────+
                                   │
                                   ▼
+──────────────────────────────────────────────────────────────────+
| 2. Drain In-Flight Requests                                      |
|    - Await completion of active requests up to SHUTDOWN_TIMEOUT  |
|    - Default timeout: 15.0 seconds                               |
+──────────────────────────────────┬───────────────────────────────+
                                   │
                                   ▼
+──────────────────────────────────────────────────────────────────+
| 3. Stop Background Workers & Schedulers                          |
|    - Signal in-process event bus to finish current batch         |
|    - Stop accepting new background tasks                         |
+──────────────────────────────────┬───────────────────────────────+
                                   │
                                   ▼
+──────────────────────────────────────────────────────────────────+
| 4. Dispose Database Connection Pool                              |
|    - app.state.db_engine.dispose()                               |
|    - Closes all pooled TCP connections cleanly                   |
|    - Discards connection pool records                            |
+──────────────────────────────────┬───────────────────────────────+
                                   │
                                   ▼
+──────────────────────────────────────────────────────────────────+
| 5. Flush Logger Telemetry & Process Exit                         |
|    - Flush pending log streams                                   |
|    - Return Exit Code 0 to Operating System                      |
+──────────────────────────────────────────────────────────────────+
```

#### 4. Components
1. **Unreadiness Toggle**: Immediately informs reverse proxies to stop routing new requests.
2. **Draining Timer**: Grants in-flight requests a bounded window to finish.
3. **Engine Disposal**: Invokes `db_engine.dispose()` to close pooled connections cleanly.
4. **Logger Flush**: Ensures final audit and status logs are written to disk/stdout.

#### 5. Interfaces
```mermaid
sequenceDiagram
    autonumber
    participant K8s as Orchestrator (Kubernetes / Docker)
    participant Uvicorn as Uvicorn Server
    participant App as FastAPI Lifespan Exit
    participant Queue as Background Worker Pool
    participant Engine as Database Engine (QueuePool)
    participant DB as PostgreSQL

    K8s->>Uvicorn: Signal: SIGTERM (Scale Down / Deploy)
    Uvicorn->>App: Trigger Lifespan Context Exit (finally block)
    
    activate App
    App->>App: app.state.is_ready = False
    Note over App: Any subsequent GET /health/ready returns HTTP 503
    
    App->>App: Await In-Flight Requests (Draining Phase: 15s)
    
    App->>Queue: stop() - Cancel worker consumers
    Queue-->>App: Workers Drained & Stopped
    
    App->>Engine: engine.dispose()
    Engine->>DB: Close Idle & Checked-in Connections (TCP FIN)
    DB-->>Engine: Connection Closed
    Engine-->>App: All Connections Disposed
    
    App->>App: Flush Structured Logs
    App-->>Uvicorn: Lifespan Exit Complete
    deactivate App
    
    Uvicorn-->>K8s: Process Terminated (Exit Code 0)
```

#### 6. Dependencies
- `psychhub_db.core.engine`
- `fastapi`
- `asyncio`

#### 7. Security
- Clean termination ensures that transactions in progress either complete and commit or abort and roll back before the process terminates, preventing orphaned state or half-written financial ledgers.

#### 8. Failure Handling
- If in-flight requests do not drain within the allocated shutdown timeout (15 seconds), the server logs an error with active request count and forcibly exits to prevent hanging deployment pipelines.

#### 9. Testing
- `test_shutdown_marks_unready`: Asserts `app.state.is_ready` becomes `False` during teardown.
- `test_shutdown_disposes_engine`: Asserts `engine.dispose()` is called during lifespan cleanup.

#### 10. Acceptance Criteria
- [x] Readiness endpoint switches to 503 immediately upon SIGTERM.
- [x] In-flight requests are granted a graceful drain window.
- [x] Database connection pool is explicitly disposed without connection leaks.

---

## 3. Document Verification & Sign-off

| Role | Name | Status | Date |
| :--- | :--- | :--- | :--- |
| **Author (A01)** | Agent A01 — Repository Structure & FastAPI Lifecycle | Complete | 10 Nov 2026 |
| **Lead (A00)** | Agent A00 — Group Lead / Foundation Architect | Reviewed & Approved | 10 Nov 2026 |
| **Quality Gate** | Agent A06 — Independent Technical Reviewer | Pending Audit | 10 Nov 2026 |
| **Chief Architect** | Agent 00 — Backend Lead / Chief Architect | Pending G1 Consolidation | 10 Nov 2026 |
