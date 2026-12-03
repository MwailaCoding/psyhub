"""
Local Test Mock Storage Provider Implementation.

Contract: contracts.storage.provider.v1
Provides:
- MockStorageProvider: In-memory simulation of StorageProviderProtocol
- get_storage_provider: Dependency returning storage provider
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional
from uuid import uuid4

from backend.app.core.storage.provider import (
    ALLOWED_CREDENTIAL_MIME_TYPES,
    MAX_CREDENTIAL_FILE_SIZE_BYTES,
    PRESIGNED_URL_TTL_SECONDS,
    PresignedDownloadRequest,
    PresignedDownloadResponse,
    PresignedUploadRequest,
    PresignedUploadResponse,
    StorageClassificationEnum,
    StorageProviderProtocol,
    validate_credential_upload,
)


class MockStorageProvider(StorageProviderProtocol):
    """
    In-memory / mock implementation of StorageProviderProtocol for development and tests.
    Strictly verifies MIME constraints and 20MB ceiling, and simulates presigned URLs with 15-minute TTL.
    """

    def __init__(self, bucket_name: str = "psychhub-production-media"):
        self.bucket_name = bucket_name
        self.stored_objects: Dict[str, Dict[str, Any]] = {}

    async def generate_presigned_upload(
        self, request: PresignedUploadRequest
    ) -> PresignedUploadResponse:
        """
        Simulate presigned PUT upload URL with 15-min TTL, validating MIME and 20MB ceiling.
        """
        if request.classification == StorageClassificationEnum.CREDENTIAL_DOCUMENT:
            validate_credential_upload(request.content_type, request.file_size_bytes)

        object_id = uuid4().hex
        storage_ref = f"r2://{self.bucket_name}/{request.classification.value}/{request.owner_user_id}/{object_id}_{request.file_name}"
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=PRESIGNED_URL_TTL_SECONDS)

        upload_url = (
            f"https://storage.psychhub.internal/{self.bucket_name}/{request.classification.value}/{request.owner_user_id}/{object_id}_{request.file_name}"
            f"?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Expires=900&X-Amz-Signature=mock_sig_{object_id}"
        )

        # Track intent in mock store
        self.stored_objects[storage_ref] = {
            "content_type": request.content_type,
            "size": request.file_size_bytes,
            "sha256": request.sha256_checksum,
            "owner_user_id": str(request.owner_user_id),
            "created_at": datetime.now(timezone.utc),
            "status": "pending_upload",
        }

        return PresignedUploadResponse(
            storage_ref=storage_ref,
            upload_url=upload_url,
            required_headers={
                "Content-Type": request.content_type,
                "x-amz-checksum-sha256": request.sha256_checksum,
            },
            expires_at=expires_at,
            max_size_bytes=request.file_size_bytes,
        )

    async def generate_presigned_download(
        self, request: PresignedDownloadRequest
    ) -> PresignedDownloadResponse:
        """
        Simulate presigned GET download URL with 15-min TTL.
        """
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=PRESIGNED_URL_TTL_SECONDS)
        clean_ref = request.storage_ref.replace(f"r2://{self.bucket_name}/", "")
        download_url = (
            f"https://storage.psychhub.internal/{self.bucket_name}/{clean_ref}"
            f"?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Expires=900&X-Amz-Signature=mock_sig_dl_{uuid4().hex}"
        )

        meta = self.stored_objects.get(request.storage_ref, {})
        content_type = meta.get("content_type", "application/pdf")
        file_size_bytes = meta.get("size", 1024)

        return PresignedDownloadResponse(
            download_url=download_url,
            expires_at=expires_at,
            content_type=content_type,
            file_size_bytes=file_size_bytes,
        )

    async def verify_object_exists(self, storage_ref: str) -> bool:
        """True if the object reference is registered or begins with r2://."""
        if storage_ref in self.stored_objects:
            return True
        return storage_ref.startswith("r2://") or "/" in storage_ref

    async def get_object_metadata(self, storage_ref: str) -> Dict[str, Any]:
        """Fetch metadata dictionary for object."""
        if storage_ref in self.stored_objects:
            obj = self.stored_objects[storage_ref]
            return {
                "size": obj.get("size", 1024),
                "content_type": obj.get("content_type", "application/pdf"),
                "sha256": obj.get("sha256", "mock_checksum"),
            }
        return {"size": 1024, "content_type": "application/pdf"}

    async def delete_object(self, storage_ref: str) -> bool:
        """Remove object from mock store."""
        self.stored_objects.pop(storage_ref, None)
        return True

    async def copy_object(self, source_ref: str, destination_ref: str) -> bool:
        """Copy object across references."""
        if source_ref in self.stored_objects:
            self.stored_objects[destination_ref] = dict(self.stored_objects[source_ref])
        return True


# Singleton mock instance for test suites
_mock_provider = MockStorageProvider()


def get_storage_provider() -> StorageProviderProtocol:
    """FastAPI dependency yielding the configured StorageProviderProtocol."""
    return _mock_provider


__all__ = [
    "MockStorageProvider",
    "get_storage_provider",
]
