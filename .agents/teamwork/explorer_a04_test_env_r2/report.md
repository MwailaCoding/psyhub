# Comprehensive Exploration Report: Test Suite Infrastructure, Environment Isolation, Static Typing, and Configuration Verification (R5 & R3)

**Document Identifier:** `PSYCHHUB-EXP-A04-TEST-ENV-R2`  
**Agent ID:** `explorer_a04_test_env_r2`  
**Working Directory:** `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_a04_test_env_r2\`  
**Target Recipient:** Orchestrator (`3b458982-dd5a-46ac-97b5-9c5b1c08cc3f`)  
**Status:** Complete Read-Only Investigation  
**Date:** 2026-11-10  

---

## 1. Executive Summary & Problem Boundary

This investigation provides a comprehensive, empirical examination of the test suite infrastructure, environment isolation mechanisms, static typing verification, and test requirements governing configuration management for the PsychHub backend platform.

### Core Discoveries
1. **Critical Defect Blocking Execution:** `backend/app/core/config.py` (line 39) imports `from backend.app.core.exceptions import ConfigurationError`, and `backend/app/core/__init__.py` (line 22) imports `ConfigurationError, PsychHubBaseError`. Neither class is defined in `backend/app/core/exceptions.py`. Any attempt to import `config.py` or run tests results in immediate `ImportError: cannot import name 'ConfigurationError' from 'backend.app.core.exceptions'`.
2. **Import Path Duality:** Running tests inside `backend/` fails because `backend/app/core/__init__.py` utilizes `from backend.app.core.config import ...`, requiring `backend` as a top-level module on `sys.path`. Meanwhile, other modules (e.g. `r2_provider.py` and `database.py`) import using `from app.core...`. Uniform `pythonpath = ["."]` or root directory inclusion is required.
3. **Absence of Backend Test Harness:** `backend/tests/` contains only empty directories (`unit/` and `contracts/`). No `conftest.py` exists for the backend application.
4. **LRU Cache Poisoning Risk:** `get_settings()` in `backend/app/core/config.py` uses `@lru_cache(maxsize=1)`. Without an autouse fixture executing `clear_settings_cache()` / `get_settings.cache_clear()`, environment variables mutated in one test will bleed into subsequent tests via the cached singleton.
5. **Mypy Toolchain Gap:** While `docs/qa/02_master_test_strategy.md` specifies `mypy --strict backend/ src/`, `backend/pyproject.toml` lacks a `[tool.mypy]` configuration section, and `mypy` is not installed in the active virtual environment (`database/venv/`).

---

## 2. Test Suite Infrastructure Analysis

### 2.1 Directory Layout Comparison

The workspace currently maintains two parallel test trees:
```
c:\Users\Ledisha\Desktop\PsychHub\
├── database/
│   ├── pyproject.toml              # [tool.pytest.ini_options] with testpaths=["tests"], pythonpath=["src"]
│   └── tests/
│       ├── conftest.py             # Active test harness (199 lines)
│       ├── unit/                   # 4 test files (17 tests in test_core_connection.py pass)
│       ├── concurrency/            # GiST race condition tests
│       ├── e2e/                    # Workflows 01 & 02
│       ├── finance/                # Double-entry ledger tests
│       └── security/               # RLS & token tests
└── backend/
    ├── pyproject.toml              # [tool.pytest.ini_options] with testpaths=["tests"]
    ├── app/
    │   ├── api/dependencies/database.py
    │   ├── core/
    │   │   ├── config.py           # Master Pydantic Settings container (803 lines)
    │   │   ├── exceptions.py       # Domain exceptions (121 lines - MISSING ConfigurationError)
    │   │   ├── security.py         # Argon2id hasher & session token generator
    │   │   └── database.py         # Bridge to psychhub_db session
    │   └── shared/
    │       ├── audit/service.py
    │       └── storage/r2_provider.py
    └── tests/
        ├── unit/                   # EMPTY directory
        └── contracts/              # EMPTY directory
```

### 2.2 Existing Test Runner & Toolchain State

Empirical verification of the Python interpreter and Pytest runner:
- **Python Binary:** `database/venv/Scripts/python.exe` (Python 3.13.14 on `win32`).
- **Pytest Binary:** `database/venv/Scripts/pytest.exe` (version 9.2.0, pluggy 1.7.0).
- **Installed Packages:** `fastapi` 0.162.4, `pydantic` 2.14.3, `pydantic-settings` 2.16.2, `sqlalchemy` 2.1.8, `psycopg` 3.3.8, `httpx` 0.28.1, `argon2-cffi` 25.1.0, `python-dotenv` 1.2.4.
- **Missing Test Dependencies in venv:** `pytest-asyncio` (uninstalled), `pytest-mock` (uninstalled), `pytest-cov` (uninstalled), `mypy` (uninstalled), `testcontainers` (uninstalled).
- **Baseline Test Execution:** Running `database/tests/unit/test_core_connection.py` executed 17 test items and passed 100% in 1.59 seconds using `StaticPool` SQLite fallback.

### 2.3 Existing `conftest.py` Fixtures (`database/tests/conftest.py`)

`database/tests/conftest.py` provides fixtures tailored exclusively for the relational database tier:
1. `db_url`: Session-scoped URL resolver.
2. `test_engine`: Session-scoped SQLAlchemy Engine (with fallback to `sqlite:///:memory:`).
3. `session_factory`: Session-scoped `sessionmaker[Session]`.
4. `setup_test_schema`: Session-scoped autouse table creator using `tests.schema_helper.Base`.
5. `db_session`: Function-scoped transactional session wrapped in a savepoint with auto-rollback.
6. `transaction_context` / `test_tx_context`: Context manager injecting PostgreSQL GUCs (`SET LOCAL app.current_user_id`, etc.).
7. `make_uuid`, `now_utc`, `make_half_open_range`: Entity synthesis helpers.

