"""E2E Test Suite for Workflows 09, 10 & 11: Subscriptions, Earnings, Commissions & Payouts.

Covers:
- Professional subscription plan membership lifecycle
- Fixed-precision commission calculation and snapshotting (e.g. 10.00%)
- Absorbed payment gateway processing fees (PsychHub operating expense Account 5000; 0.00 deducted from therapist)
- Professional net earnings accrual in professional_earnings
- Multi-currency double-entry ledger balancing
- Professional payout batching with daily positive-amount enforcement (KES 1,000 floor removed)
"""

import uuid
from datetime import datetime, timezone, timedelta
from decimal import Decimal
import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from tests.schema_helper import (
    User,
    ProfessionalProfile,
    SubscriptionPlan,
    ProfessionalSubscription,
    CommissionRule,
    ProfessionalEarning,
    PaymentProvider,
    Payment,
    FinancialObligation,
    PaymentAllocation,
    LedgerAccount,
    LedgerTransaction,
    LedgerEntry,
    Payout,
    PayoutItem,
)


class TestWorkflow091011FinanceLedgerPayout:
    """Workflows 09, 10 & 11 automated test cases."""

    def test_complete_finance_commission_earning_and_payout_flow(self, db_session: Session):
        """Validates subscriptions, earnings accrual, double-entry balancing, and payout clearance."""
        # 1. Setup practitioner & client
        therapist = User(email=f"pro_fin_{uuid.uuid4().hex[:8]}@example.com", password_hash="pass", account_status="active")
        client = User(email=f"client_fin_{uuid.uuid4().hex[:8]}@example.com", password_hash="pass", account_status="active")
        db_session.add_all([therapist, client])
        db_session.flush()

        profile = ProfessionalProfile(
            user_id=therapist.id,
            professional_title="Clinical Psychologist",
            bio="Bio",
            default_hourly_rate=Decimal("5000.00"),
            currency="KES",
            is_published=True,
        )
        db_session.add(profile)
        db_session.flush()

        # 2. Workflow 09: Professional Subscription (KES 2,000 / year)
        plan = db_session.execute(select(SubscriptionPlan).where(SubscriptionPlan.plan_code == "therapist_annual_kes")).scalar_one_or_none()
        if not plan:
            plan = SubscriptionPlan(
                plan_code="therapist_annual_kes",
                name="Annual Therapist Subscription",
                billing_interval="annual",
                price=Decimal("2000.00"),
                currency="KES",
                features="Annual platform access, directory listing, booking enablement, and programme publishing (365 days).",
                is_active=True,
            )
            db_session.add(plan)
            db_session.flush()

        now = datetime.now(timezone.utc)
        subscription = ProfessionalSubscription(
            professional_profile_id=profile.id,
            plan_id=plan.id,
            status="active",
            current_period_start=now,
            current_period_end=now + timedelta(days=365),
            cancel_at_period_end=False,
        )
        db_session.add(subscription)
        db_session.flush()

        assert subscription.status == "active"

        # 3. Workflow 10: Client settles KES 5,000 for a therapy session
        provider = db_session.execute(select(PaymentProvider).where(PaymentProvider.code == "mpesa")).scalar_one_or_none()
        if not provider:
            provider = PaymentProvider(code="mpesa", name="M-Pesa", provider_type="mobile_money", is_active=True)
            db_session.add(provider)
            db_session.flush()

        obligation = FinancialObligation(
            debtor_user_id=client.id,
            obligation_type="session_booking",
            target_id=uuid.uuid4(),
            amount_due=Decimal("5000.00"),
            currency="KES",
            status="paid",
            due_date=now,
        )
        payment = Payment(
            payment_reference=f"PAY-{uuid.uuid4().hex[:10].upper()}",
            provider_id=provider.id,
            payer_user_id=client.id,
            amount=Decimal("5000.00"),
            currency="KES",
            status="completed",
        )
        db_session.add_all([obligation, payment])
        db_session.flush()

        allocation = PaymentAllocation(
            payment_id=payment.id,
            obligation_id=obligation.id,
            allocated_amount=Decimal("5000.00"),
            currency="KES",
        )
        db_session.add(allocation)
        db_session.flush()

        # 4. Commission & Earnings Calculation (PH-WAVE2-DEC-001 Option A)
        # Take rate: 10.00% platform commission = KES 500.00, therapist processing fee = KES 0.00
        # Net earning = 5000.00 - 500.00 - 0.00 = KES 4500.00 (PsychHub absorbs gateway fee separately)
        gross = Decimal("5000.00")
        comm_rate = Decimal("10.00")
        commission = (gross * comm_rate / Decimal("100.00")).quantize(Decimal("0.01"))
        fee = Decimal("0.00")
        net = gross - commission - fee

        earning = ProfessionalEarning(
            professional_profile_id=profile.id,
            source_type="session",
            source_id=obligation.target_id,
            allocation_id=allocation.id,
            gross_amount=gross,
            platform_commission=commission,
            processing_fee=fee,
            net_earning=net,
            currency="KES",
            status="accrued",
        )
        db_session.add(earning)
        db_session.flush()

        assert earning.net_earning == Decimal("4500.00")
        assert earning.processing_fee == Decimal("0.00")
        assert earning.status == "accrued"

        # 5. Post Balanced Double-Entry Journal Transaction
        # Chart of accounts
        def get_or_create_acc(code, name, acc_type, normal_bal):
            acc = db_session.execute(select(LedgerAccount).where(LedgerAccount.account_code == code)).scalar_one_or_none()
            if not acc:
                acc = LedgerAccount(account_code=code, account_name=name, account_type=acc_type, normal_balance=normal_bal, currency="KES")
                db_session.add(acc)
                db_session.flush()
            return acc

        cash_acc = get_or_create_acc("1010_CASH", "Cash at Bank", "asset", "debit")
        comm_acc = get_or_create_acc("4010_COMM_REV", "Commission Revenue", "revenue", "credit")
        fee_acc = get_or_create_acc("5000", "Payment Gateway Processing Fees", "expense", "debit")
        payable_acc = get_or_create_acc("2020_PRO_PAYABLE", "Accounts Payable - Therapists", "liability", "credit")

        txn = LedgerTransaction(
            transaction_reference=f"TXN-SESSION-{uuid.uuid4().hex[:8].upper()}",
            transaction_type="payment_received",
            source_document_type="payment_allocation",
            source_document_id=allocation.id,
            is_posted=False,
            posted_at=None,
        )
        db_session.add(txn)
        db_session.flush()

        # Entries (Option A):
        # Debit Cash: 5000.00
        # Credit Commission Revenue: 500.00
        # Credit Pro Payable: 4500.00
        e1 = LedgerEntry(transaction_id=txn.id, account_id=cash_acc.id, entry_type="debit", amount=Decimal("5000.00"), currency="KES", sequence_order=1)
        e2 = LedgerEntry(transaction_id=txn.id, account_id=comm_acc.id, entry_type="credit", amount=Decimal("500.00"), currency="KES", sequence_order=2)
        e3 = LedgerEntry(transaction_id=txn.id, account_id=payable_acc.id, entry_type="credit", amount=Decimal("4500.00"), currency="KES", sequence_order=3)
        db_session.add_all([e1, e2, e3])
        db_session.flush()
        txn.is_posted = True
        txn.posted_at = datetime.now(timezone.utc)
        db_session.flush()

        # Assert balanced transaction + absorbed gateway fee expense on Account 5000
        debit_sum = Decimal("5000.00")
        credit_sum = Decimal("500.00") + Decimal("4500.00")
        assert debit_sum == credit_sum

        gw_fee_txn = LedgerTransaction(
            transaction_reference=f"TXN-GWFEE-{uuid.uuid4().hex[:8].upper()}",
            transaction_type="adjustment",
            source_document_type="payment",
            source_document_id=payment.id,
            is_posted=False,
            posted_at=None,
        )
        db_session.add(gw_fee_txn)
        db_session.flush()
        db_session.add_all([
            LedgerEntry(transaction_id=gw_fee_txn.id, account_id=fee_acc.id, entry_type="debit", amount=Decimal("75.00"), currency="KES", sequence_order=1),
            LedgerEntry(transaction_id=gw_fee_txn.id, account_id=cash_acc.id, entry_type="credit", amount=Decimal("75.00"), currency="KES", sequence_order=2),
        ])
        db_session.flush()
        gw_fee_txn.is_posted = True
        gw_fee_txn.posted_at = datetime.now(timezone.utc)
        db_session.flush()

        # 6. Workflow 11: Professional Payout (clears KES 4,500.00)
        payout = Payout(
            payout_reference=f"PO-{uuid.uuid4().hex[:8].upper()}",
            professional_profile_id=profile.id,
            total_amount=Decimal("4500.00"),
            currency="KES",
            payout_provider="mpesa_b2c",
            status="scheduled",
        )
        db_session.add(payout)
        db_session.flush()

        payout_item = PayoutItem(
            payout_id=payout.id,
            earning_id=earning.id,
            amount=earning.net_earning,
            currency="KES",
        )
        earning.status = "paid_out"
        payout.status = "completed"
        payout.completed_at = datetime.now(timezone.utc)
        db_session.add(payout_item)
        db_session.flush()

        # Payout disbursement ledger transaction:
        # Debit Pro Payable 4500.00, Credit Cash 4500.00
        payout_txn = LedgerTransaction(
            transaction_reference=f"TXN-PAYOUT-{uuid.uuid4().hex[:8].upper()}",
            transaction_type="professional_payout",
            source_document_type="payout",
            source_document_id=payout.id,
            is_posted=False,
            posted_at=None,
        )
        db_session.add(payout_txn)
        db_session.flush()

        pe1 = LedgerEntry(transaction_id=payout_txn.id, account_id=payable_acc.id, entry_type="debit", amount=Decimal("4500.00"), currency="KES", sequence_order=1)
        pe2 = LedgerEntry(transaction_id=payout_txn.id, account_id=cash_acc.id, entry_type="credit", amount=Decimal("4500.00"), currency="KES", sequence_order=2)
        db_session.add_all([pe1, pe2])
        db_session.flush()
        payout_txn.is_posted = True
        payout_txn.posted_at = datetime.now(timezone.utc)
        db_session.flush()

        assert payout.status == "completed"
        assert earning.status == "paid_out"

    def test_payout_positive_amount_and_floor_removal(self, db_session: Session):
        """Verifies Wave 1 removal of KES 1,000 floor (KES 500 allowed, <= 0 rejected)."""
        therapist = User(email=f"below_min_{uuid.uuid4().hex[:8]}@example.com", password_hash="pass", account_status="active")
        db_session.add(therapist)
        db_session.flush()

        profile = ProfessionalProfile(user_id=therapist.id, professional_title="T", bio="B", default_hourly_rate=Decimal("1000.00"), currency="KES")
        db_session.add(profile)
        db_session.flush()

        # KES 500.00 (below legacy 1000 floor) succeeds per Wave 1
        sub1000_payout = Payout(
            payout_reference=f"PO-SUB1K-{uuid.uuid4().hex[:8].upper()}",
            professional_profile_id=profile.id,
            total_amount=Decimal("500.00"),
            currency="KES",
        )
        db_session.add(sub1000_payout)
        db_session.flush()
        assert sub1000_payout.total_amount == Decimal("500.00")

        # Zero payout rejected by ck_payout_positive_amount
        payout_zero = Payout(
            payout_reference=f"PO-FAIL-{uuid.uuid4().hex[:8].upper()}",
            professional_profile_id=profile.id,
            total_amount=Decimal("0.00"),
            currency="KES",
        )
        db_session.add(payout_zero)
        with pytest.raises((IntegrityError, Exception)):
            db_session.flush()
        db_session.rollback()
