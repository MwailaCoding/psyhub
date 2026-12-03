"""
Unit tests for PsychHub strongly-typed configuration and environment validation.
Verifies:
- Required settings and optional settings
- Secrets masking (SecretStr)
- Multi-environment separation and invariants (dev, test, staging, prod)
- Fail-closed security guardrails and blacklist validation
- Type validation and range constraints
- Safe exception formatting without secret exposure
- Canonical .env.example parseability
- ConfigurationProviderProtocol compliance
"""

import copy
import os
import pytest
from pydantic import SecretStr, ValidationError

from backend.app.core.config import (
    AppEnvironment,
    AppEnvironmentEnum,
    AppSettings,
    ConfigurationError,
    ConfigurationProviderProtocol,
    DatabaseConfig,
    LoggingConfig,
    MpesaConfig,
    SecurityConfig,
    ServerConfig,
    SettingsProvider,
    StorageConfig,
    ValidatedAppSettings,
    WorkerConfig,
    clear_settings_cache,
    get_settings,
    settings,
)


class TestTypedAppSettings:
    """Test strongly-typed settings structure, types, and defaults."""

    def test_valid_development_settings(self, valid_dev_config):
        app_settings = ValidatedAppSettings(**valid_dev_config)
        assert app_settings.app_name == "PsychHub Dev API"
        assert app_settings.app_env == AppEnvironment.DEVELOPMENT
        assert app_settings.app_debug is True
        assert app_settings.server.port == 8000
        assert app_settings.server.host == "127.0.0.1"
        assert isinstance(app_settings.database, DatabaseConfig)
        assert isinstance(app_settings.security, SecurityConfig)
        assert isinstance(app_settings.storage, StorageConfig)
        assert isinstance(app_settings.worker, WorkerConfig)
        assert isinstance(app_settings.mpesa, MpesaConfig)
        assert isinstance(app_settings.logging, LoggingConfig)

    def test_valid_production_settings(self, valid_prod_config):
        app_settings = ValidatedAppSettings(**valid_prod_config)
        assert app_settings.app_env == AppEnvironment.PRODUCTION
        assert app_settings.app_debug is False
        assert app_settings.security.session_cookie_secure is True
        assert app_settings.storage.provider == "r2"
        assert app_settings.mpesa.environment == "production"

    def test_secrets_masking_in_repr_and_str(self, valid_dev_config):
        app_settings = ValidatedAppSettings(**valid_dev_config)
        
        # Database URL masking
        raw_db_repr = repr(app_settings.database.url)
        assert "dev_secret" not in raw_db_repr
        assert "**********" in raw_db_repr
        assert "dev_secret" not in str(app_settings.database.url)

        # App secret key masking
        raw_sec_repr = repr(app_settings.security.app_secret_key)
        assert "minimum_32_characters" not in raw_sec_repr
        assert "**********" in raw_sec_repr

        # Redis URL masking
        raw_redis_repr = repr(app_settings.worker.redis_url)
        assert "**********" in raw_redis_repr

    def test_immutability_frozen(self, valid_dev_config):
        app_settings = ValidatedAppSettings(**valid_dev_config)
        with pytest.raises((ValidationError, TypeError)):
            app_settings.app_name = "Mutated PsychHub"
        with pytest.raises((ValidationError, TypeError)):
            app_settings.server.port = 9000

    def test_singleton_get_settings_cache(self, valid_dev_config, monkeypatch):
        # Set dev environment variables
        monkeypatch.setenv("APP_ENV", "development")
        monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://user:pass@localhost:5432/db")
        monkeypatch.setenv("APP_SECRET_KEY", "dev_secret_key_psychhub_minimum_32_characters_long")
        monkeypatch.setenv("REDIS_URL", "redis://localhost:6379/0")

        s1 = get_settings()
        s2 = get_settings()
        assert s1 is s2

        clear_settings_cache()
        s3 = get_settings()
        assert s3 is not s1

    def test_settings_proxy_and_aliases(self, valid_dev_config, monkeypatch):
        monkeypatch.setenv("APP_ENV", "development")
        monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://user:pass@localhost:5432/db")
        monkeypatch.setenv("APP_SECRET_KEY", "dev_secret_key_psychhub_minimum_32_characters_long")
        monkeypatch.setenv("REDIS_URL", "redis://localhost:6379/0")
        monkeypatch.setenv("R2_BUCKET_NAME", "test-bucket")

        assert settings.app_name == "PsychHub API"
        assert settings.SESSION_ABSOLUTE_TIMEOUT_DAYS == 7
        assert settings.SESSION_IDLE_TIMEOUT_HOURS == 24
        assert settings.R2_BUCKET_NAME == "test-bucket"
        assert settings.DATABASE_URL == "postgresql+psycopg://user:pass@localhost:5432/db"
        assert settings.APP_SECRET_KEY == "dev_secret_key_psychhub_minimum_32_characters_long"

    def test_storage_and_worker_contract_aliases(self, valid_prod_config):
        app_settings = ValidatedAppSettings(**valid_prod_config)
        # Contract 8 property compatibility
        assert app_settings.storage.bucket_name == app_settings.storage.r2_bucket_name
        assert app_settings.storage.account_id == app_settings.storage.r2_account_id
        assert app_settings.storage.access_key_id == app_settings.storage.r2_access_key_id
        assert app_settings.storage.secret_access_key == app_settings.storage.r2_secret_access_key
        assert app_settings.worker.default_queue_name == app_settings.worker.default_queue


