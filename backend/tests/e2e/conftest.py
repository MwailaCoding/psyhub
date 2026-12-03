"""Group B E2E Test Fixtures and Opaque-Box Automation Helpers."""
from __future__ import annotations

import uuid
from typing import Any, Dict, List, Optional, Tuple
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.app.modules.identity.service import IdentityService
from backend.app.modules.professionals.service import ProfessionalServiceManager
from psychhub_db.models.identity import UserRole


@pytest.fixture
def default_category(db_session: Session):
    """Ensures a default ProfessionalCategory exists in the test database."""
    return ProfessionalServiceManager.ensure_default_category(db_session)


@pytest.fixture
def e2e_user_factory(client: TestClient, db_session: Session):
    """Factory fixture for registering, verifying, and logging in users via opaque-box APIs."""

    def _create_user(
        email: Optional[str] = None,
        password: str = "StrongPassword123!",
        first_name: str = "Amina",
        last_name: str = "Kamau",
        date_of_birth: str = "1992-06-15",
        account_intent: str = "client",
        roles: Optional[List[str]] = None,
    ) -> Tuple[Dict[str, Any], Dict[str, str], str, str]:
        if not email:
            email = f"e2e_{uuid.uuid4().hex[:8]}@psychhub.co.ke"

        # 1. Register via public API
        reg_res = client.post(
            "/api/v1/auth/register",
            json={
                "email": email,
                "password": password,
                "first_name": first_name,
                "last_name": last_name,
                "date_of_birth": date_of_birth,
                "account_intent": account_intent,
            },
        )
        assert reg_res.status_code == 201, f"Registration failed: {reg_res.text}"
        reg_data = reg_res.json()
        token = reg_data.get("verification_token_debug")
        user_id = reg_data["user_id"]

        # 2. Verify email via public API
        if token:
            ver_res = client.post("/api/v1/auth/verify-email", json={"token": token})
            assert ver_res.status_code == 200, f"Email verification failed: {ver_res.text}"

        # 3. Add extra roles if requested (administrative setup)
        if roles:
            existing_role_ids = {
                ur.role_id for ur in db_session.query(UserRole).filter(UserRole.user_id == uuid.UUID(user_id)).all()
            }
            for rname in roles:
                role = IdentityService._ensure_role(db_session, rname)
                if role.id not in existing_role_ids:
                    db_session.add(UserRole(user_id=uuid.UUID(user_id), role_id=role.id))
                    existing_role_ids.add(role.id)
            db_session.flush()

        # 4. Login via public API
        login_res = client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": password},
        )
        assert login_res.status_code == 200, f"Login failed: {login_res.text}"
        login_data = login_res.json()
        session_token = login_data["session_token"]
        auth_headers = {"Authorization": f"Bearer {session_token}"}
        session_cookie = login_res.cookies.get("psychhub_session", session_token)

        return login_data, auth_headers, session_cookie, password

    return _create_user


@pytest.fixture
def compliance_reviewer(e2e_user_factory) -> Tuple[Dict[str, Any], Dict[str, str]]:
    """Provides an authenticated compliance officer principal and headers."""
    reviewer_data, headers, _, _ = e2e_user_factory(
        first_name="Compliance",
        last_name="Reviewer",
        roles=["compliance_officer", "credential_verifier"],
    )
    return reviewer_data, headers


@pytest.fixture
def clinical_director(e2e_user_factory) -> Tuple[Dict[str, Any], Dict[str, str]]:
    """Provides an authenticated clinical director principal and headers."""
    director_data, headers, _, _ = e2e_user_factory(
        first_name="Clinical",
        last_name="Director",
        roles=["clinical_director"],
    )
    return director_data, headers
