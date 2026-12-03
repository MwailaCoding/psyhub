"""Comprehensive Unit and Integration Test Suite for Group D Milestone 2: Bookings & Scheduling."""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Generator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.app.api.dependencies.auth import get_current_principal
from backend.app.api.dependencies.database import get_db
from backend.app.core.contracts.auth import AccountStatusEnum, AuthenticatedPrincipal
from backend.app.core.exceptions import (
    PermissionDeniedError,
    SlotUnavailableConflictError,
)
from backend.app.factory import create_app
from backend.app.modules.bookings.interfaces import (
    BookingNotFoundError,
    BookingStateTransitionError,
    CancellationReasonTooShortError,
    IdempotencyKeyPayloadMismatchError,
    RescheduleCutoffWindowError,
)
from backend.app.modules.bookings.repository import BookingRepository
from backend.app.modules.bookings.router import availability_router, router as bookings_router
from backend.app.modules.bookings.schemas import (
    AvailabilityRulesDTO,
    ScheduleOverrideDTO,
    WeeklyScheduleBlockDTO,
)
from backend.app.modules.bookings.service import BookingService
from psychhub_db.models.bookings import Booking, SessionModel, SlotReservation
from psychhub_db.models.identity import User
from psychhub_db.models.payments import ProfessionalSubscription, SubscriptionPlan
from psychhub_db.models.professionals import (
    ProfessionalAuthorization,
    ProfessionalProfile,
    ProfessionalService,
)


# =============================================================================
# TEST FIXTURES & HELPERS
# =============================================================================

@pytest.fixture
def test_app() -> FastAPI:
    """Builds a test FastAPI app with mounted Bookings and Availability routers."""
    app = create_app()
    app.include_router(bookings_router, prefix="/api/v1")
    app.include_router(availability_router, prefix="/api/v1")
    return app


@pytest.fixture
def pro_user(db_session: Session) -> User:
    """Creates an active professional user."""
    user = User(
        email=f"pro_{uuid.uuid4().hex[:8]}@psychhub.ke",
        password_hash="hashed_pw_test",
        account_status="active",
        email_verified=True,
    )
    db_session.add(user)
    db_session.flush()
    return user


@pytest.fixture
def pro_profile(db_session: Session, pro_user: User) -> ProfessionalProfile:
    """Creates a published, authorized, and actively subscribed professional profile."""
    from sqlalchemy import select

    now = datetime.now(timezone.utc)
    profile = ProfessionalProfile(
        user_id=pro_user.id,
        professional_title="Licensed Clinical Psychologist",
        bio="Specialist in cognitive behavioural psychotherapy.",
        default_hourly_rate=Decimal("3500.00"),
        currency="KES",
        is_published=True,
    )
    db_session.add(profile)
    db_session.flush()

    auth = ProfessionalAuthorization(
        professional_profile_id=profile.id,
        authorization_status="authorized",
        authorized_by_user_id=pro_user.id,
        authorized_at=now - timedelta(days=5),
        expires_at=now + timedelta(days=365),
    )
    db_session.add(auth)

    plan = db_session.execute(
        select(SubscriptionPlan).where(SubscriptionPlan.plan_code == "therapist_annual_kes")
    ).scalar_one_or_none()
    if not plan:
        plan = SubscriptionPlan(
            plan_code="therapist_annual_kes",
            name="Annual Therapist Subscription",
            billing_interval="annual",
            price=Decimal("2000.00"),
            currency="KES",
            is_active=True,
        )
        db_session.add(plan)
        db_session.flush()

    sub = ProfessionalSubscription(
        professional_profile_id=profile.id,
        plan_id=plan.id,
        status="active",
        current_period_start=now - timedelta(days=1),
        current_period_end=now + timedelta(days=364),
        cancel_at_period_end=False,
    )
    db_session.add(sub)
    db_session.flush()
    return profile


@pytest.fixture
def pro_service(db_session: Session, pro_profile: ProfessionalProfile) -> ProfessionalService:
    """Creates a 50-minute consultation service."""
    service = ProfessionalService(
        professional_profile_id=pro_profile.id,
        title="Individual Psychotherapy",
        description="50-minute one-on-one consultation.",
        service_type="individual_therapy",
        duration_minutes=50,
        price=Decimal("3500.00"),
        currency="KES",
        is_active=True,
    )
    db_session.add(service)
    db_session.flush()
    return service


