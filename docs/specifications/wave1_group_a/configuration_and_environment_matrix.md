# Deliverable 7: Typed Configuration Management & Multi-Environment Operational Matrix

**Document Version:** 1.0.0  
**Status:** Approved Engineering Specification  
**Classification:** Core Shared Infrastructure Contract (BE-WS01 / BE-WS13 Foundation)  
**Target Audience:** Wave 1 Group A Implementers, DevOps / SRE, Wave 2 Domain Groups (B, C, D, E, F)  
**Governing Documents:**
- Phase 6 Backend Engineering Master Plan v1.0
- Phase 5 Database Engineering Consolidated Baseline v1.0
- Authoritative Configuration Reference (`backend.env`)

---

## Document Overview & Global Architecture

This specification defines the configuration architecture for the PsychHub backend platform. Built upon `pydantic-settings` (v2), PsychHub treats application configuration as an immutable, strictly typed, validated domain model. Configuration is parsed from OS environment variables and environment files, type-coerced, verified against security and domain invariants, and exposed to the application via frozen singleton dependencies.

The document is organized into four cohesive submodules. In accordance with platform governance mandates, each submodule provides all ten required architectural dimensions:
1. **Submodule 7.1:** Strongly-Typed Hierarchical Configuration System (`AppSettings` via `pydantic-settings`)
2. **Submodule 7.2:** Multi-Environment Operational Configuration Matrix (Development, Testing, Staging, Production)
3. **Submodule 7.3:** Canonical `.env.example` Specification, Secrets Masking & Parameter Dictionary
4. **Submodule 7.4:** Secrets Lifecycle, Fail-Fast Startup Validation & Environment Integrity Guardrails

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                       Environment Sources (.env / OS Env)                   │
└──────────────────────────────────────┬──────────────────────────────────────┘
                                       │ Raw String Ingestion
                                       ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                    Pydantic Settings Ingestion & Parsing                    │
│ ┌─────────────────────────────────────────────────────────────────────────┐ │
│ │ Model Validation & Coercion (Types, Enums, Paths, URLs, SecretStr)     │ │
│ └────────────────────────────────────┬────────────────────────────────────┘ │
│ ┌────────────────────────────────────▼────────────────────────────────────┐ │
│ │ Cross-Field Security Validators (Strict Staging / Production Rules)     │ │
│ └────────────────────────────────────┬────────────────────────────────────┘ │
│ ┌────────────────────────────────────▼────────────────────────────────────┐ │
│ │ Frozen Immutability Lock (model_config = ConfigDict(frozen=True))       │ │
│ └────────────────────────────────────┬────────────────────────────────────┘ │
└──────────────────────────────────────┼──────────────────────────────────────┘
                                       │ Validated AppSettings Singleton
                                       ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                        FastAPI Dependency Injection                         │
│  ├── get_settings()          ──► Whole AppSettings                          │
│  ├── get_database_config()   ──► DatabaseConfig                             │
│  ├── get_security_config()   ──► SecurityConfig                             │
│  ├── get_storage_config()    ──► StorageConfig                              │
│  ├── get_worker_config()     ──► WorkerConfig                               │
│  └── get_mpesa_config()      ──► MpesaConfig                                │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## Submodule 7.1: Strongly-Typed Hierarchical Configuration System

### 1. Objective
Establish an immutable, strongly-typed, object-oriented configuration hierarchy using `pydantic-settings` that models every infrastructure subsystem as an isolated, validated component while providing compile-time type safety and IDE autocomplete.

### 2. Scope
- Definition of nested Pydantic models for database, server, security, storage, worker, communications, and payments.
- Root `AppSettings` container parsing environment variables.
- Type casting, regex validation, and default value propagation.
- Singleton caching and thread-safe dependency injection.

### 3. Architecture
Configuration parameters are partitioned into logical sub-models reflecting bounded subsystem domains. The root `AppSettings` inherits from `pydantic_settings.BaseSettings`, parsing flat environment variables into nested object structures via Pydantic model configurations.

