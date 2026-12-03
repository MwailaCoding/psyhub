# Milestone 1 Blueprint: Core Foundation & Environment Scaffolding

**Author:** Milestone 1 Explorer 1 (Core Architecture & Base Models)  
**Date:** 2026-11-10  
**Target Package:** `c:\Users\Ledisha\Desktop\PsychHub\database`  
**Execution Environment:** Windows x64 | PostgreSQL 18.6 | Python 3.13.14 (`pgAdmin 4`) | SQLAlchemy 2.1.1 | Alembic 1.20.0 | psycopg 3.3.4  

---

## 1. Executive Summary & Environment Constraints

Milestone 1 establishes the bedrock of the PsychHub Database Engineering System. Per Requirement **R1** and the **Project Master Plan (`PROJECT.md`)**, this database package must be implemented as a completely independent, standalone Python project located at `database/`, strictly decoupled from the future `backend/` web application.

### Key Discoveries & Environmental Constraints

1. **Python 3.13.14 Runtime Base**:
   - Location: `C:\Program Files\PostgreSQL\18\pgAdmin 4\python\python.exe`
   - Bundled Packages: `SQLAlchemy 2.1.1`, `alembic 1.20.0`, `psycopg 3.3.4` (with native C-bindings `psycopg-c 3.3.4`), `cryptography 50.0.1`, `bcrypt 5.0.0`, `boto3 1.43.105`, `virtualenv 21.14.1`.
   - **Crucial Windows DLL Finding**:
     Executing Python 3.8+ on Windows does not automatically search the system `PATH` for C-extension DLLs. Importing `psycopg` with C-extensions fails with `ImportError: no pq wrapper available. DLL load failed while importing pq` unless `libpq.dll` is explicitly registered via `os.add_dll_directory(r"C:\Program Files\PostgreSQL\18\bin")`.
     **Solution**: The top-level package `psychhub_db/__init__.py` and `alembic/env.py` must execute this hook conditionally on Windows, and `requirements.txt` must specify `psycopg>=3.3.4` and `psycopg-c>=3.3.4` (or `psycopg[binary]`).

2. **PostgreSQL 18.6 Engine**:
   - Running as Windows service on port `5432` (PID 22932).
   - `btree_gist` extension (required for slot reservation GiST exclusion constraints) is verified present in `C:\Program Files\PostgreSQL\18\share\extension\`.
   - Built-in `gen_random_uuid()` is natively available in PostgreSQL 18 without requiring `pgcrypto`.

3. **Package Architecture**:
   - Standard modern Python `src/` layout: `database/src/psychhub_db/...`
   - Packaging via `pyproject.toml` (PEP 517/518/621) with `setuptools.build_meta`.

---

## 2. Standalone Package Layout & Dependency Configuration

### 2.1 Repository Directory Structure

```
c:\Users\Ledisha\Desktop\PsychHub\database\
├── alembic/
│   ├── env.py
│   ├── script.py.mako
│   └── versions/
│       └── .gitkeep
├── alembic.ini
├── pyproject.toml
├── requirements.txt
├── requirements-dev.txt
├── .env.example
├── README.md
├── src/
│   └── psychhub_db/
│       ├── __init__.py                  # Windows DLL directory hook & version
│       ├── core/
│       │   ├── __init__.py              # Core module exports
│       │   ├── base.py                  # DeclarativeBase, naming conventions, UUID & Timestamp mixins
│       │   ├── config.py                # DatabaseSettings, pool configuration
│       │   ├── engine.py                # Engine factory, URL builder, connection pool
│       │   ├── session.py               # sessionmaker, transaction_context with SET LOCAL RLS support
│       │   └── types.py                 # StrictNumeric, Money, CurrencyCode, DateTimeRange, UTCDateTime
│       ├── models/
│       │   ├── __init__.py              # Dynamic/explicit registry of all domain models for Alembic
│       │   ├── identity.py              # Domain 1: Users, Auth, RBAC, Sessions (M2)
│       │   ├── professional.py          # Domain 2: Practitioners, Credentials, Services (M2)
│       │   ├── learning.py              # Domain 3: Programmes, Modules, Lessons, Enrolments (M3)
│       │   ├── engagement.py            # Domain 4A: Intake, Consent, Objectives (M4)
│       │   ├── booking.py               # Domain 4B: Reservations, Bookings, Sessions (M4)
│       │   ├── finance.py               # Domain 5: Providers, Ledger, Invoices, Payouts (M5)
│       │   ├── admin.py                 # Domain 6: Support, Complaints, Moderation (M6)
│       │   ├── audit.py                 # Domain 7: Audit Events, DSR, Retention Holds (M6)
│       │   └── safeguarding.py          # Domain 6: Isolated Safeguarding Cases & Evidence (M6)
│       ├── triggers/
│       │   ├── __init__.py
│       │   ├── booking_triggers.py
│       │   ├── ledger_triggers.py
│       │   └── recording_triggers.py
│       ├── security/
│       │   ├── __init__.py
│       │   ├── roles.sql
│       │   └── rls_policies.sql
│       └── seeds/
│           ├── __init__.py
│           ├── reference_data.py
│           └── runner.py
└── tests/
    ├── conftest.py                      # Test fixtures, engine, session, clean DB lifecycle
    ├── unit/
    │   ├── __init__.py
    │   ├── test_base_mixins.py          # Verifies UUID & Timestamp mixins
    │   └── test_custom_types.py         # Verifies StrictNumeric, Money, Currency, DateTimeRange
    ├── concurrency/
    │   └── __init__.py
    ├── security/
    │   └── __init__.py
    └── e2e/
        └── __init__.py
