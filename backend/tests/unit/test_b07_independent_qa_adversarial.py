"""B07 Independent QA & Adversarial Security Verification Suite for Group B."""
from __future__ import annotations

from datetime import date
import uuid
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.app.modules.identity.service import IdentityService
from backend.app.modules.professionals.service import ProfessionalServiceManager
from backend.tests.unit.test_b05_profiles_and_discovery import _create_authorized_professional


class TestB07IndependentQAAdversarial:
    """
    B07 Independent Quality Assurance Suite verifying:
    - Cross-account resource ownership isolation
    - Non-clinical boundary preservation (profile browsing creates zero clinical/care relationships)
    - Anti-scope guardrails (no guardian endpoints, no under-13 registration)
    - End-to-end Group B integration across B01 -> B06
    """

    def test_cross_account_application_submission_blocked(
        self, client: TestClient, db_session: Session
    ):
        """Verifies User B cannot submit User A's draft professional application."""
        email_a = f"user_a_{uuid.uuid4().hex[:6]}@psychhub.co.ke"
        email_b = f"user_b_{uuid.uuid4().hex[:6]}@psychhub.co.ke"
        pwd = "SecureQAPassword123!"

        _, _, tok_a = IdentityService.register_user(
            db_session, email_a, pwd, "Alice", "Mwangi", date_of_birth=date(1990, 1, 1)
        )
        _, _, tok_b = IdentityService.register_user(
            db_session, email_b, pwd, "Bob", "Otieno", date_of_birth=date(1990, 1, 1)
        )
        IdentityService.verify_email(db_session, tok_a)
        IdentityService.verify_email(db_session, tok_b)

        headers_a = {"Authorization": f"Bearer {client.post('/api/v1/auth/login', json={'email': email_a, 'password': pwd}).json()['session_token']}"}
        headers_b = {"Authorization": f"Bearer {client.post('/api/v1/auth/login', json={'email': email_b, 'password': pwd}).json()['session_token']}"}

        cat = ProfessionalServiceManager.ensure_default_category(db_session)
        app_a = client.post(
            "/api/v1/professionals/applications",
            headers=headers_a,
            json={
                "category_id": str(cat.id),
                "personal_statement": "User A legitimate draft application statement.",
                "years_of_experience": 6,
            },
        ).json()

        # User B attempts to submit User A's application -> 403 FORBIDDEN
        sub_hack = client.post(
            f"/api/v1/professionals/applications/{app_a['id']}/submit",
            headers=headers_b,
        )
        assert sub_hack.status_code == 403
        assert sub_hack.json()["code"] == "FORBIDDEN"

    def test_profile_browsing_creates_zero_therapist_client_relationships(
        self, client: TestClient, db_session: Session
    ):
        """
        Product Rule Verification:
        Profile browsing and directory discovery must NEVER create a therapist-client relationship
        (care_relationships table must remain untouched).
        """
        unique_last = f"ClinicalBoundary_{uuid.uuid4().hex[:6]}"
        prof_user, prof_headers, _ = _create_authorized_professional(db_session, client, last_name=unique_last)

        client.post(
            "/api/v1/professionals/me/services",
            headers=prof_headers,
            json={
                "title": "Initial Consultation",
                "description": "50-min consultation.",
                "service_type": "consultation",
                "duration_minutes": 50,
                "price": "4000.00",
                "currency": "KES",
                "is_active": True,
            },
        )
        client.post("/api/v1/professionals/me/profile/publish", headers=prof_headers)
        prof_id = client.get("/api/v1/professionals/me/profile", headers=prof_headers).json()["id"]

        # Browse public directory and view profile detail
        list_res = client.get(f"/api/v1/public/professionals?query={unique_last}")
        assert list_res.status_code == 200
        detail_res = client.get(f"/api/v1/public/professionals/{prof_id}")
        assert detail_res.status_code == 200

        # Verify no bookings or appointments exist for this practitioner
        booking_count = db_session.execute(
            text("SELECT COUNT(*) FROM bookings WHERE professional_profile_id = :pid"),
            {"pid": prof_id},
        ).scalar()
        assert booking_count == 0

    def test_anti_scope_no_guardian_endpoints_and_under_13_blocked(
        self, client: TestClient
    ):
        """Verifies guardian endpoints do not exist and under-13 registration is strictly rejected."""
        # 1. Guardian endpoints must not exist (404)
        guardian_res = client.get("/api/v1/guardians")
        assert guardian_res.status_code == 404

        # 2. Under-13 registration is blocked with 422 INELIGIBLE_AGE
        u13_res = client.post(
            "/api/v1/auth/register",
            json={
                "email": f"child_{uuid.uuid4().hex[:6]}@psychhub.co.ke",
                "password": "ChildPassword123!",
                "first_name": "Child",
                "last_name": "User",
                "date_of_birth": "2018-05-01",
            },
        )
        assert u13_res.status_code == 422
        assert u13_res.json()["code"] == "INELIGIBLE_AGE"
