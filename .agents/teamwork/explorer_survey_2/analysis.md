# PsychHub Database Integration & Transaction Architecture Analysis

**Investigator**: explorer_survey_2 (Group A Foundation Survey)  
**Target Package**: `psychhub_db` (`c:\Users\Ledisha\Desktop\PsychHub\database`)  
**Timestamp**: 2026-11-10T15:20:00Z  
**Governing Documents**: `ORIGINAL_REQUEST.md`, Phase 5 Database Consolidated Baseline, Phase 6 Master Plan  

---

## 1. Executive Summary & Architecture Overview

The PsychHub platform is underpinned by an authoritative, pre-engineered database package named `psychhub_db` (version `0.1.0`), built with **SQLAlchemy 2.x**, **psycopg 3.2+**, and **PostgreSQL 18.x**.

The database architecture is designed with the following core principles:
1. **Single Source of Truth**: All 85 relational entities across the 7 platform domains, standard naming conventions, custom types (`StrictNumeric`, `CurrencyCode`, `Money`, `DateTimeRange`, `UTCDateTime`), and Alembic migrations reside exclusively in `psychhub_db`. The backend FastAPI monolith must consume this package directly and must **never** duplicate ORM models or instantiate a secondary Alembic migration history.
2. **Deterministic Transactional Boundaries (Unit of Work)**: Database interactions follow a strict Unit of Work pattern managed via FastAPI dependency injection and Python context managers (`transaction_context`). Transactions default to atomic request-level commit/rollback semantics, supporting nested savepoints (`begin_nested()`) and explicit read-only transactions (`SET TRANSACTION READ ONLY`).
3. **Transaction-Local Row-Level Security (RLS)**: Sensitive clinical, intake, safeguarding, consent, and credential tables are protected by PostgreSQL `RESTRICTIVE` Row-Level Security policies. Context is propagated dynamically using transaction-local configuration parameters (`set_config('app.current_user_id', ..., true)`), guaranteeing that settings auto-revert upon `COMMIT` or `ROLLBACK`.
4. **Zero Pool Poisoning & Complete Context Sanitization**: To eliminate context leakage across pooled physical connections in `QueuePool`, connection checkin listeners execute `RESET ALL` and explicitly wipe session GUCs in autocommit mode. Any failed sanitization causes immediate connection invalidation.
5. **Hard Invariants Enforced in Database Engine**: Concurrency double-booking is prohibited via PostgreSQL `btree_gist` exclusion constraints (`ex_slot_reservations_no_overlap`). Financial integrity is safeguarded via database triggers enforcing zero-sum double-entry ledger balancing (`trg_ledger_transaction_balance`) and immutability of posted ledger entries (`trg_ledger_entry_immutable`). Recording privacy is strictly enforced prior to insert (`trg_check_recording_consent`).

---

## 2. Package Consumption & Repository Integration

### 2.1 Package Anatomy
The `database` directory is packaged as a standard PEP 517/621 Python package:
- **Package Name**: `psychhub-db`
- **Source Directory**: `database/src/psychhub_db`
- **Metadata Configuration**: `database/pyproject.toml`
- **Python Compatibility**: `>=3.12` (tested with Python 3.12/3.13)
- **Core Dependencies**:
  - `sqlalchemy>=2.0.30,<3.0.0`: SQLAlchemy 2.x unified ORM/Core
  - `alembic>=1.13.0,<2.0.0`: Migration framework
  - `psycopg[binary]>=3.2.0,<4.0.0`: Psycopg 3 C-extension driver for PostgreSQL
  - `pydantic>=2.0.0,<3.0.0`: Data validation
  - `argon2-cffi>=23.1.0`: Modern password hashing
  - `python-dotenv>=1.0.0`: Environment variable parsing
  - `greenlet>=3.0.0`: Coroutine context support for SQLAlchemy

### 2.2 Backend Consumption & Installation Architecture
The backend monolith must consume `psychhub_db` as an internal first-class library without file copy-pasting or duplicate class definitions.

#### Development & Local Workstation Setup:
In development, the backend installs the database package in editable mode:
```bash
pip install -e ../database
# OR via backend requirements.txt:
# -e ../database
```

#### Production Container & Wheel Packaging:
In staging and production Docker builds, the package is built as a standard wheel and installed into the backend environment:
```dockerfile
# Stage 1: Build wheel from database package
FROM python:3.12-slim AS db-builder
WORKDIR /build
COPY database/ /build/database/
RUN pip install --no-cache-dir build && python -m build --wheel /build/database

# Stage 2: Install into Backend Runtime
FROM python:3.12-slim AS runtime
WORKDIR /app
COPY --from=db-builder /build/database/dist/*.whl /tmp/
RUN pip install --no-cache-dir /tmp/*.whl
```

### 2.3 Strict Migration Governance (Single Alembic History)
- **Single Authority**: The Alembic environment located in `database/alembic/` (with single initial schema revision `031e6e8c762e_initial_schema.py`) is the **sole** migration authority for the entire PsychHub ecosystem.
- **Prohibition of Backend Alembic**: The backend repository (`backend/` or `src/`) must **NEVER** initialize its own Alembic environment (`alembic init`) and must **NEVER** create separate migration versions.
- **Out-of-Band Execution**: Database migrations must **NEVER** run during FastAPI application startup (e.g., in `@asynccontextmanager lifespan`). Dynamic runtime migrations cause severe race conditions when running multiple replicas behind a load balancer and violate the principle of least privilege.
- **Role Isolation**: Migrations must execute strictly out-of-band via CI/CD deployment pipelines or administrative scripts (`manage_db.ps1 migrate`) using the dedicated `db_migrator` PostgreSQL role. The application runtime user (`db_app`) is deliberately stripped of `CREATE`, `ALTER`, and `DROP` DDL privileges.

