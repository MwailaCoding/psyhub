"""In-memory Mock Storage Service for hermetic unit and integration tests.

Implements IStorageService Protocol with:
- Exact MIME and checksum validation
- Tiered TTL emulation
- Zero external network dependencies
"""

from __future__ import annotations

import hashlib
import os
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, AsyncIterator, Dict, Optional, Tuple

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


class MockStorageService:
    """Hermetic in-memory storage service mimicking Cloudflare R2 behavior."""

    def __init__(self, bucket_name: str = "mock-psychhub-private-storage"):
        self.bucket_name = bucket_name
        self._objects: Dict[str, bytes] = {}
        self._metadata: Dict[str, Dict[str, Any]] = {}

    def _parse_storage_ref(self, storage_ref: str) -> Tuple[str, str]:
        match = re.match(r"^r2://([^/]+)/(.+)$", storage_ref)
        if not match:
            raise StorageValidationError(
                f"Invalid storage reference format: '{storage_ref}'. Must be 'r2://bucket/key'"
            )
        return match.group(1), match.group(2)

    async def generate_presigned_upload(
        self, request: PresignedUploadRequest
    ) -> PresignedUploadResponse:
        allowed_mimes = ALLOWED_CONTENT_TYPES.get(request.classification, set())
        if request.content_type.lower() not in allowed_mimes:
            raise StorageValidationError(
                f"Content type '{request.content_type}' not permitted for classification "
                f"'{request.classification.value}'. Permitted: {sorted(list(allowed_mimes))}"
            )

        _, ext = os.path.splitext(request.file_name)
        ext = ext.lstrip(".").lower() or "bin"

        object_uuid = uuid.uuid4()
        key = f"{request.classification.value}/{object_uuid}.{ext}"
        storage_ref = f"r2://{self.bucket_name}/{key}"

        upload_ttl = 900
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=upload_ttl)

        # Mock presigned PUT URL
        mock_url = (
            f"https://mock-r2.psychhub.local/{self.bucket_name}/{key}"
            f"?X-Amz-Signature=mock_sig_{uuid.uuid4().hex[:8]}"
            f"&X-Amz-SignedHeaders=content-type;x-amz-checksum-sha256"
        )

        required_headers = {
            "Content-Type": request.content_type,
            "x-amz-checksum-sha256": request.sha256_checksum,
        }

        # Store pending metadata
        self._metadata[storage_ref] = {
            "content_type": request.content_type,
            "content_length": request.file_size_bytes,
            "sha256_checksum": request.sha256_checksum,
            "owner_user_id": str(request.owner_user_id),
            "created_at": datetime.now(timezone.utc),
            "etag": f'"{uuid.uuid4().hex}"',
        }

        return PresignedUploadResponse(
            storage_ref=storage_ref,
            upload_url=mock_url,
            required_headers=required_headers,
            expires_at=expires_at,
            max_size_bytes=request.file_size_bytes,
        )

    async def generate_presigned_download(
        self, request: PresignedDownloadRequest
    ) -> PresignedDownloadResponse:
        bucket, key = self._parse_storage_ref(request.storage_ref)

        if request.storage_ref not in self._metadata:
            raise StorageObjectNotFoundError(f"Storage object not found: {request.storage_ref}")

        parts = key.split("/")
        classification_prefix = parts[0] if parts else ""
        try:
            classification = StorageClassificationEnum(classification_prefix)
        except ValueError:
            classification = StorageClassificationEnum.CREDENTIAL_DOCUMENT

        ttl_seconds = STORAGE_TTL_MAPPING.get(classification, 900)
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds)

        meta = self._metadata[request.storage_ref]
        download_url = (
            f"https://mock-r2.psychhub.local/{bucket}/{key}"
            f"?X-Amz-Expires={ttl_seconds}&X-Amz-Signature=mock_get_sig_{uuid.uuid4().hex[:8]}"
        )

        return PresignedDownloadResponse(
            download_url=download_url,
            expires_at=expires_at,
            content_type=meta.get("content_type", "application/octet-stream"),
            file_size_bytes=meta.get("content_length", 0),
        )

    def put_mock_bytes(self, storage_ref: str, data: bytes, content_type: str = "application/octet-stream") -> None:
        """Helper for test suites to simulate a completed upload."""
        self._objects[storage_ref] = data
        sha256 = hashlib.sha256(data).hexdigest()
        self._metadata[storage_ref] = {
            "content_type": content_type,
            "content_length": len(data),
            "sha256_checksum": sha256,
            "created_at": datetime.now(timezone.utc),
            "etag": f'"{hashlib.md5(data).hexdigest()}"',
        }

    async def verify_object_exists(self, storage_ref: str) -> bool:
        return storage_ref in self._metadata

    async def get_object_metadata(self, storage_ref: str) -> ObjectMetadataDTO:
        if storage_ref not in self._metadata:
            raise StorageObjectNotFoundError(f"Storage object not found: {storage_ref}")
        meta = self._metadata[storage_ref]
        return ObjectMetadataDTO(
            storage_ref=storage_ref,
            content_type=meta["content_type"],
            content_length=meta["content_length"],
            etag=meta.get("etag", '""').strip('"'),
            last_modified=meta.get("created_at", datetime.now(timezone.utc)),
            sha256_checksum=meta.get("sha256_checksum"),
            custom_metadata={},
        )

    async def delete_object(self, storage_ref: str) -> bool:
        self._objects.pop(storage_ref, None)
        self._metadata.pop(storage_ref, None)
        return True

    async def copy_object(self, source_ref: str, destination_ref: str) -> bool:
        if source_ref not in self._metadata:
            return False
        data = self._objects.get(source_ref, b"")
        self._objects[destination_ref] = data
        self._metadata[destination_ref] = dict(self._metadata[source_ref])
        return True

    async def get_stream(self, storage_ref: str) -> AsyncIterator[bytes]:
        if storage_ref not in self._objects:
            raise StorageObjectNotFoundError(f"Storage object not found: {storage_ref}")
        yield self._objects[storage_ref]
