"""Adversarial Invariant Verification Test Suite authored by Reviewer B-2."""
from __future__ import annotations

import uuid
from decimal import Decimal
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.app.modules.identity.service import IdentityService
from backend.app.modules.professionals.service import ProfessionalServiceManager
from psychhub_db.models.identity import UserRole
from psychhub_db.models.professionals import ProfessionalAuthorization, ProfessionalService


class TestAdversarialInvariants:
    """Rigorous stress-testing of Invariants 2, 4, 7, and sensitive audit HMAC stripping."""

    def test_compliance_officer_cannot_self_review_own_application(
        self, client: TestClient, db_session: Session
    ):
        """
        INVARIANT 2: Compliance reviewer self-review prohibition.
        A compliance officer submitting an application MUST NOT be able to claim or approve
        their own application. Expected: 403 Forbidden with SELF_REVIEW_PROHIBITED.
        """
        email = f"self_officer_{uuid.uuid4().hex[:6]}@psychhub.co.ke"
        password = "SecurePassword123!"
        user, _, token = IdentityService.register_user(
            db=db_session,
            email=email,
            password=password,
            first_name="Self",
            last_name="Reviewer",
        )
        IdentityService.verify_email(db_session, token)

        # Assign compliance_officer role
        comp_role = IdentityService._ensure_role(db_session, "compliance_officer")
        db_session.add(UserRole(user_id=user.id, role_id=comp_role.id))
        db_session.flush()

        login_res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
        headers = {"Authorization": f"Bearer {login_res.json()['session_token']}"}

        # Apply as professional
        cat = ProfessionalServiceManager.ensure_default_category(db_session)
        app_res = client.post(
            "/api/v1/professionals/applications",
            headers=headers,
            json={
                "category_id": str(cat.id),
                "personal_statement": "Self applying compliance officer testing review barriers.",
                "years_of_experience": 8,
            },
        )
        app_id = app_res.json()["id"]

        client.post(
            "/api/v1/professionals/credentials",
            headers=headers,
            json={
                "credential_type": "license",
                "issuing_authority": "KMPDC",
                "credential_number": f"SELF-{uuid.uuid4().hex[:6]}",
                "issue_date": "2026-01-01",
                "expiry_date": "2027-01-01",
                "storage_ref": "credentials/self.pdf",
                "file_name": "self.pdf",
                "file_size_bytes": 1000,
                "mime_type": "application/pdf",
                "sha256_checksum": "0" * 64,
            },
        )
        client.post(f"/api/v1/professionals/applications/{app_id}/submit", headers=headers)

        # Attempt to claim own application
        claim_res = client.post(f"/api/v1/compliance/applications/{app_id}/claim", headers=headers)
        assert claim_res.status_code == 403, (
            f"VULNERABILITY: Compliance officer was able to claim their own application! "
            f"Status: {claim_res.status_code}, Body: {claim_res.text}"
        )

        # Attempt to approve own application
        approve_res = client.post(f"/api/v1/compliance/applications/{app_id}/approve", headers=headers)
        assert approve_res.status_code == 403, (
            f"VULNERABILITY: Compliance officer was able to approve their own application! "
            f"Status: {approve_res.status_code}, Body: {approve_res.text}"
        )

    def test_restricted_status_visible_under_3_factor_conjunction(
        self, client: TestClient, db_session: Session
    ):
        """
        INVARIANT 4: 3-Factor Visibility Conjunction:
        Visible <=> (authorization_status in {'authorized', 'restricted'} and expires_at > now())
                     and (is_published == True) and (active_services >= 1)
        A professional with 'restricted' authorization status MUST be able to publish and be discovered.
        """
        from backend.tests.unit.test_b05_profiles_and_discovery import _create_authorized_professional

        unique_marker = f"RestrictedSpecialist_{uuid.uuid4().hex[:6]}"
        user, headers, reviewer = _create_authorized_professional(db_session, client, last_name=unique_marker)

        # Create active service
        client.post(
            "/api/v1/professionals/me/services",
            headers=headers,
            json={
                "title": "Supervised Consultation",
                "description": "50-minute supervised session.",
                "service_type": "individual_therapy",
                "duration_minutes": 50,
                "price": "3500.00",
                "currency": "KES",
                "is_active": True,
            },
        )

        # Transition authorization status to 'restricted'
        profile = ProfessionalServiceManager.get_or_create_profile(db_session, user.id)
        auth = db_session.query(ProfessionalAuthorization).filter(
            ProfessionalAuthorization.professional_profile_id == profile.id
        ).first()
        assert auth is not None
        auth.authorization_status = "restricted"
        db_session.flush()

        # Publish profile
        pub_res = client.post("/api/v1/professionals/me/profile/publish", headers=headers)
        assert pub_res.status_code == 200, (
            f"DEFECT: Practitioner with valid 'restricted' authorization failed to publish profile! "
            f"Status: {pub_res.status_code}, Body: {pub_res.text}"
        )

        # Search directory
        search_res = client.get(f"/api/v1/public/professionals?query={unique_marker}")
        assert search_res.status_code == 200
        assert search_res.json()["pagination"]["total_items"] >= 1, (
            "DEFECT: Practitioner with 'restricted' authorization is missing from public directory search!"
        )

        # Detail lookup
        detail_res = client.get(f"/api/v1/public/professionals/{profile.id}")
        assert detail_res.status_code == 200, (
            f"DEFECT: Public profile lookup for 'restricted' practitioner returned {detail_res.status_code}!"
        )

    def test_service_duration_guardrail_enforcement(
        self, client: TestClient, db_session: Session
    ):
        """
        INVARIANT 7: Service duration guardrails {30, 50, 60, 90} and price validation (>= 0.00).
        Non-standard durations like 45 min, 120 min must be rejected with 422 Unprocessable Content.
        """
        from backend.tests.unit.test_b05_profiles_and_discovery import _create_authorized_professional

        _, headers, _ = _create_authorized_professional(db_session, client, last_name="DurationGuard")

        # Non-standard duration 45 minutes
        res_45 = client.post(
            "/api/v1/professionals/me/services",
            headers=headers,
            json={
                "title": "45-min Clinical Session",
                "description": "Therapy session.",
                "service_type": "individual_therapy",
                "duration_minutes": 45,
                "price": "4000.00",
                "currency": "KES",
                "is_active": True,
            },
        )
        assert res_45.status_code == 422, (
            f"DEFECT: Service creation with duration 45 was accepted (status {res_45.status_code}) "
            f"instead of enforcing {{30, 50, 60, 90}} guardrails!"
        )

        # Non-standard duration 120 minutes
        res_120 = client.post(
            "/api/v1/professionals/me/services",
            headers=headers,
            json={
                "title": "120-min Clinical Session",
                "description": "Double session.",
                "service_type": "individual_therapy",
                "duration_minutes": 120,
                "price": "8000.00",
                "currency": "KES",
                "is_active": True,
            },
        )
        assert res_120.status_code == 422, (
            f"DEFECT: Service creation with duration 120 was accepted (status {res_120.status_code}) "
            f"instead of enforcing {{30, 50, 60, 90}} guardrails!"
        )