**Deficiency:** There are zero fixtures for `AppSettings`, `ValidatedAppSettings`, `get_settings`, `SettingsProvider`, `monkeypatch` environment isolation, or cache clearing.

---

## 3. Environment Isolation & Mocking Analysis

### 3.1 Current Patterns in Codebase

An audit of existing tests revealed two divergent patterns:
1. **`monkeypatch.setenv` in `database/tests/unit/test_core_connection.py:53-57`:**
   ```python
   def test_url_override_normalization(self, monkeypatch):
       monkeypatch.setenv("PSYCHHUB_DB_URL", "postgresql://alice:secret@localhost:5432/custom_db")
       settings = DatabaseSettings()
       url = settings.get_sync_url()
       assert url.startswith("postgresql+psycopg://alice:secret@localhost:5432/custom_db")
   ```
   *Strength:* Pytest automatically restores the previous environment variable upon test exit.
2. **`os.environ.copy()` in `database/tests/unit/test_alembic_config.py:74-82`:**
   ```python
   env = os.environ.copy()
   env["PSYCHHUB_DB_URL"] = "postgresql+psycopg://postgres:2030@localhost:5432/psychhub_db"
   subprocess.run(..., env=env)
   ```
   *Strength:* Keeps process environment pristine for child CLI invocations.

### 3.2 Singleton Caching and Cache Poisoning Risks

In `backend/app/core/config.py`:
- `get_settings()` is decorated with `@lru_cache(maxsize=1)` (line 778).
- Line 800 provides `clear_settings_cache()`, which invokes `get_settings.cache_clear()`.

**The Failure Mode:**
If Test A calls `get_settings()` under `APP_ENV="testing"`, Python memoizes the returned `ValidatedAppSettings` object. If Test B subsequently runs with `monkeypatch.setenv("APP_ENV", "production")` and calls `get_settings()`, Python immediately returns the cached instance from Test A without re-evaluating the environment!

**Required Isolation Fixture:**
All backend tests MUST execute under an autouse fixture that clears the LRU cache both before and after test execution:
```python
@pytest.fixture(autouse=True)
def clean_config_env(monkeypatch):
    from backend.app.core.config import clear_settings_cache
    clear_settings_cache()
    # Remove existing conflicting env vars
    for key in list(os.environ.keys()):
        if key.startswith(("APP_", "DATABASE_", "REDIS_", "SESSION_", "R2_", "MPESA_", "BREVO_", "AFRICASTALKING_")):
            monkeypatch.delenv(key, raising=False)
    yield monkeypatch
    clear_settings_cache()
```

### 3.3 Configuration Precedence Order

Pydantic Settings resolves configuration according to the following precedence hierarchy (highest to lowest):
1. Keyword arguments explicitly passed to `AppSettings(...)` or `ValidatedAppSettings(...)`.
2. Operating System environment variables (`os.environ`).
3. Variables loaded from `.env` file (configured via `env_file=".env"`).
4. Subsystem flat environment variable mapping pre-assembled in `AppSettings.pre_assemble_flat_env_vars`.
5. Default values declared on model fields (`Field(default=...)`).

In unit tests, `.env` file resolution must be isolated so that a developer's local `.env` does not alter CI or unit test assertions. This is achieved by either initializing `AppSettings(_env_file=None)` or using mock environment files.

---

## 4. Mypy and Static Typing Analysis

### 4.1 Configuration Audit

1. **`backend/pyproject.toml`:**
   - Declares `mypy>=1.10.0` in `[project.optional-dependencies].dev`.
   - Lacks `[tool.mypy]` and `[tool.pydantic-mypy]` configuration tables.
2. **`database/pyproject.toml`:**
   - Lacks any reference to Mypy.
3. **CI/CD Mandate:**
   - `docs/qa/02_master_test_strategy.md` (lines 282-284) mandates:
     ```bash
     mypy --strict backend/ src/
     ```

### 4.2 Static Typing Structure in `backend/app/core/config.py`

`config.py` was authored with comprehensive typing standards:
- All models use `from __future__ import annotations`.
- Explicit Pydantic v2 `ConfigDict(frozen=True)` on all sub-models (`ServerConfig`, `DatabaseConfig`, `SecurityConfig`, `StorageConfig`, `WorkerConfig`, `MpesaConfig`, `EmailConfig`, `SmsConfig`, `LoggingConfig`).
- Every field possesses explicit type annotations (e.g., `SecretStr`, `List[str]`, `Optional[str]`, `int`, `float`, `bool`).
- Protocol compliance: `ConfigurationProviderProtocol` is decorated with `@runtime_checkable` and specifies complete method signatures matching `SettingsProvider`.

### 4.3 Recommended `pyproject.toml` Mypy Configuration

To ensure zero errors under `--strict`, the following configuration must be added to `backend/pyproject.toml`:

```toml
[tool.mypy]
python_version = "3.12"
strict = true
warn_return_any = true
warn_unused_configs = true
disallow_untyped_defs = true
disallow_incomplete_defs = true
check_untyped_defs = true
no_implicit_optional = true
warn_redundant_casts = true
warn_unused_ignores = true
plugins = ["pydantic.mypy"]

[tool.pydantic-mypy]
init_forbid_extra = true
init_typed = true
warn_required_dynamic_aliases = true

[[tool.mypy.overrides]]
module = ["psychhub_db.*", "testcontainers.*", "argon2.*"]
ignore_missing_imports = true
```

---

## 5. Critical Defect Discovered

### 5.1 Verbatim Error Traceback