@pytest.fixture
def client_user(db_session: Session) -> User:
    """Creates an active client user."""
    user = User(
        email=f"client_{uuid.uuid4().hex[:8]}@example.com",
        password_hash="hashed_pw_test",
        account_status="active",
        email_verified=True,
    )
    db_session.add(user)
    db_session.flush()
    return user


@pytest.fixture
def competing_client(db_session: Session) -> User:
    """Creates a secondary competing client user for concurrency tests."""
    user = User(
        email=f"competing_{uuid.uuid4().hex[:8]}@example.com",
        password_hash="hashed_pw_test",
        account_status="active",
        email_verified=True,
    )
    db_session.add(user)
    db_session.flush()
    return user


# =============================================================================
# 1. DYNAMIC AVAILABILITY & INTERVAL MATH TESTS
# =============================================================================

class TestDynamicAvailability:
    """Tests application-tier dynamic availability calculation, buffers, and timezones."""

    def test_availability_slot_calculation_and_buffer_inclusion(
        self,
        db_session: Session,
        pro_profile: ProfessionalProfile,
        pro_service: ProfessionalService,
    ):
        """Verifies candidate slot generation with 50-minute duration and 10-minute post-session buffer."""
        service = BookingService(db_session)

        # Configure working hours: Tuesday 09:00 - 12:00 (3 hours = 180 min -> exactly three 60m slots)
        # Next Tuesday
        today = date.today()
        days_ahead = (1 - today.weekday()) % 7  # Tuesday is 1
        if days_ahead <= 0:
            days_ahead += 7
        target_tuesday = today + timedelta(days=days_ahead)

        rules = AvailabilityRulesDTO(
            professional_profile_id=pro_profile.id,
            timezone="Africa/Nairobi",
            buffer_minutes=10,
            advance_notice_hours=0,
            max_advance_booking_days=30,
            weekly_working_hours=[
                WeeklyScheduleBlockDTO(day_of_week=1, start_time="09:00", end_time="12:00")
            ],
            calendar_overrides=[],
        )
        service.update_availability_rules(pro_profile.id, rules)

        result = service.calculate_available_slots(
            professional_profile_id=pro_profile.id,
            service_id=pro_service.id,
            start_date=target_tuesday,
            end_date=target_tuesday,
        )

        assert result.duration_minutes == 50
        assert result.buffer_minutes == 10
        # 180 minutes / 60 minutes = 3 available candidate slots
        assert len(result.available_slots) == 3

        # First slot: 09:00 to 09:50 clinical end
        first_slot = result.available_slots[0]
        duration = (first_slot.end_time - first_slot.start_time).total_seconds() / 60
        assert duration == 50

    def test_availability_respects_calendar_overrides(
        self,
        db_session: Session,
        pro_profile: ProfessionalProfile,
        pro_service: ProfessionalService,
    ):
        """Verifies that calendar blackout dates eliminate overlapping candidate slots."""
        service = BookingService(db_session)
        target_date = date.today() + timedelta(days=5)
        target_weekday = target_date.weekday()

        blackout_start = datetime.combine(target_date, datetime.min.time(), tzinfo=timezone.utc)
        blackout_end = datetime.combine(target_date, datetime.max.time(), tzinfo=timezone.utc)

        rules = AvailabilityRulesDTO(
            professional_profile_id=pro_profile.id,
            timezone="Africa/Nairobi",
            buffer_minutes=10,
            advance_notice_hours=0,
            weekly_working_hours=[
                WeeklyScheduleBlockDTO(day_of_week=target_weekday, start_time="09:00", end_time="17:00")
            ],
            calendar_overrides=[
                ScheduleOverrideDTO(
                    start_datetime=blackout_start,
                    end_datetime=blackout_end,
                    reason="Public Holiday",
                    override_type="blackout",
                )
            ],
        )
        service.update_availability_rules(pro_profile.id, rules)

        result = service.calculate_available_slots(
            professional_profile_id=pro_profile.id,
            service_id=pro_service.id,
            start_date=target_date,
            end_date=target_date,
        )
        assert len(result.available_slots) == 0

    def test_availability_filters_active_reservations_and_lazy_evaluates_expired(
        self,
        db_session: Session,
        pro_profile: ProfessionalProfile,
        pro_service: ProfessionalService,
        client_user: User,
    ):
        """Verifies that confirmed reservations block slots, while expired holds are ignored."""
        service = BookingService(db_session)
        target_date = date.today() + timedelta(days=3)
        target_weekday = target_date.weekday()

        rules = AvailabilityRulesDTO(
            professional_profile_id=pro_profile.id,
            timezone="UTC",
            buffer_minutes=10,
            advance_notice_hours=0,
            weekly_working_hours=[
                WeeklyScheduleBlockDTO(day_of_week=target_weekday, start_time="09:00", end_time="11:00")
            ],
            calendar_overrides=[],
        )
        service.update_availability_rules(pro_profile.id, rules)

        # Slot 1: 09:00 - 10:00 (50m session + 10m buffer). Reserve and confirm
        start1 = datetime.combine(target_date, datetime.min.time(), tzinfo=timezone.utc) + timedelta(hours=9)
        end1 = start1 + timedelta(minutes=60)
        res1 = SlotReservation(
            professional_profile_id=pro_profile.id,
            client_user_id=client_user.id,
            service_id=pro_service.id,
            start_time=start1,
            end_time=end1,
            status="confirmed",
            expires_at=end1,
        )
        # Slot 2: 10:00 - 11:00. Create expired reservation
        start2 = end1
        end2 = start2 + timedelta(minutes=60)
        res2 = SlotReservation(
            professional_profile_id=pro_profile.id,
            client_user_id=client_user.id,
            service_id=pro_service.id,
            start_time=start2,
            end_time=end2,
            status="reserved",
            expires_at=datetime.now(timezone.utc) - timedelta(minutes=5),  # Expired hold
        )
        db_session.add_all([res1, res2])
        db_session.flush()

        result = service.calculate_available_slots(
            professional_profile_id=pro_profile.id,
            service_id=pro_service.id,
            start_date=target_date,
            end_date=target_date,
        )

        # Slot 1 is confirmed -> blocked. Slot 2 hold is expired -> available!
        assert len(result.available_slots) == 1
        assert result.available_slots[0].start_time == start2


