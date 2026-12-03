"""Wave 2 Batch B Test Suite: Centralized Subscription Eligibility & Access Control.

Covers every required scenario from PH-WAVE2-MULTIAGENT-IMPL-001 (Agent 1 / R2):
- Active + unexpired -> eligible across all therapist commercial endpoints & services
- Active + expired (current_period_end <= now) -> ineligible (SUBSCRIPTION_EXPIRED)
- Pending -> ineligible (SUBSCRIPTION_REQUIRED)
- Cancelled -> ineligible (SUBSCRIPTION_REQUIRED)
- Past due -> ineligible (SUBSCRIPTION_REQUIRED)
- Future-dated active (current_period_start > now) -> ineligible
- No subscription -> ineligible
- Invalid subscription state / expired historical + newer pending -> ineligible
- Multiple subscriptions -> deterministic selection (never crashes with MultipleResultsFound)
- Endpoints & direct service calls covered:
  - publish_profile
  - search_public_professionals & get_public_professional_detail (directory visibility)
  - create_service & update_service (while soft-deactivation still allowed)
  - create_programme & publish_programme & handle_moderation_action reinstatement
  - list_public_programmes, get_public_programme_detail, get_public_preview_lesson
  - enroll_in_free_programme & initiate_paid_programme_checkout
  - list_published_services_for_profile, update_availability_rules, calculate_available_slots
  - reserve_slot, create_booking_request, accept_booking_request, counter_propose_booking,
    accept_counter_proposal, confirm_booking, reschedule_booking
  - cross-therapist service ID mismatch guard
  - moderation reinstate_professional_practice guard
"""

from __future__ import annotations

import secrets
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, delete, event, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.core.contracts.auth import AuthenticatedPrincipal
from backend.app.core.contracts.storage import (
    PresignedDownloadRequest,
    PresignedDownloadResponse,
    PresignedUploadRequest,
    PresignedUploadResponse,
    StorageProviderProtocol,
)
from backend.app.core.exceptions import (
    DomainException,
    NotFoundError,
    PermissionDeniedError,
    ResourceNotFoundError,
    ValidationError,
)
from backend.app.core.security import hash_password, hash_token
from backend.app.modules.administration.moderation_service import ModerationService
from backend.app.modules.administration.schemas import (
    ModerationActionCreateRequest,
    ModerationCaseCreateRequest,
    ProgrammeReinstatementRequest,
)
from backend.app.modules.bookings.schemas import AvailabilityRulesDTO, WeeklyScheduleBlockDTO
from backend.app.modules.bookings.service import _AVAILABILITY_RULES_STORE, BookingService
from backend.app.modules.marketplace.author_service import MarketplaceAuthorService
from backend.app.modules.marketplace.enrolment_service import MarketplaceEnrolmentService
from backend.app.modules.marketplace.progress_service import LearningProgressService
from backend.app.modules.marketplace.schemas import (
    LessonCreateRequest,
    ModerationStatusEventPayload,
    ModuleCreateRequest,
    ProgrammeCreateRequest,
    ProgrammeUpdateRequest,
)
from backend.app.modules.professionals.eligibility import (
    SUBSCRIPTION_EXPIRED_CODE,
    SUBSCRIPTION_REQUIRED_CODE,
    get_eligible_subscription,
    has_valid_authorization,
    is_subscription_eligible,
    require_active_therapist_subscription,
    require_eligible_therapist,
)
from backend.app.modules.professionals.service import ProfessionalServiceManager
from psychhub_db.core.base import Base
import psychhub_db.models  # noqa: F401
from psychhub_db.models.administration import ModerationAction, ModerationCase
from psychhub_db.models.bookings import Booking, SessionModel, SlotReservation
from psychhub_db.models.identity import AuthSession, Role, User, UserRole
from psychhub_db.models.learning import LessonProgress, ModuleProgress, ProgrammeProgress
from psychhub_db.models.marketplace import (
    Enrolment,
    Lesson,
    Module,
    Programme,
    PublicationHistory,
)
from psychhub_db.models.payments import (
    FinancialObligation,
    ProfessionalSubscription,
    SubscriptionPlan,
)
from psychhub_db.models.professionals import (
    ProfessionalAuthorization,
    ProfessionalProfile,
    ProfessionalService,
)


@pytest.fixture
def db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine)
    session = SessionLocal()

    session.add(
        SubscriptionPlan(
            id=uuid.uuid4(),
            plan_code="therapist_annual_kes",
            name="Annual Therapist Subscription",
            billing_interval="annual",
            price=Decimal("2000.00"),
            currency="KES",
            is_active=True,
        )
    )
    session.commit()
    yield session
    session.close()


def _make_user(db: Session, email: str | None = None, status: str = "active") -> User:
    u = User(
        id=uuid.uuid4(),
        email=email or f"u_{uuid.uuid4().hex[:8]}@psychhub.ke",
        password_hash="mock_hash",
        account_status=status,
        email_verified=True,
    )
    db.add(u)
    db.flush()
    return u


def _make_therapist(
    db: Session,
    *,
    is_published: bool = True,
    auth_status: str = "authorized",
    sub_status: str | None = "active",
    start_offset_days: int = -1,
    end_offset_days: int = 364,
    with_service: bool = True,
):
    now = datetime.now(timezone.utc)
    user = _make_user(db)
    profile = ProfessionalProfile(
        id=uuid.uuid4(),
        user_id=user.id,
        professional_title=f"Dr. Specialist {uuid.uuid4().hex[:6]}",
        headline="CBT Specialist",
        bio="Licensed mental wellness professional.",
        default_hourly_rate=Decimal("3000.00"),
        currency="KES",
        is_published=is_published,
    )
    db.add(profile)
    db.flush()

    auth = ProfessionalAuthorization(
        id=uuid.uuid4(),
        professional_profile_id=profile.id,
        authorization_status=auth_status,
        authorized_by_user_id=user.id,
        authorized_at=now - timedelta(days=10),
        expires_at=now + timedelta(days=365),
    )
    db.add(auth)
    db.flush()

    service = None
    if with_service:
        service = ProfessionalService(
            id=uuid.uuid4(),
            professional_profile_id=profile.id,
            title="Consultation 50m",
            description="Individual therapy session.",
            service_type="individual_therapy",
            duration_minutes=50,
            price=Decimal("3000.00"),
            currency="KES",
            is_active=True,
        )
        db.add(service)
        db.flush()

    sub = None
    if sub_status is not None:
        plan = db.execute(
            select(SubscriptionPlan).where(SubscriptionPlan.plan_code == "therapist_annual_kes")
        ).scalar_one()
        sub = ProfessionalSubscription(
            id=uuid.uuid4(),
            professional_profile_id=profile.id,
            plan_id=plan.id,
            status=sub_status,
            current_period_start=now + timedelta(days=start_offset_days),
            current_period_end=now + timedelta(days=end_offset_days),
            cancel_at_period_end=False,
        )
        db.add(sub)
        db.flush()

    principal = AuthenticatedPrincipal(
        id=user.id,
        email=user.email,
        roles=["professional"],
        permissions=set(),
    )
    db.commit()
    return user, profile, service, sub, principal


