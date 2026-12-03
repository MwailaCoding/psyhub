# Workstream BE-WS14: Test Architecture Diagrams & Verification Topology

**Document Reference:** `PSYCHHUB-QA-WS14-03-DIAG`  
**Author:** Agent G00 (Independent QA Lead) & Agent G01 (API Contract Testing Specialist)  
**Governing Authority:** Agent 00 — Chief Architect & Backend Engineering Lead  
**Working Directory:** `docs/qa/`  
**Classification:** Quality Architecture Standard — Level 4 Internal Standard  
**Effective Date:** 2026-11-10  
**Version:** 1.0.0 (Wave 1 Release Baseline)

---

## 1. Overview & Architectural Scope

This specification provides the authoritative architectural diagrams and execution models governing the PsychHub backend test infrastructure. It formalizes:
1. **Diagram 1**: Multi-Tier Testing Harness Topology (End-to-end component flow from test execution to storage and third-party boundaries).
2. **Diagram 2**: Native PostgreSQL Test Lifecycle (Testcontainers orchestration, Alembic migrations, transaction-isolated savepoints, RLS context injection, and connection pool sanitization).
3. **Diagram 3**: API Contract Verification Pipeline (OpenAPI 3.1.0 schema extraction, Schemathesis stateful fuzzing, envelope validation, and automated backward-compatibility diffing).
4. **Diagram 4**: Asynchronous & Event Testing Architecture (Transactional Outbox pattern, ARQ/Redis worker processing, jittered backoff retries, and Dead Letter Queue verification).

Each diagram is rendered using Mermaid.js syntax accompanied by ASCII topological representations and deep technical narratives explaining exact data structures, security controls, and failure assertion mechanics.

---

## 2. Diagram 1: Multi-Tier Testing Harness Topology

### 2.1 Mermaid Architecture Diagram

