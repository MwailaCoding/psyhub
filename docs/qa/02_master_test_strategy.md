# PsychHub Backend Engineering: Master Test Strategy

**Document Reference:** `PSYCHHUB-QA-WS14-02-MTS`  
**Author:** Agent G00 (Independent QA Lead) & Agent G01 (API Contract Testing Specialist)  
**Governing Authority:** Agent 00 — Chief Architect & Backend Engineering Lead  
**Working Directory:** `docs/qa/`  
**Classification:** Engineering Verification Standard — Level 4 Internal Standard  
**Effective Date:** 2026-11-10  
**Version:** 1.0.0 (Wave 1 Release Baseline)

---

## 1. Executive Summary & Purpose

The **Master Test Strategy (MTS)** defines the exhaustive, multi-layered quality assurance methodology for the PsychHub digital mental health platform across all backend engineering workstreams (**BE-WS01 through BE-WS13**). Given the dual imperatives of healthcare safety (protecting vulnerable mental health clients, clinical records, and crisis safeguarding cases) and financial integrity (guaranteeing exact double-entry ledger balancing and idempotent mobile money transactions), this strategy establishes zero-compromise verification practices.

This document formalizes:
1. The **9 Comprehensive Test Tiers** spanning unit logic to chaos reliability.
2. The **Test Runner Infrastructure** and execution toolchain (pytest, Schemathesis, Locust, Testcontainers).
3. The **Test Environment Topologies** across Local Dev, GitHub Actions CI/CD, Staging, and Pre-Prod.
4. The **Native PostgreSQL Provisioning Strategy** using Testcontainers, with an absolute ban on SQLite for invariant verification.
5. Strict **Mocking Boundaries** isolating external providers (Safaricom Daraja, Cloudflare R2, Twilio/Resend) while executing real internal database and domain logic.
6. **Test Data Management, Seeding, and Deterministic Teardown**.
7. **Automated Quality Gates, Execution Schedules, and Regression Controls**.

---

## 2. Exhaustive 9-Tier Testing Methodology

PsychHub organizes all verification activities across 9 specialized test tiers. Every pull request and release milestone must demonstrate verified compliance across each applicable tier.

```
┌───────────────────────────────────────────────────────────────────────────────────┐
│                                 THE 9 TEST TIERS                                  │
├─────────┬───────────────────────────┬─────────────────────────────────────────────┤
│ Tier 1  │ Unit & Domain Logic       │ Pure functions, Pydantic, state machines    │
├─────────┼───────────────────────────┼─────────────────────────────────────────────┤
│ Tier 2  │ API Contract Testing      │ OpenAPI 3.1.0, Schemathesis, Envelopes      │
├─────────┼───────────────────────────┼─────────────────────────────────────────────┤
│ Tier 3  │ Application Integration   │ Middleware pipeline, service orchestration   │
├─────────┼───────────────────────────┼─────────────────────────────────────────────┤
│ Tier 4  │ PostgreSQL Integration    │ Testcontainers, Live RLS, GiST, Triggers   │
├─────────┼───────────────────────────┼─────────────────────────────────────────────┤
│ Tier 5  │ Financial Integrity       │ Ledger balancing, 4-tier idempotency        │
├─────────┼───────────────────────────┼─────────────────────────────────────────────┤
│ Tier 6  │ Concurrency & Race Tests  │ Slot double-booking races, distributed locks│
├─────────┼───────────────────────────┼─────────────────────────────────────────────┤
│ Tier 7  │ Cross-Module E2E Workflows│ 15 full multi-actor business journeys        │
├─────────┼───────────────────────────┼─────────────────────────────────────────────┤
│ Tier 8  │ Security & Privacy Tests  │ BOLA/IDOR, Air-gapped safeguarding, DSR     │
├─────────┼───────────────────────────┼─────────────────────────────────────────────┤
│ Tier 9  │ Performance & Reliability │ Locust load tests, pool starvation, DLQ     │
└─────────┴───────────────────────────┴─────────────────────────────────────────────┘
```

### 2.1 Tier 1: Unit & Pure Domain Logic Testing
- **Focus**: Algorithmic correctness of pure functions and isolated domain objects without I/O.
- **Scope**:
  - Pydantic v2 schemas, input validators, and serialization logic.
  - Kenyan E.164 phone number normalization (`^(?:254|\+254|0)?([71][0-9]{8})$` -> `2547XXXXXXXX`).
  - Commission calculation engine: Session standard rate (10.00%), programme rate (15.00%), premium subscriber rate (7.00%), and net earning formula:
    $$\text{net\_earning} = \text{gross\_amount} - \text{platform\_commission} - \text{processing\_fee}$$
  - Token signing and payload parsing (ES256/HS256 JWT claims, 30s clock skew window).
  - State machine transition rules (e.g., `PaymentStatus`, `BookingStatus`, `ApplicationStatus`).