### 2.4 Least-Privilege Multi-Role Database Security Model
The database architecture provides 5 isolated PostgreSQL roles (defined in `database/src/psychhub_db/security/roles.sql`):

| Role Name | Superuser? | DDL / DML Rights | RLS Status | Intended Consumer |
|---|---|---|---|---|
| `db_migrator` | No | Full DDL + DML on `public` schema | Subject to RLS | CI/CD pipelines, migration runner (`alembic upgrade head`) |
| `db_app` | No | DML only (`SELECT`, `INSERT`, `UPDATE`, `DELETE`); No DDL, No `TRUNCATE` | `NOBYPASSRLS` (Strict) | FastAPI Monolith runtime connection pool |
| `db_reporting` | No | Read-only (`SELECT`) on general tables; Explicitly `REVOKE ALL` on 11 sensitive tables | `NOBYPASSRLS` (Strict) | Analytics, BI tools, reporting batch jobs |
| `db_backup` | No | Read-only across all data (`pg_read_all_data`) | `BYPASSRLS` | Dedicated `pg_dump` snapshot backup processes |
| `db_test` | No | Full DDL/DML in test databases; can execute `SET ROLE db_app` | Configurable | Pytest test harness (`conftest.py`) |

---

## 3. SQLAlchemy 2.x Session Lifecycle & Engine Architecture

### 3.1 Synchronous vs Asynchronous Database Execution
The existing `psychhub_db` codebase defines a high-performance synchronous foundation using `create_engine` with `QueuePool` and `psycopg` (v3). It also provides async URL derivation (`get_async_url()` yielding `postgresql+psycopg_async`).

#### Evaluation for Phase 6 Wave 1 Monolith:
1. **Synchronous Execution (Session + QueuePool)**:
   - *Mechanics*: FastAPI path operations defined as `def` (standard synchronous functions) are automatically dispatched to AnyIO worker threads from the thread pool (`anyio.to_thread.run_sync`).
   - *Strengths*:
     - Fully tested and verified in `database/tests/concurrency/challenge_pool.py`.
     - Zero greenlet context-switching overhead or greenlet stack trace complexity.
     - Direct compatibility with psycopg 3 native C-extensions and Windows DLL hooks (`ensure_windows_libpq()`).
     - Straightforward transaction management, nested savepoint control, and deterministic connection pool checkin cleanup.
   - *Trade-offs*: Requires worker thread per active database query; requires careful sizing of AnyIO threadpool relative to `pool_size`.
2. **Asynchronous Execution (AsyncSession + AsyncAdaptedQueuePool)**:
   - *Mechanics*: FastAPI routes defined as `async def` await database calls directly on the asyncio event loop using `AsyncSession(bind=async_engine)`.
   - *Strengths*: High concurrency on I/O-bound wait states without occupying operating system worker threads.
   - *Trade-offs*:
     - Requires wrapping synchronous listeners (e.g. `on_checkin` RESET ALL) in async adapters.
     - Lazy loading is disabled in `AsyncSession`; all relationship navigation must use explicit eager loading (`selectinload`, `joinedload`) or greenlet run_sync, which can introduce silent runtime errors if not strictly standardized.

#### Architectural Recommendation:
- **Baseline Foundation (Wave 1)**: Standardize on **Synchronous `Session` via `QueuePool`** for all standard API endpoints, dependency injection, and background workers. FastAPI handles synchronous dependencies natively without blocking the main event loop when endpoint functions are declared as `def route(...)` or when executed inside thread workers.
- **Future-Proofing**: The backend session access contract must abstract the session interface so that individual high-throughput async endpoints or async streaming operations can utilize `AsyncSession` seamlessly if needed, using the identical model declarations and configuration variables.

### 3.2 Connection Pooling Architecture & Parameter Matrix
The connection pool manages physical PostgreSQL connections to eliminate the latency of establishing TCP handshakes and authentication for each HTTP request.

The pool configuration is governed by `DatabaseSettings` (`psychhub_db.core.config`):

| Parameter | Default Value | Environment Variable | Architectural Rationale |
|---|---|---|---|
| `pool_class` | `QueuePool` | N/A | Thread-safe FIFO connection queue holding a fixed pool of connections. |
| `pool_size` | `10` | `PSYCHHUB_DB_POOL_SIZE` | Base persistent connection pool kept open. Sized to handle steady-state traffic. |
| `max_overflow` | `20` | `PSYCHHUB_DB_MAX_OVERFLOW` | Maximum surge connections allowed above `pool_size`. Total maximum connections = 30. |
| `pool_timeout` | `30.0`s | `PSYCHHUB_DB_POOL_TIMEOUT` | Seconds to wait for an available connection before raising `sqlalchemy.exc.TimeoutError`. Prevents request threads from hanging indefinitely during pool exhaustion. |
| `pool_recycle` | `1800`s (30m) | `PSYCHHUB_DB_POOL_RECYCLE` | Reconnects connections older than 30 minutes to prevent drops from firewall/load balancer TCP idle timeouts. |
| `pool_pre_ping` | `True` | `PSYCHHUB_DB_POOL_PRE_PING` | Executes a lightweight `SELECT 1` ping upon checkout. Transparently recycles dropped or terminated connections without throwing 500 errors to callers. |
| `echo` | `False` | `PSYCHHUB_DB_ECHO` | SQL statement logging (restricted to dev/debug). |
| `echo_pool` | `False` | `PSYCHHUB_DB_ECHO_POOL` | Connection pool checkout/checkin diagnostic logging. |