class TestCentralizedEligibilityMatrix:
    """Tests all subscription eligibility states and boundary semantics."""

    def test_active_unexpired_is_eligible(self, db: Session):
        _, profile, _, sub, _ = _make_therapist(db, sub_status="active", start_offset_days=-1, end_offset_days=364)
        assert is_subscription_eligible(sub) is True
        found = require_active_therapist_subscription(db, profile.id)
        assert found.id == sub.id

    @pytest.mark.parametrize(
        "sub_status,start_days,end_days,expected_code",
        [
            (None, 0, 0, SUBSCRIPTION_REQUIRED_CODE),
            ("pending", -1, 364, SUBSCRIPTION_REQUIRED_CODE),
            ("cancelled", -1, 364, SUBSCRIPTION_REQUIRED_CODE),
            ("past_due", -1, 364, SUBSCRIPTION_REQUIRED_CODE),
            ("expired", -366, -1, SUBSCRIPTION_EXPIRED_CODE),
            ("active", -365, 0, SUBSCRIPTION_EXPIRED_CODE),     # Boundary end == now -> ineligible
            ("active", -365, -1, SUBSCRIPTION_EXPIRED_CODE),    # Active status but expired date -> ineligible
            ("active", 1, 366, SUBSCRIPTION_REQUIRED_CODE),     # Future-dated active -> ineligible
        ],
    )
    def test_ineligible_states_blocked(self, db: Session, sub_status, start_days, end_days, expected_code):
        _, profile, _, sub, _ = _make_therapist(
            db, sub_status=sub_status, start_offset_days=start_days, end_offset_days=end_days
        )
        assert is_subscription_eligible(sub) is False
        with pytest.raises(DomainException) as exc:
            require_active_therapist_subscription(db, profile.id)
        assert exc.value.status_code == 403
        assert exc.value.code == expected_code

    def test_multiple_subscriptions_deterministic_selection(self, db: Session):
        """Expired historical row + current active row must succeed without MultipleResultsFound."""
        now = datetime.now(timezone.utc)
        _, profile, _, active_sub, _ = _make_therapist(db, sub_status="active", start_offset_days=-1, end_offset_days=364)
        plan = db.execute(select(SubscriptionPlan)).scalar_one()
        # Add historical expired + pending rows
        db.add(
            ProfessionalSubscription(
                id=uuid.uuid4(),
                professional_profile_id=profile.id,
                plan_id=plan.id,
                status="expired",
                current_period_start=now - timedelta(days=730),
                current_period_end=now - timedelta(days=365),
            )
        )
        db.add(
            ProfessionalSubscription(
                id=uuid.uuid4(),
                professional_profile_id=profile.id,
                plan_id=plan.id,
                status="pending",
                current_period_start=now,
                current_period_end=now + timedelta(days=365),
            )
        )
        db.commit()

        found = require_active_therapist_subscription(db, profile.id)
        assert found.id == active_sub.id

    def test_boundary_start_equals_now_eligible_and_end_equals_now_expired(self, db: Session):
        fixed_now = datetime(2026, 6, 1, 12, 0, 0, tzinfo=timezone.utc)
        _, profile, _, sub, _ = _make_therapist(db, sub_status="active", start_offset_days=-1, end_offset_days=364)

        # start == now -> eligible
        sub.current_period_start = fixed_now
        sub.current_period_end = fixed_now + timedelta(days=365)
        db.flush()
        assert is_subscription_eligible(sub, now=fixed_now) is True
        assert require_active_therapist_subscription(db, profile.id, now=fixed_now).id == sub.id

        # end == now -> ineligible (SUBSCRIPTION_EXPIRED)
        sub.current_period_start = fixed_now - timedelta(days=365)
        sub.current_period_end = fixed_now
        db.flush()
        assert is_subscription_eligible(sub, now=fixed_now) is False
        with pytest.raises(DomainException) as exc:
            require_active_therapist_subscription(db, profile.id, now=fixed_now)
        assert exc.value.code == SUBSCRIPTION_EXPIRED_CODE

    def test_cancel_at_period_end_and_invalid_states_and_none_dates(self, db: Session):
        fixed_now = datetime(2026, 6, 1, 12, 0, 0, tzinfo=timezone.utc)
        _, profile, _, sub, _ = _make_therapist(db, sub_status="active", start_offset_days=-1, end_offset_days=364)

        # Active with cancel_at_period_end=True remains eligible until period_end
        sub.cancel_at_period_end = True
        db.flush()
        assert is_subscription_eligible(sub) is True
        assert require_active_therapist_subscription(db, profile.id).id == sub.id

        # Once status transitions to cancelled, immediately ineligible
        sub.status = "cancelled"
        db.flush()
        assert is_subscription_eligible(sub) is False
        with pytest.raises(DomainException) as exc_can:
            require_active_therapist_subscription(db, profile.id)
        assert exc_can.value.code == SUBSCRIPTION_REQUIRED_CODE

        # Unsaved / invalid state & None dates must fail closed (even with past `now`)
        invalid_sub = ProfessionalSubscription(
            professional_profile_id=profile.id,
            plan_id=sub.plan_id,
            status="invalid_state",
            current_period_start=fixed_now - timedelta(days=10),
            current_period_end=fixed_now + timedelta(days=10),
        )
        assert is_subscription_eligible(invalid_sub, now=fixed_now) is False

        none_dates_sub = ProfessionalSubscription(
            professional_profile_id=profile.id,
            plan_id=sub.plan_id,
            status="active",
            current_period_start=None,
            current_period_end=None,
        )
        assert is_subscription_eligible(none_dates_sub, now=datetime(2020, 1, 1, tzinfo=timezone.utc)) is False

    def test_multiple_historical_rows_deterministic_selection_and_naive_datetimes(self, db: Session):
        now_aware = datetime.now(timezone.utc)
        now_naive = now_aware.replace(tzinfo=None)
        _, profile, _, active_sub, _ = _make_therapist(
            db, sub_status="active", start_offset_days=-1, end_offset_days=364
        )
        # Multiple expired / cancelled / pending historical rows alongside active row
        for idx, st in enumerate(("expired", "expired", "cancelled", "pending")):
            db.add(
                ProfessionalSubscription(
                    id=uuid.uuid4(),
                    professional_profile_id=profile.id,
                    plan_id=active_sub.plan_id,
                    status=st,
                    current_period_start=now_naive - timedelta(days=400 + idx * 10),
                    current_period_end=now_naive - timedelta(days=50 + idx * 10),
                    cancel_at_period_end=False,
                )
            )
        db.flush()

        # Must deterministically pick active_sub without MultipleResultsFound, even with naive `now`
        assert is_subscription_eligible(active_sub, now=now_naive) is True
        found = get_eligible_subscription(db, profile.id, now=now_naive)
        assert found is not None and found.id == active_sub.id
        found_req = require_active_therapist_subscription(db, profile.id, now=now_naive)
        assert found_req.id == active_sub.id

        # require_eligible_therapist accepts optional `now`
        _, _, sub_checked = require_eligible_therapist(db, professional_profile_id=profile.id, now=now_naive)
        assert sub_checked.id == active_sub.id


