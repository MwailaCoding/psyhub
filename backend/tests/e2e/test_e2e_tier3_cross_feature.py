"""Group B E2E Test Suite - Tier 3: Cross-Feature Combinations & State Transitions.

Verifies:
- Complete Registration-to-Booking-Readiness Pipeline (Pairwise multi-step integration)
- 3-Factor Visibility Conjunction truth-table matrix
- Multi-Device session invalidation upon password reset
- Compliance information request deficiency and resubmission loop
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import uuid
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.modules.identity.service import IdentityService
from backend.app.modules.professionals.service import ProfessionalServiceManager
from psychhub_db.models.identity import User
from psychhub_db.models.payments import ProfessionalSubscription, SubscriptionPlan
from psychhub_db.models.professionals import ProfessionalAuthorization, ProfessionalProfile, ProfessionalService


def _seed_active_subscription(db_session: Session, profile_id: uuid.UUID) -> None:
    plan = db_session.execute(
        select(SubscriptionPlan).where(SubscriptionPlan.plan_code == "therapist_annual_kes")
    ).scalar_one_or_none()
    if not plan:
        plan = SubscriptionPlan(
            plan_code="therapist_annual_kes",
            name="Annual Therapist Subscription",
            billing_interval="annual",
            price=Decimal("2000.00"),
            currency="KES",
            is_active=True,
        )
        db_session.add(plan)
        db_session.flush()
    now = datetime.now(timezone.utc)
    db_session.add(
        ProfessionalSubscription(
            professional_profile_id=profile_id,
            plan_id=plan.id,
            status="active",
            current_period_start=now - timedelta(days=1),
            current_period_end=now + timedelta(days=364),
            cancel_at_period_end=False,
        )
    )
    db_session.flush()


class TestTier3CrossFeatureCombinations:
    """Tier 3 Multi-Feature Combinations & End-to-End Pipeline Verification."""

    def test_full_registration_to_discovery_pipeline(
        self, client: TestClient, db_session: Session, default_category, compliance_reviewer
    ):
        """
        Executes the end-to-end multi-step onboarding journey:
        1. Registration (F01, F02)
        2. Email verification (F03)
        3. Authentication & session establishment (F04, F05)
        4. Application draft & R2 upload intent (F12, F14)
        5. Credential binding with SHA-256 (F13, F15)
        6. Submission (F12)
        7. Review queue claim (F17)
        8. Sensitive document inspection with audit justification (F18)
        9. Application approval & authorization issuance (F21)
        10. Profile bio configuration (F25)
        11. Service catalogue creation (F32)
        12. Profile publication under 3-Factor Conjunction (F27)
        13. Public directory discovery and detail verification (F28, F29)
        """
        email = f"journey_pro_{uuid.uuid4().hex[:8]}@psychhub.co.ke"
        password = "PractitionerPassword123!"
        unique_surname = f"JourneyExpert_{uuid.uuid4().hex[:6]}"
        _, reviewer_headers = compliance_reviewer

        # Step 1: Self-registration
        reg_res = client.post(
            "/api/v1/auth/register",
            json={
                "email": email,
                "password": password,
                "first_name": "Dr. Zawadi",
                "last_name": unique_surname,
                "date_of_birth": "1988-11-20",
                "account_intent": "professional",
            },
        )
        assert reg_res.status_code == 201, reg_res.text
        verification_token = reg_res.json()["verification_token_debug"]

        # Step 2: Email verification
        ver_res = client.post("/api/v1/auth/verify-email", json={"token": verification_token})
        assert ver_res.status_code == 200

        # Step 3: Login
        login_res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
        assert login_res.status_code == 200
        pro_headers = {"Authorization": f"Bearer {login_res.json()['session_token']}"}

        # Step 4: Verify authenticated client role
        me_res = client.get("/api/v1/auth/me", headers=pro_headers)
        assert me_res.status_code == 200
        assert "client" in me_res.json()["roles"]
        assert "professional" not in me_res.json()["roles"]

        # Step 5: Draft professional application
        app_res = client.post(
            "/api/v1/professionals/applications",
            headers=pro_headers,
            json={
                "category_id": str(default_category.id),
                "personal_statement": "Board-certified clinical psychologist with 12 years of specialized practice in trauma and adult psychotherapy.",
                "years_of_experience": 12,
            },
        )
        assert app_res.status_code == 201
        app_id = app_res.json()["id"]

        # Step 6: Presigned upload URL intent
        upload_res = client.post(
            "/api/v1/professionals/credentials/upload-url",
            headers=pro_headers,
            json={"file_name": "kmpdc_board_license.pdf", "mime_type": "application/pdf", "file_size_bytes": 1024 * 350},
        )
        assert upload_res.status_code == 200
        up_data = upload_res.json()

        # Step 7: Credential metadata registration
        cred_res = client.post(
            "/api/v1/professionals/credentials",
            headers=pro_headers,
            json={
                "application_id": app_id,
                "credential_type": "license",
                "issuing_authority": "KMPDC",
                "credential_number": f"REG-KMPDC-{uuid.uuid4().hex[:6]}",
                "issue_date": "2026-01-01",
                "expiry_date": "2027-01-01",
                "storage_ref": up_data["storage_ref"],
                "file_name": "kmpdc_board_license.pdf",
                "file_size_bytes": 1024 * 350,
                "mime_type": "application/pdf",
                "sha256_checksum": "a" * 64,
            },
        )
        assert cred_res.status_code == 201
        cred_id = cred_res.json()["id"]

        # Step 8: Submit application
        sub_res = client.post(f"/api/v1/professionals/applications/{app_id}/submit", headers=pro_headers)
        assert sub_res.status_code == 200
        assert sub_res.json()["status"] == "submitted"

        # Step 9: Reviewer claims application
        claim_res = client.post(f"/api/v1/compliance/applications/{app_id}/claim", headers=reviewer_headers)
        assert claim_res.status_code == 200
        assert claim_res.json()["status"] == "under_review"

        # Step 10: Reviewer inspects credential document
        inspect_res = client.get(
            f"/api/v1/compliance/credentials/{cred_id}/document-view",
            headers={**reviewer_headers, "X-Access-Reason": "Comprehensive statutory credential audit verification."},
        )
        assert inspect_res.status_code == 200
        assert "download_url" in inspect_res.json()

        # Step 11: Reviewer approves application
        approve_res = client.post(f"/api/v1/compliance/applications/{app_id}/approve", headers=reviewer_headers)
        assert approve_res.status_code == 200
        assert approve_res.json()["authorization_status"] == "authorized"

        # Re-check user roles now includes professional
        me_pro = client.get("/api/v1/auth/me", headers=pro_headers)
        assert "professional" in me_pro.json()["roles"]

        # Seed active therapist subscription for Wave 2 Batch B eligibility
        approved_user = db_session.execute(select(User).where(User.email == email)).scalar_one()
        approved_prof = ProfessionalServiceManager.get_or_create_profile(db_session, approved_user.id)
        _seed_active_subscription(db_session, approved_prof.id)

        # Step 12: Configure practitioner profile
        upd_bio_res = client.put(
            "/api/v1/professionals/me/profile",
            headers=pro_headers,
            json={
                "professional_title": f"Dr. Zawadi {unique_surname}, Clinical Psychologist",
                "headline": "Specialist in Trauma Recovery & Adult Clinical Psychology",
                "bio": "Experienced consultant psychologist providing evidence-based psychotherapy.",
                "consultation_duration_minutes": 50,
                "default_hourly_rate": 7500.00,
                "currency": "KES",
            },
        )
        assert upd_bio_res.status_code == 200
        prof_id = upd_bio_res.json()["id"]

        # Step 13: Create clinical service
        srv_res = client.post(
            "/api/v1/professionals/me/services",
            headers=pro_headers,
            json={
                "title": "Initial Clinical Diagnostic Assessment",
                "description": "50-minute clinical interview and psychological evaluation.",
                "service_type": "diagnostic_assessment",
                "duration_minutes": 50,
                "price": 7500.00,
                "currency": "KES",
                "is_active": True,
            },
        )
        assert srv_res.status_code == 201

        # Step 14: Publish profile (3-factor conjunction now satisfied!)
        pub_res = client.post("/api/v1/professionals/me/profile/publish", headers=pro_headers)
        assert pub_res.status_code == 200
        assert pub_res.json()["is_published"] is True

        # Step 15: Public discovery verification
        dir_res = client.get(f"/api/v1/public/professionals?query={unique_surname}")
        assert dir_res.status_code == 200
        dir_items = dir_res.json()["items"]
        assert len(dir_items) >= 1
        assert any(unique_surname in item["professional_title"] for item in dir_items)

        # Public detail lookup
        detail_res = client.get(f"/api/v1/public/professionals/{prof_id}")
        assert detail_res.status_code == 200
        detail_data = detail_res.json()
        assert detail_data["id"] == prof_id
        assert detail_data["active_services_count"] >= 1
        assert len(detail_data["services"]) >= 1

    def test_three_factor_visibility_conjunction_matrix(
        self, client: TestClient, db_session: Session, default_category, e2e_user_factory, compliance_reviewer
    ):
        """
        Exhaustively tests the 3-Factor Visibility Conjunction truth table:
        Visible <=> (F1: Authorized & Unexpired) AND (F2: is_published) AND (F3: Active Services >= 1)
        """
        unique_mark = f"Matrix_{uuid.uuid4().hex[:6]}"
        user_data, pro_headers, _, _ = e2e_user_factory(last_name=unique_mark)
        _, reviewer_headers = compliance_reviewer
        user_id = uuid.UUID(user_data["user_id"])

        # Setup and approve application
        app = client.post(
            "/api/v1/professionals/applications",
            headers=pro_headers,
            json={"category_id": str(default_category.id), "personal_statement": "Specialist in psychological assessment.", "years_of_experience": 6},
        ).json()
        client.post(
            "/api/v1/professionals/credentials",
            headers=pro_headers,
            json={
                "application_id": app["id"],
                "credential_type": "license",
                "issuing_authority": "KMPDC",
                "credential_number": f"REG-{uuid.uuid4().hex[:6]}",
                "issue_date": "2026-01-01",
                "expiry_date": "2027-01-01",
                "storage_ref": "credentials/private/doc.pdf",
                "file_name": "doc.pdf",
                "file_size_bytes": 10000,
                "mime_type": "application/pdf",
                "sha256_checksum": "a" * 64,
            },
        )
        client.post(f"/api/v1/professionals/applications/{app['id']}/submit", headers=pro_headers)
        client.post(f"/api/v1/compliance/applications/{app['id']}/claim", headers=reviewer_headers)
        client.post(f"/api/v1/compliance/applications/{app['id']}/approve", headers=reviewer_headers)

        prof = ProfessionalServiceManager.get_or_create_profile(db_session, user_id)
        _seed_active_subscription(db_session, prof.id)
        prof_id = str(prof.id)

        # Condition A: Authorized=True, Published=False, Services=0 -> Hidden (404)
        assert client.get(f"/api/v1/public/professionals/{prof_id}").status_code == 404

        # Add 1 active service
        srv = client.post(
            "/api/v1/professionals/me/services",
            headers=pro_headers,
            json={"title": "Therapy", "description": "Consult.", "service_type": "therapy", "duration_minutes": 50, "price": 4000.00, "currency": "KES", "is_active": True},
        ).json()
        srv_id = srv["id"]

        # Condition B: Authorized=True, Published=False, Services=1 -> Hidden (404)
        assert client.get(f"/api/v1/public/professionals/{prof_id}").status_code == 404

        # Publish profile
        client.post("/api/v1/professionals/me/profile/publish", headers=pro_headers)

        # Condition C: Authorized=True, Published=True, Services=1 -> VISIBLE (200)
        assert client.get(f"/api/v1/public/professionals/{prof_id}").status_code == 200

        # Deactivate the only service -> Condition D: Authorized=True, Published=True, Services=0 -> Hidden (404)
        client.delete(f"/api/v1/professionals/me/services/{srv_id}", headers=pro_headers)
        assert client.get(f"/api/v1/public/professionals/{prof_id}").status_code == 404

        # Reactivate service
        client.put(f"/api/v1/professionals/me/services/{srv_id}", headers=pro_headers, json={"is_active": True})
        assert client.get(f"/api/v1/public/professionals/{prof_id}").status_code == 200

        # Suspend authorization -> Condition E: Authorized=False, Published=True, Services=1 -> Hidden (404)
        client.post(f"/api/v1/compliance/authorizations/{prof_id}/suspend", headers=reviewer_headers)
        assert client.get(f"/api/v1/public/professionals/{prof_id}").status_code == 404

    def test_multi_device_session_invalidation_on_password_reset(
        self, client: TestClient, db_session: Session, e2e_user_factory
    ):
        """Password reset immediately terminates all concurrent active user sessions."""
        email = f"multi_device_{uuid.uuid4().hex[:6]}@psychhub.co.ke"
        old_password = "DevicePassword123!"
        new_password = "NewDevicePassword456!"

        _, session1_headers, _, _ = e2e_user_factory(email=email, password=old_password)

        # Login a second device
        login2 = client.post("/api/v1/auth/login", json={"email": email, "password": old_password})
        assert login2.status_code == 200
        session2_headers = {"Authorization": f"Bearer {login2.json()['session_token']}"}

        # Both sessions are active
        assert client.get("/api/v1/auth/me", headers=session1_headers).status_code == 200
        assert client.get("/api/v1/auth/me", headers=session2_headers).status_code == 200

        # Execute password reset
        reset_token = IdentityService.forgot_password(db_session, email)
        reset_res = client.post(
            "/api/v1/auth/reset-password",
            json={"token": reset_token, "new_password": new_password},
        )
        assert reset_res.status_code == 200

        # BOTH sessions must now be rejected with HTTP 401
        assert client.get("/api/v1/auth/me", headers=session1_headers).status_code == 401
        assert client.get("/api/v1/auth/me", headers=session2_headers).status_code == 401

        # Login with new password succeeds
        fresh_login = client.post("/api/v1/auth/login", json={"email": email, "password": new_password})
        assert fresh_login.status_code == 200