### 3.3 Connection Pool Lifecycle Event Listeners
In `psychhub_db.core.engine`, three lifecycle listeners are attached to the pool to enforce system-level security:

```
[Physical Connect]
       │
       ▼
  on_connect() ──► SET timezone = 'UTC'; SET client_encoding = 'UTF8';
       │
       ▼
 [Pool Available]
       │
       ├──────── Checkout ────────► on_checkout() ──► Debug Logging
       │                                                    │
       │                                              (HTTP Request)
       │                                                    │
       ▼                                                    ▼
  on_checkin() ◄────── Return ──────────────────────────────┘
       │
       ├─► 1. connection.rollback() (Clear dangling transactions)
       ├─► 2. Execute in autocommit:
       │        RESET ALL;
       │        SELECT set_config('app.current_user_id', '', false),
       │               set_config('app.current_role', '', false),
       │               set_config('app.current_tenant_id', '', false);
       └─► 3. On Failure: connection_record.invalidate() (Prevent pool poisoning)
```

---

## 4. Transaction Boundaries & Unit of Work Architecture

### 4.1 FastAPI Dependency Injection Patterns
The session architecture provides two primary dependency injection providers in `psychhub_db.core.session`:

1. `get_db() -> Generator[Session, None, None]`:
   - Yields a plain `Session` instance.
   - Guaranteed closure in a `finally:` block.
   - Used for unauthenticated endpoints (health checks, public catalogue browsing).
2. `get_rls_db(user_id, role, tenant_id) -> Generator[Session, None, None]`:
   - Combines transaction management and RLS context injection.
   - Uses `transaction_context(user_id, role, tenant_id)` under the hood.
   - Used for authenticated user requests, ensuring all database operations occur with proper authorization and isolation.

### 4.2 Transaction Commit/Rollback Lifecycle
The transaction boundary maps directly to the HTTP request lifecycle:

```
FastAPI HTTP Request Received
       │
       ▼
Depends(get_rls_db)
       │
       ├─► Check out connection from QueuePool
       ├─► Begin Transaction: session.begin()
       ├─► Set Transaction-Local RLS Context:
       │     SELECT set_config('app.current_user_id', :uid, true), ...
       │
       ▼
Route Handler Executes Business Logic
       │
       ├─── [Success: 2xx Response] ───► Commit Transaction: session.commit()
       │                                        │
       └─── [Exception: 4xx/5xx/Error] ─► Rollback Transaction: session.rollback()
                                                │
                                                ▼
                                         Close Session: session.close()
                                                │
                                                ▼
                                         Return connection to Pool (Sanitized via on_checkin)
```

### 4.3 Read-Only Transaction Enforcement
When querying data without intent to mutate, `transaction_context(read_only=True)` provides two enforcement guarantees:
1. **Engine Level**: Executes `SET TRANSACTION READ ONLY;` in PostgreSQL, causing any `INSERT`, `UPDATE`, or `DELETE` statement to immediately abort with error code `25006` (`read_only_sql_transaction`).
2. **Context Manager Level**: Regardless of outcome, the context manager issues `trans_ctx.rollback()` on clean exit, guaranteeing zero state mutation.

### 4.4 Nested Savepoints (`begin_nested()`)
When complex operations require partial failure recovery (e.g. attempting to reserve a slot or processing batch items where one failure must not abort the entire batch), `transaction_context` detects if the session is already inside an active transaction:
- If `session.in_transaction()` is `True`: It executes `session.begin_nested()`, creating a PostgreSQL `SAVEPOINT`.
- If an exception occurs inside the inner block: Only the savepoint is rolled back (`ROLLBACK TO SAVEPOINT`), allowing the outer transaction to continue and commit cleanly.
- If the outer transaction aborts: All inner savepoints are automatically superseded and rolled back.

---

## 5. PostgreSQL Row-Level Security (RLS) Context Propagation

### 5.1 Mechanics of Transaction-Local GUCs
Row-Level Security policies in PostgreSQL evaluate row visibility based on session context. Rather than using dangerous string interpolation or global settings, `psychhub_db` uses PostgreSQL Grand Unified Configuration (GUC) variables with strict transaction scoping:

```sql
SELECT 
    set_config('app.current_user_id', :user_id, true),
    set_config('app.current_role', :role, true),
    set_config('app.current_tenant_id', :tenant_id, true);
```

#### Key Properties:
- **Parameterized Binds**: Bind parameters `:user_id`, `:role`, `:tenant_id` eliminate SQL injection risk.
- **Third Argument `is_local = true`**: Dictates that the configuration parameter applies **only to the current transaction**. The moment the transaction terminates (`COMMIT` or `ROLLBACK`), PostgreSQL automatically discards the setting.

### 5.2 RLS Policy Architecture & Tables Protected
In `database/src/psychhub_db/security/apply_rls.py`, all RLS policies are declared `AS RESTRICTIVE` and enforced with `FORCE ROW LEVEL SECURITY` (ensuring table owners cannot bypass them):