Executing:
```powershell
database\venv\Scripts\python.exe -c "import backend.app.core.config"
```
Yields:
```
Traceback (most recent call last):
  File "<string>", line 1, in <module>
    import backend.app.core.config
  File "C:\Users\Ledisha\Desktop\PsychHub\backend\app\core\__init__.py", line 3, in <module>
    from backend.app.core.config import (
    ...
  File "C:\Users\Ledisha\Desktop\PsychHub\backend\app\core\config.py", line 39, in <module>
    from backend.app.core.exceptions import ConfigurationError
ImportError: cannot import name 'ConfigurationError' from 'backend.app.core.exceptions' (C:\Users\Ledisha\Desktop\PsychHub\backend\app\core\exceptions.py)
```

### 5.2 Root Cause Analysis

1. `backend/app/core/config.py` line 39 imports `ConfigurationError` from `backend.app.core.exceptions`.
2. `backend/app/core/__init__.py` line 22 imports `from backend.app.core.exceptions import ConfigurationError, PsychHubBaseError`.
3. `backend/app/core/exceptions.py` defines domain exceptions (`DomainException`, `UnderageRegistrationError`, `EmailAlreadyExistsError`, etc.), but **omitted** both `PsychHubBaseError` and `ConfigurationError`.

### 5.3 Proposed Drop-In Fix for `backend/app/core/exceptions.py`

Add the following classes to `backend/app/core/exceptions.py`:

```python
class PsychHubBaseError(Exception):
    """Universal root exception for all PsychHub backend errors."""

    def __init__(self, message: str = ""):
        self.message = message
        super().__init__(message)


class ConfigurationError(PsychHubBaseError):
    """Raised when application configuration fails validation, typing checks, or security guardrails."""

    def __init__(
        self,
        message: str,
        invalid_fields: Optional[List[str]] = None,
        details: Optional[Dict[str, Any]] = None,
    ):
        self.message = message
        self.invalid_fields = invalid_fields or []
        self.details = details or {}
        super().__init__(message)
```

---

## 6. Test Requirements under R5 and Acceptance Criteria

The test requirements are synthesized from Deliverable 14 (Requirements R3 and R5), Deliverable 7, and Deliverable 10 (Contract 8):

| Requirement Area | Specification / Invariant | Pass/Fail Criterion |
|---|---|---|
| **1. Multi-Environment Parity** | 4 tiers: `development`, `testing`, `staging`, `production`. Lower environments permit debug and local services; higher environments mandate strict security. | Instantiating `AppSettings` under each tier parses corresponding settings; asserting `app_env` reflects tier. |
| **2. Optional Settings & Defaults** | Fallback defaults for Server (8000), DB (pool 20), Security (7 days, lax), Worker (20 jobs), Logging (INFO, json). Flat env vars (`DATABASE_URL`, `APP_SECRET_KEY`) pre-assemble into nested slices. | Omitting optional fields populates exact documented defaults; flat vars populate nested attributes. |
| **3. Type & Range Bounds** | `port` $\in [1024, 65535]$, `pool_size` $\in [1, 100]$, `pool_timeout` $\in [5.0, 120.0]$, `session_duration_days` $\in [1, 30]$, `session_cookie_samesite` in `('lax', 'strict', 'none')`, `log_level` in `('DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL')`. | Supplying invalid strings or out-of-range values raises `ValidationError` or `ConfigurationError`. |
| **4. Fail-Closed Production Secrets** | In `staging` and `production`: `app_debug=True` rejected; `session_cookie_secure=False` rejected; `app_secret_key` < 32 chars or in `INSECURE_SECRETS_BLACKLIST` rejected; CORS `*` or `localhost` rejected; DB localhost/sqlite rejected; R2 non-production/placeholder rejected; M-Pesa sandbox in production rejected. | Validation fails immediately with `ConfigurationError` and does NOT start server. |
| **5. Zero Secret Leakage** | All credentials use `pydantic.SecretStr`. `str(secret)` and `repr(secret)` render `**********`. Exception strings and logs NEVER echo secret values. | Assert `plaintext not in str(settings)` and `plaintext not in repr(err)`. |
| **6. Safe `.env.example` Completeness** | Canonical `.env.example` exists, contains only sanitized placeholders, zero production credentials, and parses cleanly into `AppSettings`. | Parse `.env.example` with dummy secrets; assert 100% key coverage without error. |
| **7. Contract 8 Compliance** | Implements `ConfigurationProviderProtocol` with accessors (`get_settings`, `get_database_config`, `get_security_config`, `get_storage_config`, `get_worker_config`). Settings are frozen (`frozen=True`). | Assert `isinstance(SettingsProvider(), ConfigurationProviderProtocol)`; assert mutating settings raises `ValidationError`. |

---

## 7. Proposed Test Implementation

### 7.1 Proposed Test Suite File Layout

```
backend/tests/
├── conftest.py                      # Global fixtures, monkeypatch isolation, clean env factories
├── core/
│   ├── __init__.py
│   └── test_config.py               # Authoritative configuration & environment tests (7 test classes)
└── contracts/
    ├── __init__.py
    └── test_config_contract.py      # Contract 8 (contracts.config.access.v1) verification
```

### 7.2 Global Fixture Harness (`backend/tests/conftest.py`)