```

---

### 2.2 Configuration Files

#### `database/pyproject.toml`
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
    "sqlalchemy>=2.0.36,<3.0.0",
    "alembic>=1.13.0,<2.0.0",
    "psycopg[binary,c]>=3.2.0,<4.0.0",
    "pydantic>=2.10.0,<3.0.0",
    "pydantic-settings>=2.6.0,<3.0.0",
    "argon2-cffi>=23.1.0",
    "boto3>=1.34.0",
]

[project.optional-dependencies]
dev = [
    "pytest>=8.0.0",
    "pytest-asyncio>=0.23.0",
    "pytest-mock>=3.12.0",
]

[tool.setuptools.packages.find]
where = ["src"]

[tool.pytest.ini_options]
testpaths = ["tests"]
pythonpath = ["src"]
filterwarnings = [
    "ignore::DeprecationWarning",
]
```

#### `database/requirements.txt`
```text
# Production and Migration Dependencies
# Python 3.13.14 Compatible
sqlalchemy==2.1.1
alembic==1.20.0
psycopg==3.3.4
psycopg-c==3.3.4
pydantic>=2.10.0
pydantic-settings>=2.6.0
argon2-cffi>=23.1.0
boto3>=1.34.0
```

#### `database/requirements-dev.txt`
```text
-r requirements.txt
pytest>=8.0.0
pytest-asyncio>=0.23.0
pytest-mock>=3.12.0
```

#### `database/src/psychhub_db/__init__.py`
```python
"""PsychHub Database Engineering System root package."""

import os
import sys

# Windows DLL directory hook for PostgreSQL libpq.dll resolution
if sys.platform == "win32" and hasattr(os, "add_dll_directory"):
    pg_bin_candidates = [
        r"C:\Program Files\PostgreSQL\18\bin",
        r"C:\Program Files\PostgreSQL\18\pgAdmin 4\runtime",
    ]
    for candidate in pg_bin_candidates:
        if os.path.isdir(candidate):
            try:
                os.add_dll_directory(candidate)
            except OSError:
                pass

__version__ = "0.1.0"
```

---

### 2.3 Virtual Environment Setup Workflow

The Lead Database Architect Worker will provision the project virtual environment with the following commands:

```powershell
# 1. Create project virtual environment using pgAdmin 4 Python 3.13
& "C:\Program Files\PostgreSQL\18\pgAdmin 4\python\python.exe" -m venv "c:\Users\Ledisha\Desktop\PsychHub\database\venv"

# 2. Upgrade pip in the virtualenv
& "c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\python.exe" -m pip install --upgrade pip

# 3. Install testing and dev dependencies (pytest, pydantic, argon2-cffi)
& "c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\python.exe" -m pip install pytest pydantic pydantic-settings argon2-cffi

# 4. Install the psychhub-db package in editable development mode
& "c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\python.exe" -m pip install -e "c:\Users\Ledisha\Desktop\PsychHub\database"
```