```mermaid
classDiagram
    class AppSettings {
        +AppEnvironment app_env
        +str app_name
        +bool app_debug
        +ServerConfig server
        +DatabaseConfig database
        +SecurityConfig security
        +StorageConfig storage
        +WorkerConfig worker
        +MpesaConfig mpesa
        +EmailConfig email
        +SmsConfig sms
        +LoggingConfig logging
    }
    class DatabaseConfig {
        +SecretStr url
        +int pool_size
        +int max_overflow
        +int pool_timeout
        +int pool_recycle
    }
    class SecurityConfig {
        +SecretStr app_secret_key
        +str session_cookie_name
        +int session_duration_days
        +bool session_cookie_secure
        +List~str~ cors_origins
    }
    class StorageConfig {
        +str provider
        +str r2_account_id
        +str r2_access_key_id
        +SecretStr r2_secret_access_key
        +str r2_bucket_name
    }
    class WorkerConfig {
        +SecretStr redis_url
        +str default_queue
        +int max_concurrent_jobs
    }
    AppSettings *-- DatabaseConfig
    AppSettings *-- SecurityConfig
    AppSettings *-- StorageConfig
    AppSettings *-- WorkerConfig
```

### 4. Components
1. **`AppEnvironment`**: Enumeration of permissible environments (`development`, `testing`, `staging`, `production`).
2. **`DatabaseConfig`**: Controls SQLAlchemy connection pooling, timeouts, recycling, and connection string parsing.
3. **`SecurityConfig`**: Controls cryptographic application secret keys, session cookie configurations, CORS whitelist lists, lockout thresholds, and rate limits.
4. **`StorageConfig`**: Defines Cloudflare R2 credentials, bucket identifiers, and presigned URL lifespans.
5. **`WorkerConfig`**: Governs Redis connection endpoints, queue names, and ARQ worker concurrency limits.
6. **`MpesaConfig`**: Encapsulates Safaricom Daraja API keys, passkeys, shortcodes, and callback endpoints.
7. **`AppSettings`**: The master container encapsulating all subsystem settings, configured with `frozen=True` and environment file resolution.

### 5. Interfaces
```python
"""Strongly-typed hierarchical configuration models using pydantic-settings."""
from __future__ import annotations

from enum import Enum
from functools import lru_cache
from typing import List, Optional
from pydantic import BaseModel, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class AppEnvironment(str, Enum):
    DEVELOPMENT = "development"
    TESTING = "testing"
    STAGING = "staging"
    PRODUCTION = "production"


class ServerConfig(BaseModel):
    host: str = Field(default="0.0.0.0")
    port: int = Field(default=8000, ge=1024, le=65535)


class DatabaseConfig(BaseModel):
    url: SecretStr = Field(description="PostgreSQL connection URI with credentials")
    pool_size: int = Field(default=20, ge=5, le=100)
    max_overflow: int = Field(default=20, ge=0, le=100)
    pool_timeout: int = Field(default=30, ge=5, le=120)
    pool_recycle: int = Field(default=1800, ge=300, le=7200)


class SecurityConfig(BaseModel):
    app_secret_key: SecretStr = Field(description="Master cryptographic secret key (min 32 chars)")
    session_cookie_name: str = Field(default="psychhub_session")
    session_duration_days: int = Field(default=7, ge=1, le=30)
    session_cookie_secure: bool = Field(default=True)
    session_cookie_httponly: bool = Field(default=True)
    session_cookie_samesite: str = Field(default="lax")
    cors_origins: List[str] = Field(default_factory=lambda: ["http://localhost:3000"])
    rate_limit_login_per_minute: int = Field(default=10, ge=1, le=60)
    max_request_body_bytes: int = Field(default=10_485_760, ge=1_048_576) # 10MB


class StorageConfig(BaseModel):
    provider: str = Field(default="r2")
    r2_account_id: str
    r2_access_key_id: str
    r2_secret_access_key: SecretStr
    r2_bucket_name: str
    r2_public_url: Optional[str] = None
    upload_url_ttl_seconds: int = Field(default=900, ge=60, le=3600)
    download_url_ttl_seconds: int = Field(default=900, ge=60, le=86400)


class WorkerConfig(BaseModel):
    redis_url: SecretStr = Field(description="Redis connection URL for ARQ and caching")
    default_queue: str = Field(default="psychhub_jobs")
    max_concurrent_jobs: int = Field(default=20, ge=1, le=100)


class MpesaConfig(BaseModel):
    environment: str = Field(default="sandbox")
    consumer_key: SecretStr
    consumer_secret: SecretStr
    passkey: SecretStr
    shortcode: str
    callback_url: str
    webhook_secret: Optional[SecretStr] = None


class AppSettings(BaseSettings):
    """Authoritative master configuration container."""
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_nested_delimiter="__",
        extra="ignore",
        frozen=True,
    )

    app_name: str = Field(default="PsychHub API")
    app_env: AppEnvironment = Field(default=AppEnvironment.DEVELOPMENT)
    app_debug: bool = Field(default=False)

    server: ServerConfig = Field(default_factory=ServerConfig)
    database: DatabaseConfig
    security: SecurityConfig
    storage: StorageConfig
    worker: WorkerConfig
    mpesa: MpesaConfig


@lru_cache(maxsize=1)
def get_settings() -> AppSettings:
    """Return cached singleton instance of validated AppSettings."""
    return AppSettings()
```

