"""Core Booking, Slot Reservation, and Dynamic Availability Domain Service."""
from __future__ import annotations

import hashlib
import json
import logging
import uuid
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

from backend.app.core.auth.dependencies import AuthenticatedPrincipal
from backend.app.core.exceptions import (
    DomainException,
    NotFoundError,
    PermissionDeniedError,
    SlotUnavailableConflictError,
    ValidationError,
)
from backend.app.modules.bookings.interfaces import (
    BookingNotFoundError,
    BookingStateTransitionError,
    CancellationReasonTooShortError,
    IBookingsDomainService,
    IdempotencyKeyPayloadMismatchError,
    RescheduleCutoffWindowError,
    ReservationNotFoundError,
)
from backend.app.modules.bookings.repository import BookingRepository
from backend.app.modules.bookings.schemas import (
    AvailabilityRulesDTO,
    AvailableSlotDTO,
    AvailableSlotsResponseDTO,
    ScheduleOverrideDTO,
    WeeklyScheduleBlockDTO,
)
from backend.app.modules.professionals.eligibility import require_eligible_therapist
from psychhub_db.models.bookings import Booking, SessionModel, SlotReservation
from psychhub_db.models.payments import FinancialObligation, Payment, PaymentAllocation, Refund
from psychhub_db.models.professionals import ProfessionalProfile, ProfessionalService


# =============================================================================
# IN-MEMORY STORES FOR IDEMPOTENCY & APPLICATION-LEVEL AVAILABILITY RULES
# =============================================================================

# Stores idempotency results: key -> (payload_hash, response_data)
_IDEMPOTENCY_STORE: Dict[str, Tuple[str, Any]] = {}

# Application-level availability profiles: profile_id -> AvailabilityRulesDTO
_AVAILABILITY_RULES_STORE: Dict[uuid.UUID, AvailabilityRulesDTO] = {}


def _hash_payload(data: Any) -> str:
    """Computes SHA-256 fingerprint of request payload for idempotency detection."""
    try:
        serialized = json.dumps(data, sort_keys=True, default=str)
    except Exception:
        serialized = str(data)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


