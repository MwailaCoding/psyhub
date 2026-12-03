"""Identity & Authentication Service for PsychHub.

Fulfills requirements F01 through F12:
- F01_REG_NOMINAL: User & profile registration with client role assignment.
- F02_REG_AGE_SAFEGUARD: Under-13 block (HTTP 422 IneligibleAgeError); strictly zero guardian accounts.
- F03_REG_EMAIL_LOWERCASE: Case-insensitive unique email handling.
- F04_REG_EMAIL_VERIFY: Single-use email verification token lifecycle.
- F05_AUTH_ARGON2ID: Argon2id password hashing (OWASP parameters: m=65536, t=3, p=4).
- F06_AUTH_LOGIN_NOMINAL: Login verifying password, generating stateful session token.
- F07_AUTH_LOCKOUT: Brute-force lockout: 5 failed attempts -> 15m lock (HTTP 423 AccountLockedError).
- F08_AUTH_SESSION_MGMT: Dual-expiry sessions in auth_sessions (sliding 24h idle, max 7d ceiling).
- F09_AUTH_SESSION_ROTATION: Session rotation on privilege elevation.
- F10_AUTH_LOGOUT: Logout invalidating session in DB (is_revoked = True).
- F11_AUTH_PASSWORD_RESET: Global session revocation on password reset.
- F12_AUTH_TOKEN_COMPAT: Support for cookie (psychhub_session) and Authorization: Bearer.
"""

from __future__ import annotations

import hashlib
import math
import re
import secrets
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional, Tuple

import argon2
from sqlalchemy import func, select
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


# =============================================================================
# Custom Exception Hierarchy
# =============================================================================


class IdentityError(Exception):
    """Base exception for all identity and authentication operations."""

    def __init__(self, message: str, status_code: int = 400, code: str = "IDENTITY_ERROR"):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


class IneligibleAgeError(IdentityError):
    """Raised when an applicant is under 13 years old (HTTP 422)."""

    def __init__(
        self,
        message: str = "under_13_blocked: Users under 13 years of age are not eligible for self-registration.",
        status_code: int = 422,
        code: str = "INELIGIBLE_AGE",
    ):
        super().__init__(message=message, status_code=status_code, code=code)


class GuardianAccountProhibitedError(IdentityError):
    """Raised when an attempt is made to establish a guardian account or parent proxy."""

    def __init__(
        self,
        message: str = "Guardian accounts, parent proxies, and guardian dashboards are strictly prohibited.",
        status_code: int = 400,
        code: str = "GUARDIAN_ACCOUNTS_PROHIBITED",
    ):
        super().__init__(message=message, status_code=status_code, code=code)


class EmailAlreadyExistsError(IdentityError):
    """Raised when registering an email that is already in use (case-insensitively)."""

    def __init__(
        self,
        message: str = "A user with this email address already exists.",
        status_code: int = 409,
        code: str = "EMAIL_ALREADY_EXISTS",
    ):
        super().__init__(message=message, status_code=status_code, code=code)


class InvalidCredentialsError(IdentityError):
    """Raised when authentication credentials do not match or user is not found."""

    def __init__(
        self,
        message: str = "Invalid email or password.",
        status_code: int = 401,
        code: str = "INVALID_CREDENTIALS",
    ):
        super().__init__(message=message, status_code=status_code, code=code)


class AccountLockedError(IdentityError):
    """Raised when an account is temporarily frozen after 5 consecutive failed login attempts (HTTP 423)."""

    def __init__(
        self,
        message: str = "Account is temporarily locked due to multiple failed login attempts.",
        retry_after: int = 900,
        status_code: int = 423,
        code: str = "ACCOUNT_LOCKED",
    ):
        super().__init__(message=message, status_code=status_code, code=code)
        self.retry_after = retry_after


class AccountSuspendedError(IdentityError):
    """Raised when attempting to authenticate a suspended account."""

    def __init__(
        self,
        message: str = "Account has been suspended.",
        status_code: int = 403,
        code: str = "ACCOUNT_SUSPENDED",
    ):
        super().__init__(message=message, status_code=status_code, code=code)


class AccountDeactivatedError(IdentityError):
    """Raised when attempting to authenticate a deactivated account."""

    def __init__(
        self,
        message: str = "Account has been deactivated.",
        status_code: int = 403,
        code: str = "ACCOUNT_DEACTIVATED",
    ):
        super().__init__(message=message, status_code=status_code, code=code)


