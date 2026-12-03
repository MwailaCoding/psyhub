"""Unit & Invariant Tests for Group E Finance, Ledger, Subscriptions & Payouts."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.core.auth.dependencies import AuthenticatedPrincipal
from backend.app.core.exceptions import (
    AuthorizationError,
    ConflictError,
    NotFoundError,
    ValidationError,
)
from backend.app.modules.finance.schemas import (
    CommissionCalculateRequest,
    PayoutBatchCreateRequest,
    ReconciliationRunRequest,
    SubscriptionActivateRequest,
)
from backend.app.modules.finance.service import FinanceService
from psychhub_db.core.base import Base
import psychhub_db.models  # noqa: F401
from psychhub_db.models.finance import (
    LedgerAccount,
    LedgerEntry,
    LedgerTransaction,
    Payout,
    PayoutItem,
    ReconciliationRecord,
)
from psychhub_db.models.identity import User
from psychhub_db.models.payments import (
    CommissionRule,
    Payment,
    PaymentAllocation,
    PaymentProvider,
    ProfessionalEarning,
    ProfessionalSubscription,
    SubscriptionPlan,
)
from psychhub_db.models.professionals import ProfessionalCategory, ProfessionalProfile


@pytest.fixture
def db_session():
    """Isolated in-memory SQLite database session."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine)
    session = SessionLocal()

    # Seed basic accounts
    accounts = [
        ("1000", "Cash & Payment Clearing", "asset", "debit"),
        ("2000", "Accounts Payable - Professionals", "liability", "credit"),
        ("2100", "Customer Unearned Revenue / Escrow", "liability", "credit"),
        ("4000", "Platform Commission Revenue", "revenue", "credit"),
        ("4100", "Subscription Revenue", "revenue", "credit"),
        ("5000", "Payment Gateway Processing Fees", "expense", "debit"),
        ("5100", "Refunds & Adjustments Expense", "expense", "debit"),
    ]
    for code, name, atype, nbal in accounts:
        acc = LedgerAccount(
            id=uuid.uuid4(),
            account_code=code,
            account_name=name,
            account_type=atype,
            normal_balance=nbal,
            currency="KES",
            is_active=True,
        )
        session.add(acc)

    # Seed subscription plans (Single active approved plan + inactive legacy)
    session.add(
        SubscriptionPlan(
            id=uuid.uuid4(),
            plan_code="therapist_annual_kes",
            name="Annual Therapist Subscription",
            billing_interval="annual",
            price=Decimal("2000.00"),
            currency="KES",
            features="Annual platform access, directory listing, booking enablement, and programme publishing (365 days).",
            is_active=True,
        )
    )
    legacy_plans = [
        ("basic_pro", "Professional Basic", Decimal("2500.00")),
        ("standard_pro", "Professional Standard", Decimal("5000.00")),
        ("premium_pro", "Professional Premium", Decimal("9000.00")),
    ]
    for code, name, price in legacy_plans:
        p = SubscriptionPlan(
            id=uuid.uuid4(),
            plan_code=code,
            name=name,
            billing_interval="monthly",
            price=price,
            currency="KES",
            is_active=False,
        )
        session.add(p)

    # Seed commission rules (Uniform 10% platform commission)
    session.add(
        CommissionRule(
            id=uuid.uuid4(),
            rule_name="standard_session",
            target_type="session",
            percentage_rate=Decimal("10.00"),
            fixed_fee=Decimal("0.00"),
            currency="KES",
            effective_from=datetime.now(timezone.utc),
            is_active=True,
        )
    )
    session.add(
        CommissionRule(
            id=uuid.uuid4(),
            rule_name="standard_programme",
            target_type="programme",
            percentage_rate=Decimal("10.00"),
            fixed_fee=Decimal("0.00"),
            currency="KES",
            effective_from=datetime.now(timezone.utc),
            is_active=True,
        )
    )

    session.commit()
    yield session
    session.close()


@pytest.fixture
def professional_user(db_session):
    u = User(
        id=uuid.uuid4(),
        email="dr.jane@wellness.co.ke",
        password_hash="mock_hash",
        account_status="active",
        email_verified=True,
    )
    db_session.add(u)
    db_session.flush()

    cat = ProfessionalCategory(
        id=uuid.uuid4(),
        code="psychologist",
        name="Clinical Psychologist",
        description="Mental health professional",
        requires_licensing=True,
        is_active=True,
    )
    db_session.add(cat)
    db_session.flush()

    prof = ProfessionalProfile(
        id=uuid.uuid4(),
        user_id=u.id,
        professional_title="Clinical Psychologist",
        bio="Licensed psychologist",
        default_hourly_rate=Decimal("3000.00"),
        currency="KES",
        is_published=True,
    )
    db_session.add(prof)
    db_session.commit()

    return AuthenticatedPrincipal(
        id=u.id,
        email=u.email,
        roles=["professional"],
        permissions={"earnings:read:self"},
    ), prof


