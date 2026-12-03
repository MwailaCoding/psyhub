# PsychHub Phase 6 Wave 1 Group A: Configuration & Environment Specification Mining Report

**Specialist Agent:** `spec_miner_a04_specs` (Read-Only Specification Investigator)  
**Target Workstream:** BE-WS01 Foundation / Deliverable 7 / Shared Contract 8 (`contracts.config.access.v1`)  
**Document Status:** Complete Specification Catalog  
**Date of Investigation:** 2026-11-10  
**Governing Documents & Authoritative Sources Investigated:**
1. `docs/specifications/wave1_group_a/configuration_and_environment_matrix.md` (Deliverable 7: Submodules 7.1–7.4)
2. `docs/specifications/wave1_group_a/shared_contract_catalogue.md` (Contract 8: Submodule 10.8 `contracts.config.access.v1`)
3. `docs/specifications/wave1_group_a/be_ws01_detailed_engineering_specification.md` (Submodules 1.0, 5.0, 6.0, 7.0)
4. `docs/specifications/wave1_group_a/be_ws01_acceptance_criteria.md` (Requirements R1, R2, R3, R5, Criteria AC-R3-01 to AC-R3-08, AC-R5-06)
5. `docs/specifications/wave1_group_a/security_foundation_specification.md` (Deliverable 8: Submodules 8.1, 8.2, 8.3, 8.4)
6. `docs/specifications/wave1_group_a/implementation_task_breakdown.md` (Deliverable 12: Work Package WP-06 Tasks TSK-WP06-01 to TSK-WP06-03)
7. `docs/specifications/wave1_group_a/risk_and_decision_register.md` (Deliverable 13: ADR-07, Risk R-05)
8. `docs/specifications/wave1_group_a/group_b_f_dependency_and_integration_guide.md` (Deliverable 11: Submodule 1, DEP-A08)
9. `database/src/psychhub_db/core/config.py` (Database Configuration Module)

---

## 1. Executive Summary

In accordance with PsychHub Phase 6 architectural mandates, application configuration is treated as an **immutable, strongly-typed, validated domain model** built upon `pydantic-settings` (v2). Configuration is loaded once during application factory startup (`create_app`), parsed from OS environment variables and optional `.env` files, type-coerced, verified against strict security and environment invariants, frozen via `SettingsConfigDict(frozen=True)`, and injected into FastAPI route handlers and service adapters via cached singleton dependencies (`get_settings()`).

Legacy configuration files (e.g. `backend.env`) containing template artifacts ("Butter Me Nau API", Cloudinary credentials) are formally superseded by the unified PsychHub configuration architecture (ADR-07).

Key architectural tenets:
1. **Strong Typing & Nested Hierarchy:** All settings reside in domain-partitioned sub-models (`ServerConfig`, `DatabaseConfig`, `SecurityConfig`, `StorageConfig`, `WorkerConfig`, `MpesaConfig`, `EmailConfig`, `SmsConfig`, `LoggingConfig`) encapsulated within root `AppSettings`.
2. **Secrets Protection via `SecretStr`:** All credentials, database passwords, API tokens, cryptographic keys, and webhook secrets are wrapped in `pydantic.SecretStr`. String casting, `repr()`, and logging render `**********` or `***`, strictly preventing credential leaks.
3. **Multi-Environment Isolation:** Four discrete operational environments (`development`, `testing`, `staging`, `production`) with programmatic guardrails enforcing production parity and preventing insecure development defaults from reaching higher environments.
4. **Fail-Closed Startup Validation:** Insecure placeholder secrets (e.g. `"butterme"`, `"changeme"`), debug flags in production, insecure session cookies, wildcard CORS origins, and misaligned external service environments cause immediate process abortion with `sys.exit(1)` before the HTTP port is bound.
5. **Contract 8 Compliance (`contracts.config.access.v1`):** Published interface allowing downstream domain groups (Groups B–F) to consume configuration slices via dependency injection without coupling to environment variables.

---

## 2. Complete Parameter Matrix

The authoritative backend configuration schema consists of a root container `AppSettings` and nine nested domain slices:

### 2.1 Root Application Settings (`AppSettings`)
Defined in `app/core/config/settings.py` (Submodule 7.1 & Submodule 10.8):

| Parameter Name | Environment Variable | Type | Default Value | Sensitivity | Scope / Constraints |
|:---|:---|:---|:---|:---|:---|
| `app_name` | `APP_NAME` | `str` | `"PsychHub API"` | Low / Public | All environments. Application title for OpenAPI metadata. |
| `app_env` | `APP_ENV` | `AppEnvironment` (Enum) | `AppEnvironment.DEVELOPMENT` | Low / Public | Permissible values: `development`, `testing`, `staging`, `production`. Dictates security guardrails. |
| `app_debug` | `APP_DEBUG` | `bool` | `False` | High / Security | Must be `False` in `staging` and `production`. `True` only permitted in `development`. |

### 2.2 HTTP Server Configuration (`ServerConfig`)

| Parameter Name | Environment Variable | Type | Default Value | Sensitivity | Scope / Constraints |
|:---|:---|:---|:---|:---|:---|
| `host` | `HOST` | `str` | `"0.0.0.0"` | Low / Internal | Bound network interface. Dev: `127.0.0.1` or `0.0.0.0`. Staging/Prod: `0.0.0.0`. |
| `port` | `PORT` | `int` | `8000` | Low / Internal | Constraint: `1024 <= port <= 65535`. Default: `8000`. |

### 2.3 Database Configuration (`DatabaseConfig`)
Integrates backend with the authoritative `psychhub_db` package (Submodule 7.1, 7.2, 10.8, and `psychhub_db/core/config.py`):