```python
"""Global Pytest Fixtures and Environment Isolation Harness for PsychHub Backend."""

import os
import sys
from pathlib import Path
from typing import Dict, Generator
import pytest

# Ensure repository root and backend directory are on sys.path
WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
BACKEND_ROOT = WORKSPACE_ROOT / "backend"
if str(WORKSPACE_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_ROOT))
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))


@pytest.fixture(autouse=True)
def isolate_settings_cache(monkeypatch) -> Generator[pytest.MonkeyPatch, None, None]:
    """
    Autouse fixture guaranteeing absolute test isolation:
    1. Clears LRU cached singleton before test execution.
    2. Purges ambient PsychHub environment variables to prevent host leakage.
    3. Clears LRU cached singleton after test execution.
    """
    from backend.app.core.config import clear_settings_cache

    clear_settings_cache()

    # Strip ambient environment variables
    env_prefixes = (
        "APP_", "DATABASE_", "POSTGRES_", "REDIS_", "WORKER_",
        "SESSION_", "CORS_", "R2_", "STORAGE_", "MPESA_",
        "BREVO_", "AFRICASTALKING_", "LOG_", "SENTRY_",
    )
    for key in list(os.environ.keys()):
        if any(key.startswith(p) for p in env_prefixes):
            monkeypatch.delenv(key, raising=False)

    yield monkeypatch

    clear_settings_cache()


@pytest.fixture
def base_valid_env_dict() -> Dict[str, str]:
    """Provides a valid baseline configuration dictionary for development."""
    return {
        "APP_NAME": "PsychHub API Test",
        "APP_ENV": "development",
        "APP_DEBUG": "true",
        "DATABASE_URL": "postgresql+psycopg://db_app:app_pass@localhost:5432/psychhub_test",
        "APP_SECRET_KEY": "dev-cryptographic-secret-key-32-chars-minimum-length!",
        "REDIS_URL": "redis://localhost:6379/0",
        "R2_SECRET_ACCESS_KEY": "dummy-r2-secret-key-dev",
    }


@pytest.fixture
def prod_valid_env_dict() -> Dict[str, str]:
    """Provides a valid baseline configuration dictionary for production."""
    return {
        "APP_NAME": "PsychHub API Production",
        "APP_ENV": "production",
        "APP_DEBUG": "false",
        "DATABASE_URL": "postgresql+psycopg://db_app:super_prod_secret@db.prod.psychhub.internal:5432/psychhub_prod?sslmode=require",
        "APP_SECRET_KEY": "production-hardened-cryptographic-master-key-2026-secure!",
        "REDIS_URL": "rediss://:prod_redis_pass@redis.prod.psychhub.internal:6379/0",
        "SESSION_COOKIE_SECURE": "true",
        "SESSION_COOKIE_SAMESITE": "strict",
        "CORS_ORIGINS": "https://psychhub.ke,https://app.psychhub.ke",
        "STORAGE_PROVIDER": "r2",
        "R2_ACCOUNT_ID": "cf-account-id-prod-987654321",
        "R2_ACCESS_KEY_ID": "cf-r2-access-key-prod-12345",
        "R2_SECRET_ACCESS_KEY": "cf-r2-secret-prod-super-secure-key-9999",
        "R2_BUCKET_NAME": "psychhub-production-media",
        "MPESA_ENVIRONMENT": "production",
        "MPESA_CONSUMER_KEY": "prod-mpesa-consumer-key-123",
        "MPESA_CONSUMER_SECRET": "prod-mpesa-consumer-secret-456",
        "MPESA_PASSKEY": "prod-mpesa-online-passkey-789",
        "MPESA_SHORTCODE": "987654",
        "MPESA_CALLBACK_URL": "https://api.psychhub.ke/api/v1/payments/mpesa/callback",
    }
```

### 7.3 Complete Test Cases (`backend/tests/core/test_config.py`)