class TestSecurityGuardrailsAndFailClosed:
    """Test fail-closed security invariants across production and staging tiers."""

    def test_production_fails_closed_when_debug_enabled(self, valid_prod_config):
        cfg = copy.deepcopy(valid_prod_config)
        cfg["app_debug"] = True
        with pytest.raises(ConfigurationError) as exc_info:
            ValidatedAppSettings(**cfg)
        assert "APP_DEBUG must be False" in str(exc_info.value)
        assert "APP_DEBUG" in exc_info.value.invalid_fields

    def test_staging_fails_closed_when_debug_enabled(self, valid_prod_config):
        cfg = copy.deepcopy(valid_prod_config)
        cfg["app_env"] = AppEnvironment.STAGING
        cfg["app_debug"] = True
        with pytest.raises(ConfigurationError) as exc_info:
            ValidatedAppSettings(**cfg)
        assert "APP_DEBUG must be False in 'staging'" in str(exc_info.value)

    def test_production_fails_closed_when_cookie_insecure(self, valid_prod_config):
        cfg = copy.deepcopy(valid_prod_config)
        cfg["security"]["session_cookie_secure"] = False
        with pytest.raises(ConfigurationError) as exc_info:
            ValidatedAppSettings(**cfg)
        assert "SESSION_COOKIE_SECURE must be True" in str(exc_info.value)
        assert "SESSION_COOKIE_SECURE" in exc_info.value.invalid_fields

    def test_production_fails_closed_when_secret_key_too_short(self, valid_prod_config):
        cfg = copy.deepcopy(valid_prod_config)
        cfg["security"]["app_secret_key"] = "too_short_key"
        with pytest.raises(ConfigurationError) as exc_info:
            ValidatedAppSettings(**cfg)
        assert "APP_SECRET_KEY must be at least 32 characters" in str(exc_info.value)
        assert "APP_SECRET_KEY" in exc_info.value.invalid_fields

    @pytest.mark.parametrize("blacklisted_secret", [
        "butterme",
        "changeme",
        "secret",
        "password",
        "replace-with-at-least-32-chars-random-secret-key-in-production",
        "your-secret-key-here",
    ])
    def test_production_fails_closed_on_blacklisted_secrets(self, valid_prod_config, blacklisted_secret):
        cfg = copy.deepcopy(valid_prod_config)
        cfg["security"]["app_secret_key"] = blacklisted_secret
        with pytest.raises(ConfigurationError) as exc_info:
            ValidatedAppSettings(**cfg)
        assert "blacklisted placeholder value" in str(exc_info.value)
        assert blacklisted_secret not in str(exc_info.value)  # MUST NOT leak secret!

    def test_production_fails_closed_on_wildcard_cors(self, valid_prod_config):
        cfg = copy.deepcopy(valid_prod_config)
        cfg["security"]["cors_origins"] = ["*"]
        with pytest.raises(ConfigurationError) as exc_info:
            ValidatedAppSettings(**cfg)
        assert "Wildcard or localhost CORS origin" in str(exc_info.value)

    def test_production_fails_closed_on_localhost_cors(self, valid_prod_config):
        cfg = copy.deepcopy(valid_prod_config)
        cfg["security"]["cors_origins"] = ["http://localhost:3000"]
        with pytest.raises(ConfigurationError) as exc_info:
            ValidatedAppSettings(**cfg)
        assert "Wildcard or localhost CORS origin" in str(exc_info.value)

    def test_production_fails_closed_on_local_database(self, valid_prod_config):
        cfg = copy.deepcopy(valid_prod_config)
        cfg["database"]["url"] = "postgresql+psycopg://user:pass@127.0.0.1:5432/prod_db"
        with pytest.raises(ConfigurationError) as exc_info:
            ValidatedAppSettings(**cfg)
        assert "Local database endpoints are prohibited" in str(exc_info.value)

    def test_production_fails_closed_on_local_storage(self, valid_prod_config):
        cfg = copy.deepcopy(valid_prod_config)
        cfg["storage"]["provider"] = "local"
        with pytest.raises(ConfigurationError) as exc_info:
            ValidatedAppSettings(**cfg)
        assert "STORAGE_PROVIDER 'local' is prohibited in production" in str(exc_info.value)

    def test_production_fails_closed_on_mpesa_sandbox(self, valid_prod_config):
        cfg = copy.deepcopy(valid_prod_config)
        cfg["mpesa"]["environment"] = "sandbox"
        with pytest.raises(ConfigurationError) as exc_info:
            ValidatedAppSettings(**cfg)
        assert "MPESA_ENVIRONMENT must be 'production'" in str(exc_info.value)

    def test_production_fails_closed_on_missing_db_url(self, valid_prod_config):
        cfg = copy.deepcopy(valid_prod_config)
        cfg["database"]["url"] = ""
        with pytest.raises(ConfigurationError) as exc_info:
            ValidatedAppSettings(**cfg)
        assert "DATABASE_URL is required and cannot be empty" in str(exc_info.value)


