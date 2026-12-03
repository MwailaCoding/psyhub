"""B02 Unit & Integration Tests: Roles, Permissions, RBAC & RLS Context."""
from __future__ import annotations

from datetime import date
import uuid
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.app.api.dependencies.database import set_transaction_rls_context
from backend.app.modules.identity.service import IdentityService
from psychhub_db.models.identity import User, UserRole


class TestB02RolesAndAuthorization:
    """Tests B02 multi-role identity, permission enforcement, default-deny, and RLS context."""

    def test_multi_role_identity_and_permission_union(self, client: TestClient, db_session: Session):
        """Verifies a single central identity can possess multiple roles and union their permissions."""
        email = f"multirole_{uuid.uuid4().hex[:6]}@psychhub.co.ke"
        password = "MultiRolePassword123!"

        user, _, token = IdentityService.register_user(
            db=db_session,
            email=email,
            password=password,
            first_name="Dr. Amina",
            last_name="Ochieng",
            date_of_birth=date(1990, 5, 20),
        )
        IdentityService.verify_email(db_session, token)

        # Assign both 'professional' and 'compliance_officer' roles in addition to 'client'
        prof_role = IdentityService._ensure_role(db_session, "professional")
        comp_role = IdentityService._ensure_role(db_session, "compliance_officer")
        db_session.add(UserRole(user_id=user.id, role_id=prof_role.id))
        db_session.add(UserRole(user_id=user.id, role_id=comp_role.id))
        db_session.flush()

        # Login and inspect /auth/me
        login_res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
        assert login_res.status_code == 200
        session_token = login_res.json()["session_token"]

        me_res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {session_token}"})
        assert me_res.status_code == 200
        me_data = me_res.json()

        assert set(me_data["roles"]) >= {"client", "professional", "compliance_officer"}
        # Permissions union must include client, professional, and compliance permissions
        perms = set(me_data["permissions"])
        assert "booking:create:self" in perms
        assert "service:manage:self" in perms
        assert "credential:verify" in perms

    def test_default_deny_and_cross_role_rejection(self, client: TestClient, db_session: Session):
        """Verifies a standard 'client' cannot access compliance or professional-only endpoints."""
        email = f"only_client_{uuid.uuid4().hex[:6]}@psychhub.co.ke"
        password = "ClientOnlyPassword123!"

        user, _, token = IdentityService.register_user(
            db=db_session,
            email=email,
            password=password,
            first_name="Standard",
            last_name="Client",
            date_of_birth=date(1995, 8, 15),
        )
        IdentityService.verify_email(db_session, token)

        login_res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
        session_token = login_res.json()["session_token"]
        headers = {"Authorization": f"Bearer {session_token}"}

        # 1. Attempting to publish professional profile without 'professional' role -> 403 Forbidden
        pub_res = client.post("/api/v1/professionals/me/profile/publish", headers=headers)
        assert pub_res.status_code == 403
        assert pub_res.json()["code"] == "FORBIDDEN"

        # 2. Attempting to claim compliance application without 'compliance_officer' role -> 403 Forbidden
        claim_res = client.post(f"/api/v1/compliance/applications/{uuid.uuid4()}/claim", headers=headers)
        assert claim_res.status_code == 403
        assert claim_res.json()["code"] == "FORBIDDEN"

        # 3. Attempting to approve compliance application -> 403 Forbidden
        app_res = client.post(f"/api/v1/compliance/applications/{uuid.uuid4()}/approve", headers=headers)
        assert app_res.status_code == 403

    def test_suspended_user_account_blocked_at_auth_boundary(self, client: TestClient, db_session: Session):
        """Verifies a user whose account_status is 'suspended' is denied access with 403 ACCOUNT_SUSPENDED."""
        email = f"suspended_{uuid.uuid4().hex[:6]}@psychhub.co.ke"
        password = "SuspendedPassword123!"

        user, _, token = IdentityService.register_user(
            db=db_session,
            email=email,
            password=password,
            first_name="Suspended",
            last_name="User",
            date_of_birth=date(1992, 10, 10),
        )
        IdentityService.verify_email(db_session, token)

        login_res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
        session_token = login_res.json()["session_token"]

        # Suspend user account
        user.account_status = "suspended"
        db_session.flush()

        # Subsequent authenticated calls must fail with 403 ACCOUNT_SUSPENDED
        me_res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {session_token}"})
        assert me_res.status_code == 403
        assert me_res.json()["code"] == "ACCOUNT_SUSPENDED"

    def test_rls_context_propagation_in_postgresql(self, db_session: Session):
        """Verifies transaction-local RLS GUC variables are set cleanly in PostgreSQL."""
        uid = uuid.uuid4()
        set_transaction_rls_context(db_session, user_id=uid, role="professional")

        current_uid = db_session.execute(text("SELECT current_setting('app.current_user_id', true)")).scalar()
        current_role = db_session.execute(text("SELECT current_setting('app.current_role', true)")).scalar()

        assert current_uid == str(uid)
        assert current_role == "professional"