---

## 3. Declarative Base and Common Mixins (`src/psychhub_db/core/base.py`)

### 3.1 Naming Conventions in `MetaData`

In PostgreSQL and Alembic, un-named or inconsistently named constraints cause autogenerate diff anomalies and prevent clean migrations. A global constraint naming convention must be embedded directly in the `MetaData`:

$$\text{Naming Convention Map: } \{ \text{ix}, \text{uq}, \text{ck}, \text{fk}, \text{pk} \}$$

- Index: `ix_%(column_0_label)s`
- Unique constraint: `uq_%(table_name)s_%(column_0_name)s`
- Check constraint: `ck_%(table_name)s_%(constraint_name)s`
- Foreign key: `fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s`
- Primary key: `pk_%(table_name)s`

### 3.2 Complete Code Template: `src/psychhub_db/core/base.py`

```python
"""DeclarativeBase, constraint naming conventions, and common model mixins."""

from datetime import datetime, timezone
import uuid
from typing import Any

from sqlalchemy import DateTime, MetaData, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Standardized PostgreSQL constraint naming conventions for deterministic migrations
POSTGRES_NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Authoritative base class for all PsychHub SQLAlchemy 2.x declarative models."""

    metadata = MetaData(naming_convention=POSTGRES_NAMING_CONVENTION)

    def __repr__(self) -> str:
        """Informative string representation showing table and primary key."""
        primary_keys = [
            f"{key}={getattr(self, key)!r}"
            for key in self.__table__.primary_key.columns.keys()
            if hasattr(self, key)
        ]
        return f"<{self.__class__.__name__}({', '.join(primary_keys)})>"


class UUIDPrimaryKeyMixin:
    """Mixin providing an RFC 4122 compliant UUID v4 primary key.
    
    Generates UUID v4 on client-side if unset and guarantees server-side default
    using PostgreSQL native gen_random_uuid() for direct SQL inserts.
    """

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=func.gen_random_uuid(),
        index=True,
        doc="RFC 4122 UUID v4 primary key.",
    )


class TimestampMixin:
    """Mixin providing timezone-aware created_at and updated_at timestamps.
    
    Uses PostgreSQL TIMESTAMPTZ (timestamp with time zone) ensuring all stored
    points in time are normalized to UTC.
    """

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        doc="UTC timestamp when the entity was created.",
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
        doc="UTC timestamp when the entity was last updated.",
    )
```

---

## 4. Custom Field Types (`src/psychhub_db/core/types.py`)

### 4.1 Financial Precision & Currency Design

Requirement **R3** explicitly dictates:
> "Use fixed-precision `NUMERIC(12,2)` for all monetary amounts with explicit ISO currency codes (no floating-point types)."

#### The Problem with Floating-Point Types
In binary floating-point representation (IEEE 754):
$$0.1_{10} + 0.2_{10} = 0.300000000000000044408920985006...$$
Allowing Python `float` values into financial ledger calculations causes ledger imbalances, cents leakage, and reconciliation failure.

#### Architectural Solution
1. **`StrictNumeric` TypeDecorator**:
   - Compiles to PostgreSQL `NUMERIC(12, 2)`.
   - In `process_bind_param`: **Strictly rejects Python `float`** with a `TypeError`. Accepts only `decimal.Decimal`, `int`, or valid numeric `str`.
   - Automatically quantizes to exactly 2 decimal places (`Decimal('0.01')`) using banker's rounding (`ROUND_HALF_EVEN`).
   - In `process_result_value`: Converts database values to quantized `decimal.Decimal`.
2. **`CurrencyCode` TypeDecorator**:
   - Compiles to `VARCHAR(3)` / `CHAR(3)`.
   - Validates that the currency is a 3-character uppercase ISO 4217 currency code (e.g., `'KES'`, `'USD'`, `'EUR'`, `'GBP'`).
3. **`Money` Composite Value Object**:
   - Immutable frozen dataclass `Money(amount: Decimal, currency: str = "KES")`.
   - Rejecting float on construction, validating currency, and providing arithmetic operators (`+`, `-`, `*`).
   - Integrated with SQLAlchemy's `composite(Money, amount_col, currency_col)` pattern.

