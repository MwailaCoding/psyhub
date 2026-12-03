"""Pydantic v2 DTO Schemas for Booking and Availability Management."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


# =============================================================================
# AVAILABILITY & WORKING HOURS SCHEMAS
# =============================================================================

class WeeklyScheduleBlockDTO(BaseModel):
    """Weekly working hours block definition."""
    model_config = ConfigDict(from_attributes=True)

    day_of_week: int = Field(..., ge=0, le=7, description="0=Monday (or 1=Monday) through 6/7=Sunday")
    start_time: str = Field(..., pattern=r"^\d{2}:\d{2}$", description="Local 24h format HH:MM, e.g. '09:00'")
    end_time: str = Field(..., pattern=r"^\d{2}:\d{2}$", description="Local 24h format HH:MM, e.g. '17:00'")


class ScheduleOverrideDTO(BaseModel):
    """Calendar blackout or custom override definition."""
    model_config = ConfigDict(from_attributes=True)

    start_datetime: datetime = Field(..., description="Override window start (ISO 8601)")
    end_datetime: datetime = Field(..., description="Override window end (ISO 8601)")
    reason: Optional[str] = Field(None, max_length=255, description="Administrative note or holiday description")
    override_type: str = Field("blackout", pattern="^(blackout|custom_hours)$", description="Type of calendar override")


class AvailabilityRulesDTO(BaseModel):
    """Complete practitioner availability rule configuration."""
    model_config = ConfigDict(from_attributes=True)

    professional_profile_id: UUID
    timezone: str = Field("Africa/Nairobi", max_length=64, description="IANA timezone name")
    buffer_minutes: int = Field(10, ge=0, le=60, description="Post-session rest/admin buffer")
    advance_notice_hours: int = Field(2, ge=0, le=168, description="Minimum notice prior to booking")
    max_advance_booking_days: int = Field(30, ge=1, le=90, description="Maximum forward booking horizon")
    weekly_working_hours: List[WeeklyScheduleBlockDTO] = Field(default_factory=list)
    calendar_overrides: List[ScheduleOverrideDTO] = Field(default_factory=list)


class AvailableSlotDTO(BaseModel):
    """Candidate consultation slot item."""
    model_config = ConfigDict(from_attributes=True)

    start_time: datetime = Field(..., description="Normalized UTC start timestamp")
    end_time: datetime = Field(..., description="Normalized UTC end timestamp (clinical end)")
    local_start_time: Optional[str] = Field(None, description="Local presentation timestamp string")
    local_end_time: Optional[str] = Field(None, description="Local presentation timestamp string")


class AvailableSlotsResponseDTO(BaseModel):
    """Available slots query response payload."""
    model_config = ConfigDict(from_attributes=True)

    professional_profile_id: UUID
    service_id: UUID
    duration_minutes: int
    buffer_minutes: int
    timezone: str
    available_slots: List[AvailableSlotDTO] = Field(default_factory=list)


# Alias for compatibility with spec naming
AvailableSlotsDTO = AvailableSlotsResponseDTO


class ProfessionalServiceDTO(BaseModel):
    """Service representation for availability endpoints."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    professional_profile_id: UUID
    title: str
    description: str
    service_type: str
    duration_minutes: int
    price: Decimal
    currency: str = "KES"
    is_active: bool = True


# =============================================================================
# SLOT RESERVATION SCHEMAS
# =============================================================================

class ReservationCreateDTO(BaseModel):
    """Request payload to reserve a 15-minute slot hold."""
    professional_profile_id: UUID
    service_id: UUID
    start_time: datetime


class ReservationHoldDTO(BaseModel):
    """Response payload for a secured 15-minute slot reservation hold."""
    model_config = ConfigDict(from_attributes=True)

    booking_id: Optional[UUID] = None
    booking_reference: Optional[str] = None
    slot_reservation_id: UUID
    professional_profile_id: UUID
    client_user_id: UUID
    service_id: UUID
    start_time: datetime
    end_time: datetime
    price_snapshot: Optional[Decimal] = None
    currency_snapshot: Optional[str] = "KES"
    booking_type: Optional[str] = "direct_booking"
    status: str
    expires_at: datetime
    hold_duration_seconds: int = 900


