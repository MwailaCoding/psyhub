"""Unit Test Suite for Identity & Authentication Service (Milestone 1).

Tests features F01 through F12:
- F01_REG_NOMINAL: User registration, profile creation, client role assignment
- F02_REG_AGE_SAFEGUARD: Under-13 age check blocking registration (HTTP 422); zero guardian accounts
- F03_REG_EMAIL_LOWERCASE: Case-insensitive unique email handling
- F04_REG_EMAIL_VERIFY: Single-use email verification token lifecycle
- F05_AUTH_ARGON2ID: Argon2id password hashing (OWASP parameters: m=65536, t=3, p=4)
- F06_AUTH_LOGIN_NOMINAL: Login verifying password, generating secure stateful session
- F07_AUTH_LOCKOUT: Brute-force lockout (5 failed attempts -> 15m lock, HTTP 423)
- F08_AUTH_SESSION_MGMT: Stateful sessions in auth_sessions, dual-expiry (sliding 24h, max 7d)
- F09_AUTH_SESSION_ROTATION: Session rotation on privilege elevation
- F10_AUTH_LOGOUT: Logout invalidating session in DB (is_revoked = True)
- F11_AUTH_PASSWORD_RESET: Global session revocation on password reset
- F12_AUTH_TOKEN_COMPAT: Cookie (psychhub_session) and Authorization: Bearer compatibility
"""

import uuid
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from psychhub_db.models.identity import (
    AccountStatusHistory,
    AuthSession,
    EmailVerification,
    Role,
    SecurityEvent,
    User,
    UserProfile,
    UserRole,
)
from psychhub_db.services.identity_service import (
    AccountDeactivatedError,
    AccountLockedError,
    AccountSuspendedError,
    EmailAlreadyExistsError,
    GuardianAccountProhibitedError,
    IdentityError,
    IneligibleAgeError,
    InvalidCredentialsError,
    InvalidSessionError,
    InvalidVerificationTokenError,
    SessionExpiredError,
    SessionRevokedError,
    TokenAlreadyUsedError,
    TokenExpiredError,
    authenticate_user,
    calculate_age,
    create_email_verification,
    determine_age_bracket,
    extract_session_token,
    hash_password,
    logout_session,
    register_user,
    reset_password,
    revoke_all_user_sessions,
    rotate_session,
    validate_session,
    verify_email,
    verify_password,
)