---

### 4.2 Booking Concurrency & Range Types (`TSTZRANGE`)

Requirement **R3** and Domain 4 require PostgreSQL `tstzrange` with GiST exclusion constraints (`btree_gist`) to prevent overlapping slot reservations.

#### Interval Mechanics: Half-Open `[)`
Appointments must be represented as half-open intervals:
$$[\text{start\_time}, \text{end\_time}) = \{ t \mid \text{start\_time} \le t < \text{end\_time} \}$$
- Inclusive start `[`: Session starts at 10:00:00.
- Exclusive end `)`: Session ends at 11:00:00.
- Consecutively scheduled appointments:
  $$[10:00, 11:00) \cap [11:00, 12:00) = \emptyset$$
  Because the upper bound is exclusive and lower bound inclusive, adjacent appointments do not intersect!
  If closed intervals `[]` were used, 11:00 would intersect both sessions and trigger a false conflict.

#### Python & Driver Support:
- In `psycopg 3`, PostgreSQL ranges map to `psycopg.types.range.Range`.
- In SQLAlchemy 2.1+, `sqlalchemy.dialects.postgresql.TSTZRANGE` compiles directly to PostgreSQL `tstzrange`.
- Custom `DateTimeRange` TypeDecorator accepts `psycopg.types.range.Range`, tuples of `(datetime, datetime)`, and enforces:
  1. `lower < upper` (positive duration).
  2. `bounds='[)'` (half-open).
  3. Timezone-aware UTC datetimes.

---

### 4.3 Complete Code Template: `src/psychhub_db/core/types.py`

