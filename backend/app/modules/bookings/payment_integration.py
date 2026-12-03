"""Payment Integration and Late Payment Race Handling.

Contract: contracts.payments.integration.v1
Governing Specifications:
- Wave 1 Group D Deliverable 08 §10.3 (Payment Settlement & Decoupling)
- Wave 1 Group D Failure & Recovery Scenarios §5 (Scenario 3: Late Payment Settlement Race)
- Master Blueprint R5: Cross-Group Integration and Lifecycle Decoupling

Key Invariants:
1. Zero Orphan Financial State:
   - When payment arrives for an active 15m hold: confirms booking, upgrades reservation, provisions session.
2. Late Payment Race Conflict Resolution:
   - If payment arrives after 15m hold expired:
     * Case A: Slot is still free -> atomically re-acquires reservation with status='confirmed',
       confirms booking, provisions session stub, emits psychhub.clinical.booking.confirmed.
     * Case B: Slot claimed by another client -> strictly refrains from double-booking!
       Marks payment as unallocated, updates booking, emits
       psychhub.clinical.booking.expired_payment_conflict for automated refund routing in Group E.
3. Decoupled Lifecycle:
   - No synchronous locks across external payment microservices; inter-group coordination
     via transactional outbox events.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from enum import Enum
from typing import Any, Dict, Optional, Union
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, inspect, or_, select
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from backend.app.core.exceptions import ConflictError, SlotUnavailableConflictError
from backend.app.modules.bookings.interfaces import BookingNotFoundError
from backend.app.modules.bookings.outbox import (
    EVENT_BOOKING_CONFIRMED,
    EVENT_BOOKING_EXPIRED_PAYMENT_CONFLICT,
    OutboxPublisher,
)
from backend.app.modules.bookings.repository import BookingRepository
from psychhub_db.models.bookings import Booking, SlotReservation
from psychhub_db.models.events import OutboxEvent
from psychhub_db.models.payments import FinancialObligation, Payment, PaymentAllocation, Refund

logger = logging.getLogger(__name__)


class PaymentFulfillmentOutcome(str, Enum):
    """Possible outcomes of a payment fulfillment event."""

    CONFIRMED_NORMAL = "confirmed_normal"
    CASE_A_REACQUIRED = "case_a_reacquired"
    CASE_B_CONFLICT_REFUND = "case_b_conflict_refund"
    ALREADY_CONFIRMED = "already_confirmed"


class PaymentFulfilledEvent(BaseModel):
    """Payload consumed from Group E's payment.fulfilled event."""

    model_config = ConfigDict(from_attributes=True)

    event_id: Optional[UUID] = None
    event_type: str = "payment.fulfilled"
    target_id: UUID = Field(description="UUID of the target booking to fulfill")
    payment_reference: str = Field(description="External payment gateway / M-Pesa transaction reference")
    amount: Optional[Decimal] = None
    currency: Optional[str] = "KES"
    paid_at: Optional[datetime] = None
    payment_allocation_id: Optional[UUID] = None
    obligation_id: Optional[UUID] = None


class PaymentFulfillmentResult(BaseModel):
    """Result of processing a payment fulfillment callback."""

    model_config = ConfigDict(from_attributes=True)

    booking_id: UUID
    outcome: PaymentFulfillmentOutcome
    booking_status: str
    reservation_status: Optional[str] = None
    session_id: Optional[UUID] = None
    outbox_event_id: Optional[UUID] = None
    payment_reference: str
    message: str


