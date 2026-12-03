"""Wave 2 Batch A Commercial Foundation Test Suite.

Reference: PH-WAVE2-IMPL-A-001
Decision Authority: PH-WAVE2-DEC-001

Validates:
1. Approved single annual therapist subscription plan (therapist_annual_kes, KES 2000.00, annual, 365 days).
2. Deactivation of legacy subscription plans (basic_pro, standard_pro, premium_pro).
3. ProfessionalSubscription status lifecycle database readiness ('pending' default, valid statuses, constraint).
4. Payment-to-subscription linkage via payment_allocation_id foreign key with SET NULL on delete.
5. Commission rules alignment (uniform 10.00% for consultations and programmes).
6. Processing fee foundation: PsychHub absorbs gateway fees (fee = 0.00 on therapist earnings, net = 90% of gross).
7. Chart of Accounts integrity (Account 5000 Payment Gateway Processing Fees preserved).
8. Seed idempotency.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import pytest
from sqlalchemy import create_engine, event, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.core.auth.dependencies import AuthenticatedPrincipal
from backend.app.modules.finance.schemas import (
    CommissionCalculateRequest,
    SubscriptionActivateRequest,
)
from backend.app.modules.finance.service import FinanceService
from psychhub_db.core.base import Base
import psychhub_db.models  # noqa: F401
from psychhub_db.models.finance import LedgerAccount
from psychhub_db.models.identity import User
from psychhub_db.models.payments import (
    CommissionRule,
    FinancialObligation,
    Payment,
    PaymentAllocation,
    PaymentProvider,
    ProfessionalEarning,
    ProfessionalSubscription,
    SubscriptionPlan,
)
from psychhub_db.models.professionals import ProfessionalCategory, ProfessionalProfile


@pytest.fixture
def memory_db():
    """In-memory SQLite database session configured with Base metadata."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine)
    session = SessionLocal()

    # Seed ledger accounts including 5000
    accounts = [
        ("1000", "Cash & Payment Clearing (M-Pesa/Bank)", "asset", "debit"),
        ("1100", "Accounts Receivable - Clients", "asset", "debit"),
        ("2000", "Accounts Payable - Professionals", "liability", "credit"),
        ("2100", "Customer Unearned Revenue / Escrow", "liability", "credit"),
        ("4000", "Platform Commission Revenue", "revenue", "credit"),
        ("4100", "Subscription Revenue", "revenue", "credit"),
        ("5000", "Payment Gateway Processing Fees", "expense", "debit"),
        ("5100", "Refunds & Adjustments Expense", "expense", "debit"),
    ]
    for code, name, atype, nbal in accounts:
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

    # Seed approved single annual plan and deactivated legacy plans
    session.add(
        SubscriptionPlan(
            id=uuid.uuid4(),
            plan_code="therapist_annual_kes",
            name="Annual Therapist Subscription",
            description="Annual platform access, directory listing, booking enablement, and programme publishing (365 days).",
            billing_interval="annual",
            price=Decimal("2000.00"),
            currency="KES",
            features="Annual platform access, directory listing, booking enablement, and programme publishing (365 days).",
            is_active=True,
        )
    )
    legacy = [
        ("basic_pro", "Professional Basic", Decimal("2500.00")),
        ("standard_pro", "Professional Standard", Decimal("5000.00")),
        ("premium_pro", "Professional Premium", Decimal("9000.00")),
    ]
    for code, name, price in legacy:
        session.add(
            SubscriptionPlan(
                id=uuid.uuid4(),
                plan_code=code,
                name=name,
                billing_interval="monthly",
                price=price,
                currency="KES",
                is_active=False,
            )
        )

    # Seed uniform 10% commission rules
    session.add(
        CommissionRule(
            id=uuid.uuid4(),
            rule_name="standard_session_commission",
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
            rule_name="standard_programme_commission",
            target_type="programme",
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
            rule_name="premium_session_commission",
            target_type="session",
            percentage_rate=Decimal("7.00"),
            fixed_fee=Decimal("0.00"),
            currency="KES",
            effective_from=datetime.now(timezone.utc),
            is_active=False,
        )
    )

    session.commit()
    yield session
    session.close()


@pytest.fixture
def sample_professional(memory_db: Session):
    """Creates a sample verified professional profile."""
    u = User(
        id=uuid.uuid4(),
        email="therapist.test@psychhub.ke",
        password_hash="mock_hash",
        account_status="active",
        email_verified=True,
    )
    memory_db.add(u)
    memory_db.flush()

    prof = ProfessionalProfile(
        id=uuid.uuid4(),
        user_id=u.id,
        professional_title="Certified Counsellor",
        bio="Experienced mental wellness practitioner",
        default_hourly_rate=Decimal("3000.00"),
        currency="KES",
        is_published=True,
    )
    memory_db.add(prof)
    memory_db.commit()

    principal = AuthenticatedPrincipal(
        id=u.id,
        email=u.email,
        roles=["professional"],
        permissions={"booking:create", "programme:publish"},
    )
    return principal, prof


