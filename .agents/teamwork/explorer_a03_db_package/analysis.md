# PsychHub Independent Database Package Technical Analysis Report

**Investigator:** `explorer_a03_db_package` (Teamwork Explorer Subagent)  
**Task:** Assignment A03 (Database Integration Deep Inspection)  
**Date:** 2026-11-10T21:42:00Z  
**Governing Documents:** `ORIGINAL_REQUEST.md`, `docs/specifications/wave1_group_a/database_integration_architecture_diagram.md`, `docs/specifications/wave1_group_a/shared_contract_catalogue.md`

---

## Executive Summary

A comprehensive, read-only technical inspection was conducted on the independent database package in the PsychHub repository (`database/`). The package, named **`psychhub-db`** (importable as `psychhub_db`), constitutes the single, authoritative database layer for the entire PsychHub platform. It encapsulates 85 declarative SQLAlchemy 2.x ORM models, a single baseline Alembic migration, native PostgreSQL 18.x least-privilege roles, transaction-local Row-Level Security (RLS) GUC parameter propagation, connection pool lifecycle hooks for context sanitization, and database engine-level integrity invariants.

**Critical Architectural Gap Discovered (per R3):** The relational table for the transactional outbox (`outbox_events`), referenced in architectural specification documents (`background_processing_recommendation.md`), **does not physically exist** in either the ORM models (`psychhub_db.models`) or the initial Alembic migration (`031e6e8c762e_initial_schema.py`). In strict accordance with Requirement R3 and Test 5 boundaries, no secondary migration or schema modification has been created, and this gap is formally reported for orchestrator guidance.

---

## 1. Exact Package Location, Directory Structure & Package Metadata

### 1.1 Filesystem Location
- **Root Directory:** `c:\Users\Ledisha\Desktop\PsychHub\database`
- **Package Source Code:** `c:\Users\Ledisha\Desktop\PsychHub\database\src\psychhub_db`
- **Distribution / Package Name:** `psychhub-db` (v0.1.0)
- **Top-Level Import Name:** `psychhub_db`

### 1.2 Package Metadata (`pyproject.toml`)
Located at `c:\Users\Ledisha\Desktop\PsychHub\database\pyproject.toml`:
```toml
[build-system]
requires = ["setuptools>=61.0.0", "wheel"]
build-backend = "setuptools.build_meta"

[project]
name = "psychhub-db"
version = "0.1.0"
description = "PsychHub Independent Database Engineering System: SQLAlchemy 2.x models, Alembic migrations, RLS, and PostgreSQL integrity constraints"
readme = "README.md"
requires-python = ">=3.12"
license = { text = "Proprietary" }
authors = [
    { name = "PsychHub Database Engineering Team" }
]
dependencies = [
    "sqlalchemy>=2.0.30,<3.0.0",
    "alembic>=1.13.0,<2.0.0",
    "psycopg[binary]>=3.2.0,<4.0.0",
    "pydantic>=2.0.0,<3.0.0",
    "argon2-cffi>=23.1.0",
    "python-dotenv>=1.0.0",
    "greenlet>=3.0.0",
]

[project.optional-dependencies]
dev = [
    "pytest>=8.0.0",
    "pytest-asyncio>=0.23.0",
    "pytest-mock>=3.12.0",
]

[tool.setuptools.packages.find]
where = ["src"]
```