```mermaid
flowchart TD
    subgraph TestExecutionLayer ["Test Execution & Orchestration Layer"]
        Pytest["pytest Test Runner<br/>(Discovery, Execution, Assertions)"]
        SchemathesisRunner["Schemathesis Runner<br/>(OpenAPI 3.1 Stateful Fuzzing)"]
        LocustRunner["Locust Runner<br/>(Headless Concurrency & Load)"]
    end

    subgraph TransportLayer ["Client & Transport Layer"]
        ASGI["ASGI TestClient / httpx.AsyncClient<br/>(In-Memory Fast Loopback)"]
    end

    subgraph MiddlewarePipeline ["FastAPI Middleware Pipeline (Execution Sequence)"]
        M1["1. TrustedHostMiddleware<br/>(Allowed Hosts & Spoofing Guard)"]
        M2["2. RequestSizeLimitMiddleware<br/>(10MB Ceiling -> 413)"]
        M3["3. CORSMiddleware<br/>(Whitelisted Origins & Headers)"]
        M4["4. SecurityHeadersMiddleware<br/>(HSTS, CSP, X-Frame-Options: DENY)"]
        M5["5. CorrelationIdMiddleware<br/>(X-Request-ID Extraction & ContextVar)"]
        M6["6. SlidingWindowRateLimiter<br/>(Redis Lua Sliding Window -> 429)"]
        M7["7. GlobalExceptionHandler<br/>(Normalized ErrorResponse RFC 7807)"]
    end

    subgraph ControllerLayer ["API Routing & Dependency Injection"]
        Routers["Domain Routers (/api/v1/*)<br/>(Auth, Users, Booking, Payments, Admin)"]
        AuthGuards["Auth Guards & Principal Injection<br/>(require_roles, require_permissions)"]
        DBSessionDep["Database Session Dependency<br/>(get_rls_db / transaction_context)"]
    end

    subgraph ServiceDomainLayer ["Domain Business Services"]
        DomainServices["Domain Services & State Machines<br/>(BookingService, LedgerService, PaymentService)"]
        OutboxRelay["Transactional Outbox Publisher<br/>(publish_transactional)"]
    end

    subgraph PersistenceLayer ["Persistence & Distributed State Tier"]
        PG["Native PostgreSQL 18 Instance<br/>(Live Testcontainers or Dedicated CI)"]
        subgraph PGInternals ["PostgreSQL Engine-Level Invariants"]
            RLS["Row-Level Security Policies<br/>(FORCE RLS on 5 Tables)"]
            GiST["GiST Exclusion Constraints<br/>(btree_gist No-Overlap)"]
            Triggers["PL/pgSQL Invariant Triggers<br/>(Ledger Balancing, Recording Consent)"]
            PoolSanitizer["Pool Checkin Sanitizer<br/>(RESET ALL in autocommit)"]
        end
        RedisCache["Redis 7 Instance<br/>(Rate Limits, Distributed Locks, ARQ Queues)"]
    end

    subgraph MockBoundaryLayer ["External Network Boundary Adapters (Mocked)"]
        DarajaMock["Safaricom Daraja 2.0 Mock<br/>(STK Push, Callback Sim, 4-Tier Idempotency)"]
        R2Mock["Cloudflare R2 Storage Mock<br/>(Presigned PUT/GET, SHA-256 Bindings, TTLs)"]
        CommsMock["Communication Transport Mock<br/>(In-Memory Mailbox, E.164 Validation)"]
    end

    %% Execution Flow
    Pytest --> ASGI
    SchemathesisRunner --> ASGI
    LocustRunner --> ASGI

    ASGI --> M1 --> M2 --> M3 --> M4 --> M5 --> M6 --> M7
    M7 --> Routers

    Routers --> AuthGuards
    Routers --> DBSessionDep
    Routers --> DomainServices

    DomainServices --> OutboxRelay
    DomainServices --> PG
    DBSessionDep --> PG
    PG --- PGInternals

    M6 --> RedisCache
    DomainServices --> RedisCache

    DomainServices -.-> DarajaMock
    DomainServices -.-> R2Mock
    DomainServices -.-> CommsMock

    classDef primary fill:#e1f5fe,stroke:#0288d1,stroke-width:2px;
    classDef security fill:#ffebee,stroke:#d32f2f,stroke-width:2px;
    classDef storage fill:#e8f5e9,stroke:#388e3c,stroke-width:2px;
    classDef mock fill:#fff3e0,stroke:#f57c00,stroke-width:2px;

    class Pytest,SchemathesisRunner,LocustRunner primary;
    class M1,M2,M3,M4,M5,M6,M7,AuthGuards,RLS,Triggers security;
    class PG,PGInternals,RedisCache,PoolSanitizer,GiST storage;
    class DarajaMock,R2Mock,CommsMock mock;
```

### 2.2 ASCII Architectural Representation

```
+---------------------------------------------------------------------------------------------------------+
|                                    TEST HARNESS ARCHITECTURE TOPOLOGY                                   |
+---------------------------------------------------------------------------------------------------------+
| [Test Runners]                                                                                          |
|   pytest (Unit, PG, E2E) <----+  Schemathesis (Contract Fuzzing) <----+  Locust (Load & Starvation)     |
+-------------------------------|---------------------------------------|---------------------------------+
                                | (HTTP / ASGI In-Memory Loopback)      |
+-------------------------------v---------------------------------------v---------------------------------+
| [FastAPI Middleware Pipeline]                                                                           |
|   1. TrustedHost -> 2. SizeLimit(10MB) -> 3. CORS -> 4. SecurityHeaders -> 5. CorrelationId(UUIDv4)     |
|   -> 6. SlidingWindowRateLimiter (Redis Lua) -> 7. GlobalExceptionHandler (RFC 7807 ErrorResponse)     |
+---------------------------------------------------------------------------------------------------------+
                                |
+-------------------------------v-------------------------------------------------------------------------+
| [Controllers & Security Dependencies]                                                                   |
|   /api/v1/* Routers  --->  Dependency: get_current_principal (JWT Claims, 30s Skew)                     |
|                      --->  Dependency: require_roles(allowed_roles) (RBAC Matrix)                       |
|                      --->  Dependency: get_rls_db (SET LOCAL app.current_user_id / role)                |
+---------------------------------------------------------------------------------------------------------+
                                |
+-------------------------------v-------------------------------------------------------------------------+
| [Domain Services & State Machines]                                                                      |
|   BookingService  |  PaymentService  |  LedgerService  |  SafeguardingService  |  OutboxPublisher       |
+---------------------------------------------------------------------------------------------------------+
           |                                     |                                    |
+----------v-------------------+   +-------------v----------------------+   +---------v-------------------+
| [Native PostgreSQL 18]       |   | [Redis 7 Distributed State]        |   | [Mock Boundary Adapters]    |
| - 5x RLS Forced Tables       |   | - Rate Limit ZSET Sliding Window   |   | - Daraja 2.0 STK Callback   |
| - GiST Temporal Exclusion    |   | - Mutex Lock: daraja:token_refresh |   | - Cloudflare R2 Presigned   |
| - PL/pgSQL Invariant Triggers|   | - ARQ Job Queues & Outbox Relay    |   | - Comm Mailbox (SMS/Email)  |
| - Pool Sanitization RESET ALL|   +------------------------------------+   +-----------------------------+
+------------------------------+
```