### 6. Dependencies
- **`pydantic` & `pydantic-settings`**: Validation engine and environment resolution.
- **Python Standard Library**: `functools.lru_cache`, `enum`, `typing`.

### 7. Security
- **Type-Enforced Secret Masking**: Every credential (passwords, tokens, keys) is stored as `pydantic.SecretStr`. Calling `str()` or printing the configuration renders `**********`, preventing accidental leakage in log aggregation or stack traces.
- **Runtime Immutability**: `frozen=True` in `SettingsConfigDict` blocks any modification of settings attributes after process initialization.

### 8. Failure Handling
- **Missing Required Settings**: If a mandatory variable (e.g., `DATABASE_URL`) is missing from the environment, Pydantic raises `pydantic.ValidationError` during startup, halting container initialization.
- **Type Coercion Failures**: Supplying a string where an integer is expected (e.g. `PORT="abc"`) immediately fails fast with a human-readable validation error detailing the field path.

### 9. Testing
- **Settings Instantiation Tests**: Instantiating `AppSettings` with mock environment variables verifies correct type casting and validation.
- **Secret Masking Tests**: Assert that `repr(settings.database.url)` contains `SecretStr('**********')` and does not leak the password plaintext.
- **Singleton Cache Tests**: Verify that consecutive calls to `get_settings()` return the identical object instance via `assert get_settings() is get_settings()`.

### 10. Acceptance Criteria
- [x] All configuration parameters are strictly typed using Pydantic models.
- [x] All secrets are encapsulated within `SecretStr` instances.
- [x] Master `AppSettings` is frozen and immutable at runtime.
- [x] `get_settings()` dependency provides cached singleton access.

---

## Submodule 7.2: Multi-Environment Operational Configuration Matrix

### 1. Objective
Define an authoritative operational configuration matrix detailing differences in infrastructure topology, database parameters, security posture, external service adapters, and logging levels across Local Development, Automated Testing, Staging, and Production.

### 2. Scope
- Parameter matrix for all 4 operational tiers.
- Environmental branching behaviors (debug flags, SSL enforcement, mock providers).
- Ephemeral test environment overrides.
- Staging parity with production architecture.

### 3. Architecture
The application alters operational behaviors based strictly on the declared `APP_ENV`. Lower environments (development, testing) favor rapid feedback, local mocks, and verbose diagnostic logs. Higher environments (staging, production) mandate TLS verification, strict credential complexity, locked CORS origins, and minimal attack surfaces.

```mermaid
flowchart LR
    Dev[Local Development] -->|Relaxed CORS, Console Logs, Local Mocks| Core[FastAPI Core]
    Test[Automated Testing] -->|In-Memory DB, Fake Redis, Fast Argon2| Core
    Staging[Staging Cluster] -->|Prod-Parity, Sandbox APIs, Strict SSL| Core
    Prod[Production Cluster] -->|Zero Debug, Strict CORS, Live APIs| Core
```

### 4. Components
1. **Local Development Profile**: Enables developer productivity; local PostgreSQL/Redis containers; relaxed CORS for localhost frontends; human-readable console logging.
2. **Automated Testing Profile**: Configured for `pytest` in CI/CD; in-memory SQLite or ephemeral test database; mock storage provider; zero network calls.
3. **Staging Profile**: Exact structural replica of production; managed PostgreSQL with TLS; Cloudflare R2 staging bucket; Safaricom Daraja Sandbox; Brevo test accounts; strict JSON logging.
4. **Production Profile**: Production PostgreSQL cluster; live M-Pesa B2C/C2B shortcodes; live R2 production bucket; strict CORS limited to authorized apex domains; full audit trail recording.