1. **`safeguarding_cases` & `safeguarding_evidence`**:
   - Access restricted to `super_admin` OR `safeguarding_officer` who has an active case assignment in `safeguarding_assignments`:
     ```sql
     USING (
         current_setting('app.current_role', true) = 'super_admin'
         OR (
             current_setting('app.current_role', true) = 'safeguarding_officer'
             AND EXISTS (
                 SELECT 1 FROM safeguarding_assignments sa
                 WHERE sa.case_id = safeguarding_cases.id
                   AND sa.officer_user_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
                   AND sa.is_active = TRUE
             )
         )
     )
     ```
   - Standard administrators and support staff are strictly blocked.
2. **`intake_responses`**:
   - Access restricted to `super_admin`, the client who submitted the intake, or the assigned professional with an active relationship in `client_professional_relationships`:
     ```sql
     USING (
         current_setting('app.current_role', true) = 'super_admin'
         OR EXISTS (
             SELECT 1 FROM intake_submissions sub
             WHERE sub.id = intake_responses.submission_id
               AND (
                   sub.client_user_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
                   OR EXISTS (
                       SELECT 1 FROM client_professional_relationships rel
                       JOIN professional_profiles pp ON pp.id = rel.professional_profile_id
                       WHERE rel.id = sub.relationship_id
                         AND pp.user_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
                         AND rel.status = 'active'
                   )
               )
         )
     )
     ```
3. **`consent_records`**:
   - Access restricted to `super_admin`, `compliance_officer`, or the individual user who owns the record.
4. **`credential_documents`**:
   - Access restricted to `super_admin`, `compliance_officer`, or the owning professional.

### 5.3 Proof of Zero Context Leakage across Connection Pooling
To guarantee that connection pooling never leaks tenant or user context between distinct HTTP requests, the connection pool employs a **two-layer defense-in-depth model**:
1. **Layer 1 (PostgreSQL Transaction Engine)**: Because all variables are set with `is_local=true`, PostgreSQL's internal transaction engine automatically reverts `app.current_user_id`, `app.current_role`, and `app.current_tenant_id` to empty/default upon transaction completion.
2. **Layer 2 (SQLAlchemy Pool Sanitization Listener)**: Even if a developer accidentally issues a non-local `SET app.current_user_id = '...'` (session-wide), the pool's `on_checkin` event listener immediately runs `RESET ALL` and clears custom GUCs in autocommit mode. If this fails, the connection is instantly invalidated and destroyed.

*Empirical Validation*: Confirmed in `database/tests/concurrency/challenge_pool.py` (Challenge 2) where a single physical connection (`pool_size=1, max_overflow=0`) was checked out and committed by User A, then immediately checked out by User B without context; User B observed empty settings (`None` / `""`) with 100% reliability.

---

## 6. Database Integrity, Advanced Constraints & Trigger Architecture

### 6.1 GiST Exclusion Constraint on Slot Reservations
Double-booking prevention is enforced at the database hardware/storage level rather than relying on application-level locks.
- **Extension**: `btree_gist`
- **Constraint Definition** (`031e6e8c762e_initial_schema.py:1301`):
  ```sql
  ALTER TABLE slot_reservations
  ADD CONSTRAINT ex_slot_reservations_no_overlap
  EXCLUDE USING gist (
      professional_profile_id WITH =,
      tstzrange(start_time, end_time) WITH &&
  )
  WHERE (status IN ('reserved', 'confirmed'));
  ```
- **Behavior**:
  - `WITH =`: Same professional profile.
  - `WITH &&`: Overlapping half-open timestamp range `[start, end)`.
  - `WHERE status IN ('reserved', 'confirmed')`: Expired or released slots are excluded from collision checks.
  - Adjacent slots (e.g. 10:00-11:00 and 11:00-12:00) do NOT overlap.
  - If an overlapping reservation is attempted, PostgreSQL immediately aborts the statement with error code `23P01` (`exclusion_violation`).

### 6.2 Custom Database Triggers

#### 1. Double-Entry Balanced Ledger Trigger (`trg_ledger_transaction_balance`)
- **Table**: `ledger_transactions` (BEFORE UPDATE)
- **Function**: `check_ledger_transaction_balance()`
- **Enforcement**: When `is_posted` transitions to `TRUE`, the trigger computes `SUM(debits)` and `SUM(credits)` across all linked `ledger_entries`. If total debits do not equal total credits, or if fewer than 2 entries exist, the trigger raises an uncatchable database exception.

#### 2. Posted Ledger Immutability Trigger (`trg_ledger_entry_immutable`)
- **Table**: `ledger_entries` (BEFORE UPDATE OR DELETE)
- **Function**: `enforce_posted_ledger_immutability()`
- **Enforcement**: Checks whether the parent `ledger_transaction` has `is_posted = TRUE`. If posted, any attempt to `UPDATE` or `DELETE` the entry is blocked with an exception. Only `voided_at` on the parent transaction can be updated via a reversing transaction.

#### 3. Pre-Recording Consent Trigger (`trg_check_recording_consent`)
- **Table**: `recordings` (BEFORE INSERT)
- **Function**: `check_recording_consent_before_insert()`
- **Enforcement**: Requires that the linked `recording_consent_id` exists in `recording_consents` with `decision = 'granted'`. Inserting video recording metadata without verified participant consent is impossible at the schema level.