| Parameter Name | Environment Variable | Type | Default Value | Sensitivity | Scope / Constraints |
|:---|:---|:---|:---|:---|:---|
| `url` | `DATABASE_URL` | `SecretStr` | None (Mandatory) | Critical Secret | Must start with `postgresql+psycopg://`. Connects via `db_app` role. Never leaked in logs. |
| `pool_size` | `DATABASE_POOL_SIZE` | `int` | `20` | Internal | Constraint: `5 <= val <= 100`. Dev: 5; Test: 2 (or `NullPool`); Staging: 20; Prod: 50. |
| `max_overflow` | `DATABASE_MAX_OVERFLOW` | `int` | `20` | Internal | Constraint: `0 <= val <= 100`. Burst connection headroom. |
| `pool_timeout` | `DATABASE_POOL_TIMEOUT` | `int` / `float` | `30` | Internal | Constraint: `5 <= val <= 120`. Seconds to wait before raising pool timeout error. |
| `pool_recycle` | `DATABASE_POOL_RECYCLE` | `int` | `1800` | Internal | Constraint: `300 <= val <= 7200`. Seconds before recycling connections (prevents stale TCP). Test: 300s. |
| `pool_pre_ping` | `DATABASE_POOL_PRE_PING`| `bool` | `True` | Internal | Validates connection liveness (`SELECT 1`) on checkout. |
| `echo` | `DATABASE_ECHO` | `bool` | `False` | Internal | Enables SQLAlchemy engine SQL echo. Dev: `True`; Test/Staging/Prod: `False`. |

### 2.4 Security & Perimeter Configuration (`SecurityConfig`)
Enforces perimeter defense, cookie policies, and CORS whitelists (Submodule 7.1, 7.3, 8.1, 10.8):

| Parameter Name | Environment Variable | Type | Default Value | Sensitivity | Scope / Constraints |
|:---|:---|:---|:---|:---|:---|
| `app_secret_key` | `APP_SECRET_KEY` | `SecretStr` | None (Mandatory) | Critical Secret | Minimum length 32 characters. Blacklisted placeholder values strictly rejected in non-dev. |
| `allowed_hosts` | `ALLOWED_HOSTS` | `List[str]` | `["localhost", "127.0.0.1", "api.psychhub.co.ke"]` | Security Policy | Comma-separated or JSON list of accepted Host headers for `TrustedHostMiddleware`. |
| `session_cookie_name` | `SESSION_COOKIE_NAME` | `str` | `"psychhub_session"` | Low / Public | Cookie identifier for authenticated browser sessions. |
| `session_duration_days`| `SESSION_DURATION_DAYS`| `int` | `7` | Security Policy | Constraint: `1 <= val <= 30`. Cookie expiration window. |
| `session_cookie_secure`| `SESSION_COOKIE_SECURE`| `bool` | `True` (Dev env: `False`) | Security Policy | HTTPS-only cookie flag. Mandatory `True` in `staging` and `production`. |
| `session_cookie_httponly`| `SESSION_COOKIE_HTTPONLY`| `bool` | `True` | Security Policy | Blocks JavaScript `document.cookie` access (mitigates XSS). |
| `session_cookie_samesite`| `SESSION_COOKIE_SAMESITE`| `str` | `"lax"` | Security Policy | Dev/Test: `"lax"`. Staging/Prod: `"strict"` (CSRF mitigation). |
| `cors_origins` | `CORS_ORIGINS` | `List[str]` | `["http://localhost:3000"]` | Security Policy | Comma-separated list of allowed origins. Wildcard `*` and `localhost` strictly forbidden in staging/prod. |
| `cors_allow_credentials`| `CORS_ALLOW_CREDENTIALS`| `bool` | `True` | Security Policy | Permitted cross-origin cookie sharing. |
| `cors_allow_methods` | `CORS_ALLOW_METHODS` | `List[str]` | Standard REST verbs | Security Policy | `["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]`. |
| `cors_allow_headers` | `CORS_ALLOW_HEADERS` | `List[str]` | Standard headers | Security Policy | Whitelisted request headers including `Authorization`, `X-Correlation-ID`, `X-Idempotency-Key`. |
| `frontend_url` | `FRONTEND_URL` | `str` | `"http://localhost:3000"` | Low / Internal | Target origin for email verification links and password reset redirects. |
| `rate_limit_login_per_minute` | `RATE_LIMIT_LOGIN_PER_MINUTE` | `int` | `10` | Security Policy | Constraint: `1 <= val <= 60`. Sliding-window threshold on `/api/v1/auth/login`. |
| `max_request_body_bytes` | `MAX_REQUEST_BODY_BYTES` | `int` | `10485760` (10 MB) | Security Policy | Constraint: `>= 1048576`. Rejects payloads > 10 MB with HTTP 413. |
| `hsts_max_age_seconds` | `HSTS_MAX_AGE_SECONDS` | `int` | `31536000` (1 year) | Security Policy | Strict-Transport-Security header lifespan. |
| `hsts_include_subdomains`| `HSTS_INCLUDE_SUBDOMAINS`| `bool` | `True` | Security Policy | Extends HSTS to all subdomains. |
| `hsts_preload` | `HSTS_PRELOAD` | `bool` | `True` | Security Policy | Preload directive for browser HSTS preload list. |
| `csp_policy` | `CSP_POLICY` | `Optional[str]` | `None` | Security Policy | Custom Content-Security-Policy header string; defaults to hardened PsychHub CSP. |

### 2.5 Cloudflare R2 Storage Configuration (`StorageConfig`)
Enforces private binary offloading and presigned URL lifespans (Submodule 7.1, 7.3, 10.8, and WP-07):

| Parameter Name | Environment Variable | Type | Default Value | Sensitivity | Scope / Constraints |
|:---|:---|:---|:---|:---|:---|
| `provider` | `STORAGE_PROVIDER` | `str` | `"r2"` | Low / Internal | Permissible values: `"r2"`, `"local"`, `"memory"`, `"mock"`. Staging/Prod strictly mandate `"r2"`. |
| `storage_local_root` | `STORAGE_LOCAL_ROOT` | `str` | `"uploads"` | Low / Internal | Local filesystem directory when `provider="local"`. |
| `r2_account_id` / `account_id` | `R2_ACCOUNT_ID` | `str` | None (Mandatory in prod) | Medium / Config | Cloudflare Hexadecimal Account Identifier. |
| `r2_access_key_id` / `access_key_id` | `R2_ACCESS_KEY_ID` | `str` | None (Mandatory in prod) | High / Credential | S3-compatible Access Key ID for Cloudflare R2. |
| `r2_secret_access_key` / `secret_access_key` | `R2_SECRET_ACCESS_KEY` | `SecretStr` | None (Mandatory in prod) | Critical Secret | Minimum 32 hex chars. Dummy values rejected in non-dev. |
| `r2_bucket_name` / `bucket_name` | `R2_BUCKET_NAME` | `str` | None (Mandatory in prod) | Medium / Config | Dedicated private bucket name (e.g. `psychhub-storage-dev`, `psychhub-storage-staging`, `psychhub-storage-prod`). |
| `r2_public_url` / `public_url` | `R2_PUBLIC_URL` | `Optional[str]` | `None` | Low / Public | Public CDN endpoint if enabled; private objects bypass this. |
| `upload_url_ttl_seconds` | `UPLOAD_URL_TTL_SECONDS` | `int` | `900` (15 min) | Security Policy | Constraint: `60 <= val <= 3600`. Presigned upload URL expiration window. |
| `download_url_ttl_seconds`| `DOWNLOAD_URL_TTL_SECONDS`| `int` | `900` (15 min) | Security Policy | Constraint: `60 <= val <= 86400`. Presigned download URL lifespan (Tier overrides apply: 300s for safeguarding). |

