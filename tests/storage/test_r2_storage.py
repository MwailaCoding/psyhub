"""Comprehensive Tests for A06 Object Storage Foundation (Cloudflare R2 & Mock Adapter).

Clearly distinguishes:
1. Mocked R2 Tests (Hermetic unit & adapter tests using MockStorageService and mocked boto3 client)
2. Live Cloudflare R2 Tests (Requires live R2 credentials via R2_LIVE_TEST=1 environment variable)
"""

from __future__ import annotations

import asyncio
import hashlib
import os
import uuid
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest

from app.core.storage import (
    CloudflareR2StorageService,
    IStorageService,
    MockStorageService,
    PresignedDownloadRequest,
    PresignedUploadRequest,
    StorageClassificationEnum,
    StorageObjectNotFoundError,
    StorageSettings,
    StorageValidationError,
)


# =====================================================================
# PART 1: HERMETIC MOCKED R2 STORAGE TESTS
# =====================================================================


class TestMockedR2Storage:
    """Hermetic tests verifying storage abstraction, private access, TTLs, and metadata separation."""

    def test_protocol_conformance(self):
        """Verify both MockStorageService and CloudflareR2StorageService satisfy IStorageService."""
        mock_svc = MockStorageService()
        r2_svc = CloudflareR2StorageService()
        assert isinstance(mock_svc, IStorageService)
        assert isinstance(r2_svc, IStorageService)

    def test_presigned_upload_and_checksum_binding_mock(self):
        """Verify presigned upload generates canonical r2:// URI and binds SHA-256 checksum."""
        svc = MockStorageService(bucket_name="psychhub-private")
        owner_id = uuid.uuid4()
        sample_hash = hashlib.sha256(b"credential-pdf-content").hexdigest()

        req = PresignedUploadRequest(
            classification=StorageClassificationEnum.CREDENTIAL_DOCUMENT,
            file_name="license_certificate.pdf",
            content_type="application/pdf",
            file_size_bytes=2048,
            sha256_checksum=sample_hash,
            owner_user_id=owner_id,
        )

        resp = asyncio.run(svc.generate_presigned_upload(req))
        assert resp.storage_ref.startswith("r2://psychhub-private/credential_document/")
        assert resp.storage_ref.endswith(".pdf")
        assert resp.required_headers["Content-Type"] == "application/pdf"
        assert resp.required_headers["x-amz-checksum-sha256"] == sample_hash
        assert resp.max_size_bytes == 2048

    def test_presigned_upload_rejects_disallowed_mime_type(self):
        """Verify disallowed executable MIME types are rejected with StorageValidationError."""
        svc = MockStorageService()
        sample_hash = hashlib.sha256(b"malicious-exe").hexdigest()

        req = PresignedUploadRequest(
            classification=StorageClassificationEnum.CREDENTIAL_DOCUMENT,
            file_name="payload.exe",
            content_type="application/x-msdownload",
            file_size_bytes=1024,
            sha256_checksum=sample_hash,
            owner_user_id=uuid.uuid4(),
        )

        with pytest.raises(StorageValidationError, match="not permitted"):
            asyncio.run(svc.generate_presigned_upload(req))

    def test_tiered_presigned_download_ttls(self):
        """Verify short-lived presigned download URLs enforce strict classification TTLs."""
        svc = MockStorageService(bucket_name="psychhub-private")
        user_id = uuid.uuid4()
        sample_hash = hashlib.sha256(b"evidence").hexdigest()

        async def _verify_ttl(classification: StorageClassificationEnum, content_type: str, expected_ttl: int):
            up_req = PresignedUploadRequest(
                classification=classification,
                file_name="record.pdf",
                content_type=content_type,
                file_size_bytes=512,
                sha256_checksum=sample_hash,
                owner_user_id=user_id,
            )
            up_resp = await svc.generate_presigned_upload(up_req)

            now = datetime.now(timezone.utc)
            dl_req = PresignedDownloadRequest(
                storage_ref=up_resp.storage_ref,
                requester_user_id=user_id,
                purpose_reason="Authorized audit verification",
            )
            dl_resp = await svc.generate_presigned_download(dl_req)

            actual_ttl = (dl_resp.expires_at - now).total_seconds()
            assert abs(actual_ttl - expected_ttl) < 5
            assert f"X-Amz-Expires={expected_ttl}" in dl_resp.download_url

        asyncio.run(_verify_ttl(StorageClassificationEnum.SAFEGUARDING_EVIDENCE, "application/pdf", 300))
        asyncio.run(_verify_ttl(StorageClassificationEnum.CLINICAL_INTAKE, "application/pdf", 600))
        asyncio.run(_verify_ttl(StorageClassificationEnum.CREDENTIAL_DOCUMENT, "application/pdf", 900))
        asyncio.run(_verify_ttl(StorageClassificationEnum.PUBLIC_RESOURCE, "application/pdf", 86400))

    def test_metadata_separation_from_object_bytes(self):
        """Verify object metadata can be queried independently without fetching object bytes."""
        svc = MockStorageService(bucket_name="psychhub-private")
        storage_ref = "r2://psychhub-private/credential_document/sample.pdf"
        raw_bytes = b"%PDF-1.7 simulated binary payload"

        svc.put_mock_bytes(storage_ref, raw_bytes, content_type="application/pdf")

        async def _run():
            assert await svc.verify_object_exists(storage_ref) is True
            meta = await svc.get_object_metadata(storage_ref)
            assert meta.storage_ref == storage_ref
            assert meta.content_type == "application/pdf"
            assert meta.content_length == len(raw_bytes)
            assert meta.sha256_checksum == hashlib.sha256(raw_bytes).hexdigest()

            # Stream bytes separately
            chunks = []
            async for chunk in svc.get_stream(storage_ref):
                chunks.append(chunk)
            assert b"".join(chunks) == raw_bytes

            # Copy and delete
            dest_ref = "r2://psychhub-quarantine/credential_document/sample.pdf"
            assert await svc.copy_object(storage_ref, dest_ref) is True
            assert await svc.verify_object_exists(dest_ref) is True

            assert await svc.delete_object(storage_ref) is True
            assert await svc.verify_object_exists(storage_ref) is False

        asyncio.run(_run())

    def test_cloudflare_r2_adapter_with_mocked_boto3_client(self):
        """Verify CloudflareR2StorageService S3v4 configuration, auto region, and boto3 calls."""
        settings = StorageSettings(
            account_id="test_cf_account",
            access_key_id="test_key_id",
            bucket_name="psychhub-r2-prod",
            use_mock=False,
        )
        r2_service = CloudflareR2StorageService(settings=settings)
        assert r2_service.settings.endpoint_url == "https://test_cf_account.r2.cloudflarestorage.com"

        mock_s3 = MagicMock()
        mock_s3.generate_presigned_url.return_value = "https://test_cf_account.r2.cloudflarestorage.com/signed-url"
        mock_s3.head_object.return_value = {
            "ContentType": "application/pdf",
            "ContentLength": 4096,
            "ETag": '"etag12345"',
            "LastModified": datetime.now(timezone.utc),
            "ChecksumSHA256": "a" * 64,
            "Metadata": {"uploaded_by": "user1"},
        }

        with patch.object(r2_service, "_get_client", return_value=mock_s3):
            async def _run():
                # 1. Presigned Upload
                up_req = PresignedUploadRequest(
                    classification=StorageClassificationEnum.SAFEGUARDING_EVIDENCE,
                    file_name="evidence.pdf",
                    content_type="application/pdf",
                    file_size_bytes=4096,
                    sha256_checksum="a" * 64,
                    owner_user_id=uuid.uuid4(),
                )
                up_resp = await r2_service.generate_presigned_upload(up_req)
                assert up_resp.storage_ref.startswith("r2://psychhub-r2-prod/safeguarding_evidence/")
                mock_s3.generate_presigned_url.assert_called_once()
                call_kwargs = mock_s3.generate_presigned_url.call_args[1]
                assert call_kwargs["ClientMethod"] == "put_object"
                assert call_kwargs["Params"]["ChecksumSHA256"] == "a" * 64

                # 2. Presigned Download (Safeguarding = 300s TTL)
                mock_s3.generate_presigned_url.reset_mock()
                dl_req = PresignedDownloadRequest(
                    storage_ref=up_resp.storage_ref,
                    requester_user_id=uuid.uuid4(),
                    purpose_reason="Case investigation",
                )
                dl_resp = await r2_service.generate_presigned_download(dl_req)
                assert dl_resp.file_size_bytes == 4096
                dl_call_kwargs = mock_s3.generate_presigned_url.call_args[1]
                assert dl_call_kwargs["ExpiresIn"] == 300

                # 3. Object Metadata
                meta = await r2_service.get_object_metadata(up_resp.storage_ref)
                assert meta.content_length == 4096
                assert meta.etag == "etag12345"

            asyncio.run(_run())


# =====================================================================
# PART 2: LIVE CLOUDFLARE R2 INTEGRATION TESTS (OPT-IN)
# =====================================================================


@pytest.mark.skipif(
    os.environ.get("R2_LIVE_TEST") != "1",
    reason="Live R2 integration test skipped; set R2_LIVE_TEST=1 with valid R2 credentials to run against live Cloudflare R2.",
)
class TestLiveCloudflareR2Storage:
    """Real Cloudflare R2 integration tests executed only when live R2 credentials are provided."""

    def test_live_r2_presigned_upload_and_head(self):
        settings = StorageSettings(use_mock=False)
        r2_service = CloudflareR2StorageService(settings=settings)
        sample_hash = hashlib.sha256(b"live-test").hexdigest()

        req = PresignedUploadRequest(
            classification=StorageClassificationEnum.CREDENTIAL_DOCUMENT,
            file_name="live_check.pdf",
            content_type="application/pdf",
            file_size_bytes=9,
            sha256_checksum=sample_hash,
            owner_user_id=uuid.uuid4(),
        )
        resp = asyncio.run(r2_service.generate_presigned_upload(req))
        assert resp.upload_url.startswith("https://")