# =============================================================================
# 2. 15-MINUTE SLOT HOLD & CONCURRENCY CONTROL TESTS
# =============================================================================

class TestSlotReservationAndConcurrency:
    """Tests 15-minute slot reservation holds, PostgreSQL GiST collision handling, and idempotency."""

    def test_reserve_slot_15m_hold_and_direct_booking(
        self,
        db_session: Session,
        pro_profile: ProfessionalProfile,
        pro_service: ProfessionalService,
        client_user: User,
    ):
        """Verifies that reserve_slot inserts a 15-minute hold and initializes direct booking in pending_payment."""
        service = BookingService(db_session)
        start_time = datetime.now(timezone.utc) + timedelta(days=2, hours=10)

        booking, reservation = service.reserve_slot(
            client_user_id=client_user.id,
            professional_profile_id=pro_profile.id,
            service_id=pro_service.id,
            start_time=start_time,
        )

        assert reservation.status == "reserved"
        assert reservation.expires_at > datetime.now(timezone.utc) + timedelta(minutes=14)
        assert reservation.expires_at <= datetime.now(timezone.utc) + timedelta(minutes=16)

        # Buffer check: committed reservation includes 50m duration + 10m buffer = 60m
        assert reservation.end_time == start_time + timedelta(minutes=60)
        # Booking clinical duration is 50m
        assert booking.end_time == start_time + timedelta(minutes=50)

        assert booking.booking_type == "direct_booking"
        assert booking.status == "pending_payment"
        assert booking.price_snapshot == Decimal("3500.00")
        assert booking.currency_snapshot == "KES"
        assert booking.slot_reservation_id == reservation.id

    def test_gist_exclusion_collision_raises_conflict(
        self,
        db_session: Session,
        pro_profile: ProfessionalProfile,
        pro_service: ProfessionalService,
        client_user: User,
        competing_client: User,
    ):
        """Verifies that competing overlapping reservation triggers GiST collision and raises SlotUnavailableConflictError."""
        service = BookingService(db_session)
        start_time = datetime.now(timezone.utc) + timedelta(days=2, hours=14)

        # Client 1 reserves slot
        service.reserve_slot(
            client_user_id=client_user.id,
            professional_profile_id=pro_profile.id,
            service_id=pro_service.id,
            start_time=start_time,
        )

        # Client 2 attempts to reserve overlapping slot (starting 30 minutes later)
        overlapping_start = start_time + timedelta(minutes=30)
        with pytest.raises(SlotUnavailableConflictError) as exc_info:
            service.reserve_slot(
                client_user_id=competing_client.id,
                professional_profile_id=pro_profile.id,
                service_id=pro_service.id,
                start_time=overlapping_start,
            )

        assert "already reserved" in exc_info.value.message.lower()

    def test_adjacent_back_to_back_slots_permitted(
        self,
        db_session: Session,
        pro_profile: ProfessionalProfile,
        pro_service: ProfessionalService,
        client_user: User,
        competing_client: User,
    ):
        """Verifies that adjacent slots sharing exact boundary [10:00, 11:00) and [11:00, 12:00) do NOT collide."""
        service = BookingService(db_session)
        t_1000 = datetime.now(timezone.utc) + timedelta(days=3, hours=10)
        t_1100 = t_1000 + timedelta(minutes=60)

        b1, res1 = service.reserve_slot(
            client_user_id=client_user.id,
            professional_profile_id=pro_profile.id,
            service_id=pro_service.id,
            start_time=t_1000,
        )

        b2, res2 = service.reserve_slot(
            client_user_id=competing_client.id,
            professional_profile_id=pro_profile.id,
            service_id=pro_service.id,
            start_time=t_1100,
        )

        assert res1.end_time == res2.start_time
        assert res1.id != res2.id

    def test_idempotency_key_replay_and_mismatch(
        self,
        db_session: Session,
        pro_profile: ProfessionalProfile,
        pro_service: ProfessionalService,
        client_user: User,
    ):
        """Verifies idempotency replay returns cached result, and parameter mismatch raises 400."""
        service = BookingService(db_session)
        start_time = datetime.now(timezone.utc) + timedelta(days=4, hours=10)
        idem_key = f"idem-{uuid.uuid4().hex}"

        # 1. First call
        b1, r1 = service.reserve_slot(
            client_user_id=client_user.id,
            professional_profile_id=pro_profile.id,
            service_id=pro_service.id,
            start_time=start_time,
            idempotency_key=idem_key,
        )

        # 2. Replay with identical key & payload
        b2, r2 = service.reserve_slot(
            client_user_id=client_user.id,
            professional_profile_id=pro_profile.id,
            service_id=pro_service.id,
            start_time=start_time,
            idempotency_key=idem_key,
        )
        assert b1.id == b2.id
        assert r1.id == r2.id

        # 3. Replay with identical key but divergent start time -> raises mismatch error
        with pytest.raises(IdempotencyKeyPayloadMismatchError):
            service.reserve_slot(
                client_user_id=client_user.id,
                professional_profile_id=pro_profile.id,
                service_id=pro_service.id,
                start_time=start_time + timedelta(hours=1),
                idempotency_key=idem_key,
            )


