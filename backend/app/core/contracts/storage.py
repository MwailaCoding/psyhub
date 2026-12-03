"""Contract 4: Cloudflare R2 Storage Provider Protocol (v1.0.0)."""
from __future__ import annotations

from datetime import datetime, timezone, timedelta
from enum import Enum
from typing import Any, Dict, Optional, Protocol, runtime_checkable
from uuid import UUID
from pydantic import BaseModel, Field


class StorageClassificationEnum(str, Enum):
    PUBLIC_RESOURCE = "public_resource"
    CREDENTIAL_DOCUMENT = "credential_document"
    CLINICAL_INTAKE = "clinical_intake"
    SAFEGUARDING_EVIDENCE = "safeguarding_evidence"
    SESSION_RECORDING = "session_recording"


class PresignedUploadRequest(BaseModel):
    classification: StorageClassificationEnum
    file_name: str
    content_type: str
    file_size_bytes: int = Field(ge=1, le=524_288_000, description="Max 500 MB")
    sha256_checksum: str = Field(min_length=64, max_length=64, description="Hex-encoded SHA-256")
    owner_user_id: UUID
    retention_days: Optional[int] = None


class PresignedUploadResponse(BaseModel):
    storage_ref: str = Field(description="Canonical URI: r2://bucket/domain/uuid.ext")
    upload_url: str = Field(description="Presigned PUT URL")
    required_headers: Dict[str, str] = Field(default_factory=dict, description="Headers client MUST send on PUT")
    expires_at: datetime
    max_size_bytes: int


class PresignedDownloadRequest(BaseModel):
    storage_ref: str
    requester_user_id: UUID
    purpose_reason: Optional[str] = Field(None, description="Mandatory for safeguarding/clinical access")


class PresignedDownloadResponse(BaseModel):
    download_url: str
    expires_at: datetime
    content_type: str = "application/pdf"
    file_size_bytes: int = 0


@runtime_checkable
class StorageProviderProtocol(Protocol):
    """Protocol for private cloud storage interactions."""

    async def generate_presigned_upload(
        self, request: PresignedUploadRequest
    ) -> PresignedUploadResponse:
        """Generate presigned PUT URL with checksum and MIME constraints."""
        ...

    async def generate_presigned_download(
        self, request: PresignedDownloadRequest
    ) -> PresignedDownloadResponse:
        """Generate short-lived presigned GET URL after authorization check."""
        ...

    async def verify_object_exists(self, storage_ref: str) -> bool:
        """Check if object exists in Cloudflare R2."""
        ...

    async def get_object_metadata(self, storage_ref: str) -> Dict[str, Any]:
        """Fetch S3 object metadata headers (size, checksum, etag)."""
        ...

    async def delete_object(self, storage_ref: str) -> bool:
        """Permanently delete object from R2 (idempotent)."""
        ...

    async def copy_object(self, source_ref: str, destination_ref: str) -> bool:
        """Copy object across buckets (e.g. to quarantine bucket)."""
        ...


class MockStorageService:
    """In-memory / mock implementation of StorageProviderProtocol for development and tests."""

    def __init__(self, bucket_name: str = "psychhub-production-media"):
        self.bucket_name = bucket_name
        self.stored_objects: Dict[str, Dict[str, Any]] = {}

    async def generate_presigned_upload(
        self, request: PresignedUploadRequest
    ) -> PresignedUploadResponse:
        expires = datetime.now(timezone.utc) + timedelta(minutes=15)
        storage_ref = f"credentials/{request.owner_user_id}/{request.file_name}"
        upload_url = f"https://storage.psychhub.internal/{self.bucket_name}/{storage_ref}?expires=900"
        return PresignedUploadResponse(
            storage_ref=storage_ref,
            upload_url=upload_url,
            required_headers={
                "Content-Type": request.content_type,
                "x-amz-checksum-sha256": request.sha256_checksum,
            },
            expires_at=expires,
            max_size_bytes=request.file_size_bytes,
        )

    async def generate_presigned_download(
        self, request: PresignedDownloadRequest
    ) -> PresignedDownloadResponse:
        expires = datetime.now(timezone.utc) + timedelta(minutes=15)
        download_url = f"https://storage.psychhub.internal/{self.bucket_name}/{request.storage_ref}?expires=900"
        return PresignedDownloadResponse(
            download_url=download_url,
            expires_at=expires,
            content_type="application/pdf",
            file_size_bytes=1024,
        )

    async def verify_object_exists(self, storage_ref: str) -> bool:
        return True

    async def get_object_metadata(self, storage_ref: str) -> Dict[str, Any]:
        return {
            "size": 1024,
            "content_type": "application/pdf",
        }

    async def delete_object(self, storage_ref: str) -> bool:
        self.stored_objects.pop(storage_ref, None)
        return True

    async def copy_object(self, source_ref: str, destination_ref: str) -> bool:
        return True