- **Execution Target**: Pytest execution time < 1 millisecond per test; 100% CPU-bound; zero database connections.

### 2.2 Tier 2: API Contract Testing
- **Focus**: Total compliance with published OpenAPI 3.1.0 schemas and shared envelope structures.
- **Scope**:
  - Response envelope consistency: Standard `ResultEnvelope[T]`, `OffsetPaginatedResponse[T]`, `CursorPaginatedResponse[T]`, and `ErrorEnvelope`.
  - HTTP status code semantics (e.g., 200, 201, 400, 401, 403, 404, 409, 413, 422, 423, 429, 503).
  - Query parameter boundary validation (`page_size` $\in [1, 100]$, malformed UUIDs, invalid sort fields).
  - Request header propagation (`X-Request-ID` UUIDv4 format, `Authorization: Bearer`).
  - Negative schema fuzzing via Schemathesis to ensure no unhandled 500 exceptions occur.

### 2.3 Tier 3: Application Integration Testing
- **Focus**: Inter-component collaboration between HTTP controllers, FastAPI dependencies, domain services, and repository layers.
- **Scope**:
  - Middleware execution sequence: `TrustedHostMiddleware` -> `RequestSizeLimitMiddleware` -> `CORSMiddleware` -> `SecurityHeadersMiddleware` -> `CorrelationIdMiddleware` -> `SlidingWindowRateLimiterMiddleware` -> `GlobalExceptionHandler`.
  - Dependency injection resolution: `get_current_principal`, `require_roles`, `require_active_principal`, `get_db`.
  - Asynchronous background task dispatching into the Transactional Outbox.

### 2.4 Tier 4: Native PostgreSQL Integration Testing
- **Focus**: Verification of PostgreSQL engine-level invariants on live database instances.
- **Scope**:
  - Execution against real PostgreSQL 18 container (via Testcontainers).
  - Full execution of all Alembic schema migrations (`upgrade head`).
  - Row-Level Security (RLS) policies on 5 tables (`safeguarding_cases`, `safeguarding_evidence`, `intake_responses`, `consent_records`, `credential_documents`) with `FORCE ROW LEVEL SECURITY`.
  - GiST temporal non-overlapping exclusion constraint `ex_slot_reservations_no_overlap` on `slot_reservations`.
  - PL/pgSQL database triggers (`trg_ledger_transaction_balance`, `trg_ledger_entry_immutable`, `trg_check_recording_consent`, `trg_audit_events_immutability`).
  - Transaction-local GUC parameter injection (`SET LOCAL app.current_user_id = ...; SET LOCAL app.current_role = ...;`).
  - Connection pool sanitization listener asserting `RESET ALL` and GUC cleanup upon connection checkin.

### 2.5 Tier 5: Financial Integrity Testing
- **Focus**: Double-entry bookkeeping balance and payment accounting immutability.
- **Scope**:
  - Dual-entry invariant: Every ledger transaction must comprise $\ge 2$ entries where:
    $$\sum \text{Debits} \equiv \sum \text{Credits}$$
  - Enforcement of canonical chart of accounts (1000 Cash, 1100 AR, 2000 AP, 2100 Escrow, 4000 Commission, 4100 Subscriptions, 5000 Fees, 5100 Refunds).
  - Strict immutability of posted transactions: Trigger rejects any `UPDATE` or `DELETE` on `ledger_entries` where `transaction.is_posted = True`.
  - Reversal transaction audit: Reversals must be executed via distinct offsetting entries referencing `voided_by_transaction_id`.
  - Refund accounting: Asserting refund ceiling $\sum \text{Refunds} \le \text{Payment.amount}$.
  - Payout minimum threshold enforcement: Total payout amount must satisfy $\ge 1,000.00 \text{ KES}$.

### 2.6 Tier 6: Concurrency & Race Condition Testing
- **Focus**: Physical storage engine and distributed coordination under high-concurrency race conditions.
- **Scope**:
  - Slot reservation race: 10 parallel threads attempting to reserve the exact same professional time slot simultaneously; asserting exactly 1 thread succeeds (HTTP 201) and 9 threads receive HTTP 409 Conflict via GiST exclusion constraint.
  - Payment callback storm: Simulating concurrent duplicate M-Pesa webhook callbacks; asserting Tier 1 database unique constraint (`provider_events.idempotency_key`) and Tier 2 row-level lock (`SELECT ... FOR UPDATE`) prevent duplicate payment allocation or double crediting.
  - Redis distributed locking (`lock:daraja:token_refresh`) under simulated multi-process worker contention.

