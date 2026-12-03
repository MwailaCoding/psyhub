"""Storage package public interfaces and factories."""

from app.core.storage.client import StorageSettings, get_storage_settings
from app.core.storage.mock import MockStorageService
from app.core.storage.protocol import (
    ALLOWED_CONTENT_TYPES,
    STORAGE_TTL_MAPPING,
    IStorageService,
    ObjectMetadataDTO,
    PresignedDownloadRequest,
    PresignedDownloadResponse,
    PresignedUploadRequest,
    PresignedUploadResponse,
    StorageClassificationEnum,
    StorageObjectNotFoundError,
    StorageValidationError,
)
from app.core.storage.r2 import CloudflareR2StorageService

_default_storage_service: IStorageService | None = None


def get_storage_service() -> IStorageService:
    """Dependency / accessor returning active storage service (R2 or Mock)."""
    global _default_storage_service
    if _default_storage_service is None:
        settings = get_storage_settings()
        if settings.use_mock:
            _default_storage_service = MockStorageService(bucket_name=settings.bucket_name)
        else:
            _default_storage_service = CloudflareR2StorageService(settings=settings)
    return _default_storage_service


def set_storage_service(service: IStorageService) -> None:
    """Explicitly inject a storage service instance (e.g. for testing)."""
    global _default_storage_service
    _default_storage_service = service