### 1.3 Directory Layout
```
c:\Users\Ledisha\Desktop\PsychHub\database\
├── alembic/
│   ├── env.py                             # Alembic runtime environment & model registration
│   ├── script.py.mako                     # Migration template
│   └── versions/
│       └── 031e6e8c762e_initial_schema.py # Single authoritative baseline schema migration (1546 lines, 104 KB)
├── alembic.ini                            # Alembic configuration file (target URL, script_location)
├── backups/                               # PostgreSQL binary dump archive
│   └── psychhub_db_20261110_160054.dump
├── manage_db.ps1                          # PowerShell orchestration script for local DB lifecycle
├── pyproject.toml                         # Standard PEP 517/621 package metadata
├── requirements.txt                       # Direct runtime requirements
├── scripts/                               # Maintenance and verification scripts
│   ├── create_local_db.py
│   ├── init_db.py
│   ├── quick_stats.py
│   ├── setup_roles.py
│   ├── verify_deployed_db.py
│   └── verify_migration.py
├── src/
│   └── psychhub_db/
│       ├── __init__.py                    # Package init & Windows libpq.dll resolution hook
│       ├── core/                          # Core engine, session, pool, base, config, types
│       │   ├── __init__.py                # Consolidated public interface exports
│       │   ├── base.py                    # Base (DeclarativeBase), UUIDPrimaryKeyMixin, TimestampMixin
│       │   ├── config.py                  # DatabaseSettings container, URL normalization, DLL loader
│       │   ├── engine.py                  # create_db_engine, get_engine, dispose_engine, register_pool_listeners
│       │   ├── session.py                 # SessionLocal, transaction_context, get_db, get_rls_db, set_transaction_rls_context
│       │   └── types.py                   # StrictNumeric, CurrencyCode, Money, DateTimeRange, UTCDateTime
│       ├── models/                        # 85 domain ORM models across 10 subpackages
│       │   ├── __init__.py                # Consolidated domain model exports
│       │   ├── identity/                  # Users, Profiles, Roles, AuthSessions, SecurityEvents
│       │   ├── professionals/             # Profiles, Applications, Credentials, Documents, Services
│       │   ├── marketplace/               # Programmes, Modules, Lessons, Resources, Enrolments
│       │   ├── learning/                  # ProgrammeProgress, ModuleProgress, LessonProgress
│       │   ├── engagements/               # Relationships, IntakeForms/Questions/Responses, Consents
│       │   ├── bookings/                  # SlotReservations, Bookings, Sessions, VideoMeetings, Recordings
│       │   ├── payments/                  # Providers, Payments, ProviderEvents, Allocations, Subscriptions
│       │   ├── finance/                   # LedgerAccounts, LedgerTransactions, LedgerEntries, Payouts
│       │   ├── administration/            # SafeguardingCases/Assignments/Evidence/Events, Tickets, Settings
│       │   └── audit/                     # AuditEvents, SensitiveAccessEvents, PrivacyAcks, RetentionHolds, DSRs
│       ├── security/                      # RLS policies and PostgreSQL role declarations
│       │   ├── apply_rls.py               # SQL RLS policy execution (FORCE RLS, RESTRICTIVE policies)
│       │   └── roles.sql                  # Idempotent role creation: db_migrator, db_app, db_reporting, db_backup, db_test
│       └── seeds/
│           └── run_seeds.py               # Initial seed data ingestion
└── tests/                                 # Pytest test suite (44 unit tests, security tests, e2e workflows)
    ├── conftest.py                        # Fixtures: db_url, test_engine, db_session, test_tx_context
    ├── schema_helper.py                   # Test schema definitions
    ├── unit/                              # Unit tests for connection, config, types, mixins, alembic
    ├── security/                          # RLS isolation, leak prevention, safeguarding tests
    ├── finance/                           # Ledger balancing and idempotency tests
    ├── concurrency/                       # Challenge pool & slot exclusion concurrency tests
    └── e2e/                               # 13 end-to-end integration workflows
```

---

## 2. Public Interfaces, Signatures, and Types

The public API is consolidated and exported through `psychhub_db.core`:

```python
from psychhub_db.core import (
    # Base and Mixins
    Base,
    UUIDPrimaryKeyMixin,
    TimestampMixin,
    POSTGRES_NAMING_CONVENTION,
    # Configuration
    DatabaseSettings,
    get_settings,
    ensure_windows_libpq,
    # Engine & Pool
    create_db_engine,
    get_engine,
    dispose_engine,
    register_pool_listeners,
    # Session & RLS Context
    SessionLocal,
    get_session_factory,
    transaction_context,
    set_transaction_rls_context,
    get_db,
    get_rls_db,
    # Custom Types
    StrictNumeric,
    CurrencyCode,
    Money,
    DateTimeRange,
    UTCDateTime,
    make_booking_range,
)
```

### 2.1 Engine Management (`psychhub_db.core.engine`)
- **`create_db_engine(url: str | None = None, settings: DatabaseSettings | None = None, pool_class: type[Pool] | None = None, **kwargs: Any) -> Engine`**
  - Instantiates a SQLAlchemy 2.x `Engine` bound to psycopg 3 (`postgresql+psycopg://`).
  - Configures `QueuePool` with defaults from settings.
  - Automatically invokes `register_pool_listeners(engine)` to bind lifecycle hooks.
