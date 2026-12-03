"""Cloudflare R2 Object Storage Provider and Presigned URL Generator."""

import hashlib
import hmac
import time
from typing import Dict, Optional, Tuple
from urllib.parse import urlencode

from backend.app.core.config import settings
from backend.app.core.exceptions import DomainException


class StorageProvider:
    """Zero-binary private Cloudflare R2 object storage provider."""

    ALLOWED_MIME_TYPES = {
        "application/pdf",
        "image/jpeg",
        "image/png",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    }
    MAX_FILE_SIZE_BYTES = 20 * 1024 * 1024  # 20 MB

    def __init__(self):
        self.bucket_name = settings.R2_BUCKET_NAME
        self.endpoint_url = settings.R2_ENDPOINT_URL.rstrip("/")
        self.secret_key = settings.R2_SECRET_ACCESS_KEY
        self.access_key = settings.R2_ACCESS_KEY_ID
        self.expiry_seconds = settings.PRESIGNED_URL_EXPIRATION_SECONDS

    def validate_file_metadata(self, mime_type: str, file_size_bytes: int) -> None:
        """Validates file upload metadata before generating upload credentials."""
        if mime_type.lower() not in self.ALLOWED_MIME_TYPES:
            raise DomainException(
                status_code=400,
                code="INVALID_MIME_TYPE",
                message=f"MIME type '{mime_type}' is not permitted. Allowed: {list(self.ALLOWED_MIME_TYPES)}",
            )
        if file_size_bytes > self.MAX_FILE_SIZE_BYTES:
            raise DomainException(
                status_code=400,
                code="FILE_TOO_LARGE",
                message=f"File size {file_size_bytes} bytes exceeds the maximum limit of {self.MAX_FILE_SIZE_BYTES} bytes (20MB).",
            )

    def generate_presigned_upload_url(
        self, storage_ref: str, mime_type: str, file_size_bytes: int
    ) -> Dict[str, str]:
        """Generates a 15-minute presigned PUT URL for client-direct private upload to R2."""
        self.validate_file_metadata(mime_type, file_size_bytes)
        expires_at = int(time.time()) + self.expiry_seconds

        params = {
            "bucket": self.bucket_name,
            "key": storage_ref,
            "expires": str(expires_at),
            "access_key": self.access_key,
        }
        signature = self._sign_url_request("PUT", storage_ref, expires_at)
        params["signature"] = signature

        upload_url = f"{self.endpoint_url}/{self.bucket_name}/{storage_ref}?{urlencode(params)}"
        return {
            "upload_url": upload_url,
            "storage_ref": storage_ref,
            "expires_in_seconds": str(self.expiry_seconds),
            "http_method": "PUT",
        }

    def generate_presigned_download_url(self, storage_ref: str) -> Dict[str, str]:
        """Generates a 15-minute presigned GET URL for authorized temporary download."""
        expires_at = int(time.time()) + self.expiry_seconds

        params = {
            "bucket": self.bucket_name,
            "key": storage_ref,
            "expires": str(expires_at),
            "access_key": self.access_key,
        }
        signature = self._sign_url_request("GET", storage_ref, expires_at)
        params["signature"] = signature

        download_url = f"{self.endpoint_url}/{self.bucket_name}/{storage_ref}?{urlencode(params)}"
        return {
            "download_url": download_url,
            "storage_ref": storage_ref,
            "expires_in_seconds": str(self.expiry_seconds),
            "http_method": "GET",
        }

    def _sign_url_request(self, method: str, storage_ref: str, expires_at: int) -> str:
        string_to_sign = f"{method}\n{self.bucket_name}\n{storage_ref}\n{expires_at}"
        return hmac.new(
            self.secret_key.encode("utf-8"),
            string_to_sign.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()


storage_provider = StorageProvider()