class TestTypeValidationAndRangeConstraints:
    """Test validation errors for invalid types, invalid ports, and out-of-range bounds."""

    def test_invalid_server_port_too_low(self, valid_dev_config):
        cfg = copy.deepcopy(valid_dev_config)
        cfg["server"]["port"] = 80  # ge=1024
        with pytest.raises((ValidationError, ConfigurationError)) as exc_info:
            ValidatedAppSettings(**cfg)
        assert "1024" in str(exc_info.value)

    def test_invalid_server_port_too_high(self, valid_dev_config):
        cfg = copy.deepcopy(valid_dev_config)
        cfg["server"]["port"] = 70000  # le=65535
        with pytest.raises((ValidationError, ConfigurationError)) as exc_info:
            ValidatedAppSettings(**cfg)
        assert "65535" in str(exc_info.value)

    def test_invalid_log_level(self, valid_dev_config):
        cfg = copy.deepcopy(valid_dev_config)
        cfg["logging"]["level"] = "TRACE_VERBOSE"
        with pytest.raises((ValidationError, ConfigurationError)) as exc_info:
            ValidatedAppSettings(**cfg)
        assert "Invalid log level" in str(exc_info.value)

    def test_invalid_log_format(self, valid_dev_config):
        cfg = copy.deepcopy(valid_dev_config)
        cfg["logging"]["format"] = "xml"
        with pytest.raises((ValidationError, ConfigurationError)) as exc_info:
            ValidatedAppSettings(**cfg)
        assert "Invalid log format" in str(exc_info.value)

    def test_invalid_database_scheme(self, valid_dev_config):
        cfg = copy.deepcopy(valid_dev_config)
        cfg["database"]["url"] = "mysql://user:pass@localhost:3306/db"
        with pytest.raises((ValidationError, ConfigurationError)) as exc_info:
            ValidatedAppSettings(**cfg)
        assert "DATABASE_URL scheme must be PostgreSQL" in str(exc_info.value)

    def test_invalid_cookie_samesite(self, valid_dev_config):
        cfg = copy.deepcopy(valid_dev_config)
        cfg["security"]["session_cookie_samesite"] = "invalid_samesite"
        with pytest.raises((ValidationError, ConfigurationError)) as exc_info:
            ValidatedAppSettings(**cfg)
        assert "session_cookie_samesite" in str(exc_info.value)


class TestSafeErrorBehavior:
    """Verify that exception messages never leak configuration secrets."""

    def test_exception_never_leaks_secret_values(self, valid_prod_config):
        super_secret_canary = "SUPER_SECRET_CANARY_VALUE_12345"
        cfg = copy.deepcopy(valid_prod_config)
        cfg["security"]["app_secret_key"] = super_secret_canary
        cfg["app_debug"] = True  # Trigger error

        with pytest.raises(ConfigurationError) as exc_info:
            ValidatedAppSettings(**cfg)

        err_str = str(exc_info.value)
        err_repr = repr(exc_info.value)
        assert super_secret_canary not in err_str
        assert super_secret_canary not in err_repr