- **`get_engine(reload: bool = False, **kwargs: Any) -> Engine`**
  - Cached singleton provider for the application engine.
- **`dispose_engine() -> None`**
  - Disposes the engine and closes all pooled connections cleanly.
- **`register_pool_listeners(target_engine: Engine) -> None`**
  - Attaches `connect`, `checkout`, and `checkin` event hooks to `target_engine.pool`.

### 2.2 Session Management (`psychhub_db.core.session`)
- **`SessionLocal: sessionmaker[Session]`**
  - Pre-bound session factory configured with:
    - `autoflush=False`: Prevents unexpected flushes during complex business validations.
    - `expire_on_commit=False`: Preserves ORM instance attributes in memory following commit, allowing FastAPI response models to serialize data without triggering post-commit queries or lazy-load errors.
    - `class_=Session`: Synchronous SQLAlchemy 2.x Session.
- **`get_session_factory(engine: Engine | None = None) -> sessionmaker[Session]`**
  - Factory function returning a `sessionmaker` bound to a specific or default engine.
- **`get_db() -> Generator[Session, None, None]`**
  - Plain FastAPI dependency generator yielding an unscoped session. Guarantees `session.close()` in `finally:`.
- **`get_rls_db(user_id: UUID | str | None = None, role: str | None = None, tenant_id: UUID | str | None = None) -> Generator[Session, None, None]`**
  - FastAPI dependency generator wrapping `transaction_context`. Yields a transactional session with RLS context injected. Commits on clean exit, rolls back on exception, and closes session in `finally:`.
- **`transaction_context(...) -> Generator[Session, None, None]`**
  - Full signature:
    ```python
    @contextmanager
    def transaction_context(
        user_id: UUID | str | None = None,
        role: str | None = None,
        tenant_id: UUID | str | None = None,
        session: Session | None = None,
        read_only: bool = False,
        factory: sessionmaker[Session] | None = None,
    ) -> Generator[Session, None, None]
    ```
  - Behavior:
    1. If `session is None`: Creates a new session from `factory or SessionLocal`. Commits on clean exit, rolls back on error, closes session in `finally:`.
    2. If `session` is supplied and already in a transaction (`session.in_transaction()` is true): Automatically creates a PostgreSQL savepoint via `session.begin_nested()`. On error, only rolls back to the savepoint.
    3. If `read_only=True`: Executes `SET TRANSACTION READ ONLY;` (on PostgreSQL) and unconditionally executes `trans_ctx.rollback()` upon exit.
    4. Automatically invokes `set_transaction_rls_context()` within the active transaction.
- **`set_transaction_rls_context(session: Session, user_id: UUID | str | None = None, role: str | None = None, tenant_id: UUID | str | None = None) -> None`**
  - Injects transaction-local variables via PostgreSQL `set_config`:
    ```sql
    SELECT set_config('app.current_user_id', :user_id, true),
           set_config('app.current_role', :role, true),
           set_config('app.current_tenant_id', :tenant_id, true)
    ```
  - The third parameter `true` enforces `is_local = true`, guaranteeing that PostgreSQL discards the GUC parameters immediately upon `COMMIT` or `ROLLBACK`.
  - Non-PostgreSQL dialects safely no-op.

---

## 3. Configuration & Environment Variables (`DatabaseSettings`)

Defined in `database/src/psychhub_db/core/config.py`:

| Parameter | Type | Default | Environment Variable | Purpose |
|---|---|---|---|---|
| `host` | `str` | `"localhost"` | `PSYCHHUB_DB_HOST` | Database host |
| `port` | `int` | `5432` | `PSYCHHUB_DB_PORT` | Database port |
| `user` | `str` | `"db_app"` | `PSYCHHUB_DB_USER` | Runtime application role (NOBYPASSRLS, DML only) |
| `password` | `str` | `"app_dev_secret_2026"` | `PSYCHHUB_DB_PASSWORD` or `PSYCHHUB_APP_PASSWORD` | Application role password |
| `name` | `str` | `"psychhub_dev"` | `PSYCHHUB_DB_NAME` | Database name |
| `schema` | `str` | `"public"` | `PSYCHHUB_DB_SCHEMA` | Search path schema |
| `sslmode` | `str` | `"prefer"` | `PSYCHHUB_DB_SSLMODE` | PostgreSQL TLS connection mode |
| `url_override` | `str \| None` | `None` | `PSYCHHUB_DB_URL` | Direct connection URL override |
| `test_db_name` | `str` | `"psychhub_test"` | `PSYCHHUB_TEST_DB_NAME` | Dedicated test database |
| `test_url_override`| `str \| None` | `None` | `PSYCHHUB_TEST_DB_URL` | Direct test connection URL override |
| `pool_size` | `int` | `10` | `PSYCHHUB_DB_POOL_SIZE` | Persistent connections maintained |
| `max_overflow` | `int` | `20` | `PSYCHHUB_DB_MAX_OVERFLOW` | Maximum surge connections permitted |
| `pool_timeout` | `float` | `30.0` | `PSYCHHUB_DB_POOL_TIMEOUT` | Seconds before QueuePool raises `TimeoutError` |
| `pool_recycle` | `int` | `1800` | `PSYCHHUB_DB_POOL_RECYCLE` | Recycle connection age (seconds / 30 mins) |
| `pool_pre_ping` | `bool` | `True` | `PSYCHHUB_DB_POOL_PRE_PING` | Executes `SELECT 1` ping upon checkout |
| `echo` | `bool` | `False` | `PSYCHHUB_DB_ECHO` | SQL statement echo logging |
| `echo_pool` | `bool` | `False` | `PSYCHHUB_DB_ECHO_POOL` | Pool checkout/checkin debug logging |

### Windows DLL Resolution Hook
`ensure_windows_libpq()` in `config.py` searches candidate paths on Windows (including `os.getenv("POSTGRES_BIN_PATH")`, `C:\Program Files\PostgreSQL\18\bin`, and `C:\Program Files\PostgreSQL\17\bin`) and calls `os.add_dll_directory` so psycopg 3's native C-extension can find `libpq.dll`.

---

## 4. Connection Pool Lifecycle & Context Sanitization

The architecture enforces a two-tier defense against connection pool poisoning:

### Layer 1: Transaction-Local GUC Lifetime
`set_transaction_rls_context()` specifies `is_local = true`. In PostgreSQL, `set_config('var', 'val', true)` binds the GUC exclusively to the current transaction. When the transaction finishes with `COMMIT` or `ROLLBACK`, PostgreSQL automatically drops the variables.

### Layer 2: Deterministic Pool Checkin Sanitization Hook
In `psychhub_db.core.engine`:
```python
@event.listens_for(target_engine.pool, "checkin")
def on_checkin(dbapi_connection: Any, connection_record: Any) -> None:
    try:
        if dbapi_connection is None:
            return

        # 1. Clear dangling transaction state
        if hasattr(dbapi_connection, "rollback"):
            dbapi_connection.rollback()

        # 2. Reset session parameters and clear GUCs in autocommit mode
        if hasattr(dbapi_connection, "autocommit"):
            orig_autocommit = dbapi_connection.autocommit
            dbapi_connection.autocommit = True
            try:
                with dbapi_connection.cursor() as cursor:
                    cursor.execute(
                        "RESET ALL; "
                        "SELECT set_config('app.current_user_id', '', false), "
                        "       set_config('app.current_role', '', false), "
                        "       set_config('app.current_tenant_id', '', false);"
                    )
            finally:
                dbapi_connection.autocommit = orig_autocommit
        else:
            with dbapi_connection.cursor() as cursor:
                cursor.execute("RESET ALL;")
            if hasattr(dbapi_connection, "rollback"):
                dbapi_connection.rollback()
    except Exception as exc:
        logger.warning(
            "Error sanitizing connection on pool checkin; invalidating connection: %s", exc
        )
        # 3. Connection invalidation fallback
        connection_record.invalidate()
```
If sanitization throws any exception, `connection_record.invalidate()` destroys the physical connection, preventing a poisoned socket from being re-checked-out by another request.

---

## 5. Row-Level Security (RLS) & Multi-Role Architecture