class TestTherapistProfileDirectoryAndServicesGating:
    """Verifies profile publishing, directory visibility, service creation/update, and moderation."""

    def test_publish_profile_blocked_when_pending_or_expired(self, db: Session):
        u_pend, _, _, _, _ = _make_therapist(db, is_published=False, sub_status="pending")
        with pytest.raises(DomainException) as exc1:
            ProfessionalServiceManager.publish_profile(db, u_pend.id)
        assert exc1.value.status_code == 403
        assert exc1.value.code == SUBSCRIPTION_REQUIRED_CODE

        u_exp, _, _, _, _ = _make_therapist(db, is_published=False, sub_status="active", start_offset_days=-400, end_offset_days=-5)
        with pytest.raises(DomainException) as exc2:
            ProfessionalServiceManager.publish_profile(db, u_exp.id)
        assert exc2.value.status_code == 403
        assert exc2.value.code == SUBSCRIPTION_EXPIRED_CODE

    def test_directory_hides_ineligible_profiles_even_if_is_published_true(self, db: Session):
        _, prof_active, _, _, _ = _make_therapist(db, is_published=True, sub_status="active")
        _, prof_expired, _, _, _ = _make_therapist(db, is_published=True, sub_status="active", start_offset_days=-370, end_offset_days=-2)
        _, prof_cancelled, _, _, _ = _make_therapist(db, is_published=True, sub_status="cancelled")
        _, prof_none, _, _, _ = _make_therapist(db, is_published=True, sub_status=None)

        items, total = ProfessionalServiceManager.search_public_professionals(db)
        returned_ids = {item["id"] for item in items}
        assert prof_active.id in returned_ids
        assert prof_expired.id not in returned_ids
        assert prof_cancelled.id not in returned_ids
        assert prof_none.id not in returned_ids
        assert total == 1

        # Detail endpoint must also raise 404 for ineligible profiles
        with pytest.raises(ResourceNotFoundError):
            ProfessionalServiceManager.get_public_professional_detail(db, str(prof_expired.id))
        with pytest.raises(ResourceNotFoundError):
            ProfessionalServiceManager.get_public_professional_detail(db, str(prof_cancelled.id))

    def test_service_creation_and_update_blocked_without_subscription_but_deactivation_allowed(self, db: Session):
        u_none, _, _, _, _ = _make_therapist(db, sub_status=None, with_service=False)
        with pytest.raises(DomainException) as exc:
            ProfessionalServiceManager.create_service(
                db, u_none.id, "CBT", "CBT desc", "individual_therapy", 50, Decimal("3000.00")
            )
        assert exc.value.code == SUBSCRIPTION_REQUIRED_CODE

        # Existing service owned by therapist whose subscription later expires:
        u_exp, _, svc_exp, _, _ = _make_therapist(db, sub_status="expired", start_offset_days=-370, end_offset_days=-5)
        with pytest.raises(DomainException):
            ProfessionalServiceManager.update_service(db, svc_exp.id, u_exp.id, price=Decimal("4000.00"))
        # Pure soft-deactivation remains permitted
        deactivated = ProfessionalServiceManager.deactivate_service(db, svc_exp.id, u_exp.id)
        assert deactivated.is_active is False

    def test_moderation_reinstatement_cannot_bypass_subscription(self, db: Session):
        admin_u = _make_user(db)
        _, prof_exp, _, _, _ = _make_therapist(
            db, is_published=False, auth_status="suspended", sub_status="expired", start_offset_days=-370, end_offset_days=-5
        )
        mod = ModerationService()
        prof, auth = mod.reinstate_professional_practice(db, prof_exp.id, admin_u.id, "Cleared after review")
        assert auth.authorization_status == "authorized"
        assert prof.is_published is False  # Subscription missing/expired -> stays unpublished!

    def test_publish_profile_blocked_for_inactive_user_and_partial_match_no_shadowing(self, db: Session):
        # 1. Inactive User blocked in direct publish_profile call
        u_susp, _, _, _, _ = _make_therapist(db, is_published=False, sub_status="active")
        u_susp.account_status = "suspended"
        db.flush()
        with pytest.raises(DomainException) as exc_acc:
            ProfessionalServiceManager.publish_profile(db, u_susp.id)
        assert exc_acc.value.status_code == 403
        assert exc_acc.value.code == "ACCOUNT_NOT_ACTIVE"

        # 2. Partial match shadowing regression: older eligible profile vs newer ineligible profile
        _, prof_old, _, _, _ = _make_therapist(db, is_published=True, sub_status="active")
        prof_old.professional_title = "Dr. ShadowMarker Specialist"
        prof_old.created_at = datetime.now(timezone.utc) - timedelta(days=10)

        _, prof_new, _, _, _ = _make_therapist(db, is_published=False, sub_status="cancelled")
        prof_new.professional_title = "Dr. ShadowMarker Specialist Newer"
        prof_new.created_at = datetime.now(timezone.utc)
        db.flush()

        detail = ProfessionalServiceManager.get_public_professional_detail(db, "ShadowMarker")
        assert detail["id"] == prof_old.id

    def test_moderation_reinstate_programme_and_profile_guards_with_naive_auth(self, db: Session):
        admin_u = _make_user(db)
        mod = ModerationService()
        admin_principal = AuthenticatedPrincipal(
            id=admin_u.id, email=admin_u.email, roles=["platform_admin"], permissions=set()
        )

        # 1. Suspended programme whose creator lacks active subscription -> reinstate_programme blocked
        _, prof_nosub, _, _, _ = _make_therapist(db, sub_status="pending")
        prog = Programme(
            id=uuid.uuid4(),
            creator_profile_id=prof_nosub.id,
            slug=f"mod-prog-{uuid.uuid4().hex[:6]}",
            title="Suspended Course",
            summary="Summary",
            description="Description",
            pricing_type="free",
            price=Decimal("0.00"),
            currency="KES",
            publication_status="suspended",
        )
        db.add(prog)
        db.flush()

        with pytest.raises(DomainException) as exc_rein:
            mod.reinstate_programme(
                db, prog.id, ProgrammeReinstatementRequest(reason="Reinstatement request"), admin_principal
            )
        assert exc_rein.value.status_code == 403
        assert exc_rein.value.code == SUBSCRIPTION_REQUIRED_CODE
        assert prog.publication_status == "suspended"

        # 2. execute_action(approve) on suspended programme blocked when creator auth expired
        _, prof_exp_auth, _, _, _ = _make_therapist(db, sub_status="active")
        auth_row = db.execute(
            select(ProfessionalAuthorization).where(
                ProfessionalAuthorization.professional_profile_id == prof_exp_auth.id
            )
        ).scalar_one()
        auth_row.expires_at = (datetime.now(timezone.utc) - timedelta(days=1)).replace(tzinfo=None)
        prog2 = Programme(
            id=uuid.uuid4(),
            creator_profile_id=prof_exp_auth.id,
            slug=f"mod-prog2-{uuid.uuid4().hex[:6]}",
            title="Suspended Course 2",
            summary="Summary",
            description="Description",
            pricing_type="free",
            price=Decimal("0.00"),
            currency="KES",
            publication_status="suspended",
        )
        db.add(prog2)
        db.flush()
        case_dto = mod.create_case(
            db,
            ModerationCaseCreateRequest(
                content_type="programme", content_id=prog2.id, reason="Reviewing suspended course"
            ),
        )
        with pytest.raises(DomainException) as exc_app:
            mod.execute_action(
                db,
                case_dto.id,
                ModerationActionCreateRequest(action_type="approve", reason="Approve attempt"),
                admin_principal,
            )
        assert exc_app.value.status_code == 403
        assert exc_app.value.code == "AUTHORIZATION_REQUIRED"

        # 3. reinstate_professional_practice with active sub + naive expired auth -> no TypeError, is_published=False
        prof_rein, _ = mod.reinstate_professional_practice(
            db, prof_exp_auth.id, admin_u.id, "Cleared after review"
        )
        assert prof_rein.is_published is False

        # 4. reinstate_professional_practice with active sub + valid auth + 0 active services -> is_published=False
        _, prof_nosvc, _, _, _ = _make_therapist(
            db, is_published=False, auth_status="suspended", sub_status="active", with_service=False
        )
        prof_nosvc_res, auth_nosvc = mod.reinstate_professional_practice(
            db, prof_nosvc.id, admin_u.id, "Cleared but no services"
        )
        assert auth_nosvc.authorization_status == "authorized"
        assert prof_nosvc_res.is_published is False