class PaymentIntegrationService:
    """Service handling Group E payment callbacks and late-payment concurrency races."""

    def __init__(self, db: Session):
        self.db = db
        self.repo = BookingRepository

    def process_payment_fulfilled(
        self,
        event_data: Union[Dict[str, Any], PaymentFulfilledEvent],
    ) -> PaymentFulfillmentResult:
        """Consumes a payment.fulfilled event and updates booking and reservation states.

        Handles normal confirmation as well as late payment races (Case A and Case B).

        Args:
            event_data: Event dictionary or PaymentFulfilledEvent instance.

        Returns:
            PaymentFulfillmentResult: Detailed outcome of the fulfillment attempt.

        Raises:
            BookingNotFoundError: If the target booking does not exist.
        """
        if isinstance(event_data, dict):
            # Parse dict into validated schema
            target_id = event_data.get("target_id") or event_data.get("booking_id")
            if not target_id:
                raise ValueError("Missing 'target_id' or 'booking_id' in payment event payload.")
            event = PaymentFulfilledEvent(
                target_id=UUID(str(target_id)),
                payment_reference=str(event_data.get("payment_reference", "UNKNOWN_REF")),
                amount=Decimal(str(event_data["amount"])) if "amount" in event_data and event_data["amount"] is not None else None,
                currency=event_data.get("currency", "KES"),
                paid_at=event_data.get("paid_at"),
                payment_allocation_id=UUID(str(event_data["payment_allocation_id"])) if event_data.get("payment_allocation_id") else None,
                obligation_id=UUID(str(event_data["obligation_id"])) if event_data.get("obligation_id") else None,
            )
        else:
            event = event_data

        booking_id = event.target_id
        payment_reference = event.payment_reference

        # Lock booking row for deterministic concurrency
        booking = self.repo.get_booking_by_id(self.db, booking_id, for_update=True)
        if not booking:
            raise BookingNotFoundError(booking_id)

        # 1. Idempotency Check: Already confirmed (guard against distinct second settlement)
        if booking.status == "confirmed":
            settled_allocs = list(
                self.db.execute(
                    select(PaymentAllocation, Payment)
                    .join(FinancialObligation, FinancialObligation.id == PaymentAllocation.obligation_id)
                    .join(Payment, Payment.id == PaymentAllocation.payment_id)
                    .where(
                        FinancialObligation.target_id == booking.id,
                        FinancialObligation.target_type.in_(("session", "booking")),
                        Payment.status == "completed",
                    )
                ).all()
            )
            if settled_allocs and (
                event.payment_allocation_id is not None or event.obligation_id is not None
            ):
                for alloc, _pay in settled_allocs:
                    if (
                        event.payment_allocation_id is not None
                        and alloc.id != event.payment_allocation_id
                    ) or (
                        event.obligation_id is not None
                        and alloc.obligation_id != event.obligation_id
                    ):
                        raise ConflictError(
                            f"Booking '{booking.id}' is already confirmed and settled by payment allocation '{alloc.id}'."
                        )
            else:
                for _alloc, pay in settled_allocs:
                    if (
                        pay.provider_receipt_number != payment_reference
                        and pay.payment_reference != payment_reference
                    ):
                        raise ConflictError(
                            f"Booking '{booking.id}' is already confirmed and settled by another payment reference."
                        )
                for ev in self.db.info.get("outbox_events", []):
                    if (
                        ev.event_type == EVENT_BOOKING_CONFIRMED
                        and ev.aggregate_id == str(booking.id)
                        and ev.payload.get("payment_reference") not in (None, payment_reference)
                    ):
                        raise ConflictError(
                            f"Booking '{booking.id}' is already confirmed with a different payment reference."
                        )
                bind = self.db.get_bind()
                if bind is not None and inspect(bind).has_table("outbox_events"):
                    confirmed_outbox = list(
                        self.db.execute(
                            select(OutboxEvent).where(
                                OutboxEvent.event_type == EVENT_BOOKING_CONFIRMED,
                                OutboxEvent.aggregate_id == str(booking.id),
                            )
                        ).scalars().all()
                    )
                    for ob_ev in confirmed_outbox:
                        try:
                            ob_payload = json.loads(ob_ev.payload) if isinstance(ob_ev.payload, str) else ob_ev.payload
                        except Exception:
                            ob_payload = {}
                        if isinstance(ob_payload, dict) and ob_payload.get("payment_reference") not in (
                            None,
                            payment_reference,
                        ):
                            raise ConflictError(
                                f"Booking '{booking.id}' is already confirmed with a different payment reference."
                            )

            logger.info("Booking %s already confirmed. Idempotent return.", booking_id)
            existing_session = self.repo.get_session_by_booking_id(self.db, booking.id)
            res = self.repo.get_slot_reservation(self.db, booking.slot_reservation_id) if booking.slot_reservation_id else None
            return PaymentFulfillmentResult(
                booking_id=booking.id,
                outcome=PaymentFulfillmentOutcome.ALREADY_CONFIRMED,
                booking_status=booking.status,
                reservation_status=res.status if res else None,
                session_id=existing_session.id if existing_session else None,
                payment_reference=payment_reference,
                message="Booking was already confirmed in prior transaction.",
            )

        now_utc = datetime.now(timezone.utc)
        original_res: Optional[SlotReservation] = None
        if booking.slot_reservation_id:
            original_res = self.repo.get_slot_reservation(self.db, booking.slot_reservation_id, for_update=True)

        def _to_utc(dt: Optional[datetime]) -> Optional[datetime]:
            if dt is None:
                return None
            if dt.tzinfo is None:
                return dt.replace(tzinfo=timezone.utc)
            return dt

        is_hold_active = (
            original_res is not None
            and original_res.status == "reserved"
            and original_res.expires_at is not None
            and _to_utc(original_res.expires_at) >= now_utc
            and booking.status in ("pending_payment", "approved")
        )

        # 2. Timely Payment: 15-minute hold still active
        if is_hold_active and original_res is not None:
            logger.info("Normal timely payment for booking %s", booking_id)
            original_res.status = "confirmed"
            booking.status = "confirmed"
            booking.updated_at = now_utc

            session_model = self._ensure_session_provisioned(booking)

            outbox_rec = OutboxPublisher.publish_booking_confirmed(
                session=self.db,
                booking=booking,
                payment_reference=payment_reference,
            )
            self.db.flush()

            return PaymentFulfillmentResult(
                booking_id=booking.id,
                outcome=PaymentFulfillmentOutcome.CONFIRMED_NORMAL,
                booking_status=booking.status,
                reservation_status=original_res.status,
                session_id=session_model.id if session_model else None,
                outbox_event_id=outbox_rec.id,
                payment_reference=payment_reference,
                message="Booking confirmed and session provisioned within active hold window.",
            )

        # 2b. Refund-Cancelled Booking Guard: never resurrect a booking cancelled by a refund as a hold-timeout cancellation
        if booking.status == "cancelled":
            refund_filter = (
                or_(
                    PaymentAllocation.obligation_id == event.obligation_id,
                    and_(
                        FinancialObligation.target_id == booking.id,
                        FinancialObligation.target_type.in_(("session", "booking")),
                    ),
                )
                if event.obligation_id is not None
                else and_(
                    FinancialObligation.target_id == booking.id,
                    FinancialObligation.target_type.in_(("session", "booking")),
                )
            )
            has_refund = (
                self.db.scalar(
                    select(Refund.id)
                    .join(PaymentAllocation, PaymentAllocation.id == Refund.payment_allocation_id)
                    .join(FinancialObligation, FinancialObligation.id == PaymentAllocation.obligation_id)
                    .where(
                        Refund.status.in_(("approved", "processing", "completed")),
                        refund_filter,
                    )
                    .limit(1)
                )
                is not None
            )
            if has_refund:
                raise ConflictError(
                    f"Booking '{booking.id}' was cancelled due to a refund and cannot be confirmed or resurrected."
                )
            if original_res is None or original_res.status != "expired":
                raise ConflictError(
                    f"Booking '{booking.id}' was explicitly cancelled and cannot be confirmed or resurrected."
                )

        # 3. Terminal / Rejected Booking Guard: never resurrect rejected or terminal bookings
        if booking.status not in ("pending_payment", "approved", "cancelled"):
            logger.warning(
                "Payment received for booking %s in terminal/non-confirmable status '%s'. Preserving status and routing to refund.",
                booking_id,
                booking.status,
            )
            outbox_rec = OutboxPublisher.publish_expired_payment_conflict(
                session=self.db,
                booking=booking,
                payment_reference=payment_reference,
                conflict_reason=f"BOOKING_TERMINAL_OR_REJECTED:{booking.status}",
                target_refund_amount=event.amount,
                currency=event.currency or "KES",
            )
            self.db.flush()
            return PaymentFulfillmentResult(
                booking_id=booking.id,
                outcome=PaymentFulfillmentOutcome.CASE_B_CONFLICT_REFUND,
                booking_status=booking.status,
                reservation_status=original_res.status if original_res else None,
                session_id=None,
                outbox_event_id=outbox_rec.id,
                payment_reference=payment_reference,
                message=(
                    f"Booking is in '{booking.status}' status and cannot be confirmed. "
                    "Status preserved and payment routed to automated refund."
                ),
            )

        # 4. Late Payment Settlement Race (Hold expired or timeout-cancelled booking)
        logger.warning(
            "Late payment received for booking %s. Hold expired or inactive. Initiating conflict resolution.",
            booking_id,
        )
        return self._resolve_late_payment_conflict(
            booking=booking,
            original_reservation=original_res,
            payment_reference=payment_reference,
            amount=event.amount,
            currency=event.currency or "KES",
        )

    def _emit_case_b_conflict_refund(
        self,
        *,
        booking: Booking,
        original_reservation: Optional[SlotReservation],
        payment_reference: str,
        amount: Optional[Decimal],
        currency: str,
        now_utc: datetime,
    ) -> PaymentFulfillmentResult:
        """Marks booking as payment_conflict_unallocated and emits expired payment conflict event."""
        booking.status = "payment_conflict_unallocated"
        booking.cancellation_reason = (
            f"EXPIRED_PAYMENT_CONFLICT: Payment ({payment_reference}) arrived after hold expired. "
            "Slot was claimed by another client. Route to Group E automated refund."
        )
        booking.updated_at = now_utc

        outbox_rec = OutboxPublisher.publish_expired_payment_conflict(
            session=self.db,
            booking=booking,
            payment_reference=payment_reference,
            conflict_reason="SLOT_OCCUPIED_POST_EXPIRATION",
            target_refund_amount=amount,
            currency=currency,
        )
        self.db.flush()

        return PaymentFulfillmentResult(
            booking_id=booking.id,
            outcome=PaymentFulfillmentOutcome.CASE_B_CONFLICT_REFUND,
            booking_status=booking.status,
            reservation_status=original_reservation.status if original_reservation else None,
            session_id=None,
            outbox_event_id=outbox_rec.id,
            payment_reference=payment_reference,
            message="Slot was occupied post-expiration. Double-booking prevented. Payment marked unallocated and routed to automated refund.",
        )

    def _resolve_late_payment_conflict(
        self,
        booking: Booking,
        original_reservation: Optional[SlotReservation],
        payment_reference: str,
        amount: Optional[Decimal],
        currency: str,
    ) -> PaymentFulfillmentResult:
        """Executes Case A or Case B conflict resolution for expired payment settlement."""
        now_utc = datetime.now(timezone.utc)

        def _to_utc(dt: datetime) -> datetime:
            return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)

        if original_reservation is not None:
            start_utc = _to_utc(original_reservation.start_time)
            end_window = _to_utc(original_reservation.end_time)
        else:
            start_utc = _to_utc(booking.start_time)
            from backend.app.modules.bookings.service import BookingService

            rules = BookingService(self.db).get_or_create_availability_rules(
                booking.professional_profile_id
            )
            buffer_minutes = rules.buffer_minutes if rules else 0
            end_window = _to_utc(booking.end_time) + timedelta(minutes=buffer_minutes)

        # Check for any competing active reservations overlapping the full reservation+buffer window
        competing_reservations = self.repo.get_active_reservations_in_window(
            self.db,
            professional_profile_id=booking.professional_profile_id,
            start_window=start_utc,
            end_window=end_window,
        )

        # Filter out the original reservation itself (if it was marked expired/released)
        competing_active = [
            r for r in competing_reservations
            if original_reservation is None or r.id != original_reservation.id
        ]

        # Case B: Slot was claimed by another client during the interim!
        if len(competing_active) > 0:
            logger.warning(
                "Late payment conflict Case B: Slot for booking %s was claimed by competing client! Refraining from double-booking.",
                booking.id,
            )
            return self._emit_case_b_conflict_refund(
                booking=booking,
                original_reservation=original_reservation,
                payment_reference=payment_reference,
                amount=amount,
                currency=currency,
                now_utc=now_utc,
            )

        # Case A: Slot is still vacant and free! Re-acquire reservation inside savepoint.
        logger.info(
            "Late payment conflict Case A: Slot for booking %s is still free. Re-acquiring reservation and confirming.",
            booking.id,
        )
        try:
            with self.db.begin_nested():
                if original_reservation is not None:
                    original_reservation.status = "confirmed"
                    original_reservation.expires_at = booking.end_time
                    self.db.flush()
                else:
                    new_res = self.repo.create_slot_reservation(
                        self.db,
                        professional_profile_id=booking.professional_profile_id,
                        client_user_id=booking.client_user_id,
                        service_id=booking.service_id,
                        start_time=start_utc,
                        end_time=end_window,
                        expires_at=booking.end_time,
                        status="confirmed",
                    )
                    booking.slot_reservation_id = new_res.id
                    original_reservation = new_res
        except (SlotUnavailableConflictError, IntegrityError, DBAPIError) as exc:
            logger.warning(
                "Late payment Case A hit concurrent reservation conflict for booking %s (%s). Routing to Case B refund.",
                booking.id,
                exc,
            )
            if original_reservation is not None:
                self.db.refresh(original_reservation)
            return self._emit_case_b_conflict_refund(
                booking=booking,
                original_reservation=original_reservation,
                payment_reference=payment_reference,
                amount=amount,
                currency=currency,
                now_utc=now_utc,
            )

        booking.status = "confirmed"
        booking.cancellation_reason = None  # Clear any previous timeout cancellation note
        booking.updated_at = now_utc

        session_model = self._ensure_session_provisioned(booking)

        outbox_rec = OutboxPublisher.publish_booking_confirmed(
            session=self.db,
            booking=booking,
            payment_reference=payment_reference,
        )
        self.db.flush()

        return PaymentFulfillmentResult(
            booking_id=booking.id,
            outcome=PaymentFulfillmentOutcome.CASE_A_REACQUIRED,
            booking_status=booking.status,
            reservation_status=original_reservation.status,
            session_id=session_model.id if session_model else None,
            outbox_event_id=outbox_rec.id,
            payment_reference=payment_reference,
            message="Slot remained free post-expiration. Reservation re-acquired, booking confirmed, and session provisioned.",
        )

    def _ensure_session_provisioned(self, booking: Booking):
        """Provisions an administrative session stub if not already present."""
        existing = self.repo.get_session_by_booking_id(self.db, booking.id)
        if existing:
            return existing

        profile = self.repo.get_professional_profile(self.db, booking.professional_profile_id)
        pro_user_id = profile.user_id if profile else booking.professional_profile_id

        return self.repo.create_session_stub(
            self.db,
            booking_id=booking.id,
            professional_user_id=pro_user_id,
            client_user_id=booking.client_user_id,
            session_status="scheduled",
        )


__all__ = [
    "PaymentFulfillmentOutcome",
    "PaymentFulfilledEvent",
    "PaymentFulfillmentResult",
    "PaymentIntegrationService",
]