### 5.1 PostgreSQL Role Boundaries (`security/roles.sql`)
1. **`db_migrator`**: Owns schema. Has full DDL (`CREATE`, `ALTER`, `DROP`) and DML. Used exclusively for out-of-band Alembic migrations in CI/CD.
2. **`db_app`**: Runtime application role for FastAPI connection pool. Zero DDL privileges. Has `NOBYPASSRLS`. Granted `SELECT, INSERT, UPDATE, DELETE` on all tables (explicitly no `TRUNCATE`).
3. **`db_reporting`**: Read-only BI role. Zero DDL. Has `NOBYPASSRLS`. All permissions are explicitly revoked on 11 sensitive tables (`safeguarding_cases`, `intake_responses`, `auth_sessions`, `credential_documents`, etc.).
4. **`db_backup`**: Snapshot backup user (`pg_dump`). Has `BYPASSRLS` and `pg_read_all_data`.
5. **`db_test`**: Integration test role. Has `CREATEDB` and is granted `db_app` for `SET ROLE db_app`.

### 5.2 RLS Policies (`security/apply_rls.py`)
Row-Level Security is enabled and forced (`FORCE ROW LEVEL SECURITY`) across 5 sensitive tables:
1. **`safeguarding_cases` & `safeguarding_evidence`**:
   - `AS RESTRICTIVE` policy `p_safeguarding_cases_access`.
   - Accessible only by `super_admin` OR `safeguarding_officer` assigned directly to the case in `safeguarding_assignments` (`is_active = TRUE`).
   - General administrators (`platform_admin`) and support agents are strictly denied.
2. **`intake_responses`**:
   - `AS RESTRICTIVE` policy `p_intake_responses_access`.
   - Accessible only by `super_admin`, the client who submitted the intake (`sub.client_user_id`), or the assigned therapist with an active `client_professional_relationships` record.
3. **`consent_records`**:
   - `AS RESTRICTIVE` policy `p_consent_records_access`.
   - Accessible by `super_admin`, `compliance_officer`, or the owning user (`user_id`).
4. **`credential_documents`**:
   - `AS RESTRICTIVE` policy `p_credential_documents_access`.
   - Accessible by `super_admin`, `compliance_officer`, or the owning practitioner.

**Default-Deny Invariant:** When `app.current_user_id` or `app.current_role` is empty or unset, all RLS predicates evaluate to false, returning zero rows.

---

## 6. Authoritative Declarative Models, Alembic Migrations & Boundary Rules

### 6.1 Base and Mixins
- **`Base`**: Subclass of `sqlalchemy.orm.DeclarativeBase` in `psychhub_db.core.base`. Configured with standard PostgreSQL naming conventions (`POSTGRES_NAMING_CONVENTION`):
  - Index: `ix_%(column_0_label)s`
  - Unique: `uq_%(table_name)s_%(column_0_name)s`
  - Check: `ck_%(table_name)s_%(constraint_name)s`
  - Foreign Key: `fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s`
  - Primary Key: `pk_%(table_name)s`
- **`UUIDPrimaryKeyMixin`**: Provides `id: Mapped[uuid.UUID]` with client-side `uuid.uuid4` default and server-side `gen_random_uuid()`.
- **`TimestampMixin`**: Provides UTC `created_at` and `updated_at` with `func.now()`.

### 6.2 85 Authoritative Domain Models
All models live exclusively under `database/src/psychhub_db/models/`:
- `identity`: User, UserProfile, Role, UserRole, AuthSession, EmailVerification, AccountStatusHistory, SecurityEvent (8)
- `professionals`: ProfessionalCategory, ProfessionalProfile, ProfessionalApplication, ApplicationReview, ProfessionalCredential, CredentialDocument, CredentialVerification, ProfessionalAuthorization, ProfessionalService (9)
- `marketplace`: Programme, Module, Lesson, Resource, ResourceAttachment, PriceHistory, PublicationHistory, Enrolment (8)
- `learning`: ProgrammeProgress, ModuleProgress, LessonProgress (3)
- `engagements`: ClientProfessionalRelationship, IntakeForm, IntakeQuestion, IntakeSubmission, IntakeResponse, ConsentType, ConsentVersion, ConsentRecord (8)
- `bookings`: SlotReservation, Booking, SessionModel, VideoMeeting, MeetingParticipant, RecordingConsent, RecordingMetadata (7)
- `payments`: PaymentProvider, Payment, ProviderEvent, FinancialObligation, PaymentAllocation, Refund, SubscriptionPlan, ProfessionalSubscription, CommissionRule, ProfessionalEarning (10)
- `finance`: LedgerAccount, LedgerTransaction, LedgerEntry, Payout, PayoutItem, ReconciliationRecord (6)
- `administration`: SafeguardingCase, SafeguardingAssignment, SafeguardingEvidence, SafeguardingEvent, SupportTicket, TicketMessage, TicketAssignment, Complaint, ComplaintReview, ModerationCase, ModerationAction, NotificationTemplate, NotificationTemplateVersion, Notification, NotificationDelivery, PlatformSetting, Announcement, AdministrativeAction (18)
- `audit`: AuditEvent, SensitiveAccessEvent, PrivacyNoticeVersion, PrivacyAcknowledgement, DataRetentionHold, DataSubjectRequest, DataSubjectRequestEvent, DataLifecycleEvent (8)

