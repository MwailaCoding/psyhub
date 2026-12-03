"""FastAPI Router for Availability, Concurrency, and Booking Management."""
from __future__ import annotations

from datetime import date, datetime
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request, status
from sqlalchemy.orm import Session

from backend.app.api.dependencies.auth import require_active_principal
from backend.app.api.dependencies.database import get_db
from backend.app.api.responses import (
    PaginatedResponse,
    StandardResponse,
    paginated_response,
    success_response,
)
from backend.app.core.contracts.auth import AuthenticatedPrincipal
from backend.app.core.exceptions import (
    NotFoundError,
    PermissionDeniedError,
)
from backend.app.modules.bookings.repository import BookingRepository
from backend.app.modules.bookings.schemas import (
    AvailabilityRulesDTO,
    AvailableSlotsResponseDTO,
    BookingAcceptDTO,
    BookingAttendanceDTO,
    BookingCancelDTO,
    BookingConfirmDTO,
    BookingCounterAcceptDTO,
    BookingCounterProposeDTO,
    BookingDetailDTO,
    BookingRejectDTO,
    BookingRequestCreateDTO,
    BookingRescheduleDTO,
    BookingSummaryDTO,
    CancellationResultDTO,
    DirectBookingCreateDTO,
    ProfessionalServiceDTO,
    ReservationCreateDTO,
    ReservationHoldDTO,
)
from backend.app.modules.bookings.service import BookingService
from backend.app.modules.professionals.eligibility import require_eligible_therapist

# 1. Bookings Router (/api/v1/bookings)
router = APIRouter(prefix="/bookings", tags=["Bookings"])

# 2. Availability Sub-Router (/api/v1/availability)
availability_router = APIRouter(prefix="/availability", tags=["Availability & Scheduling"])


# =============================================================================
# AVAILABILITY & WORKING HOURS ENDPOINTS (WS08)
# =============================================================================

@availability_router.get(
    "/professionals/{id}/services",
    response_model=StandardResponse[List[ProfessionalServiceDTO]],
    summary="List active services for professional",
)
def list_professional_services(
    id: UUID,
    db: Session = Depends(get_db),
):
    services = BookingService(db).list_published_services_for_profile(id)
    dtos = [ProfessionalServiceDTO.model_validate(s) for s in services]
    return success_response(data=dtos)


@availability_router.get(
    "/professionals/{id}/rules",
    response_model=StandardResponse[AvailabilityRulesDTO],
    summary="Get professional availability rules and working blocks",
)
def get_availability_rules(
    id: UUID,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
):
    profile = BookingRepository.get_professional_profile(db, id)
    is_owner = profile is not None and profile.user_id == principal.id
    is_admin = principal.has_role("admin") or principal.has_role("super_admin")
    if not (is_owner or is_admin):
        raise PermissionDeniedError("Only the profile owner or admin may view working rules.")

    require_eligible_therapist(
        db,
        professional_profile_id=id,
        for_share=True,
        action_description="view consultation availability rules",
    )

    service = BookingService(db)
    rules = service.get_or_create_availability_rules(id)
    return success_response(data=rules)


@availability_router.put(
    "/professionals/{id}/rules",
    response_model=StandardResponse[AvailabilityRulesDTO],
    summary="Update professional availability rules and buffer settings",
)
def update_availability_rules(
    id: UUID,
    payload: AvailabilityRulesDTO,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    x_idempotency_key: Optional[str] = Header(None, alias="X-Idempotency-Key"),
):
    # Verify practitioner ownership or admin
    profile = BookingRepository.get_professional_profile(db, id)
    is_owner = profile and profile.user_id == principal.id
    is_admin = principal.has_role("admin") or principal.has_role("super_admin")
    if not (is_owner or is_admin):
        raise PermissionDeniedError("Only the profile owner or admin may update working rules.")

    service = BookingService(db)
    updated = service.update_availability_rules(id, payload)
    db.commit()
    return success_response(data=updated)


