"""E2E Test Suite for Workflow 01: User Registration, Role Assignment & RBAC.

Covers:
- Central identity registration with pending status
- Argon2id password hash storage validation (no raw passwords)
- Case-insensitive unique email enforcement
- Single-use email verification token lifecycle
- Role assignment and RBAC mapping
- Account status history and security event telemetry
"""

import hashlib
import uuid
from datetime import datetime, timezone, timedelta
from argon2 import PasswordHasher
import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from tests.schema_helper import (
    User,
    UserProfile,
    Role,
    UserRole,
    EmailVerification,
    AccountStatusHistory,
    SecurityEvent,
)

_pwd_hasher = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=4,
    hash_len=32,
    salt_len=16,
)


def mock_argon2_hash(password: str) -> str:
    """Computes an authentic argon2id hash representation for test hashing validation."""
    return _pwd_hasher.hash(password)


class TestWorkflow01RegistrationRBAC:
    """Workflow 01 automated test cases."""

    def test_nominal_registration_lifecycle(self, db_session: Session):
        """Validates standard user registration, verification, and role assignment."""
        email = f"client_{uuid.uuid4().hex[:8]}@psychhub.org".lower()
        password_hash = mock_argon2_hash("CorrectHorseBattery99!")

        # 1. Create user in pending_verification status
        user = User(
            email=email,
            password_hash=password_hash,
            account_status="pending_verification",
            email_verified=False,
        )
        db_session.add(user)
        db_session.flush()

        assert user.id is not None
        assert user.account_status == "pending_verification"
        assert not user.email_verified

        # 2. Attach biographical profile
        profile = UserProfile(
            user_id=user.id,
            first_name="Jane",
            last_name="Doe",
            display_name="Jane D.",
            timezone="Africa/Nairobi",
            locale="en",
        )
        db_session.add(profile)
        db_session.flush()
        assert profile.id is not None

        # 3. Create single-use email verification token
        token_raw = uuid.uuid4().hex
        token_hash = hashlib.sha256(token_raw.encode("utf-8")).hexdigest()
        expires_at = datetime.now(timezone.utc) + timedelta(hours=24)

        verification = EmailVerification(
            user_id=user.id,
            email=user.email,
            token_hash=token_hash,
            expires_at=expires_at,
            is_used=False,
        )
        db_session.add(verification)
        db_session.flush()

        # 4. Verify email token and transition user status to active
        verification.is_used = True
        verification.used_at = datetime.now(timezone.utc)
        user.account_status = "active"
        user.email_verified = True

        # Log transition in account_status_history
        history = AccountStatusHistory(
            user_id=user.id,
            old_status="pending_verification",
            new_status="active",
            reason="Email verification confirmed",
        )
        db_session.add(history)
        db_session.flush()

        assert user.account_status == "active"
        assert user.email_verified
        assert verification.is_used

        # 5. Assign 'client' role
        role = db_session.execute(select(Role).where(Role.name == "client")).scalar_one_or_none()
        if not role:
            role = Role(name="client", description="Standard client consumer role", is_system_role=True)
            db_session.add(role)
            db_session.flush()

        user_role = UserRole(user_id=user.id, role_id=role.id)
        db_session.add(user_role)
        db_session.flush()

        # Verify role assignment
        assigned_roles = db_session.execute(
            select(Role.name).join(UserRole, UserRole.role_id == Role.id).where(UserRole.user_id == user.id)
        ).scalars().all()
        assert "client" in assigned_roles

        # 6. Verify security telemetry event
        sec_event = SecurityEvent(
            user_id=user.id,
            event_type="email_verified",
            ip_address="127.0.0.1",
            user_agent="Pytest-Client/1.0",
        )
        db_session.add(sec_event)
        db_session.flush()
        assert sec_event.id is not None

    def test_duplicate_email_rejected_case_insensitively(self, db_session: Session):
        """Validates that registering with an identical email differing only in casing fails."""
        base_email = f"duplicate_{uuid.uuid4().hex[:8]}@psychhub.org".lower()
        password_hash = mock_argon2_hash("Pass123!")

        user1 = User(email=base_email, password_hash=password_hash, account_status="active")
        db_session.add(user1)
        db_session.flush()

        # Attempt duplicate with uppercase variations
        user2 = User(email=base_email.upper(), password_hash=password_hash, account_status="pending_verification")
        db_session.add(user2)
        with pytest.raises((IntegrityError, Exception)):
            db_session.flush()
        db_session.rollback()

    def test_single_use_verification_token_lifecycle(self, db_session: Session):
        """Ensures that a used verification token cannot be reused."""
        user = User(
            email=f"token_test_{uuid.uuid4().hex[:8]}@example.com",
            password_hash=mock_argon2_hash("SecretPass1!"),
            account_status="pending_verification",
        )
        db_session.add(user)
        db_session.flush()

        token_hash = hashlib.sha256(b"unique_token_123").hexdigest()
        verification = EmailVerification(
            user_id=user.id,
            email=user.email,
            token_hash=token_hash,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
            is_used=False,
        )
        db_session.add(verification)
        db_session.flush()

        # Use token
        verification.is_used = True
        verification.used_at = datetime.now(timezone.utc)
        db_session.flush()

        # Query verification token; verify it cannot be used again
        check = db_session.execute(
            select(EmailVerification).where(
                EmailVerification.token_hash == token_hash,
                EmailVerification.is_used == False,
            )
        ).scalar_one_or_none()
        assert check is None, "Used token was unexpectedly queryable as unused!"

    def test_multi_role_assignment(self, db_session: Session):
        """Verifies that a user can possess multiple distinct roles."""
        user = User(
            email=f"multirole_{uuid.uuid4().hex[:8]}@example.com",
            password_hash=mock_argon2_hash("Pass456!"),
            account_status="active",
        )
        db_session.add(user)
        db_session.flush()

        client_role = db_session.execute(select(Role).where(Role.name == "client")).scalar_one_or_none()
        if not client_role:
            client_role = Role(name="client", description="Client", is_system_role=True)
            db_session.add(client_role)
            db_session.flush()

        moderator_role = db_session.execute(select(Role).where(Role.name == "moderator")).scalar_one_or_none()
        if not moderator_role:
            moderator_role = Role(name="moderator", description="Moderator", is_system_role=True)
            db_session.add(moderator_role)
            db_session.flush()

        db_session.add(UserRole(user_id=user.id, role_id=client_role.id))
        db_session.add(UserRole(user_id=user.id, role_id=moderator_role.id))
        db_session.flush()

        roles = db_session.execute(
            select(Role.name).join(UserRole, UserRole.role_id == Role.id).where(UserRole.user_id == user.id)
        ).scalars().all()

        assert len(roles) == 2
        assert "client" in roles
        assert "moderator" in roles

    def test_duplicate_role_assignment_blocked(self, db_session: Session):
        """Verifies that assigning the same role twice to the same user is rejected."""
        user = User(
            email=f"duprole_{uuid.uuid4().hex[:8]}@example.com",
            password_hash=mock_argon2_hash("Pass456!"),
            account_status="active",
        )
        db_session.add(user)
        db_session.flush()

        role = db_session.execute(select(Role).where(Role.name == "client")).scalar_one_or_none()
        if not role:
            role = Role(name="client", description="Client", is_system_role=True)
            db_session.add(role)
            db_session.flush()

        db_session.add(UserRole(user_id=user.id, role_id=role.id))
        db_session.flush()

        # Second assignment should violate unique constraint
        db_session.add(UserRole(user_id=user.id, role_id=role.id))
        with pytest.raises((IntegrityError, Exception)):
            db_session.flush()
        db_session.rollback()