### 2.3 Topological Data Flow & Verification Walkthrough
1. **Entry & Loopback Transport**: Test cases initiate HTTP requests via `httpx.AsyncClient` communicating directly with the FastAPI ASGI application factory. This avoids external socket overhead while exercising 100% of the network middleware stack.
2. **Deterministic Middleware Traversal**:
   - Every request is validated for permissible host headers, body size ceilings (< 10 MB), and CORS constraints.
   - `CorrelationIdMiddleware` extracts incoming `X-Request-ID` or generates a fresh RFC 4122 UUIDv4, binding it to Python `contextvars.ContextVar`.
   - `SlidingWindowRateLimiter` queries Redis via atomic Lua script. If exceeded, it terminates traversal with HTTP `429 Too Many Requests` containing RFC 6585 rate limit headers.
3. **Controller & Auth Dependency Execution**:
   - The route handler invokes `get_current_principal`, extracting JWT Bearer tokens, verifying signature and expiration, checking brute-force lockout status, and returning an `AuthenticatedPrincipal`.
   - Route-level RBAC guards (`require_roles`, `require_permissions`) assert role authorization. Unauthorized requests fail-closed with HTTP `403 Forbidden`.
4. **Database Session & RLS Injection**:
   - The session dependency `get_rls_db` checks out a connection from SQLAlchemy's `QueuePool` and executes transaction-local GUC configuration:
     ```sql
     SET LOCAL app.current_user_id = 'c0a80101-0000-0000-0000-000000000001';
     SET LOCAL app.current_role = 'client';
     ```
   - All subsequent SQL operations within the transaction inherit these session variables, enabling the PostgreSQL engine to evaluate Row-Level Security policies.
5. **Domain Processing & Mock Boundary Isolation**:
   - Business services execute state changes. Financial mutations create balanced double-entry rows. Slot bookings trigger GiST non-overlap assertions.
   - Any external network calls (e.g., calling Safaricom for STK push or Cloudflare for S3 presigned URLs) are routed to strictly verified mock adapters that validate headers, payloads, and parameter formats before returning deterministic responses.
6. **Pool Sanitization & Exit**:
   - Upon route completion, transactions are committed or rolled back.
   - The connection checkin hook executes `RESET ALL;` in autocommit mode, ensuring zero GUC leakage into the pool.

---

## 3. Diagram 2: Native PostgreSQL Test Lifecycle

### 3.1 Mermaid Sequence Diagram