### 6.3 Custom Domain Value Types (`psychhub_db.core.types`)
To prevent data contamination, `psychhub_db` provides custom SQLAlchemy type decorators:
1. `StrictNumeric`: Rejects Python `float` values (which introduce binary floating point drift). Accepts only `decimal.Decimal`, strings, or integers, and applies Banker's Rounding (`ROUND_HALF_EVEN`) to exactly 2 decimal places.
2. `CurrencyCode`: Normalizes strings to uppercase 3-letter alphabetic codes (ISO 4217). Prohibits invalid formats.
3. `Money`: Composite value object combining `amount: Decimal` and `currency: str` with built-in addition/subtraction safety checks preventing cross-currency operations.
4. `DateTimeRange`: Serializes datetime tuples or psycopg `Range` objects to PostgreSQL `tstzrange` enforcing half-open `[)` boundaries and UTC normalization.
5. `UTCDateTime`: Guarantees that naive datetime objects in Python are localized to UTC before storing as PostgreSQL `TIMESTAMPTZ`.

---

## 7. Error Handling & Database-to-Domain Exception Mapping

Database driver errors must never leak verbatim to client responses. Instead, low-level SQLAlchemy and psycopg exceptions must be trapped and translated into standard backend domain exceptions.

### 7.1 PostgreSQL Error Code Taxonomy & Domain Mapping

| PostgreSQL SQLSTATE | Driver / SQLAlchemy Exception | Typical Scenario | Backend Domain Exception | HTTP Status |
|---|---|---|---|---|
| `23505` (`unique_violation`) | `sqlalchemy.exc.IntegrityError` | Duplicate user email, duplicate reference, repeated webhook idempotency key | `ConflictException` | `409 Conflict` |
| `23503` (`foreign_key_violation`) | `sqlalchemy.exc.IntegrityError` | Referenced user, category, or profile does not exist | `EntityNotFoundException` / `ReferenceIntegrityException` | `404 Not Found` / `422 Unprocessable` |
| `23514` (`check_violation`) | `sqlalchemy.exc.IntegrityError` | Negative price, invalid enum string, unbalanced net earning | `ValidationException` / `DomainInvariantException` | `422 Unprocessable` |
| `23502` (`not_null_violation`) | `sqlalchemy.exc.IntegrityError` | Missing mandatory database column | `ValidationException` | `422 Unprocessable` |
| `23P01` (`exclusion_violation`) | `sqlalchemy.exc.IntegrityError` | Overlapping booking slot reservation for professional (`ex_slot_reservations_no_overlap`) | `SlotUnavailableConflictException` | `409 Conflict` |
| `40001` (`serialization_failure`) | `sqlalchemy.exc.DBAPIError` / `OperationalError` | Concurrent transaction conflict / deadlock under high contention | `ConcurrentModificationException` (Retryable) | `409 Conflict` / `503 Service Unavailable` with `Retry-After` |
| `40P01` (`deadlock_detected`) | `sqlalchemy.exc.DBAPIError` | PostgreSQL detected circular lock wait | `DeadlockException` (Retryable) | `409 Conflict` with `Retry-After` |
| `25006` (`read_only_sql_transaction`) | `sqlalchemy.exc.DBAPIError` | Attempted write inside `read_only=True` transaction | `ReadOnlyViolationException` | `403 Forbidden` |
| `57014` (`query_canceled`) | `sqlalchemy.exc.DBAPIError` | Query timeout exceeded statement execution limit | `QueryTimeoutException` | `504 Gateway Timeout` |
| `N/A` (QueuePool Timeout) | `sqlalchemy.exc.TimeoutError` | All 30 pool connections exhausted and queue timed out | `DatabaseConnectionExhaustionException` | `503 Service Unavailable` with `Retry-After: 5` |

---

## 8. Comprehensive Model Inventory Across 7 Platform Domains

All 85 models inherit from `Base` (`psychhub_db.core.base.Base`) and adhere to standard naming conventions. All primary keys use `UUIDPrimaryKeyMixin` (UUID v4) and timestamps use `TimestampMixin` (`TIMESTAMPTZ`).

```
                              Master Base (DeclarativeBase)
                                           │
         ┌──────────────┬──────────────┬───┴──────────┬──────────────┬──────────────┐
         ▼              ▼              ▼              ▼              ▼              ▼
     Domain 1       Domain 2       Domain 3       Domain 4       Domain 5       Domain 6 & 7
   Identity &     Professional    Marketplace     Engagements,    Payments,    Administration,
     Access       Verification    & Learning    Intake & Booking   Finance    Safeguarding, Audit
    (8 Models)     (9 Models)     (11 Models)     (15 Models)    (16 Models)     (26 Models)
```

### Domain 1: Identity, Accounts & Access (`psychhub_db.models.identity`) — 8 Models
1. `User` (`users`): Root credentials, email, verification flags, account status, locking.
2. `UserProfile` (`user_profiles`): Demographic data, names, age bracket, timezone, locale.
3. `Role` (`roles`): System and platform RBAC roles (`super_admin`, `professional`, etc.).
4. `UserRole` (`user_roles`): Many-to-many relationship assigning roles to users.
5. `AuthSession` (`auth_sessions`): Active JWT/refresh session tokens, revocation state.
6. `EmailVerification` (`email_verifications`): Verification tokens and expiry for email onboarding.
7. `AccountStatusHistory` (`account_status_history`): Audit trail of account lifecycle transitions.
8. `SecurityEvent` (`security_events`): Security events (failed logins, password resets, suspicious IP).