```python
"""Custom SQLAlchemy types and value objects enforcing PsychHub domain integrity."""

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_EVEN, InvalidOperation
from typing import Any, Tuple, Union

from psycopg.types.range import Range
from sqlalchemy import String, Numeric, DateTime, TypeDecorator
from sqlalchemy.dialects.postgresql import TSTZRANGE


# ============================================================================
# 1. Financial Precision & Money Types
# ============================================================================

SUPPORTED_CURRENCIES = frozenset({"KES", "USD", "EUR", "GBP", "UGX", "TZS", "RWF", "ZAR"})


class StrictNumeric(TypeDecorator):
    """Fixed-precision numeric column rejecting binary floating-point values.
    
    Enforces exact 2 decimal places and mandates decimal.Decimal or integer inputs.
    Rejects any Python float to eliminate binary rounding discrepancies.
    """

    impl = Numeric(12, 2)
    cache_ok = True

    def process_bind_param(self, value: Any, dialect: Any) -> Decimal | None:
        if value is None:
            return None
        if isinstance(value, float):
            raise TypeError(
                f"Floating-point value {value!r} rejected for financial column. "
                "Floating-point arithmetic introduces precision loss. "
                "Use decimal.Decimal or integer amounts."
            )
        if isinstance(value, (int, str)):
            try:
                value = Decimal(str(value))
            except (InvalidOperation, ValueError) as err:
                raise ValueError(f"Invalid monetary numeric string {value!r}") from err
        elif not isinstance(value, Decimal):
            raise TypeError(f"Expected decimal.Decimal, got {type(value).__name__}: {value!r}")

        # Quantize to 2 decimal places with banker's rounding
        return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)

    def process_result_value(self, value: Any, dialect: Any) -> Decimal | None:
        if value is None:
            return None
        return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)


class CurrencyCode(TypeDecorator):
    """ISO 4217 three-letter currency code type with uppercase normalization."""

    impl = String(3)
    cache_ok = True

    def process_bind_param(self, value: Any, dialect: Any) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise TypeError(f"Currency must be a string, got {type(value).__name__}")
        normalized = value.strip().upper()
        if len(normalized) != 3 or not normalized.isalpha():
            raise ValueError(f"Invalid ISO 4217 currency code: {value!r}. Must be 3 alphabetic characters.")
        return normalized

    def process_result_value(self, value: Any, dialect: Any) -> str | None:
        return value


@dataclass(frozen=True)
class Money:
    """Immutable composite value object representing a monetary amount and currency."""

    amount: Decimal
    currency: str = "KES"

    def __post_init__(self) -> None:
        if isinstance(self.amount, float):
            raise TypeError(
                f"Float {self.amount!r} forbidden in Money. Use decimal.Decimal."
            )
        object.__setattr__(
            self,
            "amount",
            Decimal(str(self.amount)).quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN),
        )
        norm_curr = str(self.currency).strip().upper()
        if len(norm_curr) != 3:
            raise ValueError(f"Invalid currency code: {self.currency!r}")
        object.__setattr__(self, "currency", norm_curr)

    def __composite_values__(self) -> Tuple[Decimal, str]:
        return self.amount, self.currency

    def __add__(self, other: "Money") -> "Money":
        if not isinstance(other, Money) or self.currency != other.currency:
            raise ValueError(f"Cannot add money of differing currencies: {self.currency} vs {getattr(other, 'currency', None)}")
        return Money(self.amount + other.amount, self.currency)

    def __sub__(self, other: "Money") -> "Money":
        if not isinstance(other, Money) or self.currency != other.currency:
            raise ValueError(f"Cannot subtract money of differing currencies: {self.currency} vs {getattr(other, 'currency', None)}")
        return Money(self.amount - other.amount, self.currency)


# ============================================================================
# 2. Temporal & Concurrency Range Types
# ============================================================================

def make_booking_range(start: datetime, end: datetime) -> Range[datetime]:
    """Constructs a validated half-open '[)' UTC timestamp range for slot reservations."""
    if not isinstance(start, datetime) or not isinstance(end, datetime):
        raise TypeError("start and end must be datetime instances")
    
    # Ensure timezone awareness (defaulting to UTC if naive)
    if start.tzinfo is None:
        start = start.replace(tzinfo=timezone.utc)
    else:
        start = start.astimezone(timezone.utc)
        
    if end.tzinfo is None:
        end = end.replace(tzinfo=timezone.utc)
    else:
        end = end.astimezone(timezone.utc)

    if start >= end:
        raise ValueError(f"Range start ({start}) must be strictly earlier than end ({end})")

    return Range(lower=start, upper=end, bounds="[)")


class DateTimeRange(TypeDecorator):
    """PostgreSQL TSTZRANGE wrapper enforcing half-open '[)' intervals and UTC normalization."""

    impl = TSTZRANGE
    cache_ok = True

    def process_bind_param(
        self, value: Union[Range[datetime], Tuple[datetime, datetime], None], dialect: Any
    ) -> Range[datetime] | None:
        if value is None:
            return None
        if isinstance(value, tuple) and len(value) == 2:
            return make_booking_range(value[0], value[1])
        if isinstance(value, Range):
            # Verify bounds are half-open '[)'
            if value.bounds != "[)":
                return make_booking_range(value.lower, value.upper)
            return value
        raise TypeError(f"Invalid range value: {value!r}. Expected psycopg Range or (start, end) tuple.")

    def process_result_value(self, value: Any, dialect: Any) -> Range[datetime] | None:
        return value


# ============================================================================
# 3. Timezone-Aware UTC Timestamp Type
# ============================================================================

class UTCDateTime(TypeDecorator):
    """DateTime type that guarantees timezone-aware UTC datetime instances in Python."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: Any, dialect: Any) -> datetime | None:
        if value is None:
            return None
        if not isinstance(value, datetime):
            raise TypeError(f"Expected datetime object, got {type(value).__name__}")
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    def process_result_value(self, value: Any, dialect: Any) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
```

---

## 5. Alembic Setup & Migration Architecture

### 5.1 Dynamic Model Discovery Principle

When Alembic executes `alembic revision --autogenerate`, it compares `target_metadata` against the current database schema. If models are defined across separate domain modules (`identity.py`, `professional.py`, etc.), they are **only** visible to Alembic if their modules have been imported into Python memory before `target_metadata = Base.metadata` is accessed!

To achieve zero-friction automatic detection of all future models:
1. `src/psychhub_db/models/__init__.py` will import all domain model modules.
2. `alembic/env.py` will import `psychhub_db.models` and `Base` from `psychhub_db.core.base`.
3. `alembic.ini` will set `prepend_sys_path = src` so imports resolve cleanly from the standalone package root.

---

### 5.2 Configuration File: `database/alembic.ini`