class SessionError(IdentityError):
    """Base exception for session validation failures."""

    def __init__(self, message: str, status_code: int = 401, code: str = "SESSION_ERROR"):
        super().__init__(message=message, status_code=status_code, code=code)


class InvalidSessionError(SessionError):
    """Raised when session token is invalid, malformed, or missing."""

    def __init__(
        self,
        message: str = "Session token is invalid or does not exist.",
        status_code: int = 401,
        code: str = "INVALID_SESSION",
    ):
        super().__init__(message=message, status_code=status_code, code=code)


class SessionExpiredError(SessionError):
    """Raised when session has expired either via idle timeout (24h) or absolute ceiling (7d)."""

    def __init__(
        self,
        message: str = "Session has expired.",
        status_code: int = 401,
        code: str = "SESSION_EXPIRED",
    ):
        super().__init__(message=message, status_code=status_code, code=code)


class SessionRevokedError(SessionError):
    """Raised when session has been revoked (e.g., logout, rotation, password reset)."""

    def __init__(
        self,
        message: str = "Session has been revoked.",
        status_code: int = 401,
        code: str = "SESSION_REVOKED",
    ):
        super().__init__(message=message, status_code=status_code, code=code)


class InvalidVerificationTokenError(IdentityError):
    """Raised when an email verification token is invalid."""

    def __init__(
        self,
        message: str = "Invalid email verification token.",
        status_code: int = 400,
        code: str = "INVALID_VERIFICATION_TOKEN",
    ):
        super().__init__(message=message, status_code=status_code, code=code)


class TokenAlreadyUsedError(IdentityError):
    """Raised when an email verification token has already been consumed."""

    def __init__(
        self,
        message: str = "This verification token has already been used.",
        status_code: int = 400,
        code: str = "TOKEN_ALREADY_USED",
    ):
        super().__init__(message=message, status_code=status_code, code=code)


class TokenExpiredError(IdentityError):
    """Raised when an email verification token has expired (HTTP 410)."""

    def __init__(
        self,
        message: str = "This verification token has expired.",
        status_code: int = 410,
        code: str = "TOKEN_EXPIRED",
    ):
        super().__init__(message=message, status_code=status_code, code=code)


# =============================================================================
# OWASP-Compliant Argon2id Password Hasher
# Parameters: m=65536 KiB (64 MiB), t=3 iterations, p=4 parallelism threads,
# salt_len=16 bytes, hash_len=32 bytes, Type=Argon2id.
# =============================================================================

_PASSWORD_HASHER = argon2.PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=4,
    hash_len=32,
    salt_len=16,
    type=argon2.Type.ID,
)

# Pre-computed dummy hash to mitigate side-channel timing attacks when user does not exist
_DUMMY_ARGON2_HASH = _PASSWORD_HASHER.hash("timing_attack_mitigation_token_2026")


def hash_password(password: str) -> str:
    """Computes an Argon2id password hash using OWASP recommended parameters."""
    return _PASSWORD_HASHER.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    """Verifies a cleartext password against an Argon2id hash in constant time."""
    try:
        return _PASSWORD_HASHER.verify(hashed_password, password)
    except (
        argon2.exceptions.VerifyMismatchError,
        argon2.exceptions.VerificationError,
        argon2.exceptions.InvalidHashError,
    ):
        return False