### Domain 2: Professionals & Verification (`psychhub_db.models.professionals`) — 9 Models
1. `ProfessionalCategory` (`professional_categories`): Clinical classifications (Psychologist, Psychiatrist, etc.).
2. `ProfessionalProfile` (`professional_profiles`): Directory listing, hourly rates, bio, publishing flag.
3. `ProfessionalApplication` (`professional_applications`): Onboarding submission and verification status.
4. `ApplicationReview` (`application_reviews`): Administrative review actions and decisions.
5. `ProfessionalCredential` (`professional_credentials`): Licenses, degrees, accreditation certificates.
6. `CredentialDocument` (`credential_documents`): Storage reference pointers for uploaded credentials in Cloudflare R2 (metadata only).
7. `CredentialVerification` (`credential_verifications`): Verification log by compliance officers.
8. `ProfessionalAuthorization` (`professional_authorizations`): Explicit platform practice authorization and expiry.
9. `ProfessionalService` (`professional_services`): Bookable service types, durations, and pricing.

### Domain 3: Marketplace & Learning (`psychhub_db.models.marketplace`, `psychhub_db.models.learning`) — 11 Models
1. `Programme` (`programmes`): Educational courses, pricing, difficulty, publication status.
2. `Module` (`modules`): Curriculum modules within a programme.
3. `Lesson` (`lessons`): Individual lessons, content references, video duration, preview flags.
4. `Resource` (`resources`): Downloadable PDF/worksheet assets.
5. `ResourceAttachment` (`resource_attachments`): Polymorphic attachment linking resources to lessons/programmes.
6. `PriceHistory` (`price_history`): Price audit history for programmes.
7. `PublicationHistory` (`publication_history`): Moderation publication state transitions.
8. `Enrolment` (`enrolments`): User programme enrolments and completion status.
9. `ProgrammeProgress` (`programme_progress`): Percentage completion and lesson count aggregates.
10. `ModuleProgress` (`module_progress`): Module-level progress tracking.
11. `LessonProgress` (`lesson_progress`): Lesson-level completion state and playback seconds.

### Domain 4: Engagements, Intake & Bookings (`psychhub_db.models.engagements`, `psychhub_db.models.bookings`) — 15 Models
1. `ClientProfessionalRelationship` (`client_professional_relationships`): Therapeutic pairing and state.
2. `IntakeForm` (`intake_forms`): Intake questionnaire templates.
3. `IntakeQuestion` (`intake_questions`): Form questions, answer types, and ordering.
4. `IntakeSubmission` (`intake_submissions`): Client intake submission events.
5. `IntakeResponse` (`intake_responses`): Confidential client answers (protected by RLS).
6. `ConsentType` (`consent_types`): Regulatory consent classifications.
7. `ConsentVersion` (`consent_versions`): Versioned legal text for consent agreements.
8. `ConsentRecord` (`consent_records`): User consent grant/withdrawal log (protected by RLS).
9. `SlotReservation` (`slot_reservations`): Temporary 15-minute slot holds (protected by GiST exclusion constraint).
10. `Booking` (`bookings`): Confirmed session reservations with price snapshot.
11. `SessionModel` (`sessions`): Actual therapy session execution records.
12. `VideoMeeting` (`video_meetings`): Video room metadata (Jitsi/LiveKit).
13. `MeetingParticipant` (`meeting_participants`): Attendance tracking and join/leave times.
14. `RecordingConsent` (`recording_consents`): Explicit consent log for video recording.
15. `RecordingMetadata` (`recordings`): Storage pointer to Cloudflare R2 video recording (guarded by pre-check trigger).

### Domain 5: Payments, Subscriptions & Finance (`psychhub_db.models.payments`, `psychhub_db.models.finance`) — 16 Models
1. `PaymentProvider` (`payment_providers`): Integration registry (M-Pesa STK, B2C, Card).
2. `Payment` (`payments`): Initiated transactions, reference codes, status.
3. `ProviderEvent` (`provider_events`): Ingress webhook callbacks with unique idempotency keys.
4. `FinancialObligation` (`financial_obligations`): Debtors, target items, due amounts.
5. `PaymentAllocation` (`payment_allocations`): M:N mapping of payments to obligations.
6. `Refund` (`refunds`): Refund requests, processing states, approval tracking.
7. `SubscriptionPlan` (`subscription_plans`): Professional subscription tiers (Basic, Standard, Premium).
8. `ProfessionalSubscription` (`professional_subscriptions`): Professional active billing periods.
9. `CommissionRule` (`commission_rules`): Platform percentage and fixed commission formulas.
10. `ProfessionalEarning` (`professional_earnings`): Calculated earnings (gross, commission, fee, net).
11. `LedgerAccount` (`ledger_accounts`): Double-entry Chart of Accounts (Assets, Liabilities, Equity, Revenue, Expense).
12. `LedgerTransaction` (`ledger_transactions`): Balanced journal transactions (guarded by balancing trigger).
13. `LedgerEntry` (`ledger_entries`): Individual debit/credit lines (guarded by immutability trigger).
14. `Payout` (`payouts`): Payout batches to professionals via M-Pesa B2C.
15. `PayoutItem` (`payout_items`): Earning lines bundled into a payout batch.
16. `ReconciliationRecord` (`reconciliation_records`): Periodic financial reconciliation balances.

