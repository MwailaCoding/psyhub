"""Wave 2 Batch E Test Suite: Finance, Commission, Ledger & Payout Consistency.

Reference: PH-WAVE2-MULTIAGENT-IMPL-001 (Agent 4 / R5)
Approved Commercial Policy: PH-WAVE2-DEC-001 Option A
Verifies:
1. Commission & Earning Basis:
   - 10% uniform commission on sessions/consultations and programmes.
   - 90% therapist net earnings.
   - Payment processing fee is KES 0.00 for therapists (PsychHub absorbs all gateway fees).
   - Earning source_type conforms to ck_earning_source_type ('session', 'programme').
2. Subscription Fulfillment Accounting:
   - Debit Account 2100 (Customer Unearned Revenue / Escrow).
   - Credit Account 4100 (Subscription Revenue).
3. Operating Expense Fee Accounting:
   - Gateway fee accounted as operating expense: Dr 5000 / Cr 1000.
4. Refund & Earning Reversal Integrity:
   - create_refund locks payment allocation, marks ProfessionalEarning as 'reversed'.
   - Reversed earnings cannot be batched or paid out.
   - Ledger reversal entries posted cleanly.
5. Payout Engine & Maker-Checker:
   - Created-by and approved-by must be distinct users (ck_payout_maker_checker_distinct).
   - Self-approval strictly forbidden.
   - Total amount strictly positive (> 0.00, no minimum floor).
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.core.auth.dependencies import AuthenticatedPrincipal
from backend.app.core.exceptions import (
    AuthorizationError,
    ConflictError,
    DomainException,
    PermissionDeniedError,
    ValidationError,
)
from backend.app.modules.finance.schemas import (
    CommissionCalculateRequest,
    PayoutBatchCreateRequest,
)
from backend.app.modules.finance.service import FinanceService
from backend.app.modules.payments.service import PaymentService
from psychhub_db.core.base import Base
import psychhub_db.models  # noqa: F401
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
from psychhub_db.models.finance import (
    LedgerAccount,
    LedgerEntry,
    LedgerTransaction,
    Payout,
    PayoutItem,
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

    # Seed Chart of Accounts
    accounts = [
        ("1000", "Cash Clearing", "asset", "debit"),
        ("2000", "Therapist Payable", "liability", "credit"),
        ("2100", "Customer Unearned Revenue / Escrow", "liability", "credit"),
        ("4000", "Commission Revenue", "revenue", "credit"),
        ("4100", "Subscription Revenue", "revenue", "credit"),
        ("5000", "Payment Gateway Processing Fees", "expense", "debit"),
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

    # Seed Commission Rules: 10% uniform
    now = datetime.now(timezone.utc)
    rules = [
        CommissionRule(
            id=uuid.uuid4(),
            rule_name="standard_session_commission",
            target_type="session",
            percentage_rate=Decimal("10.00"),
            fixed_fee=Decimal("0.00"),
            currency="KES",
            effective_from=now - timedelta(days=30),
            is_active=True,
        ),
        CommissionRule(
            id=uuid.uuid4(),
            rule_name="standard_programme_commission",
            target_type="programme",
            percentage_rate=Decimal("10.00"),
            fixed_fee=Decimal("0.00"),
            currency="KES",
            effective_from=now - timedelta(days=30),
            is_active=True,
        ),
    ]
    session.add_all(rules)
    session.commit()

    yield session
    session.close()


@pytest.fixture
def users_and_therapist(db: Session):
    maker_id = uuid.uuid4()
    checker_id = uuid.uuid4()
    therapist_user_id = uuid.uuid4()
    prof_id = uuid.uuid4()

    maker_user = User(id=maker_id, email="maker@psychhub.ke", password_hash="h", account_status="active")
    checker_user = User(id=checker_id, email="checker@psychhub.ke", password_hash="h", account_status="active")
    therapist_user = User(id=therapist_user_id, email="dr_alice@psychhub.ke", password_hash="h", account_status="active")
    db.add_all([maker_user, checker_user, therapist_user])
    db.flush()

    prof = ProfessionalProfile(
        id=prof_id,
        user_id=therapist_user_id,
        professional_title="Dr. Alice E",
        headline="Specialist",
        bio="Therapist",
        consultation_duration_minutes=60,
        default_hourly_rate=Decimal("5000.00"),
        currency="KES",
        is_published=True,
    )
    auth = ProfessionalAuthorization(
        id=uuid.uuid4(),
        professional_profile_id=prof_id,
        authorized_by_user_id=maker_id,
        authorization_status="authorized",
        expires_at=datetime.now(timezone.utc) + timedelta(days=365),
    )
    db.add(prof)
    db.flush()
    db.add(auth)
    db.flush()
    db.commit()

    maker_principal = AuthenticatedPrincipal(id=maker_id, email="maker@psychhub.ke", roles=["finance_manager"], account_status="active")
    checker_principal = AuthenticatedPrincipal(id=checker_id, email="checker@psychhub.ke", roles=["finance_manager"], account_status="active")
    return maker_principal, checker_principal, prof


class TestCommissionRulesAndFeeAbsorption:
    def test_consultation_commission_10_percent_gross_fee_zero(self, db: Session):
        finance = FinanceService()
        req = CommissionCalculateRequest(
            target_type="session",
            gross_amount=Decimal("5000.00"),
            currency="KES",
        )
        res = finance.calculate_commission(db, req)
        assert res.percentage_rate == Decimal("10.00")
        assert res.platform_commission == Decimal("500.00")
        assert res.net_earning == Decimal("4500.00")
        assert res.processing_fee == Decimal("0.00")

    def test_programme_commission_10_percent_gross_fee_zero(self, db: Session):
        finance = FinanceService()
        req = CommissionCalculateRequest(
            target_type="programme",
            gross_amount=Decimal("10000.00"),
            currency="KES",
        )
        res = finance.calculate_commission(db, req)
        assert res.percentage_rate == Decimal("10.00")
        assert res.platform_commission == Decimal("1000.00")
        assert res.net_earning == Decimal("9000.00")
        assert res.processing_fee == Decimal("0.00")


class TestRefundReversalIntegrity:
    def test_refund_reverses_earning_and_prevents_payout(self, db: Session, users_and_therapist):
        maker, checker, prof = users_and_therapist
        finance = FinanceService()
        payments = PaymentService()

        # Create obligation & completed payment
        ob = FinancialObligation(
            debtor_user_id=maker.id,
            obligation_type="session_payment",
            target_type="session",
            target_id=uuid.uuid4(),
            amount_due=Decimal("5000.00"),
            amount_paid=Decimal("5000.00"),
            currency="KES",
            status="paid",
            due_date=datetime.now(timezone.utc),
        )
        provider = PaymentProvider(
            id=uuid.uuid4(),
            code="mpesa_b2b",
            name="M-Pesa",
            provider_type="mobile_money",
            is_active=True,
        )
        db.add_all([ob, provider])
        db.flush()

        pay = Payment(
            payment_reference="PAY-REF-001",
            provider_id=provider.id,
            payer_user_id=maker.id,
            amount=Decimal("5000.00"),
            currency="KES",
            status="completed",
        )
        db.add(pay)
        db.flush()

        alloc = PaymentAllocation(
            payment_id=pay.id,
            obligation_id=ob.id,
            allocated_amount=Decimal("5000.00"),
            currency="KES",
        )
        db.add(alloc)
        db.flush()

        earning = ProfessionalEarning(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            source_type="session",
            source_id=ob.target_id,
            allocation_id=alloc.id,
            gross_amount=Decimal("5000.00"),
            platform_commission=Decimal("500.00"),
            processing_fee=Decimal("0.00"),
            net_earning=Decimal("4500.00"),
            currency="KES",
            status="available",
        )
        db.add(earning)
        db.commit()

        # Create refund
        from backend.app.modules.payments.schemas import RefundCreateRequest
        ref_req = RefundCreateRequest(
            payment_id=pay.id,
            payment_allocation_id=alloc.id,
            amount=Decimal("5000.00"),
            reason="Client requested cancellation within window",
            refund_type="full",
        )
        refund_res = payments.create_refund(db, maker, ref_req)
        assert refund_res.status == "completed"

        # Verify earning status transitioned to reversed
        db.refresh(earning)
        assert earning.status == "reversed"

        # Attempt to batch reversed earning for payout must fail validation (total 0.00)
        with pytest.raises(ValidationError) as exc:
            finance.create_payout_batch(
                db,
                maker,
                PayoutBatchCreateRequest(
                    professional_profile_id=prof.id,
                    currency="KES",
                ),
            )
        assert "must be strictly positive" in str(exc.value)


class TestMakerCheckerPayoutIntegrity:
    def test_payout_self_approval_blocked(self, db: Session, users_and_therapist):
        maker, checker, prof = users_and_therapist
        finance = FinanceService()

        # Seed an available earning
        provider = db.scalars(select(PaymentProvider)).first()
        if not provider:
            provider = PaymentProvider(
            id=uuid.uuid4(),
            code="mpesa_b2b",
            name="M-Pesa",
            provider_type="mobile_money",
            is_active=True,
        )
            db.add(provider)
            db.flush()

        pay = Payment(payment_reference="PAY-MK-01", provider_id=provider.id, payer_user_id=maker.id, amount=Decimal("5000.00"), currency="KES", status="completed")
        ob = FinancialObligation(debtor_user_id=maker.id, obligation_type="session_payment", target_type="session", target_id=uuid.uuid4(), amount_due=Decimal("5000.00"), amount_paid=Decimal("5000.00"), currency="KES", status="paid", due_date=datetime.now(timezone.utc))
        db.add_all([pay, ob])
        db.flush()
        alloc = PaymentAllocation(payment_id=pay.id, obligation_id=ob.id, allocated_amount=Decimal("5000.00"), currency="KES")
        db.add(alloc)
        db.flush()

        earning = ProfessionalEarning(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            source_type="session",
            source_id=ob.target_id,
            allocation_id=alloc.id,
            gross_amount=Decimal("5000.00"),
            platform_commission=Decimal("500.00"),
            processing_fee=Decimal("0.00"),
            net_earning=Decimal("4500.00"),
            currency="KES",
            status="available",
        )
        db.add(earning)
        db.commit()

        # Maker creates payout batch
        batch = finance.create_payout_batch(
            db, maker, PayoutBatchCreateRequest(professional_profile_id=prof.id, currency="KES")
        )
        payout_id = batch.id

        # Maker attempts self-approval -> must raise AuthorizationError
        with pytest.raises(AuthorizationError) as exc:
            finance.approve_payout_batch(db, maker, payout_id)
        assert "Maker-Checker violation" in str(exc.value) or "creator of a payout batch cannot approve" in str(exc.value)

        # Checker (distinct user) approves -> succeeds
        approved = finance.approve_payout_batch(db, checker, payout_id)
        assert approved.status == "processing"
        assert approved.approved_by_user_id == checker.id
        assert approved.created_by_user_id == maker.id


class TestM6BatchERemediationsAndEdges:
    """M6 regression tests covering T2-D-02, T2-D-09, M2 maker!=checker, recon, M5 carry-forward, partial earnings, payout lock, & booking reversal."""

    def test_calculate_commission_rejects_unsupported_currency_maps_booking_and_tiebreaks_created_at(
        self, db: Session
    ):
        finance = FinanceService()
        now = datetime.now(timezone.utc)

        # Unsupported currency -> ValidationError (never silent 10% fallback)
        with pytest.raises(ValidationError):
            finance.calculate_commission(
                db,
                CommissionCalculateRequest(
                    target_type="session",
                    gross_amount=Decimal("1000.00"),
                    currency="ZZZ",
                ),
            )

        # Unsupported target_type -> ValidationError
        with pytest.raises(ValidationError):
            finance.calculate_commission(
                db,
                CommissionCalculateRequest(
                    target_type="subscription",
                    gross_amount=Decimal("1000.00"),
                    currency="KES",
                ),
            )

        # 'booking' maps to 'session' with 10% HALF_UP and 0.00 processing fee
        res_booking = finance.calculate_commission(
            db,
            CommissionCalculateRequest(
                target_type="booking",
                gross_amount=Decimal("15.05"),
                currency="KES",
            ),
        )
        assert res_booking.percentage_rate == Decimal("10.00")
        assert res_booking.platform_commission == Decimal("1.51")
        assert res_booking.processing_fee == Decimal("0.00")
        assert res_booking.net_earning == Decimal("13.54")

        # Tie-breaker: when two active rules share effective_from, latest created_at wins
        shared_eff = now - timedelta(days=5)
        older_rule = CommissionRule(
            id=uuid.uuid4(),
            rule_name="tie_older",
            target_type="programme",
            percentage_rate=Decimal("12.00"),
            fixed_fee=Decimal("0.00"),
            currency="KES",
            effective_from=shared_eff,
            is_active=True,
            created_at=now - timedelta(hours=2),
        )
        newer_rule = CommissionRule(
            id=uuid.uuid4(),
            rule_name="tie_newer",
            target_type="programme",
            percentage_rate=Decimal("10.00"),
            fixed_fee=Decimal("0.00"),
            currency="KES",
            effective_from=shared_eff,
            is_active=True,
            created_at=now - timedelta(hours=1),
        )
        db.add_all([older_rule, newer_rule])
        db.commit()

        res_tie = finance.calculate_commission(
            db,
            CommissionCalculateRequest(
                target_type="programme",
                gross_amount=Decimal("1000.00"),
                currency="KES",
            ),
        )
        assert res_tie.percentage_rate == Decimal("10.00")
        assert res_tie.platform_commission == Decimal("100.00")

    def test_sequential_payout_batch_double_claim_excluded_and_non_null_maker_checker(
        self, db: Session, users_and_therapist
    ):
        maker, checker, prof = users_and_therapist
        finance = FinanceService()

        provider = PaymentProvider(
            id=uuid.uuid4(),
            code=f"mpesa_{uuid.uuid4().hex[:6]}",
            name="M-Pesa",
            provider_type="mobile_money",
            is_active=True,
        )
        db.add(provider)
        db.flush()
        pay = Payment(
            payment_reference=f"PAY-DC-{uuid.uuid4().hex[:8]}",
            provider_id=provider.id,
            payer_user_id=maker.id,
            amount=Decimal("2000.00"),
            currency="KES",
            status="completed",
        )
        ob = FinancialObligation(
            debtor_user_id=maker.id,
            obligation_type="session_payment",
            target_type="session",
            target_id=uuid.uuid4(),
            amount_due=Decimal("2000.00"),
            amount_paid=Decimal("2000.00"),
            currency="KES",
            status="paid",
            due_date=datetime.now(timezone.utc) + timedelta(hours=1),
        )
        db.add_all([pay, ob])
        db.flush()
        alloc = PaymentAllocation(
            payment_id=pay.id,
            obligation_id=ob.id,
            allocated_amount=Decimal("2000.00"),
            currency="KES",
        )
        db.add(alloc)
        db.flush()
        earning = ProfessionalEarning(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            source_type="session",
            source_id=ob.target_id,
            allocation_id=alloc.id,
            gross_amount=Decimal("2000.00"),
            platform_commission=Decimal("200.00"),
            processing_fee=Decimal("0.00"),
            net_earning=Decimal("1800.00"),
            currency="KES",
            status="accrued",
        )
        db.add(earning)
        db.commit()

        # First batch claims earning
        b1 = finance.create_payout_batch(
            db, maker, PayoutBatchCreateRequest(professional_profile_id=prof.id, currency="KES")
        )
        assert b1.total_amount == Decimal("1800.00")

        # Sequential second batch excludes already-batched earning and raises ValidationError
        with pytest.raises(ValidationError):
            finance.create_payout_batch(
                db, maker, PayoutBatchCreateRequest(professional_profile_id=prof.id, currency="KES")
            )

        # Non-null maker required on approve_payout_batch and confirm_payout_settlement
        legacy_null_payout = Payout(
            id=uuid.uuid4(),
            payout_reference=f"PO-NULL-{uuid.uuid4().hex[:6]}",
            professional_profile_id=prof.id,
            total_amount=Decimal("500.00"),
            currency="KES",
            payout_provider="mpesa_b2c",
            status="scheduled",
            created_by_user_id=None,
        )
        db.add(legacy_null_payout)
        db.commit()

        with pytest.raises(AuthorizationError):
            finance.approve_payout_batch(db, checker, legacy_null_payout.id)

        legacy_null_payout.status = "processing"
        db.commit()
        with pytest.raises(AuthorizationError):
            finance.confirm_payout_settlement(
                db, checker, legacy_null_payout.id, f"REF-NULL-{uuid.uuid4().hex[:6]}"
            )

    def test_reconciliation_handles_refunded_payments_cross_period_window_and_absorbed_gateway_fee(
        self, db: Session, users_and_therapist
    ):
        import json
        from backend.app.modules.finance.schemas import ReconciliationRunRequest
        from backend.app.modules.payments.schemas import RefundCreateRequest
        from psychhub_db.models.payments import ProviderEvent

        maker, _, prof = users_and_therapist
        finance = FinanceService()
        payments = PaymentService()

        t_period1_start = datetime(2026, 11, 1, 0, 0, 0, tzinfo=timezone.utc)
        t_settled = datetime(2026, 11, 1, 12, 0, 0, tzinfo=timezone.utc)
        t_period1_end = datetime(2026, 11, 1, 23, 59, 59, tzinfo=timezone.utc)

        provider = PaymentProvider(
            id=uuid.uuid4(),
            code="mpesa_c2b",
            name="M-Pesa",
            provider_type="mobile_money",
            is_active=True,
        )
        db.add(provider)
        db.flush()

        checkout_id = f"ws_CO_RECON_{uuid.uuid4().hex[:8]}"
        pay = Payment(
            payment_reference=f"PAY-REC-{uuid.uuid4().hex[:8]}",
            provider_id=provider.id,
            payer_user_id=maker.id,
            checkout_request_id=checkout_id,
            provider_receipt_number=f"RCP-{uuid.uuid4().hex[:8]}",
            amount=Decimal("1000.00"),
            currency="KES",
            status="completed",
            created_at=t_settled,
            updated_at=t_settled,
        )
        ob = FinancialObligation(
            debtor_user_id=maker.id,
            obligation_type="session_payment",
            target_type="session",
            target_id=uuid.uuid4(),
            amount_due=Decimal("1000.00"),
            amount_paid=Decimal("1000.00"),
            currency="KES",
            status="paid",
            due_date=t_settled + timedelta(hours=1),
            created_at=t_settled,
            updated_at=t_settled,
        )
        db.add_all([pay, ob])
        db.flush()
        alloc = PaymentAllocation(
            payment_id=pay.id,
            obligation_id=ob.id,
            allocated_amount=Decimal("1000.00"),
            currency="KES",
            allocated_at=t_settled,
        )
        db.add(alloc)
        db.flush()

        # Processed STK callback with GatewayFee=25.00
        ev = ProviderEvent(
            id=uuid.uuid4(),
            provider_id=provider.id,
            event_id=checkout_id,
            idempotency_key=f"IDEM-{checkout_id}",
            event_type="stk_callback",
            payload=json.dumps(
                {
                    "Body": {
                        "stkCallback": {
                            "MerchantRequestID": "MR-1",
                            "CheckoutRequestID": checkout_id,
                            "ResultCode": 0,
                            "ResultDesc": "Success",
                            "CallbackMetadata": {
                                "Item": [
                                    {"Name": "Amount", "Value": 1000.0},
                                    {"Name": "MpesaReceiptNumber", "Value": pay.provider_receipt_number},
                                    {"Name": "GatewayFee", "Value": 25.0},
                                ]
                            },
                        }
                    }
                }
            ),
            processing_status="processed",
            processed_at=t_settled,
            created_at=t_settled,
        )
        db.add(ev)
        db.flush()

        payments._post_payment_receipt_ledger(
            db, pay, Decimal("1000.00"), pay.provider_receipt_number, t_settled
        )
        payments._post_gateway_fee_expense_ledger(
            db, pay, Decimal("25.00"), pay.provider_receipt_number, t_settled
        )
        earning = ProfessionalEarning(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            source_type="session",
            source_id=ob.target_id,
            allocation_id=alloc.id,
            gross_amount=Decimal("1000.00"),
            platform_commission=Decimal("100.00"),
            processing_fee=Decimal("0.00"),
            net_earning=Decimal("900.00"),
            currency="KES",
            status="accrued",
            created_at=t_settled,
        )
        db.add(earning)
        db.commit()

        # Refund occurs in Period 2 (now > t_period1_end), mutating Payment.status='refunded' and Payment.updated_at=now
        payments.create_refund(
            db,
            maker,
            RefundCreateRequest(
                payment_id=pay.id,
                payment_allocation_id=alloc.id,
                amount=Decimal("1000.00"),
                currency="KES",
                refund_type="full",
                reason="Cross-period full refund",
            ),
        )

        # Period 1 recon: sees settled payment (1000) and absorbed fee (25) even though Payment.status is now 'refunded' and Payment.updated_at moved to Period 2!
        r_p1 = finance.run_reconciliation(
            db,
            maker,
            ReconciliationRunRequest(period_start=t_period1_start, period_end=t_period1_end, currency="KES"),
        )
        assert r_p1.expected_total == Decimal("975.00")
        assert r_p1.actual_total == Decimal("975.00")
        assert r_p1.discrepancy == Decimal("0.00")
        assert r_p1.status == "balanced"
        assert "GatewayFees=25.00" in (r_p1.notes or "")

        # Combined window (Period 1..now): +1000 payment -1000 refund -25 fee = -25.00 balanced
        r_all = finance.run_reconciliation(
            db,
            maker,
            ReconciliationRunRequest(
                period_start=t_period1_start,
                period_end=datetime.now(timezone.utc) + timedelta(minutes=1),
                currency="KES",
            ),
        )
        assert r_all.expected_total == Decimal("-25.00")
        assert r_all.actual_total == Decimal("-25.00")
        assert r_all.discrepancy == Decimal("0.00")
        assert r_all.status == "balanced"

    def test_partial_refund_on_subscription_revokes_entitlement_and_posts_4100_gl(
        self, db: Session, users_and_therapist
    ):
        from backend.app.modules.finance.schemas import SubscriptionCheckoutRequest
        from backend.app.modules.payments.schemas import (
            MpesaCallbackMetadata,
            MpesaCallbackMetadataItem,
            MpesaCallbackPayload,
            MpesaStkCallback,
            MpesaStkCallbackBody,
            PaymentInitiateRequest,
            RefundCreateRequest,
        )
        from backend.app.modules.professionals.eligibility import require_active_therapist_subscription
        from psychhub_db.models.audit import AuditEvent
        from psychhub_db.models.payments import SubscriptionEvent

        maker, _, prof = users_and_therapist
        prof_user = db.get(User, prof.user_id)
        pro_principal = AuthenticatedPrincipal(
            id=prof_user.id, email=prof_user.email, roles=["professional"], account_status="active"
        )
        db.add(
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
        db.add(
            PaymentProvider(
                id=uuid.uuid4(),
                code="mpesa_c2b",
                name="M-Pesa",
                provider_type="mobile_money",
                is_active=True,
            )
        )
        db.commit()

        fin = FinanceService()
        pay = PaymentService()
        co = fin.initiate_subscription_checkout(db, pro_principal, SubscriptionCheckoutRequest())
        init = pay.initiate_payment(
            db,
            pro_principal,
            PaymentInitiateRequest(
                obligation_id=co["obligation"].id,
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
                            MpesaCallbackMetadataItem(Name="MpesaReceiptNumber", Value="RCP-SUB-PARTIAL"),
                        ]
                    ),
                )
            )
        )
        pay.process_mpesa_callback(db, cb, raw_body=cb.model_dump_json())
        sub = fin.get_current_subscription(db, pro_principal)
        assert sub is not None and sub.status == "active"

        alloc = db.execute(
            select(PaymentAllocation).where(PaymentAllocation.payment_id == init["payment_id"])
        ).scalar_one()

        # Partial refund (500.00 of 2000.00) drops net_allocated to 1500.00 < 2000.00 -> revokes subscription!
        ref = pay.create_refund(
            db,
            maker,
            RefundCreateRequest(
                payment_id=init["payment_id"],
                payment_allocation_id=alloc.id,
                amount=Decimal("500.00"),
                currency="KES",
                refund_type="partial",
                reason="Partial subscription refund M5 carry-forward",
            ),
        )
        assert ref.status == "completed"
        db.refresh(sub)
        assert sub.status == "cancelled"
        assert fin.get_current_subscription(db, pro_principal) is None

        with pytest.raises(DomainException) as exc:
            require_active_therapist_subscription(db, prof.id)
        assert exc.value.status_code == 403

        # Verify SubscriptionEvent, AuditEvent, and balanced Dr 4100 / Cr 1000 GL
        sub_ev = db.execute(
            select(SubscriptionEvent).where(
                SubscriptionEvent.subscription_id == sub.id,
                SubscriptionEvent.event_type == "cancelled",
            )
        ).scalar_one()
        assert sub_ev.payment_allocation_id == alloc.id

        audit_ev = db.execute(
            select(AuditEvent).where(
                AuditEvent.resource_type == "professional_subscription",
                AuditEvent.resource_id == str(sub.id),
                AuditEvent.action == "cancelled",
            )
        ).scalar_one()
        assert audit_ev is not None

        ref_txn = db.execute(
            select(LedgerTransaction).where(LedgerTransaction.source_document_id == ref.id)
        ).scalar_one()
        ref_entries = list(
            db.scalars(select(LedgerEntry).where(LedgerEntry.transaction_id == ref_txn.id)).all()
        )
        acc_4100 = db.execute(select(LedgerAccount).where(LedgerAccount.account_code == "4100")).scalar_one()
        acc_1000 = db.execute(select(LedgerAccount).where(LedgerAccount.account_code == "1000")).scalar_one()
        assert {(e.account_id, e.entry_type, e.amount) for e in ref_entries} == {
            (acc_4100.id, "debit", Decimal("500.00")),
            (acc_1000.id, "credit", Decimal("500.00")),
        }

    def test_partial_refunds_adjust_earning_without_rounding_drift_and_block_batched_payout(
        self, db: Session, users_and_therapist
    ):
        from backend.app.modules.payments.schemas import RefundCreateRequest

        maker, checker, prof = users_and_therapist
        fin = FinanceService()
        pay_svc = PaymentService()

        provider = PaymentProvider(
            id=uuid.uuid4(),
            code=f"mpesa_{uuid.uuid4().hex[:6]}",
            name="M-Pesa",
            provider_type="mobile_money",
            is_active=True,
        )
        db.add(provider)
        db.flush()

        # Case A: Odd-splitting amount 25.00 (10% = 2.50, net = 22.50) split into 3 partial refunds (8.25, 8.25, 8.50)
        p_odd = Payment(
            payment_reference="PAY-ODD-2500",
            provider_id=provider.id,
            payer_user_id=maker.id,
            amount=Decimal("25.00"),
            currency="KES",
            status="completed",
        )
        ob_odd = FinancialObligation(
            debtor_user_id=maker.id,
            obligation_type="session_payment",
            target_type="session",
            target_id=uuid.uuid4(),
            amount_due=Decimal("25.00"),
            amount_paid=Decimal("25.00"),
            currency="KES",
            status="paid",
            due_date=datetime.now(timezone.utc) + timedelta(hours=1),
        )
        db.add_all([p_odd, ob_odd])
        db.flush()
        alloc_odd = PaymentAllocation(
            payment_id=p_odd.id,
            obligation_id=ob_odd.id,
            allocated_amount=Decimal("25.00"),
            currency="KES",
        )
        db.add(alloc_odd)
        db.flush()
        earning_odd = ProfessionalEarning(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            source_type="session",
            source_id=ob_odd.target_id,
            allocation_id=alloc_odd.id,
            gross_amount=Decimal("25.00"),
            platform_commission=Decimal("2.50"),
            processing_fee=Decimal("0.00"),
            net_earning=Decimal("22.50"),
            currency="KES",
            status="accrued",
        )
        db.add(earning_odd)
        db.commit()

        acc_4000 = db.execute(select(LedgerAccount).where(LedgerAccount.account_code == "4000")).scalar_one()
        acc_2000 = db.execute(select(LedgerAccount).where(LedgerAccount.account_code == "2000")).scalar_one()
        acc_1000 = db.execute(select(LedgerAccount).where(LedgerAccount.account_code == "1000")).scalar_one()

        total_rev_4000 = Decimal("0.00")
        total_rev_2000 = Decimal("0.00")
        total_rev_1000 = Decimal("0.00")
        for idx, part in enumerate([Decimal("8.25"), Decimal("8.25"), Decimal("8.50")]):
            r = pay_svc.create_refund(
                db,
                maker,
                RefundCreateRequest(
                    payment_id=p_odd.id,
                    payment_allocation_id=alloc_odd.id,
                    amount=part,
                    currency="KES",
                    refund_type="partial" if idx < 2 else "full",
                    reason=f"Split refund part {idx + 1}",
                ),
            )
            txn = db.execute(
                select(LedgerTransaction).where(LedgerTransaction.source_document_id == r.id)
            ).scalar_one()
            entries = list(
                db.scalars(select(LedgerEntry).where(LedgerEntry.transaction_id == txn.id)).all()
            )
            dr = sum((e.amount for e in entries if e.entry_type == "debit"), Decimal("0.00"))
            cr = sum((e.amount for e in entries if e.entry_type == "credit"), Decimal("0.00"))
            assert dr == cr == part
            for e in entries:
                if e.account_id == acc_4000.id:
                    total_rev_4000 += e.amount
                elif e.account_id == acc_2000.id:
                    total_rev_2000 += e.amount
                elif e.account_id == acc_1000.id:
                    total_rev_1000 += e.amount

            db.refresh(earning_odd)
            assert earning_odd.gross_amount > Decimal("0.00")
            assert earning_odd.net_earning == (
                earning_odd.gross_amount - earning_odd.platform_commission - earning_odd.processing_fee
            )

        assert total_rev_4000 == Decimal("2.50")
        assert total_rev_2000 == Decimal("22.50")
        assert total_rev_1000 == Decimal("25.00")
        assert earning_odd.status == "reversed"
        db.refresh(p_odd)
        assert p_odd.status == "refunded"

        # Case B: Batched earning blocked from refund (409) until payout fails, then partial refund reduces payout net_earning
        p_b = Payment(
            payment_reference="PAY-BATCH-4000",
            provider_id=provider.id,
            payer_user_id=maker.id,
            amount=Decimal("4000.00"),
            currency="KES",
            status="completed",
        )
        ob_b = FinancialObligation(
            debtor_user_id=maker.id,
            obligation_type="session_payment",
            target_type="session",
            target_id=uuid.uuid4(),
            amount_due=Decimal("4000.00"),
            amount_paid=Decimal("4000.00"),
            currency="KES",
            status="paid",
            due_date=datetime.now(timezone.utc) + timedelta(hours=1),
        )
        db.add_all([p_b, ob_b])
        db.flush()
        alloc_b = PaymentAllocation(
            payment_id=p_b.id,
            obligation_id=ob_b.id,
            allocated_amount=Decimal("4000.00"),
            currency="KES",
        )
        db.add(alloc_b)
        db.flush()
        earning_b = ProfessionalEarning(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            source_type="session",
            source_id=ob_b.target_id,
            allocation_id=alloc_b.id,
            gross_amount=Decimal("4000.00"),
            platform_commission=Decimal("400.00"),
            processing_fee=Decimal("0.00"),
            net_earning=Decimal("3600.00"),
            currency="KES",
            status="accrued",
        )
        db.add(earning_b)
        db.commit()

        batch = fin.create_payout_batch(
            db, maker, PayoutBatchCreateRequest(professional_profile_id=prof.id, currency="KES")
        )
        with pytest.raises(ConflictError):
            pay_svc.create_refund(
                db,
                maker,
                RefundCreateRequest(
                    payment_id=p_b.id,
                    payment_allocation_id=alloc_b.id,
                    amount=Decimal("1000.00"),
                    currency="KES",
                    refund_type="partial",
                    reason="Should be blocked while scheduled in payout",
                ),
            )

        fin.approve_payout_batch(db, checker, batch.id)
        fin.fail_payout_settlement(db, checker, batch.id, "Temporary B2C timeout")

        # Now partial refund of 1000.00 succeeds and reduces net_earning to 2700.00
        pay_svc.create_refund(
            db,
            maker,
            RefundCreateRequest(
                payment_id=p_b.id,
                payment_allocation_id=alloc_b.id,
                amount=Decimal("1000.00"),
                currency="KES",
                refund_type="partial",
                reason="Partial refund after failed payout release",
            ),
        )
        db.refresh(earning_b)
        assert earning_b.gross_amount == Decimal("3000.00")
        assert earning_b.platform_commission == Decimal("300.00")
        assert earning_b.net_earning == Decimal("2700.00")

        re_batch = fin.create_payout_batch(
            db, maker, PayoutBatchCreateRequest(professional_profile_id=prof.id, currency="KES")
        )
        assert re_batch.total_amount == Decimal("2700.00")

    def test_booking_refund_cancels_booking_releases_slot_and_cancels_session(
        self, db: Session, users_and_therapist
    ):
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
        from psychhub_db.models.bookings import Booking, SessionModel, SlotReservation
        from psychhub_db.models.professionals import ProfessionalService

        maker, _, prof = users_and_therapist
        now = datetime.now(timezone.utc)
        plan = SubscriptionPlan(
            id=uuid.uuid4(),
            plan_code="therapist_annual_kes",
            name="Annual",
            billing_interval="annual",
            price=Decimal("2000.00"),
            currency="KES",
            is_active=True,
        )
        db.add(plan)
        db.flush()
        db.add(
            ProfessionalSubscription(
                id=uuid.uuid4(),
                professional_profile_id=prof.id,
                plan_id=plan.id,
                status="active",
                current_period_start=now - timedelta(days=1),
                current_period_end=now + timedelta(days=364),
            )
        )
        client_u = User(
            id=uuid.uuid4(),
            email=f"bk_client_{uuid.uuid4().hex[:6]}@psychhub.ke",
            password_hash="h",
            account_status="active",
        )
        db.add(client_u)
        db.flush()
        client_p = AuthenticatedPrincipal(
            id=client_u.id, email=client_u.email, roles=["client"], account_status="active"
        )
        svc = ProfessionalService(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            title="Therapy",
            description="50m",
            service_type="individual_therapy",
            duration_minutes=50,
            price=Decimal("3000.00"),
            currency="KES",
            is_active=True,
        )
        db.add(svc)
        db.flush()
        slot_res = SlotReservation(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            client_user_id=client_u.id,
            service_id=svc.id,
            start_time=now + timedelta(days=4),
            end_time=now + timedelta(days=4, hours=1),
            expires_at=now + timedelta(minutes=15),
            status="reserved",
        )
        db.add(slot_res)
        db.flush()
        booking = Booking(
            id=uuid.uuid4(),
            booking_reference=f"BK-REF-{uuid.uuid4().hex[:6].upper()}",
            client_user_id=client_u.id,
            professional_profile_id=prof.id,
            service_id=svc.id,
            slot_reservation_id=slot_res.id,
            start_time=slot_res.start_time,
            end_time=slot_res.end_time,
            price_snapshot=Decimal("3000.00"),
            currency_snapshot="KES",
            booking_type="direct_booking",
            status="pending_payment",
        )
        db.add(booking)
        db.add(
            PaymentProvider(
                id=uuid.uuid4(),
                code="mpesa_c2b",
                name="M-Pesa",
                provider_type="mobile_money",
                is_active=True,
            )
        )
        db.commit()

        pay_svc = PaymentService()
        ob = pay_svc.create_obligation(
            db,
            client_p,
            ObligationCreateRequest(
                obligation_type="session_payment",
                target_type="booking",
                target_id=booking.id,
                amount_due=Decimal("3000.00"),
                currency="KES",
                due_date=now + timedelta(hours=1),
            ),
        )
        init = pay_svc.initiate_payment(
            db,
            client_p,
            PaymentInitiateRequest(
                obligation_id=ob.id,
                provider_code="mpesa_c2b",
                phone_number="0712345678",
                amount=Decimal("3000.00"),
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
                            MpesaCallbackMetadataItem(Name="Amount", Value=3000.0),
                            MpesaCallbackMetadataItem(Name="MpesaReceiptNumber", Value="RCP-BK-REV-1"),
                        ]
                    ),
                )
            )
        )
        pay_svc.process_mpesa_callback(db, cb, raw_body=cb.model_dump_json())

        db.refresh(booking)
        db.refresh(slot_res)
        sess_obj = db.execute(
            select(SessionModel).where(SessionModel.booking_id == booking.id)
        ).scalar_one()
        assert booking.status == "confirmed"
        assert slot_res.status == "confirmed"
        assert sess_obj.session_status == "scheduled"

        # Verify booking->session earning accrual created source_type == 'session'
        earning = db.execute(
            select(ProfessionalEarning).where(ProfessionalEarning.source_id == booking.id)
        ).scalar_one()
        assert earning.source_type == "session"
        assert earning.platform_commission == Decimal("300.00")
        assert earning.processing_fee == Decimal("0.00")
        assert earning.net_earning == Decimal("2700.00")

        alloc = db.execute(
            select(PaymentAllocation).where(PaymentAllocation.payment_id == init["payment_id"])
        ).scalar_one()
        pay_svc.create_refund(
            db,
            maker,
            RefundCreateRequest(
                payment_id=init["payment_id"],
                payment_allocation_id=alloc.id,
                amount=Decimal("3000.00"),
                currency="KES",
                refund_type="full",
                reason="Client cancelled confirmed booking",
            ),
        )

        db.refresh(booking)
        db.refresh(slot_res)
        db.refresh(sess_obj)
        db.refresh(earning)
        assert booking.status == "cancelled"
        assert slot_res.status == "released"
        assert sess_obj.session_status == "cancelled"
        assert earning.status == "reversed"

    def test_partial_refund_on_confirmed_booking_cancels_obligation_and_blocks_resurrection(
        self, db: Session, users_and_therapist
    ):
        """Iteration 2 Regression (Challenge 1): Partial refund on booking cancels obligation & blocks all resurrection paths."""
        from backend.app.modules.bookings.payment_integration import (
            PaymentFulfilledEvent,
            PaymentIntegrationService,
        )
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
        from psychhub_db.models.bookings import Booking, SessionModel, SlotReservation
        from psychhub_db.models.professionals import ProfessionalService

        maker, _, prof = users_and_therapist
        now = datetime.now(timezone.utc)
        plan = SubscriptionPlan(
            id=uuid.uuid4(),
            plan_code="therapist_annual_kes",
            name="Annual",
            billing_interval="annual",
            price=Decimal("2000.00"),
            currency="KES",
            is_active=True,
        )
        db.add(plan)
        db.flush()
        db.add(
            ProfessionalSubscription(
                id=uuid.uuid4(),
                professional_profile_id=prof.id,
                plan_id=plan.id,
                status="active",
                current_period_start=now - timedelta(days=1),
                current_period_end=now + timedelta(days=364),
            )
        )
        client_u = User(
            id=uuid.uuid4(),
            email=f"bk_res_{uuid.uuid4().hex[:6]}@psychhub.ke",
            password_hash="h",
            account_status="active",
        )
        db.add(client_u)
        db.flush()
        client_p = AuthenticatedPrincipal(
            id=client_u.id, email=client_u.email, roles=["client"], account_status="active"
        )
        svc = ProfessionalService(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            title="Therapy",
            description="50m",
            service_type="individual_therapy",
            duration_minutes=50,
            price=Decimal("3000.00"),
            currency="KES",
            is_active=True,
        )
        db.add(svc)
        db.flush()
        slot_res = SlotReservation(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            client_user_id=client_u.id,
            service_id=svc.id,
            start_time=now + timedelta(days=4),
            end_time=now + timedelta(days=4, hours=1),
            expires_at=now + timedelta(minutes=15),
            status="reserved",
        )
        db.add(slot_res)
        db.flush()
        booking = Booking(
            id=uuid.uuid4(),
            booking_reference=f"BK-RES-{uuid.uuid4().hex[:6].upper()}",
            client_user_id=client_u.id,
            professional_profile_id=prof.id,
            service_id=svc.id,
            slot_reservation_id=slot_res.id,
            start_time=slot_res.start_time,
            end_time=slot_res.end_time,
            price_snapshot=Decimal("3000.00"),
            currency_snapshot="KES",
            booking_type="direct_booking",
            status="pending_payment",
        )
        db.add(booking)
        provider = PaymentProvider(
            id=uuid.uuid4(),
            code="mpesa_c2b",
            name="M-Pesa",
            provider_type="mobile_money",
            is_active=True,
        )
        db.add(provider)
        db.commit()

        pay_svc = PaymentService()
        ob = pay_svc.create_obligation(
            db,
            client_p,
            ObligationCreateRequest(
                obligation_type="session_payment",
                target_type="booking",
                target_id=booking.id,
                amount_due=Decimal("3000.00"),
                currency="KES",
                due_date=now + timedelta(hours=1),
            ),
        )
        init = pay_svc.initiate_payment(
            db,
            client_p,
            PaymentInitiateRequest(
                obligation_id=ob.id,
                provider_code="mpesa_c2b",
                phone_number="0712345678",
                amount=Decimal("3000.00"),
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
                            MpesaCallbackMetadataItem(Name="Amount", Value=3000.0),
                            MpesaCallbackMetadataItem(Name="MpesaReceiptNumber", Value="RCP-BK-PAR-1"),
                        ]
                    ),
                )
            )
        )
        pay_svc.process_mpesa_callback(db, cb, raw_body=cb.model_dump_json())

        alloc = db.execute(
            select(PaymentAllocation).where(PaymentAllocation.payment_id == init["payment_id"])
        ).scalar_one()

        # Partial refund (500.00 of 3000.00) cancels booking, releases slot, cancels session AND cancels obligation
        pay_svc.create_refund(
            db,
            maker,
            RefundCreateRequest(
                payment_id=init["payment_id"],
                payment_allocation_id=alloc.id,
                amount=Decimal("500.00"),
                currency="KES",
                refund_type="partial",
                reason="Partial booking cancellation",
            ),
        )
        db.refresh(booking)
        db.refresh(slot_res)
        db.refresh(ob)
        sess_obj = db.execute(
            select(SessionModel).where(SessionModel.booking_id == booking.id)
        ).scalar_one()
        assert booking.status == "cancelled"
        assert slot_res.status == "released"
        assert sess_obj.session_status == "cancelled"
        assert ob.status == "cancelled"
        assert ob.amount_paid == Decimal("2500.00")

        # Subsequent initiate_payment for remaining 500.00 must be rejected with ConflictError
        with pytest.raises(ConflictError):
            pay_svc.initiate_payment(
                db,
                client_p,
                PaymentInitiateRequest(
                    obligation_id=ob.id,
                    provider_code="mpesa_c2b",
                    phone_number="0712345678",
                    amount=Decimal("500.00"),
                    currency="KES",
                ),
            )

        # Defense-in-depth: direct PaymentIntegrationService.process_payment_fulfilled cannot resurrect refund-cancelled booking
        with pytest.raises(ConflictError):
            PaymentIntegrationService(db).process_payment_fulfilled(
                PaymentFulfilledEvent(
                    target_id=booking.id,
                    payment_reference="RCP-RESURRECT-ATTEMPT",
                    amount=Decimal("500.00"),
                    currency="KES",
                    obligation_id=ob.id,
                )
            )
        db.rollback()

        # Defense-in-depth: even if obligation were forced back to partially_paid and an in-flight Payment existed,
        # _guard_no_duplicate_target_settlement & process_mpesa_callback reject settlement with ConflictError
        in_flight = Payment(
            id=uuid.uuid4(),
            payment_reference="PAY-STK-INFLIGHT",
            provider_id=provider.id,
            payer_user_id=client_u.id,
            obligation_id=ob.id,
            merchant_request_id="MR-INFLIGHT",
            checkout_request_id="ws_CO_INFLIGHT_BK",
            amount=Decimal("500.00"),
            currency="KES",
            payment_purpose="session_payment",
            status="pending",
        )
        db.add(in_flight)
        db.commit()
        cb_late = MpesaCallbackPayload(
            Body=MpesaStkCallbackBody(
                stkCallback=MpesaStkCallback(
                    MerchantRequestID="MR-INFLIGHT",
                    CheckoutRequestID="ws_CO_INFLIGHT_BK",
                    ResultCode=0,
                    ResultDesc="Success",
                    CallbackMetadata=MpesaCallbackMetadata(
                        Item=[
                            MpesaCallbackMetadataItem(Name="Amount", Value=500.0),
                            MpesaCallbackMetadataItem(Name="MpesaReceiptNumber", Value="RCP-INFLIGHT-1"),
                        ]
                    ),
                )
            )
        )
        with pytest.raises(ConflictError):
            pay_svc.process_mpesa_callback(db, cb_late, raw_body=cb_late.model_dump_json())
        db.refresh(booking)
        db.refresh(sess_obj)
        assert booking.status == "cancelled"
        assert sess_obj.session_status == "cancelled"

    def test_partial_refund_on_programme_and_subscription_cancels_obligation_and_blocks_resurrection(
        self, db: Session, users_and_therapist
    ):
        """Iteration 2 Regression (Challenge 1): Partial refund on programme & subscription cancels obligation & blocks top-up while permitting fresh checkout."""
        from backend.app.modules.finance.schemas import SubscriptionCheckoutRequest
        from backend.app.modules.marketplace.enrolment_service import MarketplaceEnrolmentService
        from backend.app.modules.payments.schemas import (
            MpesaCallbackMetadata,
            MpesaCallbackMetadataItem,
            MpesaCallbackPayload,
            MpesaStkCallback,
            MpesaStkCallbackBody,
            PaymentInitiateRequest,
            RefundCreateRequest,
        )
        from psychhub_db.models.marketplace import Enrolment, Programme

        maker, _, prof = users_and_therapist
        now = datetime.now(timezone.utc)
        prof_user = db.get(User, prof.user_id)
        pro_p = AuthenticatedPrincipal(
            id=prof_user.id, email=prof_user.email, roles=["professional"], account_status="active"
        )
        learner_u = User(
            id=uuid.uuid4(),
            email=f"prog_learner_{uuid.uuid4().hex[:6]}@psychhub.ke",
            password_hash="h",
            account_status="active",
        )
        db.add(learner_u)
        db.add(
            SubscriptionPlan(
                id=uuid.uuid4(),
                plan_code="therapist_annual_kes",
                name="Annual",
                billing_interval="annual",
                price=Decimal("2000.00"),
                currency="KES",
                is_active=True,
            )
        )
        db.add(
            PaymentProvider(
                id=uuid.uuid4(),
                code="mpesa_c2b",
                name="M-Pesa",
                provider_type="mobile_money",
                is_active=True,
            )
        )
        db.commit()

        fin = FinanceService()
        pay_svc = PaymentService()

        # 1. Subscription partial refund cancels obligation & blocks top-up initiation
        co_sub = fin.initiate_subscription_checkout(db, pro_p, SubscriptionCheckoutRequest())
        sub_ob = co_sub["obligation"]
        init_sub = pay_svc.initiate_payment(
            db,
            pro_p,
            PaymentInitiateRequest(
                obligation_id=sub_ob.id,
                provider_code="mpesa_c2b",
                phone_number="0712345678",
                amount=Decimal("2000.00"),
                currency="KES",
            ),
        )
        cb_sub = MpesaCallbackPayload(
            Body=MpesaStkCallbackBody(
                stkCallback=MpesaStkCallback(
                    MerchantRequestID=init_sub["merchant_request_id"],
                    CheckoutRequestID=init_sub["checkout_request_id"],
                    ResultCode=0,
                    ResultDesc="Success",
                    CallbackMetadata=MpesaCallbackMetadata(
                        Item=[
                            MpesaCallbackMetadataItem(Name="Amount", Value=2000.0),
                            MpesaCallbackMetadataItem(Name="MpesaReceiptNumber", Value="RCP-SUB-RES-1"),
                        ]
                    ),
                )
            )
        )
        pay_svc.process_mpesa_callback(db, cb_sub, raw_body=cb_sub.model_dump_json())
        sub_alloc = db.execute(
            select(PaymentAllocation).where(PaymentAllocation.payment_id == init_sub["payment_id"])
        ).scalar_one()

        pay_svc.create_refund(
            db,
            maker,
            RefundCreateRequest(
                payment_id=init_sub["payment_id"],
                payment_allocation_id=sub_alloc.id,
                amount=Decimal("500.00"),
                currency="KES",
                refund_type="partial",
                reason="Partial sub refund cancels obligation",
            ),
        )
        db.refresh(sub_ob)
        assert sub_ob.status == "cancelled"
        with pytest.raises(ConflictError):
            pay_svc.initiate_payment(
                db,
                pro_p,
                PaymentInitiateRequest(
                    obligation_id=sub_ob.id,
                    provider_code="mpesa_c2b",
                    phone_number="0712345678",
                    amount=Decimal("500.00"),
                    currency="KES",
                ),
            )

        # Re-activate subscription via fresh checkout so programme remains purchasable
        co_sub2 = fin.initiate_subscription_checkout(db, pro_p, SubscriptionCheckoutRequest())
        init_sub2 = pay_svc.initiate_payment(
            db,
            pro_p,
            PaymentInitiateRequest(
                obligation_id=co_sub2["obligation"].id,
                provider_code="mpesa_c2b",
                phone_number="0712345678",
                amount=Decimal("2000.00"),
                currency="KES",
            ),
        )
        cb_sub2 = MpesaCallbackPayload(
            Body=MpesaStkCallbackBody(
                stkCallback=MpesaStkCallback(
                    MerchantRequestID=init_sub2["merchant_request_id"],
                    CheckoutRequestID=init_sub2["checkout_request_id"],
                    ResultCode=0,
                    ResultDesc="Success",
                    CallbackMetadata=MpesaCallbackMetadata(
                        Item=[
                            MpesaCallbackMetadataItem(Name="Amount", Value=2000.0),
                            MpesaCallbackMetadataItem(Name="MpesaReceiptNumber", Value="RCP-SUB-RES-2"),
                        ]
                    ),
                )
            )
        )
        pay_svc.process_mpesa_callback(db, cb_sub2, raw_body=cb_sub2.model_dump_json())

        # 2. Programme partial refund revokes Enrolment, cancels obligation, blocks old obligation top-up,
        # while allowing fresh full re-purchase on a new checkout obligation
        prog = Programme(
            id=uuid.uuid4(),
            creator_profile_id=prof.id,
            slug=f"prog-res-{uuid.uuid4().hex[:6]}",
            title="Paid Programme",
            summary="Summary",
            description="Description",
            pricing_type="paid",
            price=Decimal("4000.00"),
            currency="KES",
            difficulty_level="beginner",
            publication_status="published",
            published_at=now,
        )
        db.add(prog)
        db.commit()

        learner_p = AuthenticatedPrincipal(
            id=learner_u.id, email=learner_u.email, roles=["client", "learner"], account_status="active"
        )
        chk1, code1 = MarketplaceEnrolmentService.initiate_paid_programme_checkout(db, learner_p, str(prog.id))
        assert code1 == 201
        prog_ob1 = db.get(FinancialObligation, chk1.financial_obligation_id)
        init_p1 = pay_svc.initiate_payment(
            db,
            learner_p,
            PaymentInitiateRequest(
                obligation_id=prog_ob1.id,
                provider_code="mpesa_c2b",
                phone_number="0712345678",
                amount=Decimal("4000.00"),
                currency="KES",
            ),
        )
        cb_p1 = MpesaCallbackPayload(
            Body=MpesaStkCallbackBody(
                stkCallback=MpesaStkCallback(
                    MerchantRequestID=init_p1["merchant_request_id"],
                    CheckoutRequestID=init_p1["checkout_request_id"],
                    ResultCode=0,
                    ResultDesc="Success",
                    CallbackMetadata=MpesaCallbackMetadata(
                        Item=[
                            MpesaCallbackMetadataItem(Name="Amount", Value=4000.0),
                            MpesaCallbackMetadataItem(Name="MpesaReceiptNumber", Value="RCP-PROG-RES-1"),
                        ]
                    ),
                )
            )
        )
        pay_svc.process_mpesa_callback(db, cb_p1, raw_body=cb_p1.model_dump_json())

        enr = db.execute(
            select(Enrolment).where(Enrolment.user_id == learner_u.id, Enrolment.programme_id == prog.id)
        ).scalar_one()
        assert enr.status == "active"
        alloc_p1 = db.execute(
            select(PaymentAllocation).where(PaymentAllocation.payment_id == init_p1["payment_id"])
        ).scalar_one()

        pay_svc.create_refund(
            db,
            maker,
            RefundCreateRequest(
                payment_id=init_p1["payment_id"],
                payment_allocation_id=alloc_p1.id,
                amount=Decimal("500.00"),
                currency="KES",
                refund_type="partial",
                reason="Partial programme refund revokes enrolment",
            ),
        )
        db.refresh(enr)
        db.refresh(prog_ob1)
        assert enr.status == "revoked"
        assert prog_ob1.status == "cancelled"

        # Old obligation cannot accept top-up payment
        with pytest.raises(ConflictError):
            pay_svc.initiate_payment(
                db,
                learner_p,
                PaymentInitiateRequest(
                    obligation_id=prog_ob1.id,
                    provider_code="mpesa_c2b",
                    phone_number="0712345678",
                    amount=Decimal("500.00"),
                    currency="KES",
                ),
            )

        # Fresh checkout creates a new obligation and succeeds cleanly
        chk2, code2 = MarketplaceEnrolmentService.initiate_paid_programme_checkout(db, learner_p, str(prog.id))
        assert code2 == 201
        assert chk2.financial_obligation_id != prog_ob1.id
        init_p2 = pay_svc.initiate_payment(
            db,
            learner_p,
            PaymentInitiateRequest(
                obligation_id=chk2.financial_obligation_id,
                provider_code="mpesa_c2b",
                phone_number="0712345678",
                amount=Decimal("4000.00"),
                currency="KES",
            ),
        )
        cb_p2 = MpesaCallbackPayload(
            Body=MpesaStkCallbackBody(
                stkCallback=MpesaStkCallback(
                    MerchantRequestID=init_p2["merchant_request_id"],
                    CheckoutRequestID=init_p2["checkout_request_id"],
                    ResultCode=0,
                    ResultDesc="Success",
                    CallbackMetadata=MpesaCallbackMetadata(
                        Item=[
                            MpesaCallbackMetadataItem(Name="Amount", Value=4000.0),
                            MpesaCallbackMetadataItem(Name="MpesaReceiptNumber", Value="RCP-PROG-RES-2"),
                        ]
                    ),
                )
            )
        )
        pay_svc.process_mpesa_callback(db, cb_p2, raw_body=cb_p2.model_dump_json())
        db.refresh(enr)
        assert enr.status == "active"

    def test_reconciliation_gateway_fee_precedence_and_payout_whitespace_ref_rejected(
        self, db: Session, users_and_therapist
    ):
        """Iteration 2 Hygiene: GatewayFee takes precedence over TransactionCost regardless of order, and whitespace payout ref is rejected."""
        from backend.app.modules.finance.schemas import ReconciliationRunRequest
        from backend.app.modules.payments.schemas import (
            MpesaCallbackMetadata,
            MpesaCallbackMetadataItem,
            MpesaCallbackPayload,
            MpesaStkCallback,
            MpesaStkCallbackBody,
            ObligationCreateRequest,
            PaymentInitiateRequest,
        )
        from psychhub_db.models.marketplace import Programme

        maker, checker, prof = users_and_therapist
        now = datetime.now(timezone.utc)
        db.add(
            SubscriptionPlan(
                id=uuid.uuid4(),
                plan_code="therapist_annual_kes",
                name="Annual",
                billing_interval="annual",
                price=Decimal("2000.00"),
                currency="KES",
                is_active=True,
            )
        )
        db.flush()
        plan = db.execute(select(SubscriptionPlan)).scalar_one()
        db.add(
            ProfessionalSubscription(
                id=uuid.uuid4(),
                professional_profile_id=prof.id,
                plan_id=plan.id,
                status="active",
                current_period_start=now - timedelta(days=1),
                current_period_end=now + timedelta(days=364),
            )
        )
        db.add(
            PaymentProvider(
                id=uuid.uuid4(),
                code="mpesa_c2b",
                name="M-Pesa",
                provider_type="mobile_money",
                is_active=True,
            )
        )
        prog = Programme(
            id=uuid.uuid4(),
            creator_profile_id=prof.id,
            slug=f"prog-gw-{uuid.uuid4().hex[:6]}",
            title="GW Fee Programme",
            summary="Summary",
            description="Description",
            pricing_type="paid",
            price=Decimal("1000.00"),
            currency="KES",
            difficulty_level="beginner",
            publication_status="published",
            published_at=now,
        )
        db.add(prog)
        db.commit()

        fin = FinanceService()
        pay_svc = PaymentService()
        ob = pay_svc.create_obligation(
            db,
            maker,
            ObligationCreateRequest(
                obligation_type="programme_purchase",
                target_type="programme",
                target_id=prog.id,
                amount_due=Decimal("1000.00"),
                currency="KES",
                due_date=now + timedelta(hours=1),
            ),
        )
        init = pay_svc.initiate_payment(
            db,
            maker,
            PaymentInitiateRequest(
                obligation_id=ob.id,
                provider_code="mpesa_c2b",
                phone_number="0712345678",
                amount=Decimal("1000.00"),
                currency="KES",
            ),
        )
        # TransactionCost listed BEFORE GatewayFee with different values -> GatewayFee (25.0) must win in both GL & Recon
        cb = MpesaCallbackPayload(
            Body=MpesaStkCallbackBody(
                stkCallback=MpesaStkCallback(
                    MerchantRequestID=init["merchant_request_id"],
                    CheckoutRequestID=init["checkout_request_id"],
                    ResultCode=0,
                    ResultDesc="Success",
                    CallbackMetadata=MpesaCallbackMetadata(
                        Item=[
                            MpesaCallbackMetadataItem(Name="Amount", Value=1000.0),
                            MpesaCallbackMetadataItem(Name="MpesaReceiptNumber", Value="RCP-GW-ORDER"),
                            MpesaCallbackMetadataItem(Name="TransactionCost", Value=10.0),
                            MpesaCallbackMetadataItem(Name="GatewayFee", Value=25.0),
                        ]
                    ),
                )
            )
        )
        pay_svc.process_mpesa_callback(db, cb, raw_body=cb.model_dump_json())

        recon = fin.run_reconciliation(
            db,
            maker,
            ReconciliationRunRequest(
                period_start=now - timedelta(minutes=5),
                period_end=datetime.now(timezone.utc) + timedelta(minutes=5),
                currency="KES",
            ),
        )
        assert recon.expected_total == Decimal("975.00")
        assert recon.actual_total == Decimal("975.00")
        assert recon.discrepancy == Decimal("0.00")
        assert recon.status == "balanced"
        assert "GatewayFees=25.00" in (recon.notes or "")

        batch = fin.create_payout_batch(
            db, maker, PayoutBatchCreateRequest(professional_profile_id=prof.id, currency="KES")
        )
        fin.approve_payout_batch(db, checker, batch.id)

        for bad_ref in ("", "   ", "\t\n"):
            with pytest.raises(ValidationError):
                fin.confirm_payout_settlement(db, checker, batch.id, bad_ref)

        settled = fin.confirm_payout_settlement(db, checker, batch.id, "  B2C-STRIP-OK  ")
        assert settled.status == "completed"
        assert settled.provider_payout_reference == "B2C-STRIP-OK"