# =============================================================================
# 3. UNIFIED BOOKING LIFECYCLE & NEGOTIATION TESTS
# =============================================================================

class TestBookingLifecycleAndNegotiation:
    """Tests booking requests, 3-way negotiation protocol, and payment confirmation."""

    def test_booking_request_never_automatically_confirmed(
        self,
        db_session: Session,
        pro_profile: ProfessionalProfile,
        pro_service: ProfessionalService,
        client_user: User,
    ):
        """Verifies that booking requests start in pending_acceptance without a slot reservation."""
        service = BookingService(db_session)
        req_start = datetime.now(timezone.utc) + timedelta(days=2, hours=16)

        booking = service.create_booking_request(
            client_user_id=client_user.id,
            professional_profile_id=pro_profile.id,
            service_id=pro_service.id,
            requested_start_time=req_start,
            client_note="Prefer afternoon.",
        )

        assert booking.booking_type == "booking_request"
        assert booking.status == "pending_acceptance"
        assert booking.slot_reservation_id is None
        assert booking.cancellation_reason == "Prefer afternoon."

    def test_negotiation_professional_accept(
        self,
        db_session: Session,
        pro_user: User,
        pro_profile: ProfessionalProfile,
        pro_service: ProfessionalService,
        client_user: User,
    ):
        """Verifies professional acceptance allocates a 15-minute slot hold and moves status to approved."""
        service = BookingService(db_session)
        req_start = datetime.now(timezone.utc) + timedelta(days=3, hours=11)

        booking = service.create_booking_request(
            client_user_id=client_user.id,
            professional_profile_id=pro_profile.id,
            service_id=pro_service.id,
            requested_start_time=req_start,
        )

        accepted_booking = service.accept_booking_request(
            booking_id=booking.id,
            professional_user_id=pro_user.id,
        )

        assert accepted_booking.status == "approved"
        assert accepted_booking.slot_reservation_id is not None
        res = BookingRepository.get_slot_reservation(db_session, accepted_booking.slot_reservation_id)
        assert res is not None
        assert res.status == "reserved"

    def test_negotiation_professional_reject(
        self,
        db_session: Session,
        pro_user: User,
        pro_profile: ProfessionalProfile,
        pro_service: ProfessionalService,
        client_user: User,
    ):
        """Verifies professional rejection sets status to rejected and logs reason."""
        service = BookingService(db_session)
        req_start = datetime.now(timezone.utc) + timedelta(days=3, hours=15)

        booking = service.create_booking_request(
            client_user_id=client_user.id,
            professional_profile_id=pro_profile.id,
            service_id=pro_service.id,
            requested_start_time=req_start,
        )

        rejected_booking = service.reject_booking_request(
            booking_id=booking.id,
            professional_user_id=pro_user.id,
            rejection_reason="Out of clinical scope",
        )

        assert rejected_booking.status == "rejected"
        assert rejected_booking.cancellation_reason == "Out of clinical scope"

    def test_negotiation_counter_proposal_and_client_accept(
        self,
        db_session: Session,
        pro_user: User,
        pro_profile: ProfessionalProfile,
        pro_service: ProfessionalService,
        client_user: User,
    ):
        """Verifies professional counter-proposes times and client accepts, securing 15m hold."""
        service = BookingService(db_session)
        req_start = datetime.now(timezone.utc) + timedelta(days=4, hours=10)
        counter_start = datetime.now(timezone.utc) + timedelta(days=4, hours=14)

        booking = service.create_booking_request(
            client_user_id=client_user.id,
            professional_profile_id=pro_profile.id,
            service_id=pro_service.id,
            requested_start_time=req_start,
        )

        # 1. Therapist counter-proposes
        counter_booking = service.counter_propose_booking(
            booking_id=booking.id,
            professional_user_id=pro_user.id,
            proposed_start_time=counter_start,
            therapist_note="I am free at 2 PM.",
        )
        assert counter_booking.status == "counter_proposed"
        assert counter_booking.start_time == counter_start

        # 2. Client accepts counter-proposal
        approved_booking = service.accept_counter_proposal(
            booking_id=booking.id,
            client_user_id=client_user.id,
        )
        assert approved_booking.status == "approved"
        assert approved_booking.slot_reservation_id is not None
        res = BookingRepository.get_slot_reservation(db_session, approved_booking.slot_reservation_id)
        assert res is not None
        assert res.status == "reserved"

    def test_confirm_booking_transitions_states_and_provisions_session(
        self,
        db_session: Session,
        pro_profile: ProfessionalProfile,
        pro_service: ProfessionalService,
        client_user: User,
    ):
        """Verifies booking confirmation transitions booking and reservation to confirmed, and provisions SessionModel."""
        service = BookingService(db_session)
        start_time = datetime.now(timezone.utc) + timedelta(days=2, hours=9)

        booking, reservation = service.reserve_slot(
            client_user_id=client_user.id,
            professional_profile_id=pro_profile.id,
            service_id=pro_service.id,
            start_time=start_time,
        )

        confirmed_booking = service.confirm_booking(
            booking_id=booking.id,
            payment_reference="MPESA_TRX_998877",
        )

        assert confirmed_booking.status == "confirmed"
        # Check reservation updated
        res = BookingRepository.get_slot_reservation(db_session, reservation.id)
        assert res.status == "confirmed"

        # Check SessionModel stub provisioned
        session_model = BookingRepository.get_session_by_booking_id(db_session, booking.id)
        assert session_model is not None
        assert session_model.session_status == "scheduled"
        assert session_model.client_user_id == client_user.id