```ini
# A generic, single database configuration.

[alembic]
# path to migration scripts
script_location = alembic

# template used to generate migration file names; The default value is %(rev)s_%(slug)s
file_template = %(rev)s_%(slug)s

# sys.path path, will be prepended to sys.path if present.
# defaults to the current working directory.
prepend_sys_path = src

# timezone to use when rendering the date within the migration file
# as well as the filename.
# string value is passed to dateutil.tz.gettz()
# leave blank for localtime
timezone = UTC

# max length of characters to apply to the
# "slug" field in the generated file name.
max_slug_length = 40

# set to 'true' to run the environment during
# the 'revision' command, regardless of autogenerate
# revision_environment = false

# set to 'true' to allow .pyc and .pyo files without
# a source .py file to be detected as revisions in the
# versions/ directory
# sourceless = false

# version location specification; This defaults
# to alembic/versions.  When using multiple version
# directories, initial revisions must be specified with --version-path.
version_locations = %(here)s/alembic/versions

# the output encoding used when revision files
# are written from script.py.mako
# output_encoding = utf-8

# Default connection URL for development migrations
# Can be overridden by PSYCHHUB_DATABASE_URL or DATABASE_URL environment variables
sqlalchemy.url = postgresql+psycopg://postgres:postgres@localhost:5432/psychhub_development

[post_write_hooks]

# Logging configuration
[loggers]
keys = root,sqlalchemy,alembic

[handlers]
keys = console

[formatters]
keys = generic

[logger_root]
level = WARN
handlers = console
qualname =

[logger_sqlalchemy]
level = WARN
handlers =
qualname = sqlalchemy.engine

[logger_alembic]
level = INFO
handlers =
qualname = alembic

[handler_console]
class = StreamHandler
args = (sys.stderr,)
level = NOTSET
formatter = generic

[formatter_generic]
format = %(levelname)-5.5s [%(name)s] %(message)s
datefmt = %H:%M:%S
```

---

### 5.3 Complete Code Template: `database/alembic/env.py`

```python
"""Alembic migration environment for PsychHub database."""

from logging.config import fileConfig
import os
import sys

from alembic import context
from sqlalchemy import engine_from_config, pool, text

# 1. Windows libpq.dll registration hook
if sys.platform == "win32" and hasattr(os, "add_dll_directory"):
    pg_bin_candidates = [
        r"C:\Program Files\PostgreSQL\18\bin",
        r"C:\Program Files\PostgreSQL\18\pgAdmin 4\runtime",
    ]
    for candidate in pg_bin_candidates:
        if os.path.isdir(candidate):
            try:
                os.add_dll_directory(candidate)
            except OSError:
                pass

# 2. Add src to sys.path if not present
current_dir = os.path.dirname(os.path.abspath(__file__))
database_root = os.path.dirname(current_dir)
src_dir = os.path.join(database_root, "src")
if src_dir not in sys.path:
    sys.path.insert(0, src_dir)

# 3. Import Base metadata and all domain models to ensure automatic detection
from psychhub_db.core.base import Base

# Import models module so all declared tables register with Base.metadata
try:
    import psychhub_db.models  # noqa: F401
except ImportError:
    pass

# this is the Alembic Config object
config = context.config

# Interpret the config file for Python logging.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Set target metadata for autogenerate
target_metadata = Base.metadata


def get_url() -> str:
    """Retrieve database URL from environment or alembic.ini."""
    return os.environ.get(
        "PSYCHHUB_DATABASE_URL",
        os.environ.get("DATABASE_URL", config.get_main_option("sqlalchemy.url")),
    )


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.
    
    This configures the context with just a URL and not an Engine, though an Engine
    is acceptable here as well. By skipping the Engine creation we don't even need
    a DBAPI to be available.
    """
    url = get_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode.
    
    In this scenario we need to create an Engine and associate a connection with the context.
    """
    configuration = config.get_section(config.config_ini_section, {})
    configuration["sqlalchemy.url"] = get_url()

    connectable = engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        # Ensure PostgreSQL extension btree_gist exists before creating tables/constraints
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS btree_gist;"))
        connection.commit()

        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            compare_server_default=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
```

---

### 5.4 Enhanced Migration Template: `database/alembic/script.py.mako`