```mermaid
sequenceDiagram
    autonumber
    participant TestRunner as Pytest Runner
    participant TC as Testcontainers (Docker)
    participant Engine as SQLAlchemy Engine / QueuePool
    participant Alembic as Alembic Migration Engine
    participant Conn as Physical DB Connection
    participant PG as PostgreSQL 18 Engine

    Note over TestRunner,TC: Session Initialization Phase
    TestRunner->>TC: Spin up postgres:18-alpine container
    TC-->>TestRunner: Container Ready (host, dynamic port)
    TestRunner->>Engine: Create Engine (QueuePool, pool_pre_ping=True)
    Engine->>Conn: Open Initial Connection
    Conn->>PG: CREATE EXTENSION IF NOT EXISTS btree_gist, citext, pgcrypto;
    PG-->>Conn: Extensions Installed
    TestRunner->>Alembic: command.upgrade(config, 'head')
    Alembic->>PG: Execute DDL Migrations (58 Tables, Triggers, Views)
    PG-->>Alembic: Schema Ready
    TestRunner->>PG: Run Master Reference Seeds (Roles, Accounts 1000-5100)
    PG-->>TestRunner: Seeded Reference State Committed

    Note over TestRunner,PG: Per-Test Execution Phase (Function Scope)
    TestRunner->>Engine: Checkout Connection from Pool
    Engine->>Conn: Borrow Connection
    Conn->>PG: BEGIN TRANSACTION;
    Conn->>PG: SAVEPOINT sp_test;
    
    TestRunner->>Conn: Route Invocation: Inject RLS Context
    Conn->>PG: SELECT set_config('app.current_user_id', '...', true);
    Conn->>PG: SELECT set_config('app.current_role', 'safeguarding_lead', true);
    
    TestRunner->>Conn: Execute Business Query (SELECT * FROM safeguarding_cases)
    PG->>PG: Evaluate RLS: p_safeguarding_cases_access (FORCE RLS)
    PG-->>Conn: Return Authorized Rows Only
    
    TestRunner->>Conn: Execute Financial Mutation (INSERT INTO ledger_entries)
    PG->>PG: Fire Trigger: trg_ledger_transaction_balance
    PG-->>Conn: Transaction Balanced (Sum Debits == Sum Credits)
    
    TestRunner->>TestRunner: Run Assertions (assert response.status_code == 200)

    Note over TestRunner,PG: Deterministic Teardown Phase
    TestRunner->>Conn: ROLLBACK TO SAVEPOINT sp_test;
    PG-->>Conn: Savepoint Rolled Back (State Pristine)
    Conn->>PG: ROLLBACK TRANSACTION;
    
    Note over Conn,PG: Pool Checkin Sanitization (Autocommit)
    Engine->>Conn: Connection Checkin Hook Triggered
    Conn->>PG: RESET ALL;
    PG-->>Conn: All GUCs, Temp Tables & Prepared Stmts Cleared
    Engine-->>TestRunner: Pristine Connection Returned to Pool
```

### 3.2 Technical Verification Invariants in the PostgreSQL Lifecycle
1. **Extension Pre-requisite**: The test environment guarantees the installation of `btree_gist`. Without `btree_gist`, PostgreSQL cannot compile the GiST temporal exclusion constraint `ex_slot_reservations_no_overlap`.
2. **Schema Authority**: The schema is populated exclusively by executing Alembic migrations (`upgrade head`). Manual DDL script creation is prohibited to ensure tests run against the exact production migration graph.
3. **Savepoint Rollback Isolation**: Wrapping tests in nested savepoints (`SAVEPOINT sp_test; ... ROLLBACK TO SAVEPOINT sp_test;`) allows each test to run in under 5 milliseconds while guaranteeing 100% database isolation without expensive `TRUNCATE` cascades.
4. **Two-Layer Checkin Sanitization**: The connection pool listener executes `RESET ALL` in autocommit mode upon checkin. If `RESET ALL` fails or throws an exception, the connection is immediately invalidated and destroyed (`connection_record.invalidate()`), preventing context poisoning.

---

## 4. Diagram 3: API Contract Verification Pipeline

### 4.1 Mermaid Pipeline Diagram

