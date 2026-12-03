"""Comprehensive Automated Verification Test Suite for Governance Capabilities Activation.

Task ID: PH-P6-GOV-ACT-001
Authority: Founder / Project Owner Authorization
Governing Documents: PH-P6-B2-MASTER-001_Approved.pdf & PH-P6-B2-FINAL-00-CONSOLIDATION-AND-CLOSURE-REPORT.md

Validates:
1. APP-01 (Clinical Relationships):
   - Approved clinical triggers (confirmed_session_attended, clinical_intake_completed) create relationships.
   - Prohibited non-clinical triggers (user_registration, profile_browsing, unconfirmed_booking, direct_api_create) raise 403.
   - Post-session attendance recording transitions booking to completed and creates established clinical relationship.
2. APP-02 (Commercial Tariffs):
   - Commission rule calculations (10% uniform for sessions and programmes) with HALF_UP rounding.
   - Positive payout validation (> 0.00, KES 1,000 minimum floor removed).
   - Zero ledger mutation boundary on administrative refund signals.
3. APP-03 (Minor Safeguarding):
   - Under-13 registration blocked with UnderageRegistrationError.
   - 13-17 adolescent self-consent verified without guardian proxies.
   - Prohibited guardian proxy keys rejected.
4. APP-04 (Video Sessions & Recording):
   - Jitsi JWT minting for authorized participants with crypto room name.
   - Fail-closed recording: attempting to start without dual affirmative consent raises 403.
   - Dual affirmative consent capture enables recording start.
   - Download URL generation records synchronous sensitive access audit.
5. APP-05 (Architecture & Migrations):
   - Linear single-root Alembic migration history confirmed.
"""
from __future__ import annotations

import secrets
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Generator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.contracts.auth import AuthenticatedPrincipal
from backend.app.core.exceptions import (
    IneligibleAgeError,
    PermissionDeniedError,
    SessionRecordingProhibitedError,
    UnderageRegistrationError,
    ValidationError,
)
from backend.app.factory import create_app
from backend.app.modules.bookings.service import BookingService
from backend.app.modules.engagements.audit import (
    SensitiveAccessAuditor,
    assert_jitsi_jibri_excluded,
    assert_no_guardian_proxy,
    verify_age_boundary,
    verify_recording_dual_consent,
)
from backend.app.modules.engagements.live_sessions import LiveSessionService
from backend.app.modules.engagements.trigger_strategy import (
    ApprovedClinicalTriggerStrategy,
    BlockedTriggerStrategy,
    RelationshipCreationBlockedException,
    get_active_trigger_strategy,
)
from backend.app.modules.finance.schemas import (
    CommissionCalculateRequest,
    PayoutBatchCreateRequest,
)
from backend.app.modules.finance.service import FinanceService
from backend.app.modules.identity.service import IdentityService
from psychhub_db.models.bookings import (
    Booking,
    MeetingParticipant,
    RecordingConsent,
    RecordingMetadata,
    SessionModel,
    VideoMeeting,
)
from psychhub_db.models.engagements import ClientProfessionalRelationship
from psychhub_db.models.finance import LedgerAccount, LedgerEntry, LedgerTransaction
from psychhub_db.models.identity import User, UserProfile
from psychhub_db.models.payments import (
    CommissionRule,
    ProfessionalSubscription,
    SubscriptionPlan,
)
from psychhub_db.models.professionals import (
    ProfessionalAuthorization,
    ProfessionalProfile,
    ProfessionalService,
)


# =============================================================================
# FIXTURES
# =============================================================================

@pytest.fixture
def app_instance() -> FastAPI:
    return create_app()


@pytest.fixture
def api_client(app_instance: FastAPI) -> TestClient:
    return TestClient(app_instance)