### Domain 6: Administration, Safeguarding & Support (`psychhub_db.models.administration`) — 18 Models
1. `SafeguardingCase` (`safeguarding_cases`): Highly confidential safeguarding incidents (isolated by RLS).
2. `SafeguardingAssignment` (`safeguarding_assignments`): Assignment of designated safeguarding officers.
3. `SafeguardingEvidence` (`safeguarding_evidence`): Case artifacts in Cloudflare R2 (isolated by RLS).
4. `SafeguardingEvent` (`safeguarding_events`): Immutable case audit timeline.
5. `SupportTicket` (`support_tickets`): User support requests.
6. `TicketMessage` (`ticket_messages`): Public support responses and private internal staff notes.
7. `TicketAssignment` (`ticket_assignments`): Support agent assignment tracking.
8. `Complaint` (`complaints`): Formal grievances against users or professionals.
9. `ComplaintReview` (`complaint_reviews`): Administrative review and disciplinary actions.
10. `ModerationCase` (`moderation_cases`): Flagged marketplace programmes or profiles.
11. `ModerationAction` (`moderation_actions`): Actions taken by moderators (approve, reject, warn).
12. `NotificationTemplate` (`notification_templates`): Multi-channel notification templates.
13. `NotificationTemplateVersion` (`notification_template_versions`): Versioned notification templates.
14. `Notification` (`notifications`): Rendered user notifications.
15. `NotificationDelivery` (`notification_deliveries`): Multi-channel delivery tracking (In-app, Email, SMS).
16. `PlatformSetting` (`platform_settings`): Dynamic system configuration parameters.
17. `Announcement` (`announcements`): System broadcast banners.
18. `AdministrativeAction` (`administrative_actions`): Auditable administrative staff action log.

### Domain 7: Audit, Privacy & Data Governance (`psychhub_db.models.audit`) — 8 Models
1. `AuditEvent` (`audit_events`): Master append-only audit trail with correlation IDs.
2. `SensitiveAccessEvent` (`sensitive_access_events`): Dedicated logging of access to confidential clinical/safeguarding records.
3. `PrivacyNoticeVersion` (`privacy_notice_versions`): Versioned privacy policies under Kenya DPA / GDPR.
4. `PrivacyAcknowledgement` (`privacy_acknowledgements`): User acknowledgement records with IP address.
5. `DataRetentionHold` (`data_retention_holds`): Legal and safeguarding holds preventing automated data purge.
6. `DataSubjectRequest` (`data_subject_requests`): User rights requests (erasure, access, portability).
7. `DataSubjectRequestEvent` (`data_subject_request_events`): DSR processing milestone timeline.
8. `DataLifecycleEvent` (`data_lifecycle_events`): Automated data retention lifecycle actions (archived, anonymized, purged).

---

## 9. Specification Input: Deliverable 4 (Database Integration Architecture Diagram)

```
+===================================================================================================+
|                                    PSYCHHUB FASTAPI APPLICATION                                    |
+===================================================================================================+
                                    │                           │
                   Public Routes / Anonymous         Authenticated User Requests
                                    │                           │
                                    ▼                           ▼
                           Depends(get_db)             Depends(get_rls_db)
                                    │                           │
                                    │                 [Extract JWT Claims]
                                    │             (user_id, role, tenant_id)
                                    │                           │
                                    ▼                           ▼
                        ┌───────────────────────────────────────────────┐
                        │      psychhub_db.core.session MODULE          │
                        │                                               │
                        │  transaction_context(user_id, role, tenant)   │
                        └───────────────────────┬───────────────────────┘
                                                │
                                                ▼
                        ┌───────────────────────────────────────────────┐
                        │    SQLAlchemy 2.x SessionLocal / Session      │
                        │  - autoflush = False                          │
                        │  - expire_on_commit = False                   │
                        │  - join_transaction_mode = create_savepoint   │
                        └───────────────────────┬───────────────────────┘
                                                │
                                                ▼
+===================================================================================================+
|                              CONNECTION POOL & SECURITY LIFECYCLE                                 |
+===================================================================================================+
  QueuePool (Size: 10, Max Overflow: 20, Pool Timeout: 30s, Pool Recycle: 1800s, Pre-Ping: True)
                                                │
       ┌──────────────── Checkout ──────────────┴─────────────── Return ────────────────┐
       │                                                                                │
       ▼                                                                                ▼
  on_checkout()                                                                    on_checkin()
  [Telemetry / Logging]                                                ┌─────────────────────────────────┐
                                                                       │ 1. dbapi_connection.rollback()  │
                                                                       │ 2. Autocommit execute:          │
                                                                       │    - RESET ALL;                 │
                                                                       │    - Clear app.* GUCs           │
                                                                       │ 3. On Failure: Invalidate Conn  │
                                                                       └─────────────────────────────────┘
                                                │
                                                ▼
+===================================================================================================+
|                                  PHYSICAL POSTGRESQL 18 ENGINE                                    |
+===================================================================================================+
                                                │
                                    [Transaction Boundary]
                                                │
                         ┌──────────────────────┴──────────────────────┐
                         ▼                                             ▼
                 set_config(...)                              Database Operations
          set_config('app.current_user_id', ..., true)        - Direct ORM queries
          set_config('app.current_role', ..., true)           - Savepoints: SAVEPOINT
          set_config('app.current_tenant_id', ..., true)      - Read-Only: SET TX READ ONLY
                         │                                             │
                         ▼                                             ▼
       ┌───────────────────────────────────┐         ┌───────────────────────────────────┐
       │     RESTRICTIVE RLS POLICIES      │         │   HARD SCHEMA CONSTRAINTS & TRG   │
       │  - safeguarding_cases             │         │  - ex_slot_reservations_no_overlap│
       │  - safeguarding_evidence          │         │    (btree_gist exclusion)         │
       │  - intake_responses               │         │  - trg_ledger_transaction_balance │
       │  - consent_records                │         │  - trg_ledger_entry_immutable     │
       │  - credential_documents           │         │  - trg_check_recording_consent    │
       └───────────────────────────────────┘         └───────────────────────────────────┘
                                                │
                       [Transaction Finalization: COMMIT or ROLLBACK]
                                                │
                                                ▼
                                   PostgreSQL Auto-Discards 
                                Transaction-Local Configuration
```