```mermaid
flowchart LR
    subgraph SpecGeneration ["1. Specification Extraction"]
        FastAPIApp["FastAPI App Factory<br/>(app.core.factory)"] --> GenerateOpenAPI["Generate OpenAPI 3.1.0<br/>Schema (/openapi.json)"]
        GenerateOpenAPI --> SaveSchema["Save Schema Artifact<br/>(openapi_v1.json)"]
    end

    subgraph StaticValidation ["2. Static Schema Audit"]
        SaveSchema --> Spectral["Spectral Linter CLI<br/>(spectral.yaml Ruleset)"]
        Spectral --> LintCheck{"Lint Checks Pass?<br/>- Operation IDs Unique<br/>- Canonical 12 Tags<br/>- RFC 7807 Errors"}
        LintCheck -- Fail --> AbortLint["CI Abort: Schema Style Violation"]
    end

    subgraph DynamicFuzzing ["3. Dynamic Contract Fuzzing"]
        LintCheck -- Pass --> Schemathesis["Schemathesis Engine<br/>(Stateful Fuzzing Runner)"]
        Schemathesis --> GenerateCases["Generate Test Cases:<br/>- Valid Boundary Inputs<br/>- Malformed Payloads<br/>- Unauthorized Tokens<br/>- Query Injection Strings"]
        GenerateCases --> ExecuteAPI["Execute Against Live ASGI App"]
    end

    subgraph EnvelopeValidation ["4. Envelope & Response Verification"]
        ExecuteAPI --> AssertEnvelopes["Validate Shared Envelopes:"]
        AssertEnvelopes --> Env1["ResultEnvelope[T] (success=True, request_id)"]
        AssertEnvelopes --> Env2["OffsetPaginatedResponse[T] (page, size, total)"]
        AssertEnvelopes --> Env3["CursorPaginatedResponse[T] (cursor, has_more)"]
        AssertEnvelopes --> Env4["ErrorEnvelope (success=False, RFC 7807)"]
        AssertEnvelopes --> HTTPStatusCheck["Assert HTTP Status Codes (No unhandled 500s)"]
    end

    subgraph BackwardCompatibility ["5. Backward Compatibility Diffing"]
        SaveSchema --> OASDiff["oasdiff Engine<br/>(Compare vs Baseline v1.0.0)"]
        OASDiff --> DiffCheck{"Breaking Changes Detected?<br/>- Field Removal<br/>- Type Alteration<br/>- Stricter Constraints"}
        DiffCheck -- Yes --> AbortDiff["CI Abort: Breaking Contract Change"]
        DiffCheck -- No --> PassGate["Contract Gate PASSED (G1/G5 Approved)"]
    end

    classDef pass fill:#e8f5e9,stroke:#388e3c,stroke-width:2px;
    classDef fail fill:#ffebee,stroke:#d32f2f,stroke-width:2px;
    classDef engine fill:#e1f5fe,stroke:#0288d1,stroke-width:2px;

    class PassGate pass;
    class AbortLint,AbortDiff fail;
    class FastAPIApp,Schemathesis,Spectral,OASDiff engine;
```

### 4.2 Pipeline Verification Stages
1. **Spec Generation**: FastAPI automatically synthesizes the OpenAPI 3.1.0 document from Pydantic v2 schemas and route docstrings.
2. **Spectral Linter Ruleset**: Validates that all operation IDs follow `{entity}_{action}` syntax, all endpoints map to the 12 canonical openapi tags, and every error response references the standardized `ErrorResponse` model.
3. **Stateful Schemathesis Fuzzing**: Property-based fuzzing tests millions of permutations of boundary inputs, null values, negative offsets, and malicious injection strings, verifying that the server never crashes with an unhandled 500 error.
4. **Envelope Validation**: Verifies that every JSON response returned by the platform is wrapped in its corresponding envelope model.
5. **Automated Backward Compatibility**: `oasdiff` compares the PR's generated OpenAPI specification against the production baseline specification. Any breaking mutation (e.g., removing a field, changing an integer to a string, or adding a mandatory header) fails the CI gate immediately.

---

## 5. Diagram 4: Asynchronous & Event Testing Architecture

### 5.1 Mermaid Architecture Diagram

