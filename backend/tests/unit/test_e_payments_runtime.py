"""Unit & Invariant Tests for Group E Payments Runtime."""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import pytest
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

try:
    from app.core.events.outbox import OUTBOX_TABLE_NAME, FallbackTransactionalOutboxService
except ModuleNotFoundError:
    from backend.app.core.events.outbox import OUTBOX_TABLE_NAME, FallbackTransactionalOutboxService
from backend.app.core.auth.dependencies import AuthenticatedPrincipal
from backend.app.core.config import AppSettings, get_settings
from backend.app.core.exceptions import (
    AuthenticationError,
    AuthorizationError,
    ConflictError,
    NotFoundError,
    ValidationError,
)
from backend.app.modules.payments.client import MpesaClient, normalize_msisdn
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
from psychhub_db.core.base import Base
import psychhub_db.models  # noqa: F401
from psychhub_db.models.events import OutboxEvent
from psychhub_db.models.finance import LedgerAccount, LedgerEntry, LedgerTransaction
from psychhub_db.models.identity import User
from psychhub_db.models.marketplace import Programme
from psychhub_db.models.payments import (
    FinancialObligation,
    Payment,
    PaymentAllocation,
    PaymentProvider,
    ProfessionalEarning,
    ProfessionalSubscription,
    ProviderEvent,
    Refund,
    SubscriptionPlan,
)
from psychhub_db.models.professionals import (
    ProfessionalAuthorization,
    ProfessionalCategory,
    ProfessionalProfile,
)


def _seed_paid_programme(db_session: Session, price: Decimal, currency: str = "KES") -> Programme:
    """Seed a real eligible ProfessionalProfile + published paid Programme for obligation tests."""
    now = datetime.now(timezone.utc)
    creator_user = User(
        id=uuid.uuid4(),
        email=f"creator_{uuid.uuid4().hex[:8]}@test.psychhub.ke",
        password_hash="mock_hash",
        account_status="active",
        email_verified=True,
    )
    db_session.add(creator_user)
    db_session.flush()

    prof = ProfessionalProfile(
        id=uuid.uuid4(),
        user_id=creator_user.id,
        professional_title="Dr. Runtime Test",
        bio="Test practitioner",
        default_hourly_rate=Decimal("3000.00"),
        currency=currency,
        is_published=True,
    )
    db_session.add(prof)
    db_session.flush()

    auth = ProfessionalAuthorization(
        id=uuid.uuid4(),
        professional_profile_id=prof.id,
        authorization_status="authorized",
        authorized_by_user_id=creator_user.id,
        authorized_at=now - timedelta(days=1),
        expires_at=now + timedelta(days=365),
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
        id=uuid.uuid4(),
        professional_profile_id=prof.id,
        plan_id=plan.id,
        status="active",
        current_period_start=now - timedelta(days=1),
        current_period_end=now + timedelta(days=364),
    )
    db_session.add(sub)
    db_session.flush()

    prog = Programme(
        id=uuid.uuid4(),
        creator_profile_id=prof.id,
        slug=f"test-prog-{uuid.uuid4().hex[:8]}",
        title="Runtime Test Programme",
        summary="Test programme summary",
        description="Test programme description",
        pricing_type="paid",
        price=price,
        currency=currency,
        difficulty_level="intermediate",
        publication_status="published",
        published_at=now,
    )
    db_session.add(prog)
    db_session.commit()
    return prog


@pytest.fixture
def db_session():
    """Isolated in-memory SQLite database session with all schema models."""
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

    # Seed mobile money provider
    provider = PaymentProvider(
        id=uuid.uuid4(),
        code="mpesa_c2b",
        name="Safaricom M-Pesa",
        provider_type="mobile_money",
        is_active=True,
    )
    session.add(provider)

    session.commit()
    yield session
    session.close()


@pytest.fixture
def client_principal(db_session):
    u = User(
        id=uuid.uuid4(),
        email="learner@test.psychhub.ke",
        password_hash="mock_hash",
        account_status="active",
        email_verified=True,
    )
    db_session.add(u)
    db_session.commit()
    return AuthenticatedPrincipal(
        id=u.id,
        email=u.email,
        roles=["client", "learner"],
        permissions={"booking:create:self", "programme:enrol:self"},
    )


