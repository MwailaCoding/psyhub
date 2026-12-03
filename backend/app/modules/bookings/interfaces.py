"""Public contract interface and domain exceptions for the Bookings module."""
from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID

from fastapi import status

from backend.app.core.exceptions import (
    ConflictError,
    DomainException,
    NotFoundError,
    SlotUnavailableConflictError,
    ValidationError,
)
from backend.app.modules.bookings.schemas import (
    AvailableSlotsResponseDTO,
)
from psychhub_db.models.bookings import Booking, SessionModel, SlotReservation


# =============================================================================
# DOMAIN EXCEPTIONS
# =============================================================================

class BookingNotFoundError(NotFoundError):
    """Raised when a requested booking record does not exist."""
    def __init__(self, booking_id: UUID | str):
        super().__init__(
            message=f"Booking '{booking_id}' was not found.",
            code="BOOKING_NOT_FOUND",
        )


class ReservationNotFoundError(NotFoundError):
    """Raised when a requested slot reservation record does not exist."""
    def __init__(self, reservation_id: UUID | str):
        super().__init__(
            message=f"Slot reservation '{reservation_id}' was not found.",
            code="RESERVATION_NOT_FOUND",
        )


class RescheduleCutoffWindowError(DomainException):
    """Raised when a reschedule is attempted inside the 24-hour cutoff window."""
    def __init__(self, message: str = "Rescheduling requires at least 24 hours advance notice."):
        super().__init__(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="RESCHEDULE_WINDOW_CLOSED",
            message=message,
        )


class BookingStateTransitionError(ConflictError):
    """Raised when an illegal booking state machine transition is attempted."""
    def __init__(self, current_status: str, target_status: str, detail: Optional[str] = None):
        msg = f"Cannot transition booking from '{current_status}' to '{target_status}'."
        if detail:
            msg += f" {detail}"
        super().__init__(
            message=msg,
            code="INVALID_STATE_TRANSITION",
        )


class CancellationReasonTooShortError(ValidationError):
    """Raised when cancellation reason is less than 10 characters."""
    def __init__(self, message: str = "Cancellation reason must be at least 10 characters in length."):
        super().__init__(
            message=message,
            code="CANCELLATION_REASON_MIN_LENGTH_VIOLATED",
        )


class IdempotencyKeyPayloadMismatchError(DomainException):
    """Raised when an idempotency key is replayed with divergent request parameters."""
    def __init__(self, message: str = "Idempotency key was previously executed with different parameters."):
        super().__init__(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="IDEMPOTENCY_KEY_PAYLOAD_MISMATCH",
            message=message,
        )


# =============================================================================
# SERVICE PROTOCOL INTERFACE
# =============================================================================

class IBookingsDomainService(ABC):
    """Abstract interface for cross-domain booking operations and availability queries."""

    @abstractmethod
    def reserve_slot(
        self,
        client_user_id: UUID,
        professional_profile_id: UUID,
        service_id: UUID,
        start_time: datetime,
        idempotency_key: Optional[str] = None,
    ) -> Tuple[Booking, SlotReservation]:
        """Atomically allocates a 15-minute slot hold and creates a direct booking in 'pending_payment'."""
        pass

    @abstractmethod
    def create_booking_request(
        self,
        client_user_id: UUID,
        professional_profile_id: UUID,
        service_id: UUID,
        requested_start_time: datetime,
        client_note: Optional[str] = None,
        idempotency_key: Optional[str] = None,
    ) -> Booking:
        """Creates a booking request in 'pending_acceptance' without allocating a slot hold."""
        pass

    @abstractmethod
    def confirm_booking(
        self,
        booking_id: UUID,
        payment_reference: str,
        idempotency_key: Optional[str] = None,
    ) -> Booking:
        """Transitions booking to 'confirmed', confirms reservation, and provisions session stub."""
        pass

    @abstractmethod
    def accept_booking_request(
        self,
        booking_id: UUID,
        professional_user_id: UUID,
        idempotency_key: Optional[str] = None,
    ) -> Booking:
        """Professional accepts request, allocating 15m slot hold and transitioning status to 'approved'."""
        pass

    @abstractmethod
    def reject_booking_request(
        self,
        booking_id: UUID,
        professional_user_id: UUID,
        rejection_reason: str,
        idempotency_key: Optional[str] = None,
    ) -> Booking:
        """Professional declines booking request with reason."""
        pass

    @abstractmethod
    def counter_propose_booking(
        self,
        booking_id: UUID,
        professional_user_id: UUID,
        proposed_start_time: datetime,
        proposed_end_time: Optional[datetime] = None,
        therapist_note: Optional[str] = None,
        alternative_start_times: Optional[List[datetime]] = None,
        idempotency_key: Optional[str] = None,
    ) -> Booking:
        """Professional proposes alternative appointment times."""
        pass

    @abstractmethod
    def accept_counter_proposal(
        self,
        booking_id: UUID,
        client_user_id: UUID,
        selected_start_time: Optional[datetime] = None,
        idempotency_key: Optional[str] = None,
    ) -> Booking:
        """Client accepts counter-proposal, securing 15-minute hold and transitioning to 'approved'."""
        pass

    @abstractmethod
    def decline_counter_proposal(
        self,
        booking_id: UUID,
        client_user_id: UUID,
        idempotency_key: Optional[str] = None,
    ) -> Booking:
        """Client declines counter-proposal."""
        pass

    @abstractmethod
    def reschedule_booking(
        self,
        booking_id: UUID,
        user_id: UUID,
        new_start_time: datetime,
        reason: str,
        idempotency_key: Optional[str] = None,
    ) -> Booking:
        """Atomically swaps appointment slots enforcing 24h cutoff window."""
        pass

    @abstractmethod
    def cancel_booking(
        self,
        booking_id: UUID,
        user_id: UUID,
        reason: str,
        idempotency_key: Optional[str] = None,
    ) -> Tuple[Booking, Optional[SlotReservation], float, str]:
        """Cancels booking, releases GiST reservation, and returns audit metadata."""
        pass

    @abstractmethod
    def record_attendance(
        self,
        booking_id: UUID,
        user_id: UUID,
        attendance_status: str,
        attendance_notes: Optional[str] = None,
        idempotency_key: Optional[str] = None,
    ) -> Booking:
        """Records clinical consultation attendance disposition."""
        pass

    @abstractmethod
    def calculate_available_slots(
        self,
        professional_profile_id: UUID,
        service_id: UUID,
        start_date: date,
        end_date: date,
    ) -> AvailableSlotsResponseDTO:
        """Dynamically computes candidate open appointment intervals."""
        pass


__all__ = [
    "IBookingsDomainService",
    "BookingNotFoundError",
    "ReservationNotFoundError",
    "RescheduleCutoffWindowError",
    "BookingStateTransitionError",
    "CancellationReasonTooShortError",
    "IdempotencyKeyPayloadMismatchError",
    "SlotUnavailableConflictError",
]
