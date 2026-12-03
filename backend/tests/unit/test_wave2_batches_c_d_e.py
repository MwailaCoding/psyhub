"""Wave 2 Comprehensive Test Suite: Batches C, D, E & Adversarial Bypass Verification.

Covers:
- Batch C: Authoritative server pricing, M-Pesa STK correlation & strict metadata validation,
  idempotent callback handling, atomic payment-to-subscription/programme/booking fulfilment,
  closed booking/internal-event/subscription-activation bypasses, fail-closed webhook secret.
- Batch D: Subscription lifecycle engine (checkout, payment-verified activation, non-shortening
  active renewal, historical preservation after expiry, boundary expiry, immediate/period-end
  cancellation, past_due gating, immutable SubscriptionEvent logging).
- Batch E: Effective-dated 10% commission rules, Option A gateway fee absorption on Account 5000
  without reducing therapist earnings, subscription revenue on Account 4100, refund reversals
  across earnings/ledger/entitlements, payout currency/cutoff filtering, Maker != Checker dual
  control, transactional outbox events, and three-way reconciliation accuracy.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.api.dependencies.auth import get_current_principal
from backend.app.api.dependencies.database import get_db
from backend.app.core.auth.dependencies import AuthenticatedPrincipal
from backend.app.core.config import MpesaConfig, get_settings
from backend.app.core.exceptions import (
    AuthenticationError,
    AuthorizationError,
    ConflictError,
    PsychHubAPIException,
    ValidationError,
)
from backend.app.factory import create_app
from backend.app.modules.bookings.router import router as bookings_router
from backend.app.modules.finance.router import router as finance_router
from backend.app.modules.finance.schemas import (
    PayoutBatchCreateRequest,
    ReconciliationRunRequest,
    SubscriptionActivateRequest,
    SubscriptionCancelRequest,
    SubscriptionCheckoutRequest,
)
from backend.app.modules.finance.service import FinanceService
from backend.app.modules.finance.subscription_service import SubscriptionLifecycleService
from backend.app.modules.marketplace.router import internal_marketplace_router
from backend.app.modules.payments.client import MpesaClient
from backend.app.modules.payments.router import router as payments_router
from backend.app.modules.payments.schemas import (
    MpesaCallbackMetadata,
    MpesaCallbackMetadataItem,
    MpesaCallbackPayload,
    MpesaStkCallback,
    MpesaStkCallbackBody,
    ObligationCreateRequest,
    PaymentInitiateRequest,
    RefundCreateRequest,
)
from backend.app.modules.payments.service import PaymentService
from backend.app.modules.professionals.eligibility import require_active_therapist_subscription
from psychhub_db.core.base import Base
import psychhub_db.models  # noqa: F401
from psychhub_db.models.bookings import Booking, SlotReservation
from psychhub_db.models.events import OutboxEvent
from psychhub_db.models.finance import (
    LedgerAccount,
    LedgerEntry,
    LedgerTransaction,
    Payout,
)
from psychhub_db.models.identity import User
from psychhub_db.models.marketplace import Enrolment, Programme
from psychhub_db.models.payments import (
    CommissionRule,
    FinancialObligation,
    Payment,
    PaymentAllocation,
    PaymentProvider,
    ProfessionalEarning,
    ProfessionalSubscription,
    ProviderEvent,
    SubscriptionEvent,
    SubscriptionPlan,
)
from psychhub_db.models.professionals import (
    ProfessionalAuthorization,
    ProfessionalProfile,
    ProfessionalService,
)


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_connection, _):
        cur = dbapi_connection.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine)
    session = SessionLocal()

    for code, name, atype, nbal in [
        ("1000", "Cash & Payment Clearing", "asset", "debit"),
        ("1100", "Accounts Receivable - Clients", "asset", "debit"),
        ("2000", "Accounts Payable - Professionals", "liability", "credit"),
        ("2100", "Customer Unearned Revenue / Escrow", "liability", "credit"),
        ("4000", "Platform Commission Revenue", "revenue", "credit"),
        ("4100", "Subscription Revenue", "revenue", "credit"),
        ("5000", "Payment Gateway Processing Fees", "expense", "debit"),
        ("5100", "Refunds & Adjustments Expense", "expense", "debit"),
    ]:
        session.add(
            LedgerAccount(
                id=uuid.uuid4(),
                account_code=code,
                account_name=name,
                account_type=atype,
                normal_balance=nbal,
                currency="KES",
                is_active=True,
            )
        )

    session.add(
        PaymentProvider(
            id=uuid.uuid4(),
            code="mpesa_c2b",
            name="Safaricom M-Pesa",
            provider_type="mobile_money",
            is_active=True,
        )
    )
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
    session.add(
        SubscriptionPlan(
            id=uuid.uuid4(),
            plan_code="basic_pro",
            name="Legacy Basic Pro",
            billing_interval="monthly",
            price=Decimal("2500.00"),
            currency="KES",
            is_active=False,
        )
    )
    now = datetime.now(timezone.utc)
    session.add(
        CommissionRule(
            id=uuid.uuid4(),
            rule_name="standard_session_commission",
            target_type="session",
            percentage_rate=Decimal("10.00"),
            fixed_fee=Decimal("0.00"),
            currency="KES",
            effective_from=now - timedelta(days=30),
            is_active=True,
        )
    )
    session.add(
        CommissionRule(
            id=uuid.uuid4(),
            rule_name="standard_programme_commission",
            target_type="programme",
            percentage_rate=Decimal("10.00"),
            fixed_fee=Decimal("0.00"),
            currency="KES",
            effective_from=now - timedelta(days=30),
            is_active=True,
        )
    )
    session.commit()
    yield session
    session.close()


def _create_therapist(db: Session, email_prefix: str = "pro"):
    u = User(
        id=uuid.uuid4(),
        email=f"{email_prefix}_{uuid.uuid4().hex[:8]}@psychhub.ke",
        password_hash="hash",
        account_status="active",
        email_verified=True,
    )
    db.add(u)
    db.flush()
    prof = ProfessionalProfile(
        id=uuid.uuid4(),
        user_id=u.id,
        professional_title="Clinical Psychologist",
        bio="Specialist",
        default_hourly_rate=Decimal("5000.00"),
        currency="KES",
        is_published=True,
    )
    db.add(prof)
    db.flush()
    auth = ProfessionalAuthorization(
        id=uuid.uuid4(),
        professional_profile_id=prof.id,
        authorization_status="authorized",
        authorized_by_user_id=u.id,
        authorized_at=datetime.now(timezone.utc) - timedelta(days=1),
        expires_at=datetime.now(timezone.utc) + timedelta(days=365),
    )
    db.add(auth)
    db.commit()
    principal = AuthenticatedPrincipal(
        id=u.id,
        email=u.email,
        roles=["professional"],
        permissions={"earnings:read:self"},
    )
    return u, principal, prof


def _create_user(db: Session, role: str = "client"):
    u = User(
        id=uuid.uuid4(),
        email=f"{role}_{uuid.uuid4().hex[:8]}@psychhub.ke",
        password_hash="hash",
        account_status="active",
        email_verified=True,
    )
    db.add(u)
    db.commit()
    return u, AuthenticatedPrincipal(
        id=u.id,
        email=u.email,
        roles=[role],
        permissions=set(),
    )


def _stk_callback(
    checkout_id: str,
    *,
    result_code: int = 0,
    result_desc: str = "Success",
    amount: object = 2000.0,
    receipt: object = "RCP123456",
    gateway_fee: object = None,
    merchant_id: str = "MR-001",
) -> MpesaCallbackPayload:
    items = []
    if amount is not None:
        items.append(MpesaCallbackMetadataItem(Name="Amount", Value=amount))
    if receipt is not None:
        items.append(MpesaCallbackMetadataItem(Name="MpesaReceiptNumber", Value=receipt))
    if gateway_fee is not None:
        items.append(MpesaCallbackMetadataItem(Name="GatewayFee", Value=gateway_fee))
    return MpesaCallbackPayload(
        Body=MpesaStkCallbackBody(
            stkCallback=MpesaStkCallback(
                MerchantRequestID=merchant_id,
                CheckoutRequestID=checkout_id,
                ResultCode=result_code,
                ResultDesc=result_desc,
                CallbackMetadata=MpesaCallbackMetadata(Item=items) if items else None,
            )
        )
    )


def _settle_subscription(db: Session, principal: AuthenticatedPrincipal, receipt: str, gw_fee=None):
    fin = FinanceService()
    pay = PaymentService()
    co = fin.initiate_subscription_checkout(db, principal, SubscriptionCheckoutRequest())
    ob = co["obligation"]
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
    cb = _stk_callback(
        init["checkout_request_id"],
        amount=2000.0,
        receipt=receipt,
        gateway_fee=gw_fee,
    )
    res = pay.process_mpesa_callback(db, cb, raw_body=cb.model_dump_json())
    return co, init, res


class TestBatchCPaymentCorrelationAndBypasses:
    """Batch C: correlation, metadata validation, webhook fail-closed, bypass closures."""

    def test_unpaid_subscription_activation_and_price_tampering_blocked(self, db_session: Session):
        _, principal, prof = _create_therapist(db_session)
        fin = FinanceService()
        pay = PaymentService()

        # 1. Direct unpaid activation blocked (402)
        with pytest.raises(PsychHubAPIException) as exc:
            fin.activate_subscription(
                db_session,
                principal,
                SubscriptionActivateRequest(plan_code="therapist_annual_kes"),
            )
        assert exc.value.status_code == 402

        # 2. Tampered obligation amount_due rejected
        with pytest.raises(ValidationError):
            pay.create_obligation(
                db_session,
                principal,
                ObligationCreateRequest(
                    obligation_type="subscription_payment",
                    target_type="subscription",
                    target_id=prof.id,
                    amount_due=Decimal("50.00"),
                    currency="KES",
                    due_date=datetime.now(timezone.utc) + timedelta(hours=1),
                ),
            )

        # 3. Tampered initiate_payment amount rejected
        co = fin.initiate_subscription_checkout(db_session, principal, SubscriptionCheckoutRequest())
        with pytest.raises(ValidationError):
            pay.initiate_payment(
                db_session,
                principal,
                PaymentInitiateRequest(
                    obligation_id=co["obligation"].id,
                    provider_code="mpesa_c2b",
                    phone_number="0712345678",
                    amount=Decimal("100.00"),
                    currency="KES",
                ),
            )

    def test_cross_user_payment_hijack_and_stk_correlation(self, db_session: Session):
        """Callback must correlate strictly by checkout_request_id, never grab latest payment."""
        _, p1, prof1 = _create_therapist(db_session, "pro1")
        _, p2, prof2 = _create_therapist(db_session, "pro2")
        fin = FinanceService()
        pay = PaymentService()

        # Therapist 1 initiates FIRST, Therapist 2 initiates SECOND (newer created_at)
        co1 = fin.initiate_subscription_checkout(db_session, p1, SubscriptionCheckoutRequest())
        init1 = pay.initiate_payment(
            db_session,
            p1,
            PaymentInitiateRequest(
                obligation_id=co1["obligation"].id,
                provider_code="mpesa_c2b",
                phone_number="0711111111",
                amount=Decimal("2000.00"),
                currency="KES",
            ),
        )
        co2 = fin.initiate_subscription_checkout(db_session, p2, SubscriptionCheckoutRequest())
        init2 = pay.initiate_payment(
            db_session,
            p2,
            PaymentInitiateRequest(
                obligation_id=co2["obligation"].id,
                provider_code="mpesa_c2b",
                phone_number="0722222222",
                amount=Decimal("2000.00"),
                currency="KES",
            ),
        )

        # Deliver callback specifically for Therapist 1's CheckoutRequestID!
        cb1 = _stk_callback(init1["checkout_request_id"], amount=2000.0, receipt="RCP-PRO1-01")
        res1 = pay.process_mpesa_callback(db_session, cb1, raw_body=cb1.model_dump_json())
        assert res1["status"] == "completed"
        assert res1["payment_id"] == init1["payment_id"]

        # Only Therapist 1 is active; Therapist 2 remains pending!
        assert fin.get_current_subscription(db_session, p1) is not None
        assert fin.get_current_subscription(db_session, p2) is None
        p2_payment = db_session.get(Payment, init2["payment_id"])
        assert p2_payment.status == "pending"

        # Therapist 2 cannot hijack Therapist 1's settled PaymentAllocation
        alloc1 = db_session.execute(
            select(PaymentAllocation).where(PaymentAllocation.payment_id == init1["payment_id"])
        ).scalar_one()
        with pytest.raises(AuthorizationError):
            fin.activate_subscription(
                db_session,
                p2,
                SubscriptionActivateRequest(
                    plan_code="therapist_annual_kes",
                    payment_allocation_id=alloc1.id,
                ),
            )

        # Unmatched CheckoutRequestID returns error cleanly without settling P2
        unknown_cb = _stk_callback("ws_CO_NONEXISTENT_999", amount=2000.0, receipt="RCP-GHOST")
        err_res = pay.process_mpesa_callback(db_session, unknown_cb, raw_body=unknown_cb.model_dump_json())
        assert err_res["status"] == "error"
        db_session.refresh(p2_payment)
        assert p2_payment.status == "pending"

    def test_callback_metadata_validation_and_idempotency(self, db_session: Session):
        _, principal, _ = _create_therapist(db_session)
        fin = FinanceService()
        pay = PaymentService()
        co = fin.initiate_subscription_checkout(db_session, principal, SubscriptionCheckoutRequest())
        init = pay.initiate_payment(
            db_session,
            principal,
            PaymentInitiateRequest(
                obligation_id=co["obligation"].id,
                provider_code="mpesa_c2b",
                phone_number="0712345678",
                amount=Decimal("2000.00"),
                currency="KES",
            ),
        )
        cid = init["checkout_request_id"]

        # Missing MpesaReceiptNumber rejected (no fabricated receipt)
        cb_no_rcp = _stk_callback(cid, amount=2000.0, receipt=None)
        with pytest.raises(ValidationError):
            pay.process_mpesa_callback(db_session, cb_no_rcp, raw_body=cb_no_rcp.model_dump_json())

        # Partial / mismatched Amount rejected
        cb_wrong_amt = _stk_callback(cid, amount=500.0, receipt="RCP-UNDERPAID")
        with pytest.raises(ValidationError):
            pay.process_mpesa_callback(db_session, cb_wrong_amt, raw_body=cb_wrong_amt.model_dump_json())
        assert fin.get_current_subscription(db_session, principal) is None

        # Valid callback settles once; replay does NOT mutate original ProviderEvent.processing_status
        cb_ok = _stk_callback(cid, amount=2000.0, receipt="RCP-VALID-777")
        res1 = pay.process_mpesa_callback(db_session, cb_ok, raw_body=cb_ok.model_dump_json())
        assert res1["status"] == "completed"

        res2 = pay.process_mpesa_callback(db_session, cb_ok, raw_body=cb_ok.model_dump_json())
        assert res2["status"] == "duplicate"
        ev = db_session.execute(
            select(ProviderEvent).where(ProviderEvent.event_id == cid)
        ).scalar_one()
        assert ev.processing_status == "processed"

        # Late failure callback (ResultCode=1032) MUST NOT downgrade completed payment
        cb_late_fail = _stk_callback(cid, result_code=1032, result_desc="Late timeout", amount=None, receipt=None)
        res_late = pay.process_mpesa_callback(db_session, cb_late_fail, raw_body=cb_late_fail.model_dump_json())
        assert res_late["status"] == "duplicate"
        assert db_session.get(Payment, init["payment_id"]).status == "completed"

    def test_webhook_secret_fail_closed_when_not_mock_mode(self, db_session: Session):
        pay = PaymentService()
        cb = _stk_callback("ws_CO_TEST_SECRET", amount=2000.0, receipt="RCP-SEC")
        with patch.object(MpesaClient, "is_mock_mode", new=False):
            with pytest.raises(AuthenticationError):
                pay.process_mpesa_callback(db_session, cb, raw_body=cb.model_dump_json(), secret=None)

    def test_downstream_fulfilment_failure_rolls_back_atomically(self, db_session: Session):
        _, principal, _ = _create_therapist(db_session)
        fin = FinanceService()
        pay = PaymentService()
        co = fin.initiate_subscription_checkout(db_session, principal, SubscriptionCheckoutRequest())
        init = pay.initiate_payment(
            db_session,
            principal,
            PaymentInitiateRequest(
                obligation_id=co["obligation"].id,
                provider_code="mpesa_c2b",
                phone_number="0712345678",
                amount=Decimal("2000.00"),
                currency="KES",
            ),
        )
        cb = _stk_callback(init["checkout_request_id"], amount=2000.0, receipt="RCP-ATOMIC-FAIL")

        with patch.object(
            SubscriptionLifecycleService,
            "activate_or_renew_from_payment",
            side_effect=RuntimeError("Simulated downstream activation crash"),
        ):
            with pytest.raises(RuntimeError):
                pay.process_mpesa_callback(db_session, cb, raw_body=cb.model_dump_json())
        db_session.rollback()

        # Payment, Allocation, and Ledger MUST all be rolled back cleanly
        p = db_session.get(Payment, init["payment_id"])
        assert p.status == "pending"
        assert db_session.scalar(select(func.count(PaymentAllocation.id))) == 0
        assert db_session.scalar(select(func.count(LedgerTransaction.id))) == 0

    def test_api_bypasses_closed_for_booking_confirm_and_internal_marketplace(self, db_session: Session):
        _, pro_p, prof = _create_therapist(db_session)
        _settle_subscription(db_session, pro_p, "RCP-PRO-ELIG-1")
        client_u, client_p = _create_user(db_session, "client")

        svc = ProfessionalService(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            title="Consultation",
            description="60-min consultation",
            service_type="individual_therapy",
            duration_minutes=60,
            price=Decimal("3000.00"),
            currency="KES",
            is_active=True,
        )
        db_session.add(svc)
        db_session.flush()
        now = datetime.now(timezone.utc)
        res = SlotReservation(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            client_user_id=client_u.id,
            service_id=svc.id,
            start_time=now + timedelta(days=3),
            end_time=now + timedelta(days=3, hours=1),
            expires_at=now + timedelta(minutes=15),
            status="reserved",
        )
        db_session.add(res)
        db_session.flush()
        booking = Booking(
            id=uuid.uuid4(),
            booking_reference=f"BK-{uuid.uuid4().hex[:8].upper()}",
            client_user_id=client_u.id,
            professional_profile_id=prof.id,
            service_id=svc.id,
            slot_reservation_id=res.id,
            start_time=res.start_time,
            end_time=res.end_time,
            price_snapshot=Decimal("3000.00"),
            currency_snapshot="KES",
            booking_type="direct_booking",
            status="pending_payment",
        )
        db_session.add(booking)
        db_session.commit()

        app: FastAPI = create_app()
        app.include_router(bookings_router, prefix="/api/v1")
        app.include_router(internal_marketplace_router, prefix="/api/v1")

        def _get_db():
            yield db_session

        app.dependency_overrides[get_db] = _get_db
        app.dependency_overrides[get_current_principal] = lambda: client_p
        tc = TestClient(app)

        # Paid booking confirm without settled payment must return 402
        resp = tc.post(
            f"/api/v1/bookings/{booking.id}/confirm",
            json={"payment_settlement_reference": "FORGED_MPESA_999"},
        )
        assert resp.status_code == 402

        # Client calling internal marketplace event must return 403
        int_resp = tc.post(
            "/api/v1/internal/marketplace/events/payment-allocated",
            json={
                "payment_allocation_id": str(uuid.uuid4()),
                "payer_user_id": str(client_u.id),
                "target_entity_type": "programme_enrolment",
                "target_entity_id": str(uuid.uuid4()),
                "allocated_amount": "4000.00",
                "currency": "KES",
            },
        )
        assert int_resp.status_code == 403


class TestBatchDSubscriptionLifecycle:
    """Batch D: inactive plans rejected, renewal non-shortening, expiry & cancellation."""

    def test_inactive_plan_rejected_and_active_renewal_extends_end_date(self, db_session: Session):
        _, principal, prof = _create_therapist(db_session)
        fin = FinanceService()

        # Inactive monthly plan cannot be checked out
        with pytest.raises(ValidationError):
            fin.initiate_subscription_checkout(
                db_session, principal, SubscriptionCheckoutRequest(plan_code="basic_pro")
            )

        # First paid annual activation grants 365 days
        _settle_subscription(db_session, principal, "RCP-ACT-1")
        sub1 = fin.get_current_subscription(db_session, principal)
        assert sub1 is not None
        first_end = sub1.current_period_end

        # Renew while still active -> extends from current_period_end (+365d -> ~730d)
        _settle_subscription(db_session, principal, "RCP-REN-2")
        sub2 = fin.get_current_subscription(db_session, principal)
        assert sub2.id == sub1.id
        delta_extended = sub2.current_period_end - first_end
        assert delta_extended.days == 365

        events = list(
            db_session.scalars(
                select(SubscriptionEvent)
                .where(SubscriptionEvent.subscription_id == sub1.id)
                .order_by(SubscriptionEvent.created_at.asc())
            ).all()
        )
        assert [e.event_type for e in events] == ["created_pending", "activated", "renewed"]

    def test_boundary_expiry_preserves_history_and_cancellation_modes(self, db_session: Session):
        _, principal, prof = _create_therapist(db_session)
        fin = FinanceService()
        lifecycle = SubscriptionLifecycleService()

        _settle_subscription(db_session, principal, "RCP-EXP-1")
        sub = fin.get_current_subscription(db_session, principal)

        # Force period end == now (exclusive boundary: current_period_end <= now -> expired)
        now = datetime.now(timezone.utc)
        sub.current_period_start = now - timedelta(days=365)
        sub.current_period_end = now
        db_session.commit()

        assert fin.get_current_subscription(db_session, principal) is None
        db_session.refresh(sub)
        assert sub.status == "expired"

        # Renew after expiry creates a fresh active row while preserving historical expired row
        _settle_subscription(db_session, principal, "RCP-REACT-2")
        sub_new = fin.get_current_subscription(db_session, principal)
        assert sub_new is not None
        assert sub_new.id != sub.id
        db_session.refresh(sub)
        assert sub.status == "expired"

        # Period-end cancel keeps access until period end; immediate cancel revokes right away
        sub_sched = fin.cancel_subscription(
            db_session, principal, SubscriptionCancelRequest(immediate=False, reason="Switching later")
        )
        assert sub_sched.cancel_at_period_end is True
        assert sub_sched.status == "active"
        assert require_active_therapist_subscription(db_session, prof.id).id == sub_new.id

        sub_imm = fin.cancel_subscription(
            db_session, principal, SubscriptionCancelRequest(immediate=True, reason="Stop now")
        )
        assert sub_imm.status == "cancelled"
        assert fin.get_current_subscription(db_session, principal) is None

        # Re-activate cleanly then test past_due revocation
        _settle_subscription(db_session, principal, "RCP-PASTDUE-3")
        sub_pd = fin.get_current_subscription(db_session, principal)
        lifecycle.mark_past_due(db_session, sub_pd.id)
        assert fin.get_current_subscription(db_session, principal) is None


class TestBatchECommissionsLedgerPayoutsRecon:
    """Batch E: absorbed fees, GL 4100/5000, refund reversals, Maker!=Checker, recon."""

    def test_programme_settlement_absorbed_gateway_fee_and_refund_reversal(self, db_session: Session):
        pro_u, pro_p, prof = _create_therapist(db_session)
        now = datetime.now(timezone.utc)
        plan = db_session.execute(
            select(SubscriptionPlan).where(SubscriptionPlan.plan_code == "therapist_annual_kes")
        ).scalar_one()
        db_session.add(
            ProfessionalSubscription(
                id=uuid.uuid4(),
                professional_profile_id=prof.id,
                plan_id=plan.id,
                status="active",
                current_period_start=now - timedelta(days=1),
                current_period_end=now + timedelta(days=364),
            )
        )
        db_session.flush()
        _, learner_p = _create_user(db_session, "client")
        _, maker_p = _create_user(db_session, "finance_manager")
        _, checker_p = _create_user(db_session, "finance_manager")
        pay = PaymentService()
        fin = FinanceService()

        prog = Programme(
            id=uuid.uuid4(),
            creator_profile_id=prof.id,
            title="Mindfulness CBT",
            slug=f"mindfulness-cbt-{uuid.uuid4().hex[:6]}",
            summary="Structured course",
            description="Structured CBT programme.",
            pricing_type="paid",
            price=Decimal("5000.00"),
            currency="KES",
            publication_status="published",
        )
        db_session.add(prog)
        db_session.commit()

        ob = pay.create_obligation(
            db_session,
            learner_p,
            ObligationCreateRequest(
                obligation_type="programme_purchase",
                target_type="programme",
                target_id=prog.id,
                amount_due=Decimal("5000.00"),
                currency="KES",
                due_date=datetime.now(timezone.utc) + timedelta(hours=2),
            ),
        )
        init = pay.initiate_payment(
            db_session,
            learner_p,
            PaymentInitiateRequest(
                obligation_id=ob.id,
                provider_code="mpesa_c2b",
                phone_number="0712345678",
                amount=Decimal("5000.00"),
                currency="KES",
            ),
        )
        # Settle with GatewayFee=75.00 absorbed by PsychHub (Option A)
        cb = _stk_callback(
            init["checkout_request_id"],
            amount=5000.0,
            receipt="RCP-PROG-5000",
            gateway_fee=75.0,
        )
        res = pay.process_mpesa_callback(db_session, cb, raw_body=cb.model_dump_json())
        assert res["status"] == "completed"

        # Verify Option A earning: 10% commission = 500, processing_fee = 0, net = 4500
        earning = db_session.execute(select(ProfessionalEarning)).scalar_one()
        assert earning.gross_amount == Decimal("5000.00")
        assert earning.platform_commission == Decimal("500.00")
        assert earning.processing_fee == Decimal("0.00")
        assert earning.net_earning == Decimal("4500.00")

        # Verify Account 5000 debited 75.00 & Enrolment activated atomically
        acc_5000 = db_session.execute(select(LedgerAccount).where(LedgerAccount.account_code == "5000")).scalar_one()
        gw_entry = db_session.execute(select(LedgerEntry).where(LedgerEntry.account_id == acc_5000.id)).scalar_one()
        assert gw_entry.entry_type == "debit"
        assert gw_entry.amount == Decimal("75.00")
        enr = db_session.execute(select(Enrolment).where(Enrolment.programme_id == prog.id)).scalar_one()
        assert enr.status == "active"

        # Full refund reverses earning, posts balanced Dr 4000 (500) + Dr 2000 (4500) / Cr 1000 (5000),
        # marks payment refunded, and revokes Enrolment!
        alloc = db_session.execute(select(PaymentAllocation)).scalar_one()
        refund = pay.create_refund(
            db_session,
            checker_p,
            RefundCreateRequest(
                payment_id=init["payment_id"],
                payment_allocation_id=alloc.id,
                amount=Decimal("5000.00"),
                currency="KES",
                refund_type="full",
                reason="Programme refund request",
            ),
        )
        assert refund.status == "completed"
        db_session.refresh(earning)
        db_session.refresh(enr)
        assert earning.status == "reversed"
        assert enr.status == "revoked"
        assert db_session.get(Payment, init["payment_id"]).status == "refunded"

        # Verify reversed refund cannot be batched into a payout!
        with pytest.raises(ValidationError):
            fin.create_payout_batch(
                db_session, maker_p, PayoutBatchCreateRequest(professional_profile_id=prof.id)
            )

    def test_maker_cannot_approve_own_payout_and_recon_balanced(self, db_session: Session):
        _, pro_p, prof = _create_therapist(db_session)
        _settle_subscription(db_session, pro_p, "RCP-SUB-GL")
        _, learner_p = _create_user(db_session, "client")
        _, maker_p = _create_user(db_session, "finance_manager")
        _, checker_p = _create_user(db_session, "finance_manager")
        fin = FinanceService()
        pay = PaymentService()

        # Verify subscription revenue posted to Account 4100 (+2,000 KES)
        acc_4100 = db_session.execute(select(LedgerAccount).where(LedgerAccount.account_code == "4100")).scalar_one()
        sub_rev_entry = db_session.execute(select(LedgerEntry).where(LedgerEntry.account_id == acc_4100.id)).scalar_one()
        assert sub_rev_entry.entry_type == "credit"
        assert sub_rev_entry.amount == Decimal("2000.00")

        # Settle a real session booking (1,000 KES) -> Cash +1,000, Earning net=900
        svc = ProfessionalService(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            title="Brief Consultation",
            description="Session",
            service_type="individual_therapy",
            duration_minutes=45,
            price=Decimal("1000.00"),
            currency="KES",
            is_active=True,
        )
        db_session.add(svc)
        db_session.flush()
        now = datetime.now(timezone.utc)
        res = SlotReservation(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            client_user_id=learner_p.id,
            service_id=svc.id,
            start_time=now + timedelta(days=2),
            end_time=now + timedelta(days=2, hours=1),
            expires_at=now + timedelta(minutes=15),
            status="reserved",
        )
        db_session.add(res)
        db_session.flush()
        booking = Booking(
            id=uuid.uuid4(),
            booking_reference=f"BK-{uuid.uuid4().hex[:8].upper()}",
            client_user_id=learner_p.id,
            professional_profile_id=prof.id,
            service_id=svc.id,
            slot_reservation_id=res.id,
            start_time=res.start_time,
            end_time=res.end_time,
            price_snapshot=Decimal("1000.00"),
            currency_snapshot="KES",
            booking_type="direct_booking",
            status="pending_payment",
        )
        db_session.add(booking)
        db_session.commit()

        ob = pay.create_obligation(
            db_session,
            learner_p,
            ObligationCreateRequest(
                obligation_type="session_payment",
                target_type="session",
                target_id=booking.id,
                amount_due=Decimal("1000.00"),
                currency="KES",
                due_date=now + timedelta(hours=1),
            ),
        )
        init = pay.initiate_payment(
            db_session,
            learner_p,
            PaymentInitiateRequest(
                obligation_id=ob.id,
                provider_code="mpesa_c2b",
                phone_number="0712345678",
                amount=Decimal("1000.00"),
                currency="KES",
            ),
        )
        cb = _stk_callback(init["checkout_request_id"], amount=1000.0, receipt="RCP-SESS-1000")
        pay.process_mpesa_callback(db_session, cb, raw_body=cb.model_dump_json())

        payout = fin.create_payout_batch(
            db_session, maker_p, PayoutBatchCreateRequest(professional_profile_id=prof.id)
        )
        assert payout.created_by_user_id == maker_p.id
        assert payout.total_amount == Decimal("900.00")

        # Same maker attempting approve raises AuthorizationError
        with pytest.raises(AuthorizationError):
            fin.approve_payout_batch(db_session, maker_p, payout.id)

        # Distinct checker succeeds and persists OutboxEvent via FallbackTransactionalOutboxService
        approved = fin.approve_payout_batch(db_session, checker_p, payout.id)
        assert approved.status == "processing"
        assert approved.approved_by_user_id == checker_p.id

        settled = fin.confirm_payout_settlement(db_session, checker_p, payout.id, "B2C-REC-991")
        assert settled.status == "completed"
        outbox_types = set(db_session.scalars(select(OutboxEvent.event_type)).all())
        assert {"payment.fulfilled", "payout.processing", "payout.settled"}.issubset(outbox_types)

        # Three-way net cash recon: +2000 (sub) +1000 (session) -900 (payout) = 2100.00
        recon = fin.run_reconciliation(
            db_session,
            checker_p,
            ReconciliationRunRequest(
                period_start=now - timedelta(hours=1),
                period_end=now + timedelta(hours=1),
                currency="KES",
            ),
        )
        assert recon.expected_total == Decimal("2100.00")
        assert recon.actual_total == Decimal("2100.00")
        assert recon.discrepancy == Decimal("0.00")
        assert recon.status == "balanced"