class TestBookingsAndMarketplaceGating:
    """Verifies bookings, availability, and marketplace routes/services enforce subscription eligibility."""

    def test_bookings_and_availability_enforce_subscription_and_service_ownership(self, db: Session):
        client_u = _make_user(db)
        _, prof_active, svc_active, _, p_active = _make_therapist(db, sub_status="active")
        _, prof_cancelled, svc_cancelled, _, p_cancelled = _make_therapist(db, sub_status="cancelled")
        b_svc = BookingService(db)
        future_t = datetime.now(timezone.utc) + timedelta(days=2)

        # Cancelled therapist blocked across all booking endpoints/services
        with pytest.raises(DomainException) as exc_list:
            b_svc.list_published_services_for_profile(prof_cancelled.id)
        assert exc_list.value.code == SUBSCRIPTION_REQUIRED_CODE

        with pytest.raises(DomainException):
            b_svc.update_availability_rules(
                prof_cancelled.id,
                AvailabilityRulesDTO(
                    professional_profile_id=prof_cancelled.id,
                    weekly_working_hours=[WeeklyScheduleBlockDTO(day_of_week=0, start_time="09:00", end_time="17:00")],
                ),
            )

        with pytest.raises(DomainException):
            b_svc.calculate_available_slots(prof_cancelled.id, svc_cancelled.id, date_start := future_t.date(), date_start)

        with pytest.raises(DomainException):
            b_svc.reserve_slot(client_u.id, prof_cancelled.id, svc_cancelled.id, future_t)

        with pytest.raises(DomainException):
            b_svc.create_booking_request(client_u.id, prof_cancelled.id, svc_cancelled.id, future_t)

        # Cross-therapist service ID mismatch blocked
        with pytest.raises(NotFoundError):
            b_svc.reserve_slot(client_u.id, prof_active.id, svc_cancelled.id, future_t)

        # Valid booking request created while active, then therapist subscription expires -> accept_booking_request blocked
        req = b_svc.create_booking_request(client_u.id, prof_active.id, svc_active.id, future_t)
        active_sub = db.execute(
            select(ProfessionalSubscription).where(ProfessionalSubscription.professional_profile_id == prof_active.id)
        ).scalar_one()
        active_sub.status = "cancelled"
        db.commit()

        with pytest.raises(DomainException) as exc_acc:
            b_svc.accept_booking_request(req.id, p_active.id)
        assert exc_acc.value.code == SUBSCRIPTION_REQUIRED_CODE

    def test_marketplace_authoring_discovery_and_checkout_enforce_subscription(self, db: Session):
        learner_u = _make_user(db)
        learner_principal = AuthenticatedPrincipal(id=learner_u.id, email=learner_u.email, roles=["learner"], permissions=set())

        _, prof_pending, _, _, p_pending = _make_therapist(db, sub_status="pending")
        with pytest.raises(DomainException) as exc_auth:
            MarketplaceAuthorService.create_programme(
                db,
                p_pending,
                ProgrammeCreateRequest(
                    title="Stress Mastery",
                    summary="Structured CBT programme.",
                    description="Detailed evidence-based curriculum.",
                    pricing_type="paid",
                    price=Decimal("4500.00"),
                    currency="KES",
                ),
            )
        assert exc_auth.value.code == SUBSCRIPTION_REQUIRED_CODE

        # Active creator creates & publishes programme, then subscription expires -> delisted & checkout blocked
        _, prof_active, _, active_sub, p_active = _make_therapist(db, sub_status="active")
        prog = Programme(
            id=uuid.uuid4(),
            creator_profile_id=prof_active.id,
            slug=f"prog-{uuid.uuid4().hex[:6]}",
            title="Resilience Track",
            summary="Summary text",
            description="Description text",
            pricing_type="free",
            price=Decimal("0.00"),
            currency="KES",
            publication_status="published",
            published_at=datetime.now(timezone.utc),
        )
        db.add(prog)
        db.commit()

        items, _ = MarketplaceEnrolmentService.list_public_programmes(db)
        assert any(i.id == prog.id for i in items)

        # Expire subscription
        active_sub.current_period_end = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.commit()

        items_after, _ = MarketplaceEnrolmentService.list_public_programmes(db)
        assert all(i.id != prog.id for i in items_after)

        with pytest.raises(ResourceNotFoundError):
            MarketplaceEnrolmentService.get_public_programme_detail(db, prog.slug)

        with pytest.raises(DomainException) as exc_enr:
            MarketplaceEnrolmentService.enroll_in_free_programme(db, learner_principal, prog.slug)
        assert exc_enr.value.code == SUBSCRIPTION_EXPIRED_CODE

        # Moderation reinstate also blocked when creator lacks active subscription
        prog.publication_status = "suspended"
        db.commit()
        with pytest.raises(DomainException) as exc_mod:
            MarketplaceAuthorService.handle_moderation_action(
                db,
                ModerationStatusEventPayload(
                    programme_id=prog.id,
                    action="reinstate",
                    reason="Review complete",
                    actor_user_id=learner_u.id,
                ),
            )
        assert exc_mod.value.code == SUBSCRIPTION_EXPIRED_CODE or exc_mod.value.code == SUBSCRIPTION_REQUIRED_CODE

    def test_bookings_remaining_methods_and_service_mismatches_and_unpublished_guards(self, db: Session):
        client_u = _make_user(db)
        u_active, prof_active, svc_active, sub_active, p_active = _make_therapist(
            db, is_published=True, sub_status="active"
        )
        _, prof_other, svc_other, _, _ = _make_therapist(db, is_published=True, sub_status="active")
        b_svc = BookingService(db)
        future_t = datetime.now(timezone.utc) + timedelta(days=3)

        # 1. Cross-therapist service_id mismatch on calculate_available_slots & create_booking_request
        with pytest.raises(NotFoundError):
            b_svc.calculate_available_slots(prof_active.id, svc_other.id, future_t.date(), future_t.date())
        with pytest.raises(NotFoundError):
            b_svc.create_booking_request(client_u.id, prof_active.id, svc_other.id, future_t)

        # 2. Inactive service rejected on slots, reserve, request
        svc_other.is_active = False
        db.flush()
        with pytest.raises(NotFoundError):
            b_svc.calculate_available_slots(prof_other.id, svc_other.id, future_t.date(), future_t.date())
        with pytest.raises(NotFoundError):
            b_svc.reserve_slot(client_u.id, prof_other.id, svc_other.id, future_t)
        with pytest.raises(NotFoundError):
            b_svc.create_booking_request(client_u.id, prof_other.id, svc_other.id, future_t)

        # 3. Unpublished profile with active sub: blocked on public discovery/reserve/request, allowed on rules & create_service
        _, prof_unpub, svc_unpub, _, _ = _make_therapist(db, is_published=False, sub_status="active")
        for fn in (
            lambda: b_svc.list_published_services_for_profile(prof_unpub.id),
            lambda: b_svc.calculate_available_slots(prof_unpub.id, svc_unpub.id, future_t.date(), future_t.date()),
            lambda: b_svc.reserve_slot(client_u.id, prof_unpub.id, svc_unpub.id, future_t),
            lambda: b_svc.create_booking_request(client_u.id, prof_unpub.id, svc_unpub.id, future_t),
        ):
            with pytest.raises(DomainException) as exc_pub:
                fn()
            assert exc_pub.value.code == "PROFILE_NOT_PUBLISHED"

        rules = b_svc.update_availability_rules(
            prof_unpub.id,
            AvailabilityRulesDTO(
                professional_profile_id=prof_unpub.id,
                weekly_working_hours=[WeeklyScheduleBlockDTO(day_of_week=0, start_time="09:00", end_time="17:00")],
            ),
        )
        assert rules.professional_profile_id == prof_unpub.id

        # 4. update_availability_rules DTO ID mismatch -> ValidationError
        with pytest.raises(ValidationError):
            b_svc.update_availability_rules(
                prof_active.id,
                AvailabilityRulesDTO(
                    professional_profile_id=prof_other.id,
                    weekly_working_hours=[WeeklyScheduleBlockDTO(day_of_week=0, start_time="09:00", end_time="17:00")],
                ),
            )

        # 5. counter_propose_booking, accept_counter_proposal, confirm_booking, reschedule_booking blocked when ineligible
        req1 = b_svc.create_booking_request(client_u.id, prof_active.id, svc_active.id, future_t)
        sub_active.status = "cancelled"
        db.flush()
        with pytest.raises(DomainException) as exc_cp:
            b_svc.counter_propose_booking(req1.id, u_active.id, future_t + timedelta(hours=2))
        assert exc_cp.value.code == SUBSCRIPTION_REQUIRED_CODE

        # Re-activate for counter-propose, then expire before accept_counter_proposal
        sub_active.status = "active"
        db.flush()
        b_svc.counter_propose_booking(req1.id, u_active.id, future_t + timedelta(hours=2))
        sub_active.current_period_end = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.flush()
        with pytest.raises(DomainException) as exc_acp:
            b_svc.accept_counter_proposal(req1.id, client_u.id)
        assert exc_acp.value.code == SUBSCRIPTION_EXPIRED_CODE

        # Re-activate for accept_counter_proposal, then cancel before confirm_booking
        sub_active.current_period_end = datetime.now(timezone.utc) + timedelta(days=300)
        db.flush()
        b_svc.accept_counter_proposal(req1.id, client_u.id)
        sub_active.status = "cancelled"
        db.flush()
        with pytest.raises(DomainException) as exc_conf:
            b_svc.confirm_booking(req1.id, "PAY-REF-TEST")
        assert exc_conf.value.code == SUBSCRIPTION_REQUIRED_CODE

        # Re-activate to confirm, then expire before reschedule_booking
        sub_active.status = "active"
        db.flush()
        b_svc.confirm_booking(req1.id, "PAY-REF-TEST")
        sub_active.current_period_end = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.flush()
        with pytest.raises(DomainException) as exc_resch:
            b_svc.reschedule_booking(req1.id, client_u.id, future_t + timedelta(days=2), "Schedule change")
        assert exc_resch.value.code == SUBSCRIPTION_EXPIRED_CODE

    def test_marketplace_naive_auth_inactive_account_preview_checkout_and_learner_continuity(self, db: Session):
        learner_u = _make_user(db)
        learner_principal = AuthenticatedPrincipal(
            id=learner_u.id, email=learner_u.email, roles=["learner"], permissions=set()
        )

        # 1. Expired naive auth in MarketplaceAuthorService raises 403 PermissionDeniedError (never TypeError)
        _, prof_naive, _, _, p_naive = _make_therapist(db, sub_status="active")
        auth_row = db.execute(
            select(ProfessionalAuthorization).where(
                ProfessionalAuthorization.professional_profile_id == prof_naive.id
            )
        ).scalar_one()
        auth_row.expires_at = (datetime.now(timezone.utc) - timedelta(days=2)).replace(tzinfo=None)
        db.flush()
        with pytest.raises(PermissionDeniedError):
            MarketplaceAuthorService.require_authorized_professional_profile(db, p_naive)

        # 2. Inactive User.account_status raises 403 ACCOUNT_NOT_ACTIVE
        u_inact, _, _, _, p_inact = _make_therapist(db, sub_status="active")
        u_inact.account_status = "suspended"
        db.flush()
        with pytest.raises(DomainException) as exc_inact:
            MarketplaceAuthorService.require_authorized_professional_profile(db, p_inact)
        assert exc_inact.value.code == "ACCOUNT_NOT_ACTIVE"

        # 3. Create & publish paid + free programmes with preview lesson while eligible, then expire sub
        _, prof_act, _, sub_act, p_act = _make_therapist(db, sub_status="active")
        paid_prog = MarketplaceAuthorService.create_programme(
            db,
            p_act,
            ProgrammeCreateRequest(
                title="Paid Resilience Course",
                summary="Comprehensive structured clinical resilience programme summary.",
                description="Detailed curriculum description for paid resilience course.",
                pricing_type="paid",
                price=Decimal("3500.00"),
                currency="KES",
            ),
        )
        mod = MarketplaceAuthorService.create_module(
            db, p_act, paid_prog.id, ModuleCreateRequest(title="Module 1", description="Desc")
        )
        preview_les = MarketplaceAuthorService.create_lesson(
            db,
            p_act,
            paid_prog.id,
            mod.id,
            LessonCreateRequest(
                title="Preview Lesson",
                content_type="text",
                body_content="Free preview content",
                is_preview=True,
                is_published=True,
            ),
        )
        MarketplaceAuthorService.publish_programme(db, p_act, paid_prog.id)

        free_prog = MarketplaceAuthorService.create_programme(
            db,
            p_act,
            ProgrammeCreateRequest(
                title="Free Foundation Course",
                summary="Comprehensive structured clinical foundation programme summary.",
                description="Detailed curriculum description for free foundation course.",
                pricing_type="free",
                price=Decimal("0.00"),
                currency="KES",
            ),
        )
        free_mod = MarketplaceAuthorService.create_module(
            db, p_act, free_prog.id, ModuleCreateRequest(title="Free Mod", description="Desc")
        )
        MarketplaceAuthorService.create_lesson(
            db,
            p_act,
            free_prog.id,
            free_mod.id,
            LessonCreateRequest(
                title="Lesson 1",
                content_type="text",
                body_content="Enrolled learner content",
                is_preview=False,
                is_published=True,
            ),
        )
        MarketplaceAuthorService.publish_programme(db, p_act, free_prog.id)
        MarketplaceEnrolmentService.enroll_in_free_programme(db, learner_principal, free_prog.slug)

        # Now expire creator subscription
        sub_act.current_period_end = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.commit()

        # Authoring update / get_owned_programme / publish blocked
        with pytest.raises(DomainException) as exc_upd:
            MarketplaceAuthorService.update_programme(
                db, p_act, paid_prog.id, ProgrammeUpdateRequest(title="New Title")
            )
        assert exc_upd.value.code == SUBSCRIPTION_EXPIRED_CODE

        # Public preview & paid checkout blocked
        import asyncio
        class _DummyStorage:
            async def generate_presigned_download(self, req: PresignedDownloadRequest):
                return PresignedDownloadResponse(download_url="https://example.test/dl", expires_in_seconds=900)
        with pytest.raises(ResourceNotFoundError):
            asyncio.run(
                MarketplaceEnrolmentService.get_public_preview_lesson(
                    db, _DummyStorage(), paid_prog.slug, preview_les.slug
                )
            )
        with pytest.raises(DomainException) as exc_chk:
            MarketplaceEnrolmentService.initiate_paid_programme_checkout(db, learner_principal, paid_prog.slug)
        assert exc_chk.value.code == SUBSCRIPTION_EXPIRED_CODE

        # Enrolled learner retains continuity!
        syllabus = LearningProgressService.get_learner_programme_syllabus(
            db, learner_principal, free_prog.slug
        )
        assert syllabus.programme_slug == free_prog.slug


