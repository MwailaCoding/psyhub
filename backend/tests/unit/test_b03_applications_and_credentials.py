"""B03 Unit & Integration Tests: Professional Applications & Credential Evidence."""
from __future__ import annotations

import uuid
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.modules.identity.service import IdentityService
from backend.app.modules.professionals.service import ProfessionalServiceManager
from psychhub_db.models.audit import SensitiveAccessEvent
from psychhub_db.models.identity import UserRole


def _create_verified_user(db_session: Session, client: TestClient, role_names: list[str] | None = None):
    email = f"b03_{uuid.uuid4().hex[:8]}@psychhub.co.ke"
    password = "TestPassword123!"
    user, _, token = IdentityService.register_user(
        db=db_session,
        email=email,
        password=password,
        first_name="Dr. Grace",
        last_name="Wanjiru",
    )
    IdentityService.verify_email(db_session, token)
    if role_names:
        for rname in role_names:
            role = IdentityService._ensure_role(db_session, rname)
            db_session.add(UserRole(user_id=user.id, role_id=role.id))
        db_session.flush()
    login_res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    session_token = login_res.json()["session_token"]
    return user, {"Authorization": f"Bearer {session_token}"}


class TestB03ApplicationsAndCredentials:
    """Tests B03 professional onboarding application lifecycle and private credential evidence."""

    def test_application_draft_and_missing_credential_submission_guard(
        self, client: TestClient, db_session: Session
    ):
        """Verifies draft creation and ensures application cannot be submitted with 0 credentials."""
        _, headers = _create_verified_user(db_session, client)
        category = ProfessionalServiceManager.ensure_default_category(db_session)

        # 1. Create draft application
        res = client.post(
            "/api/v1/professionals/applications",
            headers=headers,
            json={
                "category_id": str(category.id),
                "personal_statement": "Experienced clinical psychologist specializing in trauma recovery.",
                "years_of_experience": 7,
            },
        )
        assert res.status_code == 201
        app_data = res.json()
        assert app_data["status"] == "draft"
        app_id = app_data["id"]

        # 2. Attempting to submit without any uploaded credential must fail with 422 MISSING_MANDATORY_CREDENTIALS
        sub_res = client.post(f"/api/v1/professionals/applications/{app_id}/submit", headers=headers)
        assert sub_res.status_code == 422
        assert sub_res.json()["code"] == "MISSING_MANDATORY_CREDENTIALS"

    def test_credential_upload_url_registration_and_submission(
        self, client: TestClient, db_session: Session
    ):
        """Verifies presigned R2 upload URL generation, metadata registration, and submission locking."""
        _, headers = _create_verified_user(db_session, client)
        category = ProfessionalServiceManager.ensure_default_category(db_session)

        # Create draft
        app_res = client.post(
            "/api/v1/professionals/applications",
            headers=headers,
            json={
                "category_id": str(category.id),
                "personal_statement": "Board certified clinical psychologist with 10 years practice.",
                "years_of_experience": 10,
            },
        )
        app_id = app_res.json()["id"]

        # Request 15-minute presigned upload URL
        url_res = client.post(
            "/api/v1/professionals/credentials/upload-url",
            headers=headers,
            json={
                "file_name": "kmpdc_license_2026.pdf",
                "mime_type": "application/pdf",
                "file_size_bytes": 512_000,
            },
        )
        assert url_res.status_code == 200
        upload_data = url_res.json()
        assert any(k in upload_data["upload_url"] for k in ("credential_document/", "credentials/"))
        assert upload_data["expires_in_seconds"] == 900
        storage_ref = upload_data["storage_ref"]

        # Register credential metadata (no raw binary stored in PostgreSQL)
        cred_res = client.post(
            "/api/v1/professionals/credentials",
            headers=headers,
            json={
                "credential_type": "practicing_license",
                "issuing_authority": "Kenya Medical Practitioners and Dentists Council (KMPDC)",
                "credential_number": f"KMPDC-{uuid.uuid4().hex[:6].upper()}",
                "issue_date": "2026-01-01",
                "expiry_date": "2027-01-01",
                "storage_ref": storage_ref,
                "file_name": "kmpdc_license_2026.pdf",
                "file_size_bytes": 512_000,
                "mime_type": "application/pdf",
                "sha256_checksum": "a" * 64,
            },
        )
        assert cred_res.status_code == 201
        cred_data = cred_res.json()
        assert cred_data["verification_status"] == "pending"
        assert cred_data["storage_ref"] == storage_ref

        # Submit application -> transitions to 'submitted'
        sub_res = client.post(f"/api/v1/professionals/applications/{app_id}/submit", headers=headers)
        assert sub_res.status_code == 200
        assert sub_res.json()["status"] == "submitted"
        assert sub_res.json()["submitted_at"] is not None

        # Attempting to create another draft while submitted is active -> 409 Conflict
        dup_res = client.post(
            "/api/v1/professionals/applications",
            headers=headers,
            json={
                "category_id": str(category.id),
                "personal_statement": "Attempting duplicate application while submitted.",
                "years_of_experience": 10,
            },
        )
        assert dup_res.status_code == 409
        assert dup_res.json()["code"] == "ACTIVE_APPLICATION_EXISTS"

    def test_information_request_and_resubmission_lifecycle(
        self, client: TestClient, db_session: Session
    ):
        """Verifies compliance reviewer can request information and applicant can update & resubmit."""
        _, applicant_headers = _create_verified_user(db_session, client)
        _, reviewer_headers = _create_verified_user(db_session, client, role_names=["compliance_officer"])
        category = ProfessionalServiceManager.ensure_default_category(db_session)

        # Applicant creates draft, registers credential, and submits
        app_id = client.post(
            "/api/v1/professionals/applications",
            headers=applicant_headers,
            json={
                "category_id": str(category.id),
                "personal_statement": "Initial personal statement for compliance review.",
                "years_of_experience": 4,
            },
        ).json()["id"]

        client.post(
            "/api/v1/professionals/credentials",
            headers=applicant_headers,
            json={
                "credential_type": "license",
                "issuing_authority": "KMPDC",
                "credential_number": f"LIC-{uuid.uuid4().hex[:6]}",
                "issue_date": "2026-01-01",
                "expiry_date": "2027-01-01",
                "storage_ref": "credentials/test/lic.pdf",
                "file_name": "lic.pdf",
                "file_size_bytes": 10240,
                "mime_type": "application/pdf",
                "sha256_checksum": "b" * 64,
            },
        )
        client.post(f"/api/v1/professionals/applications/{app_id}/submit", headers=applicant_headers)

        # Reviewer claims and requests additional information
        client.post(f"/api/v1/compliance/applications/{app_id}/claim", headers=reviewer_headers)
        req_info_res = client.post(
            f"/api/v1/compliance/applications/{app_id}/request-info?notes=Please+upload+higher+resolution+scan",
            headers=reviewer_headers,
        )
        assert req_info_res.status_code == 200
        assert req_info_res.json()["status"] == "information_requested"

        # Applicant updates personal statement and resubmits
        upd_res = client.post(
            "/api/v1/professionals/applications",
            headers=applicant_headers,
            json={
                "category_id": str(category.id),
                "personal_statement": "Updated personal statement with high-res scan attached.",
                "years_of_experience": 5,
            },
        )
        assert upd_res.status_code == 201
        assert upd_res.json()["id"] == app_id

        resub_res = client.post(f"/api/v1/professionals/applications/{app_id}/submit", headers=applicant_headers)
        assert resub_res.status_code == 200
        assert resub_res.json()["status"] == "submitted"

    def test_sensitive_credential_document_access_requires_justification_and_audits(
        self, client: TestClient, db_session: Session
    ):
        """Verifies X-Access-Reason >= 10 chars is enforced and synchronously writes to sensitive_access_events."""
        _, applicant_headers = _create_verified_user(db_session, client)
        reviewer, reviewer_headers = _create_verified_user(db_session, client, role_names=["compliance_officer"])

        cred_res = client.post(
            "/api/v1/professionals/credentials",
            headers=applicant_headers,
            json={
                "credential_type": "board_certificate",
                "issuing_authority": "Kenya Counsellors and Psychologists Board",
                "credential_number": f"KCPB-{uuid.uuid4().hex[:6]}",
                "issue_date": "2026-01-01",
                "expiry_date": "2027-01-01",
                "storage_ref": "credentials/private/cert_01.pdf",
                "file_name": "cert_01.pdf",
                "file_size_bytes": 204800,
                "mime_type": "application/pdf",
                "sha256_checksum": "c" * 64,
            },
        )
        cred_id = cred_res.json()["id"]

        # 1. Missing X-Access-Reason -> 400/422 Bad Request or Unprocessable
        no_reason_res = client.get(
            f"/api/v1/compliance/credentials/{cred_id}/document-view",
            headers=reviewer_headers,
        )
        assert no_reason_res.status_code in (400, 422)

        # 2. Too short X-Access-Reason (< 10 chars) -> 400/422 Bad Request or Unprocessable
        short_headers = {**reviewer_headers, "X-Access-Reason": "TooShort"}
        short_res = client.get(
            f"/api/v1/compliance/credentials/{cred_id}/document-view",
            headers=short_headers,
        )
        assert short_res.status_code in (400, 422)

        # 3. Valid X-Access-Reason (>= 10 chars) -> 200 OK + presigned download URL + SensitiveAccessEvent row
        valid_reason = "Primary source verification of KCPB statutory board certificate"
        valid_headers = {**reviewer_headers, "X-Access-Reason": valid_reason}
        ok_res = client.get(
            f"/api/v1/compliance/credentials/{cred_id}/document-view",
            headers=valid_headers,
        )
        assert ok_res.status_code == 200
        view_data = ok_res.json()
        assert "download_url" in view_data
        assert "credentials/private/cert_01.pdf" in view_data["download_url"]
        assert view_data["expires_in_seconds"] == 900

        # Verify synchronous audit record in sensitive_access_events
        event = db_session.execute(
            select(SensitiveAccessEvent).where(
                SensitiveAccessEvent.accessor_user_id == reviewer.id,
                SensitiveAccessEvent.target_data_domain == "credential_document",
            )
        ).scalar_one_or_none()
        assert event is not None
        assert event.access_reason == valid_reason
