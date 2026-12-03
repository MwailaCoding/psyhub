"""Centralized Therapist Subscription Eligibility & Access Control Guards (Wave 2 Batch B).

Authoritative rule:
A therapist is commercially eligible iff:
1. They hold an active account (`User.account_status == 'active'`).
2. They hold a valid, non-expired clinical authorization (`ProfessionalAuthorization`).
3. They hold a subscription satisfying:
   - `status == 'active'`
   - `current_period_start <= now < current_period_end`

All commercial routes, public directory/catalogue queries, and direct service-layer
calls must validate eligibility through this centralized module to prevent
duplicate logic, boundary inconsistencies, or bypasses.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional, Tuple
from uuid import UUID

from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from backend.app.core.exceptions import DomainException, ResourceNotFoundError
from psychhub_db.models.identity import User
from psychhub_db.models.payments import ProfessionalSubscription
from psychhub_db.models.professionals import (
    ProfessionalAuthorization,
    ProfessionalProfile,
)

SUBSCRIPTION_REQUIRED_CODE = "SUBSCRIPTION_REQUIRED"
SUBSCRIPTION_EXPIRED_CODE = "SUBSCRIPTION_EXPIRED"

ANNUAL_SUBSCRIPTION_PLAN_CODE = "therapist_annual_kes"
ANNUAL_SUBSCRIPTION_DAYS = 365


def _ensure_utc(dt: Optional[datetime]) -> datetime:
    """Normalizes naive or offset-aware datetimes to UTC. If None, returns current UTC time."""
    if dt is None:
        return datetime.now(timezone.utc)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


to_utc = _ensure_utc


def is_subscription_eligible(
    sub: Optional[ProfessionalSubscription],
    now: Optional[datetime] = None,
) -> bool:
    """Returns True iff `sub` is active and `start <= now < end`."""
    if sub is None or sub.status != "active":
        return False
    if sub.current_period_start is None or sub.current_period_end is None:
        return False
    check_now = _ensure_utc(now or datetime.now(timezone.utc))
    period_start = _ensure_utc(sub.current_period_start)
    period_end = _ensure_utc(sub.current_period_end)
    return period_start <= check_now < period_end


def active_subscription_exists_clause(
    profile_id_col: Any,
    now: Optional[datetime] = None,
) -> Any:
    """Returns a SQLAlchemy EXISTS predicate enforcing an active, unexpired subscription.

    Safe for listing/directory/catalogue joins: avoids duplicate-row multiplication
    when historical (`expired`/`cancelled`) or `pending` rows coexist.
    """
    check_now = _ensure_utc(now or datetime.now(timezone.utc))
    return exists(
        select(ProfessionalSubscription.id).where(
            ProfessionalSubscription.professional_profile_id == profile_id_col,
            ProfessionalSubscription.status == "active",
            ProfessionalSubscription.current_period_start <= check_now,
            ProfessionalSubscription.current_period_end > check_now,
        )
    )


def get_eligible_subscription(
    db: Session,
    professional_profile_id: UUID,
    *,
    now: Optional[datetime] = None,
    for_update: bool = False,
    for_share: bool = False,
) -> Optional[ProfessionalSubscription]:
    """Deterministically retrieves an active, currently valid subscription if one exists."""
    check_now = _ensure_utc(now or datetime.now(timezone.utc))
    stmt = (
        select(ProfessionalSubscription)
        .where(
            ProfessionalSubscription.professional_profile_id == professional_profile_id,
            ProfessionalSubscription.status == "active",
            ProfessionalSubscription.current_period_start <= check_now,
            ProfessionalSubscription.current_period_end > check_now,
        )
        .order_by(
            ProfessionalSubscription.current_period_end.desc(),
            ProfessionalSubscription.created_at.desc(),
        )
    )
    if for_update:
        stmt = stmt.with_for_update()
    elif for_share:
        stmt = stmt.with_for_update(read=True)

    return db.execute(stmt).scalars().first()


def require_active_therapist_subscription(
    db: Session,
    professional_profile_id: UUID,
    *,
    now: Optional[datetime] = None,
    for_update: bool = False,
    for_share: bool = False,
    action_description: str = "perform this commercial action",
) -> ProfessionalSubscription:
    """Enforces that the therapist holds an active, unexpired annual subscription.

    Raises 403 `SUBSCRIPTION_EXPIRED` if the latest subscription is expired or
    past its boundary end date, or 403 `SUBSCRIPTION_REQUIRED` for missing,
    pending, cancelled, past_due, future-dated, or invalid statuses.
    """
    check_now = _ensure_utc(now or datetime.now(timezone.utc))
    active_sub = get_eligible_subscription(
        db,
        professional_profile_id,
        now=check_now,
        for_update=for_update,
        for_share=for_share,
    )
    if active_sub is not None:
        return active_sub

    # Inspect latest subscription row deterministically to return exact reason
    latest_stmt = (
        select(ProfessionalSubscription)
        .where(ProfessionalSubscription.professional_profile_id == professional_profile_id)
        .order_by(
            ProfessionalSubscription.current_period_end.desc(),
            ProfessionalSubscription.created_at.desc(),
        )
    )
    if for_update:
        latest_stmt = latest_stmt.with_for_update()
    elif for_share:
        latest_stmt = latest_stmt.with_for_update(read=True)

    latest = db.execute(latest_stmt).scalars().first()
    if latest is not None and (
        latest.status == "expired"
        or (latest.status == "active" and _ensure_utc(latest.current_period_end) <= check_now)
    ):
        raise DomainException(
            status_code=403,
            code=SUBSCRIPTION_EXPIRED_CODE,
            message=(
                f"Therapist annual subscription has expired. "
                f"An active, unexpired subscription is required to {action_description}."
            ),
        )

    raise DomainException(
        status_code=403,
        code=SUBSCRIPTION_REQUIRED_CODE,
        message=(
            f"An active, unexpired annual therapist subscription is required to {action_description}."
        ),
    )


def has_valid_authorization(
    auth: Optional[ProfessionalAuthorization],
    *,
    now: Optional[datetime] = None,
    accept_active_alias: bool = False,
) -> bool:
    """Checks clinical authorization validity without duplicating status logic."""
    if auth is None:
        return False
    allowed_statuses = ("authorized", "active") if accept_active_alias else ("authorized",)
    if auth.authorization_status not in allowed_statuses:
        return False
    if auth.expires_at is None:
        return accept_active_alias
    check_now = _ensure_utc(now or datetime.now(timezone.utc))
    return _ensure_utc(auth.expires_at) > check_now


def require_eligible_therapist(
    db: Session,
    *,
    user_id: Optional[UUID] = None,
    professional_profile_id: Optional[UUID] = None,
    now: Optional[datetime] = None,
    require_published: bool = False,
    accept_active_auth_alias: bool = False,
    for_update: bool = False,
    for_share: bool = False,
    action_description: str = "perform this commercial action",
) -> Tuple[ProfessionalProfile, ProfessionalAuthorization, ProfessionalSubscription]:
    """Centralized full therapist commercial eligibility check:
    active user account + valid clinical authorization + active unexpired subscription.
    """
    if user_id is None and professional_profile_id is None:
        raise ValueError("Either user_id or professional_profile_id must be provided.")

    if professional_profile_id is not None:
        profile = db.get(ProfessionalProfile, professional_profile_id)
    else:
        profile = db.execute(
            select(ProfessionalProfile).where(ProfessionalProfile.user_id == user_id)
        ).scalar_one_or_none()

    if not profile:
        raise ResourceNotFoundError(
            "ProfessionalProfile",
            str(professional_profile_id or user_id),
        )

    user = db.get(User, profile.user_id)
    if not user or user.account_status != "active":
        raise DomainException(
            status_code=403,
            code="ACCOUNT_NOT_ACTIVE",
            message="Practitioner account must be active.",
        )

    check_now = _ensure_utc(now or datetime.now(timezone.utc))
    auth = db.execute(
        select(ProfessionalAuthorization).where(
            ProfessionalAuthorization.professional_profile_id == profile.id
        )
    ).scalar_one_or_none()
    if not has_valid_authorization(auth, now=check_now, accept_active_alias=accept_active_auth_alias):
        raise DomainException(
            status_code=403,
            code="AUTHORIZATION_REQUIRED",
            message=f"Active clinical authorization is required to {action_description}.",
        )

    sub = require_active_therapist_subscription(
        db,
        profile.id,
        now=check_now,
        for_update=for_update,
        for_share=for_share,
        action_description=action_description,
    )

    if require_published and not profile.is_published:
        raise DomainException(
            status_code=403,
            code="PROFILE_NOT_PUBLISHED",
            message=f"Practitioner profile must be published to {action_description}.",
        )

    return profile, auth, sub