@pytest.fixture
def maker_principal(db_session):
    u = User(
        id=uuid.uuid4(),
        email="maker@finance.psychhub.ke",
        password_hash="mock_hash",
        account_status="active",
        email_verified=True,
    )
    db_session.add(u)
    db_session.commit()
    return AuthenticatedPrincipal(
        id=u.id,
        email=u.email,
        roles=["finance_manager"],
        permissions={"payout:batch:approve", "finance:ledger:read"},
    )


@pytest.fixture
def checker_principal(db_session):
    u = User(
        id=uuid.uuid4(),
        email="checker@finance.psychhub.ke",
        password_hash="mock_hash",
        account_status="active",
        email_verified=True,
    )
    db_session.add(u)
    db_session.commit()
    return AuthenticatedPrincipal(
        id=u.id,
        email=u.email,
        roles=["finance_manager"],
        permissions={"payout:batch:approve", "finance:ledger:read"},
    )


class TestSubscriptionPlansAndActivation:
    """Verifies professional subscription catalog and activation."""

    def test_list_subscription_plans(self, db_session):
        service = FinanceService()
        plans = service.list_subscription_plans(db_session)
        assert len(plans) == 1
        assert plans[0].plan_code == "therapist_annual_kes"
        assert plans[0].price == Decimal("2000.00")
        assert plans[0].billing_interval == "annual"

    def test_activate_subscription(self, db_session, professional_user):
        from backend.app.modules.finance.schemas import SubscriptionCheckoutRequest
        from backend.app.modules.payments.schemas import (
            MpesaCallbackMetadata,
            MpesaCallbackMetadataItem,
            MpesaCallbackPayload,
            MpesaStkCallback,
            MpesaStkCallbackBody,
            PaymentInitiateRequest,
        )
        from backend.app.modules.payments.service import PaymentService

        service = FinanceService()
        payment_service = PaymentService()
        principal, prof = professional_user

        # Unpaid direct activation must fail closed (402)
        with pytest.raises(Exception) as exc:
            service.activate_subscription(
                db_session,
                principal,
                SubscriptionActivateRequest(plan_code="therapist_annual_kes"),
            )
        assert "PAYMENT_REQUIRED_FOR_SUBSCRIPTION" in str(exc.value)

        # Complete full checkout -> STK push -> M-Pesa callback flow
        checkout = service.initiate_subscription_checkout(
            db_session, principal, SubscriptionCheckoutRequest(plan_code="therapist_annual_kes")
        )
        init_res = payment_service.initiate_payment(
            db_session,
            principal,
            PaymentInitiateRequest(
                obligation_id=checkout["obligation"].id,
                provider_code="mpesa_c2b",
                phone_number="0712345678",
                amount=Decimal("2000.00"),
                currency="KES",
            ),
        )
        cb_payload = MpesaCallbackPayload(
            Body=MpesaStkCallbackBody(
                stkCallback=MpesaStkCallback(
                    MerchantRequestID="MR-SUB-01",
                    CheckoutRequestID=init_res["checkout_request_id"],
                    ResultCode=0,
                    ResultDesc="Success",
                    CallbackMetadata=MpesaCallbackMetadata(
                        Item=[
                            MpesaCallbackMetadataItem(Name="Amount", Value=2000.0),
                            MpesaCallbackMetadataItem(Name="MpesaReceiptNumber", Value="SUBRCP001"),
                        ]
                    ),
                )
            )
        )
        payment_service.process_mpesa_callback(
            db_session, cb_payload, raw_body=cb_payload.model_dump_json()
        )

        # Retrieve active subscription
        current = service.get_current_subscription(db_session, principal)
        assert current is not None
        assert current.status == "active"
        assert current.professional_profile_id == prof.id
        assert current.payment_allocation_id is not None
        assert (current.current_period_end - current.current_period_start).days >= 365