### 2.6 Background Worker Configuration (`WorkerConfig`)
Governs asynchronous ARQ worker, Redis connection, and job queues (Submodule 7.1, 7.3, 10.7, 10.8):

| Parameter Name | Environment Variable | Type | Default Value | Sensitivity | Scope / Constraints |
|:---|:---|:---|:---|:---|:---|
| `redis_url` | `REDIS_URL` | `SecretStr` | None (Mandatory) | Critical Secret | Connection URL. Dev: `redis://localhost:6379/0`. Test: `fakeredis://`. Prod: Managed Redis TLS cluster. |
| `default_queue` / `default_queue_name`| `WORKER_DEFAULT_QUEUE` / `JOB_DEFAULT_QUEUE` | `str` | `"psychhub_jobs"` | Low / Internal | Primary Redis queue name for ARQ workers. |
| `max_concurrent_jobs` | `WORKER_MAX_CONCURRENT_JOBS` / `JOB_MAX_CONCURRENCY` | `int` | `20` | Internal | Constraint: `1 <= val <= 100`. Concurrency ceiling per ARQ worker process. |

### 2.7 M-Pesa Payment Configuration (`MpesaConfig`)
Encapsulates Safaricom Daraja API credentials and webhook parameters (Submodule 7.1, 7.3):

| Parameter Name | Environment Variable | Type | Default Value | Sensitivity | Scope / Constraints |
|:---|:---|:---|:---|:---|:---|
| `environment` | `MPESA_ENVIRONMENT` | `str` | `"sandbox"` | Security Policy | Permissible values: `"sandbox"`, `"production"`, `"mock"`. Must be `"production"` if `app_env == "production"`. |
| `consumer_key` | `MPESA_CONSUMER_KEY` | `SecretStr` | None (Mandatory) | Critical Secret | Safaricom Daraja API Consumer Key. |
| `consumer_secret` | `MPESA_CONSUMER_SECRET` | `SecretStr` | None (Mandatory) | Critical Secret | Safaricom Daraja API Consumer Secret. |
| `passkey` | `MPESA_PASSKEY` | `SecretStr` | None (Mandatory) | Critical Secret | Daraja Online STK Push Passkey. |
| `shortcode` | `MPESA_SHORTCODE` | `str` | `"174379"` (Sandbox) | High / Business | Daraja Business Shortcode / Paybill / Till. |
| `callback_url` | `MPESA_CALLBACK_URL` | `str` | Production HTTPS URL | High / Business | Ingress URL for Safaricom STK Push asynchronous callbacks. |
| `webhook_secret` | `MPESA_WEBHOOK_SECRET` | `Optional[SecretStr]` | `None` | Critical Secret | Shared secret for cryptographic signature validation on incoming payment webhooks. |

### 2.8 Email Notification Configuration (`EmailConfig`)
Encapsulates Brevo transactional messaging parameters (Submodule 7.1, 7.2, 7.3):

| Parameter Name | Environment Variable | Type | Default Value | Sensitivity | Scope / Constraints |
|:---|:---|:---|:---|:---|:---|
| `provider` | `EMAIL_PROVIDER` | `str` | `"brevo"` | Low / Internal | Permissible values: `"brevo"`, `"console"`, `"mock"`. Dev: `"console"` or `"brevo"`. Test: `"mock"`. Staging/Prod: `"brevo"`. |
| `from_address` | `EMAIL_FROM_ADDRESS` | `str` | `"notifications@psychhub.ke"` | Low / Public | Verified sender email address. |
| `from_name` | `EMAIL_FROM_NAME` | `str` | `"PsychHub Africa"` | Low / Public | Friendly sender display name. |
| `api_key` | `BREVO_API_KEY` | `SecretStr` | None (Mandatory if brevo) | Critical Secret | Brevo API authorization key. |
| `sender_email` | `BREVO_SENDER_EMAIL` | `str` | `"notifications@psychhub.ke"` | Low / Public | Brevo sender identity. |
| `sender_name` | `BREVO_SENDER_NAME` | `str` | `"PsychHub Africa"` | Low / Public | Brevo sender display name. |
| `webhook_secret` | `BREVO_WEBHOOK_SECRET` | `Optional[SecretStr]` | `None` | Critical Secret | Webhook signature verification secret for delivery receipts. |

### 2.9 SMS Notification Configuration (`SmsConfig`)
Encapsulates Africa's Talking SMS dispatch parameters (Submodule 7.1, 7.2, 7.3):

| Parameter Name | Environment Variable | Type | Default Value | Sensitivity | Scope / Constraints |
|:---|:---|:---|:---|:---|:---|
| `provider` | `SMS_PROVIDER` | `str` | `"console"` | Low / Internal | Permissible values: `"africastalking"`, `"console"`, `"mock"`. Dev: `"console"`. Test: `"mock"`. Staging/Prod: `"africastalking"`. |
| `username` | `AFRICASTALKING_USERNAME` | `str` | `"sandbox"` | Medium / Config | Africa's Talking API username. |
| `api_key` | `AFRICASTALKING_API_KEY` | `SecretStr` | None (Mandatory if at) | Critical Secret | Africa's Talking API key. |
| `from_sender` | `AFRICASTALKING_FROM` | `str` | `"PSYCHHUB"` | Low / Public | Alphanumeric SMS Sender ID registered with CAK / Safaricom. |

### 2.10 Observability & Logging Configuration (`LoggingConfig`)
Governs structured logging, formatting, and Sentry telemetry (Submodule 7.1, 7.2, 7.3):