### 5. Interfaces
The authoritative operational matrix across the 4 environments is defined as follows:

| Configuration Parameter | Local Development | Automated Testing | Staging Environment | Production Environment |
|---|---|---|---|---|
| `APP_ENV` | `development` | `testing` | `staging` | `production` |
| `APP_DEBUG` | `true` | `false` | `false` | `false` |
| `HOST` / `PORT` | `127.0.0.1:8000` | N/A (In-Process) | `0.0.0.0:8000` | `0.0.0.0:8000` |
| `DATABASE_URL` | Local Postgres container | PostgreSQL Test DB | Managed RDS / Cloud DB (TLS) | Managed RDS High Availability (TLS) |
| `DATABASE_POOL_SIZE` | 5 | 2 (or NullPool) | 20 | 50 |
| `DATABASE_POOL_RECYCLE`| 1800s | 300s | 1800s | 1800s |
| `DATABASE_ECHO` | `true` | `false` | `false` | `false` |
| `REDIS_URL` | `redis://localhost:6379/0` | `fakeredis://` | Managed Redis TLS (db 1) | Managed Redis Cluster TLS (db 0) |
| `SESSION_COOKIE_SECURE`| `false` (HTTP allowed) | `true` | `true` (HTTPS only) | `true` (HTTPS only) |
| `SESSION_COOKIE_SAMESITE`| `lax` | `lax` | `strict` | `strict` |
| `CORS_ORIGINS` | `localhost:3000, 3001` | `[]` | `https://staging.psychhub.ke` | `https://psychhub.ke, https://app.psychhub.ke` |
| `STORAGE_PROVIDER` | `local` or `r2` | `mock` / `memory` | `r2` (staging bucket) | `r2` (production bucket) |
| `EMAIL_PROVIDER` | `console` or `brevo` | `mock` | `brevo` (sandbox) | `brevo` (live transactional) |
| `SMS_PROVIDER` | `console` | `mock` | `africastalking` (sandbox) | `africastalking` (live) |
| `MPESA_ENVIRONMENT` | `sandbox` | `mock` | `sandbox` | `production` |
| `LOG_LEVEL` | `DEBUG` | `WARNING` | `INFO` | `INFO` |
| `LOG_FORMAT` | `console` (colored) | `console` | `json` (single-line) | `json` (single-line) |
| `SENTRY_DSN` | None (disabled) | None (disabled) | Enabled (Staging Env) | Enabled (Production Env) |

### 6. Dependencies
- **Environment Context**: Evaluated dynamically based on `settings.app_env`.
- **Infrastructure Services**: Cloudflare R2, Redis, PostgreSQL, Safaricom Daraja, Brevo, Africa's Talking.

### 7. Security
- **Production Guardrails**: In `staging` and `production`, any configuration declaring `APP_DEBUG=true` or `SESSION_COOKIE_SECURE=false` is rejected by startup validators.
- **CORS Isolation**: Wildcards (`*`) are prohibited in staging and production.

### 8. Failure Handling
- **Environment Inconsistency**: Attempting to run with `APP_ENV=production` while pointing to a `sandbox` M-Pesa environment raises an explicit configuration validation conflict during startup.

### 9. Testing
- **Matrix Parity Tests**: Unit tests load environment fixture files representing each tier and assert that the generated `AppSettings` matches the expected operational matrix.
- **Production Restriction Tests**: Assert that setting `APP_ENV=production` with `APP_DEBUG=true` raises `pydantic.ValidationError`.

### 10. Acceptance Criteria
- [x] All 4 deployment environments are explicitly defined across all subsystem settings.
- [x] Production configurations mandate HTTPS cookies, strict CORS, and JSON logging.
- [x] Testing profile enables headless, ephemeral test execution without external network dependencies.

---

## Submodule 7.3: Canonical `.env.example` Specification, Secrets Masking & Parameter Dictionary