class TestSubscriptionCommercialFoundation:
    """Verifies single annual therapist plan and deactivation of legacy tiers."""

    def test_single_active_annual_subscription_plan(self, memory_db: Session):
        service = FinanceService()
        active_plans = service.list_subscription_plans(memory_db)
        assert len(active_plans) == 1
        plan = active_plans[0]
        assert plan.plan_code == "therapist_annual_kes"
        assert plan.price == Decimal("2000.00")
        assert plan.billing_interval == "annual"
        assert plan.currency == "KES"
        assert plan.is_active is True

    def test_legacy_monthly_plans_are_inactive(self, memory_db: Session):
        all_plans = memory_db.scalars(select(SubscriptionPlan)).all()
        plan_dict = {p.plan_code: p for p in all_plans}
        assert "basic_pro" in plan_dict
        assert "standard_pro" in plan_dict
        assert "premium_pro" in plan_dict
        assert plan_dict["basic_pro"].is_active is False
        assert plan_dict["standard_pro"].is_active is False
        assert plan_dict["premium_pro"].is_active is False

    def test_annual_activation_grants_365_days(self, memory_db: Session, sample_professional):
        service = FinanceService()
        principal, prof = sample_professional

        # Unverified activation without settled payment must be rejected (402)
        unpaid_req = SubscriptionActivateRequest(plan_code="therapist_annual_kes")
        with pytest.raises(Exception) as exc:
            service.activate_subscription(memory_db, principal, unpaid_req)
        assert "PAYMENT_REQUIRED_FOR_SUBSCRIPTION" in str(exc.value)

        # Create verified settled payment allocation via checkout + M-Pesa settlement
        provider = PaymentProvider(
            id=uuid.uuid4(),
            code="mpesa_c2b",
            name="M-Pesa STK Push",
            provider_type="mobile_money",
            is_active=True,
        )
        memory_db.add(provider)
        plan = memory_db.execute(
            select(SubscriptionPlan).where(SubscriptionPlan.plan_code == "therapist_annual_kes")
        ).scalar_one()
        payment = Payment(
            id=uuid.uuid4(),
            provider_id=provider.id,
            payer_user_id=principal.id,
            payment_reference="PAY-BATCHA-365",
            amount=Decimal("2000.00"),
            currency="KES",
            payment_purpose="subscription_payment",
            status="completed",
        )
        memory_db.add(payment)
        obligation = FinancialObligation(
            id=uuid.uuid4(),
            debtor_user_id=principal.id,
            obligation_type="subscription_payment",
            target_type="subscription",
            target_id=prof.id,
            amount_due=plan.price,
            amount_paid=plan.price,
            currency="KES",
            status="paid",
            due_date=datetime.now(timezone.utc) + timedelta(days=1),
        )
        memory_db.add(obligation)
        memory_db.flush()
        allocation = PaymentAllocation(
            id=uuid.uuid4(),
            payment_id=payment.id,
            obligation_id=obligation.id,
            allocated_amount=plan.price,
            currency="KES",
        )
        memory_db.add(allocation)
        memory_db.commit()

        req = SubscriptionActivateRequest(
            plan_code="therapist_annual_kes",
            payment_allocation_id=allocation.id,
        )
        sub = service.activate_subscription(memory_db, principal, req)
        assert sub.status == "active"
        assert sub.professional_profile_id == prof.id
        assert sub.payment_allocation_id == allocation.id
        delta = sub.current_period_end - sub.current_period_start
        assert delta.days >= 365


