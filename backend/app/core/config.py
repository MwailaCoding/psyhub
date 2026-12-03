"""
PsychHub Strongly-Typed Hierarchical Configuration & Environment Validation.

Contract: contracts.config.access.v1 (Contract 8 / B1-CON-08)
Governing Specification: Deliverable 7 (BE-WS01 / BE-WS13 Foundation)

Provides:
- Strongly-typed Pydantic Settings v2 configuration models.
- Environment separation (development, testing, staging, production).
- Strict fail-closed security guardrails and startup validation.
- Complete secrets masking using SecretStr.
- Safe diagnostic reporting without secret exposure.
- ConfigurationProviderProtocol compliance and singleton dependency injection.
- Module-level settings proxy for cross-module compatibility.
"""

from __future__ import annotations

from enum import Enum
from functools import lru_cache
import os
import re
from typing import Any, Dict, List, Optional, Protocol, Set, runtime_checkable

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    ValidationError,
    field_validator,
    model_validator,
)
from pydantic_settings import (
    BaseSettings,
    SettingsConfigDict,
)

from backend.app.core.exceptions import ConfigurationError

# Blacklist of insecure / default placeholder secrets prohibited in staging and production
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
    "your-cloudflare-account-id",
    "your-r2-access-key-id",
    "your-r2-secret-access-key",
    "your-mpesa-consumer-key",
    "your-mpesa-consumer-secret",
    "your-mpesa-online-passkey",
    "your-webhook-signature-secret",
    "your-brevo-api-key",
    "your-brevo-webhook-secret",
    "your-africastalking-api-key",
    "secure_password",
    "app_dev_secret_2026",
}


class AppEnvironment(str, Enum):
    """Permissible execution environments for PsychHub platform."""

    DEVELOPMENT = "development"
    TESTING = "testing"
    STAGING = "staging"
    PRODUCTION = "production"


# Contract 8 Compatibility Alias
AppEnvironmentEnum = AppEnvironment


class ServerConfig(BaseModel):
    """HTTP server binding configuration."""

    model_config = ConfigDict(frozen=True)

    host: str = Field(default="0.0.0.0", description="Network host interface to bind")
    port: int = Field(default=8000, ge=1024, le=65535, description="Port number to bind (1024-65535)")


def _default_db_url() -> SecretStr:
    env = os.getenv("APP_ENV", "development").lower()
    if env in ("production", "staging"):
        return SecretStr("")
    if env == "testing":
        return SecretStr("postgresql+psycopg://psychhub_app:app_dev_secret_2026@localhost:5432/psychhub_test")
    return SecretStr("postgresql+psycopg://psychhub_app:app_dev_secret_2026@localhost:5432/psychhub_dev")


def _default_secret_key() -> SecretStr:
    env = os.getenv("APP_ENV", "development").lower()
    if env in ("production", "staging"):
        return SecretStr("")
    return SecretStr("dev_secret_key_psychhub_minimum_32_characters_long_for_dev_only")


def _default_redis_url() -> SecretStr:
    env = os.getenv("APP_ENV", "development").lower()
    if env in ("production", "staging"):
        return SecretStr("")
    return SecretStr("redis://localhost:6379/0")


class DatabaseConfig(BaseModel):
    """PostgreSQL database connectivity and connection pool parameters."""

    model_config = ConfigDict(frozen=True)

    url: SecretStr = Field(
        default_factory=_default_db_url,
        description="PostgreSQL connection URI with credentials (e.g. postgresql+psycopg://...)",
    )
    pool_size: int = Field(default=20, ge=1, le=100, description="SQLAlchemy connection pool size")
    max_overflow: int = Field(default=20, ge=0, le=100, description="Max overflow connections")
    pool_timeout: float = Field(default=30.0, ge=5.0, le=120.0, description="Connection timeout in seconds")
    pool_recycle: int = Field(default=1800, ge=300, le=7200, description="Connection recycling interval (sec)")
    pool_pre_ping: bool = Field(default=True, description="Enable connection pre-ping health check")
    echo: bool = Field(default=False, description="Enable SQL query echo logging")

    @field_validator("url")
    @classmethod
    def validate_database_url_scheme(cls, v: SecretStr) -> SecretStr:
        raw_url = v.get_secret_value().strip()
        if not raw_url:
            return v  # Will be caught by fail-closed checks in staging/production
        valid_prefixes = (
            "postgresql://",
            "postgresql+psycopg://",
            "postgresql+psycopg_async://",
            "sqlite://",
            "sqlite+aiosqlite://",
        )
        if not any(raw_url.startswith(prefix) for prefix in valid_prefixes):
            raise ValueError(
                "DATABASE_URL scheme must be PostgreSQL (e.g. postgresql+psycopg://) or SQLite."
            )
        return v