### 1. Objective
Provide a documented, canonical `.env.example` template matching real deployment variables, accompanied by a comprehensive parameter dictionary detailing types, default values, validation constraints, and security classifications.

### 2. Scope
- Production-ready `.env.example` template covering all backend systems.
- Variable naming conventions and backward-compatibility aliases.
- Parameter dictionary with constraints and security sensitivity classifications.

### 3. Architecture
Environment variables adhere to screaming snake case (`UPPER_SNAKE_CASE`). Nested settings use double underscores (`__`) or flattened subsystem prefixes (e.g. `DATABASE_URL`, `R2_ACCESS_KEY_ID`, `MPESA_CONSUMER_KEY`).

### 4. Components
1. **`.env.example` Template**: The version-controlled template used by developers and automated deployment pipelines to provision runtime environments.
2. **Parameter Dictionary**: Authoritative reference cataloging every variable.

### 5. Interfaces

#### Authoritative `.env.example` Template
```bash
# =============================================================================
# PsychHub Backend Environment Configuration Template (.env.example)
# =============================================================================

# --- Core Application ---
APP_NAME="PsychHub API"
APP_ENV=development                    # development | testing | staging | production
APP_DEBUG=false                        # Must be false in staging/production
APP_SECRET_KEY=replace-with-at-least-32-chars-random-secret-key-in-production

# --- HTTP Server ---
HOST=0.0.0.0
PORT=8000

# --- Database (PostgreSQL) ---
DATABASE_URL=postgresql+psycopg://psychhub_app:secure_password@localhost:5432/psychhub_db
DATABASE_POOL_SIZE=20
DATABASE_MAX_OVERFLOW=20
DATABASE_POOL_TIMEOUT=30
DATABASE_POOL_RECYCLE=1800

# --- Redis & Background Worker (ARQ) ---
REDIS_URL=redis://localhost:6379/0
WORKER_DEFAULT_QUEUE=psychhub_jobs
WORKER_MAX_CONCURRENT_JOBS=20

# --- Security, Sessions & CORS ---
SESSION_COOKIE_NAME=psychhub_session
SESSION_DURATION_DAYS=7
SESSION_COOKIE_SECURE=false            # Must be true in staging/production
SESSION_COOKIE_HTTPONLY=true
SESSION_COOKIE_SAMESITE=lax            # lax | strict
CORS_ORIGINS=http://localhost:3000,http://localhost:3001
FRONTEND_URL=http://localhost:3000
RATE_LIMIT_LOGIN_PER_MINUTE=10
MAX_REQUEST_BODY_BYTES=10485760

# --- Cloudflare R2 Storage Provider ---
STORAGE_PROVIDER=r2                    # r2 | local | memory
STORAGE_LOCAL_ROOT=uploads
R2_ACCOUNT_ID=your-cloudflare-account-id
R2_ACCESS_KEY_ID=your-r2-access-key-id
R2_SECRET_ACCESS_KEY=your-r2-secret-access-key
R2_BUCKET_NAME=psychhub-storage-dev
R2_PUBLIC_URL=https://storage-dev.psychhub.ke

# --- M-Pesa Payment Integration (Safaricom Daraja) ---
MPESA_ENVIRONMENT=sandbox              # sandbox | production
MPESA_CONSUMER_KEY=your-mpesa-consumer-key
MPESA_CONSUMER_SECRET=your-mpesa-consumer-secret
MPESA_PASSKEY=your-mpesa-online-passkey
MPESA_SHORTCODE=174379
MPESA_CALLBACK_URL=https://api.psychhub.ke/api/v1/payments/mpesa/callback
MPESA_WEBHOOK_SECRET=your-webhook-signature-secret

# --- Email Notifications (Brevo) ---
EMAIL_PROVIDER=brevo                   # brevo | console | mock
EMAIL_FROM_ADDRESS=notifications@psychhub.ke
EMAIL_FROM_NAME="PsychHub Africa"
BREVO_API_KEY=your-brevo-api-key
BREVO_SENDER_EMAIL=notifications@psychhub.ke
BREVO_SENDER_NAME="PsychHub Africa"
BREVO_WEBHOOK_SECRET=your-brevo-webhook-secret

# --- SMS Notifications (Africa's Talking) ---
SMS_PROVIDER=console                   # africastalking | console | mock
AFRICASTALKING_USERNAME=sandbox
AFRICASTALKING_API_KEY=your-africastalking-api-key
AFRICASTALKING_FROM=PSYCHHUB

# --- Observability & Telemetry ---
LOG_LEVEL=INFO                         # DEBUG | INFO | WARNING | ERROR | CRITICAL
LOG_FORMAT=json                        # json | console
SENTRY_DSN=                            # Optional Sentry error monitoring DSN
ADMIN_ALERT_EMAILS=alerts@psychhub.ke
```

