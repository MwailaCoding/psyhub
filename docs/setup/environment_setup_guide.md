# PsychHub Backend Environment Setup & Configuration Guide

**Owner:** Specialist Agent A04 (Configuration, Secrets & Environment Validation)  
**Reporting Lead:** Agent A00 (Foundation Group Lead)  
**Contract Reference:** `contracts.config.access.v1` (Contract 8 / `B1-CON-08`)  
**Governing Specification:** Deliverable 7 (`docs/specifications/wave1_group_a/configuration_and_environment_matrix.md`)

---

## 1. Overview

The PsychHub backend implements a strictly typed, immutable, hierarchical configuration system built on **Pydantic Settings v2** (`backend/app/core/config.py`). Application configuration is treated as a validated domain model:
- Configuration is ingested from OS environment variables and `.env` files.
- All values are type-coerced and validated against range and format rules at startup.
- Sensitive secrets (passwords, API keys, cryptographic keys, database URLs) are encapsulated in `pydantic.SecretStr` to prevent accidental exposure in logs, stack traces, or exception messages.
- The configuration container is locked with `frozen=True` to guarantee runtime immutability.

---

## 2. Quickstart: Local Environment Setup

1. **Copy the canonical template**:
   ```powershell
   Copy-Item -Path ".env.example" -Destination ".env"
   ```
   *(Never commit `.env` to version control. `.gitignore` explicitly blocks `.env` and `.env.*` files.)*

2. **Configure local credentials**:
   Update `.env` with your local PostgreSQL 18 and Redis connection parameters:
   ```ini
   APP_ENV=development
   APP_DEBUG=true
   APP_SECRET_KEY=dev_local_secret_key_minimum_32_characters_long_2026
   DATABASE_URL=postgresql+psycopg://psychhub_app:app_dev_secret_2026@localhost:5432/psychhub_dev
   REDIS_URL=redis://localhost:6379/0
   ```

3. **Verify configuration integrity**:
   ```powershell
   & "database\venv\Scripts\python.exe" -c "from backend.app.core.config import get_settings; print(get_settings().app_env)"
   ```

---

## 3. Multi-Environment Operational Matrix

PsychHub separates execution behavior into four explicit environments controlled via `APP_ENV`:

| Parameter | `development` | `testing` | `staging` | `production` |
|---|---|---|---|---|
| `APP_DEBUG` | `true` / `false` | `false` | **`false` (Enforced)** | **`false` (Enforced)** |
| `SESSION_COOKIE_SECURE` | `false` | `true` | **`true` (Enforced)** | **`true` (Enforced)** |
| `SESSION_COOKIE_SAMESITE` | `lax` | `lax` | `strict` / `lax` | `strict` / `lax` |
| `CORS_ORIGINS` | `localhost` allowed | `localhost` allowed | **No `*` or `localhost`** | **No `*` or `localhost`** |
| `DATABASE_URL` | Local Postgres | Test Postgres / SQLite | **Remote TLS Postgres** | **Remote TLS Postgres** |
| `STORAGE_PROVIDER` | `local` / `r2` | `memory` / `local` | `r2` | **`r2` (Enforced)** |
| `MPESA_ENVIRONMENT` | `sandbox` | `sandbox` | `sandbox` | **`production` (Enforced)** |
| `LOG_FORMAT` | `console` / `json` | `console` | `json` | `json` |

---

## 4. Fail-Closed Security Guardrails

When `APP_ENV` is set to `staging` or `production`, `ValidatedAppSettings` executes strict fail-closed validation during startup. If any invariant fails, initialization aborts immediately with a `ConfigurationError`:

1. **Debug Mode Disabled**: `APP_DEBUG=true` is rejected.
2. **HTTPS Session Cookies**: `SESSION_COOKIE_SECURE=false` is rejected.
3. **Secret Key Strength & Blacklist**: `APP_SECRET_KEY` must be at least 32 characters and must not match any known placeholder in `INSECURE_SECRETS_BLACKLIST` (e.g., `butterme`, `changeme`, `secret`, `password`, `replace-with-at-least-32-chars-random-secret-key-in-production`).
4. **CORS Origin Isolation**: Wildcard (`*`), `localhost`, and `127.0.0.1` origins are rejected.
5. **Database Isolation**: Localhost (`localhost`, `127.0.0.1`) and `sqlite` URLs are rejected.
6. **Production Storage**: In `production`, `STORAGE_PROVIDER` cannot be `local` or `memory`, and `R2_SECRET_ACCESS_KEY` must be at least 16 characters and not a placeholder.
7. **M-Pesa Production Parity**: In `production`, `MPESA_ENVIRONMENT` must be `production`.

---

## 5. Secrets Protection & Zero-Leakage Error Handling

- **`SecretStr` Encapsulation**: All secret fields (`database.url`, `security.app_secret_key`, `storage.r2_secret_access_key`, `worker.redis_url`, `mpesa.consumer_key`, `mpesa.consumer_secret`, `mpesa.passkey`, `mpesa.webhook_secret`, `email.brevo_api_key`, `sms.africastalking_api_key`, `logging.sentry_dsn`) are typed as `pydantic.SecretStr`.
- **Log & Repr Masking**: Printing or logging any configuration object outputs `SecretStr('**********')`.
- **Sanitized Exceptions**: `ConfigurationError` reports the invalid field names and policy violation reason without echoing the rejected secret value.

---

## 6. Dependency Injection & Cross-Group Interface (`B1-CON-08`)

Domain modules in Groups B, C, D, E, and F consume configuration through FastAPI dependency injection or the `ConfigurationProviderProtocol`:

```python
from fastapi import Depends
from backend.app.core.config import (
    ValidatedAppSettings,
    SettingsProvider,
    get_settings,
)

# 1. Direct Singleton Dependency
def my_endpoint(settings: ValidatedAppSettings = Depends(get_settings)):
    cookie_name = settings.security.session_cookie_name

# 2. Protocol Provider Access
provider = SettingsProvider()
db_cfg = provider.get_database_config()
sec_cfg = provider.get_security_config()
storage_cfg = provider.get_storage_config()
worker_cfg = provider.get_worker_config()
```