### 6.3 Single Alembic Authority
- Path: `database/alembic/`
- Configuration: `database/alembic.ini`
- Sole Migration Baseline: `database/alembic/versions/031e6e8c762e_initial_schema.py`
- Invariant Rule: **Zero duplicate ORM models in `backend/` or `app/`**. Zero secondary Alembic directories. No runtime migrations during application boot.

---

## 7. Recommended Patterns for FastAPI Session Lifecycle

1. **Synchronous Execution Model**:
   FastAPI routes performing database I/O should be declared as standard synchronous functions:
   ```python
   @router.get("/appointments/{id}")
   def get_appointment(id: UUID, db: Session = Depends(get_rls_db)):
       ...
   ```
   FastAPI automatically offloads synchronous endpoints to AnyIO worker threads (`anyio.to_thread.run_sync`), preventing asyncio event-loop starvation while avoiding greenlet overhead and lazy-loading pitfalls.
2. **Transaction Boundaries via `Depends(get_rls_db)`**:
   The dependency resolution initializes the session, enters the transaction context, injects the authenticated principal's RLS context, and yields the session.
   - Clean route return (`HTTP 200..299`) -> `session.commit()` -> `session.close()` -> connection returned to pool where `on_checkin` executes `RESET ALL`.
   - Exception or HTTP error (`4xx`, `5xx`, unhandled) -> `session.rollback()` -> `session.close()` -> connection returned to pool and sanitized.
3. **No Direct `session.commit()` in Services**:
   Service layer functions MUST NOT call `session.commit()` when operating within request-scoped transactions. If partial isolation is needed, services must use:
   ```python
   with transaction_context(session=db) as savepoint_session:
       # Automatically begins a nested savepoint via session.begin_nested()
       # Failures here roll back to the savepoint without aborting the outer transaction
   ```
4. **Read-Only Transaction Enforcement**:
   For query-only operations requiring strict immutability:
   ```python
   with transaction_context(session=db, read_only=True) as ro_session:
       # Executes SET TRANSACTION READ ONLY; and forces trans_ctx.rollback() on exit
   ```

---

## 8. Critical Gap Analysis: Transactional Outbox Table (`outbox_events`)

### Observation
In `ORIGINAL_REQUEST.md` (Requirement R3):
> "Inspect the physical database schema for a transactional outbox before implementing consumers; if the outbox table does not physically exist, report the gap and do not create schema without approval."

### Empirical Findings
1. Inspection of `database/src/psychhub_db/models/` across all 10 domain modules confirms there is no ORM model for `OutboxEvent` or `outbox_events`.
2. Inspection of `database/alembic/versions/031e6e8c762e_initial_schema.py` confirms that the baseline schema contains 85 tables, none of which is named `outbox_events`.
3. Architecture specification `docs/specifications/wave1_group_a/background_processing_recommendation.md` Submodule 9.2 describes a recommended `outbox_events` schema for ARQ workers, but this schema has **not been migrated or merged** into the database package.
4. Repository Boundary Verification (`scripts/verify_wave1_group_a.py`, Test 5) mandates:
   `database/alembic/versions/ contains only baseline: ['031e6e8c762e_initial_schema.py']`
   Any added migration in `database/alembic/versions/` causes automated test failure and repository rejection.

### Conclusion & Recommendation
The transactional outbox table does not physically exist in the current database package. As required, no schema modification or migration has been attempted. Implementers of Task A06 (Worker and Outbox Foundation) must handle this gap by providing an in-memory/mock abstraction or obtaining formal architectural authorization before modifying `psychhub-db`.
