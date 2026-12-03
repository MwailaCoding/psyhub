"""Therapist Subscription Lifecycle Domain Service (Wave 2 Batch D).

Enforces:
- Single approved active plan: `therapist_annual_kes` (KES 2,000.00/year, 365 days).
- Strict owner resolution (caller must own the target ProfessionalProfile).
- Zero unverified/free subscription activation: activation requires a verified,
  completed Payment and settled PaymentAllocation matching the obligation & plan.
- Non-shortening renewal: renewing while active extends `current_period_end`
  by 365 days from max(current_period_end, now).
- Deterministic state transitions & boundary expiry (`current_period_end <= now` -> `expired`).
- Immutable audit trail in `subscription_events` (+ `audit_events` best-effort).
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.core.auth.dependencies import AuthenticatedPrincipal
from backend.app.core.exceptions import (
    AuthorizationError,
    ConflictError,
    DomainException,
    NotFoundError,
    ValidationError,
)
from backend.app.modules.payments.enums import ObligationStatus, PaymentStatus, RefundStatus
from backend.app.modules.professionals.eligibility import (
    ANNUAL_SUBSCRIPTION_DAYS,
    ANNUAL_SUBSCRIPTION_PLAN_CODE,
    get_eligible_subscription,
    is_subscription_eligible,
    to_utc,
)
from psychhub_db.models.audit import AuditEvent
from psychhub_db.models.identity import User
from psychhub_db.models.payments import (
    FinancialObligation,
    Payment,
    PaymentAllocation,
    ProfessionalSubscription,
    Refund,
    SubscriptionEvent,
    SubscriptionPlan,
)
from psychhub_db.models.professionals import ProfessionalProfile

logger = logging.getLogger(__name__)

APPROVED_PLAN_PRICE = Decimal("2000.00")
APPROVED_PLAN_CURRENCY = "KES"


class SubscriptionLifecycleService:
    """Authoritative domain service managing therapist annual subscriptions."""

    def _validate_approved_plan(self, plan: SubscriptionPlan) -> None:
        """Enforce locked PH-WAVE2-DEC-001 annual KES commercial policy."""
        if not plan.is_active:
            raise ValidationError(
                f"Subscription plan '{plan.plan_code}' is inactive and cannot be purchased."
            )
        if (
            plan.plan_code != ANNUAL_SUBSCRIPTION_PLAN_CODE
            or plan.billing_interval != "annual"
            or plan.currency.upper() != APPROVED_PLAN_CURRENCY
            or plan.price != APPROVED_PLAN_PRICE
        ):
            raise ValidationError(
                f"Subscription plan '{plan.plan_code}' does not match approved annual KES commercial policy."
            )

    def list_active_plans(self, db: Session) -> List[SubscriptionPlan]:
        """List active subscription plans; ensures `therapist_annual_kes` exists."""
        plans = list(
            db.scalars(
                select(SubscriptionPlan)
                .where(
                    SubscriptionPlan.is_active == True,  # noqa: E712
                    SubscriptionPlan.plan_code == ANNUAL_SUBSCRIPTION_PLAN_CODE,
                    SubscriptionPlan.billing_interval == "annual",
                    SubscriptionPlan.currency == APPROVED_PLAN_CURRENCY,
                    SubscriptionPlan.price == APPROVED_PLAN_PRICE,
                )
                .order_by(SubscriptionPlan.price.asc())
            ).all()
        )
        if not plans:
            existing = db.execute(
                select(SubscriptionPlan).where(
                    SubscriptionPlan.plan_code == ANNUAL_SUBSCRIPTION_PLAN_CODE
                )
            ).scalar_one_or_none()
            if existing is None:
                plan = SubscriptionPlan(
                    id=uuid4(),
                    plan_code=ANNUAL_SUBSCRIPTION_PLAN_CODE,
                    name="Annual Therapist Subscription",
                    description=(
                        "Annual platform access, directory listing, booking enablement, "
                        "and programme publishing (365 days)."
                    ),
                    billing_interval="annual",
                    price=APPROVED_PLAN_PRICE,
                    currency=APPROVED_PLAN_CURRENCY,
                    features=(
                        "Annual platform access, directory listing, booking enablement, "
                        "and programme publishing (365 days)."
                    ),
                    is_active=True,
                )
                db.add(plan)
                db.commit()
                plans = [plan]
        return plans

    def resolve_active_plan(self, db: Session, plan_code: str) -> SubscriptionPlan:
        """Resolve an active, approved subscription plan by code."""
        plan = db.execute(
            select(SubscriptionPlan).where(SubscriptionPlan.plan_code == plan_code)
        ).scalar_one_or_none()
        if not plan:
            raise NotFoundError(f"Subscription plan '{plan_code}' not found.")
        self._validate_approved_plan(plan)
        return plan

    def _record_event(
        self,
        db: Session,
        *,
        subscription: ProfessionalSubscription,
        event_type: str,
        old_status: Optional[str],
        new_status: str,
        old_period_start: Optional[datetime] = None,
        old_period_end: Optional[datetime] = None,
        payment_allocation_id: Optional[UUID] = None,
        actor_user_id: Optional[UUID] = None,
        actor_role: str = "system",
        reason: Optional[str] = None,
        occurred_at: Optional[datetime] = None,
    ) -> SubscriptionEvent:
        """Persist an immutable SubscriptionEvent row and AuditEvent."""
        now_utc = to_utc(occurred_at) or datetime.now(timezone.utc)
        verified_actor_id: Optional[UUID] = None
        if actor_user_id is not None:
            with db.no_autoflush:
                if db.get(User, actor_user_id) is not None:
                    verified_actor_id = actor_user_id

        ev = SubscriptionEvent(
            id=uuid4(),
            subscription_id=subscription.id,
            professional_profile_id=subscription.professional_profile_id,
            event_type=event_type,
            old_status=old_status,
            new_status=new_status,
            old_period_start=old_period_start,
            old_period_end=old_period_end,
            new_period_start=subscription.current_period_start,
            new_period_end=subscription.current_period_end,
            payment_allocation_id=payment_allocation_id,
            actor_user_id=verified_actor_id,
            reason=reason,
            created_at=now_utc,
        )
        db.add(ev)

        audit = AuditEvent(
            id=uuid4(),
            event_type=f"subscription.{event_type}",
            actor_user_id=verified_actor_id,
            actor_role=actor_role,
            action=event_type,
            resource_type="professional_subscription",
            resource_id=str(subscription.id),
            outcome="success",
            correlation_id=uuid4(),
            ip_address="internal",
            metadata_json=json.dumps(
                {
                    "old_status": old_status,
                    "new_status": new_status,
                    "old_period_start": to_utc(old_period_start).isoformat()
                    if old_period_start
                    else None,
                    "old_period_end": to_utc(old_period_end).isoformat()
                    if old_period_end
                    else None,
                    "new_period_start": to_utc(subscription.current_period_start).isoformat()
                    if subscription.current_period_start
                    else None,
                    "new_period_end": to_utc(subscription.current_period_end).isoformat()
                    if subscription.current_period_end
                    else None,
                    "cancel_at_period_end": subscription.cancel_at_period_end,
                    "professional_profile_id": str(subscription.professional_profile_id),
                    "payment_allocation_id": str(payment_allocation_id)
                    if payment_allocation_id
                    else None,
                    "reason": reason,
                }
            ),
            created_at=now_utc,
        )
        db.add(audit)
        db.flush()
        return ev

    def expire_elapsed_subscriptions(
        self,
        db: Session,
        *,
        professional_profile_id: Optional[UUID] = None,
        now: Optional[datetime] = None,
        commit: bool = False,
        actor_user_id: Optional[UUID] = None,
    ) -> int:
        """Transition elapsed active/past_due subscriptions to `expired` with audit events."""
        now_utc = to_utc(now) or datetime.now(timezone.utc)
        stmt = select(ProfessionalSubscription).where(
            ProfessionalSubscription.status.in_(("active", "past_due")),
            ProfessionalSubscription.current_period_end <= now_utc,
        )
        if professional_profile_id is not None:
            stmt = stmt.where(
                ProfessionalSubscription.professional_profile_id == professional_profile_id
            )

        rows = list(
            db.execute(stmt.order_by(ProfessionalSubscription.id).with_for_update())
            .scalars()
            .all()
        )
        for sub in rows:
            old_status = sub.status
            old_start = sub.current_period_start
            old_end = sub.current_period_end
            sub.status = "expired"
            sub.updated_at = now_utc
            self._record_event(
                db,
                subscription=sub,
                event_type="expired",
                old_status=old_status,
                new_status="expired",
                old_period_start=old_start,
                old_period_end=old_end,
                payment_allocation_id=sub.payment_allocation_id,
                actor_user_id=actor_user_id,
                actor_role="system",
                reason="Subscription entitlement period elapsed.",
                occurred_at=now_utc,
            )
        if commit and rows:
            db.commit()
        return len(rows)

    def _ensure_no_future_dated_active(
        self,
        db: Session,
        profile_id: UUID,
        now_utc: datetime,
    ) -> None:
        """Fail closed cleanly if a future-dated active row exists (prevents uq_prof_sub_one_active 500)."""
        any_active = db.execute(
            select(ProfessionalSubscription)
            .where(
                ProfessionalSubscription.professional_profile_id == profile_id,
                ProfessionalSubscription.status == "active",
            )
            .order_by(
                ProfessionalSubscription.current_period_end.desc(),
                ProfessionalSubscription.created_at.desc(),
            )
            .with_for_update()
        ).scalars().first()
        if any_active and to_utc(any_active.current_period_start) > now_utc:
            raise ConflictError(
                f"Subscription '{any_active.id}' has a future-dated active period starting at "
                f"{to_utc(any_active.current_period_start).isoformat()}."
            )

    def initiate_subscription_checkout(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        plan_code: str = ANNUAL_SUBSCRIPTION_PLAN_CODE,
        *,
        commit: bool = True,
    ) -> Dict[str, Any]:
        """Create/reuse a pending subscription or renewal obligation priced strictly by the server."""
        prof_profile = db.execute(
            select(ProfessionalProfile)
            .where(ProfessionalProfile.user_id == principal.id)
            .with_for_update()
        ).scalar_one_or_none()
        if not prof_profile:
            raise NotFoundError(
                "Professional profile belonging to the authenticated user is required."
            )

        plan = self.resolve_active_plan(db, plan_code)
        now_utc = datetime.now(timezone.utc)
        self.expire_elapsed_subscriptions(
            db,
            professional_profile_id=prof_profile.id,
            now=now_utc,
            commit=False,
        )
        self._ensure_no_future_dated_active(db, prof_profile.id, now_utc)

        # If practitioner already has an unexpired active subscription, reuse it as renewal target
        active_sub = get_eligible_subscription(
            db, prof_profile.id, now=now_utc, for_update=True
        )
        if active_sub:
            target_sub = active_sub
        else:
            # Reuse an existing pending subscription for this plan if one already exists
            pending_sub = db.execute(
                select(ProfessionalSubscription)
                .where(
                    ProfessionalSubscription.professional_profile_id == prof_profile.id,
                    ProfessionalSubscription.plan_id == plan.id,
                    ProfessionalSubscription.status == "pending",
                )
                .order_by(ProfessionalSubscription.created_at.desc())
                .with_for_update()
            ).scalars().first()

            if pending_sub:
                if (
                    to_utc(pending_sub.current_period_end) <= now_utc
                    or to_utc(pending_sub.current_period_start) > now_utc
                ):
                    pending_sub.current_period_start = now_utc
                    pending_sub.current_period_end = now_utc + timedelta(
                        days=ANNUAL_SUBSCRIPTION_DAYS
                    )
                    pending_sub.updated_at = now_utc
                    db.flush()
                target_sub = pending_sub
            else:
                target_sub = ProfessionalSubscription(
                    id=uuid4(),
                    professional_profile_id=prof_profile.id,
                    plan_id=plan.id,
                    status="pending",
                    current_period_start=now_utc,
                    current_period_end=now_utc + timedelta(days=ANNUAL_SUBSCRIPTION_DAYS),
                    cancel_at_period_end=False,
                    cancelled_at=None,
                    created_at=now_utc,
                    updated_at=now_utc,
                )
                db.add(target_sub)
                db.flush()
                self._record_event(
                    db,
                    subscription=target_sub,
                    event_type="created_pending",
                    old_status=None,
                    new_status="pending",
                    actor_user_id=principal.id,
                    actor_role=principal.roles[0] if principal.roles else "professional",
                    reason=f"Initiated checkout for plan '{plan.plan_code}'.",
                    occurred_at=now_utc,
                )

        # Reuse an open unpaid obligation across (target_sub.id, prof_profile.id, pending sub IDs)
        open_target_ids = {target_sub.id, prof_profile.id}
        if not active_sub:
            pending_sub_ids = db.scalars(
                select(ProfessionalSubscription.id).where(
                    ProfessionalSubscription.professional_profile_id == prof_profile.id,
                    ProfessionalSubscription.status == "pending",
                )
            ).all()
            open_target_ids.update(pending_sub_ids)

        existing_ob = db.execute(
            select(FinancialObligation)
            .where(
                FinancialObligation.debtor_user_id == principal.id,
                FinancialObligation.target_type == "subscription",
                FinancialObligation.target_id.in_(tuple(open_target_ids)),
                FinancialObligation.status.in_(
                    (ObligationStatus.PENDING.value, ObligationStatus.PARTIALLY_PAID.value)
                ),
            )
            .order_by(FinancialObligation.created_at.desc())
            .with_for_update()
        ).scalars().first()

        if (
            existing_ob
            and existing_ob.amount_due == plan.price
            and existing_ob.currency.upper() == plan.currency.upper()
        ):
            obligation = existing_ob
        else:
            if existing_ob is not None:
                if (
                    existing_ob.amount_paid == Decimal("0.00")
                    and existing_ob.status == ObligationStatus.PENDING.value
                ):
                    existing_ob.status = ObligationStatus.CANCELLED.value
                    existing_ob.updated_at = now_utc
                    db.flush()
                else:
                    raise ConflictError(
                        "An incompatible partially paid subscription obligation already exists."
                    )
            obligation = FinancialObligation(
                id=uuid4(),
                debtor_user_id=principal.id,
                obligation_type="subscription_payment",
                target_type="subscription",
                target_id=target_sub.id,
                amount_due=plan.price,
                amount_paid=Decimal("0.00"),
                currency=plan.currency.upper(),
                status=ObligationStatus.PENDING.value,
                due_date=now_utc + timedelta(hours=24),
                created_at=now_utc,
                updated_at=now_utc,
            )
            db.add(obligation)
            db.flush()

        if commit:
            db.commit()
            db.refresh(target_sub)
            db.refresh(obligation)

        return {
            "subscription": target_sub,
            "obligation": obligation,
            "plan": plan,
            "duration_days": ANNUAL_SUBSCRIPTION_DAYS,
        }

    @staticmethod
    def is_valid_pre_expiry_inflight_renewal(
        db: Session,
        *,
        target_sub: ProfessionalSubscription,
        obligation: FinancialObligation,
        active_sub: Optional[ProfessionalSubscription],
        now_utc: datetime,
    ) -> bool:
        """Allow settling an already-expired target_sub ONLY if it is a genuine pre-expiry in-flight renewal."""
        if active_sub is not None:
            return False
        if target_sub.cancel_at_period_end:
            return False
        if target_sub.current_period_end is None or obligation.created_at is None:
            return False
        period_end_utc = to_utc(target_sub.current_period_end)
        ob_created_utc = to_utc(obligation.created_at)
        if period_end_utc > now_utc:
            return False
        if ob_created_utc >= period_end_utc:
            return False

        disqualifying_events = list(
            db.scalars(
                select(SubscriptionEvent).where(
                    SubscriptionEvent.subscription_id == target_sub.id,
                    SubscriptionEvent.event_type.in_(
                        ("cancelled", "marked_past_due", "expired")
                    ),
                )
            ).all()
        )
        for ev in disqualifying_events:
            if ev.event_type in ("cancelled", "marked_past_due"):
                return False
            if ev.event_type == "expired" and (
                ev.created_at is None or to_utc(ev.created_at) <= ob_created_utc
            ):
                return False
        return True

    def activate_or_renew_from_payment(
        self,
        db: Session,
        *,
        obligation: FinancialObligation,
        allocation: PaymentAllocation,
        payment: Payment,
        now_utc: Optional[datetime] = None,
        actor_user_id: Optional[UUID] = None,
    ) -> ProfessionalSubscription:
        """Activate or extend a therapist subscription ONLY from a verified settled PaymentAllocation.

        Does NOT call db.commit(); callers control outer transaction atomicity.
        """
        now = to_utc(now_utc) or datetime.now(timezone.utc)

        if obligation.target_type != "subscription":
            raise ValidationError(
                f"Cannot activate subscription for obligation target_type='{obligation.target_type}'."
            )
        if payment.status != PaymentStatus.COMPLETED.value:
            raise DomainException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                code="PAYMENT_NOT_COMPLETED",
                message="Subscription activation requires a completed payment.",
            )
        if allocation.obligation_id != obligation.id or allocation.payment_id != payment.id:
            raise ValidationError("PaymentAllocation does not match obligation/payment.")

        refunded_sum = db.scalar(
            select(func.coalesce(func.sum(Refund.amount), Decimal("0.00"))).where(
                Refund.payment_allocation_id == allocation.id,
                Refund.status.in_((RefundStatus.APPROVED.value, RefundStatus.COMPLETED.value)),
            )
        ) or Decimal("0.00")
        net_allocated = allocation.allocated_amount - refunded_sum

        # Idempotent / replay check on payment_allocation_id binding
        # Canonical lock order: ProfessionalProfile -> ProfessionalSubscription
        bound_meta = db.execute(
            select(
                ProfessionalSubscription.id,
                ProfessionalSubscription.professional_profile_id,
            ).where(ProfessionalSubscription.payment_allocation_id == allocation.id)
        ).first()
        if bound_meta:
            owner_profile = db.execute(
                select(ProfessionalProfile)
                .where(ProfessionalProfile.id == bound_meta.professional_profile_id)
                .with_for_update()
            ).scalar_one_or_none()
            bound_sub = db.execute(
                select(ProfessionalSubscription)
                .where(ProfessionalSubscription.id == bound_meta.id)
                .with_for_update()
            ).scalar_one_or_none()
            if not bound_sub or not owner_profile or owner_profile.user_id != obligation.debtor_user_id:
                raise ConflictError(
                    f"PaymentAllocation '{allocation.id}' is already bound to another therapist profile."
                )
            if bound_sub.status in ("active", "past_due") and to_utc(bound_sub.current_period_end) <= now:
                self.expire_elapsed_subscriptions(
                    db,
                    professional_profile_id=owner_profile.id,
                    now=now,
                    commit=False,
                    actor_user_id=actor_user_id,
                )
            if bound_sub.status != "active" or not is_subscription_eligible(bound_sub, now):
                raise ConflictError(
                    f"PaymentAllocation '{allocation.id}' was already consumed by subscription "
                    f"'{bound_sub.id}' which is currently '{bound_sub.status}'."
                )
            bound_plan = db.get(SubscriptionPlan, bound_sub.plan_id)
            required_price = bound_plan.price if bound_plan else APPROVED_PLAN_PRICE
            if net_allocated < required_price:
                raise ConflictError(
                    f"PaymentAllocation '{allocation.id}' has net allocated amount ({net_allocated}) "
                    f"below required plan price ({required_price}) due to refunds."
                )
            if obligation.status != ObligationStatus.PAID.value:
                raise ConflictError(
                    f"PaymentAllocation '{allocation.id}' obligation is '{obligation.status}' and cannot be replayed."
                )
            return bound_sub

        # Replay check via immutable SubscriptionEvent log (prevents replaying an older
        # allocation after a subsequent renewal overwrote ProfessionalSubscription.payment_allocation_id)
        prior_event = db.execute(
            select(SubscriptionEvent)
            .where(
                SubscriptionEvent.payment_allocation_id == allocation.id,
                SubscriptionEvent.event_type.in_(("activated", "renewed")),
            )
            .order_by(SubscriptionEvent.created_at.asc())
        ).scalars().first()
        if prior_event:
            owner_profile = db.execute(
                select(ProfessionalProfile)
                .where(ProfessionalProfile.id == prior_event.professional_profile_id)
                .with_for_update()
            ).scalar_one_or_none()
            prior_sub = db.execute(
                select(ProfessionalSubscription)
                .where(ProfessionalSubscription.id == prior_event.subscription_id)
                .with_for_update()
            ).scalar_one_or_none()
            if not prior_sub:
                raise ConflictError(
                    f"PaymentAllocation '{allocation.id}' has already been consumed by subscription '{prior_event.subscription_id}'."
                )
            if not owner_profile or owner_profile.user_id != obligation.debtor_user_id:
                raise ConflictError(
                    f"PaymentAllocation '{allocation.id}' is already bound to another therapist profile."
                )
            if prior_sub.status in ("active", "past_due") and to_utc(prior_sub.current_period_end) <= now:
                self.expire_elapsed_subscriptions(
                    db,
                    professional_profile_id=owner_profile.id,
                    now=now,
                    commit=False,
                    actor_user_id=actor_user_id,
                )
            if prior_sub.status != "active" or not is_subscription_eligible(prior_sub, now):
                raise ConflictError(
                    f"PaymentAllocation '{allocation.id}' was already consumed by subscription "
                    f"'{prior_sub.id}' which is currently '{prior_sub.status}'."
                )
            prior_plan = db.get(SubscriptionPlan, prior_sub.plan_id)
            required_price = prior_plan.price if prior_plan else APPROVED_PLAN_PRICE
            if net_allocated < required_price:
                raise ConflictError(
                    f"PaymentAllocation '{allocation.id}' has net allocated amount ({net_allocated}) "
                    f"below required plan price ({required_price}) due to refunds."
                )
            if obligation.status != ObligationStatus.PAID.value:
                raise ConflictError(
                    f"PaymentAllocation '{allocation.id}' obligation is '{obligation.status}' and cannot be replayed."
                )
            return prior_sub

        if obligation.status != ObligationStatus.PAID.value:
            raise DomainException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                code="OBLIGATION_NOT_PAID",
                message="Full obligation settlement is required before subscription activation.",
            )

        # Canonical lock order: ProfessionalProfile -> ProfessionalSubscription
        # Resolve profile ID without locking ProfessionalSubscription first.
        sub_profile_id = db.scalar(
            select(ProfessionalSubscription.professional_profile_id).where(
                ProfessionalSubscription.id == obligation.target_id
            )
        )
        if sub_profile_id is not None:
            prof_profile = db.execute(
                select(ProfessionalProfile)
                .where(ProfessionalProfile.id == sub_profile_id)
                .with_for_update()
            ).scalar_one_or_none()
            if not prof_profile or prof_profile.user_id != obligation.debtor_user_id:
                raise AuthorizationError(
                    "Obligation debtor does not own target subscription's professional profile."
                )
            target_sub = db.execute(
                select(ProfessionalSubscription)
                .where(ProfessionalSubscription.id == obligation.target_id)
                .with_for_update()
            ).scalar_one_or_none()
            if not target_sub:
                raise NotFoundError(
                    f"Target subscription or owned professional profile '{obligation.target_id}' not found."
                )
            plan = db.get(SubscriptionPlan, target_sub.plan_id)
            if not plan:
                plan = self.resolve_active_plan(db, ANNUAL_SUBSCRIPTION_PLAN_CODE)
        else:
            target_sub = None
            prof_profile = db.execute(
                select(ProfessionalProfile)
                .where(
                    ProfessionalProfile.id == obligation.target_id,
                    ProfessionalProfile.user_id == obligation.debtor_user_id,
                )
                .with_for_update()
            ).scalar_one_or_none()
            if not prof_profile:
                raise NotFoundError(
                    f"Target subscription or owned professional profile '{obligation.target_id}' not found."
                )
            plan = self.resolve_active_plan(db, ANNUAL_SUBSCRIPTION_PLAN_CODE)

        self._validate_approved_plan(plan)
        if allocation.currency.upper() != plan.currency.upper():
            raise ValidationError(
                f"Payment currency '{allocation.currency}' does not match plan currency '{plan.currency}'."
            )
        if net_allocated < plan.price:
            raise DomainException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                code="INSUFFICIENT_SUBSCRIPTION_PAYMENT",
                message=(
                    f"Net settled amount ({net_allocated} {allocation.currency}) "
                    f"is below plan price ({plan.price} {plan.currency})."
                ),
            )

        initial_target_status = target_sub.status if target_sub is not None else None
        if target_sub is not None and initial_target_status in ("cancelled", "past_due"):
            raise ConflictError(
                f"Subscription '{target_sub.id}' is in '{initial_target_status}' status and cannot be activated or renewed."
            )

        # Expire any elapsed active rows first
        self.expire_elapsed_subscriptions(
            db,
            professional_profile_id=prof_profile.id,
            now=now,
            commit=False,
        )
        self._ensure_no_future_dated_active(db, prof_profile.id, now)

        # Check if practitioner already has an unexpired active subscription
        active_sub = get_eligible_subscription(
            db, prof_profile.id, now=now, for_update=True
        )

        if target_sub is not None and target_sub.status == "expired":
            if not self.is_valid_pre_expiry_inflight_renewal(
                db,
                target_sub=target_sub,
                obligation=obligation,
                active_sub=active_sub,
                now_utc=now,
            ):
                raise ConflictError(
                    f"Subscription '{target_sub.id}' is in 'expired' status and cannot be activated or renewed."
                )

        if (
            active_sub is not None
            and target_sub is not None
            and target_sub.id != active_sub.id
        ):
            raise ConflictError(
                f"Cannot renew active subscription '{active_sub.id}' using obligation targeting "
                f"'{target_sub.status}' subscription '{target_sub.id}'."
            )

        if active_sub:
            old_status = active_sub.status
            old_start = active_sub.current_period_start
            old_end = active_sub.current_period_end
            base_end = max(to_utc(active_sub.current_period_end), now)
            new_end = base_end + timedelta(days=ANNUAL_SUBSCRIPTION_DAYS)

            active_sub.plan_id = plan.id
            active_sub.current_period_end = new_end
            active_sub.cancel_at_period_end = False
            active_sub.cancelled_at = None
            active_sub.payment_allocation_id = allocation.id
            active_sub.updated_at = now

            pending_subs_to_close = list(
                db.execute(
                    select(ProfessionalSubscription)
                    .where(
                        ProfessionalSubscription.professional_profile_id == prof_profile.id,
                        ProfessionalSubscription.status == "pending",
                        ProfessionalSubscription.id != active_sub.id,
                    )
                    .order_by(ProfessionalSubscription.id)
                    .with_for_update()
                ).scalars().all()
            )
            pending_sub_ids = [s.id for s in pending_subs_to_close]
            for stale_sub in pending_subs_to_close:
                stale_start = stale_sub.current_period_start
                stale_end = stale_sub.current_period_end
                stale_sub.status = "cancelled"
                stale_sub.cancelled_at = now
                stale_sub.updated_at = now
                self._record_event(
                    db,
                    subscription=stale_sub,
                    event_type="cancelled",
                    old_status="pending",
                    new_status="cancelled",
                    old_period_start=stale_start,
                    old_period_end=stale_end,
                    actor_user_id=actor_user_id or obligation.debtor_user_id,
                    reason=f"Consolidated renewal into active subscription {active_sub.id}.",
                    occurred_at=now,
                )

            stale_target_ids = tuple({prof_profile.id, active_sub.id, *pending_sub_ids})
            stale_pending_obs = list(
                db.execute(
                    select(FinancialObligation)
                    .where(
                        FinancialObligation.debtor_user_id == obligation.debtor_user_id,
                        FinancialObligation.target_type == "subscription",
                        FinancialObligation.target_id.in_(stale_target_ids),
                        FinancialObligation.id != obligation.id,
                        FinancialObligation.status == ObligationStatus.PENDING.value,
                    )
                    .order_by(FinancialObligation.id)
                    .with_for_update()
                ).scalars().all()
            )
            for stale_ob in stale_pending_obs:
                stale_ob.status = ObligationStatus.CANCELLED.value
                stale_ob.updated_at = now

            db.flush()
            self._record_event(
                db,
                subscription=active_sub,
                event_type="renewed",
                old_status=old_status,
                new_status="active",
                old_period_start=old_start,
                old_period_end=old_end,
                payment_allocation_id=allocation.id,
                actor_user_id=actor_user_id or obligation.debtor_user_id,
                reason=f"Annual renewal payment settled (allocation={allocation.id}).",
                occurred_at=now,
            )
            return active_sub

        # Non-active case: activate target pending row, or create a new active row
        # leaving prior expired/cancelled rows completely preserved as historical records.
        new_end = now + timedelta(days=ANNUAL_SUBSCRIPTION_DAYS)
        if target_sub and target_sub.status == "pending":
            old_status = target_sub.status
            old_start = target_sub.current_period_start
            old_end = target_sub.current_period_end
            target_sub.status = "active"
            target_sub.current_period_start = now
            target_sub.current_period_end = new_end
            target_sub.cancel_at_period_end = False
            target_sub.cancelled_at = None
            target_sub.payment_allocation_id = allocation.id
            target_sub.updated_at = now
            sub = target_sub
            event_type = "activated"
        else:
            old_status = None
            old_start = None
            old_end = None
            sub = ProfessionalSubscription(
                id=uuid4(),
                professional_profile_id=prof_profile.id,
                plan_id=plan.id,
                status="active",
                current_period_start=now,
                current_period_end=new_end,
                cancel_at_period_end=False,
                cancelled_at=None,
                payment_allocation_id=allocation.id,
                created_at=now,
                updated_at=now,
            )
            db.add(sub)
            event_type = "activated"

        db.flush()
        if old_status in (None, "pending"):
            other_pending_subs = list(
                db.execute(
                    select(ProfessionalSubscription)
                    .where(
                        ProfessionalSubscription.professional_profile_id == prof_profile.id,
                        ProfessionalSubscription.status == "pending",
                        ProfessionalSubscription.id != sub.id,
                    )
                    .order_by(ProfessionalSubscription.id)
                    .with_for_update()
                ).scalars().all()
            )
            pending_sub_ids = [s.id for s in other_pending_subs]
            for stale_sub in other_pending_subs:
                stale_start = stale_sub.current_period_start
                stale_end = stale_sub.current_period_end
                stale_sub.status = "cancelled"
                stale_sub.cancelled_at = now
                stale_sub.updated_at = now
                self._record_event(
                    db,
                    subscription=stale_sub,
                    event_type="cancelled",
                    old_status="pending",
                    new_status="cancelled",
                    old_period_start=stale_start,
                    old_period_end=stale_end,
                    actor_user_id=actor_user_id or obligation.debtor_user_id,
                    reason=f"Closed superseded pending subscription on activation of {sub.id}.",
                    occurred_at=now,
                )

            stale_target_ids = tuple({prof_profile.id, sub.id, *pending_sub_ids})
            stale_pending_obs = list(
                db.execute(
                    select(FinancialObligation)
                    .where(
                        FinancialObligation.debtor_user_id == obligation.debtor_user_id,
                        FinancialObligation.target_type == "subscription",
                        FinancialObligation.target_id.in_(stale_target_ids),
                        FinancialObligation.id != obligation.id,
                        FinancialObligation.status == ObligationStatus.PENDING.value,
                    )
                    .order_by(FinancialObligation.id)
                    .with_for_update()
                ).scalars().all()
            )
            for stale_ob in stale_pending_obs:
                stale_ob.status = ObligationStatus.CANCELLED.value
                stale_ob.updated_at = now
            if stale_pending_obs or other_pending_subs:
                db.flush()
        self._record_event(
            db,
            subscription=sub,
            event_type=event_type,
            old_status=old_status,
            new_status="active",
            old_period_start=old_start,
            old_period_end=old_end,
            payment_allocation_id=allocation.id,
            actor_user_id=actor_user_id or obligation.debtor_user_id,
            reason=f"Payment-verified annual activation (allocation={allocation.id}).",
            occurred_at=now,
        )
        return sub

    def activate_with_allocation(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        plan_code: str,
        payment_allocation_id: Optional[UUID],
    ) -> ProfessionalSubscription:
        """Activate a subscription only when a valid settled PaymentAllocation is provided."""
        if payment_allocation_id is None:
            raise DomainException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                code="PAYMENT_REQUIRED_FOR_SUBSCRIPTION",
                message=(
                    "Subscriptions cannot be activated without a verified settled payment. "
                    "Use /finance/subscriptions/checkout and complete payment via /payments/initiate."
                ),
            )

        resolved_plan = self.resolve_active_plan(db, plan_code)
        # Canonical lock order: ProfessionalProfile -> ProfessionalSubscription -> FinancialObligation -> Payment
        alloc_meta = db.execute(
            select(
                PaymentAllocation.id,
                PaymentAllocation.payment_id,
                PaymentAllocation.obligation_id,
            ).where(PaymentAllocation.id == payment_allocation_id)
        ).first()
        if not alloc_meta:
            raise DomainException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                code="UNVERIFIED_PAYMENT_ALLOCATION",
                message=f"PaymentAllocation '{payment_allocation_id}' does not exist.",
            )

        ob_meta = db.execute(
            select(
                FinancialObligation.id,
                FinancialObligation.target_type,
                FinancialObligation.target_id,
                FinancialObligation.debtor_user_id,
            ).where(FinancialObligation.id == alloc_meta.obligation_id)
        ).first()
        if ob_meta and ob_meta.target_type == "subscription":
            sub_profile_id = db.scalar(
                select(ProfessionalSubscription.professional_profile_id).where(
                    ProfessionalSubscription.id == ob_meta.target_id
                )
            )
            profile_lookup_id = sub_profile_id or ob_meta.target_id
            prof_lock = db.execute(
                select(ProfessionalProfile)
                .where(ProfessionalProfile.id == profile_lookup_id)
                .with_for_update()
            ).scalar_one_or_none()
            if prof_lock is not None:
                list(
                    db.execute(
                        select(ProfessionalSubscription)
                        .where(ProfessionalSubscription.professional_profile_id == prof_lock.id)
                        .order_by(
                            ProfessionalSubscription.current_period_end.desc(),
                            ProfessionalSubscription.created_at.desc(),
                        )
                        .with_for_update()
                    ).scalars().all()
                )

        obligation = db.execute(
            select(FinancialObligation)
            .where(FinancialObligation.id == alloc_meta.obligation_id)
            .with_for_update()
        ).scalar_one_or_none()
        payment = db.execute(
            select(Payment).where(Payment.id == alloc_meta.payment_id).with_for_update()
        ).scalar_one_or_none()
        allocation = db.execute(
            select(PaymentAllocation)
            .where(PaymentAllocation.id == payment_allocation_id)
            .with_for_update()
        ).scalar_one_or_none()
        if not allocation:
            raise DomainException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                code="UNVERIFIED_PAYMENT_ALLOCATION",
                message=f"PaymentAllocation '{payment_allocation_id}' does not exist.",
            )

        if not payment or not obligation:
            raise ValidationError("PaymentAllocation is missing linked payment or obligation.")
        if obligation.debtor_user_id != principal.id and not any(
            r in ("admin", "super_admin", "platform_admin", "finance_manager", "financial_controller")
            for r in principal.roles
        ):
            raise AuthorizationError(
                "Caller does not own the FinancialObligation associated with this payment."
            )

        if obligation.target_type == "subscription":
            target_sub = db.get(ProfessionalSubscription, obligation.target_id)
            if target_sub is not None and target_sub.plan_id != resolved_plan.id:
                raise ValidationError(
                    f"Requested plan_code '{plan_code}' does not match subscription plan."
                )

        sub = self.activate_or_renew_from_payment(
            db,
            obligation=obligation,
            allocation=allocation,
            payment=payment,
            actor_user_id=principal.id,
        )
        db.commit()
        db.refresh(sub)
        return sub

    def get_current_subscription(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        *,
        auto_expire: bool = True,
    ) -> Optional[ProfessionalSubscription]:
        """Return caller's active, currently in-window subscription (None if expired/absent)."""
        prof_profile = db.execute(
            select(ProfessionalProfile).where(ProfessionalProfile.user_id == principal.id)
        ).scalar_one_or_none()
        if not prof_profile:
            return None

        now_utc = datetime.now(timezone.utc)
        if auto_expire:
            self.expire_elapsed_subscriptions(
                db,
                professional_profile_id=prof_profile.id,
                now=now_utc,
                commit=True,
                actor_user_id=principal.id,
            )

        return get_eligible_subscription(db, prof_profile.id, now=now_utc)

    def cancel_subscription(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        *,
        immediate: bool = False,
        reason: Optional[str] = None,
    ) -> ProfessionalSubscription:
        """Cancel the caller's active subscription immediately or at period end."""
        prof_profile = db.execute(
            select(ProfessionalProfile)
            .where(ProfessionalProfile.user_id == principal.id)
            .with_for_update()
        ).scalar_one_or_none()
        if not prof_profile:
            raise NotFoundError("Professional profile not found for authenticated user.")

        now_utc = datetime.now(timezone.utc)
        self.expire_elapsed_subscriptions(
            db, professional_profile_id=prof_profile.id, now=now_utc, commit=False
        )
        sub = get_eligible_subscription(db, prof_profile.id, now=now_utc, for_update=True)
        if not sub:
            raise NotFoundError("No active subscription found to cancel.")
        if not immediate and sub.cancel_at_period_end:
            raise ConflictError(
                "Subscription is already scheduled for cancellation at period end."
            )

        old_status = sub.status
        old_start = sub.current_period_start
        old_end = sub.current_period_end
        sub.cancelled_at = now_utc
        sub.updated_at = now_utc
        if immediate:
            sub.status = "cancelled"
            sub.cancel_at_period_end = False
            event_reason = reason or "Immediate subscription cancellation requested by therapist."
        else:
            sub.cancel_at_period_end = True
            event_reason = reason or "Cancellation at period end scheduled by therapist."

        self._record_event(
            db,
            subscription=sub,
            event_type="cancelled",
            old_status=old_status,
            new_status=sub.status,
            old_period_start=old_start,
            old_period_end=old_end,
            payment_allocation_id=sub.payment_allocation_id,
            actor_user_id=principal.id,
            actor_role=principal.roles[0] if principal.roles else "professional",
            reason=event_reason,
            occurred_at=now_utc,
        )
        db.commit()
        db.refresh(sub)
        return sub

    def mark_past_due(
        self,
        db: Session,
        subscription_id: UUID,
        *,
        actor_user_id: Optional[UUID] = None,
        reason: str = "Renewal payment overdue; subscription marked past_due.",
        commit: bool = True,
    ) -> ProfessionalSubscription:
        """Transition an active subscription to `past_due` (revoking eligibility until renewed)."""
        sub_profile_id = db.scalar(
            select(ProfessionalSubscription.professional_profile_id).where(
                ProfessionalSubscription.id == subscription_id
            )
        )
        if sub_profile_id is None:
            raise NotFoundError(f"Subscription '{subscription_id}' not found.")

        # Canonical lock order: ProfessionalProfile -> ProfessionalSubscription
        db.execute(
            select(ProfessionalProfile)
            .where(ProfessionalProfile.id == sub_profile_id)
            .with_for_update()
        ).scalar_one_or_none()
        sub = db.execute(
            select(ProfessionalSubscription)
            .where(ProfessionalSubscription.id == subscription_id)
            .with_for_update()
        ).scalar_one_or_none()
        if not sub:
            raise NotFoundError(f"Subscription '{subscription_id}' not found.")
        if sub.status != "active":
            raise ConflictError(
                f"Cannot mark subscription in status '{sub.status}' as 'past_due'."
            )

        now_utc = datetime.now(timezone.utc)
        if to_utc(sub.current_period_end) <= now_utc:
            self.expire_elapsed_subscriptions(
                db,
                professional_profile_id=sub.professional_profile_id,
                now=now_utc,
                commit=commit,
                actor_user_id=actor_user_id,
            )
            raise ConflictError(
                f"Subscription '{subscription_id}' period has already elapsed and was expired."
            )

        old_status = sub.status
        old_start = sub.current_period_start
        old_end = sub.current_period_end
        sub.status = "past_due"
        sub.updated_at = now_utc
        self._record_event(
            db,
            subscription=sub,
            event_type="marked_past_due",
            old_status=old_status,
            new_status="past_due",
            old_period_start=old_start,
            old_period_end=old_end,
            payment_allocation_id=sub.payment_allocation_id,
            actor_user_id=actor_user_id,
            actor_role="system",
            reason=reason,
            occurred_at=now_utc,
        )
        if commit:
            db.commit()
            db.refresh(sub)
        return sub

    def revoke_subscription_from_refund(
        self,
        db: Session,
        *,
        allocation: PaymentAllocation,
        obligation: FinancialObligation,
        actor_user_id: Optional[UUID] = None,
        reason: Optional[str] = None,
    ) -> Optional[ProfessionalSubscription]:
        """Revoke subscription entitlement when its backing payment allocation is refunded."""
        sub_id = db.scalar(
            select(ProfessionalSubscription.id).where(
                ProfessionalSubscription.payment_allocation_id == allocation.id
            )
        )
        if sub_id is None:
            sub_id = db.scalar(
                select(SubscriptionEvent.subscription_id)
                .where(
                    SubscriptionEvent.payment_allocation_id == allocation.id,
                    SubscriptionEvent.event_type.in_(("activated", "renewed")),
                )
                .order_by(SubscriptionEvent.created_at.desc())
            )
        if sub_id is None and obligation.target_type == "subscription":
            sub_id = db.scalar(
                select(ProfessionalSubscription.id).where(
                    ProfessionalSubscription.id == obligation.target_id
                )
            )

        sub = None
        if sub_id is not None:
            sub_profile_id = db.scalar(
                select(ProfessionalSubscription.professional_profile_id).where(
                    ProfessionalSubscription.id == sub_id
                )
            )
            if sub_profile_id is not None:
                db.execute(
                    select(ProfessionalProfile)
                    .where(ProfessionalProfile.id == sub_profile_id)
                    .with_for_update()
                ).scalar_one_or_none()
            sub = db.execute(
                select(ProfessionalSubscription)
                .where(ProfessionalSubscription.id == sub_id)
                .with_for_update()
            ).scalar_one_or_none()

        if not sub or sub.status in ("cancelled", "expired"):
            return sub

        old_status = sub.status
        old_start = sub.current_period_start
        old_end = sub.current_period_end
        now_utc = datetime.now(timezone.utc)
        sub.status = "cancelled"
        sub.cancel_at_period_end = False
        sub.cancelled_at = now_utc
        sub.updated_at = now_utc
        self._record_event(
            db,
            subscription=sub,
            event_type="cancelled",
            old_status=old_status,
            new_status="cancelled",
            old_period_start=old_start,
            old_period_end=old_end,
            payment_allocation_id=allocation.id,
            actor_user_id=actor_user_id,
            actor_role="finance_manager",
            reason=reason or f"Subscription revoked due to refund on allocation {allocation.id}.",
            occurred_at=now_utc,
        )
        db.flush()
        return sub


__all__ = ["SubscriptionLifecycleService"]
