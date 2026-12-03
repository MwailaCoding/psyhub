"""Storage dependencies for FastAPI."""
from __future__ import annotations

from backend.app.core.config import AppEnvironment, get_settings
from backend.app.core.contracts.storage import StorageProviderProtocol
from backend.app.core.storage.local import LocalDiskStorageProvider
from backend.app.core.storage.mock import MockStorageProvider
from backend.app.core.storage.provider import CloudflareR2StorageProvider


def get_storage_provider() -> StorageProviderProtocol:
    """Resolve the active StorageProviderProtocol adapter from AppSettings."""
    settings = get_settings()
    cfg = settings.storage
    provider = cfg.provider.lower().strip()

    if provider == "local":
        return LocalDiskStorageProvider(
            root_dir=cfg.storage_local_root,
            bucket_name=cfg.r2_bucket_name,
            default_ttl=cfg.upload_url_ttl_seconds,
        )
    if provider in ("memory", "mock"):
        return MockStorageProvider(bucket_name=cfg.r2_bucket_name)

    r2 = CloudflareR2StorageProvider(
        account_id=cfg.r2_account_id,
        access_key_id=cfg.r2_access_key_id,
        secret_access_key=cfg.r2_secret_access_key.get_secret_value(),
        bucket_name=cfg.r2_bucket_name,
        public_url=cfg.r2_public_url,
        default_ttl=cfg.upload_url_ttl_seconds,
    )
    if (
        settings.app_env in (AppEnvironment.STAGING, AppEnvironment.PRODUCTION)
        and not r2._has_live_credentials
    ):
        raise RuntimeError(
            "Cloudflare R2 credentials are required in staging/production when STORAGE_PROVIDER=r2."
        )
    return r2