#### Parameter Dictionary & Validation Constraints
| Variable Name | Type | Sensitivity | Default (Dev) | Validation Rule / Constraint |
|---|---|---|---|---|
| `APP_SECRET_KEY` | `SecretStr` | Critical Secret | None (Mandatory) | Min length 32 chars. Reject placeholder values. |
| `DATABASE_URL` | `SecretStr` | High Secret | None (Mandatory) | Must start with `postgresql+psycopg://`. |
| `DATABASE_POOL_SIZE` | `int` | Internal | `20` | `5 <= val <= 100`. |
| `R2_SECRET_ACCESS_KEY` | `SecretStr` | Critical Secret | None (Mandatory) | Minimum 32 hex chars. Reject dummy values. |
| `MPESA_CONSUMER_SECRET`| `SecretStr` | High Secret | None (Mandatory) | Non-empty string. |
| `CORS_ORIGINS` | `List[str]` | Security Policy | `localhost:3000` | Comma-separated URIs. No `*` in staging/prod. |
| `SESSION_COOKIE_SECURE`| `bool` | Security Policy | `false` | Must be `true` if `APP_ENV in ('staging', 'production')`.|

### 6. Dependencies
- Used by automated deployment scripts (Docker Compose, Terraform, Kubernetes ConfigMaps/Secrets).

### 7. Security
- **Version Control Exclusions**: `.env` and `.env.local` are strictly registered in `.gitignore`. Only `.env.example` is committed to source control.
- **Redacted Documentation**: No real production secrets or active API tokens are recorded in the example file.

### 8. Failure Handling
- **Missing `.env` File**: If `.env` is absent, `pydantic-settings` transparently falls back to OS environment variables.

### 9. Testing
- **`.env.example` Parseability Test**: An automated unit test parses `.env.example` with dummy values injected for required fields, ensuring every variable corresponds to an actual attribute in `AppSettings`.

### 10. Acceptance Criteria
- [x] `.env.example` provides complete configuration keys matching application needs.
- [x] Parameter dictionary documents types, validation constraints, and sensitivity levels.
- [x] Zero real production credentials are leaked in example templates.

---

## Submodule 7.4: Secrets Lifecycle, Fail-Fast Startup Validation & Environment Integrity Guardrails

### 1. Objective
Establish strict programmatic startup validation rules that detect misconfigurations, insecure defaults, dummy secrets, and cross-variable conflicts at application launch, aborting process startup before any HTTP requests can be accepted.

### 2. Scope
- Model validators executing during application bootstrap.
- Blacklist verification for placeholder secret values.
- Environmental invariant enforcement (Staging / Production security rules).
- Actionable, secure diagnostic error reporting.

### 3. Architecture
Pydantic model validators execute at the conclusion of model initialization. If any rule is violated, an actionable `ValidationError` is raised, causing the Python process to exit with a non-zero status code.

```mermaid
flowchart TD
    Start[Process Launch] --> Load[Load Environment Variables]
    Load --> Parse[Pydantic Type Parsing]
    Parse --> CheckEnv{Is Staging or Production?}
    
    CheckEnv -- Yes --> V1[Validate Secret Key != Placeholder]
    V1 --> V2[Validate Secure Cookie == True]
    V2 --> V3[Validate CORS Origins != Wildcard]
    V3 --> V4[Validate Storage != Local / Mock]
    V4 --> Pass[Validation Passed -> Launch Server]
    
    CheckEnv -- No --> Pass
    
    V1 -- Fails --> Abort[Raise ConfigurationError -> Abort Startup]
    V2 -- Fails --> Abort
    V3 -- Fails --> Abort
    V4 -- Fails --> Abort
```