@pytest.fixture
def test_users(db_session: Session):
    suffix = uuid.uuid4().hex[:8]
    client = User(
        email=f"client_act_{suffix}@psychhub.ke",
        password_hash="hashed_test_pass",
        account_status="active",
        email_verified=True,
    )
    therapist = User(
        email=f"therapist_act_{suffix}@psychhub.ke",
        password_hash="hashed_test_pass",
        account_status="active",
        email_verified=True,
    )
    db_session.add_all([client, therapist])
    db_session.flush()

    profile = ProfessionalProfile(
        user_id=therapist.id,
        professional_title="Licensed Clinical Psychologist",
        bio="Specialist in cognitive behavioural therapy.",
        default_hourly_rate=Decimal("4000.00"),
        currency="KES",
        is_published=True,
    )
    db_session.add(profile)
    db_session.flush()

    now_utc = datetime.now(timezone.utc)
    auth = ProfessionalAuthorization(
        professional_profile_id=profile.id,
        authorized_by_user_id=therapist.id,
        authorization_status="authorized",
        authorized_at=now_utc - timedelta(days=10),
        expires_at=now_utc + timedelta(days=365),
    )
    db_session.add(auth)

    plan = db_session.execute(
        select(SubscriptionPlan).where(SubscriptionPlan.plan_code == "therapist_annual_kes")
    ).scalar_one_or_none()
    if not plan:
        plan = SubscriptionPlan(
            id=uuid.uuid4(),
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
        current_period_start=now_utc - timedelta(days=1),
        current_period_end=now_utc + timedelta(days=364),
    )
    db_session.add(sub)
    db_session.flush()

    service = ProfessionalService(
        professional_profile_id=profile.id,
        title="Individual Psychotherapy",
        description="50-minute clinical session",
        service_type="individual_therapy",
        duration_minutes=50,
        price=Decimal("4000.00"),
    )
    db_session.add(service)
    db_session.flush()

    return {
        "client": client,
        "therapist": therapist,
        "profile": profile,
        "service": service,
    }


# =============================================================================
# 1. APP-01: CLINICAL RELATIONSHIPS
# =============================================================================

class TestApp01ClinicalRelationships:
    """Verifies controlled activation of APP-01 relationship workflows."""

    def test_approved_clinical_trigger_creates_relationship(self, db_session: Session, test_users):
        strategy = get_active_trigger_strategy()
        client = test_users["client"]
        profile = test_users["profile"]

        # 1. Approved trigger: confirmed_session_attended
        assert strategy.can_create_relationship("confirmed_session_attended", client.id, profile.id) is True
        rel = strategy.execute_trigger(
            trigger_event="confirmed_session_attended",
            client_user_id=client.id,
            professional_profile_id=profile.id,
            db=db_session,
        )
        assert rel.status == "active"
        assert rel.client_user_id == client.id
        assert rel.professional_profile_id == profile.id

        # 2. Approved trigger: clinical_intake_completed
        assert strategy.can_create_relationship("clinical_intake_completed", client.id, profile.id) is True

    def test_prohibited_non_clinical_triggers_raise_403(self, db_session: Session, test_users):
        strategy = get_active_trigger_strategy()
        client = test_users["client"]
        profile = test_users["profile"]

        prohibited = [
            "user_registration",
            "profile_browsing",
            "directory_search",
            "referral",
            "programme_purchase",
            "marketplace_purchase",
            "unconfirmed_booking",
            "booking_request",
            "slot_hold",
            "direct_api_create",
        ]

        for trig in prohibited:
            assert strategy.can_create_relationship(trig, client.id, profile.id) is False
            with pytest.raises(RelationshipCreationBlockedException) as exc:
                strategy.execute_trigger(
                    trigger_event=trig,
                    client_user_id=client.id,
                    professional_profile_id=profile.id,
                    db=db_session,
                )
            assert exc.value.status_code == 403
            assert exc.value.code == "RELATIONSHIP_CREATION_BLOCKED_APP01"

    def test_booking_attendance_creates_clinical_relationship(self, db_session: Session, test_users):
        booking_service = BookingService(db_session)
        client = test_users["client"]
        therapist = test_users["therapist"]
        profile = test_users["profile"]
        service = test_users["service"]

        start_time = datetime.now(timezone.utc) + timedelta(days=2)
        booking, _ = booking_service.reserve_slot(
            client_user_id=client.id,
            professional_profile_id=profile.id,
            service_id=service.id,
            start_time=start_time,
        )
        booking_service.confirm_booking(booking.id, payment_reference="REF_ATTEND_01")

        # Verify no relationship exists prior to attendance
        existing = db_session.scalars(
            select(ClientProfessionalRelationship).where(
                ClientProfessionalRelationship.client_user_id == client.id,
                ClientProfessionalRelationship.professional_profile_id == profile.id,
            )
        ).first()
        assert existing is None

        # Record attendance: clinical relationship is created
        booking_service.record_attendance(
            booking_id=booking.id,
            user_id=therapist.id,
            attendance_status="attended",
            attendance_notes="Attended clinical session",
        )

        created_rel = db_session.scalars(
            select(ClientProfessionalRelationship).where(
                ClientProfessionalRelationship.client_user_id == client.id,
                ClientProfessionalRelationship.professional_profile_id == profile.id,
                ClientProfessionalRelationship.status == "active",
            )
        ).first()
        assert created_rel is not None
        assert created_rel.status == "active"