@availability_router.get(
    "/professionals/{id}/slots",
    response_model=StandardResponse[AvailableSlotsResponseDTO],
    summary="Query open candidate consultation slots",
)
def query_availability_slots(
    id: UUID,
    service_id: UUID = Query(..., description="Target service definition"),
    start_date: date = Query(..., description="Query start date (YYYY-MM-DD)"),
    end_date: date = Query(..., description="Query end date (YYYY-MM-DD)"),
    db: Session = Depends(get_db),
):
    service = BookingService(db)
    slots_resp = service.calculate_available_slots(
        professional_profile_id=id,
        service_id=service_id,
        start_date=start_date,
        end_date=end_date,
    )
    return success_response(data=slots_resp)


# =============================================================================
# BOOKING CREATION & SLOT RESERVATION ENDPOINTS
# =============================================================================

@router.post(
    "/reserve",
    response_model=StandardResponse[ReservationHoldDTO],
    status_code=status.HTTP_201_CREATED,
    summary="Create 15-minute slot reservation hold (direct booking)",
)
def reserve_slot_hold(
    payload: DirectBookingCreateDTO,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    x_idempotency_key: Optional[str] = Header(None, alias="X-Idempotency-Key"),
):
    service = BookingService(db)
    booking, reservation = service.reserve_slot(
        client_user_id=principal.id,
        professional_profile_id=payload.professional_profile_id,
        service_id=payload.service_id,
        start_time=payload.start_time,
        idempotency_key=x_idempotency_key,
    )
    db.commit()
    db.refresh(booking)
    db.refresh(reservation)

    hold_dto = ReservationHoldDTO(
        booking_id=booking.id,
        booking_reference=booking.booking_reference,
        slot_reservation_id=reservation.id,
        professional_profile_id=reservation.professional_profile_id,
        client_user_id=reservation.client_user_id,
        service_id=reservation.service_id,
        start_time=reservation.start_time,
        end_time=reservation.end_time,
        price_snapshot=booking.price_snapshot,
        currency_snapshot=booking.currency_snapshot,
        booking_type=booking.booking_type,
        status=reservation.status,
        expires_at=reservation.expires_at,
        hold_duration_seconds=900,
    )
    return success_response(data=hold_dto, status_code=status.HTTP_201_CREATED)


@router.post(
    "/request",
    response_model=StandardResponse[BookingDetailDTO],
    status_code=status.HTTP_201_CREATED,
    summary="Submit an asynchronous booking request requiring professional review",
)
def create_booking_request(
    payload: BookingRequestCreateDTO,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    x_idempotency_key: Optional[str] = Header(None, alias="X-Idempotency-Key"),
):
    service = BookingService(db)
    target_start = payload.requested_start_time or payload.start_time
    assert target_start is not None

    booking = service.create_booking_request(
        client_user_id=principal.id,
        professional_profile_id=payload.professional_profile_id,
        service_id=payload.service_id,
        requested_start_time=target_start,
        client_note=payload.client_note,
        idempotency_key=x_idempotency_key,
    )
    db.commit()
    db.refresh(booking)

    dto = BookingDetailDTO.model_validate(booking)
    return success_response(data=dto, status_code=status.HTTP_201_CREATED)


# =============================================================================
# BOOKING RETRIEVAL & MANAGEMENT ENDPOINTS
# =============================================================================

@router.get(
    "",
    response_model=PaginatedResponse[BookingSummaryDTO],
    summary="List bookings for the authenticated caller with filters",
)
def list_bookings(
    status_filter: Optional[str] = Query(None, alias="status"),
    booking_type: Optional[str] = Query(None),
    from_date: Optional[datetime] = Query(None),
    to_date: Optional[datetime] = Query(None),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
):
    # Determine caller scope
    profile = BookingRepository.get_professional_profile_by_user_id(db, principal.id)
    is_admin = principal.has_role("admin") or principal.has_role("super_admin")

    client_id = None
    pro_profile_id = None
    match_any = False

    if not is_admin:
        if profile:
            # Dual-role or profile-holding callers still retain visibility of their client bookings
            client_id = principal.id
            pro_profile_id = profile.id
            match_any = True
        else:
            # Caller is client
            client_id = principal.id

    offset = (page - 1) * limit
    bookings, total = BookingRepository.list_bookings(
        db,
        client_user_id=client_id,
        professional_profile_id=pro_profile_id,
        match_any_participant=match_any,
        status=status_filter,
        booking_type=booking_type,
        from_date=from_date,
        to_date=to_date,
        offset=offset,
        limit=limit,
    )

    items = [BookingSummaryDTO.model_validate(b) for b in bookings]
    return paginated_response(items=items, total_items=total, page=page, page_size=limit)