| Parameter Name | Environment Variable | Type | Default Value | Sensitivity | Scope / Constraints |
|:---|:---|:---|:---|:---|:---|
| `level` | `LOG_LEVEL` | `str` | `"INFO"` | Low / Internal | Permissible values: `"DEBUG"`, `"INFO"`, `"WARNING"`, `"ERROR"`, `"CRITICAL"`. Dev: `"DEBUG"`; Test: `"WARNING"`; Staging/Prod: `"INFO"`. |
| `format` | `LOG_FORMAT` | `str` | `"json"` | Low / Internal | Permissible values: `"json"`, `"console"`. Dev/Test: `"console"`; Staging/Prod: `"json"`. |
| `sentry_dsn` | `SENTRY_DSN` | `Optional[str]` | `None` | Medium / Config | Sentry telemetry ingestion DSN. Disabled in Dev/Test; enabled in Staging/Prod. |
| `admin_alert_emails` | `ADMIN_ALERT_EMAILS` | `Optional[str]` | `"alerts@psychhub.ke"` | Medium / Config | Recipient email addresses for high-priority operational alerting. |

---

## 3. Environment Separation Rules

The platform enforces strict behavioral separation across four operational tiers:

```
┌─────────────────────────────────────────────────────────────────────────────────────────────┐
│                            MULTI-ENVIRONMENT OPERATIONAL PROFILES                          │
├─────────────────────────┬─────────────────────────┬────────────────────────┬────────────────┤
│ 1. LOCAL DEVELOPMENT    │ 2. AUTOMATED TESTING    │ 3. STAGING CLUSTER     │ 4. PRODUCTION  │
├─────────────────────────┼─────────────────────────┼────────────────────────┼────────────────┤
│ • APP_DEBUG = true      │ • APP_DEBUG = false     │ • APP_DEBUG = false    │ • Zero Debug   │
│ • HTTP Allowed          │ • Ephemeral Test DB     │ • Prod Parity (TLS)    │ • HTTPS Only   │
│ • Relaxed CORS (Local)  │ • fakeredis://          │ • Safaricom Sandbox    │ • Strict CORS  │
│ • Local Mocks (Console) │ • Mock Storage & Comms  │ • JSON Structured Logs │ • Live M-Pesa  │
│ • Verbose Debug Logs    │ • Zero External Network │ • Sentry Enabled       │ • Full Audit   │
└─────────────────────────┴─────────────────────────┴────────────────────────┴────────────────┘
```

### 3.1 Detailed Comparative Operational Matrix

| Dimension | Local Development | Automated Testing | Staging Cluster | Production Cluster |
|:---|:---|:---|:---|:---|
| **`APP_ENV`** | `development` | `testing` | `staging` | `production` |
| **`APP_DEBUG`** | `true` | `false` | `false` (Mandatory) | `false` (Mandatory) |
| **Host / Port Binding** | `127.0.0.1:8000` | In-Process (`TestClient`) | `0.0.0.0:8000` | `0.0.0.0:8000` |
| **Database Target** | Local PostgreSQL container | Isolated test database (`psychhub_test`) | Managed Cloud DB (TLS enabled) | Managed Cloud DB High Availability (TLS enabled) |
| **Database Pool Size** | 5 (or 20) | 2 (or `NullPool`) | 20 | 50 |
| **Database Pool Recycle** | 1800s | 300s | 1800s | 1800s |
| **Database Echo** | `true` | `false` | `false` | `false` |
| **Redis Connection** | `redis://localhost:6379/0` | `fakeredis://` | Managed Redis TLS (db 1) | Managed Redis Cluster TLS (db 0) |
| **Session Cookie Secure** | `false` (HTTP allowed) | `true` | `true` (HTTPS mandatory) | `true` (HTTPS mandatory) |
| **Session Cookie SameSite**| `lax` | `lax` | `strict` | `strict` |
| **CORS Whitelist** | `http://localhost:3000, 3001` | `[]` (None) | `https://staging.psychhub.ke` | `https://psychhub.ke, https://app.psychhub.ke` |
| **CORS Wildcards (`*`)** | Prohibited | Prohibited | **Strictly Prohibited** | **Strictly Prohibited** |
| **Storage Provider** | `local` or `r2` | `mock` or `memory` | `r2` (staging bucket) | `r2` (production bucket) |
| **Email Provider** | `console` or `brevo` | `mock` | `brevo` (sandbox) | `brevo` (live transactional) |
| **SMS Provider** | `console` | `mock` | `africastalking` (sandbox) | `africastalking` (live) |
| **M-Pesa Gateway** | `sandbox` | `mock` | `sandbox` | `production` (Live shortcode) |
| **Log Level** | `DEBUG` | `WARNING` | `INFO` | `INFO` |
| **Log Format** | `console` (colored human text) | `console` | `json` (single-line JSON) | `json` (single-line JSON) |
| **Sentry Telemetry** | Disabled (`None`) | Disabled (`None`) | Enabled (Staging environment) | Enabled (Production environment)|

### 3.2 Environment Requirement Boundaries

1. **Required in ALL Environments:**
   - `DATABASE_URL` (or `PSYCHHUB_DB_*` connection configuration)
   - `APP_SECRET_KEY` (must be >= 32 characters)
   - `REDIS_URL` (or `fakeredis://` in automated tests)

2. **Mandatory & Strictly Validated in Staging and Production:**
   - `APP_DEBUG=false`: Process aborts if `True`.
   - `SESSION_COOKIE_SECURE=true`: Process aborts if `False`.
   - `APP_SECRET_KEY`: Must be >= 32 characters and NOT exist in `INSECURE_SECRETS_BLACKLIST`.
   - `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET_NAME`: Must be valid, non-dummy credentials. `R2_SECRET_ACCESS_KEY` must be >= 16 characters and not blacklisted.
   - `STORAGE_PROVIDER`: Must be `"r2"`. Values `"local"`, `"mock"`, or `"memory"` are rejected.
   - `CORS_ORIGINS`: Must be HTTPS URIs without wildcards (`*`) or `localhost`.
   - In `production`: `MPESA_ENVIRONMENT` must equal `"production"`. Setting `"sandbox"` in production raises an environment conflict error.

---

## 4. Fail-Closed Security Requirements & Startup Validation Guardrails

PsychHub adopts a **Fail-Closed, Fail-Fast Security Posture**. Startup validation occurs during application bootstrap (`create_app` / Pydantic instantiation) before the HTTP server binds to the listening port or accepts requests.

