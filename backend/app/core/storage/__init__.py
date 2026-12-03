"""
PsychHub Storage Subsystem Package.

Submodules:
- provider: Cloudflare R2 storage provider protocol, models, and validation
- mock: In-memory mock storage provider for test isolation
"""

from __future__ import annotations

from backend.app.core.storage.local import LocalDiskStorageProvider
from backend.app.core.storage.mock import MockStorageProvider, get_storage_provider
from backend.app.core.storage.provider import (
    ALLOWED_CREDENTIAL_MIME_TYPES,
    MAX_CREDENTIAL_FILE_SIZE_BYTES,
    PRESIGNED_URL_TTL_SECONDS,
    STORAGE_DOWNLOAD_TTL_MAP,
    CloudflareR2StorageProvider,
    PresignedDownloadRequest,
    PresignedDownloadResponse,
    PresignedUploadRequest,
    PresignedUploadResponse,
    StorageClassificationEnum,
    StorageProviderProtocol,
    validate_credential_upload,
)

__all__ = [
    "PRESIGNED_URL_TTL_SECONDS",
    "MAX_CREDENTIAL_FILE_SIZE_BYTES",
    "ALLOWED_CREDENTIAL_MIME_TYPES",
    "STORAGE_DOWNLOAD_TTL_MAP",
    "StorageClassificationEnum",
    "PresignedUploadRequest",
    "PresignedUploadResponse",
    "PresignedDownloadRequest",
    "PresignedDownloadResponse",
    "validate_credential_upload",
    "StorageProviderProtocol",
    "CloudflareR2StorageProvider",
    "LocalDiskStorageProvider",
    "MockStorageProvider",
    "get_storage_provider",
]