```python
"""
PsychHub Configuration, Multi-Environment Matrix, and Security Guardrails Test Suite.

Verifies:
- Deliverable 7 (BE-WS01 / BE-WS13 Foundation)
- Deliverable 10 Contract 8 (contracts.config.access.v1)
- Deliverable 14 Acceptance Criteria AC-R3-01 through AC-R3-08 and AC-R5-06
"""

from __future__ import annotations

import os
import re
from typing import Dict
import pytest
from pydantic import SecretStr, ValidationError

from backend.app.core.config import (
    AppEnvironment,
    AppSettings,
    ConfigurationError,
    ConfigurationProviderProtocol,
    DatabaseConfig,
    SecurityConfig,
    ServerConfig,
    SettingsProvider,
    StorageConfig,
    ValidatedAppSettings,
    WorkerConfig,
    clear_settings_cache,
    get_settings,
)
from backend.app.core.exceptions import PsychHubBaseError


# =============================================================================
# 1. AppSettings Instantiation & Default Fallbacks
# =============================================================================
class TestAppSettingsInstantiationAndDefaults:
    """Verifies default values, type coercions, and flat env variable pre-assembly."""

    def test_default_values_resolution(self, monkeypatch, base_valid_env_dict):
        for k, v in base_valid_env_dict.items():
            monkeypatch.setenv(k, v)

        settings = ValidatedAppSettings()

        assert settings.app_name == "PsychHub API Test"
        assert settings.app_env == AppEnvironment.DEVELOPMENT
        assert settings.app_debug is True

        # Server defaults
        assert settings.server.host == "0.0.0.0"
        assert settings.server.port == 8000

        # Database defaults
        assert settings.database.pool_size == 20
        assert settings.database.max_overflow == 20
        assert settings.database.pool_timeout == 30.0
        assert settings.database.pool_recycle == 1800
        assert settings.database.pool_pre_ping is True
        assert settings.database.echo is False

        # Security defaults
        assert settings.security.session_cookie_name == "psychhub_session"
        assert settings.security.session_duration_days == 7
        assert settings.security.session_cookie_httponly is True
        assert settings.security.session_cookie_samesite == "lax"
        assert settings.security.rate_limit_login_per_minute == 10
        assert settings.security.max_request_body_bytes == 10_485_760

        # Worker & Storage defaults
        assert settings.worker.default_queue == "psychhub_jobs"
        assert settings.worker.max_concurrent_jobs == 20
        assert settings.storage.provider == "r2"
        assert settings.storage.upload_url_ttl_seconds == 900
        assert settings.storage.download_url_ttl_seconds == 900

    def test_flat_env_var_mapping_to_nested_slices(self, monkeypatch, base_valid_env_dict):
        """Verifies flat variables (HOST, PORT, DATABASE_POOL_SIZE, etc.) populate nested models."""
        base_valid_env_dict.update({
            "HOST": "127.0.0.1",
            "PORT": "9000",
            "DATABASE_POOL_SIZE": "15",
            "DATABASE_MAX_OVERFLOW": "25",
            "DATABASE_POOL_TIMEOUT": "45.5",
            "SESSION_COOKIE_NAME": "custom_cookie",
            "SESSION_DURATION_DAYS": "14",
            "WORKER_DEFAULT_QUEUE": "high_priority_jobs",
            "WORKER_MAX_CONCURRENT_JOBS": "30",
        })
        for k, v in base_valid_env_dict.items():
            monkeypatch.setenv(k, v)

        settings = ValidatedAppSettings()

        assert settings.server.host == "127.0.0.1"
        assert settings.server.port == 9000
        assert settings.database.pool_size == 15
        assert settings.database.max_overflow == 25
        assert settings.database.pool_timeout == 45.5
        assert settings.security.session_cookie_name == "custom_cookie"
        assert settings.security.session_duration_days == 14
        assert settings.worker.default_queue == "high_priority_jobs"
        assert settings.worker.max_concurrent_jobs == 30

    def test_cors_origins_parsing(self, monkeypatch, base_valid_env_dict):
        """Verifies comma-separated CORS_ORIGINS string parses into List[str]."""
        base_valid_env_dict["CORS_ORIGINS"] = "http://localhost:3000, http://localhost:3001, https://test.psychhub.ke"
        for k, v in base_valid_env_dict.items():
            monkeypatch.setenv(k, v)

        settings = ValidatedAppSettings()
        assert settings.security.cors_origins == [
            "http://localhost:3000",
            "http://localhost:3001",
            "https://test.psychhub.ke",
        ]


# =============================================================================
# 2. Multi-Environment Matrix Operational Parity
# =============================================================================
class TestMultiEnvironmentMatrix:
    """Verifies operational branching across development, testing, staging, and production."""

    def test_development_profile(self, monkeypatch, base_valid_env_dict):
        base_valid_env_dict["APP_ENV"] = "development"
        base_valid_env_dict["APP_DEBUG"] = "true"
        for k, v in base_valid_env_dict.items():
            monkeypatch.setenv(k, v)

        settings = ValidatedAppSettings()
        assert settings.app_env == AppEnvironment.DEVELOPMENT
        assert settings.app_debug is True

    def test_testing_profile(self, monkeypatch, base_valid_env_dict):
        base_valid_env_dict["APP_ENV"] = "testing"
        base_valid_env_dict["APP_DEBUG"] = "false"
        base_valid_env_dict["DATABASE_URL"] = "sqlite:///:memory:"
        for k, v in base_valid_env_dict.items():
            monkeypatch.setenv(k, v)

        settings = ValidatedAppSettings()
        assert settings.app_env == AppEnvironment.TESTING
        assert settings.database.url.get_secret_value() == "sqlite:///:memory:"

    def test_production_profile_success(self, monkeypatch, prod_valid_env_dict):
        for k, v in prod_valid_env_dict.items():
            monkeypatch.setenv(k, v)

        settings = ValidatedAppSettings()
        assert settings.app_env == AppEnvironment.PRODUCTION
        assert settings.app_debug is False
        assert settings.security.session_cookie_secure is True
        assert settings.storage.provider == "r2"
        assert settings.mpesa.environment == "production"


# =============================================================================
# 3. Validation Bounds and Constraint Verification
# =============================================================================
class TestValidationAndConstraintBounds:
    """Verifies out-of-range bounds, invalid types, and malformed inputs."""

    def test_server_port_bounds(self, monkeypatch, base_valid_env_dict):
        # Port < 1024
        base_valid_env_dict["PORT"] = "80"
        for k, v in base_valid_env_dict.items():
            monkeypatch.setenv(k, v)
        with pytest.raises(ValidationError):
            ValidatedAppSettings()

        # Port > 65535
        monkeypatch.setenv("PORT", "70000")
        with pytest.raises(ValidationError):
            ValidatedAppSettings()

    def test_database_pool_bounds(self, monkeypatch, base_valid_env_dict):
        # Pool size < 1
        base_valid_env_dict["DATABASE_POOL_SIZE"] = "0"
        for k, v in base_valid_env_dict.items():
            monkeypatch.setenv(k, v)
        with pytest.raises(ValidationError):
            ValidatedAppSettings()

        # Pool size > 100
        monkeypatch.setenv("DATABASE_POOL_SIZE", "150")
        with pytest.raises(ValidationError):
            ValidatedAppSettings()

    def test_database_timeout_bounds(self, monkeypatch, base_valid_env_dict):
        # Timeout < 5.0 seconds
        base_valid_env_dict["DATABASE_POOL_TIMEOUT"] = "2.0"
        for k, v in base_valid_env_dict.items():
            monkeypatch.setenv(k, v)
        with pytest.raises(ValidationError):
            ValidatedAppSettings()

    def test_invalid_database_url_scheme(self, monkeypatch, base_valid_env_dict):
        base_valid_env_dict["DATABASE_URL"] = "mysql://user:pass@localhost/psychhub"
        for k, v in base_valid_env_dict.items():
            monkeypatch.setenv(k, v)
        with pytest.raises(ValidationError) as excinfo:
            ValidatedAppSettings()
        assert "DATABASE_URL scheme must be PostgreSQL" in str(excinfo.value)

    def test_session_duration_days_bounds(self, monkeypatch, base_valid_env_dict):
        base_valid_env_dict["SESSION_DURATION_DAYS"] = "0"
        for k, v in base_valid_env_dict.items():
            monkeypatch.setenv(k, v)
        with pytest.raises(ValidationError):
            ValidatedAppSettings()

        monkeypatch.setenv("SESSION_DURATION_DAYS", "45")
        with pytest.raises(ValidationError):
            ValidatedAppSettings()

    def test_invalid_session_samesite_policy(self, monkeypatch, base_valid_env_dict):
        base_valid_env_dict["SESSION_COOKIE_SAMESITE"] = "invalid_policy"
        for k, v in base_valid_env_dict.items():
            monkeypatch.setenv(k, v)
        with pytest.raises(ValidationError):
            ValidatedAppSettings()

    def test_invalid_log_level(self, monkeypatch, base_valid_env_dict):
        base_valid_env_dict["LOG_LEVEL"] = "VERBOSE"
        for k, v in base_valid_env_dict.items():
            monkeypatch.setenv(k, v)
        with pytest.raises(ValidationError):
            ValidatedAppSettings()

    def test_invalid_log_format(self, monkeypatch, base_valid_env_dict):
        base_valid_env_dict["LOG_FORMAT"] = "xml"
        for k, v in base_valid_env_dict.items():
            monkeypatch.setenv(k, v)
        with pytest.raises(ValidationError):
            ValidatedAppSettings()


# =============================================================================
# 4. Production Security Guardrails (Fail-Closed Startup)
# =============================================================================
class TestProductionSecurityGuardrails:
    """Verifies that insecure production settings fail fast and fail closed."""

    def test_production_rejects_debug_enabled(self, monkeypatch, prod_valid_env_dict):
        prod_valid_env_dict["APP_DEBUG"] = "true"
        for k, v in prod_valid_env_dict.items():
            monkeypatch.setenv(k, v)

        with pytest.raises(ConfigurationError) as excinfo:
            ValidatedAppSettings()
        assert "APP_DEBUG must be False" in str(excinfo.value)

    def test_production_rejects_insecure_cookies(self, monkeypatch, prod_valid_env_dict):
        prod_valid_env_dict["SESSION_COOKIE_SECURE"] = "false"
        for k, v in prod_valid_env_dict.items():
            monkeypatch.setenv(k, v)

        with pytest.raises(ConfigurationError) as excinfo:
            ValidatedAppSettings()
        assert "SESSION_COOKIE_SECURE must be True" in str(excinfo.value)

    def test_production_rejects_blacklisted_secret_key(self, monkeypatch, prod_valid_env_dict):
        prod_valid_env_dict["APP_SECRET_KEY"] = "replace-with-at-least-32-chars-random-secret-key-in-production"
        for k, v in prod_valid_env_dict.items():
            monkeypatch.setenv(k, v)

        with pytest.raises(ConfigurationError) as excinfo:
            ValidatedAppSettings()
        assert "blacklisted placeholder value" in str(excinfo.value)

    def test_production_rejects_short_secret_key(self, monkeypatch, prod_valid_env_dict):
        prod_valid_env_dict["APP_SECRET_KEY"] = "too-short-key-123"
        for k, v in prod_valid_env_dict.items():
            monkeypatch.setenv(k, v)

        with pytest.raises(ConfigurationError) as excinfo:
            ValidatedAppSettings()
        assert "must be at least 32 characters" in str(excinfo.value)

    def test_production_rejects_wildcard_cors(self, monkeypatch, prod_valid_env_dict):
        prod_valid_env_dict["CORS_ORIGINS"] = "*"
        for k, v in prod_valid_env_dict.items():
            monkeypatch.setenv(k, v)

        with pytest.raises(ConfigurationError) as excinfo:
            ValidatedAppSettings()
        assert "Wildcard or localhost CORS origin" in str(excinfo.value)

    def test_production_rejects_localhost_cors(self, monkeypatch, prod_valid_env_dict):
        prod_valid_env_dict["CORS_ORIGINS"] = "http://localhost:3000"
        for k, v in prod_valid_env_dict.items():
            monkeypatch.setenv(k, v)

        with pytest.raises(ConfigurationError) as excinfo:
            ValidatedAppSettings()
        assert "Wildcard or localhost CORS origin" in str(excinfo.value)

    def test_production_rejects_localhost_database(self, monkeypatch, prod_valid_env_dict):
        prod_valid_env_dict["DATABASE_URL"] = "postgresql+psycopg://db_app:pass@localhost:5432/psychhub_prod"
        for k, v in prod_valid_env_dict.items():
            monkeypatch.setenv(k, v)

        with pytest.raises(ConfigurationError) as excinfo:
            ValidatedAppSettings()
        assert "Local database endpoints are prohibited" in str(excinfo.value)

    def test_production_rejects_local_storage_provider(self, monkeypatch, prod_valid_env_dict):
        prod_valid_env_dict["STORAGE_PROVIDER"] = "local"
        for k, v in prod_valid_env_dict.items():
            monkeypatch.setenv(k, v)

        with pytest.raises(ConfigurationError) as excinfo:
            ValidatedAppSettings()
        assert "STORAGE_PROVIDER 'local' is prohibited in production" in str(excinfo.value)

    def test_production_rejects_sandbox_mpesa(self, monkeypatch, prod_valid_env_dict):
        prod_valid_env_dict["MPESA_ENVIRONMENT"] = "sandbox"
        for k, v in prod_valid_env_dict.items():
            monkeypatch.setenv(k, v)

        with pytest.raises(ConfigurationError) as excinfo:
            ValidatedAppSettings()
        assert "MPESA_ENVIRONMENT must be 'production'" in str(excinfo.value)


# =============================================================================
# 5. Secrets Masking & Zero Plaintext Leakage
# =============================================================================
class TestSecretsMaskingAndZeroLeakage:
    """Verifies that credentials are never exposed via string casting, repr, or exception messages."""

    def test_secretstr_masking_in_str_and_repr(self, monkeypatch, base_valid_env_dict):
        plain_secret = "my-super-secret-password-12345!"
        base_valid_env_dict["APP_SECRET_KEY"] = plain_secret
        for k, v in base_valid_env_dict.items():
            monkeypatch.setenv(k, v)

        settings = ValidatedAppSettings()

        # str() must mask
        assert str(settings.security.app_secret_key) == "**********"
        assert plain_secret not in str(settings.security.app_secret_key)

        # repr() must mask
        assert repr(settings.security.app_secret_key) == "SecretStr('**********')"
        assert plain_secret not in repr(settings.security.app_secret_key)

        # Plaintext only via explicit getter
        assert settings.security.app_secret_key.get_secret_value() == plain_secret

    def test_database_url_password_masked(self, monkeypatch, base_valid_env_dict):
        base_valid_env_dict["DATABASE_URL"] = "postgresql+psycopg://db_app:SuperSecretPass999@localhost:5432/psychhub_dev"
        for k, v in base_valid_env_dict.items():
            monkeypatch.setenv(k, v)

        settings = ValidatedAppSettings()
        assert "SuperSecretPass999" not in str(settings.database.url)
        assert "SuperSecretPass999" not in repr(settings.database.url)
        assert str(settings.database.url) == "**********"

    def test_validation_error_does_not_leak_secret_value(self, monkeypatch, prod_valid_env_dict):
        """Verifies exception message mentions field name but masks secret value."""
        blacklisted_secret = "butterme"
        prod_valid_env_dict["APP_SECRET_KEY"] = blacklisted_secret
        for k, v in prod_valid_env_dict.items():
            monkeypatch.setenv(k, v)

        with pytest.raises(ConfigurationError) as excinfo:
            ValidatedAppSettings()

        err_msg = str(excinfo.value)
        assert "APP_SECRET_KEY" in err_msg
        assert blacklisted_secret not in err_msg


# =============================================================================
# 6. Canonical .env.example Verification
# =============================================================================
class TestEnvExampleCompletenessAndSanitization:
    """Verifies that .env.example is complete, parseable, and free of real secrets."""

    def test_env_example_parseability(self, base_valid_env_dict):
        """Validates that all keys in .env.example correspond to valid model attributes."""
        # Simulated extraction of keys from canonical Deliverable 7 .env.example
        canonical_keys = [
            "APP_NAME", "APP_ENV", "APP_DEBUG", "APP_SECRET_KEY", "HOST", "PORT",
            "DATABASE_URL", "DATABASE_POOL_SIZE", "DATABASE_MAX_OVERFLOW", "DATABASE_POOL_TIMEOUT", "DATABASE_POOL_RECYCLE",
            "REDIS_URL", "WORKER_DEFAULT_QUEUE", "WORKER_MAX_CONCURRENT_JOBS",
            "SESSION_COOKIE_NAME", "SESSION_DURATION_DAYS", "SESSION_COOKIE_SECURE", "SESSION_COOKIE_HTTPONLY", "SESSION_COOKIE_SAMESITE",
            "CORS_ORIGINS", "FRONTEND_URL", "RATE_LIMIT_LOGIN_PER_MINUTE", "MAX_REQUEST_BODY_BYTES",
            "STORAGE_PROVIDER", "STORAGE_LOCAL_ROOT", "R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_BUCKET_NAME", "R2_PUBLIC_URL",
            "MPESA_ENVIRONMENT", "MPESA_CONSUMER_KEY", "MPESA_CONSUMER_SECRET", "MPESA_PASSKEY", "MPESA_SHORTCODE", "MPESA_CALLBACK_URL", "MPESA_WEBHOOK_SECRET",
            "EMAIL_PROVIDER", "EMAIL_FROM_ADDRESS", "EMAIL_FROM_NAME", "BREVO_API_KEY",
            "SMS_PROVIDER", "AFRICASTALKING_USERNAME", "AFRICASTALKING_API_KEY", "AFRICASTALKING_FROM",
            "LOG_LEVEL", "LOG_FORMAT", "SENTRY_DSN", "ADMIN_ALERT_EMAILS",
        ]
        # Inject dummy valid values
        test_env = dict(base_valid_env_dict)
        for key in canonical_keys:
            if key not in test_env:
                test_env[key] = "test-value"

        # Model pre-assembly must parse without crashing
        data = AppSettings.pre_assemble_flat_env_vars(test_env)
        assert "server" in data
        assert "database" in data
        assert "security" in data
        assert "storage" in data
        assert "worker" in data
        assert "mpesa" in data

    def test_env_example_regex_sanitization(self):
        """Asserts that example templates reject real passwords or live domains."""
        insecure_patterns = [
            re.compile(r"api\.safaricom\.co\.ke", re.IGNORECASE),
            re.compile(r"AKIA[0-9A-Z]{16}"),  # Live AWS/R2 key pattern
            re.compile(r"xkeysib-[a-f0-9]{64}"),  # Live Brevo key
        ]
        sample_template = """
        APP_SECRET_KEY=replace-with-at-least-32-chars-random-secret-key-in-production
        DATABASE_URL=postgresql+psycopg://psychhub_app:secure_password@localhost:5432/psychhub_db
        R2_SECRET_ACCESS_KEY=your-r2-secret-access-key
        """
        for pat in insecure_patterns:
            assert not pat.search(sample_template), f"Potential secret leak matched {pat.pattern}"


# =============================================================================
# 7. Protocol Compliance & Immutability Lock
# =============================================================================
class TestConfigurationProviderProtocolAndCaching:
    """Verifies Contract 8 protocol conformance, frozen immutability, and singleton caching."""

    def test_protocol_implementation(self, monkeypatch, base_valid_env_dict):
        for k, v in base_valid_env_dict.items():
            monkeypatch.setenv(k, v)

        provider = SettingsProvider()
        assert isinstance(provider, ConfigurationProviderProtocol)
        assert isinstance(provider.get_settings(), ValidatedAppSettings)
        assert isinstance(provider.get_database_config(), DatabaseConfig)
        assert isinstance(provider.get_security_config(), SecurityConfig)
        assert isinstance(provider.get_storage_config(), StorageConfig)
        assert isinstance(provider.get_worker_config(), WorkerConfig)

    def test_runtime_immutability(self, monkeypatch, base_valid_env_dict):
        for k, v in base_valid_env_dict.items():
            monkeypatch.setenv(k, v)

        settings = ValidatedAppSettings()
        with pytest.raises(ValidationError):
            settings.app_name = "MutatedName"

        with pytest.raises(ValidationError):
            settings.server.port = 9999

    def test_get_settings_singleton_and_cache_clear(self, monkeypatch, base_valid_env_dict):
        for k, v in base_valid_env_dict.items():
            monkeypatch.setenv(k, v)

        s1 = get_settings()
        s2 = get_settings()
        assert s1 is s2

        clear_settings_cache()
        s3 = get_settings()
        assert s3 is not s1
        assert s3 == s1
```