### 4.1 Insecure Placeholder Blacklist
The following known insecure tokens are strictly rejected in staging and production environments:
```python
INSECURE_SECRETS_BLACKLIST: Set[str] = {
    "butterme",
    "changeme",
    "secret",
    "default",
    "password",
    "12345678",
    "admin",
    "test",
    "your-secret-key-here",
    "replace-with-at-least-32-chars-random-secret-key-in-production",
}
```

### 4.2 Startup Validation Guardrails Specification
Implemented via Pydantic v2 `@model_validator(mode="after")` in `ValidatedAppSettings`:

```python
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
                if origin == "*" or "localhost" in origin or origin.startswith("http://"):
                    raise ValueError(
                        f"Insecure, wildcard, or localhost CORS origin '{origin}' prohibited in {self.app_env.value}."
                    )

            # 6. Check Storage Provider Enforcement
            if self.storage.provider in ("local", "memory", "mock"):
                raise ValueError(
                    f"STORAGE_PROVIDER '{self.storage.provider}' prohibited in {self.app_env.value}; 'r2' mandatory."
                )

            # 7. Check M-Pesa Alignment
            if self.app_env == AppEnvironment.PRODUCTION and self.mpesa.environment != "production":
                raise ValueError("MPESA_ENVIRONMENT must be 'production' when APP_ENV is 'production'.")

        return self
```

### 4.3 Exact Exception Types and Process Exit Behavior
- **Omission of Mandatory Variables:** Pydantic raises `pydantic.ValidationError` detailing missing field locations.
- **Type Coercion Failures:** Supplying an invalid type (e.g. `PORT="abc"`) raises `pydantic.ValidationError`.
- **Constraint / Security Invariant Failures:** Model validators raise `ValueError`, which Pydantic wraps into `pydantic.ValidationError`.
- **Process Exit:** Application factory catches `pydantic.ValidationError`, writes a sanitized diagnostic message to `sys.stderr`, and immediately invokes `sys.exit(1)`.

### 4.4 Error Message Sanitization Rules
1. **Zero Secret Leakage:** Diagnostic error messages state the failing variable name and rule (e.g. `"APP_SECRET_KEY is using a blacklisted insecure placeholder value."`), but NEVER echo or print the invalid secret or credential plaintext.
2. **Zero Internal Path / SQL Leakage:** Application exception handlers prevent filesystem paths or database connection strings from surfacing in logs or HTTP responses.

---

## 5. Secret Handling Requirements

### 5.1 Encapsulation via `pydantic.SecretStr`
Every cryptographic secret, password, and private key must be typed as `pydantic.SecretStr`:
- `database.url`
- `security.app_secret_key`
- `storage.r2_secret_access_key`
- `worker.redis_url`
- `mpesa.consumer_key`, `consumer_secret`, `passkey`, `webhook_secret`
- `email.api_key`, `webhook_secret`
- `sms.api_key`

**Behavioral Guarantees:**
- Calling `str(secret)` returns `"**********"`.
- Calling `repr(secret)` returns `SecretStr('**********')`.
- JSON serialization (`model.model_dump_json()`) masks secrets automatically.

### 5.2 Secret Injection Patterns
Plaintext secrets are extracted strictly and explicitly on-demand using `.get_secret_value()` at the exact point of driver instantiation:
```python
# Database Engine Initialization
engine = create_db_engine(
    database_url=settings.database.url.get_secret_value(),
    pool_size=settings.database.pool_size,
)

# Cloudflare R2 Client Initialization
s3_client = session.client(
    "s3",
    endpoint_url=f"https://{settings.storage.r2_account_id}.r2.cloudflarestorage.com",
    aws_access_key_id=settings.storage.r2_access_key_id,
    aws_secret_access_key=settings.storage.r2_secret_access_key.get_secret_value(),
)
```
Plaintext secrets must NEVER be assigned to long-lived global variables or passed across arbitrary function arguments.

### 5.3 Runtime Immutability
All configuration models declare `frozen=True` in `SettingsConfigDict` / `ConfigDict`:
```python
model_config = SettingsConfigDict(
    env_file=".env",
    env_file_encoding="utf-8",
    env_nested_delimiter="__",
    extra="ignore",
    frozen=True,
)
```
Attempting to modify any configuration attribute after initialization raises a `pydantic.ValidationError` or `TypeError`.

### 5.4 Redaction & Telemetry Sanitization Filter
In accordance with Submodule 8.4 (`SensitiveDataRedactor`), 24 sensitive dictionary keys and compiled regex patterns (Kenyan National IDs, phone numbers, JWT tokens, Bearer headers, credit cards) are unconditionally masked with `***REDACTED***` across all logging outputs:
```python
SENSITIVE_KEYS = {
    "password", "password_hash", "old_password", "new_password", "confirm_password",
    "token", "access_token", "refresh_token", "verification_token", "reset_token",
    "session_token", "session_token_hash", "secret", "app_secret_key", "api_key",
    "authorization", "cookie", "set-cookie", "mpesa_passkey", "mpesa_consumer_secret",
    "national_id", "id_number", "card_number", "cvv", "intake_response", "clinical_notes",
}
```

---

## 6. Safe `.env.example` Specification

The authoritative template located at the project root matching all backend configuration requirements contains zero real credentials, live keys, or internal network endpoints:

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
DATABASE_ECHO=false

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
UPLOAD_URL_TTL_SECONDS=900
DOWNLOAD_URL_TTL_SECONDS=900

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

### Parameter Dictionary & Validation Rules
| Variable Name | Type | Sensitivity | Default (Dev) | Validation Rule / Invariant |
|:---|:---|:---|:---|:---|
| `APP_SECRET_KEY` | `SecretStr` | Critical Secret | None (Mandatory) | Length >= 32 chars. Reject placeholder tokens in staging/prod. |
| `DATABASE_URL` | `SecretStr` | Critical Secret | None (Mandatory) | Must start with `postgresql+psycopg://`. |
| `DATABASE_POOL_SIZE` | `int` | Internal | `20` | `5 <= val <= 100`. |
| `R2_SECRET_ACCESS_KEY` | `SecretStr` | Critical Secret | None (Mandatory in prod) | Length >= 16 chars. Reject placeholders in staging/prod. |
| `MPESA_CONSUMER_SECRET`| `SecretStr` | Critical Secret | None (Mandatory in prod) | Non-empty string. |
| `CORS_ORIGINS` | `List[str]` | Security Policy | `localhost:3000` | Comma-separated URIs. No `*`, no `http://` in staging/prod. |
| `SESSION_COOKIE_SECURE`| `bool` | Security Policy | `false` | Must be `true` if `APP_ENV in ('staging', 'production')`. |