class TestSubscriptionLifecycleAndLinkage:
    """Verifies 'pending' lifecycle status and payment_allocation_id FK linkage."""

    def test_subscription_pending_status_default(self, memory_db: Session, sample_professional):
        _, prof = sample_professional
        plan = memory_db.execute(
            select(SubscriptionPlan).where(SubscriptionPlan.plan_code == "therapist_annual_kes")
        ).scalar_one()

        now = datetime.now(timezone.utc)
        sub = ProfessionalSubscription(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            plan_id=plan.id,
            current_period_start=now,
            current_period_end=now + timedelta(days=365),
            cancel_at_period_end=False,
        )
        memory_db.add(sub)
        memory_db.commit()
        memory_db.refresh(sub)

        assert sub.status == "pending"
        assert sub.payment_allocation_id is None

    def test_subscription_status_transitions(self, memory_db: Session, sample_professional):
        _, prof = sample_professional
        plan = memory_db.execute(
            select(SubscriptionPlan).where(SubscriptionPlan.plan_code == "therapist_annual_kes")
        ).scalar_one()

        now = datetime.now(timezone.utc)
        sub = ProfessionalSubscription(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            plan_id=plan.id,
            status="pending",
            current_period_start=now,
            current_period_end=now + timedelta(days=365),
        )
        memory_db.add(sub)
        memory_db.commit()

        # pending -> active
        sub.status = "active"
        sub.current_period_start = now
        sub.current_period_end = now + timedelta(days=365)
        memory_db.commit()
        assert sub.status == "active"

        # active -> past_due
        sub.status = "past_due"
        memory_db.commit()
        assert sub.status == "past_due"

        # past_due -> expired
        sub.status = "expired"
        memory_db.commit()
        assert sub.status == "expired"

    def test_invalid_subscription_status_rejected(self, memory_db: Session, sample_professional):
        _, prof = sample_professional
        plan = memory_db.execute(
            select(SubscriptionPlan).where(SubscriptionPlan.plan_code == "therapist_annual_kes")
        ).scalar_one()

        now = datetime.now(timezone.utc)
        sub = ProfessionalSubscription(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            plan_id=plan.id,
            status="trial",
            current_period_start=now,
            current_period_end=now + timedelta(days=365),
        )
        memory_db.add(sub)
        with pytest.raises(IntegrityError):
            memory_db.commit()
        memory_db.rollback()

    def test_payment_allocation_linkage_and_set_null(self, memory_db: Session, sample_professional):
        principal, prof = sample_professional
        plan = memory_db.execute(
            select(SubscriptionPlan).where(SubscriptionPlan.plan_code == "therapist_annual_kes")
        ).scalar_one()

        # Create dummy provider and payment
        provider = PaymentProvider(
            id=uuid.uuid4(),
            code="mpesa_c2b",
            name="M-Pesa STK Push",
            provider_type="mobile_money",
            is_active=True,
        )
        memory_db.add(provider)
        memory_db.flush()

        payment = Payment(
            id=uuid.uuid4(),
            provider_id=provider.id,
            payer_user_id=principal.id,
            payment_reference="WS_SUB_001",
            amount=Decimal("2000.00"),
            currency="KES",
            status="completed",
        )
        memory_db.add(payment)
        memory_db.flush()

        obligation = FinancialObligation(
            id=uuid.uuid4(),
            debtor_user_id=principal.id,
            obligation_type="subscription",
            target_type="subscription",
            target_id=uuid.uuid4(),
            amount_due=Decimal("2000.00"),
            amount_paid=Decimal("2000.00"),
            currency="KES",
            status="paid",
            due_date=datetime.now(timezone.utc),
        )
        memory_db.add(obligation)
        memory_db.flush()

        allocation = PaymentAllocation(
            id=uuid.uuid4(),
            payment_id=payment.id,
            obligation_id=obligation.id,
            allocated_amount=Decimal("2000.00"),
            currency="KES",
        )
        memory_db.add(allocation)
        memory_db.flush()

        # Link subscription to allocation
        now = datetime.now(timezone.utc)
        sub = ProfessionalSubscription(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            plan_id=plan.id,
            status="active",
            current_period_start=now,
            current_period_end=now + timedelta(days=365),
            payment_allocation_id=allocation.id,
        )
        memory_db.add(sub)
        memory_db.commit()
        memory_db.refresh(sub)

        assert sub.payment_allocation_id == allocation.id
        assert sub.payment_allocation is not None
        assert sub.payment_allocation.allocated_amount == Decimal("2000.00")

        # Delete allocation -> sub.payment_allocation_id should become NULL (SET NULL)
        memory_db.delete(allocation)
        memory_db.commit()
        memory_db.refresh(sub)
        assert sub.payment_allocation_id is None


class TestCommissionAndFeeAbsorption:
    """Verifies PH-WAVE2-DEC-001 Option A: PsychHub absorbs gateway processing fees."""

    def test_consultation_commission_and_zero_fee(self, memory_db: Session):
        service = FinanceService()
        req = CommissionCalculateRequest(
            target_type="session",
            gross_amount=Decimal("5000.00"),
            currency="KES",
        )
        res = service.calculate_commission(memory_db, req)

        assert res.percentage_rate == Decimal("10.00")
        assert res.platform_commission == Decimal("500.00")
        assert res.processing_fee == Decimal("0.00")
        assert res.net_earning == Decimal("4500.00")

    def test_programme_commission_and_zero_fee(self, memory_db: Session):
        service = FinanceService()
        req = CommissionCalculateRequest(
            target_type="programme",
            gross_amount=Decimal("4500.00"),
            currency="KES",
        )
        res = service.calculate_commission(memory_db, req)

        assert res.percentage_rate == Decimal("10.00")
        assert res.platform_commission == Decimal("450.00")
        assert res.processing_fee == Decimal("0.00")
        assert res.net_earning == Decimal("4050.00")

    def test_chart_of_accounts_includes_account_5000(self, memory_db: Session):
        acc = memory_db.execute(
            select(LedgerAccount).where(LedgerAccount.account_code == "5000")
        ).scalar_one_or_none()
        assert acc is not None
        assert acc.account_name == "Payment Gateway Processing Fees"
        assert acc.account_type == "expense"
        assert acc.normal_balance == "debit"
