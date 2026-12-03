"""B01 Unit & Integration Tests: Registration, Authentication, Lockout & Sessions."""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from psychhub_db.models.identity import User


class TestB01RegistrationAuthSessions:
    """Tests B01 Identity, Registration, Argon2id, Lockout, and Session Management."""

    def test_register_verify_and_login_lifecycle(self, client: TestClient, db_session: Session):
        email = f"b01_user_{uuid.uuid4().hex[:8]}@psychhub.co.ke"
        password = "StrongPassword123!"

        # 1. Register
        reg_res = client.post(
            "/api/v1/auth/register",
            json={
                "email": email,
                "password": password,
                "first_name": "Wanjiku",
                "last_name": "Kamau",
                "date_of_birth": "1995-05-15",
                "account_intent": "client",
            },
        )
        assert reg_res.status_code == 201, reg_res.text
        reg_data = reg_res.json()
        assert reg_data["email"] == email.lower()
        assert reg_data["account_status"] == "pending_verification"
        assert reg_data["email_verified"] is False
        token = reg_data["verification_token_debug"]
        assert token

        # Verify Argon2id hash in database (never plaintext)
        user_in_db = db_session.get(User, uuid.UUID(reg_data["user_id"]))
        assert user_in_db is not None
        assert user_in_db.password_hash != password
        assert user_in_db.password_hash.startswith("$argon2id$")

        # 2. Verify Email
        ver_res = client.post("/api/v1/auth/verify-email", json={"token": token})
        assert ver_res.status_code == 200, ver_res.text
        ver_data = ver_res.json()
        assert ver_data["status"] == "active"
        assert ver_data["email_verified"] is True

        # Reusing verification token must fail with 400 TOKEN_ALREADY_USED
        reuse_res = client.post("/api/v1/auth/verify-email", json={"token": token})
        assert reuse_res.status_code == 400
        assert reuse_res.json()["code"] == "TOKEN_ALREADY_USED"

        # 3. Login
        login_res = client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": password},
        )
        assert login_res.status_code == 200
        login_data = login_res.json()
        assert login_data["account_status"] == "active"
        assert "client" in login_data["roles"]
        assert "psychhub_session" in login_res.cookies

        session_token = login_data["session_token"]

        # 4. Call /auth/me using Bearer token
        me_res = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {session_token}"},
        )
        assert me_res.status_code == 200
        assert me_res.json()["email"] == email.lower()

        # 5. Logout revokes session
        logout_res = client.post(
            "/api/v1/auth/logout",
            headers={"Authorization": f"Bearer {session_token}"},
        )
        assert logout_res.status_code == 200

        # Subsequent request with revoked token must return 401
        me_after_logout = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {session_token}"},
        )
        assert me_after_logout.status_code == 401

    def test_under_13_registration_blocked(self, client: TestClient):
        """Enforces safeguarding rule: users under 13 are strictly barred from registering."""
        under_13_dob = (date.today() - timedelta(days=365 * 10)).isoformat()
        res = client.post(
            "/api/v1/auth/register",
            json={
                "email": f"child_{uuid.uuid4().hex[:6]}@example.com",
                "password": "StrongPassword123!",
                "first_name": "Young",
                "last_name": "User",
                "date_of_birth": under_13_dob,
            },
        )
        assert res.status_code == 422
        assert res.json()["code"] == "INELIGIBLE_AGE"

    def test_duplicate_email_case_insensitive_rejected(self, client: TestClient):
        email = f"DupUser_{uuid.uuid4().hex[:6]}@PsychHub.org"
        res1 = client.post(
            "/api/v1/auth/register",
            json={
                "email": email,
                "password": "StrongPassword123!",
                "first_name": "First",
                "last_name": "User",
                "date_of_birth": "1990-01-01",
            },
        )
        assert res1.status_code == 201

        res2 = client.post(
            "/api/v1/auth/register",
            json={
                "email": email.upper(),
                "password": "StrongPassword123!",
                "first_name": "Second",
                "last_name": "User",
                "date_of_birth": "1990-01-01",
            },
        )
        assert res2.status_code == 409
        assert res2.json()["code"] == "EMAIL_ALREADY_EXISTS"

    def test_five_failed_logins_triggers_15_minute_lockout(self, client: TestClient):
        email = f"lockout_{uuid.uuid4().hex[:6]}@psychhub.org"
        password = "CorrectPassword123!"

        reg = client.post(
            "/api/v1/auth/register",
            json={
                "email": email,
                "password": password,
                "first_name": "Lock",
                "last_name": "Test",
                "date_of_birth": "1990-01-01",
            },
        )
        token = reg.json()["verification_token_debug"]
        client.post("/api/v1/auth/verify-email", json={"token": token})

        # Fail 4 times -> 401
        for _ in range(4):
            r = client.post("/api/v1/auth/login", json={"email": email, "password": "WrongPassword999!"})
            assert r.status_code == 401

        # 5th failure -> 423 Locked
        r5 = client.post("/api/v1/auth/login", json={"email": email, "password": "WrongPassword999!"})
        assert r5.status_code == 423
        assert r5.json()["code"] == "ACCOUNT_LOCKED"

        # Even with correct password while locked -> 423 Locked
        r_valid = client.post("/api/v1/auth/login", json={"email": email, "password": password})
        assert r_valid.status_code == 423

    def test_password_reset_revokes_all_active_sessions(self, client: TestClient, db_session: Session):
        email = f"reset_{uuid.uuid4().hex[:6]}@psychhub.org"
        old_password = "OldPassword123!"
        new_password = "NewPassword456!"

        reg = client.post(
            "/api/v1/auth/register",
            json={
                "email": email,
                "password": old_password,
                "first_name": "Reset",
                "last_name": "User",
                "date_of_birth": "1990-01-01",
            },
        )
        client.post("/api/v1/auth/verify-email", json={"token": reg.json()["verification_token_debug"]})

        login_res = client.post("/api/v1/auth/login", json={"email": email, "password": old_password})
        session_token = login_res.json()["session_token"]

        # Initiate password reset via service to get raw token
        from backend.app.modules.identity.service import IdentityService
        reset_token = IdentityService.forgot_password(db_session, email)
        assert reset_token is not None

        # Perform reset
        reset_res = client.post(
            "/api/v1/auth/reset-password",
            json={"token": reset_token, "new_password": new_password},
        )
        assert reset_res.status_code == 200

        # Old session must be revoked
        me_old = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {session_token}"})
        assert me_old.status_code == 401

        # Login with new password succeeds
        login_new = client.post("/api/v1/auth/login", json={"email": email, "password": new_password})
        assert login_new.status_code == 200
