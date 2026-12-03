"""B05 Unit & Integration Tests: Professional Profiles & Public Discovery (3-Factor Conjunction)."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import uuid
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.modules.identity.service import IdentityService
from backend.app.modules.professionals.service import ProfessionalServiceManager
from psychhub_db.models.identity import UserRole
from psychhub_db.models.payments import ProfessionalSubscription, SubscriptionPlan
from psychhub_db.models.professionals import ProfessionalAuthorization, ProfessionalProfile


def _create_authorized_professional(db_session: Session, client: TestClient, last_name: str = "Kamau"):
    email = f"prof_{uuid.uuid4().hex[:8]}@psychhub.co.ke"
    password = "ProfPassword123!"
    user, _, token = IdentityService.register_user(
        db=db_session,
        email=email,
        password=password,
        first_name="Dr. Faith",
        last_name=last_name,
        date_of_birth=date(1990, 1, 1),
    )
    IdentityService.verify_email(db_session, token)

    # Create reviewer to approve
    rev_email = f"rev_{uuid.uuid4().hex[:8]}@psychhub.co.ke"
    rev, _, rev_token = IdentityService.register_user(
        db=db_session,
        email=rev_email,
        password=password,
        first_name="Rev",
        last_name="Admin",
        date_of_birth=date(1985, 1, 1),
    )
    IdentityService.verify_email(db_session, rev_token)
    comp_role = IdentityService._ensure_role(db_session, "compliance_officer")
    db_session.add(UserRole(user_id=rev.id, role_id=comp_role.id))
    db_session.flush()

    cat = ProfessionalServiceManager.ensure_default_category(db_session)
    app = ProfessionalServiceManager.create_or_update_application(
        db=db_session,
        user_id=user.id,
        category_id=cat.id,
        personal_statement="Specialist in cognitive behavioral therapy and adolescent mental health.",
        years_of_experience=8,
    )
    ProfessionalServiceManager.register_credential(
        db=db_session,
        user_id=user.id,
        credential_type="license",
        issuing_authority="KMPDC",
        credential_number=f"KMPDC-{uuid.uuid4().hex[:6]}",
        issue_date=datetime.now(timezone.utc).date(),
        expiry_date=(datetime.now(timezone.utc) + timedelta(days=365)).date(),
        storage_ref="credentials/private/secret_license.pdf",
        file_name="secret_license.pdf",
        file_size_bytes=123456,
        mime_type="application/pdf",
        sha256_checksum="e" * 64,
    )
    ProfessionalServiceManager.submit_application(db_session, app.id, user.id)
    ProfessionalServiceManager.approve_application(db_session, app.id, rev.id)

    profile = db_session.execute(
        select(ProfessionalProfile).where(ProfessionalProfile.user_id == user.id)
    ).scalar_one()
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
            professional_profile_id=profile.id,
            plan_id=plan.id,
            status="active",
            current_period_start=now - timedelta(days=1),
            current_period_end=now + timedelta(days=364),
            cancel_at_period_end=False,
        )
    )
    db_session.flush()

    login_res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    headers = {"Authorization": f"Bearer {login_res.json()['session_token']}"}
    return user, headers, rev


class TestB05ProfilesAndDiscovery:
    """Tests B05 profile management, publication rules, 3-Factor Visibility Conjunction, and privacy."""

    def test_three_factor_visibility_conjunction_and_privacy_isolation(
        self, client: TestClient, db_session: Session
    ):
        """
        Verifies the 3-Factor Visibility Conjunction:
        1. authorization_status == 'authorized' AND expires_at > now()
        2. is_published == True
        3. active_services_count >= 1
        And verifies zero private credential or verification data leaks in public payloads.
        """
        unique_marker = f"UniqueSpecialist_{uuid.uuid4().hex[:6]}"
        user, headers, reviewer = _create_authorized_professional(db_session, client, last_name=unique_marker)

        # Update profile details
        upd_res = client.put(
            "/api/v1/professionals/me/profile",
            headers=headers,
            json={
                "professional_title": f"Dr. Faith {unique_marker}",
                "headline": "CBT & Trauma Specialist",
                "bio": "Dedicated clinical psychologist practicing in Nairobi.",
                "consultation_duration_minutes": 50,
                "default_hourly_rate": "4500.00",
                "currency": "KES",
            },
        )
        assert upd_res.status_code == 200
        profile_id = upd_res.json()["id"]

        # Factor 3 missing: Attempting to publish with 0 active services -> 422 NO_ACTIVE_SERVICES
        pub_fail = client.post("/api/v1/professionals/me/profile/publish", headers=headers)
        assert pub_fail.status_code == 422
        assert pub_fail.json()["code"] == "NO_ACTIVE_SERVICES"

        # Directory search must NOT return this profile yet
        dir_before = client.get(f"/api/v1/public/professionals?query={unique_marker}").json()
        assert dir_before["pagination"]["total_items"] == 0

        # Add 1 active service
        svc_res = client.post(
            "/api/v1/professionals/me/services",
            headers=headers,
            json={
                "title": "Individual CBT Session",
                "description": "50-minute individual psychotherapy session.",
                "service_type": "individual_therapy",
                "duration_minutes": 50,
                "price": "4500.00",
                "currency": "KES",
                "is_active": True,
            },
        )
        assert svc_res.status_code == 201
        service_id = svc_res.json()["id"]

        # Still unpublished -> not in public directory
        dir_unpub = client.get(f"/api/v1/public/professionals?query={unique_marker}").json()
        assert dir_unpub["pagination"]["total_items"] == 0

        # Publish profile -> now all 3 factors hold!
        pub_ok = client.post("/api/v1/professionals/me/profile/publish", headers=headers)
        assert pub_ok.status_code == 200
        assert pub_ok.json()["is_published"] is True

        # Public directory search now returns the practitioner
        dir_after = client.get(f"/api/v1/public/professionals?query={unique_marker}").json()
        assert dir_after["pagination"]["total_items"] == 1
        item = dir_after["items"][0]
        assert item["id"] == profile_id
        assert item["active_services_count"] == 1

        # Public detail endpoint works and includes active services, but ZERO private credential fields
        detail_res = client.get(f"/api/v1/public/professionals/{profile_id}")
        assert detail_res.status_code == 200
        detail_data = detail_res.json()
        assert len(detail_data["services"]) == 1
        serialized_detail = str(detail_data)
        assert "secret_license.pdf" not in serialized_detail
        assert "storage_ref" not in serialized_detail
        assert "credential_number" not in serialized_detail

        # Test dynamic loss of Factor 3: Deactivating the only service removes profile from public discovery
        client.delete(f"/api/v1/professionals/me/services/{service_id}", headers=headers)
        dir_no_svc = client.get(f"/api/v1/public/professionals?query={unique_marker}").json()
        assert dir_no_svc["pagination"]["total_items"] == 0
        detail_no_svc = client.get(f"/api/v1/public/professionals/{profile_id}")
        assert detail_no_svc.status_code == 404

        # Re-activate service -> back in public directory
        client.put(
            f"/api/v1/professionals/me/services/{service_id}",
            headers=headers,
            json={"is_active": True},
        )
        assert client.get(f"/api/v1/public/professionals?query={unique_marker}").json()["pagination"]["total_items"] == 1

        # Test dynamic loss of Factor 1 (Authorization Expiry): Setting expires_at in the past hides profile immediately
        auth_record = db_session.execute(
            select(ProfessionalAuthorization).where(
                ProfessionalAuthorization.professional_profile_id == uuid.UUID(profile_id)
            )
        ).scalar_one()
        auth_record.expires_at = datetime.now(timezone.utc) - timedelta(days=1)
        db_session.flush()

        dir_expired = client.get(f"/api/v1/public/professionals?query={unique_marker}").json()
        assert dir_expired["pagination"]["total_items"] == 0
        detail_expired = client.get(f"/api/v1/public/professionals/{profile_id}")
        assert detail_expired.status_code == 404
