"""B04 Unit & Integration Tests: Professional Verification & Decoupled Authorization."""
from __future__ import annotations

import uuid
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.app.modules.identity.service import IdentityService
from backend.app.modules.professionals.service import ProfessionalServiceManager
from psychhub_db.models.identity import User, UserRole
from psychhub_db.models.professionals import ProfessionalAuthorization


def _setup_submitted_application(db_session: Session, client: TestClient):
    # Create applicant
    applicant_email = f"applicant_{uuid.uuid4().hex[:8]}@psychhub.co.ke"
    password = "ApplicantPassword123!"
    applicant, _, token = IdentityService.register_user(
        db=db_session,
        email=applicant_email,
        password=password,
        first_name="Dr. David",
        last_name="Kimani",
    )
    IdentityService.verify_email(db_session, token)
    app_login = client.post("/api/v1/auth/login", json={"email": applicant_email, "password": password})
    applicant_headers = {"Authorization": f"Bearer {app_login.json()['session_token']}"}

    # Create compliance officer
    reviewer_email = f"reviewer_{uuid.uuid4().hex[:8]}@psychhub.co.ke"
    reviewer, _, rev_token = IdentityService.register_user(
        db=db_session,
        email=reviewer_email,
        password=password,
        first_name="Officer",
        last_name="Mutua",
    )
    IdentityService.verify_email(db_session, rev_token)
    comp_role = IdentityService._ensure_role(db_session, "compliance_officer")
    db_session.add(UserRole(user_id=reviewer.id, role_id=comp_role.id))
    db_session.flush()
    rev_login = client.post("/api/v1/auth/login", json={"email": reviewer_email, "password": password})
    reviewer_headers = {"Authorization": f"Bearer {rev_login.json()['session_token']}"}

    category = ProfessionalServiceManager.ensure_default_category(db_session)
    app_res = client.post(
        "/api/v1/professionals/applications",
        headers=applicant_headers,
        json={
            "category_id": str(category.id),
            "personal_statement": "Clinical psychiatrist with 12 years hospital experience.",
            "years_of_experience": 12,
        },
    )
    app_id = app_res.json()["id"]

    client.post(
        "/api/v1/professionals/credentials",
        headers=applicant_headers,
        json={
            "credential_type": "medical_license",
            "issuing_authority": "KMPDC",
            "credential_number": f"REG-{uuid.uuid4().hex[:6]}",
            "issue_date": "2026-01-01",
            "expiry_date": "2027-01-01",
            "storage_ref": "credentials/private/kmpdc.pdf",
            "file_name": "kmpdc.pdf",
            "file_size_bytes": 150000,
            "mime_type": "application/pdf",
            "sha256_checksum": "d" * 64,
        },
    )
    client.post(f"/api/v1/professionals/applications/{app_id}/submit", headers=applicant_headers)
    return applicant, applicant_headers, reviewer, reviewer_headers, app_id


class TestB04VerificationAndAuthorization:
    """Tests B04 verification workflow, authorization grant, and decoupled account status invariant."""

    def test_application_claim_and_approval_grants_authorization_and_role(
        self, client: TestClient, db_session: Session
    ):
        """Verifies approving an application grants 1-year ProfessionalAuthorization and 'professional' role."""
        applicant, applicant_headers, _, reviewer_headers, app_id = _setup_submitted_application(db_session, client)

        # Before approval, applicant only has 'client' role
        me_before = client.get("/api/v1/auth/me", headers=applicant_headers).json()
        assert "professional" not in me_before["roles"]

        # Reviewer claims application
        claim_res = client.post(f"/api/v1/compliance/applications/{app_id}/claim", headers=reviewer_headers)
        assert claim_res.status_code == 200
        assert claim_res.json()["status"] == "under_review"

        # Reviewer approves application
        approve_res = client.post(f"/api/v1/compliance/applications/{app_id}/approve", headers=reviewer_headers)
        assert approve_res.status_code == 200
        approve_data = approve_res.json()
        assert approve_data["status"] == "approved"
        assert approve_data["authorization_status"] == "authorized"
        assert approve_data["authorization_id"] is not None

        # After approval, applicant has both 'client' and 'professional' roles
        me_after = client.get("/api/v1/auth/me", headers=applicant_headers).json()
        assert "client" in me_after["roles"]
        assert "professional" in me_after["roles"]

    def test_decoupled_authorization_suspension_and_revocation_preserves_user_account_status(
        self, client: TestClient, db_session: Session
    ):
        """
        CRITICAL INVARIANT: Suspending or revoking professional practice authorization
        must NEVER deactivate users.account_status. The user retains ordinary client login and account access.
        """
        applicant, applicant_headers, _, reviewer_headers, app_id = _setup_submitted_application(db_session, client)

        # Approve application
        client.post(f"/api/v1/compliance/applications/{app_id}/approve", headers=reviewer_headers)
        profile_res = client.get("/api/v1/professionals/me/profile", headers=applicant_headers).json()
        profile_id = profile_res["id"]

        # 1. Suspend professional authorization
        susp_res = client.post(
            f"/api/v1/compliance/authorizations/{profile_id}/suspend?reason=Pending+license+renewal+audit",
            headers=reviewer_headers,
        )
        assert susp_res.status_code == 200
        assert susp_res.json()["authorization_status"] == "suspended"

        # Verify user's account_status in DB and via /auth/me is STILL 'active'
        db_session.refresh(applicant)
        assert applicant.account_status == "active"
        me_res = client.get("/api/v1/auth/me", headers=applicant_headers)
        assert me_res.status_code == 200
        assert me_res.json()["account_status"] == "active"

        # Verify practitioner cannot publish profile while authorization is suspended
        pub_res = client.post("/api/v1/professionals/me/profile/publish", headers=applicant_headers)
        assert pub_res.status_code == 403
        assert pub_res.json()["code"] == "AUTHORIZATION_REQUIRED"

        # 2. Revoke professional authorization
        rev_res = client.post(
            f"/api/v1/compliance/authorizations/{profile_id}/revoke?reason=Statutory+revocation",
            headers=reviewer_headers,
        )
        assert rev_res.status_code == 200
        assert rev_res.json()["authorization_status"] == "revoked"

        # Verify user's account_status is STILL 'active'
        db_session.refresh(applicant)
        assert applicant.account_status == "active"
        me_res_after_revoke = client.get("/api/v1/auth/me", headers=applicant_headers)
        assert me_res_after_revoke.status_code == 200
        assert me_res_after_revoke.json()["account_status"] == "active"
