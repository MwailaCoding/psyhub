"""PsychHub Phase 6 Batch 1 Group D Comprehensive 4-Tier E2E Test Suite.

Methodology:
- Category-Partition + Boundary Value Analysis + Pairwise Combinatorial + Real-World Workload Testing
- Strictly Opaque-Box & Domain-Rule verification: tests observable behavior, HTTP responses,
  state machine transitions, PostgreSQL GiST exclusion constraints, and privacy/audit invariants.

Tiers Covered:
- Tier 1: Feature Coverage (10 happy paths across Engagement, Intake, Consent, Availability, Booking, Negotiation, Rescheduling, Cancellation, Attendance)
- Tier 2: Boundary & Corner Cases (6 boundary conditions: back-to-back non-collision, 24h cutoff, cancellation reason length, under-13 barrier, consent preconditions, intake immutability)
- Tier 3: Cross-Feature Combinations (4 pairwise combinatorial interactions: APP-01 restriction, negotiation counter-accept hold, simultaneous GiST collision 409, cancellation slot liberation)
- Tier 4: Real-World Scenarios (2 complete end-to-end lifecycles: onboarding + consultation, and negotiation + reschedule + attendance)
"""
from __future__ import annotations

import contextlib
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, Generator, List, Optional, Tuple

import pytest
from fastapi import FastAPI, status
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.api.dependencies.auth import get_current_principal
from backend.app.api.dependencies.database import get_db
from backend.app.core.contracts.auth import AccountStatusEnum, AuthenticatedPrincipal
from backend.app.factory import create_app
from backend.app.modules.bookings.repository import BookingRepository
from backend.app.modules.bookings.router import availability_router, router as bookings_router
from backend.app.modules.bookings.schemas import AvailabilityRulesDTO, WeeklyScheduleBlockDTO
from backend.app.modules.bookings.service import BookingService
from backend.app.modules.engagements.repository import (
    EngagementExtensionRepository,
    EngagementsRepository,
)
from backend.app.modules.engagements.router import router as engagements_aggregate_router
from backend.app.modules.engagements.schemas import IntakeAnswerDTO
from backend.app.modules.engagements.service import (
    ConsentService,
    EngagementService,
    IntakeService,
)
from psychhub_db.models.bookings import Booking, SessionModel, SlotReservation
from psychhub_db.models.payments import (
    FinancialObligation,
    Payment,
    PaymentAllocation,
    PaymentProvider,
    ProfessionalSubscription,
    SubscriptionPlan,
)
from psychhub_db.models.engagements import (
    ClientProfessionalRelationship,
    ConsentRecord,
    ConsentType,
    ConsentVersion,
    IntakeForm,
    IntakeQuestion,
    IntakeResponse,
    IntakeSubmission,
)
from psychhub_db.models.identity import User
from psychhub_db.models.professionals import (
    ProfessionalAuthorization,
    ProfessionalProfile,
    ProfessionalService,
)


# =============================================================================
# FIXTURES & TEST INFRASTRUCTURE
# =============================================================================

@pytest.fixture(autouse=True)
def _reset_test_state():
    """Ensures in-memory extension state is clean before and after each test."""
    EngagementExtensionRepository.reset()
    yield
    EngagementExtensionRepository.reset()


@pytest.fixture
def group_d_app() -> FastAPI:
    """Builds a test FastAPI application with all Group D routers mounted under /api/v1."""
    application = create_app()
    application.include_router(engagements_aggregate_router, prefix="/api/v1")
    application.include_router(bookings_router, prefix="/api/v1")
    application.include_router(availability_router, prefix="/api/v1")
    return application


@pytest.fixture
def group_d_client(group_d_app: FastAPI, db_session: Session) -> Generator[TestClient, None, None]:
    """Provides a TestClient connected to the transactional database session."""
    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    group_d_app.dependency_overrides[get_db] = _override_get_db
    with TestClient(group_d_app) as client:
        yield client
    group_d_app.dependency_overrides.clear()


@contextlib.contextmanager
def auth_scope(app: FastAPI, principal: AuthenticatedPrincipal):
    """Context manager to scope API requests to an authenticated principal."""
    app.dependency_overrides[get_current_principal] = lambda: principal
    try:
        yield
    finally:
        app.dependency_overrides.pop(get_current_principal, None)


def create_user_record(db: Session, email_prefix: str, role: str = "client") -> Tuple[User, AuthenticatedPrincipal]:
    """Helper creating a persisted User and corresponding AuthenticatedPrincipal."""
    uid = uuid.uuid4()
    user = User(
        id=uid,
        email=f"{email_prefix}_{uuid.uuid4().hex[:6]}@psychhub.ke",
        password_hash="$argon2id$v=19$m=65536,t=3,p=4$fake_password_hash_e2e",
        account_status="active",
        email_verified=True,
    )
    db.add(user)
    db.flush()

    roles = [role]
    if role in ("platform_admin", "super_admin"):
        roles.append("admin")

    principal = AuthenticatedPrincipal(
        id=user.id,
        email=user.email,
        roles=roles,
        account_status=AccountStatusEnum.ACTIVE,
        is_email_verified=True,
    )
    return user, principal