class TestBatchBHttpRoutesAndConcurrency:
    """FastAPI TestClient route-level tests & PostgreSQL concurrency serialization tests."""

    @staticmethod
    def _create_pg_user_session(
        db: Session,
        *,
        roles: list[str],
        account_status: str = "active",
    ) -> tuple[User, dict[str, str]]:
        user = User(
            id=uuid.uuid4(),
            email=f"http_{uuid.uuid4().hex[:8]}@psychhub.ke",
            password_hash=hash_password("ValidPass!2026"),
            account_status=account_status,
            email_verified=True,
        )
        db.add(user)
        db.flush()
        for rname in roles:
            role = db.execute(select(Role).where(Role.name == rname)).scalar_one_or_none()
            if not role:
                role = Role(name=rname, description=f"Test {rname}", is_system_role=True)
                db.add(role)
                db.flush()
            db.add(UserRole(user_id=user.id, role_id=role.id))
        raw_token = f"tok_{secrets.token_urlsafe(24)}"
        now = datetime.now(timezone.utc)
        db.add(
            AuthSession(
                user_id=user.id,
                session_token_hash=hash_token(raw_token),
                ip_address="127.0.0.1",
                user_agent="pytest-batch-b",
                expires_at=now + timedelta(hours=24),
                is_revoked=False,
            )
        )
        db.flush()
        return user, {"Authorization": f"Bearer {raw_token}"}

    @staticmethod
    def _create_pg_therapist(
        db: Session,
        *,
        is_published: bool = True,
        auth_status: str = "authorized",
        sub_status: str | None = "active",
        sub_end_days: int = 364,
        with_service: bool = True,
        price: Decimal = Decimal("3000.00"),
    ):
        now = datetime.now(timezone.utc)
        user, headers = TestBatchBHttpRoutesAndConcurrency._create_pg_user_session(
            db, roles=["professional", "client"]
        )
        profile = ProfessionalProfile(
            id=uuid.uuid4(),
            user_id=user.id,
            professional_title=f"Dr. Route {uuid.uuid4().hex[:6]}",
            headline="CBT Specialist",
            bio="Licensed therapist.",
            default_hourly_rate=price,
            currency="KES",
            is_published=is_published,
        )
        db.add(profile)
        db.flush()
        auth = ProfessionalAuthorization(
            id=uuid.uuid4(),
            professional_profile_id=profile.id,
            authorization_status=auth_status,
            authorized_by_user_id=user.id,
            authorized_at=now - timedelta(days=5),
            expires_at=now + timedelta(days=365),
        )
        db.add(auth)
        svc = None
        if with_service:
            svc = ProfessionalService(
                id=uuid.uuid4(),
                professional_profile_id=profile.id,
                title="Session 50m",
                description="50m therapy session.",
                service_type="individual_therapy",
                duration_minutes=50,
                price=price,
                currency="KES",
                is_active=True,
            )
            db.add(svc)
        sub = None
        if sub_status is not None:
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
            sub = ProfessionalSubscription(
                id=uuid.uuid4(),
                professional_profile_id=profile.id,
                plan_id=plan.id,
                status=sub_status,
                current_period_start=now - timedelta(days=10),
                current_period_end=now + timedelta(days=sub_end_days),
                cancel_at_period_end=False,
            )
            db.add(sub)
        db.flush()
        return user, headers, profile, auth, svc, sub

    def test_professionals_http_routes_eligibility_and_payload_hardening(
        self, client: TestClient, db_session: Session
    ):
        # 1. Pending verification user blocked on PUT /me/profile
        _, pend_headers = self._create_pg_user_session(
            db_session, roles=["client"], account_status="pending_verification"
        )
        res_pend = client.put(
            "/api/v1/professionals/me/profile",
            headers=pend_headers,
            json={"headline": "Blocked"},
        )
        assert res_pend.status_code == 403
        pend_body = res_pend.json()
        assert (pend_body.get("code") or pend_body.get("detail", {}).get("code")) == "ACCOUNT_NOT_ACTIVE"

        # 2. Extra protected fields rejected with 422 on PUT /me/profile
        u_nosub, nosub_headers, prof_nosub, _, _, _ = self._create_pg_therapist(
            db_session, is_published=False, sub_status=None, with_service=False
        )
        res_extra = client.put(
            "/api/v1/professionals/me/profile",
            headers=nosub_headers,
            json={"is_published": True},
        )
        assert res_extra.status_code == 422

        # 3. Unsubscribed therapist blocked on POST /me/services (403 SUBSCRIPTION_REQUIRED)
        res_svc = client.post(
            "/api/v1/professionals/me/services",
            headers=nosub_headers,
            json={
                "title": "CBT",
                "description": "Clinical CBT session",
                "service_type": "individual_therapy",
                "duration_minutes": 50,
                "price": "3000.00",
                "currency": "KES",
            },
        )
        assert res_svc.status_code == 403
        assert res_svc.json()["code"] == SUBSCRIPTION_REQUIRED_CODE

        # 4. Eligible therapist creates service, publishes, and partial-match title route does not shadow
        _, act_headers, prof_act, _, svc_act, sub_act = self._create_pg_therapist(
            db_session, is_published=False, sub_status="active", with_service=True
        )
        prof_act.professional_title = "Dr. HttpShadowMarker Alpha"
        prof_act.created_at = datetime.now(timezone.utc) - timedelta(days=5)
        prof_nosub.professional_title = "Dr. HttpShadowMarker Alpha Newer"
        prof_nosub.created_at = datetime.now(timezone.utc)
        db_session.flush()

        res_pub = client.post("/api/v1/professionals/me/profile/publish", headers=act_headers)
        assert res_pub.status_code == 200
        assert res_pub.json()["is_published"] is True

        res_det = client.get("/api/v1/public/professionals/HttpShadowMarker")
        assert res_det.status_code == 200
        assert res_det.json()["id"] == str(prof_act.id)

        # Expire subscription -> PUT /me/services/{id} blocked, DELETE /me/services/{id} allowed, public detail 404
        sub_act.status = "expired"
        sub_act.current_period_end = datetime.now(timezone.utc) - timedelta(days=1)
        db_session.flush()

        res_upd_svc = client.put(
            f"/api/v1/professionals/me/services/{svc_act.id}",
            headers=act_headers,
            json={"price": "4000.00"},
        )
        assert res_upd_svc.status_code == 403
        assert res_upd_svc.json()["code"] == SUBSCRIPTION_EXPIRED_CODE

        res_del_svc = client.delete(f"/api/v1/professionals/me/services/{svc_act.id}", headers=act_headers)
        assert res_del_svc.status_code == 200
        assert res_del_svc.json()["is_active"] is False

        assert client.get(f"/api/v1/public/professionals/{prof_act.id}").status_code == 404

    def test_marketplace_http_routes_roles_eligibility_and_continuity(
        self, client: TestClient, db_session: Session
    ):
        _, client_headers = self._create_pg_user_session(db_session, roles=["client"])
        _, prof_headers, prof, _, _, sub = self._create_pg_therapist(db_session, sub_status="active")

        # 1. Plain client role rejected on authoring endpoint & alias
        for ep in ("/api/v1/author/programmes", "/api/v1/programmes"):
            r = client.post(
                ep,
                headers=client_headers,
                json={
                    "title": "Blocked Client Programme",
                    "pricing_type": "free",
                    "price": "0.00",
                    "currency": "KES",
                },
            )
            assert r.status_code == 403

        # 2. Eligible therapist authors & publishes free + paid programmes
        free_res = client.post(
            "/api/v1/author/programmes",
            headers=prof_headers,
            json={
                "title": "HTTP Free Track",
                "summary": "Comprehensive structured clinical free track summary.",
                "description": "Detailed description for HTTP free track.",
                "pricing_type": "free",
                "price": "0.00",
                "currency": "KES",
            },
        )
        assert free_res.status_code == 201
        free_id = free_res.json()["id"]
        free_slug = free_res.json()["slug"]
        m_res = client.post(
            f"/api/v1/author/programmes/{free_id}/modules",
            headers=prof_headers,
            json={"title": "M1", "description": "D1"},
        )
        assert m_res.status_code == 201
        l_res = client.post(
            f"/api/v1/author/programmes/{free_id}/modules/{m_res.json()['id']}/lessons",
            headers=prof_headers,
            json={
                "title": "L1",
                "content_type": "text",
                "body_content": "Body",
                "is_preview": True,
                "is_published": True,
            },
        )
        assert l_res.status_code == 201
        preview_slug = l_res.json()["slug"]
        assert client.post(f"/api/v1/author/programmes/{free_id}/publish", headers=prof_headers).status_code == 200

        paid_res = client.post(
            "/api/v1/author/programmes",
            headers=prof_headers,
            json={
                "title": "HTTP Paid Track",
                "summary": "Comprehensive structured clinical paid track summary.",
                "description": "Detailed description for HTTP paid track.",
                "pricing_type": "paid",
                "price": "2500.00",
                "currency": "KES",
            },
        )
        assert paid_res.status_code == 201
        paid_id = paid_res.json()["id"]
        paid_slug = paid_res.json()["slug"]
        pm_res = client.post(
            f"/api/v1/author/programmes/{paid_id}/modules",
            headers=prof_headers,
            json={"title": "M1", "description": "D1"},
        )
        client.post(
            f"/api/v1/author/programmes/{paid_id}/modules/{pm_res.json()['id']}/lessons",
            headers=prof_headers,
            json={
                "title": "L1",
                "content_type": "text",
                "body_content": "Body",
                "is_preview": True,
                "is_published": True,
            },
        )
        assert client.post(f"/api/v1/author/programmes/{paid_id}/publish", headers=prof_headers).status_code == 200

        # Learner enrolls in free programme while creator is eligible
        enr_res = client.post(f"/api/v1/programmes/{free_slug}/enroll", headers=client_headers)
        assert enr_res.status_code in (200, 201)

        # Expire creator subscription
        sub.status = "expired"
        sub.current_period_end = datetime.now(timezone.utc) - timedelta(days=1)
        db_session.flush()

        # Public listing/detail/preview/checkout/authoring blocked, learner syllabus preserved
        list_res = client.get("/api/v1/programmes", params={"query": "HTTP Paid Track"})
        assert list_res.status_code == 200
        assert all(item["slug"] != paid_slug for item in list_res.json()["items"])
        assert client.get(f"/api/v1/programmes/{paid_slug}").status_code == 404
        assert (
            client.get(f"/api/v1/programmes/{free_slug}/lessons/{preview_slug}/preview").status_code
            == 404
        )
        chk_res = client.post(f"/api/v1/programmes/{paid_slug}/checkout", headers=client_headers)
        assert chk_res.status_code == 403
        assert chk_res.json()["code"] == SUBSCRIPTION_EXPIRED_CODE
        upd_res = client.put(
            f"/api/v1/author/programmes/{paid_id}",
            headers=prof_headers,
            json={"title": "Blocked Update"},
        )
        assert upd_res.status_code == 403
        assert client.get(f"/api/v1/learner/programmes/{free_slug}", headers=client_headers).status_code == 200

    def test_bookings_and_availability_http_routes_eligibility(
        self, client: TestClient, db_session: Session
    ):
        _, client_headers = self._create_pg_user_session(db_session, roles=["client"])
        _, prof_headers, prof, _, svc, sub = self._create_pg_therapist(
            db_session, is_published=True, sub_status="active", price=Decimal("0.00")
        )
        _, other_prof_headers, other_prof, _, _, _ = self._create_pg_therapist(
            db_session, is_published=True, sub_status="active"
        )
        future_t = (datetime.now(timezone.utc) + timedelta(days=4)).replace(
            hour=10, minute=0, second=0, microsecond=0
        )

        try:
            # 1. GET /rules rejects non-owner client (403) and does not pollute store for nonexistent profile
            nonexistent_id = uuid.uuid4()
            assert (
                client.get(
                    f"/api/v1/availability/professionals/{prof.id}/rules", headers=client_headers
                ).status_code
                == 403
            )
            assert (
                client.get(
                    f"/api/v1/availability/professionals/{nonexistent_id}/rules", headers=prof_headers
                ).status_code
                == 403
            )
            assert nonexistent_id not in _AVAILABILITY_RULES_STORE

            # Eligible owner GET /rules & PUT /rules
            assert (
                client.get(
                    f"/api/v1/availability/professionals/{prof.id}/rules", headers=prof_headers
                ).status_code
                == 200
            )
            assert (
                client.put(
                    f"/api/v1/availability/professionals/{prof.id}/rules",
                    headers=prof_headers,
                    json={
                        "professional_profile_id": str(other_prof.id),
                        "weekly_working_hours": [{"day_of_week": 0, "start_time": "09:00", "end_time": "17:00"}],
                    },
                ).status_code
                == 422
            )

            # Create booking request while eligible -> then test post-request routes with expired sub
            req_res = client.post(
                "/api/v1/bookings/request",
                headers=client_headers,
                json={
                    "professional_profile_id": str(prof.id),
                    "service_id": str(svc.id),
                    "requested_start_time": future_t.isoformat(),
                },
            )
            assert req_res.status_code == 201, req_res.text
            booking_id = req_res.json()["data"]["id"]

            # Expire subscription -> services, rules, slots, reserve, request, accept, counter-propose all 403
            sub.status = "cancelled"
            db_session.flush()
            assert (
                client.get(f"/api/v1/availability/professionals/{prof.id}/services").status_code == 403
            )
            assert (
                client.get(
                    f"/api/v1/availability/professionals/{prof.id}/rules", headers=prof_headers
                ).status_code
                == 403
            )
            assert (
                client.get(
                    f"/api/v1/availability/professionals/{prof.id}/slots",
                    params={
                        "service_id": str(svc.id),
                        "start_date": future_t.date().isoformat(),
                        "end_date": future_t.date().isoformat(),
                    },
                ).status_code
                == 403
            )
            assert (
                client.post(
                    "/api/v1/bookings/reserve",
                    headers=client_headers,
                    json={
                        "professional_profile_id": str(prof.id),
                        "service_id": str(svc.id),
                        "start_time": future_t.isoformat(),
                    },
                ).status_code
                == 403
            )
            assert (
                client.post(
                    "/api/v1/bookings/request",
                    headers=client_headers,
                    json={
                        "professional_profile_id": str(prof.id),
                        "service_id": str(svc.id),
                        "requested_start_time": (future_t + timedelta(hours=2)).isoformat(),
                    },
                ).status_code
                == 403
            )
            assert (
                client.post(f"/api/v1/bookings/{booking_id}/accept", headers=prof_headers).status_code
                == 403
            )
            assert (
                client.post(
                    f"/api/v1/bookings/{booking_id}/counter-propose",
                    headers=prof_headers,
                    json={"proposed_start_time": (future_t + timedelta(hours=3)).isoformat()},
                ).status_code
                == 403
            )

            # Re-activate for counter-propose, cancel before counter/accept
            sub.status = "active"
            db_session.flush()
            assert (
                client.post(
                    f"/api/v1/bookings/{booking_id}/counter-propose",
                    headers=prof_headers,
                    json={"proposed_start_time": (future_t + timedelta(hours=3)).isoformat()},
                ).status_code
                == 200
            )
            sub.status = "cancelled"
            db_session.flush()
            assert (
                client.post(
                    f"/api/v1/bookings/{booking_id}/counter/accept", headers=client_headers
                ).status_code
                == 403
            )

            # Re-activate for counter/accept, cancel before confirm (pro-bono KES 0.00 passes payment check -> hits eligibility 403)
            sub.status = "active"
            db_session.flush()
            assert (
                client.post(
                    f"/api/v1/bookings/{booking_id}/counter/accept", headers=client_headers
                ).status_code
                == 200
            )
            sub.status = "cancelled"
            db_session.flush()
            assert (
                client.post(
                    f"/api/v1/bookings/{booking_id}/confirm",
                    headers=client_headers,
                    json={"payment_settlement_reference": "PRO_BONO_TEST"},
                ).status_code
                == 403
            )

            # Re-activate for confirm, cancel before reschedule
            sub.status = "active"
            db_session.flush()
            assert (
                client.post(
                    f"/api/v1/bookings/{booking_id}/confirm",
                    headers=client_headers,
                    json={"payment_settlement_reference": "PRO_BONO_TEST"},
                ).status_code
                == 200
            )
            sub.status = "cancelled"
            db_session.flush()
            assert (
                client.post(
                    f"/api/v1/bookings/{booking_id}/reschedule",
                    headers=client_headers,
                    json={
                        "new_start_time": (future_t + timedelta(days=2)).isoformat(),
                        "reschedule_reason": "Testing reschedule eligibility gate",
                    },
                ).status_code
                == 403
            )
        finally:
            _AVAILABILITY_RULES_STORE.pop(prof.id, None)
            _AVAILABILITY_RULES_STORE.pop(other_prof.id, None)

    def test_moderation_http_routes_reinstatement_guards(
        self, client: TestClient, db_session: Session
    ):
        _, admin_headers = self._create_pg_user_session(
            db_session, roles=["platform_admin", "compliance_officer", "content_moderator"]
        )
        _, _, prof_nosub, auth_nosub, _, _ = self._create_pg_therapist(
            db_session, is_published=False, auth_status="authorized", sub_status="pending", with_service=True
        )
        _, _, prof_susp_auth, _, _, _ = self._create_pg_therapist(
            db_session, is_published=False, auth_status="suspended", sub_status="pending", with_service=True
        )
        _, _, prof_nosvc, auth_nosvc, _, _ = self._create_pg_therapist(
            db_session, is_published=False, auth_status="suspended", sub_status="active", with_service=False
        )
        prog = Programme(
            id=uuid.uuid4(),
            creator_profile_id=prof_nosub.id,
            slug=f"http-mod-prog-{uuid.uuid4().hex[:6]}",
            title="Suspended HTTP Course",
            summary="Comprehensive suspended course summary.",
            description="Detailed description for suspended HTTP course.",
            pricing_type="free",
            price=Decimal("0.00"),
            currency="KES",
            publication_status="suspended",
        )
        db_session.add(prog)
        db_session.flush()

        # 1. Programme reinstate route blocked 403 when creator lacks active subscription
        r_prog = client.post(
            f"/api/v1/administration/moderation/programmes/{prog.id}/reinstate",
            headers=admin_headers,
            json={"reason": "Attempted bypass via reinstate endpoint"},
        )
        assert r_prog.status_code == 403
        assert r_prog.json()["code"] == SUBSCRIPTION_REQUIRED_CODE

        # 2. Practice reinstate route keeps is_published=False and returns accurate message when missing sub or 0 services
        r_prof1 = client.post(
            f"/api/v1/administration/professionals/{prof_susp_auth.id}/reinstate",
            headers=admin_headers,
            json={"reason": "Compliance cleared"},
        )
        assert r_prof1.status_code == 200
        d1 = r_prof1.json()["data"]
        assert d1["is_published"] is False
        assert d1["authorization_status"] == "authorized"
        assert "remains unpublished" in d1["message"].lower()

        r_prof2 = client.post(
            f"/api/v1/administration/professionals/{prof_nosvc.id}/reinstate",
            headers=admin_headers,
            json={"reason": "Compliance cleared without services"},
        )
        assert r_prof2.status_code == 200
        d2 = r_prof2.json()["data"]
        assert d2["is_published"] is False
        assert "remains unpublished" in d2["message"].lower()

        # 3. Moderation case action approve on suspended programme blocked 403 when creator lacks active subscription
        mod_case = ModerationCase(
            id=uuid.uuid4(),
            case_reference=f"MOD-HTTP-{uuid.uuid4().hex[:6].upper()}",
            content_type="programme",
            content_id=prog.id,
            reason="HTTP case approve eligibility check",
            status="under_review",
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        db_session.add(mod_case)
        db_session.flush()
        r_act = client.post(
            f"/api/v1/administration/moderation/cases/{mod_case.id}/actions",
            headers=admin_headers,
            json={"action_type": "approve", "reason": "Attempt approve without subscription"},
        )
        assert r_act.status_code == 403
        assert r_act.json()["code"] == SUBSCRIPTION_REQUIRED_CODE

    def test_concurrent_reserve_slot_vs_subscription_cancellation_postgresql(
        self, test_engine: Engine
    ):
        """Verifies PostgreSQL FOR SHARE / FOR UPDATE serialization blocks mid-flight eligibility bypass."""
        if test_engine.dialect.name != "postgresql":
            pytest.skip("PostgreSQL row-level locking test requires PostgreSQL test_engine")

        now = datetime.now(timezone.utc)
        setup_sess = Session(bind=test_engine)
        created_ids: dict[str, uuid.UUID] = {}
        try:
            therapist_u = User(
                id=uuid.uuid4(),
                email=f"conc_pro_{uuid.uuid4().hex[:8]}@psychhub.ke",
                password_hash="x",
                account_status="active",
                email_verified=True,
            )
            client_u = User(
                id=uuid.uuid4(),
                email=f"conc_cli_{uuid.uuid4().hex[:8]}@psychhub.ke",
                password_hash="x",
                account_status="active",
                email_verified=True,
            )
            setup_sess.add_all([therapist_u, client_u])
            setup_sess.flush()

            prof = ProfessionalProfile(
                id=uuid.uuid4(),
                user_id=therapist_u.id,
                professional_title="Dr. Concurrent Test",
                headline="Headline",
                bio="Bio",
                default_hourly_rate=Decimal("3000.00"),
                currency="KES",
                is_published=True,
            )
            setup_sess.add(prof)
            setup_sess.flush()

            auth = ProfessionalAuthorization(
                id=uuid.uuid4(),
                professional_profile_id=prof.id,
                authorization_status="authorized",
                authorized_by_user_id=therapist_u.id,
                authorized_at=now - timedelta(days=1),
                expires_at=now + timedelta(days=365),
            )
            svc = ProfessionalService(
                id=uuid.uuid4(),
                professional_profile_id=prof.id,
                title="Concurrent Session",
                description="50m session",
                service_type="individual_therapy",
                duration_minutes=50,
                price=Decimal("3000.00"),
                currency="KES",
                is_active=True,
            )
            plan = setup_sess.execute(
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
                setup_sess.add(plan)
                setup_sess.flush()
            sub = ProfessionalSubscription(
                id=uuid.uuid4(),
                professional_profile_id=prof.id,
                plan_id=plan.id,
                status="active",
                current_period_start=now - timedelta(days=1),
                current_period_end=now + timedelta(days=364),
                cancel_at_period_end=False,
            )
            setup_sess.add_all([auth, svc, sub])
            setup_sess.commit()

            created_ids = {
                "therapist_u": therapist_u.id,
                "client_u": client_u.id,
                "prof": prof.id,
                "auth": auth.id,
                "svc": svc.id,
                "sub": sub.id,
            }

            lock_acquired = threading.Event()
            results: dict[str, object] = {}

            def _cancel_worker():
                s1 = Session(bind=test_engine)
                try:
                    locked_sub = s1.execute(
                        select(ProfessionalSubscription)
                        .where(ProfessionalSubscription.id == created_ids["sub"])
                        .with_for_update()
                    ).scalar_one()
                    lock_acquired.set()
                    time.sleep(0.15)
                    locked_sub.status = "cancelled"
                    s1.commit()
                    results["cancel_ok"] = True
                finally:
                    s1.close()

            def _reserve_worker():
                lock_acquired.wait(timeout=5)
                s2 = Session(bind=test_engine)
                try:
                    BookingService(s2).reserve_slot(
                        created_ids["client_u"],
                        created_ids["prof"],
                        created_ids["svc"],
                        now + timedelta(days=5),
                    )
                    s2.commit()
                    results["reserve_outcome"] = "succeeded"
                except DomainException as exc:
                    s2.rollback()
                    results["reserve_outcome"] = exc.code
                finally:
                    s2.close()

            t1 = threading.Thread(target=_cancel_worker)
            t2 = threading.Thread(target=_reserve_worker)
            t1.start()
            t2.start()
            t1.join(timeout=10)
            t2.join(timeout=10)

            assert results.get("cancel_ok") is True
            assert results.get("reserve_outcome") == SUBSCRIPTION_REQUIRED_CODE
        finally:
            setup_sess.close()
            if created_ids:
                clean_sess = Session(bind=test_engine)
                try:
                    clean_sess.execute(
                        delete(Booking).where(Booking.professional_profile_id == created_ids["prof"])
                    )
                    clean_sess.execute(
                        delete(SlotReservation).where(
                            SlotReservation.professional_profile_id == created_ids["prof"]
                        )
                    )
                    clean_sess.execute(
                        delete(ProfessionalSubscription).where(
                            ProfessionalSubscription.id == created_ids["sub"]
                        )
                    )
                    clean_sess.execute(
                        delete(ProfessionalService).where(
                            ProfessionalService.id == created_ids["svc"]
                        )
                    )
                    clean_sess.execute(
                        delete(ProfessionalAuthorization).where(
                            ProfessionalAuthorization.id == created_ids["auth"]
                        )
                    )
                    clean_sess.execute(
                        delete(ProfessionalProfile).where(
                            ProfessionalProfile.id == created_ids["prof"]
                        )
                    )
                    clean_sess.execute(
                        delete(User).where(
                            User.id.in_([created_ids["therapist_u"], created_ids["client_u"]])
                        )
                    )
                    clean_sess.commit()
                finally:
                    clean_sess.close()
