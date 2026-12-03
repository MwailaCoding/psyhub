"""Adversarial Stress-Testing Suite by Challenger B2.

Covers:
1. Decoupled Identity & Practice Authorization (Suspension, Expiry, Account Status Invariant)
2. 3-Factor Visibility Conjunction Truth Table (Exhaustive Permutations)
3. Anti-Scope Clinical Relationship Barrier (Zero unwanted ClientProfessionalRelationship rows)
4. Pro-Bono & Financial Boundaries (KES 0.00 booking, zero commission deduction, zero hardcoded financial logic)
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import os
import re
import uuid
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from backend.app.modules.identity.service import IdentityService
from backend.app.modules.professionals.service import ProfessionalServiceManager
from psychhub_db.models.bookings import Booking
from psychhub_db.models.engagements import ClientProfessionalRelationship
from psychhub_db.models.identity import User, UserRole
from psychhub_db.models.payments import ProfessionalSubscription, SubscriptionPlan
from psychhub_db.models.professionals import (
    ProfessionalAuthorization,
    ProfessionalProfile,
    ProfessionalService,
)


def _setup_authorized_practitioner_with_reviewer(
    db_session: Session,
    client: TestClient,
    last_name_suffix: str = "Test",
):
    """Helper to set up an applicant, compliance reviewer, and approved authorization."""
    pwd = "SecurePassword123!"
    rand_hex = uuid.uuid4().hex[:8]

    # 1. Register and verify applicant
    prof_email = f"dr_{last_name_suffix.lower()}_{rand_hex}@psychhub.co.ke"
    prof_user, _, prof_token = IdentityService.register_user(
        db=db_session,
        email=prof_email,
        password=pwd,
        first_name="Dr. Jane",
        last_name=f"Practitioner_{last_name_suffix}",
        date_of_birth=date(1990, 1, 1),
    )
    IdentityService.verify_email(db_session, prof_token)
    prof_login = client.post("/api/v1/auth/login", json={"email": prof_email, "password": pwd})
    prof_headers = {"Authorization": f"Bearer {prof_login.json()['session_token']}"}

    # 2. Register and verify compliance reviewer
    rev_email = f"reviewer_{rand_hex}@psychhub.co.ke"
    rev_user, _, rev_token = IdentityService.register_user(
        db=db_session,
        email=rev_email,
        password=pwd,
        first_name="Compliance",
        last_name="Reviewer",
        date_of_birth=date(1985, 1, 1),
    )
    IdentityService.verify_email(db_session, rev_token)
    comp_role = IdentityService._ensure_role(db_session, "compliance_officer")
    db_session.add(UserRole(user_id=rev_user.id, role_id=comp_role.id))
    db_session.flush()
    rev_login = client.post("/api/v1/auth/login", json={"email": rev_email, "password": pwd})
    rev_headers = {"Authorization": f"Bearer {rev_login.json()['session_token']}"}

    # 3. Create category, application, and credential
    cat = ProfessionalServiceManager.ensure_default_category(db_session)
    app = ProfessionalServiceManager.create_or_update_application(
        db=db_session,
        user_id=prof_user.id,
        category_id=cat.id,
        personal_statement="Board certified psychotherapist with clinical license.",
        years_of_experience=10,
    )
    ProfessionalServiceManager.register_credential(
        db=db_session,
        user_id=prof_user.id,
        credential_type="medical_license",
        issuing_authority="KMPDC",
        credential_number=f"KMPDC-{rand_hex}",
        issue_date=datetime.now(timezone.utc).date(),
        expiry_date=(datetime.now(timezone.utc) + timedelta(days=365)).date(),
        storage_ref="credentials/private/valid_license.pdf",
        file_name="valid_license.pdf",
        file_size_bytes=102400,
        mime_type="application/pdf",
        sha256_checksum="a" * 64,
    )
    ProfessionalServiceManager.submit_application(db_session, app.id, prof_user.id)
    ProfessionalServiceManager.approve_application(db_session, app.id, rev_user.id)

    # Refresh prof headers after role grant
    prof_login_after = client.post("/api/v1/auth/login", json={"email": prof_email, "password": pwd})
    prof_headers = {"Authorization": f"Bearer {prof_login_after.json()['session_token']}"}

    profile = ProfessionalServiceManager.get_or_create_profile(db_session, prof_user.id)
    auth = db_session.execute(
        select(ProfessionalAuthorization).where(
            ProfessionalAuthorization.professional_profile_id == profile.id
        )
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

    return prof_user, prof_headers, rev_user, rev_headers, profile, auth, pwd


class TestChallengerB2AdversarialSuite:
    """Adversarial challenge test suite for Group B deliverables."""

    def test_decoupled_identity_and_practice_authorization_suspension_and_expiry(
        self, client: TestClient, db_session: Session
    ):
        """
        Challenge 1: Decoupled Identity & Practice Authorization.
        - Create authorized practitioner with active service.
        - Publish profile and verify directory presence.
        - Trigger practice suspension (POST /api/v1/compliance/authorizations/{id}/suspend).
        - Assert authorization_status is 'suspended' and profile.is_published is False.
        - CRUCIAL ASSERTION: Assert users.account_status strictly remains 'active'.
        - Assert suspended practitioner can still log in, view account, and access client services.
        - Simulate license expiration: assert authorization_status is 'expired',
          is_published is False, users.account_status remains 'active', and public discovery returns 404.
        """
        user, prof_headers, rev_user, rev_headers, profile, auth, pwd = (
            _setup_authorized_practitioner_with_reviewer(db_session, client, last_name_suffix="Decoupled")
        )

        # 1. Practitioner adds active service
        svc_res = client.post(
            "/api/v1/professionals/me/services",
            headers=prof_headers,
            json={
                "title": "Clinical Psychotherapy Assessment",
                "description": "Standard 50-minute clinical psychology intake session.",
                "service_type": "individual_therapy",
                "duration_minutes": 50,
                "price": "6000.00",
                "currency": "KES",
                "is_active": True,
            },
        )
        assert svc_res.status_code == 201
        service_id = svc_res.json()["id"]

        # 2. Publish profile
        pub_res = client.post("/api/v1/professionals/me/profile/publish", headers=prof_headers)
        assert pub_res.status_code == 200
        assert pub_res.json()["is_published"] is True

        # Verify discovery before suspension
        search_res = client.get("/api/v1/public/professionals?query=Decoupled")
        assert search_res.status_code == 200
        assert search_res.json()["pagination"]["total_items"] == 1

        # 3. Disciplinary Practice Suspension
        susp_res = client.post(
            f"/api/v1/compliance/authorizations/{profile.id}/suspend?reason=Pending+disciplinary+ethics+inquiry",
            headers=rev_headers,
        )
        assert susp_res.status_code == 200
        assert susp_res.json()["authorization_status"] == "suspended"

        # Database state verification
        db_session.refresh(auth)
        db_session.refresh(profile)
        db_session.refresh(user)

        assert auth.authorization_status == "suspended"
        assert profile.is_published is False

        # CRUCIAL ASSERTION: Identity lifecycle is decoupled from practice authorization
        assert user.account_status == "active", (
            f"VIOLATION: User account_status was mutated to '{user.account_status}'! Must remain 'active'."
        )

        # 4. Assert suspended practitioner can still log in
        login_res = client.post(
            "/api/v1/auth/login",
            json={"email": user.email, "password": pwd},
        )
        assert login_res.status_code == 200, "Suspended practitioner was wrongfully blocked from logging in!"
        new_token = login_res.json()["session_token"]
        new_headers = {"Authorization": f"Bearer {new_token}"}

        # 5. Assert suspended practitioner can view their account
        me_res = client.get("/api/v1/auth/me", headers=new_headers)
        assert me_res.status_code == 200
        assert me_res.json()["account_status"] == "active"
        assert "client" in me_res.json()["roles"]

        # 6. Assert suspended practitioner can access client services
        # (e.g. browsing the public directory as a seeker of care)
        dir_res = client.get("/api/v1/public/professionals", headers=new_headers)
        assert dir_res.status_code == 200

        # Assert practitioner cannot republish while suspended
        repub_res = client.post("/api/v1/professionals/me/profile/publish", headers=new_headers)
        assert repub_res.status_code == 403
        assert repub_res.json()["code"] == "AUTHORIZATION_REQUIRED"

        # 7. Simulate license expiration
        auth.expires_at = datetime.now(timezone.utc) - timedelta(days=2)
        auth.authorization_status = "expired"
        db_session.flush()

        db_session.refresh(auth)
        db_session.refresh(profile)
        db_session.refresh(user)

        assert auth.authorization_status == "expired"
        assert profile.is_published is False

        # CRUCIAL ASSERTION: Identity lifecycle remains active after license expiration
        assert user.account_status == "active", (
            f"VIOLATION: User account_status was altered to '{user.account_status}' upon expiry! Must remain 'active'."
        )

        # Discovery MUST hide expired practitioner
        detail_res = client.get(f"/api/v1/public/professionals/{profile.id}")
        assert detail_res.status_code == 404, "Expired practitioner was leaked in public detail endpoint!"

        search_expired = client.get("/api/v1/public/professionals?query=Decoupled")
        assert search_expired.json()["pagination"]["total_items"] == 0

        # Login and /auth/me still strictly work
        me_after_expiry = client.get("/api/v1/auth/me", headers=new_headers)
        assert me_after_expiry.status_code == 200
        assert me_after_expiry.json()["account_status"] == "active"

    def test_authorization_endpoint_id_parameter_contract_probe(
        self, client: TestClient, db_session: Session
    ):
        """
        Adversarial probe on /api/v1/compliance/authorizations/{id}/suspend:
        Tests whether the endpoint accepts the authorization's primary key (auth.id)
        versus the profile_id. Documents contract observation.
        """
        user, _, _, rev_headers, profile, auth, _ = _setup_authorized_practitioner_with_reviewer(
            db_session, client, last_name_suffix="ParamProbe"
        )

        # Attempting to call /authorizations/{auth.id}/suspend passing auth.id
        probe_auth_id = client.post(
            f"/api/v1/compliance/authorizations/{auth.id}/suspend?reason=Probe+auth+id",
            headers=rev_headers,
        )
        # Note: The route parameter is named {profile_id} and queries professional_profile_id == profile_id.
        # Passing auth.id directly yields 404.
        assert probe_auth_id.status_code == 404

        # Calling with profile.id succeeds
        probe_profile_id = client.post(
            f"/api/v1/compliance/authorizations/{profile.id}/suspend?reason=Probe+profile+id",
            headers=rev_headers,
        )
        assert probe_profile_id.status_code == 200
        assert probe_profile_id.json()["authorization_status"] == "suspended"

    def test_three_factor_visibility_conjunction_truth_table_exhaustive(
        self, client: TestClient, db_session: Session
    ):
        """
        Challenge 2: 3-Factor Visibility Conjunction Truth Table.
        Public discovery requires:
        - Factor 1: authorization_status == 'authorized' AND expires_at > now()
        - Factor 2: is_published == True
        - Factor 3: active_services_count >= 1

        Exhaustive test permutations:
        1. Authorized (True) + Published (True) + Active Services (0) -> HIDDEN (HTTP 404)
        2. Authorized (True) + Published (True) + Active Services (>=1) -> VISIBLE (HTTP 200)
        3. Authorized (False) + Published (True) + Active Services (>=1) -> HIDDEN (HTTP 404)
        4. Expired (True) + Published (True) + Active Services (>=1) -> HIDDEN (HTTP 404)
        5. Authorized (True) + Published (False) + Active Services (>=1) -> HIDDEN (HTTP 404)
        6. Revoked (True) + Published (True) + Active Services (>=1) -> HIDDEN (HTTP 404)
        7. Suspended (True) + Published (True) + Active Services (>=1) -> HIDDEN (HTTP 404)
        8. Expired (True) + Published (False) + Active Services (0) -> HIDDEN (HTTP 404)
        """
        unique_marker = f"TruthTable_{uuid.uuid4().hex[:6]}"
        user, prof_headers, _, _, profile, auth, _ = _setup_authorized_practitioner_with_reviewer(
            db_session, client, last_name_suffix=unique_marker
        )

        # Update title so search query can uniquely target this profile
        profile.professional_title = f"Dr. {unique_marker}"
        db_session.flush()

        # Helper to query public endpoints
        def _check_visibility() -> tuple[int, int]:
            detail_res = client.get(f"/api/v1/public/professionals/{profile.id}")
            search_res = client.get(f"/api/v1/public/professionals?query={unique_marker}")
            search_count = search_res.json()["pagination"]["total_items"]
            return detail_res.status_code, search_count

        now = datetime.now(timezone.utc)
        future = now + timedelta(days=365)
        past = now - timedelta(days=10)

        # Permutation 1: Authorized (True) + Published (True) + Active Services (0) -> HIDDEN (HTTP 404)
        auth.authorization_status = "authorized"
        auth.expires_at = future
        profile.is_published = True
        # Ensure 0 active services
        db_session.execute(
            select(ProfessionalService).where(ProfessionalService.professional_profile_id == profile.id)
        )
        db_session.flush()
        status_code, count = _check_visibility()
        assert status_code == 404, f"Perm 1 Failed: Expected 404, got {status_code}"
        assert count == 0, f"Perm 1 Failed: Expected 0 in search, got {count}"

        # Permutation 2: Authorized (True) + Published (True) + Active Services (>=1) -> VISIBLE (HTTP 200)
        svc = ProfessionalService(
            professional_profile_id=profile.id,
            title="Individual Therapy",
            description="50-minute session",
            service_type="individual_therapy",
            duration_minutes=50,
            price=Decimal("4500.00"),
            currency="KES",
            is_active=True,
        )
        db_session.add(svc)
        db_session.flush()
        status_code, count = _check_visibility()
        assert status_code == 200, f"Perm 2 Failed: Expected 200, got {status_code}"
        assert count == 1, f"Perm 2 Failed: Expected 1 in search, got {count}"

        # Permutation 3: Authorized (False, status='pending') + Published (True) + Active Services (>=1) -> HIDDEN (HTTP 404)
        auth.authorization_status = "pending"
        auth.expires_at = future
        profile.is_published = True
        db_session.flush()
        status_code, count = _check_visibility()
        assert status_code == 404, f"Perm 3 Failed: Expected 404, got {status_code}"
        assert count == 0, f"Perm 3 Failed: Expected 0 in search, got {count}"

        # Permutation 4: Expired (True) + Published (True) + Active Services (>=1) -> HIDDEN (HTTP 404)
        auth.authorization_status = "authorized"
        auth.expires_at = past
        profile.is_published = True
        db_session.flush()
        status_code, count = _check_visibility()
        assert status_code == 404, f"Perm 4 Failed: Expected 404, got {status_code}"
        assert count == 0, f"Perm 4 Failed: Expected 0 in search, got {count}"

        # Permutation 5: Authorized (True) + Published (False) + Active Services (>=1) -> HIDDEN (HTTP 404)
        auth.authorization_status = "authorized"
        auth.expires_at = future
        profile.is_published = False
        db_session.flush()
        status_code, count = _check_visibility()
        assert status_code == 404, f"Perm 5 Failed: Expected 404, got {status_code}"
        assert count == 0, f"Perm 5 Failed: Expected 0 in search, got {count}"

        # Permutation 6: Revoked (True) + Published (True) + Active Services (>=1) -> HIDDEN (HTTP 404)
        auth.authorization_status = "revoked"
        auth.expires_at = future
        profile.is_published = True
        db_session.flush()
        status_code, count = _check_visibility()
        assert status_code == 404, f"Perm 6 Failed: Expected 404, got {status_code}"
        assert count == 0, f"Perm 6 Failed: Expected 0 in search, got {count}"

        # Permutation 7: Suspended (True) + Published (True) + Active Services (>=1) -> HIDDEN (HTTP 404)
        auth.authorization_status = "suspended"
        auth.expires_at = future
        profile.is_published = True
        db_session.flush()
        status_code, count = _check_visibility()
        assert status_code == 404, f"Perm 7 Failed: Expected 404, got {status_code}"
        assert count == 0, f"Perm 7 Failed: Expected 0 in search, got {count}"

        # Permutation 8: Expired (True) + Published (False) + Active Services (0) -> HIDDEN (HTTP 404)
        auth.authorization_status = "expired"
        auth.expires_at = past
        profile.is_published = False
        svc.is_active = False
        db_session.flush()
        status_code, count = _check_visibility()
        assert status_code == 404, f"Perm 8 Failed: Expected 404, got {status_code}"
        assert count == 0, f"Perm 8 Failed: Expected 0 in search, got {count}"

    def test_anti_scope_clinical_relationship_barrier_strict(
        self, client: TestClient, db_session: Session
    ):
        """
        Challenge 3: Anti-Scope Clinical Relationship Barrier.
        Browsing multiple practitioner profiles, vanity URLs, and searching the directory
        must NEVER create a ClientProfessionalRelationship.
        Assert PostgreSQL client_professional_relationships row count has NOT increased by even a single row.
        """
        # Create 3 distinct practitioners
        profs = []
        for i in range(3):
            _, p_headers, _, _, profile, _, _ = _setup_authorized_practitioner_with_reviewer(
                db_session, client, last_name_suffix=f"Barrier_{i}_{uuid.uuid4().hex[:4]}"
            )
            # Add service & publish
            client.post(
                "/api/v1/professionals/me/services",
                headers=p_headers,
                json={
                    "title": f"Consultation Session {i}",
                    "description": "General consultation",
                    "service_type": "consultation",
                    "duration_minutes": 50,
                    "price": "5000.00",
                    "currency": "KES",
                    "is_active": True,
                },
            )
            client.post("/api/v1/professionals/me/profile/publish", headers=p_headers)
            profs.append(profile)

        # Register an authenticated client who will perform browsing
        client_email = f"client_browser_{uuid.uuid4().hex[:6]}@psychhub.co.ke"
        c_pwd = "ClientPassword123!"
        c_user, _, c_token = IdentityService.register_user(
            db=db_session, email=client_email, password=c_pwd, first_name="Browse", last_name="Client", date_of_birth=date(1992, 1, 1)
        )
        IdentityService.verify_email(db_session, c_token)
        c_login = client.post("/api/v1/auth/login", json={"email": client_email, "password": c_pwd})
        client_headers = {"Authorization": f"Bearer {c_login.json()['session_token']}"}

        # 1. Capture initial baseline count of client_professional_relationships
        initial_rel_count = db_session.execute(
            text("SELECT COUNT(*) FROM client_professional_relationships")
        ).scalar()
        assert initial_rel_count is not None

        # 2. Perform browsing barrage (anonymous & authenticated)
        # Directory searches
        res1 = client.get("/api/v1/public/professionals")
        assert res1.status_code == 200

        res2 = client.get("/api/v1/public/professionals?query=Barrier")
        assert res2.status_code == 200

        res3 = client.get("/api/v1/public/professionals?min_price=1000&max_price=10000")
        assert res3.status_code == 200

        res4 = client.get("/api/v1/public/professionals?category=all&page=1&limit=10", headers=client_headers)
        assert res4.status_code == 200

        # Profile detail browsing for all 3 practitioners
        for p in profs:
            # Anonymous detail view
            det_anon = client.get(f"/api/v1/public/professionals/{p.id}")
            assert det_anon.status_code == 200

            # Authenticated client detail view
            det_auth = client.get(f"/api/v1/public/professionals/{p.id}", headers=client_headers)
            assert det_auth.status_code == 200

        # Vanity URL / slug views
        v1 = client.get(f"/api/v1/public/professionals/{profs[0].professional_title}")
        assert v1.status_code == 200

        # Non-existent vanity slug / random UUID
        v2 = client.get("/api/v1/public/professionals/non-existent-vanity-specialist")
        assert v2.status_code == 404

        v3 = client.get(f"/api/v1/public/professionals/{uuid.uuid4()}")
        assert v3.status_code == 404

        # 3. Query PostgreSQL client_professional_relationships again
        final_rel_count = db_session.execute(
            text("SELECT COUNT(*) FROM client_professional_relationships")
        ).scalar()

        # CRUCIAL ASSERTION: Zero rows added
        assert final_rel_count == initial_rel_count, (
            f"VIOLATION: Clinical relationship was created during profile browsing! "
            f"Initial count: {initial_rel_count}, Final count: {final_rel_count}."
        )

    def test_pro_bono_consultation_zero_commission_and_codebase_boundary(
        self, client: TestClient, db_session: Session
    ):
        """
        Challenge 4: Pro-Bono & Financial Boundaries.
        - Create and book a KES 0.00 pro-bono consultation. Assert zero commission deduction.
        - Inspect Group B codebase; assert zero hardcoded commission rates, tariffs, or payment collection logic.
        """
        user, prof_headers, _, _, profile, _, _ = _setup_authorized_practitioner_with_reviewer(
            db_session, client, last_name_suffix="ProBono"
        )

        # 1. Create a KES 0.00 pro-bono service
        svc_res = client.post(
            "/api/v1/professionals/me/services",
            headers=prof_headers,
            json={
                "title": "Community Mental Health Pro-Bono Consultation",
                "description": "50-minute pro-bono psychological consultation for underserved individuals.",
                "service_type": "pro_bono_consultation",
                "duration_minutes": 50,
                "price": "0.00",
                "currency": "KES",
                "is_active": True,
            },
        )
        assert svc_res.status_code == 201
        svc_data = svc_res.json()
        assert Decimal(str(svc_data["price"])) == Decimal("0.00")
        assert svc_data["currency"] == "KES"
        service_id = svc_data["id"]

        # Publish profile
        client.post("/api/v1/professionals/me/profile/publish", headers=prof_headers)

        # 2. Register client and reserve pro-bono slot
        c_email = f"client_probono_{uuid.uuid4().hex[:6]}@psychhub.co.ke"
        c_pwd = "ClientPassword123!"
        c_user, _, c_tok = IdentityService.register_user(
            db=db_session, email=c_email, password=c_pwd, first_name="Beneficiary", last_name="Client", date_of_birth=date(1992, 1, 1)
        )
        IdentityService.verify_email(db_session, c_tok)
        c_login = client.post("/api/v1/auth/login", json={"email": c_email, "password": c_pwd})
        client_headers = {"Authorization": f"Bearer {c_login.json()['session_token']}"}

        target_start = (datetime.now(timezone.utc) + timedelta(days=2)).replace(microsecond=0)
        reserve_res = client.post(
            "/api/v1/bookings/reserve",
            headers=client_headers,
            json={
                "professional_profile_id": str(profile.id),
                "service_id": str(service_id),
                "start_time": target_start.isoformat(),
            },
        )
        assert reserve_res.status_code == 201
        booking_data = reserve_res.json()["data"]
        booking_id = booking_data["booking_id"]
        assert Decimal(str(booking_data["price_snapshot"])) == Decimal("0.00")

        # 3. Confirm booking
        confirm_res = client.post(
            f"/api/v1/bookings/{booking_id}/confirm",
            headers=client_headers,
            json={"payment_settlement_reference": "PRO_BONO_WAIVER_000"},
        )
        assert confirm_res.status_code == 200
        confirmed_detail = confirm_res.json()["data"]
        assert confirmed_detail["status"] == "confirmed"
        assert Decimal(str(confirmed_detail["price_snapshot"])) == Decimal("0.00")

        # Verify DB booking snapshot
        booking_record = db_session.get(Booking, uuid.UUID(booking_id))
        assert booking_record is not None
        assert booking_record.price_snapshot == Decimal("0.00")

        # Assert zero commission deduction on booking or finance tables
        # Check platform_commission in earnings table if exists
        earning_rows = db_session.execute(
            text(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name = 'practitioner_earnings' AND column_name = 'platform_commission'"
            )
        ).fetchall()
        if earning_rows:
            comm_sum = db_session.execute(
                text("SELECT COALESCE(SUM(platform_commission), 0) FROM practitioner_earnings WHERE booking_id = :bid"),
                {"bid": booking_id},
            ).scalar()
            assert comm_sum == Decimal("0.00"), f"Expected zero commission, got {comm_sum}"

        # 4. Adversarial Codebase Inspection:
        # Assert zero hardcoded commission rates, tariffs, or payment collection logic in Group B codebase
        repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
        group_b_dirs = [
            os.path.join(repo_root, "app", "modules", "identity"),
            os.path.join(repo_root, "app", "modules", "professionals"),
        ]

        forbidden_financial_patterns = [
            re.compile(r"commission_rate\s*=", re.IGNORECASE),
            re.compile(r"platform_cut\s*=", re.IGNORECASE),
            re.compile(r"tariff\s*=", re.IGNORECASE),
            re.compile(r"mpesa_client\.", re.IGNORECASE),
            re.compile(r"stk_push", re.IGNORECASE),
            re.compile(r"process_payment\(", re.IGNORECASE),
            re.compile(r"charge_card\(", re.IGNORECASE),
            re.compile(r"(\b0\.15\b|\b0\.20\b|\b0\.10\b)\s*\*\s*price", re.IGNORECASE),
        ]

        violations = []
        for gdir in group_b_dirs:
            if not os.path.exists(gdir):
                continue
            for root, _, files in os.walk(gdir):
                for f in files:
                    if f.endswith(".py"):
                        fpath = os.path.join(root, f)
                        with open(fpath, "r", encoding="utf-8") as py_file:
                            content = py_file.read()
                            for pat in forbidden_financial_patterns:
                                match = pat.search(content)
                                if match:
                                    violations.append(
                                        f"Found forbidden financial pattern '{pat.pattern}' in {fpath}: {match.group(0)}"
                                    )

        assert len(violations) == 0, f"Group B Codebase Violations found:\n" + "\n".join(violations)