class SecurityConfig(BaseModel):
    """Cryptographic secrets, session cookies, CORS whitelist, and rate limits."""

    model_config = ConfigDict(frozen=True)

    app_secret_key: SecretStr = Field(
        default_factory=_default_secret_key,
        description="Master cryptographic secret key (min 32 chars in production)",
    )
    allowed_hosts: List[str] = Field(
        default_factory=lambda: ["localhost", "127.0.0.1"],
        description="Allowed host headers for HTTP requests",
    )
    session_cookie_name: str = Field(default="psychhub_session", description="Session cookie name")
    session_duration_days: int = Field(default=7, ge=1, le=30, description="Absolute session lifetime in days")
    session_cookie_secure: bool = Field(
        default=True,
        description="Enforce HTTPS-only transmission for session cookies",
    )
    session_cookie_httponly: bool = Field(
        default=True,
        description="Enforce HttpOnly flag on session cookies",
    )
    session_cookie_samesite: str = Field(
        default="lax",
        description="SameSite cookie policy: 'lax' or 'strict'",
    )
    cors_origins: List[str] = Field(
        default_factory=lambda: ["http://localhost:3000"],
        description="Allowed CORS origin URIs",
    )
    frontend_url: str = Field(
        default="http://localhost:3000",
        description="Base frontend application URL",
    )
    rate_limit_login_per_minute: int = Field(
        default=10,
        ge=1,
        le=60,
        description="Login endpoint rate limit per client IP per minute",
    )
    max_request_body_bytes: int = Field(
        default=10_485_760,
        ge=1_048_576,
        description="Maximum permissible request body payload (bytes)",
    )

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, v: Any) -> List[str]:
        if isinstance(v, str):
            origins = [origin.strip() for origin in v.split(",") if origin.strip()]
            return origins
        if isinstance(v, list):
            return [str(origin).strip() for origin in v]
        return ["http://localhost:3000"]

    @field_validator("session_cookie_samesite")
    @classmethod
    def validate_samesite(cls, v: str) -> str:
        cleaned = v.strip().lower()
        if cleaned not in ("lax", "strict", "none"):
            raise ValueError("session_cookie_samesite must be 'lax', 'strict', or 'none'.")
        return cleaned

    @property
    def allowed_cors_origins(self) -> List[str]:
        return self.cors_origins


class StorageConfig(BaseModel):
    """Cloudflare R2 object storage and presigned URL configuration."""

    model_config = ConfigDict(frozen=True)

    provider: str = Field(
        default="r2",
        description="Storage backend: 'r2', 'local', or 'memory'",
    )
    storage_local_root: str = Field(
        default="uploads",
        description="Local directory for non-R2 development file uploads",
    )
    r2_account_id: str = Field(default="", description="Cloudflare Account ID")
    r2_access_key_id: str = Field(default="", description="Cloudflare R2 Access Key ID")
    r2_secret_access_key: SecretStr = Field(
        default=SecretStr(""),
        description="Cloudflare R2 Secret Access Key",
    )
    r2_bucket_name: str = Field(default="", description="Target R2 bucket name")
    r2_public_url: Optional[str] = Field(
        default=None,
        description="Public base URL for authorized CDN asset resolution",
    )
    upload_url_ttl_seconds: int = Field(
        default=900,
        ge=60,
        le=3600,
        description="Presigned PUT upload URL expiration in seconds",
    )
    download_url_ttl_seconds: int = Field(
        default=900,
        ge=60,
        le=86400,
        description="Presigned GET download URL expiration in seconds",
    )

    # Contract 8 Property Aliases
    @property
    def account_id(self) -> str:
        return self.r2_account_id

    @property
    def access_key_id(self) -> str:
        return self.r2_access_key_id

    @property
    def secret_access_key(self) -> SecretStr:
        return self.r2_secret_access_key

    @property
    def bucket_name(self) -> str:
        return self.r2_bucket_name

    @property
    def public_url(self) -> Optional[str]:
        return self.r2_public_url


class WorkerConfig(BaseModel):
    """Asynchronous worker (ARQ) and Redis broker configuration."""

    model_config = ConfigDict(frozen=True)

    redis_url: SecretStr = Field(
        default_factory=_default_redis_url,
        description="Redis connection URL for queue broker and rate limiting",
    )
    default_queue: str = Field(
        default="psychhub_jobs",
        description="Default ARQ queue identifier",
    )
    max_concurrent_jobs: int = Field(
        default=20,
        ge=1,
        le=100,
        description="Maximum concurrent jobs per worker process",
    )

    # Contract 8 Property Alias
    @property
    def default_queue_name(self) -> str:
        return self.default_queue


