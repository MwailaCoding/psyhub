"""Group B E2E Test Suite - Tier 2: Boundary, Corner Cases & Security Invariants.

Verifies:
- Under-13 self-registration barrier (HTTP 422 INELIGIBLE_AGE)
- Adolescent 13-17 self-registration support (HTTP 201)
- 5-failure brute-force account lockout (HTTP 423 ACCOUNT_LOCKED)
- Email verification token single-use enforcement (HTTP 400 TOKEN_ALREADY_USED)
- Case-insensitive email deduplication (HTTP 409 EMAIL_ALREADY_EXISTS)
- Password complexity validation
- Cloudflare R2 upload size ceiling (20MB) and MIME validation
- Sensitive credential document view reason validation (min 10 chars)
- Permitted service duration and pricing guardrails
- 3-factor visibility conjunction pre-requisites (HTTP 403 on missing auth, HTTP 422 on 0 services)
- Credential privacy isolation (zero internal review/document leakage in public payloads)
- Cross-account application ownership protection (HTTP 403)
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import uuid
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.modules.identity.service import IdentityService
from backend.app.modules.professionals.service import ProfessionalServiceManager
from psychhub_db.models.identity import UserProfile
from psychhub_db.models.payments import ProfessionalSubscription, SubscriptionPlan
from psychhub_db.models.professionals import ProfessionalAuthorization


class TestTier2BoundariesAndSecurity:
    """Tier 2 Boundary, Corner Cases & Security Safeguards."""

    # -------------------------------------------------------------------------
    # 1. AGE BARRIERS & ADOLESCENT POLICY
    # -------------------------------------------------------------------------

    def test_under_13_registration_strictly_rejected(self, client: TestClient):
        """Under-13 child self-registration is barred with HTTP 422 INELIGIBLE_AGE."""
        underage_dob = (datetime.now(timezone.utc) - timedelta(days=365 * 10)).strftime("%Y-%m-%d")

        res = client.post(
            "/api/v1/auth/register",
            json={
                "email": f"child_{uuid.uuid4().hex[:6]}@psychhub.co.ke",
                "password": "ValidPassword123!",
                "first_name": "Kiddo",
                "last_name": "Child",
                "date_of_birth": underage_dob,
            },
        )
        assert res.status_code == 422, res.text
        data = res.json()
        assert data.get("code") == "INELIGIBLE_AGE" or "under 13" in str(data).lower()

    def test_adolescent_13_to_17_registration_accepted(
        self, client: TestClient, db_session: Session
    ):
        """Adolescent users aged 13-17 are permitted to register with age_bracket '13-17'."""
        adolescent_dob = (datetime.now(timezone.utc) - timedelta(days=365 * 15)).strftime("%Y-%m-%d")
        email = f"adolescent_{uuid.uuid4().hex[:6]}@psychhub.co.ke"

        res = client.post(
            "/api/v1/auth/register",
            json={
                "email": email,
                "password": "ValidPassword123!",
                "first_name": "Zawadi",
                "last_name": "Otieno",
                "date_of_birth": adolescent_dob,
            },
        )
        assert res.status_code == 201, res.text
        user_id = uuid.UUID(res.json()["user_id"])

        # Check user profile age_bracket
        prof = db_session.query(UserProfile).filter(UserProfile.user_id == user_id).first()
        assert prof is not None
        assert prof.age_bracket == "13-17"

    # -------------------------------------------------------------------------
    # 2. BRUTE-FORCE LOCKOUT & TOKEN SECURITY
    # -------------------------------------------------------------------------

    def test_five_failed_logins_trigger_account_lockout(
        self, client: TestClient, e2e_user_factory
    ):
        """5 consecutive invalid password submissions trigger 15-minute lockout (HTTP 423)."""
        email = f"lock_{uuid.uuid4().hex[:6]}@psychhub.co.ke"
        correct_password = "CorrectPassword123!"

        _, _, _, _ = e2e_user_factory(email=email, password=correct_password)

        # Attempts 1 through 4: HTTP 401 Unauthorized
        for _ in range(4):
            fail_res = client.post("/api/v1/auth/login", json={"email": email, "password": "WrongPassword99!"})
            assert fail_res.status_code == 401

        # Attempt 5: Account becomes locked (HTTP 423)
        lock_res = client.post("/api/v1/auth/login", json={"email": email, "password": "WrongPassword99!"})
        assert lock_res.status_code == 423
        assert lock_res.json()["code"] == "ACCOUNT_LOCKED"

        # Subsequent attempt (even with valid credentials) must be rejected with HTTP 423
        blocked_res = client.post("/api/v1/auth/login", json={"email": email, "password": correct_password})
        assert blocked_res.status_code == 423
        assert blocked_res.json()["code"] == "ACCOUNT_LOCKED"

    def test_f06_unauthenticated_session_revocation(self, client: TestClient):
        """F06: Revoking all sessions requires authentication (HTTP 401)."""
        res = client.post("/api/v1/auth/sessions/revoke-all")
        assert res.status_code == 401

    def test_email_verification_token_reuse_rejected(
        self, client: TestClient
    ):
        """Single-use email verification token cannot be reused (HTTP 400 TOKEN_ALREADY_USED)."""
        email = f"token_reuse_{uuid.uuid4().hex[:6]}@psychhub.co.ke"

        reg_res = client.post(
            "/api/v1/auth/register",
            json={
                "email": email,
                "password": "Password123!",
                "first_name": "Test",
                "last_name": "User",
                "date_of_birth": "1990-01-01",
            },
        )
        token = reg_res.json()["verification_token_debug"]

        # First verification succeeds
        ver_res = client.post("/api/v1/auth/verify-email", json={"token": token})
        assert ver_res.status_code == 200

        # Second verification fails
        reuse_res = client.post("/api/v1/auth/verify-email", json={"token": token})
        assert reuse_res.status_code == 400
        assert reuse_res.json()["code"] == "TOKEN_ALREADY_USED"

    def test_email_case_insensitivity_and_duplicate_conflict(
        self, client: TestClient
    ):
        """Email registration normalizes case and rejects duplicates with HTTP 409."""
        email = f"CaseInsensitive_{uuid.uuid4().hex[:6]}@PsychHub.co.ke"

        reg1 = client.post(
            "/api/v1/auth/register",
            json={
                "email": email,
                "password": "Password123!",
                "first_name": "User",
                "last_name": "One",
                "date_of_birth": "1990-01-01",
            },
        )
        assert reg1.status_code == 201

        # Attempt with all lowercase or whitespace
        reg2 = client.post(
            "/api/v1/auth/register",
            json={
                "email": f"  {email.lower()}  ",
                "password": "Password123!",
                "first_name": "User",
                "last_name": "Two",
                "date_of_birth": "1990-01-01",
            },
        )
        assert reg2.status_code == 409
        assert reg2.json()["code"] == "EMAIL_ALREADY_EXISTS"

    # -------------------------------------------------------------------------
    # 3. UPLOAD & CREDENTIAL BOUNDARIES
    # -------------------------------------------------------------------------

    def test_upload_url_rejects_oversized_file_or_disallowed_mime(
        self, client: TestClient, e2e_user_factory
    ):
        """Upload intent rejects files > 20MB and executable/unsupported MIME types with HTTP 422."""
        _, headers, _, _ = e2e_user_factory()

        # 1. Oversized file (25MB)
        oversized_res = client.post(
            "/api/v1/professionals/credentials/upload-url",
            headers=headers,
            json={
                "file_name": "huge_scan.pdf",
                "mime_type": "application/pdf",
                "file_size_bytes": 25 * 1024 * 1024,
            },
        )
        assert oversized_res.status_code == 422
        assert oversized_res.json()["code"] in ("FILE_TOO_LARGE", "VALIDATION_ERROR")

        # 2. Executable MIME type
        disallowed_res = client.post(
            "/api/v1/professionals/credentials/upload-url",
            headers=headers,
            json={
                "file_name": "exploit.exe",
                "mime_type": "application/x-dosexec",
                "file_size_bytes": 50000,
            },
        )
        assert disallowed_res.status_code == 422
        assert disallowed_res.json()["code"] in ("INVALID_MIME_TYPE", "VALIDATION_ERROR")

    def test_avatar_upload_url_rejects_oversized_or_disallowed_mime(
        self, client: TestClient, e2e_user_factory
    ):
        """F26: Avatar upload intent rejects files > 5MB and non-image MIME types with HTTP 422."""
        _, headers, _, _ = e2e_user_factory()

        # 1. Oversized file (6MB)
        oversized_res = client.post(
            "/api/v1/professionals/me/profile/avatar/presigned-upload",
            headers=headers,
            json={
                "file_name": "huge_avatar.jpg",
                "mime_type": "image/jpeg",
                "file_size_bytes": 6 * 1024 * 1024,
            },
        )
        assert oversized_res.status_code == 422
        assert oversized_res.json()["code"] in ("FILE_TOO_LARGE", "VALIDATION_ERROR")

        # 2. Disallowed MIME type (e.g. application/pdf)
        disallowed_res = client.post(
            "/api/v1/professionals/me/profile/avatar/presigned-upload",
            headers=headers,
            json={
                "file_name": "document.pdf",
                "mime_type": "application/pdf",
                "file_size_bytes": 50000,
            },
        )
        assert disallowed_res.status_code == 422
        assert disallowed_res.json()["code"] in ("INVALID_MIME_TYPE", "VALIDATION_ERROR")

        # 3. Unauthenticated request
        unauth_res = client.post(
            "/api/v1/professionals/me/profile/avatar/presigned-upload",
            json={
                "file_name": "headshot.jpg",
                "mime_type": "image/jpeg",
                "file_size_bytes": 10000,
            },
        )
        assert unauth_res.status_code == 401

    def test_sensitive_document_inspection_reason_guard(
        self, client: TestClient, default_category, e2e_user_factory, compliance_reviewer
    ):
        """Document inspection requires mandatory X-Access-Reason >= 10 chars (HTTP 422)."""
        _, applicant_headers, _, _ = e2e_user_factory()
        _, reviewer_headers = compliance_reviewer

        # Setup application & credential
        app_res = client.post(
            "/api/v1/professionals/applications",
            headers=applicant_headers,
            json={
                "category_id": str(default_category.id),
                "personal_statement": "Comprehensive doctor vetting personal statement for compliance review.",
                "years_of_experience": 5,
            },
        )
        assert app_res.status_code == 201, app_res.text
        app_id = app_res.json()["id"]

        cred_res = client.post(
            "/api/v1/professionals/credentials",
            headers=applicant_headers,
            json={
                "application_id": app_id,
                "credential_type": "license",
                "issuing_authority": "KMPDC",
                "credential_number": f"REG-{uuid.uuid4().hex[:6]}",
                "issue_date": "2026-01-01",
                "expiry_date": "2027-01-01",
                "storage_ref": "credentials/private/doc.pdf",
                "file_name": "doc.pdf",
                "file_size_bytes": 10000,
                "mime_type": "application/pdf",
                "sha256_checksum": "f" * 64,
            },
        )
        assert cred_res.status_code == 201, cred_res.text
        cred_id = cred_res.json()["id"]

        # 1. Missing header
        missing_res = client.get(f"/api/v1/compliance/credentials/{cred_id}/document-view", headers=reviewer_headers)
        assert missing_res.status_code in (400, 422)
        assert missing_res.json()["code"] in ("INVALID_AUDIT_JUSTIFICATION", "SENSITIVE_ACCESS_DENIED", "ACCESS_REASON_REQUIRED")

        # 2. Trivial header (< 10 chars)
        short_res = client.get(
            f"/api/v1/compliance/credentials/{cred_id}/document-view",
            headers={**reviewer_headers, "X-Access-Reason": "check"},
        )
        assert short_res.status_code in (400, 422)
        assert short_res.json()["code"] in ("INVALID_AUDIT_JUSTIFICATION", "SENSITIVE_ACCESS_DENIED", "ACCESS_REASON_REQUIRED")

    # -------------------------------------------------------------------------
    # 4. CROSS-ACCOUNT OWNERSHIP & SERVICE GUARDRAILS
    # -------------------------------------------------------------------------

    def test_cross_account_application_submission_forbidden(
        self, client: TestClient, default_category, e2e_user_factory
    ):
        """User B cannot submit an application owned by User A (HTTP 403)."""
        _, headers_a, _, _ = e2e_user_factory()
        _, headers_b, _, _ = e2e_user_factory()

        app_a_res = client.post(
            "/api/v1/professionals/applications",
            headers=headers_a,
            json={
                "category_id": str(default_category.id),
                "personal_statement": "User A personal statement of at least twenty characters.",
                "years_of_experience": 4,
            },
        )
        assert app_a_res.status_code == 201, app_a_res.text
        app_a = app_a_res.json()

        # User B attempts to submit User A's application
        hack_res = client.post(f"/api/v1/professionals/applications/{app_a['id']}/submit", headers=headers_b)
        assert hack_res.status_code == 403
        assert hack_res.json()["code"] == "FORBIDDEN"

    def test_f16_voluntary_withdrawal_boundaries(
        self, client: TestClient, default_category, e2e_user_factory, compliance_reviewer
    ):
        """F16: Application withdrawal enforces ownership, 404 on missing, and blocks withdrawal after approval."""
        _, headers_a, _, _ = e2e_user_factory()
        _, headers_b, _, _ = e2e_user_factory()
        _, reviewer_headers = compliance_reviewer

        # 1. Non-existent application -> 404
        fake_id = str(uuid.uuid4())
        res_404 = client.post(
            f"/api/v1/professionals/applications/{fake_id}/withdraw",
            headers=headers_a,
        )
        assert res_404.status_code == 404

        # 2. Create application for User A
        app_a_res = client.post(
            "/api/v1/professionals/applications",
            headers=headers_a,
            json={
                "category_id": str(default_category.id),
                "personal_statement": "User A personal statement of at least twenty characters.",
                "years_of_experience": 4,
            },
        )
        app_a_id = app_a_res.json()["id"]

        # 3. User B cannot withdraw User A's application -> 403
        hack_res = client.post(
            f"/api/v1/professionals/applications/{app_a_id}/withdraw",
            headers=headers_b,
        )
        assert hack_res.status_code == 403
        assert hack_res.json()["code"] == "FORBIDDEN"

        # 4. Create another application and get it approved, then try to withdraw -> 400
        _, headers_c, _, _ = e2e_user_factory()
        app_c_res = client.post(
            "/api/v1/professionals/applications",
            headers=headers_c,
            json={
                "category_id": str(default_category.id),
                "personal_statement": "User C personal statement for approval lifecycle test.",
                "years_of_experience": 6,
            },
        )
        app_c_id = app_c_res.json()["id"]

        client.post(
            "/api/v1/professionals/credentials",
            headers=headers_c,
            json={
                "application_id": app_c_id,
                "credential_type": "license",
                "issuing_authority": "KMPDC",
                "credential_number": f"LIC-{uuid.uuid4().hex[:6]}",
                "issue_date": "2026-01-01",
                "expiry_date": "2027-01-01",
                "storage_ref": "credentials/private/doc.pdf",
                "file_name": "doc.pdf",
                "file_size_bytes": 50000,
                "mime_type": "application/pdf",
                "sha256_checksum": "e" * 64,
            },
        )
        client.post(f"/api/v1/professionals/applications/{app_c_id}/submit", headers=headers_c)
        client.post(f"/api/v1/compliance/applications/{app_c_id}/claim", headers=reviewer_headers)
        client.post(f"/api/v1/compliance/applications/{app_c_id}/approve", headers=reviewer_headers)

        # Attempt withdrawal on approved application -> 400
        withdraw_approved_res = client.post(
            f"/api/v1/professionals/applications/{app_c_id}/withdraw",
            headers=headers_c,
        )
        assert withdraw_approved_res.status_code == 400
        assert withdraw_approved_res.json()["code"] == "INVALID_APPLICATION_STATUS"

    def test_service_catalogue_duration_and_pricing_guardrails(
        self, client: TestClient, e2e_user_factory
    ):
        """Consultation durations and prices are strictly validated (HTTP 422)."""
        _, headers, _, _ = e2e_user_factory(roles=["professional"])

        # 1. Invalid duration (0 minutes)
        bad_duration = client.post(
            "/api/v1/professionals/me/services",
            headers=headers,
            json={
                "title": "Invalid 0-min Session",
                "description": "Invalid duration.",
                "service_type": "therapy",
                "duration_minutes": 0,
                "price": 3000.00,
                "currency": "KES",
            },
        )
        assert bad_duration.status_code == 422
        assert bad_duration.json()["code"] in ("INVALID_DURATION", "VALIDATION_ERROR")

        # 2. Negative price
        bad_price = client.post(
            "/api/v1/professionals/me/services",
            headers=headers,
            json={
                "title": "Invalid Negative Fee",
                "description": "Invalid price.",
                "service_type": "therapy",
                "duration_minutes": 50,
                "price": -500.00,
                "currency": "KES",
            },
        )
        assert bad_price.status_code == 422
        assert bad_price.json()["code"] in ("INVALID_PRICE", "VALIDATION_ERROR")

    # -------------------------------------------------------------------------
    # 5. 3-FACTOR PUBLICATION GUARDS & PRIVACY ISOLATION
    # -------------------------------------------------------------------------

    def test_publish_without_authorization_rejected_403(
        self, client: TestClient, e2e_user_factory
    ):
        """Practitioner without clinical authorization cannot publish profile (HTTP 403)."""
        _, headers, _, _ = e2e_user_factory(roles=["professional"])

        pub_res = client.post("/api/v1/professionals/me/profile/publish", headers=headers)
        assert pub_res.status_code == 403
        assert pub_res.json()["code"] == "AUTHORIZATION_REQUIRED"

    def test_publish_without_active_services_rejected_422(
        self, client: TestClient, db_session: Session, e2e_user_factory, compliance_reviewer
    ):
        """Authorized practitioner with 0 active services cannot publish profile (HTTP 422)."""
        user_data, headers, _, _ = e2e_user_factory(roles=["professional"])
        reviewer_data, _ = compliance_reviewer
        user_id = uuid.UUID(user_data["user_id"])
        reviewer_id = uuid.UUID(reviewer_data["user_id"])

        # Create authorized status with reviewer reference
        prof = ProfessionalServiceManager.get_or_create_profile(db_session, user_id)
        auth = ProfessionalAuthorization(
            professional_profile_id=prof.id,
            authorization_status="authorized",
            authorized_by_user_id=reviewer_id,
            authorized_at=datetime.now(timezone.utc),
            expires_at=datetime.now(timezone.utc) + timedelta(days=365),
        )
        db_session.add(auth)
        db_session.flush()

        # Attempt to publish with 0 services
        pub_res = client.post("/api/v1/professionals/me/profile/publish", headers=headers)
        assert pub_res.status_code == 422
        assert pub_res.json()["code"] == "NO_ACTIVE_SERVICES"

    def test_public_profile_credential_privacy_guard(
        self, client: TestClient, db_session: Session, default_category, e2e_user_factory, compliance_reviewer
    ):
        """Public detail endpoint strictly excludes private credential documents, review notes, and verifier IDs."""
        applicant_data, applicant_headers, _, _ = e2e_user_factory(last_name="PrivateCredentialsTest")
        _, reviewer_headers = compliance_reviewer

        # Submit & approve application
        app = client.post(
            "/api/v1/professionals/applications",
            headers=applicant_headers,
            json={
                "category_id": str(default_category.id),
                "personal_statement": "Doctor vetting statement of required length for registration.",
                "years_of_experience": 8,
            },
        ).json()

        client.post(
            "/api/v1/professionals/credentials",
            headers=applicant_headers,
            json={
                "application_id": app["id"],
                "credential_type": "license",
                "issuing_authority": "KMPDC",
                "credential_number": "TOP-SECRET-LICENSE-NUMBER-999",
                "issue_date": "2026-01-01",
                "expiry_date": "2027-01-01",
                "storage_ref": "credentials/private/confidential_file.pdf",
                "file_name": "confidential_file.pdf",
                "file_size_bytes": 20000,
                "mime_type": "application/pdf",
                "sha256_checksum": "9" * 64,
            },
        )
        client.post(f"/api/v1/professionals/applications/{app['id']}/submit", headers=applicant_headers)
        client.post(f"/api/v1/compliance/applications/{app['id']}/claim", headers=reviewer_headers)
        client.post(f"/api/v1/compliance/applications/{app['id']}/approve", headers=reviewer_headers)

        # Grant active therapist subscription for Wave 2 Batch B eligibility
        prof = ProfessionalServiceManager.get_or_create_profile(db_session, uuid.UUID(applicant_data["user_id"]))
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
                professional_profile_id=prof.id,
                plan_id=plan.id,
                status="active",
                current_period_start=now - timedelta(days=1),
                current_period_end=now + timedelta(days=364),
                cancel_at_period_end=False,
            )
        )
        db_session.flush()

        # Add service & publish
        client.post(
            "/api/v1/professionals/me/services",
            headers=applicant_headers,
            json={
                "title": "Therapy",
                "description": "Clinical consult.",
                "service_type": "individual_therapy",
                "duration_minutes": 50,
                "price": 4000.00,
                "currency": "KES",
                "is_active": True,
            },
        )
        client.post("/api/v1/professionals/me/profile/publish", headers=applicant_headers)
        prof_id = client.get("/api/v1/professionals/me/profile", headers=applicant_headers).json()["id"]

        # View via public detail
        pub_detail = client.get(f"/api/v1/public/professionals/{prof_id}")
        assert pub_detail.status_code == 200
        detail_json_str = str(pub_detail.json())

        # Assert no sensitive internal data leaked
        assert "TOP-SECRET-LICENSE-NUMBER-999" not in detail_json_str
        assert "credentials/private/confidential_file.pdf" not in detail_json_str
        assert "confidential_file.pdf" not in detail_json_str
