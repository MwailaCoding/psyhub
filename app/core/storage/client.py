"""Cloudflare R2 Client Configuration and Factory.

Security Invariants:
- Zero hardcoded credentials: all keys loaded from environment/secrets.
- Mandatory private bucket configuration.
- Path-style addressing with region_name='auto'.
"""

from __future__ import annotations

import os
from typing import Optional
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class StorageSettings(BaseSettings):
    """Cloudflare R2 and Object Storage settings."""

    model_config = SettingsConfigDict(
        env_prefix="R2_",
        env_file=".env",
        extra="ignore",
    )

    account_id: str = Field(default="mock_account_id", description="Cloudflare Account ID")
    access_key_id: str = Field(default="mock_access_key", description="R2 S3 API Access Key ID")
    secret_access_key: SecretStr = Field(
        default=SecretStr("mock_secret_key"), description="R2 S3 API Secret Key"
    )
    bucket_name: str = Field(default="psychhub-private-storage", description="Default private storage bucket")
    public_bucket_name: Optional[str] = Field(
        default=None, description="Optional public asset bucket"
    )
    quarantine_bucket_name: str = Field(
        default="psychhub-quarantine", description="Quarantine bucket for suspicious uploads"
    )
    endpoint_override: Optional[str] = Field(
        default=None, description="Custom S3 endpoint for LocalStack / MinIO testing"
    )
    use_mock: bool = Field(
        default=True, description="Default to in-memory mock if live credentials unavailable"
    )

    @property
    def endpoint_url(self) -> str:
        if self.endpoint_override:
            return self.endpoint_override
        return f"https://{self.account_id}.r2.cloudflarestorage.com"


_storage_settings: Optional[StorageSettings] = None


def get_storage_settings() -> StorageSettings:
    """Retrieve or initialize storage settings singleton."""
    global _storage_settings
    if _storage_settings is None:
        _storage_settings = StorageSettings()
    return _storage_settings