class BookingService(IBookingsDomainService):
    """
    Core Domain Service implementing Milestone 2 Availability, Concurrency & Booking Management.
    """

    def __init__(self, db: Session):
        self.db = db
        self.repo = BookingRepository

    # =========================================================================
    # DYNAMIC AVAILABILITY & INTERVAL MATH
    # =========================================================================

    def get_or_create_availability_rules(self, professional_profile_id: uuid.UUID) -> AvailabilityRulesDTO:
        """
        Retrieves or initializes dynamic weekly schedule rules for a practitioner.
        In Phase 5, availability is evaluated from configuration metadata rather than physical tables.
        """
        if professional_profile_id in _AVAILABILITY_RULES_STORE:
            return _AVAILABILITY_RULES_STORE[professional_profile_id]

        profile = self.repo.get_professional_profile(self.db, professional_profile_id)
        if not profile:
            raise NotFoundError(f"Professional profile '{professional_profile_id}' was not found.")

        # Default working profile: Monday to Friday, 09:00 - 17:00 local time
        default_blocks = [
            WeeklyScheduleBlockDTO(day_of_week=d, start_time="09:00", end_time="17:00")
            for d in range(0, 5)  # 0=Monday through 4=Friday
        ]
        rules = AvailabilityRulesDTO(
            professional_profile_id=professional_profile_id,
            timezone="Africa/Nairobi",
            buffer_minutes=10,
            advance_notice_hours=2,
            max_advance_booking_days=30,
            weekly_working_hours=default_blocks,
            calendar_overrides=[],
        )
        _AVAILABILITY_RULES_STORE[professional_profile_id] = rules
        return rules

    def list_published_services_for_profile(
        self,
        professional_profile_id: uuid.UUID,
    ) -> List[ProfessionalService]:
        """Lists active consultation services only for an eligible, published practitioner."""
        require_eligible_therapist(
            self.db,
            professional_profile_id=professional_profile_id,
            require_published=True,
            for_share=True,
            action_description="list commercial consultation services",
        )
        return self.repo.list_services_for_profile(
            self.db, profile_id=professional_profile_id, active_only=True
        )

    def update_availability_rules(
        self,
        professional_profile_id: uuid.UUID,
        rules_dto: AvailabilityRulesDTO,
    ) -> AvailabilityRulesDTO:
        """Updates practitioner weekly working blocks and buffer parameters."""
        if rules_dto.professional_profile_id != professional_profile_id:
            raise ValidationError(
                "Availability rules payload professional_profile_id does not match target profile ID."
            )
        require_eligible_therapist(
            self.db,
            professional_profile_id=professional_profile_id,
            for_share=True,
            action_description="manage consultation availability rules",
        )
        _AVAILABILITY_RULES_STORE[professional_profile_id] = rules_dto
        return rules_dto

    def calculate_available_slots(
        self,
        professional_profile_id: uuid.UUID,
        service_id: uuid.UUID,
        start_date: date,
        end_date: date,
    ) -> AvailableSlotsResponseDTO:
        """
        Dynamically computes open consultation intervals.
        Combines service duration D_S and post-session buffer B_P into committed intervals,
        evaluates against active reservations in PostgreSQL, and filters out blackouts.
        """
        # 1. Validate query horizon
        if end_date < start_date:
            raise ValidationError("Query end_date must be greater than or equal to start_date.")
        if (end_date - start_date).days > 14:
            raise ValidationError("Query date window cannot exceed 14 consecutive days.")

        # 2. Fetch service definition & enforce ownership + practitioner commercial eligibility
        service = self.repo.get_professional_service(self.db, service_id)
        if not service or not service.is_active or service.professional_profile_id != professional_profile_id:
            raise NotFoundError(f"Active professional service '{service_id}' was not found.")

        require_eligible_therapist(
            self.db,
            professional_profile_id=professional_profile_id,
            require_published=True,
            for_share=True,
            action_description="expose consultation booking slots",
        )

        duration_minutes = service.duration_minutes
        rules = self.get_or_create_availability_rules(professional_profile_id)
        buffer_minutes = rules.buffer_minutes
        total_slot_minutes = duration_minutes + buffer_minutes

        # 3. Resolve timezone
        try:
            tz = ZoneInfo(rules.timezone)
        except Exception:
            tz = ZoneInfo("Africa/Nairobi")

        # 4. Determine window in UTC
        now_utc = datetime.now(timezone.utc)
        min_notice_delta = timedelta(hours=rules.advance_notice_hours)

        local_start_dt = datetime.combine(start_date, time.min, tzinfo=tz)
        local_end_dt = datetime.combine(end_date, time.max, tzinfo=tz)
        window_start_utc = local_start_dt.astimezone(timezone.utc)
        window_end_utc = local_end_dt.astimezone(timezone.utc)

        # 5. Fetch active reservations (with dual-tier lazy evaluation of expired holds)
        active_reservations = self.repo.get_active_reservations_in_window(
            self.db,
            professional_profile_id=professional_profile_id,
            start_window=window_start_utc,
            end_window=window_end_utc,
        )

        candidate_slots: List[AvailableSlotDTO] = []

        # 6. Iterate through each day in query range
        curr_date = start_date
        while curr_date <= end_date:
            weekday_idx = curr_date.weekday()  # 0=Monday, 6=Sunday

            # Find matching blocks for this weekday
            day_blocks = [
                b for b in rules.weekly_working_hours
                if b.day_of_week == weekday_idx or b.day_of_week == (weekday_idx + 1)
            ]

            for block in day_blocks:
                try:
                    b_start_h, b_start_m = map(int, block.start_time.split(":"))
                    b_end_h, b_end_m = map(int, block.end_time.split(":"))
                except ValueError:
                    continue

                block_start_local = datetime.combine(curr_date, time(b_start_h, b_start_m), tzinfo=tz)
                block_end_local = datetime.combine(curr_date, time(b_end_h, b_end_m), tzinfo=tz)

                # Discretize block into slots
                cursor_local = block_start_local
                while cursor_local + timedelta(minutes=total_slot_minutes) <= block_end_local:
                    slot_start_utc = cursor_local.astimezone(timezone.utc)
                    session_end_utc = (cursor_local + timedelta(minutes=duration_minutes)).astimezone(timezone.utc)
                    reservation_end_utc = (cursor_local + timedelta(minutes=total_slot_minutes)).astimezone(timezone.utc)

                    # Advance notice check
                    if slot_start_utc < now_utc + min_notice_delta:
                        cursor_local += timedelta(minutes=total_slot_minutes)
                        continue

                    # Calendar blackout check
                    is_blacked_out = False
                    for override in rules.calendar_overrides:
                        if override.override_type == "blackout":
                            o_start = override.start_datetime.astimezone(timezone.utc)
                            o_end = override.end_datetime.astimezone(timezone.utc)
                            if max(slot_start_utc, o_start) < min(reservation_end_utc, o_end):
                                is_blacked_out = True
                                break

                    if is_blacked_out:
                        cursor_local += timedelta(minutes=total_slot_minutes)
                        continue

                    # Collision check against active PostgreSQL slot reservations
                    has_collision = False
                    for res in active_reservations:
                        res_start = res.start_time.astimezone(timezone.utc)
                        res_end = res.end_time.astimezone(timezone.utc)
                        # Range intersection: max(s1, s2) < min(e1, e2)
                        if max(slot_start_utc, res_start) < min(reservation_end_utc, res_end):
                            has_collision = True
                            break

                    if not has_collision:
                        candidate_slots.append(
                            AvailableSlotDTO(
                                start_time=slot_start_utc,
                                end_time=session_end_utc,
                                local_start_time=cursor_local.isoformat(),
                                local_end_time=(cursor_local + timedelta(minutes=duration_minutes)).isoformat(),
                            )
                        )

                    # Step to next candidate slot interval
                    cursor_local += timedelta(minutes=total_slot_minutes)

            curr_date += timedelta(days=1)

        return AvailableSlotsResponseDTO(
            professional_profile_id=professional_profile_id,
            service_id=service_id,
            duration_minutes=duration_minutes,
            buffer_minutes=buffer_minutes,
            timezone=rules.timezone,
            available_slots=candidate_slots,
        )

    def _suggest_alternative_slots(
        self,
        professional_profile_id: uuid.UUID,
        service_id: uuid.UUID,
        reference_time: datetime,
        limit: int = 3,
    ) -> List[Dict[str, str]]:
        """Computes up to N alternative candidate slots following a concurrency collision."""
        try:
            start_d = reference_time.date()
            end_d = start_d + timedelta(days=5)
            avail = self.calculate_available_slots(
                professional_profile_id=professional_profile_id,
                service_id=service_id,
                start_date=start_d,
                end_date=end_d,
            )
            alternatives = []
            for slot in avail.available_slots:
                if slot.start_time > reference_time:
                    alternatives.append({
                        "start_time": slot.start_time.isoformat(),
                        "end_time": slot.end_time.isoformat(),
                    })
                    if len(alternatives) >= limit:
                        break
            return alternatives
        except Exception:
            return []

    # =========================================================================
    # SLOT RESERVATION & DIRECT BOOKING
    # =========================================================================

    def reserve_slot(
        self,
        client_user_id: uuid.UUID,
        professional_profile_id: uuid.UUID,
        service_id: uuid.UUID,
        start_time: datetime,
        idempotency_key: Optional[str] = None,
    ) -> Tuple[Booking, SlotReservation]:
        """
        Atomically secures a 15-minute slot reservation hold and creates a direct booking in 'pending_payment'.
        PostgreSQL GiST exclusion constraint (23P01) guarantees no two clients can hold overlapping intervals.
        """
        # Idempotency check
        if idempotency_key:
            payload_hash = _hash_payload({
                "client_user_id": client_user_id,
                "professional_profile_id": professional_profile_id,
                "service_id": service_id,
                "start_time": start_time,
            })
            if idempotency_key in _IDEMPOTENCY_STORE:
                cached_hash, (cached_b_id, cached_res_id) = _IDEMPOTENCY_STORE[idempotency_key]
                if cached_hash != payload_hash:
                    raise IdempotencyKeyPayloadMismatchError()
                b = self.repo.get_booking_by_id(self.db, cached_b_id)
                res = self.repo.get_slot_reservation(self.db, cached_res_id)
                if b and res:
                    return b, res

        # Service lookup & practitioner commercial eligibility enforcement
        service = self.repo.get_professional_service(self.db, service_id)
        if not service or not service.is_active or service.professional_profile_id != professional_profile_id:
            raise NotFoundError(f"Active professional service '{service_id}' was not found.")

        require_eligible_therapist(
            self.db,
            professional_profile_id=professional_profile_id,
            require_published=True,
            for_share=True,
            action_description="accept slot reservations",
        )

        duration_minutes = service.duration_minutes
        rules = self.get_or_create_availability_rules(professional_profile_id)
        buffer_minutes = rules.buffer_minutes

        # Normalization to UTC
        start_utc = start_time.astimezone(timezone.utc) if start_time.tzinfo else start_time.replace(tzinfo=timezone.utc)
        session_end_utc = start_utc + timedelta(minutes=duration_minutes)
        reservation_end_utc = start_utc + timedelta(minutes=duration_minutes + buffer_minutes)
        expires_at_utc = datetime.now(timezone.utc) + timedelta(minutes=15)

        # Attempt slot reservation insertion guarded by GiST exclusion constraint
        try:
            reservation = self.repo.create_slot_reservation(
                self.db,
                professional_profile_id=professional_profile_id,
                client_user_id=client_user_id,
                service_id=service_id,
                start_time=start_utc,
                end_time=reservation_end_utc,  # Buffer included in physical reservation!
                expires_at=expires_at_utc,
                status="reserved",
            )
        except SlotUnavailableConflictError as exc:
            # Suggest 3 alternative candidate slots
            suggestions = self._suggest_alternative_slots(professional_profile_id, service_id, start_utc)
            exc.details_dict["suggested_slots"] = suggestions
            raise exc

        # Create Direct Booking record
        ref_date = datetime.now(timezone.utc).strftime("%Y%m%d")
        ref_hex = uuid.uuid4().hex[:6].upper()
        booking_reference = f"BK-{ref_date}-{ref_hex}"

        booking = self.repo.create_booking(
            self.db,
            booking_reference=booking_reference,
            client_user_id=client_user_id,
            professional_profile_id=professional_profile_id,
            service_id=service_id,
            start_time=start_utc,
            end_time=session_end_utc,
            price_snapshot=service.price,
            currency_snapshot=service.currency,
            booking_type="direct_booking",
            status="pending_payment",
            slot_reservation_id=reservation.id,
        )

        if idempotency_key:
            _IDEMPOTENCY_STORE[idempotency_key] = (payload_hash, (booking.id, reservation.id))

        return booking, reservation

    # =========================================================================
    # BOOKING REQUEST LIFECYCLE
    # =========================================================================

    def create_booking_request(
        self,
        client_user_id: uuid.UUID,
        professional_profile_id: uuid.UUID,
        service_id: uuid.UUID,
        requested_start_time: datetime,
        client_note: Optional[str] = None,
        idempotency_key: Optional[str] = None,
    ) -> Booking:
        """
        Creates an asynchronous booking request in 'pending_acceptance'.
        Does NOT insert a SlotReservation row prior to therapist review.
        """
        if idempotency_key:
            payload_hash = _hash_payload({
                "client_user_id": client_user_id,
                "professional_profile_id": professional_profile_id,
                "service_id": service_id,
                "requested_start_time": requested_start_time,
            })
            if idempotency_key in _IDEMPOTENCY_STORE:
                cached_hash, cached_b_id = _IDEMPOTENCY_STORE[idempotency_key]
                if cached_hash != payload_hash:
                    raise IdempotencyKeyPayloadMismatchError()
                b = self.repo.get_booking_by_id(self.db, cached_b_id)
                if b:
                    return b

        service = self.repo.get_professional_service(self.db, service_id)
        if not service or not service.is_active or service.professional_profile_id != professional_profile_id:
            raise NotFoundError(f"Active professional service '{service_id}' was not found.")

        require_eligible_therapist(
            self.db,
            professional_profile_id=professional_profile_id,
            require_published=True,
            for_share=True,
            action_description="receive booking requests",
        )

        start_utc = requested_start_time.astimezone(timezone.utc) if requested_start_time.tzinfo else requested_start_time.replace(tzinfo=timezone.utc)
        session_end_utc = start_utc + timedelta(minutes=service.duration_minutes)

        ref_date = datetime.now(timezone.utc).strftime("%Y%m%d")
        ref_hex = uuid.uuid4().hex[:6].upper()
        booking_reference = f"REQ-{ref_date}-{ref_hex}"

        booking = self.repo.create_booking(
            self.db,
            booking_reference=booking_reference,
            client_user_id=client_user_id,
            professional_profile_id=professional_profile_id,
            service_id=service_id,
            start_time=start_utc,
            end_time=session_end_utc,
            price_snapshot=service.price,
            currency_snapshot=service.currency,
            booking_type="booking_request",
            status="pending_acceptance",
            slot_reservation_id=None,  # No reservation locked!
            cancellation_reason=client_note,
        )

        if idempotency_key:
            _IDEMPOTENCY_STORE[idempotency_key] = (payload_hash, booking.id)

        return booking

    # =========================================================================
    # NEGOTIATION PROTOCOL (3-WAY ACTION)
    # =========================================================================

    def accept_booking_request(
        self,
        booking_id: uuid.UUID,
        professional_user_id: uuid.UUID,
        idempotency_key: Optional[str] = None,
    ) -> Booking:
        """
        Professional accepts a booking request.
        Atomically secures a 15-minute slot hold and transitions status to 'approved'.
        """
        booking = self.repo.get_booking_by_id(self.db, booking_id, for_update=True)
        if not booking:
            raise BookingNotFoundError(booking_id)

        # Ownership check
        profile = self.repo.get_professional_profile(self.db, booking.professional_profile_id)
        if not profile or profile.user_id != professional_user_id:
            raise PermissionDeniedError("Only the assigned professional may accept this booking request.")

        require_eligible_therapist(
            self.db,
            professional_profile_id=booking.professional_profile_id,
            for_share=True,
            action_description="accept consultation booking requests",
        )

        if booking.status != "pending_acceptance":
            raise BookingStateTransitionError(booking.status, "approved", "Only pending_acceptance requests can be accepted.")

        service = self.repo.get_professional_service(self.db, booking.service_id)
        if not service or service.professional_profile_id != booking.professional_profile_id:
            raise NotFoundError(f"Service '{booking.service_id}' was not found.")

        rules = self.get_or_create_availability_rules(booking.professional_profile_id)
        buffer_minutes = rules.buffer_minutes
        duration_minutes = service.duration_minutes

        start_utc = booking.start_time
        reservation_end_utc = start_utc + timedelta(minutes=duration_minutes + buffer_minutes)
        expires_at_utc = datetime.now(timezone.utc) + timedelta(minutes=15)

        # Allocate slot reservation
        reservation = self.repo.create_slot_reservation(
            self.db,
            professional_profile_id=booking.professional_profile_id,
            client_user_id=booking.client_user_id,
            service_id=booking.service_id,
            start_time=start_utc,
            end_time=reservation_end_utc,
            expires_at=expires_at_utc,
            status="reserved",
        )

        booking.slot_reservation_id = reservation.id
        booking.status = "approved"
        booking.updated_at = datetime.now(timezone.utc)
        self.db.flush()

        return booking

    def reject_booking_request(
        self,
        booking_id: uuid.UUID,
        professional_user_id: uuid.UUID,
        rejection_reason: str,
        idempotency_key: Optional[str] = None,
    ) -> Booking:
        """Professional declines a booking request with explanation."""
        booking = self.repo.get_booking_by_id(self.db, booking_id, for_update=True)
        if not booking:
            raise BookingNotFoundError(booking_id)

        profile = self.repo.get_professional_profile(self.db, booking.professional_profile_id)
        if not profile or profile.user_id != professional_user_id:
            raise PermissionDeniedError("Only the assigned professional may reject this booking request.")

        if booking.status not in ("pending_acceptance", "counter_proposed", "approved"):
            raise BookingStateTransitionError(booking.status, "rejected")

        # Release reservation if hold was allocated
        if booking.slot_reservation_id:
            res = self.repo.get_slot_reservation(self.db, booking.slot_reservation_id, for_update=True)
            if res and res.status == "reserved":
                res.status = "released"

        now_utc = datetime.now(timezone.utc)
        booking.status = "rejected"
        booking.cancellation_reason = rejection_reason
        booking.updated_at = now_utc
        self._cancel_open_unpaid_obligations(booking.id, now_utc)
        self.db.flush()

        return booking

    def _cancel_open_unpaid_obligations(self, booking_id: uuid.UUID, now_utc: datetime) -> None:
        """Cancels any open unpaid FinancialObligation rows targeting this booking."""
        open_obligations = list(
            self.db.execute(
                select(FinancialObligation)
                .where(
                    FinancialObligation.target_type.in_(("session", "booking")),
                    FinancialObligation.target_id == booking_id,
                    FinancialObligation.status.in_(("pending", "partially_paid")),
                    FinancialObligation.amount_paid == Decimal("0.00"),
                )
                .order_by(FinancialObligation.id.asc())
                .with_for_update()
            ).scalars().all()
        )
        for ob in open_obligations:
            ob.status = "cancelled"
            ob.updated_at = now_utc

    def counter_propose_booking(
        self,
        booking_id: uuid.UUID,
        professional_user_id: uuid.UUID,
        proposed_start_time: datetime,
        proposed_end_time: Optional[datetime] = None,
        therapist_note: Optional[str] = None,
        alternative_start_times: Optional[List[datetime]] = None,
        idempotency_key: Optional[str] = None,
    ) -> Booking:
        """Professional counter-proposes alternative consultation times."""
        booking = self.repo.get_booking_by_id(self.db, booking_id, for_update=True)
        if not booking:
            raise BookingNotFoundError(booking_id)

        profile = self.repo.get_professional_profile(self.db, booking.professional_profile_id)
        if not profile or profile.user_id != professional_user_id:
            raise PermissionDeniedError("Only the assigned professional may counter-propose times.")

        require_eligible_therapist(
            self.db,
            professional_profile_id=booking.professional_profile_id,
            for_share=True,
            action_description="counter-propose consultation times",
        )

        if booking.status != "pending_acceptance":
            raise BookingStateTransitionError(booking.status, "counter_proposed")

        service = self.repo.get_professional_service(self.db, booking.service_id)
        duration_minutes = service.duration_minutes if service else 50

        start_utc = proposed_start_time.astimezone(timezone.utc) if proposed_start_time.tzinfo else proposed_start_time.replace(tzinfo=timezone.utc)
        end_utc = proposed_end_time or (start_utc + timedelta(minutes=duration_minutes))

        booking.start_time = start_utc
        booking.end_time = end_utc
        booking.status = "counter_proposed"
        booking.cancellation_reason = therapist_note
        booking.updated_at = datetime.now(timezone.utc)
        self.db.flush()

        return booking

    def accept_counter_proposal(
        self,
        booking_id: uuid.UUID,
        client_user_id: uuid.UUID,
        selected_start_time: Optional[datetime] = None,
        idempotency_key: Optional[str] = None,
    ) -> Booking:
        """Client accepts counter-proposal; allocates 15m hold and transitions to 'approved'."""
        booking = self.repo.get_booking_by_id(self.db, booking_id, for_update=True)
        if not booking:
            raise BookingNotFoundError(booking_id)

        if booking.client_user_id != client_user_id:
            raise PermissionDeniedError("Only the client may accept this counter-proposal.")

        if booking.status != "counter_proposed":
            raise BookingStateTransitionError(booking.status, "approved", "Booking is not in counter_proposed state.")

        require_eligible_therapist(
            self.db,
            professional_profile_id=booking.professional_profile_id,
            for_share=True,
            action_description="complete counter-proposal booking approval",
        )

        service = self.repo.get_professional_service(self.db, booking.service_id)
        duration_minutes = service.duration_minutes if service else 50
        rules = self.get_or_create_availability_rules(booking.professional_profile_id)
        buffer_minutes = rules.buffer_minutes

        start_utc = selected_start_time or booking.start_time
        if start_utc.tzinfo is None:
            start_utc = start_utc.replace(tzinfo=timezone.utc)
        else:
            start_utc = start_utc.astimezone(timezone.utc)

        session_end_utc = start_utc + timedelta(minutes=duration_minutes)
        reservation_end_utc = start_utc + timedelta(minutes=duration_minutes + buffer_minutes)
        expires_at_utc = datetime.now(timezone.utc) + timedelta(minutes=15)

        # Allocate slot reservation
        reservation = self.repo.create_slot_reservation(
            self.db,
            professional_profile_id=booking.professional_profile_id,
            client_user_id=client_user_id,
            service_id=booking.service_id,
            start_time=start_utc,
            end_time=reservation_end_utc,
            expires_at=expires_at_utc,
            status="reserved",
        )

        booking.start_time = start_utc
        booking.end_time = session_end_utc
        booking.slot_reservation_id = reservation.id
        booking.status = "approved"
        booking.updated_at = datetime.now(timezone.utc)
        self.db.flush()

        return booking

    def decline_counter_proposal(
        self,
        booking_id: uuid.UUID,
        client_user_id: uuid.UUID,
        idempotency_key: Optional[str] = None,
    ) -> Booking:
        """Client declines counter-proposal."""
        booking = self.repo.get_booking_by_id(self.db, booking_id, for_update=True)
        if not booking:
            raise BookingNotFoundError(booking_id)

        if booking.client_user_id != client_user_id:
            raise PermissionDeniedError("Only the client may decline this counter-proposal.")

        if booking.status != "counter_proposed":
            raise BookingStateTransitionError(booking.status, "rejected")

        booking.status = "rejected"
        booking.cancellation_reason = "Client declined alternative proposal"
        booking.updated_at = datetime.now(timezone.utc)
        self.db.flush()

        return booking

    # =========================================================================
    # CONFIRMATION & SESSION PROVISIONING
    # =========================================================================

    def confirm_booking(
        self,
        booking_id: uuid.UUID,
        payment_reference: str,
        idempotency_key: Optional[str] = None,
        *,
        principal: Optional[AuthenticatedPrincipal] = None,
        require_verified_payment: bool = False,
    ) -> Booking:
        """
        Transitions booking to 'confirmed' upon payment settlement.
        Locks reservation to 'confirmed' and provisions SessionModel stub.
        When called from the public API (`require_verified_payment=True`), enforces
        that paid bookings have an authoritative settled PaymentAllocation or elevated role.
        """
        booking = self.repo.get_booking_by_id(self.db, booking_id, for_update=True)
        if not booking:
            raise BookingNotFoundError(booking_id)

        is_elevated = principal is not None and any(
            r in ("admin", "super_admin", "finance_manager", "financial_controller")
            for r in principal.roles
        )
        if principal is not None and not is_elevated and booking.client_user_id != principal.id:
            raise PermissionDeniedError(
                "Access denied: only the booking client or authorized staff may confirm this booking."
            )

        if require_verified_payment and not is_elevated and booking.price_snapshot > Decimal("0.00"):
            settled_amount = self.db.scalar(
                select(func.coalesce(func.sum(PaymentAllocation.allocated_amount), Decimal("0.00")))
                .join(FinancialObligation, FinancialObligation.id == PaymentAllocation.obligation_id)
                .join(Payment, Payment.id == PaymentAllocation.payment_id)
                .where(
                    FinancialObligation.target_id == booking.id,
                    FinancialObligation.target_type.in_(("session", "booking")),
                    FinancialObligation.debtor_user_id == booking.client_user_id,
                    FinancialObligation.status != "cancelled",
                    FinancialObligation.currency == booking.currency_snapshot,
                    PaymentAllocation.currency == booking.currency_snapshot,
                    Payment.status == "completed",
                )
            ) or Decimal("0.00")
            refunded_amount = self.db.scalar(
                select(func.coalesce(func.sum(Refund.amount), Decimal("0.00")))
                .join(PaymentAllocation, PaymentAllocation.id == Refund.payment_allocation_id)
                .join(FinancialObligation, FinancialObligation.id == PaymentAllocation.obligation_id)
                .join(Payment, Payment.id == PaymentAllocation.payment_id)
                .where(
                    FinancialObligation.target_id == booking.id,
                    FinancialObligation.target_type.in_(("session", "booking")),
                    FinancialObligation.debtor_user_id == booking.client_user_id,
                    FinancialObligation.status != "cancelled",
                    FinancialObligation.currency == booking.currency_snapshot,
                    PaymentAllocation.currency == booking.currency_snapshot,
                    Payment.status == "completed",
                    Refund.status.in_(("approved", "completed")),
                )
            ) or Decimal("0.00")
            net_settled = settled_amount - refunded_amount
            partially_or_paid_obligations = list(
                self.db.scalars(
                    select(FinancialObligation).where(
                        FinancialObligation.target_id == booking.id,
                        FinancialObligation.target_type.in_(("session", "booking")),
                        FinancialObligation.debtor_user_id == booking.client_user_id,
                        FinancialObligation.currency == booking.currency_snapshot,
                        FinancialObligation.status.in_(("paid", "partially_paid")),
                    )
                ).all()
            )
            if net_settled < booking.price_snapshot or (
                partially_or_paid_obligations
                and sum((ob.amount_paid for ob in partially_or_paid_obligations), Decimal("0.00"))
                < booking.price_snapshot
            ):
                raise DomainException(
                    status_code=status.HTTP_402_PAYMENT_REQUIRED,
                    code="PAYMENT_REQUIRED_FOR_BOOKING_CONFIRMATION",
                    message=(
                        "Paid bookings cannot be confirmed without verified payment settlement."
                    ),
                )

        if booking.status not in ("pending_payment", "approved", "confirmed"):
            raise BookingStateTransitionError(
                booking.status,
                "confirmed",
                "Only pending_payment, approved, or confirmed bookings may be confirmed.",
            )

        require_eligible_therapist(
            self.db,
            professional_profile_id=booking.professional_profile_id,
            for_share=True,
            action_description="confirm consultation bookings",
        )

        if booking.status != "confirmed":
            now_utc = datetime.now(timezone.utc)
            # Upgrade reservation status to confirmed after verifying hold validity / absence of competitors
            res: Optional[SlotReservation] = None
            if booking.slot_reservation_id:
                res = self.repo.get_slot_reservation(self.db, booking.slot_reservation_id, for_update=True)

            if res is not None:
                expires_utc = None
                if res.expires_at is not None:
                    expires_utc = (
                        res.expires_at.replace(tzinfo=timezone.utc)
                        if res.expires_at.tzinfo is None
                        else res.expires_at.astimezone(timezone.utc)
                    )
                is_active_hold = res.status == "reserved" and (
                    expires_utc is None or expires_utc >= now_utc
                )
                if not is_active_hold:
                    res_start_utc = (
                        res.start_time.replace(tzinfo=timezone.utc)
                        if res.start_time.tzinfo is None
                        else res.start_time.astimezone(timezone.utc)
                    )
                    res_end_utc = (
                        res.end_time.replace(tzinfo=timezone.utc)
                        if res.end_time.tzinfo is None
                        else res.end_time.astimezone(timezone.utc)
                    )
                    competing = [
                        r
                        for r in self.repo.get_active_reservations_in_window(
                            self.db,
                            booking.professional_profile_id,
                            res_start_utc,
                            res_end_utc,
                        )
                        if r.id != res.id
                    ]
                    if competing:
                        raise SlotUnavailableConflictError(
                            message="The reservation hold for this booking has expired and the slot is no longer available."
                        )
                res.status = "confirmed"
            else:
                res_start_utc = (
                    booking.start_time.replace(tzinfo=timezone.utc)
                    if booking.start_time.tzinfo is None
                    else booking.start_time.astimezone(timezone.utc)
                )
                booking_end_utc = (
                    booking.end_time.replace(tzinfo=timezone.utc)
                    if booking.end_time.tzinfo is None
                    else booking.end_time.astimezone(timezone.utc)
                )
                rules = self.get_or_create_availability_rules(booking.professional_profile_id)
                buffer_minutes = rules.buffer_minutes if rules else 0
                res_end_utc = booking_end_utc + timedelta(minutes=buffer_minutes)
                competing = self.repo.get_active_reservations_in_window(
                    self.db,
                    booking.professional_profile_id,
                    res_start_utc,
                    res_end_utc,
                )
                if competing:
                    raise SlotUnavailableConflictError(
                        message="The requested consultation slot is already reserved or booked by another client."
                    )
                new_res = self.repo.create_slot_reservation(
                    self.db,
                    professional_profile_id=booking.professional_profile_id,
                    client_user_id=booking.client_user_id,
                    service_id=booking.service_id,
                    start_time=res_start_utc,
                    end_time=res_end_utc,
                    expires_at=res_end_utc,
                    status="confirmed",
                )
                booking.slot_reservation_id = new_res.id

            booking.status = "confirmed"
            booking.updated_at = now_utc
            try:
                with self.db.begin_nested():
                    self.db.flush()
            except (IntegrityError, DBAPIError) as exc:
                err_msg = str(exc).lower()
                if (
                    "23p01" in err_msg
                    or "ex_slot_reservations_no_overlap" in err_msg
                    or "exclusion constraint" in err_msg
                    or "exclusion_violation" in err_msg
                ):
                    raise SlotUnavailableConflictError(
                        message="The requested consultation slot is already reserved or booked by another client."
                    ) from exc
                raise

        # Provision SessionModel stub
        profile = self.repo.get_professional_profile(self.db, booking.professional_profile_id)
        pro_user_id = profile.user_id if profile else booking.professional_profile_id

        existing_session = self.repo.get_session_by_booking_id(self.db, booking.id)
        if not existing_session:
            self.repo.create_session_stub(
                self.db,
                booking_id=booking.id,
                professional_user_id=pro_user_id,
                client_user_id=booking.client_user_id,
                session_status="scheduled",
            )

        return booking

    # =========================================================================
    # RESCHEDULING & CANCELLATION WORKFLOWS
    # =========================================================================

    def reschedule_booking(
        self,
        booking_id: uuid.UUID,
        user_id: uuid.UUID,
        new_start_time: datetime,
        reason: str,
        idempotency_key: Optional[str] = None,
    ) -> Booking:
        """
        Atomically reschedules a confirmed appointment.
        Enforces 24-hour advance notice cutoff window.
        """
        booking = self.repo.get_booking_by_id(self.db, booking_id, for_update=True)
        if not booking:
            raise BookingNotFoundError(booking_id)

        # Authorization: client or assigned professional
        profile = self.repo.get_professional_profile(self.db, booking.professional_profile_id)
        is_pro = (profile and profile.user_id == user_id)
        is_client = (booking.client_user_id == user_id)
        if not (is_pro or is_client):
            raise PermissionDeniedError("Only appointment participants may reschedule.")

        if booking.status != "confirmed":
            raise BookingStateTransitionError(booking.status, "confirmed", "Only confirmed bookings can be rescheduled.")

        require_eligible_therapist(
            self.db,
            professional_profile_id=booking.professional_profile_id,
            for_share=True,
            action_description="reschedule confirmed consultations",
        )

        # Enforce 24-hour cutoff window
        now_utc = datetime.now(timezone.utc)
        booking_start_utc = booking.start_time.astimezone(timezone.utc) if booking.start_time.tzinfo else booking.start_time.replace(tzinfo=timezone.utc)

        if booking_start_utc - now_utc < timedelta(hours=24):
            raise RescheduleCutoffWindowError(
                "Rescheduling must occur at least 24 hours prior to consultation start."
            )

        service = self.repo.get_professional_service(self.db, booking.service_id)
        duration_minutes = service.duration_minutes if service else 50
        rules = self.get_or_create_availability_rules(booking.professional_profile_id)
        buffer_minutes = rules.buffer_minutes

        new_start_utc = new_start_time.astimezone(timezone.utc) if new_start_time.tzinfo else new_start_time.replace(tzinfo=timezone.utc)
        new_session_end_utc = new_start_utc + timedelta(minutes=duration_minutes)
        new_res_end_utc = new_start_utc + timedelta(minutes=duration_minutes + buffer_minutes)

        # 1. Allocate new slot reservation (guarded by GiST exclusion)
        new_res = self.repo.create_slot_reservation(
            self.db,
            professional_profile_id=booking.professional_profile_id,
            client_user_id=booking.client_user_id,
            service_id=booking.service_id,
            start_time=new_start_utc,
            end_time=new_res_end_utc,
            expires_at=new_session_end_utc,
            status="confirmed",
        )

        # 2. Release old slot reservation
        if booking.slot_reservation_id:
            old_res = self.repo.get_slot_reservation(self.db, booking.slot_reservation_id, for_update=True)
            if old_res:
                old_res.status = "released"

        # 3. Mutate booking
        booking.start_time = new_start_utc
        booking.end_time = new_session_end_utc
        booking.slot_reservation_id = new_res.id
        booking.status = "confirmed"
        booking.updated_at = datetime.now(timezone.utc)
        self.db.flush()

        return booking

    def cancel_booking(
        self,
        booking_id: uuid.UUID,
        user_id: uuid.UUID,
        reason: str,
        idempotency_key: Optional[str] = None,
    ) -> Tuple[Booking, Optional[SlotReservation], float, str]:
        """
        Cancels a booking and releases the slot reservation.
        Enforces cancellation reason >= 10 characters.
        Preserves Group E authority: calculates refund eligibility flag without executing monetary ledgers.
        """
        if len(reason.strip()) < 10:
            raise CancellationReasonTooShortError(
                "Cancellation reason must be at least 10 characters in length."
            )

        booking = self.repo.get_booking_by_id(self.db, booking_id, for_update=True)
        if not booking:
            raise BookingNotFoundError(booking_id)

        # Authorization: client or assigned professional
        profile = self.repo.get_professional_profile(self.db, booking.professional_profile_id)
        is_pro = (profile and profile.user_id == user_id)
        is_client = (booking.client_user_id == user_id)
        if not (is_pro or is_client):
            raise PermissionDeniedError("Only appointment participants or admins may cancel this booking.")

        if booking.status in ("completed", "cancelled"):
            raise BookingStateTransitionError(booking.status, "cancelled")

        # Release reservation hold
        released_res: Optional[SlotReservation] = None
        if booking.slot_reservation_id:
            released_res = self.repo.get_slot_reservation(self.db, booking.slot_reservation_id, for_update=True)
            if released_res:
                released_res.status = "released"

        # Calculate temporal notice window
        now_utc = datetime.now(timezone.utc)
        start_utc = booking.start_time.astimezone(timezone.utc) if booking.start_time.tzinfo else booking.start_time.replace(tzinfo=timezone.utc)
        hours_before = (start_utc - now_utc).total_seconds() / 3600.0

        refund_eligibility = "full_refund" if hours_before >= 24.0 else "no_refund"

        booking.status = "cancelled"
        booking.cancellation_reason = reason.strip()
        booking.updated_at = now_utc
        self._cancel_open_unpaid_obligations(booking.id, now_utc)
        self.db.flush()

        # Update session status if existing
        session_model = self.repo.get_session_by_booking_id(self.db, booking.id)
        if session_model:
            session_model.session_status = "cancelled"
            session_model.updated_at = now_utc
            self.db.flush()

        return booking, released_res, round(hours_before, 2), refund_eligibility

    # =========================================================================
    # POST-SESSION ATTENDANCE RECORDING
    # =========================================================================

    def record_attendance(
        self,
        booking_id: uuid.UUID,
        user_id: uuid.UUID,
        attendance_status: str,
        attendance_notes: Optional[str] = None,
        idempotency_key: Optional[str] = None,
    ) -> Booking:
        """Records clinical consultation attendance disposition."""
        booking = self.repo.get_booking_by_id(self.db, booking_id, for_update=True)
        if not booking:
            raise BookingNotFoundError(booking_id)

        profile = self.repo.get_professional_profile(self.db, booking.professional_profile_id)
        is_pro = (profile and profile.user_id == user_id)
        if not is_pro:
            raise PermissionDeniedError("Only the assigned professional or platform admin may record attendance.")

        if booking.status != "confirmed":
            raise BookingStateTransitionError(
                booking.status,
                attendance_status,
                "Attendance can only be recorded for confirmed bookings.",
            )

        new_booking_status = "completed" if attendance_status == "attended" else "no_show"

        booking.status = new_booking_status
        if attendance_notes:
            booking.cancellation_reason = attendance_notes
        booking.updated_at = datetime.now(timezone.utc)
        self.db.flush()

        session_model = self.repo.get_session_by_booking_id(self.db, booking.id)
        if session_model:
            session_model.session_status = new_booking_status
            session_model.updated_at = datetime.now(timezone.utc)
            self.db.flush()

        # APP-01 Clinical Relationship Trigger: Upon confirmed session attendance,
        # an established clinical relationship is created if one does not already exist.
        if attendance_status == "attended":
            try:
                from psychhub_db.models.engagements import ClientProfessionalRelationship
                existing_rel = self.db.scalars(
                    select(ClientProfessionalRelationship).where(
                        ClientProfessionalRelationship.client_user_id == booking.client_user_id,
                        ClientProfessionalRelationship.professional_profile_id == booking.professional_profile_id,
                        ClientProfessionalRelationship.status == "active",
                    )
                ).first()
                if not existing_rel:
                    from backend.app.modules.engagements.trigger_strategy import get_active_trigger_strategy
                    trigger_strat = get_active_trigger_strategy()
                    if trigger_strat.can_create_relationship("confirmed_session_attended", booking.client_user_id, booking.professional_profile_id):
                        trigger_strat.execute_trigger(
                            trigger_event="confirmed_session_attended",
                            client_user_id=booking.client_user_id,
                            professional_profile_id=booking.professional_profile_id,
                            db=self.db,
                        )
            except Exception as e:
                logger.warning("Clinical relationship creation on attendance trigger encountered: %s", e)

        return booking