# =============================================================================
# BOOKING CREATION & LIFECYCLE SCHEMAS
# =============================================================================

class DirectBookingCreateDTO(BaseModel):
    """Payload to initiate an instant direct booking with 15-min reservation hold."""
    professional_profile_id: UUID
    service_id: UUID
    start_time: datetime


class BookingRequestCreateDTO(BaseModel):
    """Payload to initiate an asynchronous booking request requiring professional review."""
    professional_profile_id: UUID
    service_id: UUID
    requested_start_time: Optional[datetime] = None
    start_time: Optional[datetime] = None
    client_note: Optional[str] = Field(None, max_length=1000)

    @model_validator(mode="after")
    def validate_times(self) -> "BookingRequestCreateDTO":
        if self.requested_start_time is None and self.start_time is None:
            raise ValueError("Either 'requested_start_time' or 'start_time' must be provided.")
        if self.requested_start_time is None and self.start_time is not None:
            self.requested_start_time = self.start_time
        return self


class BookingSummaryDTO(BaseModel):
    """Summary representation for paginated booking listings."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    booking_reference: str
    client_user_id: UUID
    professional_profile_id: UUID
    service_id: UUID
    start_time: datetime
    end_time: datetime
    price_snapshot: Decimal
    currency_snapshot: str = "KES"
    booking_type: str
    status: str
    slot_reservation_id: Optional[UUID] = None
    created_at: datetime


class BookingDetailDTO(BaseModel):
    """Detailed booking record representation."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    booking_reference: str
    client_user_id: UUID
    professional_profile_id: UUID
    service_id: UUID
    start_time: datetime
    end_time: datetime
    price_snapshot: Decimal
    currency_snapshot: str = "KES"
    booking_type: str
    status: str
    slot_reservation_id: Optional[UUID] = None
    session_id: Optional[UUID] = None
    cancellation_reason: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class BookingConfirmDTO(BaseModel):
    """Payload for booking confirmation upon payment settlement."""
    payment_settlement_reference: Optional[str] = None
    payment_reference: Optional[str] = None


class BookingAcceptDTO(BaseModel):
    """Optional payload when professional accepts a booking request."""
    note: Optional[str] = Field(None, max_length=500)


class BookingRejectDTO(BaseModel):
    """Payload when professional rejects a booking request."""
    rejection_reason: str = Field(..., min_length=5, max_length=500)


class BookingCounterProposeDTO(BaseModel):
    """Payload when professional counter-proposes alternative consultation times."""
    proposed_start_time: Optional[datetime] = None
    proposed_end_time: Optional[datetime] = None
    alternative_start_times: Optional[List[datetime]] = None
    therapist_note: Optional[str] = Field(None, max_length=500)


class BookingCounterAcceptDTO(BaseModel):
    """Payload when client accepts a counter-proposal."""
    selected_start_time: Optional[datetime] = None


class BookingRescheduleDTO(BaseModel):
    """Payload to reschedule a confirmed booking."""
    new_start_time: datetime
    reschedule_reason: str = Field(..., min_length=5, max_length=500)


class BookingCancelDTO(BaseModel):
    """Payload to cancel an appointment."""
    cancellation_reason: str = Field(..., min_length=10, max_length=500, description="Mandatory reason (min 10 chars)")


class CancellationResultDTO(BaseModel):
    """Response payload acknowledging cancellation and audit metadata."""
    model_config = ConfigDict(from_attributes=True)

    booking_id: UUID
    status: str = "cancelled"
    hours_before_session: float
    refund_eligibility: str
    released_slot_reservation_id: Optional[UUID] = None


class BookingAttendanceDTO(BaseModel):
    """Payload to record consultation attendance."""
    attendance_status: str = Field(
        ...,
        pattern="^(attended|client_no_show|pro_no_show|professional_no_show|mutual_no_show|no_show)$",
        description="Clinical attendance disposition",
    )
    attendance_notes: Optional[str] = Field(None, max_length=1000)