class TestIdentityService:
    """Comprehensive unit tests for identity_service."""

    # -------------------------------------------------------------------------
    # F01 & F02: Registration, Profile, Age Safeguards & Guardian Ban
    # -------------------------------------------------------------------------

    def test_nominal_user_registration(self, db_session: Session):
        """F01: Validates complete nominal user registration workflow."""
        email = f"john.doe.{uuid.uuid4().hex[:8]}@example.com"
        profile_data = {
            "first_name": "John",
            "last_name": "Doe",
            "date_of_birth": "1990-05-15",
            "timezone": "Africa/Nairobi",
            "locale": "en",
            "bio": "Wellness seeker",
        }

        user, profile = register_user(
            session=db_session,
            email=email,
            password="StrongPassword123!",
            profile_data=profile_data,
        )

        assert user.id is not None
        assert user.email == email.lower()
        assert user.account_status == "pending_verification"
        assert not user.email_verified
        assert user.failed_login_attempts == 0
        assert user.locked_until is None

        # Verify profile
        assert profile.user_id == user.id
        assert profile.first_name == "John"
        assert profile.last_name == "Doe"
        assert profile.display_name == "John D."
        assert profile.age_bracket == "18+"

        # Verify client role assignment
        assigned_roles = db_session.execute(
            select(Role.name).join(UserRole, UserRole.role_id == Role.id).where(UserRole.user_id == user.id)
        ).scalars().all()
        assert "client" in assigned_roles

        # Verify security telemetry
        event = db_session.execute(
            select(SecurityEvent).where(
                SecurityEvent.user_id == user.id,
                SecurityEvent.event_type == "user_registered",
            )
        ).scalar_one_or_none()
        assert event is not None

    def test_under_13_registration_strictly_blocked(self, db_session: Session):
        """F02: Verifies that applicants under 13 are rejected with IneligibleAgeError (HTTP 422)."""
        today = datetime.now(timezone.utc).date()
        under_13_dob = date(today.year - 12, today.month, today.day).isoformat()

        profile_data = {
            "first_name": "Minor",
            "last_name": "Child",
            "date_of_birth": under_13_dob,
        }

        with pytest.raises(IneligibleAgeError) as exc_info:
            register_user(
                session=db_session,
                email=f"minor_{uuid.uuid4().hex[:8]}@example.com",
                password="Password123!",
                profile_data=profile_data,
            )

        assert exc_info.value.status_code == 422
        assert "under_13_blocked" in str(exc_info.value)
        assert exc_info.value.code == "INELIGIBLE_AGE"

    def test_age_bracket_determination(self):
        """F02: Verifies correct age bracket mapping for adolescents (13-17) and adults (18+)."""
        assert determine_age_bracket(13) == "13-17"
        assert determine_age_bracket(17) == "13-17"
        assert determine_age_bracket(18) == "18+"
        assert determine_age_bracket(45) == "18+"

        with pytest.raises(IneligibleAgeError):
            determine_age_bracket(12)

    def test_guardian_accounts_strictly_prohibited(self, db_session: Session):
        """F02: Enforces invariant of zero guardian accounts, dashboards, or parent proxies."""
        profile_data = {
            "first_name": "Parent",
            "last_name": "Guardian",
            "date_of_birth": "1980-01-01",
        }

        # Intent mentioning guardian must be blocked
        with pytest.raises(GuardianAccountProhibitedError):
            register_user(
                session=db_session,
                email=f"parent_{uuid.uuid4().hex[:8]}@example.com",
                password="Password123!",
                profile_data=profile_data,
                account_intent="guardian_account",
            )

        # Profile data attempting parent proxy must be blocked
        bad_profile = {
            "first_name": "Adult",
            "last_name": "Proxy",
            "parent_proxy": "true",
        }
        with pytest.raises(GuardianAccountProhibitedError):
            register_user(
                session=db_session,
                email=f"proxy_{uuid.uuid4().hex[:8]}@example.com",
                password="Password123!",
                profile_data=bad_profile,
            )

    # -------------------------------------------------------------------------
    # F03: Case-Insensitive Unique Email Enforcement
    # -------------------------------------------------------------------------

    def test_case_insensitive_duplicate_email_rejected(self, db_session: Session):
        """F03: Validates that emails differing only in casing are rejected."""
        base_email = f"CaseSensitive_{uuid.uuid4().hex[:8]}@Example.COM"
        profile_data = {"first_name": "Jane", "last_name": "Smith", "date_of_birth": "1992-04-10"}

        # First registration
        user1, _ = register_user(
            session=db_session,
            email=base_email,
            password="SecurePass123!",
            profile_data=profile_data,
        )
        assert user1.email == base_email.lower()

        # Second registration with lowercase / mixed casing
        with pytest.raises(EmailAlreadyExistsError):
            register_user(
                session=db_session,
                email=base_email.lower(),
                password="AnotherPassword123!",
                profile_data=profile_data,
            )

    # -------------------------------------------------------------------------
    # F05: OWASP Argon2id Password Hashing
    # -------------------------------------------------------------------------

    def test_argon2id_password_hashing_parameters(self):
        """F05: Verifies Argon2id parameters match OWASP standard ($m=65536, t=3, p=4$)."""
        password = "VerySecurePassword123!"
        hashed = hash_password(password)

        # Hash format: $argon2id$v=19$m=65536,t=3,p=4$...
        assert hashed.startswith("$argon2id$v=19$m=65536,t=3,p=4$")
        assert verify_password(password, hashed)
        assert not verify_password("WrongPassword!", hashed)

    # -------------------------------------------------------------------------
    # F06 & F07: Authentication & Brute-Force Lockout
    # -------------------------------------------------------------------------

    def test_authentication_nominal(self, db_session: Session):
        """F06: Validates nominal authentication, session generation, and token return."""
        email = f"auth_user_{uuid.uuid4().hex[:8]}@psychhub.org"
        password = "CorrectHorseBattery99!"
        profile_data = {"first_name": "Auth", "last_name": "Tester", "date_of_birth": "1995-01-01"}

        register_user(db_session, email, password, profile_data)

        user, auth_session, token = authenticate_user(
            session=db_session,
            email=email.upper(),  # Test case-insensitivity on login
            password=password,
            ip_address="192.168.1.100",
            user_agent="PytestBrowser/1.0",
        )

        assert user.email == email.lower()
        assert auth_session.user_id == user.id
        assert auth_session.ip_address == "192.168.1.100"
        assert not auth_session.is_revoked
        assert token is not None
        assert len(token) > 20

    def test_authentication_invalid_credentials_increments_attempts(self, db_session: Session):
        """F07: Validates increment of failed_login_attempts on wrong password."""
        email = f"fail_{uuid.uuid4().hex[:8]}@example.com"
        password = "CorrectPassword1!"
        register_user(db_session, email, password, {"first_name": "A", "last_name": "B"})

        for attempt in range(1, 5):
            with pytest.raises(InvalidCredentialsError):
                authenticate_user(db_session, email, "WrongPassword")

            user = db_session.execute(select(User).where(User.email == email.lower())).scalar_one()
            assert user.failed_login_attempts == attempt
            assert user.locked_until is None

    def test_brute_force_lockout_after_5_failed_attempts(self, db_session: Session):
        """F07: Exactly on 5th failed attempt, account is frozen for 15 minutes (HTTP 423)."""
        email = f"lockout_{uuid.uuid4().hex[:8]}@example.com"
        password = "CorrectPassword1!"
        register_user(db_session, email, password, {"first_name": "A", "last_name": "B"})

        # First 4 failed attempts raise InvalidCredentialsError
        for _ in range(4):
            with pytest.raises(InvalidCredentialsError):
                authenticate_user(db_session, email, "BadPass")

        # 5th failed attempt triggers AccountLockedError with 15-minute freeze
        with pytest.raises(AccountLockedError) as exc_info:
            authenticate_user(db_session, email, "BadPass")

        assert exc_info.value.status_code == 423
        assert exc_info.value.retry_after <= 900
        assert exc_info.value.retry_after > 850

        # Verify locked_until is set on User in DB
        user = db_session.execute(select(User).where(User.email == email.lower())).scalar_one()
        assert user.locked_until is not None
        assert user.failed_login_attempts == 5

        # Subsequent login attempts (even with correct password) fail with HTTP 423
        with pytest.raises(AccountLockedError):
            authenticate_user(db_session, email, password)

    def test_successful_login_resets_failed_attempts_and_lockout(self, db_session: Session):
        """F07: Successful login resets failed_login_attempts to 0 and clears locked_until."""
        email = f"reset_attempts_{uuid.uuid4().hex[:8]}@example.com"
        password = "RealPassword1!"
        register_user(db_session, email, password, {"first_name": "A", "last_name": "B"})

        # Fail twice
        for _ in range(2):
            with pytest.raises(InvalidCredentialsError):
                authenticate_user(db_session, email, "Bad")

        user = db_session.execute(select(User).where(User.email == email.lower())).scalar_one()
        assert user.failed_login_attempts == 2

        # Login correctly
        user, _, _ = authenticate_user(db_session, email, password)
        assert user.failed_login_attempts == 0
        assert user.locked_until is None

    def test_timing_attack_defense_on_unknown_email(self, db_session: Session):
        """F06: Authentication for non-existent email raises InvalidCredentialsError without leakage."""
        with pytest.raises(InvalidCredentialsError):
            authenticate_user(db_session, "nonexistent@psychhub.org", "AnyPassword123!")

    # -------------------------------------------------------------------------
    # F08: Stateful Session Management & Dual Expiry (24h idle, 7d ceiling)
    # -------------------------------------------------------------------------

    def test_session_sliding_window_validation(self, db_session: Session):
        """F08: Validates session within 24h idle window and slides expiration forward."""
        email = f"sess_{uuid.uuid4().hex[:8]}@example.com"
        password = "Pass123!Password"
        register_user(db_session, email, password, {"first_name": "A", "last_name": "B"})
        user, _, raw_token = authenticate_user(db_session, email, password)

        # Validate session initially
        validated_user, auth_sess = validate_session(db_session, raw_token)
        assert validated_user.id == user.id
        initial_expiry = auth_sess.expires_at

        # Validate again and verify sliding window
        _, auth_sess_2 = validate_session(db_session, raw_token)
        assert auth_sess_2.expires_at >= initial_expiry

    def test_session_idle_timeout_expiration(self, db_session: Session):
        """F08: Session past 24h idle without activity raises SessionExpiredError."""
        email = f"idle_{uuid.uuid4().hex[:8]}@example.com"
        password = "Pass123!Password"
        register_user(db_session, email, password, {"first_name": "A", "last_name": "B"})
        _, auth_sess, raw_token = authenticate_user(db_session, email, password)

        # Fast-forward expires_at to the past (idle timeout reached)
        auth_sess.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
        db_session.flush()

        with pytest.raises(SessionExpiredError):
            validate_session(db_session, raw_token)

        assert auth_sess.is_revoked is True
        assert auth_sess.revocation_reason == "idle_timeout"

    def test_session_absolute_ceiling_7d_expiration(self, db_session: Session):
        """F08: Session past 7 days from creation expires even if sliding window was active."""
        email = f"ceiling_{uuid.uuid4().hex[:8]}@example.com"
        password = "Pass123!Password"
        register_user(db_session, email, password, {"first_name": "A", "last_name": "B"})
        _, auth_sess, raw_token = authenticate_user(db_session, email, password)

        # Backdate created_at to 8 days ago
        auth_sess.created_at = datetime.now(timezone.utc) - timedelta(days=8)
        # Even if expires_at is set to future:
        auth_sess.expires_at = datetime.now(timezone.utc) + timedelta(hours=5)
        db_session.flush()

        with pytest.raises(SessionExpiredError):
            validate_session(db_session, raw_token)

        assert auth_sess.is_revoked is True
        assert auth_sess.revocation_reason == "session_expired_absolute_ceiling"

    # -------------------------------------------------------------------------
    # F09: Session Rotation
    # -------------------------------------------------------------------------

    def test_session_rotation_on_privilege_elevation(self, db_session: Session):
        """F09: Session rotation revokes old token and issues fresh token for user."""
        email = f"rotate_{uuid.uuid4().hex[:8]}@example.com"
        password = "Pass123!Password"
        register_user(db_session, email, password, {"first_name": "A", "last_name": "B"})
        user, old_sess, old_token = authenticate_user(db_session, email, password)

        new_sess, new_token = rotate_session(db_session, old_token)

        assert new_token != old_token
        assert new_sess.user_id == user.id
        assert not new_sess.is_revoked

        # Old session is revoked
        assert old_sess.is_revoked is True
        assert old_sess.revocation_reason == "session_rotation"

        # Attempting to validate old token fails
        with pytest.raises(SessionRevokedError):
            validate_session(db_session, old_token)

        # Validating new token succeeds
        val_user, _ = validate_session(db_session, new_token)
        assert val_user.id == user.id

    # -------------------------------------------------------------------------
    # F10: Logout Session
    # -------------------------------------------------------------------------

    def test_session_logout(self, db_session: Session):
        """F10: Logout invalidates session in DB and prevents further use."""
        email = f"logout_{uuid.uuid4().hex[:8]}@example.com"
        password = "Pass123!Password"
        register_user(db_session, email, password, {"first_name": "A", "last_name": "B"})
        user, sess, raw_token = authenticate_user(db_session, email, password)

        success = logout_session(db_session, raw_token)
        assert success is True
        assert sess.is_revoked is True
        assert sess.revocation_reason == "user_logout"

        # Validating revoked session raises SessionRevokedError
        with pytest.raises(SessionRevokedError):
            validate_session(db_session, raw_token)

    # -------------------------------------------------------------------------
    # F11: Password Reset & Global Session Revocation
    # -------------------------------------------------------------------------

    def test_password_reset_revokes_all_active_sessions(self, db_session: Session):
        """F11: Password reset globally revokes all user sessions and updates password hash."""
        email = f"pw_reset_{uuid.uuid4().hex[:8]}@example.com"
        old_password = "OldPassword123!"
        new_password = "NewPassword456!"

        user, _ = register_user(db_session, email, old_password, {"first_name": "A", "last_name": "B"})

        # Create two concurrent sessions
        _, sess1, token1 = authenticate_user(db_session, email, old_password)
        _, sess2, token2 = authenticate_user(db_session, email, old_password)

        assert not sess1.is_revoked
        assert not sess2.is_revoked

        # Execute password reset
        reset_password(db_session, user.id, new_password)

        # Both previous sessions must be revoked
        assert sess1.is_revoked is True
        assert sess1.revocation_reason == "password_reset"
        assert sess2.is_revoked is True
        assert sess2.revocation_reason == "password_reset"

        with pytest.raises(SessionRevokedError):
            validate_session(db_session, token1)

        with pytest.raises(SessionRevokedError):
            validate_session(db_session, token2)

        # Authenticate with new password succeeds
        new_user, new_sess, new_tok = authenticate_user(db_session, email, new_password)
        assert new_user.id == user.id
        assert not new_sess.is_revoked

    # -------------------------------------------------------------------------
    # F04: Email Verification Lifecycle
    # -------------------------------------------------------------------------

    def test_single_use_email_verification_lifecycle(self, db_session: Session):
        """F04: Email verification token confirms address, activates user, and cannot be reused."""
        email = f"verif_{uuid.uuid4().hex[:8]}@example.com"
        user, _ = register_user(db_session, email, "Pass123!", {"first_name": "A", "last_name": "B"})
        assert user.account_status == "pending_verification"
        assert not user.email_verified

        verif_rec, raw_token = create_email_verification(db_session, user.id, email)
        assert verif_rec.user_id == user.id
        assert not verif_rec.is_used

        # Consume token
        verified_user = verify_email(db_session, raw_token)
        assert verified_user.email_verified is True
        assert verified_user.account_status == "active"
        assert verif_rec.is_used is True

        # Second attempt must be rejected with TokenAlreadyUsedError
        with pytest.raises(TokenAlreadyUsedError):
            verify_email(db_session, raw_token)

    def test_expired_email_verification_token_rejected(self, db_session: Session):
        """F04: Expired email verification token is rejected with TokenExpiredError (HTTP 410)."""
        email = f"expired_verif_{uuid.uuid4().hex[:8]}@example.com"
        user, _ = register_user(db_session, email, "Pass123!", {"first_name": "A", "last_name": "B"})

        verif_rec, raw_token = create_email_verification(db_session, user.id, email)
        verif_rec.expires_at = datetime.now(timezone.utc) - timedelta(hours=1)
        db_session.flush()

        with pytest.raises(TokenExpiredError) as exc_info:
            verify_email(db_session, raw_token)
        assert exc_info.value.status_code == 410

    # -------------------------------------------------------------------------
    # F12: Token Extraction Compatibility (Cookie & Bearer)
    # -------------------------------------------------------------------------

    def test_extract_session_token_compatibility(self):
        """F12: Supports extracting tokens from cookie dict, Cookie header, and Bearer header."""
        # 1. Cookie dict
        assert extract_session_token(cookies={"psychhub_session": "token_abc"}) == "token_abc"

        # 2. Cookie header string
        cookie_hdr = "theme=dark; psychhub_session=token_header_123; tracking=no"
        assert extract_session_token(cookie_header=cookie_hdr) == "token_header_123"

        # 3. Authorization Bearer header
        auth_hdr = "Bearer token_bearer_xyz"
        assert extract_session_token(auth_header=auth_hdr) == "token_bearer_xyz"

        # 4. None if missing
        assert extract_session_token() is None