```mako
"""${message}

Revision ID: ${up_revision}
Revises: ${down_revision | comma,n}
Create Date: ${create_date}

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
import psychhub_db.core.types

# revision identifiers, used by Alembic.
revision: str = ${repr(up_revision)}
down_revision: Union[str, None] = ${repr(down_revision)}
branch_labels: Union[str, Sequence[str], None] = ${repr(branch_labels)}
depends_on: Union[str, Sequence[str], None] = ${repr(depends_on)}


def upgrade() -> None:
    ${upgrades if upgrades else "pass"}


def downgrade() -> None:
    ${downgrades if downgrades else "pass"}
```

---

## 6. Model Registry Pattern: `src/psychhub_db/models/__init__.py`

To satisfy the contract that importing `psychhub_db.models` automatically registers every domain model with `Base.metadata`, `src/psychhub_db/models/__init__.py` should be initialized as follows:

```python
"""PsychHub domain models registry.

Importing this package ensures that all domain model classes across all 7 core
domains are loaded into Python memory and registered with Base.metadata.
"""

__all__ = [
    "identity",
    "professional",
    "learning",
    "engagement",
    "booking",
    "finance",
    "admin",
    "audit",
    "safeguarding",
]

# When domain modules are implemented in Milestones 2-6, they will be imported here:
# from psychhub_db.models import identity
# from psychhub_db.models import professional
# from psychhub_db.models import learning
# from psychhub_db.models import engagement
# from psychhub_db.models import booking
# from psychhub_db.models import finance
# from psychhub_db.models import admin
# from psychhub_db.models import audit
# from psychhub_db.models import safeguarding
```

---

## 7. Verification Test Suite Blueprint

The Worker must include unit tests verifying `Base`, mixins, and custom types before concluding Milestone 1.

### 7.1 `database/tests/unit/test_base_mixins.py`

```python
"""Unit tests verifying DeclarativeBase, UUIDPrimaryKeyMixin, and TimestampMixin."""

from datetime import datetime, timezone
import uuid
import pytest
from sqlalchemy import Column, String, create_engine, select
from sqlalchemy.orm import Session

from psychhub_db.core.base import Base, UUIDPrimaryKeyMixin, TimestampMixin


class MockEntity(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "test_mock_entities"
    name = Column(String(50), nullable=False)


@pytest.fixture
def in_memory_session():
    # Use SQLite in-memory for fast unit verification of mixins & attributes
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


def test_uuid_primary_key_generation(in_memory_session: Session):
    """Verifies that UUID primary keys are generated client-side automatically."""
    entity = MockEntity(name="Test Entity")
    assert entity.id is not None
    assert isinstance(entity.id, uuid.UUID)

    in_memory_session.add(entity)
    in_memory_session.commit()
    in_memory_session.refresh(entity)

    assert entity.id is not None
    assert entity.name == "Test Entity"


def test_naming_convention():
    """Verifies that constraint naming conventions are configured on Base.metadata."""
    assert Base.metadata.naming_convention is not None
    assert "uq" in Base.metadata.naming_convention
    assert "fk" in Base.metadata.naming_convention
    assert "pk" in Base.metadata.naming_convention
```

### 7.2 `database/tests/unit/test_custom_types.py`

