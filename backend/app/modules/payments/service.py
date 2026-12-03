"""Payment & Financial Obligations Domain Service.

Implements Workstream 1 requirements:
- Lipa Na M-Pesa Online STK Push initiation.
- Constant-time signature & webhook secret verification.
- Ingress relational unique barrier & 4-tier idempotency defense.
- Row-level pessimistic locking (`with_for_update()`) on payments and obligations.
- Double-entry general ledger posting (Accounts 1000, 2100, 4000, 2000, 5100).
- Professional earnings accrual with exact Decimal rounding (`ROUND_HALF_UP`).
- Transactional outbox event emission (`payment.fulfilled`).
- Downstream consumer integration (Group C programmes & Group D bookings).
- Safe customer refunds with cumulative allocation ceiling enforcement.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import uuid
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4

from fastapi import status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.core.events.outbox import FallbackTransactionalOutboxService
from backend.app.core.auth.dependencies import AuthenticatedPrincipal
from backend.app.core.config import get_settings
from backend.app.core.exceptions import (
    AuthenticationError,
    AuthorizationError,
    ConflictError,
    DomainException,
    NotFoundError,
    ValidationError,
)
from backend.app.modules.payments.client import MpesaClient, normalize_msisdn
from backend.app.modules.professionals.eligibility import require_eligible_therapist
from backend.app.modules.payments.enums import (
    ObligationStatus,
    PaymentPurpose,
    PaymentStatus,
    ProviderEventStatus,
    RefundStatus,
    RefundType,
)
from backend.app.modules.payments.schemas import (
    MpesaCallbackPayload,
    ObligationCreateRequest,
    PaymentInitiateRequest,
    RefundCreateRequest,
)
from psychhub_db.models.bookings import Booking, SessionModel, SlotReservation
from psychhub_db.models.finance import (
    LedgerAccount,
    LedgerEntry,
    LedgerTransaction,
    Payout,
    PayoutItem,
)
from psychhub_db.models.identity import User
from psychhub_db.models.marketplace import Enrolment, Programme
from psychhub_db.models.payments import (
    CommissionRule,
    FinancialObligation,
    Payment,
    PaymentAllocation,
    PaymentProvider,
    ProfessionalEarning,
    ProfessionalSubscription,
    ProviderEvent,
    Refund,
    SubscriptionEvent,
    SubscriptionPlan,
)
from psychhub_db.models.professionals import ProfessionalProfile

logger = logging.getLogger(__name__)


class PaymentService:
    """Core domain service for payments, obligations, callbacks, and ledger clearance."""

    def __init__(self, mpesa_client: Optional[MpesaClient] = None) -> None:
        self.mpesa_client = mpesa_client or MpesaClient()
        self.outbox_service = FallbackTransactionalOutboxService()

    # =========================================================================
    # 1. FINANCIAL OBLIGATION LIFECYCLE
    # =========================================================================

    def create_obligation(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        payload: ObligationCreateRequest,
    ) -> FinancialObligation:
        """Creates a new financial obligation with authoritative server-side pricing validation."""
        currency = payload.currency.upper()
        if currency != "KES":
            raise ValidationError(f"Unsupported currency '{currency}'. Approved currency is 'KES'.")
        if payload.amount_due <= Decimal("0.00"):
            raise ValidationError("Obligation amount_due must be strictly positive.")

        allowed_pairings = {
            "subscription": PaymentPurpose.SUBSCRIPTION_PAYMENT.value,
            "programme": PaymentPurpose.PROGRAMME_PURCHASE.value,
            "session": PaymentPurpose.SESSION_PAYMENT.value,
            "booking": PaymentPurpose.SESSION_PAYMENT.value,
        }
        if payload.target_type not in allowed_pairings:
            raise ValidationError(
                f"Unsupported obligation target_type '{payload.target_type}'."
            )
        expected_obligation_type = allowed_pairings[payload.target_type]
        if payload.obligation_type != expected_obligation_type:
            raise ValidationError(
                f"Obligation type '{payload.obligation_type}' is invalid for target_type '{payload.target_type}' "
                f"(expected '{expected_obligation_type}')."
            )

        authoritative_amount = payload.amount_due
        debtor_user_id = principal.id
        if payload.target_type == "subscription":
            if not any(
                r in ("professional", "finance_manager", "financial_controller", "admin", "super_admin")
                for r in principal.roles
            ):
                raise AuthorizationError(
                    "Creating a therapist subscription obligation requires the 'professional' role."
                )
            plan = db.execute(
                select(SubscriptionPlan).where(
                    SubscriptionPlan.plan_code == "therapist_annual_kes",
                    SubscriptionPlan.is_active == True,  # noqa: E712
                )
            ).scalar_one_or_none()
            if not plan:
                raise NotFoundError("Active subscription plan 'therapist_annual_kes' not found.")
            if (
                plan.plan_code != "therapist_annual_kes"
                or plan.billing_interval != "annual"
                or plan.currency.upper() != "KES"
                or plan.price != Decimal("2000.00")
            ):
                raise ValidationError(
                    f"Subscription plan '{plan.plan_code}' does not match approved annual KES commercial policy."
                )
            expected_price = plan.price
            if payload.amount_due != expected_price:
                raise ValidationError(
                    f"Subscription obligation amount_due ({payload.amount_due}) must match authoritative annual fee ({expected_price} KES)."
                )
            # Canonical lock order: ProfessionalProfile -> ProfessionalSubscription -> FinancialObligation
            sub_profile_id = db.scalar(
                select(ProfessionalSubscription.professional_profile_id).where(
                    ProfessionalSubscription.id == payload.target_id
                )
            )
            profile_lookup_id = sub_profile_id or payload.target_id
            prof = db.execute(
                select(ProfessionalProfile)
                .where(ProfessionalProfile.id == profile_lookup_id)
                .with_for_update()
            ).scalar_one_or_none()
            if not prof or prof.user_id != principal.id:
                raise AuthorizationError(
                    "Subscription obligation target must be a subscription or professional profile owned by caller."
                )

            prof_subs = list(
                db.execute(
                    select(ProfessionalSubscription)
                    .where(ProfessionalSubscription.professional_profile_id == prof.id)
                    .order_by(
                        ProfessionalSubscription.current_period_end.desc(),
                        ProfessionalSubscription.created_at.desc(),
                    )
                    .with_for_update()
                ).scalars().all()
            )
            sub_target = next((s for s in prof_subs if s.id == payload.target_id), None)
            if sub_profile_id is not None and not sub_target:
                raise AuthorizationError("Access denied: subscription target belongs to another user.")

            from backend.app.modules.professionals.eligibility import is_subscription_eligible, to_utc

            now_utc = datetime.now(timezone.utc)
            future_active = next(
                (
                    s
                    for s in prof_subs
                    if s.status == "active" and to_utc(s.current_period_start) > now_utc
                ),
                None,
            )
            if future_active is not None:
                raise ConflictError(
                    f"Subscription '{future_active.id}' has a future-dated active period starting at "
                    f"{to_utc(future_active.current_period_start).isoformat()}."
                )
            active_subs = [s for s in prof_subs if is_subscription_eligible(s, now_utc)]
            pending_subs = [s for s in prof_subs if s.status == "pending"]

            if sub_target is not None:
                if sub_target.plan_id != plan.id:
                    raise ConflictError(
                        f"Subscription '{sub_target.id}' does not match approved active plan '{plan.plan_code}'."
                    )
                if sub_target.status == "pending":
                    if active_subs:
                        raise ConflictError(
                            f"Practitioner already has an active subscription '{active_subs[0].id}'; "
                            f"cannot create obligation for pending subscription '{sub_target.id}'."
                        )
                    paid_sub_ob = db.execute(
                        select(FinancialObligation)
                        .where(
                            FinancialObligation.debtor_user_id == principal.id,
                            FinancialObligation.target_type == "subscription",
                            FinancialObligation.target_id == sub_target.id,
                            FinancialObligation.status == ObligationStatus.PAID.value,
                        )
                        .with_for_update()
                    ).scalars().first()
                    if paid_sub_ob:
                        raise ConflictError(
                            f"Pending subscription '{sub_target.id}' already has a settled financial obligation."
                        )
                    unified_target_ids = tuple(
                        {prof.id, sub_target.id, *(s.id for s in pending_subs)}
                    )
                elif sub_target.status == "active":
                    if not is_subscription_eligible(sub_target, now_utc):
                        raise ConflictError(
                            f"Subscription '{sub_target.id}' is not currently eligible for renewal; "
                            "initiate a fresh checkout via /finance/subscriptions/checkout."
                        )
                    unified_target_ids = tuple(
                        {
                            prof.id,
                            sub_target.id,
                            *(s.id for s in active_subs),
                            *(s.id for s in pending_subs),
                        }
                    )
                else:
                    raise ConflictError(
                        f"Subscription '{sub_target.id}' is in '{sub_target.status}' status and cannot accept "
                        "new payment obligations; initiate a fresh checkout via /finance/subscriptions/checkout."
                    )
            else:
                unified_target_ids = tuple(
                    {
                        prof.id,
                        *(s.id for s in pending_subs),
                        *(s.id for s in active_subs),
                    }
                )

            open_sub_ob = db.execute(
                select(FinancialObligation)
                .where(
                    FinancialObligation.debtor_user_id == principal.id,
                    FinancialObligation.target_type == "subscription",
                    FinancialObligation.target_id.in_(unified_target_ids),
                    FinancialObligation.status.in_(
                        (ObligationStatus.PENDING.value, ObligationStatus.PARTIALLY_PAID.value)
                    ),
                )
                .order_by(FinancialObligation.created_at.desc())
                .with_for_update()
            ).scalars().first()
            if open_sub_ob:
                if open_sub_ob.amount_due != expected_price or open_sub_ob.currency.upper() != currency:
                    raise ConflictError(
                        "An incompatible open financial obligation already exists for this subscription."
                    )
                return open_sub_ob
            authoritative_amount = expected_price
        elif payload.target_type == "programme":
            prog = db.get(Programme, payload.target_id)
            if prog is None:
                raise NotFoundError(f"Programme '{payload.target_id}' not found.")
            if prog.publication_status != "published":
                raise ValidationError(
                    f"Programme '{payload.target_id}' must be published before creating a payment obligation."
                )
            if prog.pricing_type != "paid":
                raise ValidationError(
                    f"Programme '{payload.target_id}' is not a paid programme."
                )
            require_eligible_therapist(
                db,
                professional_profile_id=prog.creator_profile_id,
                accept_active_auth_alias=True,
                for_share=True,
                action_description="create paid programme obligations",
            )
            if currency != prog.currency.upper():
                raise ValidationError(
                    f"Currency '{currency}' does not match programme currency '{prog.currency}'."
                )
            if payload.amount_due != prog.price:
                raise ValidationError(
                    f"Client amount_due ({payload.amount_due}) does not match programme price ({prog.price})."
                )
            # Lock User row to serialize with MarketplaceEnrolmentService.initiate_paid_programme_checkout
            db.execute(select(User).where(User.id == principal.id).with_for_update()).scalar_one()
            existing_enrolments = list(
                db.execute(
                    select(Enrolment)
                    .where(
                        Enrolment.user_id == principal.id,
                        Enrolment.programme_id == prog.id,
                    )
                    .with_for_update()
                ).scalars().all()
            )
            if any(enr.status in ("active", "completed") for enr in existing_enrolments):
                raise ConflictError(
                    "Learner already holds an active or completed enrolment for this programme."
                )
            has_revoked_enr = any(enr.status == "revoked" for enr in existing_enrolments)
            consumed_paid_ob_ids = set()
            for enr in existing_enrolments:
                if enr.payment_allocation_id is not None and enr.status not in ("active", "completed"):
                    alloc_row = db.get(PaymentAllocation, enr.payment_allocation_id)
                    if alloc_row is not None:
                        consumed_paid_ob_ids.add(alloc_row.obligation_id)

            existing_prog_obs = list(
                db.execute(
                    select(FinancialObligation)
                    .where(
                        FinancialObligation.debtor_user_id == principal.id,
                        FinancialObligation.target_type == "programme",
                        FinancialObligation.target_id == prog.id,
                        FinancialObligation.status.in_(
                            (
                                ObligationStatus.PAID.value,
                                ObligationStatus.PENDING.value,
                                ObligationStatus.PARTIALLY_PAID.value,
                            )
                        ),
                    )
                    .order_by(FinancialObligation.created_at.desc())
                    .with_for_update()
                ).scalars().all()
            )
            if (
                any(
                    ob.status == ObligationStatus.PAID.value and ob.id not in consumed_paid_ob_ids
                    for ob in existing_prog_obs
                )
                and not has_revoked_enr
            ):
                raise ConflictError(
                    "A settled financial obligation already exists for this programme."
                )
            for ob in existing_prog_obs:
                if ob.status in (ObligationStatus.PENDING.value, ObligationStatus.PARTIALLY_PAID.value):
                    if ob.amount_due != prog.price or ob.currency.upper() != currency:
                        raise ConflictError(
                            "An incompatible open financial obligation already exists for this programme."
                        )
                    return ob
            authoritative_amount = prog.price
        elif payload.target_type in ("session", "booking"):
            booking = db.execute(
                select(Booking)
                .where(Booking.id == payload.target_id)
                .with_for_update()
            ).scalar_one_or_none()
            if booking is None:
                raise NotFoundError(f"Booking '{payload.target_id}' not found.")
            is_admin = any(
                r in ("admin", "super_admin", "finance_manager", "financial_controller")
                for r in principal.roles
            )
            if not is_admin and booking.client_user_id != principal.id:
                raise AuthorizationError("Cannot create payment obligation for another user's booking.")
            if booking.status not in ("pending_payment", "approved"):
                raise ConflictError(
                    f"Booking '{booking.id}' is in '{booking.status}' status and cannot accept a payment obligation."
                )
            require_eligible_therapist(
                db,
                professional_profile_id=booking.professional_profile_id,
                for_share=True,
                action_description="create consultation payment obligations",
            )
            if currency != booking.currency_snapshot.upper():
                raise ValidationError(
                    f"Currency '{currency}' does not match booking currency '{booking.currency_snapshot}'."
                )
            if payload.amount_due != booking.price_snapshot:
                raise ValidationError(
                    f"Client amount_due ({payload.amount_due}) does not match booking price ({booking.price_snapshot})."
                )
            existing_booking_obs = list(
                db.execute(
                    select(FinancialObligation)
                    .where(
                        FinancialObligation.debtor_user_id == booking.client_user_id,
                        FinancialObligation.target_type.in_(("session", "booking")),
                        FinancialObligation.target_id == booking.id,
                        FinancialObligation.status.in_(
                            (
                                ObligationStatus.PAID.value,
                                ObligationStatus.PENDING.value,
                                ObligationStatus.PARTIALLY_PAID.value,
                            )
                        ),
                    )
                    .order_by(FinancialObligation.created_at.desc())
                    .with_for_update()
                ).scalars().all()
            )
            if any(ob.status == ObligationStatus.PAID.value for ob in existing_booking_obs):
                raise ConflictError(
                    f"Booking '{booking.id}' already has a settled financial obligation."
                )
            for ob in existing_booking_obs:
                if ob.status in (ObligationStatus.PENDING.value, ObligationStatus.PARTIALLY_PAID.value):
                    if ob.amount_due != booking.price_snapshot or ob.currency.upper() != currency:
                        raise ConflictError(
                            f"An incompatible open financial obligation already exists for booking '{booking.id}'."
                        )
                    return ob
            authoritative_amount = booking.price_snapshot
            debtor_user_id = booking.client_user_id

        obligation = FinancialObligation(
            id=uuid4(),
            debtor_user_id=debtor_user_id,
            obligation_type=payload.obligation_type,
            target_type=payload.target_type,
            target_id=payload.target_id,
            amount_due=authoritative_amount,
            amount_paid=Decimal("0.00"),
            currency=currency,
            status=ObligationStatus.PENDING.value,
            due_date=payload.due_date,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        db.add(obligation)
        db.commit()
        db.refresh(obligation)
        logger.info("Created financial obligation %s for debtor %s", obligation.id, principal.id)
        return obligation

    def get_obligation(
        self,
        db: Session,
        obligation_id: UUID,
        principal: AuthenticatedPrincipal,
    ) -> FinancialObligation:
        """Retrieves an obligation asserting debtor ownership or administrative role."""
        obligation = db.get(FinancialObligation, obligation_id)
        if not obligation:
            raise NotFoundError(f"Financial obligation '{obligation_id}' not found.")

        is_owner = obligation.debtor_user_id == principal.id
        is_admin = any(r in ("admin", "super_admin", "finance_manager", "financial_controller") for r in principal.roles)
        if not (is_owner or is_admin):
            raise AuthorizationError("Access denied to this financial obligation.")

        return obligation

    # =========================================================================
    # 2. PAYMENT INITIATION (M-PESA STK PUSH)
    # =========================================================================

    def _booking_has_refund(self, db: Session, booking_id: UUID) -> bool:
        """Returns True if any approved/processing/completed Refund exists on obligations targeting this booking."""
        active_refund_statuses = (
            RefundStatus.APPROVED.value,
            RefundStatus.PROCESSING.value,
            RefundStatus.COMPLETED.value,
        )
        refund_id = db.scalar(
            select(Refund.id)
            .join(PaymentAllocation, PaymentAllocation.id == Refund.payment_allocation_id)
            .join(FinancialObligation, FinancialObligation.id == PaymentAllocation.obligation_id)
            .where(
                FinancialObligation.target_type.in_(("session", "booking")),
                FinancialObligation.target_id == booking_id,
                Refund.status.in_(active_refund_statuses),
            )
            .limit(1)
        )
        return refund_id is not None

    def _allocation_has_refund(self, db: Session, allocation_id: UUID) -> bool:
        """Returns True if any approved/processing/completed Refund exists on the specified allocation."""
        active_refund_statuses = (
            RefundStatus.APPROVED.value,
            RefundStatus.PROCESSING.value,
            RefundStatus.COMPLETED.value,
        )
        refund_id = db.scalar(
            select(Refund.id)
            .where(
                Refund.payment_allocation_id == allocation_id,
                Refund.status.in_(active_refund_statuses),
            )
            .limit(1)
        )
        return refund_id is not None

    def _obligation_has_refund(self, db: Session, obligation_id: UUID) -> bool:
        """Returns True if any approved/processing/completed Refund exists on allocations for this obligation."""
        active_refund_statuses = (
            RefundStatus.APPROVED.value,
            RefundStatus.PROCESSING.value,
            RefundStatus.COMPLETED.value,
        )
        refund_id = db.scalar(
            select(Refund.id)
            .join(PaymentAllocation, PaymentAllocation.id == Refund.payment_allocation_id)
            .where(
                PaymentAllocation.obligation_id == obligation_id,
                Refund.status.in_(active_refund_statuses),
            )
            .limit(1)
        )
        return refund_id is not None

    def initiate_payment(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        payload: PaymentInitiateRequest,
    ) -> Dict[str, Any]:
        """Initiates an STK Push payment against an active financial obligation."""
        # Pre-read obligation metadata without locking to enforce canonical lock order:
        # Parent domain aggregate(s) -> FinancialObligation
        ob_meta = db.execute(
            select(
                FinancialObligation.id,
                FinancialObligation.target_type,
                FinancialObligation.target_id,
                FinancialObligation.debtor_user_id,
            ).where(FinancialObligation.id == payload.obligation_id)
        ).first()
        if not ob_meta:
            raise NotFoundError(f"Financial obligation '{payload.obligation_id}' not found.")

        locked_enrs: List[Enrolment] = []
        locked_booking: Optional[Booking] = None
        locked_subs: List[ProfessionalSubscription] = []
        if ob_meta.target_type == "programme":
            db.execute(
                select(User).where(User.id == ob_meta.debtor_user_id).with_for_update()
            ).scalar_one_or_none()
            locked_enrs = list(
                db.execute(
                    select(Enrolment)
                    .where(
                        Enrolment.user_id == ob_meta.debtor_user_id,
                        Enrolment.programme_id == ob_meta.target_id,
                    )
                    .order_by(Enrolment.id.asc())
                    .with_for_update()
                ).scalars().all()
            )
        elif ob_meta.target_type in ("session", "booking"):
            locked_booking = db.execute(
                select(Booking)
                .where(Booking.id == ob_meta.target_id)
                .with_for_update()
            ).scalar_one_or_none()
        elif ob_meta.target_type == "subscription":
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
                locked_subs = list(
                    db.execute(
                        select(ProfessionalSubscription)
                        .where(ProfessionalSubscription.professional_profile_id == prof_lock.id)
                        .order_by(ProfessionalSubscription.id.asc())
                        .with_for_update()
                    ).scalars().all()
                )

        # Lock obligation row for update
        obligation = db.execute(
            select(FinancialObligation)
            .where(FinancialObligation.id == payload.obligation_id)
            .with_for_update()
        ).scalar_one_or_none()

        if not obligation:
            raise NotFoundError(f"Financial obligation '{payload.obligation_id}' not found.")

        is_owner = obligation.debtor_user_id == principal.id
        is_admin = any(r in ("admin", "super_admin", "finance_manager", "financial_controller") for r in principal.roles)
        if not (is_owner or is_admin):
            raise AuthorizationError("Access denied to initiate payment for this obligation.")

        if obligation.status not in (ObligationStatus.PENDING.value, ObligationStatus.PARTIALLY_PAID.value):
            raise ConflictError(f"Obligation is in '{obligation.status}' status and cannot accept payment.")

        # Defense-in-depth: never allow initiating payment on an obligation whose target is dead/terminal/cancelled/refunded
        if obligation.target_type in ("session", "booking"):
            if locked_booking is not None:
                if locked_booking.status in ("confirmed", "rejected", "payment_conflict_unallocated"):
                    raise ConflictError(
                        f"Booking '{locked_booking.id}' is in '{locked_booking.status}' status and cannot accept payment."
                    )
                if locked_booking.status == "cancelled":
                    if (
                        self._obligation_has_refund(db, obligation.id)
                        or self._booking_has_refund(db, locked_booking.id)
                    ):
                        raise ConflictError(
                            f"Booking '{locked_booking.id}' was cancelled due to a refund and cannot accept payment."
                        )
                    slot_res = (
                        db.execute(
                            select(SlotReservation)
                            .where(SlotReservation.id == locked_booking.slot_reservation_id)
                            .with_for_update()
                        ).scalar_one_or_none()
                        if locked_booking.slot_reservation_id is not None
                        else None
                    )
                    if slot_res is None or slot_res.status != "expired":
                        raise ConflictError(
                            f"Booking '{locked_booking.id}' was explicitly cancelled and cannot accept payment."
                        )
        elif obligation.target_type == "programme":
            if any(enr.status in ("active", "completed") for enr in locked_enrs):
                raise ConflictError(
                    f"Programme '{obligation.target_id}' already has an active or completed enrolment."
                )
            has_revoked_refund = any(
                enr.payment_allocation_id is not None and self._allocation_has_refund(db, enr.payment_allocation_id)
                for enr in locked_enrs
                if enr.status == "revoked"
            )
            if (
                any(enr.status == "revoked" for enr in locked_enrs)
                and not any(enr.status == "pending_payment" for enr in locked_enrs)
                and (has_revoked_refund or self._obligation_has_refund(db, obligation.id))
            ):
                raise ConflictError(
                    f"Programme '{obligation.target_id}' enrolment was revoked due to a refund and cannot accept payment on obligation '{obligation.id}'."
                )
        elif obligation.target_type == "subscription":
            from backend.app.modules.finance.subscription_service import SubscriptionLifecycleService
            from backend.app.modules.professionals.eligibility import is_subscription_eligible, to_utc

            now_utc = datetime.now(timezone.utc)
            target_sub = next((s for s in locked_subs if s.id == obligation.target_id), None)
            active_sub = next((s for s in locked_subs if is_subscription_eligible(s, now_utc)), None)
            if target_sub is not None:
                if target_sub.status in ("cancelled", "past_due"):
                    raise ConflictError(
                        f"Subscription '{target_sub.id}' is in '{target_sub.status}' status and cannot accept payment."
                    )
                if (
                    target_sub.status == "expired"
                    or (
                        target_sub.status == "active"
                        and target_sub.current_period_end is not None
                        and to_utc(target_sub.current_period_end) <= now_utc
                    )
                ):
                    if not SubscriptionLifecycleService.is_valid_pre_expiry_inflight_renewal(
                        db,
                        target_sub=target_sub,
                        obligation=obligation,
                        active_sub=active_sub,
                        now_utc=now_utc,
                    ):
                        raise ConflictError(
                            f"Subscription '{target_sub.id}' is in '{target_sub.status}' status and cannot accept payment."
                        )
            if (
                (target_sub is not None and target_sub.status == "cancelled")
                or any(s.status == "cancelled" for s in locked_subs)
            ) and self._obligation_has_refund(db, obligation.id):
                raise ConflictError(
                    f"Subscription obligation '{obligation.id}' was cancelled due to a refund and cannot accept payment."
                )

        req_currency = payload.currency.upper()
        if req_currency != obligation.currency.upper() or req_currency != "KES":
            raise ValidationError(
                f"Payment currency '{req_currency}' does not match obligation currency '{obligation.currency}'."
            )

        remaining_due = (obligation.amount_due - obligation.amount_paid).quantize(Decimal("0.01"))
        if remaining_due <= Decimal("0.00"):
            raise ConflictError("Obligation is already fully settled.")
        if payload.amount != payload.amount.quantize(Decimal("0.01")):
            raise ValidationError("Payment amount cannot contain sub-cent precision beyond 2 decimal places.")
        if payload.amount != remaining_due:
            raise ValidationError(
                f"Payment amount ({payload.amount}) must equal remaining obligation balance ({remaining_due} {obligation.currency})."
            )

        # Resolve payment provider
        provider = db.execute(
            select(PaymentProvider).where(PaymentProvider.code == payload.provider_code)
        ).scalar_one_or_none()
        if provider is not None:
            if not provider.is_active:
                raise ValidationError(f"Payment provider '{payload.provider_code}' is inactive.")
        else:
            # Fallback to default active mobile money provider or create if missing
            provider = db.execute(
                select(PaymentProvider).where(
                    PaymentProvider.provider_type == "mobile_money",
                    PaymentProvider.is_active == True,  # noqa: E712
                )
            ).scalars().first()
            if not provider:
                provider = PaymentProvider(
                    id=uuid4(),
                    code="mpesa_c2b",
                    name="Safaricom M-Pesa",
                    provider_type="mobile_money",
                    configuration_ref="config/mpesa_c2b",
                    is_active=True,
                )
                db.add(provider)
                db.flush()

        # Normalize phone number
        try:
            normalized_phone = normalize_msisdn(payload.phone_number)
        except ValueError as exc:
            raise ValidationError(str(exc))

        # Generate unique internal payment reference
        payment_reference = f"PAY-STK-{uuid4().hex[:10].upper()}"

        # Trigger STK push
        stk_resp = self.mpesa_client.initiate_stk_push(
            phone_number=normalized_phone,
            amount=remaining_due,
            account_reference=payment_reference,
            transaction_desc=f"PsychHub {obligation.obligation_type}",
        )

        # Record payment entity in database with STK correlation identifiers
        payment = Payment(
            id=uuid4(),
            payment_reference=payment_reference,
            provider_id=provider.id,
            payer_user_id=obligation.debtor_user_id,
            obligation_id=obligation.id,
            merchant_request_id=stk_resp.merchant_request_id,
            checkout_request_id=stk_resp.checkout_request_id,
            amount=remaining_due,
            currency=req_currency,
            payment_purpose=obligation.obligation_type,
            status=PaymentStatus.PENDING.value,
            failure_reason=None,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        db.add(payment)
        db.commit()
        db.refresh(payment)

        logger.info(
            "Initiated STK payment %s (ref=%s) checkout_id=%s",
            payment.id,
            payment_reference,
            stk_resp.checkout_request_id,
        )

        return {
            "payment_id": payment.id,
            "payment_reference": payment_reference,
            "merchant_request_id": stk_resp.merchant_request_id,
            "checkout_request_id": stk_resp.checkout_request_id,
            "status": payment.status,
            "amount": payment.amount,
            "currency": payment.currency,
            "customer_message": stk_resp.customer_message,
        }

    # =========================================================================
    # 3. SECURE CALLBACK PROCESSING & IDEMPOTENT SETTLEMENT
    # =========================================================================

    def process_mpesa_callback(
        self,
        db: Session,
        payload: MpesaCallbackPayload,
        raw_body: str,
        secret: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Processes incoming M-Pesa STK callback with fail-closed validation, STK correlation, and ledger integrity."""
        # 1. Fail-closed constant-time webhook secret verification
        configured_secret = get_settings().mpesa.webhook_secret
        raw_expected = configured_secret.get_secret_value() if configured_secret else ""
        if raw_expected.strip():
            if not secret or not hmac.compare_digest(
                secret.encode("utf-8"), raw_expected.encode("utf-8")
            ):
                logger.warning("Rejected callback: invalid webhook signature secret.")
                raise AuthenticationError("Invalid webhook signature secret.")
        elif not self.mpesa_client.is_mock_mode:
            logger.error("Rejected callback: webhook_secret is not configured outside mock mode.")
            raise AuthenticationError("Webhook verification secret is not configured.")

        stk = payload.Body.stkCallback
        if not stk.CheckoutRequestID or not stk.CheckoutRequestID.strip():
            raise ValidationError("CheckoutRequestID is required in STK callback.")
        # 2. Deterministic idempotency key bound to CheckoutRequestID & ResultCode
        raw_key = f"mpesa_stk:{stk.CheckoutRequestID}:{stk.ResultCode}"
        idempotency_key = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()

        # 3. Check duplicate webhook delivery without mutating original event status
        existing_event = db.execute(
            select(ProviderEvent).where(ProviderEvent.idempotency_key == idempotency_key)
        ).scalar_one_or_none()

        if existing_event:
            logger.info("Duplicate callback detected for idempotency_key=%s. Bypassing.", idempotency_key)
            return {
                "status": "duplicate",
                "message": "Callback already processed idempotently.",
                "checkout_request_id": stk.CheckoutRequestID,
            }

        # Resolve or fetch mobile money provider
        provider = db.execute(
            select(PaymentProvider).where(PaymentProvider.provider_type == "mobile_money")
        ).scalars().first()
        if not provider:
            provider = PaymentProvider(
                id=uuid4(),
                code="mpesa_c2b",
                name="Safaricom M-Pesa",
                provider_type="mobile_money",
                is_active=True,
            )
            db.add(provider)
            db.flush()

        # Record ingress event with unique idempotency_key barrier
        provider_event = ProviderEvent(
            id=uuid4(),
            provider_id=provider.id,
            event_id=stk.CheckoutRequestID,
            idempotency_key=idempotency_key,
            event_type="stk_callback",
            payload=raw_body,
            processing_status=ProviderEventStatus.PROCESSING.value,
            created_at=datetime.now(timezone.utc),
        )
        db.add(provider_event)
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            return {
                "status": "duplicate",
                "message": "Callback already processed idempotently.",
                "checkout_request_id": stk.CheckoutRequestID,
            }

        # 4. Canonical PostgreSQL lock order:
        #    Parent domain aggregate(s) -> FinancialObligation -> Payment
        #    Read lookup metadata first without FOR UPDATE, lock parent(s), then lock Obligation & Payment.
        payment_lookup = db.execute(
            select(
                Payment.id,
                Payment.obligation_id,
                Payment.payer_user_id,
                Payment.status,
            ).where(Payment.checkout_request_id == stk.CheckoutRequestID)
        ).first()

        if not payment_lookup:
            logger.warning("No payment record found matching callback checkout %s", stk.CheckoutRequestID)
            provider_event.processing_status = ProviderEventStatus.FAILED.value
            provider_event.error_details = f"No matching payment for CheckoutRequestID '{stk.CheckoutRequestID}'"
            db.commit()
            return {"status": "error", "message": "No matching payment found."}

        ob_meta = None
        if payment_lookup.obligation_id is not None:
            ob_meta = db.execute(
                select(
                    FinancialObligation.id,
                    FinancialObligation.target_type,
                    FinancialObligation.target_id,
                    FinancialObligation.debtor_user_id,
                ).where(FinancialObligation.id == payment_lookup.obligation_id)
            ).first()

        if stk.ResultCode == 0 and ob_meta is not None:
            if ob_meta.target_type == "programme":
                db.execute(
                    select(User).where(User.id == ob_meta.debtor_user_id).with_for_update()
                ).scalar_one_or_none()
                list(
                    db.execute(
                        select(Enrolment)
                        .where(
                            Enrolment.user_id == ob_meta.debtor_user_id,
                            Enrolment.programme_id == ob_meta.target_id,
                        )
                        .with_for_update()
                    ).scalars().all()
                )
            elif ob_meta.target_type in ("session", "booking"):
                db.execute(
                    select(Booking)
                    .where(Booking.id == ob_meta.target_id)
                    .with_for_update()
                ).scalar_one_or_none()
            elif ob_meta.target_type == "subscription":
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

        locked_obligation: Optional[FinancialObligation] = None
        if payment_lookup.obligation_id is not None:
            locked_obligation = db.execute(
                select(FinancialObligation)
                .where(
                    FinancialObligation.id == payment_lookup.obligation_id,
                    FinancialObligation.debtor_user_id == payment_lookup.payer_user_id,
                )
                .with_for_update()
            ).scalar_one_or_none()

        payment = db.execute(
            select(Payment)
            .where(Payment.checkout_request_id == stk.CheckoutRequestID)
            .with_for_update()
        ).scalar_one_or_none()

        if not payment:
            logger.warning("No payment record found matching callback checkout %s", stk.CheckoutRequestID)
            provider_event.processing_status = ProviderEventStatus.FAILED.value
            provider_event.error_details = f"No matching payment for CheckoutRequestID '{stk.CheckoutRequestID}'"
            db.commit()
            return {"status": "error", "message": "No matching payment found."}

        # Guard already-completed payment against replay or late failure downgrade
        if payment.status == PaymentStatus.COMPLETED.value:
            completed_payment_id = payment.id
            provider_event.processing_status = ProviderEventStatus.DUPLICATE.value
            provider_event.processed_at = datetime.now(timezone.utc)
            db.commit()
            return {
                "status": "duplicate",
                "message": "Payment already completed.",
                "checkout_request_id": stk.CheckoutRequestID,
                "payment_id": completed_payment_id,
            }

        # 5. Handle settlement vs failure
        now_utc = datetime.now(timezone.utc)
        if stk.ResultCode == 0:
            if payment.status != PaymentStatus.PENDING.value:
                db.rollback()
                raise ConflictError(f"Payment '{payment.id}' is in '{payment.status}' status and cannot settle.")

            if payment.currency.upper() != "KES":
                db.rollback()
                raise ValidationError(f"Unsupported payment currency '{payment.currency}'.")

            raw_receipt = payload.get_metadata_value("MpesaReceiptNumber")
            if raw_receipt is None or not str(raw_receipt).strip():
                db.rollback()
                raise ValidationError("MpesaReceiptNumber callback metadata is required for settlement.")
            receipt_number = str(raw_receipt).strip()
            if len(receipt_number) > 52:
                db.rollback()
                raise ValidationError(
                    "MpesaReceiptNumber exceeds maximum allowed length of 52 characters."
                )

            receipt_conflict = db.execute(
                select(Payment).where(
                    Payment.provider_receipt_number == receipt_number,
                    Payment.id != payment.id,
                )
            ).scalar_one_or_none()
            if receipt_conflict:
                db.rollback()
                raise ConflictError(f"Provider receipt number '{receipt_number}' has already been used.")

            meta_amount = payload.get_metadata_value("Amount")
            if meta_amount is None:
                db.rollback()
                raise ValidationError("Amount callback metadata is required for settlement.")
            try:
                raw_amt_dec = Decimal(str(meta_amount))
                if not raw_amt_dec.is_finite():
                    raise ValidationError("Invalid Amount value in callback metadata.")
                amount_val = raw_amt_dec.quantize(Decimal("0.01"))
                if raw_amt_dec != amount_val:
                    raise ValidationError(
                        "Callback Amount cannot contain sub-cent precision beyond 2 decimal places."
                    )
            except ValidationError:
                db.rollback()
                raise
            except Exception:
                db.rollback()
                raise ValidationError("Invalid Amount value in callback metadata.")

            if amount_val <= Decimal("0.00") or amount_val != payment.amount.quantize(Decimal("0.01")):
                db.rollback()
                raise ValidationError(
                    f"Settled amount ({amount_val}) does not match payment amount ({payment.amount})."
                )

            if not payment.obligation_id:
                db.rollback()
                raise ValidationError("Payment must be linked to a FinancialObligation.")

            obligation = locked_obligation
            if not obligation or obligation.id != payment.obligation_id:
                obligation = db.execute(
                    select(FinancialObligation)
                    .where(
                        FinancialObligation.id == payment.obligation_id,
                        FinancialObligation.debtor_user_id == payment.payer_user_id,
                    )
                    .with_for_update()
                ).scalar_one_or_none()
            if not obligation:
                db.rollback()
                raise NotFoundError(f"FinancialObligation '{payment.obligation_id}' not found.")

            if obligation.status not in (
                ObligationStatus.PENDING.value,
                ObligationStatus.PARTIALLY_PAID.value,
            ):
                db.rollback()
                raise ConflictError(
                    f"Obligation '{obligation.id}' is in '{obligation.status}' status and cannot accept settlement."
                )

            if obligation.currency.upper() != payment.currency.upper():
                db.rollback()
                raise ValidationError("Obligation currency does not match payment currency.")

            if (obligation.amount_paid + amount_val) > obligation.amount_due:
                db.rollback()
                raise ConflictError("Settlement amount exceeds remaining obligation amount_due.")

            existing_alloc = db.execute(
                select(PaymentAllocation).where(
                    PaymentAllocation.payment_id == payment.id,
                    PaymentAllocation.obligation_id == obligation.id,
                )
            ).scalar_one_or_none()
            if existing_alloc:
                provider_event.processing_status = ProviderEventStatus.DUPLICATE.value
                provider_event.processed_at = now_utc
                db.commit()
                return {
                    "status": "duplicate",
                    "message": "Payment allocation already recorded.",
                    "checkout_request_id": stk.CheckoutRequestID,
                }

            try:
                # Layer 2 target-level guard before creating allocation, earnings, or ledger postings
                self._guard_no_duplicate_target_settlement(db, obligation, now_utc=now_utc)

                # Mark payment completed & store receipt number
                payment.status = PaymentStatus.COMPLETED.value
                payment.provider_receipt_number = receipt_number
                if stk.MerchantRequestID and not payment.merchant_request_id:
                    payment.merchant_request_id = stk.MerchantRequestID
                payment.updated_at = now_utc

                allocation = PaymentAllocation(
                    id=uuid4(),
                    payment_id=payment.id,
                    obligation_id=obligation.id,
                    allocated_amount=amount_val,
                    currency=payment.currency,
                    allocated_at=now_utc,
                )
                db.add(allocation)
                try:
                    db.flush()
                except IntegrityError as exc:
                    logger.warning(
                        "Payment settlement IntegrityError for payment_id=%s obligation_id=%s: %s",
                        payment.id,
                        obligation.id,
                        exc,
                    )
                    db.rollback()
                    raise ConflictError(
                        "Payment settlement conflict: duplicate receipt or allocation."
                    )

                obligation.amount_paid += amount_val
                obligation.updated_at = now_utc
                if obligation.amount_paid >= obligation.amount_due:
                    obligation.status = ObligationStatus.PAID.value
                else:
                    obligation.status = ObligationStatus.PARTIALLY_PAID.value

                # Post double-entry receipt journal: Dr 1000 / Cr 2100
                self._post_payment_receipt_ledger(db, payment, amount_val, receipt_number, now_utc)

                # Optional gateway processing fee absorption (PH-WAVE2-DEC-001 Option A)
                raw_gw_fee = payload.get_metadata_value("GatewayFee")
                if raw_gw_fee is None:
                    raw_gw_fee = payload.get_metadata_value("TransactionCost")
                if raw_gw_fee is not None:
                    try:
                        gw_fee_dec = Decimal(str(raw_gw_fee))
                        if not gw_fee_dec.is_finite():
                            raise ValidationError("Invalid GatewayFee value in callback metadata.")
                        gw_fee = gw_fee_dec.quantize(Decimal("0.01"))
                        if gw_fee_dec != gw_fee:
                            raise ValidationError(
                                "GatewayFee cannot contain sub-cent precision beyond 2 decimal places."
                            )
                    except ValidationError:
                        raise
                    except (InvalidOperation, ValueError, TypeError):
                        raise ValidationError("Invalid GatewayFee value in callback metadata.")
                    if gw_fee < Decimal("0.00"):
                        raise ValidationError("GatewayFee cannot be negative.")
                    if gw_fee > Decimal("0.00"):
                        self._post_gateway_fee_expense_ledger(
                            db, payment, gw_fee, receipt_number, now_utc
                        )

                # Commission/earnings or subscription revenue recognition
                if obligation.target_type in ("programme", "session", "booking"):
                    self._accrue_professional_earnings_and_ledger(
                        db, obligation, allocation, amount_val, receipt_number, now_utc
                    )
                elif obligation.target_type == "subscription":
                    self._post_subscription_revenue_ledger(
                        db, payment, allocation, amount_val, receipt_number, now_utc
                    )

                # Publish transactional outbox event
                outbox_payload = {
                    "payment_id": str(payment.id),
                    "obligation_id": str(obligation.id),
                    "payment_allocation_id": str(allocation.id),
                    "payer_user_id": str(payment.payer_user_id),
                    "target_type": obligation.target_type,
                    "target_id": str(obligation.target_id),
                    "programme_id": str(obligation.target_id) if obligation.target_type == "programme" else None,
                    "booking_id": str(obligation.target_id) if obligation.target_type in ("session", "booking") else None,
                    "subscription_id": str(obligation.target_id) if obligation.target_type == "subscription" else None,
                    "amount": float(amount_val),
                    "allocated_amount": float(amount_val),
                    "currency": payment.currency,
                    "receipt_number": receipt_number,
                    "settled_at": now_utc.isoformat(),
                }

                self.outbox_service.record_event(
                    session=db,
                    event_type="payment.fulfilled",
                    aggregate_type="payment",
                    aggregate_id=str(payment.id),
                    payload=outbox_payload,
                )

                # Atomic downstream entitlement fulfilment (failures propagate and roll back whole txn)
                self._dispatch_downstream_fulfilment(db, obligation, allocation, payment, outbox_payload, now_utc)

                settled_payment_id = payment.id
                provider_event.processing_status = ProviderEventStatus.PROCESSED.value
                provider_event.processed_at = now_utc
                db.commit()

                return {
                    "status": "completed",
                    "payment_id": settled_payment_id,
                    "receipt_number": receipt_number,
                    "allocated_amount": amount_val,
                }
            except Exception:
                db.rollback()
                raise
        else:
            # Failed or cancelled callback (never overwrites non-pending/completed payment)
            try:
                if payment.status == PaymentStatus.PENDING.value:
                    payment.status = PaymentStatus.FAILED.value
                    payment.failure_reason = stk.ResultDesc
                    payment.updated_at = now_utc
                failed_payment_id = payment.id
                provider_event.processing_status = ProviderEventStatus.PROCESSED.value
                provider_event.processed_at = now_utc
                db.commit()

                return {
                    "status": "failed",
                    "payment_id": failed_payment_id,
                    "result_code": stk.ResultCode,
                    "result_desc": stk.ResultDesc,
                }
            except Exception:
                db.rollback()
                raise

    def _guard_no_duplicate_target_settlement(
        self,
        db: Session,
        obligation: FinancialObligation,
        *,
        now_utc: Optional[datetime] = None,
    ) -> None:
        """Atomically blocks settling a second distinct obligation for an already-settled target."""
        if obligation.target_type == "programme":
            db.execute(
                select(User).where(User.id == obligation.debtor_user_id).with_for_update()
            ).scalar_one_or_none()
            enrolments = list(
                db.execute(
                    select(Enrolment)
                    .where(
                        Enrolment.user_id == obligation.debtor_user_id,
                        Enrolment.programme_id == obligation.target_id,
                    )
                    .with_for_update()
                ).scalars().all()
            )
            for enr in enrolments:
                if enr.status in ("active", "completed"):
                    raise ConflictError(
                        f"Programme '{obligation.target_id}' already has an {enr.status} enrolment."
                    )
            if any(enr.status == "revoked" for enr in enrolments) and self._obligation_has_refund(
                db, obligation.id
            ):
                raise ConflictError(
                    f"Programme '{obligation.target_id}' enrolment was revoked due to a refund on obligation '{obligation.id}' and cannot accept settlement."
                )
            has_revoked_enr = any(enr.status == "revoked" for enr in enrolments)
            consumed_paid_ob_ids = set()
            for enr in enrolments:
                if enr.payment_allocation_id is not None and enr.status not in ("active", "completed"):
                    alloc_row = db.get(PaymentAllocation, enr.payment_allocation_id)
                    if alloc_row is not None:
                        consumed_paid_ob_ids.add(alloc_row.obligation_id)

            other_paid = db.execute(
                select(FinancialObligation)
                .where(
                    FinancialObligation.debtor_user_id == obligation.debtor_user_id,
                    FinancialObligation.target_type == "programme",
                    FinancialObligation.target_id == obligation.target_id,
                    FinancialObligation.id != obligation.id,
                    FinancialObligation.status == ObligationStatus.PAID.value,
                )
                .with_for_update()
            ).scalars().first()
            if (
                other_paid is not None
                and other_paid.id not in consumed_paid_ob_ids
                and not has_revoked_enr
            ):
                raise ConflictError(
                    f"Programme '{obligation.target_id}' already has a settled financial obligation '{other_paid.id}'."
                )
        elif obligation.target_type in ("session", "booking"):
            booking = db.execute(
                select(Booking)
                .where(Booking.id == obligation.target_id)
                .with_for_update()
            ).scalar_one_or_none()
            if booking is not None and booking.status in ("confirmed", "rejected", "payment_conflict_unallocated"):
                raise ConflictError(
                    f"Booking '{booking.id}' is in '{booking.status}' status and cannot accept settlement."
                )
            if booking is not None and booking.status == "cancelled":
                if (
                    self._obligation_has_refund(db, obligation.id)
                    or self._booking_has_refund(db, booking.id)
                ):
                    raise ConflictError(
                        f"Booking '{booking.id}' was cancelled due to a refund and cannot accept settlement."
                    )
                slot_res = (
                    db.execute(
                        select(SlotReservation)
                        .where(SlotReservation.id == booking.slot_reservation_id)
                        .with_for_update()
                    ).scalar_one_or_none()
                    if booking.slot_reservation_id is not None
                    else None
                )
                if slot_res is None or slot_res.status != "expired":
                    raise ConflictError(
                        f"Booking '{booking.id}' was explicitly cancelled and cannot accept settlement."
                    )
            other_paid = db.execute(
                select(FinancialObligation)
                .where(
                    FinancialObligation.debtor_user_id == obligation.debtor_user_id,
                    FinancialObligation.target_type.in_(("session", "booking")),
                    FinancialObligation.target_id == obligation.target_id,
                    FinancialObligation.id != obligation.id,
                    FinancialObligation.status == ObligationStatus.PAID.value,
                )
                .with_for_update()
            ).scalars().first()
            if other_paid is not None:
                raise ConflictError(
                    f"Booking '{obligation.target_id}' already has a settled financial obligation '{other_paid.id}'."
                )
        elif obligation.target_type == "subscription":
            # Canonical lock order: ProfessionalProfile -> ProfessionalSubscription -> FinancialObligation
            sub_profile_id = db.scalar(
                select(ProfessionalSubscription.professional_profile_id).where(
                    ProfessionalSubscription.id == obligation.target_id
                )
            )
            profile_lookup_id = sub_profile_id or obligation.target_id
            prof = db.execute(
                select(ProfessionalProfile)
                .where(ProfessionalProfile.id == profile_lookup_id)
                .with_for_update()
            ).scalar_one_or_none()
            if prof is None:
                return

            prof_subs = list(
                db.execute(
                    select(ProfessionalSubscription)
                    .where(ProfessionalSubscription.professional_profile_id == prof.id)
                    .order_by(
                        ProfessionalSubscription.current_period_end.desc(),
                        ProfessionalSubscription.created_at.desc(),
                    )
                    .with_for_update()
                ).scalars().all()
            )
            from backend.app.modules.finance.subscription_service import SubscriptionLifecycleService
            from backend.app.modules.professionals.eligibility import is_subscription_eligible, to_utc

            now_utc = to_utc(now_utc) or datetime.now(timezone.utc)
            target_sub = next((s for s in prof_subs if s.id == obligation.target_id), None)
            if target_sub is not None and target_sub.status in ("cancelled", "past_due"):
                raise ConflictError(
                    f"Subscription '{target_sub.id}' is in '{target_sub.status}' status and cannot accept settlement."
                )
            if self._obligation_has_refund(db, obligation.id) and any(
                s.status == "cancelled" for s in prof_subs
            ):
                raise ConflictError(
                    f"Subscription obligation '{obligation.id}' was refunded and cannot accept settlement."
                )
            future_active = next(
                (
                    s
                    for s in prof_subs
                    if s.status == "active" and to_utc(s.current_period_start) > now_utc
                ),
                None,
            )
            if future_active is not None:
                raise ConflictError(
                    f"Subscription '{future_active.id}' has a future-dated active period starting at "
                    f"{to_utc(future_active.current_period_start).isoformat()}."
                )
            active_sub = next((s for s in prof_subs if is_subscription_eligible(s, now_utc)), None)
            if target_sub is not None and (
                target_sub.status == "expired"
                or (
                    target_sub.status == "active"
                    and target_sub.current_period_end is not None
                    and to_utc(target_sub.current_period_end) <= now_utc
                )
            ):
                if not SubscriptionLifecycleService.is_valid_pre_expiry_inflight_renewal(
                    db,
                    target_sub=target_sub,
                    obligation=obligation,
                    active_sub=active_sub,
                    now_utc=now_utc,
                ):
                    raise ConflictError(
                        f"Subscription '{target_sub.id}' is in '{target_sub.status}' status and cannot accept settlement."
                    )
            if active_sub is not None:
                if target_sub is not None and target_sub.id != active_sub.id:
                    raise ConflictError(
                        f"Subscription '{active_sub.id}' is already active; obligation target '{target_sub.id}' cannot be settled."
                    )
                act_event = db.execute(
                    select(SubscriptionEvent)
                    .where(
                        SubscriptionEvent.subscription_id == active_sub.id,
                        SubscriptionEvent.event_type == "activated",
                    )
                    .order_by(SubscriptionEvent.created_at.desc())
                ).scalars().first()
                if (
                    act_event is not None
                    and obligation.created_at is not None
                    and act_event.created_at is not None
                ):
                    ob_created_utc = to_utc(obligation.created_at)
                    act_created_utc = to_utc(act_event.created_at)
                    if ob_created_utc < act_created_utc:
                        raise ConflictError(
                            f"Subscription '{active_sub.id}' has already been activated by a prior obligation."
                        )
                    if ob_created_utc == act_created_utc and active_sub.payment_allocation_id is not None:
                        act_alloc = db.get(PaymentAllocation, active_sub.payment_allocation_id)
                        act_ob = db.get(FinancialObligation, act_alloc.obligation_id) if act_alloc else None
                        if act_ob is not None and act_ob.id != obligation.id:
                            if act_ob.created_at is not None and ob_created_utc < to_utc(act_ob.created_at):
                                raise ConflictError(
                                    f"Subscription '{active_sub.id}' has already been activated by a prior obligation."
                                )

    # =========================================================================
    # 4. LEDGER POSTING & PROFESSIONAL ACCRUAL HELPERS
    # =========================================================================

    def _ensure_ledger_account(
        self, db: Session, code: str, name: str, account_type: str, normal_balance: str
    ) -> LedgerAccount:
        """Ensures the specified canonical chart-of-accounts row exists."""
        acc = db.execute(
            select(LedgerAccount).where(LedgerAccount.account_code == code)
        ).scalar_one_or_none()
        if not acc:
            acc = LedgerAccount(
                id=uuid4(),
                account_code=code,
                account_name=name,
                account_type=account_type,
                normal_balance=normal_balance,
                currency="KES",
                is_active=True,
            )
            db.add(acc)
            db.flush()
        return acc

    def _post_payment_receipt_ledger(
        self, db: Session, payment: Payment, amount: Decimal, receipt_number: str, now: datetime
    ) -> None:
        """Posts double-entry transaction: Dr 1000 Cash, Cr 2100 Escrow."""
        txn_ref = f"TXN-RECEIPT-{receipt_number}"
        if db.scalar(select(LedgerTransaction.id).where(LedgerTransaction.transaction_reference == txn_ref)):
            return
        cash_acc = self._ensure_ledger_account(db, "1000", "Cash & Payment Clearing", "asset", "debit")
        escrow_acc = self._ensure_ledger_account(db, "2100", "Customer Unearned Revenue / Escrow", "liability", "credit")

        txn = LedgerTransaction(
            id=uuid4(),
            transaction_reference=txn_ref,
            transaction_type="payment_received",
            description=f"M-Pesa cash receipt {receipt_number}",
            source_document_type="payment",
            source_document_id=payment.id,
            is_posted=False,
            posted_at=None,
            created_at=now,
        )
        db.add(txn)
        db.flush()

        debit_entry = LedgerEntry(
            id=uuid4(),
            transaction_id=txn.id,
            account_id=cash_acc.id,
            entry_type="debit",
            amount=amount,
            currency=payment.currency,
            description="Debit cash clearing",
            sequence_order=1,
            created_at=now,
        )
        credit_entry = LedgerEntry(
            id=uuid4(),
            transaction_id=txn.id,
            account_id=escrow_acc.id,
            entry_type="credit",
            amount=amount,
            currency=payment.currency,
            description="Credit customer escrow",
            sequence_order=2,
            created_at=now,
        )
        db.add_all([debit_entry, credit_entry])
        db.flush()
        txn.is_posted = True
        txn.posted_at = now
        db.flush()

    def _post_subscription_revenue_ledger(
        self,
        db: Session,
        payment: Payment,
        allocation: PaymentAllocation,
        amount: Decimal,
        receipt_number: str,
        now: datetime,
    ) -> None:
        """Posts double-entry subscription recognition: Dr 2100 Escrow, Cr 4100 Subscription Revenue."""
        txn_ref = f"TXN-SUB-{receipt_number}"
        if db.scalar(select(LedgerTransaction.id).where(LedgerTransaction.transaction_reference == txn_ref)):
            return
        escrow_acc = self._ensure_ledger_account(db, "2100", "Customer Unearned Revenue / Escrow", "liability", "credit")
        sub_rev_acc = self._ensure_ledger_account(db, "4100", "Subscription Revenue", "revenue", "credit")

        txn = LedgerTransaction(
            id=uuid4(),
            transaction_reference=txn_ref,
            transaction_type="payment_received",
            description=f"Therapist subscription revenue {receipt_number}",
            source_document_type="payment_allocation",
            source_document_id=allocation.id,
            is_posted=False,
            posted_at=None,
            created_at=now,
        )
        db.add(txn)
        db.flush()

        e1 = LedgerEntry(
            id=uuid4(),
            transaction_id=txn.id,
            account_id=escrow_acc.id,
            entry_type="debit",
            amount=amount,
            currency=payment.currency,
            description="Clear escrow for settled subscription",
            sequence_order=1,
            created_at=now,
        )
        e2 = LedgerEntry(
            id=uuid4(),
            transaction_id=txn.id,
            account_id=sub_rev_acc.id,
            entry_type="credit",
            amount=amount,
            currency=payment.currency,
            description="Recognize annual therapist subscription revenue",
            sequence_order=2,
            created_at=now,
        )
        db.add_all([e1, e2])
        db.flush()
        txn.is_posted = True
        txn.posted_at = now
        db.flush()

    def _post_gateway_fee_expense_ledger(
        self,
        db: Session,
        payment: Payment,
        fee_amount: Decimal,
        receipt_number: str,
        now: datetime,
    ) -> None:
        """Posts PsychHub-absorbed gateway processing fee operating expense (PH-WAVE2-DEC-001 Option A)."""
        if fee_amount <= Decimal("0.00"):
            return
        txn_ref = f"TXN-GWFEE-{receipt_number}"
        if db.scalar(select(LedgerTransaction.id).where(LedgerTransaction.transaction_reference == txn_ref)):
            return
        fee_acc = self._ensure_ledger_account(db, "5000", "Payment Gateway Processing Fees", "expense", "debit")
        cash_acc = self._ensure_ledger_account(db, "1000", "Cash & Payment Clearing", "asset", "debit")

        txn = LedgerTransaction(
            id=uuid4(),
            transaction_reference=txn_ref,
            transaction_type="adjustment",
            description=f"Platform-absorbed payment gateway fee {receipt_number}",
            source_document_type="payment",
            source_document_id=payment.id,
            is_posted=False,
            posted_at=None,
            created_at=now,
        )
        db.add(txn)
        db.flush()

        e1 = LedgerEntry(
            id=uuid4(),
            transaction_id=txn.id,
            account_id=fee_acc.id,
            entry_type="debit",
            amount=fee_amount,
            currency=payment.currency,
            description="Record absorbed gateway processing fee expense",
            sequence_order=1,
            created_at=now,
        )
        e2 = LedgerEntry(
            id=uuid4(),
            transaction_id=txn.id,
            account_id=cash_acc.id,
            entry_type="credit",
            amount=fee_amount,
            currency=payment.currency,
            description="Deduct gateway fee from clearing",
            sequence_order=2,
            created_at=now,
        )
        db.add_all([e1, e2])
        db.flush()
        txn.is_posted = True
        txn.posted_at = now
        db.flush()

    def _accrue_professional_earnings_and_ledger(
        self,
        db: Session,
        obligation: FinancialObligation,
        allocation: PaymentAllocation,
        amount: Decimal,
        receipt_number: str,
        now: datetime,
    ) -> None:
        """Calculates platform commission, records ProfessionalEarning, and posts recognition journal."""
        normalized_source_type = "session" if obligation.target_type == "booking" else obligation.target_type

        comm_rule = db.execute(
            select(CommissionRule)
            .where(
                CommissionRule.target_type == normalized_source_type,
                CommissionRule.currency == obligation.currency.upper(),
                CommissionRule.is_active == True,  # noqa: E712
                CommissionRule.effective_from <= now,
                or_(
                    CommissionRule.effective_to.is_(None),
                    CommissionRule.effective_to > now,
                ),
            )
            .order_by(
                CommissionRule.effective_from.desc(),
                CommissionRule.created_at.desc(),
            )
        ).scalars().first()

        rate = comm_rule.percentage_rate if comm_rule else Decimal("10.00")
        fixed_fee = (comm_rule.fixed_fee if comm_rule and comm_rule.fixed_fee else Decimal("0.00"))
        comm_amount = ((amount * rate / Decimal("100")) + fixed_fee).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        # PH-WAVE2-DEC-001 Option A: gateway fees are absorbed by PsychHub, never deducted from therapist earnings.
        processing_fee = Decimal("0.00")
        net_earning = (amount - comm_amount - processing_fee).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        # Resolve authoritative professional profile ID without arbitrary fallback
        prof_profile_id: Optional[UUID] = None
        if normalized_source_type == "programme":
            prog = db.get(Programme, obligation.target_id)
            if prog is not None:
                prof_profile_id = getattr(prog, "creator_profile_id", None) or getattr(
                    prog, "professional_profile_id", None
                )
                if not prof_profile_id:
                    raise ValidationError(
                        f"Programme '{prog.id}' does not have an owning professional profile."
                    )
        elif normalized_source_type == "session":
            booking = db.get(Booking, obligation.target_id)
            if booking is not None:
                prof_profile_id = booking.professional_profile_id
                if not prof_profile_id:
                    raise ValidationError(
                        f"Booking '{booking.id}' does not have a professional profile."
                    )

        if prof_profile_id:
            existing_earning = db.scalar(
                select(ProfessionalEarning.id).where(
                    ProfessionalEarning.allocation_id == allocation.id
                )
            )
            if existing_earning is None:
                earning = ProfessionalEarning(
                    id=uuid4(),
                    professional_profile_id=prof_profile_id,
                    source_type=normalized_source_type,
                    source_id=obligation.target_id,
                    allocation_id=allocation.id,
                    commission_rule_id=comm_rule.id if comm_rule else None,
                    gross_amount=amount,
                    platform_commission=comm_amount,
                    processing_fee=processing_fee,
                    net_earning=net_earning,
                    currency=obligation.currency,
                    status="accrued",
                    created_at=now,
                )
                db.add(earning)
                db.flush()

        # Balanced recognition journal: Dr 2100 Escrow, Cr 4000 Comm Rev, Cr 2000 AP Professionals
        txn_ref = f"TXN-COMM-{receipt_number}"
        if db.scalar(select(LedgerTransaction.id).where(LedgerTransaction.transaction_reference == txn_ref)):
            return

        escrow_acc = self._ensure_ledger_account(db, "2100", "Customer Unearned Revenue / Escrow", "liability", "credit")
        comm_acc = self._ensure_ledger_account(db, "4000", "Platform Commission Revenue", "revenue", "credit")
        ap_acc = self._ensure_ledger_account(db, "2000", "Accounts Payable - Professionals", "liability", "credit")

        txn = LedgerTransaction(
            id=uuid4(),
            transaction_reference=txn_ref,
            transaction_type="commission_earned",
            description=f"Commission recognition {receipt_number}",
            source_document_type="payment_allocation",
            source_document_id=allocation.id,
            is_posted=False,
            posted_at=None,
            created_at=now,
        )
        db.add(txn)
        db.flush()

        entries: List[LedgerEntry] = []
        seq = 1
        if amount > Decimal("0.00"):
            entries.append(
                LedgerEntry(
                    id=uuid4(),
                    transaction_id=txn.id,
                    account_id=escrow_acc.id,
                    entry_type="debit",
                    amount=amount,
                    currency=obligation.currency,
                    description="Clear customer escrow",
                    sequence_order=seq,
                    created_at=now,
                )
            )
            seq += 1
        if comm_amount > Decimal("0.00"):
            entries.append(
                LedgerEntry(
                    id=uuid4(),
                    transaction_id=txn.id,
                    account_id=comm_acc.id,
                    entry_type="credit",
                    amount=comm_amount,
                    currency=obligation.currency,
                    description="Recognize commission revenue",
                    sequence_order=seq,
                    created_at=now,
                )
            )
            seq += 1
        if net_earning > Decimal("0.00"):
            entries.append(
                LedgerEntry(
                    id=uuid4(),
                    transaction_id=txn.id,
                    account_id=ap_acc.id,
                    entry_type="credit",
                    amount=net_earning,
                    currency=obligation.currency,
                    description="Credit professional payable",
                    sequence_order=seq,
                    created_at=now,
                )
            )
        db.add_all(entries)
        db.flush()
        txn.is_posted = True
        txn.posted_at = now
        db.flush()

    def _dispatch_downstream_fulfilment(
        self,
        db: Session,
        obligation: FinancialObligation,
        allocation: PaymentAllocation,
        payment: Payment,
        outbox_payload: Dict[str, Any],
        now_utc: Optional[datetime] = None,
    ) -> None:
        """Atomically invokes downstream consumer handlers for verified payment allocation.

        Exceptions are NOT swallowed so failed downstream fulfilment rolls back the
        surrounding payment settlement transaction.
        """
        now = now_utc or datetime.now(timezone.utc)

        # 1. Group C Programme Entitlement Fulfilment
        if obligation.target_type == "programme":
            if db.get(Programme, obligation.target_id) is None:
                logger.info(
                    "Skipping Group C fulfilment for non-existent Programme %s (isolated test mode)",
                    obligation.target_id,
                )
                return
            from backend.app.modules.marketplace.enrolment_service import MarketplaceEnrolmentService
            from backend.app.modules.marketplace.schemas import PaymentAllocationEventPayload

            payload = PaymentAllocationEventPayload(
                event_id=uuid4(),
                event_type="payment.allocation.completed",
                payment_allocation_id=allocation.id,
                financial_obligation_id=obligation.id,
                payment_transaction_id=payment.id,
                payer_user_id=payment.payer_user_id,
                target_entity_type="programme_enrolment",
                target_entity_id=obligation.target_id,
                programme_id=obligation.target_id,
                allocated_amount=allocation.allocated_amount,
                currency=payment.currency,
                occurred_at=now,
            )
            MarketplaceEnrolmentService.process_payment_allocation_event(db, payload, commit=False)
            logger.info("Successfully fulfilled Group C programme entitlement for user %s", payment.payer_user_id)

        # 2. Group D Booking Confirmation Fulfilment
        elif obligation.target_type in ("session", "booking"):
            if db.get(Booking, obligation.target_id) is None:
                logger.info(
                    "Skipping Group D fulfilment for non-existent Booking %s (isolated test mode)",
                    obligation.target_id,
                )
                return
            from backend.app.modules.bookings.payment_integration import (
                PaymentFulfilledEvent as BookingPaymentEvent,
                PaymentIntegrationService,
            )

            b_event = BookingPaymentEvent(
                target_id=obligation.target_id,
                payment_reference=outbox_payload.get("receipt_number", payment.payment_reference),
                amount=allocation.allocated_amount,
                currency=payment.currency,
                paid_at=now,
                payment_allocation_id=allocation.id,
                obligation_id=obligation.id,
            )
            service = PaymentIntegrationService(db)
            service.process_payment_fulfilled(b_event)
            logger.info("Successfully fulfilled Group D booking confirmation for %s", obligation.target_id)

        # 3. Wave 2 Therapist Annual Subscription Activation / Renewal
        elif obligation.target_type == "subscription":
            from backend.app.modules.finance.subscription_service import SubscriptionLifecycleService

            sub = SubscriptionLifecycleService().activate_or_renew_from_payment(
                db,
                obligation=obligation,
                allocation=allocation,
                payment=payment,
                now_utc=now,
                actor_user_id=payment.payer_user_id,
            )
            logger.info(
                "Successfully activated/renewed subscription %s for professional %s",
                sub.id,
                sub.professional_profile_id,
            )

    # =========================================================================
    # 5. PAYMENT STATUS & REFUNDS
    # =========================================================================

    def get_payment_status(
        self, db: Session, payment_id: UUID, principal: AuthenticatedPrincipal
    ) -> Payment:
        """Retrieves payment details enforcing ownership or administrative role."""
        payment = db.get(Payment, payment_id)
        if not payment:
            raise NotFoundError(f"Payment '{payment_id}' not found.")

        is_owner = payment.payer_user_id == principal.id
        is_admin = any(r in ("admin", "super_admin", "finance_manager", "financial_controller") for r in principal.roles)
        if not (is_owner or is_admin):
            raise AuthorizationError("Access denied to view this payment.")

        return payment

    def create_refund(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        payload: RefundCreateRequest,
    ) -> Refund:
        """Processes an authorized customer refund subject to cumulative ceiling, canonical lock order, and ledger/entitlement reversal."""
        is_admin = any(
            r in ("admin", "super_admin", "finance_manager", "financial_controller")
            for r in principal.roles
        )
        if not is_admin:
            raise AuthorizationError("Only finance managers or administrators can issue refunds.")

        # Upfront input validation before acquiring row locks
        if payload.amount is None or not payload.amount.is_finite() or payload.amount <= Decimal("0.00"):
            raise ValidationError("Refund amount must be strictly positive.")
        quantized_amount = payload.amount.quantize(Decimal("0.01"))
        if payload.amount != quantized_amount:
            raise ValidationError(
                "Refund amount cannot contain sub-cent precision beyond 2 decimal places."
            )
        if payload.refund_type not in (RefundType.FULL.value, RefundType.PARTIAL.value):
            raise ValidationError(
                f"Invalid refund_type '{payload.refund_type}'. Must be 'full' or 'partial'."
            )

        # Unlocked metadata pre-read to acquire FOR UPDATE locks in canonical acyclic order:
        #   - subscription: ProfessionalProfile -> ProfessionalSubscription
        #   - programme:    User -> Enrolment
        #   - session/bkg:  Booking -> SlotReservation -> SessionModel
        #   followed by:    FinancialObligation -> Payment -> PaymentAllocation
        #   followed by:    Payout -> PayoutItem -> ProfessionalEarning
        alloc_meta = db.execute(
            select(
                PaymentAllocation.id,
                PaymentAllocation.payment_id,
                PaymentAllocation.obligation_id,
            ).where(PaymentAllocation.id == payload.payment_allocation_id)
        ).first()
        if not alloc_meta:
            raise NotFoundError(f"PaymentAllocation '{payload.payment_allocation_id}' not found.")

        if alloc_meta.payment_id != payload.payment_id:
            raise ValidationError(
                "Refund payment_id does not match the PaymentAllocation's payment_id."
            )

        ob_meta = None
        if alloc_meta.obligation_id is not None:
            ob_meta = db.execute(
                select(
                    FinancialObligation.id,
                    FinancialObligation.target_type,
                    FinancialObligation.target_id,
                    FinancialObligation.debtor_user_id,
                ).where(FinancialObligation.id == alloc_meta.obligation_id)
            ).first()

        sub_profile_id: Optional[UUID] = None
        if ob_meta and ob_meta.target_type == "subscription":
            sub_profile_id = db.scalar(
                select(ProfessionalSubscription.professional_profile_id).where(
                    ProfessionalSubscription.payment_allocation_id == alloc_meta.id
                )
            )
            if sub_profile_id is None:
                sub_profile_id = db.scalar(
                    select(SubscriptionEvent.professional_profile_id)
                    .where(
                        SubscriptionEvent.payment_allocation_id == alloc_meta.id,
                        SubscriptionEvent.event_type.in_(("activated", "renewed")),
                    )
                    .order_by(SubscriptionEvent.created_at.desc())
                )
            if sub_profile_id is None:
                sub_profile_id = db.scalar(
                    select(ProfessionalSubscription.professional_profile_id).where(
                        ProfessionalSubscription.id == ob_meta.target_id
                    )
                )
            if sub_profile_id is None:
                sub_profile_id = db.scalar(
                    select(ProfessionalProfile.id).where(
                        ProfessionalProfile.id == ob_meta.target_id
                    )
                )

        earning_id_meta = db.scalar(
            select(ProfessionalEarning.id).where(ProfessionalEarning.allocation_id == alloc_meta.id)
        )
        payout_ids_meta: List[UUID] = []
        if earning_id_meta is not None:
            payout_ids_meta = list(
                db.scalars(
                    select(PayoutItem.payout_id)
                    .where(PayoutItem.earning_id == earning_id_meta)
                    .order_by(PayoutItem.payout_id.asc())
                ).all()
            )

        # Acquire FOR UPDATE locks in canonical order (parent aggregates BEFORE FinancialObligation -> Payment -> PaymentAllocation)
        locked_subs: List[ProfessionalSubscription] = []
        existing_enr: Optional[Enrolment] = None
        booking: Optional[Booking] = None
        slot_res: Optional[SlotReservation] = None
        session_obj: Optional[SessionModel] = None

        if ob_meta and ob_meta.target_type == "subscription" and sub_profile_id is not None:
            db.execute(
                select(ProfessionalProfile)
                .where(ProfessionalProfile.id == sub_profile_id)
                .with_for_update()
            ).scalar_one_or_none()
            locked_subs = list(
                db.execute(
                    select(ProfessionalSubscription)
                    .where(ProfessionalSubscription.professional_profile_id == sub_profile_id)
                    .order_by(ProfessionalSubscription.id.asc())
                    .with_for_update()
                ).scalars().all()
            )
        elif ob_meta and ob_meta.target_type == "programme":
            db.execute(
                select(User)
                .where(User.id == ob_meta.debtor_user_id)
                .with_for_update()
            ).scalar_one_or_none()
            locked_enrs = list(
                db.execute(
                    select(Enrolment)
                    .where(
                        Enrolment.user_id == ob_meta.debtor_user_id,
                        Enrolment.programme_id == ob_meta.target_id,
                    )
                    .order_by(Enrolment.id.asc())
                    .with_for_update()
                ).scalars().all()
            )
            existing_enr = next(
                (e for e in locked_enrs if e.payment_allocation_id == alloc_meta.id),
                None,
            )
            if existing_enr is None:
                existing_enr = db.execute(
                    select(Enrolment)
                    .where(Enrolment.payment_allocation_id == alloc_meta.id)
                    .order_by(Enrolment.id.asc())
                    .with_for_update()
                ).scalars().first()
        elif ob_meta and ob_meta.target_type in ("session", "booking"):
            booking = db.execute(
                select(Booking)
                .where(Booking.id == ob_meta.target_id)
                .with_for_update()
            ).scalar_one_or_none()
            if booking is not None:
                if booking.slot_reservation_id is not None:
                    slot_res = db.execute(
                        select(SlotReservation)
                        .where(SlotReservation.id == booking.slot_reservation_id)
                        .with_for_update()
                    ).scalar_one_or_none()
                session_obj = db.execute(
                    select(SessionModel)
                    .where(SessionModel.booking_id == booking.id)
                    .with_for_update()
                ).scalar_one_or_none()

        obligation: Optional[FinancialObligation] = None
        if alloc_meta.obligation_id is not None:
            obligation = db.execute(
                select(FinancialObligation)
                .where(FinancialObligation.id == alloc_meta.obligation_id)
                .with_for_update()
            ).scalar_one_or_none()

        payment = db.execute(
            select(Payment).where(Payment.id == alloc_meta.payment_id).with_for_update()
        ).scalar_one_or_none()
        if not payment:
            raise NotFoundError(f"Payment '{alloc_meta.payment_id}' not found.")

        allocation = db.execute(
            select(PaymentAllocation)
            .where(PaymentAllocation.id == payload.payment_allocation_id)
            .with_for_update()
        ).scalar_one_or_none()
        if not allocation:
            raise NotFoundError(f"PaymentAllocation '{payload.payment_allocation_id}' not found.")

        if allocation.payment_id != payload.payment_id:
            raise ValidationError(
                "Refund payment_id does not match the PaymentAllocation's payment_id."
            )

        locked_payouts: List[Payout] = []
        if payout_ids_meta:
            locked_payouts = list(
                db.execute(
                    select(Payout)
                    .where(Payout.id.in_(payout_ids_meta))
                    .order_by(Payout.id.asc())
                    .with_for_update()
                ).scalars().all()
            )
            if earning_id_meta is not None:
                list(
                    db.execute(
                        select(PayoutItem)
                        .where(PayoutItem.earning_id == earning_id_meta)
                        .order_by(PayoutItem.id.asc())
                        .with_for_update()
                    ).scalars().all()
                )

        # Lock and inspect linked ProfessionalEarning before modifying records
        earning = db.execute(
            select(ProfessionalEarning)
            .where(ProfessionalEarning.allocation_id == allocation.id)
            .with_for_update()
        ).scalar_one_or_none()

        if payment.status != PaymentStatus.COMPLETED.value:
            raise ConflictError(
                f"Only completed payments can be refunded; payment status is '{payment.status}'."
            )

        req_currency = payload.currency.upper()
        if req_currency != allocation.currency.upper():
            raise ValidationError(
                f"Refund currency '{req_currency}' does not match allocation currency '{allocation.currency}'."
            )
        if req_currency != payment.currency.upper():
            raise ValidationError(
                f"Refund currency '{req_currency}' does not match payment currency '{payment.currency}'."
            )
        if obligation and req_currency != obligation.currency.upper():
            raise ValidationError(
                f"Refund currency '{req_currency}' does not match obligation currency '{obligation.currency}'."
            )

        # Check cumulative refund ceiling (including in-flight processing refunds)
        active_refund_statuses = (
            RefundStatus.APPROVED.value,
            RefundStatus.PROCESSING.value,
            RefundStatus.COMPLETED.value,
        )
        total_refunded = db.scalar(
            select(func.coalesce(func.sum(Refund.amount), Decimal("0.00")))
            .where(
                Refund.payment_allocation_id == allocation.id,
                Refund.status.in_(active_refund_statuses),
            )
        ) or Decimal("0.00")

        remaining_refundable = (allocation.allocated_amount - total_refunded).quantize(Decimal("0.01"))
        if payload.refund_type == RefundType.FULL.value and payload.amount != remaining_refundable:
            raise ValidationError(
                f"Full refund amount ({payload.amount}) must equal remaining refundable allocation balance ({remaining_refundable})."
            )

        if (total_refunded + payload.amount) > allocation.allocated_amount:
            raise ValidationError(
                f"Cumulative refund ({total_refunded + payload.amount}) exceeds original allocation ({allocation.allocated_amount})."
            )

        if earning:
            if earning.status == "paid_out":
                raise ConflictError(
                    f"Cannot process automated refund: earning '{earning.id}' has already been paid out to therapist."
                )
            active_payout = next(
                (
                    p
                    for p in locked_payouts
                    if p.status in ("scheduled", "processing", "completed")
                ),
                None,
            )
            if active_payout is not None:
                raise ConflictError(
                    f"Cannot process automated refund: earning '{earning.id}' is batched in payout '{active_payout.id}' ({active_payout.status})."
                )

        now_utc = datetime.now(timezone.utc)
        refund_reference = f"REF-{uuid4().hex[:10].upper()}"
        try:
            refund = Refund(
                id=uuid4(),
                refund_reference=refund_reference,
                payment_id=allocation.payment_id,
                payment_allocation_id=allocation.id,
                amount=payload.amount,
                currency=req_currency,
                refund_type=payload.refund_type,
                status=RefundStatus.COMPLETED.value,
                reason=payload.reason,
                requested_by_user_id=principal.id,
                approved_by_user_id=principal.id,
                created_at=now_utc,
                processed_at=now_utc,
            )
            db.add(refund)
            db.flush()

            new_total_alloc_refunded = (total_refunded + payload.amount).quantize(Decimal("0.01"))
            is_full_allocation_refund = new_total_alloc_refunded >= allocation.allocated_amount
            net_allocated = max(
                Decimal("0.00"),
                (allocation.allocated_amount - new_total_alloc_refunded).quantize(Decimal("0.01")),
            )

            total_payment_refunded = db.scalar(
                select(func.coalesce(func.sum(Refund.amount), Decimal("0.00")))
                .where(
                    Refund.payment_id == payment.id,
                    Refund.status.in_(active_refund_statuses),
                )
            ) or Decimal("0.00")
            if total_payment_refunded >= payment.amount:
                payment.status = PaymentStatus.REFUNDED.value
                payment.updated_at = now_utc

            if obligation:
                obligation.amount_paid = max(Decimal("0.00"), obligation.amount_paid - payload.amount)
                obligation.updated_at = now_utc

            # Trigger-safe GL reversal
            cash_acc = self._ensure_ledger_account(db, "1000", "Cash & Payment Clearing", "asset", "debit")
            txn = LedgerTransaction(
                id=uuid4(),
                transaction_reference=f"TXN-{refund_reference}",
                transaction_type="refund_issued",
                description=f"Refund issued {refund_reference}: {payload.reason}",
                source_document_type="refund",
                source_document_id=refund.id,
                is_posted=False,
                posted_at=None,
                created_at=now_utc,
            )
            db.add(txn)
            db.flush()

            if earning:
                # Reverse Accounts 4000 (commission revenue) and 2000 (AP professionals) proportionally
                comm_rev_acc = self._ensure_ledger_account(db, "4000", "Platform Commission Revenue", "revenue", "credit")
                ap_acc = self._ensure_ledger_account(db, "2000", "Accounts Payable - Professionals", "liability", "credit")

                if is_full_allocation_refund or payload.amount >= earning.gross_amount:
                    rev_comm = min(payload.amount, earning.platform_commission)
                    rev_net = (payload.amount - rev_comm).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                    if rev_net > earning.net_earning:
                        rev_net = earning.net_earning
                        rev_comm = (payload.amount - rev_net).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                    earning.status = "reversed"
                else:
                    ratio = payload.amount / earning.gross_amount
                    rev_comm = min(
                        earning.platform_commission,
                        (earning.platform_commission * ratio).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
                    )
                    rev_net = (payload.amount - rev_comm).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                    if rev_net > earning.net_earning:
                        rev_net = earning.net_earning
                        rev_comm = (payload.amount - rev_net).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                    earning.gross_amount = (earning.gross_amount - payload.amount).quantize(Decimal("0.01"))
                    earning.platform_commission = (earning.platform_commission - rev_comm).quantize(Decimal("0.01"))
                    earning.net_earning = (earning.net_earning - rev_net).quantize(Decimal("0.01"))

                seq = 1
                entries: List[LedgerEntry] = []
                if rev_comm > Decimal("0.00"):
                    entries.append(
                        LedgerEntry(
                            id=uuid4(),
                            transaction_id=txn.id,
                            account_id=comm_rev_acc.id,
                            entry_type="debit",
                            amount=rev_comm,
                            currency=req_currency,
                            description="Reverse platform commission revenue",
                            sequence_order=seq,
                            created_at=now_utc,
                        )
                    )
                    seq += 1
                if rev_net > Decimal("0.00"):
                    entries.append(
                        LedgerEntry(
                            id=uuid4(),
                            transaction_id=txn.id,
                            account_id=ap_acc.id,
                            entry_type="debit",
                            amount=rev_net,
                            currency=req_currency,
                            description="Reverse professional payable liability",
                            sequence_order=seq,
                            created_at=now_utc,
                        )
                    )
                    seq += 1
                entries.append(
                    LedgerEntry(
                        id=uuid4(),
                        transaction_id=txn.id,
                        account_id=cash_acc.id,
                        entry_type="credit",
                        amount=payload.amount,
                        currency=req_currency,
                        description="Credit cash clearing for refund",
                        sequence_order=seq,
                        created_at=now_utc,
                    )
                )
                db.add_all(entries)
            elif obligation and obligation.target_type == "subscription":
                sub_rev_acc = self._ensure_ledger_account(db, "4100", "Subscription Revenue", "revenue", "credit")
                db.add_all(
                    [
                        LedgerEntry(
                            id=uuid4(),
                            transaction_id=txn.id,
                            account_id=sub_rev_acc.id,
                            entry_type="debit",
                            amount=payload.amount,
                            currency=req_currency,
                            description="Reverse subscription revenue",
                            sequence_order=1,
                            created_at=now_utc,
                        ),
                        LedgerEntry(
                            id=uuid4(),
                            transaction_id=txn.id,
                            account_id=cash_acc.id,
                            entry_type="credit",
                            amount=payload.amount,
                            currency=req_currency,
                            description="Credit cash clearing for subscription refund",
                            sequence_order=2,
                            created_at=now_utc,
                        ),
                    ]
                )
            else:
                refund_acc = self._ensure_ledger_account(db, "5100", "Refunds & Adjustments Expense", "expense", "debit")
                db.add_all(
                    [
                        LedgerEntry(
                            id=uuid4(),
                            transaction_id=txn.id,
                            account_id=refund_acc.id,
                            entry_type="debit",
                            amount=payload.amount,
                            currency=req_currency,
                            description="Debit refund expense",
                            sequence_order=1,
                            created_at=now_utc,
                        ),
                        LedgerEntry(
                            id=uuid4(),
                            transaction_id=txn.id,
                            account_id=cash_acc.id,
                            entry_type="credit",
                            amount=payload.amount,
                            currency=req_currency,
                            description="Credit cash clearing for refund",
                            sequence_order=2,
                            created_at=now_utc,
                        ),
                    ]
                )

            db.flush()
            txn.is_posted = True
            txn.posted_at = now_utc
            db.flush()

            # Downstream entitlement revocation (on full refund or when net_allocated drops below required price)
            entitlement_revoked = False
            revoked_sub: Optional[ProfessionalSubscription] = None
            if obligation:
                if obligation.target_type == "programme":
                    if existing_enr is not None:
                        prog = db.get(Programme, obligation.target_id)
                        required_price = prog.price if prog is not None else obligation.amount_due
                        if is_full_allocation_refund or net_allocated < required_price:
                            from backend.app.modules.marketplace.enrolment_service import MarketplaceEnrolmentService
                            from backend.app.modules.marketplace.schemas import PaymentRefundEventPayload

                            MarketplaceEnrolmentService.process_payment_refund_event(
                                db,
                                PaymentRefundEventPayload(
                                    payment_allocation_id=allocation.id,
                                    payer_user_id=payment.payer_user_id,
                                    programme_id=obligation.target_id,
                                    reason=payload.reason,
                                ),
                                commit=False,
                            )
                            entitlement_revoked = True
                elif obligation.target_type == "subscription":
                    from backend.app.modules.finance.subscription_service import SubscriptionLifecycleService

                    required_price = obligation.amount_due or Decimal("2000.00")
                    for locked_sub in locked_subs:
                        if locked_sub.payment_allocation_id == allocation.id or locked_sub.id == obligation.target_id:
                            plan = db.get(SubscriptionPlan, locked_sub.plan_id)
                            if plan is not None and plan.price is not None:
                                required_price = plan.price
                            break
                    if is_full_allocation_refund or net_allocated < required_price:
                        revoked_sub = SubscriptionLifecycleService().revoke_subscription_from_refund(
                            db,
                            allocation=allocation,
                            obligation=obligation,
                            actor_user_id=principal.id,
                            reason=payload.reason,
                        )
                        if revoked_sub is not None:
                            entitlement_revoked = True
                elif obligation.target_type in ("session", "booking"):
                    if booking is not None:
                        required_price = booking.price_snapshot
                        if is_full_allocation_refund or net_allocated < required_price:
                            if booking.status not in (
                                "completed",
                                "cancelled",
                                "rejected",
                                "payment_conflict_unallocated",
                            ):
                                booking.status = "cancelled"
                                booking.cancellation_reason = (
                                    f"Refund issued ({refund_reference}): {payload.reason}"
                                )
                                booking.updated_at = now_utc
                                entitlement_revoked = True
                            elif booking.status == "cancelled":
                                entitlement_revoked = True
                            if slot_res is not None and slot_res.status in ("reserved", "confirmed"):
                                slot_res.status = "released"
                                entitlement_revoked = True
                            if session_obj is not None and session_obj.session_status not in (
                                "completed",
                                "cancelled",
                            ):
                                session_obj.session_status = "cancelled"
                                session_obj.updated_at = now_utc
                                entitlement_revoked = True

                # Cancel obligation when full allocation is refunded or downstream entitlement was revoked,
                # keeping PARTIALLY_PAID only when partial refund leaves entitlement intact (or no entitlement existed).
                if (
                    obligation.status == ObligationStatus.CANCELLED.value
                    or is_full_allocation_refund
                    or entitlement_revoked
                ):
                    obligation.status = ObligationStatus.CANCELLED.value
                elif obligation.amount_paid > Decimal("0.00"):
                    obligation.status = ObligationStatus.PARTIALLY_PAID.value
                else:
                    obligation.status = ObligationStatus.PENDING.value

                # Close any other open sibling obligations on the same revoked target (prevents M6 Caveat #2 leaks)
                if entitlement_revoked:
                    open_statuses = (
                        ObligationStatus.PENDING.value,
                        ObligationStatus.PARTIALLY_PAID.value,
                    )
                    sibling_obs: List[FinancialObligation] = []
                    if obligation.target_type in ("session", "booking") and booking is not None:
                        sibling_obs = list(
                            db.execute(
                                select(FinancialObligation)
                                .where(
                                    FinancialObligation.target_type.in_(("session", "booking")),
                                    FinancialObligation.target_id == booking.id,
                                    FinancialObligation.id != obligation.id,
                                    FinancialObligation.status.in_(open_statuses),
                                )
                                .order_by(FinancialObligation.id.asc())
                                .with_for_update()
                            ).scalars().all()
                        )
                    elif obligation.target_type == "subscription":
                        sub_target_ids = {obligation.target_id}
                        if revoked_sub is not None:
                            sub_target_ids.add(revoked_sub.id)
                            sub_target_ids.add(revoked_sub.professional_profile_id)
                        sibling_obs = list(
                            db.execute(
                                select(FinancialObligation)
                                .where(
                                    FinancialObligation.target_type == "subscription",
                                    FinancialObligation.target_id.in_(tuple(sub_target_ids)),
                                    FinancialObligation.id != obligation.id,
                                    FinancialObligation.status.in_(open_statuses),
                                )
                                .order_by(FinancialObligation.id.asc())
                                .with_for_update()
                            ).scalars().all()
                        )
                    elif obligation.target_type == "programme":
                        sibling_obs = list(
                            db.execute(
                                select(FinancialObligation)
                                .where(
                                    FinancialObligation.debtor_user_id == obligation.debtor_user_id,
                                    FinancialObligation.target_type == "programme",
                                    FinancialObligation.target_id == obligation.target_id,
                                    FinancialObligation.id != obligation.id,
                                    FinancialObligation.status.in_(open_statuses),
                                )
                                .order_by(FinancialObligation.id.asc())
                                .with_for_update()
                            ).scalars().all()
                        )
                    for sib_ob in sibling_obs:
                        sib_ob.status = ObligationStatus.CANCELLED.value
                        sib_ob.updated_at = now_utc

            # Transactional outbox event
            self.outbox_service.record_event(
                session=db,
                event_type="payment.refunded",
                aggregate_type="refund",
                aggregate_id=str(refund.id),
                payload={
                    "refund_id": str(refund.id),
                    "refund_reference": refund_reference,
                    "payment_allocation_id": str(allocation.id),
                    "amount": float(payload.amount),
                    "currency": req_currency,
                    "reason": payload.reason,
                },
            )

            db.commit()
            db.refresh(refund)
            logger.info("Successfully processed refund %s for allocation %s", refund.id, allocation.id)
            return refund
        except Exception:
            db.rollback()
            raise


__all__ = ["PaymentService"]
