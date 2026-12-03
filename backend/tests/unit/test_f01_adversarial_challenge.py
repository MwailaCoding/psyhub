"""Adversarial Challenge & Stress Harness for Milestone M1 (F01).

Focus Areas:
1. Immediate Session Revocation Upon Suspension
2. Anti-Self-Elevation (preventing self-role assignment and self-unlock)
3. Sole Administrator Protection (preventing system from having zero active platform admins)
4. Legal Hold Override on Deactivation
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Tuple

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.contracts.auth import AuthenticatedPrincipal
from backend.app.core.exceptions import (
    AuthorizationError,
    ConflictError,
    PsychHubAPIException,
)
from backend.app.modules.administration.schemas import StaffStatusUpdateRequest
from backend.app.modules.administration.service import administration_service
from backend.app.modules.identity.service import IdentityService
from psychhub_db.models.audit import DataRetentionHold
from psychhub_db.models.identity import (
    AuthSession,
    Role,
    User,
    UserRole,
)


def _setup_staff_user(
    client: TestClient,
    db: Session,
    prefix: str,
    roles: List[str],
    account_status: str = "active",
) -> Tuple[User, Dict[str, str], str]:
    """Helper to create user, assign roles, login, and return user, headers, and token."""
    email = f"{prefix}_{uuid.uuid4().hex[:8]}@psychhub.ke"
    password = "CorrectHorseBattery2026!#"

    user, _, token = IdentityService.register_user(
        db=db,
        email=email,
        password=password,
        first_name="Stress",
        last_name="Tester",
    )
    IdentityService.verify_email(db, token)
    user.account_status = account_status
    db.flush()

    for r_name in roles:
        r_obj = IdentityService._ensure_role(db, r_name)
        existing = db.execute(
            select(UserRole).where(UserRole.user_id == user.id, UserRole.role_id == r_obj.id)
        ).scalar_one_or_none()
        if not existing:
            db.add(UserRole(user_id=user.id, role_id=r_obj.id, assigned_at=datetime.now(timezone.utc)))
    db.flush()

    login_res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login_res.status_code == 200, f"Login failed: {login_res.text}"
    session_token = login_res.json()["session_token"]
    headers = {"Authorization": f"Bearer {session_token}"}

    return user, headers, session_token


# =============================================================================
# CHALLENGE 1: Immediate Session Revocation Upon Suspension & Deactivation
# =============================================================================

class TestChallengeSessionRevocation:
    """Stress tests immediate session revocation across multiple sessions, devices, and state transitions."""

    def test_multi_device_session_revocation_on_suspension(self, client: TestClient, db_session: Session):
        """User logs in across 3 devices (3 active sessions).

        When suspended by admin, ALL 3 sessions must be revoked and rejected immediately.
        """
        admin, admin_headers, _ = _setup_staff_user(client, db_session, "admin_rev1", ["platform_admin"])
        target, target_headers_1, token_1 = _setup_staff_user(client, db_session, "target_rev1", ["support_agent"])

        # Create two additional active sessions for target (simulating multiple devices)
        login_2 = client.post("/api/v1/auth/login", json={"email": target.email, "password": "CorrectHorseBattery2026!#"})
        assert login_2.status_code == 200
        token_2 = login_2.json()["session_token"]
        headers_2 = {"Authorization": f"Bearer {token_2}"}

        login_3 = client.post("/api/v1/auth/login", json={"email": target.email, "password": "CorrectHorseBattery2026!#"})
        assert login_3.status_code == 200
        token_3 = login_3.json()["session_token"]
        headers_3 = {"Authorization": f"Bearer {token_3}"}

        # Verify all 3 sessions work before suspension
        assert client.get("/api/v1/auth/me", headers=target_headers_1).status_code == 200
        assert client.get("/api/v1/auth/me", headers=headers_2).status_code == 200
        assert client.get("/api/v1/auth/me", headers=headers_3).status_code == 200

        # Suspend target user via admin endpoint
        suspend_res = client.put(
            f"/api/v1/administration/staff/{target.id}/status",
            headers=admin_headers,
            json={
                "status": "suspended",
                "reason": "Security incident: compromised credentials across multiple endpoints",
                "revoke_all_sessions": True,
            },
        )
        assert suspend_res.status_code == 200
        assert suspend_res.json()["data"]["sessions_revoked"] >= 3

        # Database check: all sessions must be revoked
        sessions = db_session.execute(
            select(AuthSession).where(AuthSession.user_id == target.id)
        ).scalars().all()
        assert len(sessions) >= 3
        for s in sessions:
            assert s.is_revoked is True
            assert s.revoked_at is not None

        # Empirical cutoff check: every single token MUST be rejected
        for h in [target_headers_1, headers_2, headers_3]:
            res = client.get("/api/v1/auth/me", headers=h)
            assert res.status_code in (401, 403), f"Expected 401 or 403, got {res.status_code}"

    def test_deactivation_revokes_sessions_even_if_flag_is_false(self, client: TestClient, db_session: Session):
        """Deactivating account MUST revoke sessions even if caller passes revoke_all_sessions=False."""
        admin, admin_headers, _ = _setup_staff_user(client, db_session, "admin_rev2", ["platform_admin"])
        target, target_headers, _ = _setup_staff_user(client, db_session, "target_rev2", ["content_moderator"])

        assert client.get("/api/v1/auth/me", headers=target_headers).status_code == 200

        # Deactivate with revoke_all_sessions explicitly False
        res = client.put(
            f"/api/v1/administration/staff/{target.id}/status",
            headers=admin_headers,
            json={
                "status": "deactivated",
                "reason": "Staff member contract concluded",
                "revoke_all_sessions": False,
            },
        )
        assert res.status_code == 200

        # Verify sessions in DB are revoked regardless
        sessions = db_session.execute(
            select(AuthSession).where(AuthSession.user_id == target.id)
        ).scalars().all()
        assert len(sessions) > 0
        for s in sessions:
            assert s.is_revoked is True

        # Token must be rejected
        assert client.get("/api/v1/auth/me", headers=target_headers).status_code in (401, 403)

    def test_reactivation_does_not_resurrect_revoked_sessions(self, client: TestClient, db_session: Session):
        """Reactivating a suspended staff user must NOT resurrect previously revoked sessions."""
        admin, admin_headers, _ = _setup_staff_user(client, db_session, "admin_rev3", ["platform_admin"])
        target, target_headers, _ = _setup_staff_user(client, db_session, "target_rev3", ["support_agent"])

        # 1. Suspend target
        client.put(
            f"/api/v1/administration/staff/{target.id}/status",
            headers=admin_headers,
            json={"status": "suspended", "reason": "Temporary suspension for review", "revoke_all_sessions": True},
        )

        # 2. Reactivate target
        client.put(
            f"/api/v1/administration/staff/{target.id}/status",
            headers=admin_headers,
            json={"status": "active", "reason": "Review completed: reinstated", "revoke_all_sessions": False},
        )

        # 3. Old token MUST still be dead (cannot be resurrected)
        res_old = client.get("/api/v1/auth/me", headers=target_headers)
        assert res_old.status_code == 401


# =============================================================================
# CHALLENGE 2: Anti-Self-Elevation Invariants
# =============================================================================

class TestChallengeAntiSelfElevation:
    """Stress tests boundary guards preventing administrators from self-elevating, self-unlocking, or altering own status."""

    def test_self_role_assignment_blocked_on_all_roles(self, client: TestClient, db_session: Session):
        """Platform admin cannot assign ANY role to themselves."""
        admin, admin_headers, _ = _setup_staff_user(client, db_session, "admin_self1", ["platform_admin"])

        roles_to_test = ["compliance_officer", "content_moderator", "support_agent", "platform_admin"]
        for r in roles_to_test:
            res = client.post(
                f"/api/v1/administration/staff/{admin.id}/roles",
                headers=admin_headers,
                json={"role_name": r},
            )
            assert res.status_code == 403
            assert res.json()["code"] == "ERR_SELF_ROLE_ELEVATION_PROHIBITED"

    def test_self_role_revocation_blocked(self, client: TestClient, db_session: Session):
        """Platform admin cannot revoke their own role."""
        admin, admin_headers, _ = _setup_staff_user(client, db_session, "admin_self2", ["platform_admin"])

        res = client.delete(
            f"/api/v1/administration/staff/{admin.id}/roles/platform_admin",
            headers=admin_headers,
        )
        assert res.status_code == 403
        assert res.json()["code"] == "ERR_SELF_ROLE_ELEVATION_PROHIBITED"

    def test_self_status_modification_blocked_via_both_endpoints(self, client: TestClient, db_session: Session):
        """Admin cannot modify their own account status via primary endpoint or canonical alias."""
        admin, admin_headers, _ = _setup_staff_user(client, db_session, "admin_self3", ["platform_admin"])

        # Primary endpoint
        res1 = client.put(
            f"/api/v1/administration/staff/{admin.id}/status",
            headers=admin_headers,
            json={"status": "suspended", "reason": "Self-suspension attempt"},
        )
        assert res1.status_code == 403
        assert res1.json()["code"] == "ERR_SELF_MODIFICATION_PROHIBITED"

        # Canonical alias
        res2 = client.patch(
            f"/api/v1/admin/users/{admin.id}/status",
            headers=admin_headers,
            json={"status": "suspended", "reason": "Self-suspension alias attempt"},
        )
        assert res2.status_code == 403
        assert res2.json()["code"] == "ERR_SELF_MODIFICATION_PROHIBITED"

    def test_self_unlock_blocked_via_both_endpoints(self, client: TestClient, db_session: Session):
        """Staff member with support_agent/platform_admin cannot unlock their own locked account."""
        support, support_headers, _ = _setup_staff_user(client, db_session, "supp_self4", ["support_agent"])

        # Primary unlock endpoint
        res1 = client.post(
            f"/api/v1/administration/users/{support.id}/unlock",
            headers=support_headers,
            json={"verification_method": "self_assertion", "reason": "Unlock myself"},
        )
        assert res1.status_code == 403
        assert res1.json()["code"] == "ERR_SELF_UNLOCK_PROHIBITED"

        # Canonical reset-lockout alias
        res2 = client.post(
            f"/api/v1/admin/users/{support.id}/reset-lockout",
            headers=support_headers,
            json={"verification_method": "self_assertion", "reason": "Unlock myself alias"},
        )
        assert res2.status_code == 403
        assert res2.json()["code"] == "ERR_SELF_UNLOCK_PROHIBITED"

    def test_safeguarding_elevation_blocked_across_all_endpoints(self, client: TestClient, db_session: Session):
        """Platform admin attempting to grant safeguarding roles to ANY user must receive 403 ERR_SAFEGUARDING_ISOLATION_VIOLATION."""
        admin, admin_headers, _ = _setup_staff_user(client, db_session, "admin_sg_blk", ["platform_admin"])
        target, _, _ = _setup_staff_user(client, db_session, "target_sg_blk", ["support_agent"])

        for sg_role in ["safeguarding_lead", "safeguarding_officer"]:
            IdentityService._ensure_role(db_session, sg_role)

            # Via assign role endpoint
            res = client.post(
                f"/api/v1/administration/staff/{target.id}/roles",
                headers=admin_headers,
                json={"role_name": sg_role},
            )
            assert res.status_code == 403
            assert res.json()["code"] == "ERR_SAFEGUARDING_ISOLATION_VIOLATION"

            # Via staff onboarding endpoint
            res_create = client.post(
                "/api/v1/administration/staff",
                headers=admin_headers,
                json={
                    "email": f"sg_attempt_{uuid.uuid4().hex[:6]}@psychhub.ke",
                    "password": "ValidPassword123!#",
                    "first_name": "Illegal",
                    "last_name": "Safeguarding",
                    "roles": [sg_role],
                    "account_status": "active",
                },
            )
            assert res_create.status_code == 403
            assert res_create.json()["code"] == "ERR_SAFEGUARDING_ISOLATION_VIOLATION"


# =============================================================================
# CHALLENGE 3: Sole Administrator Protection
# =============================================================================

class TestChallengeSoleAdministratorProtection:
    """Stress tests sole administrator protection invariants across revocation, suspension, and deactivation."""

    def test_sole_admin_cannot_be_revoked(self, client: TestClient, db_session: Session):
        """When exactly one active platform_admin exists, revocation is strictly prohibited."""
        # Clean existing platform_admin roles
        admin_role = IdentityService._ensure_role(db_session, "platform_admin")
        db_session.query(UserRole).filter(UserRole.role_id == admin_role.id).delete()
        db_session.flush()

        sole_admin, _, _ = _setup_staff_user(client, db_session, "sole_rev", ["platform_admin"])

        # Caller with system principal
        caller = AuthenticatedPrincipal(
            id=uuid.uuid4(),
            email="ops_system@psychhub.ke",
            primary_role="platform_admin",
            roles={"platform_admin"},
        )

        with pytest.raises(PsychHubAPIException) as exc_info:
            administration_service.revoke_role(
                db=db_session,
                user_id=sole_admin.id,
                role_name="platform_admin",
                principal=caller,
            )
        assert exc_info.value.status_code == 400
        assert exc_info.value.code == "ERR_LAST_ADMIN_REVOCATION_PROHIBITED"

    def test_sole_admin_cannot_be_suspended_or_deactivated(self, client: TestClient, db_session: Session):
        """When exactly one active platform_admin exists, status mutation to suspended or deactivated is strictly prohibited."""
        # Clean existing platform_admin roles
        admin_role = IdentityService._ensure_role(db_session, "platform_admin")
        db_session.query(UserRole).filter(UserRole.role_id == admin_role.id).delete()
        db_session.flush()

        sole_admin, _, _ = _setup_staff_user(client, db_session, "sole_stat", ["platform_admin"])

        caller = AuthenticatedPrincipal(
            id=uuid.uuid4(),
            email="ops_system2@psychhub.ke",
            primary_role="platform_admin",
            roles={"platform_admin"},
        )

        # 1. Prohibit suspension
        with pytest.raises(PsychHubAPIException) as exc_susp:
            administration_service.update_staff_status(
                db=db_session,
                user_id=sole_admin.id,
                payload=StaffStatusUpdateRequest(status="suspended", reason="Prohibited suspension"),
                principal=caller,
            )
        assert exc_susp.value.status_code == 400
        assert exc_susp.value.code == "ERR_LAST_ADMIN_REVOCATION_PROHIBITED"

        # 2. Prohibit deactivation
        with pytest.raises(PsychHubAPIException) as exc_deact:
            administration_service.update_staff_status(
                db=db_session,
                user_id=sole_admin.id,
                payload=StaffStatusUpdateRequest(status="deactivated", reason="Prohibited deactivation"),
                principal=caller,
            )
        assert exc_deact.value.status_code == 400
        assert exc_deact.value.code == "ERR_LAST_ADMIN_REVOCATION_PROHIBITED"

    def test_suspended_admin_does_not_count_towards_active_pool(self, client: TestClient, db_session: Session):
        """If admin A is active and admin B is suspended, admin A is the sole ACTIVE admin and cannot be suspended."""
        admin_role = IdentityService._ensure_role(db_session, "platform_admin")
        db_session.query(UserRole).filter(UserRole.role_id == admin_role.id).delete()
        db_session.flush()

        admin_a, _, _ = _setup_staff_user(client, db_session, "admin_a", ["platform_admin"], account_status="active")
        # Setup admin_b and mark suspended in db
        admin_b, _, _ = _setup_staff_user(client, db_session, "admin_b", ["platform_admin"], account_status="active")
        admin_b.account_status = "suspended"
        db_session.flush()

        caller = AuthenticatedPrincipal(
            id=uuid.uuid4(),
            email="ops_system3@psychhub.ke",
            primary_role="platform_admin",
            roles={"platform_admin"},
        )

        # Attempting to suspend admin_a must fail because admin_b is suspended (active count is 1)
        with pytest.raises(PsychHubAPIException) as exc_info:
            administration_service.update_staff_status(
                db=db_session,
                user_id=admin_a.id,
                payload=StaffStatusUpdateRequest(status="suspended", reason="Should fail: sole active admin"),
                principal=caller,
            )
        assert exc_info.value.status_code == 400
        assert exc_info.value.code == "ERR_LAST_ADMIN_REVOCATION_PROHIBITED"


# =============================================================================
# CHALLENGE 4: Legal Hold Override on Deactivation
# =============================================================================

class TestChallengeLegalHoldOverride:
    """Stress tests Kenya DPA Section 40 and statutory retention hold enforcement on account deactivations."""

    def test_all_hold_types_block_deactivation(self, client: TestClient, db_session: Session):
        """Active holds of any category (legal_hold, safeguarding_hold, regulatory_hold) strictly block deactivation."""
        admin, admin_headers, _ = _setup_staff_user(client, db_session, "admin_hold_t", ["platform_admin"])

        hold_types = ["legal_hold", "safeguarding_hold", "regulatory_hold"]
        for h_type in hold_types:
            target, _, _ = _setup_staff_user(client, db_session, f"target_{h_type[:6]}", ["support_agent"])

            # Add active hold
            hold = DataRetentionHold(
                hold_reference=f"HOLD-{uuid.uuid4().hex[:8].upper()}",
                hold_type=h_type,
                target_entity_type="user",
                target_entity_id=target.id,
                reason=f"Active statutory retention under {h_type}",
                placed_by_user_id=admin.id,
                is_active=True,
                placed_at=datetime.now(timezone.utc),
            )
            db_session.add(hold)
            db_session.flush()

            # Attempt deactivation via primary endpoint
            res = client.put(
                f"/api/v1/administration/staff/{target.id}/status",
                headers=admin_headers,
                json={"status": "deactivated", "reason": "Attempted deletion under hold"},
            )
            assert res.status_code == 409
            assert res.json()["code"] == "ERR_ACTIVE_HOLD_BLOCKS_DEACTIVATION"

            # Attempt deactivation via canonical alias
            res_alias = client.patch(
                f"/api/v1/admin/users/{target.id}/status",
                headers=admin_headers,
                json={"status": "deactivated", "reason": "Attempted deletion under hold alias"},
            )
            assert res_alias.status_code == 409
            assert res_alias.json()["code"] == "ERR_ACTIVE_HOLD_BLOCKS_DEACTIVATION"

    def test_inactive_hold_permits_deactivation(self, client: TestClient, db_session: Session):
        """When a hold has been released (is_active=False), account deactivation succeeds."""
        admin, admin_headers, _ = _setup_staff_user(client, db_session, "admin_rel", ["platform_admin"])
        target, _, _ = _setup_staff_user(client, db_session, "target_rel", ["support_agent"])

        # Add inactive / released hold
        released_hold = DataRetentionHold(
            hold_reference=f"HOLD-REL-{uuid.uuid4().hex[:6].upper()}",
            hold_type="legal_hold",
            target_entity_type="user",
            target_entity_id=target.id,
            reason="Prior court inquiry concluded; hold lifted",
            placed_by_user_id=admin.id,
            is_active=False,  # Inactive!
            placed_at=datetime.now(timezone.utc) - timedelta(days=30),
            released_at=datetime.now(timezone.utc) - timedelta(days=5),
            released_by_user_id=admin.id,
        )
        db_session.add(released_hold)
        db_session.flush()

        # Deactivation should now SUCCEED
        res = client.put(
            f"/api/v1/administration/staff/{target.id}/status",
            headers=admin_headers,
            json={"status": "deactivated", "reason": "Routine offboarding post inquiry"},
        )
        assert res.status_code == 200
        assert res.json()["data"]["current_status"] == "deactivated"

    def test_suspension_allowed_under_active_legal_hold(self, client: TestClient, db_session: Session):
        """Active legal hold prevents record erasure (deactivation), but permits security suspension."""
        admin, admin_headers, _ = _setup_staff_user(client, db_session, "admin_susp_hold", ["platform_admin"])
        target, _, _ = _setup_staff_user(client, db_session, "target_susp_hold", ["support_agent"])

        # Add active legal hold
        hold = DataRetentionHold(
            hold_reference=f"HOLD-{uuid.uuid4().hex[:8].upper()}",
            hold_type="legal_hold",
            target_entity_type="user",
            target_entity_id=target.id,
            reason="Active legal proceeding pending",
            placed_by_user_id=admin.id,
            is_active=True,
            placed_at=datetime.now(timezone.utc),
        )
        db_session.add(hold)
        db_session.flush()

        # Suspending the user during an investigation is permitted and expected
        res = client.put(
            f"/api/v1/administration/staff/{target.id}/status",
            headers=admin_headers,
            json={"status": "suspended", "reason": "Security quarantine pending legal resolution"},
        )
        assert res.status_code == 200
        assert res.json()["data"]["current_status"] == "suspended"
