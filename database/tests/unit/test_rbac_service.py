"""Unit Test Suite for RBAC & PostgreSQL Row-Level Security Service (Milestone 1).

Tests features F13 through F17:
- F13_RBAC_MULTI_ROLE: Multi-role assignment per identity via user_roles.
- F14_RBAC_PERMISSION_EVAL: In-memory dynamic permission evaluation (ROLE_PERMISSION_MAP, default-deny).
- F15_RBAC_PRO_ZERO_PRIV: Professional zero-privilege invariant (role != practice authorization).
- F16_RLS_GUC_INJECTION: Transaction-local RLS context injection (app.current_user_id, app.current_role).
- F17_RLS_CONN_CLEANUP: Connection pool checkin hook resetting session GUC variables.
"""

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

from psychhub_db.models.identity import Role, User, UserRole
from psychhub_db.models.professionals import (
    ProfessionalAuthorization,
    ProfessionalProfile,
)
from psychhub_db.services.rbac_service import (
    CANONICAL_ROLES,
    ROLE_PERMISSION_MAP,
    AuthenticatedPrincipal,
    DuplicateRoleError,
    PermissionDeniedError,
    ProfessionalNotAuthorizedError,
    RoleNotFoundError,
    assert_can_practice,
    assign_role_to_user,
    can_practice,
    check_permission,
    evaluate_permissions,
    get_authenticated_principal,
    get_user_roles,
    has_permission,
    register_pool_cleanup,
    reset_transaction_rls_context,
    revoke_role_from_user,
    rls_context,
    set_transaction_rls_context,
)