---

## 7. Contract 8: Configuration Access Interface (`contracts.config.access.v1`)

Published in `app/core/contracts/` as part of the 8 frozen shared contracts (Deliverable 10, Submodule 10.8):

### 7.1 Interface Protocol Definition
```python
"""Contract 8: Configuration Access Protocol (v1.0.0)."""
from __future__ import annotations

from typing import Protocol, runtime_checkable
from app.core.config.settings import (
    AppSettings,
    DatabaseConfig,
    SecurityConfig,
    StorageConfig,
    WorkerConfig,
)


@runtime_checkable
class ConfigurationProviderProtocol(Protocol):
    """Protocol for accessing typed configuration slices."""

    def get_settings(self) -> AppSettings:
        """Return the master application settings container."""
        ...

    def get_database_config(self) -> DatabaseConfig:
        """Return database connection and pool settings slice."""
        ...

    def get_security_config(self) -> SecurityConfig:
        """Return security, session, and CORS settings slice."""
        ...

    def get_storage_config(self) -> StorageConfig:
        """Return Cloudflare R2 storage settings slice."""
        ...

    def get_worker_config(self) -> WorkerConfig:
        """Return Redis and background worker settings slice."""
        ...
```

### 7.2 FastAPI Dependency Injection Helpers (`app/core/config/dependencies.py`)
```python
from functools import lru_cache
from app.core.config.settings import (
    AppSettings,
    DatabaseConfig,
    SecurityConfig,
    StorageConfig,
    WorkerConfig,
)


@lru_cache(maxsize=1)
def get_settings() -> AppSettings:
    """Return cached singleton instance of validated AppSettings."""
    return AppSettings()


def get_database_config() -> DatabaseConfig:
    return get_settings().database


def get_security_config() -> SecurityConfig:
    return get_settings().security


def get_storage_config() -> StorageConfig:
    return get_settings().storage


def get_worker_config() -> WorkerConfig:
    return get_settings().worker
```

### 7.3 Downstream Consumption Mapping (Groups B–F)
- **Group B (Identity & Access):** Consumes `get_security_config()` for cookie lifetime, token signing, and session parameters.
- **Group C (Marketplace & Learning):** Consumes `get_storage_config()` for course video/material storage.
- **Group D (Engagements & Bookings):** Consumes `get_storage_config()` for clinical intake file uploads.
- **Group E (Finance & Payments):** Consumes `get_settings().mpesa` for Daraja API authorization and callback URLs.
- **Group F (Administration & Safeguarding):** Consumes `get_storage_config()` for confidential safeguarding evidence (300s TTL).

---

## 8. Testing Specifications Under R5 (Observability & Shared Contracts)

Requirement R5 (AC-R5-06, AC-R5-07) and Requirement R3 (AC-R3-01 to AC-R3-08) mandate a comprehensive automated test suite verifying configuration management, environment guardrails, and Contract 8 compliance.

### 8.1 Test Matrix & Verifiable Cases

| Test Case Identifier | Target Component | Input / Scenario | Expected Outcome | Failure Invalidation Condition |
|:---|:---|:---|:---|:---|
| `test_settings_loads_from_env_dict` | `AppSettings` | Valid dictionary with nested double underscores (`DATABASE__URL`, etc.) | All nested models instantiate with correct types | Any field fails coercion or throws `ValidationError` |
| `test_secrets_masked_in_repr_and_str` | `SecretStr` | Instantiate `DatabaseConfig` with password | `str(cfg.url)` and `repr(cfg.url)` display `**********` | Plaintext password appears in string conversion |
| `test_settings_immutability` | `AppSettings` | Attempt `settings.app_name = "New Name"` | Raises `ValidationError` or `TypeError` (`frozen=True`) | Mutation succeeds without error |
| `test_settings_singleton_caching` | `get_settings()` | Call `get_settings()` twice in succession | `assert get_settings() is get_settings()` | New instance created on subsequent call |
| `test_settings_dependency_override` | FastAPI DI | Inject mock settings via `app.dependency_overrides[get_settings]` | Route consumes mock configuration | Route continues using environment settings |
| `test_missing_required_secret_aborts` | Startup validation | Omit `APP_SECRET_KEY` from environment | Raises `pydantic.ValidationError` | Application instantiates with None or empty secret |
| `test_type_coercion_failure` | Type parsing | Supply `PORT="invalid_port"` or `DATABASE_POOL_SIZE=200` | Raises `pydantic.ValidationError` | String accepted or integer overflows bounds |
| `test_insecure_secret_blacklist_rejection` | Guardrails | `APP_ENV=production`, `APP_SECRET_KEY="butterme"` | Raises `ValueError` ("blacklisted insecure placeholder") | Application accepts blacklisted placeholder |
| `test_secret_length_guard_in_production` | Guardrails | `APP_ENV=production`, `APP_SECRET_KEY="short_key_under_32_chars"` | Raises `ValueError` ("must be at least 32 characters") | Key < 32 characters accepted in production |
| `test_production_debug_guard` | Guardrails | `APP_ENV=production`, `APP_DEBUG=true` | Raises `ValueError` ("APP_DEBUG must be False") | Debug mode allowed in production |
| `test_staging_debug_guard` | Guardrails | `APP_ENV=staging`, `APP_DEBUG=true` | Raises `ValueError` ("APP_DEBUG must be False") | Debug mode allowed in staging |
| `test_session_cookie_secure_guard` | Guardrails | `APP_ENV=production`, `SESSION_COOKIE_SECURE=false` | Raises `ValueError` ("SESSION_COOKIE_SECURE must be True") | Insecure cookies allowed in production |
| `test_cors_wildcard_rejection_production` | Guardrails | `APP_ENV=production`, `CORS_ORIGINS=["*"]` | Raises `ValueError` ("Wildcard CORS origin prohibited") | Wildcard CORS allowed in production |
| `test_cors_localhost_rejection_production`| Guardrails | `APP_ENV=production`, `CORS_ORIGINS=["http://localhost:3000"]` | Raises `ValueError` ("localhost CORS origin prohibited") | Localhost CORS allowed in production |
| `test_mpesa_environment_mismatch_guard` | Guardrails | `APP_ENV=production`, `MPESA_ENVIRONMENT="sandbox"` | Raises `ValueError` ("MPESA_ENVIRONMENT must be 'production'") | Sandbox M-Pesa allowed in production |
| `test_storage_provider_restriction` | Guardrails | `APP_ENV=production`, `STORAGE_PROVIDER="local"` | Raises `ValueError` ("prohibited in production; 'r2' mandatory") | Local disk storage allowed in production |
| `test_env_example_parseability` | `.env.example` | Parse `.env.example` with dummy values for required fields | Parses cleanly into `AppSettings` | Missing keys or schema divergence |
| `test_contract_8_protocol_compliance` | Contract 8 | Inspect `get_settings()` and slice helpers | Comply with `ConfigurationProviderProtocol` | Missing method or mismatched return type |

