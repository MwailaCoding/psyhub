"""
Contract tests for Contract 8: Configuration Access Protocol (contracts.config.access.v1 / B1-CON-08).
Ensures compatibility with Group A shared contracts and cross-group consumers (Groups B, C, D, E, F).
"""

import pytest
from pydantic import SecretStr

from backend.app.core.config import (
    AppEnvironment,
    AppEnvironmentEnum,
    AppSettings,
    ConfigurationProviderProtocol,
    DatabaseConfig,
    EmailConfig,
    LoggingConfig,
    MpesaConfig,
    SecurityConfig,
    ServerConfig,
    SettingsProvider,
    SmsConfig,
    StorageConfig,
    ValidatedAppSettings,
    WorkerConfig,
    get_settings,
)


class TestContract8Compliance:
    """Verify full compliance with Contract 8 (contracts.config.access.v1)."""

    def test_app_environment_enum_values(self):
        assert AppEnvironmentEnum is AppEnvironment
        assert AppEnvironmentEnum.DEVELOPMENT.value == "development"
        assert AppEnvironmentEnum.TESTING.value == "testing"
        assert AppEnvironmentEnum.STAGING.value == "staging"
        assert AppEnvironmentEnum.PRODUCTION.value == "production"

    def test_database_config_contract_attributes(self):
        db = DatabaseConfig(url=SecretStr("postgresql+psycopg://u:p@localhost:5432/db"))
        assert isinstance(db.url, SecretStr)
        assert isinstance(db.pool_size, int)
        assert isinstance(db.max_overflow, int)
        assert isinstance(db.pool_timeout, float)
        assert isinstance(db.pool_recycle, int)
        assert isinstance(db.pool_pre_ping, bool)
        assert isinstance(db.echo, bool)

    def test_security_config_contract_attributes(self):
        sec = SecurityConfig(app_secret_key=SecretStr("a" * 32))
        assert isinstance(sec.app_secret_key, SecretStr)
        assert isinstance(sec.allowed_hosts, list)
        assert isinstance(sec.session_cookie_name, str)
        assert isinstance(sec.session_duration_days, int)
        assert isinstance(sec.cors_origins, list)
        assert isinstance(sec.rate_limit_login_per_minute, int)
        assert isinstance(sec.max_request_body_bytes, int)

    def test_storage_config_contract_attributes(self):
        stor = StorageConfig(
            provider="r2",
            r2_account_id="acc1",
            r2_access_key_id="key1",
            r2_secret_access_key=SecretStr("sec1234567890123456"),
            r2_bucket_name="bkt1",
            r2_public_url="https://cdn.psychhub.ke",
        )
        assert stor.provider == "r2"
        assert stor.account_id == "acc1"
        assert stor.access_key_id == "key1"
        assert isinstance(stor.secret_access_key, SecretStr)
        assert stor.bucket_name == "bkt1"
        assert stor.public_url == "https://cdn.psychhub.ke"
        assert isinstance(stor.upload_url_ttl_seconds, int)
        assert isinstance(stor.download_url_ttl_seconds, int)

    def test_worker_config_contract_attributes(self):
        wrk = WorkerConfig(redis_url=SecretStr("redis://localhost:6379/0"))
        assert isinstance(wrk.redis_url, SecretStr)
        assert wrk.default_queue_name == "psychhub_jobs"
        assert isinstance(wrk.max_concurrent_jobs, int)

    def test_configuration_provider_protocol_runtime_check(self, valid_dev_config):
        app_settings = ValidatedAppSettings(**valid_dev_config)
        provider = SettingsProvider(app_settings)
        assert isinstance(provider, ConfigurationProviderProtocol)

    def test_multi_environment_matrix_profiles(self, valid_dev_config, valid_prod_config):
        # 1. Development Profile
        dev_s = ValidatedAppSettings(**valid_dev_config)
        assert dev_s.app_env == AppEnvironment.DEVELOPMENT

        # 2. Testing Profile
        test_cfg = dict(valid_dev_config)
        test_cfg["app_env"] = AppEnvironment.TESTING
        test_cfg["app_debug"] = False
        test_s = ValidatedAppSettings(**test_cfg)
        assert test_s.app_env == AppEnvironment.TESTING

        # 3. Staging Profile
        staging_cfg = dict(valid_prod_config)
        staging_cfg["app_env"] = AppEnvironment.STAGING
        staging_cfg["mpesa"] = dict(valid_prod_config["mpesa"], environment="sandbox")
        staging_s = ValidatedAppSettings(**staging_cfg)
        assert staging_s.app_env == AppEnvironment.STAGING
        assert staging_s.mpesa.environment == "sandbox"

        # 4. Production Profile
        prod_s = ValidatedAppSettings(**valid_prod_config)
        assert prod_s.app_env == AppEnvironment.PRODUCTION
        assert prod_s.mpesa.environment == "production"