def hash_token(raw_token: str) -> str:
    """Computes a SHA-256 hex digest for opaque token storage."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


# =============================================================================
# Age and Safeguarding Helper Functions
# =============================================================================


def calculate_age(dob: date | datetime | str) -> int:
    """Calculates age in completed years from date of birth normalized to UTC date."""
    if isinstance(dob, str):
        dob = date.fromisoformat(dob.split("T")[0])
    elif isinstance(dob, datetime):
        dob = dob.date()
    today = datetime.now(timezone.utc).date()
    age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
    return age


def determine_age_bracket(age: int) -> str:
    """Determines age bracket for biographical profile.

    Rejects under-13 applicants and maps adolescents to '13-17' and adults to '18+'.
    """
    if age < 13:
        raise IneligibleAgeError("under_13_blocked: Users under 13 years of age are not eligible for self-registration.")
    if age <= 17:
        return "13-17"
    return "18+"


def _check_guardian_intent(intent: Optional[str], profile_data: dict[str, Any]) -> None:
    """Strictly enforces zero guardian accounts, parent proxies, and guardian dashboards."""
    disallowed_keywords = {"guardian", "parent", "proxy", "dependent", "child_account"}
    if intent:
        lowered = intent.lower()
        for kw in disallowed_keywords:
            if kw in lowered:
                raise GuardianAccountProhibitedError()
    for key, val in profile_data.items():
        if isinstance(val, str) and any(kw in val.lower() for kw in disallowed_keywords):
            raise GuardianAccountProhibitedError()
        if any(kw in key.lower() for kw in disallowed_keywords):
            raise GuardianAccountProhibitedError()


# =============================================================================
# Service Implementation: Registration & Verification
# =============================================================================


def register_user(
    session: Session,
    email: str,
    password: str,
    profile_data: dict[str, Any],
    phone_number: Optional[str] = None,
    account_intent: str = "client",
) -> Tuple[User, UserProfile]:
    """Registers a new user and biographical profile with atomic default role assignment.

    Fulfills:
    - F01_REG_NOMINAL: Account creation in 'pending_verification' status with UserProfile.
    - F02_REG_AGE_SAFEGUARD: Blocks applicants under 13 (HTTP 422); rejects guardian intent.
    - F03_REG_EMAIL_LOWERCASE: Lowercases email before duplicate check.
    - F05_AUTH_ARGON2ID: Stores password hashed with OWASP Argon2id parameters.
    """
    if not email or not email.strip():
        raise IdentityError("Email cannot be empty.", status_code=400, code="INVALID_EMAIL")
    normalized_email = email.strip().lower()

    # Enforce strictly zero guardian accounts or dashboards
    _check_guardian_intent(account_intent, profile_data)

    # Age safeguard validation
    dob_raw = profile_data.get("date_of_birth")
    if dob_raw is not None:
        age = calculate_age(dob_raw)
        age_bracket = determine_age_bracket(age)
        if isinstance(dob_raw, str):
            dob = date.fromisoformat(dob_raw.split("T")[0])
        elif isinstance(dob_raw, datetime):
            dob = dob_raw.date()
        else:
            dob = dob_raw
    else:
        # If DOB is omitted, ensure age_bracket is valid or defaults to 18+
        age_bracket = profile_data.get("age_bracket", "18+")
        dob = None

    # Enforce case-insensitive uniqueness check against database
    existing_user = session.execute(
        select(User).where(func.lower(User.email) == normalized_email)
    ).scalar_one_or_none()
    if existing_user:
        raise EmailAlreadyExistsError(f"Email '{normalized_email}' is already registered.")

    # Argon2id password hashing
    password_hash = hash_password(password)

    now = datetime.now(timezone.utc)
    user = User(
        id=uuid.uuid4(),
        email=normalized_email,
        password_hash=password_hash,
        account_status="pending_verification",
        email_verified=False,
        phone_number=phone_number,
        phone_verified=False,
        failed_login_attempts=0,
        locked_until=None,
        created_at=now,
        updated_at=now,
    )
    session.add(user)
    session.flush()

    first_name = profile_data.get("first_name", "").strip()
    last_name = profile_data.get("last_name", "").strip()
    if not first_name or not last_name:
        raise IdentityError("First and last names are required.", status_code=400, code="INVALID_NAME")

    display_name = profile_data.get("display_name")
    if not display_name:
        display_name = f"{first_name} {last_name[0]}."

    profile = UserProfile(
        id=uuid.uuid4(),
        user_id=user.id,
        first_name=first_name,
        last_name=last_name,
        display_name=display_name,
        date_of_birth=dob,
        age_bracket=age_bracket,
        timezone=profile_data.get("timezone", "Africa/Nairobi"),
        locale=profile_data.get("locale", "en"),
        bio=profile_data.get("bio"),
        created_at=now,
        updated_at=now,
    )
    session.add(profile)
    session.flush()

    # Assign default system role 'client'
    client_role = session.execute(select(Role).where(Role.name == "client")).scalar_one_or_none()
    if not client_role:
        client_role = Role(
            id=uuid.uuid4(),
            name="client",
            description="Standard client consumer role",
            is_system_role=True,
            created_at=now,
        )
        session.add(client_role)
        session.flush()

    user_role = UserRole(
        id=uuid.uuid4(),
        user_id=user.id,
        role_id=client_role.id,
        assigned_at=now,
        assigned_by_user_id=None,
    )
    session.add(user_role)

    # Security event telemetry
    sec_event = SecurityEvent(
        id=uuid.uuid4(),
        user_id=user.id,
        event_type="user_registered",
        ip_address=profile_data.get("ip_address", "127.0.0.1"),
        user_agent=profile_data.get("user_agent"),
        details=f"User registered with intent '{account_intent}'; default client role assigned",
        occurred_at=now,
    )
    session.add(sec_event)
    session.flush()

    return user, profile


def create_email_verification(
    session: Session,
    user_id: uuid.UUID,
    email: str,
    expiry_hours: int = 24,
) -> Tuple[EmailVerification, str]:
    """Generates a single-use email verification token."""
    raw_token = secrets.token_urlsafe(32)
    token_hash = hash_token(raw_token)
    now = datetime.now(timezone.utc)

    verification = EmailVerification(
        id=uuid.uuid4(),
        user_id=user_id,
        email=email.strip().lower(),
        token_hash=token_hash,
        expires_at=now + timedelta(hours=expiry_hours),
        is_used=False,
        created_at=now,
    )
    session.add(verification)
    session.flush()
    return verification, raw_token


def verify_email(
    session: Session,
    token: str,
    ip_address: str = "127.0.0.1",
    user_agent: Optional[str] = None,
) -> User:
    """Verifies an email token, transitions account to active, and logs status history."""
    token_hash = hash_token(token)
    record = session.execute(
        select(EmailVerification).where(EmailVerification.token_hash == token_hash)
    ).scalar_one_or_none()

    if not record:
        raise InvalidVerificationTokenError("Invalid email verification token.")

    if record.is_used:
        raise TokenAlreadyUsedError("This verification token has already been used.")

    now = datetime.now(timezone.utc)
    expires_at = record.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    if expires_at <= now:
        raise TokenExpiredError("This verification token has expired.")

    record.is_used = True
    record.used_at = now

    user = session.execute(select(User).where(User.id == record.user_id)).scalar_one_or_none()
    if not user:
        raise InvalidVerificationTokenError("Target user not found.")

    old_status = user.account_status
    user.email_verified = True
    if user.account_status == "pending_verification":
        user.account_status = "active"
        user.updated_at = now

        history = AccountStatusHistory(
            id=uuid.uuid4(),
            user_id=user.id,
            old_status=old_status,
            new_status="active",
            reason="Email verification confirmed",
            changed_at=now,
        )
        session.add(history)

    sec_event = SecurityEvent(
        id=uuid.uuid4(),
        user_id=user.id,
        event_type="email_verified",
        ip_address=ip_address,
        user_agent=user_agent,
        occurred_at=now,
    )
    session.add(sec_event)
    session.flush()
    return user


# =============================================================================
# Service Implementation: Authentication, Lockout & Sessions
# =============================================================================


def authenticate_user(
    session: Session,
    email: str,
    password: str,
    ip_address: str = "127.0.0.1",
    user_agent: Optional[str] = None,
) -> Tuple[User, AuthSession, str]:
    """Authenticates credentials against Argon2id hash, enforces 5-attempt lockout, issues session."""
    normalized_email = email.strip().lower()

    user = session.execute(
        select(User).where(func.lower(User.email) == normalized_email)
    ).scalar_one_or_none()

    now = datetime.now(timezone.utc)

    # Timing attack countermeasure: perform dummy hash check if user not found
    if user is None:
        verify_password("timing_dummy_probe", _DUMMY_ARGON2_HASH)
        raise InvalidCredentialsError("Invalid email or password.")

    # Evaluate lockout freeze
    if user.locked_until is not None:
        locked_until = user.locked_until
        if locked_until.tzinfo is None:
            locked_until = locked_until.replace(tzinfo=timezone.utc)
        if locked_until > now:
            retry_after = max(1, math.ceil((locked_until - now).total_seconds()))
            sec_event = SecurityEvent(
                id=uuid.uuid4(),
                user_id=user.id,
                event_type="login_attempt_locked",
                ip_address=ip_address,
                user_agent=user_agent,
                details=f"Login attempted while account frozen; retry_after={retry_after}s",
                occurred_at=now,
            )
            session.add(sec_event)
            session.flush()
            raise AccountLockedError(
                message=f"Account is temporarily locked due to multiple failed login attempts. Try again in {retry_after} seconds.",
                retry_after=retry_after,
            )
        else:
            # Lockout expired: reset lockout counter
            user.locked_until = None
            user.failed_login_attempts = 0

    # Account status check
    if user.account_status == "suspended":
        raise AccountSuspendedError("Account has been suspended.")
    if user.account_status == "deactivated":
        raise AccountDeactivatedError("Account has been deactivated.")

    # Verify password
    if not verify_password(password, user.password_hash):
        user.failed_login_attempts += 1
        user.updated_at = now
        if user.failed_login_attempts >= 5:
            user.locked_until = now + timedelta(minutes=15)
            sec_event = SecurityEvent(
                id=uuid.uuid4(),
                user_id=user.id,
                event_type="account_locked_out",
                ip_address=ip_address,
                user_agent=user_agent,
                details=f"5 consecutive failed login attempts; locked for 15 minutes until {user.locked_until.isoformat()}",
                occurred_at=now,
            )
            session.add(sec_event)
            session.flush()
            raise AccountLockedError(
                message="Account locked due to 5 consecutive failed login attempts. Try again in 900 seconds.",
                retry_after=900,
            )
        else:
            sec_event = SecurityEvent(
                id=uuid.uuid4(),
                user_id=user.id,
                event_type="login_failed",
                ip_address=ip_address,
                user_agent=user_agent,
                details=f"Failed login attempt {user.failed_login_attempts} of 5",
                occurred_at=now,
            )
            session.add(sec_event)
            session.flush()
            raise InvalidCredentialsError("Invalid email or password.")

    # Successful authentication: reset failed attempts & lockout
    user.failed_login_attempts = 0
    user.locked_until = None
    user.updated_at = now

    sec_event = SecurityEvent(
        id=uuid.uuid4(),
        user_id=user.id,
        event_type="login_successful",
        ip_address=ip_address,
        user_agent=user_agent,
        occurred_at=now,
    )
    session.add(sec_event)

    # Issue dual-expiry stateful session
    raw_token = secrets.token_urlsafe(32)
    token_hash = hash_token(raw_token)
    expires_at = now + timedelta(hours=24)  # 24h idle sliding window

    auth_session = AuthSession(
        id=uuid.uuid4(),
        user_id=user.id,
        session_token_hash=token_hash,
        ip_address=ip_address,
        user_agent=user_agent,
        expires_at=expires_at,
        is_revoked=False,
        revoked_at=None,
        revocation_reason=None,
        created_at=now,
    )
    session.add(auth_session)
    session.flush()

    return user, auth_session, raw_token


def validate_session(session: Session, token: str) -> Tuple[User, AuthSession]:
    """Validates session token with dual-expiry checks (24h sliding inactivity, 7d ceiling)."""
    if not token or not token.strip():
        raise InvalidSessionError("Session token cannot be empty.")

    token_hash = hash_token(token.strip())
    auth_session = session.execute(
        select(AuthSession).where(AuthSession.session_token_hash == token_hash)
    ).scalar_one_or_none()

    if not auth_session:
        raise InvalidSessionError("Session token is invalid or does not exist.")

    now = datetime.now(timezone.utc)

    if auth_session.is_revoked:
        reason = auth_session.revocation_reason or "unknown"
        raise SessionRevokedError(f"Session has been revoked ({reason}).")

    created_at = auth_session.created_at
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)

    expires_at = auth_session.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    # Invariant 1: Mandatory absolute 7-day ceiling from created_at
    absolute_ceiling = created_at + timedelta(days=7)
    if now >= absolute_ceiling:
        auth_session.is_revoked = True
        auth_session.revoked_at = now
        auth_session.revocation_reason = "session_expired_absolute_ceiling"
        session.flush()
        raise SessionExpiredError("Session has expired (maximum 7-day duration reached).")

    # Invariant 2: Inactivity sliding window (24 hours)
    if now >= expires_at:
        auth_session.is_revoked = True
        auth_session.revoked_at = now
        auth_session.revocation_reason = "idle_timeout"
        session.flush()
        raise SessionExpiredError("Session has expired due to inactivity (24h idle timeout).")

    # Slide idle inactivity window forward, bounded by absolute ceiling
    new_sliding_expiry = min(now + timedelta(hours=24), absolute_ceiling)
    auth_session.expires_at = new_sliding_expiry

    user = session.execute(select(User).where(User.id == auth_session.user_id)).scalar_one_or_none()
    if not user:
        raise InvalidSessionError("Associated user account does not exist.")

    if user.account_status == "suspended":
        raise AccountSuspendedError("Account has been suspended.")
    if user.account_status == "deactivated":
        raise AccountDeactivatedError("Account has been deactivated.")

    session.flush()
    return user, auth_session


def rotate_session(
    session: Session,
    old_token: str,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
) -> Tuple[AuthSession, str]:
    """Rotates session token on privilege elevation, revoking old session and issuing new token."""
    user, old_session = validate_session(session, old_token)

    now = datetime.now(timezone.utc)
    old_session.is_revoked = True
    old_session.revoked_at = now
    old_session.revocation_reason = "session_rotation"

    raw_token = secrets.token_urlsafe(32)
    token_hash = hash_token(raw_token)
    new_ip = ip_address or old_session.ip_address
    new_ua = user_agent or old_session.user_agent

    new_session = AuthSession(
        id=uuid.uuid4(),
        user_id=user.id,
        session_token_hash=token_hash,
        ip_address=new_ip,
        user_agent=new_ua,
        expires_at=now + timedelta(hours=24),
        is_revoked=False,
        revoked_at=None,
        revocation_reason=None,
        created_at=now,
    )
    session.add(new_session)
    session.flush()

    return new_session, raw_token


def logout_session(session: Session, token: str, reason: str = "user_logout") -> bool:
    """Invalidates active session on user logout."""
    if not token:
        return False
    token_hash = hash_token(token.strip())
    auth_session = session.execute(
        select(AuthSession).where(AuthSession.session_token_hash == token_hash)
    ).scalar_one_or_none()

    if auth_session and not auth_session.is_revoked:
        now = datetime.now(timezone.utc)
        auth_session.is_revoked = True
        auth_session.revoked_at = now
        auth_session.revocation_reason = reason

        sec_event = SecurityEvent(
            id=uuid.uuid4(),
            user_id=auth_session.user_id,
            event_type="logout_successful",
            ip_address=auth_session.ip_address,
            user_agent=auth_session.user_agent,
            details=f"Session revoked: reason={reason}",
            occurred_at=now,
        )
        session.add(sec_event)
        session.flush()
        return True
    return False


def revoke_all_user_sessions(
    session: Session,
    user_id: uuid.UUID,
    reason: str = "password_reset",
    except_token: Optional[str] = None,
) -> int:
    """Revokes all active sessions for a user (e.g. on password reset or account compromise)."""
    now = datetime.now(timezone.utc)
    query = select(AuthSession).where(
        AuthSession.user_id == user_id,
        AuthSession.is_revoked == False,
    )
    if except_token:
        except_hash = hash_token(except_token.strip())
        query = query.where(AuthSession.session_token_hash != except_hash)

    active_sessions = session.execute(query).scalars().all()
    count = 0
    for sess in active_sessions:
        sess.is_revoked = True
        sess.revoked_at = now
        sess.revocation_reason = reason
        count += 1

    session.flush()
    return count


def reset_password(
    session: Session,
    user_id: uuid.UUID,
    new_password: str,
    ip_address: str = "127.0.0.1",
    user_agent: Optional[str] = None,
) -> User:
    """Resets user password with OWASP Argon2id hash and globally revokes all user sessions."""
    user = session.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
    if not user:
        raise IdentityError("User not found.", status_code=404, code="USER_NOT_FOUND")

    now = datetime.now(timezone.utc)
    user.password_hash = hash_password(new_password)
    user.updated_at = now

    # Global session revocation
    revoke_all_user_sessions(session, user_id=user.id, reason="password_reset")

    sec_event = SecurityEvent(
        id=uuid.uuid4(),
        user_id=user.id,
        event_type="password_reset_completed",
        ip_address=ip_address,
        user_agent=user_agent,
        occurred_at=now,
    )
    session.add(sec_event)
    session.flush()
    return user


def extract_session_token(
    cookie_header: Optional[str] = None,
    auth_header: Optional[str] = None,
    cookies: Optional[dict[str, str]] = None,
) -> Optional[str]:
    """Extracts session token supporting 'psychhub_session' cookie and 'Authorization: Bearer'."""
    # 1. Direct cookie dict lookup
    if cookies and "psychhub_session" in cookies:
        token = cookies["psychhub_session"]
        if token:
            return token.strip()

    # 2. Raw Cookie header parsing
    if cookie_header:
        for cookie_part in cookie_header.split(";"):
            part = cookie_part.strip()
            if part.startswith("psychhub_session="):
                val = part.split("=", 1)[1].strip()
                if val:
                    return val

    # 3. Authorization Bearer header parsing
    if auth_header:
        stripped = auth_header.strip()
        if stripped.lower().startswith("bearer "):
            val = stripped[7:].strip()
            if val:
                return val

    return None
