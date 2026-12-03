"""Cloudflare R2 Storage Adapter Implementation.

Implements IStorageService Protocol using botocore/boto3 with:
- AWS Signature Version 4 (S3v4)
- Path-style addressing and region_name='auto'
- Checksum binding via x-amz-checksum-sha256
- Strict tier-based TTL bounds
"""

from __future__ import annotations

import logging
import os
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, AsyncIterator, Dict, Optional, Tuple

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from app.core.storage.client import StorageSettings, get_storage_settings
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

logger = logging.getLogger(__name__)


class CloudflareR2StorageService:
    """Concrete storage service integrating with Cloudflare R2 via S3-compatible API."""

    def __init__(self, settings: Optional[StorageSettings] = None):
        self.settings = settings or get_storage_settings()
        self._client_config = Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
            retries={"max_attempts": 3, "mode": "standard"},
        )
        self._s3_client = None

    def _get_client(self):
        """Lazy-initialize boto3 S3 client."""
        if self._s3_client is None:
            self._s3_client = boto3.client(
                "s3",
                endpoint_url=self.settings.endpoint_url,
                aws_access_key_id=self.settings.access_key_id,
                aws_secret_access_key=self.settings.secret_access_key.get_secret_value(),
                config=self._client_config,
                region_name="auto",  # Cloudflare R2 strictly requires region_name='auto'
            )
        return self._s3_client

    def _parse_storage_ref(self, storage_ref: str) -> Tuple[str, str]:
        """Parse canonical URI 'r2://bucket/key' into bucket and key components."""
        match = re.match(r"^r2://([^/]+)/(.+)$", storage_ref)
        if not match:
            raise StorageValidationError(
                f"Invalid storage reference format: '{storage_ref}'. Must be 'r2://bucket/key'"
            )
        return match.group(1), match.group(2)

    def _validate_upload_request(self, request: PresignedUploadRequest) -> str:
        """Validate upload request parameters and content-type restrictions."""
        if request.classification == StorageClassificationEnum.SESSION_RECORDING:
            raise StorageValidationError(
                "Session recording uploads are strictly prohibited under approved partner requirements."
            )

        allowed_mimes = ALLOWED_CONTENT_TYPES.get(request.classification, set())
        if request.content_type.lower() not in allowed_mimes:
            raise StorageValidationError(
                f"Content type '{request.content_type}' not permitted for classification "
                f"'{request.classification.value}'. Permitted: {sorted(list(allowed_mimes))}"
            )

        # Extract or sanitize file extension
        _, ext = os.path.splitext(request.file_name)
        ext = ext.lstrip(".").lower()
        if not ext:
            ext = "bin"

        return ext

    async def generate_presigned_upload(
        self, request: PresignedUploadRequest
    ) -> PresignedUploadResponse:
        """Generate presigned PUT URL with checksum and MIME type constraints."""
        ext = self._validate_upload_request(request)
        client = self._get_client()

        bucket = self.settings.bucket_name
        object_uuid = uuid.uuid4()
        key = f"{request.classification.value}/{object_uuid}.{ext}"
        storage_ref = f"r2://{bucket}/{key}"

        # Standard upload window: 15 minutes (900 seconds)
        upload_ttl = 900
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=upload_ttl)

        fields: Dict[str, Any] = {
            "Bucket": bucket,
            "Key": key,
            "ContentType": request.content_type,
            "ChecksumSHA256": request.sha256_checksum,
        }

        try:
            url = client.generate_presigned_url(
                ClientMethod="put_object",
                Params=fields,
                ExpiresIn=upload_ttl,
                HttpMethod="PUT",
            )
        except Exception as exc:
            logger.error("Failed to generate presigned upload URL: %s", exc)
            raise StorageValidationError(f"Presigned upload generation failed: {exc}") from exc

        required_headers = {
            "Content-Type": request.content_type,
            "x-amz-checksum-sha256": request.sha256_checksum,
        }

        return PresignedUploadResponse(
            storage_ref=storage_ref,
            upload_url=url,
            required_headers=required_headers,
            expires_at=expires_at,
            max_size_bytes=request.file_size_bytes,
        )

    async def generate_presigned_download(
        self, request: PresignedDownloadRequest
    ) -> PresignedDownloadResponse:
        """Generate short-lived presigned GET download URL with tiered TTL."""
        if "session_recording" in request.storage_ref.lower():
            raise StorageValidationError(
                "Session recording downloads are strictly prohibited under approved partner requirements."
            )

        bucket, key = self._parse_storage_ref(request.storage_ref)
        client = self._get_client()

        # Determine classification from path prefix
        parts = key.split("/")
        classification_prefix = parts[0] if parts else ""
        try:
            classification = StorageClassificationEnum(classification_prefix)
        except ValueError:
            classification = StorageClassificationEnum.CREDENTIAL_DOCUMENT

        # Enforce strict tiered TTL
        ttl_seconds = STORAGE_TTL_MAPPING.get(classification, 900)
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds)

        params: Dict[str, Any] = {"Bucket": bucket, "Key": key}
        if request.download_filename:
            params["ResponseContentDisposition"] = (
                f'attachment; filename="{request.download_filename}"'
            )

        try:
            # First fetch metadata to get content type & size
            head = client.head_object(Bucket=bucket, Key=key)
            content_type = head.get("ContentType", "application/octet-stream")
            content_length = head.get("ContentLength", 0)

            url = client.generate_presigned_url(
                ClientMethod="get_object",
                Params=params,
                ExpiresIn=ttl_seconds,
                HttpMethod="GET",
            )
        except ClientError as ce:
            code = ce.response.get("Error", {}).get("Code", "")
            if code in ("404", "NoSuchKey"):
                raise StorageObjectNotFoundError(f"Storage object not found: {request.storage_ref}")
            raise StorageValidationError(f"Failed to generate download URL: {ce}") from ce
        except Exception as exc:
            raise StorageValidationError(f"Failed to generate download URL: {exc}") from exc

        return PresignedDownloadResponse(
            download_url=url,
            expires_at=expires_at,
            content_type=content_type,
            file_size_bytes=content_length,
        )

    async def verify_object_exists(self, storage_ref: str) -> bool:
        """Verify binary presence in Cloudflare R2."""
        try:
            bucket, key = self._parse_storage_ref(storage_ref)
            client = self._get_client()
            client.head_object(Bucket=bucket, Key=key)
            return True
        except ClientError as ce:
            code = ce.response.get("Error", {}).get("Code", "")
            if code in ("404", "NoSuchKey"):
                return False
            logger.warning("Error checking object existence for %s: %s", storage_ref, ce)
            return False
        except Exception:
            return False

    async def get_object_metadata(self, storage_ref: str) -> ObjectMetadataDTO:
        """Fetch metadata headers without downloading bytes."""
        bucket, key = self._parse_storage_ref(storage_ref)
        client = self._get_client()

        try:
            head = client.head_object(Bucket=bucket, Key=key)
        except ClientError as ce:
            code = ce.response.get("Error", {}).get("Code", "")
            if code in ("404", "NoSuchKey"):
                raise StorageObjectNotFoundError(f"Storage object not found: {storage_ref}")
            raise StorageValidationError(f"Failed to fetch metadata: {ce}") from ce

        return ObjectMetadataDTO(
            storage_ref=storage_ref,
            content_type=head.get("ContentType", "application/octet-stream"),
            content_length=head.get("ContentLength", 0),
            etag=head.get("ETag", "").strip('"'),
            last_modified=head.get("LastModified", datetime.now(timezone.utc)),
            sha256_checksum=head.get("ChecksumSHA256"),
            custom_metadata=head.get("Metadata", {}),
        )

    async def delete_object(self, storage_ref: str) -> bool:
        """Idempotently delete object from Cloudflare R2."""
        try:
            bucket, key = self._parse_storage_ref(storage_ref)
            client = self._get_client()
            client.delete_object(Bucket=bucket, Key=key)
            return True
        except Exception as exc:
            logger.error("Failed to delete storage object %s: %s", storage_ref, exc)
            return False

    async def copy_object(self, source_ref: str, destination_ref: str) -> bool:
        """Copy object across buckets or prefixes."""
        src_bucket, src_key = self._parse_storage_ref(source_ref)
        dst_bucket, dst_key = self._parse_storage_ref(destination_ref)
        client = self._get_client()

        try:
            copy_source = {"Bucket": src_bucket, "Key": src_key}
            client.copy_object(
                CopySource=copy_source,
                Bucket=dst_bucket,
                Key=dst_key,
            )
            return True
        except Exception as exc:
            logger.error("Failed to copy storage object %s to %s: %s", source_ref, destination_ref, exc)
            return False

    async def get_stream(self, storage_ref: str) -> AsyncIterator[bytes]:
        """Stream object binary directly from storage."""
        bucket, key = self._parse_storage_ref(storage_ref)
        client = self._get_client()

        try:
            resp = client.get_object(Bucket=bucket, Key=key)
            body = resp["Body"]
            chunk = body.read(64 * 1024)
            while chunk:
                yield chunk
                chunk = body.read(64 * 1024)
        except ClientError as ce:
            code = ce.response.get("Error", {}).get("Code", "")
            if code in ("404", "NoSuchKey"):
                raise StorageObjectNotFoundError(f"Storage object not found: {storage_ref}")
            raise StorageValidationError(f"Failed to stream object: {ce}") from ce