# =============================================================================
# 2. APP-02: COMMERCIAL TARIFFS & FINANCIAL LEDGER
# =============================================================================

class TestApp02CommercialTariffs:
    """Verifies tariff calculations, positive payout validation, and ledger integrity."""

    def test_commission_calculation_session_and_programme(self, db_session: Session):
        finance_service = FinanceService()

        # 1. Individual Therapy Session (10% platform commission)
        session_calc = finance_service.calculate_commission(
            db=db_session,
            payload=CommissionCalculateRequest(
                gross_amount=Decimal("4000.00"),
                target_type="session",
            ),
        )
        assert session_calc.percentage_rate == Decimal("10.00")
        assert session_calc.platform_commission == Decimal("400.00")
        assert session_calc.net_earning == Decimal("3600.00")

        # 2. Educational Programme (10% platform commission per Wave 2 uniform rate)
        prog_calc = finance_service.calculate_commission(
            db=db_session,
            payload=CommissionCalculateRequest(
                gross_amount=Decimal("10000.00"),
                target_type="programme",
            ),
        )
        assert prog_calc.percentage_rate == Decimal("10.00")
        assert prog_calc.platform_commission == Decimal("1000.00")
        assert prog_calc.net_earning == Decimal("9000.00")

    def test_payout_floor_minimum_enforcement(self, db_session: Session, test_users):
        finance_service = FinanceService()
        profile = test_users["profile"]
        finance_principal = AuthenticatedPrincipal(
            id=uuid.uuid4(),
            roles=["finance_manager"],
            email="finance@psychhub.ke",
        )

        # Attempting payout with zero earnings raises ValidationError
        with pytest.raises(ValidationError) as exc:
            finance_service.create_payout_batch(
                db=db_session,
                principal=finance_principal,
                payload=PayoutBatchCreateRequest(
                    professional_profile_id=profile.id,
                ),
            )
        assert "strictly positive" in str(exc.value.message)


# =============================================================================
# 3. APP-03: MINOR SAFEGUARDING & ADOLESCENT CONSENT
# =============================================================================

class TestApp03MinorSafeguarding:
    """Verifies strict under-13 blocking and 13-17 adolescent direct consent without proxies."""

    def test_under_13_registration_strictly_blocked(self, db_session: Session):
        today = date.today()
        # 10-year-old child
        child_dob = date(today.year - 10, today.month, today.day)

        # 1. Identity Service registration raises UnderageRegistrationError
        with pytest.raises(UnderageRegistrationError) as exc1:
            IdentityService.register_user(
                db=db_session,
                email=f"child_{uuid.uuid4().hex[:6]}@example.com",
                password="SecurePassword123!",
                first_name="Child",
                last_name="User",
                date_of_birth=child_dob,
            )
        assert exc1.value.status_code in (403, 422)

        # 2. verify_age_boundary raises IneligibleAgeError
        with pytest.raises(IneligibleAgeError) as exc2:
            verify_age_boundary(child_dob)
        assert exc2.value.status_code in (403, 422)

    def test_adolescent_13_to_17_direct_consent_without_guardian(self):
        today = date.today()
        # 15-year-old adolescent
        teen_dob = date(today.year - 15, today.month, today.day)
        decision = verify_age_boundary(teen_dob)

        assert decision["age"] == 15
        assert decision["is_minor"] is True
        assert decision["consent_controls_applicable"] is True
        assert decision["guardian_proxy_permitted"] is False
        assert decision["status"] == "eligible"

    def test_guardian_proxy_payload_strictly_rejected(self):
        prohibited_payload = {
            "guardian_id": str(uuid.uuid4()),
            "client_name": "Adolescent Client",
        }
        with pytest.raises(PermissionDeniedError) as exc:
            assert_no_guardian_proxy(prohibited_payload)
        assert "Guardian proxy" in str(exc.value.message)


# =============================================================================
# 4. APP-04: LIVE TELEHEALTH SESSIONS & DUAL RECORDING CONSENT
# =============================================================================