class TestFlatEnvironmentVariableIngestion:
    """Verify that flat environment variables from .env files are correctly ingested."""

    def test_flat_env_vars_mapping(self, monkeypatch, clean_env):
        monkeypatch.setenv("APP_NAME", "PsychHub Custom Test API")
        monkeypatch.setenv("APP_ENV", "development")
        monkeypatch.setenv("APP_DEBUG", "true")
        monkeypatch.setenv("HOST", "127.0.0.2")
        monkeypatch.setenv("PORT", "8888")
        monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://custom_user:pass@localhost:5432/custom_db")
        monkeypatch.setenv("DATABASE_POOL_SIZE", "35")
        monkeypatch.setenv("APP_SECRET_KEY", "custom_secret_key_at_least_32_characters_dev")
        monkeypatch.setenv("SESSION_COOKIE_NAME", "custom_cookie")
        monkeypatch.setenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:3001,http://localhost:5173")
        monkeypatch.setenv("REDIS_URL", "redis://localhost:6379/5")
        monkeypatch.setenv("WORKER_DEFAULT_QUEUE", "priority_queue")
        monkeypatch.setenv("R2_ACCOUNT_ID", "cf_acc_123")
        monkeypatch.setenv("R2_BUCKET_NAME", "custom_bucket")
        monkeypatch.setenv("MPESA_ENVIRONMENT", "sandbox")
        monkeypatch.setenv("LOG_LEVEL", "DEBUG")

        app_settings = ValidatedAppSettings()
        assert app_settings.app_name == "PsychHub Custom Test API"
        assert app_settings.server.host == "127.0.0.2"
        assert app_settings.server.port == 8888
        assert app_settings.database.url.get_secret_value() == "postgresql+psycopg://custom_user:pass@localhost:5432/custom_db"
        assert app_settings.database.pool_size == 35
        assert app_settings.security.session_cookie_name == "custom_cookie"
        assert len(app_settings.security.cors_origins) == 3
        assert "http://localhost:5173" in app_settings.security.cors_origins
        assert app_settings.worker.redis_url.get_secret_value() == "redis://localhost:6379/5"
        assert app_settings.worker.default_queue == "priority_queue"
        assert app_settings.storage.r2_account_id == "cf_acc_123"
        assert app_settings.storage.r2_bucket_name == "custom_bucket"


class TestConfigurationProviderProtocol:
    """Verify compliance with Contract 8 / ConfigurationProviderProtocol."""

    def test_settings_provider_satisfies_protocol(self, valid_dev_config):
        app_settings = ValidatedAppSettings(**valid_dev_config)
        provider = SettingsProvider(app_settings)

        assert isinstance(provider, ConfigurationProviderProtocol)
        assert provider.get_settings() is app_settings
        assert provider.get_database_config() is app_settings.database
        assert provider.get_security_config() is app_settings.security
        assert provider.get_storage_config() is app_settings.storage
        assert provider.get_worker_config() is app_settings.worker
        assert provider.get_mpesa_config() is app_settings.mpesa
        assert provider.get_email_config() is app_settings.email
        assert provider.get_sms_config() is app_settings.sms
        assert provider.get_logging_config() is app_settings.logging


class TestEnvExampleParseability:
    """Verify that .env.example contains only valid placeholders and parses correctly."""

    def test_env_example_parseable(self):
        env_example_path = ".env.example"
        assert os.path.isfile(env_example_path), ".env.example file must exist in repository root"

        parsed_keys = set()
        with open(env_example_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#"):
                    if "=" in line:
                        key = line.split("=", 1)[0].strip()
                        parsed_keys.add(key)

        # Check core keys are documented
        essential_keys = {
            "APP_NAME", "APP_ENV", "APP_DEBUG", "APP_SECRET_KEY",
            "HOST", "PORT", "DATABASE_URL", "DATABASE_POOL_SIZE",
            "REDIS_URL", "WORKER_DEFAULT_QUEUE",
            "SESSION_COOKIE_NAME", "SESSION_COOKIE_SECURE", "CORS_ORIGINS",
            "STORAGE_PROVIDER", "R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_BUCKET_NAME",
            "MPESA_ENVIRONMENT", "MPESA_CONSUMER_KEY", "MPESA_CONSUMER_SECRET",
            "EMAIL_PROVIDER", "SMS_PROVIDER", "LOG_LEVEL", "LOG_FORMAT",
        }
        for key in essential_keys:
            assert key in parsed_keys, f"Missing key in .env.example: {key}"
