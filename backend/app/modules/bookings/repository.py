"""SQLAlchemy Data Access Layer for Bookings, Slot Reservations, and Availability."""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from backend.app.core.exceptions import (
    DuplicateResourceConflictError,
    SlotUnavailableConflictError,
)
from psychhub_db.models.bookings import Booking, SessionModel, SlotReservation
from psychhub_db.models.professionals import ProfessionalProfile, ProfessionalService


class BookingRepository:
    """Encapsulates all database persistence operations for Group D Milestone 2."""

    # =========================================================================
    # SLOT RESERVATION OPERATIONS
    # =========================================================================

    @staticmethod
    def create_slot_reservation(
        session: Session,
        *,
        professional_profile_id: UUID,
        client_user_id: UUID,
        service_id: UUID,
        start_time: datetime,
        end_time: datetime,
        expires_at: datetime,
        status: str = "reserved",
    ) -> SlotReservation:
        """
        Creates a SlotReservation inside an explicit savepoint.
        Intercepts PostgreSQL 23P01 exclusion constraint violations and raises SlotUnavailableConflictError.
        """
        reservation = SlotReservation(
            professional_profile_id=professional_profile_id,
            client_user_id=client_user_id,
            service_id=service_id,
            start_time=start_time,
            end_time=end_time,
            status=status,
            expires_at=expires_at,
        )

        try:
            # Use nested transaction (SAVEPOINT) so exclusion failure doesn't abort outer transaction
            with session.begin_nested():
                session.add(reservation)
                session.flush()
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
            if "23505" in err_msg or "unique" in err_msg:
                raise DuplicateResourceConflictError(
                    message="A conflicting reservation or booking already exists."
                ) from exc
            raise

        return reservation

    @staticmethod
    def get_slot_reservation(
        session: Session,
        reservation_id: UUID,
        for_update: bool = False,
    ) -> Optional[SlotReservation]:
        """Fetches a SlotReservation by its primary key with optional pessimistic locking."""
        stmt = select(SlotReservation).where(SlotReservation.id == reservation_id)
        if for_update:
            stmt = stmt.with_for_update()
        return session.execute(stmt).scalar_one_or_none()

    @staticmethod
    def get_active_reservations_in_window(
        session: Session,
        professional_profile_id: UUID,
        start_window: datetime,
        end_window: datetime,
    ) -> List[SlotReservation]:
        """
        Fetches all active reservations overlapping the requested window.
        Enforces dual-tier lazy evaluation: filters out expired holds (status='reserved' AND expires_at < NOW()).
        """
        now_utc = datetime.now(timezone.utc)
        stmt = (
            select(SlotReservation)
            .where(
                SlotReservation.professional_profile_id == professional_profile_id,
                SlotReservation.status.in_(["reserved", "confirmed"]),
                SlotReservation.start_time < end_window,
                SlotReservation.end_time > start_window,
                or_(
                    SlotReservation.status == "confirmed",
                    and_(
                        SlotReservation.status == "reserved",
                        SlotReservation.expires_at >= now_utc,
                    ),
                ),
            )
            .order_by(SlotReservation.start_time.asc())
        )
        return list(session.execute(stmt).scalars().all())

    @staticmethod
    def lazy_expire_reservations(
        session: Session,
        professional_profile_id: UUID,
        as_of: Optional[datetime] = None,
    ) -> int:
        """
        Atomically updates expired reservations for a professional to 'expired'.
        Liberates slots from the partial GiST index immediately.
        """
        now_utc = as_of or datetime.now(timezone.utc)
        stmt = (
            update(SlotReservation)
            .where(
                SlotReservation.professional_profile_id == professional_profile_id,
                SlotReservation.status == "reserved",
                SlotReservation.expires_at < now_utc,
            )
            .values(status="expired")
        )
        res = session.execute(stmt)
        return res.rowcount

    # =========================================================================
    # BOOKING OPERATIONS
    # =========================================================================

    @staticmethod
    def create_booking(
        session: Session,
        *,
        booking_reference: str,
        client_user_id: UUID,
        professional_profile_id: UUID,
        service_id: UUID,
        start_time: datetime,
        end_time: datetime,
        price_snapshot: Decimal,
        currency_snapshot: str = "KES",
        booking_type: str = "direct_booking",
        status: str = "pending_payment",
        slot_reservation_id: Optional[UUID] = None,
        cancellation_reason: Optional[str] = None,
    ) -> Booking:
        """Inserts and persists a new Booking record."""
        booking = Booking(
            booking_reference=booking_reference,
            client_user_id=client_user_id,
            professional_profile_id=professional_profile_id,
            service_id=service_id,
            slot_reservation_id=slot_reservation_id,
            start_time=start_time,
            end_time=end_time,
            price_snapshot=price_snapshot,
            currency_snapshot=currency_snapshot,
            booking_type=booking_type,
            status=status,
            cancellation_reason=cancellation_reason,
        )
        session.add(booking)
        session.flush()
        return booking

    @staticmethod
    def get_booking_by_id(
        session: Session,
        booking_id: UUID,
        for_update: bool = False,
    ) -> Optional[Booking]:
        """Fetches a Booking by its primary key with optional pessimistic locking."""
        stmt = select(Booking).where(Booking.id == booking_id)
        if for_update:
            stmt = stmt.with_for_update()
        return session.execute(stmt).scalar_one_or_none()

    @staticmethod
    def get_booking_by_reference(
        session: Session,
        booking_reference: str,
    ) -> Optional[Booking]:
        """Fetches a Booking by its unique booking reference code."""
        stmt = select(Booking).where(Booking.booking_reference == booking_reference)
        return session.execute(stmt).scalar_one_or_none()

    @staticmethod
    def list_bookings(
        session: Session,
        *,
        client_user_id: Optional[UUID] = None,
        professional_profile_id: Optional[UUID] = None,
        match_any_participant: bool = False,
        status: Optional[str] = None,
        booking_type: Optional[str] = None,
        from_date: Optional[datetime] = None,
        to_date: Optional[datetime] = None,
        offset: int = 0,
        limit: int = 20,
    ) -> Tuple[List[Booking], int]:
        """Fetches paginated list of bookings with filtering."""
        conditions = []
        if match_any_participant and client_user_id is not None and professional_profile_id is not None:
            conditions.append(
                or_(
                    Booking.client_user_id == client_user_id,
                    Booking.professional_profile_id == professional_profile_id,
                )
            )
        else:
            if client_user_id is not None:
                conditions.append(Booking.client_user_id == client_user_id)
            if professional_profile_id is not None:
                conditions.append(Booking.professional_profile_id == professional_profile_id)
        if status is not None:
            conditions.append(Booking.status == status)
        if booking_type is not None:
            conditions.append(Booking.booking_type == booking_type)
        if from_date is not None:
            conditions.append(Booking.start_time >= from_date)
        if to_date is not None:
            conditions.append(Booking.start_time <= to_date)

        count_stmt = select(func.count(Booking.id))
        if conditions:
            count_stmt = count_stmt.where(and_(*conditions))
        total_items = session.execute(count_stmt).scalar() or 0

        query_stmt = select(Booking)
        if conditions:
            query_stmt = query_stmt.where(and_(*conditions))
        query_stmt = query_stmt.order_by(Booking.start_time.desc()).offset(offset).limit(limit)

        items = list(session.execute(query_stmt).scalars().all())
        return items, total_items

    # =========================================================================
    # SESSIONS & DOWNSTREAM STUBS
    # =========================================================================

    @staticmethod
    def get_session_by_booking_id(
        session: Session,
        booking_id: UUID,
    ) -> Optional[SessionModel]:
        """Fetches linked SessionModel by booking_id."""
        stmt = select(SessionModel).where(SessionModel.booking_id == booking_id)
        return session.execute(stmt).scalar_one_or_none()

    @staticmethod
    def create_session_stub(
        session: Session,
        *,
        booking_id: UUID,
        professional_user_id: UUID,
        client_user_id: UUID,
        session_status: str = "scheduled",
    ) -> SessionModel:
        """Provisions an administrative session model upon booking confirmation."""
        session_model = SessionModel(
            booking_id=booking_id,
            professional_user_id=professional_user_id,
            client_user_id=client_user_id,
            session_status=session_status,
        )
        session.add(session_model)
        session.flush()
        return session_model

    # =========================================================================
    # PROFESSIONAL PROFILE & SERVICE QUERIES
    # =========================================================================

    @staticmethod
    def get_professional_profile(
        session: Session,
        profile_id: UUID,
    ) -> Optional[ProfessionalProfile]:
        """Fetches a ProfessionalProfile by ID."""
        stmt = select(ProfessionalProfile).where(ProfessionalProfile.id == profile_id)
        return session.execute(stmt).scalar_one_or_none()

    @staticmethod
    def get_professional_profile_by_user_id(
        session: Session,
        user_id: UUID,
    ) -> Optional[ProfessionalProfile]:
        """Fetches a ProfessionalProfile belonging to user_id."""
        stmt = select(ProfessionalProfile).where(ProfessionalProfile.user_id == user_id)
        return session.execute(stmt).scalar_one_or_none()

    @staticmethod
    def get_professional_service(
        session: Session,
        service_id: UUID,
    ) -> Optional[ProfessionalService]:
        """Fetches a ProfessionalService by ID."""
        stmt = select(ProfessionalService).where(ProfessionalService.id == service_id)
        return session.execute(stmt).scalar_one_or_none()

    @staticmethod
    def list_services_for_profile(
        session: Session,
        profile_id: UUID,
        active_only: bool = True,
    ) -> List[ProfessionalService]:
        """Lists all services offered by a professional profile."""
        stmt = select(ProfessionalService).where(ProfessionalService.professional_profile_id == profile_id)
        if active_only:
            stmt = stmt.where(ProfessionalService.is_active == True)  # noqa: E712
        return list(session.execute(stmt).scalars().all())