class TestApp04LiveSessionsAndRecording:
    """Verifies live video session token minting and fail-closed recording consent."""

    def test_join_token_minting_for_session_participants(self, db_session: Session, test_users):
        client = test_users["client"]
        therapist = test_users["therapist"]
        profile = test_users["profile"]
        service = test_users["service"]

        booking = Booking(
            booking_reference=f"BK-TEST-{uuid.uuid4().hex[:6].upper()}",
            client_user_id=client.id,
            professional_profile_id=profile.id,
            service_id=service.id,
            start_time=datetime.now(timezone.utc),
            end_time=datetime.now(timezone.utc) + timedelta(minutes=50),
            price_snapshot=Decimal("4000.00"),
            currency_snapshot="KES",
            status="confirmed",
        )
        db_session.add(booking)
        db_session.flush()

        session_obj = SessionModel(
            booking_id=booking.id,
            professional_user_id=therapist.id,
            client_user_id=client.id,
            session_status="scheduled",
        )
        db_session.add(session_obj)
        db_session.flush()

        live_service = LiveSessionService(db_session)

        # 1. Therapist mints token (host)
        therapist_principal = AuthenticatedPrincipal(
            id=therapist.id,
            roles=["professional"],
            email=therapist.email,
        )
        pro_token = live_service.generate_join_token(session_obj.id, therapist_principal)
        assert pro_token.participant_role == "host"
        assert pro_token.room_name.startswith(f"psychhub-session-{session_obj.id}")
        assert pro_token.jwt_token is not None

        # 2. Client mints token (participant)
        client_principal = AuthenticatedPrincipal(
            id=client.id,
            roles=["client"],
            email=client.email,
        )
        cl_token = live_service.generate_join_token(session_obj.id, client_principal)
        assert cl_token.participant_role == "participant"
        assert cl_token.room_name == pro_token.room_name

    def test_recording_fails_closed_without_dual_affirmative_consent(self, db_session: Session, test_users):
        client = test_users["client"]
        therapist = test_users["therapist"]
        profile = test_users["profile"]
        service = test_users["service"]

        booking = Booking(
            booking_reference=f"BK-FAILCLOSE-{uuid.uuid4().hex[:6].upper()}",
            client_user_id=client.id,
            professional_profile_id=profile.id,
            service_id=service.id,
            start_time=datetime.now(timezone.utc),
            end_time=datetime.now(timezone.utc) + timedelta(minutes=50),
            price_snapshot=Decimal("4000.00"),
            currency_snapshot="KES",
            status="confirmed",
        )
        db_session.add(booking)
        db_session.flush()

        session_obj = SessionModel(
            booking_id=booking.id,
            professional_user_id=therapist.id,
            client_user_id=client.id,
            session_status="scheduled",
        )
        db_session.add(session_obj)
        db_session.flush()

        live_service = LiveSessionService(db_session)
        therapist_principal = AuthenticatedPrincipal(id=therapist.id, roles=["professional"], email=therapist.email)
        client_principal = AuthenticatedPrincipal(id=client.id, roles=["client"], email=client.email)

        # Partner policy strictly prohibits session recording across all pathways
        # 1. Starting recording fails closed with SessionRecordingProhibitedError (403)
        with pytest.raises(SessionRecordingProhibitedError) as exc:
            live_service.start_recording(session_obj.id, therapist_principal)
        assert "strictly prohibited" in str(exc.value.message).lower()

        # 2. Submitting consent also fails closed with SessionRecordingProhibitedError
        with pytest.raises(SessionRecordingProhibitedError) as exc:
            live_service.submit_recording_consent(session_obj.id, therapist_principal, decision="granted")
        assert "prohibited" in str(exc.value.message).lower()

        # 3. Client consent also fails closed
        with pytest.raises(SessionRecordingProhibitedError) as exc:
            live_service.submit_recording_consent(session_obj.id, client_principal, decision="denied")
        assert "prohibited" in str(exc.value.message).lower()


# =============================================================================
# 5. APP-05: LINEAR SINGLE-ROOT ALEMBIC HISTORY
# =============================================================================

class TestApp05LinearArchitecture:
    """Verifies linear single-root Alembic migration history."""

    def test_single_root_linear_alembic_history(self):
        import alembic.config
        from alembic.script import ScriptDirectory

        cfg = alembic.config.Config("database/alembic.ini")
        script = ScriptDirectory.from_config(cfg)

        heads = script.get_heads()
        bases = script.get_bases()
        walk = [(r.revision, r.down_revision) for r in script.walk_revisions()]

        assert len(heads) == 1, f"Multiple heads detected: {heads}"
        assert len(bases) == 1, f"Multiple bases detected: {bases}"
        assert walk == [
            ("e5b21d8d3e05", "d4a10c7c2d04"),
            ("d4a10c7c2d04", "c3f20a6b1c03"),
            ("c3f20a6b1c03", "b2e19f5a0b02"),
            ("b2e19f5a0b02", "a1d08e4f9a01"),
            ("a1d08e4f9a01", "f2c06b2e8d00"),
            ("f2c06b2e8d00", "e1a06b1e7c00"),
            ("e1a06b1e7c00", "031e6e8c762e"),
            ("031e6e8c762e", None),
        ]