class MpesaConfig(BaseModel):
    """Safaricom Daraja M-Pesa integration parameters."""

    model_config = ConfigDict(frozen=True)

    environment: str = Field(
        default="sandbox",
        description="M-Pesa environment: 'sandbox' or 'production'",
    )
    consumer_key: SecretStr = Field(default=SecretStr(""), description="Daraja Consumer Key")
    consumer_secret: SecretStr = Field(default=SecretStr(""), description="Daraja Consumer Secret")
    passkey: SecretStr = Field(default=SecretStr(""), description="Daraja Online Passkey")
    shortcode: str = Field(default="174379", description="Paybill or Till Shortcode")
    callback_url: str = Field(
        default="https://api.psychhub.ke/api/v1/payments/mpesa/callback",
        description="Public HTTPS endpoint receiving Daraja callback notifications",
    )
    webhook_secret: Optional[SecretStr] = Field(
        default=None,
        description="Secret key verifying incoming Daraja webhook authenticity",
    )


class EmailConfig(BaseModel):
    """Transactional email notification parameters (Brevo)."""

    model_config = ConfigDict(frozen=True)

    provider: str = Field(default="brevo", description="Provider: 'brevo', 'console', or 'mock'")
    from_address: str = Field(default="notifications@psychhub.ke", description="Sender email address")
    from_name: str = Field(default="PsychHub Africa", description="Sender display name")
    brevo_api_key: Optional[SecretStr] = Field(default=None, description="Brevo API authentication key")
    brevo_sender_email: Optional[str] = Field(default="notifications@psychhub.ke")
    brevo_sender_name: Optional[str] = Field(default="PsychHub Africa")
    brevo_webhook_secret: Optional[SecretStr] = Field(default=None)


class SmsConfig(BaseModel):
    """SMS delivery parameters (Africa's Talking)."""

    model_config = ConfigDict(frozen=True)

    provider: str = Field(default="console", description="Provider: 'africastalking', 'console', or 'mock'")
    africastalking_username: str = Field(default="sandbox", description="Africa's Talking username")
    africastalking_api_key: Optional[SecretStr] = Field(default=None, description="Africa's Talking API key")
    africastalking_from: str = Field(default="PSYCHHUB", description="Alphanumeric sender ID")


class TelehealthConfig(BaseModel):
    """Jitsi live teleconsultation JWT signing and room configuration."""

    model_config = ConfigDict(frozen=True)

    jitsi_domain: str = Field(default="meet.psychhub.co.ke")
    jitsi_issuer: str = Field(default="psychhub-api-auth")
    jitsi_audience: str = Field(default="psychhub-jitsi-cluster")
    jitsi_jwt_secret: SecretStr = Field(
        default=SecretStr("psychhub-dev-telehealth-jwt-secret-key-32chars"),
        description="HS256 secret shared with Jitsi Meet deployment",
    )
    token_validity_seconds: int = Field(default=5400, ge=300, le=14400)


class LoggingConfig(BaseModel):
    """Observability, telemetry, and structured logging configuration."""

    model_config = ConfigDict(frozen=True)

    level: str = Field(default="INFO", description="Log level: DEBUG, INFO, WARNING, ERROR, CRITICAL")
    format: str = Field(default="json", description="Log format: 'json' or 'console'")
    sentry_dsn: Optional[SecretStr] = Field(default=None, description="Optional Sentry DSN")
    admin_alert_emails: List[str] = Field(
        default_factory=lambda: ["alerts@psychhub.ke"],
        description="Administrative contact emails for operational alerts",
    )

    @field_validator("level")
    @classmethod
    def validate_log_level(cls, v: str) -> str:
        cleaned = v.strip().upper()
        if cleaned not in ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"):
            raise ValueError(f"Invalid log level: '{v}'. Must be DEBUG, INFO, WARNING, ERROR, or CRITICAL.")
        return cleaned

    @field_validator("format")
    @classmethod
    def validate_log_format(cls, v: str) -> str:
        cleaned = v.strip().lower()
        if cleaned not in ("json", "console"):
            raise ValueError(f"Invalid log format: '{v}'. Must be 'json' or 'console'.")
        return cleaned