def setup_therapist_and_service(
    db: Session,
    hourly_rate: Decimal = Decimal("4500.00"),
    duration_minutes: int = 50,
) -> Tuple[User, AuthenticatedPrincipal, ProfessionalProfile, ProfessionalService]:
    """Helper provisioning a verified professional with published profile and clinical service."""
    user, principal = create_user_record(db, "dr_therapist", role="professional")
    profile = ProfessionalProfile(
        id=uuid.uuid4(),
        user_id=user.id,
        professional_title="Licensed Clinical Psychologist",
        headline="Specialist in CBT & Anxiety Disorders",
        bio="Practicing clinical psychologist specializing in evidence-based psychotherapy.",
        consultation_duration_minutes=duration_minutes,
        default_hourly_rate=hourly_rate,
        currency="KES",
        is_published=True,
    )
    db.add(profile)
    db.flush()

    now_utc = datetime.now(timezone.utc)
    db.add(
        ProfessionalAuthorization(
            professional_profile_id=profile.id,
            authorization_status="authorized",
            authorized_by_user_id=user.id,
            authorized_at=now_utc - timedelta(days=5),
            expires_at=now_utc + timedelta(days=365),
        )
    )
    plan = db.execute(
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
        db.add(plan)
        db.flush()
    db.add(
        ProfessionalSubscription(
            professional_profile_id=profile.id,
            plan_id=plan.id,
            status="active",
            current_period_start=now_utc - timedelta(days=1),
            current_period_end=now_utc + timedelta(days=364),
        )
    )
    db.flush()

    service = ProfessionalService(
        id=uuid.uuid4(),
        professional_profile_id=profile.id,
        title="Individual Clinical Psychotherapy",
        description="Comprehensive 50-minute cognitive behavioural consultation.",
        service_type="individual_therapy",
        duration_minutes=duration_minutes,
        price=hourly_rate,
        currency="KES",
        is_active=True,
    )
    db.add(service)
    db.flush()
    return user, principal, profile, service


def setup_standard_intake_form(db: Session) -> Tuple[IntakeForm, List[IntakeQuestion]]:
    """Helper provisioning a dynamic intake form with heterogeneous question types."""
    form = IntakeForm(
        id=uuid.uuid4(),
        title="Adult General Clinical Intake Assessment",
        description="Standardised pre-consultation symptom and history questionnaire.",
        version=1,
        is_active=True,
    )
    db.add(form)
    db.flush()

    q1 = IntakeQuestion(
        id=uuid.uuid4(),
        intake_form_id=form.id,
        question_key="primary_concern",
        question_text="What primary distress or symptoms lead you to seek consultation?",
        question_type="textarea",
        is_required=True,
        display_order=1,
    )
    q2 = IntakeQuestion(
        id=uuid.uuid4(),
        intake_form_id=form.id,
        question_key="distress_scale",
        question_text="Rate your daily distress over the past 2 weeks (1-5):",
        question_type="number",
        is_required=True,
        display_order=2,
    )
    q3 = IntakeQuestion(
        id=uuid.uuid4(),
        intake_form_id=form.id,
        question_key="prior_therapy",
        question_text="Have you previously engaged in psychotherapy?",
        question_type="boolean",
        is_required=False,
        display_order=3,
    )
    db.add_all([q1, q2, q3])
    db.flush()
    return form, [q1, q2, q3]


def setup_published_consents(db: Session) -> Tuple[ConsentType, ConsentVersion]:
    """Helper provisioning a mandatory clinical informed consent document and active version."""
    consent_type = ConsentType(
        id=uuid.uuid4(),
        code="clinical_engagement_consent",
        name="Clinical Engagement Informed Consent",
        description="Governs confidentiality boundaries, crisis protocols, and therapeutic duties.",
        is_mandatory=True,
    )
    db.add(consent_type)
    db.flush()

    consent_version = ConsentVersion(
        id=uuid.uuid4(),
        consent_type_id=consent_type.id,
        version_number="1.0.0",
        title="General Clinical Informed Consent Framework",
        content_text="Detailed statutory terms governing tele-psychotherapy under Kenyan law.",
        effective_from=datetime.now(timezone.utc) - timedelta(days=10),
        is_published=True,
    )
    db.add(consent_version)
    db.flush()
    return consent_type, consent_version


# =============================================================================
# TIER 1: FEATURE COVERAGE (HAPPY PATHS ACROSS F01 - F20)
# =============================================================================

class TestTier1FeatureCoverage:
    """Tier 1: Feature Coverage & Happy Path Verification across all Group D capabilities."""

    def test_tier1_01_engagement_lifecycle_5_state_machine(
        self,
        group_d_app: FastAPI,
        group_d_client: TestClient,
        db_session: Session,
    ):
        """F01: Verifies the 5-state relationship machine (pending -> active -> paused -> active -> closed -> reopened)."""
        _, client_p = create_user_record(db_session, "t1_client")
        _, pro_p, profile, _ = setup_therapist_and_service(db_session)

        # 1. Manually stage pending relationship in repository (since APP-01 blocks auto-creation)
        repo = EngagementsRepository(db_session)
        rel = repo.create_relationship(
            client_user_id=client_p.id,
            professional_profile_id=profile.id,
            status="pending",
        )
        assert rel.status == "pending"

        # 2. Professional accepts pending relationship -> active
        with auth_scope(group_d_app, pro_p):
            accept_res = group_d_client.post(f"/api/v1/engagements/relationships/{rel.id}/accept")
            assert accept_res.status_code == 200, accept_res.text
            rel_data = accept_res.json()["data"]
            assert rel_data["status"] == "active"
            assert rel_data["established_at"] is not None

        # 3. Relationship is paused
        with auth_scope(group_d_app, client_p):
            pause_res = group_d_client.post(
                f"/api/v1/engagements/relationships/{rel.id}/pause",
                json={"pause_reason": "Client travelling abroad for holiday."},
            )
            assert pause_res.status_code == 200
            assert pause_res.json()["data"]["status"] == "paused"

        # 4. Relationship is closed from paused
        with auth_scope(group_d_app, pro_p):
            close_res = group_d_client.post(
                f"/api/v1/engagements/relationships/{rel.id}/close",
                json={"closure_reason": "Treatment objectives successfully achieved."},
            )
            assert close_res.status_code == 200
            assert close_res.json()["data"]["status"] == "closed"
            assert close_res.json()["data"]["terminated_at"] is not None

        # 5. Relationship is reopened
        with auth_scope(group_d_app, client_p):
            reopen_res = group_d_client.post(
                f"/api/v1/engagements/relationships/{rel.id}/reopen",
                json={"reopen_reason": "Client requested follow-up maintenance sessions."},
            )
            assert reopen_res.status_code == 200
            assert reopen_res.json()["data"]["status"] == "reopened"

        # 6. Professional accepts reopened relationship -> active
        with auth_scope(group_d_app, pro_p):
            reaccept_res = group_d_client.post(f"/api/v1/engagements/relationships/{rel.id}/accept")
            assert reaccept_res.status_code == 200
            assert reaccept_res.json()["data"]["status"] == "active"

    def test_tier1_02_dynamic_intake_questionnaire_and_submission(
        self,
        group_d_app: FastAPI,
        group_d_client: TestClient,
        db_session: Session,
    ):
        """F02: Verifies dynamic questionnaire listing, autosave, and immutable submission locking."""
        _, client_p = create_user_record(db_session, "t1_intake_client")
        form, questions = setup_standard_intake_form(db_session)

        with auth_scope(group_d_app, client_p):
            # 1. List active forms
            forms_res = group_d_client.get("/api/v1/intake/forms")
            assert forms_res.status_code == 200
            form_ids = [f["id"] for f in forms_res.json()["data"]]
            assert str(form.id) in form_ids

            # 2. Get form schema with questions
            schema_res = group_d_client.get(f"/api/v1/intake/forms/{form.id}")
            assert schema_res.status_code == 200
            schema_data = schema_res.json()["data"]
            assert len(schema_data["questions"]) == 3

            # 3. Create draft submission
            sub_res = group_d_client.post(
                "/api/v1/intake/submissions",
                json={"intake_form_id": str(form.id)},
            )
            assert sub_res.status_code == 201
            sub_id = sub_res.json()["data"]["id"]
            assert sub_res.json()["data"]["submission_status"] == "draft"

            # 4. Autosave valid answers
            save_res = group_d_client.patch(
                f"/api/v1/intake/submissions/{sub_id}/answers",
                json={
                    "answers": [
                        {"question_id": str(questions[0].id), "response_value": "Persistent insomnia and racing thoughts."},
                        {"question_id": str(questions[1].id), "response_value": "4"},
                        {"question_id": str(questions[2].id), "response_value": "true"},
                    ]
                },
            )
            assert save_res.status_code == 200
            assert save_res.json()["data"]["saved_count"] == 3

            # 5. Finalize submission
            final_res = group_d_client.post(f"/api/v1/intake/submissions/{sub_id}/submit")
            assert final_res.status_code == 200
            assert final_res.json()["data"]["submission_status"] == "submitted"

    def test_tier1_03_versioned_informed_consent_grant_and_verify(
        self,
        group_d_app: FastAPI,
        group_d_client: TestClient,
        db_session: Session,
    ):
        """F03: Verifies versioned informed consent discovery, affirmative grant, and verification."""
        _, client_p = create_user_record(db_session, "t1_consent_client")
        _, consent_version = setup_published_consents(db_session)

        with auth_scope(group_d_app, client_p):
            # 1. Discovery: List consent types with current versions
            types_res = group_d_client.get("/api/v1/consents/types")
            assert types_res.status_code == 200
            types_data = types_res.json()["data"]
            assert any(t["consent_type_code"] == "clinical_engagement_consent" for t in types_data)

            # 2. Verification before grant: Mandatory consent unsatisfied
            verify_res = group_d_client.get("/api/v1/consents/records/verify")
            assert verify_res.status_code == 200
            assert verify_res.json()["data"]["all_satisfied"] is False
            assert "clinical_engagement_consent" in verify_res.json()["data"]["pending_consents"]

            # 3. Grant consent
            grant_res = group_d_client.post(
                "/api/v1/consents/records",
                json={"consent_version_id": str(consent_version.id)},
                headers={"User-Agent": "Pytest-E2E-Agent/1.0"},
            )
            assert grant_res.status_code == 201
            record_data = grant_res.json()["data"]
            assert record_data["status"] == "granted"
            assert record_data["consent_version_id"] == str(consent_version.id)
            assert record_data["granted_at"] is not None

            # 4. Verification after grant: All mandatory satisfied
            verify_res2 = group_d_client.get("/api/v1/consents/records/verify")
            assert verify_res2.status_code == 200
            assert verify_res2.json()["data"]["all_satisfied"] is True
            assert len(verify_res2.json()["data"]["pending_consents"]) == 0

    def test_tier1_04_availability_slot_calculation_and_buffers(
        self,
        group_d_app: FastAPI,
        group_d_client: TestClient,
        db_session: Session,
    ):
        """F11: Verifies dynamic availability calculation incorporating service duration and post-session buffer."""
        _, _, profile, service = setup_therapist_and_service(db_session, duration_minutes=50)

        # 1. Query services
        services_res = group_d_client.get(f"/api/v1/availability/professionals/{profile.id}/services")
        assert services_res.status_code == 200
        assert len(services_res.json()["data"]) >= 1

        # 2. Query available candidate slots for next week
        start_d = date.today() + timedelta(days=2)
        end_d = start_d + timedelta(days=4)

        slots_res = group_d_client.get(
            f"/api/v1/availability/professionals/{profile.id}/slots",
            params={
                "service_id": str(service.id),
                "start_date": start_d.isoformat(),
                "end_date": end_d.isoformat(),
            },
        )
        assert slots_res.status_code == 200, slots_res.text
        data = slots_res.json()["data"]
        assert data["professional_profile_id"] == str(profile.id)
        assert data["duration_minutes"] == 50
        assert data["buffer_minutes"] == 10
        assert len(data["available_slots"]) > 0

        # Verify interval: clinical end is start + 50 min
        first_slot = data["available_slots"][0]
        s_time = datetime.fromisoformat(first_slot["start_time"].replace("Z", "+00:00"))
        e_time = datetime.fromisoformat(first_slot["end_time"].replace("Z", "+00:00"))
        assert (e_time - s_time) == timedelta(minutes=50)

    def test_tier1_05_slot_reservation_15m_hold(
        self,
        group_d_app: FastAPI,
        group_d_client: TestClient,
        db_session: Session,
    ):
        """F14: Verifies 15-minute slot reservation hold creation, 900s TTL, and price snapshotting."""
        _, client_p = create_user_record(db_session, "t1_res_client")
        _, _, profile, service = setup_therapist_and_service(db_session, hourly_rate=Decimal("4500.00"))

        target_start = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(days=2, hours=10)

        with auth_scope(group_d_app, client_p):
            res = group_d_client.post(
                "/api/v1/bookings/reserve",
                json={
                    "professional_profile_id": str(profile.id),
                    "service_id": str(service.id),
                    "start_time": target_start.isoformat(),
                },
            )
            assert res.status_code == 201, res.text
            hold_data = res.json()["data"]
            assert hold_data["status"] == "reserved"
            assert hold_data["hold_duration_seconds"] == 900
            assert Decimal(str(hold_data["price_snapshot"])) == Decimal("4500.00")
            assert hold_data["currency_snapshot"] == "KES"

            # Verify expires_at is approximately 15 minutes in future
            exp_time = datetime.fromisoformat(hold_data["expires_at"].replace("Z", "+00:00"))
            now_utc = datetime.now(timezone.utc)
            assert timedelta(minutes=14) <= (exp_time - now_utc) <= timedelta(minutes=16)

    def test_tier1_06_booking_request_creation_and_non_auto_confirm(
        self,
        group_d_app: FastAPI,
        group_d_client: TestClient,
        db_session: Session,
    ):
        """F08 / R2: Verifies booking request begins in pending_acceptance without preemptively locking calendar."""
        _, client_p = create_user_record(db_session, "t1_req_client")
        _, _, profile, service = setup_therapist_and_service(db_session)

        target_start = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(days=3, hours=14)

        with auth_scope(group_d_app, client_p):
            res = group_d_client.post(
                "/api/v1/bookings/request",
                json={
                    "professional_profile_id": str(profile.id),
                    "service_id": str(service.id),
                    "requested_start_time": target_start.isoformat(),
                    "client_note": "Requesting afternoon consultation.",
                },
            )
            assert res.status_code == 201, res.text
            b_data = res.json()["data"]
            assert b_data["status"] == "pending_acceptance"
            assert b_data["booking_type"] == "booking_request"
            assert b_data["slot_reservation_id"] is None, "Booking request must NOT lock a slot before acceptance!"

    def test_tier1_07_negotiation_protocol_accept_reject_counter(
        self,
        group_d_app: FastAPI,
        group_d_client: TestClient,
        db_session: Session,
    ):
        """F19: Verifies 3-way negotiation protocol (accept, reject, counter-propose)."""
        _, client_p = create_user_record(db_session, "t1_neg_client")
        _, pro_p, profile, service = setup_therapist_and_service(db_session)
        service_layer = BookingService(db_session)

        # 1. Accept Case: Staged request accepted by professional -> allocates 15m hold
        req1 = service_layer.create_booking_request(
            client_user_id=client_p.id,
            professional_profile_id=profile.id,
            service_id=service.id,
            requested_start_time=datetime.now(timezone.utc) + timedelta(days=3, hours=9),
        )
        with auth_scope(group_d_app, pro_p):
            acc_res = group_d_client.post(f"/api/v1/bookings/{req1.id}/accept")
            assert acc_res.status_code == 200
            assert acc_res.json()["data"]["status"] == "approved"
            assert acc_res.json()["data"]["slot_reservation_id"] is not None

        # 2. Reject Case: Staged request rejected by professional
        req2 = service_layer.create_booking_request(
            client_user_id=client_p.id,
            professional_profile_id=profile.id,
            service_id=service.id,
            requested_start_time=datetime.now(timezone.utc) + timedelta(days=3, hours=10),
        )
        with auth_scope(group_d_app, pro_p):
            rej_res = group_d_client.post(
                f"/api/v1/bookings/{req2.id}/reject",
                json={"rejection_reason": "Therapist attending clinical symposium."},
            )
            assert rej_res.status_code == 200
            assert rej_res.json()["data"]["status"] == "rejected"

        # 3. Counter-Propose Case: Staged request countered by professional
        req3 = service_layer.create_booking_request(
            client_user_id=client_p.id,
            professional_profile_id=profile.id,
            service_id=service.id,
            requested_start_time=datetime.now(timezone.utc) + timedelta(days=3, hours=11),
        )
        counter_time = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(days=4, hours=15)
        with auth_scope(group_d_app, pro_p):
            cp_res = group_d_client.post(
                f"/api/v1/bookings/{req3.id}/counter-propose",
                json={
                    "proposed_start_time": counter_time.isoformat(),
                    "therapist_note": "Could you do Thursday afternoon at 3 PM?",
                },
            )
            assert cp_res.status_code == 200
            assert cp_res.json()["data"]["status"] == "counter_proposed"

    def test_tier1_08_atomic_rescheduling_workflow(
        self,
        group_d_app: FastAPI,
        group_d_client: TestClient,
        db_session: Session,
    ):
        """F16: Verifies atomic rescheduling preserving 24h cutoff window."""
        _, client_p = create_user_record(db_session, "t1_resched_client")
        _, pro_p, profile, service = setup_therapist_and_service(db_session)
        service_layer = BookingService(db_session)

        # Create and confirm booking scheduled 4 days in future
        orig_start = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(days=4, hours=10)
        booking, _ = service_layer.reserve_slot(
            client_user_id=client_p.id,
            professional_profile_id=profile.id,
            service_id=service.id,
            start_time=orig_start,
        )
        orig_res_id = str(booking.slot_reservation_id)
        confirmed_b = service_layer.confirm_booking(booking.id, "TEST_PAY_REF_RESCHED")
        assert confirmed_b.status == "confirmed"

        # Reschedule to 5 days in future
        new_start = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(days=5, hours=11)
        with auth_scope(group_d_app, client_p):
            res = group_d_client.post(
                f"/api/v1/bookings/{booking.id}/reschedule",
                json={
                    "new_start_time": new_start.isoformat(),
                    "reschedule_reason": "Conflicting medical appointment.",
                },
            )
            assert res.status_code == 200, res.text
            res_data = res.json()["data"]
            assert res_data["status"] == "confirmed"
            assert res_data["slot_reservation_id"] != orig_res_id

    def test_tier1_09_cancellation_workflow_and_slot_liberation(
        self,
        group_d_app: FastAPI,
        group_d_client: TestClient,
        db_session: Session,
    ):
        """F17: Verifies booking cancellation, mandatory reason capture, and slot liberation."""
        _, client_p = create_user_record(db_session, "t1_cancel_client")
        _, _, profile, service = setup_therapist_and_service(db_session)
        service_layer = BookingService(db_session)

        # Create and confirm booking scheduled 3 days in future
        target_start = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(days=3, hours=10)
        booking, res_hold = service_layer.reserve_slot(
            client_user_id=client_p.id,
            professional_profile_id=profile.id,
            service_id=service.id,
            start_time=target_start,
        )
        service_layer.confirm_booking(booking.id, "TEST_PAY_CANCEL")

        with auth_scope(group_d_app, client_p):
            cancel_res = group_d_client.post(
                f"/api/v1/bookings/{booking.id}/cancel",
                json={"cancellation_reason": "Sudden family emergency requiring travel."},
            )
            assert cancel_res.status_code == 200, cancel_res.text
            c_data = cancel_res.json()["data"]
            assert c_data["status"] == "cancelled"
            assert c_data["hours_before_session"] >= 24.0
            assert c_data["refund_eligibility"] == "full_refund"

        # Verify underlying SlotReservation was transitioned to 'released'
        reloaded_res = db_session.get(SlotReservation, res_hold.id)
        assert reloaded_res.status == "released"

    def test_tier1_10_attendance_recording_workflow(
        self,
        group_d_app: FastAPI,
        group_d_client: TestClient,
        db_session: Session,
    ):
        """F18: Verifies post-session attendance recording for confirmed consultation."""
        _, client_p = create_user_record(db_session, "t1_attend_client")
        _, pro_p, profile, service = setup_therapist_and_service(db_session)
        service_layer = BookingService(db_session)

        booking, _ = service_layer.reserve_slot(
            client_user_id=client_p.id,
            professional_profile_id=profile.id,
            service_id=service.id,
            start_time=datetime.now(timezone.utc) + timedelta(days=1, hours=10),
        )
        service_layer.confirm_booking(booking.id, "TEST_PAY_ATTEND")

        with auth_scope(group_d_app, pro_p):
            attend_res = group_d_client.post(
                f"/api/v1/bookings/{booking.id}/attendance",
                json={
                    "attendance_status": "attended",
                    "attendance_notes": "Client participated actively for the full 50-minute session.",
                },
            )
            assert attend_res.status_code == 200
            assert attend_res.json()["data"]["status"] == "completed"

        # Verify session model reflects completed status
        session_m = BookingRepository.get_session_by_booking_id(db_session, booking.id)
        assert session_m.session_status == "completed"


# =============================================================================
# TIER 2: BOUNDARY & CORNER CASES (6 REQUIRED SCENARIOS)
# =============================================================================

class TestTier2BoundariesAndCornerCases:
    """Tier 2: Boundary Value Analysis and Corner Cases."""

    def test_tier2_01_adjacent_back_to_back_slots_no_collision(
        self,
        db_session: Session,
    ):
        """Boundary 1: Half-open intervals [10:00, 11:00) and [11:00, 12:00) for same professional do NOT collide."""
        _, client1 = create_user_record(db_session, "b1_client1")
        _, client2 = create_user_record(db_session, "b1_client2")
        _, _, profile, service = setup_therapist_and_service(db_session, duration_minutes=50)

        t_1000 = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(days=2, hours=10)
        t_1100 = t_1000 + timedelta(hours=1)
        t_1200 = t_1100 + timedelta(hours=1)

        # Slot 1: [10:00, 11:00)
        res1 = SlotReservation(
            id=uuid.uuid4(),
            professional_profile_id=profile.id,
            client_user_id=client1.id,
            service_id=service.id,
            start_time=t_1000,
            end_time=t_1100,
            status="confirmed",
            expires_at=t_1100,
        )
        # Slot 2: [11:00, 12:00) - exact shared boundary
        res2 = SlotReservation(
            id=uuid.uuid4(),
            professional_profile_id=profile.id,
            client_user_id=client2.id,
            service_id=service.id,
            start_time=t_1100,
            end_time=t_1200,
            status="confirmed",
            expires_at=t_1200,
        )

        db_session.add_all([res1, res2])
        db_session.flush()

        assert res1.end_time == res2.start_time
        assert res1.id is not None and res2.id is not None

    def test_tier2_02_reschedule_cutoff_boundary(
        self,
        group_d_app: FastAPI,
        group_d_client: TestClient,
        db_session: Session,
    ):
        """Boundary 2: Rescheduling inside 24h cutoff is rejected; >= 24h succeeds."""
        _, client_p = create_user_record(db_session, "b2_client")
        _, _, profile, service = setup_therapist_and_service(db_session)
        service_layer = BookingService(db_session)

        # 1. Booking starting in 12 hours (< 24h cutoff)
        start_inside_window = datetime.now(timezone.utc) + timedelta(hours=12)
        b_inside, _ = service_layer.reserve_slot(
            client_user_id=client_p.id,
            professional_profile_id=profile.id,
            service_id=service.id,
            start_time=start_inside_window,
        )
        service_layer.confirm_booking(b_inside.id, "PAY_INSIDE")

        new_slot = datetime.now(timezone.utc) + timedelta(days=3, hours=10)
        with auth_scope(group_d_app, client_p):
            fail_res = group_d_client.post(
                f"/api/v1/bookings/{b_inside.id}/reschedule",
                json={
                    "new_start_time": new_slot.isoformat(),
                    "reschedule_reason": "Too close to consultation time.",
                },
            )
            # Must reject with 400 Bad Request
            assert fail_res.status_code == 400
            assert "24 hours" in fail_res.text or "RESCHEDULE" in fail_res.text

        # 2. Booking starting in 48 hours (>= 24h cutoff)
        start_outside_window = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(hours=48)
        b_outside, _ = service_layer.reserve_slot(
            client_user_id=client_p.id,
            professional_profile_id=profile.id,
            service_id=service.id,
            start_time=start_outside_window,
        )
        service_layer.confirm_booking(b_outside.id, "PAY_OUTSIDE")

        with auth_scope(group_d_app, client_p):
            ok_res = group_d_client.post(
                f"/api/v1/bookings/{b_outside.id}/reschedule",
                json={
                    "new_start_time": (new_slot + timedelta(hours=1)).isoformat(),
                    "reschedule_reason": "Rescheduled with ample advance notice.",
                },
            )
            assert ok_res.status_code == 200

    def test_tier2_03_cancellation_reason_length_validation(
        self,
        group_d_app: FastAPI,
        group_d_client: TestClient,
        db_session: Session,
    ):
        """Boundary 3: Cancellation reason < 10 characters rejected with 422; >= 10 chars accepted."""
        _, client_p = create_user_record(db_session, "b3_client")
        _, _, profile, service = setup_therapist_and_service(db_session)
        service_layer = BookingService(db_session)

        target_start = datetime.now(timezone.utc) + timedelta(days=3, hours=10)
        booking, _ = service_layer.reserve_slot(
            client_user_id=client_p.id,
            professional_profile_id=profile.id,
            service_id=service.id,
            start_time=target_start,
        )
        service_layer.confirm_booking(booking.id, "PAY_CANCEL_REASON")

        with auth_scope(group_d_app, client_p):
            # 1. Reason < 10 characters -> rejected with 422
            short_res = group_d_client.post(
                f"/api/v1/bookings/{booking.id}/cancel",
                json={"cancellation_reason": "Sick"},  # 4 chars < 10
            )
            assert short_res.status_code == 422, short_res.text

            # 2. Reason >= 10 characters -> accepted
            valid_res = group_d_client.post(
                f"/api/v1/bookings/{booking.id}/cancel",
                json={"cancellation_reason": "Contracted severe food poisoning."},  # >= 10 chars
            )
            assert valid_res.status_code == 200

    def test_tier2_04_prohibited_under_13_access(
        self,
        group_d_client: TestClient,
    ):
        """Boundary 4: Registration of under-13 child is strictly prohibited with 422 INELIGIBLE_AGE."""
        under_13_dob = (datetime.now(timezone.utc) - timedelta(days=365 * 10)).strftime("%Y-%m-%d")

        res = group_d_client.post(
            "/api/v1/auth/register",
            json={
                "email": f"child_{uuid.uuid4().hex[:6]}@psychhub.ke",
                "password": "StrongPassword123!",
                "first_name": "Junior",
                "last_name": "Kamau",
                "date_of_birth": under_13_dob,
            },
        )
        assert res.status_code == 422, res.text
        data = res.json()
        assert data.get("code") == "INELIGIBLE_AGE" or "under 13" in str(data).lower()

    def test_tier2_05_mandatory_informed_consent_missing_precondition(
        self,
        group_d_app: FastAPI,
        group_d_client: TestClient,
        db_session: Session,
    ):
        """Boundary 5: User without affirmative granted consent is flagged with unmet preconditions."""
        _, client_p = create_user_record(db_session, "b5_client")
        setup_published_consents(db_session)

        with auth_scope(group_d_app, client_p):
            verify_res = group_d_client.get("/api/v1/consents/records/verify")
            assert verify_res.status_code == 200
            data = verify_res.json()["data"]
            assert data["all_satisfied"] is False
            assert "clinical_engagement_consent" in data["pending_consents"]

    def test_tier2_06_post_submission_intake_immutable_lock(
        self,
        group_d_app: FastAPI,
        group_d_client: TestClient,
        db_session: Session,
    ):
        """Boundary 6: Finalized intake submission is locked; further answer updates rejected with 403."""
        _, client_p = create_user_record(db_session, "b6_client")
        form, questions = setup_standard_intake_form(db_session)
        service_layer = IntakeService(db_session)

        # Create submission and finalize it
        sub = service_layer.create_submission(client_p, form.id)
        service_layer.autosave_answers(
            sub.id,
            client_p,
            [
                IntakeAnswerDTO(question_id=questions[0].id, response_value="Managing chronic pain."),
                IntakeAnswerDTO(question_id=questions[1].id, response_value="3"),
            ],
        )
        service_layer.finalize_submission(sub.id, client_p)

        # Attempt to modify finalized submission -> HTTP 403 Forbidden
        with auth_scope(group_d_app, client_p):
            mutate_res = group_d_client.patch(
                f"/api/v1/intake/submissions/{sub.id}/answers",
                json={
                    "answers": [
                        {"question_id": str(questions[0].id), "response_value": "Altered concern after submit."}
                    ]
                },
            )
            assert mutate_res.status_code == 403, mutate_res.text
            assert "FINALIZED" in mutate_res.text or "locked" in mutate_res.text


# =============================================================================
# TIER 3: CROSS-FEATURE COMBINATIONS (PAIRWISE COMBINATORIAL)
# =============================================================================

class TestTier3CrossFeatureCombinations:
    """Tier 3: Pairwise interactions and cross-domain integrity."""

    def test_tier3_01_app01_relationship_creation_blocked_by_policy(
        self,
        group_d_app: FastAPI,
        group_d_client: TestClient,
        db_session: Session,
    ):
        """Pairwise 1: Intake submission or booking creation does NOT create an active relationship; direct creation is blocked (APP-01)."""
        _, client_p = create_user_record(db_session, "t3_app01_client")
        _, _, profile, service = setup_therapist_and_service(db_session)
        form, questions = setup_standard_intake_form(db_session)
        service_layer = IntakeService(db_session)

        # 1. Complete dynamic intake submission
        sub = service_layer.create_submission(client_p, form.id)
        service_layer.autosave_answers(
            sub.id,
            client_p,
            [
                IntakeAnswerDTO(question_id=questions[0].id, response_value="Stress"),
                IntakeAnswerDTO(question_id=questions[1].id, response_value="2"),
            ],
        )
        service_layer.finalize_submission(sub.id, client_p)

        # 2. Reserve a booking slot
        booking_service = BookingService(db_session)
        target_start = datetime.now(timezone.utc) + timedelta(days=2, hours=10)
        booking, _ = booking_service.reserve_slot(
            client_user_id=client_p.id,
            professional_profile_id=profile.id,
            service_id=service.id,
            start_time=target_start,
        )

        # 3. Assert NO relationship exists in the database
        rel = db_session.scalars(
            select(ClientProfessionalRelationship).where(
                ClientProfessionalRelationship.client_user_id == client_p.id,
                ClientProfessionalRelationship.professional_profile_id == profile.id,
            )
        ).first()
        assert rel is None, "APP-01 Violation: Intake and Booking must NOT auto-create a relationship!"

        # 4. Direct relationship creation attempt must return HTTP 403 Forbidden (APP-01)
        with auth_scope(group_d_app, client_p):
            res = group_d_client.post(
                "/api/v1/engagements/relationships",
                json={
                    "professional_profile_id": str(profile.id),
                    "client_intake_notes": "Seeking therapy.",
                },
            )
            assert res.status_code == 403
            body = res.json()
            assert body.get("code") == "RELATIONSHIP_CREATION_BLOCKED_APP01" or "APP-01" in str(body)

    def test_tier3_02_negotiation_counter_proposal_hold_allocation(
        self,
        group_d_app: FastAPI,
        group_d_client: TestClient,
        db_session: Session,
    ):
        """Pairwise 2: Booking request -> Professional counter-proposes -> Client accepts -> 15m hold secured."""
        _, client_p = create_user_record(db_session, "t3_neg_client")
        _, pro_p, profile, service = setup_therapist_and_service(db_session)
        service_layer = BookingService(db_session)

        # 1. Client submits booking request (no slot held yet)
        req_start = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(days=3, hours=9)
        booking = service_layer.create_booking_request(
            client_user_id=client_p.id,
            professional_profile_id=profile.id,
            service_id=service.id,
            requested_start_time=req_start,
        )
        assert booking.slot_reservation_id is None

        # 2. Professional counter-proposes alternative time
        alt_time = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(days=4, hours=14)
        with auth_scope(group_d_app, pro_p):
            cp_res = group_d_client.post(
                f"/api/v1/bookings/{booking.id}/counter-propose",
                json={
                    "proposed_start_time": alt_time.isoformat(),
                    "therapist_note": "Could we do Thursday afternoon?",
                },
            )
            assert cp_res.status_code == 200
            assert cp_res.json()["data"]["status"] == "counter_proposed"

        # 3. Client accepts counter-proposal -> 15m hold secured
        with auth_scope(group_d_app, client_p):
            acc_res = group_d_client.post(
                f"/api/v1/bookings/{booking.id}/counter/accept",
                json={"selected_start_time": alt_time.isoformat()},
            )
            assert acc_res.status_code == 200
            data = acc_res.json()["data"]
            assert data["status"] == "approved"
            assert data["slot_reservation_id"] is not None

            # Verify underlying reservation status is 'reserved'
            res_id = uuid.UUID(data["slot_reservation_id"])
            reservation = db_session.get(SlotReservation, res_id)
            assert reservation.status == "reserved"

    def test_tier3_03_simultaneous_booking_collision_raises_409(
        self,
        group_d_app: FastAPI,
        group_d_client: TestClient,
        db_session: Session,
    ):
        """Pairwise 3: Concurrent overlapping reservation attempts raise PostgreSQL GiST 23P01 -> 409 Conflict."""
        _, client_a = create_user_record(db_session, "t3_col_client_a")
        _, client_b = create_user_record(db_session, "t3_col_client_b")
        _, _, profile, service = setup_therapist_and_service(db_session)

        target_start = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(days=2, hours=14)

        # Client A successfully reserves slot
        with auth_scope(group_d_app, client_a):
            res_a = group_d_client.post(
                "/api/v1/bookings/reserve",
                json={
                    "professional_profile_id": str(profile.id),
                    "service_id": str(service.id),
                    "start_time": target_start.isoformat(),
                },
            )
            assert res_a.status_code == 201

        # Competing Client B attempts to reserve overlapping slot
        overlapping_start = target_start + timedelta(minutes=20)
        with auth_scope(group_d_app, client_b):
            res_b = group_d_client.post(
                "/api/v1/bookings/reserve",
                json={
                    "professional_profile_id": str(profile.id),
                    "service_id": str(service.id),
                    "start_time": overlapping_start.isoformat(),
                },
            )
            # GiST exclusion constraint mapped to 409 Conflict
            assert res_b.status_code == 409, res_b.text
            err = res_b.json()
            assert err.get("code") in ("SLOT_UNAVAILABLE_CONFLICT", "CONCURRENT_MODIFICATION_CONFLICT") or "reserved" in str(err).lower()

    def test_tier3_04_booking_cancellation_liberates_slot(
        self,
        group_d_app: FastAPI,
        group_d_client: TestClient,
        db_session: Session,
    ):
        """Pairwise 4: Booking cancellation releases GiST slot reservation, immediately liberating it for another client."""
        _, client_a = create_user_record(db_session, "t3_lib_client_a")
        _, client_b = create_user_record(db_session, "t3_lib_client_b")
        _, _, profile, service = setup_therapist_and_service(db_session)
        service_layer = BookingService(db_session)

        target_start = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(days=3, hours=16)

        # 1. Client A reserves and confirms
        booking_a, _ = service_layer.reserve_slot(
            client_user_id=client_a.id,
            professional_profile_id=profile.id,
            service_id=service.id,
            start_time=target_start,
        )
        service_layer.confirm_booking(booking_a.id, "PAY_LIB_A")

        # 2. Client B attempts to reserve same slot -> 409 Conflict
        with auth_scope(group_d_app, client_b):
            res_fail = group_d_client.post(
                "/api/v1/bookings/reserve",
                json={
                    "professional_profile_id": str(profile.id),
                    "service_id": str(service.id),
                    "start_time": target_start.isoformat(),
                },
            )
            assert res_fail.status_code == 409

        # 3. Client A cancels booking
        with auth_scope(group_d_app, client_a):
            cancel_res = group_d_client.post(
                f"/api/v1/bookings/{booking_a.id}/cancel",
                json={"cancellation_reason": "No longer needed due to work trip."},
            )
            assert cancel_res.status_code == 200

        # 4. Client B retries reservation -> now succeeds!
        with auth_scope(group_d_app, client_b):
            retry_res = group_d_client.post(
                "/api/v1/bookings/reserve",
                json={
                    "professional_profile_id": str(profile.id),
                    "service_id": str(service.id),
                    "start_time": target_start.isoformat(),
                },
            )
            assert retry_res.status_code == 201
            assert retry_res.json()["data"]["status"] == "reserved"


# =============================================================================
# TIER 4: REAL-WORLD SCENARIOS & FULL WORKFLOW WORKLOADS
# =============================================================================

class TestTier4RealWorldWorkloads:
    """Tier 4: End-to-end holistic real-world clinical consultation and negotiation workflows."""

    def test_tier4_01_end_to_end_onboarding_and_consultation_flow(
        self,
        group_d_app: FastAPI,
        group_d_client: TestClient,
        db_session: Session,
    ):
        """Real-World 1: Complete client journey: consent grant -> intake submission -> slot hold -> booking confirmation -> session provisioning -> non-EHR co-viewing."""
        # 1. Client setup & Practitioner profile
        _, client_p = create_user_record(db_session, "t4_onboard_client")
        _, pro_p, profile, service = setup_therapist_and_service(db_session, hourly_rate=Decimal("3500.00"))
        _, consent_v = setup_published_consents(db_session)
        form, questions = setup_standard_intake_form(db_session)

        # 2. Client grants mandatory informed consent
        with auth_scope(group_d_app, client_p):
            grant_res = group_d_client.post(
                "/api/v1/consents/records",
                json={"consent_version_id": str(consent_v.id)},
            )
            assert grant_res.status_code == 201

            # 3. Client creates, autosaves, and finalizes dynamic intake
            sub_res = group_d_client.post(
                "/api/v1/intake/submissions",
                json={"intake_form_id": str(form.id)},
            )
            assert sub_res.status_code == 201
            sub_id = sub_res.json()["data"]["id"]

            save_res = group_d_client.patch(
                f"/api/v1/intake/submissions/{sub_id}/answers",
                json={
                    "answers": [
                        {"question_id": str(questions[0].id), "response_value": "Experiencing workplace burnout."},
                        {"question_id": str(questions[1].id), "response_value": "4"},
                        {"question_id": str(questions[2].id), "response_value": "false"},
                    ]
                },
            )
            assert save_res.status_code == 200

            fin_res = group_d_client.post(f"/api/v1/intake/submissions/{sub_id}/submit")
            assert fin_res.status_code == 200

        # 4. Professional reviews finalized intake with logged access reason
        with auth_scope(group_d_app, pro_p):
            review_res = group_d_client.post(
                f"/api/v1/intake/submissions/{sub_id}/review",
                json={"review_notes": "Clinical presentation noted. Suitable for outpatient CBT."},
            )
            assert review_res.status_code == 200
            assert review_res.json()["data"]["reviewed_at"] is not None

        # 5. Client reserves a consultation slot (15m hold)
        target_start = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(days=2, hours=10)
        with auth_scope(group_d_app, client_p):
            res_hold = group_d_client.post(
                "/api/v1/bookings/reserve",
                json={
                    "professional_profile_id": str(profile.id),
                    "service_id": str(service.id),
                    "start_time": target_start.isoformat(),
                },
            )
            assert res_hold.status_code == 201
            booking_id = res_hold.json()["data"]["booking_id"]

        # 6. Unverified client confirm on paid booking must be rejected (402), then verified settlement confirms
        with auth_scope(group_d_app, client_p):
            unverified_res = group_d_client.post(
                f"/api/v1/bookings/{booking_id}/confirm",
                json={"payment_settlement_reference": "FORGED_REF_001"},
            )
            assert unverified_res.status_code == 402

            booking_row = db_session.get(Booking, uuid.UUID(booking_id))
            provider = db_session.execute(
                select(PaymentProvider).where(PaymentProvider.code == "mpesa_c2b")
            ).scalar_one_or_none()
            if not provider:
                provider = PaymentProvider(
                    code="mpesa_c2b", name="M-Pesa STK", provider_type="mobile_money", is_active=True
                )
                db_session.add(provider)
                db_session.flush()
            ob = FinancialObligation(
                debtor_user_id=client_p.id,
                obligation_type="session_payment",
                target_type="session",
                target_id=booking_row.id,
                amount_due=booking_row.price_snapshot,
                amount_paid=booking_row.price_snapshot,
                currency=booking_row.currency_snapshot,
                status="paid",
                due_date=datetime.now(timezone.utc) + timedelta(hours=1),
            )
            db_session.add(ob)
            pay = Payment(
                provider_id=provider.id,
                payer_user_id=client_p.id,
                payment_reference="MPESA_TRANS_ONBOARDING_99182",
                amount=booking_row.price_snapshot,
                currency=booking_row.currency_snapshot,
                payment_purpose="session_payment",
                status="completed",
            )
            db_session.add(pay)
            db_session.flush()
            db_session.add(
                PaymentAllocation(
                    payment_id=pay.id,
                    obligation_id=ob.id,
                    allocated_amount=booking_row.price_snapshot,
                    currency=booking_row.currency_snapshot,
                )
            )
            db_session.commit()

            confirm_res = group_d_client.post(
                f"/api/v1/bookings/{booking_id}/confirm",
                json={"payment_settlement_reference": "MPESA_TRANS_ONBOARDING_99182"},
            )
            assert confirm_res.status_code == 200
            b_detail = confirm_res.json()["data"]
            assert b_detail["status"] == "confirmed"
            assert b_detail["session_id"] is not None

        # 7. Post-session: Professional creates non-EHR administrative summary co-viewable by client
        repo = EngagementsRepository(db_session)
        rel = repo.create_relationship(client_p.id, profile.id, status="active")

        with auth_scope(group_d_app, pro_p):
            sum_res = group_d_client.post(
                f"/api/v1/engagements/relationships/{rel.id}/summaries",
                json={
                    "session_id": b_detail["session_id"],
                    "attendance_status": "attended",
                    "administrative_notes": "Session commenced on time. Operational objectives discussed.",
                    "action_items": ["Review time-management workbook", "Complete sleep diary"],
                    "recommended_next_interval_days": 7,
                },
            )
            assert sum_res.status_code == 201, sum_res.text

        # Client co-views the administrative summary
        with auth_scope(group_d_app, client_p):
            view_res = group_d_client.get(f"/api/v1/engagements/relationships/{rel.id}/summaries")
            assert view_res.status_code == 200
            summaries = view_res.json()["data"]
            assert len(summaries) >= 1
            assert "sleep diary" in summaries[0]["action_items"][1]

    def test_tier4_02_complex_negotiation_reschedule_attendance_lifecycle(
        self,
        group_d_app: FastAPI,
        group_d_client: TestClient,
        db_session: Session,
    ):
        """Real-World 2: Negotiation protocol -> Counter-proposal -> Client accept -> Confirmation -> Reschedule -> Attendance."""
        _, client_p = create_user_record(db_session, "t4_complex_client")
        _, pro_p, profile, service = setup_therapist_and_service(db_session)

        # 1. Client submits booking request
        initial_time = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(days=4, hours=9)
        with auth_scope(group_d_app, client_p):
            req_res = group_d_client.post(
                "/api/v1/bookings/request",
                json={
                    "professional_profile_id": str(profile.id),
                    "service_id": str(service.id),
                    "requested_start_time": initial_time.isoformat(),
                    "client_note": "Requesting 9 AM slot.",
                },
            )
            assert req_res.status_code == 201
            booking_id = req_res.json()["data"]["id"]

        # 2. Practitioner counter-proposes alternative afternoon slot
        counter_time = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(days=4, hours=14)
        with auth_scope(group_d_app, pro_p):
            cp_res = group_d_client.post(
                f"/api/v1/bookings/{booking_id}/counter-propose",
                json={
                    "proposed_start_time": counter_time.isoformat(),
                    "therapist_note": "I have a clinic staff meeting at 9 AM, but 2 PM is open.",
                },
            )
            assert cp_res.status_code == 200

        # 3. Client accepts counter-proposal
        with auth_scope(group_d_app, client_p):
            acc_res = group_d_client.post(
                f"/api/v1/bookings/{booking_id}/counter/accept",
                json={"selected_start_time": counter_time.isoformat()},
            )
            assert acc_res.status_code == 200
            assert acc_res.json()["data"]["status"] == "approved"

        # 4. Payment confirms booking (create verified settled PaymentAllocation first)
        with auth_scope(group_d_app, client_p):
            booking_row2 = db_session.get(Booking, uuid.UUID(booking_id))
            provider2 = db_session.execute(
                select(PaymentProvider).where(PaymentProvider.code == "mpesa_c2b")
            ).scalar_one_or_none()
            if not provider2:
                provider2 = PaymentProvider(
                    code="mpesa_c2b", name="M-Pesa STK", provider_type="mobile_money", is_active=True
                )
                db_session.add(provider2)
                db_session.flush()
            ob2 = FinancialObligation(
                debtor_user_id=client_p.id,
                obligation_type="session_payment",
                target_type="session",
                target_id=booking_row2.id,
                amount_due=booking_row2.price_snapshot,
                amount_paid=booking_row2.price_snapshot,
                currency=booking_row2.currency_snapshot,
                status="paid",
                due_date=datetime.now(timezone.utc) + timedelta(hours=1),
            )
            db_session.add(ob2)
            pay2 = Payment(
                provider_id=provider2.id,
                payer_user_id=client_p.id,
                payment_reference="MPESA_SETTLE_COMPLEX_8831",
                amount=booking_row2.price_snapshot,
                currency=booking_row2.currency_snapshot,
                payment_purpose="session_payment",
                status="completed",
            )
            db_session.add(pay2)
            db_session.flush()
            db_session.add(
                PaymentAllocation(
                    payment_id=pay2.id,
                    obligation_id=ob2.id,
                    allocated_amount=booking_row2.price_snapshot,
                    currency=booking_row2.currency_snapshot,
                )
            )
            db_session.commit()

            conf_res = group_d_client.post(
                f"/api/v1/bookings/{booking_id}/confirm",
                json={"payment_settlement_reference": "MPESA_SETTLE_COMPLEX_8831"},
            )
            assert conf_res.status_code == 200
            assert conf_res.json()["data"]["status"] == "confirmed"

        # 5. Client reschedules appointment to Friday (well before 24h cutoff)
        friday_time = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(days=5, hours=14)
        with auth_scope(group_d_app, client_p):
            resched_res = group_d_client.post(
                f"/api/v1/bookings/{booking_id}/reschedule",
                json={
                    "new_start_time": friday_time.isoformat(),
                    "reschedule_reason": "Rescheduling to Friday afternoon to accommodate work.",
                },
            )
            assert resched_res.status_code == 200
            assert resched_res.json()["data"]["status"] == "confirmed"

        # 6. Session completed: Practitioner records attendance
        with auth_scope(group_d_app, pro_p):
            attend_res = group_d_client.post(
                f"/api/v1/bookings/{booking_id}/attendance",
                json={
                    "attendance_status": "attended",
                    "attendance_notes": "Client attended consultation on time. Thorough engagement.",
                },
            )
            assert attend_res.status_code == 200
            assert attend_res.json()["data"]["status"] == "completed"
