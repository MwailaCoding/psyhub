"""B03 Unit & Integration Tests: Professional Applications, Private R2 Storage & Sensitive Access Auditing."""
from __future__ import annotations

import hashlib
import uuid
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.modules.identity.service import IdentityService
from backend.app.modules.professionals.service import ProfessionalServiceManager
from psychhub_db.models.audit import SensitiveAccessEvent
from psychhub_db.models.identity import UserRole


class TestB03ApplicationsAndEvidence:
    """Tests B03 application lifecycle, R2 upload validation, and sensitive credential access logs."""

    def _create_authenticated_user(self, client: TestClient, db: Session, roles=None):
        email = f"b03_{uuid.uuid4().hex[:8]}@psychhub.co.ke"
        password = "ValidPassword123!"
        user, _, token = IdentityService.register_user(
            db=db,
            email=email,
            password=password,
            first_name="Applicant",
            last_name="Doctor",
        )
        IdentityService.verify_email(db, token)
        if roles:
            for r_name in roles:
                r_obj = IdentityService._ensure_role(db, r_name)
                db.add(UserRole(user_id=user.id, role_id=r_obj.id))
            db.flush()

        login_res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
        session_token = login_res.json()["session_token"]
        return user, {"Authorization": f"Bearer {session_token}"}

    def test_application_draft_upload_and_submission_lifecycle(self, client: TestClient, db_session: Session):
        user, headers = self._create_authenticated_user(client, db_session)
        cat = ProfessionalServiceManager.ensure_default_category(db_session)

        # 1. Create Draft Application
        app_res = client.post(
            "/api/v1/professionals/applications",
            headers=headers,
            json={
                "category_id": str(cat.id),
                "personal_statement": "Experienced clinical psychologist specializing in trauma and mood disorders.",
                "years_of_experience": 7,
            },
        )
        assert app_res.status_code == 201, app_res.text
        app_id = app_res.json()["id"]
        assert app_res.json()["status"] == "draft"

        # 2. Attempting to submit without uploaded credentials fails with 422 MISSING_MANDATORY_CREDENTIALS
        sub_fail = client.post(f"/api/v1/professionals/applications/{app_id}/submit", headers=headers)
        assert sub_fail.status_code == 422
        assert sub_fail.json()["code"] == "MISSING_MANDATORY_CREDENTIALS"

        # 3. Request R2 Presigned Upload URL
        up_res = client.post(
            "/api/v1/professionals/credentials/upload-url",
            headers=headers,
            json={
                "file_name": "kmpdc_license.pdf",
                "mime_type": "application/pdf",
                "file_size_bytes": 1_048_576,
            },
        )
        assert up_res.status_code == 200
        storage_ref = up_res.json()["storage_ref"]
        assert any(k in storage_ref for k in ("credential_document", "credentials"))

        # 4. Register Credential Metadata (Zero binary in PostgreSQL)
        checksum = hashlib.sha256(b"synthetic_pdf_content").hexdigest()
        cred_res = client.post(
            "/api/v1/professionals/credentials",
            headers=headers,
            json={
                "credential_type": "statutory_license",
                "issuing_authority": "Kenya Counsellors and Psychologists Board",
                "credential_number": "KCPB-2026-9981",
                "issue_date": "2025-01-01",
                "expiry_date": "2027-12-31",
                "storage_ref": storage_ref,
                "file_name": "kmpdc_license.pdf",
                "file_size_bytes": 1_048_576,
                "mime_type": "application/pdf",
                "sha256_checksum": checksum,
            },
        )
        assert cred_res.status_code == 201
        cred_id = cred_res.json()["id"]
        assert cred_res.json()["verification_status"] == "pending"

        # 5. Submit Application -> succeeds and transitions to 'submitted'
        sub_ok = client.post(f"/api/v1/professionals/applications/{app_id}/submit", headers=headers)
        assert sub_ok.status_code == 200
        assert sub_ok.json()["status"] == "submitted"

        # 6. Creating another application while one is 'submitted' fails with 409 ACTIVE_APPLICATION_EXISTS
        dup_app = client.post(
            "/api/v1/professionals/applications",
            headers=headers,
            json={
                "category_id": str(cat.id),
                "personal_statement": "Duplicate application attempt while one is active.",
                "years_of_experience": 7,
            },
        )
        assert dup_app.status_code == 409
        assert dup_app.json()["code"] == "ACTIVE_APPLICATION_EXISTS"

    def test_upload_url_rejects_oversized_or_disallowed_mime(self, client: TestClient, db_session: Session):
        _, headers = self._create_authenticated_user(client, db_session)

        # Disallowed MIME (.exe)
        bad_mime = client.post(
            "/api/v1/professionals/credentials/upload-url",
            headers=headers,
            json={
                "file_name": "malware.exe",
                "mime_type": "application/x-msdownload",
                "file_size_bytes": 1024,
            },
        )
        assert bad_mime.status_code == 422

        # Oversized (> 20MB)
        too_large = client.post(
            "/api/v1/professionals/credentials/upload-url",
            headers=headers,
            json={
                "file_name": "huge.pdf",
                "mime_type": "application/pdf",
                "file_size_bytes": 25_000_000,
            },
        )
        assert too_large.status_code == 422

    def test_sensitive_credential_document_view_requires_reason_and_logs_audit(
        self, client: TestClient, db_session: Session
    ):
        """Verifies credential inspection enforces >=10 char X-Access-Reason and writes SensitiveAccessEvent."""
        applicant, app_headers = self._create_authenticated_user(client, db_session)
        verifier, ver_headers = self._create_authenticated_user(
            client, db_session, roles=["compliance_officer"]
        )

        # Applicant registers a credential
        checksum = hashlib.sha256(b"degree_cert").hexdigest()
        cred_res = client.post(
            "/api/v1/professionals/credentials",
            headers=app_headers,
            json={
                "credential_type": "degree_certificate",
                "issuing_authority": "University of Nairobi",
                "credential_number": "UON-MED-4412",
                "issue_date": "2020-09-01",
                "expiry_date": "2030-09-01",
                "storage_ref": f"credentials/{applicant.id}/degree.pdf",
                "file_name": "degree.pdf",
                "file_size_bytes": 512000,
                "mime_type": "application/pdf",
                "sha256_checksum": checksum,
            },
        )
        cred_id = cred_res.json()["id"]

        # 1. Verifier requests document view WITHOUT X-Access-Reason -> 400/422 INVALID_AUDIT_JUSTIFICATION
        no_reason_res = client.get(
            f"/api/v1/compliance/credentials/{cred_id}/document-view",
            headers=ver_headers,
        )
        assert no_reason_res.status_code in (400, 422)
        assert no_reason_res.json()["code"] == "INVALID_AUDIT_JUSTIFICATION"

        # 2. Verifier requests with short reason (<10 chars) -> 400/422
        short_reason_res = client.get(
            f"/api/v1/compliance/credentials/{cred_id}/document-view",
            headers={**ver_headers, "X-Access-Reason": "check"},
        )
        assert short_reason_res.status_code in (400, 422)

        # 3. Verifier requests with valid >=10 char reason -> 200 OK + SensitiveAccessEvent logged
        valid_reason = "Primary source verification against KCPB registry for onboarding"
        ok_res = client.get(
            f"/api/v1/compliance/credentials/{cred_id}/document-view",
            headers={**ver_headers, "X-Access-Reason": valid_reason},
        )
        assert ok_res.status_code == 200
        assert "download_url" in ok_res.json()
        assert ok_res.json()["expires_in_seconds"] == 900

        # Verify SensitiveAccessEvent exists in database
        stmt = select(SensitiveAccessEvent).where(
            SensitiveAccessEvent.accessor_user_id == verifier.id,
            SensitiveAccessEvent.target_data_domain == "credential_document",
        )
        audit_row = db_session.execute(stmt).scalar_one_or_none()
        assert audit_row is not None
        assert audit_row.access_reason == valid_reason