class TestRBACService:
    """Comprehensive unit tests for rbac_service."""

    # -------------------------------------------------------------------------
    # F13: Multi-Role Assignment & Querying
    # -------------------------------------------------------------------------

    def test_assign_and_query_multiple_roles(self, db_session: Session):
        """F13: Validates assigning multiple distinct roles to a single identity."""
        user = User(
            id=uuid.uuid4(),
            email=f"multi_{uuid.uuid4().hex[:8]}@example.com",
            password_hash="hashed",
            account_status="active",
        )
        db_session.add(user)
        db_session.flush()

        # Assign client and learner roles
        assign_role_to_user(db_session, user.id, "client")
        assign_role_to_user(db_session, user.id, "learner")

        roles = get_user_roles(db_session, user.id)
        assert len(roles) == 2
        assert "client" in roles
        assert "learner" in roles

    def test_duplicate_role_assignment_blocked(self, db_session: Session):
        """F13: Assigning the same role twice raises DuplicateRoleError (HTTP 409)."""
        user = User(
            id=uuid.uuid4(),
            email=f"dup_{uuid.uuid4().hex[:8]}@example.com",
            password_hash="hashed",
            account_status="active",
        )
        db_session.add(user)
        db_session.flush()

        assign_role_to_user(db_session, user.id, "client")

        with pytest.raises(DuplicateRoleError) as exc_info:
            assign_role_to_user(db_session, user.id, "client")

        assert exc_info.value.status_code == 409
        assert exc_info.value.code == "DUPLICATE_ROLE_ASSIGNMENT"

    def test_revoke_role_from_user(self, db_session: Session):
        """F13: Revoking an assigned role successfully removes it from identity."""
        user = User(
            id=uuid.uuid4(),
            email=f"revoke_{uuid.uuid4().hex[:8]}@example.com",
            password_hash="hashed",
            account_status="active",
        )
        db_session.add(user)
        db_session.flush()

        assign_role_to_user(db_session, user.id, "content_moderator")
        assert "content_moderator" in get_user_roles(db_session, user.id)

        revoked = revoke_role_from_user(db_session, user.id, "content_moderator")
        assert revoked is True
        assert "content_moderator" not in get_user_roles(db_session, user.id)

        # Non-assigned role revocation returns False
        assert revoke_role_from_user(db_session, user.id, "content_moderator") is False

    # -------------------------------------------------------------------------
    # F14: Permission Evaluation, Mapping & Default-Deny
    # -------------------------------------------------------------------------

    def test_canonical_roles_inventory(self):
        """F14: Verifies that all 10 canonical system roles are registered in permission map."""
        expected_roles = {
            "super_admin",
            "admin",
            "safeguarding_officer",
            "compliance_officer",
            "support_agent",
            "content_moderator",
            "finance_manager",
            "professional",
            "client",
            "learner",
        }
        for role in expected_roles:
            assert role in ROLE_PERMISSION_MAP, f"Canonical role '{role}' missing from ROLE_PERMISSION_MAP!"
            assert len(ROLE_PERMISSION_MAP[role]) > 0, f"Role '{role}' has empty permission set!"

    def test_permission_evaluation_multi_role_union(self, db_session: Session):
        """F14: Verifies permissions are evaluated as the union of all assigned roles."""
        user = User(
            id=uuid.uuid4(),
            email=f"perm_union_{uuid.uuid4().hex[:8]}@example.com",
            password_hash="hashed",
            account_status="active",
        )
        db_session.add(user)
        db_session.flush()

        assign_role_to_user(db_session, user.id, "client")
        assign_role_to_user(db_session, user.id, "learner")

        perms = evaluate_permissions(db_session, user.id)

        # Client permission
        assert "booking:create:self" in perms
        assert has_permission(db_session, user.id, "booking:create:self")

        # Learner permission
        assert "programme:progress:write" in perms
        assert has_permission(db_session, user.id, "programme:progress:write")

        # Pro prohibited
        assert "clinical_note:write:assigned" not in perms
        assert not has_permission(db_session, user.id, "clinical_note:write:assigned")

    def test_default_deny_evaluation(self, db_session: Session):
        """F14: Identity without roles receives empty permission set and permission check raises HTTP 403."""
        user = User(
            id=uuid.uuid4(),
            email=f"noroles_{uuid.uuid4().hex[:8]}@example.com",
            password_hash="hashed",
            account_status="active",
        )
        db_session.add(user)
        db_session.flush()

        perms = evaluate_permissions(db_session, user.id)
        assert len(perms) == 0

        assert not has_permission(db_session, user.id, "profile:read:self")

        with pytest.raises(PermissionDeniedError) as exc_info:
            check_permission(db_session, user.id, "profile:read:self")

        assert exc_info.value.status_code == 403
        assert exc_info.value.code == "PERMISSION_DENIED"

    def test_super_admin_wildcard_capability(self, db_session: Session):
        """F14: super_admin holds universal capability wildcard (* and admin:all)."""
        user = User(
            id=uuid.uuid4(),
            email=f"superadmin_{uuid.uuid4().hex[:8]}@example.com",
            password_hash="hashed",
            account_status="active",
        )
        db_session.add(user)
        db_session.flush()

        assign_role_to_user(db_session, user.id, "super_admin")

        assert has_permission(db_session, user.id, "any:arbitrary:permission") is True
        assert has_permission(db_session, user.id, "admin:system:configure") is True

    def test_platform_admin_safeguarding_and_clinical_prohibition(self, db_session: Session):
        """F14: Operational platform admin is strictly excluded from safeguarding cases and clinical notes."""
        user = User(
            id=uuid.uuid4(),
            email=f"admin_priv_{uuid.uuid4().hex[:8]}@example.com",
            password_hash="hashed",
            account_status="active",
        )
        db_session.add(user)
        db_session.flush()

        assign_role_to_user(db_session, user.id, "admin")

        perms = evaluate_permissions(db_session, user.id)
        assert "admin:users:manage" in perms
        assert "safeguarding:read:all" not in perms
        assert "safeguarding:read:assigned" not in perms
        assert "clinical_note:write:assigned" not in perms

    def test_authenticated_principal_representation(self, db_session: Session):
        """F14: get_authenticated_principal constructs canonical AuthenticatedPrincipal object."""
        user = User(
            id=uuid.uuid4(),
            email=f"principal_{uuid.uuid4().hex[:8]}@example.com",
            password_hash="hashed",
            account_status="active",
        )
        db_session.add(user)
        db_session.flush()

        assign_role_to_user(db_session, user.id, "client")

        principal = get_authenticated_principal(db_session, user)

        assert isinstance(principal, AuthenticatedPrincipal)
        assert principal.user_id == user.id
        assert principal.email == user.email
        assert principal.has_role("client") is True
        assert principal.has_role("super_admin") is False
        assert principal.has_any_role(["client", "admin"]) is True
        assert principal.has_permission("booking:create:self") is True
        assert principal.is_active() is True

    # -------------------------------------------------------------------------
    # F15: Professional Role Zero-Privilege Invariant
    # -------------------------------------------------------------------------

    def test_pro_role_without_authorization_cannot_practice(self, db_session: Session):
        """F15: Possessing role 'professional' without verified authorization record denies practice."""
        user = User(
            id=uuid.uuid4(),
            email=f"pro_unauth_{uuid.uuid4().hex[:8]}@example.com",
            password_hash="hashed",
            account_status="active",
        )
        db_session.add(user)
        db_session.flush()

        assign_role_to_user(db_session, user.id, "professional")

        # User has role 'professional'
        assert "professional" in get_user_roles(db_session, user.id)

        # But can_practice must be strictly False
        assert can_practice(db_session, user.id) is False

        with pytest.raises(ProfessionalNotAuthorizedError) as exc_info:
            assert_can_practice(db_session, user.id)

        assert exc_info.value.status_code == 403
        assert exc_info.value.code == "PROFESSIONAL_NOT_AUTHORIZED"

    def test_pro_role_with_pending_authorization_cannot_practice(self, db_session: Session):
        """F15: Practitioner with authorization in 'pending' status cannot practice."""
        user = User(
            id=uuid.uuid4(),
            email=f"pro_pending_{uuid.uuid4().hex[:8]}@example.com",
            password_hash="hashed",
            account_status="active",
        )
        db_session.add(user)
        db_session.flush()

        assign_role_to_user(db_session, user.id, "professional")

        profile = ProfessionalProfile(
            id=uuid.uuid4(),
            user_id=user.id,
            professional_title="Clinical Psychologist",
            bio="Bio",
            default_hourly_rate=Decimal("4000.00"),
            currency="KES",
        )
        db_session.add(profile)
        db_session.flush()

        auth = ProfessionalAuthorization(
            id=uuid.uuid4(),
            professional_profile_id=profile.id,
            authorization_status="pending",
            authorized_by_user_id=user.id,
            expires_at=datetime.now(timezone.utc) + timedelta(days=365),
        )
        db_session.add(auth)
        db_session.flush()

        assert can_practice(db_session, user.id) is False
        with pytest.raises(ProfessionalNotAuthorizedError):
            assert_can_practice(db_session, user.id)

    def test_pro_role_with_expired_authorization_cannot_practice(self, db_session: Session):
        """F15: Practitioner whose authorization expired cannot practice."""
        user = User(
            id=uuid.uuid4(),
            email=f"pro_expired_{uuid.uuid4().hex[:8]}@example.com",
            password_hash="hashed",
            account_status="active",
        )
        db_session.add(user)
        db_session.flush()

        assign_role_to_user(db_session, user.id, "professional")

        profile = ProfessionalProfile(
            id=uuid.uuid4(),
            user_id=user.id,
            professional_title="Psychiatrist",
            bio="Bio",
            default_hourly_rate=Decimal("5000.00"),
            currency="KES",
        )
        db_session.add(profile)
        db_session.flush()

        auth = ProfessionalAuthorization(
            id=uuid.uuid4(),
            professional_profile_id=profile.id,
            authorization_status="authorized",
            authorized_by_user_id=user.id,
            expires_at=datetime.now(timezone.utc) - timedelta(days=1),  # Expired yesterday
        )
        db_session.add(auth)
        db_session.flush()

        assert can_practice(db_session, user.id) is False
        with pytest.raises(ProfessionalNotAuthorizedError):
            assert_can_practice(db_session, user.id)

    def test_pro_role_with_active_verified_authorization_can_practice(self, db_session: Session):
        """F15: Practitioner with active verified authorization is authorized to practice."""
        user = User(
            id=uuid.uuid4(),
            email=f"pro_authorized_{uuid.uuid4().hex[:8]}@example.com",
            password_hash="hashed",
            account_status="active",
        )
        db_session.add(user)
        db_session.flush()

        assign_role_to_user(db_session, user.id, "professional")

        profile = ProfessionalProfile(
            id=uuid.uuid4(),
            user_id=user.id,
            professional_title="Licensed Counsellor",
            bio="Bio",
            default_hourly_rate=Decimal("3500.00"),
            currency="KES",
        )
        db_session.add(profile)
        db_session.flush()

        auth = ProfessionalAuthorization(
            id=uuid.uuid4(),
            professional_profile_id=profile.id,
            authorization_status="authorized",
            authorized_by_user_id=user.id,
            expires_at=datetime.now(timezone.utc) + timedelta(days=180),
        )
        db_session.add(auth)
        db_session.flush()

        assert can_practice(db_session, user.id) is True
        # assert_can_practice should execute without raising
        assert_can_practice(db_session, user.id)

    # -------------------------------------------------------------------------
    # F16: PostgreSQL Row-Level Security Context Injection
    # -------------------------------------------------------------------------

    def test_rls_context_injection(self, db_session: Session):
        """F16: set_transaction_rls_context injects GUC variables into PostgreSQL session."""
        target_uid = uuid.uuid4()
        target_role = "safeguarding_officer"

        set_transaction_rls_context(db_session, user_id=target_uid, role=target_role)

        bind = db_session.get_bind()
        if bind and bind.dialect.name == "postgresql":
            uid_val = db_session.execute(text("SELECT current_setting('app.current_user_id', true);")).scalar()
            role_val = db_session.execute(text("SELECT current_setting('app.current_role', true);")).scalar()
            assert uid_val == str(target_uid)
            assert role_val == target_role

            # Clear context
            reset_transaction_rls_context(db_session)
            uid_val_cleared = db_session.execute(text("SELECT current_setting('app.current_user_id', true);")).scalar()
            assert uid_val_cleared is None or uid_val_cleared == ""

    def test_rls_context_manager(self, db_session: Session):
        """F16: rls_context context manager correctly binds and scopes context."""
        target_uid = uuid.uuid4()
        target_role = "compliance_officer"

        with rls_context(db_session, user_id=target_uid, role=target_role) as sess:
            bind = sess.get_bind()
            if bind and bind.dialect.name == "postgresql":
                uid_val = sess.execute(text("SELECT current_setting('app.current_user_id', true);")).scalar()
                role_val = sess.execute(text("SELECT current_setting('app.current_role', true);")).scalar()
                assert uid_val == str(target_uid)
                assert role_val == target_role

    # -------------------------------------------------------------------------
    # F17: Connection Pool Cleanup Hook
    # -------------------------------------------------------------------------

    def test_connection_pool_cleanup_registration(self):
        """F17: register_pool_cleanup attaches checkin event listener without errors."""
        test_engine = create_engine("sqlite:///:memory:")
        register_pool_cleanup(test_engine)

        # Connection checkout and checkin executes without exception
        with test_engine.connect() as conn:
            conn.execute(text("SELECT 1;"))
        test_engine.dispose()