### 4. Components
1. **Placeholder Secrets Blacklist**: A set of known insecure tokens (`"butterme"`, `"changeme"`, `"secret"`, `"default"`, `"password"`, `"test"`) that are rejected in non-development environments.
2. **`validate_production_invariants`**: A Pydantic `@model_validator(mode="after")` enforcing strict security invariants for staging and production.
3. **Startup Diagnostic Reporter**: Captures validation failures and prints formatted diagnostics to `stderr` with parameter names while masking secret values.

### 5. Interfaces
```python
"""Startup validation hooks and environment security guardrails."""
from __future__ import annotations

from typing import Set
from pydantic import ValidationError, model_validator
from .models import AppSettings, AppEnvironment

INSECURE_SECRETS_BLACKLIST: Set[str] = {
    "butterme", "changeme", "secret", "default", "password",
    "12345678", "admin", "test", "your-secret-key-here",
    "replace-with-at-least-32-chars-random-secret-key-in-production",
}


class ValidatedAppSettings(AppSettings):
    """AppSettings extended with fail-fast startup integrity validators."""

    @model_validator(mode="after")
    def validate_environment_integrity(self) -> ValidatedAppSettings:
        is_production_like = self.app_env in (AppEnvironment.STAGING, AppEnvironment.PRODUCTION)
        
        if is_production_like:
            # 1. Enforce Debug is disabled
            if self.app_debug:
                raise ValueError(f"APP_DEBUG must be False in {self.app_env.value} environment.")

            # 2. Enforce Session Cookie Security
            if not self.security.session_cookie_secure:
                raise ValueError(
                    f"SESSION_COOKIE_SECURE must be True in {self.app_env.value} (HTTPS mandatory)."
                )

            # 3. Check App Secret Key Strength & Blacklist
            secret_val = self.security.app_secret_key.get_secret_value()
            if len(secret_val) < 32:
                raise ValueError("APP_SECRET_KEY must be at least 32 characters long in production.")
            if secret_val.lower() in INSECURE_SECRETS_BLACKLIST:
                raise ValueError("APP_SECRET_KEY is using a blacklisted insecure placeholder value.")

            # 4. Check R2 Storage Credentials
            r2_secret = self.storage.r2_secret_access_key.get_secret_value()
            if r2_secret.lower() in INSECURE_SECRETS_BLACKLIST or len(r2_secret) < 16:
                raise ValueError("R2_SECRET_ACCESS_KEY is invalid or uses an insecure placeholder.")

            # 5. Check CORS Restrictions
            for origin in self.security.cors_origins:
                if origin == "*" or "localhost" in origin:
                    raise ValueError(
                        f"Wildcard or localhost CORS origin '{origin}' prohibited in {self.app_env.value}."
                    )

            # 6. Check M-Pesa Alignment
            if self.app_env == AppEnvironment.PRODUCTION and self.mpesa.environment != "production":
                raise ValueError("MPESA_ENVIRONMENT must be 'production' when APP_ENV is 'production'.")

        return self
```

### 6. Dependencies
- Executes during FastAPI application factory initialization (`create_app`).

### 7. Security
- **Zero Information Leakage on Crash**: Error messages reference the failing variable name (e.g. `APP_SECRET_KEY`) without echoing the invalid secret value to console output.
- **Prevention of Accidental Production Deployments**: Prevents deploying development `.env` files to production servers.

### 8. Failure Handling
- On `ValidationError`, the process prints the list of configuration errors to `sys.stderr` and executes `sys.exit(1)`.

### 9. Testing
- **Insecure Secret Rejection Test**: Set `APP_ENV=production` and `APP_SECRET_KEY="butterme"`; assert startup raises `ValueError`.
- **Insecure Cookie Rejection Test**: Set `APP_ENV=staging` and `SESSION_COOKIE_SECURE=false`; assert startup aborts.
- **CORS Localhost Rejection Test**: Set `APP_ENV=production` and `CORS_ORIGINS="http://localhost:3000"`; assert validation fails.

### 10. Acceptance Criteria
- [x] Startup fails fast if placeholder secrets are detected in staging or production.
- [x] Staging and production strictly require `APP_DEBUG=false` and `SESSION_COOKIE_SECURE=true`.
- [x] CORS wildcards and localhost URLs are prohibited in production.
- [x] Diagnostic error messages mask all sensitive secret values.