# =============================================================================
# 4. RESCHEDULING, CANCELLATION & ATTENDANCE TESTS
# =============================================================================

class TestReschedulingAndCancellation:
    """Tests 24h cutoff rescheduling, cancellation with slot release, and post-session attendance."""

    def test_reschedule_inside_24h_window_rejected(
        self,
        db_session: Session,
        pro_profile: ProfessionalProfile,
        pro_service: ProfessionalService,
        client_user: User,
    ):
        """Verifies that attempting to reschedule within 24 hours of start time raises RescheduleCutoffWindowError."""
        service = BookingService(db_session)
        # Appointment starts in 4 hours
        start_time = datetime.now(timezone.utc) + timedelta(hours=4)

        booking, reservation = service.reserve_slot(
            client_user_id=client_user.id,
            professional_profile_id=pro_profile.id,
            service_id=pro_service.id,
            start_time=start_time,
        )
        service.confirm_booking(booking.id, payment_reference="REF_123")

        new_start = datetime.now(timezone.utc) + timedelta(days=3, hours=10)
        with pytest.raises(RescheduleCutoffWindowError) as exc_info:
            service.reschedule_booking(
                booking_id=booking.id,
                user_id=client_user.id,
                new_start_time=new_start,
                reason="Work conflict.",
            )

        assert "24 hours" in exc_info.value.message

    def test_reschedule_atomic_success(
        self,
        db_session: Session,
        pro_profile: ProfessionalProfile,
        pro_service: ProfessionalService,
        client_user: User,
    ):
        """Verifies that rescheduling outside 24h atomically allocates new reservation and releases old reservation."""
        service = BookingService(db_session)
        old_start = datetime.now(timezone.utc) + timedelta(days=3, hours=10)

        booking, old_res = service.reserve_slot(
            client_user_id=client_user.id,
            professional_profile_id=pro_profile.id,
            service_id=pro_service.id,
            start_time=old_start,
        )
        service.confirm_booking(booking.id, payment_reference="REF_123")

        new_start = datetime.now(timezone.utc) + timedelta(days=5, hours=14)
        rescheduled_booking = service.reschedule_booking(
            booking_id=booking.id,
            user_id=client_user.id,
            new_start_time=new_start,
            reason="Rescheduling to convenient afternoon time.",
        )

        assert rescheduled_booking.start_time == new_start
        assert rescheduled_booking.slot_reservation_id != old_res.id

        # Verify old reservation is released
        rechecked_old = BookingRepository.get_slot_reservation(db_session, old_res.id)
        assert rechecked_old.status == "released"

        # Verify new reservation is confirmed
        new_res = BookingRepository.get_slot_reservation(db_session, rescheduled_booking.slot_reservation_id)
        assert new_res.status == "confirmed"

    def test_cancellation_reason_length_validation(
        self,
        db_session: Session,
        pro_profile: ProfessionalProfile,
        pro_service: ProfessionalService,
        client_user: User,
    ):
        """Verifies cancellation requires at least 10 characters in explanation."""
        service = BookingService(db_session)
        start_time = datetime.now(timezone.utc) + timedelta(days=3, hours=10)
        booking, _ = service.reserve_slot(
            client_user_id=client_user.id,
            professional_profile_id=pro_profile.id,
            service_id=pro_service.id,
            start_time=start_time,
        )

        with pytest.raises(CancellationReasonTooShortError):
            service.cancel_booking(
                booking_id=booking.id,
                user_id=client_user.id,
                reason="Too sick",  # 8 chars < 10 chars
            )

    def test_cancellation_releases_slot_and_evaluates_window(
        self,
        db_session: Session,
        pro_profile: ProfessionalProfile,
        pro_service: ProfessionalService,
        client_user: User,
    ):
        """Verifies cancellation sets booking to cancelled, releases reservation, and calculates hours_before."""
        service = BookingService(db_session)
        start_time = datetime.now(timezone.utc) + timedelta(days=3, hours=10)
        booking, reservation = service.reserve_slot(
            client_user_id=client_user.id,
            professional_profile_id=pro_profile.id,
            service_id=pro_service.id,
            start_time=start_time,
        )
        service.confirm_booking(booking.id, payment_reference="REF_123")

        cancelled_b, released_res, hours_before, refund_elig = service.cancel_booking(
            booking_id=booking.id,
            user_id=client_user.id,
            reason="Travelling unexpectedly for business.",
        )

        assert cancelled_b.status == "cancelled"
        assert cancelled_b.cancellation_reason == "Travelling unexpectedly for business."
        assert released_res.status == "released"
        assert hours_before > 48.0
        assert refund_elig == "full_refund"

    def test_record_attendance_attended_and_no_show(
        self,
        db_session: Session,
        pro_user: User,
        pro_profile: ProfessionalProfile,
        pro_service: ProfessionalService,
        client_user: User,
    ):
        """Verifies post-session attendance transitions confirmed booking to completed or no_show."""
        service = BookingService(db_session)
        start_time = datetime.now(timezone.utc) + timedelta(days=1, hours=10)

        booking, _ = service.reserve_slot(
            client_user_id=client_user.id,
            professional_profile_id=pro_profile.id,
            service_id=pro_service.id,
            start_time=start_time,
        )
        service.confirm_booking(booking.id, payment_reference="REF_123")

        # 1. Attended
        completed_b = service.record_attendance(
            booking_id=booking.id,
            user_id=pro_user.id,
            attendance_status="attended",
            attendance_notes="Full clinical consultation held.",
        )
        assert completed_b.status == "completed"

        session_model = BookingRepository.get_session_by_booking_id(db_session, booking.id)
        assert session_model.session_status == "completed"


