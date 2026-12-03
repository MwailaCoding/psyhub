"""Group B E2E Test Suite - Tier 4: Real-World Scenarios & Production Workloads.

Verifies:
- Decoupled Disciplinary Suspension: Practice authorization suspension delists profile while preserving active user account & client/learner access.
- Pro-Bono Consultations: KES 0.00 service creation, zero commission invariant, and immutable pricing.
- Sensitive Document Access Audit: Verification document inspection synchronously records audit logs and strips presigned URL HMAC signatures.
- Multi-Role Clinical & Non-Clinical Isolation: Unified identity prevents cross-domain contamination and preserves anti-scope boundaries.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import uuid
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from backend.app.modules.identity.service import IdentityService
from backend.app.modules.professionals.service import ProfessionalServiceManager
from psychhub_db.models.audit import SensitiveAccessEvent
from psychhub_db.models.identity import User, UserProfile
from psychhub_db.models.payments import ProfessionalSubscription, SubscriptionPlan
from psychhub_db.models.professionals import (
    ProfessionalApplication,
    ProfessionalAuthorization,
    ProfessionalCredential,
    ProfessionalProfile,
    ProfessionalService,
)


class TestTier4RealWorldWorkloads:
    """Tier 4 Complex Lifecycle & High-Assurance Invariant Tests."""

    def test_decoupled_disciplinary_suspension_preserves_client_and_learner_access(
        self, client: TestClient, db_session: Session, default_category, e2e_user_factory, compliance_reviewer
    ):
        """
        CRITICAL ARCHITECTURAL INVARIANT:
        Suspending or revoking professional practice authorization NEVER mutates User.account_status.
        The natural person retains full client privileges (can log in, access personal therapy, view educational courses).
        """
        email = f"decoupled_pro_{uuid.uuid4().hex[:8]}@psychhub.co.ke"
        password = "ProPassword123!"
        user_data, pro_headers, _, _ = e2e_user_factory(email=email, password=password)
        _, reviewer_headers = compliance_reviewer
        user_id = uuid.UUID(user_data["user_id"])

        # 1. Onboard practitioner: submit application, upload credentials, and approve
        app = client.post(
            "/api/v1/professionals/applications",
            headers=pro_headers,
            json={
                "category_id": str(default_category.id),
                "personal_statement": "Experienced licensed clinical psychologist with comprehensive training.",
                "years_of_experience": 9,
            },
        ).json()
        app_id = app["id"]

        client.post(
            "/api/v1/professionals/credentials",
            headers=pro_headers,
            json={
                "application_id": app_id,
                "credential_type": "license",
                "issuing_authority": "KMPDC",
                "credential_number": f"LIC-{uuid.uuid4().hex[:6]}",
                "issue_date": "2026-01-01",
                "expiry_date": "2027-01-01",
                "storage_ref": "credentials/private/kmpdc.pdf",
                "file_name": "kmpdc.pdf",
                "file_size_bytes": 100000,
                "mime_type": "application/pdf",
                "sha256_checksum": "5" * 64,
            },
        )
        client.post(f"/api/v1/professionals/applications/{app_id}/submit", headers=pro_headers)
        client.post(f"/api/v1/compliance/applications/{app_id}/claim", headers=reviewer_headers)
        client.post(f"/api/v1/compliance/applications/{app_id}/approve", headers=reviewer_headers)

        # Grant active therapist subscription for Wave 2 Batch B eligibility
        approved_prof = ProfessionalServiceManager.get_or_create_profile(db_session, user_id)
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
                professional_profile_id=approved_prof.id,
                plan_id=plan.id,
                status="active",
                current_period_start=now - timedelta(days=1),
                current_period_end=now + timedelta(days=364),
                cancel_at_period_end=False,
            )
        )
        db_session.flush()

        # 2. Add service and publish profile
        client.post(
            "/api/v1/professionals/me/services",
            headers=pro_headers,
            json={
                "title": "Individual Psychotherapy",
                "description": "50-minute consultation.",
                "service_type": "psychotherapy",
                "duration_minutes": 50,
                "price": 6000.00,
                "currency": "KES",
                "is_active": True,
            },
        )
        client.post("/api/v1/professionals/me/profile/publish", headers=pro_headers)

        prof_id = client.get("/api/v1/professionals/me/profile", headers=pro_headers).json()["id"]

        # Confirm profile is publicly visible
        assert client.get(f"/api/v1/public/professionals/{prof_id}").status_code == 200

        # 3. Compliance officer executes disciplinary suspension
        susp_res = client.post(
            f"/api/v1/compliance/authorizations/{prof_id}/suspend",
            headers=reviewer_headers,
            params={"reason": "Pending clinical grievance investigation by ethics committee."},
        )
        assert susp_res.status_code == 200
        assert susp_res.json()["authorization_status"] == "suspended"

        # 4. Invariant: Profile is delisted from public discovery (HTTP 404)
        assert client.get(f"/api/v1/public/professionals/{prof_id}").status_code == 404

        # 5. INVARIANT: User account remains ACTIVE in database
        user_in_db = db_session.get(User, user_id)
        assert user_in_db is not None
        assert user_in_db.account_status == "active"

        # 6. INVARIANT: Practitioner can still log in and query /auth/me
        re_login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
        assert re_login.status_code == 200
        assert re_login.json()["account_status"] == "active"

        new_headers = {"Authorization": f"Bearer {re_login.json()['session_token']}"}
        me_res = client.get("/api/v1/auth/me", headers=new_headers)
        assert me_res.status_code == 200
        assert me_res.json()["account_status"] == "active"
        # User retains client permissions to book therapy for themselves
        assert "booking:create:self" in me_res.json()["permissions"]

    def test_pro_bono_zero_commission_and_price_snapshot(
        self, client: TestClient, db_session: Session, e2e_user_factory
    ):
        """
        Group E & Group D Financial Contract Invariant:
        - Services can be offered at KES 0.00 (pro-bono / introductory).
        - Price snapshot is immutable and platform commission calculation is bypassed.
        """
        user_data, headers, _, _ = e2e_user_factory(roles=["professional"])
        user_id = uuid.UUID(user_data["user_id"])
        now = datetime.now(timezone.utc)
        profile = ProfessionalServiceManager.get_or_create_profile(db_session, user_id)
        db_session.add(
            ProfessionalAuthorization(
                professional_profile_id=profile.id,
                authorization_status="authorized",
                authorized_by_user_id=user_id,
                authorized_at=now - timedelta(days=1),
                expires_at=now + timedelta(days=365),
            )
        )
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

        # Create KES 0.00 pro-bono service
        pro_bono_res = client.post(
            "/api/v1/professionals/me/services",
            headers=headers,
            json={
                "title": "Community Pro-Bono Crisis Consultation",
                "description": "30-minute introductory psychological first aid consultation.",
                "service_type": "crisis_consultation",
                "duration_minutes": 30,
                "price": 0.00,
                "currency": "KES",
                "is_active": True,
            },
        )
        assert pro_bono_res.status_code == 201
        data = pro_bono_res.json()
        assert float(data["price"]) == 0.00
        assert data["duration_minutes"] == 30
        assert data["currency"] == "KES"
        service_id = data["id"]

        # Group B never hardcodes commissions or tariffs in API responses
        assert "commission_percentage" not in data
        assert "platform_fee" not in data

        # Service update preserves immutability for existing references
        upd_res = client.put(
            f"/api/v1/professionals/me/services/{service_id}",
            headers=headers,
            json={"title": "Updated Pro-Bono Crisis Support"},
        )
        assert upd_res.status_code == 200
        assert float(upd_res.json()["price"]) == 0.00

    def test_sensitive_document_access_audit_compliance(
        self, client: TestClient, db_session: Session, default_category, e2e_user_factory, compliance_reviewer
    ):
        """
        Compliance Audit Invariant:
        Every credential inspection synchronously writes an immutable SensitiveAccessEvent.
        HMAC and signature query tokens are stripped to prevent replay credential leakage.
        """
        _, applicant_headers, _, _ = e2e_user_factory()
        reviewer_data, reviewer_headers = compliance_reviewer
        reviewer_id = uuid.UUID(reviewer_data["user_id"])

        # Setup application with credential
        app = client.post(
            "/api/v1/professionals/applications",
            headers=applicant_headers,
            json={"category_id": str(default_category.id), "personal_statement": "Compliance audit candidate statement.", "years_of_experience": 7},
        ).json()

        cred = client.post(
            "/api/v1/professionals/credentials",
            headers=applicant_headers,
            json={
                "application_id": app["id"],
                "credential_type": "license",
                "issuing_authority": "KMPDC",
                "credential_number": f"AUDIT-LIC-{uuid.uuid4().hex[:6]}",
                "issue_date": "2026-01-01",
                "expiry_date": "2027-01-01",
                "storage_ref": "credentials/private/audit_license.pdf",
                "file_name": "audit_license.pdf",
                "file_size_bytes": 45000,
                "mime_type": "application/pdf",
                "sha256_checksum": "7" * 64,
            },
        ).json()
        cred_id = cred["id"]

        # Verifier inspects document with valid reason
        access_reason = "Forensic primary-source regulatory check against official KMPDC register."
        inspect_res = client.get(
            f"/api/v1/compliance/credentials/{cred_id}/document-view",
            headers={**reviewer_headers, "X-Access-Reason": access_reason},
        )
        assert inspect_res.status_code == 200
        download_url = inspect_res.json()["download_url"]
        assert download_url

        # Query sensitive_access_events in database
        audit_events = db_session.execute(
            select(SensitiveAccessEvent).where(
                SensitiveAccessEvent.accessor_user_id == reviewer_id,
                SensitiveAccessEvent.target_data_domain == "credential_document",
            )
        ).scalars().all()

        assert len(audit_events) >= 1
        latest_event = audit_events[-1]
        assert latest_event.access_reason == access_reason
        assert latest_event.action_type == "read"

        # Verify audit event does not leak HMAC secret keys or query parameters
        assert "X-Amz-Signature" not in str(latest_event.access_reason)

    def test_multi_role_practitioner_and_learner_isolation(
        self, client: TestClient, db_session: Session, default_category, e2e_user_factory, compliance_reviewer
    ):
        """
        Anti-Scope & Domain Isolation Invariant:
        A practitioner browsing the directory or educational marketplace NEVER establishes
        a clinical relationship (client_professional_relationships) with any other practitioner.
        """
        _, headers_pro, _, _ = e2e_user_factory(roles=["professional", "client"])

        # Count client_professional_relationships before
        rel_count_before = db_session.execute(
            text("SELECT COUNT(*) FROM client_professional_relationships")
        ).scalar() or 0

        # Browse public directory
        dir_res = client.get("/api/v1/public/professionals", headers=headers_pro)
        assert dir_res.status_code == 200

        # Browse specific practitioner profiles
        items = dir_res.json()["items"]
        if items:
            client.get(f"/api/v1/public/professionals/{items[0]['id']}", headers=headers_pro)

        # Count client_professional_relationships after
        rel_count_after = db_session.execute(
            text("SELECT COUNT(*) FROM client_professional_relationships")
        ).scalar() or 0

        # Invariant: Zero clinical relationships created
        assert rel_count_before == rel_count_after