```mermaid
flowchart TD
    subgraph TransactionalBoundary ["Active Database Transaction Boundary"]
        ClientRequest["Client HTTP Mutation<br/>(e.g., Payment Confirmation)"] --> ServiceAction["Domain Service Logic<br/>(Update Payment Status)"]
        ServiceAction --> WriteData["1. Insert/Update Business Records<br/>(payments, payment_allocations)"]
        ServiceAction --> PublishOutbox["2. publish_transactional()<br/>(INSERT INTO outbox_events)"]
        WriteData --- CommitTx["3. Atomic COMMIT Transaction<br/>(Business Data + Outbox Event Bound)"]
        PublishOutbox --- CommitTx
    end

    subgraph OutboxPollingTier ["Transactional Outbox Relay Worker"]
        CommitTx -.-> Poller["Outbox Polling Daemon<br/>(Runs every 500ms)"]
        Poller --> SelectOutbox["SELECT * FROM outbox_events<br/>WHERE status = 'pending'<br/>ORDER BY scheduled_for, created_at<br/>FOR UPDATE SKIP LOCKED<br/>LIMIT 50;"]
        SelectOutbox --> RedisEnqueue["Dispatch to Redis Queue<br/>(ARQ Task Submission)"]
        RedisEnqueue --> UpdateOutbox["UPDATE outbox_events<br/>SET status = 'published',<br/>published_at = now()<br/>WHERE id = :id;"]
    end

    subgraph ARQWorkerTier ["ARQ Background Job Execution Engine"]
        RedisEnqueue --> RedisQueue["Redis 7 Task Queue<br/>(arq:queue)"]
        RedisQueue --> ARQWorker["ARQ Async Worker Process"]
        
        ARQWorker --> ExecJob{"Job Execution<br/>Success?"}
        ExecJob -- Yes --> JobComplete["Mark Job Completed<br/>(Emit Metrics & Telemetry)"]
        
        ExecJob -- No --> CheckRetries{"Attempts <<br/>max_retries (3)?"}
        CheckRetries -- Yes --> JitterBackoff["Calculate Jittered Backoff:<br/>min(3600, 10 * 2^attempt + jitter)"]
        JitterBackoff --> ReEnqueue["Re-enqueue with Delay"]
        ReEnqueue --> RedisQueue
        
        CheckRetries -- No --> DLQ["Transition to Dead Letter Queue<br/>(INSERT INTO dead_letter_jobs)"]
        DLQ --> AlertSecOps["Dispatch High-Severity Alert<br/>(PagerDuty / Slack SecOps)"]
    end

    classDef tx fill:#e8f5e9,stroke:#388e3c,stroke-width:2px;
    classDef relay fill:#e1f5fe,stroke:#0288d1,stroke-width:2px;
    classDef worker fill:#fff3e0,stroke:#f57c00,stroke-width:2px;
    classDef dlq fill:#ffebee,stroke:#d32f2f,stroke-width:2px;

    class ClientRequest,ServiceAction,WriteData,PublishOutbox,CommitTx tx;
    class Poller,SelectOutbox,RedisEnqueue,UpdateOutbox relay;
    class RedisQueue,ARQWorker,ExecJob,JobComplete,JitterBackoff,ReEnqueue worker;
    class CheckRetries,DLQ,AlertSecOps dlq;
```

### 5.2 Verification Methodology for Asynchronous Events
1. **Transactional Outbox Dual-Write Prevention**: Tests verify that if the database transaction aborts or rolls back, the outbox event is also rolled back. Under no circumstances can an event be published to Redis if the business entity failed to persist.
2. **`SKIP LOCKED` Concurrency Assertion**: Concurrency test suites launch 5 parallel outbox worker processes against 100 pending events, asserting that no two workers ever process the same event (zero duplicate processing).
3. **Jittered Exponential Backoff & DLQ Verification**: Test harnesses simulate worker execution failures (e.g., downstream communication service unavailable). Tests assert:
   - Attempt 1 fails -> re-enqueued with ~20s delay.
   - Attempt 2 fails -> re-enqueued with ~40s delay.
   - Attempt 3 fails -> re-enqueued with ~80s delay.
   - Exhaustion -> Event is moved to `dead_letter_jobs` with full stack trace and error context; outbox event status is marked `failed`.

---

## 6. Signoff and Attestation

These architectural diagrams represent the authoritative visual and technical model for all automated test harnesses implemented in Phase 6. All testing suites must reflect the topologies and data flows detailed in this document.

**Approved by:**  
Agent G00 — Independent QA Lead  
Agent G01 — API Contract Testing Specialist  
Agent 00 — Chief Architect & Backend Engineering Lead
