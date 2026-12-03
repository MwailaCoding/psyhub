"""Adversarial Challenger Test Suite for G01/G06:
Verifying API Security, Default-Deny, 401/403 Status Codes, Token Tampering,
Role Isolation, and Empirical Confirmation of Missing Defect Routes (DEF-01, DEF-02).
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone, timedelta
from typing import Any, Dict

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.app.modules.identity.service import IdentityService
from psychhub_db.models.identity import AuthSession, Role, User, UserRole


class TestAdversarialSecurityAndAuthorization:
    """Rigorous empirical challenge against PsychHub API security invariants."""

    # -------------------------------------------------------------------------
    # 1. Unauthenticated Requests Return HTTP 401
    # -------------------------------------------------------------------------
    @pytest.mark.parametrize(
        "method,endpoint,payload",
        [
            ("GET", "/api/v1/auth/me", None),
            ("POST", "/api/v1/auth/logout", None),
            ("POST", "/api/v1/bookings/reserve", {"professional_profile_id": str(uuid.uuid4()), "start_time": "2026-11-20T10:00:00Z", "end_time": "2026-11-20T11:00:00Z"}),
            ("GET", "/api/v1/bookings", None),
            ("POST", "/api/v1/engagements/relationships", {"client_user_id": str(uuid.uuid4()), "professional_profile_id": str(uuid.uuid4())}),
            ("GET", f"/api/v1/intake/submissions/{uuid.uuid4()}", None),
            ("POST", "/api/v1/intake/submissions", {"intake_form_id": str(uuid.uuid4())}),
            ("GET", "/api/v1/consents/records/verify", None),
            ("POST", f"/api/v1/compliance/applications/{uuid.uuid4()}/claim", None),
            ("POST", f"/api/v1/compliance/applications/{uuid.uuid4()}/approve", None),
            ("POST", "/api/v1/professionals/me/profile/publish", None),
            ("GET", "/api/v1/administration/staff", None),
            ("POST", "/api/v1/administration/staff", {"email": "test@test.com", "first_name": "A", "last_name": "B"}),
            ("GET", "/api/v1/admin/settings", None),
        ],
    )
    def test_unauthenticated_request_returns_401(
        self, client: TestClient, method: str, endpoint: str, payload: Any
    ):
        """Verifies that completely unauthenticated calls to protected endpoints strictly return 401."""
        if method == "GET":
            res = client.get(endpoint)
        elif method == "POST":
            res = client.post(endpoint, json=payload or {})
        elif method == "PUT":
            res = client.put(endpoint, json=payload or {})
        elif method == "PATCH":
            res = client.patch(endpoint, json=payload or {})
        elif method == "DELETE":
            res = client.delete(endpoint)
        else:
            raise ValueError(f"Unsupported method {method}")

        assert res.status_code == 401, f"Expected 401 for unauthenticated {method} {endpoint}, got {res.status_code}: {res.text}"
        assert "WWW-Authenticate" in res.headers
        assert "Bearer" in res.headers["WWW-Authenticate"]

    # -------------------------------------------------------------------------
    # 2. Malicious, Tampered, or Injected Tokens Return HTTP 401
    # -------------------------------------------------------------------------
    @pytest.mark.parametrize(
        "bad_auth_header",
        [
            "Bearer invalid_garbage_token_hex_99999",
            "Bearer ' OR '1'='1' --",
            "Bearer <script>alert(1)</script>",
            "Bearer ",
            "Basic dXNlcjpwYXNz",
            "Bearer \x00nullbyte",
        ],
    )
    def test_malicious_or_tampered_token_returns_401(
        self, client: TestClient, bad_auth_header: str
    ):
        """Verifies that invalid or injection-laden authorization tokens return 401."""
        res = client.get("/api/v1/auth/me", headers={"Authorization": bad_auth_header})
        assert res.status_code == 401
        assert "WWW-Authenticate" in res.headers

    def test_tampered_session_cookie_returns_401(self, client: TestClient):
        """Verifies that spoofed or fabricated session cookies return 401."""
        client.cookies.set("psychhub_session", "fabricated_malicious_session_token")
        res = client.get("/api/v1/auth/me")
        assert res.status_code == 401
        client.cookies.clear()

    # -------------------------------------------------------------------------
    # 3. Session Expiration & Revocation Return HTTP 401
    # -------------------------------------------------------------------------
    def test_expired_session_returns_401(self, client: TestClient, db_session: Session):
        """Verifies that expired sessions fail authorization."""
        email = f"expired_{uuid.uuid4().hex[:6]}@psychhub.org"
        password = "Password123!"
        user, _, token = IdentityService.register_user(db_session, email, password, "Expired", "User")
        IdentityService.verify_email(db_session, token)

        login_res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
        session_token = login_res.json()["session_token"]

        # Manually expire session in DB
        sess = db_session.query(AuthSession).filter_by(user_id=user.id).first()
        sess.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
        db_session.flush()

        res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {session_token}"})
        assert res.status_code == 401
        assert res.json()["code"] == "INVALID_OR_EXPIRED_SESSION"

    def test_revoked_session_returns_401(self, client: TestClient, db_session: Session):
        """Verifies that revoked sessions return 401."""
        email = f"revoked_{uuid.uuid4().hex[:6]}@psychhub.org"
        password = "Password123!"
        user, _, token = IdentityService.register_user(db_session, email, password, "Revoked", "User")
        IdentityService.verify_email(db_session, token)

        login_res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
        session_token = login_res.json()["session_token"]

        sess = db_session.query(AuthSession).filter_by(user_id=user.id).first()
        sess.is_revoked = True
        sess.revoked_at = datetime.now(timezone.utc)
        sess.revocation_reason = "security_test"
        db_session.flush()

        res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {session_token}"})
        assert res.status_code == 401

    def test_absolute_7_day_lifetime_exceeded_returns_401(self, client: TestClient, db_session: Session):
        """Verifies that sessions older than 7 days absolute lifetime are revoked and rejected."""
        email = f"abs_exp_{uuid.uuid4().hex[:6]}@psychhub.org"
        password = "Password123!"
        user, _, token = IdentityService.register_user(db_session, email, password, "Absolute", "Expiry")
        IdentityService.verify_email(db_session, token)

        login_res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
        session_token = login_res.json()["session_token"]

        sess = db_session.query(AuthSession).filter_by(user_id=user.id).first()
        sess.created_at = datetime.now(timezone.utc) - timedelta(days=8)
        db_session.flush()

        res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {session_token}"})
        assert res.status_code == 401
        assert res.json()["code"] == "SESSION_EXPIRED"

    # -------------------------------------------------------------------------
    # 4. Suspended / Deactivated Account Status Returns HTTP 403
    # -------------------------------------------------------------------------
    def test_suspended_account_returns_403(self, client: TestClient, db_session: Session):
        email = f"susp_{uuid.uuid4().hex[:6]}@psychhub.org"
        password = "Password123!"
        user, _, token = IdentityService.register_user(db_session, email, password, "Susp", "User")
        IdentityService.verify_email(db_session, token)

        login_res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
        session_token = login_res.json()["session_token"]

        user.account_status = "suspended"
        db_session.flush()

        res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {session_token}"})
        assert res.status_code == 403
        assert res.json()["code"] == "ACCOUNT_SUSPENDED"

    def test_deactivated_account_returns_403(self, client: TestClient, db_session: Session):
        email = f"deact_{uuid.uuid4().hex[:6]}@psychhub.org"
        password = "Password123!"
        user, _, token = IdentityService.register_user(db_session, email, password, "Deact", "User")
        IdentityService.verify_email(db_session, token)

        login_res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
        session_token = login_res.json()["session_token"]

        user.account_status = "deactivated"
        db_session.flush()

        res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {session_token}"})
        assert res.status_code == 403
        assert res.json()["code"] == "ACCOUNT_DEACTIVATED"

    # -------------------------------------------------------------------------
    # 5. Unauthorized Roles Return HTTP 403 (Default-Deny)
    # -------------------------------------------------------------------------
    def test_client_cannot_publish_pro_profile_403(self, client: TestClient, db_session: Session):
        email = f"client_pro_{uuid.uuid4().hex[:6]}@psychhub.org"
        password = "Password123!"
        user, _, token = IdentityService.register_user(db_session, email, password, "Normal", "Client")
        IdentityService.verify_email(db_session, token)

        login_res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
        session_token = login_res.json()["session_token"]
        headers = {"Authorization": f"Bearer {session_token}"}

        res = client.post("/api/v1/professionals/me/profile/publish", headers=headers)
        assert res.status_code == 403
        assert res.json()["code"] == "FORBIDDEN"

    def test_client_cannot_access_compliance_endpoints_403(self, client: TestClient, db_session: Session):
        email = f"client_comp_{uuid.uuid4().hex[:6]}@psychhub.org"
        password = "Password123!"
        user, _, token = IdentityService.register_user(db_session, email, password, "Client", "Comp")
        IdentityService.verify_email(db_session, token)

        login_res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
        session_token = login_res.json()["session_token"]
        headers = {"Authorization": f"Bearer {session_token}"}

        target_id = uuid.uuid4()
        claim_res = client.post(f"/api/v1/compliance/applications/{target_id}/claim", headers=headers)
        assert claim_res.status_code == 403
        assert claim_res.json()["code"] == "FORBIDDEN"

        approve_res = client.post(f"/api/v1/compliance/applications/{target_id}/approve", headers=headers)
        assert approve_res.status_code == 403
        assert approve_res.json()["code"] == "FORBIDDEN"

    def test_client_cannot_access_staff_administration_403(self, client: TestClient, db_session: Session):
        email = f"client_adm_{uuid.uuid4().hex[:6]}@psychhub.org"
        password = "Password123!"
        user, _, token = IdentityService.register_user(db_session, email, password, "Client", "Adm")
        IdentityService.verify_email(db_session, token)

        login_res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
        session_token = login_res.json()["session_token"]
        headers = {"Authorization": f"Bearer {session_token}"}

        res = client.get("/api/v1/administration/staff", headers=headers)
        assert res.status_code == 403

    def test_professional_cannot_access_compliance_approve_403(self, client: TestClient, db_session: Session):
        email = f"pro_comp_{uuid.uuid4().hex[:6]}@psychhub.org"
        password = "Password123!"
        user, _, token = IdentityService.register_user(db_session, email, password, "Pro", "Only")
        IdentityService.verify_email(db_session, token)

        pro_role = IdentityService._ensure_role(db_session, "professional")
        db_session.add(UserRole(user_id=user.id, role_id=pro_role.id))
        db_session.flush()

        login_res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
        session_token = login_res.json()["session_token"]
        headers = {"Authorization": f"Bearer {session_token}"}

        res = client.post(f"/api/v1/compliance/applications/{uuid.uuid4()}/approve", headers=headers)
        assert res.status_code == 403
        assert res.json()["code"] == "FORBIDDEN"

    # -------------------------------------------------------------------------
    # 6. Empirical Confirmation of Missing Defect Endpoints (DEF-01 & DEF-02)
    # -------------------------------------------------------------------------
    @pytest.mark.parametrize(
        "endpoint,method",
        [
            # DEF-01: Wave 7 Live Sessions Missing Endpoints
            (f"/api/v1/sessions/{uuid.uuid4()}/join-token", "POST"),
            (f"/api/v1/sessions/{uuid.uuid4()}/recording/consent", "POST"),
            (f"/api/v1/sessions/{uuid.uuid4()}/recording/consent-status", "GET"),
            (f"/api/v1/sessions/{uuid.uuid4()}/recording/start", "POST"),
            (f"/api/v1/sessions/{uuid.uuid4()}/recording/stop", "POST"),
            (f"/api/v1/sessions/{uuid.uuid4()}/recording", "GET"),
            (f"/api/v1/sessions/{uuid.uuid4()}/recording/download-url", "POST"),
            ("/api/v1/internal/jibri/webhook", "POST"),
            # DEF-02: Wave 8 Moderation, Ticketing, Safeguarding, Communication Missing Endpoints
            ("/api/v1/support/tickets", "POST"),
            (f"/api/v1/support/tickets/{uuid.uuid4()}/messages", "POST"),
            (f"/api/v1/support/tickets/{uuid.uuid4()}/escalate-to-safeguarding", "POST"),
            (f"/api/v1/safeguarding/cases/{uuid.uuid4()}", "GET"),
            ("/api/v1/communication/notifications/inbox", "GET"),
            ("/api/v1/communication/templates", "POST"),
            ("/api/v1/privacy/dsr", "POST"),
            ("/api/v1/compliance/holds", "POST"),
            (f"/api/v1/admin/professionals/applications/{uuid.uuid4()}/decision", "POST"),
            (f"/api/v1/admin/moderation/programmes/{uuid.uuid4()}/takedown", "POST"),
        ],
    )
    def test_missing_defect_routes_return_404_honestly(
        self, client: TestClient, endpoint: str, method: str
    ):
        """Empirically proves that DEF-01 (Wave 7 Jitsi/Jibri) and DEF-02 (Wave 8 Ops)
        endpoints do not exist in runtime and return HTTP 404, validating the honesty of the report.
        """
        if method == "GET":
            res = client.get(endpoint)
        elif method == "POST":
            res = client.post(endpoint, json={})
        elif method == "PATCH":
            res = client.patch(endpoint, json={})
        else:
            raise ValueError(f"Method {method} not handled")

        assert res.status_code == 404, f"Expected 404 for missing endpoint {method} {endpoint}, got {res.status_code}"

    # -------------------------------------------------------------------------
    # 7. Clinical Governance Gate APP-01 Enforcement (Relationship Creation Blocked)
    # -------------------------------------------------------------------------
    def test_relationship_creation_blocked_by_app01(self, client: TestClient, db_session: Session):
        """Verifies that direct creation of ClientProfessionalRelationship is blocked by APP-01."""
        email = f"app01_user_{uuid.uuid4().hex[:6]}@psychhub.org"
        password = "Password123!"
        user, _, token = IdentityService.register_user(db_session, email, password, "App", "One")
        IdentityService.verify_email(db_session, token)

        login_res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
        session_token = login_res.json()["session_token"]
        headers = {"Authorization": f"Bearer {session_token}"}

        res = client.post(
            "/api/v1/engagements/relationships",
            json={"client_user_id": str(user.id), "professional_profile_id": str(uuid.uuid4())},
            headers=headers,
        )
        assert res.status_code == 403
        assert res.json()["code"] == "RELATIONSHIP_CREATION_BLOCKED_APP01"
