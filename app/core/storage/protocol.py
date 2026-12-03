"""Cloudflare R2 Storage Abstraction Protocol & Schemas.

Conforms to:
- contracts.storage.provider.v1
- Private-by-default, zero-public-access storage architecture
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, AsyncIterator, Dict, Optional, Protocol, runtime_checkable
from uuid import UUID

from pydantic import BaseModel, Field


class StorageClassificationEnum(str, Enum):
    """Data classification categories for object storage lifecycle & isolation."""

    PUBLIC_RESOURCE = "public_resource"
    CREDENTIAL_DOCUMENT = "credential_document"
    CLINICAL_INTAKE = "clinical_intake"
    SAFEGUARDING_EVIDENCE = "safeguarding_evidence"
    SESSION_RECORDING = "session_recording"


# Tiered presigned download TTLs in seconds
STORAGE_TTL_MAPPING: Dict[StorageClassificationEnum, int] = {
    StorageClassificationEnum.PUBLIC_RESOURCE: 86400,       # 24 hours
    StorageClassificationEnum.CREDENTIAL_DOCUMENT: 900,     # 15 minutes
    StorageClassificationEnum.CLINICAL_INTAKE: 600,         # 10 minutes
    StorageClassificationEnum.SAFEGUARDING_EVIDENCE: 300,   # 5 minutes (strict)
    StorageClassificationEnum.SESSION_RECORDING: 900,       # 15 minutes
}

# Approved MIME types per classification
ALLOWED_CONTENT_TYPES: Dict[StorageClassificationEnum, set[str]] = {
    StorageClassificationEnum.PUBLIC_RESOURCE: {
        "image/jpeg", "image/png", "image/webp", "application/pdf"
    },
    StorageClassificationEnum.CREDENTIAL_DOCUMENT: {
        "application/pdf", "image/jpeg", "image/png"
    },
    StorageClassificationEnum.CLINICAL_INTAKE: {
        "application/pdf", "application/json"
    },
    StorageClassificationEnum.SAFEGUARDING_EVIDENCE: {
        "application/pdf", "image/jpeg", "image/png", "audio/mpeg", "video/mp4"
    },
    StorageClassificationEnum.SESSION_RECORDING: {
        "video/mp4", "audio/mpeg", "video/webm"
    },
}


class StorageValidationError(Exception):
    """Raised when storage request violates security or classification constraints."""
    pass


class StorageObjectNotFoundError(Exception):
    """Raised when the specified storage reference is not found."""
    pass


class PresignedUploadRequest(BaseModel):
    """Request envelope to generate a presigned PUT upload URL."""

    classification: StorageClassificationEnum
    file_name: str = Field(min_length=1, max_length=255)
    content_type: str
    file_size_bytes: int = Field(ge=1, le=524_288_000, description="Max 500 MB")
    sha256_checksum: str = Field(min_length=64, max_length=64, description="Hex-encoded SHA-256")
    owner_user_id: UUID
    retention_days: Optional[int] = None


class PresignedUploadResponse(BaseModel):
    """Response containing presigned PUT upload URL and bound constraints."""

    storage_ref: str = Field(description="Canonical URI: r2://bucket/classification/uuid.ext")
    upload_url: str = Field(description="Presigned PUT URL")
    required_headers: Dict[str, str] = Field(description="Headers client MUST send on PUT")
    expires_at: datetime
    max_size_bytes: int


class PresignedDownloadRequest(BaseModel):
    """Request envelope to generate a short-lived presigned GET download URL."""

    storage_ref: str
    requester_user_id: UUID
    purpose_reason: Optional[str] = Field(
        None, description="Mandatory for safeguarding/clinical access"
    )
    download_filename: Optional[str] = None


class PresignedDownloadResponse(BaseModel):
    """Response containing short-lived presigned GET download URL."""

    download_url: str
    expires_at: datetime
    content_type: str
    file_size_bytes: int


class ObjectMetadataDTO(BaseModel):
    """Object metadata retrieved from storage."""

    storage_ref: str
    content_type: str
    content_length: int
    etag: str
    last_modified: datetime
    sha256_checksum: Optional[str] = None
    custom_metadata: Dict[str, str] = Field(default_factory=dict)


@runtime_checkable
class IStorageService(Protocol):
    """Provider-independent storage service protocol."""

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
        """Check whether object exists in storage."""
        ...

    async def get_object_metadata(self, storage_ref: str) -> ObjectMetadataDTO:
        """Fetch object metadata headers (size, checksum, etag)."""
        ...

    async def delete_object(self, storage_ref: str) -> bool:
        """Permanently delete object from storage (idempotent)."""
        ...

    async def copy_object(self, source_ref: str, destination_ref: str) -> bool:
        """Copy object across buckets or prefixes."""
        ...

    async def get_stream(self, storage_ref: str) -> AsyncIterator[bytes]:
        """Stream object binary directly."""
        ...