---

## 9. Formal Specification Miner Tables

## Features Discovered
| # | Category | Feature | Description | Inputs | Outputs | Error Behavior | Discovered Via |
|---|----------|---------|-------------|--------|---------|----------------|----------------|
| 1 | Configuration | Hierarchical Pydantic Container | Partitioned configuration model using `pydantic-settings` (v2) with sub-models for server, database, security, storage, worker, mpesa, email, sms, logging. | Environment variables, `.env` file | Immutable `AppSettings` object tree | `pydantic.ValidationError` on missing or uncoercible variables | `configuration_and_environment_matrix.md` §7.1 |
| 2 | Security | Type-Enforced Secret Masking | Wraps credentials in `SecretStr` preventing accidental leakage in `repr()`, string conversions, loggers, or tracebacks. | Plaintext secret strings | `SecretStr('**********')` | N/A | `configuration_and_environment_matrix.md` §7.1; `shared_contract_catalogue.md` §10.8 |
| 3 | Security | Runtime Configuration Immutability | `frozen=True` configuration lock preventing runtime attribute mutation by request threads. | Settings instance | Frozen object | `ValidationError` / `TypeError` on attempted attribute mutation | `configuration_and_environment_matrix.md` §7.1; ADR-07 |
| 4 | Architecture | Singleton Dependency Injection | Thread-safe, cached singleton access to configuration via `@lru_cache(maxsize=1) get_settings()`. | Dependency injection request | Cached `AppSettings` instance | N/A | `configuration_and_environment_matrix.md` §7.1; `api_and_dependency_architecture.md` §6.3 |
| 5 | Architecture | Subsystem Configuration Slices | Granular dependency helpers (`get_database_config`, `get_security_config`, `get_storage_config`, `get_worker_config`). | FastAPI `Depends()` | Typed slice model (`DatabaseConfig`, etc.) | N/A | `shared_contract_catalogue.md` §10.8 |
| 6 | Environment | 4-Tier Operational Matrix | Dedicated operational profiles for `development`, `testing`, `staging`, `production` with environmental branching. | `APP_ENV` variable | Tuned operational settings | Conflict validation on invalid environment enum | `configuration_and_environment_matrix.md` §7.2 |
| 7 | Security | Insecure Secrets Blacklist | Verification rejecting common placeholder passwords (`"butterme"`, `"changeme"`, `"secret"`, `"password"`, etc.) in staging and production. | Secret string value | Validated secret | `ValueError` halting startup with non-zero exit | `configuration_and_environment_matrix.md` §7.4 |
| 8 | Security | Production Debug Guardrail | Programmatic check strictly prohibiting `APP_DEBUG=true` in `staging` or `production`. | `APP_ENV`, `APP_DEBUG` | Boolean check pass | `ValueError` ("APP_DEBUG must be False...") | `configuration_and_environment_matrix.md` §7.4; `be_ws01_acceptance_criteria.md` AC-R3-03 |
| 9 | Security | HTTPS Session Cookie Guardrail | Mandatory requirement that `SESSION_COOKIE_SECURE=true` in `staging` and `production`. | `APP_ENV`, `SESSION_COOKIE_SECURE` | Boolean check pass | `ValueError` ("SESSION_COOKIE_SECURE must be True...") | `configuration_and_environment_matrix.md` §7.4 |
| 10 | Security | CORS Origin Isolation Guardrail | Prohibits wildcard (`*`), `http://`, or `localhost` origins in `staging` and `production`. | `APP_ENV`, `CORS_ORIGINS` | Whitelist verification | `ValueError` detailing prohibited origin | `configuration_and_environment_matrix.md` §7.4; `security_foundation_specification.md` §8.1 |
| 11 | Integration | Cloudflare R2 Production Storage Lock | Mandates `STORAGE_PROVIDER="r2"` and valid credentials in `staging` and `production`; rejects `"local"` or `"mock"`. | `APP_ENV`, `STORAGE_PROVIDER` | Storage configuration | `ValueError` ("prohibited in staging/production") | `configuration_and_environment_matrix.md` §7.4 |
| 12 | Integration | M-Pesa Environment Alignment | Enforces that `MPESA_ENVIRONMENT="production"` when `APP_ENV="production"`. | `APP_ENV`, `MPESA_ENVIRONMENT` | Gateway configuration | `ValueError` on environment mismatch | `configuration_and_environment_matrix.md` §7.4 |
| 13 | DevOps | Canonical `.env.example` Specification | Template containing complete keys with safe placeholders and zero real secrets. | Version-controlled template | Runtime environment baseline | Fails automated parseability tests if keys deviate | `configuration_and_environment_matrix.md` §7.3; `be_ws01_acceptance_criteria.md` AC-R3-04 |
| 14 | Security | Sanitized Diagnostic Startup Reporter | Captures startup validation errors and prints parameter names to `stderr` while masking sensitive values. | Validation errors | Sanitized console diagnostics | Exits process with code 1 | `configuration_and_environment_matrix.md` §7.4 |
| 15 | Observability | Sensitive Data Redaction Filter | Centralized redactor masking 24 sensitive dictionary keys and regex patterns (Kenyan IDs, MSISDNs, tokens) with `***REDACTED***`. | Event dictionary or log string | Masked data structure | Replaces circular/unserializable objects gracefully | `security_foundation_specification.md` §8.4; `be_ws01_acceptance_criteria.md` AC-R3-08 |
| 16 | Contract | Contract 8 Access Protocol (`contracts.config.access.v1`)| Frozen interface protocol (`ConfigurationProviderProtocol`) decoupling downstream domains from environment variables. | Protocol import | Typed configuration accessors | Contract compliance verification failure in CI | `shared_contract_catalogue.md` §10.8; `group_b_f_dependency_and_integration_guide.md` §1 |
| 17 | Database | Database Multi-Role URL Derivation | Capability to derive database connection strings for specific PostgreSQL roles (`db_migrator`, `db_reporting`, `db_test`). | Role username and password | Rendered connection URL with psycopg 3 driver | `ValueError` on invalid URL scheme | `database/src/psychhub_db/core/config.py` |
| 18 | Database | Windows libpq DLL Auto-Registration | Automatic Windows DLL directory registration (`os.add_dll_directory`) for PostgreSQL C-extensions. | Operating system environment | Loaded libpq library | `OSError` handled gracefully | `database/src/psychhub_db/core/config.py` |