@pytest.fixture
def finance_principal(db_session):
    u = User(
        id=uuid.uuid4(),
        email="cfo@psychhub.ke",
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
        permissions={"finance:ledger:read", "payout:batch:approve"},
    )


class TestMpesaNormalizer:
    """Verifies MSISDN formatting per Kenyan carrier regulations."""

    def test_valid_phone_numbers(self):
        assert normalize_msisdn("0712345678") == "254712345678"
        assert normalize_msisdn("+254712345678") == "254712345678"
        assert normalize_msisdn("254712345678") == "254712345678"
        assert normalize_msisdn("0112345678") == "254112345678"
        assert normalize_msisdn(" +254 712 345 678 ") == "254712345678"

    def test_invalid_phone_numbers_rejected(self):
        with pytest.raises(ValueError):
            normalize_msisdn("0201234567")  # Landline
        with pytest.raises(ValueError):
            normalize_msisdn("+14155552671")  # US number
        with pytest.raises(ValueError):
            normalize_msisdn("invalid_phone")


class TestPaymentLifecycleAndLedger:
    """Tests obligation creation, STK push initiation, callback, and double-entry ledger."""

    def test_obligation_and_stk_initiation(self, db_session, client_principal):
        service = PaymentService()

        # 1. Create obligation against a real published paid programme
        prog = _seed_paid_programme(db_session, Decimal("3500.00"))
        ob_req = ObligationCreateRequest(
            obligation_type="programme_purchase",
            target_type="programme",
            target_id=prog.id,
            amount_due=Decimal("3500.00"),
            currency="KES",
            due_date=datetime.now(timezone.utc) + timedelta(hours=2),
        )
        obligation = service.create_obligation(db_session, client_principal, ob_req)
        assert obligation.status == "pending"
        assert obligation.amount_paid == Decimal("0.00")

        # 2. Initiate STK push
        pay_req = PaymentInitiateRequest(
            obligation_id=obligation.id,
            provider_code="mpesa_c2b",
            phone_number="0712345678",
            amount=Decimal("3500.00"),
            currency="KES",
        )
        res = service.initiate_payment(db_session, client_principal, pay_req)
        assert res["status"] == "pending"
        assert res["checkout_request_id"].startswith("ws_CO_")
        assert res["payment_reference"].startswith("PAY-STK-")

        # Verify payment in DB
        payment = db_session.get(Payment, res["payment_id"])
        assert payment is not None
        assert payment.status == "pending"
        assert payment.amount == Decimal("3500.00")

    def test_successful_callback_settlement_and_ledger(self, db_session, client_principal):
        service = PaymentService()

        # Setup obligation and payment
        prog = _seed_paid_programme(db_session, Decimal("4000.00"))
        ob_req = ObligationCreateRequest(
            obligation_type="programme_purchase",
            target_type="programme",
            target_id=prog.id,
            amount_due=Decimal("4000.00"),
            currency="KES",
            due_date=datetime.now(timezone.utc) + timedelta(hours=1),
        )
        obligation = service.create_obligation(db_session, client_principal, ob_req)

        pay_req = PaymentInitiateRequest(
            obligation_id=obligation.id,
            provider_code="mpesa_c2b",
            phone_number="0722000000",
            amount=Decimal("4000.00"),
            currency="KES",
        )
        init_res = service.initiate_payment(db_session, client_principal, pay_req)

        # Construct callback payload
        checkout_id = init_res["checkout_request_id"]
        callback_payload = MpesaCallbackPayload(
            Body=MpesaStkCallbackBody(
                stkCallback=MpesaStkCallback(
                    MerchantRequestID="MR-1234",
                    CheckoutRequestID=checkout_id,
                    ResultCode=0,
                    ResultDesc="The service request is processed successfully.",
                    CallbackMetadata=MpesaCallbackMetadata(
                        Item=[
                            MpesaCallbackMetadataItem(Name="Amount", Value=4000.0),
                            MpesaCallbackMetadataItem(Name="MpesaReceiptNumber", Value="SKL1029384"),
                            MpesaCallbackMetadataItem(Name="PhoneNumber", Value=254722000000),
                        ]
                    ),
                )
            )
        )

        # Process callback
        settle_res = service.process_mpesa_callback(
            db_session, callback_payload, raw_body=callback_payload.model_dump_json()
        )
        assert settle_res["status"] == "completed"
        assert settle_res["receipt_number"] == "SKL1029384"

        # Verify DB payment is completed
        payment = db_session.get(Payment, init_res["payment_id"])
        assert payment.status == "completed"

        # Verify obligation is paid
        db_session.refresh(obligation)
        assert obligation.status == "paid"
        assert obligation.amount_paid == Decimal("4000.00")

        # Verify allocation created
        alloc = db_session.execute(
            select(PaymentAllocation).where(PaymentAllocation.payment_id == payment.id)
        ).scalar_one_or_none()
        assert alloc is not None
        assert alloc.allocated_amount == Decimal("4000.00")

        # Verify balanced ledger transactions exist
        txns = db_session.scalars(select(LedgerTransaction)).all()
        assert len(txns) >= 1
        for txn in txns:
            assert txn.is_posted is True
            # Debits must equal credits per transaction
            entries = db_session.scalars(
                select(LedgerEntry).where(LedgerEntry.transaction_id == txn.id)
            ).all()
            debits = sum(e.amount for e in entries if e.entry_type == "debit")
            credits = sum(e.amount for e in entries if e.entry_type == "credit")
            assert debits == credits, f"Transaction {txn.transaction_reference} is unbalanced: Dr={debits} Cr={credits}"

        # Verify outbox event emitted
        outbox_events = db_session.scalars(select(OutboxEvent)).all()
        assert any(e.event_type == "payment.fulfilled" for e in outbox_events)

    def test_duplicate_callback_idempotency_bypassed(self, db_session, client_principal):
        """Verify repeated webhook delivery with same parameters is flagged duplicate and does not duplicate allocations."""
        service = PaymentService()

        prog = _seed_paid_programme(db_session, Decimal("2000.00"))
        ob_req = ObligationCreateRequest(
            obligation_type="programme_purchase",
            target_type="programme",
            target_id=prog.id,
            amount_due=Decimal("2000.00"),
            currency="KES",
            due_date=datetime.now(timezone.utc) + timedelta(hours=1),
        )
        obligation = service.create_obligation(db_session, client_principal, ob_req)
        init_res = service.initiate_payment(
            db_session,
            client_principal,
            PaymentInitiateRequest(
                obligation_id=obligation.id,
                provider_code="mpesa_c2b",
                phone_number="0722000000",
                amount=Decimal("2000.00"),
                currency="KES",
            ),
        )

        checkout_id = init_res["checkout_request_id"]
        callback_payload = MpesaCallbackPayload(
            Body=MpesaStkCallbackBody(
                stkCallback=MpesaStkCallback(
                    MerchantRequestID="MR-999",
                    CheckoutRequestID=checkout_id,
                    ResultCode=0,
                    ResultDesc="The service request is processed successfully.",
                    CallbackMetadata=MpesaCallbackMetadata(
                        Item=[
                            MpesaCallbackMetadataItem(Name="Amount", Value=2000.0),
                            MpesaCallbackMetadataItem(Name="MpesaReceiptNumber", Value="RCP-IDEM-01"),
                        ]
                    ),
                )
            )
        )
        raw_json = callback_payload.model_dump_json()

        # Delivery 1: Success
        res1 = service.process_mpesa_callback(db_session, callback_payload, raw_body=raw_json)
        assert res1["status"] == "completed"

        # Count allocations and ledger entries after first delivery
        alloc_count_1 = db_session.scalar(select(func.count(PaymentAllocation.id)))
        ledger_count_1 = db_session.scalar(select(func.count(LedgerEntry.id)))

        # Delivery 2: Exact duplicate
        res2 = service.process_mpesa_callback(db_session, callback_payload, raw_body=raw_json)
        assert res2["status"] == "duplicate"

        # Invariant: Counts must NOT increase on duplicate callback
        alloc_count_2 = db_session.scalar(select(func.count(PaymentAllocation.id)))
        ledger_count_2 = db_session.scalar(select(func.count(LedgerEntry.id)))
        assert alloc_count_2 == alloc_count_1
        assert ledger_count_2 == ledger_count_1

    def test_failed_callback_handling(self, db_session, client_principal):
        """Verify failed callback (e.g. user cancelled STK push) marks payment failed without financial allocation."""
        service = PaymentService()

        prog = _seed_paid_programme(db_session, Decimal("1500.00"))
        ob_req = ObligationCreateRequest(
            obligation_type="programme_purchase",
            target_type="programme",
            target_id=prog.id,
            amount_due=Decimal("1500.00"),
            currency="KES",
            due_date=datetime.now(timezone.utc) + timedelta(hours=1),
        )
        obligation = service.create_obligation(db_session, client_principal, ob_req)
        init_res = service.initiate_payment(
            db_session,
            client_principal,
            PaymentInitiateRequest(
                obligation_id=obligation.id,
                provider_code="mpesa_c2b",
                phone_number="0722000000",
                amount=Decimal("1500.00"),
                currency="KES",
            ),
        )

        callback_payload = MpesaCallbackPayload(
            Body=MpesaStkCallbackBody(
                stkCallback=MpesaStkCallback(
                    MerchantRequestID="MR-FAIL",
                    CheckoutRequestID=init_res["checkout_request_id"],
                    ResultCode=1032,
                    ResultDesc="Request cancelled by user.",
                )
            )
        )
        res = service.process_mpesa_callback(
            db_session, callback_payload, raw_body=callback_payload.model_dump_json()
        )
        assert res["status"] == "failed"

        # Verify payment status
        payment = db_session.get(Payment, init_res["payment_id"])
        assert payment.status == "failed"
        assert "cancelled by user" in payment.failure_reason

        # Invariant: Obligation must remain pending, zero allocations created
        db_session.refresh(obligation)
        assert obligation.status == "pending"
        assert obligation.amount_paid == Decimal("0.00")
        alloc = db_session.scalar(select(func.count(PaymentAllocation.id)))
        assert alloc == 0

    def test_refund_cumulative_ceiling_enforced(self, db_session, client_principal, finance_principal):
        """Verify refund cannot exceed original allocation amount."""
        service = PaymentService()

        # Create paid allocation of 3,000 KES
        payment = Payment(
            id=uuid.uuid4(),
            payment_reference="PAY-REFUND-TEST",
            provider_id=db_session.scalar(select(PaymentProvider.id)),
            payer_user_id=client_principal.id,
            amount=Decimal("3000.00"),
            currency="KES",
            payment_purpose="programme_purchase",
            status="completed",
        )
        db_session.add(payment)

        obligation = FinancialObligation(
            id=uuid.uuid4(),
            debtor_user_id=client_principal.id,
            obligation_type="programme_purchase",
            target_type="programme",
            target_id=uuid.uuid4(),
            amount_due=Decimal("3000.00"),
            amount_paid=Decimal("3000.00"),
            currency="KES",
            status="paid",
            due_date=datetime.now(timezone.utc) + timedelta(days=1),
        )
        db_session.add(obligation)

        alloc = PaymentAllocation(
            id=uuid.uuid4(),
            payment_id=payment.id,
            obligation_id=obligation.id,
            allocated_amount=Decimal("3000.00"),
            currency="KES",
        )
        db_session.add(alloc)
        db_session.commit()

        # Partial refund 1: 1,500 KES (valid)
        r1_req = RefundCreateRequest(
            payment_id=payment.id,
            payment_allocation_id=alloc.id,
            amount=Decimal("1500.00"),
            currency="KES",
            refund_type="partial",
            reason="Partial dissatisfaction with module 1",
        )
        r1 = service.create_refund(db_session, finance_principal, r1_req)
        assert r1.status == "completed"
        assert r1.amount == Decimal("1500.00")

        # Partial refund 2: 2,000 KES (exceeds remaining 1,500 ceiling -> rejected)
        r2_req = RefundCreateRequest(
            payment_id=payment.id,
            payment_allocation_id=alloc.id,
            amount=Decimal("2000.00"),
            currency="KES",
            refund_type="partial",
            reason="Exceeding ceiling",
        )
        with pytest.raises(ValidationError) as exc:
            service.create_refund(db_session, finance_principal, r2_req)
        assert "exceeds original allocation" in str(exc.value)

        # Non-finance principal rejected (RBAC)
        with pytest.raises(AuthorizationError):
            service.create_refund(db_session, client_principal, r1_req)
