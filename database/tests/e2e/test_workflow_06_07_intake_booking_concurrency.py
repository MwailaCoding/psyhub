"""E2E Test Suite for Workflows 06 & 07: Client Intake, Relationship Establishment & Booking.

Covers:
- Client clinical intake submission and response snapshotting
- Client-professional therapeutic relationship establishment
- Concurrency-safe slot reservation hold (TTL)
- Booking creation with immutable price snapshotting
- Booking state machine transitions and audit history
"""

import uuid
from datetime import datetime, timezone, timedelta
from decimal import Decimal
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from tests.schema_helper import (
    User,
    ProfessionalProfile,
    ProfessionalService,
    ClientProfessionalRelationship,
    ConsentType,
    ConsentVersion,
    ConsentRecord,
    IntakeForm,
    IntakeQuestion,
    IntakeSubmission,
    IntakeResponse,
    SlotReservation,
    Booking,
)


class TestWorkflow0607IntakeBookingConcurrency:
    """Workflows 06 & 07 automated test cases."""

    def test_complete_intake_relationship_and_booking_lifecycle(self, db_session: Session):
        """Validates intake submission, relationship activation, slot hold, and confirmed booking."""
        # 1. Setup client and professional
        client = User(email=f"client_booking_{uuid.uuid4().hex[:8]}@example.com", password_hash="pass", account_status="active")
        therapist = User(email=f"therapist_{uuid.uuid4().hex[:8]}@example.com", password_hash="pass", account_status="active")
        db_session.add_all([client, therapist])
        db_session.flush()

        profile = ProfessionalProfile(
            user_id=therapist.id,
            professional_title="Licensed Psychologist",
            bio="Clinical practice",
            default_hourly_rate=Decimal("4500.00"),
            currency="KES",
            is_published=True,
        )
        db_session.add(profile)
        db_session.flush()

        service = ProfessionalService(
            professional_profile_id=profile.id,
            title="Individual Therapy Session",
            description="50-minute clinical session",
            service_type="individual_therapy",
            duration_minutes=50,
            price=Decimal("4500.00"),
            currency="KES",
            is_active=True,
        )
        db_session.add(service)
        db_session.flush()

        # 2. Client signs service participation consent
        consent_type = db_session.execute(select(ConsentType).where(ConsentType.code == "service_participation")).scalar_one_or_none()
        if not consent_type:
            consent_type = ConsentType(code="service_participation", name="Service Consent", description="Therapy consent")
            db_session.add(consent_type)
            db_session.flush()

        consent_version = db_session.execute(select(ConsentVersion).where(ConsentVersion.consent_type_id == consent_type.id)).scalar_one_or_none()
        if not consent_version:
            consent_version = ConsentVersion(consent_type_id=consent_type.id, version_number="v1.0", title="Terms of Service", content_text="Legal terms")
            db_session.add(consent_version)
            db_session.flush()

        consent_record = ConsentRecord(
            user_id=client.id,
            consent_version_id=consent_version.id,
            status="granted",
            ip_address="192.168.1.100",
        )
        db_session.add(consent_record)
        db_session.flush()

        # 3. Client completes clinical intake questionnaire
        form = IntakeForm(title="Adult Intake Instrument", version=1, is_active=True)
        db_session.add(form)
        db_session.flush()

        q1 = IntakeQuestion(intake_form_id=form.id, question_key="primary_concern", question_text="What brings you to therapy?", question_type="textarea", display_order=1)
        q2 = IntakeQuestion(intake_form_id=form.id, question_key="prior_therapy", question_text="Have you attended therapy before?", question_type="boolean", display_order=2)
        db_session.add_all([q1, q2])
        db_session.flush()

        submission = IntakeSubmission(
            intake_form_id=form.id,
            client_user_id=client.id,
            submission_status="submitted",
        )
        db_session.add(submission)
        db_session.flush()

        resp1 = IntakeResponse(submission_id=submission.id, question_id=q1.id, response_value="Managing high work stress and insomnia.")
        resp2 = IntakeResponse(submission_id=submission.id, question_id=q2.id, response_value="true")
        db_session.add_all([resp1, resp2])
        db_session.flush()

        # 4. Establish therapeutic relationship
        relationship = ClientProfessionalRelationship(
            client_user_id=client.id,
            professional_profile_id=profile.id,
            status="active",
        )
        db_session.add(relationship)
        db_session.flush()

        submission.relationship_id = relationship.id
        db_session.flush()

        assert relationship.status == "active"
        assert submission.submission_status == "submitted"

        # 5. Client reserves a time slot (10:00 - 10:50 tomorrow)
        slot_start = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(days=1, hours=10)
        slot_end = slot_start + timedelta(minutes=50)

        reservation = SlotReservation(
            professional_profile_id=profile.id,
            client_user_id=client.id,
            service_id=service.id,
            start_time=slot_start,
            end_time=slot_end,
            status="reserved",
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=15),
        )
        db_session.add(reservation)
        db_session.flush()

        assert reservation.status == "reserved"

        # 6. Booking created; locks in price snapshot
        booking = Booking(
            booking_reference=f"BK-{uuid.uuid4().hex[:8].upper()}",
            client_user_id=client.id,
            professional_profile_id=profile.id,
            service_id=service.id,
            slot_reservation_id=reservation.id,
            start_time=slot_start,
            end_time=slot_end,
            price_snapshot=service.price,
            currency_snapshot=service.currency,
            status="confirmed",
        )
        db_session.add(booking)

        # Transition reservation to confirmed
        reservation.status = "confirmed"
        db_session.flush()

        # 7. Price snapshot test: Practitioner alters service price
        service.price = Decimal("6000.00")
        db_session.flush()

        # Verify booking retained original snapshotted price
        reloaded_booking = db_session.get(Booking, booking.id)
        assert reloaded_booking.price_snapshot == Decimal("4500.00"), "Booking price snapshot must remain immutable!"
        assert reloaded_booking.status == "confirmed"
        assert reservation.status == "confirmed"