```python
"""Unit tests verifying StrictNumeric, Money, CurrencyCode, and DateTimeRange."""

from datetime import datetime, timezone
from decimal import Decimal
import pytest
from psycopg.types.range import Range

from psychhub_db.core.types import (
    StrictNumeric,
    CurrencyCode,
    Money,
    make_booking_range,
    DateTimeRange,
)


def test_strict_numeric_rejects_floats():
    """Verifies that StrictNumeric explicitly rejects Python float instances."""
    type_instance = StrictNumeric()

    with pytest.raises(TypeError, match="Floating-point value .* rejected for financial column"):
        type_instance.process_bind_param(100.50, None)

    with pytest.raises(TypeError):
        type_instance.process_bind_param(0.01, None)


def test_strict_numeric_accepts_decimals_and_quantizes():
    """Verifies that StrictNumeric accepts Decimal, integer, string, and quantizes to 2 decimals."""
    type_instance = StrictNumeric()

    result = type_instance.process_bind_param(Decimal("100.555"), None)
    assert result == Decimal("100.56")

    result_int = type_instance.process_bind_param(500, None)
    assert result_int == Decimal("500.00")

    result_str = type_instance.process_bind_param("250.75", None)
    assert result_str == Decimal("250.75")


def test_currency_code_validation():
    """Verifies that CurrencyCode enforces 3 uppercase alphabetic characters."""
    curr_type = CurrencyCode()

    assert curr_type.process_bind_param("kes", None) == "KES"
    assert curr_type.process_bind_param("USD", None) == "USD"

    with pytest.raises(ValueError):
        curr_type.process_bind_param("US", None)

    with pytest.raises(ValueError):
        curr_type.process_bind_param("US1", None)


def test_money_value_object():
    """Verifies that Money composite object operates strictly with Decimals."""
    m1 = Money(Decimal("1000.00"), "KES")
    m2 = Money(Decimal("250.50"), "KES")

    m_sum = m1 + m2
    assert m_sum.amount == Decimal("1250.50")
    assert m_sum.currency == "KES"

    with pytest.raises(TypeError):
        Money(100.50, "KES")

    m_usd = Money(Decimal("100.00"), "USD")
    with pytest.raises(ValueError, match="Cannot add money of differing currencies"):
        _ = m1 + m_usd


def test_booking_range_half_open_bounds():
    """Verifies that make_booking_range produces half-open '[)' UTC ranges."""
    start = datetime(2026, 11, 10, 10, 0, 0, tzinfo=timezone.utc)
    end = datetime(2026, 11, 10, 11, 0, 0, tzinfo=timezone.utc)

    r = make_booking_range(start, end)
    assert r.lower == start
    assert r.upper == end
    assert r.bounds == "[)"

    # Adjacent ranges must not intersect
    start2 = datetime(2026, 11, 10, 11, 0, 0, tzinfo=timezone.utc)
    end2 = datetime(2026, 11, 10, 12, 0, 0, tzinfo=timezone.utc)
    r2 = make_booking_range(start2, end2)

    # Empty intersection between [10, 11) and [11, 12)
    assert not (r.upper > r2.lower and r.lower < r2.upper)


def test_booking_range_rejects_negative_duration():
    """Verifies that range start >= end is rejected."""
    start = datetime(2026, 11, 10, 12, 0, 0, tzinfo=timezone.utc)
    end = datetime(2026, 11, 10, 11, 0, 0, tzinfo=timezone.utc)

    with pytest.raises(ValueError, match="Range start .* must be strictly earlier than end"):
        make_booking_range(start, end)
```

---

## 8. Implementation Roadmap for Lead Database Architect Worker

The worker should execute Milestone 1 following these sequenced steps:

1. **Scaffold Directory Tree**:
   Create `database/src/psychhub_db/core`, `database/src/psychhub_db/models`, `database/alembic/versions`, `database/tests/unit`.
2. **Environment & Virtualenv Setup**:
   - Run `& "C:\Program Files\PostgreSQL\18\pgAdmin 4\python\python.exe" -m venv database\venv`.
   - Install `pytest`, `pydantic`, `pydantic-settings`, `argon2-cffi` into `database\venv`.
   - Install `database` in editable mode: `& .\database\venv\Scripts\pip.exe install -e .`.
3. **Core Modules Implementation**:
   - Write `database/src/psychhub_db/__init__.py` with the Windows DLL hook.
   - Write `database/src/psychhub_db/core/base.py` (`Base`, `UUIDPrimaryKeyMixin`, `TimestampMixin`).
   - Write `database/src/psychhub_db/core/types.py` (`StrictNumeric`, `CurrencyCode`, `Money`, `DateTimeRange`, `UTCDateTime`).
   - Write `database/src/psychhub_db/models/__init__.py`.
4. **Alembic Configuration**:
   - Write `database/alembic.ini`.
   - Write `database/alembic/env.py` (with DLL hook, `btree_gist` execution, and `Base.metadata` target).
   - Write `database/alembic/script.py.mako`.
5. **Unit Verification**:
   - Write `database/tests/unit/test_base_mixins.py` and `database/tests/unit/test_custom_types.py`.
   - Execute `& .\database\venv\Scripts\pytest.exe tests\unit` to verify 100% test pass.