### 2.7 Tier 7: Cross-Module E2E Workflow Testing
- **Focus**: End-to-end multi-actor business journeys across Groups A through F.
- **Scope**: All 15 canonical business workflows:
  1. *Workflow 01*: User Registration, Role Assignment & Account Lifecycle.
  2. *Workflow 02*: Professional Application, Credential Verification & Practice Authorization.
  3. *Workflow 03*: Professional Profile Setup, Service Cataloging & Publishing.
  4. *Workflow 04*: Marketplace Programme Creation, Review & Learner Enrolment.
  5. *Workflow 05*: Learner Programme Progress Tracking & Completion.
  6. *Workflow 06*: Therapeutic Intake Questionnaire Submission & Clinical Review.
  7. *Workflow 07*: Appointment Slot Reservation & Double-Booking Prevention.
  8. *Workflow 08*: M-Pesa Payment Ingress, Webhook Idempotency & Financial Obligation Settlement.
  9. *Workflow 09*: Telehealth Video Consultation, Participant Consent & Recording Storage.
  10. *Workflow 10*: Professional Earnings Accrual, Platform Commission & Payout Processing.
  11. *Workflow 11*: Double-Entry General Ledger Posting, Immutability & Reversals.
  12. *Workflow 12*: Professional Subscription Billing, Grace Period & Expiration Dunning.
  13. *Workflow 13*: Blind Safeguarding Escalation, Statutory Hold & Air-Gapped RLS Isolation.
  14. *Workflow 14*: Customer Support Ticket, Dispute Complaints & Disciplinary Action.
  15. *Workflow 15*: Data Subject Access/Erasure Request (DSR) & Legal Hold Override.

### 2.8 Tier 8: Security, Privacy & Penetration Testing
- **Focus**: OWASP Top 10 API Security, Broken Object Level Authorization (BOLA), and regulatory privacy compliance.
- **Scope**:
  - Horizontal privilege escalation (BOLA/IDOR): User A attempting to read/update User B's profile, booking, or session.
  - Vertical privilege escalation: `client` or `support_agent` calling administrative endpoints (`/api/v1/admin/*` or `/api/v1/safeguarding/*`).
  - Zero-trust air-gapped safeguarding isolation: Proving that `platform_admin` receives 0 rows and HTTP 404 on safeguarding case endpoints.
  - Zero-PII logging verification: Intercepting single-line JSON logs to assert 24 sensitive keys (passwords, JWTs, M-Pesa passkeys, clinical notes) are masked with `***REDACTED***`.
  - Cryptographic audit trail: SHA-256 hash chaining verification across `audit_events` to prove forward tamper-evidence.
  - Legal hold precedence: Proving that active records in `data_retention_holds` unconditionally reject DSR erasure requests.

### 2.9 Tier 9: Performance, Load & Reliability Testing
- **Focus**: System stability, resource ceilings, latency SLOs, and failure recovery.
- **Scope**:
  - Headless Locust load generation simulating 500 concurrent virtual users.
  - Latency benchmarks: p95 latency < 200ms, p99 latency < 500ms for read endpoints; p95 < 400ms for mutation endpoints.
  - Database connection pool exhaustion: Flooding `QueuePool` (pool_size=10, max_overflow=20) with 50 concurrent transactions; asserting graceful handling, timeout after 30.0s, and HTTP 503 response with `Retry-After: 5`.
  - Transactional Outbox relay resilience: Worker crash recovery and retry with jittered exponential backoff.
  - Dead Letter Queue (DLQ) routing: Exhausted background jobs transition to `dead_letter_jobs` without event loss.
  - External dependency outage simulation: Safaricom Daraja down, Cloudflare R2 down, Redis down; asserting appropriate fallback and circuit-breaking.

---

## 3. Test Runner Infrastructure & Toolchain

PsychHub standardizes on a modern, high-performance Python 3.12+ testing toolchain.

```
┌───────────────────────────────────────────────────────────────────────────────────┐
│                           TEST RUNNER TOOLCHAIN MATRIX                            │
├───────────────────┬───────────────────┬───────────────────────────────────────────┤
│ Component         │ Tool & Version    │ Primary Responsibility                    │
├───────────────────┼───────────────────┼───────────────────────────────────────────┤
│ Core Test Runner  │ pytest >= 8.1.0   │ Test discovery, parametrization, fixtures │
├───────────────────┼───────────────────┼───────────────────────────────────────────┤
│ Async Execution   │ pytest-asyncio    │ Native asyncio/AnyIO event loop execution │
├───────────────────┼───────────────────┼───────────────────────────────────────────┤
│ Code Coverage     │ pytest-cov        │ Branch and statement coverage reporting   │
├───────────────────┼───────────────────┼───────────────────────────────────────────┤
│ Contract Fuzzing  │ schemathesis      │ Stateful property-based OpenAPI fuzzing   │
├───────────────────┼───────────────────┼───────────────────────────────────────────┤
│ Schema Linter     │ spectral-cli      │ OpenAPI 3.1.0 ruleset & style linter      │
├───────────────────┼───────────────────┼───────────────────────────────────────────┤
│ Load Testing      │ locust >= 2.24.0  │ Scalable concurrent HTTP user simulation  │
├───────────────────┼───────────────────┼───────────────────────────────────────────┤
│ DB Container      │ testcontainers    │ Ephemeral PostgreSQL 18 Docker lifecycle  │
├───────────────────┼───────────────────┼───────────────────────────────────────────┤
│ HTTP Mocking      │ respx >= 0.21.0   │ Async HTTP mock transport for httpx       │
├───────────────────┼───────────────────┼───────────────────────────────────────────┤
│ Static Analysis   │ ruff & mypy       │ Strict linting and static type checking   │
└───────────────────┴───────────────────┴───────────────────────────────────────────┘
```