class AppSettings(BaseSettings):
    """
    Authoritative master application settings container.
    Parses environment variables from OS and .env file, populating typed subsystem models.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_nested_delimiter="__",
        extra="ignore",
        frozen=True,
    )

    # Core Application Attributes
    app_name: str = Field(default="PsychHub API", description="Application service name")
    app_version: str = Field(default="1.0.0", description="Application semantic version")
    api_v1_prefix: str = Field(default="/api/v1", description="Base REST API prefix")
    shutdown_drain_seconds: float = Field(default=0.1, ge=0.0, le=30.0)
    app_env: AppEnvironment = Field(
        default=AppEnvironment.DEVELOPMENT,
        description="Execution tier: development, testing, staging, production",
    )
    app_debug: bool = Field(
        default=False,
        description="Global debug mode. Strictly prohibited in staging/production.",
    )

    @property
    def environment(self) -> AppEnvironment:
        return self.app_env

    # Subsystem Slices
    server: ServerConfig = Field(default_factory=ServerConfig)
    database: DatabaseConfig = Field(default_factory=DatabaseConfig)
    security: SecurityConfig = Field(default_factory=SecurityConfig)
    storage: StorageConfig = Field(default_factory=StorageConfig)
    worker: WorkerConfig = Field(default_factory=WorkerConfig)
    mpesa: MpesaConfig = Field(default_factory=MpesaConfig)
    email: EmailConfig = Field(default_factory=EmailConfig)
    sms: SmsConfig = Field(default_factory=SmsConfig)
    telehealth: TelehealthConfig = Field(default_factory=TelehealthConfig)
    logging: LoggingConfig = Field(default_factory=LoggingConfig)

    @model_validator(mode="before")
    @classmethod
    def pre_assemble_flat_env_vars(cls, data: Any) -> Any:
        """
        Map canonical flat environment variables (e.g. DATABASE_URL, APP_SECRET_KEY, REDIS_URL)
        into their respective nested subsystem dictionaries if not already explicitly supplied.
        """
        if not isinstance(data, dict):
            return data

        env = os.environ

        def _get_val(flat_key: str, fallback_key: Optional[str] = None) -> Optional[str]:
            val = data.get(flat_key)
            if val is not None:
                return str(val)
            val = env.get(flat_key)
            if val is not None:
                return val
            if fallback_key:
                val = data.get(fallback_key)
                if val is not None:
                    return str(val)
                return env.get(fallback_key)
            return None

        # Top-level variables
        app_env_val = _get_val("APP_ENV")
        if app_env_val:
            data.setdefault("app_env", app_env_val)
        app_debug_val = _get_val("APP_DEBUG")
        if app_debug_val is not None:
            data.setdefault("app_debug", str(app_debug_val).lower() in ("true", "1", "yes"))
        app_name_val = _get_val("APP_NAME")
        if app_name_val:
            data.setdefault("app_name", app_name_val)

        # 1. Server Slice
        if "server" not in data or not isinstance(data.get("server"), dict):
            server_dict: Dict[str, Any] = dict(data.get("server")) if isinstance(data.get("server"), dict) else {}
            host = _get_val("HOST")
            if host:
                server_dict["host"] = host
            port = _get_val("PORT")
            if port:
                try:
                    server_dict["port"] = int(port)
                except ValueError:
                    server_dict["port"] = port
            if server_dict:
                data["server"] = server_dict

        # 2. Database Slice
        if "database" not in data or not isinstance(data.get("database"), dict):
            db_dict: Dict[str, Any] = dict(data.get("database")) if isinstance(data.get("database"), dict) else {}
            db_url = _get_val("DATABASE_URL", "PSYCHHUB_DB_URL")
            if db_url:
                db_dict["url"] = db_url
            pool_size = _get_val("DATABASE_POOL_SIZE", "PSYCHHUB_DB_POOL_SIZE")
            if pool_size:
                try:
                    db_dict["pool_size"] = int(pool_size)
                except ValueError:
                    db_dict["pool_size"] = pool_size
            max_overflow = _get_val("DATABASE_MAX_OVERFLOW", "PSYCHHUB_DB_MAX_OVERFLOW")
            if max_overflow:
                try:
                    db_dict["max_overflow"] = int(max_overflow)
                except ValueError:
                    db_dict["max_overflow"] = max_overflow
            pool_timeout = _get_val("DATABASE_POOL_TIMEOUT", "PSYCHHUB_DB_POOL_TIMEOUT")
            if pool_timeout:
                try:
                    db_dict["pool_timeout"] = float(pool_timeout)
                except ValueError:
                    db_dict["pool_timeout"] = pool_timeout
            pool_recycle = _get_val("DATABASE_POOL_RECYCLE", "PSYCHHUB_DB_POOL_RECYCLE")
            if pool_recycle:
                try:
                    db_dict["pool_recycle"] = int(pool_recycle)
                except ValueError:
                    db_dict["pool_recycle"] = pool_recycle
            echo = _get_val("DATABASE_ECHO", "PSYCHHUB_DB_ECHO")
            if echo is not None:
                db_dict["echo"] = str(echo).lower() in ("true", "1", "yes")
            if db_dict:
                data["database"] = db_dict

        # 3. Security Slice
        if "security" not in data or not isinstance(data.get("security"), dict):
            sec_dict: Dict[str, Any] = dict(data.get("security")) if isinstance(data.get("security"), dict) else {}
            secret_key = _get_val("APP_SECRET_KEY")
            if secret_key:
                sec_dict["app_secret_key"] = secret_key
            cookie_name = _get_val("SESSION_COOKIE_NAME")
            if cookie_name:
                sec_dict["session_cookie_name"] = cookie_name
            duration = _get_val("SESSION_DURATION_DAYS")
            if duration:
                try:
                    sec_dict["session_duration_days"] = int(duration)
                except ValueError:
                    sec_dict["session_duration_days"] = duration
            cookie_secure = _get_val("SESSION_COOKIE_SECURE")
            if cookie_secure is not None:
                sec_dict["session_cookie_secure"] = str(cookie_secure).lower() in ("true", "1", "yes")
            cookie_httponly = _get_val("SESSION_COOKIE_HTTPONLY")
            if cookie_httponly is not None:
                sec_dict["session_cookie_httponly"] = str(cookie_httponly).lower() in ("true", "1", "yes")
            cookie_samesite = _get_val("SESSION_COOKIE_SAMESITE")
            if cookie_samesite:
                sec_dict["session_cookie_samesite"] = cookie_samesite
            cors = _get_val("CORS_ORIGINS")
            if cors:
                sec_dict["cors_origins"] = cors
            frontend = _get_val("FRONTEND_URL")
            if frontend:
                sec_dict["frontend_url"] = frontend
            rate_limit = _get_val("RATE_LIMIT_LOGIN_PER_MINUTE")
            if rate_limit:
                try:
                    sec_dict["rate_limit_login_per_minute"] = int(rate_limit)
                except ValueError:
                    sec_dict["rate_limit_login_per_minute"] = rate_limit
            max_body = _get_val("MAX_REQUEST_BODY_BYTES")
            if max_body:
                try:
                    sec_dict["max_request_body_bytes"] = int(max_body)
                except ValueError:
                    sec_dict["max_request_body_bytes"] = max_body
            if sec_dict:
                data["security"] = sec_dict

        # 4. Storage Slice
        if "storage" not in data or not isinstance(data.get("storage"), dict):
            stor_dict: Dict[str, Any] = dict(data.get("storage")) if isinstance(data.get("storage"), dict) else {}
            provider = _get_val("STORAGE_PROVIDER")
            if provider:
                stor_dict["provider"] = provider
            local_root = _get_val("STORAGE_LOCAL_ROOT")
            if local_root:
                stor_dict["storage_local_root"] = local_root
            r2_acc = _get_val("R2_ACCOUNT_ID")
            if r2_acc:
                stor_dict["r2_account_id"] = r2_acc
            r2_key = _get_val("R2_ACCESS_KEY_ID")
            if r2_key:
                stor_dict["r2_access_key_id"] = r2_key
            r2_sec = _get_val("R2_SECRET_ACCESS_KEY")
            if r2_sec:
                stor_dict["r2_secret_access_key"] = r2_sec
            r2_bucket = _get_val("R2_BUCKET_NAME")
            if r2_bucket:
                stor_dict["r2_bucket_name"] = r2_bucket
            r2_url = _get_val("R2_PUBLIC_URL")
            if r2_url:
                stor_dict["r2_public_url"] = r2_url
            if stor_dict:
                data["storage"] = stor_dict

        # 5. Worker Slice
        if "worker" not in data or not isinstance(data.get("worker"), dict):
            worker_dict: Dict[str, Any] = dict(data.get("worker")) if isinstance(data.get("worker"), dict) else {}
            redis = _get_val("REDIS_URL")
            if redis:
                worker_dict["redis_url"] = redis
            queue = _get_val("WORKER_DEFAULT_QUEUE")
            if queue:
                worker_dict["default_queue"] = queue
            concurrency = _get_val("WORKER_MAX_CONCURRENT_JOBS")
            if concurrency:
                try:
                    worker_dict["max_concurrent_jobs"] = int(concurrency)
                except ValueError:
                    worker_dict["max_concurrent_jobs"] = concurrency
            if worker_dict:
                data["worker"] = worker_dict

        # 6. M-Pesa Slice
        if "mpesa" not in data or not isinstance(data.get("mpesa"), dict):
            mpesa_dict: Dict[str, Any] = dict(data.get("mpesa")) if isinstance(data.get("mpesa"), dict) else {}
            env_val = _get_val("MPESA_ENVIRONMENT")
            if env_val:
                mpesa_dict["environment"] = env_val
            c_key = _get_val("MPESA_CONSUMER_KEY")
            if c_key:
                mpesa_dict["consumer_key"] = c_key
            c_sec = _get_val("MPESA_CONSUMER_SECRET")
            if c_sec:
                mpesa_dict["consumer_secret"] = c_sec
            passkey = _get_val("MPESA_PASSKEY")
            if passkey:
                mpesa_dict["passkey"] = passkey
            shortcode = _get_val("MPESA_SHORTCODE")
            if shortcode:
                mpesa_dict["shortcode"] = shortcode
            cb_url = _get_val("MPESA_CALLBACK_URL")
            if cb_url:
                mpesa_dict["callback_url"] = cb_url
            wh_sec = _get_val("MPESA_WEBHOOK_SECRET")
            if wh_sec:
                mpesa_dict["webhook_secret"] = wh_sec
            if mpesa_dict:
                data["mpesa"] = mpesa_dict

        # 7. Email Slice
        if "email" not in data or not isinstance(data.get("email"), dict):
            email_dict: Dict[str, Any] = dict(data.get("email")) if isinstance(data.get("email"), dict) else {}
            em_provider = _get_val("EMAIL_PROVIDER")
            if em_provider:
                email_dict["provider"] = em_provider
            em_from = _get_val("EMAIL_FROM_ADDRESS")
            if em_from:
                email_dict["from_address"] = em_from
            em_name = _get_val("EMAIL_FROM_NAME")
            if em_name:
                email_dict["from_name"] = em_name
            br_key = _get_val("BREVO_API_KEY")
            if br_key:
                email_dict["brevo_api_key"] = br_key
            if email_dict:
                data["email"] = email_dict

        # 8. SMS Slice
        if "sms" not in data or not isinstance(data.get("sms"), dict):
            sms_dict: Dict[str, Any] = dict(data.get("sms")) if isinstance(data.get("sms"), dict) else {}
            sms_prov = _get_val("SMS_PROVIDER")
            if sms_prov:
                sms_dict["provider"] = sms_prov
            at_user = _get_val("AFRICASTALKING_USERNAME")
            if at_user:
                sms_dict["africastalking_username"] = at_user
            at_key = _get_val("AFRICASTALKING_API_KEY")
            if at_key:
                sms_dict["africastalking_api_key"] = at_key
            at_from = _get_val("AFRICASTALKING_FROM")
            if at_from:
                sms_dict["africastalking_from"] = at_from
            if sms_dict:
                data["sms"] = sms_dict

        # 9. Logging Slice
        if "logging" not in data or not isinstance(data.get("logging"), dict):
            log_dict: Dict[str, Any] = dict(data.get("logging")) if isinstance(data.get("logging"), dict) else {}
            l_level = _get_val("LOG_LEVEL")
            if l_level:
                log_dict["level"] = l_level
            l_format = _get_val("LOG_FORMAT")
            if l_format:
                log_dict["format"] = l_format
            sentry = _get_val("SENTRY_DSN")
            if sentry:
                log_dict["sentry_dsn"] = sentry
            if log_dict:
                data["logging"] = log_dict

        # 10. Telehealth / Jitsi Slice
        if "telehealth" not in data or not isinstance(data.get("telehealth"), dict):
            th_dict: Dict[str, Any] = dict(data.get("telehealth")) if isinstance(data.get("telehealth"), dict) else {}
            j_dom = _get_val("JITSI_DOMAIN")
            if j_dom:
                th_dict["jitsi_domain"] = j_dom
            j_iss = _get_val("JITSI_ISSUER")
            if j_iss:
                th_dict["jitsi_issuer"] = j_iss
            j_aud = _get_val("JITSI_AUDIENCE")
            if j_aud:
                th_dict["jitsi_audience"] = j_aud
            j_sec = _get_val("JITSI_JWT_SECRET")
            if j_sec:
                th_dict["jitsi_jwt_secret"] = j_sec
            if th_dict:
                data["telehealth"] = th_dict

        return data

    def __getattr__(self, name: str) -> Any:
        """Uppercase legacy/compatibility property accessor."""
        upper_aliases: Dict[str, Any] = {
            "SESSION_ABSOLUTE_TIMEOUT_DAYS": self.security.session_duration_days,
            "SESSION_IDLE_TIMEOUT_HOURS": 24,
            "R2_BUCKET_NAME": self.storage.r2_bucket_name,
            "R2_ACCESS_KEY_ID": self.storage.r2_access_key_id,
            "R2_SECRET_ACCESS_KEY": self.storage.r2_secret_access_key.get_secret_value(),
            "R2_ENDPOINT_URL": (
                self.storage.r2_public_url
                if self.storage.r2_public_url
                else f"https://{self.storage.r2_account_id}.r2.cloudflarestorage.com"
            ),
            "PRESIGNED_URL_EXPIRATION_SECONDS": self.storage.upload_url_ttl_seconds,
            "DATABASE_URL": self.database.url.get_secret_value(),
            "APP_SECRET_KEY": self.security.app_secret_key.get_secret_value(),
            "REDIS_URL": self.worker.redis_url.get_secret_value(),
            "APP_NAME": self.app_name,
            "PROJECT_NAME": self.app_name,
            "VERSION": "1.0.0",
            "API_V1_PREFIX": "/api/v1",
            "APP_ENV": self.app_env.value,
            "ENVIRONMENT": self.app_env.value,
            "APP_DEBUG": self.app_debug,
            "DEBUG": self.app_debug,
            "SESSION_COOKIE_NAME": "psychhub_session",
            "MAX_FAILED_LOGIN_ATTEMPTS": 5,
            "LOCKOUT_DURATION_MINUTES": 15,
            "MINIMUM_REGISTRATION_AGE": 13,
            "ADULT_AGE_THRESHOLD": 18,
            "CORS_ORIGINS": self.security.cors_origins,
        }
        if name in upper_aliases:
            return upper_aliases[name]
        raise AttributeError(f"'{type(self).__name__}' object has no attribute '{name}'")


class ValidatedAppSettings(AppSettings):
    """
    AppSettings extended with fail-fast startup integrity validation guardrails.
    Enforces strict security invariants across development, test, staging, and production tiers.
    """

    def __init__(self, **kwargs: Any) -> None:
        try:
            super().__init__(**kwargs)
        except ValidationError as err:
            # Check if an inner ConfigurationError was raised by our model_validator
            for e in err.errors():
                ctx = e.get("ctx", {})
                inner_err = ctx.get("error")
                if isinstance(inner_err, ConfigurationError):
                    raise inner_err from None

            missing_fields = []
            msg_parts = []
            for e in err.errors():
                loc = ".".join(str(p) for p in e.get("loc", []))
                if loc:
                    missing_fields.append(loc)
                raw_msg = e.get("msg", "")
                if "Value error, " in raw_msg:
                    raw_msg = raw_msg.replace("Value error, ", "").strip()
                msg_parts.append(raw_msg)

            primary_msg = msg_parts[0] if msg_parts else f"Configuration initialization failed: {len(missing_fields)} error(s)."
            raise ConfigurationError(
                primary_msg,
                invalid_fields=missing_fields,
                details={"errors": [{"loc": e.get("loc"), "msg": e.get("msg"), "type": e.get("type")} for e in err.errors()]},
            ) from None

    @model_validator(mode="after")
    def validate_environment_integrity(self) -> ValidatedAppSettings:
        """
        Enforce environmental security invariants and fail closed immediately.
        Never echo or expose secret values in raised exception messages.
        """
        is_production_like = self.app_env in (AppEnvironment.STAGING, AppEnvironment.PRODUCTION)
        is_strict_production = self.app_env == AppEnvironment.PRODUCTION

        if is_production_like:
            # 1. Enforce Debug is disabled
            if self.app_debug:
                raise ConfigurationError(
                    f"APP_DEBUG must be False in '{self.app_env.value}' environment.",
                    invalid_fields=["APP_DEBUG"],
                )

            # 2. Enforce Session Cookie Security
            if not self.security.session_cookie_secure:
                raise ConfigurationError(
                    f"SESSION_COOKIE_SECURE must be True in '{self.app_env.value}' (HTTPS mandatory).",
                    invalid_fields=["SESSION_COOKIE_SECURE"],
                )

            # 3. Check App Secret Key Blacklist & Strength
            secret_val = self.security.app_secret_key.get_secret_value().strip()
            if secret_val.lower() in INSECURE_SECRETS_BLACKLIST:
                raise ConfigurationError(
                    f"APP_SECRET_KEY contains a blacklisted placeholder value in '{self.app_env.value}'.",
                    invalid_fields=["APP_SECRET_KEY"],
                )
            if not secret_val or len(secret_val) < 32:
                raise ConfigurationError(
                    f"APP_SECRET_KEY must be at least 32 characters in '{self.app_env.value}'.",
                    invalid_fields=["APP_SECRET_KEY"],
                )

            # 4. Check CORS Restrictions
            for origin in self.security.cors_origins:
                clean_origin = origin.lower().strip()
                if clean_origin == "*" or "localhost" in clean_origin or "127.0.0.1" in clean_origin:
                    raise ConfigurationError(
                        f"Wildcard or localhost CORS origin '{origin}' is prohibited in '{self.app_env.value}'.",
                        invalid_fields=["CORS_ORIGINS"],
                    )

            # 5. Check Database URL
            db_url_val = self.database.url.get_secret_value().lower().strip()
            if not db_url_val:
                raise ConfigurationError(
                    f"DATABASE_URL is required and cannot be empty in '{self.app_env.value}'.",
                    invalid_fields=["DATABASE_URL"],
                )
            if "localhost" in db_url_val or "127.0.0.1" in db_url_val or "sqlite" in db_url_val:
                raise ConfigurationError(
                    f"Local database endpoints are prohibited in '{self.app_env.value}'.",
                    invalid_fields=["DATABASE_URL"],
                )

            # 6. Check Worker Redis URL
            redis_val = self.worker.redis_url.get_secret_value().strip()
            if not redis_val:
                raise ConfigurationError(
                    f"REDIS_URL is required and cannot be empty in '{self.app_env.value}'.",
                    invalid_fields=["REDIS_URL"],
                )

            # 7. Check Storage Provider and Credentials
            if is_strict_production:
                if self.storage.provider in ("local", "memory"):
                    raise ConfigurationError(
                        f"STORAGE_PROVIDER '{self.storage.provider}' is prohibited in production.",
                        invalid_fields=["STORAGE_PROVIDER"],
                    )

            if self.storage.provider == "r2":
                r2_sec = self.storage.r2_secret_access_key.get_secret_value().strip()
                if not r2_sec or r2_sec.lower() in INSECURE_SECRETS_BLACKLIST or len(r2_sec) < 16:
                    raise ConfigurationError(
                        f"R2_SECRET_ACCESS_KEY is invalid or uses an insecure placeholder in '{self.app_env.value}'.",
                        invalid_fields=["R2_SECRET_ACCESS_KEY"],
                    )

            # 8. Check M-Pesa Environment Alignment
            if is_strict_production:
                if self.mpesa.environment != "production":
                    raise ConfigurationError(
                        "MPESA_ENVIRONMENT must be 'production' when APP_ENV is 'production'.",
                        invalid_fields=["MPESA_ENVIRONMENT"],
                    )

        return self


@runtime_checkable
class ConfigurationProviderProtocol(Protocol):
    """
    Contract 8: Configuration Access Protocol (`contracts.config.access.v1`).
    Defines the public boundary interface for accessing typed configuration slices.
    """

    def get_settings(self) -> ValidatedAppSettings: ...
    def get_database_config(self) -> DatabaseConfig: ...
    def get_security_config(self) -> SecurityConfig: ...
    def get_storage_config(self) -> StorageConfig: ...
    def get_worker_config(self) -> WorkerConfig: ...
    def get_mpesa_config(self) -> MpesaConfig: ...
    def get_email_config(self) -> EmailConfig: ...
    def get_sms_config(self) -> SmsConfig: ...
    def get_logging_config(self) -> LoggingConfig: ...


class SettingsProvider(ConfigurationProviderProtocol):
    """Concrete implementation of ConfigurationProviderProtocol wrapping AppSettings."""

    def __init__(self, settings: Optional[ValidatedAppSettings] = None) -> None:
        self._settings = settings or get_settings()

    def get_settings(self) -> ValidatedAppSettings:
        return self._settings

    def get_database_config(self) -> DatabaseConfig:
        return self._settings.database

    def get_security_config(self) -> SecurityConfig:
        return self._settings.security

    def get_storage_config(self) -> StorageConfig:
        return self._settings.storage

    def get_worker_config(self) -> WorkerConfig:
        return self._settings.worker

    def get_mpesa_config(self) -> MpesaConfig:
        return self._settings.mpesa

    def get_email_config(self) -> EmailConfig:
        return self._settings.email

    def get_sms_config(self) -> SmsConfig:
        return self._settings.sms

    def get_logging_config(self) -> LoggingConfig:
        return self._settings.logging


@lru_cache(maxsize=1)
def get_settings() -> ValidatedAppSettings:
    """
    Return cached singleton instance of validated AppSettings.
    Catches validation errors and translates them safely into ConfigurationError,
    ensuring secret values are never exposed in exception outputs.
    """
    try:
        return ValidatedAppSettings()
    except ValidationError as err:
        missing_fields = []
        for e in err.errors():
            loc = ".".join(str(p) for p in e.get("loc", []))
            missing_fields.append(loc)
        raise ConfigurationError(
            f"Configuration initialization failed: {len(missing_fields)} validation error(s).",
            invalid_fields=missing_fields,
            details={"errors": [{"loc": e.get("loc"), "msg": e.get("msg"), "type": e.get("type")} for e in err.errors()]},
        ) from None


def clear_settings_cache() -> None:
    """Clear cached settings singleton (useful for isolated unit tests)."""
    get_settings.cache_clear()


class SettingsProxy:
    """Lazy proxy allowing module-level 'settings' import while retaining get_settings() lifecycle."""

    def __getattr__(self, name: str) -> Any:
        return getattr(get_settings(), name)

    def __repr__(self) -> str:
        return repr(get_settings())


# Module-level settings singleton proxy for direct imports: `from app.core.config import settings`
settings = SettingsProxy()

# Canonical type alias
Settings = AppSettings

__all__ = [
    "AppEnvironment",
    "AppEnvironmentEnum",
    "ServerConfig",
    "DatabaseConfig",
    "SecurityConfig",
    "StorageConfig",
    "WorkerConfig",
    "MpesaConfig",
    "EmailConfig",
    "SmsConfig",
    "LoggingConfig",
    "AppSettings",
    "Settings",
    "ValidatedAppSettings",
    "ConfigurationProviderProtocol",
    "SettingsProvider",
    "get_settings",
    "clear_settings_cache",
    "SettingsProxy",
    "settings",
]
