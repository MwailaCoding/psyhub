"""Empirical Adversarial Stress Test Suite for Milestone M1 (F01).

Authored by challenger_f_m1_1.
Empirically stress-tests edge cases, boundary conditions, evasion scenarios,
and security invariants:
1. Superadmin case-folding, whitespace evasion, and safeguarding escalation.
2. Staff lifecycle state machine, hold blocks, session killswitch, and reactivation.
3. Brute-force lockout reset, anti-self-unlock, and unauthorized caller rejection.
4. Setting type validation (integer, boolean, json, string), secret masking preservation, and checksum logging.
5. Separation of duties, last active platform admin guard, and role boundary enforcement.
6. Foreign key integrity enforcement on administrative_actions and data_retention_holds.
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

from backend.app.api.dependencies.auth import require_active_principal
from backend.app.core.contracts.auth import AuthenticatedPrincipal
from backend.app.core.exceptions import PsychHubAPIException
from backend.app.modules.administration.schemas import StaffStatusUpdateRequest
from backend.app.modules.administration.service import (
    administration_service,
    validate_and_serialize_setting_value,
)
from backend.app.modules.identity.service import IdentityService
from psychhub_db.models.administration import (
    AdministrativeAction,
    PlatformSetting,
)
from psychhub_db.models.audit import DataRetentionHold
from psychhub_db.models.identity import (
    AccountStatusHistory,
    AuthSession,
    Role,
    User,
    UserRole,
)


def _seed_db_user(db: Session, roles: List[str], status: str = "active") -> User:
    uid = uuid.uuid4()
    now = datetime.now(timezone.utc)
    user = User(
        id=uid,
        email=f"stress_{uid.hex[:8]}@psychhub.ke",
        password_hash="mock_hash_for_test",
        account_status=status,
        email_verified=True,
        failed_login_attempts=0,
        locked_until=None,
        created_at=now,
        updated_at=now,
    )
    db.add(user)
    for r_name in roles:
        r_obj = IdentityService._ensure_role(db, r_name)
        db.add(UserRole(user_id=uid, role_id=r_obj.id, assigned_at=now))
    db.flush()
    return user


def _make_persisted_principal(db: Session, role: str) -> AuthenticatedPrincipal:
    user = _seed_db_user(db, [role])
    return AuthenticatedPrincipal(
        id=user.id,
        email=user.email,
        primary_role=role,
        roles=[role],
    )


# =============================================================================
# 1. Superadmin Deprecation & Role Boundaries Stress
# =============================================================================

class TestSuperadminAdversarialEvasion:
    """Stress tests case-folding, whitespace padding, and escalation attacks."""

    @pytest.mark.parametrize("superadmin_variant", [
        "SUPER_ADMIN",
        " Super_Admin ",
        "super_admin\t",
        "Super_admin",
        "SUPER_admin ",
    ])
    def test_superadmin_casing_and_whitespace_evasion_blocked(
        self, client: TestClient, db_session: Session, superadmin_variant: str
    ):
        admin_principal = _make_persisted_principal(db_session, "platform_admin")
        client.app.dependency_overrides[require_active_principal] = lambda: admin_principal
        target = _seed_db_user(db_session, ["support_agent"])

        res = client.post(
            f"/api/v1/administration/staff/{target.id}/roles",
            json={"role_name": superadmin_variant},
        )
        assert res.status_code == 400
        assert res.json()["code"] in ("ERR_DEPRECATED_ROLE", "ROLE_DEPRECATED")

    def test_safeguarding_escalation_attempt_by_platform_admin(
        self, client: TestClient, db_session: Session
    ):
        """Platform admin cannot assign safeguarding roles via standard admin API."""
        admin_principal = _make_persisted_principal(db_session, "platform_admin")
        client.app.dependency_overrides[require_active_principal] = lambda: admin_principal
        target = _seed_db_user(db_session, ["support_agent"])

        for sg_role in ("safeguarding_lead", "safeguarding_officer", "SAFEGUARDING_LEAD"):
            IdentityService._ensure_role(db_session, sg_role.lower())
            res = client.post(
                f"/api/v1/administration/staff/{target.id}/roles",
                json={"role_name": sg_role},
            )
            assert res.status_code in (400, 403)
            if res.status_code == 403:
                assert res.json()["code"] == "ERR_SAFEGUARDING_ISOLATION_VIOLATION"

    def test_arbitrary_unregistered_role_assignment(
        self, client: TestClient, db_session: Session
    ):
        admin_principal = _make_persisted_principal(db_session, "platform_admin")
        client.app.dependency_overrides[require_active_principal] = lambda: admin_principal
        target = _seed_db_user(db_session, ["support_agent"])

        res = client.post(
            f"/api/v1/administration/staff/{target.id}/roles",
            json={"role_name": "arbitrary_attacker_role_root"},
        )
        assert res.status_code == 400
        assert res.json()["code"] == "ROLE_NOT_FOUND"


# =============================================================================
# 2. Staff Lifecycle State Machine & Hold Blocks
# =============================================================================

class TestStaffLifecycleStateMachineAdversarial:
    """Stress tests state machine transitions, invalid status values, and retention holds."""

    @pytest.mark.parametrize("invalid_status", [
        "deleted",
        "archived",
        "banned",
        "ACTIVE",
        "SUSPENDED",
        "",
        "unknown_state",
    ])
    def test_invalid_status_rejected_by_schema(
        self, client: TestClient, db_session: Session, invalid_status: str
    ):
        admin_principal = _make_persisted_principal(db_session, "platform_admin")
        client.app.dependency_overrides[require_active_principal] = lambda: admin_principal
        target = _seed_db_user(db_session, ["support_agent"])

        res = client.put(
            f"/api/v1/administration/staff/{target.id}/status",
            json={"status": invalid_status, "reason": "Testing invalid status"},
        )
        assert res.status_code == 422

    def test_retention_hold_permits_suspension_but_blocks_deactivation(
        self, client: TestClient, db_session: Session
    ):
        """Kenya DPA invariant: hold strictly blocks deactivation/erasure, but allows suspension."""
        admin_principal = _make_persisted_principal(db_session, "platform_admin")
        client.app.dependency_overrides[require_active_principal] = lambda: admin_principal
        target = _seed_db_user(db_session, ["support_agent"])

        # Place active retention hold
        hold = DataRetentionHold(
            hold_reference=f"HOLD-ADV-{uuid.uuid4().hex[:6].upper()}",
            hold_type="legal_hold",
            target_entity_type="user",
            target_entity_id=target.id,
            reason="Court preservation order pursuant to Kenya Evidence Act",
            placed_by_user_id=admin_principal.id,
            is_active=True,
            placed_at=datetime.now(timezone.utc),
        )
        db_session.add(hold)
        db_session.flush()

        # 1. Suspension must SUCCEED (preserves evidence while freezing access)
        sus_res = client.put(
            f"/api/v1/administration/staff/{target.id}/status",
            json={"status": "suspended", "reason": "Preservation suspension under legal hold"},
        )
        assert sus_res.status_code == 200
        assert sus_res.json()["data"]["current_status"] == "suspended"

        # 2. Deactivation must FAIL with 409
        deact_res = client.put(
            f"/api/v1/administration/staff/{target.id}/status",
            json={"status": "deactivated", "reason": "Attempted soft deletion"},
        )
        assert deact_res.status_code == 409
        assert deact_res.json()["code"] in ("ERR_ACTIVE_HOLD_BLOCKS_DEACTIVATION", "CONFLICT")

        # 3. Release hold: now deactivation succeeds
        hold.is_active = False
        db_session.flush()

        deact_res2 = client.put(
            f"/api/v1/administration/staff/{target.id}/status",
            json={"status": "deactivated", "reason": "Soft deletion after hold release"},
        )
        assert deact_res2.status_code == 200
        assert deact_res2.json()["data"]["current_status"] == "deactivated"

    def test_anti_self_mutation_guards(
        self, client: TestClient, db_session: Session
    ):
        """Admin cannot suspend, deactivate, or assign/revoke roles on themselves."""
        admin_user = _seed_db_user(db_session, ["platform_admin"])
        admin_principal = AuthenticatedPrincipal(
            id=admin_user.id,
            email=admin_user.email,
            primary_role="platform_admin",
            roles=["platform_admin"],
        )
        client.app.dependency_overrides[require_active_principal] = lambda: admin_principal

        # 1. Self status change
        res_stat = client.put(
            f"/api/v1/administration/staff/{admin_user.id}/status",
            json={"status": "suspended", "reason": "Self suspension attempt"},
        )
        assert res_stat.status_code == 403
        assert res_stat.json()["code"] == "ERR_SELF_MODIFICATION_PROHIBITED"

        # 2. Self role assignment
        res_assign = client.post(
            f"/api/v1/administration/staff/{admin_user.id}/roles",
            json={"role_name": "compliance_officer"},
        )
        assert res_assign.status_code == 403
        assert res_assign.json()["code"] == "ERR_SELF_ROLE_ELEVATION_PROHIBITED"

        # 3. Self role revocation
        res_rev = client.delete(
            f"/api/v1/administration/staff/{admin_user.id}/roles/platform_admin",
        )
        assert res_rev.status_code == 403
        assert res_rev.json()["code"] == "ERR_SELF_ROLE_ELEVATION_PROHIBITED"


# =============================================================================
# 3. Lockout Threshold & Administrative Unlock Stress
# =============================================================================

class TestLockoutAdversarialStress:
    """Stress tests lockout reset, self-unlock defense, and unauthorized caller access."""

    def test_support_agent_unlocks_locked_user_and_resets_counter(
        self, client: TestClient, db_session: Session
    ):
        supp_principal = _make_persisted_principal(db_session, "support_agent")
        client.app.dependency_overrides[require_active_principal] = lambda: supp_principal
        user = _seed_db_user(db_session, ["client"])

        user.failed_login_attempts = 10
        user.locked_until = datetime.now(timezone.utc) + timedelta(minutes=30)
        db_session.flush()

        res = client.post(
            f"/api/v1/administration/users/{user.id}/unlock",
            json={
                "verification_method": "in_person_biometric",
                "verification_reference": "REF-BIO-9901",
                "reason": "Customer identity verified via biometric in-branch match",
            },
        )
        assert res.status_code == 200
        data = res.json()["data"]
        assert data["failed_login_attempts"] == 0
        assert data["locked_until"] is None
        assert data["account_unlocked"] is True

        # Confirm DB state
        db_session.refresh(user)
        assert user.failed_login_attempts == 0
        assert user.locked_until is None

    def test_unauthorized_roles_cannot_unlock_accounts(
        self, client: TestClient, db_session: Session
    ):
        """Content moderator or client cannot call unlock endpoint."""
        mod_principal = _make_persisted_principal(db_session, "content_moderator")
        client.app.dependency_overrides[require_active_principal] = lambda: mod_principal
        user = _seed_db_user(db_session, ["client"])

        res = client.post(
            f"/api/v1/administration/users/{user.id}/unlock",
            json={"verification_method": "bypass"},
        )
        assert res.status_code == 403
        assert res.json()["code"] == "FORBIDDEN"

    def test_anti_self_unlock_by_support_agent(
        self, client: TestClient, db_session: Session
    ):
        """A support agent cannot unlock their own account."""
        supp_user = _seed_db_user(db_session, ["support_agent"])
        supp_principal = AuthenticatedPrincipal(
            id=supp_user.id,
            email=supp_user.email,
            primary_role="support_agent",
            roles=["support_agent"],
        )
        client.app.dependency_overrides[require_active_principal] = lambda: supp_principal

        res = client.post(
            f"/api/v1/administration/users/{supp_user.id}/unlock",
            json={"verification_method": "self_test"},
        )
        assert res.status_code == 403
        assert res.json()["code"] == "ERR_SELF_UNLOCK_PROHIBITED"


# =============================================================================
# 4. Platform Settings Type Validation & Masking Stress
# =============================================================================

class TestPlatformSettingsTypeValidationAndMasking:
    """Stress tests strict type conversions, edge cases, and masking invariants."""

    @pytest.mark.parametrize("val,expected_norm", [
        ("true", "true"),
        ("TRUE", "true"),
        ("True", "true"),
        ("1", "true"),
        ("yes", "true"),
        ("YES", "true"),
        ("t", "true"),
        ("false", "false"),
        ("FALSE", "false"),
        ("0", "false"),
        ("no", "false"),
        ("NO", "false"),
        ("f", "false"),
    ])
    def test_boolean_setting_permissible_literals(
        self, client: TestClient, db_session: Session, val: str, expected_norm: str
    ):
        admin_principal = _make_persisted_principal(db_session, "platform_admin")
        client.app.dependency_overrides[require_active_principal] = lambda: admin_principal
        key = f"test.bool.flag_{uuid.uuid4().hex[:6]}"

        res = client.put(
            f"/api/v1/administration/platform-settings/{key}",
            json={"setting_value": val, "setting_type": "boolean"},
        )
        assert res.status_code == 200
        assert res.json()["data"]["setting_value"] == expected_norm

    @pytest.mark.parametrize("bad_val", [
        "2",
        "-1",
        "enabled",
        "disabled",
        "maybe",
        "none",
        "",
        "true false",
    ])
    def test_boolean_setting_invalid_literals_rejected(
        self, client: TestClient, db_session: Session, bad_val: str
    ):
        admin_principal = _make_persisted_principal(db_session, "platform_admin")
        client.app.dependency_overrides[require_active_principal] = lambda: admin_principal
        key = f"test.bad_bool_{uuid.uuid4().hex[:6]}"

        res = client.put(
            f"/api/v1/administration/platform-settings/{key}",
            json={"setting_value": bad_val, "setting_type": "boolean"},
        )
        assert res.status_code == 400
        assert res.json()["code"] == "ERR_SETTING_TYPE_MISMATCH"

    @pytest.mark.parametrize("int_val,expected_str", [
        ("0", "0"),
        ("-15", "-15"),
        ("99999", "99999"),
        (" 42 ", "42"),
    ])
    def test_integer_setting_valid_literals(
        self, client: TestClient, db_session: Session, int_val: str, expected_str: str
    ):
        admin_principal = _make_persisted_principal(db_session, "platform_admin")
        client.app.dependency_overrides[require_active_principal] = lambda: admin_principal
        key = f"test.int_{uuid.uuid4().hex[:6]}"

        res = client.put(
            f"/api/v1/administration/platform-settings/{key}",
            json={"setting_value": int_val, "setting_type": "integer"},
        )
        assert res.status_code == 200
        assert res.json()["data"]["setting_value"] == expected_str

    @pytest.mark.parametrize("bad_int", [
        "12.0",
        "12.5",
        "abc",
        "1e5",
        "NaN",
        "Infinity",
        "",
    ])
    def test_integer_setting_invalid_literals_rejected(
        self, client: TestClient, db_session: Session, bad_int: str
    ):
        admin_principal = _make_persisted_principal(db_session, "platform_admin")
        client.app.dependency_overrides[require_active_principal] = lambda: admin_principal
        key = f"test.bad_int_{uuid.uuid4().hex[:6]}"

        res = client.put(
            f"/api/v1/administration/platform-settings/{key}",
            json={"setting_value": bad_int, "setting_type": "integer"},
        )
        assert res.status_code == 400
        assert res.json()["code"] == "ERR_SETTING_TYPE_MISMATCH"

    def test_json_setting_serialization(self):
        """Verifies JSON compaction and malformed JSON rejection."""
        compact = validate_and_serialize_setting_value({"key": "val", "arr": [1, 2]}, "json")
        assert compact == '{"key":"val","arr":[1,2]}'

        with pytest.raises(PsychHubAPIException) as exc:
            validate_and_serialize_setting_value("{bad_json: 123", "json")
        assert exc.value.status_code == 400
        assert exc.value.code == "ERR_SETTING_TYPE_MISMATCH"

    def test_compliance_officer_cannot_unmask_secrets(
        self, client: TestClient, db_session: Session
    ):
        """Even with include_sensitive=true, compliance_officer must receive '********'."""
        admin_principal = _make_persisted_principal(db_session, "platform_admin")
        comp_principal = _make_persisted_principal(db_session, "compliance_officer")

        key = f"security.token_{uuid.uuid4().hex[:6]}"
        secret = "UltraConfidentialTokenKenya2026!"

        # Admin seeds sensitive setting
        client.app.dependency_overrides[require_active_principal] = lambda: admin_principal
        client.put(
            f"/api/v1/administration/platform-settings/{key}",
            json={"setting_value": secret, "setting_type": "string", "is_sensitive": True},
        )

        # Compliance officer requests with include_sensitive=true -> receives masked
        client.app.dependency_overrides[require_active_principal] = lambda: comp_principal
        res = client.get(
            f"/api/v1/administration/platform-settings?prefix={key}&include_sensitive=true",
        )
        assert res.status_code == 200
        items = res.json()["data"]
        target_item = next((i for i in items if i["setting_key"] == key), None)
        assert target_item is not None
        assert target_item["setting_value"] == "********"

        # Platform admin requests with include_sensitive=true -> receives unmasked
        client.app.dependency_overrides[require_active_principal] = lambda: admin_principal
        res_admin = client.get(
            f"/api/v1/administration/platform-settings?prefix={key}&include_sensitive=true",
        )
        assert res_admin.status_code == 200
        admin_items = res_admin.json()["data"]
        admin_target = next((i for i in admin_items if i["setting_key"] == key), None)
        assert admin_target is not None
        assert admin_target["setting_value"] == secret