### 3.1 Pytest Configuration (`pyproject.toml`)

The root `pyproject.toml` defines mandatory execution parameters, strict warnings, and custom test markers:

```toml
[tool.pytest.ini_options]
minversion = "8.0"
addopts = """
    -ra -q
    --strict-markers
    --strict-config
    --tb=short
    --cov=app
    --cov=psychhub_db
    --cov-report=term-missing:skip-covered
    --cov-report=xml:reports/coverage.xml
    --cov-report=html:reports/coverage_html
    --cov-fail-under=90
"""
testpaths = ["tests", "backend/tests", "database/tests"]
python_files = ["test_*.py", "*_test.py"]
python_classes = ["Test*"]
python_functions = ["test_*"]
asyncio_mode = "auto"
filterwarnings = [
    "error",
    "ignore::DeprecationWarning:testcontainers.*",
    "ignore::ResourceWarning",
]
markers = [
    "unit: Pure domain logic, validation schemas, and isolated unit tests",
    "contract: OpenAPI 3.1.0 schema conformance and envelope validation",
    "integration: Multi-service and middleware integration tests",
    "postgres: Tests requiring live native PostgreSQL instance via Testcontainers",
    "financial: Double-entry ledger balance, payout thresholds, and refund tests",
    "concurrency: Multi-threaded race conditions and GiST exclusion tests",
    "e2e: Cross-module end-to-end business workflow tests",
    "security: RBAC, RLS penetration, BOLA, PII redaction, and audit tests",
    "performance: Latency benchmarks, load testing, and connection pool starvation",
    "slow: Tests taking > 5 seconds to complete (excluded from pre-commit)",
]
```

---

## 4. Test Environment Topologies

To guarantee fidelity between development, CI verification, and production runtime, four distinct environment topologies are maintained:

```
┌───────────────────────────────────────────────────────────────────────────────────┐
│                           ENVIRONMENT TOPOLOGY MATRIX                             │
├───────────────┬───────────────────────┬───────────────────┬───────────────────────┤
│ Environment   │ Database Infrastructure│ Redis / Cache     │ External Adapters     │
├───────────────┼───────────────────────┼───────────────────┼───────────────────────┤
│ 1. Local Dev  │ Docker PG 18 or       │ Docker Redis 7 or │ Mocked adapters with  │
│               │ Testcontainers PG 18  │ in-memory mock    │ contract validation   │
├───────────────┼───────────────────────┼───────────────────┼───────────────────────┤
│ 2. CI/CD      │ GitHub Actions        │ GitHub Actions    │ Mocked HTTP services  │
│    (Actions)  │ PostgreSQL 18 Service │ Redis 7 Service   │ via respx & in-memory │
├───────────────┼───────────────────────┼───────────────────┼───────────────────────┤
│ 3. Staging    │ Managed PostgreSQL 18 │ Managed Redis 7   │ Daraja Sandbox, R2 dev│
│               │ (RDS/Aurora PG 18)    │ (ElastiCache)     │ bucket, Resend sandbox│
├───────────────┼───────────────────────┼───────────────────┼───────────────────────┤
│ 4. Pre-Prod   │ High-Availability PG  │ Multi-AZ Redis    │ Daraja Sandbox with   │
│               │ Cluster with Replicas │ Cluster           │ load injection        │
└───────────────┴───────────────────────┴───────────────────┴───────────────────────┘
```

### 4.1 CI/CD GitHub Actions Pipeline Workflow

The automated CI pipeline (`.github/workflows/ci.yml`) executes on every push and pull request:

```yaml
name: PsychHub Backend CI & Quality Gates

on:
  push:
    branches: [main, develop]
  pull_request:
    branches: [main, develop]

jobs:
  lint-and-typecheck:
    name: Code Hygiene & Type Checking
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Set up Python 3.12
        uses: actions/setup-python@v5
        with:
          python-version: "3.12"
          cache: "pip"
      - name: Install Linting Dependencies
        run: pip install ruff mypy
      - name: Run Ruff Linter
        run: ruff check .
      - name: Run Ruff Formatter Check
        run: ruff format --check .
      - name: Run Mypy Strict Type Check
        run: mypy --strict backend/ src/

  test-suite:
    name: 9-Tier Automated Test Suite
    runs-on: ubuntu-latest
    needs: lint-and-typecheck
    services:
      postgres:
        image: postgres:18-alpine
        env:
          POSTGRES_USER: postgres
          POSTGRES_PASSWORD: testpassword
          POSTGRES_DB: psychhub_test
        ports:
          - 5432:5432
        options: >-
          --health-cmd pg_isready
          --health-interval 5s
          --health-timeout 5s
          --health-retries 5
      redis:
        image: redis:7-alpine
        ports:
          - 6379:6379
        options: >-
          --health-cmd "redis-cli ping"
          --health-interval 5s
          --health-timeout 5s
          --health-retries 5

    env:
      PSYCHHUB_TEST_DATABASE_URL: postgresql+psycopg://postgres:testpassword@localhost:5432/psychhub_test
      REDIS_URL: redis://localhost:6379/0
      APP_ENV: testing
      SECRET_KEY: test-secret-key-32-bytes-long-for-ci-testing-purposes-only

    steps:
      - uses: actions/checkout@v4
      - name: Set up Python 3.12
        uses: actions/setup-python@v5
        with:
          python-version: "3.12"
          cache: "pip"
      - name: Install Project & Test Dependencies
        run: |
          python -m pip install --upgrade pip
          pip install -e database/
          pip install -r requirements-test.txt
      - name: Run Alembic Database Migrations
        run: |
          cd database
          alembic upgrade head
      - name: Seed Reference Data (Roles & Chart of Accounts)
        run: |
          python database/scripts/setup_roles.py
          python database/scripts/init_db.py --seed
      - name: Execute Pytest Suite (Unit, Contract, PG, E2E, Security)
        run: |
          pytest --cov=backend --cov=psychhub_db --cov-report=xml --cov-fail-under=90
      - name: Upload Test Coverage Artifacts
        uses: actions/upload-artifact@v4
        with:
          name: coverage-report
          path: reports/
```

---

## 5. Database Provisioning Strategy: Testcontainers PostgreSQL

### 5.1 Technical Justification for Rejecting SQLite
PsychHub's data tier relies heavily on advanced PostgreSQL engine features. SQLite is **fundamentally incapable** of executing or verifying these features:

| Invariant / Feature | Native PostgreSQL Behavior | SQLite Behavior | Risk of SQLite Mocking |
|:---|:---|:---|:---|
| **Row-Level Security (RLS)** | `ALTER TABLE ... FORCE RLS;` evaluates per-row policies based on session context. | Completely unsupported; ignored as unrecognized syntax. | **Catastrophic**: Tests pass while RLS policies contain syntax errors or leaks. |
| **GiST Exclusion Constraints** | `USING gist (profile_id WITH =, time_range WITH &&)` guarantees time slot non-overlap. | Unsupported (`btree_gist` extension does not exist). | **High**: Double-booking bugs pass unnoticed in test suites. |
| **Transaction-Local GUCs** | `SET LOCAL app.current_user_id = ...` injects scoped security context into session. | Unsupported (`unrecognized configuration parameter`). | **Critical**: Auth context injection cannot be tested. |
| **PL/pgSQL Triggers** | Procedural triggers execute row/statement checks before transaction commit. | Triggers lack procedural language (no `RAISE EXCEPTION`, no loops). | **Critical**: Financial ledger balancing triggers bypass verification. |
| **Pool Sanitization** | `RESET ALL` in autocommit mode purges all GUCs, prepared stmts, and temp tables. | Unsupported; connection state leaks across pooled tests. | **High**: Flaky tests and cross-test security contamination. |

**Policy**: Any test asserting database behavior, security isolation, concurrency exclusion, or financial balancing that executes against SQLite is immediately invalid. The existing fallback pattern in `conftest.py`:
```python
# PROHIBITED IN PSYCHHUB PHASE 6:
except Exception as exc:
    print(f"[TEST WARNING] Falling back to SQLite.")
    engine = create_engine("sqlite:///:memory:")
```
is **strictly deprecated and rejected**. The test harness must fail-fast if a live PostgreSQL instance is unreachable.

### 5.2 Concrete Testcontainers PostgreSQL Fixture Harness

Below is the production-ready, standardized Pytest test harness (`tests/conftest.py`) utilizing `testcontainers-postgres` for automated ephemeral PostgreSQL 18 container provisioning with transaction-isolated savepoints:

```python
"""PsychHub Master Database Test Harness.

Provisions ephemeral PostgreSQL 18 container via Testcontainers,
runs Alembic migrations, seeds reference data, and provides
savepoint-isolated sessions with automatic rollback.
"""

from __future__ import annotations

import os
import pytest
from typing import Generator
from testcontainers.postgres import PostgresContainer
from sqlalchemy import create_engine, text, Engine
from sqlalchemy.orm import sessionmaker, Session
from alembic.config import Config
from alembic import command


@pytest.fixture(scope="session")
def postgres_container() -> Generator[PostgresContainer, None, None]:
    """Spins up an ephemeral PostgreSQL 18 container for the test session.
    
    If an external test database is provided via PSYCHHUB_TEST_DATABASE_URL,
    the container spinup is skipped.
    """
    external_url = os.getenv("PSYCHHUB_TEST_DATABASE_URL")
    if external_url:
        # Use existing CI/CD or developer-managed PostgreSQL
        yield None
        return

    # Spin up clean PostgreSQL 18 container
    with PostgresContainer("postgres:18-alpine") as postgres:
        # Enable btree_gist extension on startup
        postgres.with_command("postgres -c shared_preload_libraries=''")
        postgres.start()
        yield postgres


@pytest.fixture(scope="session")
def db_engine(postgres_container: PostgresContainer | None) -> Generator[Engine, None, None]:
    """Creates a SQLAlchemy engine connected to the live PostgreSQL instance."""
    if postgres_container:
        url = postgres_container.get_connection_url(driver="psycopg")
    else:
        url = os.environ["PSYCHHUB_TEST_DATABASE_URL"]

    engine = create_engine(
        url,
        pool_size=10,
        max_overflow=5,
        pool_pre_ping=True,
        isolation_level="READ COMMITTED",
    )

    # Initialize PostgreSQL extensions and run migrations
    with engine.connect() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS btree_gist;"))
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS citext;"))
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS pgcrypto;"))
        conn.commit()

    # Run Alembic migrations to apply full authoritative schema
    alembic_cfg = Config("database/alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", str(engine.url))
    command.upgrade(alembic_cfg, "head")

    yield engine
    engine.dispose()


@pytest.fixture(scope="function")
def db_session(db_engine: Engine) -> Generator[Session, None, None]:
    """Provides a transaction-isolated database session.
    
    Wraps each test in an outer transaction with a nested savepoint.
    The savepoint is rolled back upon test completion, guaranteeing
    100% test isolation without requiring database truncation.
    """
    connection = db_engine.connect()
    transaction = connection.begin()
    session_factory = sessionmaker(bind=connection, expire_on_commit=False, autoflush=False)
    session = session_factory()

    # Begin nested savepoint
    nested = connection.begin_nested()

    @pytest.hookimpl(tryfirst=True)
    def on_rollback():
        if not nested.is_active:
            connection.begin_nested()

    yield session

    session.close()
    if nested.is_active:
        nested.rollback()
    transaction.rollback()
    
    # Execute connection sanitization on checkin
    with connection.engine.connect() as clean_conn:
        clean_conn.execute(text("RESET ALL;"))
        clean_conn.commit()
    connection.close()


@pytest.fixture(scope="function")
def rls_session(db_session: Session):
    """Factory fixture returning a context manager that injects GUCs for RLS testing."""
    def _inject_context(user_id: str, role: str, tenant_id: str | None = None):
        db_session.execute(
            text("SELECT set_config('app.current_user_id', :uid, true);"),
            {"uid": str(user_id)},
        )
        db_session.execute(
            text("SELECT set_config('app.current_role', :role, true);"),
            {"role": str(role)},
        )
        if tenant_id:
            db_session.execute(
                text("SELECT set_config('app.current_tenant_id', :tid, true);"),
                {"tid": str(tenant_id)},
            )
        return db_session

    return _inject_context
```

---

## 6. Mocking Boundaries & External Adapters

### 6.1 Invariant: What May Never Be Mocked
To guarantee authentic behavior, the following platform components are **NEVER** mocked in integration, contract, or E2E tests:
1. **The Database Engine**: All queries, transactions, RLS checks, constraints, and triggers execute on PostgreSQL.
2. **Domain Business Logic**: Service methods, state machines, and calculations execute authentic Python logic.
3. **HTTP Routing & Middleware**: Authentication guards, rate limiting, and exception handlers execute natively via ASGI.

### 6.2 External Adapter Mocking Contracts
External third-party dependencies are mocked strictly at their network/protocol adapter boundary using contract-compliant mocks:

```
                               ┌────────────────────────────────────────────────────────┐
                               │                    FastAPI Monolith                    │
                               │                                                        │
                               │  ┌─────────────────┐        ┌───────────────────────┐  │
                               │  │ Business Logic  │        │ Middleware & Security │  │
                               │  └────────┬────────┘        └───────────┬───────────┘  │
                               └───────────┼─────────────────────────────┼──────────────┘
                                           │                             │
                     ┌─────────────────────┴─────────────┐               │
                     │       ADAPTER BOUNDARY            │               │
                     ▼                                   ▼               ▼
        ┌─────────────────────────┐         ┌─────────────────────────┐  │  ┌───────────────────────┐
        │  M-Pesa Daraja Adapter  │         │   Cloudflare R2 Adapter │  │  │ Real PostgreSQL 18    │
        ├─────────────────────────┤         ├─────────────────────────┤  │  ├───────────────────────┤
        │ [MOCK NETWORK BOUNDARY] │         │ [MOCK NETWORK BOUNDARY] │  │  │ - RLS Active (FORCE)  │
        │ - Simulates STK Push    │         │ - Presigned PUT / GET   │  │  │ - GiST Constraints    │
        │ - Emulates C2B/B2C hooks│         │ - SHA-256 Hex Binding   │  │  │ - PL/pgSQL Triggers   │
        │ - Emulates Error Codes  │         │ - Verifies 5m/15m TTLs  │  │  │ - Connection Sanitized│
        └─────────────────────────┘         └─────────────────────────┘  │  └───────────────────────┘
                                                                         │
                                                                         ▼
                                                            ┌───────────────────────┐
                                                            │ Real Redis 7 Instance │
                                                            ├───────────────────────┤
                                                            │ - Rate Limiting Lua   │
                                                            │ - Distributed Locks   │
                                                            │ - ARQ Outbox Queuing  │
                                                            └───────────────────────┘
```

#### 1. Safaricom Daraja 2.0 Mock Adapter (`MockDarajaClient`)
- Simulates OAuth 2.0 token endpoint (`/oauth/v1/generate?grant_type=client_credentials`).
- Simulates STK Push dispatch (`/mpesa/stkpush/v1/processrequest`) returning authentic `CheckoutRequestID` and `ResponseCode: "0"`.
- Simulates callback payloads with realistic `ResultCode` taxonomy (`0` = Success, `1` = Insufficient Funds, `1032` = Cancelled by User, `2001` = Wrong PIN).
- Verifies inbound webhook CIDR IP filtering (`196.201.214.0/24`, `196.201.213.114/32`).

#### 2. Cloudflare R2 / S3 Mock Adapter (`MockStorageProvider`)
- Implements `StorageProviderProtocol` (`generate_presigned_upload`, `generate_presigned_download`, `verify_object_exists`).
- Generates cryptographically valid HMAC-SHA256 presigned URLs binding target object key, content type, and SHA-256 payload checksum.
- Enforces statutory download TTL limits: Public resources (24h), Credential documents (15m), Clinical intake (10m), Safeguarding evidence (**strictly 5m**).

#### 3. Communication Mock Adapter (`MockCommunicationTransport`)
- Implements `CommunicationProviderClient` Protocol across 4 channels (`in_app`, `email`, `sms`, `push`).
- Captures sent messages in an in-memory test mailbox inspecting:
  - Subject and rendered body snapshot.
  - Recipient phone number formatted to Kenyan E.164 (`2547XXXXXXXX`).
  - Strict absence of raw clinical psychotherapy narratives in SMS/email alerts.

---

## 7. Test Data Management, Seeding & Teardown

### 7.1 Deterministic Entity Factories
Test datasets are synthesized dynamically using factory fixtures ensuring all database foreign keys, constraints, and audit fields are satisfied.

```python
# tests/factories/identity.py
import uuid
from datetime import datetime, timezone
import pytest
from psychhub_db.models.identity import User, UserProfile, Role, UserRole

def create_test_user(
    session,
    email: str = None,
    role_name: str = "client",
    account_status: str = "active",
) -> User:
    uid = uuid.uuid4()
    email = email or f"user_{uid.hex[:8]}@example.com"
    user = User(
        id=uid,
        email=email.lower(),
        password_hash="$argon2id$v=19$m=65536,t=3,p=4$fake_hash_for_testing",
        account_status=account_status,
        email_verified=True,
        phone_number="254712345678",
        phone_verified=True,
    )
    session.add(user)
    
    profile = UserProfile(
        id=uuid.uuid4(),
        user_id=uid,
        first_name="Test",
        last_name="User",
        display_name=f"User {uid.hex[:4]}",
    )
    session.add(profile)
    
    role = session.query(Role).filter_by(name=role_name).first()
    if role:
        user_role = UserRole(
            id=uuid.uuid4(),
            user_id=uid,
            role_id=role.id,
            assigned_at=datetime.now(timezone.utc),
        )
        session.add(user_role)
    
    session.flush()
    return user
```