@router.get(
    "/{id}",
    response_model=StandardResponse[BookingDetailDTO],
    summary="Retrieve detailed booking status and session linkage",
)
def get_booking_detail(
    id: UUID,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
):
    booking = BookingRepository.get_booking_by_id(db, id)
    if not booking:
        raise NotFoundError(f"Booking '{id}' was not found.")

    # Ownership check
    profile = BookingRepository.get_professional_profile(db, booking.professional_profile_id)
    is_client = (booking.client_user_id == principal.id)
    is_pro = (profile and profile.user_id == principal.id)
    is_admin = principal.has_role("admin") or principal.has_role("super_admin")

    if not (is_client or is_pro or is_admin):
        raise PermissionDeniedError("Access denied to booking record.")

    dto = BookingDetailDTO.model_validate(booking)
    # Check session linkage
    session_model = BookingRepository.get_session_by_booking_id(db, booking.id)
    if session_model:
        dto.session_id = session_model.id

    return success_response(data=dto)


# =============================================================================
# CONFIRMATION & NEGOTIATION ENDPOINTS
# =============================================================================

@router.post(
    "/{id}/confirm",
    response_model=StandardResponse[BookingDetailDTO],
    summary="Confirm booking on payment settlement",
)
def confirm_booking(
    id: UUID,
    payload: BookingConfirmDTO = BookingConfirmDTO(),
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    x_idempotency_key: Optional[str] = Header(None, alias="X-Idempotency-Key"),
):
    service = BookingService(db)
    ref = payload.payment_settlement_reference or payload.payment_reference or "INTERNAL_SETTLEMENT"
    booking = service.confirm_booking(
        booking_id=id,
        payment_reference=ref,
        idempotency_key=x_idempotency_key,
        principal=principal,
        require_verified_payment=True,
    )
    db.commit()
    db.refresh(booking)
    dto = BookingDetailDTO.model_validate(booking)
    session_model = BookingRepository.get_session_by_booking_id(db, booking.id)
    if session_model:
        dto.session_id = session_model.id
    return success_response(data=dto)


@router.post(
    "/{id}/accept",
    response_model=StandardResponse[BookingDetailDTO],
    summary="Professional accepts a booking request",
)
def accept_booking_request(
    id: UUID,
    payload: BookingAcceptDTO = BookingAcceptDTO(),
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    x_idempotency_key: Optional[str] = Header(None, alias="X-Idempotency-Key"),
):
    service = BookingService(db)
    booking = service.accept_booking_request(
        booking_id=id,
        professional_user_id=principal.id,
        idempotency_key=x_idempotency_key,
    )
    db.commit()
    db.refresh(booking)
    dto = BookingDetailDTO.model_validate(booking)
    return success_response(data=dto)


@router.post(
    "/{id}/reject",
    response_model=StandardResponse[BookingDetailDTO],
    summary="Professional rejects a booking request",
)
def reject_booking_request(
    id: UUID,
    payload: BookingRejectDTO,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    x_idempotency_key: Optional[str] = Header(None, alias="X-Idempotency-Key"),
):
    service = BookingService(db)
    booking = service.reject_booking_request(
        booking_id=id,
        professional_user_id=principal.id,
        rejection_reason=payload.rejection_reason,
        idempotency_key=x_idempotency_key,
    )
    db.commit()
    db.refresh(booking)
    dto = BookingDetailDTO.model_validate(booking)
    return success_response(data=dto)


@router.post(
    "/{id}/counter-propose",
    response_model=StandardResponse[BookingDetailDTO],
    summary="Professional counter-proposes alternative times",
)
def counter_propose_booking(
    id: UUID,
    payload: BookingCounterProposeDTO,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    x_idempotency_key: Optional[str] = Header(None, alias="X-Idempotency-Key"),
):
    service = BookingService(db)
    target_start = payload.proposed_start_time
    if not target_start and payload.alternative_start_times:
        target_start = payload.alternative_start_times[0]

    if not target_start:
        raise NotFoundError("At least one alternative proposed start time is required.")

    booking = service.counter_propose_booking(
        booking_id=id,
        professional_user_id=principal.id,
        proposed_start_time=target_start,
        proposed_end_time=payload.proposed_end_time,
        therapist_note=payload.therapist_note,
        alternative_start_times=payload.alternative_start_times,
        idempotency_key=x_idempotency_key,
    )
    db.commit()
    db.refresh(booking)
    dto = BookingDetailDTO.model_validate(booking)
    return success_response(data=dto)


