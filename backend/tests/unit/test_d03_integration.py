"""Unit and Integration Test Suite for Milestone 3: Cross-Group Integration, Routing & Security Boundaries.

Validates:
1. Master /api/v1 Router Mounting on FastAPI application (Engagements, Intake, Consents, Sessions, Bookings, Availability).
2. Transactional Outbox Event Emission (confirmed, cancelled, rescheduled, expired_payment_conflict).
3. Payment Integration & Late Payment Race Handling:
   - Timely normal payment confirmation
   - Case A: Free slot re-acquired post-expiration without double-booking
   - Case B: Occupied slot routes to refund event without double-booking
   - Idempotency on duplicate payment notifications
4. Synchronous Sensitive Access Auditing:
   - Clinical justification >= 10 chars logged with actor ID, domain, record ID, and UTC timestamp
   - Missing or short (< 10 chars) justification rejected with SensitiveAccessDeniedError
5. Scope Boundary Enforcement (R6):
   - Under-13 registration blocked
   - Ages 13-17 subject to consent controls without guardian proxy accounts/dashboards
   - Zero EHR clinical process notes or diagnostic codes
   - Zero Jitsi/Jibri live video/recording infrastructure
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Generator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.app.core.exceptions import (
    IneligibleAgeError,
    PermissionDeniedError,
    SensitiveAccessDeniedError,
)
from backend.app.factory import create_app
from backend.app.modules.bookings.outbox import (
    EVENT_BOOKING_CANCELLED,
    EVENT_BOOKING_CONFIRMED,
    EVENT_BOOKING_EXPIRED_PAYMENT_CONFLICT,
    EVENT_BOOKING_RESCHEDULED,
    OutboxPublisher,
)
from backend.app.modules.bookings.payment_integration import (
    PaymentFulfilledEvent,
    PaymentFulfillmentOutcome,
    PaymentIntegrationService,
)
from backend.app.modules.bookings.repository import BookingRepository
from backend.app.modules.engagements.audit import (
    SensitiveAccessAuditor,
    assert_jitsi_jibri_excluded,
    assert_no_ehr_clinical_notes,
    assert_no_guardian_proxy,
    record_sensitive_access,
    verify_age_boundary,
)
from psychhub_db.models.bookings import Booking, SessionModel, SlotReservation
from psychhub_db.models.identity import User
from psychhub_db.models.professionals import ProfessionalProfile, ProfessionalService


# =============================================================================
# FIXTURES & HELPERS
# =============================================================================

@pytest.fixture(autouse=True)
def clean_audit_and_outbox():
    """Clears in-memory outbox and sensitive audit records between test runs."""
    OutboxPublisher.clear_published_events()
    SensitiveAccessAuditor.clear_recorded_events()
    yield
    OutboxPublisher.clear_published_events()
    SensitiveAccessAuditor.clear_recorded_events()


@pytest.fixture
def app_instance() -> FastAPI:
    """Instantiates the authoritative FastAPI application."""
    return create_app()


@pytest.fixture
def client(app_instance: FastAPI) -> TestClient:
    """Test client bound to authoritative FastAPI application."""
    return TestClient(app_instance)


@pytest.fixture
def pro_user(db_session: Session) -> User:
    """Creates a licensed professional user."""
    user = User(
        email=f"pro_int_{uuid.uuid4().hex[:8]}@psychhub.ke",
        password_hash="hashed_pw_test",
        account_status="active",
        email_verified=True,
    )
    db_session.add(user)
    db_session.flush()
    return user


@pytest.fixture
def pro_profile(db_session: Session, pro_user: User) -> ProfessionalProfile:
    """Creates a professional profile for the practitioner."""
    profile = ProfessionalProfile(
        user_id=pro_user.id,
        professional_title="Licensed Clinical Psychologist",
        bio="Specialist in cognitive behavioural psychotherapy.",
        default_hourly_rate=Decimal("4500.00"),
        currency="KES",
        is_published=True,
    )
    db_session.add(profile)
    db_session.flush()
    return profile


@pytest.fixture
def pro_service(db_session: Session, pro_profile: ProfessionalProfile) -> ProfessionalService:
    """Creates a 50-minute clinical consultation service offering."""
    service = ProfessionalService(
        professional_profile_id=pro_profile.id,
        title="Individual Psychotherapy Consultation",
        description="Standard 50-minute clinical session",
        service_type="individual_therapy",
        duration_minutes=50,
        price=Decimal("4500.00"),
        currency="KES",
        is_active=True,
    )
    db_session.add(service)
    db_session.flush()
    return service


@pytest.fixture
def client_user(db_session: Session) -> User:
    """Creates an active client healthcare consumer."""
    user = User(
        email=f"client_int_{uuid.uuid4().hex[:8]}@psychhub.ke",
        password_hash="hashed_pw_test",
        account_status="active",
        email_verified=True,
    )
    db_session.add(user)
    db_session.flush()
    return user


# =============================================================================
# 1. MASTER ROUTER MOUNTING TESTS
# =============================================================================

class TestMasterRouterMounting:
    """Validates that all Group D domain routes are mounted under /api/v1 in api_router.py."""

    def test_master_v1_router_contains_all_group_d_endpoints(self, app_instance: FastAPI):
        openapi_schema = app_instance.openapi()
        paths = set(openapi_schema.get("paths", {}).keys())

        # Engagements domain routes
        assert "/api/v1/engagements/relationships" in paths
        assert "/api/v1/engagements/relationships/{id}" in paths

        # Dynamic Intake domain routes
        assert "/api/v1/intake/forms" in paths
        assert "/api/v1/intake/submissions" in paths
        assert "/api/v1/intake/submissions/{id}" in paths

        # Versioned Informed Consents routes
        assert "/api/v1/consents/types" in paths
        assert "/api/v1/consents/records" in paths
        assert "/api/v1/consents/records/verify" in paths

        # Bookings & Reservations domain routes
        assert "/api/v1/bookings" in paths
        assert "/api/v1/bookings/reserve" in paths
        assert "/api/v1/bookings/request" in paths
        assert "/api/v1/bookings/{id}" in paths
        assert "/api/v1/bookings/{id}/confirm" in paths
        assert "/api/v1/bookings/{id}/reschedule" in paths
        assert "/api/v1/bookings/{id}/cancel" in paths

        # Availability & Scheduling domain routes
        assert "/api/v1/availability/professionals/{id}/slots" in paths
        assert "/api/v1/availability/professionals/{id}/services" in paths
        assert "/api/v1/availability/professionals/{id}/rules" in paths

    def test_routes_mounted_without_unapproved_jitsi_infrastructure(self, app_instance: FastAPI):
        openapi_schema = app_instance.openapi()
        paths = set(openapi_schema.get("paths", {}).keys())

        # Jitsi/Jibri live room and recording endpoints must NOT be exposed
        assert not any("jitsi" in p.lower() for p in paths)
        assert not any("jibri" in p.lower() for p in paths)


# =============================================================================
# 2. TRANSACTIONAL OUTBOX EVENT EMISSION TESTS
# =============================================================================

class TestTransactionalOutboxEmission:
    """Validates that domain events are emitted atomically with correct standard types."""

    def test_outbox_publish_booking_confirmed(
        self,
        db_session: Session,
        pro_profile: ProfessionalProfile,
        pro_service: ProfessionalService,
        client_user: User,
    ):
        now_utc = datetime.now(timezone.utc)
        start_time = now_utc + timedelta(days=2)
        end_time = start_time + timedelta(minutes=50)

        booking = Booking(
            booking_reference="PHB-CONF-001",
            client_user_id=client_user.id,
            professional_profile_id=pro_profile.id,
            service_id=pro_service.id,
            start_time=start_time,
            end_time=end_time,
            price_snapshot=Decimal("4500.00"),
            currency_snapshot="KES",
            booking_type="direct_booking",
            status="confirmed",
        )
        db_session.add(booking)
        db_session.flush()

        record = OutboxPublisher.publish_booking_confirmed(
            session=db_session,
            booking=booking,
            payment_reference="MPESA_REC_12345",
        )

        assert record.event_type == EVENT_BOOKING_CONFIRMED
        assert record.aggregate_type == "booking"
        assert record.aggregate_id == str(booking.id)
        assert record.payload["booking_reference"] == "PHB-CONF-001"
        assert record.payload["payment_reference"] == "MPESA_REC_12345"
        assert record.payload["status"] == "confirmed"
        assert record.payload["price_snapshot"] == 4500.0

        # Verify event logged in publisher registry
        events = OutboxPublisher.get_published_events(db_session)
        assert len(events) == 1
        assert events[0].id == record.id

    def test_outbox_publish_booking_cancelled(
        self,
        db_session: Session,
        pro_profile: ProfessionalProfile,
        pro_service: ProfessionalService,
        client_user: User,
    ):
        start_time = datetime.now(timezone.utc) + timedelta(days=3)
        booking = Booking(
            booking_reference="PHB-CANC-002",
            client_user_id=client_user.id,
            professional_profile_id=pro_profile.id,
            service_id=pro_service.id,
            start_time=start_time,
            end_time=start_time + timedelta(minutes=50),
            price_snapshot=Decimal("4500.00"),
            currency_snapshot="KES",
            booking_type="direct_booking",
            status="cancelled",
        )
        db_session.add(booking)
        db_session.flush()

        record = OutboxPublisher.publish_booking_cancelled(
            session=db_session,
            booking=booking,
            reason="Client emergency medical travel",
            hours_before_session=72.0,
            refund_eligibility="full_refund_eligible",
        )

        assert record.event_type == EVENT_BOOKING_CANCELLED
        assert record.payload["cancellation_reason"] == "Client emergency medical travel"
        assert record.payload["refund_eligibility"] == "full_refund_eligible"
        assert record.payload["hours_before_session"] == 72.0

    def test_outbox_publish_booking_rescheduled(
        self,
        db_session: Session,
        pro_profile: ProfessionalProfile,
        pro_service: ProfessionalService,
        client_user: User,
    ):
        old_time = datetime.now(timezone.utc) + timedelta(days=4)
        new_time = datetime.now(timezone.utc) + timedelta(days=5)

        booking = Booking(
            booking_reference="PHB-RESCH-003",
            client_user_id=client_user.id,
            professional_profile_id=pro_profile.id,
            service_id=pro_service.id,
            start_time=new_time,
            end_time=new_time + timedelta(minutes=50),
            price_snapshot=Decimal("4500.00"),
            currency_snapshot="KES",
            booking_type="direct_booking",
            status="confirmed",
        )
        db_session.add(booking)
        db_session.flush()

        record = OutboxPublisher.publish_booking_rescheduled(
            session=db_session,
            booking=booking,
            old_start_time=old_time,
            new_start_time=new_time,
            reason="Mutually agreed schedule adjustment",
        )

        assert record.event_type == EVENT_BOOKING_RESCHEDULED
        assert record.payload["old_start_time"] == old_time.isoformat()
        assert record.payload["new_start_time"] == new_time.isoformat()


# =============================================================================
# 3. PAYMENT INTEGRATION & LATE PAYMENT RACE TESTS
# =============================================================================

class TestPaymentIntegrationAndRaceConditions:
    """Validates payment fulfillment and late payment conflict resolution (Case A & Case B)."""

    def test_payment_fulfillment_timely_normal(
        self,
        db_session: Session,
        pro_profile: ProfessionalProfile,
        pro_service: ProfessionalService,
        client_user: User,
    ):
        now_utc = datetime.now(timezone.utc)
        start_time = now_utc + timedelta(days=1)
        end_time = start_time + timedelta(minutes=65)  # 50m session + 15m buffer
        expires_at = now_utc + timedelta(minutes=15)

        # 1. Create active slot reservation
        reservation = SlotReservation(
            professional_profile_id=pro_profile.id,
            client_user_id=client_user.id,
            service_id=pro_service.id,
            start_time=start_time,
            end_time=end_time,
            status="reserved",
            expires_at=expires_at,
        )
        db_session.add(reservation)
        db_session.flush()

        # 2. Create pending payment booking
        booking = Booking(
            booking_reference="PHB-NORMAL-001",
            client_user_id=client_user.id,
            professional_profile_id=pro_profile.id,
            service_id=pro_service.id,
            slot_reservation_id=reservation.id,
            start_time=start_time,
            end_time=start_time + timedelta(minutes=50),
            price_snapshot=Decimal("4500.00"),
            currency_snapshot="KES",
            booking_type="direct_booking",
            status="pending_payment",
        )
        db_session.add(booking)
        db_session.flush()

        service = PaymentIntegrationService(db_session)
        event = PaymentFulfilledEvent(
            target_id=booking.id,
            payment_reference="MPESA_TIMELY_001",
            amount=Decimal("4500.00"),
            currency="KES",
        )

        result = service.process_payment_fulfilled(event)

        assert result.outcome == PaymentFulfillmentOutcome.CONFIRMED_NORMAL
        assert result.booking_status == "confirmed"
        assert result.reservation_status == "confirmed"
        assert result.session_id is not None

        # Verify SessionModel was provisioned
        session_row = db_session.query(SessionModel).filter(SessionModel.booking_id == booking.id).first()
        assert session_row is not None
        assert session_row.session_status == "scheduled"

        # Verify outbox event emitted
        events = OutboxPublisher.get_published_events(db_session)
        assert any(e.event_type == EVENT_BOOKING_CONFIRMED for e in events)

    def test_late_payment_case_a_free_slot_reacquired(
        self,
        db_session: Session,
        pro_profile: ProfessionalProfile,
        pro_service: ProfessionalService,
        client_user: User,
    ):
        """Case A: Payment arrives after 15m hold has expired, but slot remains free.

        Must re-acquire slot reservation with status='confirmed', confirm booking,
        and provision session stub.
        """
        now_utc = datetime.now(timezone.utc)
        start_time = now_utc + timedelta(days=2)
        end_time = start_time + timedelta(minutes=65)

        # 1. Expired slot reservation
        reservation = SlotReservation(
            professional_profile_id=pro_profile.id,
            client_user_id=client_user.id,
            service_id=pro_service.id,
            start_time=start_time,
            end_time=end_time,
            status="expired",  # Already expired by background sweeper
            expires_at=now_utc - timedelta(minutes=2),
        )
        db_session.add(reservation)
        db_session.flush()

        # 2. Cancelled booking
        booking = Booking(
            booking_reference="PHB-LATE-CASEA",
            client_user_id=client_user.id,
            professional_profile_id=pro_profile.id,
            service_id=pro_service.id,
            slot_reservation_id=reservation.id,
            start_time=start_time,
            end_time=start_time + timedelta(minutes=50),
            price_snapshot=Decimal("4500.00"),
            currency_snapshot="KES",
            booking_type="direct_booking",
            status="cancelled",
            cancellation_reason="15-minute checkout hold expired",
        )
        db_session.add(booking)
        db_session.flush()

        service = PaymentIntegrationService(db_session)
        event = PaymentFulfilledEvent(
            target_id=booking.id,
            payment_reference="MPESA_LATE_CASEA_001",
            amount=Decimal("4500.00"),
            currency="KES",
        )

        result = service.process_payment_fulfilled(event)

        # Case A Assertions
        assert result.outcome == PaymentFulfillmentOutcome.CASE_A_REACQUIRED
        assert result.booking_status == "confirmed"
        assert result.reservation_status == "confirmed"
        assert result.session_id is not None

        # Verify DB entities updated
        db_session.refresh(booking)
        db_session.refresh(reservation)
        assert booking.status == "confirmed"
        assert booking.cancellation_reason is None
        assert reservation.status == "confirmed"

        # Verify outbox event emitted
        events = OutboxPublisher.get_published_events(db_session)
        assert any(e.event_type == EVENT_BOOKING_CONFIRMED for e in events)

    def test_late_payment_case_b_occupied_slot_refund_routing(
        self,
        db_session: Session,
        pro_profile: ProfessionalProfile,
        pro_service: ProfessionalService,
        client_user: User,
    ):
        """Case B: Payment arrives after 15m hold has expired, but slot was claimed by another client!

        Must REFRAIN from double-booking, update booking to payment_conflict_unallocated,
        and emit psychhub.clinical.booking.expired_payment_conflict for automated refund.
        """
        now_utc = datetime.now(timezone.utc)
        start_time = now_utc + timedelta(days=2)
        end_time = start_time + timedelta(minutes=65)

        # 1. Original client's expired reservation and cancelled booking
        orig_res = SlotReservation(
            professional_profile_id=pro_profile.id,
            client_user_id=client_user.id,
            service_id=pro_service.id,
            start_time=start_time,
            end_time=end_time,
            status="expired",
            expires_at=now_utc - timedelta(minutes=5),
        )
        db_session.add(orig_res)
        db_session.flush()

        booking = Booking(
            booking_reference="PHB-LATE-CASEB",
            client_user_id=client_user.id,
            professional_profile_id=pro_profile.id,
            service_id=pro_service.id,
            slot_reservation_id=orig_res.id,
            start_time=start_time,
            end_time=start_time + timedelta(minutes=50),
            price_snapshot=Decimal("4500.00"),
            currency_snapshot="KES",
            booking_type="direct_booking",
            status="cancelled",
            cancellation_reason="15-minute checkout hold expired",
        )
        db_session.add(booking)
        db_session.flush()

        # 2. Competing client who claimed the slot in the interim
        competitor_user = User(
            email=f"comp_{uuid.uuid4().hex[:8]}@psychhub.ke",
            password_hash="hashed_pw_test",
            account_status="active",
        )
        db_session.add(competitor_user)
        db_session.flush()

        competitor_res = SlotReservation(
            professional_profile_id=pro_profile.id,
            client_user_id=competitor_user.id,
            service_id=pro_service.id,
            start_time=start_time,
            end_time=end_time,
            status="confirmed",  # Successfully confirmed by competitor
            expires_at=start_time + timedelta(minutes=50),
        )
        db_session.add(competitor_res)
        db_session.flush()

        service = PaymentIntegrationService(db_session)
        event = PaymentFulfilledEvent(
            target_id=booking.id,
            payment_reference="MPESA_LATE_CASEB_002",
            amount=Decimal("4500.00"),
            currency="KES",
        )

        result = service.process_payment_fulfilled(event)

        # Case B Assertions
        assert result.outcome == PaymentFulfillmentOutcome.CASE_B_CONFLICT_REFUND
        assert result.booking_status == "payment_conflict_unallocated"
        assert result.session_id is None  # No double-booking session!

        # Verify competitor reservation is completely untouched
        db_session.refresh(competitor_res)
        assert competitor_res.status == "confirmed"
        assert competitor_res.client_user_id == competitor_user.id

        # Verify original reservation remains expired
        db_session.refresh(orig_res)
        assert orig_res.status == "expired"

        # Verify expired payment conflict event emitted for Group E automated refund
        events = OutboxPublisher.get_published_events(db_session)
        conflict_events = [e for e in events if e.event_type == EVENT_BOOKING_EXPIRED_PAYMENT_CONFLICT]
        assert len(conflict_events) == 1
        assert conflict_events[0].payload["payment_reference"] == "MPESA_LATE_CASEB_002"
        assert conflict_events[0].payload["refund_amount"] == 4500.0
        assert conflict_events[0].payload["action_required"] == "automated_refund_or_wallet_credit"

    def test_payment_fulfillment_idempotent_duplicate(
        self,
        db_session: Session,
        pro_profile: ProfessionalProfile,
        pro_service: ProfessionalService,
        client_user: User,
    ):
        """Duplicate webhook callback for already-confirmed booking returns idempotent response."""
        start_time = datetime.now(timezone.utc) + timedelta(days=1)
        booking = Booking(
            booking_reference="PHB-IDEMP-001",
            client_user_id=client_user.id,
            professional_profile_id=pro_profile.id,
            service_id=pro_service.id,
            start_time=start_time,
            end_time=start_time + timedelta(minutes=50),
            price_snapshot=Decimal("4500.00"),
            currency_snapshot="KES",
            booking_type="direct_booking",
            status="confirmed",
        )
        db_session.add(booking)
        db_session.flush()

        service = PaymentIntegrationService(db_session)
        event = PaymentFulfilledEvent(
            target_id=booking.id,
            payment_reference="MPESA_DUP_001",
            amount=Decimal("4500.00"),
            currency="KES",
        )

        result = service.process_payment_fulfilled(event)
        assert result.outcome == PaymentFulfillmentOutcome.ALREADY_CONFIRMED
        assert result.booking_status == "confirmed"

    def test_late_payment_buffer_overlap_and_rejected_booking_guard(
        self,
        db_session: Session,
        pro_profile: ProfessionalProfile,
        pro_service: ProfessionalService,
        client_user: User,
    ):
        """Buffer overlap routes to Case B refund and rejected booking is never resurrected."""
        now_utc = datetime.now(timezone.utc)
        t_start = now_utc + timedelta(days=3)

        # 1. Buffer-window overlap (booking ends +50m, reservation+buffer ends +60m, competitor starts +55m)
        orig_res = SlotReservation(
            professional_profile_id=pro_profile.id,
            client_user_id=client_user.id,
            service_id=pro_service.id,
            start_time=t_start,
            end_time=t_start + timedelta(minutes=60),
            status="expired",
            expires_at=now_utc - timedelta(minutes=3),
        )
        comp_user = User(
            email=f"comp_buf_{uuid.uuid4().hex[:8]}@psychhub.ke",
            password_hash="hashed_pw_test",
            account_status="active",
        )
        db_session.add_all([orig_res, comp_user])
        db_session.flush()

        comp_res = SlotReservation(
            professional_profile_id=pro_profile.id,
            client_user_id=comp_user.id,
            service_id=pro_service.id,
            start_time=t_start + timedelta(minutes=55),
            end_time=t_start + timedelta(minutes=115),
            status="confirmed",
            expires_at=t_start + timedelta(minutes=105),
        )
        booking_buf = Booking(
            booking_reference=f"PHB-BUF-{uuid.uuid4().hex[:6].upper()}",
            client_user_id=client_user.id,
            professional_profile_id=pro_profile.id,
            service_id=pro_service.id,
            slot_reservation_id=orig_res.id,
            start_time=t_start,
            end_time=t_start + timedelta(minutes=50),
            price_snapshot=Decimal("4500.00"),
            currency_snapshot="KES",
            booking_type="direct_booking",
            status="cancelled",
            cancellation_reason="Hold expired",
        )
        db_session.add_all([comp_res, booking_buf])
        db_session.flush()

        # 2. Explicitly rejected booking on a free slot
        t_rej = now_utc + timedelta(days=4)
        rej_res = SlotReservation(
            professional_profile_id=pro_profile.id,
            client_user_id=client_user.id,
            service_id=pro_service.id,
            start_time=t_rej,
            end_time=t_rej + timedelta(minutes=60),
            status="released",
            expires_at=now_utc + timedelta(minutes=10),
        )
        db_session.add(rej_res)
        db_session.flush()
        booking_rej = Booking(
            booking_reference=f"PHB-REJ-{uuid.uuid4().hex[:6].upper()}",
            client_user_id=client_user.id,
            professional_profile_id=pro_profile.id,
            service_id=pro_service.id,
            slot_reservation_id=rej_res.id,
            start_time=t_rej,
            end_time=t_rej + timedelta(minutes=50),
            price_snapshot=Decimal("4500.00"),
            currency_snapshot="KES",
            booking_type="booking_request",
            status="rejected",
            cancellation_reason="Therapist declined",
        )
        db_session.add(booking_rej)
        db_session.flush()

        service = PaymentIntegrationService(db_session)

        res_buf = service.process_payment_fulfilled(
            PaymentFulfilledEvent(
                target_id=booking_buf.id,
                payment_reference="MPESA_BUF_CONFLICT",
                amount=Decimal("4500.00"),
                currency="KES",
            )
        )
        assert res_buf.outcome == PaymentFulfillmentOutcome.CASE_B_CONFLICT_REFUND
        assert res_buf.booking_status == "payment_conflict_unallocated"

        res_rej = service.process_payment_fulfilled(
            PaymentFulfilledEvent(
                target_id=booking_rej.id,
                payment_reference="MPESA_REJ_CONFLICT",
                amount=Decimal("4500.00"),
                currency="KES",
            )
        )
        assert res_rej.outcome == PaymentFulfillmentOutcome.CASE_B_CONFLICT_REFUND
        db_session.refresh(booking_rej)
        assert booking_rej.status == "rejected"


# =============================================================================
# 4. SYNCHRONOUS SENSITIVE ACCESS AUDITING TESTS
# =============================================================================

class TestSensitiveAccessAuditing:
    """Validates mandatory justification auditing for confidential clinical records."""

    def test_sensitive_access_intake_response_logged(
        self,
        db_session: Session,
        pro_user: User,
    ):
        intake_sub_id = uuid.uuid4()
        record = record_sensitive_access(
            db=db_session,
            actor_user_id=pro_user.id,
            actor_role="professional",
            target_data_domain="intake_response",
            target_record_id=intake_sub_id,
            access_reason="Clinical triage prior to consultation appointment",
            ip_address="192.168.1.100",
            action_type="read",
        )

        assert record.actor_user_id == pro_user.id
        assert record.actor_role == "professional"
        assert record.target_data_domain == "intake_response"
        assert record.target_record_id == intake_sub_id
        assert record.access_reason == "Clinical triage prior to consultation appointment"
        assert record.action_type == "read"
        assert record.accessed_at is not None

        # Verify persisted in auditor registry
        logged = SensitiveAccessAuditor.get_recorded_events(db_session)
        assert len(logged) == 1
        assert logged[0].id == record.id

    def test_sensitive_access_session_summary_logged(
        self,
        db_session: Session,
        pro_user: User,
    ):
        session_id = uuid.uuid4()
        record = record_sensitive_access(
            db=db_session,
            actor_user_id=pro_user.id,
            actor_role="supervisor",
            target_data_domain="session_summary",
            target_record_id=session_id,
            access_reason="Bi-weekly peer clinical supervision review",
            ip_address="10.0.0.1",
            action_type="read",
        )

        assert record.target_data_domain == "session_summary"
        assert record.target_record_id == session_id
        assert len(record.access_reason) >= 10

    def test_sensitive_access_short_reason_rejected(
        self,
        db_session: Session,
        pro_user: User,
    ):
        with pytest.raises(SensitiveAccessDeniedError) as exc_info:
            record_sensitive_access(
                db=db_session,
                actor_user_id=pro_user.id,
                actor_role="professional",
                target_data_domain="intake_response",
                target_record_id=uuid.uuid4(),
                access_reason="Triage",  # Less than 10 characters!
            )
        assert exc_info.value.status_code in (400, 422)


# =============================================================================
# 5. SCOPE BOUNDARIES & EXCLUSIONS TESTS (R6)
# =============================================================================

class TestScopeBoundariesAndExclusions:
    """Validates mandatory boundary enforcement: Under-13, Guardian Proxy, Non-EHR, Jitsi/Jibri."""

    def test_under_13_access_strictly_prohibited(self):
        # Child age 10
        birth_date = date.today().replace(year=date.today().year - 10)
        with pytest.raises(IneligibleAgeError) as exc_info:
            verify_age_boundary(birth_date)
        assert "under 13" in exc_info.value.message.lower()

    def test_age_13_to_17_minor_consent_without_guardian_proxy(self):
        # Adolescent age 15
        birth_date = date.today().replace(year=date.today().year - 15)
        decision = verify_age_boundary(birth_date)
        assert decision["age"] == 15
        assert decision["is_minor"] is True
        assert decision["consent_controls_applicable"] is True
        assert decision["guardian_proxy_permitted"] is False

    def test_guardian_proxy_accounts_prohibited(self):
        with pytest.raises(PermissionDeniedError) as exc_info:
            assert_no_guardian_proxy({"guardian_id": str(uuid.uuid4()), "guardian_dashboard": True})
        assert "guardian proxy" in exc_info.value.message.lower()

    def test_ehr_clinical_diagnostic_notes_prohibited(self):
        with pytest.raises(PermissionDeniedError) as exc_info:
            assert_no_ehr_clinical_notes("Client exhibits severe MDD conforming to DSM-5 criteria F32.9.")
        assert "diagnostic codes" in exc_info.value.message.lower()

    def test_jitsi_jibri_telehealth_infrastructure_excluded(self):
        with pytest.raises(PermissionDeniedError) as exc_info:
            assert_jitsi_jibri_excluded("jitsi_webrtc_meeting_room")
        assert "strictly excluded from phase 6 batch 1" in exc_info.value.message.lower()
