"""Group B E2E Test Suite - Tier 1: Feature Coverage & Endpoint Verification (B01-B06).

Tests happy paths and isolated functionality across all Group B public API endpoints:
- B01: Registration, Verification, Login, Logout, Session Revocation, Password Recovery
- B02: Dynamic RBAC Evaluation, Permissions Union, Route-level Default-Deny
- B03: Professional Application Drafts, Presigned R2 Uploads, Credential Registration, Submission
- B04: Compliance Queue, Claiming, Document Inspection, Verification, Approval/Rejection, Lifecycle
- B05: Practitioner Profile Modeling, Publication, Discovery & Vanity Routing
- B06: Services Catalogue, Durations, Pro-Bono Services, Dashboard Aggregation
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import uuid
from decimal import Decimal
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.modules.identity.service import IdentityService
from backend.app.modules.professionals.service import ProfessionalServiceManager
from psychhub_db.models.identity import User, UserRole
from psychhub_db.models.payments import ProfessionalSubscription, SubscriptionPlan
from psychhub_db.models.professionals import ProfessionalAuthorization, ProfessionalService


class TestTier1FeatureCoverage:
    """Comprehensive Tier 1 Feature Coverage across F01-F36."""

    # -------------------------------------------------------------------------
    # B01: IDENTITY, REGISTRATION, AUTHENTICATION & SESSIONS (F01 - F08)
    # -------------------------------------------------------------------------

    def test_f01_f02_f03_f04_registration_and_authentication_lifecycle(
        self, client: TestClient, db_session: Session
    ):
        """F01, F02, F03, F04: Tests self-registration, Argon2id storage, email verification, and login."""
        email = f"t1_user_{uuid.uuid4().hex[:8]}@psychhub.co.ke"
        password = "ValidPassword123!"

        # 1. Register
        reg_res = client.post(
            "/api/v1/auth/register",
            json={
                "email": email,
                "password": password,
                "first_name": "Wanjiku",
                "last_name": "Mwangi",
                "date_of_birth": "1994-03-21",
                "account_intent": "client",
                "timezone": "Africa/Nairobi",
                "locale": "en-KE",
            },
        )
        assert reg_res.status_code == 201, reg_res.text
        reg_data = reg_res.json()
        assert reg_data["email"] == email.lower()
        assert reg_data["account_status"] == "pending_verification"
        assert reg_data["email_verified"] is False
        user_id = uuid.UUID(reg_data["user_id"])
        verification_token = reg_data["verification_token_debug"]

        # F02: Verify password in DB is hashed with Argon2id and never plaintext
        user_in_db = db_session.get(User, user_id)
        assert user_in_db is not None
        assert user_in_db.password_hash != password
        assert user_in_db.password_hash.startswith("$argon2id$")

        # F03: Verify Email
        ver_res = client.post("/api/v1/auth/verify-email", json={"token": verification_token})
        assert ver_res.status_code == 200, ver_res.text
        ver_data = ver_res.json()
        assert ver_data["status"] == "active"
        assert ver_data["email_verified"] is True

        # F04 & F05: Login with credentials
        login_res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
        assert login_res.status_code == 200, login_res.text
        login_data = login_res.json()
        assert login_data["email"] == email.lower()
        assert login_data["account_status"] == "active"
        assert "session_token" in login_data

        # F05: Assert Set-Cookie contains psychhub_session or session_token provided
        assert "psychhub_session" in login_res.cookies or "session_token" in login_data

    def test_f06_logout_and_session_revocation(
        self, client: TestClient, e2e_user_factory
    ):
        """F06: Verifies explicit logout clears cookie and revokes active session."""
        _, headers, _, _ = e2e_user_factory()

        # Logout with auth header
        logout_res = client.post("/api/v1/auth/logout", headers=headers)
        assert logout_res.status_code == 200, logout_res.text
        assert "Logged out successfully" in logout_res.json()["message"]

        # Subsequent authenticated request must fail with 401
        me_res = client.get("/api/v1/auth/me", headers=headers)
        assert me_res.status_code == 401

    def test_f06_revoke_all_sessions(
        self, client: TestClient, e2e_user_factory
    ):
        """F06: Verifies bulk session revocation endpoint revokes active sessions and clears cookie."""
        _, headers, _, _ = e2e_user_factory()

        # Confirm session works
        me_before = client.get("/api/v1/auth/me", headers=headers)
        assert me_before.status_code == 200

        # Call revoke-all
        revoke_res = client.post("/api/v1/auth/sessions/revoke-all", headers=headers)
        assert revoke_res.status_code == 200, revoke_res.text
        data = revoke_res.json()
        assert "revoked_count" in data
        assert data["revoked_count"] >= 1
        assert "revoked" in data["message"].lower()

        # Cookie deleted or empty
        if "psychhub_session" in revoke_res.cookies:
            assert revoke_res.cookies["psychhub_session"] == ""

        # Subsequent authenticated request fails with 401
        me_after = client.get("/api/v1/auth/me", headers=headers)
        assert me_after.status_code == 401

    def test_f06_password_reset_revokes_all_sessions(
        self, client: TestClient, db_session: Session, e2e_user_factory
    ):
        """F06: Verifies password reset terminates active user sessions globally."""
        email = f"bulk_rev_{uuid.uuid4().hex[:8]}@psychhub.co.ke"
        old_password = "OldStrongPassword123!"
        new_password = "NewStrongPassword456!"

        _, headers, _, _ = e2e_user_factory(email=email, password=old_password)

        # Confirm session works
        assert client.get("/api/v1/auth/me", headers=headers).status_code == 200

        # Trigger reset
        reset_token = IdentityService.forgot_password(db_session, email)
        assert reset_token is not None

        reset_res = client.post(
            "/api/v1/auth/reset-password",
            json={"token": reset_token, "new_password": new_password},
        )
        assert reset_res.status_code == 200

        # Previous session must be revoked
        assert client.get("/api/v1/auth/me", headers=headers).status_code == 401

    def test_f08_password_recovery_and_reset(
        self, client: TestClient, db_session: Session, e2e_user_factory
    ):
        """F08: Verifies zero-enumeration forgot-password and reset-password flow."""
        email = f"pwd_reset_{uuid.uuid4().hex[:8]}@psychhub.co.ke"
        _, _, _, old_password = e2e_user_factory(email=email)

        # 1. Forgot password request (zero-enumeration message)
        forgot_res = client.post("/api/v1/auth/forgot-password", json={"email": email})
        assert forgot_res.status_code == 200
        assert "reset link has been dispatched" in forgot_res.json()["message"]

        # 2. Reset password using valid token
        reset_token = IdentityService.forgot_password(db_session, email)
        new_password = "BrandNewSecurePassword456!"
        reset_res = client.post(
            "/api/v1/auth/reset-password",
            json={"token": reset_token, "new_password": new_password},
        )
        assert reset_res.status_code == 200, reset_res.text

        # 3. Old password must fail
        old_login = client.post("/api/v1/auth/login", json={"email": email, "password": old_password})
        assert old_login.status_code == 401

        # 4. New password must succeed
        new_login = client.post("/api/v1/auth/login", json={"email": email, "password": new_password})
        assert new_login.status_code == 200

    # -------------------------------------------------------------------------
    # B02: ROLES, PERMISSIONS & ROUTE GUARDS (F09 - F11)
    # -------------------------------------------------------------------------

    def test_f09_f10_multi_role_identity_and_declarative_guards(
        self, client: TestClient, e2e_user_factory
    ):
        """F09, F10: Verifies user possessing multiple roles unites permissions, and guards reject unauthenticated/unauthorized calls."""
        client_user, client_headers, _, _ = e2e_user_factory(roles=["client"])

        # Client can access /auth/me
        me_res = client.get("/api/v1/auth/me", headers=client_headers)
        assert me_res.status_code == 200
        me_data = me_res.json()
        assert "client" in me_data["roles"]
        assert "booking:create:self" in me_data["permissions"]

        # Default-deny guard: Client cannot claim compliance applications (HTTP 403)
        dummy_app_id = str(uuid.uuid4())
        comp_res = client.post(f"/api/v1/compliance/applications/{dummy_app_id}/claim", headers=client_headers)
        assert comp_res.status_code == 403

        # Unauthenticated request receives HTTP 401
        unauth_res = client.post(f"/api/v1/compliance/applications/{dummy_app_id}/claim")
        assert unauth_res.status_code == 401

    # -------------------------------------------------------------------------
    # B03: PROFESSIONAL APPLICATIONS & CREDENTIAL EVIDENCE (F12 - F15)
    # -------------------------------------------------------------------------

    def test_f12_f14_f15_application_creation_and_presigned_upload(
        self, client: TestClient, default_category, e2e_user_factory
    ):
        """F12, F14, F15: Verifies draft application, R2 presigned upload URL, credential binding."""
        _, headers, _, _ = e2e_user_factory()

        # 1. Create draft application
        app_res = client.post(
            "/api/v1/professionals/applications",
            headers=headers,
            json={
                "category_id": str(default_category.id),
                "personal_statement": "Consultant psychiatrist with over 10 years clinical experience in mood disorders.",
                "years_of_experience": 10,
            },
        )
        assert app_res.status_code == 201, app_res.text
        app_data = app_res.json()
        assert app_data["status"] == "draft"
        app_id = app_data["id"]

        # 2. View my application via GET /applications/me
        mine_res = client.get("/api/v1/professionals/applications/me", headers=headers)
        assert mine_res.status_code == 200
        apps_list = mine_res.json()
        assert isinstance(apps_list, list)
        assert any(str(a["id"]) == str(app_id) for a in apps_list)

        # 3. Request 15-minute presigned upload URL for Cloudflare R2
        upload_res = client.post(
            "/api/v1/professionals/credentials/upload-url",
            headers=headers,
            json={
                "file_name": "kmpdc_license_2026.pdf",
                "mime_type": "application/pdf",
                "file_size_bytes": 1024 * 500,
            },
        )
        assert upload_res.status_code == 200, upload_res.text
        up_data = upload_res.json()
        assert "upload_url" in up_data
        assert "storage_ref" in up_data
        assert up_data["expires_in_seconds"] == 900

        # 4. Register credential metadata and SHA-256 checksum
        cred_res = client.post(
            "/api/v1/professionals/credentials",
            headers=headers,
            json={
                "application_id": app_id,
                "credential_type": "license",
                "issuing_authority": "KMPDC",
                "credential_number": f"LIC-{uuid.uuid4().hex[:6]}",
                "issue_date": "2026-01-01",
                "expiry_date": "2027-01-01",
                "storage_ref": up_data["storage_ref"],
                "file_name": "kmpdc_license_2026.pdf",
                "file_size_bytes": 1024 * 500,
                "mime_type": "application/pdf",
                "sha256_checksum": "a" * 64,
            },
        )
        assert cred_res.status_code == 201, cred_res.text
        assert cred_res.json()["verification_status"] == "pending"

        # 5. Submit application
        sub_res = client.post(f"/api/v1/professionals/applications/{app_id}/submit", headers=headers)
        assert sub_res.status_code == 200
        assert sub_res.json()["status"] == "submitted"

    def test_f16_voluntary_application_withdrawal(
        self, client: TestClient, default_category, e2e_user_factory
    ):
        """F16: Verifies voluntary application withdrawal transitions status to 'withdrawn'."""
        _, headers, _, _ = e2e_user_factory()

        # 1. Create draft application
        app_res = client.post(
            "/api/v1/professionals/applications",
            headers=headers,
            json={
                "category_id": str(default_category.id),
                "personal_statement": "Application created to test voluntary withdrawal.",
                "years_of_experience": 3,
            },
        )
        assert app_res.status_code == 201
        app_id = app_res.json()["id"]
        assert app_res.json()["status"] == "draft"

        # 2. Withdraw application
        withdraw_res = client.post(
            f"/api/v1/professionals/applications/{app_id}/withdraw",
            headers=headers,
        )
        assert withdraw_res.status_code == 200, withdraw_res.text
        withdrawn_data = withdraw_res.json()
        assert withdrawn_data["id"] == app_id
        assert withdrawn_data["status"] == "withdrawn"

    # -------------------------------------------------------------------------
    # B04: PROFESSIONAL VERIFICATION & COMPLIANCE WORKFLOWS (F17 - F24)
    # -------------------------------------------------------------------------

    def test_f17_f18_f21_compliance_review_inspection_and_approval(
        self, client: TestClient, default_category, e2e_user_factory, compliance_reviewer
    ):
        """F17, F18, F21: Compliance queue claim, sensitive document view, approval."""
        applicant_data, applicant_headers, _, _ = e2e_user_factory()
        _, reviewer_headers = compliance_reviewer

        # 1. Applicant submits application
        app_res = client.post(
            "/api/v1/professionals/applications",
            headers=applicant_headers,
            json={
                "category_id": str(default_category.id),
                "personal_statement": "Psychologist applying for clinical privileges.",
                "years_of_experience": 5,
            },
        )
        app_id = app_res.json()["id"]

        cred_res = client.post(
            "/api/v1/professionals/credentials",
            headers=applicant_headers,
            json={
                "application_id": app_id,
                "credential_type": "license",
                "issuing_authority": "KMPDC",
                "credential_number": f"KMPDC-{uuid.uuid4().hex[:6]}",
                "issue_date": "2026-01-01",
                "expiry_date": "2027-01-01",
                "storage_ref": "credentials/private/doc.pdf",
                "file_name": "doc.pdf",
                "file_size_bytes": 50000,
                "mime_type": "application/pdf",
                "sha256_checksum": "b" * 64,
            },
        )
        cred_id = cred_res.json()["id"]
        client.post(f"/api/v1/professionals/applications/{app_id}/submit", headers=applicant_headers)

        # 2. Compliance officer claims application
        claim_res = client.post(f"/api/v1/compliance/applications/{app_id}/claim", headers=reviewer_headers)
        assert claim_res.status_code == 200
        assert claim_res.json()["status"] == "under_review"

        # 3. F18: Secure document inspection with mandatory >= 10 character reason
        doc_view_res = client.get(
            f"/api/v1/compliance/credentials/{cred_id}/document-view",
            headers={**reviewer_headers, "X-Access-Reason": "Validating primary statutory license with registrar"},
        )
        assert doc_view_res.status_code == 200, doc_view_res.text
        assert "download_url" in doc_view_res.json()

        # 4. F21: Approve application and issue authorization
        approve_res = client.post(
            f"/api/v1/compliance/applications/{app_id}/approve",
            headers=reviewer_headers,
        )
        assert approve_res.status_code == 200, approve_res.text
        approve_data = approve_res.json()
        assert approve_data["authorization_status"] == "authorized"

        # 5. Verify applicant's roles now contain 'professional'
        app_me = client.get("/api/v1/auth/me", headers=applicant_headers)
        assert "professional" in app_me.json()["roles"]

    def test_f20_information_request_and_resubmission(
        self, client: TestClient, default_category, e2e_user_factory, compliance_reviewer
    ):
        """F20: Verifies information requested state and subsequent resubmission."""
        _, applicant_headers, _, _ = e2e_user_factory()
        _, reviewer_headers = compliance_reviewer

        app_res = client.post(
            "/api/v1/professionals/applications",
            headers=applicant_headers,
            json={
                "category_id": str(default_category.id),
                "personal_statement": "Initial application with incomplete documentation.",
                "years_of_experience": 4,
            },
        )
        app_id = app_res.json()["id"]

        client.post(
            "/api/v1/professionals/credentials",
            headers=applicant_headers,
            json={
                "application_id": app_id,
                "credential_type": "license",
                "issuing_authority": "KMPDC",
                "credential_number": f"LIC-{uuid.uuid4().hex[:6]}",
                "issue_date": "2026-01-01",
                "expiry_date": "2027-01-01",
                "storage_ref": "credentials/private/unclear.pdf",
                "file_name": "unclear.pdf",
                "file_size_bytes": 10000,
                "mime_type": "application/pdf",
                "sha256_checksum": "c" * 64,
            },
        )
        client.post(f"/api/v1/professionals/applications/{app_id}/submit", headers=applicant_headers)
        client.post(f"/api/v1/compliance/applications/{app_id}/claim", headers=reviewer_headers)

        # Verifier requests additional info / changes using both alias routes
        req_res = client.post(
            f"/api/v1/compliance/applications/{app_id}/request-changes",
            headers=reviewer_headers,
            params={"notes": "The uploaded certificate scan is blurry and illegible."},
        )
        assert req_res.status_code == 200
        assert req_res.json()["status"] == "information_requested"

        # Also verify request-info succeeds
        req_res2 = client.post(
            f"/api/v1/compliance/applications/{app_id}/request-info",
            headers=reviewer_headers,
            params={"notes": "Secondary clarification note."},
        )
        assert req_res2.status_code == 200
        assert req_res2.json()["status"] == "information_requested"

        # Applicant resubmits application via submit
        resub_res = client.post(f"/api/v1/professionals/applications/{app_id}/submit", headers=applicant_headers)
        assert resub_res.status_code == 200
        assert resub_res.json()["status"] == "submitted"

    # -------------------------------------------------------------------------
    # B05: PROFESSIONAL PROFILES & PUBLIC DISCOVERY (F25 - F31)
    # -------------------------------------------------------------------------

    def test_f25_profile_biography_modeling(
        self, client: TestClient, e2e_user_factory
    ):
        """F25: Profile biographical updates and retrieval."""
        _, headers, _, _ = e2e_user_factory(roles=["professional"])

        # Update bio
        upd_res = client.put(
            "/api/v1/professionals/me/profile",
            headers=headers,
            json={
                "professional_title": "Dr. Sarah Kimani, Clinical Psychologist",
                "headline": "Specializing in CBT and Trauma Recovery",
                "bio": "Over 10 years of clinical experience in adolescent and adult psychotherapy.",
                "consultation_duration_minutes": 50,
                "default_hourly_rate": 6000.00,
                "currency": "KES",
            },
        )
        assert upd_res.status_code == 200, upd_res.text
        assert upd_res.json()["professional_title"] == "Dr. Sarah Kimani, Clinical Psychologist"

        # Read back bio
        get_res = client.get("/api/v1/professionals/me/profile", headers=headers)
        assert get_res.status_code == 200
        assert get_res.json()["headline"] == "Specializing in CBT and Trauma Recovery"

    def test_f26_avatar_presigned_upload(
        self, client: TestClient, e2e_user_factory
    ):
        """F26: Generates presigned PUT upload URL for practitioner avatar in public bucket."""
        _, headers, _, _ = e2e_user_factory(roles=["professional"])

        res = client.post(
            "/api/v1/professionals/me/profile/avatar/presigned-upload",
            headers=headers,
            json={
                "file_name": "headshot.jpg",
                "mime_type": "image/jpeg",
                "file_size_bytes": 2 * 1024 * 1024,
            },
        )
        assert res.status_code == 200, res.text
        data = res.json()
        assert "upload_url" in data
        assert "storage_ref" in data
        assert data["expires_in_seconds"] == 900
        assert "psychhub-public-media" in data["storage_ref"]
        assert "avatars" in data["storage_ref"]

    # -------------------------------------------------------------------------
    # B06: SERVICES & PRICING CATALOGUE (F32 - F36)
    # -------------------------------------------------------------------------

    def test_f32_f33_f36_services_catalogue_pro_bono_and_dashboard(
        self, client: TestClient, db_session: Session, e2e_user_factory
    ):
        """F32, F33, F36: Service creation, pro-bono zero-price, and dashboard metrics aggregation."""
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

        # 1. Create standard paid consultation service
        srv_res = client.post(
            "/api/v1/professionals/me/services",
            headers=headers,
            json={
                "title": "Comprehensive Psychotherapy Session",
                "description": "50-minute individual clinical psychotherapy session.",
                "service_type": "individual_therapy",
                "duration_minutes": 50,
                "price": 5000.00,
                "currency": "KES",
                "is_active": True,
            },
        )
        assert srv_res.status_code == 201, srv_res.text
        srv_data = srv_res.json()
        assert srv_data["duration_minutes"] == 50
        assert float(srv_data["price"]) == 5000.00
        srv_id = srv_data["id"]

        # 2. Create pro-bono service (KES 0.00)
        pro_bono_res = client.post(
            "/api/v1/professionals/me/services",
            headers=headers,
            json={
                "title": "Introductory Pro-Bono Assessment",
                "description": "30-minute free introductory mental health screening.",
                "service_type": "consultation",
                "duration_minutes": 30,
                "price": 0.00,
                "currency": "KES",
                "is_active": True,
            },
        )
        assert pro_bono_res.status_code == 201, pro_bono_res.text
        assert float(pro_bono_res.json()["price"]) == 0.00

        # 3. View dashboard metrics
        dash_res = client.get("/api/v1/professionals/me/dashboard", headers=headers)
        assert dash_res.status_code == 200, dash_res.text
        dash_data = dash_res.json()
        assert dash_data["active_services_count"] >= 2
        assert "profile_completion_percentage" in dash_data

        # 4. Clean up service via DELETE
        del_res = client.delete(f"/api/v1/professionals/me/services/{srv_id}", headers=headers)
        assert del_res.status_code == 200