## Edge Cases
| # | Feature | Input | Observed Behavior |
|---|---------|-------|-------------------|
| 1 | Startup Validation | `APP_ENV=production`, `APP_DEBUG=true` | Startup fails fast with `ValueError: APP_DEBUG must be False in production environment.`, process exits with code 1. |
| 2 | Startup Validation | `APP_ENV=staging`, `SESSION_COOKIE_SECURE=false` | Startup fails fast with `ValueError: SESSION_COOKIE_SECURE must be True in staging (HTTPS mandatory).`, process exits with code 1. |
| 3 | Secret Strength | `APP_ENV=production`, `APP_SECRET_KEY="secret"` (blacklisted token) | Startup fails fast with `ValueError: APP_SECRET_KEY is using a blacklisted insecure placeholder value.`, key value is NOT printed to stderr. |
| 4 | Secret Length | `APP_ENV=production`, `APP_SECRET_KEY="short-key-under-32-characters"` | Startup fails fast with `ValueError: APP_SECRET_KEY must be at least 32 characters long in production.`. |
| 5 | CORS Validation | `APP_ENV=production`, `CORS_ORIGINS=["*"]` | Startup fails fast with `ValueError: Insecure, wildcard, or localhost CORS origin '*' prohibited in production.`. |
| 6 | CORS Validation | `APP_ENV=staging`, `CORS_ORIGINS=["http://localhost:3000"]` | Startup fails fast with `ValueError: Insecure, wildcard, or localhost CORS origin 'http://localhost:3000' prohibited in staging.`. |
| 7 | M-Pesa Alignment | `APP_ENV=production`, `MPESA_ENVIRONMENT="sandbox"` | Startup fails fast with `ValueError: MPESA_ENVIRONMENT must be 'production' when APP_ENV is 'production'.`. |
| 8 | Storage Provider | `APP_ENV=production`, `STORAGE_PROVIDER="local"` | Startup fails fast with `ValueError: STORAGE_PROVIDER 'local' prohibited in production; 'r2' mandatory.`. |
| 9 | Storage Credentials | `APP_ENV=production`, `R2_SECRET_ACCESS_KEY="changeme"` | Startup fails fast with `ValueError: R2_SECRET_ACCESS_KEY is invalid or uses an insecure placeholder.`. |
| 10 | Type Coercion | `PORT="eight-thousand"` | Pydantic raises `ValidationError` for field `server.port` indicating value is not a valid integer. |
| 11 | Integer Bounds | `DATABASE_POOL_SIZE=3` (minimum bound is 5) | Pydantic raises `ValidationError` for field `database.pool_size` (Input should be greater than or equal to 5). |
| 12 | Integer Bounds | `SESSION_DURATION_DAYS=45` (maximum bound is 30) | Pydantic raises `ValidationError` for field `security.session_duration_days` (Input should be less than or equal to 30). |
| 13 | Secret Masking | `print(str(settings.database.url))` or `logging.info(settings.database.url)` | Outputs `**********` and never the plain connection string or database password. |
| 14 | Model Immutability | `settings.app_name = "Hacked"` at runtime | Raises `ValidationError` / `TypeError` stating `AppSettings is frozen and does not allow attribute assignment`. |
| 15 | Missing Env File | `.env` file does not exist on disk | Pydantic falls back seamlessly to OS environment variables without error. |
| 16 | Missing Mandatory Var | `APP_SECRET_KEY` omitted from both `.env` and OS environment | Pydantic raises `ValidationError` stating `security.app_secret_key: Field required`. |
| 17 | Telemetry Redaction | Log payload containing `{"password": "secret_pass", "phone": "+254712345678"}` | Redacted to `{"password": "***REDACTED***", "phone": "+254712345678_REDACTED"}`. |
| 18 | Circular Reference | Dictionary containing self-referencing circular structure logged | Sensitive data redactor catches recursion and outputs `"<unserializable object redacted>"` without stack overflow. |
| 19 | Windows Libpq DLL | Running on Windows 10/11 with PostgreSQL 16/17/18 installed | Automatically locates and registers PostgreSQL bin directory via `os.add_dll_directory` for psycopg C-extension. |
| 20 | Test Isolation | Running `pytest` under `APP_ENV=testing` | Injects `fakeredis://`, mock storage, mock email/SMS, in-memory/ephemeral PostgreSQL test DB, zero network dependencies. |

---

## 10. Traceability & Source Citation Index

- **Deliverable 7 (Configuration Management & Environment Matrix):** `docs/specifications/wave1_group_a/configuration_and_environment_matrix.md` (Lines 1–574)
- **Shared Contract 8 (`contracts.config.access.v1`):** `docs/specifications/wave1_group_a/shared_contract_catalogue.md` (Lines 1199–1356)
- **Architecture Decision Record ADR-07:** `docs/specifications/wave1_group_a/risk_and_decision_register.md` (Lines 527–546)
- **Acceptance Criteria AC-R3-01 to AC-R3-08:** `docs/specifications/wave1_group_a/be_ws01_acceptance_criteria.md` (Lines 124–135)
- **Acceptance Criteria AC-R5-06, AC-R5-07:** `docs/specifications/wave1_group_a/be_ws01_acceptance_criteria.md` (Lines 233–234)
- **Work Package WP-06 (Tasks TSK-WP06-01 to TSK-WP06-03):** `docs/specifications/wave1_group_a/implementation_task_breakdown.md` (Lines 439–507)
- **Perimeter Defense & Redaction Specifications:** `docs/specifications/wave1_group_a/security_foundation_specification.md` (Lines 128–158, 667–749)
- **Dependency Register DEP-A08:** `docs/qa/13_group_a_f_test_dependency_register.md` (Line 65)
- **Database Configuration Module:** `database/src/psychhub_db/core/config.py` (Lines 38–185)