---

## 10. Specification Input: Contract 1 (Database Session & Transaction Access Contract)

### 10.1 Contract Identifier & Governance
- **Contract Name**: `DatabaseSessionAccessContract`
- **Version**: `1.0.0`
- **Owner**: Group A (Agent A02 — Database Integration & Transaction Architecture)
- **Target Consumers**: Group B (Identity), Group C (Marketplace), Group D (Engagements & Bookings), Group E (Finance & Payments), Group F (Admin, Moderation, Operations)
- **Import Location**: `from psychhub_db.core import get_db, get_rls_db, transaction_context`

### 10.2 Typed Python Interface Signatures

```python
from contextlib import contextmanager
from typing import Generator, Optional
from uuid import UUID
from sqlalchemy.orm import Session

def get_db() -> Generator[Session, None, None]:
    """
    FastAPI dependency yielding an unscoped, plain database session.
    
    Guarantees:
    - Automatically checks out connection from QueuePool.
    - Session is closed and connection returned to pool in finally block.
    - Intended for unauthenticated or public read-only requests.
    """
    ...

def get_rls_db(
    user_id: Optional[UUID | str] = None,
    role: Optional[str] = None,
    tenant_id: Optional[UUID | str] = None,
) -> Generator[Session, None, None]:
    """
    FastAPI dependency yielding a transaction-scoped session with Row-Level Security context.
    
    Guarantees:
    - Injects 'app.current_user_id', 'app.current_role', 'app.current_tenant_id' via set_config(..., is_local=true).
    - Commits automatically if the request handler completes without exception.
    - Rolls back automatically if any unhandled exception is raised.
    - Connection is sanitized upon checkin via RESET ALL.
    """
    ...

@contextmanager
def transaction_context(
    user_id: Optional[UUID | str] = None,
    role: Optional[str] = None,
    tenant_id: Optional[UUID | str] = None,
    session: Optional[Session] = None,
    read_only: bool = False,
) -> Generator[Session, None, None]:
    """
    Python context manager for explicit programmatic transaction boundaries.
    
    Guarantees:
    - If session is None: Instantiates a new Session, commits on exit, and closes on termination.
    - If session is provided and already in a transaction: Creates a nested SAVEPOINT via session.begin_nested().
    - If read_only=True: Enforces 'SET TRANSACTION READ ONLY' and forces a rollback on exit.
    """
    ...
```

### 10.3 Standardized FastAPI Integration Examples

#### Example 1: Standard Authenticated Mutation Route (Unit of Work)
```python
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from psychhub_db.core import get_rls_db
from psychhub_db.models.bookings import Booking, SlotReservation

router = APIRouter()

@router.post("/bookings", status_code=status.HTTP_201_CREATED)
def create_booking(
    request: BookingCreateRequest,
    # Authenticated principal dependency provided by Group B:
    current_user: AuthPrincipal = Depends(get_current_user),
    # RLS-scoped database session provided by Contract 1:
    db: Session = Depends(get_rls_db),
):
    # Context variables app.current_user_id and app.current_role are already active
    # The entire block runs inside an open transaction
    booking = BookingService.confirm_booking(db, client_id=current_user.id, request=request)
    # On clean function return -> session.commit() is executed automatically by dependency
    return booking
```

#### Example 2: Explicit Read-Only Transaction Context
```python
from psychhub_db.core import transaction_context
from psychhub_db.models.administration import SafeguardingCase

def get_safeguarding_case_report(case_id: UUID, officer_user_id: UUID) -> CaseReportDTO:
    # Forces READ ONLY transaction and auto-rollback on exit
    with transaction_context(user_id=officer_user_id, role="safeguarding_officer", read_only=True) as sess:
        case = sess.get(SafeguardingCase, case_id)
        if not case:
            raise CaseNotFoundException(f"Case {case_id} not found or access denied")
        return CaseReportDTO.from_orm(case)
```

#### Example 3: Nested Transaction Savepoint (Partial Failure Handling)
```python
from psychhub_db.core import transaction_context

def process_batch_payments(db: Session, payment_requests: list[PaymentDTO]):
    # Outer root transaction is already active on db
    for req in payment_requests:
        try:
            # Inner context manager detects active transaction -> creates SAVEPOINT
            with transaction_context(session=db) as sub_tx:
                PaymentEngine.process_single(sub_tx, req)
                # Successful item releases savepoint into outer transaction
        except PaymentProcessingError as err:
            # Failure inside sub_tx only rolls back to SAVEPOINT!
            # Outer transaction continues undisturbed
            logger.warning("Failed processing payment %s: %s", req.id, err)
            record_failure_log(db, req.id, str(err))
```

---

## 11. Conclusion & Implementation Readiness

The `psychhub_db` package is fully realized, functionally complete, and empirically validated. The backend engineering team can immediately adopt the package with 100% confidence:
- **No ORM Model Duplication**: Direct imports of all 85 models from `psychhub_db.models.*`.
- **No Alembic Divergence**: Database schema is mastered by `database/alembic/versions/031e6e8c762e_initial_schema.py`.
- **Guaranteed Security & Isolation**: Verified RLS propagation and pool sanitization prevent context contamination across threads.
- **Robust Integrity**: Concurrency exclusion constraints and double-entry balancing triggers operate autonomously at the PostgreSQL storage layer.
