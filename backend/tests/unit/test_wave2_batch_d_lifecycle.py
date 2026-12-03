"""Wave 2 Batch D Test Suite: Subscription Lifecycle Engine.

Reference: PH-WAVE2-MULTIAGENT-IMPL-001 (Agent 3 / R4)
Verifies:
1. Approved subscription plan:
   - Single plan `therapist_annual_kes` at KES 2,000.00 / 365 days.
   - Rejection of unknown / monthly / deprecated plan codes.
2. Non-shortening renewal:
   - Renewing an active subscription with 100 days remaining extends end date to existing_end + 365 days (total 465 days).
   - Renewing an expired subscription sets period start to now and period end to now + 365 days.
3. Deterministic query & MultipleResultsFound prevention:
   - Coexistence of historical expired, cancelled, and active rows never crashes.
   - Deterministic retrieval of the latest unexpired active row.
4. Cancellation mechanics:
   - Cancel immediately sets status="cancelled" and cancelled_at.
   - Cancel at period end sets cancel_at_period_end=True while preserving active status until period end.
5. Boundary expiry enforcement:
   - current_period_end <= now is strictly expired / non-eligible.
6. Immutable audit logging:
   - subscription_events logs every transition: created_pending, activated, renewed, cancelled, expired.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.api.dependencies.auth import get_current_principal, require_active_principal
from backend.app.api.dependencies.database import get_db
from backend.app.core.auth.dependencies import AuthenticatedPrincipal
from backend.app.core.exceptions import (
    AuthorizationError,
    ConflictError,
    DomainException,
    NotFoundError,
    ValidationError,
)
from backend.app.main import create_app
from backend.app.modules.finance.schemas import (
    SubscriptionActivateRequest,
    SubscriptionCancelRequest,
    SubscriptionCheckoutRequest,
)
from backend.app.modules.finance.service import FinanceService
from backend.app.modules.finance.subscription_service import SubscriptionLifecycleService
from backend.app.modules.payments.enums import ObligationStatus, RefundStatus, SubscriptionStatus
from backend.app.modules.payments.schemas import (
    MpesaCallbackMetadata,
    MpesaCallbackMetadataItem,
    MpesaCallbackPayload,
    MpesaStkCallback,
    MpesaStkCallbackBody,
    ObligationCreateRequest,
    PaymentInitiateRequest,
)
from backend.app.modules.payments.service import PaymentService
from backend.app.modules.professionals.eligibility import (
    ANNUAL_SUBSCRIPTION_DAYS,
    ANNUAL_SUBSCRIPTION_PLAN_CODE,
    get_eligible_subscription,
    is_subscription_eligible,
    to_utc,
)
from psychhub_db.core.base import Base
import psychhub_db.models  # noqa: F401
from psychhub_db.models.audit import AuditEvent
from psychhub_db.models.identity import User
from psychhub_db.models.payments import (
    FinancialObligation,
    Payment,
    PaymentAllocation,
    PaymentProvider,
    ProfessionalSubscription,
    Refund,
    SubscriptionEvent,
    SubscriptionPlan,
)
from psychhub_db.models.professionals import (
    ProfessionalAuthorization,
    ProfessionalProfile,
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

    # Seed approved annual plan
    plan = SubscriptionPlan(
        id=uuid.uuid4(),
        plan_code="therapist_annual_kes",
        name="Annual Therapist Subscription",
        billing_interval="annual",
        price=Decimal("2000.00"),
        currency="KES",
        is_active=True,
    )
    provider = PaymentProvider(
        id=uuid.uuid4(),
        code="mpesa_c2b",
        name="M-Pesa STK Push",
        is_active=True,
    )
    session.add_all([plan, provider])
    session.commit()

    yield session
    session.close()


@pytest.fixture
def therapist(db: Session):
    user_id = uuid.uuid4()
    prof_id = uuid.uuid4()
    user = User(
        id=user_id,
        email="therapist_d@example.com",
        password_hash="hashed",
        account_status="active",
    )
    db.add(user)
    db.flush()

    prof = ProfessionalProfile(
        id=prof_id,
        user_id=user_id,
        professional_title="Dr. Dan D",
        headline="CBT Specialist",
        bio="Specialist",
        consultation_duration_minutes=60,
        default_hourly_rate=Decimal("3000.00"),
        currency="KES",
        is_published=False,
    )
    auth = ProfessionalAuthorization(
        id=uuid.uuid4(),
        professional_profile_id=prof_id,
        authorized_by_user_id=user_id,
        authorization_status="authorized",
        expires_at=datetime.now(timezone.utc) + timedelta(days=180),
    )
    db.add(prof)
    db.flush()
    db.add(auth)
    db.flush()
    db.commit()

    principal = AuthenticatedPrincipal(
        id=user_id,
        email="therapist_d@example.com",
        roles=["professional"],
        account_status="active",
    )
    return principal, prof


class TestPlanResolution:
    def test_single_approved_plan_available(self, db: Session):
        service = SubscriptionLifecycleService()
        plans = service.list_active_plans(db)
        assert len(plans) == 1
        assert plans[0].plan_code == "therapist_annual_kes"
        assert plans[0].price == Decimal("2000.00")
        assert plans[0].billing_interval == "annual"

    def test_unknown_plan_rejected(self, db: Session, therapist):
        principal, prof = therapist
        service = FinanceService()
        with pytest.raises(Exception):
            service.initiate_subscription_checkout(
                db, principal, SubscriptionCheckoutRequest(plan_code="monthly_tier")
            )


class TestNonShorteningRenewal:
    def test_renewal_extends_unexpired_period_by_365_days(self, db: Session, therapist):
        principal, prof = therapist
        service = SubscriptionLifecycleService()
        now = datetime.now(timezone.utc)

        # Existing active subscription with 100 days remaining
        plan = service.resolve_active_plan(db, "therapist_annual_kes")
        existing_start = now - timedelta(days=265)
        existing_end = now + timedelta(days=100)

        # Create dummy allocation for initial active sub
        ob1 = FinancialObligation(
            debtor_user_id=principal.id,
            obligation_type="subscription_payment",
            target_type="subscription",
            target_id=prof.id,
            amount_due=Decimal("2000.00"),
            amount_paid=Decimal("2000.00"),
            currency="KES",
            status="paid",
            due_date=now,
        )
        pay1 = Payment(
            payment_reference="PAY-D-001",
            provider_id=db.scalars(select(PaymentProvider)).first().id,
            payer_user_id=principal.id,
            amount=Decimal("2000.00"),
            currency="KES",
            status="completed",
        )
        db.add_all([ob1, pay1])
        db.flush()
        alloc1 = PaymentAllocation(
            payment_id=pay1.id,
            obligation_id=ob1.id,
            allocated_amount=Decimal("2000.00"),
            currency="KES",
        )
        db.add(alloc1)
        db.flush()

        sub = ProfessionalSubscription(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            plan_id=plan.id,
            payment_allocation_id=alloc1.id,
            status="active",
            current_period_start=existing_start,
            current_period_end=existing_end,
            cancel_at_period_end=False,
        )
        db.add(sub)
        db.flush()

        # Create second verified allocation for renewal
        ob2 = FinancialObligation(
            debtor_user_id=principal.id,
            obligation_type="subscription_payment",
            target_type="subscription",
            target_id=prof.id,
            amount_due=Decimal("2000.00"),
            amount_paid=Decimal("2000.00"),
            currency="KES",
            status="paid",
            due_date=now,
        )
        pay2 = Payment(
            payment_reference="PAY-D-002",
            provider_id=db.scalars(select(PaymentProvider)).first().id,
            payer_user_id=principal.id,
            amount=Decimal("2000.00"),
            currency="KES",
            status="completed",
        )
        db.add_all([ob2, pay2])
        db.flush()
        alloc2 = PaymentAllocation(
            payment_id=pay2.id,
            obligation_id=ob2.id,
            allocated_amount=Decimal("2000.00"),
            currency="KES",
        )
        db.add(alloc2)
        db.flush()

        # Perform renewal
        renewed = service.activate_with_allocation(
            db, principal, "therapist_annual_kes", alloc2.id
        )

        # End date must be extended by 365 days from existing_end (total ~465 days from now)
        from backend.app.modules.professionals.eligibility import to_utc
        days_from_now = (to_utc(renewed.current_period_end) - to_utc(now)).days
        assert days_from_now >= 464
        assert renewed.payment_allocation_id == alloc2.id

        # Verify audit event for renewal
        events = db.scalars(
            select(SubscriptionEvent).where(
                SubscriptionEvent.subscription_id == renewed.id,
                SubscriptionEvent.event_type == "renewed",
            )
        ).all()
        assert len(events) == 1


class TestDeterministicSelectionAndLifecycle:
    def test_historical_subscriptions_deterministic_resolution(self, db: Session, therapist):
        principal, prof = therapist
        service = SubscriptionLifecycleService()
        plan = service.resolve_active_plan(db, "therapist_annual_kes")
        now = datetime.now(timezone.utc)

        # Add historical expired sub
        sub_expired = ProfessionalSubscription(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            plan_id=plan.id,
            status="expired",
            current_period_start=now - timedelta(days=730),
            current_period_end=now - timedelta(days=365),
            cancel_at_period_end=False,
        )
        # Add historical cancelled sub
        sub_cancelled = ProfessionalSubscription(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            plan_id=plan.id,
            status="cancelled",
            current_period_start=now - timedelta(days=500),
            current_period_end=now - timedelta(days=400),
            cancel_at_period_end=False,
        )
        # Add current active sub
        sub_active = ProfessionalSubscription(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            plan_id=plan.id,
            status="active",
            current_period_start=now - timedelta(days=30),
            current_period_end=now + timedelta(days=335),
            cancel_at_period_end=False,
        )
        # Add pending sub
        sub_pending = ProfessionalSubscription(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            plan_id=plan.id,
            status="pending",
            current_period_start=now,
            current_period_end=now + timedelta(days=365),
            cancel_at_period_end=False,
        )
        db.add_all([sub_expired, sub_cancelled, sub_active, sub_pending])
        db.commit()

        # Deterministic active retrieval must return sub_active without MultipleResultsFound
        current = service.get_current_subscription(db, principal)
        assert current is not None
        assert current.id == sub_active.id
        assert current.status == "active"

        # Check eligibility
        eligible = get_eligible_subscription(db, prof.id, now=now)
        assert eligible is not None
        assert eligible.id == sub_active.id


class TestCancellationAndExpiry:
    def test_cancel_subscription_immediately(self, db: Session, therapist):
        principal, prof = therapist
        service = SubscriptionLifecycleService()
        plan = service.resolve_active_plan(db, "therapist_annual_kes")
        now = datetime.now(timezone.utc)

        sub = ProfessionalSubscription(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            plan_id=plan.id,
            status="active",
            current_period_start=now - timedelta(days=10),
            current_period_end=now + timedelta(days=355),
            cancel_at_period_end=False,
        )
        db.add(sub)
        db.commit()

        cancelled = service.cancel_subscription(
            db, principal, immediate=True, reason="Voluntary withdrawal"
        )
        assert cancelled.status == "cancelled"

        # Check eligibility is immediately revoked
        eligible = get_eligible_subscription(db, prof.id, now=now)
        assert eligible is None

        # Verify audit event
        events = db.scalars(
            select(SubscriptionEvent).where(
                SubscriptionEvent.subscription_id == sub.id,
                SubscriptionEvent.event_type == "cancelled",
            )
        ).all()
        assert len(events) == 1
        assert events[0].new_status == "cancelled"


def _settle_subscription_via_stk(
    db: Session,
    principal: AuthenticatedPrincipal,
    receipt: str,
) -> tuple[ProfessionalSubscription, PaymentAllocation, FinancialObligation]:
    """Helper: run full checkout -> initiate_payment -> verified STK callback."""
    fin = FinanceService()
    pay = PaymentService()
    chk = fin.initiate_subscription_checkout(
        db, principal, SubscriptionCheckoutRequest(plan_code="therapist_annual_kes")
    )
    ob = chk["obligation"]
    init = pay.initiate_payment(
        db,
        principal,
        PaymentInitiateRequest(
            obligation_id=ob.id,
            provider_code="mpesa_c2b",
            phone_number="0712345678",
            amount=Decimal("2000.00"),
            currency="KES",
        ),
    )
    cb = MpesaCallbackPayload(
        Body=MpesaStkCallbackBody(
            stkCallback=MpesaStkCallback(
                MerchantRequestID=init["merchant_request_id"],
                CheckoutRequestID=init["checkout_request_id"],
                ResultCode=0,
                ResultDesc="Success",
                CallbackMetadata=MpesaCallbackMetadata(
                    Item=[
                        MpesaCallbackMetadataItem(Name="Amount", Value=2000.0),
                        MpesaCallbackMetadataItem(Name="MpesaReceiptNumber", Value=receipt),
                    ]
                ),
            )
        )
    )
    res = pay.process_mpesa_callback(db, cb, raw_body=cb.model_dump_json())
    assert res["status"] == "completed"
    alloc = db.execute(
        select(PaymentAllocation).where(PaymentAllocation.obligation_id == ob.id)
    ).scalar_one()
    sub = fin.get_current_subscription(db, principal)
    assert sub is not None
    return sub, alloc, ob


class TestM5LifecycleRemediationsAndEdges:
    """Comprehensive M5 Batch D unit tests covering R4, Carry-Forward #1 & #2, and auditability."""

    def test_pending_to_active_and_get_current_none_while_pending(self, db: Session, therapist):
        principal, prof = therapist
        fin = FinanceService()

        chk = fin.initiate_subscription_checkout(
            db, principal, SubscriptionCheckoutRequest(plan_code="therapist_annual_kes")
        )
        assert chk["subscription"].status == "pending"
        assert fin.get_current_subscription(db, principal) is None

        sub, alloc, _ = _settle_subscription_via_stk(db, principal, "RCP-M5-ACT-1")
        assert sub.status == "active"
        assert sub.payment_allocation_id == alloc.id
        assert (to_utc(sub.current_period_end) - to_utc(sub.current_period_start)).days == 365

    def test_boundary_expiration_exact_equality_and_system_audit_event(self, db: Session, therapist):
        principal, prof = therapist
        svc = SubscriptionLifecycleService()
        plan = svc.resolve_active_plan(db, "therapist_annual_kes")
        now = datetime.now(timezone.utc)

        sub = ProfessionalSubscription(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            plan_id=plan.id,
            status="active",
            current_period_start=now - timedelta(days=365),
            current_period_end=now,
            cancel_at_period_end=True,
            cancelled_at=now - timedelta(days=10),
        )
        db.add(sub)
        db.commit()

        expired_count = svc.expire_elapsed_subscriptions(
            db, professional_profile_id=prof.id, now=now, commit=True, actor_user_id=None
        )
        assert expired_count == 1
        db.refresh(sub)
        assert sub.status == "expired"
        assert not is_subscription_eligible(sub, now)

        # System expiry (actor_user_id=None) MUST still persist AuditEvent with period metadata
        sub_ev = db.execute(
            select(SubscriptionEvent).where(
                SubscriptionEvent.subscription_id == sub.id,
                SubscriptionEvent.event_type == "expired",
            )
        ).scalar_one()
        assert sub_ev.old_period_end is not None

        audit = db.execute(
            select(AuditEvent).where(
                AuditEvent.resource_type == "professional_subscription",
                AuditEvent.resource_id == str(sub.id),
                AuditEvent.action == "expired",
            )
        ).scalar_one()
        assert audit.actor_user_id is None
        meta = json.loads(audit.metadata_json)
        assert meta["old_status"] == "active"
        assert meta["new_status"] == "expired"
        assert meta["old_period_end"] is not None
        assert meta["new_period_end"] is not None
        assert meta["cancel_at_period_end"] is True

    def test_renewal_at_exact_boundary_yields_365_days_from_now(self, db: Session, therapist):
        principal, prof = therapist
        svc = SubscriptionLifecycleService()
        plan = svc.resolve_active_plan(db, "therapist_annual_kes")
        now = datetime.now(timezone.utc)

        old_sub = ProfessionalSubscription(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            plan_id=plan.id,
            status="active",
            current_period_start=now - timedelta(days=365),
            current_period_end=now,
            cancel_at_period_end=False,
        )
        db.add(old_sub)
        db.commit()

        new_sub, _, _ = _settle_subscription_via_stk(db, principal, "RCP-M5-BND-REN")
        db.refresh(old_sub)
        assert old_sub.status == "expired"
        assert new_sub.id != old_sub.id
        assert new_sub.status == "active"
        assert (to_utc(new_sub.current_period_end) - to_utc(new_sub.current_period_start)).days == 365

    def test_repeat_cancel_period_end_rejected_without_overwriting_and_upgrade_allowed(
        self, db: Session, therapist
    ):
        principal, prof = therapist
        fin = FinanceService()
        sub, _, _ = _settle_subscription_via_stk(db, principal, "RCP-M5-CAN-1")

        sched = fin.cancel_subscription(
            db, principal, SubscriptionCancelRequest(immediate=False, reason="First schedule")
        )
        first_cancelled_at = to_utc(sched.cancelled_at)
        assert sched.status == "active"
        assert sched.cancel_at_period_end is True

        # Second immediate=False must fail with 409 ConflictError without altering cancelled_at or events
        with pytest.raises(ConflictError):
            fin.cancel_subscription(
                db, principal, SubscriptionCancelRequest(immediate=False, reason="Duplicate")
            )
        db.rollback()
        db.refresh(sched)
        assert to_utc(sched.cancelled_at) == first_cancelled_at
        cancel_events = db.scalars(
            select(SubscriptionEvent).where(
                SubscriptionEvent.subscription_id == sched.id,
                SubscriptionEvent.event_type == "cancelled",
            )
        ).all()
        assert len(cancel_events) == 1

        # Upgrading from cancel_at_period_end=True to immediate=True is allowed
        imm = fin.cancel_subscription(
            db, principal, SubscriptionCancelRequest(immediate=True, reason="Immediate upgrade")
        )
        assert imm.status == "cancelled"
        assert imm.cancel_at_period_end is False

        # Cancelling again after immediate cancel fails (NotFoundError)
        with pytest.raises(NotFoundError):
            fin.cancel_subscription(
                db, principal, SubscriptionCancelRequest(immediate=True, reason="Already cancelled")
            )

    def test_renewing_cancel_at_period_end_clears_flag_and_extends(self, db: Session, therapist):
        principal, prof = therapist
        fin = FinanceService()
        sub1, _, _ = _settle_subscription_via_stk(db, principal, "RCP-M5-RENCAN-1")
        orig_end = to_utc(sub1.current_period_end)

        fin.cancel_subscription(
            db, principal, SubscriptionCancelRequest(immediate=False, reason="Scheduled cancel")
        )
        sub2, _, _ = _settle_subscription_via_stk(db, principal, "RCP-M5-RENCAN-2")
        assert sub2.id == sub1.id
        assert sub2.cancel_at_period_end is False
        assert sub2.cancelled_at is None
        assert to_utc(sub2.current_period_end) == orig_end + timedelta(days=365)

    def test_m4_carry_forward_1_allocation_replay_rejected_on_cancelled_expired_past_due_elapsed_and_refunded(
        self, db: Session, therapist
    ):
        principal, prof = therapist
        svc = SubscriptionLifecycleService()

        # Case A: Immediately cancelled sub -> replay raises ConflictError (never 200 / never resurrects)
        sub_c, alloc_c, _ = _settle_subscription_via_stk(db, principal, "RCP-M5-CF1-A")
        svc.cancel_subscription(db, principal, immediate=True, reason="Cancel A")
        with pytest.raises(ConflictError):
            svc.activate_with_allocation(db, principal, "therapist_annual_kes", alloc_c.id)
        db.rollback()
        db.refresh(sub_c)
        assert sub_c.status == "cancelled"

        # Case B: Renewed then cancelled -> replaying first allocation (prior_event path) raises ConflictError
        sub_r, alloc_r1, _ = _settle_subscription_via_stk(db, principal, "RCP-M5-CF1-B1")
        sub_r2, alloc_r2, _ = _settle_subscription_via_stk(db, principal, "RCP-M5-CF1-B2")
        assert sub_r2.id == sub_r.id
        # Valid active replay still returns 200 idempotently without changing dates
        end_before = to_utc(sub_r2.current_period_end)
        replayed = svc.activate_with_allocation(db, principal, "therapist_annual_kes", alloc_r1.id)
        assert to_utc(replayed.current_period_end) == end_before
        # Now cancel sub_r2 -> replaying BOTH alloc_r1 (prior_event) and alloc_r2 (bound_meta) must raise ConflictError
        svc.cancel_subscription(db, principal, immediate=True, reason="Cancel B")
        with pytest.raises(ConflictError):
            svc.activate_with_allocation(db, principal, "therapist_annual_kes", alloc_r1.id)
        db.rollback()
        with pytest.raises(ConflictError):
            svc.activate_with_allocation(db, principal, "therapist_annual_kes", alloc_r2.id)
        db.rollback()

        # Case C: Unswept elapsed active sub -> replay expires & raises ConflictError
        sub_e, alloc_e, _ = _settle_subscription_via_stk(db, principal, "RCP-M5-CF1-C")
        sub_e.current_period_start = datetime.now(timezone.utc) - timedelta(days=370)
        sub_e.current_period_end = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()
        with pytest.raises(ConflictError):
            svc.activate_with_allocation(db, principal, "therapist_annual_kes", alloc_e.id)
        db.rollback()

        # Case D: Active sub with partial refund reducing net_allocated < 2000 -> replay raises ConflictError
        sub_p, alloc_p, _ = _settle_subscription_via_stk(db, principal, "RCP-M5-CF1-D")
        pay_p = db.get(Payment, alloc_p.payment_id)
        db.add(
            Refund(
                id=uuid.uuid4(),
                refund_reference=f"REF-{uuid.uuid4().hex[:8].upper()}",
                payment_id=pay_p.id,
                payment_allocation_id=alloc_p.id,
                amount=Decimal("500.00"),
                currency="KES",
                refund_type="partial",
                status=RefundStatus.COMPLETED.value,
                reason="Partial refund test",
                requested_by_user_id=principal.id,
                approved_by_user_id=principal.id,
            )
        )
        db.commit()
        with pytest.raises(ConflictError):
            svc.activate_with_allocation(db, principal, "therapist_annual_kes", alloc_p.id)
        db.rollback()

        # Case E: past_due sub -> replay raises ConflictError
        svc.mark_past_due(db, sub_p.id)
        with pytest.raises(ConflictError):
            svc.activate_with_allocation(db, principal, "therapist_annual_kes", alloc_p.id)
        db.rollback()

    def test_m4_carry_forward_2_obligations_reject_expired_cancelled_past_due_and_unswept_settlement_succeeds(
        self, db: Session, therapist
    ):
        principal, prof = therapist
        svc = SubscriptionLifecycleService()
        pay = PaymentService()
        plan = svc.resolve_active_plan(db, "therapist_annual_kes")
        now = datetime.now(timezone.utc)
        due = now + timedelta(hours=2)

        for bad_status, start_d, end_d in [
            ("expired", now - timedelta(days=400), now - timedelta(days=35)),
            ("cancelled", now - timedelta(days=10), now + timedelta(days=355)),
            ("past_due", now - timedelta(days=10), now + timedelta(days=355)),
            ("active", now - timedelta(days=370), now - timedelta(minutes=5)),  # elapsed active
        ]:
            bad_sub = ProfessionalSubscription(
                id=uuid.uuid4(),
                professional_profile_id=prof.id,
                plan_id=plan.id,
                status=bad_status,
                current_period_start=start_d,
                current_period_end=end_d,
            )
            db.add(bad_sub)
            db.commit()

            with pytest.raises(ConflictError):
                pay.create_obligation(
                    db,
                    principal,
                    ObligationCreateRequest(
                        obligation_type="subscription_payment",
                        target_type="subscription",
                        target_id=bad_sub.id,
                        amount_due=Decimal("2000.00"),
                        currency="KES",
                        due_date=due,
                    ),
                )
            db.rollback()
            # Clean up elapsed active row so next iteration has clean state
            if bad_status == "active":
                db.delete(bad_sub)
                db.commit()

        # Now leave an unswept elapsed active row AND create a new pending sub via checkout -> STK must succeed!
        unswept = ProfessionalSubscription(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            plan_id=plan.id,
            status="active",
            current_period_start=now - timedelta(days=366),
            current_period_end=now - timedelta(seconds=10),
        )
        db.add(unswept)
        db.commit()

        new_sub, _, _ = _settle_subscription_via_stk(db, principal, "RCP-M5-UNSWEPT-1")
        db.refresh(unswept)
        assert unswept.status == "expired"
        assert new_sub.status == "active"
        assert new_sub.id != unswept.id

    def test_commercial_plan_policy_and_future_dated_active_guard(self, db: Session, therapist):
        principal, prof = therapist
        svc = SubscriptionLifecycleService()
        now = datetime.now(timezone.utc)

        # Unapproved active plan with wrong code / wrong price must be rejected
        bad_plan = SubscriptionPlan(
            id=uuid.uuid4(),
            plan_code="rogue_monthly_kes",
            name="Rogue Monthly",
            billing_interval="monthly",
            price=Decimal("500.00"),
            currency="KES",
            is_active=True,
        )
        db.add(bad_plan)
        db.commit()

        assert len(svc.list_active_plans(db)) == 1
        with pytest.raises(ValidationError):
            svc.resolve_active_plan(db, "rogue_monthly_kes")

        # Future-dated active subscription raises clean ConflictError on checkout
        approved_plan = svc.resolve_active_plan(db, "therapist_annual_kes")
        db.add(
            ProfessionalSubscription(
                id=uuid.uuid4(),
                professional_profile_id=prof.id,
                plan_id=approved_plan.id,
                status="active",
                current_period_start=now + timedelta(days=5),
                current_period_end=now + timedelta(days=370),
            )
        )
        db.commit()
        with pytest.raises(ConflictError):
            svc.initiate_subscription_checkout(db, principal, "therapist_annual_kes")

    def test_mark_past_due_elapsed_expires_and_refund_revocation_post_renewal(
        self, db: Session, therapist
    ):
        principal, prof = therapist
        svc = SubscriptionLifecycleService()
        now = datetime.now(timezone.utc)

        # 1. mark_past_due on elapsed sub transitions to expired & raises ConflictError
        plan = svc.resolve_active_plan(db, "therapist_annual_kes")
        elapsed_sub = ProfessionalSubscription(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            plan_id=plan.id,
            status="active",
            current_period_start=now - timedelta(days=366),
            current_period_end=now - timedelta(seconds=1),
        )
        db.add(elapsed_sub)
        db.commit()
        with pytest.raises(ConflictError):
            svc.mark_past_due(db, elapsed_sub.id)
        db.refresh(elapsed_sub)
        assert elapsed_sub.status == "expired"

        # 2. Post-renewal refund of first allocation still revokes via SubscriptionEvent fallback
        sub1, alloc1, ob1 = _settle_subscription_via_stk(db, principal, "RCP-M5-REV-1")
        sub2, alloc2, _ = _settle_subscription_via_stk(db, principal, "RCP-M5-REV-2")
        assert sub2.id == sub1.id
        assert sub2.payment_allocation_id == alloc2.id

        # Simulate ob1 targeting prof.id (legacy/direct obligation target) while alloc1 is in SubscriptionEvent
        ob1.target_id = prof.id
        db.flush()
        revoked = svc.revoke_subscription_from_refund(
            db,
            allocation=alloc1,
            obligation=ob1,
            actor_user_id=principal.id,
            reason="Chargeback on original activation",
        )
        assert revoked is not None
        assert revoked.id == sub2.id
        assert revoked.status == "cancelled"

    def test_renewal_supersedes_stray_pending_subs_and_obligations(self, db: Session, therapist):
        principal, prof = therapist
        svc = SubscriptionLifecycleService()
        plan = svc.resolve_active_plan(db, "therapist_annual_kes")
        now = datetime.now(timezone.utc)

        sub, _, _ = _settle_subscription_via_stk(db, principal, "RCP-M5-SUP-1")
        # Seed stray pending subscription and stale pending obligation
        stray_sub = ProfessionalSubscription(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            plan_id=plan.id,
            status="pending",
            current_period_start=now,
            current_period_end=now + timedelta(days=365),
        )
        db.add(stray_sub)
        db.flush()
        stray_ob = FinancialObligation(
            id=uuid.uuid4(),
            debtor_user_id=principal.id,
            obligation_type="subscription_payment",
            target_type="subscription",
            target_id=stray_sub.id,
            amount_due=Decimal("2000.00"),
            amount_paid=Decimal("0.00"),
            currency="KES",
            status=ObligationStatus.PENDING.value,
            due_date=now + timedelta(hours=24),
        )
        db.add(stray_ob)
        db.commit()

        # Renewal payment settles -> stray pending sub & stray pending obligation must both be cancelled
        _settle_subscription_via_stk(db, principal, "RCP-M5-SUP-2")
        db.refresh(stray_sub)
        db.refresh(stray_ob)
        assert stray_sub.status == "cancelled"
        assert stray_ob.status == ObligationStatus.CANCELLED.value

    def test_router_separate_session_persistence_role_authz_and_full_audit_trail(self):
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
        LocalSession = sessionmaker(bind=engine, expire_on_commit=False)

        s = LocalSession()
        pro_u = User(
            id=uuid.uuid4(),
            email="pro_http@example.com",
            password_hash="h",
            account_status="active",
        )
        cli_u = User(
            id=uuid.uuid4(),
            email="cli_http@example.com",
            password_hash="h",
            account_status="active",
        )
        adm_u = User(
            id=uuid.uuid4(),
            email="adm_http@example.com",
            password_hash="h",
            account_status="active",
        )
        s.add_all([pro_u, cli_u, adm_u])
        s.flush()
        pro_prof = ProfessionalProfile(
            id=uuid.uuid4(),
            user_id=pro_u.id,
            professional_title="Dr HTTP",
            bio="Bio",
            default_hourly_rate=Decimal("2000.00"),
            currency="KES",
        )
        cli_prof = ProfessionalProfile(
            id=uuid.uuid4(),
            user_id=cli_u.id,
            professional_title="Client Draft",
            bio="Bio",
            default_hourly_rate=Decimal("2000.00"),
            currency="KES",
        )
        plan = SubscriptionPlan(
            id=uuid.uuid4(),
            plan_code="therapist_annual_kes",
            name="Annual",
            billing_interval="annual",
            price=Decimal("2000.00"),
            currency="KES",
            is_active=True,
        )
        prov = PaymentProvider(
            id=uuid.uuid4(),
            code="mpesa_c2b",
            name="M-Pesa",
            provider_type="mobile_money",
            is_active=True,
        )
        s.add_all([pro_prof, cli_prof, plan, prov])
        s.commit()
        pro_id, cli_id, adm_id = pro_u.id, cli_u.id, adm_u.id
        s.close()

        holder = {
            "principal": AuthenticatedPrincipal(
                id=pro_id, email="pro_http@example.com", roles=["professional"], account_status="active"
            )
        }
        app = create_app()

        def _override_db():
            db = LocalSession()
            try:
                yield db
            except Exception:
                if db.in_transaction():
                    db.rollback()
                raise
            finally:
                db.close()

        app.dependency_overrides[get_db] = _override_db
        app.dependency_overrides[get_current_principal] = lambda: holder["principal"]
        app.dependency_overrides[require_active_principal] = lambda: holder["principal"]
        tc = TestClient(app)

        # 1. Client with draft profile cannot access professional subscription endpoints -> 403
        holder["principal"] = AuthenticatedPrincipal(
            id=cli_id, email="cli_http@example.com", roles=["client"], account_status="active"
        )
        assert tc.post("/api/v1/finance/subscriptions/checkout", json={"plan_code": "therapist_annual_kes"}).status_code == 403
        assert tc.get("/api/v1/finance/subscriptions/me").status_code == 403
        assert tc.post("/api/v1/finance/subscriptions/cancel", json={"immediate": False}).status_code == 403

        # 2. Professional checkout -> persists across independent session
        holder["principal"] = AuthenticatedPrincipal(
            id=pro_id, email="pro_http@example.com", roles=["professional"], account_status="active"
        )
        chk = tc.post("/api/v1/finance/subscriptions/checkout", json={"plan_code": "therapist_annual_kes"})
        assert chk.status_code == 201, chk.text
        sub_id = uuid.UUID(chk.json()["data"]["subscription"]["id"])
        ob_id = uuid.UUID(chk.json()["data"]["obligation_id"])

        # Seed verified payment + allocation in independent session
        s2 = LocalSession()
        pay = Payment(
            id=uuid.uuid4(),
            payment_reference="PAY-HTTP-1",
            provider_id=s2.scalar(select(PaymentProvider.id)),
            payer_user_id=pro_id,
            obligation_id=ob_id,
            amount=Decimal("2000.00"),
            currency="KES",
            payment_purpose="subscription_payment",
            status="completed",
        )
        s2.add(pay)
        s2.flush()
        alloc = PaymentAllocation(
            id=uuid.uuid4(),
            payment_id=pay.id,
            obligation_id=ob_id,
            allocated_amount=Decimal("2000.00"),
            currency="KES",
        )
        ob_row = s2.get(FinancialObligation, ob_id)
        ob_row.amount_paid = Decimal("2000.00")
        ob_row.status = "paid"
        s2.add(alloc)
        s2.commit()
        alloc_id = alloc.id
        s2.close()

        # 3. platform_admin role parity on /activate -> 200 and persists
        holder["principal"] = AuthenticatedPrincipal(
            id=adm_id, email="adm_http@example.com", roles=["platform_admin"], account_status="active"
        )
        act_resp = tc.post(
            "/api/v1/finance/subscriptions/activate",
            json={"plan_code": "therapist_annual_kes", "payment_allocation_id": str(alloc_id)},
        )
        assert act_resp.status_code == 200, act_resp.text
        assert act_resp.json()["data"]["status"] == "active"

        # 4. Professional schedule cancel (persists) -> repeat schedule cancel -> 409 -> immediate cancel -> persists
        holder["principal"] = AuthenticatedPrincipal(
            id=pro_id, email="pro_http@example.com", roles=["professional"], account_status="active"
        )
        c1 = tc.post("/api/v1/finance/subscriptions/cancel", json={"immediate": False, "reason": "End of year"})
        assert c1.status_code == 200
        c_dup = tc.post("/api/v1/finance/subscriptions/cancel", json={"immediate": False, "reason": "Again"})
        assert c_dup.status_code == 409
        c2 = tc.post("/api/v1/finance/subscriptions/cancel", json={"immediate": True, "reason": "Now"})
        assert c2.status_code == 200
        assert c2.json()["data"]["status"] == "cancelled"

        # 5. Replaying alloc_id after cancellation -> 409 Conflict
        replay_after_cancel = tc.post(
            "/api/v1/finance/subscriptions/activate",
            json={"plan_code": "therapist_annual_kes", "payment_allocation_id": str(alloc_id)},
        )
        assert replay_after_cancel.status_code == 409

        # Verify persistence + AuditEvent + zero Refunds in fresh independent session
        s3 = LocalSession()
        persisted = s3.get(ProfessionalSubscription, sub_id)
        assert persisted is not None and persisted.status == "cancelled"
        assert s3.scalar(select(Refund)) is None
        sub_events = s3.scalars(
            select(SubscriptionEvent).where(SubscriptionEvent.subscription_id == sub_id)
        ).all()
        audit_events = s3.scalars(
            select(AuditEvent).where(
                AuditEvent.resource_type == "professional_subscription",
                AuditEvent.resource_id == str(sub_id),
            )
        ).all()
        assert len(sub_events) == len(audit_events) >= 4
        s3.close()
        app.dependency_overrides.clear()

    def test_record_event_nonexistent_actor_user_id_persists_null_without_fk_error(
        self, db: Session, therapist
    ):
        _, prof = therapist
        svc = SubscriptionLifecycleService()
        plan = svc.resolve_active_plan(db, "therapist_annual_kes")
        now = datetime.now(timezone.utc)

        sub = ProfessionalSubscription(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            plan_id=plan.id,
            status="active",
            current_period_start=now - timedelta(days=366),
            current_period_end=now - timedelta(seconds=5),
        )
        db.add(sub)
        db.commit()

        ghost_actor_id = uuid.uuid4()
        expired_count = svc.expire_elapsed_subscriptions(
            db,
            professional_profile_id=prof.id,
            now=now,
            commit=True,
            actor_user_id=ghost_actor_id,
        )
        assert expired_count == 1
        db.refresh(sub)
        assert sub.status == "expired"

        sub_ev = db.execute(
            select(SubscriptionEvent).where(
                SubscriptionEvent.subscription_id == sub.id,
                SubscriptionEvent.event_type == "expired",
            )
        ).scalar_one()
        assert sub_ev.actor_user_id is None

        audit_ev = db.execute(
            select(AuditEvent).where(
                AuditEvent.resource_type == "professional_subscription",
                AuditEvent.resource_id == str(sub.id),
                AuditEvent.action == "expired",
            )
        ).scalar_one()
        assert audit_ev.actor_user_id is None

    def test_frozen_clock_same_timestamp_checkout_stk_and_renewal_stk_extends_365d(
        self, db: Session, therapist, monkeypatch
    ):
        import backend.app.modules.finance.subscription_service as sub_mod
        import backend.app.modules.payments.service as pay_mod
        import backend.app.modules.professionals.eligibility as elig_mod

        principal, _ = therapist
        frozen_now = datetime(2026, 11, 26, 12, 0, 0, tzinfo=timezone.utc)

        class _FrozenDatetime(datetime):
            @classmethod
            def now(cls, tz=None):
                return frozen_now if tz is not None else frozen_now.replace(tzinfo=None)

            @classmethod
            def utcnow(cls):
                return frozen_now.replace(tzinfo=None)

        monkeypatch.setattr(sub_mod, "datetime", _FrozenDatetime)
        monkeypatch.setattr(pay_mod, "datetime", _FrozenDatetime)
        monkeypatch.setattr(elig_mod, "datetime", _FrozenDatetime)

        sub1, _, _ = _settle_subscription_via_stk(db, principal, "RCP-M5-FRZ-1")
        assert sub1.status == "active"
        assert to_utc(sub1.current_period_end) == frozen_now + timedelta(days=365)

        sub2, _, _ = _settle_subscription_via_stk(db, principal, "RCP-M5-FRZ-2")
        assert sub2.id == sub1.id
        assert sub2.status == "active"
        assert to_utc(sub2.current_period_end) == frozen_now + timedelta(days=730)

    def test_pre_expiry_inflight_renewal_settles_after_sweep_while_post_expiry_target_rejected(
        self, db: Session, therapist, monkeypatch
    ):
        import backend.app.modules.finance.subscription_service as sub_mod
        import backend.app.modules.payments.service as pay_mod
        import backend.app.modules.professionals.eligibility as elig_mod

        principal, prof = therapist
        svc = SubscriptionLifecycleService()
        fin = FinanceService()
        pay = PaymentService()
        clock = {"now": datetime(2026, 11, 1, 10, 0, 0, tzinfo=timezone.utc)}

        class _SteppedDatetime(datetime):
            @classmethod
            def now(cls, tz=None):
                n = clock["now"]
                return n if tz is not None else n.replace(tzinfo=None)

            @classmethod
            def utcnow(cls):
                return clock["now"].replace(tzinfo=None)

        monkeypatch.setattr(sub_mod, "datetime", _SteppedDatetime)
        monkeypatch.setattr(pay_mod, "datetime", _SteppedDatetime)
        monkeypatch.setattr(elig_mod, "datetime", _SteppedDatetime)

        # 1. Active sub ending at t0 + 10 days
        plan = svc.resolve_active_plan(db, "therapist_annual_kes")
        sub1 = ProfessionalSubscription(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            plan_id=plan.id,
            status="active",
            current_period_start=clock["now"] - timedelta(days=355),
            current_period_end=clock["now"] + timedelta(days=10),
        )
        db.add(sub1)
        db.commit()

        # 2. Pre-expiry renewal checkout & STK initiation at t0 (created_at < sub1.current_period_end)
        chk = fin.initiate_subscription_checkout(
            db, principal, SubscriptionCheckoutRequest(plan_code="therapist_annual_kes")
        )
        ob_inflight = chk["obligation"]
        assert ob_inflight.target_id == sub1.id
        init_inflight = pay.initiate_payment(
            db,
            principal,
            PaymentInitiateRequest(
                obligation_id=ob_inflight.id,
                provider_code="mpesa_c2b",
                phone_number="0712345678",
                amount=Decimal("2000.00"),
                currency="KES",
            ),
        )

        # 3. Clock advances past sub1.current_period_end and lazy sweep marks sub1 expired
        clock["now"] = clock["now"] + timedelta(days=15)
        swept = svc.expire_elapsed_subscriptions(
            db, professional_profile_id=prof.id, now=clock["now"], commit=True
        )
        assert swept == 1
        db.refresh(sub1)
        assert sub1.status == "expired"

        # 4. Delayed STK ResultCode=0 callback settles into a fresh [t1, t1 + 365d] active sub
        cb_inflight = MpesaCallbackPayload(
            Body=MpesaStkCallbackBody(
                stkCallback=MpesaStkCallback(
                    MerchantRequestID=init_inflight["merchant_request_id"],
                    CheckoutRequestID=init_inflight["checkout_request_id"],
                    ResultCode=0,
                    ResultDesc="Success",
                    CallbackMetadata=MpesaCallbackMetadata(
                        Item=[
                            MpesaCallbackMetadataItem(Name="Amount", Value=2000.0),
                            MpesaCallbackMetadataItem(Name="MpesaReceiptNumber", Value="RCP-INFLIGHT-1"),
                        ]
                    ),
                )
            )
        )
        res = pay.process_mpesa_callback(db, cb_inflight, raw_body=cb_inflight.model_dump_json())
        assert res["status"] == "completed"
        db.refresh(sub1)
        assert sub1.status == "expired"
        sub2 = svc.get_current_subscription(db, principal, auto_expire=False)
        assert sub2 is not None and sub2.id != sub1.id
        assert sub2.status == "active"
        assert to_utc(sub2.current_period_start) == clock["now"]
        assert to_utc(sub2.current_period_end) == clock["now"] + timedelta(days=365)

        # 5. Post-expiry obligation targeting an already-expired sub MUST fail closed with 409
        clock["now"] = clock["now"] + timedelta(days=400)
        assert svc.expire_elapsed_subscriptions(db, professional_profile_id=prof.id, now=clock["now"], commit=True) == 1
        db.refresh(sub2)
        assert sub2.status == "expired"

        post_exp_ob = FinancialObligation(
            id=uuid.uuid4(),
            debtor_user_id=principal.id,
            obligation_type="subscription_payment",
            target_type="subscription",
            target_id=sub2.id,
            amount_due=Decimal("2000.00"),
            amount_paid=Decimal("0.00"),
            currency="KES",
            status=ObligationStatus.PENDING.value,
            due_date=clock["now"] + timedelta(hours=24),
            created_at=clock["now"],
            updated_at=clock["now"],
        )
        db.add(post_exp_ob)
        db.commit()
        with pytest.raises(ConflictError):
            pay.initiate_payment(
                db,
                principal,
                PaymentInitiateRequest(
                    obligation_id=post_exp_ob.id,
                    provider_code="mpesa_c2b",
                    phone_number="0712345678",
                    amount=Decimal("2000.00"),
                    currency="KES",
                ),
            )
        # Even if a pending Payment row existed prior to expiry, callback settlement must still fail closed with 409
        provider_row = db.execute(
            select(PaymentProvider).where(PaymentProvider.provider_type == "mobile_money")
        ).scalars().first()
        post_pay = Payment(
            id=uuid.uuid4(),
            payment_reference=f"PAY-POSTEXP-{uuid.uuid4().hex[:8].upper()}",
            provider_id=provider_row.id,
            payer_user_id=principal.id,
            obligation_id=post_exp_ob.id,
            merchant_request_id="MR-POSTEXP-409",
            checkout_request_id=f"ws_CO_POSTEXP_{uuid.uuid4().hex[:10]}",
            amount=Decimal("2000.00"),
            currency="KES",
            payment_purpose="subscription_payment",
            status="pending",
        )
        db.add(post_pay)
        db.commit()
        cb_post = MpesaCallbackPayload(
            Body=MpesaStkCallbackBody(
                stkCallback=MpesaStkCallback(
                    MerchantRequestID=post_pay.merchant_request_id,
                    CheckoutRequestID=post_pay.checkout_request_id,
                    ResultCode=0,
                    ResultDesc="Success",
                    CallbackMetadata=MpesaCallbackMetadata(
                        Item=[
                            MpesaCallbackMetadataItem(Name="Amount", Value=2000.0),
                            MpesaCallbackMetadataItem(Name="MpesaReceiptNumber", Value="RCP-POSTEXP-409"),
                        ]
                    ),
                )
            )
        )
        with pytest.raises(ConflictError):
            pay.process_mpesa_callback(db, cb_post, raw_body=cb_post.model_dump_json())

    def test_activate_endpoint_and_service_reject_cancelled_expired_past_due_target_when_no_active(
        self, db: Session, therapist
    ):
        principal, prof = therapist
        svc = SubscriptionLifecycleService()
        plan = svc.resolve_active_plan(db, "therapist_annual_kes")
        provider_id = db.scalar(select(PaymentProvider.id))
        now = datetime.now(timezone.utc)

        app = create_app()
        app.dependency_overrides[get_db] = lambda: db
        app.dependency_overrides[get_current_principal] = lambda: principal
        app.dependency_overrides[require_active_principal] = lambda: principal
        tc = TestClient(app)

        try:
            for idx, dead_status in enumerate(("cancelled", "expired", "past_due")):
                dead_sub = ProfessionalSubscription(
                    id=uuid.uuid4(),
                    professional_profile_id=prof.id,
                    plan_id=plan.id,
                    status=dead_status,
                    current_period_start=now - timedelta(days=400 if dead_status == "expired" else 30),
                    current_period_end=now - timedelta(days=35) if dead_status == "expired" else now + timedelta(days=335),
                    cancelled_at=now - timedelta(days=1) if dead_status == "cancelled" else None,
                )
                db.add(dead_sub)
                db.flush()

                ob = FinancialObligation(
                    id=uuid.uuid4(),
                    debtor_user_id=principal.id,
                    obligation_type="subscription_payment",
                    target_type="subscription",
                    target_id=dead_sub.id,
                    amount_due=Decimal("2000.00"),
                    amount_paid=Decimal("2000.00"),
                    currency="KES",
                    status=ObligationStatus.PAID.value,
                    due_date=now + timedelta(hours=24),
                    created_at=now,
                    updated_at=now,
                )
                pay = Payment(
                    id=uuid.uuid4(),
                    payment_reference=f"PAY-DEAD-{idx}-{uuid.uuid4().hex[:6]}",
                    provider_id=provider_id,
                    payer_user_id=principal.id,
                    obligation_id=ob.id,
                    amount=Decimal("2000.00"),
                    currency="KES",
                    payment_purpose="subscription_payment",
                    status="completed",
                )
                db.add_all([ob, pay])
                db.flush()
                alloc = PaymentAllocation(
                    id=uuid.uuid4(),
                    payment_id=pay.id,
                    obligation_id=ob.id,
                    allocated_amount=Decimal("2000.00"),
                    currency="KES",
                )
                db.add(alloc)
                db.commit()

                resp = tc.post(
                    "/api/v1/finance/subscriptions/activate",
                    json={"plan_code": "therapist_annual_kes", "payment_allocation_id": str(alloc.id)},
                )
                assert resp.status_code == 409, f"Expected 409 for {dead_status}, got {resp.status_code}: {resp.text}"

                with pytest.raises(ConflictError):
                    svc.activate_with_allocation(db, principal, "therapist_annual_kes", alloc.id)
                db.rollback()

                active_rows = db.scalars(
                    select(ProfessionalSubscription).where(
                        ProfessionalSubscription.professional_profile_id == prof.id,
                        ProfessionalSubscription.status == "active",
                    )
                ).all()
                assert active_rows == []
        finally:
            app.dependency_overrides.clear()

    def test_create_obligation_for_prof_id_rejects_future_dated_active_and_tampered_plan(
        self, db: Session, therapist
    ):
        principal, prof = therapist
        svc = SubscriptionLifecycleService()
        plan = svc.resolve_active_plan(db, "therapist_annual_kes")
        now = datetime.now(timezone.utc)

        app = create_app()
        app.dependency_overrides[get_db] = lambda: db
        app.dependency_overrides[get_current_principal] = lambda: principal
        app.dependency_overrides[require_active_principal] = lambda: principal
        tc = TestClient(app)

        try:
            # 1. Future-dated active subscription blocks direct POST /payments/obligations targeting prof.id
            future_sub = ProfessionalSubscription(
                id=uuid.uuid4(),
                professional_profile_id=prof.id,
                plan_id=plan.id,
                status="active",
                current_period_start=now + timedelta(days=5),
                current_period_end=now + timedelta(days=370),
            )
            db.add(future_sub)
            db.commit()

            resp_future = tc.post(
                "/api/v1/payments/obligations",
                json={
                    "obligation_type": "subscription_payment",
                    "target_type": "subscription",
                    "target_id": str(prof.id),
                    "amount_due": "2000.00",
                    "currency": "KES",
                    "due_date": (now + timedelta(hours=24)).isoformat(),
                },
            )
            assert resp_future.status_code == 409, resp_future.text

            # 2. Tampered therapist_annual_kes plan price rejected cleanly with 422
            db.delete(future_sub)
            plan.price = Decimal("100.00")
            db.commit()

            resp_tampered = tc.post(
                "/api/v1/payments/obligations",
                json={
                    "obligation_type": "subscription_payment",
                    "target_type": "subscription",
                    "target_id": str(prof.id),
                    "amount_due": "100.00",
                    "currency": "KES",
                    "due_date": (now + timedelta(hours=24)).isoformat(),
                },
            )
            assert resp_tampered.status_code == 422, resp_tampered.text
        finally:
            app.dependency_overrides.clear()

    def test_elapsed_cancel_at_period_end_rejects_inflight_renewal_swept_and_unswept(
        self, db: Session, therapist, monkeypatch
    ):
        import backend.app.modules.finance.subscription_service as sub_mod
        import backend.app.modules.payments.service as pay_mod
        import backend.app.modules.professionals.eligibility as elig_mod

        principal, prof = therapist
        svc = SubscriptionLifecycleService()
        fin = FinanceService()
        pay = PaymentService()
        plan = svc.resolve_active_plan(db, "therapist_annual_kes")
        clock = {"now": datetime(2026, 11, 1, 10, 0, 0, tzinfo=timezone.utc)}

        class _SteppedDatetime(datetime):
            @classmethod
            def now(cls, tz=None):
                n = clock["now"]
                return n if tz is not None else n.replace(tzinfo=None)

            @classmethod
            def utcnow(cls):
                return clock["now"].replace(tzinfo=None)

        monkeypatch.setattr(sub_mod, "datetime", _SteppedDatetime)
        monkeypatch.setattr(pay_mod, "datetime", _SteppedDatetime)
        monkeypatch.setattr(elig_mod, "datetime", _SteppedDatetime)

        app = create_app()
        app.dependency_overrides[get_db] = lambda: db
        app.dependency_overrides[get_current_principal] = lambda: principal
        app.dependency_overrides[require_active_principal] = lambda: principal
        tc = TestClient(app)

        try:
            for swept in (False, True):
                t0 = clock["now"]
                sub1 = ProfessionalSubscription(
                    id=uuid.uuid4(),
                    professional_profile_id=prof.id,
                    plan_id=plan.id,
                    status="active",
                    current_period_start=t0 - timedelta(days=355),
                    current_period_end=t0 + timedelta(days=10),
                )
                db.add(sub1)
                db.commit()

                # Pre-expiry renewal checkout + STK initiation at t0
                chk = fin.initiate_subscription_checkout(
                    db, principal, SubscriptionCheckoutRequest(plan_code="therapist_annual_kes")
                )
                ob_inflight = chk["obligation"]
                assert ob_inflight.target_id == sub1.id
                init_inflight = pay.initiate_payment(
                    db,
                    principal,
                    PaymentInitiateRequest(
                        obligation_id=ob_inflight.id,
                        provider_code="mpesa_c2b",
                        phone_number="0712345678",
                        amount=Decimal("2000.00"),
                        currency="KES",
                    ),
                )

                # Schedule cancellation at period end before expiry
                clock["now"] = t0 + timedelta(days=1)
                svc.cancel_subscription(db, principal, immediate=False, reason="End of period")
                db.refresh(sub1)
                assert sub1.status == "active"
                assert sub1.cancel_at_period_end is True

                # Advance clock past current_period_end
                clock["now"] = t0 + timedelta(days=15)
                if swept:
                    assert (
                        svc.expire_elapsed_subscriptions(
                            db, professional_profile_id=prof.id, now=clock["now"], commit=True
                        )
                        == 1
                    )
                    db.refresh(sub1)
                    assert sub1.status == "expired"
                else:
                    db.refresh(sub1)
                    assert sub1.status == "active"

                # 1. STK callback must fail closed with 409 ConflictError
                cb = MpesaCallbackPayload(
                    Body=MpesaStkCallbackBody(
                        stkCallback=MpesaStkCallback(
                            MerchantRequestID=init_inflight["merchant_request_id"],
                            CheckoutRequestID=init_inflight["checkout_request_id"],
                            ResultCode=0,
                            ResultDesc="Success",
                            CallbackMetadata=MpesaCallbackMetadata(
                                Item=[
                                    MpesaCallbackMetadataItem(Name="Amount", Value=2000.0),
                                    MpesaCallbackMetadataItem(
                                        Name="MpesaReceiptNumber",
                                        Value=f"RCP-CAP-{'SW' if swept else 'UNSW'}",
                                    ),
                                ]
                            ),
                        )
                    )
                )
                with pytest.raises(ConflictError):
                    pay.process_mpesa_callback(db, cb, raw_body=cb.model_dump_json())
                db.rollback()

                # 2. POST /finance/subscriptions/activate with a paid allocation must also return 409
                ob_row = db.get(FinancialObligation, ob_inflight.id)
                ob_row.amount_paid = Decimal("2000.00")
                ob_row.status = ObligationStatus.PAID.value
                pay_row = db.get(Payment, init_inflight["payment_id"])
                pay_row.status = "completed"
                pay_row.provider_receipt_number = f"RCP-CAP-ACT-{'SW' if swept else 'UNSW'}"
                alloc = PaymentAllocation(
                    id=uuid.uuid4(),
                    payment_id=pay_row.id,
                    obligation_id=ob_row.id,
                    allocated_amount=Decimal("2000.00"),
                    currency="KES",
                )
                db.add(alloc)
                db.commit()

                resp = tc.post(
                    "/api/v1/finance/subscriptions/activate",
                    json={"plan_code": "therapist_annual_kes", "payment_allocation_id": str(alloc.id)},
                )
                assert resp.status_code == 409, (
                    f"swept={swept}: expected 409, got {resp.status_code}: {resp.text}"
                )
                db.rollback()

                assert get_eligible_subscription(db, prof.id, now=clock["now"]) is None
                if not swept:
                    assert (
                        svc.expire_elapsed_subscriptions(
                            db, professional_profile_id=prof.id, now=clock["now"], commit=True
                        )
                        == 1
                    )
                clock["now"] = clock["now"] + timedelta(days=5)
        finally:
            app.dependency_overrides.clear()

    def test_uncancelled_unswept_elapsed_pre_expiry_inflight_renewal_succeeds(
        self, db: Session, therapist, monkeypatch
    ):
        import backend.app.modules.finance.subscription_service as sub_mod
        import backend.app.modules.payments.service as pay_mod
        import backend.app.modules.professionals.eligibility as elig_mod

        principal, prof = therapist
        svc = SubscriptionLifecycleService()
        fin = FinanceService()
        pay = PaymentService()
        plan = svc.resolve_active_plan(db, "therapist_annual_kes")
        provider_id = db.scalar(select(PaymentProvider.id))
        clock = {"now": datetime(2026, 11, 1, 10, 0, 0, tzinfo=timezone.utc)}

        class _SteppedDatetime(datetime):
            @classmethod
            def now(cls, tz=None):
                n = clock["now"]
                return n if tz is not None else n.replace(tzinfo=None)

            @classmethod
            def utcnow(cls):
                return clock["now"].replace(tzinfo=None)

        monkeypatch.setattr(sub_mod, "datetime", _SteppedDatetime)
        monkeypatch.setattr(pay_mod, "datetime", _SteppedDatetime)
        monkeypatch.setattr(elig_mod, "datetime", _SteppedDatetime)

        # 1. STK callback path: uncancelled unswept elapsed sub1 -> new active sub2
        t0 = clock["now"]
        sub1 = ProfessionalSubscription(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            plan_id=plan.id,
            status="active",
            current_period_start=t0 - timedelta(days=355),
            current_period_end=t0 + timedelta(days=10),
            cancel_at_period_end=False,
        )
        db.add(sub1)
        db.commit()

        chk1 = fin.initiate_subscription_checkout(
            db, principal, SubscriptionCheckoutRequest(plan_code="therapist_annual_kes")
        )
        ob1 = chk1["obligation"]
        init1 = pay.initiate_payment(
            db,
            principal,
            PaymentInitiateRequest(
                obligation_id=ob1.id,
                provider_code="mpesa_c2b",
                phone_number="0712345678",
                amount=Decimal("2000.00"),
                currency="KES",
            ),
        )

        # Advance past sub1.current_period_end WITHOUT running lazy sweep
        clock["now"] = t0 + timedelta(days=15)
        db.refresh(sub1)
        assert sub1.status == "active"

        cb1 = MpesaCallbackPayload(
            Body=MpesaStkCallbackBody(
                stkCallback=MpesaStkCallback(
                    MerchantRequestID=init1["merchant_request_id"],
                    CheckoutRequestID=init1["checkout_request_id"],
                    ResultCode=0,
                    ResultDesc="Success",
                    CallbackMetadata=MpesaCallbackMetadata(
                        Item=[
                            MpesaCallbackMetadataItem(Name="Amount", Value=2000.0),
                            MpesaCallbackMetadataItem(Name="MpesaReceiptNumber", Value="RCP-UNSWEPT-OK-1"),
                        ]
                    ),
                )
            )
        )
        res1 = pay.process_mpesa_callback(db, cb1, raw_body=cb1.model_dump_json())
        assert res1["status"] == "completed"
        db.refresh(sub1)
        assert sub1.status == "expired"
        sub2 = svc.get_current_subscription(db, principal, auto_expire=False)
        assert sub2 is not None and sub2.id != sub1.id
        assert sub2.status == "active"
        assert to_utc(sub2.current_period_start) == clock["now"]
        assert to_utc(sub2.current_period_end) == clock["now"] + timedelta(days=365)

        # 2. POST /finance/subscriptions/activate path: uncancelled unswept elapsed sub2 -> new active sub3
        clock["now"] = clock["now"] + timedelta(days=100)
        chk2 = fin.initiate_subscription_checkout(
            db, principal, SubscriptionCheckoutRequest(plan_code="therapist_annual_kes")
        )
        ob2 = chk2["obligation"]
        assert ob2.target_id == sub2.id
        ob2.amount_paid = Decimal("2000.00")
        ob2.status = ObligationStatus.PAID.value
        pay2 = Payment(
            id=uuid.uuid4(),
            payment_reference="PAY-UNSWEPT-ACT-2",
            provider_id=provider_id,
            payer_user_id=principal.id,
            obligation_id=ob2.id,
            amount=Decimal("2000.00"),
            currency="KES",
            payment_purpose="subscription_payment",
            status="completed",
            provider_receipt_number="RCP-UNSWEPT-ACT-2",
        )
        db.add(pay2)
        db.flush()
        alloc2 = PaymentAllocation(
            id=uuid.uuid4(),
            payment_id=pay2.id,
            obligation_id=ob2.id,
            allocated_amount=Decimal("2000.00"),
            currency="KES",
        )
        db.add(alloc2)
        db.commit()

        # Advance past sub2.current_period_end WITHOUT running lazy sweep
        clock["now"] = to_utc(sub2.current_period_end) + timedelta(days=5)
        db.refresh(sub2)
        assert sub2.status == "active"

        app = create_app()
        app.dependency_overrides[get_db] = lambda: db
        app.dependency_overrides[get_current_principal] = lambda: principal
        app.dependency_overrides[require_active_principal] = lambda: principal
        tc = TestClient(app)
        try:
            resp = tc.post(
                "/api/v1/finance/subscriptions/activate",
                json={"plan_code": "therapist_annual_kes", "payment_allocation_id": str(alloc2.id)},
            )
            assert resp.status_code == 200, resp.text
            data = resp.json()["data"]
            assert data["status"] == "active"
            assert data["id"] != str(sub2.id)
            db.refresh(sub2)
            assert sub2.status == "expired"
            sub3 = svc.get_current_subscription(db, principal, auto_expire=False)
            assert sub3 is not None and str(sub3.id) == data["id"]
            assert to_utc(sub3.current_period_start) == clock["now"]
            assert to_utc(sub3.current_period_end) == clock["now"] + timedelta(days=365)
        finally:
            app.dependency_overrides.clear()