class TestCommissionCalculation:
    """Verifies platform commission rules and Decimal rounding accuracy."""

    def test_session_commission_10_percent(self, db_session):
        service = FinanceService()
        req = CommissionCalculateRequest(
            target_type="session",
            gross_amount=Decimal("3000.00"),
            currency="KES",
        )
        res = service.calculate_commission(db_session, req)
        assert res.percentage_rate == Decimal("10.00")
        assert res.platform_commission == Decimal("300.00")
        assert res.net_earning == Decimal("2700.00")

    def test_programme_commission_10_percent(self, db_session):
        service = FinanceService()
        req = CommissionCalculateRequest(
            target_type="programme",
            gross_amount=Decimal("4500.00"),
            currency="KES",
        )
        res = service.calculate_commission(db_session, req)
        assert res.percentage_rate == Decimal("10.00")
        assert res.platform_commission == Decimal("450.00")
        assert res.net_earning == Decimal("4050.00")


class TestPayoutEngineAndMakerChecker:
    """Verifies professional payout batching, threshold removal, dual-control approval, and settlement integrity."""

    def test_payout_below_1000_succeeds_when_positive(self, db_session, professional_user, maker_principal):
        service = FinanceService()
        _, prof = professional_user

        # Create single earning of 800 KES (net) — below legacy KES 1,000 threshold
        alloc_id = uuid.uuid4()
        earning = ProfessionalEarning(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            source_type="session",
            source_id=uuid.uuid4(),
            allocation_id=alloc_id,
            gross_amount=Decimal("1000.00"),
            platform_commission=Decimal("200.00"),
            processing_fee=Decimal("0.00"),
            net_earning=Decimal("800.00"),
            currency="KES",
            status="available",
        )
        db_session.add(earning)
        db_session.commit()

        # Batch creation must succeed (no KES 1,000 minimum floor)
        req = PayoutBatchCreateRequest(professional_profile_id=prof.id)
        payout = service.create_payout_batch(db_session, maker_principal, req)
        assert payout.status == "scheduled"
        assert payout.total_amount == Decimal("800.00")
        assert len(payout.items) == 1

    def test_payout_zero_or_negative_rejected(self, db_session, professional_user, maker_principal):
        service = FinanceService()
        _, prof = professional_user

        # No earnings present -> total is 0.00 -> must raise ValidationError
        req = PayoutBatchCreateRequest(professional_profile_id=prof.id)
        with pytest.raises(ValidationError) as exc:
            service.create_payout_batch(db_session, maker_principal, req)
        assert "must be strictly positive" in str(exc.value)

    def test_payout_batch_lifecycle_and_settlement_integrity(
        self, db_session, professional_user, maker_principal, checker_principal
    ):
        service = FinanceService()
        _, prof = professional_user

        # Seed two earnings totaling 4,500 KES
        e1 = ProfessionalEarning(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            source_type="session",
            source_id=uuid.uuid4(),
            allocation_id=uuid.uuid4(),
            gross_amount=Decimal("3000.00"),
            platform_commission=Decimal("300.00"),
            processing_fee=Decimal("0.00"),
            net_earning=Decimal("2700.00"),
            currency="KES",
            status="available",
        )
        e2 = ProfessionalEarning(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            source_type="session",
            source_id=uuid.uuid4(),
            allocation_id=uuid.uuid4(),
            gross_amount=Decimal("2000.00"),
            platform_commission=Decimal("200.00"),
            processing_fee=Decimal("0.00"),
            net_earning=Decimal("1800.00"),
            currency="KES",
            status="available",
        )
        db_session.add_all([e1, e2])
        db_session.commit()

        # 1. Maker creates batch -> scheduled
        req = PayoutBatchCreateRequest(professional_profile_id=prof.id)
        payout = service.create_payout_batch(db_session, maker_principal, req)
        assert payout.status == "scheduled"
        assert payout.total_amount == Decimal("4500.00")
        assert len(payout.items) == 2

        # 2. Checker approves batch -> status is PROCESSING (Approval is NOT completion!)
        approved_payout = service.approve_payout_batch(db_session, checker_principal, payout.id)
        assert approved_payout.status == "processing"
        assert approved_payout.completed_at is None

        # Earnings MUST NOT be marked paid_out yet while processing
        db_session.refresh(e1)
        db_session.refresh(e2)
        assert e1.status == "available"
        assert e2.status == "available"

        # General Ledger MUST NOT have posted disbursement entries yet
        txn_pre = db_session.execute(
            select(LedgerTransaction).where(
                LedgerTransaction.source_document_id == payout.id,
                LedgerTransaction.transaction_type == "professional_payout",
            )
        ).scalar_one_or_none()
        assert txn_pre is None

        # 3. Provider confirms settlement -> status is COMPLETED
        settled_payout = service.confirm_payout_settlement(
            db_session, checker_principal, payout.id, "MPESA-B2C-998877"
        )
        assert settled_payout.status == "completed"
        assert settled_payout.provider_payout_reference == "MPESA-B2C-998877"
        assert settled_payout.completed_at is not None

        # Earnings are now paid_out
        db_session.refresh(e1)
        db_session.refresh(e2)
        assert e1.status == "paid_out"
        assert e2.status == "paid_out"

        # General Ledger disbursement is posted now
        txn = db_session.execute(
            select(LedgerTransaction).where(
                LedgerTransaction.source_document_id == payout.id,
                LedgerTransaction.transaction_type == "professional_payout",
            )
        ).scalar_one_or_none()
        assert txn is not None
        assert txn.is_posted is True
        entries = db_session.scalars(select(LedgerEntry).where(LedgerEntry.transaction_id == txn.id)).all()
        assert len(entries) == 2
        debit = next(e for e in entries if e.entry_type == "debit")
        credit = next(e for e in entries if e.entry_type == "credit")
        assert debit.amount == Decimal("4500.00")
        assert credit.amount == Decimal("4500.00")

        # 4. Idempotent replay of settlement confirmation
        replay = service.confirm_payout_settlement(
            db_session, checker_principal, payout.id, "MPESA-B2C-998877"
        )
        assert replay.status == "completed"
        # Verify no duplicate GL transactions posted
        all_txns = db_session.scalars(
            select(LedgerTransaction).where(LedgerTransaction.source_document_id == payout.id)
        ).all()
        assert len(all_txns) == 1

    def test_payout_failure_reverts_earnings_and_releases_items(
        self, db_session, professional_user, maker_principal, checker_principal
    ):
        service = FinanceService()
        _, prof = professional_user

        earning = ProfessionalEarning(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            source_type="session",
            source_id=uuid.uuid4(),
            allocation_id=uuid.uuid4(),
            gross_amount=Decimal("1500.00"),
            platform_commission=Decimal("150.00"),
            processing_fee=Decimal("0.00"),
            net_earning=Decimal("1350.00"),
            currency="KES",
            status="available",
        )
        db_session.add(earning)
        db_session.commit()

        req = PayoutBatchCreateRequest(professional_profile_id=prof.id)
        payout = service.create_payout_batch(db_session, maker_principal, req)
        service.approve_payout_batch(db_session, checker_principal, payout.id)

        # Provider reports failure (e.g. MSISDN not registered)
        failed_payout = service.fail_payout_settlement(
            db_session, checker_principal, payout.id, "M-Pesa B2C: Destination phone number unregistered"
        )
        assert failed_payout.status == "failed"
        assert "unregistered" in failed_payout.failure_reason

        # Earning status reverted to available
        db_session.refresh(earning)
        assert earning.status == "available"

        # Earning can now be batched again into a new payout without unique constraint violation
        new_payout = service.create_payout_batch(db_session, maker_principal, req)
        assert new_payout.status == "scheduled"
        assert new_payout.total_amount == Decimal("1350.00")

    def test_payout_timeout_preserves_processing_state(
        self, db_session, professional_user, maker_principal, checker_principal
    ):
        service = FinanceService()
        _, prof = professional_user

        earning = ProfessionalEarning(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            source_type="session",
            source_id=uuid.uuid4(),
            allocation_id=uuid.uuid4(),
            gross_amount=Decimal("1000.00"),
            platform_commission=Decimal("100.00"),
            processing_fee=Decimal("0.00"),
            net_earning=Decimal("900.00"),
            currency="KES",
            status="available",
        )
        db_session.add(earning)
        db_session.commit()

        req = PayoutBatchCreateRequest(professional_profile_id=prof.id)
        payout = service.create_payout_batch(db_session, maker_principal, req)
        service.approve_payout_batch(db_session, checker_principal, payout.id)

        # Ambiguous timeout response from provider
        timed_out = service.record_payout_timeout(
            db_session, checker_principal, payout.id, "Gateway HTTP 504 Gateway Timeout"
        )
        # MUST remain processing to prevent duplicate payout attempts
        assert timed_out.status == "processing"
        assert "Gateway Timeout" in timed_out.failure_reason


class TestReconciliationEngine:
    """Verifies three-way automated reconciliation calculation."""

    def test_reconciliation_balanced(self, db_session, maker_principal):
        service = FinanceService()
        now = datetime.now(timezone.utc)
        p_start = now - timedelta(days=1)
        p_end = now + timedelta(days=1)

        req = ReconciliationRunRequest(period_start=p_start, period_end=p_end)
        recon = service.run_reconciliation(db_session, maker_principal, req)
        assert recon.status == "balanced"
        assert recon.discrepancy == Decimal("0.00")
        assert recon.reconciliation_reference.startswith("RECON-")