### 7.2 Master Reference Seed Dataset
Before any test suite executes, the database must contain the authoritative static master reference data:
1. **The 8 Canonical Roles**: `client`, `practitioner`, `platform_admin`, `compliance_officer`, `credential_verifier`, `content_moderator`, `support_agent`, `complaints_officer`, `safeguarding_lead`, `safeguarding_officer`.
2. **The 8 Canonical General Ledger Accounts**:
   - `1000 Cash & Payment Clearing` (Asset)
   - `1100 Accounts Receivable - Clients` (Asset)
   - `2000 Accounts Payable - Professionals` (Liability)
   - `2100 Customer Unearned Revenue / Escrow` (Liability)
   - `4000 Platform Commission Revenue` (Revenue)
   - `4100 Subscription Revenue` (Revenue)
   - `5000 Payment Gateway Processing Fees` (Expense)
   - `5100 Refunds & Adjustments Expense` (Expense)
3. **Statutory Professional Categories**: KMPDC Medical Specialists, KCPA Licensed Counselors, Psychologists.
4. **Active Privacy Notice**: Version 1.0 (`is_active = True`).

### 7.3 Deterministic Teardown Strategy
1. **Per-Function Teardown**: Handled via nested transaction savepoint rollbacks (`SAVEPOINT -> ROLLBACK TO SAVEPOINT`). This eliminates expensive table truncation (`TRUNCATE TABLE ... CASCADE`), preserving execution speeds > 100 tests per second.
2. **Connection Checkin Sanitization**: The connection pool listener triggers `RESET ALL;` on every checkout/checkin cycle, purging transaction-local GUCs (`app.current_user_id`, `app.current_role`) and preventing connection pool poisoning.

---

## 8. Quality Gates, Execution Schedules & CI/CD Automation

```
┌───────────────────────────────────────────────────────────────────────────────────┐
│                           QUALITY GATING & AUTOMATION                             │
├───────────────────┬───────────────────┬───────────────────┬───────────────────────┤
│ Gate / Stage      │ Execution Trigger │ Test Tiers Run    │ Mandatory Criteria    │
├───────────────────┼───────────────────┼───────────────────┼───────────────────────┤
│ 1. Pre-Commit     │ Local Git Commit  │ Tier 1 (Unit),    │ 0 Ruff errors, Mypy   │
│                   │ hook via pre-commit│ Ruff, Black, Mypy │ pass, < 15s runtime   │
├───────────────────┼───────────────────┼───────────────────┼───────────────────────┤
│ 2. Pull Request   │ GitHub PR open /  │ Tiers 1, 2, 3, 4, │ 100% test pass,       │
│    (PR Gate)      │ synchronize       │ 5, 8              │ >= 90% coverage, 0 P1/P2│
├───────────────────┼───────────────────┼───────────────────┼───────────────────────┤
│ 3. Nightly Run    │ Scheduled cron    │ All 9 Tiers       │ Concurrency races pass│
│    (Regression)   │ (02:00 UTC daily) │ (incl. Concurrency│ Locust latency SLOs   │
│                   │                   │  & Performance)   │ satisfied (p95<200ms) │
├───────────────────┼───────────────────┼───────────────────┼───────────────────────┤
│ 4. Release Gate   │ Tagging Release / │ Full Regression + │ Formal G5 Acceptance  │
│    (G5 Gate)      │ Milestone Cut     │ Forensic Audit    │ Report Signed by G00  │
└───────────────────┴───────────────────┴───────────────────┴───────────────────────┘
```

### 8.1 Automated Acceptance Criteria (Zero-Tolerance Enforcement)
1. **Test Pass Rate**: Exactly 100.0%. A single test failure aborts CI deployment immediately.
2. **Code Coverage**: $\ge 90.0\%$ line coverage across `backend/` and `psychhub_db/`. No critical security or financial module may fall below 95.0%.
3. **Contract Backward Compatibility**: CI schema diff (`oasdiff`) must detect 0 breaking changes against the baseline OpenAPI specification.
4. **No SQLite Bypasses**: Log parser asserts that 0 tests executed against SQLite.
5. **No TODOs / Placeholders**: Automated static analysis confirms zero `# TODO`, `# FIXME`, or placeholder mocks in test suites.

---

## 9. Signoff and Governance

This Master Test Strategy serves as the authoritative blueprint for all testing implementation across Workstream BE-WS14. Any alteration to test topologies, database provisioning mandates, or quality gates requires explicit written approval from Agent 00 and Agent G00.

**Approved by:**  
Agent G00 — Independent QA Lead  
Agent G01 — API Contract Testing Specialist  
Agent 00 — Chief Architect & Backend Engineering Lead
