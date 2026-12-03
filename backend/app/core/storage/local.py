"""Local Disk Development Storage Provider Adapter (STORAGE_PROVIDER=local)."""
from __future__ import annotations

import hashlib
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
import re
import shutil
from typing import Any, Dict
from uuid import uuid4

from backend.app.core.exceptions import SessionRecordingProhibitedError
from backend.app.core.storage.provider import (
    PRESIGNED_URL_TTL_SECONDS,
    STORAGE_DOWNLOAD_TTL_MAP,
    PresignedDownloadRequest,
    PresignedDownloadResponse,
    PresignedUploadRequest,
    PresignedUploadResponse,
    StorageClassificationEnum,
    StorageProviderProtocol,
    validate_credential_upload,
)


class LocalDiskStorageProvider(StorageProviderProtocol):
    """Filesystem-backed StorageProviderProtocol implementation for local development & testing."""

    def __init__(
        self,
        root_dir: str = "uploads",
        bucket_name: str = "psychhub-local-media",
        default_ttl: int = PRESIGNED_URL_TTL_SECONDS,
    ):
        self.root_path = Path(root_dir).resolve()
        self.root_path.mkdir(parents=True, exist_ok=True)
        self.bucket_name = bucket_name
        self.default_ttl = default_ttl

    def resolve_disk_path(self, storage_ref: str) -> Path:
        prefix = f"r2://{self.bucket_name}/"
        rel = storage_ref
        if storage_ref.startswith("r2://"):
            rel = storage_ref.split("r2://", 1)[1]
            if "/" in rel:
                rel = rel.split("/", 1)[1]
        rel = rel.replace("\\", "/").lstrip("/")
        resolved = (self.root_path / rel).resolve()
        if self.root_path != resolved and self.root_path not in resolved.parents:
            raise ValueError(f"Unsafe storage path traversal rejected: {storage_ref}")
        return resolved

    def write_local_object(self, storage_ref: str, content: bytes) -> Path:
        """Persist bytes to the local storage root matching storage_ref (used by local upload flows & tests)."""
        target = self.resolve_disk_path(storage_ref)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        return target

    async def generate_presigned_upload(
        self, request: PresignedUploadRequest
    ) -> PresignedUploadResponse:
        if request.classification == StorageClassificationEnum.SESSION_RECORDING:
            raise SessionRecordingProhibitedError(
                "Uploading or storing session recordings is strictly prohibited under approved partner requirements."
            )
        if request.classification == StorageClassificationEnum.CREDENTIAL_DOCUMENT:
            validate_credential_upload(request.content_type, request.file_size_bytes)

        sanitized_filename = re.sub(r"[^a-zA-Z0-9_.-]", "_", request.file_name)
        object_key = f"{request.classification.value}/{request.owner_user_id}/{uuid4().hex}_{sanitized_filename}"
        storage_ref = f"r2://{self.bucket_name}/{object_key}"
        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(seconds=self.default_ttl)

        target_path = self.resolve_disk_path(storage_ref)
        target_path.parent.mkdir(parents=True, exist_ok=True)

        return PresignedUploadResponse(
            storage_ref=storage_ref,
            upload_url=f"file://{target_path.as_posix()}?expires={int(expires_at.timestamp())}",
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
        if "session_recording" in request.storage_ref.lower():
            raise SessionRecordingProhibitedError(
                "Accessing or downloading session recordings is strictly prohibited under approved partner requirements."
            )
        target_path = self.resolve_disk_path(request.storage_ref)
        rel = target_path.relative_to(self.root_path).as_posix()
        cls_prefix = rel.split("/", 1)[0] if "/" in rel else "credential_document"
        ttl_seconds = STORAGE_DOWNLOAD_TTL_MAP.get(cls_prefix, self.default_ttl)
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds)
        size = target_path.stat().st_size if target_path.is_file() else 0
        return PresignedDownloadResponse(
            download_url=f"file://{target_path.as_posix()}?expires={int(expires_at.timestamp())}",
            expires_at=expires_at,
            content_type="application/octet-stream",
            file_size_bytes=size,
        )

    async def verify_object_exists(self, storage_ref: str) -> bool:
        try:
            return self.resolve_disk_path(storage_ref).is_file()
        except Exception:
            return False

    async def get_object_metadata(self, storage_ref: str) -> Dict[str, Any]:
        target_path = self.resolve_disk_path(storage_ref)
        if not target_path.is_file():
            raise FileNotFoundError(f"Object not found in local storage: {storage_ref}")
        data = target_path.read_bytes()
        return {
            "size": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "content_type": "application/octet-stream",
        }

    async def delete_object(self, storage_ref: str) -> bool:
        target_path = self.resolve_disk_path(storage_ref)
        if target_path.is_file():
            os.remove(target_path)
            return True
        return False

    async def copy_object(self, source_ref: str, destination_ref: str) -> bool:
        src = self.resolve_disk_path(source_ref)
        dst = self.resolve_disk_path(destination_ref)
        if not src.is_file():
            return False
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        return True