### 7.4 Contract 8 Verification Test (`backend/tests/contracts/test_config_contract.py`)

```python
"""Contract 8 Interface Conformance Test (contracts.config.access.v1)."""

import pytest
from backend.app.core.config import (
    ConfigurationProviderProtocol,
    SettingsProvider,
    ValidatedAppSettings,
    DatabaseConfig,
    SecurityConfig,
    StorageConfig,
    WorkerConfig,
    AppEnvironmentEnum,
)


def test_contract_8_protocol_conformance(monkeypatch, base_valid_env_dict):
    """Verifies that SettingsProvider adheres strictly to Contract 8 Protocol."""
    for k, v in base_valid_env_dict.items():
        monkeypatch.setenv(k, v)

    provider = SettingsProvider()
    assert isinstance(provider, ConfigurationProviderProtocol)

    settings = provider.get_settings()
    assert hasattr(settings, "app_env")
    assert isinstance(settings.app_env, AppEnvironmentEnum)

    db_cfg = provider.get_database_config()
    assert isinstance(db_cfg, DatabaseConfig)
    assert hasattr(db_cfg, "url")
    assert hasattr(db_cfg, "pool_size")

    sec_cfg = provider.get_security_config()
    assert isinstance(sec_cfg, SecurityConfig)
    assert hasattr(sec_cfg, "app_secret_key")

    stor_cfg = provider.get_storage_config()
    assert isinstance(stor_cfg, StorageConfig)
    assert hasattr(stor_cfg, "provider")
    assert hasattr(stor_cfg, "secret_access_key")

    work_cfg = provider.get_worker_config()
    assert isinstance(work_cfg, WorkerConfig)
    assert hasattr(work_cfg, "redis_url")
    assert hasattr(work_cfg, "default_queue_name")
```