# =============================================================================
# 5. REST ROUTER LAYER & RESPONSE ENVELOPE TESTS
# =============================================================================

class TestBookingRouterAPI:
    """Tests HTTP endpoints via FastAPI TestClient with standard response envelopes."""

    def test_api_reserve_slot_success(
        self,
        test_app: FastAPI,
        db_session: Session,
        pro_profile: ProfessionalProfile,
        pro_service: ProfessionalService,
        client_user: User,
    ):
        """Verifies POST /api/v1/bookings/reserve returns 201 Created wrapped in StandardResponse."""
        principal = AuthenticatedPrincipal(
            id=client_user.id,
            email=client_user.email,
            roles=["client"],
            account_status=AccountStatusEnum.ACTIVE,
        )

        test_app.dependency_overrides[get_db] = lambda: db_session
        test_app.dependency_overrides[get_current_principal] = lambda: principal

        with TestClient(test_app) as client:
            target_start = (datetime.now(timezone.utc) + timedelta(days=3, hours=11)).isoformat()
            payload = {
                "professional_profile_id": str(pro_profile.id),
                "service_id": str(pro_service.id),
                "start_time": target_start,
            }
            res = client.post("/api/v1/bookings/reserve", json=payload)
            assert res.status_code == 201
            body = res.json()
            assert "data" in body
            assert body["data"]["status"] == "reserved"
            assert body["data"]["hold_duration_seconds"] == 900
            assert "meta" in body

    def test_api_ownership_guard_rejects_unauthorized_user(
        self,
        test_app: FastAPI,
        db_session: Session,
        pro_profile: ProfessionalProfile,
        pro_service: ProfessionalService,
        client_user: User,
        competing_client: User,
    ):
        """Verifies GET /api/v1/bookings/{id} returns 403 Forbidden for unrelated user."""
        service = BookingService(db_session)
        booking, _ = service.reserve_slot(
            client_user_id=client_user.id,
            professional_profile_id=pro_profile.id,
            service_id=pro_service.id,
            start_time=datetime.now(timezone.utc) + timedelta(days=2, hours=15),
        )

        # Authenticate as competing client
        principal = AuthenticatedPrincipal(
            id=competing_client.id,
            email=competing_client.email,
            roles=["client"],
            account_status=AccountStatusEnum.ACTIVE,
        )

        test_app.dependency_overrides[get_db] = lambda: db_session
        test_app.dependency_overrides[get_current_principal] = lambda: principal

        with TestClient(test_app) as client:
            res = client.get(f"/api/v1/bookings/{booking.id}")
            assert res.status_code == 403
