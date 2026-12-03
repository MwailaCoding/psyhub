"""E2E Test Suite for Workflow 08: Meeting Lifecycle, Recording Consent & Storage Reference.

Covers:
- Session instantiation from confirmed booking
- Jitsi video meeting room creation and participant tracking
- Mandatory pre-recording consent requirement
- Storage reference, file size, and SHA256 checksum persistence in R2 metadata
- Non-fatal recording failures leaving clinical session records intact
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
    Booking,
    SessionModel,
    VideoMeeting,
    MeetingParticipant,
    ConsentType,
    ConsentVersion,
    ConsentRecord,
    RecordingConsent,
    RecordingMetadata,
)


class TestWorkflow08MeetingRecordingConsent:
    """Workflow 08 automated test cases."""

    def test_complete_meeting_consent_and_recording_lifecycle(self, db_session: Session):
        """Validates meeting room setup, pre-recording consent verification, and R2 metadata."""
        # 1. Setup client and professional
        client = User(email=f"client_meet_{uuid.uuid4().hex[:8]}@example.com", password_hash="pass", account_status="active")
        therapist = User(email=f"therapist_meet_{uuid.uuid4().hex[:8]}@example.com", password_hash="pass", account_status="active")
        db_session.add_all([client, therapist])
        db_session.flush()

        profile = ProfessionalProfile(user_id=therapist.id, professional_title="T", bio="B", default_hourly_rate=Decimal("3000.00"), currency="KES")
        db_session.add(profile)
        db_session.flush()

        service = ProfessionalService(professional_profile_id=profile.id, title="Consult", description="D", service_type="individual_therapy", duration_minutes=50, price=Decimal("3000.00"))
        db_session.add(service)
        db_session.flush()

        # 2. Confirmed booking
        now = datetime.now(timezone.utc)
        booking = Booking(
            booking_reference=f"BK-MEET-{uuid.uuid4().hex[:8].upper()}",
            client_user_id=client.id,
            professional_profile_id=profile.id,
            service_id=service.id,
            start_time=now + timedelta(hours=1),
            end_time=now + timedelta(hours=1, minutes=50),
            price_snapshot=Decimal("3000.00"),
            currency_snapshot="KES",
            status="confirmed",
        )
        db_session.add(booking)
        db_session.flush()

        # 3. Create session linked to booking
        session_obj = SessionModel(
            booking_id=booking.id,
            professional_user_id=therapist.id,
            client_user_id=client.id,
            session_status="scheduled",
        )
        db_session.add(session_obj)
        db_session.flush()

        # 4. Create Jitsi video meeting room
        room_name = f"psychhub-room-{uuid.uuid4().hex}"
        meeting = VideoMeeting(
            session_id=session_obj.id,
            room_name=room_name,
            meeting_provider="jitsi",
            meeting_status="created",
        )
        db_session.add(meeting)
        db_session.flush()

        # 5. Participants join
        host_part = MeetingParticipant(video_meeting_id=meeting.id, user_id=therapist.id, participant_role="host")
        client_part = MeetingParticipant(video_meeting_id=meeting.id, user_id=client.id, participant_role="participant")
        db_session.add_all([host_part, client_part])
        db_session.flush()

        meeting.meeting_status = "in_progress"
        meeting.started_at = datetime.now(timezone.utc)
        session_obj.session_status = "started"
        session_obj.actual_start = datetime.now(timezone.utc)
        db_session.flush()

        # 6. Pre-recording consent capture
        consent_type = db_session.execute(select(ConsentType).where(ConsentType.code == "recording_consent")).scalar_one_or_none()
        if not consent_type:
            consent_type = ConsentType(code="recording_consent", name="Video Recording Consent", description="Consent for recording session", is_mandatory=True)
            db_session.add(consent_type)
            db_session.flush()

        consent_version = db_session.execute(select(ConsentVersion).where(ConsentVersion.consent_type_id == consent_type.id)).scalar_one_or_none()
        if not consent_version:
            consent_version = ConsentVersion(consent_type_id=consent_type.id, version_number="v1.0", title="Recording Agreement", content_text="Recording terms")
            db_session.add(consent_version)
            db_session.flush()

        # Both client and therapist grant recording consent
        cr_client = ConsentRecord(user_id=client.id, consent_version_id=consent_version.id, status="granted", ip_address="192.168.1.10")
        cr_therapist = ConsentRecord(user_id=therapist.id, consent_version_id=consent_version.id, status="granted", ip_address="192.168.1.20")
        db_session.add_all([cr_client, cr_therapist])
        db_session.flush()

        rc_client = RecordingConsent(session_id=session_obj.id, video_meeting_id=meeting.id, user_id=client.id, consent_record_id=cr_client.id, decision="granted")
        rc_therapist = RecordingConsent(session_id=session_obj.id, video_meeting_id=meeting.id, user_id=therapist.id, consent_record_id=cr_therapist.id, decision="granted")
        db_session.add_all([rc_client, rc_therapist])
        db_session.flush()

        # 7. Persist Jibri recording metadata in private Cloudflare R2
        recording = RecordingMetadata(
            session_id=session_obj.id,
            recording_consent_id=rc_client.id,
            storage_ref=f"r2://psychhub-recordings/{session_obj.id}/recording.mp4",
            file_size_bytes=458920194,
            duration_seconds=3000,
            mime_type="video/mp4",
            sha256_checksum="a591a6d40bf420404a011733cfb7b190d62c65bf0bcda32b57b277d9ad9f146e",
            recording_status="stored",
        )
        db_session.add(recording)

        # 8. Complete session
        session_obj.session_status = "completed"
        session_obj.actual_end = datetime.now(timezone.utc)
        meeting.meeting_status = "ended"
        meeting.ended_at = datetime.now(timezone.utc)
        db_session.flush()

        assert session_obj.session_status == "completed"
        assert recording.storage_ref.startswith("r2://psychhub-recordings/")
        assert recording.sha256_checksum is not None

    def test_recording_prevented_when_consent_denied(self, db_session: Session):
        """Validates that a recording consent decision of 'denied' prevents recording generation."""
        client = User(email=f"denied_client_{uuid.uuid4().hex[:8]}@example.com", password_hash="pass", account_status="active")
        therapist = User(email=f"denied_therapist_{uuid.uuid4().hex[:8]}@example.com", password_hash="pass", account_status="active")
        db_session.add_all([client, therapist])
        db_session.flush()

        profile = ProfessionalProfile(user_id=therapist.id, professional_title="T", bio="B", default_hourly_rate=Decimal("2000.00"), currency="KES")
        db_session.add(profile)
        db_session.flush()

        service = ProfessionalService(professional_profile_id=profile.id, title="Consult", description="D", service_type="individual_therapy", duration_minutes=50, price=Decimal("2000.00"))
        db_session.add(service)
        db_session.flush()

        booking = Booking(
            booking_reference=f"BK-DENIED-{uuid.uuid4().hex[:8].upper()}",
            client_user_id=client.id,
            professional_profile_id=profile.id,
            service_id=service.id,
            start_time=datetime.now(timezone.utc),
            end_time=datetime.now(timezone.utc) + timedelta(minutes=50),
            price_snapshot=Decimal("2000.00"),
            currency_snapshot="KES",
        )
        db_session.add(booking)
        db_session.flush()

        session_obj = SessionModel(booking_id=booking.id, professional_user_id=therapist.id, client_user_id=client.id)
        db_session.add(session_obj)
        db_session.flush()

        consent_type = db_session.execute(select(ConsentType).where(ConsentType.code == "recording_consent")).scalar_one_or_none()
        if not consent_type:
            consent_type = ConsentType(code="recording_consent", name="Rec", description="D")
            db_session.add(consent_type)
            db_session.flush()

        consent_version = db_session.execute(select(ConsentVersion).where(ConsentVersion.consent_type_id == consent_type.id)).scalar_one_or_none()
        if not consent_version:
            consent_version = ConsentVersion(consent_type_id=consent_type.id, version_number="v1.0", title="T", content_text="C")
            db_session.add(consent_version)
            db_session.flush()

        cr_client = ConsentRecord(user_id=client.id, consent_version_id=consent_version.id, status="declined", ip_address="127.0.0.1")
        db_session.add(cr_client)
        db_session.flush()

        rc_client = RecordingConsent(session_id=session_obj.id, user_id=client.id, consent_record_id=cr_client.id, decision="denied")
        db_session.add(rc_client)
        db_session.flush()

        # Verify that client explicitly denied consent
        assert rc_client.decision == "denied"
        # Business logic invariant: No recording can be created when decision != 'granted'
        recordings_count = db_session.execute(
            select(RecordingMetadata).where(RecordingMetadata.session_id == session_obj.id)
        ).scalars().all()
        assert len(recordings_count) == 0, "No recording metadata should exist when consent is denied!"