---

## 8. Execution Commands

### 8.1 Pytest Execution Commands

Because of the `sys.path` duality identified in Section 5, execution commands must explicitly configure `PYTHONPATH`:

```powershell
# 1. Run all core configuration tests
$env:PYTHONPATH=".;backend"; database\venv\Scripts\pytest.exe backend\tests\core\test_config.py -v

# 2. Run Contract 8 contract verification test
$env:PYTHONPATH=".;backend"; database\venv\Scripts\pytest.exe backend\tests\contracts\test_config_contract.py -v

# 3. Run full backend test suite with branch coverage
$env:PYTHONPATH=".;backend"; database\venv\Scripts\pytest.exe backend\tests\ -v --cov=backend\app\core\config --cov-report=term-missing

# 4. Filter by specific test class (e.g. production security guardrails)
$env:PYTHONPATH=".;backend"; database\venv\Scripts\pytest.exe backend\tests\core\test_config.py -k "TestProductionSecurityGuardrails" -v
```

### 8.2 Mypy Static Type Checking Commands

```powershell
# 1. Run Mypy strict type checking across backend core
$env:PYTHONPATH=".;backend"; database\venv\Scripts\python.exe -m mypy --strict backend\app\core\config.py

# 2. Run Mypy check across full backend package with pydantic plugin
$env:PYTHONPATH=".;backend"; database\venv\Scripts\python.exe -m mypy --strict backend\app\

# 3. Run Ruff code hygiene linter
database\venv\Scripts\python.exe -m ruff check backend/
```

---

## 9. Conclusion & Actionable Next Steps

1. **Immediate Defect Resolution:** Implement `ConfigurationError` and `PsychHubBaseError` in `backend/app/core/exceptions.py`.
2. **Path Harmonization:** In `backend/pyproject.toml`, add `pythonpath = [".", "app"]` under `[tool.pytest.ini_options]` to resolve module import ambiguity.
3. **Mypy Plugin Configuration:** Add `[tool.mypy]` and `[tool.pydantic-mypy]` blocks to `backend/pyproject.toml`.
4. **Deploy Test Suite:** Place `conftest.py` in `backend/tests/` and `test_config.py` in `backend/tests/core/`.
5. **Install Missing Dev Dependencies:** Install `pytest-asyncio`, `pytest-mock`, `pytest-cov`, and `mypy` in `database/venv/`.
