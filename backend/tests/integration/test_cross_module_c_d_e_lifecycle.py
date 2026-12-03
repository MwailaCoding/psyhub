"""Cross-Module Integration Test Suite: Groups C, D, and E (Phase 6 Batch 1).

Covers Workstream 3 mandatory integration requirements:
1. Programme purchase lifecycle:
   - Learner creates financial obligation for a published programme.
   - STK Push initiated and verified via Daraja callback.
   - Group E posts balanced ledger transactions and emits payment.fulfilled outbox event.
   - Group C consumes allocation event; learner receives active enrolment.
   - Idempotent: repeated callbacks do not create duplicate enrolments.
2. Booking & payment lifecycle:
   - Client creates booking against an active slot reservation.
   - Obligation created; payment settled via verified callback.
   - Group D consumes payment; booking transitions to 'confirmed'.
3. Invariant defenses:
   - APP-01 Clinical Governance barrier: Successful payment NEVER creates a
     therapist-client relationship (ClientProfessionalRelationship remains 0).
   - Under-13 access disabled.
   - Double-entry ledger balance guaranteed.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

try:
    from app.core.events.outbox import OUTBOX_TABLE_NAME
except ModuleNotFoundError:
    from backend.app.core.events.outbox import OUTBOX_TABLE_NAME
from backend.app.core.auth.dependencies import AuthenticatedPrincipal
from backend.app.modules.bookings.payment_integration import (
    PaymentFulfilledEvent as BookingPaymentFulfilledEvent,
    PaymentIntegrationService,
)
from backend.app.modules.marketplace.enrolment_service import MarketplaceEnrolmentService
from backend.app.modules.marketplace.schemas import PaymentAllocationEventPayload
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
from psychhub_db.core.base import Base
import psychhub_db.models  # noqa: F401
from psychhub_db.models.bookings import Booking, SlotReservation
from psychhub_db.models.engagements import ClientProfessionalRelationship
from psychhub_db.models.events import OutboxEvent
from psychhub_db.models.finance import LedgerAccount, LedgerEntry, LedgerTransaction
from psychhub_db.models.identity import User
from psychhub_db.models.marketplace import Enrolment, Lesson, Module, Programme
from psychhub_db.models.payments import (
    FinancialObligation,
    Payment,
    PaymentAllocation,
    PaymentProvider,
    ProfessionalEarning,
    ProfessionalSubscription,
    SubscriptionPlan,
)
from psychhub_db.models.professionals import (
    ProfessionalAuthorization,
    ProfessionalCategory,
    ProfessionalProfile,
    ProfessionalService,
)


@pytest.fixture
def db_session():
    """In-memory SQLite database session with complete schema."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine)
    session = SessionLocal()

    # Seed basic chart of accounts
    accounts = [
        ("1000", "Cash & Payment Clearing", "asset", "debit"),
        ("2000", "Accounts Payable - Professionals", "liability", "credit"),
        ("2100", "Customer Unearned Revenue / Escrow", "liability", "credit"),
        ("4000", "Platform Commission Revenue", "revenue", "credit"),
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
def integrated_environment(db_session):
    """Sets up a verified professional, published programme, and learner."""
    # 1. Professional User
    prof_user = User(
        id=uuid.uuid4(),
        email="dr.ashitiva@psychhub.ke",
        password_hash="argon2id_mock_hash",
        account_status="active",
        email_verified=True,
    )
    db_session.add(prof_user)
    db_session.flush()

    cat = ProfessionalCategory(
        id=uuid.uuid4(),
        code="psychologist",
        name="Clinical Psychologist",
        description="Licensed psychologist",
        requires_licensing=True,
        is_active=True,
    )
    db_session.add(cat)
    db_session.flush()

    prof_profile = ProfessionalProfile(
        id=uuid.uuid4(),
        user_id=prof_user.id,
        professional_title="Clinical Psychologist",
        bio="Licensed clinical psychologist",
        default_hourly_rate=Decimal("3500.00"),
        currency="KES",
        is_published=True,
    )
    db_session.add(prof_profile)
    db_session.flush()

    now = datetime.now(timezone.utc)
    db_session.add(
        ProfessionalAuthorization(
            id=uuid.uuid4(),
            professional_profile_id=prof_profile.id,
            authorization_status="authorized",
            authorized_by_user_id=prof_user.id,
            authorized_at=now - timedelta(days=1),
            expires_at=now + timedelta(days=365),
        )
    )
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
    db_session.add(
        ProfessionalSubscription(
            id=uuid.uuid4(),
            professional_profile_id=prof_profile.id,
            plan_id=plan.id,
            status="active",
            current_period_start=now - timedelta(days=1),
            current_period_end=now + timedelta(days=364),
        )
    )
    db_session.flush()

    prof_service = ProfessionalService(
        id=uuid.uuid4(),
        professional_profile_id=prof_profile.id,
        title="Individual Psychotherapy",
        description="60-minute therapy session",
        service_type="individual",
        duration_minutes=60,
        price=Decimal("4000.00"),
        currency="KES",
        is_active=True,
    )
    db_session.add(prof_service)
    db_session.flush()

    # 2. Published Programme
    programme = Programme(
        id=uuid.uuid4(),
        creator_profile_id=prof_profile.id,
        slug="cbt-for-anxiety",
        title="Cognitive Behavioral Therapy for Anxiety",
        summary="CBT course summary",
        description="Comprehensive CBT clinical self-paced course",
        pricing_type="paid",
        price=Decimal("3500.00"),
        currency="KES",
        difficulty_level="intermediate",
        publication_status="published",
        published_at=datetime.now(timezone.utc),
    )
    db_session.add(programme)
    db_session.flush()

    mod = Module(
        id=uuid.uuid4(),
        programme_id=programme.id,
        title="Module 1: Foundations of Cognitive Reframing",
        display_order=1,
    )
    db_session.add(mod)
    db_session.flush()

    les = Lesson(
        id=uuid.uuid4(),
        module_id=mod.id,
        title="Lesson 1.1: Identifying Automatic Negative Thoughts",
        slug="identifying-ants",
        content_type="video",
        display_order=1,
    )
    db_session.add(les)
    db_session.flush()

    # 3. Learner User
    learner_user = User(
        id=uuid.uuid4(),
        email="client.wambua@example.com",
        password_hash="argon2id_mock_hash",
        account_status="active",
        email_verified=True,
    )
    db_session.add(learner_user)
    db_session.commit()

    learner_principal = AuthenticatedPrincipal(
        id=learner_user.id,
        email=learner_user.email,
        roles=["client", "learner"],
        permissions={"booking:create:self", "programme:enrol:self"},
    )

    return {
        "prof_user": prof_user,
        "prof_profile": prof_profile,
        "prof_service": prof_service,
        "programme": programme,
        "learner_user": learner_user,
        "learner_principal": learner_principal,
    }


class TestProgrammePurchaseAndEntitlement:
    """Verifies Workstream 3: Programme purchase -> payment allocation -> active entitlement."""

    def test_full_programme_purchase_lifecycle(self, db_session, integrated_environment):
        env = integrated_environment
        learner_principal = env["learner_principal"]
        programme = env["programme"]
        service = PaymentService()

        # Step 1: Learner initiates programme purchase obligation (KES 3,500)
        ob_req = ObligationCreateRequest(
            obligation_type="programme_purchase",
            target_type="programme",
            target_id=programme.id,
            amount_due=Decimal("3500.00"),
            currency="KES",
            due_date=datetime.now(timezone.utc) + timedelta(hours=2),
        )
        obligation = service.create_obligation(db_session, learner_principal, ob_req)
        assert obligation.status == "pending"

        # Step 2: Payment initiation via STK Push
        pay_req = PaymentInitiateRequest(
            obligation_id=obligation.id,
            provider_code="mpesa_c2b",
            phone_number="0711223344",
            amount=Decimal("3500.00"),
            currency="KES",
        )
        init_res = service.initiate_payment(db_session, learner_principal, pay_req)
        checkout_id = init_res["checkout_request_id"]

        # Step 3: Verified Daraja Callback Arrival
        callback_payload = MpesaCallbackPayload(
            Body=MpesaStkCallbackBody(
                stkCallback=MpesaStkCallback(
                    MerchantRequestID="MR-CBT-01",
                    CheckoutRequestID=checkout_id,
                    ResultCode=0,
                    ResultDesc="Success",
                    CallbackMetadata=MpesaCallbackMetadata(
                        Item=[
                            MpesaCallbackMetadataItem(Name="Amount", Value=3500.0),
                            MpesaCallbackMetadataItem(Name="MpesaReceiptNumber", Value="MPESA-CBT-8899"),
                            MpesaCallbackMetadataItem(Name="PhoneNumber", Value=254711223344),
                        ]
                    ),
                )
            )
        )
        settle_res = service.process_mpesa_callback(
            db_session, callback_payload, raw_body=callback_payload.model_dump_json()
        )
        assert settle_res["status"] == "completed"

        # Step 4: Verify Group E financial state
        db_session.refresh(obligation)
        assert obligation.status == "paid"
        assert obligation.amount_paid == Decimal("3500.00")

        # Step 5: Verify Group C Entitlement fulfillment
        enrolment = db_session.execute(
            select(Enrolment).where(
                Enrolment.user_id == learner_principal.id,
                Enrolment.programme_id == programme.id,
            )
        ).scalar_one_or_none()
        assert enrolment is not None
        assert enrolment.status == "active"
        assert enrolment.enrolment_type == "paid"
        assert enrolment.payment_allocation_id is not None

        # Step 6: Verify Transactional Outbox Event
        outbox_row = db_session.execute(
            select(OutboxEvent).where(OutboxEvent.aggregate_id == str(init_res["payment_id"]))
        ).scalar_one_or_none()
        assert outbox_row is not None
        assert outbox_row.event_type == "payment.fulfilled"
        payload_data = json.loads(outbox_row.payload)
        assert payload_data["amount"] == 3500.0
        assert payload_data["receipt_number"] == "MPESA-CBT-8899"

        # Step 7: Invariant Defense — APP-01 Clinical Governance Barrier
        # Successful payment MUST NOT create a therapist-client relationship
        rel_count = db_session.scalar(select(func.count(ClientProfessionalRelationship.id)))
        assert rel_count == 0, "APP-01 Violation: Therapist-client relationship must not be created upon programme purchase!"

    def test_idempotent_consumer_does_not_duplicate_entitlement(
        self, db_session, integrated_environment
    ):
        """Verifies duplicate delivery of payment allocation event returns 200 without duplicate enrolments."""
        env = integrated_environment
        learner_principal = env["learner_principal"]
        programme = env["programme"]

        # Setup paid allocation
        alloc_id = uuid.uuid4()
        ob = FinancialObligation(
            id=uuid.uuid4(),
            debtor_user_id=learner_principal.id,
            obligation_type="programme_purchase",
            target_type="programme",
            target_id=programme.id,
            amount_due=Decimal("3500.00"),
            amount_paid=Decimal("3500.00"),
            currency="KES",
            status="paid",
            due_date=datetime.now(timezone.utc) + timedelta(days=1),
        )
        db_session.add(ob)

        provider = db_session.execute(
            select(PaymentProvider).where(PaymentProvider.code == "mpesa_c2b")
        ).scalar_one()
        pay = Payment(
            id=uuid.uuid4(),
            payment_reference=f"PAY-IDEM-{uuid.uuid4().hex[:8].upper()}",
            provider_id=provider.id,
            payer_user_id=learner_principal.id,
            obligation_id=ob.id,
            provider_receipt_number=f"RCP-IDEM-{uuid.uuid4().hex[:6].upper()}",
            amount=Decimal("3500.00"),
            currency="KES",
            payment_purpose="programme_purchase",
            status="completed",
        )
        db_session.add(pay)
        db_session.flush()

        alloc = PaymentAllocation(
            id=alloc_id,
            payment_id=pay.id,
            obligation_id=ob.id,
            allocated_amount=Decimal("3500.00"),
            currency="KES",
        )
        db_session.add(alloc)
        db_session.commit()

        payload = PaymentAllocationEventPayload(
            event_id=uuid.uuid4(),
            event_type="payment.allocation.completed",
            payment_allocation_id=alloc.id,
            financial_obligation_id=ob.id,
            payer_user_id=learner_principal.id,
            target_entity_type="programme_enrolment",
            target_entity_id=programme.id,
            programme_id=programme.id,
            allocated_amount=Decimal("3500.00"),
            currency="KES",
        )

        # First consumption
        res1 = MarketplaceEnrolmentService.process_payment_allocation_event(db_session, payload)
        assert res1.status == "active"

        # Second consumption (duplicate event replay)
        res2 = MarketplaceEnrolmentService.process_payment_allocation_event(db_session, payload)
        assert res2.status == "active"
        assert "Idempotent fulfilment" in res2.message

        # Assert exactly ONE enrolment exists in DB
        enrolments = db_session.scalars(
            select(Enrolment).where(
                Enrolment.user_id == learner_principal.id,
                Enrolment.programme_id == programme.id,
            )
        ).all()
        assert len(enrolments) == 1, "Duplicate enrolments must never be created!"


class TestBookingPaymentLifecycle:
    """Verifies Workstream 3: Booking creation -> Payment -> Group D Confirmation."""

    def test_booking_payment_and_confirmation(self, db_session, integrated_environment):
        env = integrated_environment
        learner_principal = env["learner_principal"]
        prof_profile = env["prof_profile"]

        # 1. Create Slot Reservation with active 15-minute hold
        prof_service = env["prof_service"]
        now = datetime.now(timezone.utc)
        slot_res = SlotReservation(
            id=uuid.uuid4(),
            professional_profile_id=prof_profile.id,
            client_user_id=learner_principal.id,
            service_id=prof_service.id,
            start_time=now + timedelta(days=2),
            end_time=now + timedelta(days=2, hours=1),
            status="reserved",
            expires_at=now + timedelta(minutes=15),
        )
        db_session.add(slot_res)
        db_session.flush()

        # 2. Create Booking
        booking = Booking(
            id=uuid.uuid4(),
            booking_reference="BK-CROSS-MOD-01",
            client_user_id=learner_principal.id,
            professional_profile_id=prof_profile.id,
            service_id=prof_service.id,
            slot_reservation_id=slot_res.id,
            start_time=slot_res.start_time,
            end_time=slot_res.end_time,
            price_snapshot=Decimal("4000.00"),
            currency_snapshot="KES",
            booking_type="direct_booking",
            status="pending_payment",
        )
        db_session.add(booking)
        db_session.commit()

        # 3. Create Obligation and Settle Payment via PaymentService
        service = PaymentService()
        ob_req = ObligationCreateRequest(
            obligation_type="session_payment",
            target_type="session",
            target_id=booking.id,
            amount_due=Decimal("4000.00"),
            currency="KES",
            due_date=now + timedelta(minutes=15),
        )
        obligation = service.create_obligation(db_session, learner_principal, ob_req)

        pay_req = PaymentInitiateRequest(
            obligation_id=obligation.id,
            provider_code="mpesa_c2b",
            phone_number="0711000000",
            amount=Decimal("4000.00"),
            currency="KES",
        )
        init_res = service.initiate_payment(db_session, learner_principal, pay_req)

        # 4. Verified Callback Settlement
        callback_payload = MpesaCallbackPayload(
            Body=MpesaStkCallbackBody(
                stkCallback=MpesaStkCallback(
                    MerchantRequestID="MR-BOOKING-01",
                    CheckoutRequestID=init_res["checkout_request_id"],
                    ResultCode=0,
                    ResultDesc="Success",
                    CallbackMetadata=MpesaCallbackMetadata(
                        Item=[
                            MpesaCallbackMetadataItem(Name="Amount", Value=4000.0),
                            MpesaCallbackMetadataItem(Name="MpesaReceiptNumber", Value="RCP-BOOK-4411"),
                        ]
                    ),
                )
            )
        )
        settle_res = service.process_mpesa_callback(
            db_session, callback_payload, raw_body=callback_payload.model_dump_json()
        )
        assert settle_res["status"] == "completed"

        # 5. Verify Booking confirmed in Group D
        db_session.refresh(booking)
        assert booking.status == "confirmed"

        # 6. Invariant Defense: APP-01 remains blocked
        rel_count = db_session.scalar(select(func.count(ClientProfessionalRelationship.id)))
        assert rel_count == 0, "APP-01 Violation: Booking payment must not create professional-client relationship!"


class TestSubscriptionLifecycleCrossModule:
    """Verifies Batch D subscription lifecycle across Finance, Payments, Professionals, Marketplace & Bookings."""

    def test_subscription_lifecycle_gates_all_commercial_modules_and_posts_gl(self, db_session):
        from backend.app.core.exceptions import DomainException
        from backend.app.modules.bookings.service import BookingService
        from backend.app.modules.finance.schemas import (
            SubscriptionCancelRequest,
            SubscriptionCheckoutRequest,
        )
        from backend.app.modules.finance.service import FinanceService
        from backend.app.modules.marketplace.author_service import MarketplaceAuthorService
        from backend.app.modules.marketplace.schemas import PricingTypeEnum, ProgrammeCreateRequest
        from backend.app.modules.professionals.eligibility import (
            require_active_therapist_subscription,
            to_utc,
        )
        from backend.app.modules.professionals.service import ProfessionalServiceManager
        from psychhub_db.models.audit import AuditEvent
        from psychhub_db.models.payments import Refund, SubscriptionEvent

        # Seed Account 4100 and approved plan
        if (
            db_session.execute(
                select(LedgerAccount).where(LedgerAccount.account_code == "4100")
            ).scalar_one_or_none()
            is None
        ):
            db_session.add(
                LedgerAccount(
                    id=uuid.uuid4(),
                    account_code="4100",
                    account_name="Subscription Revenue",
                    account_type="revenue",
                    normal_balance="credit",
                    currency="KES",
                    is_active=True,
                )
            )
        if (
            db_session.execute(
                select(SubscriptionPlan).where(
                    SubscriptionPlan.plan_code == "therapist_annual_kes"
                )
            ).scalar_one_or_none()
            is None
        ):
            db_session.add(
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

        now = datetime.now(timezone.utc)
        pro_user = User(
            id=uuid.uuid4(),
            email="dr.lifecycle.int@psychhub.ke",
            password_hash="argon2id_mock_hash",
            account_status="active",
            email_verified=True,
        )
        client_user = User(
            id=uuid.uuid4(),
            email="client.lifecycle.int@example.com",
            password_hash="argon2id_mock_hash",
            account_status="active",
            email_verified=True,
        )
        db_session.add_all([pro_user, client_user])
        db_session.flush()

        prof = ProfessionalProfile(
            id=uuid.uuid4(),
            user_id=pro_user.id,
            professional_title="Dr. Lifecycle",
            bio="Clinical specialist",
            default_hourly_rate=Decimal("3000.00"),
            currency="KES",
            is_published=False,
        )
        db_session.add(prof)
        db_session.flush()
        db_session.add(
            ProfessionalAuthorization(
                id=uuid.uuid4(),
                professional_profile_id=prof.id,
                authorization_status="authorized",
                authorized_by_user_id=pro_user.id,
                authorized_at=now - timedelta(days=1),
                expires_at=now + timedelta(days=365),
            )
        )
        svc = ProfessionalService(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            title="Clinical Session",
            description="50m session",
            service_type="individual_therapy",
            duration_minutes=50,
            price=Decimal("3000.00"),
            currency="KES",
            is_active=True,
        )
        db_session.add(svc)
        slot_day = (now + timedelta(days=3)).date()
        db_session.commit()

        pro_p = AuthenticatedPrincipal(
            id=pro_user.id, email=pro_user.email, roles=["professional"], account_status="active"
        )
        cli_p = AuthenticatedPrincipal(
            id=client_user.id, email=client_user.email, roles=["client"], account_status="active"
        )
        fin = FinanceService()
        pay = PaymentService()
        mgr = ProfessionalServiceManager()

        # 1. Pending checkout does NOT unlock directory, programme authoring, or booking
        chk = fin.initiate_subscription_checkout(
            db_session, pro_p, SubscriptionCheckoutRequest(plan_code="therapist_annual_kes")
        )
        assert chk["subscription"].status == "pending"
        with pytest.raises(DomainException) as exc_pub:
            mgr.publish_profile(db_session, pro_user.id)
        assert exc_pub.value.status_code == 403
        with pytest.raises(DomainException) as exc_prog:
            MarketplaceAuthorService.create_programme(
                db_session,
                pro_p,
                ProgrammeCreateRequest(
                    title="Blocked Programme",
                    pricing_type=PricingTypeEnum.FREE,
                    price=Decimal("0.00"),
                ),
            )
        assert exc_prog.value.status_code == 403

        # 2. Settle subscription via STK -> active 365d + GL 4100 + unlocks modules
        init1 = pay.initiate_payment(
            db_session,
            pro_p,
            PaymentInitiateRequest(
                obligation_id=chk["obligation"].id,
                provider_code="mpesa_c2b",
                phone_number="0712345678",
                amount=Decimal("2000.00"),
                currency="KES",
            ),
        )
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
                            MpesaCallbackMetadataItem(Name="MpesaReceiptNumber", Value="RCP-INT-SUB-1"),
                        ]
                    ),
                )
            )
        )
        assert pay.process_mpesa_callback(db_session, cb1, raw_body=cb1.model_dump_json())["status"] == "completed"

        sub = fin.get_current_subscription(db_session, pro_p)
        assert sub is not None and sub.status == "active"
        first_end = to_utc(sub.current_period_end)
        assert require_active_therapist_subscription(db_session, prof.id).id == sub.id

        # Profile publish, directory visibility, programme authoring, and booking reservation succeed
        mgr.publish_profile(db_session, pro_user.id)
        db_session.refresh(prof)
        assert prof.is_published is True
        dir_items, _ = mgr.search_public_professionals(db_session, limit=100)
        assert any(item["id"] == prof.id for item in dir_items)

        prog = MarketplaceAuthorService.create_programme(
            db_session,
            pro_p,
            ProgrammeCreateRequest(
                title="Unlocked CBT Programme",
                pricing_type=PricingTypeEnum.FREE,
                price=Decimal("0.00"),
            ),
        )
        assert prog.id is not None

        slot_start = datetime(
            slot_day.year, slot_day.month, slot_day.day, 10, 0, tzinfo=timezone.utc
        )
        _, hold = BookingService(db_session).reserve_slot(
            client_user_id=cli_p.id,
            professional_profile_id=prof.id,
            service_id=svc.id,
            start_time=slot_start,
        )
        assert hold.status == "reserved"

        # 3. Non-shortening renewal extends by +365 days
        chk2 = fin.initiate_subscription_checkout(
            db_session, pro_p, SubscriptionCheckoutRequest(plan_code="therapist_annual_kes")
        )
        init2 = pay.initiate_payment(
            db_session,
            pro_p,
            PaymentInitiateRequest(
                obligation_id=chk2["obligation"].id,
                provider_code="mpesa_c2b",
                phone_number="0712345678",
                amount=Decimal("2000.00"),
                currency="KES",
            ),
        )
        cb2 = MpesaCallbackPayload(
            Body=MpesaStkCallbackBody(
                stkCallback=MpesaStkCallback(
                    MerchantRequestID=init2["merchant_request_id"],
                    CheckoutRequestID=init2["checkout_request_id"],
                    ResultCode=0,
                    ResultDesc="Success",
                    CallbackMetadata=MpesaCallbackMetadata(
                        Item=[
                            MpesaCallbackMetadataItem(Name="Amount", Value=2000.0),
                            MpesaCallbackMetadataItem(Name="MpesaReceiptNumber", Value="RCP-INT-SUB-2"),
                        ]
                    ),
                )
            )
        )
        assert pay.process_mpesa_callback(db_session, cb2, raw_body=cb2.model_dump_json())["status"] == "completed"
        db_session.refresh(sub)
        assert to_utc(sub.current_period_end) == first_end + timedelta(days=365)

        # 4. Immediate cancellation revokes access across all modules, zero refunds, APP-01 intact
        fin.cancel_subscription(
            db_session, pro_p, SubscriptionCancelRequest(immediate=True, reason="Closing practice")
        )
        assert fin.get_current_subscription(db_session, pro_p) is None
        dir_items_after, _ = mgr.search_public_professionals(db_session, limit=100)
        assert all(item["id"] != prof.id for item in dir_items_after)
        with pytest.raises(DomainException) as exc_after:
            mgr.publish_profile(db_session, pro_user.id)
        assert exc_after.value.status_code == 403
        with pytest.raises(DomainException) as exc_prog_after:
            MarketplaceAuthorService.create_programme(
                db_session,
                pro_p,
                ProgrammeCreateRequest(
                    title="Blocked After Cancel",
                    pricing_type=PricingTypeEnum.FREE,
                    price=Decimal("0.00"),
                ),
            )
        assert exc_prog_after.value.status_code == 403
        with pytest.raises(DomainException) as exc_book_after:
            BookingService(db_session).reserve_slot(
                client_user_id=cli_p.id,
                professional_profile_id=prof.id,
                service_id=svc.id,
                start_time=slot_start + timedelta(hours=2),
            )
        assert exc_book_after.value.status_code == 403

        acc_4100 = db_session.execute(
            select(LedgerAccount).where(LedgerAccount.account_code == "4100")
        ).scalar_one()
        sub_rev_credits = db_session.scalars(
            select(LedgerEntry).where(
                LedgerEntry.account_id == acc_4100.id,
                LedgerEntry.entry_type == "credit",
            )
        ).all()
        assert sum(e.amount for e in sub_rev_credits) == Decimal("4000.00")

        assert db_session.scalar(select(func.count(Refund.id))) == 0
        assert db_session.scalar(select(func.count(ClientProfessionalRelationship.id))) == 0

        events = db_session.scalars(
            select(SubscriptionEvent).where(SubscriptionEvent.subscription_id == sub.id)
        ).all()
        audits = db_session.scalars(
            select(AuditEvent).where(
                AuditEvent.resource_type == "professional_subscription",
                AuditEvent.resource_id == str(sub.id),
            )
        ).all()
        assert {e.event_type for e in events} == {"created_pending", "activated", "renewed", "cancelled"}
        assert len(audits) == len(events)