@router.post(
    "/{id}/counter/accept",
    response_model=StandardResponse[BookingDetailDTO],
    summary="Client accepts counter-proposal",
)
def accept_counter_proposal(
    id: UUID,
    payload: BookingCounterAcceptDTO = BookingCounterAcceptDTO(),
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    x_idempotency_key: Optional[str] = Header(None, alias="X-Idempotency-Key"),
):
    service = BookingService(db)
    booking = service.accept_counter_proposal(
        booking_id=id,
        client_user_id=principal.id,
        selected_start_time=payload.selected_start_time,
        idempotency_key=x_idempotency_key,
    )
    db.commit()
    db.refresh(booking)
    dto = BookingDetailDTO.model_validate(booking)
    return success_response(data=dto)


@router.post(
    "/{id}/counter/decline",
    response_model=StandardResponse[BookingDetailDTO],
    summary="Client declines counter-proposal",
)
def decline_counter_proposal(
    id: UUID,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    x_idempotency_key: Optional[str] = Header(None, alias="X-Idempotency-Key"),
):
    service = BookingService(db)
    booking = service.decline_counter_proposal(
        booking_id=id,
        client_user_id=principal.id,
        idempotency_key=x_idempotency_key,
    )
    db.commit()
    db.refresh(booking)
    dto = BookingDetailDTO.model_validate(booking)
    return success_response(data=dto)


# =============================================================================
# RESCHEDULING, CANCELLATION & ATTENDANCE ENDPOINTS
# =============================================================================

@router.post(
    "/{id}/reschedule",
    response_model=StandardResponse[BookingDetailDTO],
    summary="Atomically reschedule a confirmed booking (24h cutoff)",
)
def reschedule_booking(
    id: UUID,
    payload: BookingRescheduleDTO,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    x_idempotency_key: Optional[str] = Header(None, alias="X-Idempotency-Key"),
):
    service = BookingService(db)
    booking = service.reschedule_booking(
        booking_id=id,
        user_id=principal.id,
        new_start_time=payload.new_start_time,
        reason=payload.reschedule_reason,
        idempotency_key=x_idempotency_key,
    )
    db.commit()
    db.refresh(booking)
    dto = BookingDetailDTO.model_validate(booking)
    return success_response(data=dto)


@router.post(
    "/{id}/cancel",
    response_model=StandardResponse[CancellationResultDTO],
    summary="Cancel booking, release slot reservation, and evaluate cutoff",
)
def cancel_booking(
    id: UUID,
    payload: BookingCancelDTO,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    x_idempotency_key: Optional[str] = Header(None, alias="X-Idempotency-Key"),
):
    service = BookingService(db)
    booking, released_res, hours_before, refund_elig = service.cancel_booking(
        booking_id=id,
        user_id=principal.id,
        reason=payload.cancellation_reason,
        idempotency_key=x_idempotency_key,
    )
    db.commit()
    db.refresh(booking)
    if released_res is not None:
        db.refresh(released_res)

    res_dto = CancellationResultDTO(
        booking_id=booking.id,
        status="cancelled",
        hours_before_session=hours_before,
        refund_eligibility=refund_elig,
        released_slot_reservation_id=released_res.id if released_res else None,
    )
    return success_response(data=res_dto)


@router.post(
    "/{id}/attendance",
    response_model=StandardResponse[BookingDetailDTO],
    summary="Record post-session attendance disposition",
)
def record_booking_attendance(
    id: UUID,
    payload: BookingAttendanceDTO,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    x_idempotency_key: Optional[str] = Header(None, alias="X-Idempotency-Key"),
):
    service = BookingService(db)
    booking = service.record_attendance(
        booking_id=id,
        user_id=principal.id,
        attendance_status=payload.attendance_status,
        attendance_notes=payload.attendance_notes,
        idempotency_key=x_idempotency_key,
    )
    db.commit()
    db.refresh(booking)
    dto = BookingDetailDTO.model_validate(booking)
    return success_response(data=dto)


__all__ = ["router", "availability_router"]
