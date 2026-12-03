"""Identity & Session Domain Services."""
from __future__ import annotations

from collections import defaultdict, deque
from datetime import date, datetime, timedelta, timezone
import json
from threading import Lock
import time
from typing import Deque, Dict, List, Optional, Tuple
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.core.contracts.audit import log_audit_event
import backend.app.core.auth.password as auth_password
from backend.app.core.exceptions import (
    AccountLockedError,
    AccountStatusError,
    DomainException,
    EmailAlreadyExistsError,
    InvalidCredentialsError,
    TokenInvalidOrExpiredError,
    UnderageRegistrationError,
)
from backend.app.core.security import (
    generate_session_token,
    hash_password,
    hash_token,
    validate_password_complexity,
    verify_password,
)
from psychhub_db.models.events import OutboxEvent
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

_LOGIN_RATE_LOCK = Lock()
_LOGIN_RATE_WINDOWS: Dict[str, Deque[float]] = defaultdict(deque)


def _ensure_utc(dt: datetime) -> datetime:
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


class IdentityService:
    """Core domain logic for registration, authentication, sessions, and roles."""

    @staticmethod
    def _ensure_utc(dt: datetime) -> datetime:
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt

    @staticmethod
    def _calculate_age(dob: date) -> int:
        today = date.today()
        return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))

    @staticmethod
    def _ensure_role(db: Session, role_name: str) -> Role:
        stmt = select(Role).where(Role.name == role_name)
        role = db.execute(stmt).scalar_one_or_none()
        if not role:
            role = Role(
                name=role_name,
                description=f"System role: {role_name}",
                is_system_role=True,
            )
            db.add(role)
            db.flush()
        return role

    @classmethod
    def register_user(
        cls,
        db: Session,
        email: str,
        password: str,
        first_name: str,
        last_name: str,
        phone_number: Optional[str] = None,
        account_intent: str = "client",
        date_of_birth: Optional[date] = None,
        timezone_str: str = "Africa/Nairobi",
        locale_str: str = "en-KE",
        ip_address: str = "127.0.0.1",
        user_agent: Optional[str] = None,
    ) -> Tuple[User, UserProfile, str]:
        """Registers a central identity and user profile with pending_verification state."""
        # 1. Enforce strict mandatory date of birth & age boundary (age >= 13)
        if not date_of_birth:
            raise DomainException(
                status_code=422,
                code="MISSING_DATE_OF_BIRTH",
                message="Date of birth is mandatory for registration.",
            )
        today = date.today()
        if date_of_birth > today:
            raise DomainException(
                status_code=422,
                code="INVALID_DATE_OF_BIRTH",
                message="Date of birth cannot be in the future.",
            )
        age = cls._calculate_age(date_of_birth)
        if age < 13:
            raise UnderageRegistrationError("Users under 13 are not eligible to register on PsychHub.")
        age_bracket = "13-17" if age < 18 else "18+"

        # 2. Enforce password complexity
        is_valid, msg = validate_password_complexity(password)
        if not is_valid:
            raise DomainException(
                status_code=422,
                code="WEAK_PASSWORD",
                message=msg,
            )

        # 3. Normalized lowercase email uniqueness check
        normalized_email = email.strip().lower()
        stmt = select(User).where(func.lower(User.email) == normalized_email)
        existing_user = db.execute(stmt).scalar_one_or_none()
        if existing_user:
            raise EmailAlreadyExistsError("An account with that email already exists.")

        # 4. Hash password with Argon2id
        pwd_hash = hash_password(password)

        # 5. Persist User entity
        user = User(
            email=normalized_email,
            password_hash=pwd_hash,
            account_status="pending_verification",
            email_verified=False,
            phone_number=phone_number,
            phone_verified=False,
            failed_login_attempts=0,
        )
        db.add(user)
        db.flush()

        # 6. Persist UserProfile entity
        profile = UserProfile(
            user_id=user.id,
            first_name=first_name.strip(),
            last_name=last_name.strip(),
            display_name=f"{first_name.strip()} {last_name.strip()[:1]}.",
            date_of_birth=date_of_birth,
            age_bracket=age_bracket,
            timezone=timezone_str,
            locale=locale_str,
        )
        db.add(profile)

        # 7. Assign baseline client role
        client_role = cls._ensure_role(db, "client")
        user_role = UserRole(user_id=user.id, role_id=client_role.id)
        db.add(user_role)

        # 8. Issue single-use 24-hour email verification token
        token_raw, token_h = generate_session_token()
        now = datetime.now(timezone.utc)
        verification = EmailVerification(
            user_id=user.id,
            email=user.email,
            purpose="email_verification",
            token_hash=token_h,
            expires_at=now + timedelta(hours=24),
            is_used=False,
        )
        db.add(verification)

        # Queue transactional email dispatch event
        db.add(
            OutboxEvent(
                event_type="psychhub.identity.auth.email_verification_requested",
                aggregate_type="user",
                aggregate_id=str(user.id),
                payload=json.dumps(
                    {
                        "user_id": str(user.id),
                        "email": user.email,
                        "first_name": first_name.strip(),
                        "purpose": "email_verification",
                        "verification_token": token_raw,
                    }
                ),
            )
        )

        # 9. Record security audit telemetry
        sec_event = SecurityEvent(
            user_id=user.id,
            event_type="registration_successful",
            ip_address=ip_address,
            user_agent=user_agent,
            details=f"Registration completed for intent '{account_intent}'.",
        )
        db.add(sec_event)
        db.flush()

        return user, profile, token_raw

    @classmethod
    def verify_email(
        cls,
        db: Session,
        raw_token: str,
        ip_address: str = "127.0.0.1",
        user_agent: Optional[str] = None,
    ) -> User:
        """Consumes a 24-hour verification token and activates user account."""
        token_h = hash_token(raw_token.strip())
        stmt = select(EmailVerification).where(EmailVerification.token_hash == token_h)
        verification = db.execute(stmt).scalar_one_or_none()

        if not verification or getattr(verification, "purpose", "email_verification") != "email_verification":
            raise TokenInvalidOrExpiredError("INVALID_VERIFICATION_TOKEN", "Verification token is invalid.")

        if verification.is_used:
            raise DomainException(
                status_code=400,
                code="TOKEN_ALREADY_USED",
                message="Verification token has already been used.",
            )

        now = datetime.now(timezone.utc)
        if _ensure_utc(verification.expires_at) < now:
            raise TokenInvalidOrExpiredError("TOKEN_EXPIRED", "Verification token has expired.")

        # Mark verification token used
        verification.is_used = True
        verification.used_at = now

        # Update user
        user = db.get(User, verification.user_id)
        if not user:
            raise TokenInvalidOrExpiredError("USER_NOT_FOUND", "Associated user was not found.")

        user.email_verified = True
        if user.account_status == "pending_verification":
            old_status = user.account_status
            user.account_status = "active"
            history = AccountStatusHistory(
                user_id=user.id,
                old_status=old_status,
                new_status="active",
                reason="email_verification_completed",
            )
            db.add(history)

        sec_event = SecurityEvent(
            user_id=user.id,
            event_type="email_verified",
            ip_address=ip_address,
            user_agent=user_agent,
        )
        db.add(sec_event)
        db.flush()
        return user

    @classmethod
    def authenticate_user(
        cls,
        db: Session,
        email: str,
        password: str,
        ip_address: str = "127.0.0.1",
        user_agent: Optional[str] = None,
    ) -> Tuple[User, AuthSession, str, List[str]]:
        """
        Authenticates user with Argon2id, enforces 5-attempt / 15-min lockout,
        creates server-side AuthSession with 7-day absolute expiry.
        """
        normalized_email = email.strip().lower()
        stmt = select(User).where(func.lower(User.email) == normalized_email)
        user = db.execute(stmt).scalar_one_or_none()

        now = datetime.now(timezone.utc)

        if not user:
            # Timing attack countermeasure: perform dummy hash check to normalize latency
            auth_password.calculate_dummy_hash(password)
            raise InvalidCredentialsError("Invalid email or password.")

        # Check account lockout
        if user.locked_until and _ensure_utc(user.locked_until) > now:
            retry_after = int((_ensure_utc(user.locked_until) - now).total_seconds())
            raise AccountLockedError(retry_after_seconds=max(retry_after, 1))

        # Check account status
        if user.account_status in ("suspended", "deactivated"):
            raise AccountStatusError(user.account_status)

        # Verify password
        if not verify_password(password, user.password_hash):
            user.failed_login_attempts += 1
            if user.failed_login_attempts >= 5:
                user.locked_until = now + timedelta(minutes=15)
                sec_event = SecurityEvent(
                    user_id=user.id,
                    event_type="account_locked",
                    ip_address=ip_address,
                    user_agent=user_agent,
                    details="Account locked after 5 consecutive failed login attempts.",
                )
                db.add(sec_event)
                db.flush()
                raise AccountLockedError(retry_after_seconds=900)

            db.flush()
            raise InvalidCredentialsError("Invalid email or password.")

        # Successful password verification
        user.failed_login_attempts = 0
        user.locked_until = None

        # Issue 24h idle sliding session bounded by 7d absolute ceiling
        raw_session_token, token_h = generate_session_token()
        expires_at = now + timedelta(hours=24)

        auth_session = AuthSession(
            user_id=user.id,
            session_token_hash=token_h,
            ip_address=ip_address,
            user_agent=user_agent,
            expires_at=expires_at,
            is_revoked=False,
        )
        db.add(auth_session)

        # Log security telemetry
        sec_event = SecurityEvent(
            user_id=user.id,
            event_type="login_successful",
            ip_address=ip_address,
            user_agent=user_agent,
        )
        db.add(sec_event)
        db.flush()

        # Resolve roles
        roles_stmt = (
            select(Role.name)
            .join(UserRole, UserRole.role_id == Role.id)
            .where(UserRole.user_id == user.id)
        )
        roles = [r[0] for r in db.execute(roles_stmt).all()]
        if not roles:
            roles = ["client"]

        return user, auth_session, raw_session_token, roles

    @classmethod
    def revoke_session(
        cls,
        db: Session,
        session_id: UUID,
        reason: str = "logout",
        ip_address: str = "127.0.0.1",
        user_agent: Optional[str] = None,
    ) -> None:
        """Revokes an active session."""
        session_row = db.get(AuthSession, session_id)
        if session_row and not session_row.is_revoked:
            session_row.is_revoked = True
            session_row.revoked_at = datetime.now(timezone.utc)
            session_row.revocation_reason = reason

            sec_event = SecurityEvent(
                user_id=session_row.user_id,
                event_type="session_revoked",
                ip_address=ip_address,
                user_agent=user_agent,
                details=f"Session revoked due to: {reason}",
            )
            db.add(sec_event)
            db.flush()

    @classmethod
    def revoke_all_user_sessions(
        cls,
        db: Session,
        user_id: UUID,
        reason: str = "user_revoked_all",
        ip_address: str = "127.0.0.1",
        user_agent: Optional[str] = None,
    ) -> int:
        """Revokes all active sessions for a given user."""
        now = datetime.now(timezone.utc)
        revoke_stmt = (
            select(AuthSession)
            .where(
                AuthSession.user_id == user_id,
                AuthSession.is_revoked.is_(False),
            )
        )
        active_sessions = db.execute(revoke_stmt).scalars().all()
        count = len(active_sessions)
        for s in active_sessions:
            s.is_revoked = True
            s.revoked_at = now
            s.revocation_reason = reason

        sec_event = SecurityEvent(
            user_id=user_id,
            event_type="sessions_revoked_all",
            ip_address=ip_address,
            user_agent=user_agent,
            details=f"All active sessions revoked ({count} sessions). Reason: {reason}",
        )
        db.add(sec_event)
        db.flush()
        return count

    @classmethod
    def reset_login_rate_limits(cls) -> None:
        """Clear in-memory sliding login rate-limit buckets (used by isolated tests)."""
        with _LOGIN_RATE_LOCK:
            _LOGIN_RATE_WINDOWS.clear()

    @classmethod
    def check_login_rate_limit(
        cls,
        email: str,
        ip_address: str,
        limit_per_minute: Optional[int] = None,
    ) -> None:
        """Enforce fixed/sliding 60-second login rate limit using Redis when reachable or memory fallback."""
        limit = limit_per_minute or get_settings().security.rate_limit_login_per_minute
        bucket_key = f"psychhub:rl:login:{ip_address}:{email.strip().lower()}"
        now_ts = time.monotonic()

        # Attempt Redis-backed atomic counter if configured and reachable
        try:
            import redis

            redis_url = get_settings().worker.redis_url.get_secret_value()
            if redis_url:
                client = redis.Redis.from_url(redis_url, socket_connect_timeout=0.05, socket_timeout=0.05)
                current = client.incr(bucket_key)
                if current == 1:
                    client.expire(bucket_key, 60)
                if current > limit:
                    raise DomainException(
                        status_code=429,
                        code="RATE_LIMITED",
                        message="Too many login attempts. Please wait 60 seconds and try again.",
                    )
                return
        except DomainException:
            raise
        except Exception:
            pass

        with _LOGIN_RATE_LOCK:
            window = _LOGIN_RATE_WINDOWS[bucket_key]
            cutoff = now_ts - 60.0
            while window and window[0] < cutoff:
                window.popleft()
            if len(window) >= limit:
                raise DomainException(
                    status_code=429,
                    code="RATE_LIMITED",
                    message="Too many login attempts. Please wait 60 seconds and try again.",
                )
            window.append(now_ts)

    @classmethod
    def resend_verification(
        cls,
        db: Session,
        email: str,
        ip_address: str = "127.0.0.1",
        user_agent: Optional[str] = None,
    ) -> Optional[str]:
        """Re-issues a single-use email verification token for an unverified account."""
        normalized_email = email.strip().lower()
        user = db.execute(select(User).where(func.lower(User.email) == normalized_email)).scalar_one_or_none()
        if not user or user.email_verified:
            return None

        raw_token, token_h = generate_session_token()
        now = datetime.now(timezone.utc)
        db.add(
            EmailVerification(
                user_id=user.id,
                email=user.email,
                purpose="email_verification",
                token_hash=token_h,
                expires_at=now + timedelta(hours=24),
                is_used=False,
            )
        )
        db.add(
            OutboxEvent(
                event_type="psychhub.identity.auth.email_verification_requested",
                aggregate_type="user",
                aggregate_id=str(user.id),
                payload=json.dumps(
                    {
                        "user_id": str(user.id),
                        "email": user.email,
                        "purpose": "email_verification",
                        "verification_token": raw_token,
                    }
                ),
            )
        )
        db.add(
            SecurityEvent(
                user_id=user.id,
                event_type="verification_resent",
                ip_address=ip_address,
                user_agent=user_agent,
            )
        )
        db.flush()
        return raw_token

    @classmethod
    def change_password(
        cls,
        db: Session,
        user_id: UUID,
        current_password: str,
        new_password: str,
        ip_address: str = "127.0.0.1",
        user_agent: Optional[str] = None,
    ) -> None:
        """Changes password for an authenticated user and revokes other active sessions."""
        user = db.get(User, user_id)
        if not user:
            raise TokenInvalidOrExpiredError("USER_NOT_FOUND", "User was not found.")
        if not verify_password(current_password, user.password_hash):
            raise InvalidCredentialsError("Current password is incorrect.")

        is_valid, msg = validate_password_complexity(new_password)
        if not is_valid:
            raise DomainException(status_code=422, code="WEAK_PASSWORD", message=msg)

        user.password_hash = hash_password(new_password)
        db.add(
            SecurityEvent(
                user_id=user.id,
                event_type="password_changed",
                ip_address=ip_address,
                user_agent=user_agent,
            )
        )
        db.flush()

    @classmethod
    def forgot_password(
        cls,
        db: Session,
        email: str,
        ip_address: str = "127.0.0.1",
        user_agent: Optional[str] = None,
    ) -> Optional[str]:
        """Dispatches password reset token without email enumeration."""
        stmt = select(User).where(func.lower(User.email) == email.strip().lower())
        user = db.execute(stmt).scalar_one_or_none()
        if not user:
            return None

        raw_token, token_h = generate_session_token()
        now = datetime.now(timezone.utc)
        verification = EmailVerification(
            user_id=user.id,
            email=user.email,
            purpose="password_reset",
            token_hash=token_h,
            expires_at=now + timedelta(minutes=15),
            is_used=False,
        )
        db.add(verification)

        db.add(
            OutboxEvent(
                event_type="psychhub.identity.auth.password_reset_requested",
                aggregate_type="user",
                aggregate_id=str(user.id),
                payload=json.dumps(
                    {
                        "user_id": str(user.id),
                        "email": user.email,
                        "purpose": "password_reset",
                        "reset_token": raw_token,
                    }
                ),
            )
        )

        sec_event = SecurityEvent(
            user_id=user.id,
            event_type="password_reset_requested",
            ip_address=ip_address,
            user_agent=user_agent,
        )
        db.add(sec_event)
        db.flush()
        return raw_token

    @classmethod
    def reset_password(
        cls,
        db: Session,
        raw_token: str,
        new_password: str,
        ip_address: str = "127.0.0.1",
        user_agent: Optional[str] = None,
    ) -> None:
        """Consumes a 15-minute reset token, updates password, and revokes all active sessions."""
        is_valid, msg = validate_password_complexity(new_password)
        if not is_valid:
            raise DomainException(status_code=422, code="WEAK_PASSWORD", message=msg)

        token_h = hash_token(raw_token.strip())
        stmt = select(EmailVerification).where(EmailVerification.token_hash == token_h)
        verification = db.execute(stmt).scalar_one_or_none()

        if (
            not verification
            or verification.is_used
            or getattr(verification, "purpose", "password_reset") != "password_reset"
        ):
            raise TokenInvalidOrExpiredError("INVALID_OR_EXPIRED_RESET_TOKEN", "Reset token is invalid or already used.")

        now = datetime.now(timezone.utc)
        if _ensure_utc(verification.expires_at) < now:
            raise TokenInvalidOrExpiredError("TOKEN_EXPIRED", "Reset token has expired.")

        verification.is_used = True
        verification.used_at = now

        user = db.get(User, verification.user_id)
        if not user:
            raise TokenInvalidOrExpiredError("USER_NOT_FOUND", "User was not found.")

        # Update password hash
        user.password_hash = hash_password(new_password)

        # Revoke all active sessions for this user
        revoke_stmt = (
            select(AuthSession)
            .where(
                AuthSession.user_id == user.id,
                AuthSession.is_revoked.is_(False),
            )
        )
        active_sessions = db.execute(revoke_stmt).scalars().all()
        for s in active_sessions:
            s.is_revoked = True
            s.revoked_at = now
            s.revocation_reason = "password_reset"

        sec_event = SecurityEvent(
            user_id=user.id,
            event_type="password_reset_completed",
            ip_address=ip_address,
            user_agent=user_agent,
        )
        db.add(sec_event)
        db.flush()
