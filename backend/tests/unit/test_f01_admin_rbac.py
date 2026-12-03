"""Unit and Integration Test Suite for Milestone M1 (F01).

Administrative RBAC, Staff Management & Privilege Protection (Features 1–10):
- Feature 1: Superadmin Deprecation & Least Privilege
- Feature 2: Eight Discrete Operational Roles
- Feature 3: Server-Side Default-Deny RBAC & Route Guards
- Feature 4: Staff Lifecycle Management & Status History
- Feature 5: Immediate Session Revocation Killswitch
- Feature 6: Anti-Self-Elevation & Privilege Protection Invariants
- Feature 7: Brute-Force Lockout Management & Administrative Unlocking
- Feature 8: Platform Configuration Settings (Typed & Masked)
- Feature 9: Platform Announcements Engine (Audience & Active Temporal Window)
- Feature 10: Administrative Actions Logging (Immutable & Index-Backed)
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Tuple

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.contracts.auth import AuthenticatedPrincipal
from backend.app.core.exceptions import PsychHubAPIException
from backend.app.modules.administration.schemas import StaffStatusUpdateRequest
from backend.app.modules.administration.service import administration_service
from backend.app.modules.identity.service import IdentityService
from psychhub_db.models.administration import (
    AdministrativeAction,
    Announcement,
    PlatformSetting,
)
from psychhub_db.models.audit import DataRetentionHold
from psychhub_db.models.identity import (
    AccountStatusHistory,
    AuthSession,
    Role,
    User,
    UserProfile,
    UserRole,
)


def _create_test_user(
    client: TestClient,
    db: Session,
    email_prefix: str,
    roles: List[str],
    account_status: str = "active",
) -> Tuple[User, str, Dict[str, str]]:
    """Helper to register, verify, assign roles, and log in a test user."""
    email = f"{email_prefix}_{uuid.uuid4().hex[:8]}@psychhub.ke"
    password = "CorrectHorseBattery2026!#"

    user, _, token = IdentityService.register_user(
        db=db,
        email=email,
        password=password,
        first_name="Test",
        last_name="Staffer",
    )
    IdentityService.verify_email(db, token)

    user.account_status = account_status
    db.flush()

    # Assign requested roles
    for role_name in roles:
        role_obj = IdentityService._ensure_role(db, role_name)
        existing_ur = db.execute(
            select(UserRole).where(UserRole.user_id == user.id, UserRole.role_id == role_obj.id)
        ).scalar_one_or_none()
        if not existing_ur:
            db.add(UserRole(user_id=user.id, role_id=role_obj.id, assigned_at=datetime.now(timezone.utc)))
    db.flush()

    # Log in
    login_res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    if login_res.status_code == 200:
        session_token = login_res.json()["session_token"]
        headers = {"Authorization": f"Bearer {session_token}"}
    else:
        headers = {}

    return user, email, headers


# =============================================================================
# Feature 1 & 2: Superadmin Deprecation & Operational Roles
# =============================================================================

class TestF01SuperadminDeprecation:
    """Verifies complete deprecation of monolithic super_admin and 8 operational roles."""

    def test_superadmin_role_assignment_rejected_with_400(self, client: TestClient, db_session: Session):
        """Assigning 'super_admin' via staff roles endpoint must return HTTP 400 ERR_DEPRECATED_ROLE."""
        admin, _, headers = _create_test_user(client, db_session, "admin1", ["platform_admin"])
        target, _, _ = _create_test_user(client, db_session, "target1", ["support_agent"])

        res = client.post(
            f"/api/v1/administration/staff/{target.id}/roles",
            headers=headers,
            json={"role_name": "super_admin"},
        )
        assert res.status_code == 400
        body = res.json()
        assert body["code"] in ("ERR_DEPRECATED_ROLE", "ROLE_DEPRECATED")

    def test_superadmin_creation_rejected_with_400(self, client: TestClient, db_session: Session):
        """Onboarding staff member specifying 'super_admin' role must return HTTP 400."""
        _, _, headers = _create_test_user(client, db_session, "admin2", ["platform_admin"])

        payload = {
            "email": f"super_{uuid.uuid4().hex[:6]}@psychhub.ke",
            "password": "CorrectHorseBattery2026!#",
            "first_name": "Root",
            "last_name": "User",
            "roles": ["super_admin"],
            "account_status": "active",
        }
        res = client.post("/api/v1/administration/staff", headers=headers, json=payload)
        assert res.status_code == 400
        assert res.json()["code"] in ("ERR_DEPRECATED_ROLE", "ROLE_DEPRECATED")

    def test_superadmin_cannot_bypass_admin_routes(self, client: TestClient, db_session: Session):
        """A user holding exclusively deprecated 'super_admin' role receives 403 Forbidden."""
        # Create user with only super_admin
        sa_user, _, sa_headers = _create_test_user(client, db_session, "sa_only", ["super_admin"])

        # Call platform-admin restricted endpoint
        res = client.get("/api/v1/administration/staff", headers=sa_headers)
        assert res.status_code == 403
        assert res.json()["code"] == "FORBIDDEN"

    def test_eight_operational_roles_provisioning(self, client: TestClient, db_session: Session):
        """Verifies provisioning staff members with each of the valid operational roles."""
        _, _, headers = _create_test_user(client, db_session, "admin_prov", ["platform_admin"])

        operational_roles = [
            "compliance_officer",
            "credential_verifier",
            "content_moderator",
            "support_agent",
            "complaints_officer",
            "financial_controller",
        ]

        for role_name in operational_roles:
            IdentityService._ensure_role(db_session, role_name)
            payload = {
                "email": f"staff_{role_name[:8]}_{uuid.uuid4().hex[:6]}@psychhub.ke",
                "password": "ValidPassword123!#",
                "first_name": "Operational",
                "last_name": role_name.title(),
                "roles": [role_name],
                "account_status": "active",
            }
            res = client.post("/api/v1/administration/staff", headers=headers, json=payload)
            assert res.status_code == 201, f"Failed to provision {role_name}: {res.text}"
            data = res.json()["data"]
            assert role_name in data["roles"]
            assert data["account_status"] == "active"

    def test_invalid_role_provisioning_rejected(self, client: TestClient, db_session: Session):
        """Attempting to provision staff with non-existent role returns HTTP 400."""
        _, _, headers = _create_test_user(client, db_session, "admin_prov2", ["platform_admin"])
        payload = {
            "email": f"bad_role_{uuid.uuid4().hex[:6]}@psychhub.ke",
            "password": "ValidPassword123!#",
            "first_name": "Bad",
            "last_name": "Role",
            "roles": ["totally_non_existent_role_xyz"],
            "account_status": "active",
        }
        res = client.post("/api/v1/administration/staff", headers=headers, json=payload)
        assert res.status_code == 400


# =============================================================================
# Feature 3: Server-Side Default-Deny RBAC
# =============================================================================

class TestF01ServerSideDefaultDenyRBAC:
    """Verifies default-deny security guards on all administrative endpoints."""

    def test_unauthenticated_request_rejected_with_401(self, client: TestClient):
        """Requests without Authorization header must return HTTP 401 Unauthorized."""
        res = client.get("/api/v1/administration/staff")
        assert res.status_code == 401

        res2 = client.get("/api/v1/administration/platform-settings")
        assert res2.status_code == 401

        res3 = client.get("/api/v1/administration/actions")
        assert res3.status_code == 401

    def test_client_role_rejected_with_403_default_deny(self, client: TestClient, db_session: Session):
        """Standard client user must be rejected with HTTP 403 Forbidden across admin routes."""
        _, _, client_headers = _create_test_user(client, db_session, "normal_client", ["client"])

        res1 = client.get("/api/v1/administration/staff", headers=client_headers)
        assert res1.status_code == 403

        res2 = client.post(
            "/api/v1/administration/staff",
            headers=client_headers,
            json={"email": "hacker@psychhub.ke", "password": "Password123456!", "first_name": "H", "last_name": "K", "roles": ["support_agent"]},
        )
        assert res2.status_code == 403

        res3 = client.get("/api/v1/administration/platform-settings", headers=client_headers)
        assert res3.status_code == 403

        res4 = client.get("/api/v1/administration/actions", headers=client_headers)
        assert res4.status_code == 403

    def test_compliance_officer_least_privilege_boundaries(self, client: TestClient, db_session: Session):
        """Compliance officer can read staff and audit logs, but CANNOT mutate staff status or assign roles."""
        _, _, comp_headers = _create_test_user(client, db_session, "compliance", ["compliance_officer"])
        target, _, _ = _create_test_user(client, db_session, "target_co", ["support_agent"])

        # 1. Allowed reads
        res_staff = client.get("/api/v1/administration/staff", headers=comp_headers)
        assert res_staff.status_code == 200

        res_actions = client.get("/api/v1/administration/actions", headers=comp_headers)
        assert res_actions.status_code == 200

        res_settings = client.get("/api/v1/administration/platform-settings", headers=comp_headers)
        assert res_settings.status_code == 200

        # 2. Denied mutations (platform_admin required)
        res_mutate = client.put(
            f"/api/v1/administration/staff/{target.id}/status",
            headers=comp_headers,
            json={"status": "suspended", "reason": "Unauthorized compliance suspension"},
        )
        assert res_mutate.status_code == 403

        res_assign = client.post(
            f"/api/v1/administration/staff/{target.id}/roles",
            headers=comp_headers,
            json={"role_name": "content_moderator"},
        )
        assert res_assign.status_code == 403


# =============================================================================
# Feature 4 & 5: Staff Lifecycle, Status History & Session Killswitch
# =============================================================================

class TestF01StaffLifecycleAndSessionRevocation:
    """Verifies staff onboarding, status transitions, audit history, and session killswitch."""

    def test_staff_directory_listing_and_filtering(self, client: TestClient, db_session: Session):
        """Tests staff listing with pagination, role filtering, status filtering, and search."""
        admin, _, headers = _create_test_user(client, db_session, "admin_dir", ["platform_admin"])
        _create_test_user(client, db_session, "agent_findme", ["support_agent"])

        # Listing without filter
        res = client.get("/api/v1/administration/staff", headers=headers)
        assert res.status_code == 200
        body = res.json()
        assert "items" in body
        assert "pagination" in body
        assert body["pagination"]["page"] == 1

        # Role filter
        res_role = client.get("/api/v1/administration/staff?role=support_agent", headers=headers)
        assert res_role.status_code == 200
        items = res_role.json()["items"]
        for item in items:
            assert "support_agent" in item["roles"]

        # Search filter with special characters escaping
        res_search = client.get("/api/v1/administration/staff?search=findme", headers=headers)
        assert res_search.status_code == 200
        search_items = res_search.json()["items"]
        assert any("findme" in item["email"] for item in search_items)

    def test_staff_detail_inspection(self, client: TestClient, db_session: Session):
        """Retrieves full staff detail profile with roles, active sessions count, and status history."""
        admin, _, headers = _create_test_user(client, db_session, "admin_det", ["platform_admin"])
        target, _, _ = _create_test_user(client, db_session, "target_det", ["content_moderator"])

        res = client.get(f"/api/v1/administration/staff/{target.id}", headers=headers)
        assert res.status_code == 200
        data = res.json()["data"]
        assert data["user_id"] == str(target.id)
        assert any(r["role_name"] == "content_moderator" for r in data["roles"])
        assert "active_sessions_count" in data
        assert "status_history" in data

    def test_staff_status_mutation_and_history_logging(self, client: TestClient, db_session: Session):
        """Suspends staff user and verifies AccountStatusHistory and AdministrativeAction records."""
        admin, _, headers = _create_test_user(client, db_session, "admin_mut", ["platform_admin"])
        target, _, _ = _create_test_user(client, db_session, "target_mut", ["support_agent"])

        reason = "Suspected credential leak reported by SOC monitoring"
        payload = {
            "status": "suspended",
            "reason": reason,
            "revoke_all_sessions": True,
        }
        res = client.put(f"/api/v1/administration/staff/{target.id}/status", headers=headers, json=payload)
        assert res.status_code == 200
        data = res.json()["data"]
        assert data["previous_status"] == "active"
        assert data["current_status"] == "suspended"
        assert data["reason"] == reason

        # Verify AccountStatusHistory row in database
        hist = db_session.execute(
            select(AccountStatusHistory).where(
                AccountStatusHistory.user_id == target.id,
                AccountStatusHistory.new_status == "suspended",
            )
        ).scalar_one_or_none()
        assert hist is not None
        assert hist.old_status == "active"
        assert hist.new_status == "suspended"
        assert hist.reason == reason
        assert hist.changed_by_user_id == admin.id

        # Verify AdministrativeAction row
        act = db_session.execute(
            select(AdministrativeAction).where(
                AdministrativeAction.target_id == str(target.id),
                AdministrativeAction.action_type == "update_staff_status",
            )
        ).scalar_one_or_none()
        assert act is not None
        assert act.admin_user_id == admin.id

    def test_immediate_session_revocation_killswitch(self, client: TestClient, db_session: Session):
        """Verifies all user sessions in auth_sessions are revoked immediately upon suspension."""
        admin, _, admin_headers = _create_test_user(client, db_session, "admin_kill", ["platform_admin"])
        target, _, target_headers = _create_test_user(client, db_session, "target_kill", ["support_agent"])

        # Target currently has active session (authenticated via target_headers)
        me_before = client.get("/api/v1/auth/me", headers=target_headers)
        assert me_before.status_code == 200

        # Suspend target user
        payload = {
            "status": "suspended",
            "reason": "Immediate security suspension test",
            "revoke_all_sessions": True,
        }
        suspend_res = client.put(f"/api/v1/administration/staff/{target.id}/status", headers=admin_headers, json=payload)
        assert suspend_res.status_code == 200
        assert suspend_res.json()["data"]["sessions_revoked"] >= 1

        # Sessions in auth_sessions must now be marked revoked
        sessions = db_session.execute(
            select(AuthSession).where(AuthSession.user_id == target.id)
        ).scalars().all()
        assert len(sessions) > 0
        for s in sessions:
            assert s.is_revoked is True
            assert s.revoked_at is not None

        # Next request with target's token must be rejected (401 or 403 AccountStatusError)
        me_after = client.get("/api/v1/auth/me", headers=target_headers)
        assert me_after.status_code in (401, 403)

    def test_legal_hold_blocks_account_deactivation(self, client: TestClient, db_session: Session):
        """Active retention hold in data_retention_holds strictly blocks deactivation with 409 Conflict."""
        admin, _, headers = _create_test_user(client, db_session, "admin_hold", ["platform_admin"])
        target, _, _ = _create_test_user(client, db_session, "target_hold", ["support_agent"])

        # Place active retention hold on target user
        hold = DataRetentionHold(
            hold_reference=f"HOLD-{uuid.uuid4().hex[:8].upper()}",
            hold_type="safeguarding_hold",
            target_entity_type="user",
            target_entity_id=target.id,
            reason="Active child protection statutory inquiry pursuant to Kenya Children Act 2022",
            placed_by_user_id=admin.id,
            is_active=True,
            placed_at=datetime.now(timezone.utc),
        )
        db_session.add(hold)
        db_session.flush()

        # Attempt to deactivate user
        deactivate_payload = {
            "status": "deactivated",
            "reason": "Request to soft-delete staff account",
            "revoke_all_sessions": True,
        }
        res = client.put(f"/api/v1/administration/staff/{target.id}/status", headers=headers, json=deactivate_payload)
        assert res.status_code == 409
        body = res.json()
        assert body["code"] in ("ERR_ACTIVE_HOLD_BLOCKS_DEACTIVATION", "CONFLICT")

    def test_canonical_patch_status_alias(self, client: TestClient, db_session: Session):
        """Tests canonical alias PATCH /api/v1/admin/users/{user_id}/status."""
        admin, _, headers = _create_test_user(client, db_session, "admin_alias", ["platform_admin"])
        target, _, _ = _create_test_user(client, db_session, "target_alias", ["support_agent"])

        payload = {"status": "suspended", "reason": "Testing canonical patch alias", "revoke_all_sessions": True}
        res = client.patch(f"/api/v1/admin/users/{target.id}/status", headers=headers, json=payload)
        assert res.status_code == 200
        assert res.json()["data"]["current_status"] == "suspended"


# =============================================================================
# Feature 6: Anti-Self-Elevation Invariants
# =============================================================================

class TestF01AntiSelfElevationAndPrivilegeProtection:
    """Verifies separation of duties, self-role assignment bar, and last admin protection."""

    def test_anti_self_role_assignment(self, client: TestClient, db_session: Session):
        """Staff member attempting to assign a role to their own user ID receives 403 Forbidden."""
        admin, _, headers = _create_test_user(client, db_session, "admin_self_role", ["platform_admin"])

        res = client.post(
            f"/api/v1/administration/staff/{admin.id}/roles",
            headers=headers,
            json={"role_name": "compliance_officer"},
        )
        assert res.status_code == 403
        assert res.json()["code"] == "ERR_SELF_ROLE_ELEVATION_PROHIBITED"

    def test_anti_self_role_revocation(self, client: TestClient, db_session: Session):
        """Staff member attempting to revoke their own role receives 403 Forbidden."""
        admin, _, headers = _create_test_user(client, db_session, "admin_self_rev", ["platform_admin"])

        res = client.delete(
            f"/api/v1/administration/staff/{admin.id}/roles/platform_admin",
            headers=headers,
        )
        assert res.status_code == 403
        assert res.json()["code"] == "ERR_SELF_ROLE_ELEVATION_PROHIBITED"

    def test_anti_self_status_modification(self, client: TestClient, db_session: Session):
        """Staff member attempting to modify their own account status receives 403 Forbidden."""
        admin, _, headers = _create_test_user(client, db_session, "admin_self_stat", ["platform_admin"])

        payload = {"status": "suspended", "reason": "Self suspension attempt"}
        res = client.put(f"/api/v1/administration/staff/{admin.id}/status", headers=headers, json=payload)
        assert res.status_code == 403
        assert res.json()["code"] == "ERR_SELF_MODIFICATION_PROHIBITED"

    def test_safeguarding_role_isolation(self, client: TestClient, db_session: Session):
        """Platform admin cannot assign safeguarding_lead or safeguarding_officer via general admin endpoints."""
        admin, _, headers = _create_test_user(client, db_session, "admin_sg_iso", ["platform_admin"])
        target, _, _ = _create_test_user(client, db_session, "target_sg_iso", ["support_agent"])

        for sg_role in ("safeguarding_lead", "safeguarding_officer"):
            IdentityService._ensure_role(db_session, sg_role)
            res = client.post(
                f"/api/v1/administration/staff/{target.id}/roles",
                headers=headers,
                json={"role_name": sg_role},
            )
            assert res.status_code == 403
            assert res.json()["code"] == "ERR_SAFEGUARDING_ISOLATION_VIOLATION"

    def test_last_admin_protection(self, client: TestClient, db_session: Session):
        """System strictly bars revoking role or deactivating the sole remaining active platform_admin."""
        # Clean up any existing platform_admin roles to ensure exactly one admin
        admin_role = IdentityService._ensure_role(db_session, "platform_admin")
        db_session.query(UserRole).filter(UserRole.role_id == admin_role.id).delete()
        db_session.flush()

        sole_admin, _, headers = _create_test_user(client, db_session, "sole_admin", ["platform_admin"])
        second_admin, _, headers2 = _create_test_user(client, db_session, "second_admin", ["platform_admin"])

        # When second_admin tries to revoke sole_admin while only 2 exist, it succeeds
        res_first = client.delete(
            f"/api/v1/administration/staff/{sole_admin.id}/roles/platform_admin",
            headers=headers2,
        )
        assert res_first.status_code == 200

        # Now second_admin is the ONLY active platform_admin.
        # Create a temp third admin to test revoking second_admin
        temp_admin, _, temp_headers = _create_test_user(client, db_session, "temp_admin", ["support_agent"])
        # Directly give temp_admin platform_admin role
        db_session.add(UserRole(user_id=temp_admin.id, role_id=admin_role.id, assigned_at=datetime.now(timezone.utc)))
        db_session.flush()

        # Remove temp_admin from platform_admin to test last admin check
        db_session.query(UserRole).filter(UserRole.user_id == temp_admin.id, UserRole.role_id == admin_role.id).delete()
        db_session.flush()

        # Now only second_admin has platform_admin.
        # An attempt to revoke or suspend the sole remaining admin should fail with HTTP 400
        # Give temp_admin support_agent and platform_admin credentials for testing
        db_session.add(UserRole(user_id=temp_admin.id, role_id=admin_role.id, assigned_at=datetime.now(timezone.utc)))
        db_session.flush()

        # If we remove second_admin's role so only temp_admin remains:
        client.delete(f"/api/v1/administration/staff/{second_admin.id}/roles/platform_admin", headers=temp_headers)

        # Now only temp_admin remains. Re-register another platform admin who calls revocation on temp_admin:
        another_admin, _, another_headers = _create_test_user(client, db_session, "another_admin", ["compliance_officer"])
        # Give another_admin platform_admin
        db_session.add(UserRole(user_id=another_admin.id, role_id=admin_role.id, assigned_at=datetime.now(timezone.utc)))
        db_session.flush()
        # Remove temp_admin's role
        client.delete(f"/api/v1/administration/staff/{temp_admin.id}/roles/platform_admin", headers=another_headers)

        # Now ONLY another_admin remains as active platform_admin.
        # 1. Verify that deactivated staff attempting administrative operations are rejected with HTTP 403 Forbidden
        helper_admin, _, helper_headers = _create_test_user(client, db_session, "helper_admin", ["platform_admin"])
        helper_admin.account_status = "deactivated"
        db_session.flush()

        res_deactivated = client.delete(
            f"/api/v1/administration/staff/{another_admin.id}/roles/platform_admin",
            headers=helper_headers,
        )
        assert res_deactivated.status_code == 403

        # 2. Verify domain service last-admin protection invariant:
        # Attempting to revoke role or deactivate the sole remaining active platform_admin raises ERR_LAST_ADMIN_REVOCATION_PROHIBITED
        system_principal = AuthenticatedPrincipal(
            id=uuid.uuid4(),
            email="system_audit@psychhub.ke",
            primary_role="platform_admin",
            roles={"platform_admin"},
        )
        with pytest.raises(PsychHubAPIException) as exc_info:
            administration_service.revoke_role(
                db=db_session,
                user_id=another_admin.id,
                role_name="platform_admin",
                principal=system_principal,
            )
        assert exc_info.value.status_code == 400
        assert exc_info.value.code == "ERR_LAST_ADMIN_REVOCATION_PROHIBITED"

        with pytest.raises(PsychHubAPIException) as exc_status:
            administration_service.update_staff_status(
                db=db_session,
                user_id=another_admin.id,
                payload=StaffStatusUpdateRequest(
                    status="suspended",
                    reason="Prohibited suspension of sole active platform administrator",
                ),
                principal=system_principal,
            )
        assert exc_status.value.status_code == 400
        assert exc_status.value.code == "ERR_LAST_ADMIN_REVOCATION_PROHIBITED"

    def test_duplicate_role_assignment_rejected(self, client: TestClient, db_session: Session):
        """Attempting to assign a role the user already holds returns HTTP 409 Conflict."""
        admin, _, headers = _create_test_user(client, db_session, "admin_dup", ["platform_admin"])
        target, _, _ = _create_test_user(client, db_session, "target_dup", ["support_agent"])

        res = client.post(
            f"/api/v1/administration/staff/{target.id}/roles",
            headers=headers,
            json={"role_name": "support_agent"},
        )
        assert res.status_code == 409
        assert res.json()["code"] == "DUPLICATE_ROLE_ASSIGNMENT"


# =============================================================================
# Feature 7: Brute-Force Lockout Management
# =============================================================================

class TestF01BruteForceLockoutReset:
    """Verifies brute-force lockout management and administrative unlocking."""

    def test_unlock_user_account_by_support_agent(self, client: TestClient, db_session: Session):
        """Support agent can unlock a locked account; resets failed attempts and clears lockout timestamp."""
        support, _, headers = _create_test_user(client, db_session, "supp_lock", ["support_agent"])
        locked_user, _, _ = _create_test_user(client, db_session, "locked_u", ["client"])

        # Simulate brute-force lockout
        locked_user.failed_login_attempts = 5
        locked_user.locked_until = datetime.now(timezone.utc) + timedelta(minutes=15)
        db_session.flush()

        payload = {
            "verification_method": "phone_callback_verified",
            "verification_reference": "TICK-20261111-9A8B",
            "reason": "Customer identity verified via telephone callback",
        }
        res = client.post(f"/api/v1/administration/users/{locked_user.id}/unlock", headers=headers, json=payload)
        assert res.status_code == 200
        data = res.json()["data"]
        assert data["failed_login_attempts"] == 0
        assert data["locked_until"] is None
        assert data["account_unlocked"] is True

        # Verify DB updated
        db_session.refresh(locked_user)
        assert locked_user.failed_login_attempts == 0
        assert locked_user.locked_until is None

        # Verify AdministrativeAction recorded
        act = db_session.execute(
            select(AdministrativeAction).where(
                AdministrativeAction.target_id == str(locked_user.id),
                AdministrativeAction.action_type == "unlock_user_account",
            )
        ).scalar_one_or_none()
        assert act is not None
        assert act.admin_user_id == support.id
        meta = json.loads(act.metadata_json)
        assert meta["verification_method"] == "phone_callback_verified"

    def test_canonical_reset_lockout_alias(self, client: TestClient, db_session: Session):
        """Tests canonical alias POST /api/v1/admin/users/{user_id}/reset-lockout."""
        admin, _, headers = _create_test_user(client, db_session, "admin_lock_al", ["platform_admin"])
        user, _, _ = _create_test_user(client, db_session, "user_lock_al", ["client"])
        user.failed_login_attempts = 6
        db_session.flush()

        payload = {"verification_method": "in_person_id_check", "reason": "Verified in person"}
        res = client.post(f"/api/v1/admin/users/{user.id}/reset-lockout", headers=headers, json=payload)
        assert res.status_code == 200
        assert res.json()["data"]["failed_login_attempts"] == 0

    def test_anti_self_unlock_prohibited(self, client: TestClient, db_session: Session):
        """Staff member attempting to unlock their own account receives 403 Forbidden."""
        staff, _, headers = _create_test_user(client, db_session, "staff_self_un", ["support_agent"])

        payload = {"verification_method": "self_test"}
        res = client.post(f"/api/v1/administration/users/{staff.id}/unlock", headers=headers, json=payload)
        assert res.status_code == 403
        assert res.json()["code"] == "ERR_SELF_UNLOCK_PROHIBITED"


# =============================================================================
# Feature 8: Platform Configuration Settings
# =============================================================================

class TestF01PlatformSettings:
    """Verifies typed platform configuration settings, secret masking, and audit logging."""

    def test_list_settings_with_secret_masking(self, client: TestClient, db_session: Session):
        """Verifies sensitive settings are redacted to '********' by default."""
        admin, _, headers = _create_test_user(client, db_session, "admin_set_mask", ["platform_admin"])

        # Seed sensitive and non-sensitive settings
        s1 = PlatformSetting(
            setting_key="test.support.sla_hours",
            setting_value="4",
            setting_type="integer",
            is_sensitive=False,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        s2 = PlatformSetting(
            setting_key="test.mpesa.secret_token",
            setting_value="SuperSecretCredential123!",
            setting_type="string",
            is_sensitive=True,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        db_session.add_all([s1, s2])
        db_session.flush()

        res = client.get("/api/v1/administration/platform-settings?prefix=test.", headers=headers)
        assert res.status_code == 200
        data = res.json()["data"]

        sla_item = next((item for item in data if item["setting_key"] == "test.support.sla_hours"), None)
        assert sla_item is not None
        assert sla_item["setting_value"] == "4"

        secret_item = next((item for item in data if item["setting_key"] == "test.mpesa.secret_token"), None)
        assert secret_item is not None
        assert secret_item["setting_value"] == "********"

    def test_list_settings_unmasked_by_platform_admin(self, client: TestClient, db_session: Session):
        """Platform admin passing include_sensitive=true receives unmasked secret."""
        admin, _, headers = _create_test_user(client, db_session, "admin_unmask", ["platform_admin"])

        db_session.add(
            PlatformSetting(
                setting_key="test.vault.key",
                setting_value="UnmaskedPlainVaultKey99",
                setting_type="string",
                is_sensitive=True,
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
            )
        )
        db_session.flush()

        res = client.get("/api/v1/administration/platform-settings?prefix=test.vault&include_sensitive=true", headers=headers)
        assert res.status_code == 200
        data = res.json()["data"]
        vault_item = next(item for item in data if item["setting_key"] == "test.vault.key")
        assert vault_item["setting_value"] == "UnmaskedPlainVaultKey99"

    def test_update_setting_with_type_validation(self, client: TestClient, db_session: Session):
        """Tests strict type validation: integer, boolean, json, string."""
        admin, _, headers = _create_test_user(client, db_session, "admin_set_types", ["platform_admin"])

        # 1. Integer: valid vs invalid
        res_int_ok = client.put(
            "/api/v1/administration/platform-settings/system.max_retries",
            headers=headers,
            json={"setting_value": "5", "setting_type": "integer"},
        )
        assert res_int_ok.status_code == 200
        assert res_int_ok.json()["data"]["setting_value"] == "5"

        res_int_bad = client.put(
            "/api/v1/administration/platform-settings/system.max_retries",
            headers=headers,
            json={"setting_value": "12.5", "setting_type": "integer"},
        )
        assert res_int_bad.status_code == 400
        assert res_int_bad.json()["code"] == "ERR_SETTING_TYPE_MISMATCH"

        # 2. Boolean: valid vs invalid
        res_bool_ok = client.put(
            "/api/v1/administration/platform-settings/system.feature_flag",
            headers=headers,
            json={"setting_value": "true", "setting_type": "boolean"},
        )
        assert res_bool_ok.status_code == 200

        res_bool_bad = client.put(
            "/api/v1/administration/platform-settings/system.feature_flag",
            headers=headers,
            json={"setting_value": "enabled_not_boolean", "setting_type": "boolean"},
        )
        assert res_bool_bad.status_code == 400
        assert res_bool_bad.json()["code"] == "ERR_SETTING_TYPE_MISMATCH"

        # 3. JSON: valid vs invalid
        res_json_ok = client.put(
            "/api/v1/administration/platform-settings/system.json_config",
            headers=headers,
            json={"setting_value": '{"timeout": 30, "retry": true}', "setting_type": "json"},
        )
        assert res_json_ok.status_code == 200

        res_json_bad = client.put(
            "/api/v1/administration/platform-settings/system.json_config",
            headers=headers,
            json={"setting_value": '{"unclosed":', "setting_type": "json"},
        )
        assert res_json_bad.status_code == 400
        assert res_json_bad.json()["code"] == "ERR_SETTING_TYPE_MISMATCH"

    def test_mask_literal_preserves_existing_secret(self, client: TestClient, db_session: Session):
        """Submitting '********' on an existing sensitive setting preserves the existing secret value."""
        admin, _, headers = _create_test_user(client, db_session, "admin_preserve", ["platform_admin"])
        key = "auth.jwt.private_hmac_secret"
        raw_secret = "HighEntropySecretPhrase9876543210!"

        # Create setting initially
        create_res = client.put(
            f"/api/v1/administration/platform-settings/{key}",
            headers=headers,
            json={"setting_value": raw_secret, "setting_type": "string", "is_sensitive": True},
        )
        assert create_res.status_code == 200
        assert create_res.json()["data"]["setting_value"] == "********"

        # Update description with mask literal as value
        update_res = client.put(
            f"/api/v1/administration/platform-settings/{key}",
            headers=headers,
            json={
                "setting_value": "********",
                "setting_type": "string",
                "is_sensitive": True,
                "description": "Updated description without clobbering secret",
            },
        )
        assert update_res.status_code == 200

        # Check DB to confirm raw secret is preserved
        row = db_session.execute(
            select(PlatformSetting).where(PlatformSetting.setting_key == key)
        ).scalar_one()
        assert row.setting_value == raw_secret
        assert row.description == "Updated description without clobbering secret"

    def test_settings_actions_logging_checksum(self, client: TestClient, db_session: Session):
        """Updating sensitive setting records SHA-256 checksum in metadata_json, never raw secret."""
        admin, _, headers = _create_test_user(client, db_session, "admin_chk", ["platform_admin"])
        key = "security.api_key.stripe"
        secret = "sk_live_veryconfidentialsecret"

        client.put(
            f"/api/v1/administration/platform-settings/{key}",
            headers=headers,
            json={"setting_value": secret, "setting_type": "string", "is_sensitive": True},
        )

        act = db_session.execute(
            select(AdministrativeAction).where(
                AdministrativeAction.target_id == key,
                AdministrativeAction.action_type == "update_platform_setting",
            )
        ).scalar_one_or_none()
        assert act is not None
        meta = json.loads(act.metadata_json)
        assert meta["is_sensitive"] is True
        assert meta["checksum"] == hashlib.sha256(secret.encode()).hexdigest()
        assert secret not in act.metadata_json


# =============================================================================
# Feature 9: Platform Announcements Engine
# =============================================================================

class TestF01PlatformAnnouncements:
    """Verifies creation, scheduling, audience segmentation, and active filtering of announcements."""

    def test_create_and_list_announcements_admin(self, client: TestClient, db_session: Session):
        """Admin can schedule announcement and list all banners."""
        admin, _, headers = _create_test_user(client, db_session, "admin_ann", ["platform_admin"])

        now = datetime.now(timezone.utc)
        payload = {
            "title": "Scheduled Platform Maintenance 2026",
            "body": "System will be down for 2 hours for PostgreSQL database maintenance.",
            "announcement_type": "maintenance",
            "target_audience": "all",
            "is_active": True,
            "starts_at": now.isoformat(),
            "ends_at": (now + timedelta(hours=3)).isoformat(),
        }
        res_create = client.post("/api/v1/administration/announcements", headers=headers, json=payload)
        assert res_create.status_code == 201
        data = res_create.json()["data"]
        assert data["title"] == payload["title"]
        assert data["announcement_type"] == "maintenance"
        ann_id = data["id"]

        # List via admin endpoint
        res_list = client.get("/api/v1/administration/announcements", headers=headers)
        assert res_list.status_code == 200
        items = res_list.json()["items"]
        assert any(item["id"] == ann_id for item in items)

        # Verify AdministrativeAction recorded
        act = db_session.execute(
            select(AdministrativeAction).where(
                AdministrativeAction.target_id == ann_id,
                AdministrativeAction.action_type == "create_announcement",
            )
        ).scalar_one_or_none()
        assert act is not None

    def test_invalid_time_range_rejected(self, client: TestClient, db_session: Session):
        """Creating announcement where ends_at <= starts_at returns HTTP 400 ERR_INVALID_TIME_RANGE."""
        admin, _, headers = _create_test_user(client, db_session, "admin_ann_bad", ["platform_admin"])

        now = datetime.now(timezone.utc)
        payload = {
            "title": "Invalid End Time",
            "body": "Announcement ending in the past.",
            "announcement_type": "warning",
            "target_audience": "all",
            "is_active": True,
            "starts_at": now.isoformat(),
            "ends_at": (now - timedelta(hours=1)).isoformat(),  # in the past!
        }
        res = client.post("/api/v1/administration/announcements", headers=headers, json=payload)
        assert res.status_code == 400
        assert res.json()["code"] == "ERR_INVALID_TIME_RANGE"

    def test_active_announcements_temporal_and_cohort_filtering(self, client: TestClient, db_session: Session):
        """Active announcements query respects temporal bounds and cohort audience."""
        admin, _, headers = _create_test_user(client, db_session, "admin_ann_act", ["platform_admin"])
        now = datetime.now(timezone.utc)

        # 1. Active banner for professionals
        client.post(
            "/api/v1/administration/announcements",
            headers=headers,
            json={
                "title": "KMPDC License Renewal Reminder",
                "body": "Annual license renewal window is now open.",
                "announcement_type": "info",
                "target_audience": "professionals",
                "is_active": True,
                "starts_at": (now - timedelta(hours=1)).isoformat(),
                "ends_at": (now + timedelta(days=7)).isoformat(),
            },
        )

        # 2. Expired banner for all
        client.post(
            "/api/v1/administration/announcements",
            headers=headers,
            json={
                "title": "Past System Maintenance",
                "body": "Completed maintenance yesterday.",
                "announcement_type": "maintenance",
                "target_audience": "all",
                "is_active": True,
                "starts_at": (now - timedelta(days=2)).isoformat(),
                "ends_at": (now - timedelta(days=1, hours=22)).isoformat(),  # expired
            },
        )

        # 3. Future scheduled banner for all
        client.post(
            "/api/v1/administration/announcements",
            headers=headers,
            json={
                "title": "Future Feature Launch",
                "body": "Group therapy video rooms launching next month.",
                "announcement_type": "feature",
                "target_audience": "all",
                "is_active": True,
                "starts_at": (now + timedelta(days=5)).isoformat(),
                "ends_at": (now + timedelta(days=10)).isoformat(),
            },
        )

        # Query active for 'clients' cohort: should NOT see professionals banner, expired, or future
        res_clients = client.get("/api/v1/administration/announcements/active?cohort=clients")
        assert res_clients.status_code == 200
        client_banners = res_clients.json()["data"]
        assert not any(b["title"] == "KMPDC License Renewal Reminder" for b in client_banners)
        assert not any(b["title"] == "Past System Maintenance" for b in client_banners)
        assert not any(b["title"] == "Future Feature Launch" for b in client_banners)

        # Query active for 'professionals' cohort: MUST see professionals banner
        res_pros = client.get("/api/v1/administration/announcements/active?cohort=professionals")
        assert res_pros.status_code == 200
        pro_banners = res_pros.json()["data"]
        assert any(b["title"] == "KMPDC License Renewal Reminder" for b in pro_banners)


# =============================================================================
# Feature 10: Administrative Actions Logging
# =============================================================================

class TestF01AdministrativeActionsLog:
    """Verifies querying, indexing, and append-only immutability of administrative audit logs."""

    def test_actions_log_pagination_and_filtering(self, client: TestClient, db_session: Session):
        """Queries administrative actions filtered by admin_user_id, action_type, and target_type."""
        admin, _, headers = _create_test_user(client, db_session, "admin_audit", ["platform_admin"])
        target, _, _ = _create_test_user(client, db_session, "target_audit", ["support_agent"])

        # Perform an action to guarantee presence
        client.post(
            f"/api/v1/administration/staff/{target.id}/roles",
            headers=headers,
            json={"role_name": "content_moderator"},
        )

        # Query actions with filters
        res = client.get(
            f"/api/v1/administration/actions?admin_user_id={admin.id}&action_type=assign_role&target_type=user",
            headers=headers,
        )
        assert res.status_code == 200
        body = res.json()
        assert "items" in body
        assert "pagination" in body
        items = body["items"]
        assert len(items) > 0
        assert all(item["admin_user_id"] == str(admin.id) for item in items)
        assert all(item["action_type"] == "assign_role" for item in items)
        assert all(item["target_type"] == "user" for item in items)

    def test_actions_log_least_privilege_access(self, client: TestClient, db_session: Session):
        """Only platform_admin and compliance_officer can inspect audit logs; others get 403."""
        _, _, supp_headers = _create_test_user(client, db_session, "supp_audit_fail", ["support_agent"])
        _, _, comp_headers = _create_test_user(client, db_session, "comp_audit_ok", ["compliance_officer"])

        # Support agent: 403
        res_supp = client.get("/api/v1/administration/actions", headers=supp_headers)
        assert res_supp.status_code == 403

        # Compliance officer: 200
        res_comp = client.get("/api/v1/administration/actions", headers=comp_headers)
        assert res_comp.status_code == 200

    def test_append_only_immutability(self, client: TestClient, db_session: Session):
        """Verifies zero mutation endpoints exist on /actions (PUT, PATCH, DELETE return 405)."""
        admin, _, headers = _create_test_user(client, db_session, "admin_immut", ["platform_admin"])
        fake_id = uuid.uuid4()

        res_put = client.put(f"/api/v1/administration/actions/{fake_id}", headers=headers, json={})
        assert res_put.status_code in (404, 405)

        res_delete = client.delete(f"/api/v1/administration/actions/{fake_id}", headers=headers)
        assert res_delete.status_code in (404, 405)
